"""Enduro Racer, "Atari ST music": the check. The original and the patched game run side by side with an interrupt a frame, through every page, a race's
end, the pause and the keys of the menu in play. Behind each interrupt the second AY has to have the registers of the right tune's right frame, worked
out here from the trace; the third the engine's note as the original's own routine makes it on a 128K; the first AY what the original sends, its two tunes'
channels silent and the engine quieter; the beeper what the original sends, without the engine; the game's memory is the original's; the time is measured."""
from collections import Counter

from . import enduro_racer as er, enduro_racer_music as em, enduro_racer_painted as pp, enduro_racer_painted_check as ck, enduro_racer_pages_check as pc, hwaddr

S = er.S
FIRST, SECOND, THIRD = 0xFF, 0xFE, 0xFD # port FFFD: which AY; the player's choices
ENGINE = 12                             # its volume with the tunes on
PAUSE = 'H'


class Note(object):
    """The original's interrupt routine from where it looks at the speed on, as on a 128K: what it sends for the engine's note"""

    def __init__(self, memory):
        self.memory, self.known = list(memory), {}

    def __call__(self, way, speed, low):
        k = bool(way), speed, low
        if k not in self.known:
            m, r = self.memory[:], [0] * 32
            m[S('local.var.ay')], m[S('local.var.noise')], m[S('local.var.skid')] = 0, 0, 0
            m[S('local.var.way.on')], m[S('local.var.speed')], m[S('local.var.speed.low')] = int(k[0]), speed, low
            r[12], r[24] = 0xFF00, S('local.irq.way')                           # not-address: any stack
            m[0xFF00:0xFF02] = 0x00, 0xFE  # not-address: an interrupt table for the test
            o, log = er.machine(m, r), Log()
            o.set_tracer(log)
            er.go(o, (0xFE00,))  # not-address: the test's own interrupt routine
            got = dict(zip([v for p, v in log.out if p == hwaddr.PORT_AY_REG], [v for p, v in log.out if p == hwaddr.PORT_AY_DATA]))
            self.known[k] = got[4] | got[5] << 8
        return self.known[k]


class Ears(object):
    """What the player does in an interrupt and what the two AYs get. A mixin for a machine of either build"""

    def listen(self, music):
        self.music, self.faults, self.first, self.chip, self.reg, self.second = music, Counter(), [], FIRST, None, [None] * 11
        self.third, self.note, self.turn, self.beeper = [None] * 11, Note(self.sim.memory), 0, []
        self.at, self.tune, self.count_, self.heard, self.took, self.held = None, None, 0, Counter(), Counter(), False
        self.pages.update({2 * b + i: list(d[8192 * i:8192 * i + 8192]) for b, d in music.banks.items() for i in (0, 1)})      # the player as it is loaded
        er.low_z80n().install(self.sim, self.nextreg)
        self.sim.set_tracer(self)

    def nextreg(self, reg, v):
        if reg == 0x50 and v == self.music.y['PG_MUS']:
            self.at = self.now(), self.sel, self.nr[7] & 3, dict(getattr(self, 'low', {}))
        super().nextreg(reg, v)
        if reg == 0x50 and v == 0xFF and self.at:
            self.played()

    def write_port(self, regs, port, value, *x):
        if port == hwaddr.PORT_AY_REG:
            if value >= 0xFC:
                self.chip = value
                return
            if self.chip == FIRST:
                self.first.append((port, value))
            self.reg = value
        elif port == hwaddr.PORT_AY_DATA:
            if self.chip == FIRST:
                self.first.append((port, value))
            elif self.chip == SECOND:
                self.second[self.reg] = value
            elif self.chip == THIRD:
                self.third[self.reg] = value
        else:
            if port & 255 == 0xFE:
                self.beeper.append(value & 0x10)
            super().write_port(regs, port, value, *x)

    def played(self):
        """An interrupt's work is done"""
        y, page = self.music.y, self.pages[self.music.y['PG_MUS']]
        t, sel, speed, low = self.at
        self.at = None
        cur, self.held = page[y['mu_cur']], bool(page[y['mu_hold']])
        ok = lambda good, what: self.faults.update({} if good else {'music: %s!' % what: 1})
        ok(self.chip == FIRST, 'the second AY stays chosen')
        ok((self.sel, self.nr[7] & 3) == (sel, speed), "the hook's choice of a register, or the speed, is lost")
        ok(all(self.low[s] == p for s, p in (low or {0: 0xFF}).items()), 'pages left')
        ok(self.nr.get(8, 0) & 2, 'the second AY is not on')
        ok(self.nr.get(9, 0) & 0x40, 'the second AY is not mono')
        m = self.sim.memory
        runs = m[S('local.sound.turn')] != self.turn
        self.turn = self.turn if self.held else m[S('local.sound.turn')]
        word = lambda name: m[S(name) + 1] | m[S(name) + 2] << 8                # where the routine looks for them
        if not m[S('local.var.ay')]:
            ok(not self.third[9], 'the third AY sounds with "AY sound"')
        elif self.held or not runs:
            ok(not self.third[9], 'the engine is heard where there is none')
        else:
            want = self.note(m[word('local.irq.way')], m[word('local.irq.speed.a')], m[S('local.var.speed.low')])
            ok(self.third[2] | self.third[3] << 8 == want and self.third[7] == 0x3D and self.third[9] == ENGINE, "the engine's note")
            self.heard['engine'] += 1
        if self.held:
            ok(not any(self.second[8:11]), 'not silent')
            self.heard['held'] += 1
        else:
            if cur != self.tune:
                self.tune, self.count_ = cur, 0
            want = self.music.frame(cur, self.count_)
            ok(bytes(self.second) == want, 'tune %d, frame %d' % (cur, self.count_ // 1000 * 1000))
            self.count_ += 1
            self.heard[cur] += 1
        self.took['held' if self.held else cur] += self.now() - t
        self.took['most'] = max(self.took['most'], self.now() - t)


class Painted(Ears, pc.Machine):
    pass


class Plain(Ears, er.Next, pc.Keys):
    def read_port(self, regs, port, *_):
        return self.keys(port) if port & 255 == 0xFE else er.Next.read_port(self, regs, port)


def ears(n, music, kind=Painted):
    n.__class__ = kind
    n.listen(music)
    return n


EXPECTED = {'title': 1, 'credits': 1, 'menu': 1, 'keys': 1, 'control mode': 1, 'names': 1, 'credits again': 1, 'names, ': 3, 'lap table': 3, 'the last update': 2,
            'the second picture': 2}


def expected(tag):
    """The tune at a place of the walks (enduro_racer_pages_check), None: it says nothing"""
    k = [q for q in EXPECTED if tag.startswith(q)]
    return EXPECTED[max(k, key=len)] if k else None


# ---- the first AY and the beeper: the original's sound
def silent_tunes(out, on):
    """What the original's interrupt routine sends, the two channels of its tunes at volume 0, the engine and the wheels off the road quieter; on:
    "AY sound" (without it every volume is 0)"""
    reg, res = None, []
    for port, v in out:
        if port == hwaddr.PORT_AY_REG:
            reg = v
        elif port == hwaddr.PORT_AY_DATA and reg in ((8, 9) if on else (8, 9, 10)):
            v = 0
        elif port == hwaddr.PORT_AY_DATA and reg == 10 and v:
            v = ENGINE if v == 15 else v - 2
        res.append((port, v))
    return res


class Log(pc.Quiet):
    def __init__(self):
        self.out, self.beeper = [], []

    def write_port(self, regs, port, value, *_):
        if port in (hwaddr.PORT_AY_REG, hwaddr.PORT_AY_DATA):
            self.out.append((port, value))
        elif port & 255 == 0xFE:
            self.beeper.append(value & 0x10)


def sound_test(make, memory, registers, interrupts=24):
    """The interrupt routine while the game runs and while a hook does, the game's two tunes from their start, a crash to its end. make(ay): a template"""
    c = Counter()
    for on in (False, True):
        tpl = make(on)
        kind = Painted if isinstance(tpl, ck.Template) else Plain
        for tune in (None, 1, 2):
            m, r = list(memory), list(registers)
            if tune:
                m[S('local.var.tune.on')], m[S('local.var.tune.go')], m[S('local.var.over')] = 0, 1, tune
            o, (p, n) = er.machine(m, r), tpl.next(m, r)
            o.memory[S('local.var.ay')] = 0 if on else 0xFF
            ears(n, tpl.patch.music, kind)
            log = Log()
            o.set_tracer(log)
            for k in range(interrupts + 24):
                log.out, n.first, log.beeper, n.beeper = [], [], [], []
                for s in (o, p):
                    if s is p:
                        s.memory[tpl.patch.syms['v_busy']] = k & 1
                    regs = list(s.registers)
                    if k >= interrupts:                 # a crash, and what the game does once an update until it is over
                        s.registers[24] = S('local.sound.hit')
                        if k > interrupts:
                            sp = s.registers[12] = regs[12] - 2
                            s.memory[sp], s.memory[sp + 1] = 0x86, 0xA1             # not-address: its RET
                            s.registers[24] = S('local.sound.fade')
                        er.go(s, (er.S('local.sound.fade.back'),))
                        s.registers[24], s.registers[12] = regs[24], regs[12]
                sent = [log.out if on else er.quiet(log.out), n.first]
                c['sound: not the same in a crash!'] += sent[0] != sent[1] or log.beeper != n.beeper
                log.out, n.first, log.beeper, n.beeper = [], [], [], []
                for s in (o, p):
                    s.registers[26] = 1
                    if not s.accept_interrupt(s.registers, s.memory, s.registers[24]):
                        raise ValueError('no interrupt')
                    er.go(s, (regs[24],))
                c['interrupts of the sound'] += 1
                c['rounds of the engine\'s loop without a sound'] += len(n.beeper)
                c['sound: the engine on the beeper, or its loop is not run!'] += any(n.beeper) or len(n.beeper) != len(log.beeper)
                c['volumes of the game\'s tunes made 0'] += log.out != silent_tunes(log.out, on)
                c['sound, %s: not the same!' % ('AY' if on else 'beeper')] += silent_tunes(log.out, on) != n.first
            c.update(n.faults)
    return +c


def gears_test(tpl, memory, registers):
    """The engine's note at every speed, on the road and off it, against what the original's own routine makes of the same (Note)"""
    c, low = Counter(), 0
    for way in (0, 1):
        for speed in range(FASTEST + 1):
            m, low = list(memory), low + 37 & 0xFF
            m[S('local.var.way.on')], m[S('local.var.speed')], m[S('local.var.speed.low')] = way, speed, low
            p, n = tpl.next(m, list(registers))
            ears(n, tpl.patch.music, Painted if isinstance(tpl, ck.Template) else Plain)
            for _ in range(2):                          # every second interrupt makes the note
                p.registers[26] = 1
                if not p.accept_interrupt(p.registers, p.memory, p.registers[24]):
                    raise ValueError('no interrupt')
                er.go(p, (registers[24],))
            c['notes of the engine'] += n.heard['engine']
            c.update(n.faults)
    return c


# ---- pause, the menu's keys
def hush_test(tpl, memory, registers):
    """A race: H, then another key, then G and H, G alone, G as a control of the player's"""
    c = Counter()
    q = pc.Pair.race(tpl, memory, registers) if isinstance(tpl, ck.Template) else plain_race(tpl, memory, registers)
    p, n = q.p, q.n
    ok = lambda good, what: c.update({} if good else {'music: %s!' % what: 1})

    def goes(frames, down, sounds, what):
        n.down = down
        p.frames(2)
        was, held = n.heard[2], n.heard['held']
        p.frames(frames)
        ok(n.heard[2] - was >= frames - 1 and n.heard['held'] == held if sounds else n.heard[2] == was and n.heard['held'] - held >= frames - 1, what)
        c['places of the pause and the keys'] += 1
    p.frames(40)                            # the player looks at the game in the interrupts that are not in a hook
    goes(20, (), True, 'no tune in the race')
    n.down = (PAUSE,)
    ok(p.run({S('local.pause.call')}, 5) is not None, 'no pause')
    goes(30, (PAUSE,), False, 'the pause is not silent')
    goes(30, (), False, 'the pause is not silent with the key up')
    n.down = ('SPACE',)
    ok(p.run({S('local.pause.call') + 3}, 5) is not None, 'the pause does not end')
    goes(30, (), True, 'no tune behind the pause')
    goes(10, ('G',), False, 'G alone')
    goes(10, ('G', 'H'), False, 'G and H')
    goes(10, (), True, 'no tune behind G and H')
    p.m[S('local.keys.rows') + 1], p.m[S('local.keys.rows') + 5] = 0xFD, 0x10
    p.frames(40)
    goes(10, ('G',), True, 'G is a control, and silences')
    goes(10, ('G', 'H'), False, 'G and H, one a control')
    c.update(n.faults)
    return c, {k: (v, 0) for k, v in n.heard.items()}


def plain_race(tpl, memory, registers):
    """The plain build in a recorded race beside the original, with an interrupt a frame"""
    r = list(registers)
    r[26] = 1
    sim, n = tpl.next(memory, r)
    sim.memory[:0x2000] = pc.rom()[:0x2000]
    o = pc.original(memory)
    o.r[:] = r[:len(o.r)]
    q = Beside(tpl.patch, o, pc.Run(sim, n, n.now), ears(n, tpl.patch.music, Plain))
    o.due, q.p.due = o.next(), q.p.next()
    return q


class Beside(pc.Pair):
    """The original and the plain build: no pictures here, the memory and the tunes"""

    def __init__(self, patch, o, p, n):
        self.patch, self.o, self.p, self.n, self.c, self.numbers = patch, o, p, n, Counter(), {}
        self.skip = set(er.SCRATCH) | set(er.IRQ_VARS) | set(range(*er.PLOTTER)) | {a + i for a, _, new in patch.sites for i in range(len(new))}

    def same(self, tag):
        a, b, sp = self.o.m, self.p.m, self.o.r[12] or pc.TOP
        self.c['places with the memory compared'] += 1
        bad = [i for i in range(hwaddr.ATTR, 0x10000) if a[i] != b[i] and i not in self.skip and not sp - 120 <= i < sp]
        self.count(not bad, '%s, memory %04X' % (tag, bad[0] if bad else 0))
        self.count(self.o.r[12] == self.p.r[12] and self.o.r[26] == self.p.r[26], '%s, the stack or the interrupts' % tag)

    def done(self):
        self.c.update(self.n.faults)
        self.numbers['music'] = {k: (v, round(self.n.took[k] / v)) for k, v in self.n.heard.items()}
        return self.c


def plays(q, tag, frames=3):
    """Here, and a moment on"""
    q.same(tag)
    for x in (q.o, q.p):
        x.frames(frames)
    q.hear(tag)


def plain_walk(q):
    """The plain build: the end of a race, the lap table, the names, the credits, the menu, a race again"""
    chance, draw = [], iter(())

    def both(stop):
        """The original first; its random numbers for the patched game"""
        chance.clear()
        o.run(stop, 20, {S('local.chance'): lambda: chance.append(o.r[15])})
        nonlocal draw
        draw = iter(list(chance))
        p.run(stop, 20, {S('local.chance'): lambda: p.r.__setitem__(15, next(draw, 0))})
        q.count(o.r[24] == p.r[24], 'the end of the race: at %04X and %04X' % (o.r[24], p.r[24]))
    o, p, out = q.o, q.p, S('local.over.entry')
    for _ in range(200):
        both({er.SHOWN})
        both({ck.START, out})
        if o.r[24] == out:
            break
    q.same('the last update')
    q.hear('the last update')
    q.run('local.table.wait')
    plays(q, 'lap table')
    q.key('1', ('local.name.first',), seconds=20)
    plays(q, 'names, a new one')
    for x in (o, p):
        x.r[24], x.r[12] = S('local.attract.names'), pc.TOP & 0xFFFF
    q.run('local.attract.wait')
    plays(q, 'names')
    q.run('local.rise.call', seconds=30)
    plays(q, 'credits again')
    menu_and_race(q)


def menu_and_race(q):
    q.run('local.page.wait', seconds=30)
    q.key('1', ('local.page.menu',))
    q.run('local.menu.wait')
    plays(q, 'menu')
    q.run('local.page.wait')
    q.key('SPACE', ('local.race.begin',))
    q.run(er.SHOWN)
    q.run(er.SHOWN)
    q.p.frames(12)
    q.hear('the second picture')


def demonstration(q):
    """Nobody presses a key: the credits, the game that plays itself. The tune of the title goes on, and G and H stop it there, too"""
    n, p = q.n, q.p
    q.run('local.credits.wait', seconds=30)
    q.run(er.SHOWN, seconds=60)
    p.frames(12)
    q.count(p.m[S('local.var.demo')] and n.tune == 1 and not n.held, 'the demonstration, the tune is %s' % n.tune)
    n.down = ('G', 'H')
    p.frames(3)
    q.count(n.held, 'the demonstration, not silent with G and H')
    n.down = ()
    p.frames(3)
    q.count(n.tune == 1 and not n.held, 'the demonstration, no tune behind G and H')


# ---- the pace
def pace_test(tpl, states, updates=12):
    """-> T of the original, T of the build, over a few updates in a row from each state"""
    a = b = 0
    for m, r in states:
        _, x, y = (ck if isinstance(tpl, ck.Template) else er).in_a_row(tpl, m, r, updates, True)
        a, b = a + x, b + y
    return a, b


# ---- all of it -----------------------------------------------------------------------------------------------------------------------
BLACK, AY = 'Original colours', 'AY sound'
FASTEST = 199                           # the speed's most in the recording
WHOLE = 12                              # updates in a row, from each such state of the recording on


def _part(work):
    """One of the parts -> name, Counter, numbers"""
    what, painted, music, first, states = work
    c, numbers = Counter(), {}
    pack = pp.reader_bank(er.load_profile()['painted_hooks'], ck.NXB) if painted else None

    def template(ay=False, m=music):
        lines = (BLACK,) + ((AY,) if ay else ())
        return ck.Template(ck.Painted(lines, pack=pack, music=m), first) if painted else er.Template(er.Patch(lines, music=m), first)
    try:
        if what == 'sound':
            tpls = {k: template(k) for k in (False, True)}
            for m, r in states[1:4]:
                c.update(sound_test(tpls.get, m, r))
        elif what == 'gears':
            c = gears_test(template(), *states[1])
        elif what == 'keys':
            for k, (m, r) in enumerate(states[1:3]):
                x, numbers['music'] = hush_test(template(), m, r)
                c.update(x)
        elif what.startswith('pace'):
            on, off, k = template(), template(m=False), int(what[5:])
            for name, tpl in (('on', on), ('off', off)):
                c['T original, %s' % name], c['T patched, %s' % name] = pace_test(tpl, states[1 + k::3])
            c['places of the pace'] = len(states[1 + k::3])
        elif what == 'whole':
            c['T original, whole'], c['T patched, whole'] = pace_test(template(), states, WHOLE)
            c['updates in a row'] = WHOLE * len(states)
        elif painted and what != 'demonstration':
            _, c, _, numbers = pc._part((what, ck.Painted((BLACK,), pack=pack, music=music), first, states[:2]))
        else:
            q = pc.Pair.begin(ck.Painted((BLACK,), pack=pack, music=music), first, ck.paintings()[2].outside) if painted else plain_race(template(), *states[0])
            {'walk': plain_walk, 'demonstration': demonstration}[what](q)
            c, numbers = q.done(), q.numbers
    except Exception as e:
        c['music, %s: %s!' % (what, er.machine_error(e))] += 1
    return ('painted, ' if painted else 'plain, ') + what, c, numbers


PLAIN = ('walk', 'sound', 'gears', 'keys', 'pace 0', 'pace 1', 'pace 2')
PAINTED = ('credits', 'menu', 'modes', 'names', 'time out', 'attract', 'race', 'demonstration', 'sound', 'keys', 'pace 0', 'pace 1', 'pace 2')


# ---- planted faults
FAULTS = (('the wrong tune in a race', 0, 'keys', 'look', b'\x3E\x02\x32', b'\x3E\x01\x32'),
          ('the race\'s tune goes on at the lap table', 0, 'walk', 'look', b'\x3E\x03\x32', b'\x3E\x02\x32'),
          ('the title\'s tune not in the menu', 0, 'walk', 'look', b'\x3E\x01\x20', b'\x3E\x03\x20'),
          ('the second AY stays chosen', 0, 'keys', 'write', b'\x3E\xFF\xED\x79', b'\x3E\xFE\xED\x79'),
          ('a channel sounds in the pause', 0, 'keys', 'silent', b'\xFE\x0B', b'\xFE\x0A'),
          ('the pause not seen', 0, 'keys', 'look', b'\x2A\xFA\xFF', b'\x2A\xF8\xFF'),
          ('G stops the tune though it is a control', 0, 'keys', 'look', b'\xFE\xFD', b'\xFE\xFC'),
          ('the choice of a register lost', 1, 'credits', 'mu_run', b'\x01\x3B\x24\x3A', b'\x01\x3B\x25\x3A'),
          ('a page not put back', 0, 'keys', 'tick', b'\xED\x91\x52\x0A', b'\xED\x91\x52\x1E'),
          ('long repeats a byte short', 0, 'keys', 'frame', b'\xC6\x11', b'\xC6\x10'),
          ('the noise in the wrong place', 0, 'walk', 'frame', b'\x07\x07\x07\xB1', b'\x07\x07\x00\xB1'),
          ('the game\'s own tune heard', 0, 'sound', 'mu_vols', b'\x07\x38\x08\x00', b'\x07\x38\x08\x0D'),
          ('the engine\'s volume left out', 0, 'sound', 'tick', b'\x3E\x0C', b'\x3E\x00'),
          ('the engine half a note off', 0, 'keys', 'engine', b'\xC6\x80', b'\xC6\x81'),
          ('the third gear at the wrong speed', 0, 'gears', 'engine', b'\xFE\x46', b'\xFE\x36'),
          ('the engine at the volume of the crash', 0, 'keys', 'engine', b'\x11\x0C\x09', b'\x11\x0F\x09'),
          ('the engine goes on when the race is over', 0, 'walk', 'engine', b'\x11\x00\x09\x28', b'\x11\x00\x09\x38'),
          ('the engine goes on in the pause', 0, 'keys', 'silent', b'\x79\xED\x79', b'\x78\xED\x79'),
          ('the second AY not mono', 0, 'keys', 'boot', b'\xF6\x40', b'\xF6\x00'))


def planted(profile):
    from . import enduro_racer_music as em
    return {name: (part, painted, em.Music(profile, poke=[(at, was, now)])) for name, painted, part, at, was, now in FAULTS}


def prove(rzx_path, say):
    """"Atari ST music": the walks, the sound, the keys, the pace, the planted faults, in the plain build and the painted one. -> True: all as they have to be"""
    from . import enduro_racer_music as em, runchecks
    profile = er.load_profile()
    music, first = em.Music(profile), er.recorded(rzx_path, 700)[0]
    found = er.recorded(rzx_path, None, 1, (0, 1), where=ck.START)[1]
    states = [found[i][1:] for i in (-1, len(found) // 3)] + [found[i][1:] for i in range(20, len(found) - 30, len(found) // 45)]
    works = [(k, 0, music, first, states) for k in PLAIN] + ([(k, 1, music, first, states) for k in PAINTED] if pp.folder() else [])
    if pp.folder():                         # each update of the recording once, with the interrupts where they fall: for the clock's rule (er.Looks)
        every = [x[1:] for x in found[::WHOLE]]
        works += [('whole', 1, music, first, every[i:i + 8]) for i in range(0, len(every), 8)]
    ok = True
    for painted in (0, 1):
        total, heard = Counter(), Counter()
        for name, c, numbers in er.each_of(_part, [w for w in works if w[1] == painted]):
            total.update(c)
            heard.update({k: v[0] for k, v in numbers.get('music', {}).items()})
        if not total:
            continue
        bad = [k for k in total if k.endswith('!')]
        pace = [100 * (total['T patched, %s' % k] / max(1, total['T original, %s' % k]) - 1) for k in ('on', 'off')]
        if not -1 < pace[0] < 4:
            bad.append('the pace with the music is %+.2f %%!' % pace[0])
        say('Music     : %s, %s: every interrupt the frame of the trace (tune 1 %d, tune 2 %d, tune 3 %d, silent %d), %d places with the right tune, %d interrupts of the '
            'game\'s own sound, %d places of the pause and of G and H; pace %+.2f %% (without the music %+.2f %%)' % ((
                'the painted build' if painted else 'the plain build', 'FAILED' if bad else 'OK') + tuple(heard[k] for k in (1, 2, 3, 'held')) + (
                total['music: places with their tune'], total['interrupts of the sound'], total['places of the pause and the keys']) + tuple(pace)))
        for k in bad[:12]:
            say('  %s %d' % (k, total[k]))
        if total['updates in a row']:
            say('  the whole recording, %d updates, %d in a row each: pace %+.2f %%' % (total['updates in a row'], WHOLE, 100 * (total['T patched, whole'] / total['T original, whole'] - 1)))
        ok &= not bad
    faults = planted(profile)
    caught = {}
    for name, (_, c, _) in zip(faults, er.each_of(_part, [(part, painted, m, first, states[:4]) for part, painted, m in faults.values()], planted=True)):
        caught[name] = next((k for k in c if k.endswith('!')), None)
    missed = [k for k, v in caught.items() if not v]
    runchecks.negatives(runchecks.RUN, {'music: ' + k: 'caught' if v else 'missed' for k, v in caught.items()})
    say('Negatives : %s (%d of %d planted faults caught%s)' % ('OK' if not missed else 'FAILED', len(caught) - len(missed), len(caught), '; not: ' + ', '.join(missed) if missed else ''))
    return ok and not missed
