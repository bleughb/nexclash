"""The proof of "Atari ST music" (shadow_warriors_music.py, asm/shadow_warriors_music.asm) on a model of the Next with its second AY and its CTC channels.

tunes()     every tune through the player from its first frame to well behind its way round: each frame of registers is the converted one
verify()    along a recording of the original: each place the line changes is run at the moment the recording comes there, by the recording's clock. The tune is the one the
            scene asks for (the scenes are told here from the game's texts and flags, not from the hooks), its frames follow the frames of the picture, and
            nothing of the game's is changed: memory, registers, slots, speed, the first AY
cases()     what a recording does not show: the first load and what it copies, a load and the reader's job, which take the rings, H held, the pages' lag, the game's effects
negatives() planted faults, each of which one of these must find"""
import collections

from . import hwaddr, rzx, shadow_warriors as G, shadow_warriors_check as ck, shadow_warriors_music as sm
from .sk import rw_simulator

S, PAGE = G.S, G.PAGE
PC, SP, TT, FRAME, STOP = ck.PC, ck.SP, ck.TT, ck.FRAME, ck.STOP
HOME = {0: 0xFF, 1: 0xFF, 2: 10, 3: 11, 5: 5, 7: 1}     # not-address: what the game has in the slots the player uses
MUS, RINGS, DATA, SOUND = 23, (21, 29), (24, 25), 15    # not-address: Next pages (the asm's)
IRQ, BEGIN, FIGURE, TEXT, OVER, READY, LOOK, BEHIND = (S('local.' + n) for n in (
    'sound.irq', 'sound.begin', 'figure.call', 'page.fade', 'over.flag', 'ready.leave', 'pause.look', 'round.behind'))
SERVICE, START, DRAW, DARK, KEY, FLAG, DIGIT = (S('local.' + n) for n in ('sound.service', 'sound.start', 'figure.draw', 'view.dark', 'pause.key', 'last.flag', 'round.digit'))
IS_128, WAITS, NUMBER = 0x5B8D, 0x5B8F, 0x5B8E          # not-address: the sound service's flags: a 128K, no new tune is to start, the sound's number
TITLE, PRINT = 0xFDE7, TEXT - 1                         # not-address: behind the first load; a page of texts, HL = the texts
PAGES = {0x5C9D: 2, 0xCB77: 5, 0xCA93: 12, 0xCAB1: 15}  # not-address: GET READY, round clear, continue, the end -> the tune
STREET, ENEMY = {1: 3, 2: 6, 3: 8, 4: 11, 5: 10, 6: 9}, {1: 4, 2: 7, 3: 9, 4: 4, 5: 7, 6: 4}            # by round
LATE = 30                                               # frames after which a new scene has its tune
T7K = 500                                               # T of 3.5 MHz a tick of CTC channel 0: 28 MHz / 16 / 250


class Ctc:
    """Channel 0 a timer, 1 counts its ends, 2 counts those of 1; time in T of 3.5 MHz"""

    def __init__(self, now):
        self.now, self.on, self.of, self.base, self.ends = now, {}, {}, 0, 0

    def _pass(self):
        """Channel 1's ends since the last look"""
        if 1 in self.on:
            n = (int(self.now() // T7K) - self.base) // self.on[1]
            self.ends += n
            self.base += n * self.on[1]

    def write(self, ch, v):
        if self.of.pop(ch, None):
            self._pass()
            self.on[ch] = v or 256
            if ch == 1:
                self.base = int(self.now() // T7K)
            elif ch == 2:
                self.ends = 0
            return
        if v & 1 and v & 4:
            if ch == 1:
                self._pass()
            self.of[ch] = True
            self.mode = v

    def read(self, ch):
        self._pass()
        if ch not in self.on:
            return 0
        return self.on[1] - (int(self.now() // T7K) - self.base) if ch == 1 else self.on[2] - self.ends % self.on[2] if ch == 2 else 0


class Next(ck.Next):
    def __init__(self, sim, patch, rom, **k):
        ck.Next.__init__(self, sim, patch, rom, **k)
        self.slots = dict(HOME)
        noise = bytes((i * 7 + 13) & 255 for i in range(PAGE))
        for p in (10, 11, 1, SOUND, MUS, *RINGS, G.pp.PACK_PAGE + 1):
            self.lib.setdefault(p, bytearray(noise))
        self.ctc, self.chip, self.reg, self.ay, self.log = Ctc(self.now), 0xFF, {}, {n: bytearray(16) for n in (1, 2, 3)}, []
        self.nr[8] = 0x10

    def nextreg(self, reg, v):
        ck.Next.nextreg(self, reg, v)
        if reg in (0x52, 0x53, 0x57):
            self.slot_to(reg - 0x50, v)

    def slot_to(self, s, v):
        if v not in self.lib and v != 0xFF:
            raise ValueError('page %d in slot %d' % (v, s))
        ck.Next.slot_to(self, s, v)

    def write_port(self, regs, port, value, *x):
        if port in (0x183B, 0x193B, 0x1A3B):
            self.ctc.write((port >> 8) - 0x18, value)
        elif port == hwaddr.PORT_AY_REG:
            if value & 0x9C == 0x9C and self.nr.get(8, 0) & 2:
                self.chip = value
            else:
                self.reg[self.chip & 3] = value & 15
        elif port == hwaddr.PORT_AY_DATA:
            n = (~self.chip & 3) + 1
            self.ay[n][self.reg[self.chip & 3]] = value
            self.log.append((n, self.reg[self.chip & 3], value))
        else:
            ck.Next.write_port(self, regs, port, value, *x)

    def read_port(self, regs, port):
        if port in (0x183B, 0x193B, 0x1A3B):
            return self.ctc.read((port >> 8) - 0x18)
        return ck.Next.read_port(self, regs, port)


class Checker:
    def __init__(self, patch):
        self.patch, self.music, self.c, self.ex = patch, patch.music, collections.Counter(), {}
        self.most = collections.Counter()               # the longest run of each, in T of 3.5 MHz
        self.took = 0
        self.y, self.z = patch.syms, patch.music_syms
        self.rom = patch.altrom_low[1] + patch.page
        self.sim = rw_simulator()(bytearray(self.rom + bytes(0xC000)), {}, config={'int_active': 0})      # not-address: the size of the RAM
        self.next = Next(self.sim, patch, self.rom, t_line=228, lines=311)

    def fail(self, k, *info):
        self.c[k + '!'] += 1
        self.ex.setdefault(k, info)

    def var(self, name, n=1):
        a = self.z[name]
        return int.from_bytes(self.next.lib[MUS][a:a + n], 'little')

    def run(self, what, pc, regs, ram, stops, clock=None, limit=400000):
        """The line's code from pc on the game's memory (ram: from 0x4000 on) -> its registers. What it must leave alone is looked at here"""
        nx, sim, R = self.next, self.sim, self.sim.registers
        nx.real = begun = max(nx.now(), clock or 0)
        m = sim.memory
        m[hwaddr.SCREEN:] = ram
        for i in range(28):
            R[i] = regs[i]
        R[PC] = pc
        nx.t_last = R[TT]
        first, log, sel, n = bytes(nx.ay[1]), len(nx.log), 0x1F, 0
        nx.sel = sel                                    # a hook that waits for a line may have been interrupted
        while R[PC] not in stops or not n:
            sim.opcodes[m[R[PC]]]()
            n += 1
            if n > limit:
                self.fail(what + ': no end', hex(pc), hex(R[PC]))
                break
        if nx.slots != HOME:
            self.fail(what + ': a page is left in a slot', dict(nx.slots))
        if nx.nr[7]:
            self.fail(what + ': the speed is not given back')
        if nx.sel != sel:
            self.fail(what + ': another NextReg is chosen', nx.sel)
        if nx.chip != 0xFF:
            self.fail(what + ': the second AY stays chosen', hex(nx.chip))
        if bytes(nx.ay[1]) != first or any(q[0] != 2 for q in nx.log[log:]):
            self.fail(what + ': another AY than the second is written')
        now, sp = bytes(m[hwaddr.SCREEN:]), regs[SP]
        if now != bytes(ram):
            bad = [a + hwaddr.SCREEN for a in range(len(now)) if now[a] != ram[a] and not sp - 8 <= a + hwaddr.SCREEN < sp]
            if bad:
                self.fail(what + ': the game\'s memory changed', [hex(a) for a in bad[:6]])
        self.c[what] += 1
        self.most[what] = max(self.most[what], nx.now() - begun)
        self.took += nx.now() - begun
        return R

    def kept(self, what, regs, R, sp=0, but=()):
        """All registers but A and F (and those named) are as they were"""
        want = [v if i != SP else regs[SP] + sp for i, v in enumerate(regs[:24])]
        odd = [ck.NAMES[i] for i in ck.NAMES if i < 24 and i not in (0, 1, *but) and R[i] != want[i]]
        if odd:
            self.fail(what + ': registers', odd)

    def heard(self):
        return bytes(self.next.ay[2][:11])

    def boot(self, ram, regs, clock=0):
        """The first load of all"""
        nx, regs = self.next, list(regs)
        nx.ay[1][8:11] = b'\x0F\x0E\x0D'
        ram = bytearray(ram)
        sp = regs[SP] = regs[SP] - 2
        ram[sp - hwaddr.SCREEN:sp - 0x3FFE] = (BEHIND + 3).to_bytes(2, 'little')
        m, R = self.sim.memory, self.sim.registers
        m[hwaddr.SCREEN:] = ram
        for i in range(28):
            R[i] = regs[i]
        R[PC], nx.real, nx.t_last = self.z['mu_first'], max(nx.now(), clock), R[TT]
        while R[PC] != BEHIND + 3:
            self.sim.opcodes[m[R[PC]]]()
        self.kept('first load', regs, R, 2, but=(4, 5))
        now = bytes(m[hwaddr.SCREEN:])
        want = bytearray(ram)
        for site, label in ((BEHIND, 'mu_load'), (IRQ, 'mu_irq'), (BEGIN, 'mu_tune')):
            want[site + 1 - hwaddr.SCREEN:site + 3 - hwaddr.SCREEN] = self.z[label].to_bytes(2, 'little')
        bad = [hex(a + hwaddr.SCREEN) for a in range(len(now)) if now[a] != want[a] and not sp - 8 <= a + hwaddr.SCREEN < sp + 2]
        if bad:
            self.fail('first load: the game\'s memory changed', bad[:6])
        if nx.slots != HOME or nx.nr[7] or nx.chip != 0xFF:
            self.fail('first load: a slot, the speed or the AY is not given back', dict(nx.slots))
        if any(nx.ay[1][8:11]) or any(nx.ay[2][8:11]) or nx.lib[SOUND][S('local.sound.plays') - 0xE000]:        # not-address: the bank is seen through slot 7
            self.fail('first load: something still sounds')
        if nx.nr[8] != 0x12:
            self.fail('first load: NextReg 8', nx.nr[8])
        home = [bytes(nx.lib[p]) for p in (G.SHAPE_PAGE + 1, G.MASK_PAGE, G.MASK_PAGE + 1)]
        top = self.z['MSTACK']
        for a, b in zip(home, (MUS, *DATA)):
            q = bytes(nx.lib[b])
            if a[top:] != q[top:] or b != MUS and a != q:
                self.fail('first load: page %d is not as it was packed' % b)
        self.c['first load'] += 1

    def tick(self, regs, ram, clock):
        """The interrupt's place"""
        r = list(regs)
        r[SP] -= 2
        q = bytearray(ram)
        q[r[SP] - hwaddr.SCREEN:r[SP] - 0x3FFE] = (IRQ + 3).to_bytes(2, 'little')
        R = self.run('interrupt', self.z['mu_irq'], r, q, {SERVICE}, clock)
        self.kept('interrupt', r, R)


def some(patch):
    """A made-up moment: the memory from 0x4000 on, registers all different"""
    ram = bytearray((a * 5 + (a >> 8)) & 255 for a in range(0xC000))                 # not-address: the size of the RAM
    regs = [(i * 9 + 3) & 255 for i in range(28)]
    regs[SP], regs[TT], regs[26], regs[27] = 0x7F00, 0, 0, 2                # not-address: a stack for the test
    return ram, regs


def ask(k, ram, regs, a, clock):
    """The game's sound service starts the sound A"""
    r, q = list(regs), bytearray(ram)
    r[0], r[SP] = a, r[SP] - 2
    q[r[SP] - hwaddr.SCREEN:r[SP] - 0x3FFE] = (BEGIN + 3).to_bytes(2, 'little')
    R = k.run('sound', k.z['mu_tune'], r, q, {BEGIN + 3, START}, clock)
    if (R[PC] == START) != (a > 2) or R[PC] == START and (R[0] != a or R[SP] != r[SP]):
        k.fail('sound: a tune goes to the game\'s driver, or an effect does not', a)
    k.kept('sound', r, R, 2 if R[PC] != START else 0)


def tunes(patch, only=None, progress=None):
    """-> Counter. Each tune by itself, a frame an interrupt"""
    k = Checker(patch)
    ram, regs = some(patch)
    k.boot(ram, regs)
    t = k.next.now() + FRAME
    for tune in only or sorted(sm.TUNES):
        lib = k.next.lib[MUS]
        lib[k.z['mu_req']], lib[k.z['mu_lag']], lib[k.z['mu_wait']] = tune, 0, 0
        ps, on = patch.music.parts[tune]
        n = sum(len(p) for p in ps) + (150 if on == sm.ONCE else min(len(ps[on]), 300))
        for i in range(n):
            k.tick(regs, ram, t)
            t += FRAME
            want = patch.music.frame(tune, i)
            got = k.heard()
            if got != want if want else any(got[8:11]):
                k.fail('tune %d: a frame is not the tune\'s' % tune, i, got.hex(), (want or b'').hex())
                break
            k.c['frames of the tunes'] += 1
        if progress:
            progress(tune, n)
    return k


def ram_of(m):
    """A replay's memory from 0x4000 on: three banks"""
    return b''.join(bytes(q) for q in m.memory[1:4])


def verify(patch, rzx_path, stop=None, first=0, progress=None, scenery=False):
    """Along a recording of the original, from its frame `first` on (the load before it included). -> the checker: .c, .ex"""
    k = Checker(patch)
    c, z = k.c, k.z
    fr, have, scene, start = [0], [False], [None, 0], [None]
    late, moments = collections.Counter(), collections.defaultdict(list)
    k.late, k.moments, k.scenes = late, moments, []
    leaves, drawn = set(), [False]
    row, poll = G.S('local.copy.row'), G.S('local.copy.row') + G.ROW_POLL
    leads = {a: new[1] | new[2] << 8 for a, _old, new in patch.sites if new[0] in (0xCD, 0xC4, 0xC3)}       # where the patch's own bytes lead: a place it leaves alone does nothing here
    last = [None, 0, 0]                                 # the tune, its frame, the picture's frame it was heard in
    sites = {IRQ, FIGURE, FIGURE + 3, G.S('local.copy.row'), TEXT, PRINT, OVER, READY, LOOK, BEHIND, TITLE, S('local.round.unpack') + 3, 0xFE25, 0xFF5F, 0xE151}       # not-address: the last three: behind GET READY

    def now_in(name, tune):
        if scene[0] != tune:
            scene[:] = [tune, fr[0]]
            k.scenes.append((fr[0], name, tune))

    def look(clock):
        """What is heard now against the tune: called behind each tick"""
        cur, ticks = k.var('mu_cur'), k.var('mu_ticks', 2)
        if ticks == last[1]:
            return
        n = (ticks - last[1]) & 0xFFFF
        last[1] = ticks
        late[n] += 1
        if k.var('mu_req') == 0xFF and k.next.fresh:
            last[0], last[2], k.next.fresh = cur, fr[0], False
            start[0] = [cur, 0, clock, 0]
        elif start[0]:
            start[0][1] += n
        if not start[0] or start[0][0] != cur:
            return
        want = patch.music.frame(cur, start[0][1])
        got = k.heard()
        if got != want if want else any(got[8:11]):
            k.fail('a frame is not the tune\'s', fr[0], cur, start[0][1], got.hex(), (want or b'').hex())
        c['frames compared'] += 1
        off = (clock - start[0][2]) / FRAME - start[0][1]
        k.off = max(getattr(k, 'off', 0), abs(off))
        if abs(off) > 2:
            k.fail('the tune is not in time', fr[0], cur, round(off, 2))
        if want and any(want[8:11]):
            c['heard: tune %d' % cur] += 1
        if fr[0] - scene[1] > LATE and scene[0] is not None and cur != scene[0]:
            k.fail('another tune than the scene\'s', fr[0], cur, scene[0])

    def on(pc, sim):
        m, r = sim.memory, sim.registers
        if pc >= 0xC000 and m.memory[3] is not m.banks[0]:                 # not-address: the sound driver's bank has code there, too
            return
        t = fr[0] * FRAME + r[TT]
        if pc == S('local.round.unpack') + 3:           # the load has the interrupts off: whatever it did to the rings, the tune begins anew behind it
            for p in RINGS if have[0] else ():          # before the first load one of them holds the tunes
                k.next.lib[p][:] = bytes((i * 11 + p) & 255 for i in range(PAGE))
            return
        if pc == TITLE:
            now_in('title', 1)
            return
        if have[0] is False and not first:
            now_in('title', 1)
        if pc == PRINT:
            a = r[6] << 8 | r[7]
            now_in('page %04X' % a, PAGES.get(a))
            return
        if not have[0]:
            if first and (pc != BEHIND or fr[0] < first - 3000):    # a recording that begins behind the first load: the build has been through it
                return
            have[0] = True
            k.boot(ram_of(m), list(r), t)
            k.next.fresh = False
            if pc == BEHIND:
                return
        ram, regs = bytearray(ram_of(m)), list(r)
        site = {row: poll, FIGURE + 3: FIGURE}.get(pc, pc)
        if pc in (FIGURE, FIGURE + 3, row, TEXT, OVER, READY, LOOK, BEHIND) and site not in leads:
            c['not hooked: %04X' % site] += 1
            return
        go = lambda what, label, ret, stops: _go(k, what, z[label] if label == 'mu_see' else z['mu_load'] if pc == BEHIND else leads[site], regs, ram, ret, stops, t)
        before = k.var('mu_req')
        if pc == IRQ:
            k.tick(regs, ram, t)
            k.next.fresh = before != 0xFF and k.var('mu_req') == 0xFF
            look(t)
            if m[IS_128] and not m[WAITS] and m[NUMBER] < 3:
                ask(k, ram, regs, m[NUMBER], None)
        elif pc in (FIGURE, FIGURE + 3, S('local.copy.row')):
            if pc == FIGURE:
                drawn[0] = not r[1] & 0x40
            if pc != row and not drawn[0]:
                return
            drawn[0] = pc == FIGURE
            what = {FIGURE: 'figure', FIGURE + 3: 'behind a figure'}.get(pc, 'row')
            R = go(what, *{'figure': ('mu_fig', None, {DRAW}), 'behind a figure': ('mu_see', FIGURE + 3, {FIGURE + 3}), 'row': ('mu_row', poll + 3, {poll + 3})}[what])
            k.kept(what, regs, R, {'figure': -4}.get(what, 0))
            k.next.fresh = before != 0xFF and k.var('mu_req') == 0xFF
            look(k.next.now())
            if what != 'row' and not R[26]:
                k.fail(what + ': the interrupts stay off')
        elif pc == TEXT:
            R = go('page', 'mu_text', None, {DARK})
            k.kept('page', regs, R, -2)
        elif pc == OVER:
            R = _go(k, 'game over', leads[OVER], regs, ram, OVER + 3, {OVER + 3}, t, {FLAG: r[0]})
            k.kept('game over', regs, R)
            now_in('game over', 13)
        elif pc == READY:
            leaves.add(m[r[SP]] | m[r[SP] + 1] << 8)    # the view's fade returns to there
            scene[:] = [None, fr[0]]
        elif pc == LOOK:
            R = go('is H down', 'mu_key', None, {KEY})
            k.kept('is H down', regs, R, -2)
            n = m[DIGIT] - 0x30
            now_in('last enemy %d' % n if m[FLAG] & 0x80 else 'street %d' % n, (ENEMY if m[FLAG] & 0x80 else STREET)[n])
        elif pc == BEHIND:
            R = go('load', 'mu_load', BEHIND + 3, {BEHIND + 3})
            k.kept('load', regs, R, 0, but=(4, 5))
            if R[4] << 8 | R[5] != S('local.round.place'):
                k.fail('load: DE', R[4], R[5])
            if any(k.heard()[8:11]):
                k.fail('load: it still sounds', fr[0])
            scene[:], start[0] = [None, fr[0]], None
        elif pc in leaves:
            leaves.clear()
            _go(k, 'behind GET READY', leads[READY] + 3, regs, ram, pc, {pc}, t)
        name = {IRQ: 'interrupt', FIGURE: 'figure', FIGURE + 3: 'behind a figure', TEXT: 'page', LOOK: 'is H down', OVER: 'game over', S('local.copy.row'): 'row'}.get(pc)
        if name and len(moments[name]) < 6 and c[name] % 37 == 1:
            moments[name].append((pc, bytes(ram), regs))

    def frame(_s):
        fr[0] += 1
        if progress and fr[0] % 2000 == 0:
            progress(fr[0], c, k.ex)
    n, err = rzx.trace(rzx_path, sites, on, stop=stop, on_frame_end=frame)
    c['frames'] = n
    c['two frames of a tune at once'] = sum(v for i, v in late.items() if i > 1)
    if c['two frames of a tune at once'] * 100 > sum(late.values()) or any(i > 2 for i in late):
        k.fail('the tune stumbles', dict(late))
    if err:
        k.fail('the replay lost its place', err)
    verify.last = k
    return k


def _go(k, what, pc, regs, ram, ret, stops, clock, change=None):
    """The code of a CALL at the site: ret: where it comes back to, None: it goes on in the game with the return address on the stack"""
    r, q = list(regs), bytearray(ram)
    r[SP] -= 2
    q[r[SP] - hwaddr.SCREEN:r[SP] - 0x3FFE] = (ret or STOP).to_bytes(2, 'little')
    if change:                                          # the site's own write
        kept = {a: q[a - hwaddr.SCREEN] for a in change}
        for a, v in change.items():
            q[a - hwaddr.SCREEN] = v
        k.sim.memory[hwaddr.SCREEN:] = q
        if any(kept[a] != v for a, v in change.items()):
            k.c[what + ': the flag is written'] += 1
    return k.run(what, pc, r, q, stops, clock)


def game_over(k):
    """A recording in which nobody runs out of credits: the game's own code from its look at CONTINUE's last digit on, in the memory of a street, and the
    line's code from the same moment -> the moment"""
    _pc, ram, regs = k.moments['figure'][0]
    ram, look = bytearray(ram), OVER - 8                # not-address: LD A,(digit) / SUB "0" / JR NZ / XOR A, before the site
    if ram[look - hwaddr.SCREEN] != 0x3A or ram[OVER - 1 - hwaddr.SCREEN] != 0xAF:
        raise ValueError('the game\'s look at the last digit is not where it was')
    ram[(ram[look - 0x3FFF] | ram[look - 0x3FFE] << 8) - hwaddr.SCREEN] = 0x30
    its, mem = ck.to(bytes(ram), regs, look, {OVER})
    t = k.next.now() + FRAME
    R = _go(k, 'game over', k.z['mu_over'], its, bytearray(mem), OVER + 3, {OVER + 3}, t, {FLAG: its[0]})
    k.kept('game over', its, R)
    for i in range(400):
        t += FRAME
        k.tick(its, bytearray(mem), t)
        if k.var('mu_cur') == 13 and k.var('mu_req') == 0xFF:
            break
    if k.heard() != k.patch.music.frame(13, 0):
        k.fail('game over: another tune', k.var('mu_cur'), i)
    return OVER, mem, its


def exits(k):
    """A and F, which the hooks do not keep, are not used behind them: the game's own code goes on alike with them and without"""
    c = collections.Counter()
    if not k.moments['game over'] and k.moments['figure']:
        k.moments['game over'].append(game_over(k))
    go = {'interrupt': SERVICE, 'figure': DRAW, 'page': DARK, 'is H down': KEY, 'behind a figure': FIGURE + 3, 'game over': OVER + 3, 'row': S('local.copy.row') + 6}
    for name, rows in k.moments.items():
        for pc, ram, regs in rows:
            r, q, to = list(regs), bytearray(ram), go[name]
            if name in ('interrupt', 'figure', 'page', 'is H down'):
                r[SP] -= 2
                q[r[SP] - hwaddr.SCREEN:r[SP] - 0x3FFE] = (pc + 3).to_bytes(2, 'little')
            elif name == 'game over':
                q[FLAG - hwaddr.SCREEN] = r[0]
            elif name == 'row':
                r[4], r[5] = q[(r[8] << 8 | r[9]) - hwaddr.SCREEN], q[(r[8] << 8 | r[9]) - 0x3FFF]
            ours = list(r)
            ours[0], ours[1] = r[0] ^ 0x5A, r[1] ^ 0xFF
            ok, left = ck.meet(bytes(q), r, ours, to)
            c[name + ': A and F proved dead' if ok else name + ': the game goes on with A or F!'] += 1
            if not ok:
                k.ex.setdefault(name + ': the game goes on with A or F', left)
    for name in go:
        if not any(a.startswith(name + ':') for a in c):
            c[name + ': never looked at!'] += 1
    return c


def cases(patch):
    """What no recording shows"""
    k = Checker(patch)
    z, c = k.z, k.c
    ram, regs = some(patch)
    ram[S('local.last.flag') - hwaddr.SCREEN], ram[DIGIT - hwaddr.SCREEN] = 0, 0x32
    k.boot(ram, regs)
    t = [k.next.now() + FRAME]
    lib = k.next.lib

    def go(n):
        for _ in range(n):
            k.tick(regs, ram, t[0])
            t[0] += FRAME

    def want(what, tune, i):
        w = patch.music.frame(tune, i)
        if k.heard() != w:
            k.fail(what, tune, i, k.heard().hex(), w.hex(), k.var('mu_cur'))
        c['cases'] += 1

    def begun():
        for _ in range(40):
            if k.var('mu_req') == 0xFF:
                return
            go(1)
        k.fail('a tune does not begin')
    k.next.keys = [{}]
    at_site = lambda what, label, off=0, **q: _go(k, what, z[label] + off, regs, ram, STOP if label in ('mu_next', 'mu_see', 'mu_row') else None, {STOP, KEY, DARK}, t[0])
    ask(k, ram, regs, 0, t[0])                          # the title: its tune comes a little later, and goes on when it is asked for again and again
    while k.var('mu_cur') != 1 and k.var('mu_ticks', 2) < 99:
        go(1)
        ask(k, ram, regs, 0, None)
    lag = k.var('mu_ticks', 2)
    if not 9 <= lag <= 13:
        k.fail('the title\'s tune does not begin in time', lag)
    for i in range(200):
        go(1)
        ask(k, ram, regs, 0, None)
    want('the title\'s tune', 1, 200)
    if k.var('mu_ticks', 2) != lag + 200:
        k.fail('a tick is lost', lag)
    debt = lib[G.HOOK_PAGE], k.y['v_pace'] + 4          # the ticks' time is owed to the figures' waits, up to a limit
    owed = lambda: debt[0][debt[1]] | debt[0][debt[1] + 1] << 8    # noqa: E731
    if owed() >> 8 != 5:
        k.fail('the debt does not stop at its limit', owed())
    debt[0][debt[1]:debt[1] + 2] = b'\x07\x00'
    go(3)
    if owed() != 7 + 3 * z['MU_COST']:
        k.fail('the ticks\' time is not owed to the figures', owed())
    debt[0][debt[1] + 6] = 1                            # lib/hlib_pace.asm: + 10 is the window: open in the copy's rows behind row 5, whose waits see the ticks
    go(3)
    debt[0][debt[1] + 6] = 0
    if owed() != 7 + 3 * z['MU_COST']:
        k.fail('the ticks\' time is owed twice', owed())
    for a in (3, 7, 40, 255):
        ask(k, ram, regs, a, None)                      # the game's effects are its driver's
    at_site('behind GET READY', 'mu_next', 3)
    go(1)
    want('the street\'s tune', 6, 0)
    go(300)
    ask(k, ram, regs, 0, None)                          # an interrupt between the game's two writes for an effect: no title
    go(20)
    want('the street\'s tune', 6, 320)
    k.next.keys = [{0xBF: 16}]                          # H down
    at_site('is H down', 'mu_key')
    go(50)
    if any(k.heard()[8:11]):
        k.fail('H is down, and it sounds')
    k.next.keys = [{}]
    at_site('is H down', 'mu_key')
    go(1)
    want('behind H the tune goes on where it stood', 6, 321)
    r = list(regs)                                      # a last enemy's load: silence, the rings' pages are the reader's
    r[0] = 0x82
    _go(k, 'load', z['mu_load'], r, ram, STOP, {STOP}, t[0])
    for p in RINGS:
        lib[p][:] = bytes(PAGE)
    go(5)
    if any(k.heard()[8:11]) or any(any(lib[p]) for p in RINGS):
        k.fail('a load: it sounds, or the rings\' pages are written')
    for p in RINGS:
        lib[p][:] = b'\x55' * PAGE
    t[0] += 40 * FRAME
    at_site('behind a figure', 'mu_see')
    begun()
    want('the last enemy\'s tune', 9, 0)
    go(90)
    want('the last enemy\'s tune', 9, 90)
    m, R = k.sim.memory, k.sim.registers                # the painted build's reader works in the middle of a page (a Next with 1 MB)
    ask(k, ram, regs, 1, None)
    go(4)
    k.next.nextreg(0x50, G.pp.PACK_PAGE + 1)
    for i in range(26):
        R[i] = regs[i]
    R[SP], R[PC] = 0x7F00, z['MU_GATE']                     # not-address: a stack for the test
    m[0x7F00], m[0x7F01] = STOP & 255, 0x80                 # not-address: a stack for the test
    while R[PC] != STOP | 0x8000:                           # not-address: through slot 4
        k.sim.opcodes[m[R[PC]]]()
    if k.next.slots[0] != G.pp.PACK_PAGE + 1 or [R[i] for i in (0, *range(2, 12))] != [regs[i] for i in (0, *range(2, 12))]:
        k.fail('the reader\'s gate: the slot or a register', dict(k.next.slots), list(R[:12]))
    k.next.nextreg(0x50, 0xFF)
    if any(k.heard()[8:11]) or k.next.chip != 0xFF:
        k.fail('the reader works, and it sounds')
    for p in RINGS:
        lib[p][:] = b'\xAA' * PAGE
    t[0] += 12 * FRAME
    begun()
    want('behind the reader the page\'s tune from its start', 5, 0)
    go(100)
    want('behind the reader the page\'s tune', 5, 100)
    return k


def apart(music):
    """The line's bytes: the same in every build of the set, at places where no other line has one of its own"""
    pack = G.pp.reader_bank(G.load_profile()['painted_hooks'])

    def parts(**k):
        p = G.Patch(pack_bank=pack, **k)
        out = {(b, i): v for b, d in p.extra_banks.items() if b != G.pp.PACK_BANK for i, v in enumerate(d)}
        out.update({('site', a + i): v for a, _old, new in p.sites for i, v in enumerate(new)})
        return out
    plain, sets = parts(), []
    others = set()
    for k in ({}, {'thin': True}, {'scenery': True}):
        off, on = parts(**k), parts(music=music, **k)
        sets.append({n: v for n, v in on.items() if off.get(n) != v})
        others |= {n for n, v in off.items() if plain.get(n) != v}
    return sets[0] == sets[1] == sets[2] and not others & set(sets[0])


def negative_patches(music):
    """Planted faults -> {name: (the patch with it, the check that is to find it)}"""
    y = {n: int(v, 16) for n, v in G.load_profile()['music_hooks']['syms'].items()}
    code = bytes.fromhex(G.load_profile()['music_hooks']['mus'])
    rom = bytes.fromhex(G.load_profile()['music_hooks']['mus_rom'])

    def at(find, new, off=0, area=code, base='mu_sp'):
        if area.count(find) != 1:
            raise ValueError('a planted fault has no place: %s' % find.hex())
        return {(base, area.index(find) + off): new}
    home = music.pages(y, code)[0][0]
    seven = 2 * max(sm.TUNES) + sum(1 + sm.PART * len(music.packed[t]) for t in sm.TUNES if t < 7)          # tune 7's record
    places = [home[y['MU_TUNES'] + seven + 3 + 3 * i:][:3] for i in range(7)]
    byte = next(a[1] | a[2] << 8 for a in places if a[0] == MUS) - sm.SLOT1 - y['MU_TUNES'] + 1             # the first literal of one of its streams
    P = lambda poke=None, unhook=(): G.Patch(music=music, music_poke=poke, unhook=unhook)            # noqa: E731
    return {
        'a byte of a tune is another': (P({('MU_TUNES', byte): bytes([home[y['MU_TUNES'] + byte] ^ 1])}), 'tunes'),
        'a part\'s way round leads to its start': (P({('MU_TUNES', seven): b'\0'}), 'tunes'),
        'the copies are a byte off': (P(at(bytes([0x07, 0x57, 0x79]), b'\x03', 0)), 'tunes'),
        'round 2 has round 3\'s tune': (P({('mu_way', 1): b'\x08'}), 'cases'),
        'the rings live on through a load': (P(at(bytes([0x3E, 1, 0x32]) + y['mu_wait'].to_bytes(2, 'little'), b'\0', 1)), 'cases'),
        'H does not hold the tune': (P(at(b'\x36\x01\xC3' + y['silent'].to_bytes(2, 'little'), b'\0', 1)), 'cases'),
        'the second AY stays chosen': (P(at(b'\x3E\xFF\xED\x79\xC9\x01', b'\xFE', 1)), 'cases'),
        'an effect goes to the music': (P(at(b'\xFE\x03\xD2', b'\xFE\x04', 0, rom, 'MU_ROM')), 'cases'),
        'the reader\'s gate stays shut': (P({('MU_GATE', 0): b'\xC9'}), 'cases'),
        'a page\'s tune begins at once': (P(at(bytes([0x3E, y['MU_LAG'], 0x32]) + y['mu_lag'].to_bytes(2, 'little'), b'\x01', 1)), 'cases'),
        'no number is taken for the title\'s': (P(at(b'\xBE\x36\x02\xC8', b'\0', 3)), 'cases'),
        'the time is not owed': (P({('mu_debt', 0): b'\0\x5F'}), 'cases'),
        'a tick in a row\'s window is owed, too': (P(at(b'\x09\x7E\xB7\xC0', b'\0', 3)), 'cases'),
        'the channel is read once': (P(at(b'\xBA\x28\x02\x30', b'\x18', 3 - 2)), 'tunes'),
        'the last enemy keeps the street\'s tune': (P({('mu_foe', 0): b'\x03'}), 'replay'),
        'the copier does not look': (P(unhook=('row poll',)), 'replay'),
        'GET READY\'s end is not seen': (P(unhook=('local.ready.leave',)), 'replay'),
    }


REPLAY = 9000                                           # not-address: frames of the recording for the planted faults that need one: round 1 and its last enemy


def find(patch, kind, rec=None):
    """The faults one check sees in a patch"""
    try:
        k = tunes(patch, (5, 7)) if kind == 'tunes' else cases(patch) if kind == 'cases' else verify(patch, rec, REPLAY)
    except (IndexError, ValueError) as e:               # the player ran away
        return ['%s: %s' % (type(e).__name__, e)]
    return sorted(k.c[a] and a[:-1] for a in k.c if a.endswith('!'))


def negatives(music, rec, say):
    out = {}
    for name, (patch, kind) in negative_patches(music).items():
        bad = find(patch, kind, rec)
        say('Negative  : %s -> %s' % (name, 'caught (%s)' % bad[0] if bad else 'MISSED'))
        out[name] = bool(bad)
    return out
