"""The place in a game where a patch's menu in play (G+H) looks at the keys: found, tried and proven. GPL-3.0-or-later.

The menu is the nxc repository's (its tools/play_menu.py, "Cheats in play: G+H" in its docs/MAKING-A-PATCH.md). This module chooses what
that tool has to be told. tools/nxc_release.py calls step() for every patch; any other route may call the same.

1. look(): the recording, cut into windows all over the play and one of its start, runs on the original. A candidate is 3 to 8 bytes of
   whole instructions that run about once a frame, a few times at most, in every window, outside an interrupt, with no jump into
   them, which nothing writes or reads as data, and with the game's own stack in SP: each pass of the menu writes four bytes below SP (and two
   below it as the instructions leave it), so those must be written before they are read.
2. zeros(): only a build without a ROM copy at 0: 27 zeros for the way in, filled with other bytes for the whole recording: never changed,
   and the game runs as without them.
3. Build: the finished build in OverSpec ($NEXCLASH_OVERSPEC), in play: what is at 0 at each pass (an engine may map its own pages while
   it draws), SP, interrupts, who touches the bytes below SP next, whether G or H alone does something in the game.
4. played(): the patch with the menu: it opens, a cheat goes on and off in memory, the game goes on; begun at several moments too.

Not seen from here: a hook in the ROM copy, code the game unpacks or moves later, a game that reads G or H (free: see play_menu.py).
Those need the settings' "play_menu" by hand, which played() checks all the same.

    python -m nexclash.menuhook             the self-check: made-up games with one fault each, all refused
    python -m nexclash.menuhook emulator    the same for made-up builds in OverSpec
"""
import collections
import os
import random
import re
import shutil
import struct
import tempfile
import zlib

WINDOWS, LENGTH, TITLE = 5, 220, 200            # windows of play, their frames, and frames of the recording's start
MOST = 4                                        # passes a frame at most
GAP, LONGEST = 12, 50                           # frames between two passes: wanted, and at most: G+H must be seen while it is held
LOST = 0.3                                      # share of the frames looked at that may lie in longer gaps (a lost life, a new level)
TRIED, LOOKED = 6, 40                           # candidates tried on the build; looked at on the recording
STOPS, PLACES = 300, 6                          # passes looked at on the build, in so many stretches of play
BELOW = 30                                      # of them, where the bytes below SP are followed
LONG, LONGER = 10, 300                          # further windows of the recording, and their frames, for the candidates tried
WAY = 27                                        # play_menu.WAY_SIZE
STARTS = (0, 7, 16, 29, 41)                     # frames by which the game is begun later
KEYS = ('q', 'o', 'a', 'p', 'space', '6', '7', '8', '9', '0', 'k:left', 'k:right', 'k:up', 'k:fire')
ROM_COPY = 0x0EAC, 0x0F0A, 0x7404F647           # not-address: the ROM's COPY routine and its CRC (play_menu.py)


class NoHook(Exception):
    """No safe place, or a menu that does not work: every reason"""


# ------------------------------------------------------------------------------------------ 1. the recording on the original
class Counted:
    """Every instruction: how often in a frame, in which frames, inside an interrupt or not"""

    def __init__(self):
        self.now, self.frames = collections.Counter(), 0
        self.total, self.most, self.last, self.gap, self.inside = collections.Counter(), {}, {}, {}, set()
        self.lost, self.banks = collections.Counter(), set()
        self.isr = None

    def on_sim(self, sim):
        self.sim, self.isr = sim, None

    def on_interrupt(self, sim, prev_pc):
        r = sim.registers
        if r[26]:                                                   # IFF: it is taken
            self.isr = r[12]

    def before(self, pc):
        self.now[pc] += 1
        if self.isr is not None:
            if self.sim.registers[12] == self.isr:                  # the interrupted code's own stack again
                self.isr = None
            else:
                self.inside.add(pc)

    def on_frame(self, n):
        self.frames += 1
        for pc, k in self.now.items():
            self.total[pc] += k
            if k > self.most.get(pc, 0):
                self.most[pc] = k
            self._gap(pc)
            self.last[pc] = self.frames
        self.now.clear()
        self.banks.add(_bank(self.sim))

    def _gap(self, pc):
        g = self.frames - self.last.get(pc, 0)
        self.gap[pc] = max(self.gap.get(pc, 0), g)
        if g > LONGEST:
            self.lost[pc] += g

    def end(self):
        for pc in self.last:
            self._gap(pc)


class Followed(Counted):
    """Chosen places: SP, interrupts, jumps into them, who writes or reads their bytes, and who touches the bytes below SP next"""

    def __init__(self, cands):
        Counted.__init__(self)
        self.cands = {c['at']: c for c in cands}
        self.ends = collections.defaultdict(list)
        self.own = collections.defaultdict(list)                    # address -> places whose bytes hold it
        self.inner = {}
        for c in cands:
            self.ends[c['at'] + len(c['code'])].append(c['at'])
            for i in range(len(c['code'])):
                self.own[c['at'] + i].append(c['at'])
            for a, b in zip(c['starts'], c['starts'][1:]):
                self.inner.setdefault(b, []).append((a, c['at']))
            for a in set(range(c['at'] + 1, c['at'] + len(c['code']))) - set(c['starts']):
                self.inner.setdefault(a, []).append((-1, c['at']))  # inside an instruction: nobody has business there
        self.bad = collections.defaultdict(dict)                    # place -> {why: detail}
        self.sp, self.ints = collections.defaultdict(set), collections.defaultdict(set)
        self.pending, self.watched, self.prev, self.entered = {}, set(self.own), None, {}
        self.read_filter, self.write_filter = (0, self.watched), self.watched

    def _below(self, sp, at, n):
        for a in range(sp - n, sp):
            a &= 0xFFFF
            self.pending.setdefault(a, set()).add(at)
            self.watched.add(a)

    def before(self, pc):
        Counted.before(self, pc)
        r = self.sim.registers
        if pc in self.cands:
            if pc >= 0xBFF8 and _bank(self.sim):
                self.bad[pc].setdefault('bank', 'bank %d is at 0xC000 there, not bank 0' % _bank(self.sim))
            self.sp[pc].add(r[12])
            self.ints[pc].add(r[26])
            self.entered[pc] = True
            self._below(r[12], pc, 4)
        for at in self.ends.get(pc, ()):
            if self.entered.pop(at, None):
                self._below(r[12], at, 2)
        for a, at in self.inner.get(pc, ()):
            if self.prev != a and self.isr is None and pc != self.prev:
                self.bad[at].setdefault('jumped into', 'the game comes to 0x%04X from 0x%04X' % (pc, self.prev or 0))
        if self.isr is None:
            self.prev = pc

    def on_read(self, a, pc, mem):
        for at in self.pending.get(a, ()):
            self.bad[at].setdefault('stack', '0x%04X reads 0x%04X, which each pass of the menu writes: SP is not only the game\'s stack there' % (pc, a))
        if not pc <= a <= pc + 3:
            for at in self.own.get(a, ()):
                self.bad[at].setdefault('read as data', '0x%04X reads its byte at 0x%04X' % (pc, a))

    def on_write(self, a, v, pc, mem):
        for at in self.own.get(a, ()):
            self.bad[at].setdefault('written', '0x%04X writes its byte at 0x%04X' % (pc, a))
        if self.pending.pop(a, None) and a not in self.own:
            self.watched.discard(a)


class Hooked:
    """The recording with the hook in: the menu's jump stands in the game's memory, and gives way to the game's own bytes only while it is entered at
    its first one; each pass leaves other bytes in the four places below SP, as the menu does. It takes none of the game's time, so that the
    recording goes on in step, and whatever goes on, reads or writes inside the hook ends in another state. jump None: the game alone."""
    read_filter = write_filter = ()

    def __init__(self, c, jump):
        self.at, self.code, self.open = c['at'], c['code'], False
        self.jump = jump and c['code'][:1] + jump[1:]               # the simulator has read the first byte when before() is called
        self.end_, self.frames, self.passes, self.junk = c['at'] + len(c['code']), 0, 0, set()

    def _put(self, a, code):
        m = getattr(self.sim.memory, 'm', self.sim.memory)
        for i, v in enumerate(code):
            m[a + i] = v

    def on_sim(self, sim):
        self.sim = sim
        if self.jump:
            self._put(self.at, self.jump)

    def before(self, pc):
        if pc == self.at:
            self.passes += 1
            if self.jump:
                self._put(self.at, self.code)
                sp, self.open = self.sim.registers[12], True
                if sp >= 0x4004:
                    self._put(sp - 4, (self.passes & 255, 0x55, 0xAA, 0x0F))
                    self.junk.update(range(sp - 4, sp))
        elif pc == self.end_ and self.open:
            self._put(self.at, self.jump)
            self.open = False

    def on_frame(self, n):
        self.frames += 1

    def end(self):
        if self.jump:
            self._put(self.at, self.code)


def checkout(play_menu):
    """The checkout whose play_menu.py is used -> (its commit in words, how many commits it is behind its origin/main, None: cannot tell);
    NoHook where play_menu.py does not look at every byte the hook replaces (Operation Wolf 1.3 was entered at the third)"""
    import subprocess
    home = os.path.dirname(os.path.abspath(play_menu.__file__))

    def git(*a):
        try:
            got = subprocess.run(['git', '-C', home] + list(a), capture_output=True, text=True, encoding='utf-8', errors='replace')
        except OSError:
            return ''
        return got.stdout.strip() if not got.returncode else ''
    name, behind = git('log', '-1', '--format=%h of %cs') or 'a copy without its history', git('rev-list', '--count', 'HEAD..origin/main')
    if not hasattr(play_menu, 'jumped_into'):
        raise NoHook('the nxc checkout (%s) is too old: its tools/play_menu.py does not look for jumps and addresses into every byte the hook '
                     'replaces (ac8344e0). Bring it up to origin/main' % name)
    return name, int(behind) if behind.isdigit() else None


def windows(frames, play=None, count=WINDOWS, length=LENGTH):
    """[(first frame, frames)] of a recording: its start, then windows of play. play: the frame play begins at, if known."""
    first = play if play is not None else min(frames // 5, 6000)
    room = max(0, frames - first - length - 50)
    at = sorted({first + 20 + room * i // count for i in range(count)})
    return [(0, min(TITLE, max(1, first)))] + [(a, min(length, frames - a - 1)) for a in at if frames - a > 30]


def stored(mem, lo, hi):
    """Words in memory that are an address in lo+1..hi-1 -> ({from: to} behind LD BC/DE/HL/IX/IY, {from: to} elsewhere: a table, or chance)"""
    loads, words = {}, {}
    for to in range(lo + 1, hi):
        at = mem.find(struct.pack('<H', to), 0x5B01)
        while at > 0:
            if not lo - 1 <= at < hi:
                (loads if mem[at - 1] in (0x01, 0x11, 0x21) else words)[at] = to
            at = mem.find(struct.pack('<H', to), at + 1)
    return loads, words


def static_jumps(mem, lo, hi):
    """Relative and absolute jumps and calls into lo+1..hi-1 anywhere in memory where a whole jump's bytes lie, by bytes alone -> {from: to}"""
    from nexclash.loopcheck import branch
    out = {}
    for a in range(0x4000, 0xFFFD):
        to, _, kind = branch(mem, a)
        if to is not None and lo < to < hi and not lo <= a < hi:
            out[a] = to
    return out


def whole(mem, at, movable, runs):
    """The shortest 3 to 8 bytes of whole instructions at `at` the menu can move -> (bytes, where each starts) or why not. runs: {pc: times}"""
    from nexclash.codescan import length
    starts, a = [], at
    while a - at < 3:
        starts.append(a)
        if mem[a] in (0x31, 0xF9) or mem[a] == 0xED and mem[a + 1] in (0x7B,) or mem[a] in (0xDD, 0xFD) and mem[a + 1] == 0xF9:
            return 'it sets SP'
        a += length(mem, a)
    if a - at > 8 or a > 0x10000:
        return 'more than 8 bytes'
    if any(runs.get(s) != runs.get(at) for s in starts):
        return 'its instructions do not run together'
    code = bytes(mem[at:a])
    try:
        movable(code)
    except Exception as e:                                          # noqa: BLE001 - the packager's own words
        return str(e)
    return code, starts


def _bank(sim):
    """The bank a 128K game has at 0xC000; 0 on a 48K, whose third bank a build has as bank 0"""
    return getattr(getattr(sim.memory, 'm', sim.memory), 'o7ffd', 0) & 7


def _view(sim):
    """The 64K the game sees, without waking a watch on it"""
    m = getattr(sim.memory, 'm', sim.memory)
    return bytearray(m) if not hasattr(m, 'o7ffd') else bytearray(b''.join(bytes(x) for x in m.memory))


def _play(job):
    """One window -> what Counted or Followed saw, as plain data (a process of its own)"""
    from nexclash import simrun
    path, keys, frames, cands = job
    h = Counted() if cands is None else Hooked(*cands) if isinstance(cands, tuple) else Followed(cands)
    if path.lower().endswith('.rzx'):
        simrun.play_rzx(path, h, stop=frames, keep_snapshots=True)
    else:
        simrun.free_run(path, frames, h, keys)
    h.end()
    keep = lambda d, ok: {k: v for k, v in d.items() if ok(k)}
    out = dict(frames=h.frames, mem=bytes(_view(h.sim)))
    if isinstance(cands, tuple):
        out.update(regs=list(h.sim.registers), passes=h.passes, junk=h.junk)
    elif cands is None:
        ok = lambda pc: pc >= 0x5B00 and h.most.get(pc, 0) <= 40
        out.update(total=keep(h.total, ok), most=keep(h.most, ok), gap=keep(h.gap, ok), lost=keep(h.lost, ok), banks=h.banks, inside={p for p in h.inside if ok(p)})
    else:
        out.update(bad={k: dict(v) for k, v in h.bad.items()}, sp={k: sorted(v) for k, v in h.sp.items()}, ints={k: sorted(v) for k, v in h.ints.items()})
    return out


def _all(jobs, workers=2):
    import concurrent.futures
    if len(jobs) < 2 or workers < 2:
        return [_play(j) for j in jobs]
    with concurrent.futures.ProcessPoolExecutor(workers) as ex:
        return list(ex.map(_play, jobs))


def look(files, movable, same=None, say=print, workers=2, where=None, into=None):
    """files: [(file, keys or None, frames)], the first the start of the game, the others windows of play -> ([candidate], [(place, why not)]),
    the best first. same(place, bytes): has the build those bytes there; where(bytes, place): how much lower it has them;
    into(place, bytes): what in the build may go on inside them, or ''."""
    first = _all([(p, k, n, None) for p, k, n in files], workers)
    title, play = first[0], first[1:]
    if not play:
        raise NoHook('no play to look at: the recording is too short')
    mem, refused, cands, shifted = play[0]['mem'], {}, [], []
    often = [pc for pc in play[0]['total'] if all(pc in w['total'] for w in play)]
    for pc in often:
        most, gap = max(w['most'][pc] for w in play), max(w['gap'][pc] for w in play)
        rate = sum(w['total'][pc] for w in play) / sum(w['frames'] for w in play)
        if sum(w['lost'].get(pc, 0) for w in play) > LOST * sum(w['frames'] for w in play):
            refused[pc] = 'up to %d frames without a pass' % gap
            continue
        if most > MOST:
            refused[pc] = 'it runs up to %d times a frame (%d at most)' % (most, MOST)
            continue
        if pc >= 0xC000 - 8 and any(w['banks'] - {0} for w in play):
            refused[pc] = 'the game pages other banks than 0 at 0xC000'
            continue
        if any(w['mem'][pc:pc + 8] != mem[pc:pc + 8] for w in play):
            refused[pc] = 'its bytes change in play'
            continue
        got = whole(mem, pc, movable, play[0]['total'])
        if isinstance(got, str):
            refused[pc] = got
            continue
        if same and not same(pc, got[0]):
            refused[pc] = 'the build has other bytes there'
            shifted += where(mem[pc:pc + 16], pc) if where else []
            continue
        cands.append(dict(at=pc, code=got[0], starts=got[1], rate=round(rate, 2), most=most, gap=gap, before=title['total'].get(pc, 0),
                          interrupt=any(pc in w['inside'] for w in play)))
    # outside an interrupt, never before play, near one pass a frame, never two in one frame, seen often
    cands.sort(key=lambda c: (c['interrupt'], c['gap'] > GAP, c['gap'] > LONGEST, c['before'] > 0, c['most'] > 1, round(abs(c['rate'] - 1), 1), c['gap'], c['at']))
    spread, beside, taken = [], [], []
    for c in cands:                                                 # one from each stretch of code: its neighbours share its faults
        if any(abs(c['at'] - t) <= 24 for t in taken):
            beside.append(c)
        else:
            spread.append(c)
            taken.append(c['at'])
    cands = (spread + beside)[:LOOKED]
    if not cands and shifted:
        by, n = collections.Counter(shifted).most_common(1)[0]
        raise NoHook('the game moves its program at the start, by 0x%X: %d places that run in play lie in the build 0x%X lower. Settings, "play_menu" by hand, '
                     'with "moved"' % (by, n, by))
    say('menu hook: %d places run in all %d windows, %d can be moved and are looked at' % (len(often), len(play), len(cands)))
    if not cands:
        raise NoHook('no instruction runs about once a frame all through play and can be moved: ' + _reasons(refused))
    second = _all([(p, k, n, cands) for p, k, n in files[1:]], workers)
    good = []
    for c in cands:
        at, why = c['at'], {}
        for w in second:
            why.update(w['bad'].get(at, {}))
        jumps = static_jumps(mem, at, at + len(c['code']))
        if jumps:
            a, to = next(iter(jumps.items()))
            why.setdefault('jumped into', 'the bytes at 0x%04X are a jump to 0x%04X' % (a, to))
        loads, c['words'] = stored(mem, at, at + len(c['code']))
        if loads:
            a, to = next(iter(loads.items()))
            why.setdefault('stored address', 'the bytes before 0x%04X load 0x%04X, which may be an address to go on at' % (a, to))
        said = None if why or not into else into(at, c['code'])
        if said:
            why['stored address'] = said
        if why:
            refused[at] = '; '.join('%s: %s' % x for x in why.items())
            continue
        c['sp'] = sorted({s for w in second for s in w['sp'].get(at, ())})
        c['ints'] = sorted({s for w in second for s in w['ints'].get(at, ())})
        c['frames'] = sum(w['frames'] for w in second)
        good.append(c)
    plain = any(not c['words'] for c in good)
    for c in good:                                                  # a table's entry, or chance: only where there is no other place
        if c['words'] and plain:
            a, to = next(iter(c['words'].items()))
            refused[c['at']] = 'stored address: the word at 0x%04X is 0x%04X, which may be an address to go on at' % (a, to)
    good = [c for c in good if c['at'] not in refused]
    good.sort(key=lambda c: (c['interrupt'], c['gap'] > GAP, c['gap'] > LONGEST, c['before'] > 0, c['ints'] != [1]))     # interrupts off: near a drawing routine
    if not good:
        raise NoHook('every place fails on the recording: ' + _reasons(refused))
    return good, sorted(refused.items())


def _reasons(refused, most=8):
    by = collections.defaultdict(list)
    for at, why in sorted(dict(refused).items()):
        by[re.sub(r'0x[0-9A-F]{4}|\d+|place of [0-9a-f ]+:', '#', why)].append((at, why))
    rows = sorted(by.values(), key=len, reverse=True)[:most]
    return '; '.join('0x%04X%s: %s' % (r[0][0], ' and %d more' % (len(r) - 1) if len(r) > 1 else '', r[0][1]) for r in rows) or 'none'


# ------------------------------------------------------------------------------------------ 2. 27 bytes nobody uses
class Filled:
    """A whole replay in the C simulator with the places filled: what of them is changed, and a sum of all else at every STEP frames"""
    frame_only, STEP = True, 25

    def __init__(self, places, fill):
        self.places, self.fill, self.n, self.sums, self.hit = places, fill, 0, [], set()

    def on_sim(self, sim):
        self.sim = sim
        if self.fill:
            m = sim.memory
            for p in self.places:
                for i in range(WAY):
                    m[p + i] = 0xA5 ^ i

    def on_frame(self, n):
        self.n = n
        if n % self.STEP:
            return
        m = self.sim.memory
        for p in self.places:
            if self.fill and p not in self.hit and any(m[p + i] != 0xA5 ^ i for i in range(WAY)):
                self.hit.add(p)
        view = _view(self.sim)
        for p in self.places:
            view[p:p + WAY] = bytes(WAY)
        self.sums.append((zlib.crc32(view), tuple(self.sim.registers[:25])))


def _filled(job):
    from nexclash import simrun
    path, places, fill, frames = job
    h = Filled(places, fill)
    simrun.play_rzx(path, h, stop=frames)
    return h.n, h.sums, h.hit


def _starts(code, at):
    from nexclash.codescan import length
    mem, out = bytes(code) + bytes(4), [0]
    while out[-1] + length(mem, out[-1]) < len(code):
        out.append(out[-1] + length(mem, out[-1]))
    return [at + i for i in out]


def longer(files, cands, workers=2):
    """The candidates over further stretches of the recording -> ([still good], [(place, why)], frames): a jump the game works out shows only when it
    is taken"""
    seen = _all([(p, k, n, cands) for p, k, n in files], workers)
    bad = {}
    for w in seen:
        for at, why in w['bad'].items():
            bad.setdefault(at, '; '.join('%s: %s' % x for x in why.items())) if why else None
    return [c for c in cands if c['at'] not in bad], sorted(bad.items()), sum(w['frames'] for w in seen)


def hooked(files, c, jump=b'\xc3\xac\x0e', workers=2):
    """The recording's stretches with the menu's jump in the game and without it -> (frames, passes); NoHook where the two do not end in one state"""
    jobs = [(p, k, n, (c, j)) for p, k, n in files for j in (None, jump)]
    seen = _all(jobs, workers)
    for one, two in zip(seen[::2], seen[1::2]):
        sp = one['regs'][12]
        bad = [a for a in range(0x4000, 0x10000) if one['mem'][a] != two['mem'][a] and not (a in two['junk'] and a < sp)]
        if bad or one['regs'][:25] != two['regs'][:25] or one['passes'] != two['passes']:
            raise NoHook('with the hook in, the recording comes to another state: %d passes and %d, %d bytes differ%s' % (
                one['passes'], two['passes'], len(bad), ', as 0x%04X' % bad[0] if bad else ''))
    if not sum(w['passes'] for w in seen[::2]):
        raise NoHook('the recording never comes to the hook')
    return sum(w['frames'] for w in seen[::2]), sum(w['passes'] for w in seen[::2])


def zeros(rzx, build, avoid=(), is128=False, most=6, say=print, frames=None):
    """Places of WAY zeros in the build that whole recordings leave alone -> [address]. build: the 64K the game sees of it."""
    top, found, a = (0xC000 if is128 else 0x10000), [], 0x5B00
    while a < top - WAY:
        run = len(build[a:top]) - len(build[a:top].lstrip(b'\0'))
        if run >= WAY + 8:
            last = min(a + run, a & ~0x3FFF | 0x3FFF)               # in one bank
            p = a + 4 + max(0, (last - a - WAY) // 2)               # inside the run, away from both ends
            if p + WAY < last and not any(p < hi and lo < p + WAY for lo, hi in avoid):
                found.append((run, p))
        a += max(run, 1)
    places = [p for _, p in sorted(found, reverse=True)[:24]]
    import concurrent.futures
    while places:
        bad = set()
        with concurrent.futures.ProcessPoolExecutor(2) as ex:
            rows = list(ex.map(_filled, [(r, places, f, frames) for r in rzx for f in (False, True)]))
        for plain, filled in zip(rows[::2], rows[1::2]):
            bad |= filled[2]
            if not bad and (plain[0], plain[1]) != (filled[0], filled[1]):
                if len(places) == 1:
                    bad |= set(places)                              # read, not written
                else:                                               # one of them is read: each half alone
                    half = len(places) // 2
                    say('menu hook: the game reads one of %d places: halves' % len(places))
                    return (zeros_of(rzx, places[:half], frames) + zeros_of(rzx, places[half:], frames))[:most]
        if not bad:
            say('menu hook: %d places of %d zeros unused in %d frames' % (len(places), WAY, sum(r[0] for r in rows[::2])))
            return places[:most]
        places = [p for p in places if p not in bad]
    return []


def zeros_of(rzx, places, frames):
    """The places of a list that the recordings neither write nor read"""
    out = []
    for p in places:
        rows = [(_filled((r, [p], False, frames)), _filled((r, [p], True, frames))) for r in rzx]
        if all(not b[2] and a[:2] == b[:2] for a, b in rows):
            out.append(p)
        if len(out) > 1:
            break
    return out


# ------------------------------------------------------------------------------------------ 3. the build in the emulator
def schedule(text):
    """The notes' `Pace start` line -> [(frame, frames held, keys)], for the emulator's key names"""
    from nexclash import pacerun, simrun
    names = {'SYM': 'symbol', 'CAPS': 'caps', 'CS': 'caps', 'SS': 'symbol'}
    return sorted((a, b - a + 1, '+'.join(names.get(k.upper(), k.lower()) for k in sorted(ks))) for a, b, ks in simrun.parse_keys(pacerun.start_keys(text)))


class Build:
    """A .nex in OverSpec, from the game's own first instruction on"""

    def __init__(self, nex, folder, start, pc=None, late=0):
        from nexclash import nextboot, overspec
        self.m = overspec.Machine(folder)
        pc = nextboot.start_pc(nex) if pc is None else pc
        said = self.m.text('load', path=os.path.abspath(nex), break_at=pc, frames=1500)
        if 'breakpoint' not in said:
            self.m.close()
            raise NoHook('the build does not come to the game\'s start at 0x%04X: %s' % (pc, said[:80]))
        self.free()
        now = 0
        for at, held, key in start:
            if at + late > now:
                self.m.run(at + late - now)
            for k in [x for x in key.split('+') if x.startswith('k:')] or [key]:
                self.m.run(held, k)
                break
            now = max(now, at + late) + held
        self.m.run(60)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.m.close()

    def free(self):
        self.m.text('detach')
        self.m.text('pause')

    def back(self, state):
        """The machine as it was saved: only from between two frames"""
        self.m.run(1)
        self.m.text('load_state', path=state)
        self.m.text('pause')

    def registers(self, said=None):
        said = said or self.m.text('registers')
        r = {k: int(v, 16) for k, v in re.findall(r"\b([A-Z]{2}'?|R|I) ([0-9A-F]{2,4})\b", said)}
        r['IFF'] = int(re.search(r'IFF1 (\d)', said).group(1))
        return r

    def passes(self, at, count, frames=100):
        """The registers and what is at 0 at the next passes of an address -> [dict]; fewer when it stops coming"""
        out = []
        self.m.text('break')
        self.m.text('breakpoint', address=at)
        for _ in range(count):
            said = self.m.text('continue', frames=frames)
            if 'breakpoint' not in said.splitlines()[0]:
                break
            r = self.registers(said)
            out.append(dict(sp=r['SP'], ints=r['IFF'], page=self.m.register(0x50), next=self.m.register(0x51),
                            frame=int(re.search(r'frame: (\d+)', self.m.text('status')).group(1))))
        self.free()
        return out

    def below(self, at):
        """After the next pass of an address: each of the four bytes below SP that is read before it is written -> [text]; None: no pass"""
        self.m.text('break')
        self.m.text('breakpoint', address=at)
        said = self.m.text('continue', frames=100)
        if 'breakpoint' not in said.splitlines()[0]:
            self.free()
            return None
        sp = self.registers(said)['SP']
        self.free()
        self.m.text('break')
        self.m.text('watch', address=sp - 4, length=4, read=1, write=1, log=1)
        self.m.text('watch_log', clear=1)
        self.m.text('continue', frames=GAP)                         # a picture is read again at the next drawing, not at once
        log = self.m.text('watch_log', **{'from': 0, 'count': 5000})
        self.free()
        return first_read(log)

    def ram(self):
        return self.m.memory(0x5B00, 0x10000 - 0x5B00)

    def page_bytes(self, bank, offset, n=1):
        said = self.m.text('read_memory', page=2 * bank + (offset >> 13), address=offset & 0x1FFF, length=n)
        return bytes.fromhex(re.sub('[^0-9a-fA-F]', '', said))


def into_play(nex, folder, start, places, pc=None, say=print):
    """The start keys that lead into play in the emulator: as given, or with one press more or less (a start key can be the pause too), until
    one of the places is run -> [(frame, frames held, keys)]; NoHook when none is"""
    end = max([a + n for a, n, _ in start] or [0]) + 40
    more = [k for _, _, k in reversed(start)] + ['enter', 'space', '0', '1', 'k:fire']
    ways = [start] + [start + [(end, 8, k)] for k in dict.fromkeys(more)] + ([start[:-1]] if start else [])
    for w in ways:
        with Build(nex, folder, w, pc) as b:
            if any(len(b.passes(at, 10, frames=50)) == 10 for at in places):
                if w != start:
                    say('menu hook: into play with the keys %s' % '; '.join('%d-%d:%s' % (a, a + n - 1, k) for a, n, k in w))
                return w
    raise NoHook('the start keys do not lead into play: none of %d places that run in the recording\'s play is run (notes: `- Pace start:`, or settings, '
                 '"start_keys")' % len(places))


def first_read(log):
    """A watch log's addresses that were read before they were written -> [text]"""
    out, seen = [], set()
    for who, pc, did, a in re.findall(r'(\w+) (?:at \$([0-9A-F]{4})|taking an interrupt).*? (read|wrote) \$[0-9A-F]{2} (?:from|to) \$([0-9A-F]{4})', log):
        if a not in seen and did == 'read':
            out.append('0x%s reads 0x%s, which each pass of the menu writes' % (pc, a))
        seen.add(a)
    return out


def judge(passes, want, below=()):
    """What is wrong with a hook from its passes on the build -> ([why], the page at 0). want: how many passes there should be."""
    if not passes:
        return ['the build never comes there in play'], None
    why, pages = [], collections.Counter(p['page'] for p in passes)
    page = pages.most_common(1)[0][0]
    if len(passes) < want:
        why.append('only %d passes of %d: it stops coming' % (len(passes), want))
    if len(pages) > 1:
        why.append('another page at 0 in %d of %d passes (%s): a colour engine draws just then' % (
            len(passes) - pages[page], len(passes), ', '.join('$%02X' % p for p in pages if p != page)))
    if any(p['next'] != 0xFF for p in passes):
        why.append('the second 8K of the ROM is switched in %d of %d passes' % (sum(p['next'] != 0xFF for p in passes), len(passes)))
    frames = collections.Counter(p['frame'] for p in passes)
    if max(frames.values()) > MOST + 1:                             # a stop may fall on either side of a frame's end
        why.append('%d passes in one frame of the build' % max(frames.values()))
    if any(p['sp'] < 0x4004 for p in passes):
        why.append('SP is in the ROM')
    why += ['below SP: ' + x for x in below]
    return why, page


def on_build(nex, folder, start, cands, pokes=(), stops=STOPS, say=print, keys=KEYS, pc=None):
    """The candidates on the finished build, in several stretches of play -> ([(candidate with 'page', 'ints')], [(place, why)], facts)"""
    good, refused, facts = [], [], {}
    with Build(nex, folder, start, pc) as b:
        picture = b.m.picture()
        state = os.path.abspath(os.path.join(folder, 'inplay.sav'))
        b.m.text('save_state', path=state)
        rnd = random.Random(1)
        for c in cands:
            b.back(state)
            rows, below, each = [], [], max(1, stops // PLACES)
            for i in range(PLACES):
                rows += b.passes(c['at'], each)
                for _ in range(BELOW // PLACES):
                    below += b.below(c['at']) or []
                if len(rows) < each * (i + 1):
                    break
                b.m.run(20, rnd.choice(keys))
            why, page = judge(rows, each * PLACES, sorted(set(below))[:3])
            if why:
                refused.append((c['at'], '; '.join(why)))
                say('menu hook: 0x%04X refused on the build: %s' % (c['at'], '; '.join(why)))
                continue
            c = dict(c, page=page, passes=len(rows), ints=sorted({r['ints'] for r in rows} | set(c.get('ints') or ())))
            good.append(c)
            if not facts:
                facts = _alone(b, c, state, pokes)
        facts['picture'] = picture
    return good, refused, facts


def _alone(b, c, state, pokes):
    """G and H each alone in play: what they change beside no key at all; and what stands where each cheat POKEs"""
    def run(key):
        b.back(state)
        if key:
            b.m.run(12, key)
        b.m.run(40 if key else 52)
        return b.ram(), len(b.passes(c['at'], 12, frames=25))
    none, n = run('')
    out = {}
    for key in ('g', 'h'):
        ram, k = run(key)
        out[key] = dict(bytes=sum(x != y for x, y in zip(none, ram)), stops=n >= 12 and k < 12)
    out['pokes'] = {at: b.page_bytes(*at)[0] for at in {(bk, o) for _, bk, o, _ in pokes}}
    return out


# ------------------------------------------------------------------------------------------ 4. the patch with the menu, played
def played(nex, folder, start, hook, bank, pokes, build, way=None, say=print, pictures=None, keys=KEYS, pc=None, starts=STARTS, lines=None):
    """A .nex with the menu: opened with G+H, line 1 on and off, each step looked at in memory -> facts; NoHook with what went wrong.
    pokes: {line: [(bank, offset, value)]}; build: {(bank, offset): the game's own byte}; way: (bank, offset, its bytes)."""
    saved = []

    def picture(b, name):
        if pictures:
            p = os.path.join(pictures, 'menu_%s.png' % name)
            b.m.picture().save(p)
            saved.append(p)
    there = lambda b: b.m.register(0x50) == 2 * bank
    at = lambda b, line: [b.page_bytes(bk, o)[0] for bk, o, _ in pokes[line]]
    line = (lines or sorted(pokes))[0]
    cheat = [v for _, _, v in pokes[line]]
    own = [build[(bk, o)] for bk, o, _ in pokes[line]]
    if line > 9:
        raise NoHook('no cheat line with a key of its own')

    def opened(b, how=('g+h',)):
        for k in how:
            b.m.run(12 if k == 'g+h' else 3, k)
        b.m.run(12)
        if not there(b):
            raise NoHook('%s held in play does not open the menu' % ' then '.join(how))

    def switch(b, want, said):
        b.m.run(6, str(line))
        b.m.run(8)
        if said == 'on':
            picture(b, 'on')
        b.m.run(6, 'enter')
        b.m.run(10)
        if there(b):
            raise NoHook('ENTER does not close the menu')
        got = at(b, line)
        if got != want:
            raise NoHook('the cheat switched %s: its bytes are %s, not %s' % (said, got, want))
        if len(b.passes(hook, 10)) < 10:
            raise NoHook('the game does not go on after the cheat was switched ' + said)
        picture(b, 'after_' + said)
    with Build(nex, folder, start, pc) as b:
        if len(b.passes(hook, 10)) < 10:
            raise NoHook('the hook at 0x%04X is not run in play with the menu in the build' % hook)
        picture(b, 'play')
        if at(b, line) != own:
            raise NoHook('the game\'s own bytes are not where the cheat POKEs: %s, not %s' % (at(b, line), own))
        code = b.page_bytes(bank, 0, 0x0F00)
        opened(b)
        picture(b, 'open')
        switch(b, cheat, 'on')
        opened(b, ('h', 'g+h'))
        switch(b, own, 'off')
        opened(b, ('g', 'g+h'))
        b.m.run(6, 'enter')
        b.m.run(10)
    played_ = []
    for late in starts:                                             # never opened: the hook alone, begun at several moments
        with Build(nex, folder, start, pc, late) as b:
            rnd, n = random.Random(late), 0
            for _ in range(12):
                b.m.run(25, rnd.choice(keys))
                n += 25
            alive = len(b.passes(hook, 8, frames=60)) == 8
            if not alive:                                           # a lost game: back to the title, and in again
                b.m.run(300)
                for _, held, key in start:
                    b.m.run(held, key)
                    b.m.run(40)
                alive = len(b.passes(hook, 8, frames=200)) == 8
            if not alive:
                picture(b, 'stopped_%d' % late)
                raise NoHook('begun %d frames later, the game stops coming to the hook after %d frames of play' % (late, n))
            if way and b.page_bytes(way[0], way[1], len(way[2])) != way[2]:
                raise NoHook('the game writes over the way in')
            if b.page_bytes(bank, 0, 0x0F00)[0x40:0xE00] != code[0x40:0xE00]:
                raise NoHook('the game writes into the menu\'s bank %d' % bank)
            played_.append(n)
    return dict(line=line, begun=len(played_), frames=sum(played_), pictures=saved)


# ------------------------------------------------------------------------------------------ the whole step
def tool_args(menu):
    """The settings' "play_menu" as play_menu.add() takes it: numbers, or the command line's own forms in text"""
    names, out = {'way': 'way_at'}, {}
    for k, v in menu.items():
        k = names.get(k, k)
        if k == 'expect':
            v = bytes.fromhex(v)
        elif k == 'free' and isinstance(v, str):
            a, was, now = v.split(':')
            v = int(a, 16), bytes.fromhex(was), bytes.fromhex(now)
        elif k == 'leave':
            v = tuple(v)
        elif isinstance(v, str):
            v = int(v, 10 if k == 'bank' else 16)
        out[k] = v
    return out


def settings(kw):
    """play_menu.add()'s arguments as the settings write them"""
    return {k: v.hex() if k == 'expect' else '%X:%s:%s' % (v[0], v[1].hex(), v[2].hex()) if k == 'free' else list(v) if k == 'leave' else '%X' % v if k != 'bank' else v for k, v in kw.items() if v is not None}


def _cuts(rzx, folder, frames, play=None, name='w', **kw):
    """The recording's windows as files of their own"""
    from nexclash import longrec
    jobs = [(a, n, os.path.join(folder, '%s%d.rzx' % (name, i))) for i, (a, n) in enumerate(windows(frames, play, **kw))]
    if not longrec.cut(rzx, jobs):
        raise NoHook('the recording cannot be cut (several episodes, or it does not replay): settings, "play_menu" by hand')
    return [(p, None, n) for _, n, p in jobs]


def step(nxc, play_menu, f, game, rzx, work, start, given=None, old=None, others=(), say=print, keys=KEYS, pc=None, play=None):
    """A patch without the menu -> (the patch with it, {'hook', 'evidence', 'left_out', ...}); NoHook with every reason.
    nxc, play_menu: the checkout's tools; rzx: whole recordings of the game, the first the one looked at; work: a folder; start: the notes'
    `Pace start` keys; given: the settings' "play_menu"; old: the published build with a menu, whose hook is tried first;
    others: [(name, arguments of nxc.apply)] of the options, which are started in play too."""
    folder = tempfile.mkdtemp(prefix='menu_', dir=work)
    try:
        return _step(nxc, play_menu, f, game, rzx, work, folder, start, given, old, others, say, keys, pc, play)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def _step(nxc, play_menu, f, game, rzx, work, folder, start, given, old, others, say, keys, pc, play):
    from nexclash import longrec, overspec
    if not overspec.program():
        raise NoHook('the menu is proven in OverSpec, which is not here: set NEXCLASH_OVERSPEC to the program')
    trainers = nxc.trainers(f)
    if not trainers:
        raise NoHook('the patch has no cheats, and the menu in play shows nothing else')
    begin = schedule(start) if start else []
    version, behind = checkout(play_menu)
    say('menu hook: play_menu.py of the nxc checkout at %s%s' % (version, ', %d commits behind its origin/main: bring it up' % behind if behind else ''))
    base = nxc.apply(f, game=game)
    nex = os.path.join(folder, 'build.nex')
    _write(nex, base)
    offs = play_menu.offsets(base)
    byte = lambda b, o: base[offs[b] + o]
    pokes = [(i, b, o, v) for i, (_, _, ps) in enumerate(trainers[:nxc.TRAINERS_SHOWN], 1) for b, o, v in ps]
    data = os.path.join(folder, 'emulator')

    def same(at, code):
        b, o = play_menu.in_memory(at)
        return b in offs and base[offs[b] + o:][:len(code)] == code
    seen = bytes(0x4000) + b''.join(base[offs[b]:offs[b] + 0x4000] if b in offs else b'\1' * 0x4000 for b in (5, 2, 0))   # as a 48K game has it

    def where(code, at):
        found = seen.find(code)
        return [at - found] if 0 <= found < at and seen.find(code, found + 1) < 0 else []
    refused, tries, looked, early = [], [], None, 0
    was = published(play_menu, old) if old else None
    given = dict(given or {})
    judged = given.pop('judged', '')                                # a hand-made hook: why the addresses found are none

    def into(at, code):
        found = play_menu.jumped_into(base, at, code)
        return '; '.join(found[:3])
    files, more = [], []
    extra = tool_args(given or {})                                 # without "hook": what the finder is told besides, such as "free"
    if 'hook' in extra:
        tries = [dict(extra, how='the settings')]
        found = into(tries[0]['hook'], tries[0]['expect'])
        if found and len(judged.split()) < 5:
            raise NoHook('the game may go on inside the hook of the settings: %s. Look there in the code; if it is none, "play_menu" with "judged": '
                         '"<why, 5 words or more>"' % found)
        if rzx and not any(k in extra for k in ('moved', 'late', 'live')):
            files = _cuts(rzx[0], folder, longrec.frames_of(rzx[0]), play, 'l', count=LONG, length=LONGER)[1:]
        begin = into_play(nex, data, begin, [tries[0]['hook']], pc, say)
    else:
        frames = longrec.frames_of(rzx[0]) if rzx else 0
        if not frames and not was:
            raise NoHook('no recording to find the hook with: settings, "play_menu" by hand')
        cands = []
        if was and was.get('hook', 0) >= 0x4000 and same(was['hook'], was['expect']):
            found = into(was['hook'], was['expect'])
            if found:
                say('menu hook: 0x%04X of the published patch refused: %s' % (was['hook'], found))
            else:
                cands = [dict(at=was['hook'], code=was['expect'], how='the published patch')]
        if frames:
            good, refused = look(_cuts(rzx[0], folder, frames, play), play_menu.movable, same, say, where=where, into=into)
            early = len(refused)
            files = _cuts(rzx[0], folder, frames, play, 'l', count=LONG, length=LONGER)[1:]
            cands += [c for c in good if not cands or c['at'] != cands[0]['at']][:TRIED]
            cands = [dict(c, starts=c.get('starts') or _starts(c['code'], c['at'])) for c in cands]
            cands, more, followed = longer(files, cands)
            refused = refused + more
            for at, why in more:
                say('menu hook: 0x%04X refused on %d more frames of the recording: %s' % (at, followed, why))
            if not cands:
                raise NoHook('no safe place for the menu: ' + _reasons(refused, 12))
        begin = into_play(nex, data, begin, [c['at'] for c in cands], pc, say)
        good, more, looked = on_build(nex, data, begin, cands, pokes, say=say, keys=keys, pc=pc)
        refused = refused + more
        if not good:
            raise NoHook('no safe place for the menu. On the recording and the build: ' + _reasons(refused, 12))
        for k in ('g', 'h'):
            if looked[k]['stops'] and 'free' not in extra:
                raise NoHook('%s alone stops this game: settings, "play_menu": {"free": "ADDR:WAS:NOW"} (play_menu.py --free), or "no_play_menu"' % k.upper())
        leave = tuple(sorted({i for i, b, o, v in pokes if looked['pokes'][(b, o)] not in (byte(b, o), v)}))
        if len(leave) == len({i for i, *_ in pokes}):
            raise NoHook('no cheat\'s place holds the game\'s own byte in play: settings, "play_menu" by hand (--live, --moved)')
        ways = None
        for c in good:
            kw = dict(extra, hook=c['at'], expect=c['code'])
            if leave and 'leave' not in extra:
                kw['leave'] = leave
            copies = play_menu.rom_copies(base)
            if c['page'] != 0xFF:
                kw['low'] = c['page']
            if not copies or c['page'] != 0xFF and (c['page'] >> 1, (c['page'] & 1) << 13) not in copies:
                if ways is None:
                    is128 = nxc.snapshot_of(game, nxc.KIND_Z80).is128 if game[:4] not in (b'ZXTa',) and len(game) != 49179 else False
                    avoid = [(a['at'], a['at'] + 8) for a in good]
                    ways = zeros(rzx, seen, avoid, is128, say=say)
                if not ways:
                    refused.append((c['at'], 'the build has no ROM copy at 0 there, and no 27 zeros that the game leaves alone for the way in'))
                    continue
                kw['way_at'] = ways[0]
            tries.append(dict(kw, how=c.get('how', 'found'), seen=c))
    for t in tries:
        how, c = t.pop('how'), t.pop('seen', None)
        for _ in range(3):                                          # another bank where the game uses the one taken
            try:
                g, report = play_menu.add(f, game, **t)
            except nxc.Wrong as e:
                refused.append((t['hook'], str(e)))
                break
            bank = int(re.match(r'bank (\d+)', report).group(1))
            try:
                beside = hooked(files, dict(at=t['hook'], code=t['expect'])) if files else None
                facts = _tried(nxc, play_menu, g, game, base, folder, data, begin, t, bank, pokes, pictures=work, say=say, keys=keys, pc=pc, others=others)
            except NoHook as e:
                refused.append((t['hook'], str(e)))
                say('menu hook: 0x%04X refused in play: %s' % (t['hook'], e))
                if 'menu\'s bank' in str(e) and 'bank' not in t:
                    t['bank'] = bank - 1
                    continue
                break
            facts['beside'] = beside
            out = dict(checkout=version, hook='%04X' % t['hook'], expect=t['expect'].hex(), bank=bank, how=how, report=report.strip().splitlines()[0][:200],
                       settings=settings(dict(t, bank=bank)), play=facts, refused=['0x%04X: %s' % x for x in refused[early:]], on_the_recording=_reasons(refused[:early], 20),
                       left_out=['%s: its place holds another byte in play' % trainers[i - 1][1] for i in t.get('leave', ())], evidence=words(c, looked, facts))
            return g, out
    raise NoHook('no place for the menu holds in play: ' + _reasons(refused, 12))


def wanted(cheats, own, pok=''):
    """Does a patch get the menu in play: True, or False with the reasons its settings give; NoHook where they give none"""
    for k in ('no_play_menu', 'no_cheats'):
        if k in own and (not isinstance(own[k], str) or len(own[k].split()) < 5):
            raise NoHook('settings: "%s" says why, in 5 words or more' % k)
    if 'no_play_menu' in own and 'play_menu' in own:
        raise NoHook('settings: "play_menu" and "no_play_menu" at once')
    if not cheats and 'no_cheats' not in own:
        raise NoHook('the patch has no proven cheat%s: give a .pok file of the game, or settings, "no_cheats": "<why, 5 words or more>"' % (pok and ' (%s)' % pok))
    if 'no_play_menu' in own:
        return False
    if not cheats:
        raise NoHook('without cheats the menu in play has nothing to show: settings, "no_play_menu": "<why, 5 words or more>" too')
    return True


def release(nxc, play_menu, f, game, notes, own, rzx, work, old=None, others=(), say=print, pc=None):
    """step() with what a game's notes (`- Pace start:`, `- Pace keys:`) and its patch's settings say: the same for every route"""
    line = lambda key: next((x for x in re.findall(r'^- %s:[ \t]*(.*?)[ \t]*\r?$' % key, notes, re.M) if x and not x.startswith(('<', 'not yet'))), '')
    held = [k.strip().split('/')[0].lower() for k in line('Pace keys').split(',')]
    held = [k for k in held if re.fullmatch(r'k:(?:left|right|up|down|fire)|[a-z0-9]|space|enter', k) and k not in ('g', 'h')]
    try:
        return step(nxc, play_menu, f, game, rzx, work, own.get('start_keys') or line('Pace start'), given=own.get('play_menu'), old=old, others=others,
                    say=say, keys=held or KEYS, pc=pc)
    except NoHook as e:
        raise NoHook('no menu in play (G+H): %s. Settings: "play_menu": {...} by hand, or "no_play_menu": "<why, 5 words or more>"' % e)


def words(c, looked, facts):
    """The evidence for the chosen place, in lines"""
    out = []
    if c and 'rate' in c:
        out.append('recording: %.2f passes a frame (%d at most, %d frames between two at most) in every window, %d frames looked at; %s; %s' % (
            c['rate'], c['most'], c['gap'], c['frames'], 'in an interrupt' if c['interrupt'] else 'in no interrupt',
            'never before play' if not c['before'] else '%d times before play too' % c['before']))
        out.append('recording: SP %s, the four bytes below it written before they are read, nothing jumps into it, writes it or reads it as data' % (
            ', '.join('0x%04X' % s for s in c['sp'][:4]) + (' and %d more' % (len(c['sp']) - 4) if len(c['sp']) > 4 else '')))
    if c:
        out.append('build: %d passes in play, page $%02X at 0 each time, interrupts %s' % (c['passes'], c['page'], {(0,): 'off', (1,): 'on'}.get(tuple(c['ints']), 'on and off')))
    if looked:
        out += ['%s alone: %s' % (k.upper(), 'changes nothing' if not looked[k]['bytes'] else 'the game goes on, %d bytes of memory differ' % looked[k]['bytes']) for k in ('g', 'h')]
    out.append('menu: opens with G+H (G first, H first, both), cheat %d on and off in memory, the game goes on; begun at %d moments, %d frames played without opening it' % (
        facts['line'], facts['begun'], facts['frames']))
    if facts.get('beside'):
        out.append('recording: %d more frames played with the hook in and without it, %d passes: the same memory and registers' % facts['beside'])
    if facts.get('options'):
        out.append('menu: opens with %s too' % ', '.join(facts['options']))
    return out


def _write(path, data):
    with open(path, 'wb') as f:
        f.write(data)


def _tried(nxc, play_menu, g, game, base, folder, data, begin, t, bank, pokes, pictures, say, keys, pc, others):
    offs, nex = play_menu.offsets(base), os.path.join(folder, 'menu.nex')
    built = nxc.apply(g, game=game)
    _write(nex, built)
    shown = [i for i in sorted({p[0] for p in pokes}) if i not in t.get('leave', ())]
    lines = {n: [(b, o, v) for j, b, o, v in pokes if j == i] for n, i in enumerate(shown, 1)}
    lines = {n: list({(b, o): (b, o, v) for b, o, v in ps}.values()) for n, ps in lines.items()}
    own = {(b, o): base[offs[b] + o] for ps in lines.values() for b, o, _ in ps}
    way = None
    if t.get('way_at'):
        b, o = play_menu.in_memory(t['way_at'])
        n = 8 if t.get('off') else WAY
        way = b, o, built[play_menu.offsets(built)[b] + o:][:n]
    facts = played(nex, data, begin, t['hook'], bank, lines, own, way, say, pictures, keys, pc)
    facts['options'] = []
    every = [(', '.join(x[1] for x in nxc.trainers(g)) and 'every cheat', dict(chosen=[str(i) for i in range(1, len(nxc.trainers(g)) + 1)]))]
    for name, kw in list(others) + every:                            # each option, and all cheats at once: the menu opens twice
        _write(nex, nxc.apply(g, game=game, **kw))
        with Build(nex, data, begin, pc) as b:
            for turn in ('', ' a second time'):
                b.m.run(14, 'g+h')
                b.m.run(12)
                if b.m.register(0x50) != 2 * bank:
                    raise NoHook('with %s the menu does not open%s' % (name, turn))
                b.m.run(6, 'enter')
                b.m.run(30)
            if len(b.passes(t['hook'], 10)) < 10:
                raise NoHook('with %s the game does not go on' % name)
        facts['options'].append(name)
    return facts


def published(play_menu, nex):
    """Hook, bytes and way in of a build that has the menu -> dict, or None"""
    offs = play_menu.offsets(nex)
    bank = next((b for b, a in offs.items() if nex[a:a + len(play_menu.MARK)] == play_menu.MARK), None)
    if bank is None:
        return None
    at, m = play_menu.layout(play_menu.open_binary()), nex[offs[bank]:offs[bank] + 0x4000]
    hook, go = struct.unpack_from('<H', m, at['hook'])[0], struct.unpack_from('>H', m, at['c1'])[0]
    return dict(hook=hook, expect=m[at['d1']:at['d1'] + go - hook] if 3 <= go - hook <= 8 else b'', bank=bank)


# ------------------------------------------------------------------------------------------ the self-check
def _game(body, subs=b'', loop=20):
    """A made-up 48K game: EI, HALT and a call of `body` at 0x8100 every frame, as a .z80 file's bytes"""
    mem = bytearray(0x10000)
    mem[0x8000:0x8009] = bytes.fromhex('fb76cd008118fa0000')
    mem[0x8100:0x8100 + len(body)] = body
    mem[0x8200:0x8200 + len(subs)] = subs
    return mem


def _made(folder, name, mem):
    from skoolkit.snapshot import write_snapshot
    p = os.path.join(folder, name + '.z80')
    write_snapshot(p, list(mem[0x4000:]), ['sp=65000', 'pc=32768', 'iy=23610', 'i=63'], ['im=1', 'iff=1'])
    return p


def _stand_in(code):
    """What a hook may not hold, for the self-check alone: the packager's movable() judges a real one"""
    if any(b in (0x10, 0x18, 0x20, 0x28, 0x30, 0x38, 0x76, 0xC3, 0xC9, 0xCD, 0xE9, 0xF3, 0xFB) for b in code):
        raise ValueError('an instruction that cannot be moved')


def selfcheck():
    """Made-up games with one fault each, and passes of a made-up build: every one refused, the sound ones taken -> [problems]"""
    bad = []
    good = '3a00903c320090'                                         # LD A,(0x9000), INC A, LD (0x9000),A
    # SP goes through a picture: LD (0x9002),SP / LD SP,0x9100 / 2 x (POP HL, LD (0x4000),HL) / LD SP,(0x9002)
    draws = 'ed730290310091' + 'e1220040' * 2 + 'ed7b0290'
    plants = {
        'sound': (good + 'c9', '', 0x8100, None),
        'stack': (draws + good + 'c9', '', 0x8108, 'stack'),
        # LD BC,0 / LD A,0 / LD (0x8101),A: the game puts a byte of the hook there itself; and the same with a count
        'written': ('0100003e00320181' + 'c9', '', 0x8100, 'written'),
        'counted': ('0100003a01813c320181' + 'c9', '', 0x8100, 'bytes change in play'),
        # every fourth pass a jump to the second instruction: LD A,(0x9000) AND 3 JR Z,+1 ; NOP NOP XOR A
        'jumped': ('3a0090e6032801' + '000000af' + good + 'c9', '', 0x8107, 'do not run together'),
        # a jump to the second of three instructions that the recording never comes to
        'unseen': ('000000' + good + 'c9', 'c30181', 0x8100, 'jumped into'),
        # into the second and the third byte of one instruction (Operation Wolf 1.3 was entered at the third, and stopped in play)
        'second': (good + 'c9', 'c30181', 0x8100, 'jumped into'),
        'third': (good + 'c9', 'c30281', 0x8100, 'jumped into'),
        # the address of the third byte: LD HL,0x8102 / PUSH HL / RET; and as a word of a table
        'pushed': (good + 'c9', '210281e5c9', 0x8100, 'stored address'),
        'table': (good + 'c9', '000002810000', 0x8100, 'stored address'),
        # B = 30: DJNZ round LD A,(0x9000), INC HL
        'thirty': ('061e' + '3a009023' + '10fa' + 'c9', '', 0x8102, 'times a frame'),
    }
    with tempfile.TemporaryDirectory() as d:
        for name, (body, subs, at, want) in plants.items():
            p = _made(d, name, _game(bytes.fromhex(body), bytes.fromhex(subs)))
            files = [(p, None, 3)] + [(p, None, n) for n in (12, 30)]
            try:
                got, refused = look(files, _stand_in, say=lambda *_: None, workers=1)
            except NoHook as e:
                got, refused = [], [(at, str(e))]
            why = '; '.join(w for a, w in refused if a == at) or str(refused)
            if want is None and not any(c['at'] == at for c in got):
                bad.append('%s: 0x%04X is refused: %s' % (name, at, why))
            if want and (any(c['at'] == at for c in got) or want not in why):
                bad.append('%s: 0x%04X is taken, or refused for another reason: %s' % (name, at, why[:300]))
        # every 64th pass the game works out 0x8102 (LD HL,0x8002 / INC H / JP (HL)), which no look at the bytes can tell
        c = dict(at=0x8100, code=bytes.fromhex(good)[:3], starts=[0x8100])
        for name, body, want in (('sound', good + 'c9', 0), ('worked out', good + '3a0090e63fc0' + '21028024e9', 1)):
            files = [(_made(d, name.replace(' ', '_') + '2', _game(bytes.fromhex(body))), None, 150)]
            if bool(longer(files, [c], 1)[1]) != bool(want):
                bad.append('longer: %s is %s' % (name, 'taken' if want else 'refused'))
            try:
                if hooked(files, c, workers=1)[1] < 20 or want:
                    bad.append('hooked: %s is taken, or has no passes' % name)
            except NoHook as e:
                if not want:
                    bad.append('hooked: %s is refused: %s' % (name, e))
    try:
        checkout(type('old', (), dict(__file__=os.path.join(tempfile.gettempdir(), 'play_menu.py'))))
        bad.append('checkout: a play_menu.py without jumped_into is taken')
    except NoHook:
        pass
    one = lambda i, **k: dict(dict(sp=0xFDE6, ints=1, page=0xFF, next=0xFF, frame=i), **k)
    rows = [one(i) for i in range(100)]
    log = 'frame 1 T 9: CPU at $8A6A (page 4) wrote $8A to $FFF8 (page 1)\nframe 1 T 9: CPU at $8121 (page 4) read $8A from $FFF8 (page 1)\n'
    if first_read(log) or len(first_read(log.replace('$FFF8 (page 1)\n', '$FFF7 (page 1)\n', 1))) != 1:
        bad.append('first_read: %s' % first_read(log))
    if first_read('frame 1 T 7: CPU taking an interrupt wrote $D8 to $5EF6 (page 10)\nframe 1 T 9: CPU at $0052 (page 255) read $D8 from $5EF6 (page 10)\n'):
        bad.append('first_read: the return address an interrupt stores is not seen as written')
    if judge(rows, 100) != ([], 0xFF):
        bad.append('judge: a sound hook is refused: %s' % judge(rows, 100)[0])
    two = [one(i, page=0x40 if i in (31, 77) else 0xFF) for i in range(100)]
    if 'in 2 of 100 passes' not in ' '.join(judge(two, 100)[0]):
        bad.append('judge: another page at 0 in 2 of 100 passes is taken')
    for what, (r, n, b) in {'stops': (rows[:40], 100, ()), 'busy': ([one(i // 30) for i in range(100)], 100, ()), 'never': ([], 100, ()),
                            'below': (rows, 100, ['0xFDE4 is read near 0x9000'])}.items():
        if not judge(r, n, b)[0]:
            bad.append('judge: %s is taken' % what)
    if schedule('20-29:M; 40-41:CAPS+5') != [(20, 10, 'm'), (40, 2, '5+caps')] and schedule('20-29:M') != [(20, 10, 'm')]:
        bad.append('schedule: %s' % schedule('20-29:M; 40-41:CAPS+5'))
    why = 'no POKE of this game is proven'
    if not wanted(['Lives'], {}) or wanted(['Lives'], dict(no_play_menu=why)) or wanted([], dict(no_play_menu=why, no_cheats=why)):
        bad.append('wanted: a good patch')
    for cheats, own in (([], {}), ([], dict(no_cheats=why)), ([], dict(no_play_menu=why)), (['Lives'], dict(no_play_menu='no room')),
                        (['Lives'], dict(no_play_menu=why, play_menu={}))):
        try:
            wanted(cheats, own)
            bad.append('a patch without a cheat or a menu is made with %s' % (own or 'nothing said'))
        except NoHook:
            pass
    kw = dict(hook=0x7161, expect=b'\x3a\x78\x5c', bank=47, leave=(2,), way_at=0x5D98, free=(0x8FF2, b'\xc0', b'\xc9'))
    if tool_args(settings(kw)) != kw or tool_args({'way': '5D98', 'free': '7000:aa:bb'}) != dict(way_at=0x5D98, free=(0x7000, b'\xaa', b'\xbb')):
        bad.append('settings there and back: %s' % tool_args(settings(kw)))
    if windows(10000)[0][0] != 0 or len(windows(10000)) != WINDOWS + 1 or any(a + n >= 400 for a, n in windows(400)):
        bad.append('windows: %s %s' % (windows(10000), windows(400)))
    return bad


def emulator_check():
    """The same on a made-up build in OverSpec: a hook whose page at 0 is another one in 3 of 100 passes, one in a loop with SP in a picture,
    and a sound one -> [problems]"""
    from nexclash import build
    good, bad = '3a00903c320090', []
    bodies = {
        'sound': (good + 'c9', 0x8100, None),
        # LD HL,0x9004 / INC (HL) / LD A,(HL) / AND 31 / CP 5 / JR NZ,+4 / NEXTREG 0x50,0x40 / the hook / NEXTREG 0x50,0xFF / RET
        'paged': ('210490347ee61ffe052004ed915040' + good + 'ed9150ffc9', 0x810F, 'another page at 0'),
        'stack': ('ed730290310091e1220040' + good + 'e1220040ed7b0290c9', 0x810B, 'below SP'),
    }
    with tempfile.TemporaryDirectory() as d:
        for name, (body, at, want) in bodies.items():
            z, n = _made(d, name, _game(bytes.fromhex(body))), os.path.join(d, name + '.nex')
            build.plain(z, n, log=lambda *x: None)
            got, refused, _ = on_build(n, os.path.join(d, 'data'), [], [dict(at=at, code=bytes.fromhex(good)[:3])], say=lambda *_: None)
            why = '; '.join(w for _, w in refused)
            if want is None and not got or want and (got or want not in why):
                bad.append('%s: %s' % (name, why or 'taken'))
    return bad


if __name__ == '__main__':
    import sys
    problems = emulator_check() if sys.argv[1:] == ['emulator'] else selfcheck()
    for x in problems:
        print('FAIL', x)
    print('menuhook selfcheck: %s' % ('FAIL (%d)' % len(problems) if problems else 'PASS'))
    sys.exit(bool(problems))
