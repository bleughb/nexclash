"""The proof of Barbarian's "Atari ST music" (barbarian_the_ultimate_warrior_music.py, asm/barbarian_the_ultimate_warrior_music.asm): barbarian_the_ultimate_warrior_check.py goes on with a clock and
three sound chips, and with the line's own places besides those of the figures and the painting.

MusicCheck  over a recording or keys: at each of the line's places the original's code and the build's from the same state, as at every other hook: memory,
            registers, slots, speed, time; the delay is as long as it was, an effect's steps come at the original's times, the HALT ends with the
            interrupt. Which tune is due is told here from the original's own steps: its menu page, its beeper tune, its main loop, its pause. Every block of
            registers that reaches the second chip has to be the next step of that tune, and as many steps on as hundredths of a second have passed
tunes()     both tunes from the first step to well behind their way round
stands()    the pause, G and H down: silence, and the tune goes on where it was
The planted faults, each of which one of these must find: barbarian_the_ultimate_warrior_scenes.py"""
import collections

from . import barbarian_the_ultimate_warrior_check as bc
from . import barbarian_the_ultimate_warrior_music as bm
from . import hwaddr
from .barbarian_the_ultimate_warrior_check import RET, S
from .hooklib import IFF, PC, SP, A, T

LOOP, DELAY_OUTER, KEY, BEEP = (S(n) for n in ('main.loop', 'local.delay.outer', 'local.key.down', 'local.beep.play'))
TUNE_MENU, TUNE_END, PAGE_FIRST, PAUSE = (S('local.' + n) for n in ('tune.menu', 'tune.end', 'page.first', 'pause.begin'))
CLEAR, BEEP_PAUSE, RISE = S('local.page.clear'), S('local.beep.pause'), S('local.beep.rise')
DELAY = S('local.delay.inner') - 3                  # LD BC,n: the delay's first instruction
CLOCK_T = 35000                                     # not-address: a hundredth of a second at 3.5 MHz
OWN = range(0x8448, 0x8451)                         # not-address: the beeper tune's own variables: with the line on nobody plays it
MOST, ROUND = 4, 240                                # not-address: steps made good at once; where the clock begins anew
LATE = 60                                           # not-address: milliseconds: no step may be later in a fight
VECTOR = 0xBFFF                                     # not-address: the game's interrupt mode 2, I = 0xBF
SOUNDS = {bm.MENU: 'menu', bm.FIGHT: 'fight', None: 'nothing'}


class Next(bc.Next):
    """A clock (three CTC channels) and three sound chips besides"""

    def __init__(self, *a):
        self.offset, self.ctc, self.control, self.count = 0.0, {}, {}, 0
        self.chip, self.sel_ay, self.ay, self.dirty, self.blocks = 0xFF, 0, collections.defaultdict(lambda: bytearray(16)), False, []
        self.asked, self.keys, self.outs = 0, lambda port: 0xFF, []
        bc.Next.__init__(self, *a)
        self.nr[8] = 0x10                           # not-address: as the start-up leaves it: one sound chip

    def wall(self):
        return self.offset + self.now()

    def at(self, t):
        """The original has come to the time t; time never goes back"""
        self.offset = max(t, self.wall()) - self.now()

    def ticks(self):
        """Channel 2's steps so far, from the two channels before it as the build has set them"""
        want = {0: (0x07, 250), 1: (0x57, 70), 2: (0x57, ROUND)}        # not-address: 28 MHz / 16 / 250 / 70 = 100 a second
        if self.ctc != want:
            self.bad.append('the clock is set another way: %s' % self.ctc)
            self.ctc = dict(want)
        return int(self.wall() // CLOCK_T)

    def read_port(self, regs, port):
        if port & 0xFF == 0x3B and 0x18 <= port >> 8 <= 0x1F:           # not-address: the CTC's channels
            if port >> 8 != 0x1A:                   # not-address: channel 2
                self.bad.append('another channel is read')
            self.asked = self.ticks()
            return ROUND - self.asked % ROUND
        if port & 1 == 0:
            return self.keys(port)
        return bc.Next.read_port(self, regs, port)

    def write_port(self, regs, port, value, *x):
        k = port >> 8
        if port & 0xFF == 0x3B and 0x18 <= k <= 0x1F:                   # not-address: the same
            if k in self.control:
                self.ctc[k - 0x18] = (self.control.pop(k), value)
            else:
                self.control[k] = value
        elif port == 0xFFFD:                        # not-address: the sound chips
            if value >= 0xFC:
                if self.dirty and value == 0xFF:
                    self.dirty = False
                    self.blocks.append((self.wall(), self.asked, bytes(self.ay[2][:11])))
                self.chip = value
            else:
                self.sel_ay = value & 15
        elif port == 0xBFFD:                        # not-address: the same
            if self.chip != 0xFE or not self.nr[8] & 2:
                self.bad.append('another chip than the second is written')
            self.ay[2][self.sel_ay] = value
            self.dirty = True
        elif port & 1 == 0:
            self.outs.append((self.now(), value))
        else:
            bc.Next.write_port(self, regs, port, value, *x)


class Machines(bc.Machines):
    END = {**bc.END, LOOP: 3, DELAY: RET, KEY: RET, BEEP: RET, TUNE_MENU: 3, TUNE_END: 3, PAGE_FIRST: CLEAR - PAGE_FIRST, PAUSE: BEEP_PAUSE - PAUSE, RISE: 3}
    NAMES = {**bc.NAMES, LOOP: 'main loop', DELAY: 'delay', KEY: 'key', BEEP: 'effect', TUNE_MENU: 'menu tune', TUNE_END: 'end tune', PAGE_FIRST: 'menu page', PAUSE: 'pause', RISE: 'rising sound'}
    NEXT = Next

    def __init__(self, *a, **k):
        bc.Machines.__init__(self, *a, **k)
        self.quiet = S('local.beep.up') + 1         # the effects' bit: not a place where both are run
        self.events = self.events - {DELAY_OUTER, S('local.beep.up')} | {DELAY}
        self.outs, self.press, self.reads, self.next_int, self.took = [], None, 0, 0, None

    def read_port(self, regs, port):
        return self.key(port) if port & 1 == 0 else 0xFF

    def key(self, port):
        """Nothing is down, but in the beeper's tune: the key 0 from a while on, or a tune would never end"""
        self.reads += 1
        return 0xEF if self.press is not None and self.reads > self.press and not port & 0x1000 else 0xFF       # not-address: the half-row and its bit

    def write_port(self, regs, port, value, *x):
        if port & 1 == 0:
            self.outs.append((self.o.registers[T], value))

    @staticmethod
    def interrupt(R, m):
        R[SP] = (R[SP] - 2) & 0xFFFF
        m[R[SP]], m[(R[SP] + 1) & 0xFFFF] = R[PC] & 255, R[PC] >> 8
        R[PC], R[IFF] = bc.word(m, VECTOR), 0
        R[T] += 19                                  # not-address: T to take it

    def run_original(self, pc, end, want):
        self.outs, self.reads, self.press = [], 0, 40 if pc in (TUNE_MENU, TUNE_END) else None      # not-address: half-rows the original's tune reads first
        R, m = self.o.registers, self.o.memory
        if pc != LOOP:
            return bc.Machines.run_original(self, pc, end, want)
        for _ in range(2):                          # EI, HALT
            self.o.opcodes[m[R[PC]]]()
        R[PC] = LOOP + 2
        self.interrupt(R, m)
        return bc.Machines.run_original(self, pc, end, want)

    def run_build(self, pc, end, stop):
        nx = self.nx
        nx.outs, self.reads, self.press = [], 0, 4000 if self.press is not None else None       # not-address: this one reads them all the time
        nx.keys = self.key
        t0 = nx.wall()
        if pc != LOOP:
            ok = bc.Machines.run_build(self, pc, end, stop)
        else:
            R, m, ops, n, due, ok = self.b.registers, self.b.memory, self.b.opcodes, 0, True, True
            while R[PC] != end or R[SP] != stop:
                ops[m[R[PC]]]()
                n += 1
                if due and R[IFF] and n > 5 and nx.wall() >= self.next_int and m[(R[PC] - 1) & 0xFFFF] != 0xFB:       # not-address: EI: none right behind it; n: one that comes before the original's HALT ends nothing there either
                    self.interrupt(R, m)
                    due = False
                if n > 400000:                      # not-address: instructions at most
                    ok = False
                    break
            if ok and due:
                nx.bad.append('the HALT ends without the interrupt')
        self.took = nx.wall() - t0
        nx.keys = lambda port: 0xFF
        for a in OWN if pc in (TUNE_MENU, TUNE_END) else ():
            self.b.memory[a] = self.o.memory[a]
        return ok

    def told(self, pc, t):
        if pc == LOOP:
            return max(0, self.next_int - self.begun) + t - 8                # not-address: T of EI and HALT
        return self.took if pc in (TUNE_MENU, TUNE_END) else bc.Machines.told(self, pc, t)

    def effect(self):
        """The beeper's steps: the same, with the other bit, at the original's times. -> (faults, the latest one, T)"""
        o, b = self.outs, self.nx.outs
        if [v for _, v in b] != [8 if v == 0x10 else v for _, v in o]:
            return ['the effect has other steps'], 0
        o, b = [t - o[0][0] for t, _ in o], [t - b[0][0] for t, _ in b]
        return [], max([y - x for x, y in zip(o, b)] or [0])


class Heard:
    """What the second chip is to have: the tune the original's steps ask for, a step each hundredth of a second"""

    def __init__(self, music, c, fail, clock=True):
        self.music, self.c, self.fail, self.clock = music, c, fail, clock           # clock: the game runs at 3.5 MHz, as the replay counts its time
        self.tune, self.at, self.hold, self.seen, self.fresh, self.late = None, 0, False, 0, True, collections.Counter()
        self.sum = self.n = 0
        self.last = None

    def ask(self, tune):
        self.hold = False
        if tune != self.tune:
            self.tune, self.at, self.fresh = tune, 0, True

    def block(self, wall, asked, regs, chord=False):
        if self.hold or chord or self.tune is None:
            self.seen, self.fresh = asked, True
            self.c['silences'] += 1
            if any(regs[8:11]):
                self.fail('not silent')
            return
        due = asked - self.seen
        n = min(due % ROUND, MOST)
        k = next((k for k in range(1, MOST + 1) if self.music.frame(self.tune, self.at + k - 1) == regs), None)
        if k is None:
            self.fail('the chip does not have the next step of the tune', SOUNDS[self.tune], 'step %d' % self.at, regs.hex())
            k = max(1, n)
        else:
            same = [j for j in range(1, MOST + 1) if self.music.frame(self.tune, self.at + j - 1) == regs]      # a note that stands
            if n in same:
                k = n
            elif not self.fresh:
                self.fail('steps are lost or come too soon', SOUNDS[self.tune], 'step %d: %d on, %d due' % (self.at, k, due))
        self.c['steps heard, %s' % SOUNDS[self.tune]] += k
        if due > MOST and not self.fresh:
            self.c['steps not made good (report)'] += due - MOST
        late = (wall - (self.seen + 1) * CLOCK_T) / 3500 if not self.fresh else 0        # not-address: T a millisecond
        self.sum += late
        self.n += 1
        self.late[int(late // 5) * 5] += 1
        self.c['latest step, ms (report)'] = max(self.c['latest step, ms (report)'], round(late))
        if self.tune == bm.FIGHT and late > LATE and self.clock:
            self.fail('a step is too late', '%.0f ms' % late)
        self.at, self.seen, self.fresh = self.at + k, asked, False


class MusicCheck(bc.Check):
    MACHINES = Machines

    def __init__(self, patch, *a, **k):
        self.heard, self.effect_late = None, 0
        bc.Check.__init__(self, patch, *a, **k)
        self.heard = Heard(patch.music, self.c, self.fail, not self.speed)
        self.watch |= {DELAY, LOOP, PAUSE, PAGE_FIRST}

    def on_sim(self, sim):
        bc.Check.on_sim(self, sim)
        for a in (LOOP, DELAY_OUTER, KEY, BEEP, RISE, TUNE_MENU, TUNE_END, PAGE_FIRST, PAUSE, S('local.beep.up')):
            if a not in self.two.sites:             # nothing is compared where the build has the game's own code
                self.fail('the game plays there without the music\'s hook', '%04X' % a)

    def event(self, pc, m, R):
        two, nx, now = self.two, self.two.nx, self.frame * bc.FRAME_T + self.R[T]
        nx.at(now)
        two.next_int, two.begun = (self.frame + 1) * bc.FRAME_T, nx.wall()
        if pc in (TUNE_MENU, TUNE_END, PAGE_FIRST):
            self.heard.ask(bm.MENU)
        elif pc == LOOP:
            self.heard.ask(bm.FIGHT)
        elif pc == PAUSE:
            self.heard.hold = True
        nx.blocks, extra = [], self.extra
        bc.Check.event(self, pc, m, R)
        if pc == DELAY:
            more = abs(self.extra - extra)
            self.c['a delay is another by, T at most (report)'] = max(self.c['a delay is another by, T at most (report)'], round(more))
            if more > 8000 and not self.speed:      # not-address: T: two milliseconds of a delay's hundred
                self.fail('a delay is not as long as it was', '%d T' % (self.extra - extra))
        if pc == KEY and self.heard.hold:           # the pause waits for a key: no time that the game has less of
            self.extra = extra
        for b in nx.blocks:
            self.heard.block(*b)
        if pc in (BEEP, RISE):
            bad, late = two.effect()
            self.effect_late = max(self.effect_late, late)
            for q in bad:
                self.fail('effect: ' + q)

    def ending(self):
        bc.Check.ending(self)
        h = self.heard
        self.c['an effect ends later by, T at most (report)'] = round(self.effect_late)
        if h.n:
            self.c['steps come late by, ms on average (report)'] = round(h.sum / h.n, 1)
            self.c['of 1000 blocks, later than 20 ms (report)'] = round(1000 * sum(v for k, v in h.late.items() if k >= 20) / h.n)


# ---------------------------------------------------------------------------------------------
# Without the game: the player alone
# ---------------------------------------------------------------------------------------------

EV_MENU, EV_FIGHT, EV_PAUSE = 2, 3, 4               # not-address: as the hooks call the player
GH = {0xFD: 0xEF, 0xBF: 0xEF}                       # not-address: G's half-row, H's, each with its key down


class Player:
    """The build's player, called as its hooks call it, a hundredth of a second at a time"""

    def __init__(self, patch, snap):
        self.two, self.y, self.c, self.ex = Machines(patch), patch.music_syms, collections.Counter(), []
        self.faults = self.two.start(snap)
        self.nx, self.down = self.two.nx, ()
        self.count = int(self.nx.wall() // CLOCK_T) + 1
        self.nx.at(self.count * CLOCK_T)
        self.nx.keys = lambda port: GH[port >> 8] if port >> 8 in self.down else 0xFF

    def call(self, name, a=None):
        """-> the blocks that have reached the second chip"""
        R, m, nx = self.two.b.registers, self.two.b.memory, self.nx
        nx.blocks, stop = [], 0xBE00                # not-address: no code of the hooks
        R[SP], R[PC], R[IFF] = 0xBDFE, self.y[name], 0      # not-address: a stack of the check's own
        m[0xBDFE], m[0xBDFF] = stop & 255, stop >> 8        # not-address: the same
        if a is not None:
            R[A] = a
        nx.set_speed(0)
        ops = self.two.b.opcodes
        for _ in range(200000):                     # not-address: instructions at most
            ops[m[R[PC]]]()
            if R[PC] == stop:
                break
        else:
            self.faults.append('the player does not come back')
        for q in nx.bad + nx.away() + (['the speed is not given back'] if nx.nr[7] & 3 else []):
            self.faults.append(q)
        nx.bad = []
        return nx.blocks

    def tick(self, n=1):
        self.count += n                             # to the hundredth: what a call takes itself is less than one
        self.nx.at(self.count * CLOCK_T)
        return self.call('z_poll')


def tunes(patch, snap, behind=300):
    """-> (Counter, faults): every step of both tunes, and `behind` steps of the way round"""
    c, bad = collections.Counter(), []
    for tune, event in ((bm.MENU, EV_MENU), (bm.FIGHT, EV_FIGHT)):
        p, k = Player(patch, snap), 0
        got = p.call('z_ev', event)
        n = len(patch.music.steps[tune]) + behind
        while k < n and len(bad) < 4:
            for _wall, _asked, regs in got:
                if regs != patch.music.frame(tune, k):
                    bad.append('%s, step %d: %s, wanted %s' % (SOUNDS[tune], k, regs.hex(), patch.music.frame(tune, k).hex()))
                k += 1
            got = p.tick()
            if len(got) != 1:
                bad.append('%s, step %d: %d blocks in a hundredth of a second' % (SOUNDS[tune], k, len(got)))
        c['steps of the %s tune' % SOUNDS[tune]] = k
        bad += p.faults[:3]
    return c, bad


def stands(patch, snap):
    """The pause, and G and H: silence at once, and later the tune's next step. One key of the two changes nothing"""
    c, bad = collections.Counter(), []
    want = lambda k: patch.music.frame(bm.FIGHT, k)
    for what in ('pause', 'G and H', 'G', 'H'):
        p = Player(patch, snap)
        k = len(p.call('z_ev', EV_FIGHT))
        for _ in range(40):                         # not-address: steps
            k += len(p.tick())
        p.down = {'G and H': (0xFD, 0xBF), 'G': (0xFD,), 'H': (0xBF,)}.get(what, ())
        got = p.call('z_ev', EV_PAUSE) if what == 'pause' else p.tick()
        still = [any(r[2][8:11]) for r in got]
        for _ in range(500):                        # not-address: steps
            still += [any(r[2][8:11]) for r in p.tick()]
        if what in 'GH':
            if not all(len(still) == 501 for _ in '1') or p.nx.ay[2][:11] != want(k + 500):         # not-address: 1 + 500 steps
                bad.append('the key %s alone is not without effect' % what)
        elif not still or any(still):
            bad.append('%s: not silent' % what)
        else:
            p.down = ()
            got = p.call('z_ev', EV_FIGHT) + p.tick()
            if not got or got[-1][2] != want(k + len(got) - 1):
                bad.append('%s: the tune does not go on where it was' % what)
        c['stands: ' + what] += 1
        bad += p.faults[:3]
    return c, bad
