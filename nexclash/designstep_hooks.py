"""Design check step "hooks": what the hooks do not reach. Three questions, none answered by guessing at words.

1. A second way in. A hook is at a routine's entry, and code elsewhere enters the same routine further down, past the hook: the build's
   work is skipped there. Found by the static flow of every instruction the recording ran (JP, JR, CALL, fall-through into the code
   behind a hook, from where a write or a CALL can still be reached without passing the hook), counted in the replay; and by the replay
   alone (the RET behind a hook passed with no hook before it: a jump the flow does not show). The design answers each:
   "other_ways": {"0x86F1": "what the build does there"} (by the address it comes from), or hooks it.
2. A place in "hidden" that no hook reaches: the words may promise an action nothing does. Entries of "changes" and "readers" describe
   what the game does there: they are asked only as {"work": "what the build does"}, else just listed in hooks.txt. A place is reached by
   a hook inside it, by a hook earlier in the same routine (or on the CALL of its routine), or when its text names a hook's address.
   Else: "no_hook": {"0x9675": "why nothing is needed there"} (the same key).
3. A hook at a draw leaves the drawing out: without "timing", "drawers" or "pace" the build cannot keep the original's speed. The step
   measures the T-states of each hooked draw up to its return, for each picture size (no contention), ready to paste:
   "pace": {"0x9275": {"3x16": 4690}}, or "pace": "why no wait is needed".

The code is that of the recording's first SAMPLE frames (or of the whole, when an earlier step already marked it) and what the flow
reaches from there; code reached in neither way is not seen.
"""
import collections
import json
import re

from . import designfigures as fig, designflow as flow, designsim as sim
from .designfile import Place, num

SPAN = 0x400                                             # bytes a routine is followed behind a hook
SAMPLE = 3000                                            # frames marked for the code, when no step has marked the whole recording
CAP, FIRST = 4000, 20000                                 # calls of one size measured; frames replayed for them when the window is all


class Program:
    """The instructions the recordings ran and those the flow reaches from them, by physical address."""

    def __init__(self, d):
        self.mem, self.ran = {}, set()
        for r in d.recs:
            if r in d._cover:
                cov, m = d._cover[r][:2]
            else:
                cov = sim.Cov()
                m = sim.replay(r, cov, stop=SAMPLE)[0]
            self.ran |= {p for p in cov.cache if p < 0x20000}
            self.mem = m.mem
        self.at = collections.defaultdict(list)          # {CPU address: [physical]}, of what ran
        for p in self.ran:
            self.at[cpu(p)].append(p)
        self.ins, self.starts = {}, set(self.ran)
        todo = list(self.ran)
        while todo:
            for q, _ in self.ways(todo.pop()):
                if q not in self.starts:
                    self.starts.add(q)
                    todo.append(q)

    def decode(self, p):
        i = self.ins.get(p)
        if i is None:
            i = self.ins[p] = flow.decode(lambda k: int(self.mem[(p + k) % 0x20000]))
        return i

    def resolve(self, a, p=None):
        """-> the physical addresses of the code at CPU address a, seen from the instruction at p"""
        a = int(a) & 0xFFFF if not hasattr(a, 'bank') else a
        if hasattr(a, 'bank'):
            return [a.bank * 0x4000 + (int(a) & 0x3FFF)]
        if a < 0x4000:
            return []
        if a < 0xC000:
            return [(5 if a < 0x8000 else 2) * 0x4000 + (a & 0x3FFF)]
        if p is not None and cpu(p) >= 0xC000:
            return [(p & ~0x3FFF) + (a & 0x3FFF)]
        return self.at.get(a, [])

    def ways(self, p):
        """-> [(physical, 'fall' / 'jump' / 'call')] behind the instruction at p"""
        i, out, a = self.decode(p), [], cpu(p)
        stops = i.kind == 'jphl' or i.kind in ('jr', 'jp', 'ret') and not i.cond
        if not stops:
            out += [(q, 'fall') for q in self.resolve(a + i.n & 0xFFFF, p)]
        if i.kind == 'jr':
            out += [(q, 'jump') for q in self.resolve(a + 2 + i.arg & 0xFFFF, p)]
        elif i.kind == 'jp':
            out += [(q, 'jump') for q in self.resolve(i.arg, p)]
        elif i.kind == 'call':
            out += [(q, 'call') for q in self.resolve(i.arg, p)]
        return out

    def behind(self, h):
        """The instructions of the routine from h on: no CALL followed, nothing before h"""
        seen, todo = set(), [h]
        while todo:
            p = todo.pop()
            if p in seen or not h <= p < h + SPAN:
                continue
            seen.add(p)
            todo += [q for q, how in self.ways(p) if how != 'call']
        return seen

    def works(self, t, region, h):
        """From t, without passing h: is a write to memory or a CALL reached?"""
        seen, todo = set(), [t]
        while todo:
            p = todo.pop()
            if p in seen or p == h or p not in region:
                continue
            seen.add(p)
            i = self.decode(p)
            if i.store or i.kind in ('call', 'block'):
                return True
            todo += [q for q, how in self.ways(p) if how != 'call']
        return False


def cpu(p):
    return {5: 0x4000, 2: 0x8000}.get(p >> 14, 0xC000) + (p & 0x3FFF)


def stop(p):
    """The stop address of a physical address"""
    a = cpu(p)
    return Place(a, p >> 14) if a >= 0xC000 else a


def name(p):
    return '0x%04X' % cpu(p) if p >> 14 in (0, 2, 5) else 'bank%d:0x%04X' % (p >> 14, cpu(p))


def key_places(prog, key):
    """'0x9000', '0x9100-0x91FF', 'bank4:0xC000' -> (first, last) as given"""
    k = str(key)
    head, _, tail = k.partition(':') if k.startswith('bank') else ('', '', k)
    a = [x for x in tail.split('-')]
    lo, hi = (num(x) for x in (a[0], a[-1]))
    return (int(head[4:]) if head else None), int(lo), int(hi)


def entries(prog, regions, hooked):
    """-> [(source, target, hook)]: ways into the code behind a hook that do not pass it"""
    inside, out = set().union(*regions.values()) if regions else set(), []
    behind_hooks = sorted(regions)
    for s in sorted(prog.starts):
        i = prog.decode(s)
        if s in inside or any(s <= h < s + i.n for h in hooked):
            continue
        for t, _ in prog.ways(s):
            if t in hooked:
                continue
            for h in behind_hooks:
                if t != h and t in regions[h] and prog.works(t, regions[h], h):
                    out.append((s, t, h))
                    break
    return out


def reach(prog, p):
    """What a hook at p stands before: its routine from p on, and for a hooked CALL the routine it calls"""
    out = prog.behind(p)
    if prog.decode(p).kind == 'call':
        for q, how in prog.ways(p):
            if how == 'call':
                out |= prog.behind(q)
    return out


def counted(d, prog, regions, ways):
    """One replay of each recording -> ({(source, target): [times, frames]}, {exit: [times with no hook before, frames]})"""
    taken, bare = {w[:2]: [0, []] for w in ways}, {}
    exits = {p: [h for h in regions if p in regions[h]] for r in regions.values() for p in r if prog.decode(p).kind == 'ret' and not prog.decode(p).cond}
    stands = {p: reach(prog, p) for p in regions}
    before = {p: [x for x in exits if x in stands[p]] for p in regions}
    pcs = {stop(p): p for p in {s for s, *_ in ways} | {t for _, t, _ in ways} | set(regions) | set(exits)}
    targets = collections.defaultdict(set)
    for s, t, _ in ways:
        targets[t].add(s)
    for r in d.recs:
        last, armed = [None], set()

        def hit(n, m):
            pc = m.reg('pc')
            p = m.ph(pc)
            if p in before:
                armed.update(before[p])
            if p in targets and last[0] in targets[p]:
                e = taken[last[0], p]
                e[0] += 1
                e[1].append(n)
            if p in exits:
                if p not in armed:
                    e = bare.setdefault(p, [0, []])
                    e[0] += 1
                    e[1].append(n)
                armed.discard(p)
            last[0] = p
        sim.walk(r, list(pcs), hit)
    return taken, bare


def frames(f):
    return 'frames %s%s' % (', '.join(map(str, f[:4])), ' ... %d' % f[-1] if len(f) > 4 else '') if f else 'never taken in the recording'


def second_ways(d, prog, answers):
    """-> the findings of question 1: [(FAULT or CANNOT SAY, words)]"""
    hooked = {p for h in d.conf.HOOKS for p in prog.resolve(h)}
    regions = {p: prog.behind(p) for p in hooked}
    ways = entries(prog, regions, hooked)
    if not regions:
        return []
    taken, bare = counted(d, prog, regions, ways)
    out, said = [], {cpu(s) for s in hooked} | {int(num(k)) for k in answers}
    explained = set()
    for s, t, h in ways:
        e = taken[s, t]
        explained |= {p for p in regions[h] if p in bare}
        if not e[0] and s not in prog.ran:               # only the flow shows it, from code never seen to run
            d.detail('hooks', 'way in by the flow only, never seen to run: %s to %s, past %s' % (name(s), name(t), name(h)))
            continue
        line = '%s enters at %s, past the hook %s: %d times, %s' % (name(s), name(t), name(h), e[0], frames(e[1]))
        d.detail('hooks', 'way in:', line, '(answered)' if cpu(s) in said else '')
        if cpu(s) not in said:
            out.append((False, line))
    for p, (n, f) in sorted(bare.items()):
        line = 'the RET at %s behind a hook is passed %d times with no hook before it (%s), by a way the flow does not show' % (name(p), n, frames(f))
        d.detail('hooks', line)
        if p not in explained and cpu(p) not in said:
            out.append((None, line))
    return out


def unreached(d, prog, data):
    """-> the findings of question 2: ([to answer: words], [descriptions of "changes" and "readers" no hook reaches: words])"""
    hooks = {int(h) for h in d.conf.HOOKS}
    covered = set().union(*(reach(prog, p) for h in d.conf.HOOKS for p in prog.resolve(h)))
    said, out, noted = data.get('no_hook', {}), [], []
    for field in ('hidden', 'changes', 'readers'):
        for key, text in (data.get(field) or {}).items():
            if key in ('ink', 'kept') or isinstance(text, dict) and 'kept' in text or str(said.get(key, '')).strip():
                continue
            bank, lo, hi = key_places(prog, key)
            if any(lo <= h <= hi for h in hooks) or any(lo <= cpu(p) <= hi and (bank is None or p >> 14 == bank) for p in covered):
                continue
            if any(int(a, 16) in hooks for a in re.findall(r'0x[0-9A-Fa-f]{4}', str(text))):
                continue
            asked = field == 'hidden' or isinstance(text, dict) and 'work' in text
            (out if asked else noted).append('%s %s ("%s")' % (field, key, str(text)[:60]))
    return out, noted


def left_out(d):
    """The hooked draws: {draw address: {"WxL": median T-states to the return}}"""
    hooks = {int(h) for h in d.conf.HOOKS}
    at = [a for a in d.conf.draw_at if int(a) in hooks]
    last = fig.window(d)[0] or FIRST
    got = collections.defaultdict(list)
    for r in d.recs:
        live = [None]

        def hit(n, m):
            pc, sp = m.reg('pc'), m.reg('sp')
            if live[0] and pc == live[0][0] and sp == live[0][1]:
                _, _, key, t0, n0 = live[0]
                sim.stop_at(pc, pc in d.conf.draw_at)
                live[0] = None
                if n == n0 and len(got[key]) < CAP:
                    got[key].append(sim.T(m) - t0)
            if pc in at and not live[0]:
                shown = fig.drawn(d, m)
                if shown:
                    f = shown[0][1]
                    h, w = f.body.shape
                    back = m.peekw(sp)
                    sim.stop_at(back)
                    live[0] = (back, sp + 2 & 0xFFFF, (int(pc), '%dx%d' % ((w + 7) // 8, h)), sim.T(m), n)
        sim.walk(r, at, hit, last=last)
    out = collections.defaultdict(dict)
    for (a, size), t in sorted(got.items()):
        out['0x%04X' % a][size] = int(sorted(t)[len(t) // 2])
    return dict(out)


def run(d, plant):
    data = d.conf.data
    if not d.recs:
        return d.say(None, 'hooks', 'no recording')
    prog = Program(d)
    if plant:
        spare = next((cpu(p) for p in sorted(prog.starts) if not any(prog.resolve(h) and p in prog.behind(prog.resolve(h)[0]) for h in d.conf.HOOKS)
                      and cpu(p) not in d.conf.HOOKS), None)
        if spare is None:
            return d.say(None, 'hooks', 'every instruction lies behind a hook: nothing to plant with')
        key = '0x%04X' % spare
        ok = any(key in x for x in unreached(d, prog, dict(data, hidden={key: 'planted'}, changes={}, readers={}))[0])
        return d.say(ok, 'hooks', 'planted fault %s: a place %s no hook reaches' % ('CAUGHT' if ok else 'MISSED', key))
    ways = second_ways(d, prog, data.get('other_ways', {}))
    lost, noted = unreached(d, prog, data)
    for x in noted:
        d.detail('hooks', 'described, and no hook reaches it (not asked):', x)
    drawn = sorted(int(a) for a in d.conf.draw_at if int(a) in {int(h) for h in d.conf.HOOKS})
    timed = data.get('timing') or data.get('drawers') or data.get('pace')
    parts, verdict = [], True
    bad = [w for ok, w in ways if ok is False]
    unsure = [w for ok, w in ways if ok is None]
    if bad:
        verdict = False
        parts.append('%d way(s) in past a hook, give a hook or "other_ways": %s' % (len(bad), '; '.join(bad[:4])))
    if lost:
        verdict = False
        parts.append('%d place(s) no hook reaches, give a hook or "no_hook": %s' % (len(lost), '; '.join(lost[:4])))
        for x in lost:
            d.detail('hooks', 'no hook reaches', x)
    if unsure:
        verdict = verdict and None
        parts.append('; '.join(unsure[:3]))
    if drawn and not timed:
        table = left_out(d)
        text = '"pace": ' + json.dumps(table)
        d.detail('hooks', 'T-states of the drawing a hook leaves out (median, to the return, no contention), ready to paste:')
        d.detail('hooks', text)
        verdict = verdict and None
        parts.append('%d draw(s) are hooked and no "timing", "drawers" or "pace" says how the speed is kept; %s' % (
            len(drawn), 'measured: %s -> hooks.txt' % (text if len(text) < 300 else text[:300] + ' ...') if table else 'no return was met, so nothing measured'))
    if verdict is True:
        parts.append('%d hooks: no unanswered way in behind them, every named place reached or said to need none%s' % (
            len(d.conf.HOOKS), ', the pace of %d hooked draws answered' % len(drawn) if drawn else ''))
    return d.say(verdict, 'hooks', ' | '.join(parts))
