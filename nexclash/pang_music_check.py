"""The proof of Pang's "Atari ST music" (pang_music.py, asm/pang_music.asm) on a model of the Next with its second AY.

tunes()     every tune through the player from its first frame to well behind its way round: each frame of registers is the converted one
along()     at every call of the game's sound driver, over a recording or a forced scene of the original, the original's call and the line's from the same moment.
            Which tune is due, its start, its fade and its end are told here from the game's own places that name a tune, begin, fade or silence one, not from what
            the hook looks at. The second AY has that tune's frame; the first AY gets the original's writes but for the tune's volumes, which are 0, so the two musics are
            never heard at once and an effect is what it was; memory, registers (R too), slots, speed and the chosen NextReg are the original's
negatives() planted faults, each of which one of these must find"""
import collections
import copy

from . import hooklib, pang as G, pang_music as pm, z80n

S, BANK, PAGE = G.S, G.BANK, G.BANK // 2
CALLER, BEHIND, NUMBER, STOP_FLAG, STAGE = G.TUNE_CALL, G.TUNE_CALL + 3, S('local.tune.number'), S('local.sound.stop'), G.STAGE_NO
LOOK, FIGURES = G.TUNE_LOOK, S('local.sound.look.go')
PLACE, MAP, BONUS, TITLE, OVER, HURRY, BEGIN, STOP, FADE = (S('local.tune.' + n) for n in ('place', 'map', 'bonus', 'title', 'over', 'hurry', 'begin', 'stop', 'fade'))
NAMES = {PLACE: 4, MAP: 1, BONUS: 1, TITLE: 1}         # not-address: the pages these are in
DRIVER_PAGE, DRIVER = 3, 0xC007                         # not-address: the game's driver
PLAYS, EFFECT, ROWS = 0xC001, 0xC003, 0xC500            # not-address: its tune, its effect, its table of volumes
STEP, FULL = 5, 16                                      # not-address: frames a step of a fade, steps
HOME = {0: 255, 1: 255, 2: 10, 3: 11}                   # not-address: the game's pages in the slots the line uses
SPR, RR = 12, 15                                        # not-address: SkoolKit's places of SP and R
G_KEY, H_KEY = (0xFDFE, 16), (0xBFFE, 16)               # not-address: their half-rows and bits
WATCH = {CALLER, LOOK, *NAMES, OVER, HURRY, BEGIN, STOP, FADE}


class Next(hooklib.NextModel):
    """Two AYs, any page at the first four slots, the keys"""

    def __init__(self, sim, patch=None):
        self.lib, self.map, self.held, self.odd = {}, dict(HOME), {}, []
        self.chip, self.reg, self.log, self.ay = 0xFF, {}, [], {1: bytearray(16), 2: bytearray(16), 3: bytearray(16)}
        self.keys = lambda port: 0xFF
        hooklib.NextModel.__init__(self, sim, t_line=G.LINE_T, lines=311)
        self.nr[8] = 0x1A if patch is None else 0x18    # not-address
        for b, d in (patch.music_banks if patch else {}).items():
            self.lib[2 * b], self.lib[2 * b + 1] = bytearray(d[:PAGE]), bytearray(d[PAGE:])
        if patch:
            y = patch.music_syms
            for p in (y['YP_RINGA'], y['YP_RINGB']):    # whatever lies there
                self.lib[p] = bytearray((i * 7 + p) & 255 for i in range(PAGE))

    def nextreg(self, reg, v):
        m, k = self.sim.memory, reg - 0x50
        if 0 <= k <= 3:
            here = bytes(m[k * PAGE:(k + 1) * PAGE])
            if self.map[k] == HOME[k]:
                self.held[k] = here
            else:
                self.lib[self.map[k]][:] = here
            if v == HOME[k]:
                m[k * PAGE:(k + 1) * PAGE] = self.held.pop(k)
            elif v in self.lib:
                m[k * PAGE:(k + 1) * PAGE] = self.lib[v]
            else:
                self.odd.append('page %d at slot %d' % (v, k))
                return
            self.map[k] = v
        elif k in range(4, 8):
            self.odd.append('slot %d is changed' % k)
        hooklib.NextModel.nextreg(self, reg, v)

    def write_port(self, regs, port, value, *x):
        if port & 0xC002 == 0xC000:                     # not-address: the AY's ports as the Next decodes them: the game's OUTI has B one less
            if value & 0x9C == 0x9C:
                if self.nr[8] & 2:
                    self.chip = value
                else:
                    self.odd.append('another AY is chosen while there is one')
            else:
                self.reg[self.chip & 3] = value & 15
        elif port & 0xC002 == 0x8000:                   # not-address: the AY's other port
            n = (~self.chip & 3) + 1
            self.ay[n][self.reg[self.chip & 3]] = value
            self.log.append((n, self.reg[self.chip & 3], value))
        else:
            hooklib.NextModel.write_port(self, regs, port, value, *x)

    def read_port(self, regs, port):
        return self.keys(port) if port & 0xFF == 0xFE else hooklib.NextModel.read_port(self, regs, port)


class Due:
    """The tune that is to be heard, from what the game says"""

    def __init__(self, music, rows):
        self.music, self.rows = music, rows             # rows: the driver's table: how loud a volume is at a step of a fade
        self.want = self.cur = None
        self.n, self.loud, self.fade, self.order = 0, FULL, 0, []          # order: the tunes as they began

    def name(self, tune):
        self.want = tune

    def begin(self, silent):
        """The service has a tune begin. silent: the original has none for two players: here it goes on, or begins"""
        if silent and self.cur == self.want and self.cur is not None:
            return
        self.cur, self.n, self.loud, self.fade = self.want, 0, FULL, 0
        self.order.append(self.cur)

    def stop(self):
        self.cur = None

    def tick(self):
        """-> the second AY's registers 0 to 10 behind this frame, None: silence"""
        if self.fade:
            self.fade -= 1
            if not self.fade:
                self.fade = STEP
                self.loud -= 1
                if self.loud < 0:
                    self.loud, self.cur = 0, None
        a = self.music.frame(self.cur, self.n) if self.cur else None
        self.n += 1
        if a is None:
            return None
        return a if self.loud == FULL else a[:8] + bytes(self.rows[16 * max(self.loud, 1) + v] for v in a[8:11])      # not-address: a row


class Checker:
    def __init__(self, patch, keys=None, rows=None):
        from .sk import rw_simulator
        self.patch, self.c, self.ex, self.most, self.took = patch, collections.Counter(), {}, 0, 0
        rom = bytes(patch.altrom_low[1]) + patch.page
        self.o, self.b = rw_simulator()(bytearray(rom + bytes(3 * BANK)), {}), rw_simulator()(bytearray(rom + bytes(3 * BANK)), {})
        self.no, self.nb, self.rom = Next(self.o), Next(self.b, patch), rom
        self.nb.keys = keys or self.nb.keys
        self.due, self.sel, self.tunes, self.at = None, 0, collections.Counter(), 0

    def fail(self, k, *info):
        self.c[k + '!'] += 1
        self.ex.setdefault(k, (self.at,) + info)

    def go(self, sim, mem, regs, limit=200000, to=BEHIND):
        m, R = sim.memory, sim.registers
        m[BANK:] = mem
        keep = R[25]                                    # not-address: SkoolKit's place of the time
        R[:len(regs)] = regs
        R[25] = keep
        nx = self.no if sim is self.o else self.nb
        nx.t_last = keep
        t, k = nx.now(), 0
        while R[24] != to:                              # not-address: SkoolKit's place of PC
            sim.opcodes[m[R[24]]]()
            k += 1
            if k > limit:
                self.fail('no end')
                return 0
        return nx.now() - t

    def both(self, mem, regs, to):
        """The original's code and the line's from this moment up to the same place: all but the AYs"""
        o, b, no, nb, p = self.o, self.b, self.no, self.nb, self.patch
        self.sel = self.sel + 5 & 0x7F
        no.sel = nb.sel = self.sel
        was, ours = bytes(mem), bytearray(mem)
        for a, new in p.music_sites:
            ours[a - BANK:a - BANK + len(new)] = new
        t = [self.go(o, was, regs, to=to), self.go(b, ours, regs, to=to)]
        self.took += t[1] - t[0]
        self.most = max(self.most, t[1] - t[0])
        # the machine
        if nb.map != HOME or nb.odd:
            self.fail('a page is not given back', dict(nb.map), nb.odd[:2])
            for k in [k for k in HOME if nb.map[k] != HOME[k]]:
                nb.nextreg(0x50 + k, HOME[k])
            del nb.odd[:]
        if nb.nr[7] & 3:
            self.fail('the speed is not given back')
            nb.set_speed(0)
        if nb.sel != self.sel:
            self.fail('another NextReg is chosen', nb.sel)
        if nb.chip != 0xFF:
            self.fail('the second AY stays chosen')
            nb.chip = 0xFF
        if nb.nr[8] != (0x1A if to == BEHIND or self.c['calls'] else 0x18):         # three AYs from the first call of the driver on
            self.fail('NextReg 8', nb.nr[8])
        if b.memory[:BANK] != self.rom:
            self.fail('a write into the ROM copy')
            b.memory[:BANK] = self.rom
        # the game
        R, Q = o.registers, b.registers
        d = [(k, R[k], Q[k]) for k in hooklib.CMP_R if R[k] != Q[k]]
        if d:
            self.fail('registers', d[:5])
        x, z = bytes(o.memory[BANK:]), bytearray(b.memory[BANK:])
        for a, new in p.music_sites:
            z[a - BANK:a - BANK + len(new)] = was[a - BANK:a - BANK + len(new)]
        if x != z:
            sp = regs[SPR]
            bad = [hex(a + BANK) for a in range(len(x)) if x[a] != z[a] and not sp - G.DEAD <= a + BANK < sp]
            if bad:
                self.fail('the game\'s memory', bad[:6])

    def look(self, mem, regs):
        """The players are about to be drawn, where the menu in play looks for G + H: with both down the second AY is silent, else as it was"""
        nb = self.nb
        down = not (nb.keys(G_KEY[0]) | nb.keys(H_KEY[0])) & G_KEY[1]
        was, log = {n: bytes(a) for n, a in nb.ay.items()}, len(nb.log)
        self.both(mem, regs, FIGURES)
        now = {n: bytes(a) for n, a in nb.ay.items()}
        if down and any(now[2][8:11]):
            self.fail('the menu comes and the second AY sounds', now[2][:11].hex())
        if now[1] != was[1] or now[3] != was[3] or any(q[0] != 2 for q in nb.log[log:]) or not down and now != was:
            self.fail('a look at the keys changes an AY')
        self.c['looks with G and H down' if down else 'looks at the keys'] += 1

    def call(self, mem, regs):
        """One call of the driver: the original's and the line's"""
        o, b, no, nb, p = self.o, self.b, self.no, self.nb, self.patch
        if self.due is None:
            self.due = Due(p.music, mem[ROWS - BANK:ROWS - BANK + 256])         # not-address: 16 rows of 16
        first = [len(no.log), len(nb.log)]
        self.both(mem, regs, BEHIND)
        self.c['calls'] += 1
        x = bytes(o.memory[BANK:])
        # the first AY: the original's writes, the tune's volumes 0
        effect = x[EFFECT - BANK]
        mine = lambda r: r in (8, 9) or r == 10 and not effect          # not-address: the tune's channels
        want = [(1, r, 0 if mine(r) else v) for _n, r, v in no.log[first[0]:]]
        got = [q for q in nb.log[first[1]:] if q[0] == 1]
        if want != got:
            self.fail('the first AY', [q for q in got if q not in want][:4], [q for q in want if q not in got][:4])
        self.c['calls with an effect'] += bool(effect)
        self.c['calls with the original\'s tune playing'] += bool(x[PLAYS - BANK])
        a = nb.ay[1]
        if a[8] or a[9] or a[10] and not effect and a[10] != no.ay[1][10]:
            self.fail('the game\'s own music is heard', a[:11].hex())
        # the second AY
        due, got = self.due.tick(), bytes(nb.ay[2][:11])
        if any(q[0] == 3 for q in nb.log[first[1]:]):
            self.fail('the third AY is written')
        if due is None or not any(due[8:11]):
            if any(got[8:11]):
                self.fail('the second AY sounds when it is to be silent', got.hex(), self.due.cur)
            self.c['calls with silence due'] += 1
        elif got != due:
            self.fail('the second AY is not the tune', self.due.cur, self.due.n - 1, got.hex(), due.hex())
        else:
            self.c['calls with the ST\'s tune'] += 1
            self.tunes[self.due.cur] += 1
            if any(a[8:11]):
                self.c['calls with an effect over the ST\'s tune'] += 1
        del no.log[:], nb.log[:]


def along(patch, run, keys=None):
    """run(on_pc(pc, simulator), frame()) plays the original. -> Checker"""
    k = Checker(patch, keys)
    todo, q = [], collections.Counter()

    def on(pc, sim):
        M, R = sim.memory, sim.registers
        page = M.o7ffd & 7
        if pc in NAMES and page != NAMES[pc]:
            return
        if pc == PLACE:
            tune = pm.place_tune(M[STAGE])
            q['place %2d: the original has tune %d, the ST\'s is %d' % (M[STAGE] // 3 + 1, R[0], tune)] += 1
            todo.append(('name', tune))
        elif pc in (MAP, BONUS, TITLE, OVER, HURRY):
            todo.append(('name', {MAP: pm.MAP, BONUS: pm.BONUS, TITLE: pm.TITLE, OVER: pm.OVER, HURRY: pm.HURRY}[pc]))
            if R[0] != todo[-1][1]:
                k.fail('the game names another tune', hex(pc), R[0])
        elif pc == BEGIN:
            todo.append(('begin', M[NUMBER] == 255))
        elif pc in (STOP, FADE):
            todo.append(('stop',) if pc == STOP else ('fade',))
        elif pc == CALLER:
            if page != DRIVER_PAGE or R[26]:            # not-address: SkoolKit's place of the interrupt flip-flop
                k.fail('the service is called another way', page, R[26])
            mem = G.flat64(M)[BANK:]
            if k.due is None:
                k.due = Due(patch.music, mem[ROWS - BANK:ROWS - BANK + 256])         # not-address
                tune = mem[PLAYS - BANK]
                if tune:                                # it begins within a tune: a call before it that asks for this one
                    was = bytearray(mem)
                    was[PLAYS - BANK - 1], was[PLAYS - BANK] = tune, 0
                    k.due.name(pm.place_tune(M[STAGE]) if tune < pm.HURRY else tune)
                    k.due.begin(False)
                    k.call(bytes(was), list(R))
                    q['begun within a tune'] += 1
                else:                                   # two players' silence: the stage's was named before
                    k.due.name(pm.place_tune(M[STAGE]))
            for w in todo:
                if w[0] == 'fade':
                    if k.due.cur is not None and not k.due.fade:
                        k.due.fade = STEP
                else:
                    getattr(k.due, w[0])(*w[1:])
                    q[w[0] + (', two players' if w == ('begin', True) else '')] += w[0] != 'name'
            del todo[:]
            k.call(mem, list(R))
        elif pc == LOOK:
            k.look(G.flat64(M)[BANK:], list(R))

    def frame():
        k.at += 1
    err = run(on, frame)
    if err:
        k.fail('the replay lost its place', err)
    k.said = q
    k.c['frames'] = k.at
    if not k.c['calls with the ST\'s tune']:
        k.fail('nothing was heard')
    return k


def verify(patch, rzx_path, stop=None):
    """Along a recording. .states: up to three moments of play, for the scenes"""
    at, states = [0], []

    def run(on, frame):
        def see(pc, sim):
            if pc == LOOK and at[0] > 700 * (len(states) + 1) and len(states) < 3:           # not-address: frames
                states.append(G.capture(sim))
            on(pc, sim)

        def fr(_s):
            at[0] += 1
            frame()
        return G.replay(rzx_path, WATCH, see, stop, fr)[1]
    k = along(patch, run)
    k.states = states
    return k


def apart(builds):
    """The line's bytes are the same beside every other line, and no other line changes one of them. builds: [(name, its banks {bank: bytes}, the same with the music)] -> problems"""
    out, first = [], None
    for name, x, y in builds:
        d = {(n, k): (q[k], v) for n in sorted(y) for q in [x.get(n, bytes(BANK))] for k, v in enumerate(y[n]) if q[k] != v}
        first = first or d
        if d != first:
            out.append('%s: %d bytes are not as beside the first' % (name, sum(1 for k in {*d, *first} if d.get(k) != first.get(k))))
    return out


IN_PART, HIT, ALONE = STAGE - 1, (S('local.players'), G.HIT), S('local.lives')            # the stage within its part of the tape
MAYA_IN, MAYA_ON, MAYA_LOST, MAYA_LATE, MAYA_OUT, MAYA_OVER = ('Maya: ' + n for n in ('the place is entered', 'its second stage', 'a life is lost', 'the last 50 seconds', 'the next place', 'GAME OVER'))
BEYOND, BEYOND_2 = 'hit as the last balls go: number 51', 'number 51, two players'
PAUSE, MENU = 'H: pause, and on again', 'G and H are down for a while'
SECONDS, LAST = S('local.clock') + 1, 0x53              # not-address: digits


def _over(stage, frames, plane):
    """A stage is over: bonus page or, behind the last of a place, the map (plane: where the aeroplane stands there); fire; the next stage"""
    pokes, keys, _n = G._sums(1, 3, 0, (STAGE, stage), (IN_PART, stage % 12), *zip((S('local.plane.x'), S('local.plane.y')), plane))      # not-address: stages of a part
    return pokes, keys, frames


OWN = {
    PAUSE: ([], {0: (0, ()), 40: (0, (H_KEY,)), 100: (0, ()), 200: (0, (H_KEY,)), 230: (0, ()), 290: (G.FIRE, ()), 300: (0, ())}, 400),
    MENU: ([], {0: (0, ()), 10: (0, (G_KEY,)), 14: (0, (G_KEY, H_KEY)), 60: (0, ()), 100: (0, (H_KEY,)), 110: (0, ())}, 200),
    'two players, 50 seconds left': ([(S('local.clock'), 0), (SECONDS, LAST), (STAGE, 18)], G.randomly(9, 500, True), 500),
    'two players, a life is lost, a stage begins': ([], {**G.randomly(5, 900, True), 60: (0, (), (S('local.players'), G.HIT), (S('local.lives'), 2), (S('local.lives') + 1, 2))}, 900),
    MAYA_IN: _over(41, 500, (33, 27)),                  # not-address: columns and lines, as a recording has them
    MAYA_ON: _over(42, 560, (1, 59)),                   # not-address
    MAYA_LOST: ([(STAGE, 43), (IN_PART, 7), HIT, (ALONE, 3)], {0: (0, ())}, 330),
    MAYA_LATE: ([(STAGE, 43), (IN_PART, 7), (S('local.clock'), 0), (SECONDS, 0x51)], {0: (0, ())}, 110),
    MAYA_OUT: _over(44, 500, (1, 59)),                  # not-address
    MAYA_OVER: ([(STAGE, 43), (IN_PART, 7), HIT, (ALONE, 0)], {0: (0, ())}, 900),
    BEYOND: ([(STAGE, 51), (IN_PART, 3), HIT, (ALONE, 3)], {0: (0, ())}, 330),              # not-address
    BEYOND_2: ([(STAGE, 51), (IN_PART, 3)], {**G.randomly(5, 600, True), 60: (0, (), HIT, (S('local.lives'), 2), (S('local.lives') + 1, 2))}, 600),  # not-address
}
# the tunes a scene must have, one after the other; the place in front of MAYA has 5, the one behind it 15
ORDER = {MAYA_IN: [5, pm.MAP, 6], MAYA_ON: [6, pm.BONUS, 6], MAYA_LOST: [6, 6], MAYA_LATE: [6, pm.HURRY], MAYA_OUT: [6, pm.MAP, 15], MAYA_OVER: [6, pm.OVER, pm.TITLE], BEYOND: [17, 17]}


def scenes():
    """{name: (pokes, keys, frames)}: the figures' scenes and the music's own"""
    return {**G.SCENES_PAINTED, **OWN}


def forced(patch, state, name):
    """A scene, the keys in both"""
    pokes, sched, n = scenes()[name]
    at = [0]

    def keys(port):
        v = 0xFF
        for p, bit in (G.KEYS.get(q, q) for q in _held(sched, at[0])[1]):
            if (~port & ~p) >> 8 & 255:                 # the half-row's line is low
                v &= ~bit
        return v

    def run(on, frame):
        def fr(_k):
            at[0] += 1
            frame()
        G.play(state, pokes, sched, n, on, None, fr, WATCH)
    k = along(patch, run, keys)
    if name == MENU and not k.c['looks with G and H down']:
        k.fail('the keys were not seen')
    if name in ORDER and (k.due is None or k.due.order != ORDER[name]):
        k.fail('the tunes come in another order', k.due and k.due.order, ORDER[name])
    if name == MAYA_OVER and not 0 < k.tunes[pm.OVER] <= len(patch.music.parts[pm.OVER][0][0]):
        k.fail('GAME OVER\'s jingle is not heard once')
    return k


def _held(sched, n):
    """The keys at frame n"""
    at = [f for f in sched if f <= n]
    return sched[max(at)] if at else (0, ())


def tunes(patch, state, only=None):
    """Each tune by itself through the line's code, the driver answered with a RET"""
    k = Checker(patch)
    p, nb, y = patch, k.nb, patch.music_syms
    banks, _o7, regs = state
    mem = bytearray(banks[5] + banks[2] + banks[DRIVER_PAGE])
    mem[DRIVER - BANK], mem[STOP_FLAG - BANK] = 0xC9, 0
    regs = list(regs)
    regs[24], regs[26] = CALLER, 0                      # not-address: SkoolKit's places
    for a, new in p.music_sites:
        mem[a - BANK:a - BANK + len(new)] = new
    for tune in only or sorted(pm.TUNES):
        places = [pm.place_tune(3 * i) for i in range(len(pm.PLACES))]
        stage = tune in places and tune != pm.HURRY
        mem[STAGE - BANK] = 3 * places.index(tune) if stage else 0
        ps, on = p.music.parts[tune]
        n = sum(len(q) for q in ps) + (150 if on == pm.ONCE else min(len(ps[on]), 300))      # not-address: frames
        for i in range(n):
            mem[PLAYS - BANK - 1], mem[PLAYS - BANK], mem[PLAYS - BANK + 3] = 0 if i else 1 if stage else tune, 0, 0
            k.go(k.b, mem, regs)
            want, got = p.music.frame(tune, i), bytes(nb.ay[2][:11])
            if got != want if want else any(got[8:11]):
                k.fail('tune %d: a frame is not the tune\'s' % tune, i, got.hex(), (want or b'').hex())
                break
            k.c['frames of the tunes'] += 1
        if nb.map != HOME or y['YP_TUNES'] == 0:
            k.fail('a page is not given back')
    del nb.log[:]
    return k


def negatives(patch):
    """[(name, broken patch, the scenes that must show it)]: 'tunes' is tunes()"""
    y, start = patch.music_syms, patch.music_syms['PG_MUS'] // 2
    head = lambda q: q.music_banks[start]

    def code(label, old, new, nth=0):
        """old -> new in the player's page, the nth behind the label"""
        q = copy.copy(patch)
        b, at = head(patch), y[label] - 1
        for _ in range(nth + 1):
            at = b.index(old, at + 1)
        q.music_banks = {**patch.music_banks, start: b[:at] + new + b[at + len(old):]}
        return q

    def rom(old, new):
        q, b, at = copy.copy(patch), patch.page, y['MU_ROM'] - 0x2000               # not-address: the ROM's upper half
        at = b.index(old, at)
        q.page = b[:at] + new + b[at + len(old):]
        return q
    def place(k, tune):
        q, at = copy.copy(patch), y['mu_place'] + k
        q.music_banks = {**patch.music_banks, start: head(patch)[:at] + bytes([tune]) + head(patch)[at + 1:]}
        return q
    loud, still, data = copy.copy(patch), 'one player, random keys', copy.copy(patch)
    loud.music_sites = patch.music_sites[:1]
    b = bytearray(patch.music_banks[start + 1])
    b[1000] ^= 1                                        # not-address: any byte of a tune
    data.music_banks = {**patch.music_banks, start + 1: bytes(b)}
    two, w = 'two players, a life is lost, a stage begins', lambda n: y[n].to_bytes(2, 'little')
    return [('the game\'s own music is not silenced', loud, still),
            ('the driver is left out: no effects', rom(b'\xCD' + DRIVER.to_bytes(2, 'little'), bytes(3)), still),
            ('R is not as it was', rom(b'\xED\x4F', b'\x00\x00'), still),
            ('the game\'s page is not given back', rom(b'\xED\x91\x50\xFF', b'\x00' * 4), still),
            ('the first four tunes for every place', code('mu_run', b'\xFE\x05\x30', b'\xFE\x01\x30'), 'lost life'),
            ('the next place\'s tune', code('mu_stage', b'\xD6\x03', b'\xD6\x02'), 'lost life'),
            ('MAYA has the table\'s own tune, the jingle', place(pm.MAYA, pm.PLACES[pm.MAYA]), MAYA_LOST),
            ('MAYA has the next place\'s tune', place(pm.MAYA, pm.PLACES[pm.MAYA + 1]), MAYA_IN),
            ('the place behind MAYA has MAYA\'s tune', place(pm.MAYA + 1, 6), MAYA_OUT),
            ('GAME OVER has MAYA\'s tune', code('mu_run', b'\x32' + w('mu_cur'), b'\x3E\x06\x00'), MAYA_OVER),
            ('a stage behind the last has a tune from behind the table', code('mu_stage', b'\xFE\x33', b'\xFE\xFF'), BEYOND),
            ('no fade', code('mu_run', b'\x35\x20', b'\x34\x20'), G.SUM_1),
            ('a tune does not end with its page', code('mu_run', b'\xCD' + w('yp_stop'), bytes(3)), 'lost life'),
            ('two players: silence, as in the original', code('mu_run', b'\x3A' + STOP_FLAG.to_bytes(2, 'little'), b'\x3E\x01\x00'), two),
            ('two players: no other tune for the last 50 seconds', code('mu_run', b'\xFE\x51', b'\xFE\x00'), 'two players, 50 seconds left'),
            ('G and H are not looked at', rom(b'\xE6\x10\xCC', b'\xE6\x10\xC4'), MENU),
            ('any key of the two silences it', rom(b'\xB4\xE6\x10', b'\xA4\xE6\x10'), PAUSE),
            ('the second AY stays chosen', code('yp_write', b'\x3E\xFF\xED\x79', b'\x3E\xFE\xED\x79'), still),
            ('the speed is not given back', code('mu_run', b'\x3A' + w('mu_spd') + b'\xED\x92\x07', b'\x3A' + w('mu_spd') + bytes(3)), still),
            ('the chosen NextReg is lost', code('mu_run', b'\x3A' + w('mu_sel'), b'\x3E\x07\x00'), still),
            ('a page of the game\'s memory is lost', code('mu_run', b'\xED\x91\x52\x0A', bytes(4)), still),
            ('a byte of a tune', data, 'tunes')]


def report(patch, rzx_path, say, stop=None, whole=True):
    """What auto prints: a recording, and with `whole` every tune, the scenes, the planted faults. -> all well"""
    def bad(k):
        return {q: v for q, v in k.c.items() if q.endswith('!')}
    k = verify(patch, rzx_path, stop)
    good = not bad(k)
    say('Music     : %d frames, %d calls of the driver, %d with an effect; the ST\'s tune in %d, silence as due in %d; the game\'s own tune never heard; memory, registers and effects as '
        'without the line; %d T more a call, %d at most -> %s' % (k.c['frames'], k.c['calls'], k.c['calls with an effect'], k.c['calls with the ST\'s tune'], k.c['calls with silence due'],
                                                                 k.took / max(1, k.c['calls']), k.most, 'IDENTICAL' if good else 'FAILED %s' % str(k.ex)[:600]))
    for q in sorted(k.said):
        if q.startswith('place'):
            say('            %s' % q)
    if not whole or not k.states:
        return good and bool(k.states or not whole)
    t = tunes(patch, k.states[0])
    fails = {n: bad(r) for n, r in ((n, forced(patch, k.states[0], n)) for n in scenes()) if bad(r)}
    missed = [n for n, q, where in negatives(patch) if not _caught(q, k.states[0], where)]
    say('Music     : %d tunes, %d frames of them -> %s; %d forced scenes -> %s; planted faults: %d of %d caught%s' % (
        len(pm.TUNES), t.c['frames of the tunes'], bad(t) or 'as converted', len(scenes()), fails or 'IDENTICAL', len(negatives(patch)) - len(missed), len(negatives(patch)),
        ': not %s' % missed if missed else ''))
    return good and not bad(t) and not fails and not missed


def _caught(patch, state, where):
    try:
        k = tunes(patch, state) if where == 'tunes' else forced(patch, state, where)
    except (ValueError, IndexError, KeyError, z80n.Z80NError):          # its code runs wild
        return True
    return any(q.endswith('!') for q in k.c)
