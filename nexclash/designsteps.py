"""The steps of the design checker (nexclash/designcheck.py): each `step_NAME(d, plant)` proves one thing about a design over the
whole of its recordings. d: the Run (designcheck.py); d.conf: the design (designfile.py). plant: the step with a fault put in, which it must see.
A step of its own file is nexclash/designstep_NAME.py with run(d, plant). What each one proves and needs: docs/DESIGN_CHECK.md.
"""
import collections
import copy
import glob
import os
import random
import zlib

import numpy as np
from PIL import Image

from . import designsim as sim, designstep_holds, designstep_paper, designstep_plants, liveness, rom48, saveblocks
from .designfile import COLOURS, Fault, num, spans, place, tiles

hx = '0x{:04X}'.format
HELD = 150                                               # frames of a key test (step keys)
STATES = 3                                               # states in play it starts from
RANDOM = (20, 4000)                                      # runs with random keys, frames of each (step find)


def cannot(d, step, why):
    d.say(None, step, why)


def planted(d, step, ok, text):
    d.say(bool(ok), step, 'planted fault %s: %s' % ('CAUGHT' if ok else 'MISSED', text))


def short(items, n):
    return '; '.join(items[:n]) + (' (+%d)' % (len(items) - n) if len(items) > n else '')


# --- the pictures the draws give against the pictures listed ----------------------------------------------------------------------
def drawn_values(d):
    """{picture value of a draw: [where and when first, the design's shape() knows it, the draws that gave it, the most lines a draw took from it, its
    recording and frame]} over the recordings (made once, shared)"""
    if d._values is None:
        d._values = {}
        for r in d.recs:
            def hit(n, m, r=r):
                for q in d.conf.draw_at.get(m.reg('pc'), ()):
                    if not q.when(m):
                        continue
                    v = q.picture(m)
                    if v not in d._values:
                        try:
                            known = d.conf.shape(m, v) is not None
                        except (KeyError, IndexError, ValueError, TypeError):
                            known = False
                        d._values[v] = ['%s frame %d, draw at %s' % (os.path.basename(r), n, hx(m.reg('pc'))), known, set(), 0, (r, n)]
                    d._values[v][2].add(m.reg('pc'))
                    if getattr(q, 'lines', None) and d._values[v][3] < 192:
                        d._values[v][3] = max(d._values[v][3], min(192, q.lines(m)))
            sim.walk(r, list(d.conf.draw_at), hit)
    return d._values


def unlisted_drawn(d, have=None, values=None):
    """-> (faults, unsure): drawn picture values that are no listed picture. A listed address no draw ever gives that lies in the
    drawn one's bytes is a wrong address (2 bytes off). A model (its own "check" or "shape") may draw from something else than a
    picture address: a draw none of whose values is a listed or known picture is such a one and is not judged (the model's proof
    answers for it); another unlisted value of a model is unsure, never an OK. have / values: for a planted fault."""
    values = drawn_values(d) if values is None else values
    L = listed(d)
    plain = have is None
    have = {a for _, a, *_ in L} if plain else have
    size = {a: w * h * n for _, a, w, h, n in L}
    model = 'check' in vars(d.conf) or 'shape' in vars(d.conf)
    pictured = {at for v, (_, known, sites, *_) in values.items() if v in have or known for at in sites}
    faults, unsure = [], []
    for v, (where, known, sites, *_) in sorted(values.items()):
        if v in have or (known and plain):
            continue
        near = sorted((abs(v - a), a) for a in have if a not in values and abs(v - a) < size.get(a, size.get(v, 0)))
        if near:
            faults.append('%04X is drawn (%s) and not listed; %04X is listed and never drawn: the address is %d byte(s) off' % (
                v, where, near[0][1], near[0][0]))
        elif not model:
            faults.append('%04X is drawn (%s) and not listed' % (v, where))
        elif sites & pictured:
            unsure.append('%04X is drawn (%s) and not listed' % (v, where))
    return faults, unsure


def a_drawn_listed(d):
    """A listed picture that is drawn, for a planted fault, or None"""
    return next((a for _, a, *_ in listed(d) if a in drawn_values(d)), None)


# --- the list of figures against the recording -------------------------------------------------------------------------------------
def replayed(d, fault, rec=None, last=None):
    k = d.conf.check(fault)
    _, n, e = sim.walk(rec or d.recs[0], d.conf.stops(), k.hit, each=getattr(k, 'frame', None), last=last)
    return k, n, e


def timed(d):
    return d.conf.timing or 'beam' in vars(d.conf)


def step_proof(d, plant):
    """The list of figures explains every picture; with `timing`, how many lines the design shows a frame early or late (computed)."""
    if not d.conf.window and 'check' not in vars(d.conf):
        return cannot(d, 'proof', 'the design has no "proof"')
    if plant:
        return step_faults(d, False)
    most, proven, spanned, counts = [], True, [], []     # for the step paint: what each recording's pictures asked for
    for r in d.recs[:len(d.conf.RECS)]:
        f = Fault()
        k, n, e = replayed(d, f, r)
        total, S = len(sim.recframes(r)), k.S
        counts.append(S)
        c = d.conf.beam(Fault()) if timed(d) else None
        ok = S['un'] == 0 and S['p'] > 0 and n >= total - 1 and not e and not (c and c['two'])
        q, proven = getattr(k, 'sprites', None), proven and ok
        if q is not None and q.pictures >= S['p'] > 0:
            most.append((q.most, q.frame, os.path.basename(r)))
            if any(getattr(q, 'box', ())):
                spanned.append((q.box, q.box_at))
        d.detail('proof', os.path.basename(r), dict(S), dict(c or {}), k.notes[:40], f.n.most_common())
        d.say(ok, 'proof', '%d of %d frames%s, %d pictures, %d figures, %d unexplained dots; %s' % (
            n, total, ' ' + e if e else '', S['p'], S['fig'], S['un'],
            'changes %d: %d lines, %d one frame early, %d one frame late, %d two or more (computed)' % tuple(c[x] for x in ('changes', 'lines', 'early', 'late', 'two'))
            if c else 'no "timing": early and late lines not computed'))
    designstep_plants.run(d, False)                      # a model: does it read design.json at all?
    designstep_paper.run(d, counts)                      # figure dots the original hides
    if 'check' in vars(d.conf) and d.conf.draw_at and listed(d):         # a model's own proof need not read the draws: they are read here
        faults, unsure = unlisted_drawn(d)
        if faults:
            d.say(False, 'proof', 'the draws give pictures that are not listed: ' + short(faults, 4))
        elif unsure:
            cannot(d, 'proof', 'the model\'s draws give values that are no listed picture, so the draws are not proven: ' + short(unsure, 3))
    if most and len(most) == len(d.recs[:len(d.conf.RECS)]):
        d.sprites = max(most) + (proven,)
        if len(spanned) == len(most):
            d.span = [max(b[0] for b, _ in spanned), max(b[1] for b, _ in spanned)], [max((b[k], at[k]) for b, at in spanned)[1] for k in (0, 1)], proven


def order_search(d):
    """For a swapped order that no picture showed: every pair of figures that lie on each other, over the whole of each recording, drawn
    in both orders -> (the first pair for which the order matters: (frame, unexplained dots) or None, pairs tried, pictures, why the
    search proves nothing or None)"""
    pairs, pictures, found, seen, box = set(), [0], [None], {}, [None]
    for r in d.recs[:len(d.conf.RECS)]:
        def sink(n, m, rows, own, dots):
            pictures[0] += 1
            if found[0] or box[0].S['un'] or len(rows) < 2:
                return
            compose = box[0].compose
            masks = []
            for q in rows:
                key = (q[1], q[2], q[3], id(q[0]))
                if key not in seen:
                    if len(seen) > 4000:
                        seen.clear()
                    seen[key] = np.nonzero(compose([q])[1].ravel())[0]
                masks.append(seen[key])
            for j in range(1, len(rows)):
                for i in range(j):
                    if not np.intersect1d(masks[i], masks[j], assume_unique=True).size:
                        continue
                    a, b = rows[i], rows[j]
                    pairs.add((a[1], a[2], a[3], b[1], b[2], b[3]))
                    if not (compose([a, b])[0] != compose([b, a])[0]).any():
                        continue
                    swapped = list(rows)
                    swapped[i], swapped[j] = b, a
                    un = int((compose(swapped)[0] != dots).sum())
                    if un:
                        found[0] = n, un
                        return
        box[0] = d.conf.check(Fault(), sink)
        if not hasattr(box[0], 'compose'):
            return None, 0, 0, 'the model draws by no "compose", so no pair can be drawn both ways'
        frame = getattr(box[0], 'frame', None)

        def each(n, m):                                  # found, or wrong: the replay ends there
            return found[0] is not None or box[0].S['un'] > 0 or bool(frame and frame(n, m))
        _, _, e = sim.walk(r, d.conf.stops(), box[0].hit, each=each)
        if found[0]:
            break
        if e or box[0].S['un']:
            return None, len(pairs), pictures[0], e or 'the list does not explain %d dots further on in %s' % (box[0].S['un'], os.path.basename(r))
    return found[0], len(pairs), pictures[0], None


def step_faults(d, plant):
    """Six faults planted in the list; the proof must see each."""
    if not d.conf.window and 'check' not in vars(d.conf):
        return cannot(d, 'faults', 'the design has no "proof"')
    f, last = Fault(), d.conf.LAST
    k, _, _ = replayed(d, f, last=last)
    kinds, out, bad = [a for a, _ in f.n.most_common()], [], []
    if not kinds:
        return cannot(d, 'faults', 'no figure was drawn in the first %d frames' % last)
    if k.S['un']:
        bad.append('not 0 without a fault')
    unsure = []
    for mode in 'abcd':
        g = Fault(mode, kinds[0], kinds[-1])
        un = replayed(d, g, last=last)[0].S['un']
        out.append('%s %d' % (mode, un))
        if not g.done:
            unsure.append(mode)
        elif not un:
            bad.append(mode)
    order = None
    if 'd' in bad or 'd' in unsure:                      # no picture showed the swap: is there an order at all?
        pair, tried, pictures, why = order_search(d)
        if pair:
            out[3] = 'd %d (swapped where the order matters, frame %d)' % (pair[1], pair[0])
        elif not why and tried:
            order = 'd: no order to prove (draw: %s): each of %d overlapping pairs in %d pictures of the whole recording gives the same dots both ways' % (
                getattr(d.conf.window, 'draw', 'the model\'s'), tried, pictures)
            out[3] = order
        else:
            out[3] += ' (%s)' % (why or 'no two figures ever lie on each other')
        if pair or order:
            bad, unsure = [x for x in bad if x != 'd'], [x for x in unsure if x != 'd']
    g = Fault('e', kinds[0], kinds[-1])
    if hasattr(d.conf, 'check_e'):
        k, g.done = d.conf.check_e(), 1
        sim.walk(d.recs[0], d.conf.stops(), k.hit, each=getattr(k, 'frame', None), last=last)
    elif d.conf.window:
        k = replayed(d, g, last=last)[0]
    if g.done:
        out.append('e %d' % k.S['un'])
        if not k.S['un']:
            bad.append('e')
    else:
        out.append('e not seen by the proof: LOOK at the sheet')
    if timed(d):
        a, b = d.conf.beam(Fault()), d.conf.beam(Fault('f'))
        out.append('f %d -> %d' % (a['two'], b['two']))
        if not b['two'] > a['two']:
            bad.append('f')
    text = ', '.join(out) + ' (commonest %s, rarest %s)' % (kinds[0], kinds[-1])
    if bad:
        return d.say(False, 'faults', text + ' NOT NOTICED: ' + ' '.join(bad))
    if unsure:
        return cannot(d, 'faults', text + '; the recording gave no picture to plant %s in' % ' '.join(unsure))
    return d.say(True, 'faults', text)


# --- memory --------------------------------------------------------------------------------------------------------------------------
def tail_builds(data, folder):
    """-> (the range of the design's "tail_restored" or '', the builds that have to prove it: the one it names, else those in the run folder's out)"""
    q = data.get('tail_restored') or ''
    if not isinstance(q, dict):
        return str(q), sorted(glob.glob(os.path.join(folder, '..', 'out', '*.nex')))
    f = os.path.join(folder, str(q.get('build')))
    return str(q.get('range') or ''), [f] if q.get('build') and os.path.isfile(f) else []


def put_back(start, g, builds):
    """The start-up tail lies on bytes the game needs, and the build puts them back: its own boot is run to the game's first instruction, where every
    byte of the range has to be the start's; and an interrupt taken at that very start must not touch the range, for it can come before the bytes
    are back. start: the machine as the game starts. -> (True / False / None, text)"""
    from . import nextboot
    lo, hi, _ = spans(g)
    if not builds:
        return None, g + ' for the tail, to be put back before play: no build yet that proves it (out/*.nex of the run folder, or "build")'
    pc, told = start.reg('pc'), []
    if start.R[sim.IFF]:
        m, c = start.copy(), sim.Cov()
        m.irq(c)
        sp = m.reg('sp')
        back = m.runT(2 * start.times[1], c, stop=m.peekw(sp))
        hit = [a for a in range(lo, hi + 1) for p in [start.ph(a)] if c.rd[p] or c.wr[p] or c.ex[p] or a in (sp, sp + 1)]
        if hit:
            return False, '%s for the tail: an interrupt before the bytes are back uses them, first at %s' % (g, hx(hit[0]))
        if not back:
            return None, g + ' for the tail: the interrupt at the start did not come back, so it cannot be said what it uses'
    for f in builds:
        name = os.path.basename(f)
        try:
            _, at, n = nextboot.tail_of(f)
            if at < lo or at + n - 1 > hi:
                return False, '%s: its start-up tail stands at %s-%s, not in %s' % (name, hx(at), hx(at + n - 1), g)
            mem = nextboot.boot(f, pc, nexload=True, after=at, sysrom=nextboot.system_rom3()[0])['mem']
        except (ValueError, RuntimeError) as e:
            return None, '%s: its boot could not be followed: %s' % (name, str(e)[:160])
        wrong = [a for a in range(lo, hi + 1) if mem[a] != start.peek(a)]
        if wrong:
            return False, '%s for the tail: %s does not put back %d bytes, first %s' % (g, name, len(wrong), hx(wrong[0]))
        told.append('%s (%d bytes at %s)' % (name, n, hx(at)))
    return True, '%s for the tail: every byte is back at the game\'s first instruction %s: %s' % (g, hx(pc), ', '.join(told))


def step_free(d, plant):
    """FREE, rom_free and tail are never read, written or run in any recording; zeros at the start are reported. A tail in "tail_restored" is judged
    by put_back()."""
    c_, back = d.conf, None
    again, builds = tail_builds(c_.data, c_.folder)
    if again and c_.TAIL and c_.TAIL not in c_.FREE and not plant:
        (lo, hi, _), (a, b, _) = spans(again), spans(c_.TAIL)
        if lo <= a and b <= hi:
            back = put_back(sim.openstart(d.start_file or d.recs[0]), again, builds)
    claim = c_.FREE + c_.ROMFREE + ([c_.TAIL] if c_.TAIL and c_.TAIL not in c_.FREE and not back else [])
    if not claim and back:
        return d.say(back[0], 'free', back[1])
    if not claim:
        return cannot(d, 'free', 'the design names no free, rom_free or tail')
    runs, cut, frames = [], [], 0
    for r in d.recs:
        c, m, n, e = d.cover(r)
        total = len(sim.recframes(r))
        frames += n
        runs.append((os.path.basename(r), c, sim.openstart(r)))
        if e or n < total - 1:
            cut.append('%s stopped at %d of %d %s' % (os.path.basename(r), n, total, e or ''))

    def used(c, p, k):
        return (c.ex[p:p + k] | c.rd[p:p + k] | c.wr[p:p + k]) > 0

    def judged(g):
        lo, hi, p = spans(g)
        k = hi - lo + 1
        if g == c_.TAIL and g not in c_.FREE and lo >= 0x4000 and any(used(c, p, k).any() for _, c, _ in runs) and written_first(runs, p, k):
            return False, g + ' free for the tail: the game writes it before it reads or runs it'
        q = np.nonzero(np.any([used(c, p, k) for _, c, _ in runs], axis=0))[0]
        if len(q):
            return True, g + ' USED %d bytes from %s (in %s)' % (len(q), hx(lo + int(q[0])), ', '.join(n for n, c, _ in runs if used(c, p, k).any()))
        if lo < 0x4000:
            return False, g + ' free'
        nz = max(int((m.mem[p:p + k] != 0).sum()) for _, _, m in runs)
        return False, g + ' free, ' + ('zeros at the start' if not nz else 'NOT zeros at the start (%d of %d)' % (nz, k))
    if not plant:
        designstep_holds.run(d, claim, runs)              # what lies there, and code that never ran
    if plant:                                            # a byte first used after frame 15,000, where a short survey stops
        _, c, m = runs[0]
        q = sim.Cov()
        sim.replay(d.recs[0], q, stop=min(15000, len(sim.recframes(d.recs[0])) // 2))
        late = np.nonzero(((c.rd | c.wr) > 0) & ((q.rd | q.wr) == 0) & (np.arange(sim.SIZE) < 0x20000))[0]
        p = int(late[0]) if len(late) else int(np.nonzero(c.wr[:0x20000])[0][0])
        g = ('bank%d:' % (p >> 14) if p >> 14 not in (5, 2) else '') + '%s-%s' % ((hx(sim.cpu(p)),) * 2)
        bad, t = judged(g)
        return planted(d, 'free', bad, '%s claimed free (%s) -> %s' % (g, 'first used late' if len(late) else 'used early too', t))
    bad, out = bool(cut), []
    for g in claim:
        b, t = judged(g)
        bad |= b
        out.append(t)
    if c_.TAIL and spans(c_.TAIL)[1] >= 0xC000:
        bad = True
        out.append(c_.TAIL + ' CANNOT hold the start-up tail: it must end below 0xC000')
    from . import pictables                              # a WARNING: pictures of moves no recording holds are never touched either
    m, claims = runs[0][2], [spans(g)[:2] + (g,) for g in claim if spans(g)[0] >= 0x4000]
    for b in sorted({p >> 14 for g in claim for p in [spans(g)[2]] if p < 0x20000 and p >> 14 not in (5, 2)} or {None}, key=str):
        view = bytes(m.view()) if b is None else bytes(m.view())[:0xC000] + bytes(m.mem[b << 14:(b + 1) << 14])
        here = [(lo, hi) for lo, hi, g in claims if lo < 0xC000 or b is None or spans(g)[2] >> 14 == b]
        out += [x for x in ('WARNING ' + w for w in pictables.warn(view, here)) if x not in out]
    for line in saved(c_, runs[0][2]):
        bad = True
        out.append(line)
    low = [a for g in claim for lo, hi, _ in (spans(g),) if hi < 0x4000 for a in range(lo, hi + 1)]
    if low and rom48.paged_as_48k(runs[0][2]):          # a 128K recording of a 48K game: ask a 48K run too
        for line in rom48.hits(rom48.reads(runs[0][2]), low, 'free ROM byte'):
            bad = True
            out.append(line)
    if back:
        out.append(back[1])
    return d.say(False if bad or back and back[0] is False else back[0] if back else True, 'free', '; '.join(out) + ' | %d frames of %d recording(s): %s' % (frames, len(runs), ', '.join(n for n, _, _ in runs))
                 + (' | NOT WHOLE: ' + '; '.join(cut) if cut else ''))


def written_first(runs, p, k):
    """No byte of the place is read or run in any recording before the game has written it: the start-up tail, which runs once
    before the game, may lie there."""
    return not any(c.early[p:p + k].any() for _, c, _ in runs)


def written_first_check():
    """Planted: a place written and then read passes, one read first does not. -> list of failures"""
    bad = []
    for first, want in ((0x32, True), (0x3A, False)):    # LD (nn),A or LD A,(nn) first, then the other
        m, c = sim.M(bytearray(sim.SIZE), [0] * 29, 0, False), sim.Cov()
        m.poke(0x8000, first, 0x00, 0xB0, first ^ 0x08, 0x00, 0xB0, 0x18, 0xFE)
        m.R[sim.PC] = 0x8000
        m.runT(60, c)
        if written_first([('', c, m)], m.ph(0xB000), 1) != want:
            bad.append('free: a tail place %s first is judged wrong' % ('written' if want else 'read'))
    return bad


def saved(c_, m):
    """Claims and hooked places inside a block the game loads or saves itself (saveblocks.py): a recording that never loads shows
    nothing. The start-up tail is not asked: it has run before anything can be loaded."""
    if len(str(c_.data.get('save_blocks', '')).split()) >= 4:       # looked at by hand, with a reason
        return []
    found = saveblocks.saved(saveblocks.blocks(bytes(0x4000) + bytes(m.peek(a) for a in range(0x4000, 0x10000))))
    ranges = [spans(g)[:2] + ('free',) for g in c_.FREE if g != c_.TAIL] + [(int(a), int(a) + 2, 'the hook at') for a in c_.HOOKS]
    return saveblocks.overlaps(found, ranges)[:8] if found else []


def step_rough(d, plant):
    """The step speed on the busiest passes alone: a minute, for a design at its start"""
    from . import designstep_speed
    designstep_speed.run(d, plant, rough=True)


def step_find(d, plant, least=60):
    """Unused stretches of 60 bytes and more: over the recordings and 20 runs with random keys."""
    use = np.zeros(sim.SIZE, bool)
    for r in d.recs:
        c, m, _, _ = d.cover(r)
        use |= (c.ex | c.rd | c.wr) > 0
        for i, s in enumerate(states(r, RANDOM[0])):
            q, rnd, h = sim.Cov(), random.Random(i), [[], 0]

            def keys(f, rnd=rnd, h=h):
                if h[1] <= 0:
                    h[:] = [rnd.choice(d.conf.KEYS + [[], ['SPACE']]), rnd.randint(4, 40)]
                h[1] -= 1
                return h[0]
            sim.play(s, RANDOM[1], (), None, keys=keys, c=q)
            use |= (q.ex | q.rd | q.wr) > 0
    m = sim.openstart(d.recs[0])
    out, p = [], 0
    skip = () if m.is128 else (1, 3, 4, 6, 7, 9)
    while p < sim.SIZE:
        e = p
        while e < sim.SIZE and not use[e] and e >> 14 == p >> 14:
            e += 1
        if e - p >= least and p >> 14 not in skip:
            out.append('%s%s-%s %d%s' % ('' if not m.is128 or p >> 14 in (2, 5, 8, 9) else 'bank%d:' % (p >> 14), hx(sim.cpu(p)), hx(sim.cpu(e - 1)), e - p,
                                         '' if p >= 0x20000 else ' zeros' if not m.mem[p:e].any() else ' NOT zeros'))
        p = max(e, p + 1)
    d.detail('find', out)
    return d.say(True, 'find', '%d places: ' % len(out) + ', '.join(out[:40]))


def step_rom(d, plant):
    """Every ROM read and every entry into the ROM the recordings show is declared in rom_ok."""
    def ok_at(a):
        for q in d.conf.ROM_OK:
            lo, _, hi = q.partition('-') if isinstance(q, str) else (hex(q), '', '')
            if int(lo, 16) <= a <= int(hi or lo, 16):
                return True
        return False
    said = {num(a): v for a, v in d.conf.data.get('rom_writes', {}).items()}
    if plant:
        a = next((lo for lo, hi, _ in map(spans, d.conf.FREE) if hi - lo >= 3 and lo >= 0x4000), 0x5B00)
        m, c = sim.openstart(d.recs[0]), sim.Cov()
        m.poke(a, 0x3A, 0x05, 0x00, 0x32, 0x07, 0x00, 0xC9)      # LD A,(5) / LD (7),A / RET
        m.call(a, c, t=70000)
        seen = 5 in {o & 0x3FFF for o in c.rom_reads.get(a, ())} and c.rom_writes.get(a + 3) == {7}
        return planted(d, 'rom', seen and not ok_at(a) and a + 3 not in said, 'LD A,(0x0005) and LD (0x0007),A put at %s and called: the marks %s them' % (
            hx(a), 'have' if seen else 'LACK'))
    reads, entries, cut, frames, ran, is128 = collections.defaultdict(set), collections.defaultdict(set), [], 0, 0, False
    writes = collections.defaultdict(set)
    for r in d.recs:
        c, m, n, e = d.cover(r)
        total = len(sim.recframes(r))
        frames, is128, ran = frames + n, m.is128, ran | c.ex[0x20000:]
        for k, v in c.rom_reads.items():
            reads[k] |= v
        for k, v in c.rom_entries.items():
            entries[k] |= v
        for k, v in c.rom_writes.items():
            writes[k] |= v
        if e or n < total - 1:
            cut.append('%s stopped at %d of %d' % (os.path.basename(r), n, total))

    def name(o):
        return ('ROM%d ' % (o < 0x4000) if is128 else '') + hx(o & 0x3FFF)
    bad, out = [], []

    def row(what, text, a):
        out.append(text)
        d.detail('rom', what, text, '' if ok_at(a) else 'NOT DECLARED')
        if not ok_at(a):
            bad.append(text)
    for pc, v in sorted(reads.items()):
        row('READ', '%s reads %s..%s (%d bytes)' % (hx(pc), name(min(v)), name(max(v)), len(v)), pc)
    for o, v in sorted(entries.items()):
        a, w = o & 0x3FFF, sorted(v)
        row('RUN', '%s %s from %s' % ('interrupt at' if a in (0x38, 0x66) else 'runs', name(o), ','.join(map(hx, w[:4])) + (' +%d more' % (len(w) - 4) if len(w) > 4 else '')), a)
    for pc, v in sorted(writes.items()):                 # harmless on the original; on the Next they reach whatever RAM is paged in there
        out.append('%s WRITES to %s..%s (%d bytes): lost on the original, not in RAM the build pages in there' % (hx(pc), hx(min(v)), hx(max(v)), len(v)))
        d.detail('rom', out[-1], said.get(pc, 'NOT DECLARED in rom_writes'))
        if not str(said.get(pc, '')).strip():
            bad.append(out[-1])
    q = np.nonzero(ran)[0]
    if len(q):
        d.detail('rom', 'ROM bytes run: %d, %s..%s' % (len(q), name(int(q[0])), name(int(q[-1]))))
    if cut:
        bad.append('NOT WHOLE: ' + '; '.join(cut))
    return d.say(not bad, 'rom', '%d frames: %s' % (frames, 'no ROM read, run or written' if not out and not bad else ('all declared: ' if not bad else '%d of %d not declared (rom_ok; writes: rom_writes): ' % (
        len(bad), len(out))) + short(bad or out, 14)))


def turning(d):
    """The pictures called "mirrored" at every draw of theirs: the dots of the start of the recording or their exact left-right mirror
    -> (uses as loaded, uses turned, [what else])"""
    c_, count, wrong = d.conf, collections.Counter(), {}
    for r in d.recs:
        m0, first = sim.openstart(r), {}

        def hit(n, m, r=r, m0=m0, first=first):
            for q in c_.draw_at.get(m.reg('pc'), ()):
                a = q.picture(m) if q.when(m) else None
                f = c_.by_picture.get(a)
                if f is None or not f.mirrored:
                    continue
                if a not in first:
                    first[a] = np.stack(f.decode(f.view(m0), a)).astype(np.uint8)
                now = np.stack(f.decode(f.view(m), a)).astype(np.uint8)
                how = 'same' if np.array_equal(now, first[a]) else 'turned' if np.array_equal(now, first[a][:, :, ::-1]) else 'other'
                count[how] += 1
                if how == 'other':
                    wrong.setdefault(a, 'picture %04X drawn at frame %d of %s is neither as loaded nor its mirror' % (a, n, os.path.basename(r)))
        e = sim.walk(r, sorted(c_.draw_at), hit)[2]
        if e:
            wrong[r] = '%s not replayed to its end: %s' % (os.path.basename(r), e)
    return count['same'], count['turned'], list(wrong.values())


def whole_again(d, at, places):
    """`repaired`: whenever the game reaches `at`, the bytes it damages and puts back are the start's -> (passes, [what else])"""
    passes, wrong, places = 0, [], np.array(sorted(places))
    for r in d.recs:
        first = sim.openstart(r).mem[places].copy()

        def hit(n, m, r=r, first=first):
            nonlocal passes
            passes += 1
            off = np.nonzero(m.mem[places] != first)[0]
            if len(off):
                wrong.append('%d repaired byte(s) not as at the start when %s is reached, e.g. %04X at frame %d of %s' % (
                    len(off), hx(at), sim.cpu(int(places[off[0]])), n, os.path.basename(r)))
            return bool(len(off))
        e = sim.walk(r, [at], hit)[2]
        if e:
            wrong.append('%s not replayed to its end: %s' % (os.path.basename(r), e))
    return passes, wrong


def loads(d):
    """`loaded`: between two draws the bytes of a range change only when the value of its `level` changes too -> (changes seen, [refutations],
    [ranges whose level had one value in every recording])"""
    seen, wrong, levels = 0, [], {}
    for r in d.recs:
        was = {}

        def hit(n, m, r=r, was=was):
            nonlocal seen
            for g, level in d.conf.LOADED:
                lo, hi, p = spans(g)
                now = level(m), m.mem[p:p + hi - lo + 1].tobytes()
                levels.setdefault(g, set()).add(now[0])
                old = was.get(g, now)
                was[g] = now
                seen += now[1] != old[1]
                if now[1] != old[1] and now[0] == old[0]:
                    wrong.append('%s called loaded once per level, but changed before frame %d of %s with the level still %d' % (g, n, os.path.basename(r), now[0]))
        e = sim.walk(r, sorted(d.conf.draw_at), hit)[2]
        if e:
            wrong.append('%s not replayed to its end: %s' % (os.path.basename(r), e))
    return seen, wrong, [g for g, v in levels.items() if len(v) == 1]


def unread(d):
    """The listed pictures no recording read a byte of: shown in identity.png only -> [address]"""
    covers = [d.cover(r)[0] for r in d.recs]
    return [a for b, a, w, h, n in listed(d) if not any(c.rd[place(b, a):place(b, a) + w * h * n].any() for c in covers)]


def step_constant(d, plant):
    """Picture memory, the bytes under the hooks and the tables of `constant` never change their value; grouped by who writes."""
    c_, watched, turned = d.conf, [], ()
    for g in c_.PICTURE_MEMORY:
        lo, hi, p = spans(g)
        watched.append((p, hi - lo + 1, lo, g))
    if not watched:
        turned = {a for f in getattr(c_, 'figures', ()) if f.mirrored for a in f.at}
        watched = [(place(b, a), w * h * n, a, 'picture %04X' % a) for b, a, w, h, n in listed(d) if a not in turned]
    pictures = bool(watched or turned)
    for g in [('bank%d:' % a.bank if hasattr(a, 'bank') else '') + '0x%04X-0x%04X' % (a, a + 2) for a in c_.HOOKS] + c_.CONSTANT:
        lo, hi, p = spans(g)
        watched.append((p, hi - lo + 1, lo, 'site/table ' + g))
    if not watched and not turned:
        return cannot(d, 'constant', 'the design has no picture_memory, figures, hooks or constant')
    changes, writer = np.zeros(sim.SIZE, np.int64), {}
    for r in d.recs:
        c, _, n, e = d.cover(r)
        nch = np.array(c.nch)
        changes += nch
        writer.update((p, c.wpc[p]) for p in np.nonzero(nch)[0].tolist())
        if e or n < len(sim.recframes(r)) - 1:
            return cannot(d, 'constant', '%s not replayed to its end' % os.path.basename(r))
    if plant:
        p = int(np.argmax(changes[:0x20000]))
        watched = [(p, 1, sim.cpu(p), 'the most changed byte')]
    loaded = {q for g, _ in c_.LOADED for lo, hi, p in [spans(g)] for q in range(p, p + hi - lo + 1)}
    by = {}                                              # by writer: one stray byte of a plotter is not lost among a loader's thousands
    for p, k, a, name in watched:
        for i in np.nonzero(changes[p:p + k])[0].tolist():
            if plant or p + i not in loaded:
                by.setdefault(writer[p + i], {}).setdefault(p + i, (a + i, name))
    put_back = by.pop(c_.REPAIRED[0], None) if c_.REPAIRED and not plant else None
    bad = ['written from %s: %d byte(s), e.g. %04X in %s' % (hx(w), len(v), *min(v.values())) for w, v in sorted(by.items(), key=lambda q: len(q[1]))]
    if plant:
        return planted(d, 'constant', bad, '; '.join(bad))
    if turned:
        uses, turns, wrong = turning(d)
        bad += wrong
        note = '; %d pictures the game turns in place: %d uses as loaded, %d turned' % (len(turned), uses, turns)
        if not wrong and not turns:
            return cannot(d, 'constant', 'no picture called "mirrored" was drawn turned in the recording')
    else:
        note = ''
    if c_.REPAIRED:
        passes, wrong = whole_again(d, c_.REPAIRED[1], put_back) if put_back else (0, [])
        bad += wrong
        note += '; %d bytes damaged and put back by %s, as at the start at all %d passes of %s' % (len(put_back or ()), hx(c_.REPAIRED[0]), passes, hx(c_.REPAIRED[1]))
        if not bad and not passes:
            return cannot(d, 'constant', 'the repair declared by "repaired" was never seen: %d bytes, %d passes' % (len(put_back or ()), passes))
    if c_.LOADED:
        n, wrong, single = loads(d)
        bad += wrong
        note += '; %d loaded ranges, %d changes, each with a new level' % (len(c_.LOADED), n) if not wrong else ''
    never = unread(d) if pictures and not c_.PICTURE_MEMORY else []
    if never:
        d.detail('constant', 'never read in a recording: ' + ' '.join('%04X' % a for a in never))
        note += '; %d pictures no recording draws (%s): only a look at identity.png tells them right' % (len(never), short(['%04X' % a for a in never], 6))
    d.detail('constant', *bad)
    if c_.LOADED and not bad and single:
        return cannot(d, 'constant', 'the recording stays on one level, and %s is loaded for each: patterns made once are proven for this level only. A '
                      'recording that changes level, or each level\'s data put there and drawn%s' % (', '.join(single), note))
    if not bad and not pictures:
        return cannot(d, 'constant', 'only the hook sites watched (%d ranges, unchanged): no picture_memory or figures' % len(watched))
    return d.say(not bad, 'constant', '%d ranges, %d bytes, %d recording(s)' % (len(watched), sum(q[1] for q in watched), len(d.recs))
                 + (': ' + short(bad, 6) if bad else ': no byte changes its value') + note)


# --- the lists of the design ----------------------------------------------------------------------------------------------------------
def step_names(d, plant):
    """No planned site name begins another one (all pairs, the rule of nexclash/sitetable.py)."""
    from .sitetable import name_clash
    s = list(d.conf.SITES)
    if not s:
        return cannot(d, 'names', 'the design has no sites')

    def clashes(names):
        out = set()
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                if a.lower() == b.lower() or name_clash([a, b]):
                    out.add('%s / %s' % (a, b))
        return sorted(out)
    c = clashes(s)
    if plant:
        more = clashes(s + [s[0] + '.b'])
        return planted(d, 'names', len(more) > len(c), 'added %s.b -> %s' % (s[0], more[:2]))
    return d.say(not c, 'names', '%d names, %d clashes' % (len(s), len(c)) + (': ' + '; '.join(c) if c else ''))


def listed(d):
    return list(d.conf.pics()) if hasattr(d.conf, 'pics') else list(d.conf.PICS)


def long_ones(d):
    """{address: lines} of the listed pictures a draw takes more lines from than the design's entry has (strips of many lengths under one entry)"""
    if not d.conf.draw_at or not any(getattr(q, 'lines', None) for v in d.conf.draw_at.values() for q in v):
        return {}
    v = drawn_values(d)
    return {a: v[a][3] for _, a, _, h, _ in listed(d) if a in v and v[a][3] > h}


def beside(d, L, mem, drawn=None):
    """{(bank, address): (width, lines, planes, why, the listed picture it was found by)}: pictures next to the listed ones, in memory and in
    tables of pointers. drawn: {address: lines the draws take}: a picture is as long as the longer of the two"""
    have, cover, cand, drawn = {(b, a) for b, a, *_ in L}, np.zeros(len(mem), bool), {}, drawn or {}
    for b, a, w, h, n in L:
        cover[place(b, a):place(b, a) + w * max(h, drawn.get(a, 0)) * n] = True

    def take(b, a, w, h, n, why, by):
        s = w * h * n
        if (b, a) in have or a < 0x4000 or a + s > 0x10000 or a in d.conf.NOT_PICTURES:
            return
        p = place(b, a)
        if cover[p:p + s].mean() < .5 and len(set(mem[p:p + s].tolist())) > 2:
            cand.setdefault((b, a), (w, h, n, why, by))
    for b, a, w, h, n in L:
        take(b, a - w * h * n, w, h, n, 'before %04X' % a, a)
        take(b, a + w * max(h, drawn.get(a, 0)) * n, w, h, n, 'after %04X' % a, a)
    addr = {a: (b, w, h, n) for b, a, w, h, n in L}
    for bank in range(8):                                # three listed addresses at an even spacing: the entries beside them
        m = mem[bank * 0x4000:(bank + 1) * 0x4000].astype(int)
        if not m.any():
            continue
        word = m[:-1] | m[1:] << 8
        at = np.nonzero(np.isin(word, list(addr)))[0].tolist()
        S = set(at)
        for step in range(2, 9):
            for i in at:
                if i - step in S:
                    continue
                run = [i]
                while run[-1] + step in S:
                    run.append(run[-1] + step)
                if len({word[k] for k in run}) < 3:
                    continue
                for k in (run[0] - step, run[-1] + step):
                    if 0 <= k < len(word) and min(addr) - 512 <= word[k] <= max(addr) + 512:
                        b, w, h, n = addr[word[run[0]]]
                        take(b, int(word[k]), w, h, n, 'table at %04X step %d' % (sim.cpu(bank * 0x4000) + k, step), int(word[run[0]]))
    return cand


PAPER, BODY, LIT, ASKED = (0, 90, 140), (0, 0, 0), (240, 240, 240), (255, 220, 0)       # neighbours.png: nothing, black of a picture, lit, the frame


def as_shown(f, view, a, lines=None):
    """A picture in its format as the game shows it, the scenery it leaves in blue -> dots x dots x RGB"""
    if lines and lines != f.h:
        f = copy.copy(f)
        f.h, f.size = lines, f.w * lines * len(f.planes)
    ink, body = f.decode(view, a)
    out = np.zeros(ink.shape + (3,), np.uint8)
    out[:] = PAPER
    out[body] = BODY
    out[ink == 1] = LIT
    return out


def together(d, wanted):
    """{listed picture: (the whole figure of the first frame a draw shows it in, put together from that pass's draws of its kind, box of the picture
    in it)}: a game that builds a figure from strips shows nothing in one strip"""
    v, out, todo = drawn_values(d), {}, collections.defaultdict(set)
    for a in wanted:
        if a in v and a in d.conf.by_picture:
            todo[v[a][4][0]].add(a)
    split = {num(d.conf.data['loop'])} if 'loop' in d.conf.data else set(d.conf.window.start) if d.conf.window else set()
    for r, left in todo.items():
        rows, end = [], max(v[a][4][1] for a in left) + 200

        def done(rows=rows, left=left):
            for a in [q[0] for q in rows if q[0] in left]:
                x, y, p, kind = next(q[1:] for q in rows if q[0] == a)
                box, used = [x, y, x + p.shape[1], y + p.shape[0]], []
                more = [q for q in rows if q[4] == kind]
                while True:                              # what touches it, and what touches that
                    new = [q for q in more if q[1] <= box[2] and q[1] + q[3].shape[1] >= box[0] and q[2] <= box[3] and q[2] + q[3].shape[0] >= box[1]]
                    if not new:
                        break
                    more = [q for q in more if not any(q is z for z in new)]
                    used += new
                    box = [min(q[1] for q in used), min(q[2] for q in used), max(q[1] + q[3].shape[1] for q in used), max(q[2] + q[3].shape[0] for q in used)]
                if box[2] - box[0] > 256 or box[3] - box[1] > 192:
                    continue
                left.discard(a)
                P = np.zeros((box[3] - box[1], box[2] - box[0], 3), np.uint8)
                P[:] = PAPER
                for q in rows:
                    if any(q is z for z in used):
                        c = q[3]
                        z = P[q[2] - box[1]:q[2] - box[1] + c.shape[0], q[1] - box[0]:q[1] - box[0] + c.shape[1]]
                        z[(c != PAPER).any(2)] = c[(c != PAPER).any(2)]
                out[a] = P, (x - box[0], y - box[1], p.shape[1], p.shape[0])
            rows.clear()
            return not left

        def hit(n, m, rows=rows, at=[0]):                # noqa: B006 - the frame of the pass so far
            pc = m.reg('pc')
            if (pc in split or not split and n != at[0]) and rows and done():
                return True
            at[0] = n
            for q in d.conf.draw_at.get(pc, ()):
                if q.when(m):
                    a = q.picture(m)
                    f = d.conf.by_picture.get(a)
                    if f is not None and len(rows) < 500:
                        f = f.turned() if q.mirror(m) else f
                        rows.append((a, q.x(m), q.y(m), as_shown(f, f.view(m), a, min(192, max(1, q.lines(m))) if getattr(q, 'lines', None) else None), f.kind))
            return False
        sim.walk(r, set(d.conf.draw_at) | split, hit, last=end)
        done()
    return out


def framed(P, box, scale, where=ASKED):
    """The picture enlarged, a frame round the box"""
    x, y, w, h = box
    M = np.pad(np.kron(P, np.ones((scale, scale, 1), np.uint8)), ((2, 2), (2, 2), (0, 0)), constant_values=60)
    x0, y0, x1, y1 = x * scale, y * scale, (x + w) * scale + 3, (y + h) * scale + 3
    M[[y0, y1], x0:x1 + 1] = where
    M[y0:y1 + 1, [x0, x1]] = where
    return M


def neighbour_sheets(d, cand, mem, lengths):
    """neighbours.png, neighbours_2.png ..: for each spot, at the left the listed picture it was found by, in the whole figure the game makes with it,
    at the right the memory from that picture to the spot in the same format, the spot framed -> how many sheets"""
    try:
        whole = together(d, {q[4] for q in cand.values()}) if d.conf.draw_at else {}
    except (KeyError, IndexError, ValueError, TypeError) as e:
        whole = {}
        d.detail('neighbours', 'no whole figures: %s: %s' % (type(e).__name__, e))
    ims, labels = [], []
    for (b, a), (w, h, n, why, by) in sorted(cand.items(), key=lambda q: (q[0][0] or 0, q[0][1])):
        f, k, s = d.conf.by_picture.get(by), place(b, a), w * n
        if f is None or getattr(f, 'planes', None) is None or f.mask_at is not None:       # a model's own pictures: its bytes as rows
            q = min(w, 8) if h * n == 1 else w
            v = mem[k:k + w * h * n]
            bits = np.unpackbits(v[:len(v) // q * q].reshape(-1, q), axis=1)
            P, box = np.where(bits[..., None] == 1, np.uint8(LIT), np.uint8(BODY)), (0, 0, q * 8, len(bits))
        else:
            view = np.zeros(65536, np.uint8)
            view[a:a + w * h * n] = mem[k:k + w * h * n]
            P, box = as_shown(f, view, a), (0, 0, w * 8, h)
            size = max(f.h, lengths.get(by, 0))
            if f.order == 'down' and f.by != 'block' and by < a <= by + (size + 40) * s and (a - by) % s == 0:       # one run of lines: shown as one
                top = (a - by) // s
                view[by:a + h * s] = mem[place(b, by):k + h * s]
                P, box = as_shown(f, view, by, top + h), (0, top, w * 8, h)
        M = framed(P, box, 3)
        if by in whole:
            Z = framed(*whole[by], 3, (0, 200, 0))
            high = max(len(M), len(Z))
            M, Z = (np.pad(q, ((0, high - len(q)), (0, 0), (0, 0)), constant_values=60) for q in (M, Z))
            M = np.concatenate([Z, np.full((high, 6, 3), 60, np.uint8), M], axis=1)
        ims.append(Image.fromarray(M))
        labels.append(('' if b is None else 'bank%d:' % b) + '%04X %s' % (a, why.split(' step')[0].replace('table at', 'tab')))
    each = 48
    for i in range(0, len(ims), each):
        d.sheet(ims[i:i + each], 8, 'neighbours%s.png' % ('' if not i else '_%d' % (i // each + 1)), labels[i:i + each], least=100)
    return (len(ims) + each - 1) // each


def drawn(d):
    """{place: {picture: first frame}} of every draw over the recordings, or None"""
    P, seen = d.conf.PICTURE_PLACES, collections.defaultdict(dict)
    for r in d.recs:
        def hit(n, m, r=r):
            q = P[m.reg('pc')](m)
            if q:
                seen[q[0]].setdefault(q[1], '%s frame %d' % (os.path.basename(r), n))
        if sim.walk(r, list(P), hit)[2]:
            return None
    return seen


def step_neighbours(d, plant):
    """No unlisted picture beside the listed ones or in their tables; with `place` in draws, every picture drawn is a listed one."""
    L, P = listed(d), getattr(d.conf, 'PICTURE_PLACES', None)
    if not L:
        return cannot(d, 'neighbours', 'the design has no figures')
    mem = sim.openstart(d.recs[0]).mem[:0x20000].copy()
    if plant:
        gone = a_drawn_listed(d) if d.conf.draw_at else None
        if gone is not None:
            f, u = unlisted_drawn(d, {a for _, a, *_ in L} - {gone})
            found = any(x.startswith('%04X is drawn' % gone) for x in f + u)
            return planted(d, 'neighbours', found, 'drawn picture %04X taken off the list -> %s' % (gone, 'found again' if found else 'not found'))
        have = {(b, a) for b, a, *_ in L}
        v = next((q for q in sorted(L, key=lambda q: (q[0] or 0, q[1])) if (q[0], q[1] - q[2] * q[3] * q[4]) in have), None)
        if v is None:
            return cannot(d, 'neighbours', 'no two listed pictures stand side by side to plant with')
        found = v[:2] in beside(d, [q for q in L if q != v], mem)
        return planted(d, 'neighbours', found, 'picture %04X taken off the list -> %s' % (v[1], 'found again' if found else 'not found'))
    unlisted, note = [], ' (no draws: pictures the game puts in its tables in play are NOT checked)'
    if P:
        seen = drawn(d)
        if not seen:
            return cannot(d, 'neighbours', 'the replay of the draws gave no picture')
        have = {a for _, a, *_ in L}
        for where, v in sorted(seen.items(), key=str):
            d.detail('neighbours', 'PLACE', where, [('%04X' % a, f) for a, f in v.items()])
            unlisted += ['%04X via %04X (%s)%s' % (a, where, f, ', place also held other pictures' if len(v) > 1 else '') for a, f in v.items() if a not in have]
        note = '; %d places, %d (place, picture) pairs' % (len(seen), sum(map(len, seen.values()))) + (', NOT LISTED: ' + short(unlisted, 5) if unlisted else ', all listed')
    unsure = []
    if d.conf.draw_at:
        faults, unsure = unlisted_drawn(d)
        said = {x[:4] for x in unlisted}
        more = [x for x in faults if x[:4] not in said]
        unlisted += more
        if not P:
            note = '; every picture a draw gave is listed' if not more and not unsure else ''
        if more:
            note += ', NOT LISTED: ' + short(more, 4)
    lengths = long_ones(d)
    cand, labels = beside(d, L, mem, lengths), []
    if lengths:
        without = len(beside(d, L, mem))
        d.detail('neighbours', '%d pictures are drawn with more lines than their entry has; %d spots left out: they lie in them' % (len(lengths), without - len(cand)))
        note += '; %d spots inside pictures drawn with more lines than their entry has are not asked about' % max(0, without - len(cand))
    for (b, a), (w, h, n, why, by) in sorted(cand.items(), key=lambda q: (q[0][0] or 0, q[0][1])):
        labels.append(('' if b is None else 'bank%d:' % b) + '%04X' % a)
        d.detail('neighbours', labels[-1], w, h, n, why)
    sheets = neighbour_sheets(d, cand, mem, lengths) if cand else 0
    if unsure and not cand and not unlisted:
        return cannot(d, 'neighbours', 'the model\'s draws give values that are no listed picture: ' + short(unsure, 3))
    return d.say(not cand and not unlisted, 'neighbours', '%d listed pictures; %d unlisted beside them%s' % (
        len(L), len(cand), ': ' + ' '.join(labels[:12]) + ' -> LOOK at %s (the spot framed; beside it the figure of the listed picture); add them or name them in not_pictures' % ('neighbours.png' if sheets < 2 else 'neighbours.png to neighbours_%d.png' % sheets) if cand else ' in memory or pointer tables') + note)


# --- the screen's sides, screen changes ----------------------------------------------------------------------------------------------
SIDES = {'x248': 'x 248-255', 'over': 'over the right edge (wraps)', 'left': 'over the left edge', 'hidden': 'ink = paper in all its cells'}


def side(x, w, first, end):
    return (['x248'] if 248 <= x <= 255 else []) + (['left'] if x < first else ['over'] if x + w > end else [])


def hidden(attr, x, y, w, h):
    c = [(r, k) for r in range(max(y, 0) // 8, (min(y + h, 192) - 1) // 8 + 1) for k in range(x // 8, (x + w - 1) // 8 + 1) if 0 <= k < 32]
    return bool(c) and all(attr[r * 32 + k] & 7 == attr[r * 32 + k] >> 3 & 7 for r, k in c)


def step_edges(d, plant):
    """Figures at the sides of the screen, and figures the original hides (ink = paper), are in the design's `edges`."""
    c_, P = d.conf, d.conf.PLOTS
    if plant:
        a = np.zeros(768, np.uint8) + 0x47
        a[[0, 1, 32, 33]] = 0x12
        ok = side(250, 16, 0, 256) == ['x248', 'over'] and side(-3, 8, 0, 256) == ['left'] and hidden(a, 0, 0, 16, 16) and not hidden(a, 8, 0, 16, 16)
        return planted(d, 'edges', ok, 'a figure at x 250, one at x -3, one on ink = paper cells, one half on them')
    if not P:
        return cannot(d, 'edges', 'the design has no draws')
    seen, first, pics, total = collections.Counter(), {}, {}, [0]
    for r in d.recs:
        cur = []

        def hit(n, m, cur=cur):
            q = P[m.reg('pc')](m)
            if q:
                cur.append(q)
                total[0] += 1

        def each(n, m, cur=cur, r=r):
            at = m.scr()[6144:]
            for x, y, w, h in cur:
                for k in side(x, w, c_.EDGE_L, c_.EDGE_W) + (['hidden'] if hidden(at, x, y, w, h) else []):
                    seen[k] += 1
                    if k not in first:
                        first[k], pics[k] = '%s frame %d x %d y %d' % (os.path.basename(r), n, x, y), d.img(m.scr())
            cur.clear()
        e = sim.walk(r, list(P), hit, each=each)[2]
        if e:
            return cannot(d, 'edges', '%s: %s' % (os.path.basename(r), e))
    d.sheet(list(pics.values()), 4, 'edges.png', [SIDES[k] for k in pics])
    if not total[0]:
        return cannot(d, 'edges', 'no draw ran at the addresses of draws')
    text = '; '.join('%s: %d (first %s)%s' % (SIDES[k], seen[k], first[k], ' handled: ' + c_.EDGES[k] if k in c_.EDGES else ' NOT IN THE DESIGN') for k in SIDES if seen[k])
    d.detail('edges', total[0], dict(seen), first)
    wrong = ['%s: "%s"' % (SIDES[k], why) for k, why in c_.EDGES_NEVER.items() if seen[k]]
    if wrong:
        return d.say(False, 'edges', '%d draws; declared not to occur but seen: %s. %s -> edges.png' % (total[0], '; '.join(wrong), text))
    text += ''.join('; %s: declared not to occur, never seen: %s' % (SIDES[k], why) for k, why in c_.EDGES_NEVER.items())
    text = text.lstrip('; ')
    never = [SIDES[k] for k in SIDES if not seen[k] and k not in c_.EDGES and k not in c_.EDGES_NEVER]
    idle = [SIDES[k] for k in c_.EDGES if not seen[k]]
    if any(k not in c_.EDGES for k in seen):
        return d.say(False, 'edges', '%d draws; %s -> edges.png' % (total[0], text))
    if never:
        return cannot(d, 'edges', '%d draws; never seen in the recording and not in the design: %s. %s' % (total[0], ', '.join(never), text))
    if idle:
        return cannot(d, 'edges', 'declared but never seen, so not tested: %s. %s' % (', '.join(idle), text))
    return d.say(True, 'edges', '%d draws; %s (the handling is declared, not tested here)' % (total[0], text))


def step_changes(d, plant):
    """Pictures of each kind of large screen change (1,500 bytes and more in one run of frames, by the routine that writes them), to be looked at."""
    kinds = {}
    for r in d.recs:
        c, prev, live = sim.Cov(), [None], {}

        def close(g, live=live, r=r):
            e = live.pop(g)
            if e['bytes'] < 1500:                        # a figure or a digit
                return
            k, im = kinds.setdefault(g, {'n': 0, 'all': collections.Counter(), 'ex': []}), e['im']
            k['n'] += 1
            k['all'] += e['pc']
            if len(k['ex']) < 2:
                k['ex'].append((os.path.basename(r), e['start'], e['last'] - e['start'] + 1, [im[len(im) // 4], im[len(im) // 2], im[3 * len(im) // 4], im[-1]]))

        def each(n, m, c=c, prev=prev, live=live, close=close):
            s = m.scr().copy()
            q = np.nonzero(s != prev[0])[0] if prev[0] is not None else []
            if len(q) >= 64:
                bank = 7 if m.out7ffd & 8 else 5
                w = np.array([c.wpc[bank * 0x4000 + i] for i in q.tolist()])
                for g in np.unique(w >> 7).tolist():     # each routine has its own run of frames: a slow wipe is not lost in the play
                    v = w[w >> 7 == g]
                    if len(v) < 64:
                        continue
                    e = live.setdefault(g, {'start': n, 'pc': collections.Counter(), 'im': [], 'last': n, 'bytes': 0})
                    e['pc'].update(v.tolist())
                    e['last'] = n
                    e['bytes'] += len(v)
                    e['im'][199 if len(e['im']) >= 200 else len(e['im']):] = [s]
            if prev[0] is not None:
                for g in [g for g, e in live.items() if n - e['last'] > 4]:
                    close(g)
            prev[0] = s
        _, _, n, e = sim.replay(r, c, each=each)
        for g in list(live):
            close(g)
        if e:
            return cannot(d, 'changes', '%s: %s' % (os.path.basename(r), e))
    if not kinds:
        return cannot(d, 'changes', 'no large screen change in the recordings')
    kinds = {k['all'].most_common(1)[0][0]: k for k in kinds.values()}
    order, ims, labels = sorted(kinds, key=lambda k: -kinds[k]['n']), [], []
    for key in order:
        for _, start, length, shots in kinds[key]['ex']:
            for i, s in enumerate(shots):
                ims.append(d.img(s))
                labels.append('%04X frame %d+%d %d/4' % (key, start, length, i + 1))
        d.detail('changes', hx(key), kinds[key]['n'], [hx(p) for p, _ in kinds[key]['all'].most_common(6)], [q[:3] for q in kinds[key]['ex']])
    d.sheet(ims, 4, 'changes.png', labels)
    said = {k: v for k in order for a, v in d.conf.CHANGES.items() if a >> 7 == k >> 7}
    if plant and said:
        said.pop(next(iter(said)))
    todo = [k for k in order if k not in said]
    if plant:
        return planted(d, 'changes', todo, '%s -> %d kinds not looked at' % ('one declaration taken away' if d.conf.CHANGES else 'nothing declared', len(todo)))
    text = ', '.join('%s x%d%s' % (hx(k), kinds[k]['n'], ' "%s"' % said[k] if k in said else '') for k in order)
    if todo:
        return cannot(d, 'changes', '%d kinds of screen change, %d not yet looked at: LOOK at changes.png and say in "changes" what each does: %s' % (len(kinds), len(todo), text))
    return d.say(True, 'changes', '%d kinds, each declared by the design (the program does not judge the pictures): %s' % (len(kinds), text))


# --- registers and time ---------------------------------------------------------------------------------------------------------------
SPLIT = {p: list(q) for p, q in sim.PAIRS.items()}
FLAGS = {'cf': 1, 'nf': 2, 'pf': 4, 'hf': 16, 'zf': 64, 'sf': 128}
ALL = 'a f b c d e h l ixh ixl iyh iyl ^a ^f ^b ^c ^d ^e ^h ^l'.split()


def exits_run(d, r, exits, calls, claim, plain, always, loose=(), box=None):
    """One replay with the claimed registers changed behind every hook place and the displaced CALLs made to return elsewhere
    -> (records, first difference from the plain run, [CALL runs, returns through the other address], {place: passes}, error)
    loose: addresses not compared; box: {'at': i, 'c': Cov or None} ends the run at record i and keeps the memory there in box['v'], and in
    box['put'] which addresses a PUSH wrote last."""
    out, diff, count, passes, banks = [], [None], [0, 0], {}, d.banks
    keep, tramp = [x for x in ALL if x not in always], {0x3F00 + k: a for k, a in enumerate(calls)}
    other, targets = {a: t for t, a in tramp.items()}, set(calls.values())

    def record(rec):
        i = len(out)
        out.append(rec)
        if plain is None or diff[0] is not None or i < len(plain) and plain[i] == rec:
            return False
        q = plain[i] if i < len(plain) else None
        diff[0] = 'frame %d at %s: %s' % (rec[0], hx(rec[1]) if rec[1] else 'frame end', 'nothing in the plain run' if q is None else
                                          ' '.join(n for n, x, y in zip(('frame', 'place', 'memory', 'registers'), q, rec) if x != y))
        return True

    def hit(n, m):
        pc = m.reg('pc')
        if pc in tramp:
            pc = tramp[pc] + 3
            m.reg('pc', pc)
            count[1] += 1
        if pc in targets:
            sp = m.reg('sp')
            back = m.peekw(sp) - 3
            count[0] += back in calls
            if claim is not None and back in calls:
                m.poke(sp, other[back] & 255, other[back] >> 8)
        if pc in exits or pc - 3 in calls:
            sp, v = m.reg('sp'), m.view()
            v[(sp - np.arange(1, 257)) & 0xFFFF] = 0     # the dead stack
            if box is not None and len(out) == box['at']:
                w = box['c'].wpc if box['c'] else None
                box['v'], box['put'] = v, w and (lambda a: m.peek(w[m.ph(a)]) in PUSHES or m.peekw(w[m.ph(a)]) in (0xE5DD, 0xE5FD))
                return True
            v[list(loose)] = 0
            if record((n, pc, zlib.crc32(v[0x4000:]), tuple(m.reg(x) for x in keep) + (sp,))):
                return True
            passes[pc] = passes.get(pc, 0) + 1
            banks[pc][m.slots[3] >> 14] += 1
            for x in (claim or {}).get(pc, ()):
                if x in FLAGS:
                    m.reg('f', m.reg('f') ^ FLAGS[x])
                else:
                    m.reg(x, m.reg(x) ^ 0xD7 if x in ('f', '^f') else (m.reg(x) * 7 + 0x5B + passes[pc]) & 255)
        return False

    def each(n, m):
        return n % 2 == 0 and record((n, 0, zlib.crc32(m.scr()), ()))
    _, _, e = sim.walk(r, set(exits) | targets | set(tramp) | {a + 3 for a in calls}, hit, each=each, c=box and box['c'])
    if e and diff[0] is None:
        diff[0] = e
    if plain is not None and diff[0] is None and len(out) != len(plain):
        diff[0] = '%d records, plain %d' % (len(out), len(plain))
    return out, diff[0], count, passes, e


PUSHES, KEPT = (0xC5, 0xD5, 0xE5, 0xF5, 0xE3), 32         # opcodes that put a register on the stack; bytes of stack left out at most


def claimed(d, r, ex, always, claim=None):
    """The run with the claimed values changed against the plain one -> (first difference or None, {addresses left out}). A changed value
    that only lies where a PUSH put it is not read yet: that byte is left out (never the screen's) and the rest of the run decides."""
    loose = set()
    while True:
        flat = exits_run(d, r, ex, {}, None, None, always, loose)[0]
        out, df, *_ = exits_run(d, r, ex, {}, claim or ex, flat, always, loose)
        i = len(out) - 1
        if not df or not df.endswith(': memory') or i >= len(flat) or not out[i][1]:
            return df, loose
        a, b = {'at': i, 'c': None}, {'at': i, 'c': sim.Cov()}
        exits_run(d, r, ex, {}, None, None, always, box=a)
        exits_run(d, r, ex, {}, claim or ex, None, always, box=b)
        new = {q for q in np.nonzero(a['v'] != b['v'])[0].tolist() if q >= 0x4000} - loose
        if not new or min(new) < 0x5B00 or len(loose | new) > KEPT or not all(map(b['put'], new)):
            return df, loose
        loose |= new


def writer(d):
    """An instruction the recording runs early that writes memory by its registers (LDIR, LD (HL),A, LD (DE),A), or None"""
    c, m = sim.Cov(), sim.openstart(d.recs[0])
    sim.walk(d.recs[0], (), None, c, last=300)
    at = [a for a in range(0x5B00, 0xBFFE) if c.ex[m.ph(a)]]
    return next((a for op in ((0xED, 0xB0), (0x77,), (0x12,)) for a in at if tuple(m.peek(a + k) for k in range(len(op))) == op), None)


def step_exits(d, plant):
    """The registers and flags claimed unused behind a hook are unused, and a displaced CALL's routine does not use its return address: the
    recordings can prove a use, the code (nexclash/liveness.py) that there is none on any path."""
    c_, d.banks = d.conf, collections.defaultdict(collections.Counter)
    ex = {a: [y for x in s.lower().split() for y in SPLIT.get(x, [x])] for a, s in c_.EXITS.items()}
    if not ex and not c_.HOOKS:
        return cannot(d, 'exits', 'the design has no unused_behind and no hooks')
    m0, calls = sim.openstart(d.recs[0]), {}
    for a in c_.HOOKS:
        code = [int(m0.mem[place(a.bank, a + k)]) if hasattr(a, 'bank') else m0.peek(a + k) for k in range(3)]
        if code[0] == 0xCD or code[0] & 0xC7 == 0xC4:
            calls[a] = code[1] | code[2] << 8
    if plant:
        ex, calls = {a: ALL[:12] for a in ex or [min(c_.HOOKS) + 3]}, {}
    always = {'f' if x in FLAGS else x for v in ex.values() for x in v}
    bad, note, passes, ran, passed = [], [], 0, set(), set()
    for r in d.recs:
        name = os.path.basename(r)
        flat, _, _, seen, e = exits_run(d, r, ex, {}, None, None, always)
        passes += sum(seen.values())
        passed |= {a for a in ex if seen.get(a)}
        if e:
            bad.append('%s plain run: %s' % (name, e))
            continue
        mixed = ['%s is run in %s: say which is the hook\'s ("bank%d:%s")' % (hx(a), ' and '.join('bank %d' % b for b in sorted(d.banks[a])), min(d.banks[a]), hx(a))
                 for a in ex if a >= 0xC000 and not hasattr(a, 'bank') and len(d.banks[a]) > 1]
        if mixed:
            return cannot(d, 'exits', 'an address alone does not name the code: ' + '; '.join(mixed))
        df, loose = claimed(d, r, ex, always) if ex else (None, ())
        alt = always | {x[1:] if x[0] == '^' else '^' + x for x in always if x.lstrip('^') in list('afbcdehl')}
        if df and alt != always:
            other, more = claimed(d, r, ex, alt)
            if not other:                                # after an EXX or EX AF,AF' a claimed value goes on under the shadow name
                df, loose = None, more
                note.append('after an EXX or EX AF,AF\' a claimed value goes on in the other set, never read')
        if loose:
            note.append('changed values that only lay on a stack, never used: %s' % ', '.join(map(hx, sorted(loose))))
        if df:
            named = ['%s at %s is read' % (x, hx(a)) for a, v in ex.items() for x in v if claimed(d, r, {a: v}, always, {a: [x]})[0]]
            bad.append('%s: %s (%s)' % (name, ', '.join(named) or 'differs only with several changed together', df))
        for a, t in calls.items():
            plain = exits_run(d, r, {}, {a: t}, None, None, always)[0]
            _, df, count, _, _ = exits_run(d, r, {}, {a: t}, {}, plain, always)
            if not count[0]:
                continue
            ran.add(a)
            if df:
                bad.append('the CALL at %s: routine %s uses its return address (%s; %d calls)' % (hx(a), hx(t), df, count[0]))
            else:
                note.append('CALL %s -> %s: %d calls, return address not used' % (hx(a), hx(t), count[0]))
    never = ['CALL at %s never ran' % hx(a) for a in calls if a not in ran]        # in none of the recordings
    never += ['places never passed: %s' % ', '.join(map(hx, q))] if (q := [a for a in ex if a not in passed]) else []
    note += never
    if plant:
        a = None if bad else writer(d)                   # no register is read behind the design's places: a claim there is no fault
        if a is not None:
            ex, always = {a: ALL[:12]}, set(ALL[:12])
            df = claimed(d, d.recs[0], ex, always)[0]
            bad = [df] if df else []
        return planted(d, 'exits', bad, 'all main registers claimed unused at %s -> %s' % (', '.join(map(hx, ex)), '; '.join(bad)[:400]))
    d.detail('exits', bad, note)
    text = '%d places, %d passes, claimed unused: %s; %d displaced CALLs' % (len(ex), passes, ' | '.join('%s %s' % (hx(a), ' '.join(v)) for a, v in ex.items()) or '-', len(calls))
    if bad:
        return d.say(False, 'exits', text + ' -> ' + '; '.join(bad))
    code, broke = liveness.of_design(d)
    left, dead, own = liveness.judge(code, ex, {a: t for a, t in calls.items() if a not in ran})
    for a, x, verdict, why in left:
        d.detail('exits', '%s %s: %s' % (hx(a), x, why))
    for a, (verdict, why) in own.items():
        note.append('CALL %s -> %s: its return address: %s' % (hx(a), hx(calls[a]), 'not used, by its code' if verdict == 'DEAD' else why))
    for a, n in dead.items():
        note.append('%s: %d of %d claimed are written before any read on every path of the code' % (hx(a), n, len(ex[a])))
    open_ = ['%s %s: %s' % (hx(a), ' '.join(x for b, x, _, w in left if (b, w) == (a, why)), why) for a, why in dict.fromkeys((a, why) for a, _, _, why in left)]
    open_ += ['CALL at %s never ran, and its routine %s: %s' % (hx(a), hx(calls[a]), why) for a, (verdict, why) in own.items() if verdict != 'DEAD']
    if broke:
        open_.append('; '.join(broke))
    if 'unused_behind' not in c_.data:                   # filled in for the design: what the code shows to be dead
        found, none, unknown = liveness.proposal(code, c_.HOOKS)
        for a, why in unknown.items():
            d.detail('exits', 'not known behind %s: %s' % (hx(a), why))
        said = '"unused_behind": {%s}' % ', '.join('"%s": "%s"' % ('bank%d:%s' % (a.bank, hx(a)) if hasattr(a, 'bank') else hx(a), v) for a, v in found.items() if v)
        d.detail('exits', 'proposal', said)
        empty = [a for a, v in found.items() if not v]
        return cannot(d, 'exits', text + ': no "unused_behind" in the design ({} only when the hooks keep every register and flag)'
                      + ('. By the code these are dead behind the hooks, copy what the hooks change: ' + said if any(found.values()) else '')
                      + ('; no register is proved dead behind %s (%s)' % (', '.join(map(hx, empty)), unknown.get(empty[0], 'all are read')) if empty else '')
                      + ('; %s jump or return in the three bytes: say where the hook goes on' % ', '.join(map(hx, none)) if none else '')
                      + ('; ' + '; '.join(open_) if open_ else ''))
    if open_:
        return cannot(d, 'exits', text + ', nothing changed in the recordings, but by the code: ' + '; '.join(open_))
    if not ex:
        return d.say(True, 'exits', text + ': the design says the hooks keep every register and flag' + ('; ' + '; '.join(note) if note else ''))
    return d.say(True, 'exits', text + ': nothing changed' + ('; ' + '; '.join(note) if note else ''))


def r_reads(d):
    """-> ([addresses of an LD A,R the recordings run], why a replay was short or None)"""
    out, cut = set(), None
    for r in d.recs:
        c, m, n, e = d.cover(r)
        if e or n < len(sim.recframes(r)) - 1:
            cut = '%s at frame %d %s' % (os.path.basename(r), n, e or '')
        start = sim.openstart(r)
        for x in (start, m):                             # code loaded or written later is in the end state
            v = x.view()
            out |= {a for a in np.nonzero((v[:-1] == 0xED) & (v[1:] == 0x5F))[0].tolist() if a >= 0x4000 and c.ex[x.ph(a)]}
    return sorted(out), cut


def measured(d, q):
    """{key: [(wanted, (T, R), where)]} of one drawer: first instruction up to and with its RET (or up to its "exit", a piece that
    is no routine), calls with an interrupt inside left out"""
    out = q.get('exit')
    got, a = collections.defaultdict(list), q['entry']
    for r in d.recs:
        live = [None]

        def hit(n, m, live=live):
            pc, sp = m.reg('pc'), m.reg('sp')
            if live[0] and pc == live[0][0] and (out is not None or sp == live[0][1]):
                _, _, f0, t0, key, want, n0 = live[0]
                sim.stop_at(pc, pc == a)
                live[0] = None
                if n == n0:
                    got[key].append((want, (None if want[0] is None else sim.T(m) - t0, m.fetchno() - f0), 'frame %d' % n))
            if pc == a and not live[0]:
                back = m.peekw(sp) if out is None else out
                sim.stop_at(back)
                live[0] = (back, sp + 2 & 0xFFFF, m.fetchno(), sim.T(m), q['key'](m), q['want'](m), n)
        sim.walk(r, [a], hit)
    for i, setup in enumerate(q.get('force', [])):
        m = sim.openstart(d.recs[0])
        setup(m)
        key, want, t0, f0 = q['key'](m), q['want'](m), sim.T(m), m.fetchno()
        if out is not None:
            m.reg('pc', a)
        if m.runT(20 * 69888, None, stop=out) if out is not None else m.call(a):
            got[key].append((want, (None if want[0] is None else sim.T(m) - t0, m.fetchno() - f0), 'forced %d' % i))
    return got


def step_rcount(d, plant):
    """T-states and opcode fetches (the R register) of each drawer are what the design's formula says."""
    if not d.conf.DRAWERS:
        if plant:
            return cannot(d, 'rcount', 'the design has no drawers: no formula to plant a fault in')
        reads, cut = r_reads(d)
        if reads:
            return cannot(d, 'rcount', 'the design has no drawers and the program reads R (LD A,R at %s): give "drawers" with the formula '
                                       'for every routine the build does not run as the original' % ', '.join(map(hx, reads[:6])))
        if cut:
            return cannot(d, 'rcount', 'the design has no drawers, and the replay broke off: ' + cut)
        return d.say(True, 'rcount', 'no formula claimed and none needed for R: no LD A,R runs in %d recording(s) (T-states: the step proof and the pace)' % len(d.recs))
    out, bad, never = [], [], []
    for q in d.conf.DRAWERS:
        if plant:
            q = dict(q, want=lambda m, w=q['want']: (w(m)[0], w(m)[1] + 1))
        got = measured(d, q)
        for key, v in sorted(got.items()):
            wrong = [x for x in v if x[0] != x[1]]
            d.detail('rcount', q['name'], key, len(v), 'wrong', len(wrong), wrong[:4])
            out.append('%s %s: %d calls' % (q['name'], key, len(v)))
            if wrong:
                bad.append('%s %s: %d of %d wrong, e.g. %s want T,R %s got %s' % (q['name'], key, len(wrong), len(v), wrong[0][2], *wrong[0][:2]))
        never += ['%s %s' % (q['name'], k) for k in q.get('must', []) if k not in got]
        if not q.get('must'):
            never.append("%s: no 'must' list of widths and buffer ends" % q['name'])
    if plant:
        return planted(d, 'rcount', bad, 'every formula given one R too many -> ' + '; '.join(bad[:3]))
    if bad:
        return d.say(False, 'rcount', '; '.join(bad[:5]) + (' | never measured: ' + ', '.join(never) if never else ''))
    if never:
        return cannot(d, 'rcount', 'never measured: %s (measured and right: %s)' % (', '.join(never), ', '.join(out) or 'nothing'))
    return d.say(True, 'rcount', ', '.join(out) + ': all as the formula')


# --- keys the recording does not hold -------------------------------------------------------------------------------------------------
def states(rec, k):
    total = len(sim.recframes(rec))
    marks = [int(total * (i + .6) / k) for i in range(k)]
    got = sim.replay(rec, marks=marks)[1]
    out = [got[f] for f in marks if f in got]
    for m in out:
        m.keys()
    return out


def step_keys(d, plant):
    """Every key alone and every half row together from states in play, then no key for a while: no unexplained picture; new code is listed."""
    if not hasattr(d.conf, 'in_play'):
        return cannot(d, 'keys', 'the design has no "in_play"')
    ran = np.any([d.cover(r)[0].ex > 0 for r in d.recs], axis=0)
    start = [m for m in states(d.recs[0], 24) if d.conf.in_play(m)][::4][:STATES]
    if not start:
        return cannot(d, 'keys', 'no state in play: "in_play" is never true at 24 moments of the recording')
    held = [[k] for ks in sim.ROWS.values() for k in ks] + list(sim.ROWS.values()) + [[k] for k in sim.KEMPSTON]
    new, count = collections.defaultdict(set), collections.Counter()

    def one(m, ks, frames):
        k, c, m = d.conf.check(Fault()), sim.Cov(), m.copy()
        sim.play(m, frames, d.conf.stops(), k.hit, keys=lambda f: ks if 5 <= f < 17 else [], each=getattr(k, 'frame', None), c=c)
        un = sum(x[-1] for x in k.notes if x[0] >= 8 and isinstance(x[-1], int) and x[-1] > 0)       # before frame 8 it may stand inside a copy
        count.update(un=un if k.S['un'] else 0, p=k.S['p'])
        if un and k.S['un']:
            d.detail('keys', 'UNEXPLAINED', ks, k.notes[:5])
        q = np.nonzero((c.ex > 0) & ~ran)[0].tolist()
        if q:
            new[' '.join(ks) or 'nothing'].update(q)
        return m
    for m in start:
        for ks in held:
            one(m, ks, HELD)
    ends = [one(m, [], d.conf.TIMER) for m in start]
    d.sheet([d.img(m.scr()) for m in ends], 3, 'timer.png', ['no key, %d frames' % d.conf.TIMER] * len(ends))
    d.detail('keys', {k: [hx(sim.cpu(x)) for x in sorted(v)][:12] for k, v in new.items()})
    return d.say(not count['un'], 'keys', '%d states x %d keys and rows, then %d frames without a key: %d pictures, %d unexplained; code no recording ran: %s' % (
        len(start), len(held), d.conf.TIMER, count['p'], count['un'],
        '; '.join('%s %d bytes from %s' % (k, len(v), hx(sim.cpu(min(v)))) for k, v in sorted(new.items(), key=lambda q: -len(q[1]))[:8]) or 'none'))


# --- pictures and colours -------------------------------------------------------------------------------------------------------------
OFFERED = [('dark white', (182, 182, 182)), ('bright white', (255, 255, 255)), ('yellow', (255, 255, 0)), ('orange', (255, 146, 0)),
           ('bright cyan', (0, 255, 255)), ('bright green', (0, 255, 0)), ('red', (255, 0, 0)), ('bright magenta', (255, 0, 255))]
LOST = .25                                               # share of its pictures in which a kind may stand on its own colour
NEAR = 20.                                               # CIE Lab distance under which two colours are hard to tell apart


def lab(c):
    c = np.asarray(c, float) / 255
    c = np.where(c > .04045, ((c + .055) / 1.055) ** 2.4, c / 12.92)
    x = c @ np.array([[.4124, .2126, .0193], [.3576, .7152, .1192], [.1805, .0722, .9505]]) / np.array([.9505, 1, 1.089])
    f = np.where(x > .008856, np.cbrt(x), 7.787 * x + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def grown(m, four=False):
    """m and the dots beside it: all eight, or the four up, down, left and right"""
    p = np.pad(m, 1)
    v = p | np.roll(p, 1, 0) | np.roll(p, -1, 0)
    h = p if four else v
    return (v | np.roll(h, 1, 1) | np.roll(h, -1, 1))[1:-1, 1:-1]


def filled(m):
    """m and every hole the outside cannot reach"""
    p = np.pad(m, 1)
    out = np.zeros_like(p)
    out[0] = out[-1] = out[:, 0] = out[:, -1] = True
    while True:
        q = grown(out, True) & ~p
        if (q == out).all():
            return ~out[1:-1, 1:-1]
        out = q


def around(P, H, others=None):
    """The colours of the two dots round the figure whose lit dots are H, without the lit dots of `others`"""
    ys, xs = np.nonzero(H)
    z = slice(max(0, ys.min() - 6), ys.max() + 7), slice(max(0, xs.min() - 6), xs.max() + 7)
    Q, H = P[z].copy(), H[z]
    S = filled(H | grown(H, True) & (Q == 0).all(2))
    Q[Q == 215] = 182                                    # the Next's dark colours
    ring = grown(grown(S)) & ~S
    return Q[ring if others is None else ring & ~others[z]]


def unseen(P):
    """Share of the two dots round the player (marker (1, 2, 3)) that each colour on offer is too near to"""
    c = lab(around(P, (P == (1, 2, 3)).all(2)))
    return (np.sqrt(((c[:, None] - lab([v for _, v in OFFERED])[None]) ** 2).sum(2)) < NEAR).mean(0) if len(c) else np.zeros(len(OFFERED))


def called(a):
    return ('bright ' if a & 64 else '') + COLOURS[a & 7]


def own_ink(c, common, near):
    """The ink a kind has of its own: nearly all its lit dots `c`, neither the commonest of the scenery nor that beside it (`near`). Or None"""
    a, n = c.most_common(1)[0] if c else (None, 0)
    return a if n and a != common and n >= .9 * sum(c.values()) and near.get(True, 0) <= near.get(False, 0) else None


def places(pics):
    """{kind: [the colours round its figures, one array a picture]} from pictures that say whose dots are whose"""
    out = collections.defaultdict(list)
    for q in pics:
        P, (own, kinds) = q[1], q[2]
        for kind in dict.fromkeys(kinds):
            at = [H for H in (own == k + 1 for k, v in enumerate(kinds) if v == kind) if H.sum() >= 8][:4]
            c = [around(P, H, (own > 0) & ~H) for H in at]
            if sum(map(len, c)):
                out[kind].append(np.concatenate(c))
    return out


def lost_on(rings, colours):
    """For each colour: (share of the pictures in which it is lost, mean share of dots too near to it, minus the mean distance). Lost: most of
    what is not black round the figure is too near to it, and a quarter of all the dots there; for black: most of the dots."""
    out = []
    for col in lab(colours):
        dark, lost, share, far = col[0] < 1, [], [], []
        for c in rings:
            v = np.sqrt(((lab(c) - col) ** 2).sum(1))
            near = v < NEAR
            lit = np.ones(len(c), bool) if dark else c.any(1)
            lost.append(near.mean() >= .25 and near.sum() > lit.sum() / 2)
            share.append(near.mean())
            far.append(v.mean())
        out.append((float(np.mean(lost)), float(np.mean(share)), -float(np.mean(far))))
    return out


def lost_kinds(d, pics, plant):
    """Every kind's fixed colour against what stands round it -> ([warnings], [with a reason], kinds rated, or None: the pictures do not say whose dots are whose)"""
    if any(len(q) < 3 for q in pics):
        return [], [], None
    given = {f.kind: f.colour for f in d.conf.figures}
    why = {q.get('kind'): str(q['colour_why']).strip() for q in d.conf.data.get('figures', []) if q.get('colour_why')}
    warn, said, rated, known = [], [], 0, None
    for kind, rings in sorted(places(pics).items()):
        if kind not in given or len(rings) < 4:
            d.detail('colour', kind, 'seen in %d pictures: not rated' % len(rings))
            continue
        rated += 1
        fixed = d.palette[given[kind]].copy()
        if plant:                                        # the commonest colour round it that is not black
            c = collections.Counter(tuple(x) for r in rings for x in r[r.any(1)].tolist()).most_common(1)
            fixed = np.array(c[0][0] if c else (0, 0, 0))
        fixed[fixed == 215] = 182
        r = lost_on(rings, [fixed] + [v for _, v in OFFERED])
        best = min(range(len(OFFERED)), key=lambda i: r[i + 1])
        name = ('bright ' if given[kind] & 8 else '') + COLOURS[given[kind] & 7]
        text = '%s (%s) is lost in %.0f %% of %d pictures; clearest: %s, %.0f %%' % (kind, name, 100 * r[0][0], len(rings), OFFERED[best][0], 100 * r[best + 1][0])
        d.detail('colour', text)
        if r[0][0] <= LOST:
            continue
        if known is None:
            known = d.gathered() if d.conf.window or 'kind_colours' in vars(d.conf) else ({}, None, {})
        per, ground, near = known
        own = own_ink(per.get(kind), ground.most_common(1)[0][0] if ground else None, near.get(kind, {}))
        if why.get(kind) and not plant:
            said.append('%s: %s' % (text, why[kind]))
        elif own is not None and own & 7 == given[kind] & 7 and not plant:
            said.append('%s: its own colour in the original' % text)
        else:
            warn.append(text)
    return warn, said, rated


def step_colour(d, plant):
    """The colours the original shows the player in, the scenery's beside it, how often each colour on offer is hard to see, and every kind
    whose fixed colour is that of what it stands on."""
    if not d.conf.window and not {'own_colour', 'pictures'} <= set(vars(d.conf)):
        return cannot(d, 'colour', 'no data "proof", and no own_colour() and pictures() in the model file: NOT measured')
    if 'own_colour' in vars(d.conf):
        own, rest = d.conf.own_colour()
    else:
        per, rest, _ = d.gathered()                      # one pass for this step and kinds
        own = per.get(d.conf.player, collections.Counter())
    total = sum(own.values())
    if not total:
        return cannot(d, 'colour', 'the player was never seen')
    every = d.conf.pictures()
    warn, said, rated = lost_kinds(d, every, plant)
    if plant:
        return planted(d, 'colour', warn, 'each kind in the colour round it -> ' + short(warn, 3)) if rated else cannot(d, 'colour', 'no kind rated: nothing to plant with')
    pics = [q[1] for q in every if (q[1] == (1, 2, 3)).all(2).sum() >= 20]
    if not pics:
        return cannot(d, 'colour', 'no picture with 20 dots of the player')
    r = np.array([unseen(P) for P in pics])

    def words(c):
        n = collections.Counter()
        for a, v in c.items():
            n[called(a)] += v
        return ', '.join('%s %.0f%%' % (k, 100 * v / sum(c.values())) for k, v in n.most_common(3))
    same = {called(a) for a, x in own.items() if x > .02 * total} <= {called(a) for a in rest}
    worst = pics[int(np.argmax(r[:, 0]))].copy()
    worst[(worst == (1, 2, 3)).all(2)] = OFFERED[0][1]
    d.sheet([Image.fromarray(worst)], 1, 'colour.png', ['worst case in dark white'], 3)
    kinds = '; the other kinds NOT rated: pictures() of the model file does not say whose dots are whose' if rated is None else '; %d kinds rated' % rated
    kinds += ''.join('; ' + s for s in said) + (' -> WARNING, a colour lost on what it stands on (another colour, or its reason as "colour_why"): ' + '; '.join(warn) if warn else '')
    return d.say(None if warn else True, 'colour', 'the original shows the player in: %s; the scenery beside it: %s -> %s; hard to see in %d pictures: ' % (
        words(own), words(rest), 'no colour of its own' if same else 'ITS OWN COLOUR: keep it', len(r))
        + ', '.join('%s %.0f%%' % (c, 100 * q) for (c, _), q in zip(OFFERED, (r >= 1 / 3).mean(0))) + kinds)


def step_kinds(d, plant):
    """Each kind's own colour (nearly all its lit dots in one the scenery has not) is the one the design gives it."""
    if not d.conf.window and 'kind_colours' not in vars(d.conf):
        return cannot(d, 'kinds', 'no data "proof" and no kind_colours() in the model file: NOT measured')
    per, ground, beside = d.gathered()
    if not per:
        return cannot(d, 'kinds', 'no figure was seen')
    if plant:                                            # a kind given the next colour, and nothing beside it
        k = next((k for k in sorted(per) if per[k] and any(f.kind == k for f in d.conf.figures)), None)
        if k is None:
            return cannot(d, 'kinds', 'no kind with a lit dot: nothing to plant with')
        a = next(q for q in range(1, 8) if q != d.conf.figures[[f.kind for f in d.conf.figures].index(k)].colour & 7)
        per, ground, beside = {k: collections.Counter({a: 100})}, collections.Counter({a ^ 7: 100}), {}
    common, own, wrong, shared = ground.most_common(1)[0][0] if ground else None, [], [], []
    given = {f.kind: f.colour for f in d.conf.figures}
    for k, c in sorted(per.items()):
        total = sum(c.values())
        if not total:
            d.detail('kinds', k, 'no lit dot seen')
            continue
        a, n = c.most_common(1)[0]
        d.detail('kinds', k, total, [(hex(q), round(100 * v / total)) for q, v in c.most_common(3)])
        near = beside.get(k, {})
        if near.get(True, 0) > near.get(False, 0):       # the scenery beside it has that colour: a room of one ink
            d.detail('kinds', k, 'the scenery beside it is %s too in %d of %d pictures' % (COLOURS[a & 7], near[True], sum(near.values())))
            if a != common and n >= .9 * total:
                shared.append(k)
        elif own_ink(c, common, near) is not None:
            own.append('%s: %s (%d %%)' % (k, COLOURS[a & 7], 100 * n // total))
            if k in given and given[k] & 7 != a & 7:
                wrong.append('%s is %s in the original, %s in the design' % (k, COLOURS[a & 7], COLOURS[given[k] & 7]))
    text = '%d kinds; a colour of their own (the design must give them this one): %s' % (len(per), ', '.join(own) or 'none')
    text += '; in the colour of the scenery beside them: ' + ', '.join(shared) if shared else ''
    if plant:
        return planted(d, 'kinds', wrong, '; '.join(wrong))
    return d.say(not wrong, 'kinds', text + (' -> ' + '; '.join(wrong) if wrong else ''))


def step_sheet(d, plant):
    """Every picture with its name and colour, to be looked at."""
    it, ims, labels = d.conf.identities(), [], []
    if not it:
        return cannot(d, 'sheet', 'the design has no figures')
    if plant:                                            # the first picture that is not black, with nothing in it
        dark = {n for f in getattr(d.conf, 'figures', ()) if f.black for n in f.names}
        k = next((k for k, q in enumerate(it) if (np.asarray(q[1]) == 1).any() and q[0].split(' ', 1)[-1] not in dark), None)
        if k is None:
            return cannot(d, 'sheet', 'every picture is black: nothing to plant with')
        it = [q if i != k else (q[0], np.zeros_like(np.asarray(q[1]))) + tuple(q[2:]) for i, q in enumerate(it)]
    empty, black = [], {q for f in getattr(d.conf, 'figures', ()) if f.black for a, n in zip(f.at, f.names) for q in (n, '%X %s' % (a, n))}
    for label, ink, body, col, *_ in it:
        P = np.zeros(ink.shape + (3,), np.uint8) + np.array([70, 70, 110], np.uint8)
        P[np.asarray(body, bool)] = 0
        P[np.asarray(ink) == 1] = d.palette[col]
        ims.append(Image.fromarray(np.kron(P, np.ones((4, 4, 1), np.uint8))))
        labels.append(label)
        if not (np.asarray(ink) == 1).any() and label not in black:
            empty.append(label)
    faults, unsure = unlisted_drawn(d) if d.conf.draw_at and listed(d) else ([], [])
    if plant:
        a = a_drawn_listed(d) if d.conf.draw_at and listed(d) else None
        off = a is None or any('%04X is drawn' % a in x for x in unlisted_drawn(d, {q for _, q, *_ in listed(d)} - {a} | {a + 2})[0])
        return planted(d, 'sheet', it[k][0] in empty and off, 'picture %s emptied%s' % (
            it[k][0], '' if a is None else '; address %04X listed 2 bytes off' % a))
    d.sheet(ims, 8, 'identity.png', labels, least=150)
    if faults:
        d.detail('sheet', faults)
        return d.say(False, 'sheet', '%d pictures; %d drawn ones wrong: %s' % (len(it), len(faults), short(faults, 4)))
    if unsure:
        d.detail('sheet', unsure)
        return cannot(d, 'sheet', '%d pictures -> identity.png; the model\'s draws give values that are no listed picture: %s' % (len(it), short(unsure, 3)))
    if empty:
        return cannot(d, 'sheet', '%d pictures; no lit dot in %s: a wrong address or format, or made in play -> identity.png' % (len(it), short(empty, 6)))
    return d.say(True, 'sheet', '%d pictures -> identity.png (LOOK at it)' % len(it))


def step_paint(d, plant):
    """Room for the paint margin: 1 dot round every picture must fit the 128 sprites at once; and the palettes the figures take."""
    it, had, colours, plain, wide, most = d.conf.identities(), set(), set(), 0, 0, 0
    if not it:
        return cannot(d, 'paint', 'the design has no figures')
    for label, ink, body, col, *_ in it:
        ink = np.asarray(ink) == 1
        dots = {(int(x), int(y)) for y, x in np.argwhere(np.asarray(body, bool) | ink)}
        if not dots:
            continue
        colours.add(col)
        q = ink.tobytes() + np.asarray(body, bool).tobytes()
        if q in had:
            continue
        had.add(q)
        a, b = tiles(np.asarray(body, bool) | ink)
        plain, wide, most = plain + a, wide + b, max(most, b)
        d.detail('paint', '%-40s tiles %d, with the margin %d' % (label, a, b))
    at_once = d.conf.MOST_FIGURES * most
    text = '%d different pictures: %d patterns of 16 x 16 without a margin, %d with 1 dot all round (128 fit at once; more: upload in play), at most %d a picture' % (
        len(had), plain, wide, most)
    pal = '; %d figure palettes of 16, each body + inside + outline, 12 entries free' % len(colours)
    said = d.conf.SPRITES
    if said and 'layer2' in said:
        return d.say(True, 'paint', text + '; no sprites (declared, not proved): ' + said['layer2'])
    if said:
        w, h = said['grid']
        text += '; all figures composed into a grid of %d x %d squares, %d sprites at once' % (w, h, w * h)
        got = getattr(d, 'span', None)
        if not got:
            return d.say(w * h <= 128, 'paint', text + ' (declared, not proved: no proof in this run)' + pal)
        (wide, high), at, proven = got
        text += '; the figures of one picture took at most %d dots across (frame %d) and %d down (frame %d)' % (wide, at[0], high, at[1])
        if not proven:
            return cannot(d, 'paint', text + '; the step proof is not OK, so the measure is not trusted')
        return d.say(w * h <= 128 and wide <= w * 16 and high <= h * 16, 'paint', text + pal)
    if not at_once:
        return cannot(d, 'paint', text + '; no most_figures: sprites at once unknown')
    if at_once <= 128:
        return d.say(True, 'paint', text + ', %d sprites at once' % at_once + pal)
    bound = ', at most %d x %d = %d sprites at once by the bound, over 128' % (d.conf.MOST_FIGURES, most, at_once)
    got = getattr(d, 'sprites', None)
    if not got:
        return cannot(d, 'paint', text + bound + '; not measured: run the step proof with it (--steps proof,paint). A "model" check reports each picture by '
                      'self.sprites.add, docs/DESIGN_CHECK.md')
    n, frame, rec, proven = got
    text += bound + '; measured in the replay: %d at most, at %s frame %d (holds only for what the recording reaches)' % (n, rec, frame)
    if n <= 128 and not proven:
        return cannot(d, 'paint', text + '; the step proof is not OK, so the measure is not trusted')
    return d.say(n <= 128, 'paint', text + pal)
