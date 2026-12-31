"""`python -m nexclash.looppace GAME ORIGINAL.z80 RECORDING.rzx [--stop N] [--wait 0xADDR ...] [--times FILE.py]` -
the pace of every loop of a game that waits at a HALT of its own, worked out over a recording: no emulator, no start keys.

A game often has more waiting loops than its main one (a talking scene, a room fade, a pause). B2 asks for the pace of each that draws
through a hook (`- Pace loop: 0xHALT: ...`, docs/BULK.md). The engine's own verify() replays the recording and runs every hook beside the
original's code, so it knows what each hook costs. This command listens to it:

- at each HALT, the spare time the original had left in that frame;
- the time the build's hooks took more (or less) than the original's code since the HALT before (after over 25 frames without
  one, since that frame began: play that never waits is not this loop's).
More extra time than spare: the build's wait ends a frame (or more) late. So much saved that the wait before would have done: a frame early.
Pace = the original's frames / the build's frames, for all passes and for those with hook work alone (an average with the empty
passes hid a room fade at 0.89 once). Fewer than FEW waits with hook work, of which at most FEW_LATE end late, are too few for a figure of
their own (one frame late once read 0.86): the frames they lost are set against the whole loop's, and the line says "few waits".

The engine says what its hooks cost by one function (3.5 MHz T, running totals of every hook call so far, the original's code and the build's,
with all a hook is charged for: interrupt entries, copies, waits):

    def hook_times(checker): return original_t, build_t

`checker` is the object whose method verify() hands to rzx.trace, or the hooks object it hands to simrun.play_rzx. When verify() hands over a
function of its own (`def on_pc(..)` inside verify, its counts in local variables), `checker` holds those variables by their names: they must
be variables that function uses. An engine without hook_times: the same function in a file of its own, `--times FILE.py`. Example for a verify()
with a local Counter c that adds up both times at each site, for either way:

    def hook_times(checker):
        return checker.c['T original'], checker.c['T build']

A wait without a HALT (a loop that polls the frame counter): name the first address of the wait with `--wait`.

Limits, said in the report: the clock is the recording's, without memory waits; time saved in the game's own code (a part run at 7 MHz) is only
seen when hook_times counts it; an address that is a HALT only in code loaded later is not listened to (the report counts such frames).
An engine that replays with designsim.walk is heard too. An engine whose Patch reads the game's disk: --disk FILE.
It is the estimate for the notes line. The main loop's pace still comes from the speed test (nexclash.pace).
Exit 0 all loops at 0.96 or more, 1 a loop below, 3 cannot say.
"""
import collections
import importlib
import inspect
import math
import sys

MINIMUM = 0.96
FEW, FEW_LATE = 20, 2                      # waits with hook work: fewer, at most so many late, are judged over the whole loop
FRAME = {False: 69888, True: 70908}         # T a frame: 48K, 128K
LONG = 25                                   # frames: a stretch longer than this since the last wait is no pass of the waiting loop
OVER = 400                                  # T a frame of a recording may end late (the last instruction, an interrupt switched off)


class Meter:
    """Waits of a replay: begin(address, t) at a HALT, end(t) at the end of each frame, hooks(original, build) with the running totals."""

    def __init__(self, frame_t):
        self.frame_t, self.frames, self.pending, self.last, self.now = frame_t, 0, None, (0.0, 0.0), (0.0, 0.0)
        self.waits = collections.defaultdict(list)          # address -> [(frames, spare, extra, hook work of the original)]
        self.begun, self.cut = (0.0, 0.0), collections.Counter()   # the totals when this frame began; waits cut to their own frame
        self.odd = collections.Counter()

    def hooks(self, original, build):
        if original < self.now[0] or build < self.now[1]:
            raise ValueError('hook_times went down (%r after %r): it must give running totals' % ((original, build), self.now))
        self.now = original, build

    def begin(self, address, t):
        if self.pending is None:
            self.pending = address, t

    def end(self, t):
        self.frames += 1
        begun, self.begun = self.begun, self.now
        if self.pending is None:
            return
        (address, at), self.pending = self.pending, None
        spare = t - at
        base = self.last
        if self.frames > LONG:                  # played without waiting: that time is not this loop's (the speed test measures it)
            base, self.frames = begun, 1
            self.cut[address] += 1
        o, b = self.now[0] - base[0], self.now[1] - base[1]
        if 0 <= spare <= self.frame_t + OVER:
            self.waits[address].append((self.frames, spare, b - o, bool(o or b)))
        else:
            self.odd[address] += 1
        self.last, self.frames = self.now, 0

    def late(self, spare, extra):
        """Frames the build's wait ends after the original's; below 0: before."""
        if extra > spare:
            return math.ceil((extra - spare) / self.frame_t)
        return -int((spare - extra) // self.frame_t)

    def table(self):
        """[{address, waits, hooked, frames, pace, pace_hooked, late, early, spare, extra}] by address."""
        out = []
        for a, rows in sorted(self.waits.items()):
            late = [self.late(s, x) for _, s, x, _ in rows]
            pace = lambda which: (lambda f, l: f / max(1, f + l))(sum(rows[i][0] for i in which), sum(late[i] for i in which)) if which else None
            hooked = [i for i, r in enumerate(rows) if r[3]]
            few = 0 < len(hooked) < FEW and sum(late[i] > 0 for i in hooked) <= FEW_LATE
            out.append(dict(address=a, waits=len(rows), hooked=len(hooked), frames=sum(r[0] for r in rows), pace=pace(range(len(rows))),
                            pace_hooked=pace(hooked), few=few, lost=sum(max(0, x) for x in late), late=sum(x > 0 for x in late), early=sum(x < 0 for x in late), odd=self.odd[a],
                            spare=min((rows[i][1] for i in hooked), default=None), extra=max((rows[i][2] for i in hooked), default=None)))
        return out


def judged(row):
    """The pace a loop is held to: the lower of the whole loop's and its hooked waits' own; the whole loop's alone when those are few."""
    return row['pace'] if row['few'] else min(row['pace'], row['pace_hooked'])


def checker_of(on_pc):
    """What hook_times() gets for the function verify() hands to rzx.trace: the object it is a method of, else its variables by name. They are looked
    up at each call: a variable may be set after the function was made."""
    own = getattr(on_pc, '__self__', None)
    return own if own is not None else _Variables(on_pc)


class _Variables:
    def __init__(self, function):
        names, cells = getattr(getattr(function, '__code__', None), 'co_freevars', ()), getattr(function, '__closure__', None) or ()
        self.__dict__['_cells'] = dict(zip(names, cells))

    def __getattr__(self, name):
        try:
            return self.__dict__['_cells'][name].cell_contents
        except (KeyError, ValueError):
            held = []                       # `c` of the one checker the function holds under a name of its own
            for cell in self.__dict__['_cells'].values():
                try:
                    if hasattr(cell.cell_contents, name):
                        held.append(getattr(cell.cell_contents, name))
                except ValueError:
                    pass
            if len(held) == 1:
                return held[0]
            raise AttributeError('hook_times asks for %r; the function verify() hands to rzx.trace uses %s' % (
                name, ', '.join(sorted(self.__dict__['_cells'])) or 'no variable of verify()')) from None


def halts(memory, banked=None):
    """Addresses above the screen that hold a HALT opcode, in any bank that can stand at 0xC000. Data bytes are among them: never run, never counted."""
    got = {a for a in range(0x5B00, 0x10000) if memory[a] == 0x76}
    for bank in banked or ():
        got |= {0xC000 + i for i, b in enumerate(bank) if b == 0x76}
    return got


class _Heard:
    """The hooks object an engine gives simrun.play_rzx, with the Meter listening beside it."""

    def __init__(self, hooks, meter, waits, named, missed, hook_times):
        self._h, self._meter, self._waits, self._named, self._missed, self._times = hooks, meter, waits, named, missed, hook_times
        self._regs = self._mem = None
        self._t = self._n = 0

    def __getattr__(self, name):                         # what else it has (on_desync, read, ..) stays its own
        return getattr(self.__dict__['_h'], name)

    def on_sim(self, sim):
        self._regs, self._mem = sim.registers, sim.memory
        if hasattr(self._h, 'on_sim'):
            self._h.on_sim(sim)

    def before(self, pc):
        if hasattr(self._h, 'before'):
            self._h.before(pc)
            self._meter.hooks(*self._times(self._h))
        if pc in self._waits and (pc in self._named or self._mem[pc] == 0x76):
            self._meter.begin(pc, self._regs[25])

    def after(self, pc, t):
        self._t = self._regs[25]
        if hasattr(self._h, 'after'):
            self._h.after(pc, t)

    def on_frame(self, n):                               # called when a frame begins, its clock at 0: the one before has ended
        if self._n:
            self.frame_end()
        self._n = n
        if hasattr(self._h, 'on_frame'):
            self._h.on_frame(n)

    def frame_end(self):
        pc = self._regs[24]
        if pc >= 0x4000 and pc not in self._waits and self._mem[pc] == 0x76:
            self._missed[pc] += 1
        self._meter.end(self._t)


INSTEAD = 'nothing is said about its other loops here: measure each one that draws through a hook on an emulator (`- Pace loop:`)'


def patch_of(module, disk=None):
    """The engine's Patch; one that builds from the game's disk gets it. ValueError ('cannot say'): it asks for something else."""
    wants = [p.name for p in inspect.signature(module.Patch).parameters.values()
             if p.default is p.empty and p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)]
    if not wants:
        return module.Patch()
    if len(wants) == 1 and disk:
        return module.Patch(disk)
    raise ValueError('cannot say: its Patch wants %s%s' % (', '.join(wants), '' if disk else ', and no disk of the game was found or given (--disk)'))


def _walked(real, stop_at, meter, waits, named, missed, hook_times):
    """designsim.walk and stop_at with the Meter listening beside the engine's own hit()"""
    walks = []                                           # the stops each walk under way asked for itself

    def asked(pc, on=True):
        (walks[-1].add if on else walks[-1].discard)(pc)
        if on or pc not in waits:
            stop_at(pc, on)

    def walk(path, stops, hit, c=None, each=None, last=None):
        from . import designsim
        own, checker, begun = set(stops), checker_of(hit) if hit else None, []
        walks.append(own)

        def listen(n, m):
            pc = m.reg('pc')
            if pc in own and hit:
                stop = hit(n, m)
                meter.hooks(*hook_times(checker))
                if stop:
                    return stop
            if pc in waits and (pc in named or m.peek(pc) == 0x76):
                meter.begin(pc, designsim.T(m) - m.t0)

        def frame(n, m):
            sp = m.reg('sp')
            pc = (m.peek(sp) | m.peek(sp + 1 & 0xFFFF) << 8) - 1 & 0xFFFF         # the interrupt has been taken: where it goes back to
            if pc >= 0x4000 and m.peek(pc) == 0x76 and pc not in waits:
                missed[pc] += 1
            meter.end(max(0, m.t0 - (begun[-1] if begun else 0)))
            begun[:] = [m.t0]
            return each(n, m) if each else None
        try:
            return real(path, set(stops) | waits, listen, c, frame, last)
        finally:
            walks.pop()
    return walk, asked


def measure(module, patch, rzx_path, waits, frame_t, stop=None, hook_times=None, named=()):
    """module.verify() over the recording with a Meter listening -> (Meter, verify's counter, frames that ended in a HALT not listened to).
    waits: addresses of HALTs; one counts only while a HALT stands there (another bank may hold other code at the address). named: waits of
    another kind, always counted."""
    from . import designsim, rzx, simrun
    hook_times = hook_times or module.hook_times
    meter, real, played, missed = Meter(frame_t), rzx.trace, simrun.play_rzx, collections.Counter()
    named, waits = frozenset(named), frozenset(waits) | frozenset(named)

    def trace(path, pcs, on_pc, stop=None, rom=None, on_frame_end=None):
        own, checker = frozenset(pcs), checker_of(on_pc)

        def listen(pc, sim):
            if pc in own:
                on_pc(pc, sim)
                meter.hooks(*hook_times(checker))
            if pc in waits and (pc in named or sim.memory[pc] == 0x76):
                meter.begin(pc, sim.registers[25])

        def frame_end(sim):
            pc = sim.registers[24]
            if sim.memory[pc] == 0x76 and pc not in waits and pc >= 0x4000:
                missed[pc] += 1
            meter.end(sim.registers[25])
            if on_frame_end:
                on_frame_end(sim)
        return real(path, own | waits, listen, stop=stop, rom=rom, on_frame_end=frame_end)

    def play(path, hooks, *a, **k):
        heard = _Heard(hooks, meter, waits, named, missed, hook_times)
        n = played(path, heard, *a, **k)
        if heard._n:
            heard.frame_end()
        return n
    own_name = getattr(module, 'play_rzx', None) is played   # imported at the head of the engine
    walk, stop_at = designsim.walk, designsim.stop_at
    rzx.trace, simrun.play_rzx = trace, play
    designsim.walk, designsim.stop_at = _walked(walk, stop_at, meter, waits, named, missed, hook_times)
    if own_name:
        module.play_rzx = play
    try:
        got = module.verify(patch, rzx_path, stop=stop)
    finally:
        rzx.trace, simrun.play_rzx = real, played
        designsim.walk, designsim.stop_at = walk, stop_at
        if own_name:
            module.play_rzx = played
    return meter, got[0], missed


class _Broken(Exception):
    pass


def tried(module, patch, rzx_path, stop=1500):
    """module.hook_times called as looppace calls it, over the recording's start -> None, or what is wrong with it. An engine that
    cannot replay for another reason: 'cannot say: ...'."""
    called, wrong = [0], []

    def times(checker):
        try:
            original, build = module.hook_times(checker)
            float(original), float(build)
        except Exception as e:
            wrong.append('%s: %s' % (type(e).__name__, str(e)[:120]))
            raise _Broken from e
        called[0] += 1
        return original, build
    try:
        measure(module, patch, rzx_path, (), FRAME[False], stop, times)
    except _Broken:
        return 'hook_times fails: ' + wrong[0]
    except ValueError as e:
        return str(e)[:200] if 'hook_times' in str(e) else 'cannot say: %s' % str(e)[:200]
    except Exception as e:
        return 'cannot say: %s: %s' % (type(e).__name__, str(e)[:200])
    return None if called[0] else 'cannot say: no hook ran in the first %d frames' % stop


def report(meter, missed=(), minimum=MINIMUM):
    """-> (lines, exit code)"""
    rows, out, code = meter.table(), [], 0
    for r in rows:
        head = '0x%04X: %d waits, %d frames, pace %.4f' % (r['address'], r['waits'], r['frames'], r['pace'])
        if not r['hooked']:
            out.append(head + '; no hook works in this loop')
            continue
        slow = judged(r) < minimum
        code = 1 if slow else code
        out.append('%s; the %d with hook work alone %.4f (%d end late, %d early; least spare %d T, most extra %d T)%s' % (
            head, r['hooked'], r['pace_hooked'], r['late'], r['early'], r['spare'], r['extra'], (
                '; few waits: judged over the whole loop, %d frame(s) lost in %d' % (r['lost'], r['frames']) if r['few'] else '') + (
                    ' BELOW %.2f' % minimum if slow else '')))
        out.append('  - Pace loop: 0x%04X: %.4f worked out over the recording: %d waits, %d with hook work, %d end a frame late%s' % (
            r['address'], judged(r), r['waits'], r['hooked'], r['late'], ' (few waits: over the whole loop)' if r['few'] else ''))
    for a, n in sorted(meter.cut.items()):
        out.append('0x%04X: %d waits came after over %d frames without one: charged with their own frame\'s hook time alone' % (a, n, LONG))
    for a, n in sorted(meter.odd.items()):
        out.append('0x%04X: %d waits left out: longer than a frame (interrupts off, or the wait began before the frame)' % (a, n))
    if missed:
        out.append('not listened to: HALT at %s ended %d frames (code loaded after the start): name it with --wait' % (
            ', '.join('0x%04X' % a for a in sorted(missed)), sum(missed.values())))
    if not rows or not any(r['hooked'] for r in rows):
        return out + ['CANNOT SAY: no wait with hook work was seen'], 3
    return out, code


def selfcheck():
    """Known waits through the Meter, and a made-up engine through measure(): -> [faults]"""
    from types import SimpleNamespace
    from . import rzx, simrun
    bad, F = [], 1000                       # not-address: T a frame of the made-up machine
    m = Meter(F)

    def wait(address, spare, original, build, frames=1):
        for _ in range(frames - 1):
            m.end(F)
        m.hooks(m.now[0] + original, m.now[1] + build)
        m.begin(address, F - spare)
        m.begin(address, F - 1)             # a HALT repeats until the interrupt: only the first counts
        m.end(F)
    wait(1, 100, 50, 150)                   # exactly the spare time: in time
    wait(1, 100, 50, 151)                   # one T more: a frame late
    wait(1, 100, 0, 1101)                   # a frame and one T more: two frames late
    wait(1, 100, 0, 0)                      # nothing hooked
    wait(2, 600, 500, 100, frames=2)        # 400 saved, 600 spare: the wait before would have done
    wait(2, 599, 500, 100, frames=2)        # one T short of it
    chk, limits = SimpleNamespace(c={'T': 7}), None          # the checker under another name in the function verify() hands over
    if checker_of(lambda n, q: (chk, limits)).c['T'] != 7:
        bad.append('looppace: the checker a function holds under its own name')
    try:
        bad.append('looppace: a name nobody holds: %r' % checker_of(lambda n, q: (chk, limits)).nothing)
    except AttributeError:
        pass
    t = {r['address']: r for r in m.table()}
    want = {1: dict(waits=4, hooked=3, frames=4, late=2, early=0, spare=100, extra=1101, pace=4 / 7, pace_hooked=3 / 6),
            2: dict(waits=2, hooked=2, frames=4, late=0, early=1, pace=4 / 3)}
    for a, w in want.items():
        for k, v in w.items():
            if abs(t[a][k] - v) > 1e-9:
                bad.append('loop %d %s: %r, not %r' % (a, k, t[a][k], v))
    if report(m)[1] != 1:
        bad.append('a slow loop was not called slow')
    try:
        m.hooks(0, 0)
        bad.append('hook times that go down were taken')
    except ValueError:
        pass
    # few waits with hook work: one late among 7 of 368 is no slow loop; three late are one, so are 20 waits with one in ten late, and a
    # loop that is hardly more than its few hooked waits
    for what, waits, hooked, late, want in (('1 late of 7 in 368', 368, 7, 1, 0), ('3 late of 7 in 368', 368, 7, 3, 1), ('2 late of 20 in 368', 368, 20, 2, 1),
                                            ('1 late of 7 in 8', 8, 7, 1, 1), ('none late of 7', 368, 7, 0, 0)):
        m = Meter(F)
        for i in range(waits):
            wait(3, 100, 50 if i < hooked else 0, 0 if i >= hooked else 151 if i < late else 50)
        lines, code = report(m)
        if code != want or ('few waits' in lines[0]) != ('few waits' in lines[1]) or ('few waits' in lines[0]) != (hooked < FEW and late <= FEW_LATE):
            bad.append('few waits, %s: %d, %s' % (what, code, lines))
    for stretch, late in ((LONG + 1, 0), (LONG, 1)):          # play without a wait, then a delay: its own entry, not the play's time
        m = Meter(F)
        wait(4, 100, 0, 0)
        for _ in range(stretch - 1):
            m.hooks(m.now[0] + 50, m.now[1] + 500)
            m.end(F)
        wait(4, 100, 50, 60)
        row = m.table()[0]
        if row['late'] != late or bool(m.cut) == bool(late):
            bad.append('a wait after %d frames of play: %r' % (stretch, row))
    if report(Meter(F))[1] != 3:
        bad.append('no wait at all was called good')

    class Checker:
        def __init__(self, extra):
            self.extra, self.o, self.b = extra, 0, 0

        def on_pc(self, pc, sim):
            self.o, self.b = self.o + 100, self.b + 100 + self.extra

    def engine(extra):
        return SimpleNamespace(verify=lambda p, r, stop=None: (rzx.trace(r, {5}, Checker(extra).on_pc, stop=stop), {}),
                               hook_times=lambda c: (c.o, c.b))
    real = rzx.trace

    def fake(path, pcs, on_pc, stop=None, rom=None, on_frame_end=None):
        for f in range(20):
            regs, mem = [0] * 28, {5: 0, 7: 0x76, 0x8001: 0x76}
            sim = SimpleNamespace(registers=regs, memory=mem)
            for pc, at in ((5, 300), (7, 900), (7, 904)):
                if pc in pcs:
                    regs[24], regs[25] = pc, at
                    on_pc(pc, sim)
            regs[24], regs[25] = (0x8001 if f == 19 else 7), F
            on_frame_end(sim)
        return 20, None
    rzx.trace = fake
    try:
        for extra, late in ((99, 0), (100, 0), (101, 20)):
            m, _, missed = measure(engine(extra), None, None, {5, 7}, F)
            r = m.table()[0]
            if (r['waits'], r['hooked'], r['late'], dict(missed)) != (20, 20, late, {0x8001: 1}):
                bad.append('made-up engine, %d T extra: %r, missed %r' % (extra, r, dict(missed)))
        def closed(extra):                                    # verify() with a function of its own and its counts in a local variable
            def verify(p, r, stop=None):
                def on_pc(pc, sim):
                    c['o'] += 100
                    c['b'] += 100 + extra
                c = collections.Counter()
                return rzx.trace(r, {5}, on_pc, stop=stop), {}
            return SimpleNamespace(verify=verify, hook_times=lambda checker: (checker.c['o'], checker.c['b']))
        for extra, late in ((100, 0), (101, 20)):
            r = measure(closed(extra), None, None, {7}, F)[0].table()[0]
            if (r['waits'], r['hooked'], r['late']) != (20, 20, late):
                bad.append('counts in a variable of verify(), %d T extra: %r' % (extra, r))
        try:
            measure(closed(0), None, None, {7}, F, hook_times=lambda checker: (checker.n, 0))
            bad.append('a variable that verify() has not was read')
        except AttributeError as e:
            if 'uses c' not in str(e):
                bad.append('the names hook_times can use are not said: %s' % e)
        for what, times, want in (('a good one', lambda c: (c.o, c.b), None), ('one that reads the wrong object', lambda c: c.counts, 'hook_times fails'),
                                  ('one that gives no pair', lambda c: c.o, 'hook_times fails'), ('totals that go down', lambda c: (-c.o, 0), 'went down')):
            e = engine(0)
            e.hook_times = times
            said = tried(e, None, None)
            if (said is None) != (want is None) or want and want not in said:
                bad.append('hook_times tried, %s: %s' % (what, said))
        r = measure(engine(0), None, None, {7}, F, named={5})[0].table()
        if [x['address'] for x in r] != [5]:
            bad.append('a wait named by hand: %r' % r)
        if rzx.trace is not fake:
            bad.append('measure() did not put rzx.trace back')
    finally:
        rzx.trace = real

    # the same machine through simrun.play_rzx: a frame's clock is at 0 again when the next one is announced
    class Hooks(Checker):
        seen = 0

        def before(self, pc):
            if pc == 5:
                self.on_pc(pc, None)

        def on_frame(self, n):
            self.seen = n

    def fake_play(path, hooks, stop=None, keep_snapshots=False):
        regs, mem = [0] * 28, {5: 0, 7: 0x76, 0x8001: 0x76}
        hooks.on_sim(SimpleNamespace(registers=regs, memory=mem))
        for f in range(20):
            regs[25] = 0
            hooks.on_frame(f + 1)
            for pc, at, to in ((5, 300, 304), (7, 900, 904), (7, 904, F)):
                regs[24], regs[25] = pc, at
                hooks.before(pc)
                regs[24], regs[25] = (0x8001 if f == 19 else 7), to
                hooks.after(pc, to - at)
        return 20
    keep, simrun.play_rzx = simrun.play_rzx, fake_play
    try:
        for extra, late in ((100, 0), (101, 20)):
            for head in (False, True):
                h = Hooks(extra)
                e = SimpleNamespace(hook_times=lambda c: (c.o, c.b))
                e.verify = lambda p, r, stop=None, e=e, h=h: (getattr(e, 'play_rzx', None) or simrun.play_rzx)(r, h) and ({}, {})
                if head:
                    e.play_rzx = fake_play
                m, _, missed = measure(e, None, None, {5, 7}, F)
                r = (m.table() or [dict(waits=0, hooked=0, late=0)])[0]
                if (r['waits'], r['hooked'], r['late'], dict(missed), h.seen) != (20, 20, late, {0x8001: 1}, 20) \
                        or simrun.play_rzx is not fake_play or head and e.play_rzx is not fake_play:
                    bad.append('made-up engine on play_rzx, %d T extra: %r, missed %r' % (extra, r, dict(missed)))
    finally:
        simrun.play_rzx = keep

    # and through designsim.walk: hit(frame, machine), each frame announced when it is over and its interrupt taken
    from . import designsim

    class Replay(Checker):
        def hit(self, n, m):
            if m.pc == 5:
                self.on_pc(m.pc, None)
                designsim.stop_at(6)
            self.asked = m.pc == 6                             # not-address: the stop asked for on the way is heard, the wait at 7 is not the engine's

    def fake_walk(path, stops, hit, c=None, each=None, last=None):
        mem = {5: 0, 6: 0, 7: 0x76, 0x8001: 0x76, 0x9000: 0, 0x9001: 0}
        m = SimpleNamespace(pc=0, t0=0, base=0, R={designsim.CLOCK: 0}, reg=lambda n: 0x9000 if n == 'sp' else m.pc, peek=lambda a: mem.get(a, 0))
        designsim._LIVE.append(set(stops))
        for f in range(20):
            for pc, at in ((5, 300), (6, 310), (7, 900), (7, 904)):
                m.pc, m.R[designsim.CLOCK] = pc, at
                if pc in designsim._LIVE[-1]:
                    hit(f + 1, m)
            m.base = m.t0 = m.t0 + F
            m.R[designsim.CLOCK] = 0
            mem[0x9000], mem[0x9001] = (2, 0x80) if f == 19 else (8, 0)
            each(f + 1, m)
        designsim._LIVE.pop()
        return m, 20, None
    keep, designsim.walk = designsim.walk, fake_walk
    try:
        for extra, late in ((100, 0), (101, 20)):
            h = Replay(extra)
            e = SimpleNamespace(hook_times=lambda c: (c.o, c.b), verify=lambda p, r, stop=None: ({}, designsim.walk(r, {5}, h.hit)) and ({}, {}))
            m, _, missed = measure(e, None, None, {7}, F)
            r = (m.table() or [dict(waits=0, hooked=0, late=0)])[0]
            if (r['waits'], r['hooked'], r['late'], dict(missed), h.asked) != (20, 20, late, {0x8001: 1}, True) or designsim.walk is not fake_walk:
                bad.append('made-up engine on designsim.walk, %d T extra: %r, missed %r' % (extra, r, dict(missed)))
    finally:
        designsim.walk = keep

    class Disk:
        def __init__(self, disk_path, tap='x'):
            self.disk = disk_path
    if patch_of(SimpleNamespace(Patch=Disk), 'a.trd').disk != 'a.trd' or patch_of(SimpleNamespace(Patch=lambda poke=None: 7)) != 7:
        bad.append('the disk does not come to the Patch that wants one')
    try:
        patch_of(SimpleNamespace(Patch=Disk))
        bad.append('a Patch that wants a disk was made without one')
    except ValueError as e:
        if 'cannot say' not in str(e):
            bad.append('no disk: %s' % e)
    return bad


def main(argv):
    if argv == ['--selfcheck']:
        bad = selfcheck()
        print('looppace selfcheck: %s' % ('; '.join(bad) or 'ok'))
        return 1 if bad else 0
    import argparse
    ap = argparse.ArgumentParser(prog='python -m nexclash.looppace', description=__doc__.split('\n\n')[0])
    ap.add_argument('game')
    ap.add_argument('z80')
    ap.add_argument('rzx')
    ap.add_argument('--stop', type=int)
    ap.add_argument('--wait', action='append', default=[], type=lambda s: int(s, 0))
    ap.add_argument('--times', help='a file with hook_times(checker), for an engine without one')
    ap.add_argument('--disk', help='the game\'s disk, for an engine that builds from it')
    a = ap.parse_args(argv)
    import json
    import os
    from . import z80tonex as zt
    from skoolkit.snapshot import Snapshot
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'records', a.game + '.json')
    engine = a.game
    if os.path.exists(path):
        with open(path, encoding='utf-8') as f:
            engine = json.load(f).get('engine') or a.game
    module = importlib.import_module('nexclash.' + engine)
    times = getattr(module, 'hook_times', None)
    if a.times:
        import runpy
        times = runpy.run_path(a.times)['hook_times']
    if times is None:
        print('CANNOT SAY: nexclash/%s.py has no hook_times(checker): python -m nexclash.looppace --help' % module.__name__.split('.')[-1])
        return 3
    try:
        patch = patch_of(module, a.disk)
    except ValueError as e:
        print('CANNOT SAY: %s' % str(e).replace('cannot say: ', ''))
        return 3
    patch.apply(zt.Z80Snapshot(a.z80))
    snap = Snapshot.get(a.z80)
    ram = snap.ram(-1)
    big = len(ram) == 0x20000
    banks = [ram[i * 0x4000:(i + 1) * 0x4000] for i in range(8)] if big else None
    flat = [0] * 0x4000 + list(banks[5] + banks[2] + banks[snap.out7ffd & 7] if big else ram)
    meter, counter, missed = measure(module, patch, a.rzx, halts(flat, banks), FRAME[big], a.stop, times, a.wait)
    faults = {k: v for k, v in counter.items() if str(k).endswith('!')}
    lines, code = report(meter, missed)
    print('\n'.join(lines))
    if faults:
        print('CANNOT SAY: the replay itself has faults: %r' % faults)
        return 3
    return code


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
