"""Rod-Land: every cheat with every option of the menu, lives lost in every way (games/rod_land.md).

    python -m nexclash.rod_land_lives_check run BUILD.nex PACK.nxb GAME.z80 CHEATS OPTIONS [WAY ...]
    python -m nexclash.rod_land_lives_check faults BUILD.nex PACK.nxb GAME.z80

BUILD.nex is the finished patch's own build with these options and cheats (nxc.py PATCH GAME --bare --toggle .. --trainer .. -o BUILD.nex). CHEATS:
none, lives, immunity or both; OPTIONS: painted, or anything else for a build without the pack's pictures; with @1 behind it both run at 7 MHz, as after F8.

Two girls play. The original, with the same POKEs in the game's own code, and the build run side by side (rod_land_pages_check.Duo) through the ways
to lose a life: an enemy; the ball; what a boss, a stone and a drop set; both girls in one pass; a boss that stands there; the hurry monster when the
time is up; and once more each after a change of scene. At every pass of the game's loop the banks with the game's code and variables, the registers, the
stack pointer, the memory slots and the speed must be the original's, and the stack pointer the first pass's. The original alone says whether a girl
was touched; what then must happen to her lives is written down here by the names of the cheats, not taken from either machine.
"""
import collections
import os
import sys

import numpy as np

from . import rod_land as rl, rod_land_painted as rp, rod_land_pages_check as pc
from .rod_land_painted_check import PAGE, S

AT = lambda n: S('local.play.' + n)                             # noqa: E731
HITS = {AT('hit1'): 'hit1', AT('hit2'): 'hit2'}
LIVES, SAFE, TOUCHED = (AT('lives1'), AT('lives2')), (AT('safe1'), AT('safe2')), (AT('touched1'), AT('touched2'))
GIRLS = S('local.data.page.record1'), S('local.data.page.record2')
ENEMY, BALL = S('local.rec.enemies'), S('local.rec.ball1')
SCENE, ON = S('local.data.scene.number'), (S('local.data.player1.on'), S('local.data.player2.on'))
# the cheats by what a player reads, as POKEs of the original's instructions: DEC A becomes NOP, CALL Z,nn becomes LD BC,nn
POKES = {'lives': ((AT('life1'), 0x3D, 0), (AT('life2'), 0x3D, 0)), 'immunity': ((AT('hit1') + 8, 0xCC, 1), (AT('hit2') + 8, 0xCC, 1))}         # not-address: instructions
START = 5                                                       # not-address: lives before each way
# the last numbers of the game's own drawing, which the build does not run: IX's low half and the second set of registers
LEFT = {9, 16, 17, 18, 19, 20, 21, 22, 23}                      # not-address: registers of the simulator
PASSES = 400                                                    # not-address: the longest wait for a girl to come back


class Player(pc.Player):
    each = {**pc.EACH, **HITS}
    zero = pc.ZERO + tuple(HITS)
    roll = AT('random') + 3


class Plain(Player):
    """Without the painted pages a build dissolves a scene in its own way, not at the game's places"""
    each = {a: n for a, n in Player.each.items() if n not in ('fade', 'step')}


class Lives(pc.Duo):
    def __init__(self, nex, pack, z80, cheats, painted, change=None, speed=0):
        player, pc.Player = pc.Player, Player if painted else Plain
        try:
            pc.Duo.__init__(self, nex, pack, z80, rp.folder(), change=change)
        finally:
            pc.Player = player
        self.cheats, self.painted, self.speed = cheats, painted, speed
        for m in (self.o, self.n):
            m.nr[7] = speed                                     # the player's choice: every hook finds it and gives it back
        for c in ('lives', 'immunity'):
            for a, was, now in POKES[c]:
                p, i = a >> 13 & 1, a & PAGE - 1                # not-address: bank 0
                if self.o.pages[p][i] != was:
                    raise ValueError('not the instruction at %04X' % a)
                if c in cheats:
                    self.o.pages[p][i] = now
                if self.n.pages[p][i] != self.o.pages[p][i]:
                    self.fail('the build has not the cheats it is said to have', c, hex(a))
        self.took, self.last_at, self.stops = np.zeros(2, int), (0, 0), 0
        self.spoil, self.stack, self.hits, self.passes = None, None, collections.Counter(), 0
        self.ways, self.way = {}, None
        self.lost0, self.first, self.blinked = set(), False, False

    # ---- both machines ----
    def poke(self, a, *v):
        for m in (self.o, self.n):
            for i, x in enumerate(v):
                b = a + i
                p = b >> 13 & 1 if b >= 0xC000 else 4 + (b >> 13 & 1)       # not-address: banks 0 and 2
                m.pages[p][b & PAGE - 1] = x
                if m.slots[b >> 13] == p:
                    m.m[b] = x

    def peek(self, a, n=1):
        """From the original"""
        o = self.o
        o.flush()
        p = a >> 13 & 1 if a >= 0xC000 else 4 + (a >> 13 & 1)               # not-address: banks 0 and 2
        return bytes(o.pages[p][a & PAGE - 1:(a & PAGE - 1) + n])

    def stop(self):
        """Both to their next place"""
        a, b = self.o.go(), self.n.go()
        self.at = a, self.o.frames, self.passes, self.way
        if a != b:
            self.fail('the two go different ways', a, b, hex(self.o.R[pc.PC]), hex(self.n.R[pc.PC]))
            raise RuntimeError('the two go different ways')
        for m in (self.o, self.n):
            m.hard_rom()
        if a in ('hit1', 'hit2'):
            self.hits[a] += 1
        self.first |= a == 'loaded'
        self.stops = 0 if a == 'loaded' else self.stops + (a == 'pass')
        if a in pc.KEYED:
            for m in (self.o, self.n):
                m.press('5')
        return a

    def play(self, n=1, until=None):
        """n passes of the game's loop, or until until() says so -> passes run"""
        for i in range(n):
            while self.stop() != 'pass':
                pass
            self.passes += 1
            if self.spoil:
                self.spoil(self)
            self.same_play()
            if until and until():
                return i + 1
        return n if not until else None

    def same_play(self):
        o, n = self.o, self.n
        o.flush()
        n.flush()
        d = [k for k in pc.ck.hooklib.CMP_R if k != 15 and o.R[k] != n.R[k]]               # not-address: R
        if self.stack is None:
            self.stack = o.R[pc.SP]
        if o.R[pc.SP] != self.stack or n.R[pc.SP] != self.stack:
            self.fail('the stack pointer has moved', hex(o.R[pc.SP]), hex(n.R[pc.SP]), hex(self.stack))
        self.c['passes with registers as the game\'s own drawing leaves them'] += bool(d)
        if set(d) - LEFT:
            self.fail('registers differ', sorted(set(d) - LEFT), [hex(o.R[k]) for k in d], [hex(n.R[k]) for k in d])
        if o.R[pc.IFF] != n.R[pc.IFF]:
            self.fail('interrupts', o.R[pc.IFF], n.R[pc.IFF])
        if o.slots != n.slots or o.o7 != n.o7:
            self.fail('memory slots differ', n.slots, o.slots)
        if n.nr[7] & 3 != self.speed and not self.first:                      # the build works out a scene's first pass at full speed, and waits at its end
            self.fail('speed not given back', n.nr[7])
        if not self.first and self.stops > 2:                   # from pass to pass, without the ones in which a scene is loaded and first shown
            self.took += (o.frames - self.last_at[0], n.frames - self.last_at[1])
        self.last_at, self.first = (o.frames, n.frames), False
        lo, sp = rl.STV - 0x8000, o.R[pc.SP] - 0x8000           # not-address: where bank 2 stands
        for p in (0, 1, 4, 5):
            if o.pages[p] == n.pages[p]:
                continue
            a, b = np.frombuffer(bytes(o.pages[p]), np.uint8), np.frombuffer(bytes(n.pages[p]), np.uint8)
            for i in map(int, np.flatnonzero(a != b)):
                if (p, i) in self.sites or p == 4 and (lo <= i < lo + rl.NSTATE or 0 <= sp - i <= pc.ck.under(n)) or rl.in_plots(p, i) or (p, i) in self.lost0 or pc.ck.by_music(n, p, i, a[i], b[i]):
                    continue
                self.fail('memory differs', p, hex(i), int(a[i]), int(b[i]))
                self.lost0.add((p, i))                          # said once
        for b in n.bad:
            self.fail('not allowed: ' + b)
        n.bad = []
        if n.card.bad:
            self.fail('card', n.card.bad[:2])
            n.card.bad.clear()
        if self.painted and self.passes % 16 == 0:              # not-address: passes
            self.scenery()

    # ---- the ways ----
    def ready(self):
        """Both girls play and can be hurt"""
        return all(self.peek(a)[0] == 1 for a in ON) and not any(self.peek(a)[0] for a in SAFE + (AT('state1'), AT('state2')))        # a state but 0: she falls, dies or is away

    def back_in(self, name):
        """Until both can be hurt. The first time as long as the game lets them blink, later their blinking is ended by hand in both machines, once they are back"""
        if not self.ready() and self.blinked and self.play(PASSES, lambda: not any(self.peek(a)[0] for a in (AT('state1'), AT('state2')))):
            for g in (0, 1):
                if self.peek(SAFE[g])[0]:
                    self.poke(SAFE[g], 0)
                    self.poke(GIRLS[g] + 3, 1)                  # not-address: she is on show
        if not self.ready() and not self.play(PASSES, self.ready):
            self.fail('a girl does not come back', name)
            return False
        self.blinked = self.passes > 100                        # not-address: passes; not on her first arrival
        return True

    def lose(self, name, girls, touch, passes=8):
        """One way: touch() is done at passes until each of the girls is touched -> what became of their lives is what the cheats say"""
        self.way = name
        if not self.back_in(name):
            return
        self.poke(LIVES[0], START)
        self.poke(LIVES[1], START)
        had = collections.Counter(self.hits)
        got = lambda g: self.hits['hit%d' % (g + 1)] - had['hit%d' % (g + 1)]                # noqa: E731
        there = self.peek(BALL, 5)                              # not-address: a ball's record
        for _ in range(passes):
            touch()
            self.play()
            if all(got(g) for g in girls):
                break
        for a in TOUCHED:
            self.poke(a, 0)
        if self.peek(BALL + 4)[0] == 2:                         # not-address: a ball of the scenes from 27 on
            self.poke(BALL, *there)                             # it goes on where it was
        touched = [g for g in girls if got(g)]
        if 'immunity' in self.cheats or not touched:
            self.play(3)
        elif not self.play(PASSES, lambda: any(self.peek(SAFE[g])[0] or not self.peek(ON[g])[0] for g in touched)):
            self.fail('a girl that was touched does not come back', name)
        left = [self.peek(a)[0] for a in LIVES]
        for g in girls:
            if g not in touched:
                self.fail('this way does not touch her', name, g + 1)
                continue
            times = 0 if 'immunity' in self.cheats or 'lives' in self.cheats else 1
            if (START - left[g]) != times:
                self.fail('her lives are not what the cheats say', name, g + 1, 'has', left[g], 'should have', START - times)
        self.ways[name] = [got(g) for g in (0, 1)]
        print('   ', self.passes, self.o.frames, name, self.ways[name], flush=True)

    def enemy(self, g):
        line, x = self.peek(GIRLS[g], 2)
        self.poke(ENEMY, line, x)
        if not 0 < self.peek(ENEMY + 3)[0] < 8:                 # not-address: an enemy that walks
            self.poke(ENEMY + 3, 1)

    def ball(self, g):
        """The scene's own ball comes to where she stands, and goes up and down there"""
        line, x = self.peek(GIRLS[g], 2)
        if self.peek(BALL + 4)[0] != 2:                         # not-address: a ball that goes up and down and hurts
            raise RuntimeError('no such ball in this scene')
        self.poke(BALL, line, x, 2, line, 2)                    # not-address: line, column, down, the middle of its way, it hurts

    def scene(self, k):
        """On to scene number k, as the game goes there when a scene is done"""
        self.way = 'to scene %d' % (k + 1)
        self.poke(SCENE, k)
        for m in (self.o, self.n):
            m.R[pc.PC] = pc.AT('scene')
        self.play(2)

    def start(self):
        """From the game file to a game of two, two passes in"""
        self.way = 'start'
        while self.stop() != 'title':
            pass
        for m in (self.o, self.n):
            m.press('2')
        while self.stop() != 'loaded':
            pass
        for m in (self.o, self.n):
            m.R[15] = 0                                         # not-address: R
        for i in pc.SEED:
            self.n.pages[5][i] = self.n.m[0xA000 + i] = self.o.pages[5][i]                   # not-address: where page 5 stands
        self.play(2)
        self.took[:] = 0

    def all(self, ways=None):
        touch = lambda *g: lambda: [self.poke(TOUCHED[i], 255) for i in g]                   # noqa: E731  # not-address: as the game sets it
        want = lambda n, k=0: not ways or n in ways or not k and n + ' in scene 1' in ways    # noqa: E731
        for k, turns in ((0, (('an enemy', 0), ('an enemy', 1), ('a stone', 2))), (26, (('the ball', 0), ('the ball', 1), ('an enemy', 0))),        # not-address: scenes
                         (31, (('the ball', 0), ('an enemy', 1), ('a stone', 2)))):          # not-address: scenes
            turns = [t for t in turns if want(t[0], k)]
            if k and turns:
                self.scene(k)
            for n, g in turns:
                how = {'an enemy': lambda: self.enemy(g), 'the ball': lambda: self.ball(g), 'a stone': touch(0, 1)}[n]
                self.lose('scene %d, %s, %s' % (k + 1, n, 'both girls' if g == 2 else 'girl %d' % (g + 1)), (0, 1) if g == 2 else (g,), how)
        if want('time'):
            self.poke(AT('time'), 1, 0)
            self.poke(AT('time.turns'), 1, 0)
            self.natural('the hurry monster', 700)              # not-address: passes
        if want('boss'):
            self.scene(3)
            self.natural('the boss of scene 4', 250)            # not-address: passes
        if want('last'):
            self.last()
        return self.c

    def natural(self, name, passes):
        """The girls stand, and what comes comes"""
        self.way = name
        self.back_in(name)
        self.poke(LIVES[0], START)
        self.poke(LIVES[1], START)
        had, low = collections.Counter(self.hits), START
        for _ in range(passes // 10):
            self.play(10)
            low = min(low, *(self.peek(a)[0] for a in LIVES))
            if all(self.hits[h] > had[h] for h in ('hit1', 'hit2')) and ('immunity' in self.cheats or low < START or 'lives' in self.cheats):
                break
        self.ways[name] = [self.hits[h] - had[h] for h in ('hit1', 'hit2')]
        if self.cheats and low != START:
            self.fail('a life went with a cheat on', name, low)

    def last(self):
        """The last life of both: the game is over, or not, as the cheats say"""
        self.way = 'the last life'
        self.back_in(self.way)
        self.poke(LIVES[0], 1)
        self.poke(LIVES[1], 1)
        for turn in range(3):
            for a in TOUCHED:
                self.poke(a, 255)                               # not-address: as the game sets it
            for _ in range(PASSES):
                s = self.stop()
                if s == 'over':
                    self.ways['the last life'] = 'over at turn %d' % (turn + 1)
                    if self.cheats:
                        self.fail('the game is over with a cheat on', turn)
                    return
                if s == 'pass':
                    self.passes += 1
                    self.same_play()
                    if _ > (20 if 'immunity' in self.cheats else 100) and self.ready():       # not-address: passes; to die takes fewer
                        break
        self.ways['the last life'] = 'plays on'
        if not self.cheats:
            self.fail('the game is not over without a cheat')


def report(d, name):
    bad = any(k.endswith('!') for k in d.c)
    out = '%s: %s\n' % (name, 'FAULTS' if bad else 'OK') + ''.join('  file %s  MD5 %s\n' % q for q in d.md5.items())
    # the simulator leaves out the original's waits for memory, so these frames are no measure of the pace
    out += '  %d passes side by side in %d frames of the original, %d of the build; stack pointer %04X at every pass\n' % (d.passes, *d.took, d.stack or 0)
    out += ''.join('  %s: %s\n' % q for q in d.ways.items()) + ''.join('  %s: %s\n' % q for q in sorted(d.c.items()))
    return out + ''.join('  %s: %s\n' % (k, x) for k, v in d.ex.items() for x in v)


def named(cheats):
    return {'none': (), 'both': ('lives', 'immunity')}.get(cheats, (cheats,))


def both(a, v):
    """The same byte in both machines, once: what the original then does is not what the cheats' names say"""
    def f(d):
        d.poke(a, v)
    return f


def build(f):
    """In the build alone, at each pass"""
    def g(d):
        d.spoil = lambda d: f(d.n)
    return g


def flag(n):
    n.R[1] ^= 1                                                 # not-address: F's carry


def stack(d):
    def f(d):
        if d.passes > 40:                                       # not-address: passes
            for m in (d.o, d.n):
                m.R[pc.SP] -= 2 * (d.passes - 40)               # not-address: passes
    d.spoil = f


def variable(n):
    n.pages[5][0x17CE] ^= 1                                     # not-address: girl 1's line, 0x97CE
    n.m[0x97CE] ^= 1                                            # not-address: ... where the machine reads it


def cheat(n):
    n.pages[1][AT('life2') & PAGE - 1] = 0                      # the cheat's byte, in the build only
    if n.slots[7] == 1:
        n.m[AT('life2')] = 0


def slot(n):
    n.slots[6] = 1                                              # not-address: the game's second page where its first belongs


def speed(n):
    n.nr[7] = 3                                                 # not-address: 28 MHz


# name: (what it does, what the check has to say, the cheats the check is told)
FAULTS = {
    'girl 1 loses no life, the check knows of no cheat': (both(AT('life1'), 0), 'her lives are not what the cheats say', ()),
    'girl 2 loses no life, the check knows of no cheat': (both(AT('life2'), 0), 'her lives are not what the cheats say', ()),
    'girl 2 is immune, the check knows of no cheat': (both(AT('hit2') + 8, 1), 'her lives are not what the cheats say', ()),
    'a life goes with the cheat on': (both(AT('life1'), 0x3D), 'her lives are not what the cheats say', ('lives',)),         # not-address: DEC A
    'the build alone keeps girl 2\'s life': (build(cheat), 'memory differs', ()),
    'a hook gives back another flag': (build(flag), 'registers differ', ()),
    'the stack grows with each pass': (stack, 'the stack pointer has moved', ()),
    'a hook writes a variable of the game': (build(variable), 'memory differs', ()),
    'a hook leaves another page': (build(slot), 'memory slots differ', ()),
    'a hook leaves the full speed on': (build(speed), 'speed not given back', ()),
}


def faults(nex, pack, z80):
    """On a build without cheats: each fault in a copy of the two machines, a stone on both girls in scene 1"""
    d = Lives(nex, pack, z80, (), True)
    d.start()
    if d.ex:
        raise SystemExit('the start is not clean')
    left = 0
    for name, (do, say, told) in FAULTS.items():
        sys.stdout.flush()
        pid = os.fork()
        if not pid:
            d.cheats = told
            do(d)
            try:
                d.all(['a stone in scene 1'])
            except Exception as e:                              # a machine with a fault may stop altogether
                d.fail('stopped', repr(e)[:100])
            found = say + '!' in d.c
            print('%s %s: %s' % ('caught' if found else 'MISSED', name, sorted(k for k in d.c if k.endswith('!'))), flush=True)
            os._exit(not found)
        left += os.waitpid(pid, 0)[1] != 0
    print('\n'.join('  file %s  MD5 %s' % q for q in d.md5.items()))
    print('%d of %d faults caught' % (len(FAULTS) - left, len(FAULTS)))
    return left


def main(argv):
    if argv[0] == 'run':
        d = Lives(argv[1], argv[2], argv[3], named(argv[4]), argv[5].startswith('painted'), speed=int((argv[5] + '@0').split('@')[1]))
        try:
            d.start()
            d.all(argv[6:])
        except RuntimeError as e:
            d.fail('stopped', str(e)[:200])
        print(report(d, 'lives: %s, %s' % (argv[4], argv[5])))
        return any(k.endswith('!') for k in d.c)
    return faults(*argv[1:4])


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
