"""Why does a build miss frame interrupts: its hooks, or the game's own stretches with interrupts off? (nexclash.pace; docs/BULK.md "Lost interrupts")

A game that switches interrupts off itself loses them by phase: one original, delayed by 57 microseconds at one place, went from 3 % lost to
24 % with the same play. So more losses in the build than in one run of the original accuse nobody. The meter then plays both runs again
(the same scripts, so the same runs) and notes every stretch with interrupts off: who began it, when, how long, was a hook running in it,
and every entry of the game's interrupt routine. Each interrupt the build lost is put to the stretch that covers it:

  hook      begun in a hook (a page the game has not, code over the ROM, or bytes the build changed): the hook's fault, less what the hook takes itself at its exit
            (hlib_late), and less the original's own stretches that no longer run in the build (a hook in the place of a routine that had them)
  longer    begun by the game, and the original's same stretch (same update and state bytes) would have been over when the
            interrupt came: the hook inside made it longer. No state bytes: the share by which all such stretches of alike updates are longer
  own       begun by the game, and the original's lasts as long: phase alone, no fault
  stall     lost with interrupts on (a DMA copy holds the CPU), over the original's share
  unsure    the original's run never showed a stretch from there, or has too few alike for one a hook ran in: said, never passed over

and beside the losses: an interrupt taken with no run of the game's routine (not_run), a run of it nobody asked for (twice), and one inside a hook
whose own code reads another byte than the game's page holds, or writes to another page (bank; not looked at under 0x4000, where the ROM lies).
"""
import collections
import os
from . import jnext as J

FRAMES = (559104, 567264, 573440)     # master cycles of a frame: 48K, 128K / +3, Pentagon (50 Hz)
PULSE = 256                           # the interrupt's pulse, 32 T at 3.5 MHz
LATE = 2000                           # an accepted interrupt further than this from its pulse is not the frame's
NOTED = 1000                          # master cycles: a stretch this short is noted only when it ends near the interrupt's beat
SLACK = 2                             # as pace.IRQ_SLACK
TINY = 0.005                          # as pace.IRQ_TINY
SLACK = 2                             # as pace.IRQ_SLACK
TINY = 0.005                          # as pace.IRQ_TINY
TOUCH_UPDATES = 120                   # updates of the original played to see what its routine reads and writes
FOREIGN = '(ts != 0 or mmu[(PC >> 13) & 7] < 255 and (PC < 0x4000 or mmu[(PC >> 13) & 7] > 15))'     # a hook runs: 28 MHz, a page the
#                                                                               game has not, or anything but the ROM below 0x4000
ROUTINE = 'the interrupt routine'
ENOUGH = 20                           # stretches compared where only the screen shows two updates to be alike
OWN = {2: '10', 3: '11', 4: '4', 5: '5', 6: 'n6', 7: 'n6 + 1'}                 # the game's page in each slot (n6: its last write to 0x7FFD)
BLAMED = ('hook', 'longer', 'stall', 'not_run', 'twice', 'bank')

LAYOUT = ('ML=${mmu[0] << 24 | mmu[1] << 16 | mmu[2] << 8 | mmu[3]} MH=${mmu[4] << 24 | mmu[5] << 16 | mmu[6] << 8 | mmu[7]}')
WATCH = ('var iw = 1\nvar is = 0\nvar ia = 0\nvar ip = 0\nvar ih = 0\nvar ik = 0\n'
         'on interrupt do\n  log "IA C=${CYCLE} U=${u} V=${h} K=${%s}"\n  set iw = 0\n  set is = CYCLE\n  set ia = h\n  set ip = 255\n  set ik = 1\n'
         '  set ih = 0\nend\n'
         'on execute 0x0000..0xFFFF when IFF1 != iw do\n  if IFF1 == 0 then\n    set is = CYCLE\n    set ia = (PC - 1) & 0xFFFF\n    set ip = PAGE\n'
         '    set ik = 0\n    set ih = 0\n  else\n    if CYCLE - is > %d or (CYCLE - li + 1000) %% %d < 2000 then\n'
         '      log "OFF A=${ia} P=${ip} K=${ik} H=${ih} C=${is} L=${CYCLE - is} U=${u}"\n    end\n  end\n  set iw = IFF1\nend\n'
         'on execute 0x0000..0xFFFF when IFF1 == 0 and ih == 0 and (ts != 0 or PAGE < 255 and (PC < 0x4000 or PAGE > 15)) do\n  set ih = 1\nend\n')
# cheap enough for every run: is it a hook that holds interrupts off when the frame's comes? (line 248, as asm/lib/hlib_late.asm)
HELD = 'on scanline 248 when IFF1 == 0 and %s do\n  log "HELD C=${CYCLE}"\nend\n' % FOREIGN


def frame(us):
    """The machine's frame in master cycles, from update rows; None: no two frames in them."""
    if len(us) < 2 or us[-1]['F'] == us[0]['F']:
        return None
    mean = (us[-1]['C'] - us[0]['C']) / (us[-1]['F'] - us[0]['F'])
    return min(FRAMES, key=lambda f: abs(f - mean))


def watch(us):
    """The rules that note every accepted interrupt and every stretch with interrupts off; us: update rows of the same run made before."""
    return WATCH % (FOREIGN, NOTED, frame(us) or FRAMES[0])


def handlers(folder):
    """The addresses of the game's interrupt routine in play: jnext.handlers() without those of a menu, which the play's may run through or call."""
    seen, last, play = [], None, False
    for tag, r in J.records(os.path.join(folder, 'run.log'), ('VEC', 'U')):
        if tag == 'VEC':
            last = r['V']
        play = play or tag == 'U'
        if play and last is not None and last not in seen:
            seen.append(last)
    return seen[:8]


def entry_log(handlers, every=False, slots=()):
    """Rules: note the pages mapped at an entry of the game's routine: every one inside a hook, and every change (all entries: for causes()).
    slots: watch these through the routine's run inside a hook: BAD when its code meets a page there that is not the game's."""
    if not handlers:
        return ''
    s = 'var ek = 0\nvar el = 0\nvar em = 0\nvar rk = 0\nvar rs = 0\nvar nb = 0\nvar wa = 0\nvar n6 = 0\non interrupt do\n  set ek = %s\nend\n' % FOREIGN
    now = 'mmu[0] << 24 | mmu[1] << 16 | mmu[2] << 8 | mmu[3]', 'mmu[4] << 24 | mmu[5] << 16 | mmu[6] << 8 | mmu[7]'
    for a in handlers:
        rom = 'mmu[0] == 0xFF' if a < 0x4000 else ''
        new = '' if every else '(ek != 0 or (%s) != el or (%s) != em)' % now
        when = ' and '.join(x for x in (rom, new) if x)
        s += 'on execute %d%s do\n  log "IE C=${CYCLE} K=${ek} %s"\n%s  set ek = 0\n  set el = %s\n  set em = %s\nend\n' % (
            a, ' when ' + when if when else '', LAYOUT, '  set rk = ek\n  set rs = SP\n  set nb = 0\n' if slots else '', now[0], now[1])
    if slots:
        s += ('on io_write mask 0xC002 value 0x4000 do\n  set n6 = (VALUE & 7) << 1\nend\n'
              'on execute 0x0000..0xFFFF when rk != 0 and SP > rs do\n  set rk = 0\n  if nb != 0 then\n    log "BAD C=${CYCLE} N=${nb} A=${wa}"\n  end\nend\n')
    for i in slots:
        there = ('0x%04X..0x%04X when rk != 0 and mmu[%d] != %s and mmu[(PC >> 13) & 7] < 16 and PC >= 0x4000 and (ADDR < SP - 2 or ADDR > SP + 32)'
                 % (i << 13, (i << 13) + 0x1FFF, i, OWN[i]))
        s += 'on read %s and phys[%s, ADDR & 0x1FFF] != VALUE do\n  set nb = nb + 1\n  set wa = ADDR\nend\n' % (there, OWN[i])
        s += 'on write %s do\n  set nb = nb + 1\n  set wa = ADDR\nend\n' % there
    return s


def read(folder):
    """A run's log -> {'U', 'IA', 'IE', 'OFF', 'BAD', 'HELD': rows in order}, the clock unwrapped over all of them together."""
    rec = J.records(os.path.join(folder, 'run.log'), ('U', 'IA', 'IE', 'OFF', 'BAD', 'HELD'))
    return sort(rec)


def sort(rec):
    out = {k: [] for k in ('U', 'IA', 'IE', 'OFF', 'BAD', 'HELD')}
    base = last = 0
    for t, r in rec:
        if 'C' in r:                          # CYCLE is 32 bits; a stretch is logged at its end
            n = r['L'] if t == 'OFF' else 0
            end = (r['C'] + n + (1 << 31)) % (1 << 32) - (1 << 31) + base
            if end < last - (1 << 31):
                base, end = base + (1 << 32), end + (1 << 32)
            last = max(last, end)
            r = dict(r, C=end - n)
        out[t].append(r)
    return out


def pages(row):
    """The page in each of the 8 slots at an entry of the routine."""
    return [(row[k] >> s) & 255 for k in ('ML', 'MH') for s in (24, 16, 8, 0)]


def wrong_slots(entries):
    """The slots from 0x4000 up in which an entry inside a hook finds another page than the game's (slots 6 and 7: than any entry outside one)."""
    top = {(pages(r)[6], pages(r)[7]) for r in entries if not r['K']}
    out = set()
    for r in entries:
        if r['K']:
            p = pages(r)
            out |= {i for i in (2, 3, 4, 5) if p[i] != int(OWN[i])}
            out |= {i for i in (6, 7) if top and p[i] not in {t[i - 6] for t in top}}
    return sorted(out)


def grid(ev):
    """(the pulse's clock in the frame, the frame's cycles): where most of the interrupts accepted in play begin; one that comes elsewhere is not
    the frame's (pulses())."""
    t = frame(ev['U'])
    ph = sorted(r['C'] % t for r in ev['IA'] if ev['U'][0]['C'] <= r['C'] <= ev['U'][-1]['C']) if t else []
    if len(ph) < 20:
        return None
    n, best, j = len(ph), (0, 0), 0
    ph += [x + t for x in ph]
    for i in range(n):
        while j < len(ph) and ph[j] <= ph[i] + 2 * PULSE:
            j += 1
        best = max(best, (j - i, -ph[i]))
    return -best[1], t


def pulses(ev):
    """One run's play, frame by frame -> dict(frames, lost: [(clock, stretch or None, taken late)], late, extra, missed, missed_out, taken_out, foreign)
    or None. late: lost ones the routine was entered for afterwards; extra: entries nobody asked for; missed: accepted, but the routine never ran
    (missed_out: outside a hook, of taken_out)."""
    g = grid(ev)
    if g is None:
        return None
    t0, t = g
    a, z = ev['U'][0]['C'], ev['U'][-1]['C']
    k0, k1 = (a - t0) // t + 1, (z - t0) // t
    got, foreign = {}, 0
    for r in ev['IA']:
        k = (r['C'] - t0) // t
        if (r['C'] - t0) % t > LATE:
            foreign += k0 <= k < k1
        else:
            got[k] = r
    off, i = sorted(ev['OFF'], key=lambda r: r['C']), 0
    lost = {}
    for k in range(k0, k1):
        if k in got:
            continue
        p = t0 + k * t
        while i < len(off) and off[i]['C'] + off[i]['L'] <= p:
            i += 1
        cover = [r for r in off[i:i + 40] if r['C'] < p + PULSE and r['C'] + r['L'] > p]
        lost[k] = (p, max(cover, key=lambda r: min(r['C'] + r['L'], p + PULSE) - max(r['C'], p), default=None))
    n = dict(frames=max(0, k1 - k0), late=0, extra=0, missed=0, missed_out=0, taken_out=0, foreign=foreign)
    ent = collections.Counter()
    for r in ev['IE']:
        ent[(r['C'] - t0) // t] += 1
    owed, paid = None, set()                                  # owed: the last lost one, till its entry comes
    for k in range(k0, k1):
        e = ent[k]
        if k in got:
            n['taken_out'] += not got[k]['K']
            if e:
                e -= 1
            else:
                n['missed'] += 1
                n['missed_out'] += not got[k]['K']
        else:
            owed = k
        if e and owed is not None:
            paid.add(owed)
            owed, e = None, e - 1
        n['extra'] += e
        if owed is not None and owed < k:                     # a hook takes one, at its exit: at most a frame later
            owed = None
    return dict(n, late=len(paid), lost=[v + (k in paid,) for k, v in lost.items()])


def by_update(off):
    out = collections.defaultdict(list)
    for r in off:
        out[(r['U'], who(r))].append(r['L'])
    return out


def who(r):
    """What began a stretch: the interrupt itself (the game's routine), or the DI's address and page."""
    return ROUTINE if r['K'] else (r['A'], r['P'])


def causes(o, b, same, changed, handlers=True, exact=True):
    """o, b: read() of the original's and the build's run. same(update of the build) -> the original's update in the same state, or None; exact: by
    the game's state bytes, not by the screen alone. changed(address, page) -> True: the build's bytes there are not the original's.
    -> dict for judge(), or dict(error=words)."""
    po, pb = pulses(o), pulses(b)
    if po is None or pb is None or not pb['frames'] or not po['frames']:
        return dict(error='too few interrupts are taken in play to find their beat')
    o, b = (dict(ev, OFF=[r for r in ev['OFF'] if r['C'] >= ev['U'][0]['C']], IE=[r for r in ev['IE'] if r['C'] >= ev['U'][0]['C']],
                 BAD=[r for r in ev['BAD'] if r['C'] >= ev['U'][0]['C']]) for ev in (o, b))
    n = collections.Counter({k: 0 for k in BLAMED + ('own', 'unsure')})
    where = collections.Counter()
    longest = collections.defaultdict(int)
    for r in o['OFF']:
        longest[who(r)] = max(longest[who(r)], r['L'])
    uo, ub = by_update(o['OFF']), by_update(b['OFF'])
    hooks = {}

    def hooked(r):
        w = who(r)
        if w not in hooks:
            hooks[w] = not r['K'] and w not in longest and (bool(r['H'] or r['P'] < 255) if r['A'] < 0x4000
                                                                else 15 < r['P'] < 255 or bool(changed(r['A'], r['P'])))
        return hooks[w]
    name = lambda w: w if isinstance(w, str) else '0x%04X' % w[0]    # noqa: E731
    pool = collections.Counter()

    def judged(r, w, at):
        """A lost interrupt that came `at` cycles into the game's own stretch r."""
        v = same(r['U']) if exact else None
        a, c = uo.get((v, w), []) if v is not None else [], ub[(r['U'], w)]
        fits = len(a) == len(c) and r['L'] in c
        if fits and a[c.index(r['L'])] * 33 // 32 + PULSE >= at:
            return 'own'                                      # the same stretch of the same update in the same state is as long
        if fits and not r['H']:                               # longer in the same state, and no hook seen in it (one at 3.5 MHz in the game's memory?)
            return 'unsure'
        if not r['H']:                                        # no hook ran in it: as long as the original's can be, or work it never had
            return 'own' if longest.get(w, 0) * 33 // 32 + PULSE >= at else 'unsure'
        return 'unsure' if w not in longest else 'longer' if fits else 'pool'
    paid = brief = 0
    for p, r, late in pb['lost']:
        if r is None:
            n['stall'] += 1
            where['stall', 'interrupts on'] += 1
            continue
        w = who(r)
        if hooked(r):
            kind = 'hook'
            paid += late
            brief += not late and r['L'] <= NOTED
        else:
            kind = judged(r, w, p - r['C'])
        if kind == 'pool':
            pool[w] += 1
            continue
        n[kind] += 1
        where[kind, name(w)] += not (kind == 'hook' and late)
    for w, m in pool.items():
        if w == ROUTINE:                                      # it begins at the interrupt: only one a frame long loses the next, at any phase
            more = max(0, m - round(sum(1 for _, r, _ in po['lost'] if r and r['K']) * pb['frames'] / po['frames']))
        else:
            sums = [(sum(uo[v, w]), sum(c), len(c)) for (u, x), c in ub.items() if x == w for v in (same(u),)
                    if v is not None and len(uo.get((v, w), ())) == len(c)]
            if sum(x[2] for x in sums) < ENOUGH:
                n['unsure'] += m
                where['unsure', name(w)] += m
                continue
            part = 1 - sum(x[0] for x in sums) / sum(x[1] for x in sums)
            more = round(m * part) if part > 1 / 32 else 0    # so much of their time is the hooks': so many of the interrupts fell into it
        for kind, k in (('longer', more), ('own', m - more)):
            if k:
                n[kind] += k
                where[kind, name(w)] += k
    # a hook in the place of a game routine that kept interrupts off as long is no worse than it (brief stretches are not all noted: they count whole)
    per = lambda ev, keep: sum(r['L'] for r in ev['OFF'] if r['L'] > NOTED and keep(r)) / max(1, ev['U'][-1]['u'] - ev['U'][0]['u'])
    mine = {who(r) for r in b['OFF']}
    gone, held = per(o, lambda r: who(r) not in mine and not r['K']), per(b, hooked)
    share = pb['frames'] / po['frames']
    paid = max(0, paid - round(po['extra'] / po['frames'] * n['hook']))       # a game that calls its routine itself pays none of them
    out = dict(n, frames=pb['frames'], lost=len(pb['lost']), late=paid, foreign=pb['foreign'], notes=[])
    out['hook'] = n['hook'] - paid
    brief = min(brief, out['hook'])
    if out['hook'] > brief and gone:
        out['hook'] = brief + round((out['hook'] - brief) * max(0.0, 1 - gone / max(gone, held)))
        out['notes'].append('the original keeps interrupts off %.2f ms an update where the hooks now do for %.2f ms' % (gone / 28e3, held / 28e3))
    over = lambda x, y: max(0, round(x - 1.1 * y * max(1, share)))       # noqa: E731 - than the original's own, and a tenth
    out['stall'] = over(n['stall'], sum(r is None for _, r, _ in po['lost']))
    if not handlers:
        out['notes'].append('not judged: whether the game\'s routine runs (the original took no interrupt)')
    elif pb['missed_out'] > max(SLACK, pb['taken_out'] // 10):
        out['notes'].append('not judged: whether the game\'s routine runs (outside the hooks too the build takes interrupts without a run of it at '
                            'the original\'s address)')
    else:
        out['not_run'] = over(pb['missed'], po['missed'])
        out['twice'] = over(pb['extra'], po['extra'])
    out['bank'] = len(b['BAD'])
    if b['BAD']:
        out['notes'].append('the routine met the wrong page at 0x%04X' % (b['BAD'][0]['A'] & 0xFFFF))
    if handlers and any(r['K'] and pages(r)[0] != 255 for r in b['IE']):
        out['notes'].append('not judged: whether the routine reads the ROM while a hook has it switched away')
    out['where'] = [[k, w, m] for x in BLAMED + ('unsure', 'own') for (k, w), m in [y for y in where.most_common() if y[1] and y[0][0] == x][:4]]
    return out


SAID = (('hook', 'lost while a hook held interrupts off'), ('longer', 'lost because a hook made the game\'s own stretch longer'),
        ('stall', 'lost with interrupts on (a DMA copy, or an instruction that long)'), ('not_run', 'taken without a run of the game\'s routine'),
        ('twice', 'runs of the game\'s routine too many'), ('bank', 'runs of it inside a hook that met another page than the game\'s'))


def judge(c):
    """causes() -> ('PASS' | 'WARNS' | 'LOSES' | 'CANNOT SAY', words)."""
    blamed = sum(c[k] for k in BLAMED)
    at = lambda k: ', '.join('%s: %d' % (w, m) for kind, w, m in c['where'] if kind == k)
    words = ['the build lost %d of %d frame interrupts' % (c['lost'], c['frames']) + (', a hook took %d of them at its exit' % c['late'] if c['late'] else '')]
    words += ['%d %s%s' % (c[k], said, ' (%s)' % at(k) if at(k) else '') for k, said in SAID if c[k]]
    if c['own']:
        words.append('%d in the game\'s own stretches with interrupts off, as long as in the original (%s): phase, no fault' % (c['own'], at('own')))
    if c['unsure']:
        words.append('%d NOT JUDGED: the original\'s run shows no such stretch, or no equal one in the same state (%s)' % (c['unsure'], at('unsure')))
    words = '; '.join(words + c['notes'])
    if c['foreign'] > SLACK:
        return 'CANNOT SAY', words + '; more than one a frame, the build has interrupts of its own'
    if blamed > SLACK:
        return 'WARNS' if blamed < TINY * c['frames'] else 'LOSES', words
    return 'CANNOT SAY' if c['unsure'] > max(SLACK, TINY * c['frames']) else 'PASS', words


def file_byte(prog):
    """-> read(address, page): the byte of a .nex or .z80 at that place, None where the file has none."""
    if prog.lower().endswith('.nex'):
        from .nextboot import nex_screen_size
        from .z80tonex import BANK_FILE_ORDER
        d = open(prog, 'rb').read()
        have = [b for b in BANK_FILE_ORDER if b < 112 and d[18 + b]]
        at = {b: 512 + nex_screen_size(d[10]) + 0x4000 * i for i, b in enumerate(have)}
        return lambda a, p: d[at[p >> 1] + (p & 1) * 0x2000 + (a & 0x1FFF)] if p >> 1 in at else None
    from skoolkit.snapshot import Snapshot
    snap = Snapshot.get(prog)
    big = len(snap.ram(-1)) == 0x20000

    def get(a, p):
        if big:
            return snap.memory.banks[p >> 1][(p & 1) * 0x2000 + (a & 0x1FFF)] if p >> 1 < 8 else None
        base = {5: 0x4000, 2: 0x8000, 0: 0xC000}.get(p >> 1)
        return None if base is None else snap.memory[base + (p & 1) * 0x2000 + (a & 0x1FFF)]
    return get


def differs(original, build):
    """changed() for causes(): one of the 4 bytes up to the DI's own is another in the build's file, or only one file has them."""
    o, b = file_byte(original), file_byte(build)
    return lambda a, p: any(o(x, p) != b(x, p) for x in range(max(a & ~0x1FFF, a - 3), a + 1))


def selfcheck():
    """Planted runs: updates of two frames with one stretch of 5 ms with interrupts off each, which the interrupt misses or always meets by where
    the update begins. -> failures."""
    t, game, own = FRAMES[1], (0x9000, 4), 140000
    page = (255 << 24 | 255 << 16 | 10 << 8 | 11, 4 << 24 | 5 << 16 | 1)

    def run(begin, length=own, at=game, hook=0, more=(), routine=1, pages=page, late=False, n=600, step=0, met=0):
        """begin: the stretch's start in the update; more: a second one (start, length, (address, page)); routine: its runs for one interrupt inside
        the hook, which covers the interrupt of every second frame; step: cycles an update is longer than two frames."""
        rec = []
        for u in range(1, n + 1):
            c = u * (2 * t + step)
            rec.append((c, 'U', dict(u=u, F=c // t, C=c)))
            for b, m, (a, p), h in ((begin, length, at, hook),) + tuple((x + (1,)) for x in more):
                rec.append((c + b + m, 'OFF', dict(A=a, P=p, K=0, H=h, C=c + b, L=m, U=u)))
        off = [(r['C'], r['C'] + r['L']) for _, _, r in rec if 'L' in r]
        off = {k: e for a, e in off for k in range(a // t, e // t + 1) if a <= k * t + 40 and e > k * t + 296}
        for k in range(2, 2 * n + 2):
            c, inside = k * t + 40, k % 2
            if k in off:
                rec += [(off[k] + 90, 'IE', dict(C=off[k] + 90, K=0, ML=page[0], MH=page[1]))] if late else []
                continue
            rec.append((c, 'IA', dict(C=c, U=k // 2, K=inside)))
            rec += [(c + 60, 'IE', dict(C=c + 60 + i, K=inside, ML=(pages if inside else page)[0], MH=(pages if inside else page)[1]))
                    for i in range(routine if inside else 1)]
            rec += [(c + 900, 'BAD', dict(C=c + 900, N=1, A=0x7000))] if met and inside else []
            rec.append((c + 20000, 'OFF', dict(A=0x8000, P=255, K=1, H=inside, C=c, L=20000, U=k // 2)))
        return sort([(tag, r) for _, tag, r in sorted(rec, key=lambda x: x[0])])
    misses, meets = 100000, t - 70000
    orig, my = run(misses), (0x2100, 40)
    other = (page[0] - 1, page[1])                             # another page in slot 3
    alike = lambda u: u                                        # noqa: E731
    want = (
        ('the original delayed: its own stretch meets the interrupt', run(meets), {}, 'PASS', 'own'),
        ('a hook with a long DI', run(misses, more=[(meets, own, my)]), {}, 'LOSES', 'hook'),
        ('... that takes the lost one at its exit', run(misses, more=[(meets, own, my)], late=True), {}, 'PASS', 'late'),
        ('a hook in the place of the routine, off as long', run(meets, at=my, hook=1), {}, 'PASS', None),
        ('... off twice as long', run(meets, 2 * own, at=my, hook=1), {}, 'LOSES', 'hook'),
        ('a DI in the game\'s memory where the build changed it', run(misses, more=[(meets, own, (0xB200, 5))]), {}, 'LOSES', 'hook'),
        ('the game\'s own stretch made longer', run(t - 200000, 2 * own, hook=1), {}, 'LOSES', 'longer'),
        ('... with no state bytes, by the share', run(misses, 2 * own, hook=1, step=1000), dict(exact=False), 'LOSES', 'longer'),
        ('no state bytes and as long as ever', run(misses, hook=1, step=1000), dict(exact=False), 'PASS', 'own'),
        ('the routine not run in a hook', run(misses, routine=0), {}, 'LOSES', 'not_run'),
        ('the routine run twice', run(misses, routine=2), {}, 'LOSES', 'twice'),
        ('the routine under a wrong page', run(misses, pages=other, met=1), {}, 'LOSES', 'bank'),
        ('another page where the routine never looks', run(misses, pages=other), {}, 'PASS', None),
        ('two scenes: a hook in a stretch with nothing alike to hold it to', run(meets, hook=1), dict(same=lambda u: None), 'CANNOT SAY', 'unsure'),
        ('a stretch the original never showed', run(misses, more=[(meets, own, (0xC000, 0))]), {}, 'CANNOT SAY', 'unsure'),
    )
    bad = []
    for name, b, kw, verdict, kind in want:
        c = causes(orig, b, kw.pop('same', alike), lambda a, p: a == 0xB200, **kw)
        got = judge(c) if 'error' not in c else (c['error'], '')
        if got[0] != verdict or kind and not c[kind] or verdict == 'CANNOT SAY' and 'NOT JUDGED' not in got[1]:
            bad.append('irqcause: %s: %s' % (name, got))
    top = 1 << 31                                               # the clock's 32 bits run out inside a stretch
    if [r['C'] for k in ('OFF', 'U') for r in sort([('U', dict(C=top - 9)), ('OFF', dict(C=top - 5, L=20)), ('U', dict(C=30 - top))])[k]] != [
            top - 5, top - 9, top + 30]:
        bad.append('irqcause: the clock where its 32 bits run out')
    if [wrong_slots(run(misses, pages=x)['IE']) for x in (page, other)] != [[], [3]]:
        bad.append('irqcause: the pages at the routine\'s entry')
    return bad
