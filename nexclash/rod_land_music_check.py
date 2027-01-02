"""Rod-Land, "Atari ST music": its check (games/rod_land.md).

    python -m nexclash.rod_land_music_check record REC.rzx FOLDER                          the recording, once: each scene's start, keys and random numbers
    python -m nexclash.rod_land_music_check play PACK.nxb GAME.z80 FOLDER FIRST LAST BUILD.nex ...       scenes FIRST to LAST as they were played
    python -m nexclash.rod_land_music_check pages PACK.nxb GAME.z80 PART BUILD.nex ...     the pages with and without tunes, the pause, the menu's keys (PARTS)
    python -m nexclash.rod_land_music_check ways PACK.nxb GAME.z80 BUILD.nex ...           each of the game's places that is changed, alone, against the original's code
    python -m nexclash.rod_land_music_check faults PACK.nxb GAME.z80 BUILD.nex ... [WORD ...]  broken builds: each must be found

The original on a 128K and one or more builds on a Next run the game's own code side by side, each with its interrupt and its beam, with the same keys
and random numbers: those of the recording in play, pressed ones on the pages. What every chip is sent is taken down with its time.
- the first AY of a build gets what the original's gets, write for write, but for the volumes of the game's own tune, which are 0, and those of the
  effects, which are two steps softer (SOFT);
- the second gets a tune of the ST's trace frame for frame, three steps louder (UP), none left out and none twice; which tune where is TUNES_OF here, not the build's table;
- the game's memory, its registers, its speed and its stack are the original's at every pass;
- and how late each frame comes, how many go by unheard, how long a note is held while nobody calls, and what the player costs, are counted.
Times here leave out what the original waits for its memory: they compare, they are no measure of the real machine's pace."""
import array
import collections
import hashlib
import os
import pickle
import sys
import zlib

import numpy as np

from . import enginekit, rod_land as rl, rod_land_music as rm, rod_land_painted_check as ck, rod_land_pages_check as pc, ymtune
from .rod_land_painted_check import PAGE, S

IFF, IVEC, PC, SP, TS = pc.IFF, pc.IVEC, pc.PC, pc.SP, pc.TS
A = lambda n: S('local.music.at.' + n)                          # noqa: E731
LOOP, SCENE, LOAD, ROLL = pc.AT('loop'), pc.AT('scene'), S('local.scene.load'), S('local.play.random') + 3
START, STOP, STORY, EXTRA, CLEAR = 0x8CDA, 0x8CE5, S('local.music.to.story'), A('extra'), A('clear')             # not-address: addresses in bank 2
WAITS = (A('key'), A('key') + 8)                                # BOSS CLEAR! waits for a key
WAIT2, PAUSED, WRITER = pc.AT('extra.wait'), A('pause') + 3, A('write')
NUMBER, VECTOR = S('local.data.scene.number'), S('local.data.page.isr')
FIGURES = S('local.rec.player1'), 0x103                         # not-address: the records of all that moves
# which tune belongs where: the list the builder agreed on, by scene, written down here once more
TUNES_OF = [1, 1, 1, 8, 1, 1, 1, 1, 1, 1, 2, 2, 8, 2, 2, 2, 2, 2, 2, 2, 2, 4, 4, 4, 4, 4, 4, 4, 4, 8, 4, 4, 4, 4, 8]
TITLE_TUNE, STORY_TUNE, STORY_10, ENDING, BOSS_CLEAR, EXTRA_TUNE = 4, 6, 7, 5, 3, 9
HOLD = 5                                                        # frames: no note may sound on for longer while nobody calls


# ---- the recording, once ------------------------------------------------------------------------------------------------------------------
def record(rzx, to):
    """A file a scene: the machine as the game begins to set it up, then every port reading with its place, every random number, and a sum of all
    that moves at each pass"""
    from skoolkit import rzxplay as rp
    from . import rzx as RZ
    os.makedirs(to, exist_ok=True)
    cur, n, frames = [None], [0], [0]

    def close():
        if cur[0]:
            with open('%s/%02d.pkl' % (to, cur[0]['scene']), 'wb') as f:
                pickle.dump(cur[0], f)

    def on(pc_, sim):
        M, r = sim.memory, sim.registers
        if pc_ >= 0xC000 and (M[LOOP], M[LOOP + 1], M[LOOP + 2]) != (0xCD, 0xBF, 0xBD):      # not-address: bank 0 is there
            return
        if pc_ == SCENE:
            close()
            n[0] += 1
            cur[0] = dict(scene=M[NUMBER], frame=frames[0], regs=list(r)[:29], o7=M.o7ffd, banks=[zlib.compress(bytes(M.banks[b]), 1) for b in range(8)],
                          keys=bytearray(), at=array.array('H'), rolls=bytearray(), sums=array.array('I'))
        elif cur[0] and pc_ == ROLL:
            cur[0]['rolls'].append(r[15])
        elif cur[0] and pc_ == LOOP:
            cur[0]['sums'].append(zlib.crc32(bytes(M[i] for i in range(FIGURES[0], FIGURES[0] + FIGURES[1]))))

    was = rp.RZXTracer.read_port

    def read_port(self, regs, port):
        v, at = was(self, regs, port), regs[PC]
        m = self.simulator.memory
        if cur[0] and not WAITS[0] <= at < WAITS[1] and m[VECTOR] != 0xC2:              # not-address: on the pages with music keys are pressed anew
            cur[0]['keys'].append(v)
            cur[0]['at'].append(at)
        return v
    rp.RZXTracer.read_port = read_port
    try:
        got = RZ.trace(rzx, {SCENE, ROLL, LOOP}, on, on_frame_end=lambda sim: frames.__setitem__(0, frames[0] + 1))
    finally:
        rp.RZXTracer.read_port = was
    close()
    return got, n[0]


# ---- a machine with an ear ----------------------------------------------------------------------------------------------------------------
class Ear(pc.Player):
    """Every write to the sound chips, with its time; the recording's keys and random numbers"""

    def __init__(self, rom, card=None):
        pc.Player.__init__(self, rom, card)
        self.chip, self.reg, self.first, self.second, self.vol2 = 0, 0, [], [], [0, 0, 0]
        self.regs2, self.asked, self.feed, self.wrong = [0] * 11, [], None, None
        self.calls, self.cost, self.looks, self.room, self.isr, self.name = 0, 0.0, 0.0, None, 0, 'the original'
        self.groups = 0

    def read_port(self, regs, port):
        at = self.R[PC]
        if port & 1 == 0 or port & 0xFF == 0x1F:                # not-address: the keys, a joystick
            if at < 0x4000 and at not in self.keys_at:          # not-address: the build's own look at the keys: none, or G and H
                self.looked = self.now()
                down = self.menu in (True, 'G') and not port & 0x0200 or self.menu in (True, 'H') and not port & 0x4000                       # not-address: the address lines of their rows
                return self.idle & 0xEF if down else self.idle                                  # not-address: their bit in both rows
            if self.feed and at >= 0x4000 and not WAITS[0] <= at < WAITS[1] + 4 and not self.on_page():              # not-address: the ROM
                i = self.feed['i']
                if i >= len(self.feed['keys']) or self.feed['at'][i] != at:
                    self.wrong = self.wrong or (hex(at), i, hex(self.feed['at'][i]) if i < len(self.feed['at']) else 'the end')
                    return self.idle
                self.feed['i'] += 1
                return self.feed['keys'][i]
        return pc.Player.read_port(self, regs, port)

    def write_port(self, regs, port, value, *x):
        if port & 0xC002 == 0xC000:                             # not-address: the chips' register port
            if value >= 0xFC:                                   # not-address: which chip: 3 the first, 2 the second
                self.chip = 3 - (value & 3)
            else:
                self.reg = value
        elif port & 0xC002 == 0x8000:                           # not-address: the chips' data port
            if self.chip:
                self.regs2[self.reg] = value
                if self.reg == 10 and self.seen7:               # not-address: a whole frame, registers 0 to 10
                    self.second.append((self.now(), self.frames, bytes(self.regs2)))
                    self.paged += self.on_page()
                    self.seen7 = False
                elif self.reg == 10 and not any(self.regs2[8:11]):                              # not-address: three volumes of 0: silence at once
                    self.second.append((self.now(), self.frames, None))
                elif self.reg == 7:                             # not-address: the mixer: not part of a silence
                    self.seen7 = True
                if not self.nr.get(8, 0) & 2:                   # not-address: the NextReg of the three AYs
                    self.bad.append('the second AY is not switched on')
            else:
                self.first.append((self.reg, value))
        else:
            pc.Player.write_port(self, regs, port, value, *x)
    seen7 = False
    menu = False                                                # G and H are held; 'G', 'H': one alone
    music = False
    looked, gap, hushed = None, 0.0, False                      # the build's own look at G and H: when; the longest time from it to the menu's way in while a tune sounds; silent there?
    passed = None
    paged = 0                                                   # frames of tunes sent on a page
    until = None                                                # a frame: go() comes back then
    keys_at = range(0)                                          # the game's own look at the keys on BOSS CLEAR!, which the music's way in does for it

    def on_page(self):
        return (self.m[VECTOR] | self.m[VECTOR + 1] << 8) == pc.TUNE

    def go(self, limit=40000000):
        """To the next pass, load or wait -> its name; what the game asks of its player is taken down on the way"""
        sim = self.sim
        r, ops, m = sim.registers, sim.opcodes, sim.memory
        first, room, t0 = True, self.room, None
        for _ in range(limit):
            p = r[PC]
            if p in STOPS and not first and p != self.passed and (p < 0xC000 or self.slots[6] == BANKED[p]):            # not-address: where the 128K pages its banks
                self.passed = p if STOPS[p] in ('over', 'extra wait') else None                 # a loop that counts down: once is enough
                return STOPS[p]
            first = False
            if p in WATCH:
                if p == ROLL:
                    if self.feed:
                        self.rolls += 1
                        q = self.feed['rolls']
                        r[15] = q[self.rolls - 1] if self.rolls <= len(q) else 0                # not-address: R
                    else:
                        self.rolls += 1
                        r[15] = self.rolls * 37 & 0x7F          # not-address: R; any numbers
                elif p == WRITER:
                    if self.slots[7] == 13:                     # not-address: bank 6
                        self.groups += 1
                        self.asked.append(('send', m[S('local.music.driver.on')], m[S('local.music.driver.effect')], len(self.first)))
                elif p == MENU:
                    if self.slots[6] == 0 and self.music:
                        self.hushed = not any(self.regs2[8:11])                                 # not-address: three volumes
                        if not self.hushed:                     # seen too early, a key pressed since would leave a note hanging
                            self.gap = max(self.gap, self.now() - self.looked if self.looked is not None else LOOK + 1)
                        self.looked = None
                elif p == STORY:
                    self.asked.append(('story', r[7]))         # not-address: L
                elif p == START:
                    self.asked.append(('start', r[6] << 8 | r[7], m[NUMBER]))                   # not-address: HL
                elif p == STOP:
                    self.asked.append(('stop',))
                elif p == EXTRA:
                    self.asked.append(('extra',))
                elif p == CLEAR:
                    self.asked.append(('clear',))
            if room:                                            # what the player costs: from a way in to its end
                inside = room[0] <= p < room[1] or self.slots[0] == room[2]
                if inside and t0 is None:
                    t0, look = self.now(), p == room[3]
                elif t0 is not None and not inside:
                    if look:                                    # a hook waits for the beam: its looks at the line cost the game nothing
                        self.looks += self.now() - t0
                    else:
                        self.cost += self.now() - t0
                        self.calls += 1
                    t0 = None
            op = m[p]
            if op == 0x76:                                      # not-address: HALT
                if not r[IFF]:
                    raise RuntimeError('HALT with interrupts off at %04X' % p)
                if self.due is None or r[TS] < self.due:
                    self.next_frame()
                    r[TS] = int(self.due) + 1
                r[PC] = p + 1
                self.interrupt()
                if self.frames == self.until:
                    return 'time'
                continue
            if p == 8 and self.nr[0x0A] & 0x10 and self.card:   # not-address: RST 8 with the card's ROM
                self.card.rst8(r, m, {**self.nr, 0x50: self.slots[0], 0x51: self.slots[1]})      # not-address: NextReg numbers
                continue
            ops[op]()
            if self.due is None:
                self.next_frame()
            elif r[TS] >= self.due and op != 0xFB:              # not-address: EI: the instruction behind it comes first
                if op == 0xED and m[p + 1] in (0x57, 0x5F) and r[IFF]:              # not-address: LD A,I and LD A,R at the interrupt
                    r[1] &= 0xFB                                # not-address: P/V
                self.interrupt()
                if self.frames == self.until:
                    return 'time'
        raise RuntimeError('nothing more happens at %04X, frame %d' % (r[PC], self.frames))


STOPS = {LOOP: 'pass', LOAD: 'load', SCENE: 'scene', pc.AT('title'): 'title', pc.AT('letter'): 'letter', WAITS[0]: 'key', WAIT2: 'extra wait', PAUSED: 'paused', pc.AT('over.wait'): 'over',
         pc.AT('controls'): 'controls', pc.AT('key'): 'name', pc.AT('over.key'): 'over key', pc.AT('credits.wait'): 'credits', pc.AT('end.wait'): 'end'}
BANKED = {a: 0 if a in (LOOP, SCENE) else 6 for a in STOPS}     # not-address: the page at slot 6 while the place counts
MENU = S('local.music.to.head')                                                # where the menu in play has its way in
LOOK = 150                                                      # T of the 3.5 MHz clock: so old may the look for G and H be where the menu comes
WATCH = {ROLL, WRITER, STORY, START, STOP, EXTRA, CLEAR, MENU}


# ---- the tunes, from the trace alone ------------------------------------------------------------------------------------------------------
UP, DOWN = 3, 2                                                 # steps of volume: the tunes are played louder, the game's effects softer than they are written
SOFT = bytes(max(1, v - DOWN) if v else 0 for v in range(16))   # not-address: volumes


class Tunes:
    def __init__(self, path):
        self.rows = {}
        for k, rows in rm.load(path).items():
            ay = [a[:8] + bytes(v + UP if v else 0 for v in a[8:11]) for a in ymtune.ym_to_ay(rows)]                # not-address: registers
            way = rm.TUNES[k]
            if way is None:
                end = max(i for i, a in enumerate(ay) if any(a[8 + c] and a[7] >> c & 9 != 9 for c in range(3))) + 1       # not-address: registers
                self.rows[k] = [ymtune.heard(a) for a in ay[:end]], None
            else:
                self.rows[k] = [ymtune.heard(a) for a in ay[:sum(way)]], way[0]

        self.rests = {k: next(i for i, g in enumerate(rows) if g != SILENT) for k, (rows, _) in self.rows.items()}

    def __call__(self, k, i):
        """What is heard in frame i of tune k"""
        rows, back = self.rows[k]
        if i < len(rows):
            return rows[i]
        return SILENT if back is None else rows[back + (i - back) % (len(rows) - back)]


SILENT = ymtune.heard(bytes(11))


def audible(a):
    """What is heard, without a channel whose tone and noise are both off: its volume is a level, not a sound"""
    return ymtune.heard(a[:8] + bytes(0 if a[7] >> c & 9 == 9 else a[8 + c] for c in range(3)))                 # not-address: registers


class Voice:
    """One build's second AY: which tune, which of its frames, when"""

    def __init__(self, tunes):
        self.t, self.k, self.i, self.begun, self.bad = tunes, None, 0, [], []
        self.late, self.gone, self.held, self.last, self.frames = collections.Counter(), 0, (0.0, None), None, 0
        self.where, self.twice = collections.Counter(), []

    loud = False
    rest = 0                                                    # frames of silence a tune of the page may begin with

    def hear(self, writes, where, play):
        """writes: [(time, frame, registers)]; play: they come from the beam, not from the pages' interrupt"""
        w = ck.T_LINE * 311                                     # not-address: lines
        for at, frame, regs in writes:
            if regs is None:
                self.loud = False
                continue
            g = ymtune.heard(regs)
            if self.k and g == self.t(self.k, self.i):
                self.i += 1
                if self.rest:                                   # it was no tune's beginning
                    self.bad.append((where, frame, self.k, self.i, '%d frames of silence' % self.rest))
                    self.rest = 0
            elif g == SILENT and self.rest < max(self.t.rests.values()):                                 # a tune may begin with silence: the next note tells
                self.rest += 1
                self.i += 1
                continue
            else:
                k = [k for k in self.t.rows if self.t.rests[k] in (0, self.rest) and self.t(k, self.t.rests[k]) == g]
                if k:
                    self.k, self.i, self.rest = k[0], self.t.rests[k[0]] + 1, 0
                    self.begun.append((k[0], where, frame))
                else:
                    self.bad.append((where, frame, self.k, self.i, regs.hex()))
                    self.i += 1
            x = at - pc.INT * ck.T_LINE
            n = int(x // w)
            self.frames += 1
            if play:
                self.late[min(int((x / w - n) * 20), 19)] += 1
            if self.last is not None and play:
                if n == self.last[1] and self.begun[-1][1:] != (where, frame):
                    self.twice.append((where, frame, self.k, self.i))
                if n > self.last[1] and self.loud:
                    self.gone += n - self.last[1] - 1
                    self.where[where, n - self.last[1] - 1] += n > self.last[1] + 1
                if self.loud and at - self.last[0] > self.held[0] * w:
                    self.held = (at - self.last[0]) / w, where, frame
            self.last, self.loud = (at, n), g != SILENT


# ---- the original and builds side by side ---------------------------------------------------------------------------------------------------
class Choir:
    def __init__(self, pack, z80, nexes, change=None, cost=True):
        from . import z80tonex
        self.c, self.ex, self.at = collections.Counter(), {}, None
        self.tunes = Tunes(os.path.join(rm.folder(), rm.FILE))
        z = z80tonex.Z80Snapshot(z80)
        self.banks = {b: bytes(d) for b, d in z.banks.items()}
        self.o, self.ns, self.md5 = Ear(ck.rom()), [], {}
        self.y = rm.syms(enginekit.load_profile('rod_land'))
        for b, d in self.banks.items():
            self.o.pages[2 * b], self.o.pages[2 * b + 1] = bytearray(d[:PAGE]), bytearray(d[PAGE:])
        for f in nexes:
            run = ck.Run(f, pack, z80, change, machine=Ear)
            self.md5.update({os.path.basename(k): v for k, v in run.md5.items()})
            n = run.n
            n.name = os.path.basename(f)[:-4]
            n.sites = {(p, i) for p in range(16) for i in range(PAGE) if self.o.pages[p][i] != n.pages[p][i] and not (p == 4 and i < rl.NSTATE)}
            n.code = {k: n.pages[k[0]][k[1]] for k in n.sites}
            n.voice = Voice(self.tunes)
            n.music = n.pages[13][WRITER & PAGE - 1] == 0xC3    # not-address: JP
            n.room = (0x3740, 0x3A00, 2 * rm.BANKS[0], self.y['mu_look']) if n.music and cost else None                # not-address: the music's room in the ROM copy; its page
            n.isr, n.keys_at = self.y['mu_isr'], range(self.y['mu_key'], self.y['mu_extra'])
            self.ns.append(n)
        R = [z.a, z.f, z.bc >> 8, z.bc & 255, z.de >> 8, z.de & 255, z.hl >> 8, z.hl & 255, z.ix >> 8, z.ix & 255, z.iy >> 8, z.iy & 255, z.sp, 0, z.i, z.r,
             z.a_, z.f_, z.bc_ >> 8, z.bc_ & 255, z.de_ >> 8, z.de_ & 255, z.hl_ >> 8, z.hl_ & 255, z.pc, 0, z.iff1, z.im, 0]
        for m in self.all:
            m.real, m.t_last = 0.0, 0
            m.R[:] = R
            m.nr[7] = 0
            for s, p in enumerate(m.home(z.port7ffd)):
                m.put(s, p)
            m.first, m.second, m.asked = [], [], []
        self.want, self.cur, self.next, self.told = [], None, None, set()
        if self.o.pages[13][S('local.music.driver.on') & PAGE - 1] == 0:  # not-address: bank 6
            self.begin(TITLE_TUNE, 'the game file')             # it is taken at the title, its tune playing
        self.turn, self.sent = collections.Counter(), collections.defaultdict(list)

    @property
    def all(self):
        return [self.o] + self.ns

    def fail(self, k, *info):
        self.c[k + '!'] += 1
        self.ex.setdefault(k, [])
        if len(self.ex[k]) < 4:
            self.ex[k].append((self.at,) + info)

    def press(self, k, reads=4):
        for m in self.all:
            m.press(k, reads)

    def begin(self, k, where):
        self.cur = k
        if k:
            self.want.append((k, where))

    def follow(self, where):
        """What the original asked of its player -> the tunes that must have begun"""
        for what, *x in self.o.asked:
            if what == 'story':
                self.next = {1: STORY_10, 3: ENDING}.get(x[0])
            elif what == 'start':
                self.exact = False                              # until the next scene is set up from the recording
                self.begin(TITLE_TUNE if x[0] == S('local.music.tune.title') else self.next or STORY_TUNE, where)
                self.next = None
            elif what == 'stop':
                self.cur = None
            elif what in ('clear', 'extra'):
                self.begin(BOSS_CLEAR if what == 'clear' else EXTRA_TUNE, where)
        if where == 'pass':
            k = TUNES_OF[self.o.m[NUMBER]]
            if self.cur != k:
                self.begin(k, where)
        if where == 'extra wait':
            self.cur = None

    def sound(self, where, was=False):
        """The writes since the last stop"""
        o = self.o
        for m in self.all:
            self.steps(m)
        send = [e for e in o.asked if e[0] == 'send']
        rest = [w for w in o.first]
        for n in self.ns:
            mine = [e for e in n.asked if e[0] == 'send']
            if where == 'pass' and self.playing:                # from pass to pass: write for write
                self.c['passes whose writes are compared'] += 1
                due = [(r, SOFT[v]) if r == 8 else (r, v) for r, v in rest] if n.music else rest                # not-address: the register of the effect's volume
                a, b = (n.first, due) if self.exact else (self.heard(n.first), self.heard(due))
                if a != b:
                    self.fail('the first AY gets something else in play', n.name, a[:13], b[:13])
            else:                                               # a page: as many steps of the player as both have
                self.by_steps(n, mine, send)
            if n.music:
                if n.wrong:
                    self.fail('other keys are read', n.name, n.wrong)
                if n.gap > LOOK:
                    self.fail('G and H are looked for too early', n.name, n.gap)
                self.c['longest from the look for G and H to the menu, T: ' + n.name] = max(self.c['longest from the look for G and H to the menu, T: ' + n.name], round(n.gap))
                n.gap = 0.0
                if where == 'pass' and self.playing and not was and any(r is None for *_, r in n.second):
                    self.fail('silent in play', n.name)
                n.voice.hear(n.second, where, not n.on_page())
                if n.voice.bad:
                    self.fail('not the tune\'s next frame', n.name, n.voice.bad[:2])
                    n.voice.bad = []
                if n.voice.twice:
                    self.fail('two frames of a tune in one of the picture', n.name, n.voice.twice[:3])
                    n.voice.twice = []
                if n.voice.held[0] > HOLD:
                    self.fail('a note sounds on while nobody calls', n.name, n.voice.held)
                    n.voice.held = 0.0, None
                if (self.cur is None or where == 'paused') and where not in ('pass', 'scene') and any(n.regs2[8:11]):           # not-address: registers
                    self.fail('a note hangs', n.name, bytes(n.regs2).hex())
            elif n.second:
                self.fail('the second AY is used without the line', n.name)
            n.first, n.second, n.asked, n.paged = [], [], [], 0
        o.first, o.asked = [], []

    @staticmethod
    def heard(writes):
        """Behind a story page, which a build may show some frames longer, the game's tune has left other numbers in channels that are silent"""
        if [r for r, _ in writes] != list(range(11)) * (len(writes) // 11):
            return writes
        return [ymtune.heard(bytes(v for _, v in writes[i:i + 11])) for i in range(0, len(writes), 11)]

    def by_steps(self, n, mine, send):
        """On the pages a build may take some frames longer (it reads the card): the player's steps are compared, one by one from the tune's start (steps())"""
        if n.music and n.on_page() and n.paged != sum(on == 0 for _, on, _, _ in mine):
            self.fail('not a frame of the tune for each step of the player', n.name, n.paged, len(mine))
        for m, sends in ((n, mine),):
            for _, on, fx, at in sends:
                g = m.first[at:at + 11]
                if [r for r, _ in g] != list(range(11)):
                    self.fail('a step of the player without its 11 writes', getattr(m, 'name', 'the original'), g)
                    continue
                v = [v for _, v in g]
                if on == 0 and m is not self.o and n.music:
                    self.c['steps of the game\'s tunes without their volumes'] += 1
                    if v[9] or v[10] or v[8] and not fx:
                        self.fail('the game\'s own tune is heard', n.name, v)

    def steps(self, m):
        """What the player sent, tune by tune"""
        for e in m.asked:
            if e[0] in ('start', 'stop'):
                self.turn[m.name] += 1
            elif e[0] == 'send' and not self.playing:
                _, on, fx, at = e
                self.sent[m.name, self.turn[m.name]].append((on, fx > 0, bytes(v for _, v in m.first[at:at + 11])))

    def compare_steps(self):
        for n in self.ns:
            for k in range(self.turn[self.o.name] + 1):
                for i, (a, b) in enumerate(zip(self.sent[self.o.name, k], self.sent[n.name, k])):
                    if a[1] != b[1]:                            # an effect begins at another step of a page that took longer
                        self.c['steps with an effect on one side'] += 1
                        continue
                    self.c['steps of the player compared'] += 1
                    masked = n.music and a[0] == 0
                    if n.music:
                        a = a[0], a[1], a[2][:8] + bytes((SOFT[a[2][8]],)) + a[2][9:]           # not-address: the three volumes
                    loud = (a[2][8:9] if a[1] else b'\0') + bytes(2)                            # not-address: the three volumes of a tune of the game's own: none
                    # a channel the original keeps silent may hold what the page before left there
                    if a[:2] != b[:2] or masked and b[2][8:] != loud or audible(a[2]) != audible(b[2][:8] + a[2][8:] if masked else b[2]):            # not-address: the three volumes
                        self.fail('the player sends something else', n.name, k, i, a[2].hex(), b[2].hex())

    playing = False

    def same(self, where):
        """The game's memory, registers, slots, speed and stack at a pass"""
        o = self.o
        o.flush()
        for n in self.ns:
            n.flush()
            d = [k for k in ck.hooklib.CMP_R if k != 15 and o.R[k] != n.R[k]]               # not-address: R
            if set(d) - LEFT:
                self.fail('registers differ', n.name, sorted(set(d) - LEFT), [hex(o.R[k]) for k in d], [hex(n.R[k]) for k in d])
            if o.slots != n.slots or o.o7 != n.o7:
                self.fail('memory slots differ', n.name, n.slots, o.slots)
            if n.nr[7] & 3 and not self.fresh:
                self.fail('speed not given back', n.name, n.nr[7])
            sp = o.R[SP] - 0x8000                               # not-address: where bank 2 stands
            for p in (0, 1, 4, 5, 12, 13)[:None if self.exact else 4]:                          # not-address: banks 0, 2 and the player's
                if o.pages[p] == n.pages[p]:
                    continue
                a, b = np.frombuffer(bytes(o.pages[p]), np.uint8), np.frombuffer(bytes(n.pages[p]), np.uint8)
                for i in map(int, np.flatnonzero(a != b)):
                    if (p, i) in n.sites or p == 4 and (i < rl.NSTATE or 0 <= sp - i <= 80) or rl.in_plots(p, i) or (n.name, p, i) in self.told:       # not-address: bytes under the stack
                        continue
                    if ck.by_music(n, p, i, a[i], b[i]):
                        continue
                    self.told.add((n.name, p, i))
                    self.fail('memory differs', n.name, p, hex(i), int(a[i]), int(b[i]))
            for b in n.bad if not self.edge else [b for b in n.bad if b != 'a write into the ROM']:
                self.fail('not allowed: ' + b, n.name)
            n.bad = []
        self.edge = False

    edge = False                                                # the game's own plotter wrote over the edge of the screen, into the ROM
    fresh = False
    exact = False                                               # from the first scene of the recording on: the pages before it may take a build some frames longer

    def stop(self):
        """All to their next place"""
        names = [m.go() for m in self.all]
        a = names[0]
        self.at = a, self.o.m[NUMBER] + 1, self.o.frames
        if set(names) != {a}:
            self.fail('they go different ways', names)
            raise RuntimeError('they go different ways: %s' % names)
        for m in self.all:
            m.hard_rom()
            self.edge |= m is self.o and m.into_rom > 0
            if m.into_rom and not self.o.into_rom:
                self.fail('the build writes into the ROM', m.name)
        for m in self.all:
            m.into_rom = 0
        self.follow(a)
        was, self.silent = self.silent, False
        if was:
            for n in self.ns:
                if n.music and not n.hushed:
                    self.fail('not silent where the menu comes', n.name, len(n.second))
        self.sound(a, was)
        if a == 'scene':
            self.playing = False
        elif a == 'pass':
            self.fresh = not self.playing
            self.same(a)
            self.playing = True
        self.c['stops: ' + a] += 1
        return a

    def stay(self, frames):
        """So many frames where they are: nothing may sound"""
        for m in self.all:
            m.until = m.frames + frames
            a = m.go()
            m.until = None
            if a != 'time':
                self.fail('not where it was to wait', m.name, a)
            if m is not self.o and (any(r is not None for *_, r in m.second) or any(m.regs2[8:11])):                            # not-address: registers
                self.fail('not silent', m.name, len(m.second))

    def run(self, todo, limit=20000):                           # not-address: a number of stops
        """A part: [(stop, what to do there)], from the game file on"""
        todo = list(todo)
        while todo and limit:
            limit -= 1
            a = self.stop()
            if a != todo[0][0]:
                if a in KEYED:
                    self.press('5')
                continue
            for what, *x in todo.pop(0)[1]:
                if what == 'stay':
                    self.stay(*x)
                elif what == 'menu':                            # G and H in the next pass
                    for m in self.all:
                        m.menu = x[0]
                elif what == 'silent first':
                    self.silent = True
                for m in self.all:
                    if what == 'key':
                        m.press(*x)
                    elif what == 'poke':
                        for i, v in enumerate(x[1]):
                            m.pages[4 + (x[0] + i >> 13 & 1)][x[0] + i & 0x1FFF] = v            # not-address: bank 2, a page's bytes
                            m.m[x[0] + i] = v
                    elif what == 'pc':
                        m.R[PC] = x[0]
                        self.playing = False
        if todo:
            self.fail('the part does not end', todo[0])

    silent = False

    def done(self):
        self.compare_steps()
        for n in self.ns:
            if n.music and [k for k, *_ in n.voice.begun] != [k for k, _ in self.want]:
                self.fail('other tunes', n.name, [b[:2] for b in n.voice.begun][:40], self.want[:40])
        return self.c

    # ---- a scene of the recording ----
    def start(self):
        """From the game file to scene 1, two passes in"""
        while self.stop() != 'title':
            pass
        self.press('1')
        while self.stop() != 'load':
            pass
        for m in self.all:
            m.R[15] = 0                                         # not-address: R
        for _ in range(2):
            while self.stop() != 'pass':
                pass

    def scene(self, e):
        """The recording's scene, from the moment the game sets it up to that of the next"""
        banks = [zlib.decompress(b) for b in e['banks']]
        for m in self.all:
            m.flush()
            for p in range(16):
                d = bytearray(banks[p >> 1][(p & 1) * PAGE:][:PAGE])
                if m is not self.o:
                    for (q, i), v in m.code.items():
                        if q == p and d[i] == self.first_bytes(p, i):
                            d[i] = v
                    if p == 4:
                        d[:rl.NSTATE] = m.pages[4][:rl.NSTATE]
                        if m.music and d[VECTOR & PAGE - 1] == 0xD8:                            # not-address: the interrupt in play
                            d[VECTOR & PAGE - 1:VECTOR + 2 & PAGE - 1] = m.isr.to_bytes(2, 'little')
                m.pages[p][:] = d
            ts = m.R[TS]
            m.real, m.t_last = m.now(), ts
            m.R[:] = e['regs']
            m.R[TS] = ts
            m.slots = [s if s == 0xFF else None for s in m.slots]
            for s, p in enumerate(m.home(e['o7'])):
                m.put(s, p)
            m.feed = dict(keys=e['keys'], at=e['at'], rolls=e['rolls'], i=0)
            m.rolls = 0
        self.exact, t0 = True, [m.now() for m in self.all]
        self.playing, k = False, 0
        self.c['scenes'] += 1
        while True:
            a = self.stop()
            if a == 'scene':
                break
            if a in KEYED:
                self.press('5')
            if a == 'pass':
                d = bytes(self.o.m[FIGURES[0]:FIGURES[0] + FIGURES[1]])
                if k < len(e['sums']) and zlib.crc32(d) != e['sums'][k]:
                    self.fail('the original does not play as recorded', k)
                k += 1
                if k == 1:
                    t0 = [m.now() for m in self.all]
                if k == len(e['sums']):
                    break
        self.c['passes'] += k
        return k, [m.now() - t for m, t in zip(self.all, t0)]

    def first_bytes(self, p, i):
        return self.banks[p >> 1][(p & 1) * PAGE + i]


SP_KEPT = (0xDAF, 0xDB0)                                       # not-address: 0x8DAF, a page's bytes
KEYED = ('key', 'over key', 'credits', 'end')                   # these pages stay until a key is pressed
LEFT = set(range(12)) | set(range(16, 24))                      # not-address: registers in which the game's own drawing leaves its last numbers


# ---- the pages, the pause, the menu's keys ------------------------------------------------------------------------------------------------
T, PASS = 'title', ('pass', ())
ONE, TWO = (T, [('key', '1')]), (T, [('key', '2')])
POKE = lambda *do: ('pass', [('poke', S('local.data.' + a), b) for a, b in do])                   # noqa: E731


def scenes(start, *numbers):
    """One scene number after the other, each as the game goes to it when a scene is done"""
    out = [start]
    for k in numbers:
        out += [PASS, ('pass', [('poke', NUMBER, [k]), ('pc', SCENE)])]
    return out


PARTS = {
    'strike': [(T, [('key', '3')]), ('controls', [('key', '3')]), ('controls', [('key', 'X', 9)]), (T, [('key', '1')])] + [PASS] * 32 + [('pass', [('key', '0', 6)])] + [PASS] * 14,
    'attract': [(T, ()), ('letter', ()), (T, ()), ('letter', ()), (T, ())],
    'controls': [(T, [('key', '3')]), ('controls', [('key', 'X', 9)]), ('letter', ()), (T, [('key', '1')]), PASS, PASS],
    'stories': scenes(ONE, 2, 10, 34) + [PASS, PASS],
    'clear': scenes(TWO, 3, 4) + [('load', ()), PASS, PASS],
    'extra': [ONE, PASS, POKE(('page.letters1', [31])), ('extra wait', ()), ('load', ()), PASS, PASS],
    'block': scenes(ONE, 1) + [PASS, PASS],
    'over': [ONE, PASS, POKE(('player1.on', [0, 0]), ('page.score1', [0] * 6)), (T, ())],
    'names': [TWO, PASS, POKE(('player1.on', [0, 0]), ('page.score1', [5, 0, 0, 4, 0, 0])), ('name', [('key', 'J')]), ('name', [('key', '\n')]), ('name', [('key', 'N')]),
              ('name', [('key', '\n')]), (T, ())],
    'end': scenes(ONE, 35) + [('end', [('key', '5')]), ('load', ()), PASS, PASS],
    'pause': [ONE] + [PASS] * 30 + [('pass', [('key', '2', 1)]), ('paused', [('stay', 60), ('key', '2', 1)])] + [PASS] * 30,
    'one key': [ONE] + [PASS] * 30 + [('pass', [('menu', 'G')])] + [PASS] * 5 + [('pass', [('menu', 'H')])] + [PASS] * 5 + [('pass', [('menu', False)])] + [PASS] * 10,
    'menu': [ONE] + [PASS] * 30 + [('pass', [('menu', True), ('silent first',)]), ('pass', [('menu', False)])] + [PASS] * 30,
}


# ---- each changed place alone -------------------------------------------------------------------------------------------------------------
TO = lambda n: S('local.music.to.' + n)                         # noqa: E731
BACK = 0x8123                                                   # not-address: a return address nobody runs
# place: (its bank at 0xC000, where the original's code and the build's come together again)
WAYS = {'scene': (0, TO('scene')), 'rows1': (0, A('rows1') + 3), 'rows2': (0, A('rows2') + 3), 'rows3': (4, A('rows3') + 3), 'rows4': (0, A('rows4') + 3), 'head': (0, TO('head')), 'girls': (0, TO('moved')), 'show': (0, S('local.pass.entry')), 'cells': (0, A('cells') + 3), 'draw1': (0, A('draw1') + 3), 'draw2': (0, A('draw2') + 3),
        'panel': (0, S('local.page.panel.print')), 'unpack': (0, TO('unpack')), 'key': (3, A('key') + 3), 'pause': (0, TO('quiet')), 'extra': (0, A('extra') + 3),
        'extra.end': (0, TO('quiet')), 'clear': (0, A('clear') + 3), 'story': (0, TO('story')), 'ending': (0, TO('story')), 'start': (6, A('start') + 4),
        'write': (6, BACK), 'drive1': (6, A('drive1') + 3), 'drive2': (6, A('drive2') + 3)}
ROWS = (0x20, 0x40, 0x60, 0x80, 0xA0, 0xC0, 0xE0, 0x00, 0x20, 0x40)                           # not-address: the dissolve's rows, in the order of a step


def ways(c):
    """Registers, flags, R, stack, memory, slots, speed and the chosen NextReg behind each changed place are those behind the original's code"""
    import random
    c.start()
    rnd, y = random.Random(5), c.y
    c.o.flush()
    for n in c.ns:                                              # the same memory in all: the pages before may have taken them some frames longer
        n.flush()
        for p in range(16):
            d = bytearray(c.o.pages[p])
            for q, i in n.sites | {(4, i) for i in range(rl.NSTATE)} | {(4, VECTOR & PAGE - 1), (4, VECTOR + 1 & PAGE - 1)}:
                if q == p:
                    d[i] = n.pages[p][i]
            n.pages[p][:] = d
    keep = {m: ({p: bytes(d) for p, d in m.pages.items()}, list(m.R)) for m in c.all}
    R = list(c.o.R)

    def one(name, bank, at, end, regs, speed, page):
        got = []
        for m in c.all:
            m.flush()
            for p, d in keep[m][0].items():
                m.pages[p][:] = d
            m.slots = [s if s == 0xFF else None for s in m.slots]
            for s, p in enumerate(m.home(0x10 | bank)):         # not-address: port 0x7FFD
                m.put(s, p)
            m.R[:] = regs
            m.nr[7], m.sel = speed if m is not c.o else 0, 0x43                                # not-address: a NextReg
            if page:
                m.m[VECTOR] = pc.TUNE & 255
            m.first, m.second, m.feed = [], [], None
            r, ops, k = m.R, m.sim.opcodes, 0
            r[PC] = at[m is not c.o]
            sp = r[SP] + (2 if end == BACK else 0) + (-2 if name in CALLED else 0)
            while k < 2000000 and not (k and r[PC] == end and r[SP] == sp):                     # not-address: a number of steps
                ops[m.m[r[PC]]]()
                k += 1
            m.flush()
            low = regs[SP] - 0x8000                             # not-address: where bank 2 stands
            mem = {p: bytes(m.pages[p]) for p in range(16)}
            mem[4] = bytes(0 if low - 64 <= i < low or i < rl.NSTATE or i in SP_KEPT or i in VECTOR_AT or (4, i) in c.ns[0].sites else v for i, v in enumerate(mem[4]))             # not-address: the stack below SP
            got.append((r[PC] == end, r[:15] + r[16:24], r[15], m.slots[2:], m.nr[7] & 3, m.sel if m is not c.o else 0x43, mem, m.first))                              # not-address: a NextReg
        o = got[0]
        for n, g in zip(c.ns, got[1:]):
            c.c['ways compared'] += 1
            c.at = name, hex(bank), 'speed', speed, 'page' if page else 'play'
            quick = name == 'row' and regs[5] == 0 and not page and not speed                  # not-address: E
            want = (o[0], o[1], o[2], o[3], 1 if quick else speed, o[5])
            for what, a, b in zip(('the place behind it', 'registers', 'R', 'memory slots', 'the speed', 'the chosen NextReg'), want, g):
                if a != b and (name, what) not in LEAVES:
                    c.fail('a way: %s' % what, n.name, a, b)
            for p in range(16):
                if o[6][p] != g[6][p]:
                    d = [hex(i) for i in range(PAGE) if o[6][p][i] != g[6][p][i] and (p, i) not in n.sites]
                    if d:
                        c.fail('a way: memory', n.name, p, d[:8])
            a, b = ([w for w in x if w[0] < 8] for x in (o[7], g[7]))                          # not-address: the volumes are the tune's business
            if a != b:
                c.fail('a way: the first AY', n.name, o[7][:12], g[7][:12])

    def regs_(f=None):
        regs = [rnd.randrange(256) for _ in range(24)] + R[24:]
        regs[SP], regs[13], regs[IVEC] = 0x81E0, 0, R[IVEC]     # not-address: the game's stack
        if f:
            f(regs)
        return regs

    for page in (0, 1):
        for speed in (0, 3):                                    # not-address: the CPU's speeds
            for name, (bank, end) in WAYS.items():
                def f(g, name=name, end=end):
                    if name == 'unpack':
                        g[1] &= 0xFE                            # not-address: no carry: there is more
                    if end == BACK:
                        for m in c.all:
                            d = bytearray(keep[m][0][4])
                            d[g[SP] & 0x1FFF], d[g[SP] + 1 & 0x1FFF] = BACK & 255, BACK >> 8    # not-address: a page's bytes
                            keep[m][0][4] = bytes(d)
                one(name, bank, (A(name),) * 2, end, regs_(f), speed, page)
            for e in ROWS[:8]:
                one('row', 0, (A('row'),) * 2, A('row') + 3, regs_(lambda g: g.__setitem__(5, e)), speed, page)         # noqa: B023
        if not page:
            def g(g):
                for m in c.all:
                    d = bytearray(keep[m][0][4])
                    d[g[SP] & 0x1FFF], d[g[SP] + 1 & 0x1FFF] = BACK & 255, BACK >> 8            # not-address: a page's bytes
                    keep[m][0][4] = bytes(d)
            one('interrupt', 0, (TO('isr'), y['mu_isr']), BACK, regs_(g), 0, 0)


VECTOR_AT = (VECTOR & PAGE - 1, VECTOR + 1 & PAGE - 1)
# R is kept in the pass and on the pages. A dissolve, a scene's setting up and the wait for a key at BOSS CLEAR! leave it otherwise: each ends in a HALT, and how long
# that one runs, R's next count, hangs on everything before
LEAVES = {('row', 'R'), ('unpack', 'R'), ('rows1', 'R'), ('rows2', 'R'), ('rows3', 'R'), ('rows4', 'R'), ('key', 'R'), ('write', 'registers')}  # the writer's caller takes its registers from the stack
CALLED = ('scene', 'girls', 'show', 'panel', 'pause', 'extra.end', 'story', 'ending')          # these come together inside the routine called


# ---- broken builds ------------------------------------------------------------------------------------------------------------------------
def _bytes(page, old, new, n=1):
    old, new = bytes.fromhex(old), bytes.fromhex(new)
    a = bytes(page).find(old)
    if a < 0 or bytes(page).count(old) != n:
        raise ValueError('not once in the page: ' + old.hex())
    page[a:a + len(new)] = new


def _way(k, to):
    """The k-th thing the player is called for is another one"""
    def breaks(p, y):
        page, at = p[2 * rm.BANKS[0]], y['mu_jump'] + 2 * k
        page[at:at + 2] = y[to].to_bytes(2, 'little')
    return breaks


def _player(old, new):
    return lambda p, y: _bytes(p[2 * rm.BANKS[0]], old, new)


def _stub(old, new, n=1):
    return lambda p, y: _bytes(p[0xFF, 1], old, new, n)


def _hush(p, y):
    """In place of the look: mu_pause's CALL x_pause, and NZ behind it"""
    page, at = p[0xFF, 1], y['mu_pause'] - PAGE
    _bytes(page, '3EBDDBFEE610', bytes(page[at:at + 3]).hex() + 'AF3C00')                       # not-address: XOR A / INC A / NOP


def _early(p, y):
    """The way in looks first and plays the tune's frame behind it: CALL x_head stands behind the look"""
    page, at = p[0xFF, 1], y['mu_head'] - PAGE
    call, look = bytes(page[at:at + 3]), bytes(page[at + 3:at + 10])                            # PUSH AF / LD A,n / IN A,(n) / AND n
    page[at:at + 10] = look + call


def _at(label, k, new):
    def breaks(p, y):
        p[2 * rm.BANKS[0]][y[label] + k] = new
    return breaks


def _tune_byte(p, y):
    page = p[2 * rm.BANKS[0]]
    w = lambda a: page[a] | page[a + 1] << 8                    # noqa: E731
    at = w(y['YP_TUNES']) + 3                                   # not-address: tune 1's first part: the page and the address of its first stream
    p[page[at]][(w(at + 1) & PAGE - 1) + 1] ^= 4                # not-address: the first byte behind its length


FAULTS = {
    'no tune in play': ('pause', _at('mu_tick', 0, 0xC9)),
    'scene 1 has the tune of scene 11': ('pause', _at('mu_scenes', 0, 2)),
    'one byte of a tune': ('pause', _tune_byte),
    'the game\'s own tune is heard too': ('attract', _player('3E0920013D', '3E0B20013D')),
    'the effects are silent in play': ('strike', _player('3E0B2009', '3E082009')),
    'the tune plays on in the pause': ('pause', _way(6, 'mu_tick')),
    'behind the pause the tune begins anew': ('pause', _way(6, 'mu_off')),
    'G and H do not silence it': ('menu', _stub('3EBDDBFEE610', '3EBDDBFEF610')),
    'one of the two keys is not asked for': ('one key', _stub('3EBFDBFEE610', '3EBFDBFEE600')),
    'silent at every pass': ('pause', _hush),
    'the look for G and H comes too early': ('pause', _early),
    'the tune begins anew in the next scene': ('block', _way(5, 'mu_off')),
    'BOSS CLEAR! with the scene\'s tune': ('clear', _at('mu_fixed', 2, 0)),
    'EXTRA with the scene\'s tune': ('extra', _at('mu_fixed', 3, 0)),
    'EXTRA\'s tune goes on behind it': ('extra', _way(8, 'mu_tick')),
    'the usual tune in the story behind scene 10': ('stories', _way(10, 'mu_tick')),
    'BOSS CLEAR!\'s tune again behind the ending': ('end', _player('3601C3', '3602C3')),
    'the usual tune at the ending': ('end', _way(11, 'mu_tick')),
    'the interrupt asks the line': ('clear', _way(12, 'mu_tick')),
    'every piece unpacked plays a frame': ('block', _way(3, 'mu_beat')),
    'no call while a scene is unpacked': ('block', _stub('F57DE61CCC', 'F57DE61CDA')),
    'the dissolve\'s quick row stays quick': ('clear', _way(14, 'mu_tick')),
    'HL and DE exchanged': ('ways', _stub('D1E1C1F1C9', 'E1D1C1F1C9')),
    'the speed is not given back': ('ways', _stub('7AED920718', '7AED920818')),
    'the chosen NextReg is not given back': ('ways', _stub('ED59CD', '0000CD')),
    'R one too many': ('ways', lambda p, y: p[0xFF, 1].__setitem__(y['mu_rs'] - PAGE, p[0xFF, 1][y['mu_rs'] - PAGE] + 1)),
    'R one too many at the player': ('ways', _stub('ED5F47C663', 'ED5F47C664')),
    'the slots of the rings are not given back': ('pause', _player('D17AED9252', 'D17AED925F')),
}


class Found(Exception):
    pass


def fault(argv, name, build):
    part, breaks = FAULTS[name]
    y = rm.syms(enginekit.load_profile('rod_land'))

    def change(n, when):
        if when == 'started':
            before = {k: bytes(v) for k, v in n.pages.items()}
            breaks(n.pages, y)
            if all(bytes(v) == before.get(k) for k, v in n.pages.items()):
                raise ValueError('the fault changed nothing: ' + name)
    c = Choir(argv[1], argv[2], [build], change=change)
    fail = c.fail

    def found(k, *info):
        fail(k, *info)
        raise Found
    c.fail = found
    try:
        if part == 'ways':
            ways(c)
        else:
            c.run(PARTS[part])
            c.done()
    except Found:
        pass
    except RuntimeError as e:
        return str(e)[:60], c.at
    return '; '.join(k for k in c.c if k.endswith('!')), c.at


def report(c, name):
    out = ['%s: %s' % (name, 'PASSED' if not any(k.endswith('!') for k in c.c) else 'FAILED')]
    out += ['  file %s  MD5 %s' % f for f in sorted(c.md5.items())]
    out += ['  %s: %d' % (k, v) for k, v in sorted(c.c.items())]
    out += ['  %s: %s' % (k, str(v)[:700]) for k, v in c.ex.items()]
    w = ck.T_LINE * 311                                         # not-address: lines
    for n in c.ns:
        if n.music:
            v, s = n.voice, sum(n.voice.late.values())
            q = lambda p: next((i + 1 for i in range(20) if sum(v.late[j] for j in range(i + 1)) >= p * s), 20) / 20             # noqa: E731
            out.append('  %s: %d frames of tunes, %d of them by the beam: half of them within %.2f of a frame, 90%% %.2f, 99%% %.2f; unheard %d; longest without a call %.2f at %s'
                       % (n.name, v.frames, s, q(.5), q(.9), q(.99), v.gone, v.held[0], v.held[1:]))
            out.append('  %s: %d calls, a call %.0f T of the 3.5 MHz clock, %.4f of all time (the looks at the line while a hook waits: %.4f); tunes begun: %s' % (
                n.name, n.calls, n.cost / max(1, n.calls), n.cost / max(1.0, n.now()), n.looks / max(1.0, n.now()), ' '.join('%d@%s' % b[:2] for b in v.begun)[:600]))
            out.append('  unheard, on the way to which place, how many at once: %s' % {'%s %d' % k: q for k, q in v.where.most_common(8)})
            out.append('  lateness by twentieths: ' + ' '.join(str(v.late[i]) for i in range(20)))
    out.append('  frames: ' + ', '.join('%s %.0f' % (getattr(m, 'name', 'original'), m.now() / w) for m in c.all))
    return '\n'.join(out)


def main(argv):
    if argv[0] == 'record':
        print(record(argv[1], argv[2]))
        return 0
    if argv[0] == 'play':
        c = Choir(argv[1], argv[2], argv[6:])
        c.start()
        for k in range(int(argv[4]), int(argv[5]) + 1):
            with open('%s/%02d.pkl' % (argv[3], k - 1), 'rb') as f:
                e = pickle.load(f)
            got, t = c.scene(e)
            print('  scene %d: %d passes of %d; time from the first to the last: %s' % (k, got, len(e['sums']), ', '.join(
                '%s %.4f' % (getattr(m, 'name', 'original'), x / t[0]) for m, x in zip(c.all, t))), flush=True)
        c.done()
        print(report(c, 'scenes %s to %s' % (argv[4], argv[5])))
        return any(k.endswith('!') for k in c.c)
    if argv[0] in ('pages', 'ways'):
        c = Choir(argv[1], argv[2], argv[3 if argv[0] == 'ways' else 4:])
        if argv[0] == 'ways':
            ways(c)
        else:
            c.run(PARTS[argv[3]])
            c.done()
        print(report(c, argv[0] + ('' if argv[0] == 'ways' else ': ' + argv[3])))
        return any(k.endswith('!') for k in c.c)
    if argv[0] == 'faults':
        ran = missed = 0
        builds = [f for f in argv[3:] if f.endswith('.nex')]
        words = [f for f in argv[3:] if f not in builds]
        for f in argv[1:3] + builds:
            with open(f, 'rb') as h:
                print('  file %s  MD5 %s' % (os.path.basename(f), hashlib.md5(h.read()).hexdigest()))
        for name in FAULTS:
            if words and not any(a in name for a in words):
                continue
            ran += 1
            for f in builds:                                    # one of the builds has to show it
                seen, at = fault(argv, name, f)
                print('%s  %-50s %s at %s: %s' % ('found ' if seen else 'not in', name, os.path.basename(f)[:-4], at, seen), flush=True)
                if seen:
                    break
            else:
                missed += 1
                print('MISSED  ' + name, flush=True)
        print('%d faults planted, %d missed' % (ran, missed))
        return missed
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
