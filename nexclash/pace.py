"""`python -m nexclash.pace BUILD.nex --original ORIG [--probe ADDR] [--profile P.json] [--updates 600]` - penalty meter.

Runs the original and the build in headless JNext with the SAME input KEYED TO GAME UPDATES: a game update
is one execution of the probe address (a routine the game runs once per update: its main loop's head, the
blit). After the start keys, every random hold starts and ends at an update count, so the two runs reach
the same game state at the same update whatever their pace, and the time between two updates is the cost
of the same game work (pilot three_weeks pace, 2026-11-04). No probe: an automatic main-loop detector
plays the original once with JNext's profiler, counts the candidates exactly in a second pass, and takes
the commonest once-per-update count's lowest address (say which; a per-game probe is better).

Counting starts at the first probe hit after the last start key (gate()): passes of a title or a menu are no updates, and no
play key falls into them. With the profile's `align` addresses (the notes' `Pace state`) it starts at the first pass after
that at which one of these bytes has changed: the game's own first step, the same moment in both runs.

Measured per run: master cycles per update (pace), per second AY data writes (music tempo), port 0xFE
writes, interrupts taken, hook time from NR 7 (cycles with the CPU speed non-zero: every engine switches to
28 MHz on hook entry; hooks at 3.5 MHz read 0), the share of time with interrupts held off (IFF1 sampled on
20 lines a frame) and the longest gap between two interrupts taken (a held-off music interrupt). Phases: windows of --window updates, sorted by the ORIGINAL's time per update:
quiet = the fastest third, busy = the slowest third. Penalty = build time / original time - 1 over the same
updates. With the profile's `state` addresses the runs are checked to be in lockstep at every update;
the penalty is computed only up to the first difference; when that comes early (random numbers stirred by the hooks'
time) more runs with other seeds follow, up to SEEDS, their equal stretches together, and under LEAST_S seconds of them is
"not measured" unless they hold the updates asked for. With its `reach` addresses (some of `state`: position,
score) a run in which none of them changes is "not measured: keys did not reach play". A probe hit under 20,000 T
after the one before, with an interrupt taken between, is warned of as a JNext duplicate.

Prints the table (pace/RESULT.txt, the lines a proof record quotes) and writes pace/pace.json. Warns when
the penalty is beyond +-limit % (2: slower, or faster than the original's pace) or interrupts are held off
over 5 ms longer than in the original; never refuses. docs/CHECKS.md.

A game whose random numbers hang on R or on time plays two different games, and the state bytes part at once. The notes' line
`- Pace constant: 0xAFFB: LD A,R: <what it feeds>` (the profile's `constant`, or --constant) names the read. With it the real files' figure
counts only where `state` bytes held both runs in one game. Where the states part, or none are named (never for keys that miss play or a stop),
the same bytes are changed in throwaway copies of both files (OUT/copies), which give the figure. The value is this tool's, never the notes'.
The real files must still have run all their updates, and their hooks may take at most COPY_MORE times the copies' an update, else the copies show an easier game: not measured.
The result line says it is from copies. The simulator's figure of the real files counts beside it as always.

--core 3.03: JNext runs as core 3.02 (at 28 MHz every memory read waits one clock); with this it runs without these waits, as core 3.03.
To see how much of a penalty they are, never the figure a build is held to (the simulator's report gives both: nexclash/pacerun.py).
"""
import argparse
import collections
import json
import os
import re
from . import jnext as J
from . import irqcause, recorded, steady

MHZ28 = 28e6                      # JNext's CYCLE: the 28 MHz master clock (8 per T at 3.5 MHz)
DI_LINES = tuple(range(0, 311, 16))
NO_PASS = 3000                    # frames after the start keys with no pass at all: the run ends, "not measured" (the runner's profile)
SEEDS = 6                         # pairs of runs at most while the runs part early
LEAST_S = 10                      # s of the original's time in equal states: fewer after a difference are no measurement
CORE = {'3.02': (), '3.03': ('--experimental-core-30303',)}
CONSTANT = 0x5A                   # what a read named by `Pace constant` gives in the copies
COPY_MORE = 1.25                  # the real build's hook time an update over the copies': above it the copies are an easier game
LONG_HOLD = 50                    # frames: a start key held longer (through menus) counts until its release
IRQ_SLACK = 2                     # interrupts the build may lose over the original's share before it is a fault
IRQ_SHARE = 0.10                  # ... and this part more of what the original loses itself (two runs, two games)
IRQ_TINY = 0.005                  # a loss under this share of the frames compared: a warning, not a fault
IRQ_LEAST = 500                   # frames compared in one scene below which nothing is said
IRQ_SPAN = 50                     # frames of a stretch
IRQ_SAME = 0.75                   # share of the screen samples (jnext.SCENE) alike: the two runs show one scene
IRQ_TELLING = 8                   # ... and of those that change at all in the original's run, when there are so many: black beside black says nothing
SHIFTS = 6                        # updates one run may have counted before the other's first (a pass of a menu): tried when the states part at once
DUP_T = 20000                     # T: a second probe hit closer than this around an interrupt is suspect (Booty's guard)


def gate(prof, orig=False):
    """The frame the update count opens (from the program's start), 0 without start keys: the last start key's press, so that play
    that starts while it is down is counted from its first pass in both runs; a long hold's release."""
    keys = prof.get('start_orig', prof.get('start', [])) if orig else prof.get('start', [])
    return max([f + (d if d > LONG_HOLD else 0) for f, _, d in keys] or [0])


def script(prog, prof, probe, updates, seed, orig, max_frames, state=(), candidates=None, frames=None, stamps=False, handlers=(), extra=''):
    s = J.Script(J.start_frame(prog))
    s.var('u')
    s.start_line(prog)
    s.start_keys(prof, orig)          # by frame, never gated on the update count: a pass that runs on the title already
    #                                   (u > 0) must not swallow the keys that leave it (preliminary_monty B2)
    s.rule(J.counters(DI_LINES if candidates is None else ()))
    if handlers:
        s.rule(J.entry_rules(handlers))
    s.rule(extra)
    if candidates is not None:                # detector pass 2: exact counts after play_from
        p0 = prof.get('play_from_orig', prof.get('play_from', 0)) if orig else prof.get('play_from', 0)
        s.frame_input(J.schedule(prof, frames, seed, orig))
        for i, a in enumerate(candidates):
            if stamps:                        # every run of it with its clock (hits())
                s.rule('on execute %d when FRAME >= %d do\n  log "HIT A=%d C=${CYCLE}"\nend\n' % (a, p0 + s.off, a))
                continue
            s.var('c%d' % i)
            s.rule('on execute %d when FRAME >= %d do\n  set c%d = c%d + 1\nend\n' % (a, p0 + s.off, i, i))
        if not stamps:
            s.at(frames, ''.join('  log "CC A=%d N=${c%d}"\n' % (a, i) for i, a in enumerate(candidates)))
        s.exit_at(frames)
        return s.text()
    st = ''.join(' S%d=${mem[%d]}' % (i, a) for i, a in enumerate(state))
    # A banked game and a hook can execute different code at the same address.
    # Re-arm after a real game instruction so an interrupt on the probe cannot
    # count the same update twice. Apply that guard to keyed input as well.
    conds = [c for c in [page_guard(s, prog, probe)] if c]
    rearm = 'probe_rearm' in prof
    if rearm:
        s.var('armed', 1)
        opcode = J.num(prof['probe_opcode'])
        conds.append('armed == 1 and mem[%d] == %d' % (probe, opcode))
        s.rule('on execute %d when mem[%d] == %d do\n  set armed = 1\nend\n' %
               (J.num(prof['probe_rearm']), probe, opcode))
    opens = gate(prof, orig)
    align = [J.num(x) for x in prof.get('align') or ()]
    if opens or align:                        # title and menu passes are no updates, and no play key is pressed in them
        before = ' when ' + ' and '.join(conds + ['go == 0'])
        s.var('go')
        s.var('early')                        # the passes left out, in the CNT lines
        if align:                             # from the first change of one of these bytes on: the game's own first step
            s.var('open', 0 if opens else 1)
            s.var('kept')
            if opens:
                s.at(opens, '  set open = 1\n')
            for i in range(len(align)):
                s.var('a%d' % i)
            s.rule('on execute %d%s and open == 1 and kept == 1 and (%s) do\n  set go = 1\nend\n' % (
                probe, before, ' or '.join('mem[%d] != a%d' % (a, i) for i, a in enumerate(align))))
            s.rule('on execute %d%s and open == 1 and kept == 0 do\n%s  set kept = 1\nend\n' % (
                probe, before, ''.join('  set a%d = mem[%d]\n' % (i, a) for i, a in enumerate(align))))
        else:
            s.at(opens, '  set go = 1\n')
        s.rule('on execute %d%s do\n  set early = early + 1\nend\n' % (probe, before))
        conds.append('go == 1')
    guard = ' when ' + ' and '.join(conds) if conds else ''
    s.rule('on execute %d%s do\n  set u = u + 1\n  log "U u=${u} F=${FRAME} C=${CYCLE} %s%s%s"\nend\n' % (probe, guard, J.CNT, st, J.SCENE))
    if prof.get('first'):             # a pass that runs only while a key is held (sir_fred's draw): input keyed to the update count
        p0 = prof.get('play_from_orig', prof.get('play_from', 0)) if orig else prof.get('play_from', 0)     # alone never starts it
        s.var('pre')
        s.at(p0, J.down(prof['first']) + '  set pre = 1\n', when='u == 0')
        s.at(p0 + NO_PASS, '  exit 0\n', when='u == 0')          # play never started: 20 minutes of the shared emulator for nothing (marsport)
        s.rule('on execute %d%s u == 1 and pre == 1 do\n%s  set pre = 0\nend\n' % (probe, guard + ' and' if guard else ' when', J.up(prof['first'])))
    s.update_input(J.schedule(prof, updates, seed, orig, unit='update'), probe, guard=guard)
    if rearm:
        s.rule('on execute %d%s do\n  set armed = 0\nend\n' % (probe, guard))
    s.rule('on frame when FRAME %% 50 == 0 do\n  log "CNT F=${FRAME} C=${CYCLE} U=${u}%s %s"\n  set mg = 0\nend\n' % (
        ' E=${early}' if opens or align else '', J.CNT))
    s.rule('on execute %d when u == %d do\n  exit 0\nend\n' % (probe, updates + 1))
    s.exit_at(max_frames)
    return s.text()


def page_guard(s, prog, probe):
    """A probe hit counts only while the probe's slot maps the game's own page (as pacerun.game_page): a hook that maps
    its state page there during each call can have its own code at the probe address. Slots 2-5: the page mapped at the
    program's start (the START line's PC; none known: no test); slots 6/7: the page the last 0x7FFD write left there
    (the Next maps the 128K bank into MMU 6/7; no write yet: no test). Slots 0/1 (ROM): no test. Adds the rules to
    s. -> a `when` condition or ''."""
    slot = probe >> 13
    if slot < 6:
        pc = J.nex_pc(prog) if slot >= 2 else None
        if pc is None:
            return ''
        s.var('gp', 256)
        s.rule('on execute %d once do\n  set gp = mmu[%d]\nend\n' % (pc, slot))
    else:
        s.var('gp', 256)
        s.rule('on io_write mask 0xC002 value 0x4000 do\n  set gp = mmu[%d]\nend\n' % slot)
    return '(gp == 256 or mmu[%d] == gp)' % slot


def detect(orig, prof, card, home, work, seed, frames=3000, build=None):
    """Automatic main-loop detector -> (address, note)."""
    d = os.path.join(work, 'detect_profile')
    sc = J.Script(J.start_frame(orig))
    sc.start_keys(prof, True)
    sc.frame_input(J.schedule(prof, frames, seed, True))
    sc.exit_at(frames)
    p = J.launch(orig, sc.text(), d, frames, card, home, ['--profile', '--profile-output', 'prof.dat'])
    p.wait()
    tot = collections.Counter()
    for ln in open(os.path.join(d, 'prof.dat')):
        f = ln.split()
        if len(f) == 3:
            tot[int(f[1], 16)] += int(f[2])
    span = frames - prof.get('play_from_orig', prof.get('play_from', 0))
    cand = sorted(a for a, t in tot.items() if 0x4000 <= a < 0xC000 and 4 * span // 25 <= t <= 23 * span)
    if len(cand) > 400:                       # keep it cheap (each rule slows JNext): an even sample
        cand = cand[::len(cand) // 400 + 1]
    counts = {}
    for tag, prog, o in (('orig', orig, True),) + ((('build', build, False),) if build else ()):
        dd = os.path.join(work, 'detect_' + tag)
        J.launch(prog, script(prog, prof, None, 0, seed, o, 0, candidates=cand, frames=frames), dd, frames,
                 card, home).wait()
        counts[tag] = {r['A']: r['N'] for t, r in J.records(os.path.join(dd, 'run.log'), ('CC',))}
    co = counts['orig']
    ok = {a: n for a, n in co.items() if span / 25 <= n <= span and (not build or counts['build'].get(a, 0) > 0)}
    if not ok:
        return None, 'no candidate executed between 2 and 50 times a second in play'
    mode, k = collections.Counter(ok.values()).most_common(1)[0]
    a = min(x for x, n in ok.items() if n == mode)
    with open(os.path.join(work, 'detect.json'), 'w', encoding='utf-8') as f:
        json.dump({'%04X' % x: n for x, n in ok.items()}, f)
    return a, 'automatic: 0x%04X, %d executions in %d frames of play (%.1f/s), shared by %d candidate addresses' % (
        a, mode, span, mode * 50.0 / span, k)


FRAME = MHZ28 / 50


def beat(clocks):
    """(share of the runs in bursts, how uneven the others are, the usual gap in frames) of one address's runs: once per game loop is an even
    beat (1.4 in The Sacred Armour of Antiriad), once per figure comes in bursts or unevenly (3 there)."""
    gaps = sorted((b - a) / FRAME for a, b in zip(clocks, clocks[1:]))
    if len(gaps) < 20:
        return 1.0, 99.0, 0.0
    lo, mid, hi = (gaps[len(gaps) * k // 10] for k in (1, 5, 9))
    return sum(g < 0.3 * hi for g in gaps) / len(gaps), hi / max(lo, 1e-9), mid


def steadiest(hits, burst=0.1):
    """{address: clocks} -> the addresses that mark the game's loop, best first: no bursts, an even beat; of the evenest the one that runs most, then
    the lowest. One that follows the interrupt alone (every frame to 2 %) would call any build full speed: never taken."""
    ok = {}
    for a, c in hits.items():
        share, uneven, mid = beat(c)
        if share <= burst and uneven <= 2 and not (uneven < 1.05 and abs(mid - 1) < 0.02):
            ok[a] = (uneven, len(c))
    best = min((u for u, _ in ok.values()), default=0)
    return sorted(ok, key=lambda a: (ok[a][0] > 1.15 * best, -ok[a][1], a))


def other(orig, prof, card, home, work, seed, frames):
    """Another address out of what detect() counted in `work`, for one that comes in bursts: one more run of the original notes when the lowest
    address of each count runs -> steadiest()."""
    try:
        n = {int(a, 16): c for a, c in json.load(open(os.path.join(work, 'detect.json'), encoding='utf-8')).items()}
    except (OSError, ValueError):
        return []
    size = collections.Counter(n.values())
    cand = [min(a for a in n if n[a] == c) for c, _ in size.most_common(60)]
    d = os.path.join(work, 'detect_hits')
    J.launch(orig, script(orig, prof, None, 0, seed, True, 0, candidates=cand, frames=frames, stamps=True), d, frames, card, home).wait()
    hits = collections.defaultdict(list)
    for _, r in J.records(os.path.join(d, 'run.log'), ('HIT',)):
        hits[r['A']].append(r['C'])
    return steadiest(hits)


def constant_place(text):
    """'0xAFFB: LD A,R: the dice' or '0xC123 bank 3: ...' (a 128K game's bank at 0xC000) -> (address, bank or None). ValueError without words."""
    m = re.match(r'\s*(?:0x|\$)?([0-9A-Fa-f]{4})(?:\s+bank\s+([0-7]))?\s*:\s*(\S.*)$', text or '')
    if not m or len(m.group(3).split()) < 3 or int(m.group(1), 16) < 0x4000 or m.group(2) and int(m.group(1), 16) < 0xC000:
        raise ValueError('`Pace constant` reads `0xADDRESS: <the read, and what it feeds>` (above 0xC000 of a 128K game `0xADDRESS bank N: ..`), not %r' % text)
    return int(m.group(1), 16), None if m.group(2) is None else int(m.group(2))


def constant_code(b, value=CONSTANT):
    """The bytes of a read of R or of a memory cell -> as many bytes that load `value` instead, None for any other instruction."""
    if b[:2] == b'\xED\x5F':                                       # LD A,R
        return bytes([0x3E, value])
    if b[0] == 0x3A:                                               # LD A,(nn)
        return bytes([0x3E, value, 0])
    if b[0] == 0x2A:                                               # LD HL,(nn)
        return bytes([0x21, value, value])
    if b[0] == 0xED and b[1] in (0x4B, 0x5B, 0x6B):                # LD BC / DE / HL,(nn)
        return bytes([b[1] - 0x4A, value, value, 0])
    return None


def constant_copy(prog, place, out):
    """A copy of a .nex or .z80 with the read at `place` (constant_place()) made constant -> (the read's bytes, the new ones). ValueError when the
    bytes there are no such read, or the file does not hold that memory."""
    a, bank = place
    if bank is None:
        bank = {1: 5, 2: 2, 3: 0}[a >> 14]
    name = os.path.basename(prog)
    if prog.lower().endswith('.nex'):
        from .nextboot import nex_screen_size
        from .z80tonex import BANK_FILE_ORDER
        d = bytearray(open(prog, 'rb').read())
        if d[:4] != b'Next' or not d[18 + bank]:
            raise ValueError('%s holds no bank %d' % (name, bank))
        at = 512 + nex_screen_size(d[10]) + 0x4000 * sum(1 for b in BANK_FILE_ORDER[:BANK_FILE_ORDER.index(bank)] if d[18 + b]) + (a & 0x3FFF)
        was = bytes(d[at:at + 4])
        new = constant_code(was)
        if new:
            d[at:at + len(new)] = new
            open(out, 'wb').write(d)
    else:
        from skoolkit.snapshot import Snapshot
        snap = Snapshot.get(prog)
        big = len(snap.ram(-1)) == 0x20000
        put, at = (snap.memory.banks[bank], a & 0x3FFF) if big else (snap.memory, a)
        was = bytes(put[at:at + 4])
        new = constant_code(was)
        if new:
            for i, v in enumerate(new):
                put[at + i] = v
            snap.write(out)
    if not new:
        raise ValueError('%s: %s at 0x%04X is no read of R or of a memory cell (LD A,R / LD A,(nn) / LD HL,(nn) / LD BC or DE,(nn))' % (
            name, was.hex(' ').upper(), a))
    return was[:len(new)], new


def constant_pair(original, build, place, folder):
    """Copies of both files with the same read made constant -> (original's copy, build's copy, words). ValueError: not that read, or not the same in both."""
    os.makedirs(folder, exist_ok=True)
    got = []
    for tag, prog in (('original', original), ('build', build)):
        path = os.path.join(folder, tag + '_constant' + os.path.splitext(prog)[1].lower())
        got.append((path,) + constant_copy(prog, place, path))
    if got[0][1:] != got[1][1:]:
        raise ValueError('the read at 0x%04X is %s in the original and %s in the build' % (place[0], got[0][1].hex(' '), got[1][1].hex(' ')))
    return got[0][0], got[1][0], 'the read at 0x%04X (%s) made constant (%s) in both' % (place[0], got[0][1].hex(' ').upper(), got[0][2].hex(' ').upper())


def hook_ms(us):
    """Hook time (28 MHz) an update of a run's update rows."""
    return 1000.0 * (us[-1]['T28'] - us[0]['T28']) / MHZ28 / max(1, len(us) - 1) if us else 0.0


def copies_wanted(uo, ub, nstate, updates, reach):
    """May copies stand in for real files that gave no figure? None, or why not: only two whole runs of play, and where `Pace state` bytes
    are named, only when their states part."""
    if min(len(uo), len(ub)) < 0.9 * updates:
        return 'the real files made %d and %d of %d updates: they stop or never reach play' % (len(uo), len(ub), updates)
    if reach and any(reached(us, reach) is None for us in (uo, ub)):
        return 'the keys did not reach play in the real files'
    return None if not nstate or lockstep(uo, ub, nstate)[0] is not None else 'the real files stay in the same game'


def copies_easier(real, copied):
    """Why the copies' figure does not speak for the real build (hook time an update of each), or None."""
    if real > COPY_MORE * copied + 0.2:
        return 'the real build\'s hooks take %.2f ms an update, the copies\' %.2f ms: the copies play an easier game' % (real, copied)
    return None


def load(d):
    rec = J.records(os.path.join(d, 'run.log'), ('U', 'CNT'))
    return J.unwrap([r for t, r in rec if t == 'U']), J.unwrap([r for t, r in rec if t == 'CNT'])


def early(cnt):
    """The passes of a run before its count opened (menus, titles)."""
    return max((r.get('E', 0) for r in cnt), default=0)


def windows(uo, ub, w, upto):
    """[(u0, u1, original cycles, build cycles, build T28 cycles)] over update windows of w."""
    out = []
    for a in range(1, upto - w + 1, w):
        b = a + w
        if b > upto:
            break
        to = uo[b - 1]['C'] - uo[a - 1]['C']
        tb = ub[b - 1]['C'] - ub[a - 1]['C']
        out.append((a, b, to, tb, ub[b - 1]['T28'] - ub[a - 1]['T28'], uo[b - 1]['T28'] - uo[a - 1]['T28']))
    return out


def summary(ws):
    to, tb = sum(x[2] for x in ws), sum(x[3] for x in ws)
    n = sum(x[1] - x[0] for x in ws)
    return dict(updates=n, orig_s=to / MHZ28, build_s=tb / MHZ28, penalty=100.0 * (tb / to - 1) if to else 0.0,
                hook_ms=1000.0 * sum(x[4] for x in ws) / MHZ28 / max(n, 1), orig_hook_ms=1000.0 * sum(x[5] for x in ws) / MHZ28 / max(n, 1))


def phases(ws):
    """all / quiet / busy (thirds by the original's time per update) / the worst window by penalty."""
    srt = sorted(ws, key=lambda x: x[2])
    k = max(1, len(srt) // 3)
    out = [('all', summary(ws)), ('quiet (fastest third)', summary(srt[:k])), ('busy (slowest third)', summary(srt[-k:]))]
    worst = max(ws, key=lambda x: x[3] / x[2] if x[2] else 0)
    out.append(('worst window u%d-%d' % (worst[0], worst[1] - 1), summary([worst])))
    return out


def rates(cnt, u0_frame):
    c = [r for r in cnt if r['F'] >= u0_frame]
    if len(c) < 2:
        return {}
    a, b = c[0], c[-1]
    sec = (b['F'] - a['F']) / 50.0
    fr = b['F'] - a['F']
    cyc = b['C'] - a['C']
    worst = max(((y['T28'] - x['T28']) / max(1, y['C'] - x['C']) for x, y in zip(c, c[1:])), default=0)
    return dict(updates=(b['U'] - a['U']) / sec, AY=(b['AY'] - a['AY']) / sec, BP=(b['BP'] - a['BP']) / sec,
                INT=(b['INT'] - a['INT']) / sec, hook=100.0 * (b['T28'] - a['T28']) / cyc if cyc else 0,
                hook_worst=100.0 * worst, DI=100.0 * (b['DI'] - a['DI']) / (fr * len(DI_LINES)) if fr else 0,
                gap=1000.0 * max(r.get('MG', 0) for r in c[1:]) / MHZ28)


def interrupts(cnt, u0_frame):
    """Frame interrupts over a run's play: the frames and the interrupts the CPU took in them (one is raised a frame; one that finds
    interrupts off for its whole pulse, about 32 T of the CPU, is lost), and the longest gap between two since the run's start (ms)."""
    c = [r for r in cnt if r['F'] >= u0_frame]
    if len(c) < 2:
        return None
    return dict(frames=c[-1]['F'] - c[0]['F'], taken=c[-1]['INT'] - c[0]['INT'], gap=round(1000.0 * max(r.get('MG', 0) for r in c[1:]) / MHZ28, 1))


def telling(rows):
    """The screen samples that change over a run's rows: the ones that can tell two scenes apart (few: none, every sample counts the same)."""
    keys = [k for k in (rows[0] if rows else ()) if k[0] == 'G' and any(r.get(k) != rows[0][k] for r in rows)]
    return keys if len(keys) >= IRQ_TELLING else []


def same_scene(o, b, tell=()):
    """Two rows' screen samples alike, over all of them and over the telling() ones (no samples: taken as alike)."""
    keys = [k for k in o if k[0] == 'G' and k in b]
    return all(not ks or sum(o[k] == b.get(k) for k in ks) >= IRQ_SAME * len(ks) for ks in (keys, tell))


def update_shift(uo, ub, nstate, window=20):
    """The build's updates that belong to the original's: 0, or s when the states part at once (under two windows) and the build's update u + s
    has the original's state at u for longer (one run counted a pass of the menu more)."""
    def run(s):
        n = 0
        for x, y in zip(uo[max(0, -s):], ub[max(0, s):]):
            if any(x.get('S%d' % k) != y.get('S%d' % k) for k in range(nstate)):
                break
            n += 1
        return n
    if not nstate or run(0) >= min(2 * window, len(uo), len(ub)):
        return 0
    best = max(range(-SHIFTS, SHIFTS + 1), key=lambda s: (run(s), -abs(s)))
    return best if run(best) >= 2 * window else 0


def shifted(us, cnt, n):
    """A run's rows without its first n updates, the others numbered from 1."""
    return ([dict(r, u=r['u'] - n) for r in us[n:]], [dict(r, U=r['U'] - n) for r in cnt]) if n > 0 else (us, cnt)


def irq_stretches(pairs, nstate=0):
    """pairs: rows (original, build) of the same moments of the two runs, in order (the same game update, or the same frame of play).
    -> the stretches of IRQ_SPAN frames in which both runs are in one scene: [(first pair, last pair)]. With `Pace state` bytes the
    first difference ends the comparison. Left out: a stretch whose screens differ at its end, and one in which one run takes almost
    no interrupt (the game's own freeze or a screen with interrupts off) and the other most, with the stretches beside it."""
    out, frozen, a = [], set(), 0
    tell = telling([p[0] for p in pairs])
    for j in range(1, len(pairs)):
        if pairs[j][0]['F'] - pairs[a][0]['F'] < IRQ_SPAN:
            continue
        if nstate and any(x.get('S%d' % k) != y.get('S%d' % k) for x, y in pairs[a:j + 1] for k in range(nstate)):
            break
        share = [max(pairs[j][s]['INT'] - pairs[a][s]['INT'], pairs[j][s].get('NH', 0) - pairs[a][s].get('NH', 0))
                 / max(1, pairs[j][s]['F'] - pairs[a][s]['F']) for s in (0, 1)]
        if min(share) < 0.1 and max(share) > 0.5:
            frozen.add(len(out))
        out.append((a, j, same_scene(*pairs[j], tell)))
        a = j
    return [(a, j) for i, (a, j, same) in enumerate(out) if same and not frozen & {i - 1, i, i + 1}]


def irq_sums(pairs, stretches, side):
    """One run's frames, interrupts `accepted` by the CPU and `entries` of the game's routine over the stretches."""
    got = dict(frames=0, accepted=0, entries=0)
    for a, b in stretches:
        x, y = pairs[a][side], pairs[b][side]
        got['frames'] += y['F'] - x['F']
        got['accepted'] += y['INT'] - x['INT']
        got['entries'] += y.get('NH', 0) - x.get('NH', 0)
    return got


def irq_of(pairs, nstate=0, gaps=((), ())):
    """pairs as irq_stretches() -> {'original': .., 'build': ..} for irq_judge(), or None. gaps: each run's rows with MG (the longest
    time between two accepted interrupts). `taken`: the accepted ones, and in the build those a hook took itself: the entries of the
    routine over the accepted ones, less the original's (a game that calls the routine from its own code does so in both)."""
    st = irq_stretches(pairs, nstate)
    out = {}
    for side, tag in enumerate(('original', 'build')):
        end = pairs[st[-1][1]][side]['F'] if st else 0
        rows = [r.get('MG', 0) for r in list(gaps[side]) + [p[side] for p in pairs] if r['F'] <= end]
        out[tag] = dict(irq_sums(pairs, st, side), gap=round(1000.0 * max(rows, default=0) / MHZ28, 1))
    if not pairs:
        return None
    o, b = out['original'], out['build']
    own = max(0, o['entries'] - o['accepted'])
    o['taken'] = o['accepted']
    b['taken'] = b['accepted'] + max(0, min(b['entries'] - b['accepted'] - own * b['frames'] // max(1, o['frames']), b['frames'] - b['accepted']))
    return out


def irq_figures(uo, co, ub, cb, nstate=0, entries=None, held=0):
    """irq_of() of a pair of runs by game update (both get the same keys at the same update), or None. `all`: the whole of each run's play,
    whatever it shows. `hints`: what the counts alone show to be wrong with the game's routine in the build (entries: its logged entries,
    None: they were not counted; held: frames whose interrupt's line found interrupts off in a hook)."""
    if not uo or not ub:
        return None
    b = {r['u']: r for r in ub}
    irq = irq_of([(r, b[r['u']]) for r in uo if r['u'] in b], nstate, (co[1:], cb[1:]))
    if irq is None:
        return None
    spans = {tag: [us[-1].get(k, 0) - us[0].get(k, 0) for k in ('F', 'INT', 'NH')] for tag, us in (('original', uo), ('build', ub))}
    own = max(0, spans['original'][2] - spans['original'][1])               # entries the game makes itself
    irq['all'] = {tag: dict(frames=f, lost=max(0, f - i - (max(0, e - i - own) if tag == 'build' else 0))) for tag, (f, i, e) in spans.items()}
    f, i, e = spans['build']
    irq['hints'] = [w for w, no in (('a hook holds interrupts off when %d of them come' % held, held > IRQ_SLACK),
                                    ('%d of %d taken without a run of the game\'s routine' % (i - e, i), entries is not None and i - e > IRQ_SLACK),
                                    ('%d runs of the game\'s routine in %d frames' % (e, f), e - own - f > IRQ_SLACK),
                                    ('its routine runs inside hooks with other pages mapped', bool(irqcause.wrong_slots(entries or ())))) if no]
    return irq


def irq_wanted(irq):
    """Does the plain count leave a question that the runs must be played again for (irqcause)? None, or why."""
    o, b = irq['original'], irq['build']
    if b.get('accepted', b['taken']) - b['frames'] > IRQ_SLACK or min(x['frames'] for x in irq['all'].values()) < IRQ_LEAST:
        return None
    if irq['hints']:
        return irq['hints'][0]
    verdict = irq_judge({k: v for k, v in irq.items() if k != 'cause'})[0]
    if verdict != 'PASS':
        return 'the build loses more' if verdict != 'CANNOT SAY' else 'the runs do not show the same scene for long enough'
    ao, ab = irq['all']['original'], irq['all']['build']
    rest, lost = ab['frames'] - b['frames'], ab['lost'] - (b['frames'] - b['taken'])
    return 'the build loses more where the runs show different scenes' if lost > IRQ_SLACK + (1 + IRQ_SHARE) * ao['lost'] / ao['frames'] * rest else None


def irq_judge(irq):
    """irq_of() -> ('PASS' | 'WARNS' | 'LOSES' | 'CANNOT SAY', words). With a `cause` (irqcause.causes()) that judges: a loss counts when a hook
    makes it, not when the game's own stretches with interrupts off fall on it by phase. Without (nothing to explain, or it could not be
    found): LOSES when in the same scene the build misses more than the original's share explains; WARNS under IRQ_TINY of the frames;
    CANNOT SAY under IRQ_LEAST frames compared, unless the build lost none at all."""
    o, b, cause = irq['original'], irq['build'], irq.get('cause')
    n = min(o['frames'], b['frames'])
    lo, lb = o['frames'] - o['taken'], b['frames'] - b['taken']
    words = 'over %d frames of one scene the original took %d of %d frame interrupts (longest gap %.1f ms), the build %d of %d (%.1f ms)' % (
        o['frames'], o['taken'], o['frames'], o['gap'], b['taken'], b['frames'], b['gap'])
    if n < IRQ_LEAST:
        words = 'only %d frames show the same scene in both runs (%d are needed): the two are not compared' % (n, IRQ_LEAST)
    if cause and not cause.get('error'):
        verdict, said = irqcause.judge(cause)
        return verdict, '%s; %s' % (said, words)
    if cause:
        words += '; why was not found: %s' % cause['error']
    if n < IRQ_LEAST:
        alone = irq.get('all', {}).get('build')
        if alone and alone['frames'] >= IRQ_LEAST and alone['lost'] <= IRQ_SLACK and not irq.get('hints'):
            return 'PASS', 'the build lost %d of %d frame interrupts in all its play; %s' % (alone['lost'], alone['frames'], words)
        return 'CANNOT SAY', words
    if b.get('accepted', b['taken']) - b['frames'] > IRQ_SLACK:
        return 'CANNOT SAY', words + ': more than one a frame, the build has interrupts of its own'
    expected = lo * b['frames'] / o['frames']
    if lb - expected > IRQ_SLACK + IRQ_SHARE * expected:
        tiny = lb - expected < IRQ_TINY * b['frames']
        return 'WARNS' if tiny else 'LOSES', '%s: %d lost that the original takes' % (words, round(lb - expected))
    if cause or irq.get('hints'):
        return 'CANNOT SAY', '; '.join([words] + irq.get('hints', []))
    return 'PASS', words


def irq_cause(play, files, folder, nstate, shift):
    """Play the pair again with every stretch with interrupts off noted -> irqcause.causes(). play(tag, prog, original?, rules, folder)
    -> the run's folder: the same script as before with these rules more."""
    hs = irqcause.handlers(os.path.join(folder, 'original'))
    rules = irqcause.watch(irqcause.read(os.path.join(folder, 'original'))['U'])
    slots = irqcause.wrong_slots(irqcause.read(os.path.join(folder, 'build'))['IE'])
    o, b = (irqcause.read(play('irq_' + tag, prog, tag == 'original', rules + irqcause.entry_log(hs, True, slots if tag == 'build' else ()),
                               folder)) for tag, prog in zip(('original', 'build'), files))
    if min(len(o['U']), len(b['U'])) < 2:
        return dict(error='the second pair of runs made no updates')
    ro, rb, tell = {r['u']: r for r in o['U']}, {r['u']: r for r in b['U']}, telling(o['U'])

    def same(u):
        x, y = ro.get(u - shift), rb.get(u)
        return u - shift if x and y and all(x.get('S%d' % k) == y.get('S%d' % k) for k in range(nstate)) and same_scene(x, y, tell) else None
    return irqcause.causes(o, b, same, irqcause.differs(*files), bool(hs), bool(nstate))


def replays(cnt):
    """Has a run entered the game's interrupt routine more often than the CPU accepted an interrupt?"""
    return bool(cnt) and cnt[-1].get('NH', 0) > cnt[-1].get('INT', 0) + IRQ_SLACK


def lockstep(uo, ub, nstate):
    if not nstate:
        return None, min(len(uo), len(ub))
    for i, (x, y) in enumerate(zip(uo, ub)):
        if any(x.get('S%d' % k) != y.get('S%d' % k) for k in range(nstate)):
            return i + 1, i
    return None, min(len(uo), len(ub))


def duplicates(us):
    """Probe hits that look like JNext firing an execute rule twice at one address around an accepted interrupt
    (lesson jnext-execute-probe-fires-twice): under DUP_T T states after the hit before, under half the run's
    median gap, and an interrupt taken in between. -> [(update, gap in T)]"""
    gaps = [(b['u'], b['C'] - a['C'], b.get('INT', 0) - a.get('INT', 0)) for a, b in zip(us, us[1:])]
    if not gaps:
        return []
    med = sorted(g for _, g, _ in gaps)[len(gaps) // 2]
    return [(u, g // 8) for u, g, i in gaps if i > 0 and g < 8 * DUP_T and 2 * g < med]


def undouble(us):
    """(the rows without the probe's doubled hits, how many were dropped). More than 1 in 20 flagged: they are the game's
    own short passes, not JNext's double firing, and all are kept."""
    dup = {u for u, _ in duplicates(us)}
    if not dup or len(dup) > max(2, len(us) // 20):
        return us, 0
    return [r for r in us if r['u'] not in dup], len(dup)


def reached(us, idx):
    """The first update at which one of the state bytes idx (indices into the profile's state list) differs from
    its value at the first update, or None: the input never changed them."""
    for r in us:
        if any(r.get('S%d' % k) != us[0].get('S%d' % k) for k in idx):
            return r
    return None


def table(prog_b, prog_o, probe, note, uo, ub, co, cb, nstate, window, limit, seed, reach=(), more=(), need=600, apart=()):
    """more: [(update rows of the original, of the build)] of further seeds' runs: their equal stretches count too; need: the updates
    asked for. reach: indices into the profile's state list of the bytes the input must change (its "reach" key). apart: updates at which
    the two runs show different screens (recorded.apart()): a window with one of them compares two different scenes and is left out."""
    raw = (('original', uo), ('build', ub))
    (uo, no), (ub, nb) = undouble(uo), undouble(ub)
    more = tuple((undouble(a)[0], undouble(b)[0]) for a, b in more)
    first, upto = lockstep(uo, ub, nstate)
    lines = ['PACE  %s (%s) vs %s (%s): probe 0x%04X (%s), input keyed to updates, seed %d' % (
        os.path.basename(prog_b), J.md5(prog_b)[:8], os.path.basename(prog_o), J.md5(prog_o)[:8], probe, note, seed)]
    for tag, us in raw:
        dup = duplicates(us)
        if dup:
            lines.append('WARNING: %s: the probe fired twice around an interrupt %d time(s), first at update %d (%d T '
                         'after the hit before): a JNext duplicate shifts the update count and the keyed input; guard the '
                         'probe or move it (lesson jnext-execute-probe-fires-twice)%s' % (tag, len(dup), dup[0][0], dup[0][1],
                         '; dropped from the count' if (no if tag == 'original' else nb) else ''))
    from .pacerun import BURST, burst_share
    share = burst_share([r['C'] for r in uo])
    if share > BURST:
        lines.append('WARNING: 0x%04X comes in bursts (%d %% of its passes follow another at once): it runs once a figure, not once a '
                     'game loop, and the ratio says little of the pace; `runner.py dryrun` names a steadier `- Pace pass:`' % (probe, round(100 * share)))
    if reach:
        got = [(tag, reached(us, reach)) for tag, us in (('original', uo), ('build', ub))]
        miss = [tag for tag, r in got if r is None]
        if miss:
            lines.append('RESULT: not measured: keys did not reach play: no "reach" byte changed in the %s run (%s '
                         'updates; start keys, a menu, or keys the game does not read?)' % (
                             ' and '.join(miss), ' / '.join(str(len(us)) for us in (uo, ub))))
            return lines, None
        lines.append('reach: input reached play: a "reach" byte changed at update %s' % ', '.join(
            '%d (frame %d) in the %s' % (r['u'], r['F'], tag) for tag, r in got))
    else:
        lines.append('reach: not checked (no "reach" addresses in the profile: bytes such as position or score '
                     'that the input must change)')
    if early(co) or early(cb):
        lines.append('count: opened after %d passes of the original and %d of the build (menus, the start keys): not updates' % (early(co), early(cb)))
    ws, used = [], 0
    for a, b in ((uo, ub),) + tuple(more):
        n = lockstep(a, b, nstate)[1]
        if n >= 2 * window:
            ws, used = ws + windows(a, b, window, n), used + 1
    if apart:
        kept = [w for w in ws if not any(w[0] <= u < w[1] for u in apart)]
        gone = [w for w in ws if w not in kept]
        lines.append('left out: %d of %d windows, the two runs show different screens there (updates %d to %d)%s' % (
            len(gone), len(ws), min(apart), max(apart), '; the build took %+.1f%% time in them (two scenes, no figure of its speed)'
            % summary(gone)['penalty'] if gone else ''))
        ws = kept
        if sum(x[2] for x in ws) < LEAST_S * MHZ28:
            lines.append('RESULT: not measured: the two runs show the same scene for %.1f s only (%d s are needed)' % (
                sum(x[2] for x in ws) / MHZ28, LEAST_S))
            return lines, None
    if first is not None and ws and sum(x[2] for x in ws) < LEAST_S * MHZ28 and sum(x[1] - x[0] for x in ws) < 0.9 * need:
        lines.append('RESULT: not measured: the two runs are the same game for %.1f s only, in %d run(s) (%d s are needed): the state bytes first '
                     'differ at update %d' % (sum(x[2] for x in ws) / MHZ28, 1 + len(more), LEAST_S, first))
        return lines, None
    if not ws:
        lines.append('RESULT: not measured: %d updates in lockstep (original %d, build %d; the probe or the start keys?)' % (
            upto, len(uo), len(ub)))
        return lines, None
    ph = phases(ws)
    lines.append('%-24s %8s %9s %9s %8s %9s %9s' % ('phase', 'updates', 'original', 'build', 'penalty', 'hook/upd', 'orig hook'))
    for name, s in ph:
        lines.append('%-24s %8d %8.2fs %8.2fs %+7.2f%% %7.2fms %7.2fms' % (
            name, s['updates'], s['orig_s'], s['build_s'], s['penalty'], s['hook_ms'], s['orig_hook_ms']))
    ro, rb = rates(co, uo[0]['F']), rates(cb, ub[0]['F'])
    lines.append('%-24s %9s %9s' % ('per second (play)', 'original', 'build'))
    for k, name, fmt in (('updates', 'game updates', '%9.2f'), ('AY', 'AY data writes', '%9.0f'), ('BP', 'port FE writes', '%9.0f'),
                         ('INT', 'interrupts taken', '%9.2f'), ('hook', 'hook time % of time', '%9.2f'),
                         ('hook_worst', 'hook time, worst 1 s %', '%9.2f'), ('DI', 'interrupts off % time', '%9.1f'),
                         ('gap', 'longest interrupt gap ms', '%9.1f')):
        lines.append('%-24s %s %s' % (name, fmt % ro.get(k, 0), fmt % rb.get(k, 0)))
    if nstate:
        lines.append('lockstep: game state equal at every update up to %d%s' % (
            upto - 1, '' if first is None else ' (first difference at update %d: measured up to there)' % first))
        if more:
            lines.append('runs: %d seeds, the equal stretches of %d of them, %d updates together' % (1 + len(more), used, ph[0][1]['updates']))
    else:
        lines.append('lockstep: not checked (no state addresses in the profile)%s' % (
            '; if the two runs drift apart, name bytes that tell the room or position in `- Pace state:`' if not apart else ''))
    pen = ph[0][1]['penalty']
    warn = []
    if pen > limit:
        warn.append('over %.1f%%: the build plays slower than the original' % limit)
    elif pen < -limit:
        warn.append('under -%.1f%%: the build plays faster than the original (pace target ORIGINAL)' % limit)
    if ro.get('INT') and rb.get('gap', 0) > ro.get('gap', 0) + 5:
        warn.append('interrupts held off longer than the original (%.1f ms against %.1f)' % (rb['gap'], ro['gap']))
    lines.append('RESULT: penalty %+.2f%% over %d updates%s' % (pen, ph[0][1]['updates'],
                                                            ' - WARNING: ' + '; '.join(warn) if warn else ''))
    return lines, dict(phases=ph, original=ro, build=rb, lockstep_upto=upto, first_difference=first, runs=1 + len(more))


def more_runs(pair, uo, ub, nstate, window, updates, seed, out):
    """While the runs' state bytes part before `updates`: further pairs with other keys, up to SEEDS in all, until their equal stretches hold
    that many updates. pair(seed, folder) -> (original rows, counts, build rows, counts). -> [(original rows, build rows)]"""
    first, n = lockstep(uo, ub, nstate)
    got = []
    while first is not None and n < updates and len(got) < SEEDS - 1:
        k = seed + 1 + len(got)
        o, _, b, _ = pair(k, os.path.join(out, 'seed%d' % k))
        got.append((o, b))
        m = lockstep(o, b, nstate)[1]
        n += m if m >= 2 * window else 0
    return got


def real_figure(lines, res, nstate):
    """With a `Pace constant` named: (lines, does the real files' figure stand). Only `Pace state` bytes can show that both runs played
    one game; without them their ratio is no figure."""
    if res is None or nstate:
        return lines, res is not None
    return lines[:-1] + ['RESULT: not measured: no `Pace state` bytes show that both runs played one game: their ratio is no figure'], False


def from_copies(a, place, pair, probe, note, state, reach, uo, ub, lines, out):
    """The real files gave no figure (lines): measure copies with the read at `place` made constant -> (lines, result or None; its
    `copies` says what was changed). The last line is always one RESULT line."""
    real = [('real files: ' + ln) if ln.startswith('RESULT') else ln for ln in lines]
    no = lambda why: (real + ['RESULT: not measured: the real files give no figure, and copies with a constant do not help: ' + why], None)
    why = copies_wanted(uo, ub, len(state), a.updates, reach)
    if why:
        return no(why)
    try:
        orig, build, words = constant_pair(a.original, a.build, place, os.path.join(out, 'copies'))
    except ValueError as e:
        return no(str(e))
    files = (orig, build)
    co_, cc, cb_, bc = pair(a.seed, os.path.join(out, 'copies'), files)
    more = more_runs(lambda k, d: pair(k, d, files), co_, cb_, len(state), a.window, a.updates, a.seed, os.path.join(out, 'copies'))
    got, res = table(build, orig, probe, note, co_, cb_, cc, bc, len(state), a.window, a.limit, a.seed, reach, more, a.updates)
    if res is None:
        return no(got[-1])
    easier = copies_easier(hook_ms(ub), hook_ms(cb_))
    if easier:
        return no(easier)
    got[-1] += ' - FROM COPIES of both files, ' + words
    res['copies'] = {'address': '0x%04X' % place[0], 'words': words, 'hook_ms_real': round(hook_ms(ub), 3), 'hook_ms_copies': round(hook_ms(cb_), 3)}
    return real + got, res


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('build', help='the build (.nex)')
    ap.add_argument('--original', required=True, help='the original .z80 or the plain .nex (same machine as the build)')
    ap.add_argument('--probe', help='address run once per game update (default: the profile\'s, else automatic)')
    ap.add_argument('--profile', help='input profile JSON (nexclash/jnext.py; default generic)')
    ap.add_argument('--updates', type=int, default=600, help='game updates to measure (default 600)')
    ap.add_argument('--window', type=int, default=20, help='updates per phase window (default 20)')
    ap.add_argument('--limit', type=float, default=2.0, help='warn over this penalty %% (default 2)')
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--no-keys', action='store_true', help='no start keys and no play: for a state in the middle of a game, which a '
                    'start key would end')
    ap.add_argument('--max-frames', type=int, default=60000, help='stop a run after this many frames')
    ap.add_argument('--constant', help='the notes\' `Pace constant` line: the read of R or of a clock that makes two runs of the game part')
    ap.add_argument('--core', choices=('3.02', '3.03'), default='3.02', help='the core JNext runs as; 3.03 (experimental there) is a comparison only')
    ap.add_argument('--card', help='NextZXOS SD card image (default $NEXCLASH_JNEXT_CARD)')
    ap.add_argument('--jnext-home', help='HOME for JNext (default OUT/.jnext_home)')
    ap.add_argument('-o', '--out', default='pace', help='output folder (default ./pace)')
    a = ap.parse_args(argv)
    prof = J.load_profile(a.profile)
    if a.no_keys:
        prof = {k: v for k, v in prof.items() if k not in ('start', 'start_orig', 'play_from', 'play_from_orig', 'dirs', 'fire', 'jump', 'restart',
                                                          'route', 'update_holds', 'reach')}
    card = J.card(a.card)
    os.makedirs(a.out, exist_ok=True)
    out = os.path.abspath(a.out)
    probe = a.probe or prof.get('probe')
    note = 'given' if a.probe else 'profile' if probe else None
    if probe:
        probe = J.num(probe)
    else:
        probe, note = detect(a.original, prof, card, a.jnext_home, out, a.seed, build=a.build)
        if probe is None:
            J.result_block(['PACE  RESULT: not measured: %s' % note], os.path.join(a.out, 'RESULT.txt'))
            return 0
    state = [J.num(x) for x in prof.get('state', [])]
    route, seen = prof.get('route'), []          # the player's keys (nexclash/recorded.py route()) and the screen bytes that show
    if route:                                    # whether the original still follows the recording
        prof = dict(prof, update_holds=route['holds'])
        seen, a.updates = [J.num(x) for x in route['screen']], route['updates']
    reach = [J.num(x) for x in prof.get('reach', [])]
    if any(x not in state for x in reach):
        raise SystemExit('profile "reach" addresses must be in its "state" list (they are read from the logged state): %s'
                         % ', '.join('0x%04X' % x for x in reach if x not in state))
    constant = a.constant or prof.get('constant')
    try:
        constant = constant and constant_place(constant)
    except ValueError as e:
        raise SystemExit(str(e)) from None

    shifts = {}

    def play(tag, prog, o, hs, where, extra='', seed=a.seed):
        J.run_all([(prog, script(prog, prof, probe, a.updates, seed, o, a.max_frames, state + seen, handlers=hs, extra=extra),
                    os.path.join(where, tag), a.max_frames, card, a.jnext_home, CORE[a.core])])
        return os.path.join(where, tag)

    def pair(seed, where, files=(a.original, a.build)):
        run = lambda tag, prog, o, hs: load(play(tag, prog, o, hs, where, '' if o else irqcause.HELD + irqcause.entry_log(hs), seed=seed))    # noqa: E731
        uo, co = run('original', files[0], True, ())
        hs = irqcause.handlers(os.path.join(where, 'original'))      # the game's interrupt routine, from the original's run
        ub, cb = run('build', files[1], False, hs)
        if hs and replays(cb):                        # the build enters it by itself: count the original's entries the same way
            uo, co = run('original', files[0], True, hs)
        n = update_shift(uo, ub, len(state), a.window)
        n = shifts[where] = 0 if n < 0 and route else n
        return shifted(uo, co, -n) + shifted(ub, cb, n)

    uo, co, ub, cb = pair(a.seed, out)
    # the interrupts, of the real files: whatever the pace result is
    log = irqcause.read(os.path.join(out, 'build'))
    irq = irq_figures(uo, co, ub, cb, len(state), log['IE'] if irqcause.handlers(os.path.join(out, 'original')) else None,
                      sum(r['C'] >= ub[0]['C'] for r in log['HELD']) if ub else 0)
    why = irq and irq_wanted(irq)
    if why:
        print('interrupts: %s: both runs once more, for the cause' % why)
        try:
            irq['cause'] = irq_cause(lambda tag, prog, o, rules, where: play(
                tag, prog, o, irqcause.handlers(os.path.join(out, 'original')), where, rules), (a.original, a.build), out,
                len(state), shifts[out])
        except (OSError, ValueError, KeyError, IndexError) as e:
            irq['cause'] = dict(error='%s: %s' % (type(e).__name__, str(e)[:200]))
    if route:                                    # only the updates on the player's route count; other seeds would repeat the keys
        followed = recorded.parted(uo, route['want'], len(state))
        uo, ub = uo[:followed], ub[:followed]
        co, cb = [c for c in co if c['U'] <= followed], [c for c in cb if c['U'] <= followed]
    at_once = constant and copies_wanted(uo, ub, len(state), a.updates, []) is None and lockstep(uo, ub, len(state))[1] < 2 * a.window
    more = [] if route or at_once else more_runs(pair, uo, ub, len(state), a.window, a.updates, a.seed, out)    # at_once: other keys would part too
    short = route and (followed < 2 * a.window or uo[followed - 1]['C'] - uo[0]['C'] < LEAST_S * MHZ28)
    if short:
        lines, res = ['RESULT: not measured: the original follows the recording for %d updates only (%d s are needed)'
                      % (followed, LEAST_S)], None
    else:
        lines, res = table(a.build, a.original, probe, note, uo, ub, co, cb, len(state), a.window, a.limit, a.seed,
                           [state.index(x) for x in reach], more, len(uo) if route else a.updates,
                           recorded.apart(uo, ub, len(state), len(seen)) if route else ())
    if route:
        lines.insert(0, 'keys: the recording\'s, followed for %d of %d updates' % (followed, a.updates))
    stands = res is not None
    if constant and not route:
        lines, stands = real_figure(lines, res, len(state))
    if constant and stands:
        lines.insert(-1, 'constant: not used: the real files gave a figure')
    elif constant and not route:
        lines, res = from_copies(a, constant, pair, probe, note, state, [state.index(x) for x in reach], uo, ub, lines, out)
    if a.core != '3.02':
        lines.insert(0, 'core %s: without the read waits of 28 MHz: a comparison, not the figure the build is held to' % a.core)
    if res is not None and len(uo) > 1:          # the original's busy pass against its usual one (nexclash/steady.py)
        res['busy'] = round(steady.figures([(y['C'] - x['C']) / 8 for x, y in zip(uo, uo[1:])])[1], 2)
        if route:
            res['followed'] = followed
    for tag, prog, _ in (('original', a.original, 0), ('build', a.build, 0)):
        w = J.check_start(os.path.join(out, tag, 'run.log'), prog)
        if w:
            lines.insert(-1, w)
    if shifts[out]:
        lines.insert(-1, 'paired: the build\'s update %+d has the original\'s state (one run counted passes more before its first)' % shifts[out])
    if irq:
        verdict, words = irq_judge(irq)
        lines.insert(-1, 'interrupts: %s%s' % ('WARNING: ' if verdict != 'PASS' else '', words))
    J.result_block(lines, os.path.join(a.out, 'RESULT.txt'))
    json.dump(dict(probe=probe, note=note, core=a.core, result=res, irq=irq), open(os.path.join(a.out, 'pace.json'), 'w'), indent=1)
    return 0


def selfcheck():
    """Synthetic update logs: a build 10% slower on every update, in lockstep, then one state difference; interrupts counted and judged."""
    bad = []
    def run(lost=0, n=3000, hook=0, parts=10 ** 9, freeze=(), state=0):
        """Update rows, 2 frames each: `lost` interrupts in all missed; of those `hook` entered later by a hook; from update `parts`
        on another screen and another state byte."""
        out, miss = [], 0
        for i in range(n // 2):
            miss = lost * (i + 1) // (n // 2)
            off = sum(2 for j in freeze if j < i)
            out.append(dict(u=i + 1, F=100 + 2 * i, INT=2 * i - miss - off, NH=2 * i - miss - off + hook * (i + 1) // (n // 2), MG=560000,
                            S0=state + (i >= parts), **{'G%d' % k: int(i >= parts) for k in range(20)}))
        return out
    judge = lambda o, b, nstate=0: irq_judge(irq_figures(o, [], b, [], nstate))[0]
    got = [judge(run(), run()), judge(run(), run(2)), judge(run(), run(30)), judge(run(), run(9)), judge(run(500), run(520)),
           judge(run(), run(200, hook=200)), judge(run(), run(200, hook=50)), judge(run(), run(n=400)), judge(run(), run(parts=200)),
           judge(run(), run(parts=200), 1), judge(run(), run(freeze=range(1400, 1500))), judge(run(), run(-5))]
    def calls(rows):
        return [dict(r, NH=r['NH'] + r['u']) for r in rows]
    got.append(judge(calls(run()), calls(run(200))))
    want = ['PASS', 'PASS', 'LOSES', 'WARNS', 'PASS', 'PASS', 'LOSES', 'CANNOT SAY', 'PASS', 'PASS', 'PASS', 'CANNOT SAY', 'LOSES']
    if got != want:
        bad.append(('interrupts', got))
    # two scenes are not compared, and it says so: with a loss no pass, without one the build's own count speaks. What asks for the second pair of runs
    figures = lambda o, b, nstate=0, **k: irq_figures(o, [], b, [], nstate, **k)    # noqa: E731
    parted, whole = figures(run(), run(100, parts=200)), figures(run(), run(parts=200))
    if irq_judge(parted)[0] != 'CANNOT SAY' or any('are not compared' not in irq_judge(x)[1] for x in (parted, whole)):
        bad.append(('two scenes compared', irq_judge(parted), irq_judge(whole)))
    rows = [dict(r, **{'G%d' % k: 0 for k in range(20)}, **{'G%d' % k: r['u'] // 30 % 2 for k in range(20, 30)}) for r in run()]
    if len(telling(rows)) != 10 or same_scene(rows[0], rows[29], telling(rows)) or not same_scene(rows[0], rows[1], telling(rows)):
        bad.append(('samples that never change called two scenes one',))
    page = dict(ML=10 << 8 | 11, MH=4 << 24 | 5 << 16 | 1)
    asked = [bool(irq_wanted(figures(run(), b, entries=e))) for b, e in (
        (run(), []), (run(30), []), (run(100, parts=1200), []), (run(100, parts=200), []), (run(parts=200), []), (run(freeze=range(1400, 1500)), []), (run(hook=100), []), (run(hook=-100), []),
        (run(), [dict(page, K=0), dict(page, K=1)]), (run(), [dict(page, K=0), dict(page, ML=5, K=1)]))]
    if asked != [False, True, True, True, False, True, True, True, False, True]:
        bad.append(('when the runs are played again for the cause', asked))
    given = dict(figures(run(), run(200)), cause=dict({k: 0 for k in irqcause.BLAMED + ('unsure', 'late', 'foreign')}, own=200, frames=3000, lost=200, where=[], notes=[]))
    if irq_judge(given)[0] != 'PASS' or irq_judge(dict(given, cause=dict(given['cause'], hook=30)))[0] != 'LOSES' or irq_judge(
            dict(given, cause=dict(error='x')))[0] != 'LOSES' or irq_judge(dict(figures(run(), run()), cause=dict(error='x')))[0] != 'CANNOT SAY':
        bad.append(('a cause judged wrong',))
    a = [dict(u=i + 1, S0=i) for i in range(100)]
    if not irq_wanted(figures(run(50), run(50), held=9)) or irq_wanted(figures(run(50), run(50))):
        bad.append(('a loss in a hook hidden behind the original\'s own',))
    if [update_shift(a, [dict(r, S0=r['S0'] - k) for r in a], 1) for k in (0, 1, -3, 50)] != [0, 1, -3, 0] or shifted(a, [], 1)[0][0] != dict(u=1, S0=1):
        bad.append(('runs that match some updates apart',))
    if not replays([dict(INT=100, NH=140)]) or replays([dict(INT=100, NH=100)]):
        bad.append(('replays',))
    uo = [dict(u=i + 1, C=1000 * i * (2 if i % 60 >= 30 else 1), T28=0, S0=i) for i in range(120)]
    uo = [dict(r, C=sum(1000 * (2 if j % 60 >= 30 else 1) for j in range(i))) for i, r in enumerate(uo)]
    ub = [dict(r, C=int(r['C'] * 1.1), T28=int(r['C'] * 0.05)) for r in uo]
    ph = phases(windows(uo, ub, 10, 120))
    pen = [round(s['penalty'], 3) for _, s in ph]
    if pen[:3] != [10.0, 10.0, 10.0]:
        bad.append(('penalty', pen))
    q, b = ph[1][1], ph[2][1]
    if not b['orig_s'] > q['orig_s']:
        bad.append(('phases', q, b))
    ub2 = [dict(r, S0=r['S0'] + (1 if r['u'] > 90 else 0)) for r in ub]
    if lockstep(uo, ub2, 1) != (91, 90):
        bad.append(('lockstep', lockstep(uo, ub2, 1)))
    # probe duplicates: updates of 70,000 T with an interrupt each; a second hit 300 T after update 20 around one
    run = [dict(u=i + 1, F=i, C=560000 * i, INT=i) for i in range(50)]
    dup = run[:20] + [dict(run[19], u=21, C=run[19]['C'] + 2400, INT=20)] + [dict(r, u=r['u'] + 1) for r in run[20:]]
    if duplicates(dup) != [(21, 300)]:
        bad.append(('duplicate probe hit missed', duplicates(dup)))
    clean = [r for r in dup if r['u'] != 21]
    if undouble(dup) != (clean, 1) or undouble(run) != (run, 0):
        bad.append(('a doubled probe hit was not dropped', undouble(dup)[1], undouble(run)[1]))
    short = [dict(u=i + 1, F=i // 7, C=80000 * i, INT=i // 7) for i in range(70)]     # 10,000 T updates, 7 a frame
    if duplicates(run) or duplicates(short):
        bad.append(('duplicate on a clean run', duplicates(run), duplicates(short)))
    # random numbers: from update 91 on the build plays another game, half as fast again. Only the equal stretches count, other seeds add theirs,
    # and too little of them is no measurement
    slow = 560000 * 2
    game = lambda k, cost, part: [dict(u=i + 1, F=i, INT=i, T28=0, C=int(sum(slow * (cost if j < part else 1.5) for j in range(i))),    # noqa: E731
                                       S0=i if i < part else i + k) for i in range(200)]
    pairs = {k: (game(0, 1, 200), [], game(k, 1.02, 80 + k), []) for k in range(1, 9)}
    said = lambda more: table(__file__, __file__, 0x8000, 'given', pairs[1][0], pairs[1][2], [], [], 1, 10, 2.0, 1, more=more)    # noqa: E731
    more = more_runs(lambda k, d: pairs[k], pairs[1][0], pairs[1][2], 1, 10, 600, 1, 'x')
    lines, res = said(more)
    if len(more) != SEEDS - 1 or res is None or round(res['phases'][0][1]['penalty'], 1) != 2.0 or res['phases'][0][1]['updates'] < 400:
        bad.append(('random game over seeds', len(more), lines[-1]))
    lines, res = said([])                      # 80 updates of 2 frames: 3 s
    if res is not None or 'the same game for 3.2 s only' not in lines[-1]:
        bad.append(('too short an equal stretch taken as a measurement', lines[-1]))
    # apart: another scene for a while (updates 101 to 130, three times the time) is left out; a build slow everywhere is
    # still caught, and hardly any common scene is no measurement
    scene = lambda cost, odd: [dict(u=i + 1, F=i, INT=i, T28=0, S0=i, C=int(sum(slow * (odd if 100 <= j < 130 else cost) for j in range(i))))    # noqa: E731
                               for i in range(600)]
    split = lambda b, gone: table(__file__, __file__, 0x8000, 'given', scene(1, 1), b, [], [], 1, 10, 2.0, 1, apart=gone)    # noqa: E731
    for cost, pen in ((1, 0.0), (1.1, 10.0)):
        lines, res = split(scene(cost, 3), range(101, 131))
        if res is None or round(res['phases'][0][1]['penalty'], 1) != pen or not any(ln.startswith('left out: ') for ln in lines):
            bad.append(('two scenes at cost %s' % cost, lines[-1]))
    lines, res = split(scene(1, 3), range(21, 600))
    if res is not None or 'show the same scene for' not in lines[-1]:
        bad.append(('hardly any common scene taken as a measurement', lines[-1]))
    if more_runs(None, uo, ub, 1, 10, 120, 1, 'x') or gate(dict(start=[[5, 'a', 5], [900, 'b', 5]])) != 900 or gate(dict(start=[[20, '1', 680]])) != 700:
        bad.append(('seeds without a difference, or the frame the count opens',))
    # reach: the input must change a "reach" state byte (S1) in both runs, or "keys did not reach play"
    import tempfile
    import shutil
    t = tempfile.mkdtemp(prefix='nexclash_pace_')
    try:
        prog = os.path.join(t, 'x.z80')
        open(prog, 'wb').write(b'x')
        moved = [dict(r, T28=0, S0=r['u'], S1=40 + (r['u'] > 30)) for r in run]
        still = [dict(r, S1=40) for r in moved]
        for label, o, b, ok in (('moved', moved, moved, True), ('build still', moved, still, False),
                                ('both still', still, still, False)):
            lines, res = table(prog, prog, 0x8000, 'given', o, b, [], [], 2, 10, 2.0, 1, reach=[1])
            if ok != (res is not None) or ok != ('keys did not reach play' not in lines[-1]):
                bad.append(('reach %s' % label, lines[1:3]))
        per_figure = [dict(r, T28=0, C=(i // 3) * 2240000 + i % 3 * 20000) for i, r in enumerate(moved)]
        for what, rows_, warned in (('once a figure', per_figure, True), ('once a loop', moved, False)):
            lines, _ = table(prog, prog, 0x8000, 'given', rows_, rows_, [], [], 0, 10, 2.0, 1)
            if any('comes in bursts' in ln for ln in lines) != warned:
                bad.append(('bursty probe %s' % what, lines[1:4]))
        lines, res = table(prog, prog, 0x8000, 'given', still, still, [], [], 2, 10, 2.0, 1)
        if res is None or not any(ln.startswith('reach: not checked') for ln in lines):
            bad.append(('reach not asked', lines[1:3]))
        dupb = [dict(r, T28=0, S0=r['u'], S1=40 + (r['u'] > 30)) for r in dup]
        lines, _ = table(prog, prog, 0x8000, 'given', moved, dupb, [], [], 2, 10, 2.0, 1, reach=[1])
        if not any('build: the probe fired twice' in ln for ln in lines):
            bad.append(('duplicate not reported', lines[1:3]))
        # a read made constant, in copies: the same bytes in both, only a read, only when the real files part
        ld = b'\x78\xED\x5F\xAE'                              # LD A,B / LD A,R / XOR (HL) at 0x8100
        def nexfile(name, code, at=0x8100):
            from .z80tonex import BANK_FILE_ORDER
            head = bytearray(512)
            head[:4] = b'Next'
            head[18 + 5] = head[18 + 2] = head[18 + 0] = head[18 + 3] = 1
            banks = {b: bytearray(0x4000) for b in (5, 2, 0, 3)}
            banks[2 if at < 0xC000 else 3][at & 0x3FFF:(at & 0x3FFF) + len(code)] = code
            path = os.path.join(t, name)
            open(path, 'wb').write(bytes(head) + b''.join(bytes(banks[b]) for b in BANK_FILE_ORDER if b in banks))
            return path
        one, two, other_ = nexfile('one.nex', ld), nexfile('two.nex', ld + b'\xC9'), nexfile('other.nex', b'\x78\x3A\x78\x5C')
        o_, b_, words = constant_pair(one, two, constant_place('0x8101: LD A,R: feeds the dice'), os.path.join(t, 'copies'))
        for src, copy in ((one, o_), (two, b_)):
            x, y = open(src, 'rb').read(), open(copy, 'rb').read()
            if len(x) != len(y) or [(p, q) for p, q in zip(x, y) if p != q] != [(0xED, 0x3E), (0x5F, CONSTANT)]:
                bad.append(('constant copy', src))
        from skoolkit.snapshot import Snapshot, write_snapshot
        for size, place, at in ((0xC000, '0x8101: LD A,R: the dice', 0x4101), (0x20000, '0x8101: LD A,R: the dice', 0x8101), (0x20000, 'C101 bank 3: LD A,R: the dice', 0xC101)):
            ram = [0] * size
            ram[at:at + 2] = ld[1:3]
            z = os.path.join(t, 'c.z80')
            write_snapshot(z, ram if size == 0xC000 else [ram[i:i + 0x4000] for i in range(0, size, 0x4000)], ['pc=32768'], [])
            constant_copy(z, constant_place(place), os.path.join(t, 'd.z80'))
            now = Snapshot.get(os.path.join(t, 'd.z80')).ram(-1)
            if [(i, v) for i, (v, w) in enumerate(zip(now, ram)) if v != w] != [(at, 0x3E), (at + 1, CONSTANT)] or len(now) != size:
                bad.append(('constant copy of a .z80', size, place))
        far = nexfile('far.nex', ld, 0xC100)
        if constant_copy(far, constant_place('C101 bank 3: LD A,R: the dice'), os.path.join(t, 'f.nex')) != (b'\xED\x5F', bytes([0x3E, CONSTANT])):
            bad.append(('constant copy in a bank of a 128K game',))
        for what, f in (('no read there', lambda: constant_pair(one, two, (0x8100, None), t)), ('another read in the build', lambda: constant_pair(one, other_, (0x8101, None), t)),
                        ('a bank the file lacks', lambda: constant_copy(one, (0xC000, 7), os.path.join(t, 'n.nex'))), ('no words', lambda: constant_place('0x8101')),
                        ('the screen ROM', lambda: constant_place('0x0101: LD A,R: feeds the dice'))):
            try:
                f()
                bad.append(('constant: taken although: ' + what,))
            except ValueError:
                pass
        if [constant_code(bytes(x)) for x in ((0x2A, 0x78, 0x5C, 0), (0xED, 0x5B, 0x78, 0x5C), (0xED, 0x7B, 0, 0x80), (0xDB, 0xFE, 0, 0), (0x7E, 0, 0, 0))] != [
                bytes([0x21, 0x5A, 0x5A]), bytes([0x11, 0x5A, 0x5A, 0]), None, None, None]:
            bad.append(('constant: the instructions',))
        parts = [dict(r, S0=r['S0'] + 1) if r['u'] > 5 else r for r in moved]
        for what, args, ok in (('two games', (moved, parts, 2, 50, [1]), True), ('the same game', (moved, moved, 2, 50, [1]), False), ('a build that stops', (moved, parts[:20], 2, 50, []), False),
                               ('keys that miss play', (still, [dict(r, S0=0) for r in still], 2, 50, [1]), False), ('no state bytes', (moved, parts, 0, 50, []), True),
                               ('no state bytes, a build that stops', (moved, parts[:20], 0, 50, []), False)):
            if (copies_wanted(*args) is None) != ok:
                bad.append(('constant: copies for %s' % what, copies_wanted(*args)))
        # a slow build stays slow in the copies, and a copy that asks less of the hooks than the real game is refused
        dear = lambda cost, hook: [dict(u=i + 1, F=i, INT=i, C=int(i * 1120000 * cost), T28=int(i * hook * 28000), S0=i, S1=i) for i in range(200)]    # noqa: E731
        args = argparse.Namespace(original=one, build=two, updates=200, window=10, limit=2.0, seed=1)
        for cost, hook, want in ((1.1, 3, 10.0), (1.0, 3, 0.0), (1.0, 1, None)):
            real_b = [dict(r, S0=-1) for r in dear(1.0, 3)]
            lines, res = from_copies(args, (0x8101, None), lambda k, d, f: (dear(1, 0), [], dear(cost, hook), []), 0x8000, 'given', [1, 2], [1], dear(1, 0), real_b,
                                          ['PACE', 'RESULT: not measured: x'], os.path.join(t, 'fc'))
            pen = res and round(res['phases'][0][1]['penalty'], 1)
            if pen != want or bool((res or {}).get('copies')) != (want is not None) or sum(ln.startswith('RESULT') for ln in lines) != 1 or not lines[-1].startswith('RESULT') \
                    or (want is None) != ('easier game' in lines[-1]) or (want is not None) != ('FROM COPIES' in lines[-1]):
                bad.append(('from copies, cost %s, hooks %s ms' % (cost, hook), pen, lines[-1]))
        # a constant named and no state bytes: the real files' ratio (two games here: 1.5) is no figure, the copies give it at once;
        # with state bytes a figure of the real files stands
        two_games = ['PACE', 'RESULT: penalty -36.55% over 200 updates']
        said, stands = real_figure(two_games, {}, 0)
        if stands or 'no figure' not in said[-1] or real_figure(two_games, {}, 2) != (two_games, True):
            bad.append(('constant: the real files\' figure without state bytes', said, stands))
        lines, res = from_copies(args, (0x8101, None), lambda k, d, f: (dear(1, 0), [], dear(1.1, 3), []), 0x8000, 'given', [], [],
                                 dear(1, 0), dear(0.66, 3), said, os.path.join(t, 'fn'))
        if not res or round(res['phases'][0][1]['penalty'], 1) != 10.0 or 'FROM COPIES' not in lines[-1] or sum(ln.startswith('RESULT') for ln in lines) != 1 \
                or not any('real files: RESULT' in ln and 'no figure' in ln for ln in lines):
            bad.append(('constant, no state bytes: not from copies', lines[-3:]))
        # a routine made faster and not padded back (lesson fast-draw-must-pad-to-original-time): the build doing the
        # same updates in 10% less time warns as faster than the original; the same time does not warn
        fast = [dict(r, C=int(r['C'] * 0.9)) for r in moved]
        for label, b, want in (('faster', fast, True), ('same pace', moved, False)):
            lines, res = table(prog, prog, 0x8000, 'given', moved, b, [], [], 2, 10, 2.0, 1, reach=[1])
            if res is None or ('plays faster than the original' in lines[-1]) != want:
                bad.append(('fast build %s' % label, lines[-1]))
        # the probe counts only with the game's own page at its slot (avalon B2: hook page code at the pass address);
        # negative: no page known (a .z80, a ROM slot) keeps the plain probe
        nex = os.path.join(t, 'x.nex')
        open(nex, 'wb').write(b'Next' + bytes(10) + bytes([0x00, 0x5B]) + bytes(496))
        prof = J.load_profile(None)
        hi, mid, z80, rom = (script(p_, dict(prof, start=[]), a, 3, 1, o, 100) for p_, a, o in (
            (nex, 0xD476, False), (nex, 0x9000, False), (prog, 0x9000, True), (nex, 0x0100, False)))
        count = 'on execute %d when (gp == 256 or mmu[%d] == gp) do\n  set u = u + 1'
        # the start keys go by frame even when the probe already runs before them (a title loop): no `u == 0` gate on
        # the press or the release (a press at u == 0 with its release gated off held the key for the whole run)
        keyed = script(prog, dict(prof, start=[[20, 'r', 5]], play_from=80), 0x9000, 3, 1, True, 100)
        # a pass that runs in the menu too is no update until the last start key: the count and the play keys wait for it
        aligned = script(prog, dict(prof, start=[[20, 'r', 5]], play_from=80, align=['0x8496']), 0x9000, 3, 1, True, 100)
        if 'on frame 20 do\n  set go = 1\nend' not in keyed or 'on execute 36864 when go == 1 do\n  set u = u + 1' not in keyed \
                or 'when go == 1 and u == 1 do\n  press' not in keyed or 'on execute 36864 when u == 1 do' in keyed:
            bad.append(('menu passes counted as updates', keyed[-900:]))
        if 'on frame 20 do\n  set open = 1\nend' not in aligned or 'mem[33942] != a0) do\n  set go = 1' not in aligned or 'on frame 20 do\n  set go' in aligned:
            bad.append(('the count does not wait for the first change', aligned[-900:]))
        if 'on frame 20 do\n  press "r"\nend' not in keyed or 'on frame 25 do\n  release "r"\nend' not in keyed \
                or 'when u == 0' in keyed:
            bad.append(('start keys gated on the update count', keyed[:400]))
        # held from play_from by frame until the first pass, released there before the update-keyed input; no `first`: as before
        pre = script(prog, dict(prof, play_from=80, first=['K:LEFT', 'o'], start=[]), 0x9000, 3, 1, True, 100)
        i_ = [pre.find(x) for x in ('on frame 80 when u == 0 do\n  press "o"\n  joystick 1 2\n  set pre = 1\nend', 'set u = u + 1',
                                    'on execute 36864 when u == 1 and pre == 1 do\n  release "o"\n  joystick 1 0\n  set pre = 0\nend',
                                    'on execute 36864 when u == 1 do')]
        if 'on frame %d when u == 0 do\n  exit 0\nend' % (80 + NO_PASS) not in pre or -1 in i_ or not i_[1] < i_[2] < i_[3] or 'var pre' in keyed or 'pre ==' in keyed:
            bad.append(('held keys before the first pass', i_, pre[-900:]))
        if ('on io_write mask 0xC002 value 0x4000 do\n  set gp = mmu[6]' not in hi or count % (0xD476, 6) not in hi
                or 'on execute 23296 once do\n  set gp = mmu[4]' not in mid or count % (0x9000, 4) not in mid
                or 'when (gp == 256 or mmu[4] == gp) and u == 1 do' not in mid or 'armed' in mid
                or 'gp' in z80 or 'gp' in rom):
            bad.append(('probe page guard', hi[:600], mid[:300]))
    finally:
        shutil.rmtree(t, ignore_errors=True)
    return bad


if __name__ == '__main__':
    raise SystemExit(main())
