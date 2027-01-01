"""Barbarian: what no recording shows, for the checks of its builds (barbarian_the_ultimate_warrior_check.py, barbarian_the_ultimate_warrior_music_check.py).

SCENES     the original played with keys, some of its own variables set to bring about what is wanted: every menu page, a key choice, pause and way
           out; every move at every place; both fighters beheaded and dragged away; the last fight, lost and won, the princess, the end picture
starts()   the picture pack: beside the patch, missing, of another version, with one byte wrong in its head, its index, in each picture
ways()     every place of the game that leads into the middle of a site's bytes
FAULTS     planted faults: each has to be found by a scene"""
import collections
import copy
import random

from . import barbarian_the_ultimate_warrior_check as bc
from . import barbarian_the_ultimate_warrior_music_check as mc
from . import barbarian_the_ultimate_warrior_painted as bp
from . import hwaddr
from .barbarian_the_ultimate_warrior_check import PICTURE, RECS, RECSZ, S, word

LOOP = S('main.loop') - 15                          # not-address: the main loop's first instruction: the scenery comes back into the buffer
TUNE, CHOICE, ANYKEY, WAITS = 0x8430, 0x8D93, 0x8C2B, 0x8AC5        # not-address: the beeper's tune, the choice of keys, any key, the pause: where the game waits
ANIMATIONS, LEVEL, ENERGY, THIRD = 0xAD85, 0xB9FC, 7, RECS + 2 * RECSZ       # not-address: the moves' table, the fight's number, a record's byte
HERO, FOE = RECS, RECS + RECSZ
F_PNT = 0x3DFE                                      # the painted line's flag (asm: shared)
MOVES = [k for k in range(0x1A) if k != 0x15]       # not-address: a fighter's; no code of the game begins 0x15


class Keys:
    """(what the original has to come to, a key, frames till it goes down, frames it is held), one after the other"""

    def __init__(self, steps):
        self.steps, self.i, self.at, self.frame = steps, 0, None, 0

    def see(self, pc):
        if self.at is None and self.i < len(self.steps) and pc == self.steps[self.i][0]:
            self.at = self.frame

    def __iter__(self):
        if self.at is None:
            return iter(())
        _pc, key, wait, held = self.steps[self.i]
        if self.frame >= self.at + wait + held:
            self.i, self.at = self.i + 1, None
            return iter(())
        return iter([(0, None, {key})] if self.frame >= self.at + wait else [])


def move(m, rec, n, x=None, turned=None):
    """The record's fighter begins the move n"""
    p = word(m, ANIMATIONS + 2 * n)
    m[rec + 6], m[rec + 4], m[rec + 5], m[rec + 8] = n, p & 255, p >> 8, m[p]
    if x is not None:
        m[rec + 3] = x
    if turned is not None:
        m[rec + 2] = m[rec + 2] & 0xFE | turned


DEMO = [(TUNE, '0', 20, 12)]
PAD = [(TUNE, '1', 20, 12), (CHOICE, '2', 10, 12), (TUNE, '0', 20, 12)]
KEYS = ([(TUNE, '1', 30, 10), (CHOICE, '3', 20, 10)] + [(ANYKEY, k, 14, 5) for k in 'QAOPMZX'] + [(TUNE, '0', 30, 10)]
        + [(LOOP, 'P', 30, 40), (LOOP, 'M', 3, 20), (LOOP, 'Z', 10, 4), (WAITS, 'M', 30, 3), (WAITS, 'Z', 10, 4), (LOOP, 'O', 10, 20), (LOOP, 'X', 10, 5)]
        + [(TUNE, '1', 30, 10), (CHOICE, '1', 20, 10), (TUNE, '0', 30, 10)])


def _any(rnd):
    def poke(m, n):
        for rec in (HERO, FOE):
            if rnd.random() < .5:
                move(m, rec, rnd.choice(MOVES), rnd.randrange(24), rnd.randrange(2))       # not-address: the places a fighter can have
    return poke


def _third(rnd):
    def poke(m, n):
        if n % 60 == 10:                            # not-address: pictures: long enough for the body to be fetched
            who = HERO if n // 60 & 1 else FOE
            move(m, who, 8, rnd.randrange(5, 22))
            move(m, HERO + FOE - who, 0, rnd.randrange(5, 22))
    return poke


def _last(won):
    """The seventh fight won, so that the scenery changes as in the game, then the last"""
    def make(rnd):
        at = []

        def poke(m, n):
            if n == 1:
                m[LEVEL] = 6
            m[HERO + ENERGY] = 0x0D
            if m[THIRD] == 0xFF and m[THIRD + 6] == 0x1A:       # the sorcerer stands there
                at.append(n)
                if won and len(at) == 27:           # not-address: pictures: the hero has begun to walk
                    move(m, HERO, 1, 0x12)
            elif not at and n in (8, 120):          # not-address: pictures of the sixth fight and the seventh
                move(m, FOE, 8)
        return poke
    return make


STEPS = ('RIGHT', 'UP', 'LEFT', 'RIGHT', 'DOWN', 'RIGHT', 'UP')
SCENES = {                                          # its keys, what is set, frames
    'menu': (KEYS, None, 1900), 'any move': (DEMO, _any, 2600), 'dragged away': (DEMO, _third, 1500),
    'the last fight lost': (PAD + [(LOOP, 'K:RIGHT', 40, 60), (LOOP, 'K:DOWN', 10, 20)] + [(LOOP, 'K:' + k, 12, 14) for k in STEPS * 9], _last(False), 2400),
    'the end': (PAD + [(LOOP, 'K:RIGHT', 40, 1200), (TUNE, 'SPACE', 80, 10)], _last(True), 2300)}


def play(patch, snap, z80, scene, card=None, folder=None, seed=1, speed=0, most=6, frames=None, check=None):
    """One scene -> (Counter, examples, the check). patch: applied to snap; the check may be given (its pack is missing)"""
    steps, make, length = SCENES[scene]
    keys, poke = Keys(steps), make and make(random.Random(seed))
    base = mc.MusicCheck if patch.music else bc.Check
    c = check or base(patch, snap, folder, card, most=most, speed=speed)
    seen, before, on_frame, count = set(), c.before, c.on_frame, [0]

    def see(pc):
        keys.see(pc)
        if pc == PICTURE:
            iy = bc.pair(c.R, bc.IY)
            seen.add(((iy - RECS) // RECSZ, c.R[bc.A], c.m[iy + 2] & 1))
        elif pc == LOOP:
            count[0] += 1
            if poke:
                poke(c.m, count[0])
        before(pc)

    def frame(n):
        keys.frame = n + 1
        on_frame(n)
    c.before, c.on_frame = see, frame
    if TUNE < getattr(patch, 'original_pc', 0) < TUNE + 0x200:          # a start state taken while the tune plays, not where the tape begins
        keys.see(TUNE)
    k, ex = bc.play(c, z80=z80, frames=frames or length, keys=keys)
    c.pictures = seen
    return k, ex, c


# ---------------------------------------------------------------------------------------------
# The picture pack at the start
# ---------------------------------------------------------------------------------------------

def damaged(pack):
    """{what is wrong: the pack's bytes, None: no file}"""
    from . import nxb
    out = {'the pack': pack, 'no pack': None, 'cut short': pack[:len(pack) // 2], 'empty': b''}

    def one(at):
        b = bytearray(pack)
        b[at] ^= 0x10
        return bytes(b)
    out['a byte of the head'] = one(6)              # not-address: a place in the file
    out['a byte of the index'] = one(nxb.HEADER + 5)
    for i, (_key, at, length, _crc) in enumerate(nxb.table(pack)):
        out['a byte in the middle of picture %d' % i] = one(at + length // 2)
    return out


def starts(make, z80, path, pack, folder, frames=560):
    """The start with each of them, then the menu and a fight: with the pack the paintings, without it the game's own scenery. make() -> (patch, snap),
    new each time. -> (Counter, faults)"""
    from .esxsim import Card
    from .z80tonex import Z80Snapshot
    c, bad, opening = collections.Counter(), [], bytes(Z80Snapshot(z80).banks[5][:hwaddr.ATTR + hwaddr.ATTR_SIZE - hwaddr.SCREEN])
    for what, data in damaged(pack).items():
        patch, snap = make()
        card = Card({} if data is None else {path: data})
        k = (mc.MusicCheck if patch.music else bc.Check)(patch, snap, folder, card, most=2)
        flag = k.two.nx.page(bc.HOME[1])[F_PNT - bc.PAGE]
        good = what == 'the pack'
        if flag != good:
            bad.append('%s: the line is %s' % (what, 'on' if flag else 'off'))
        if card.open:
            bad.append('%s: the file is left open' % what)
        if bool(k.two.nx.l2on) != good:
            bad.append('%s: Layer 2 is %s' % (what, 'on' if k.two.nx.l2on else 'off'))
        if not good:                                # the game's own opening screen, colours and all; from here on as "Enhanced colours"
            if bytes(k.two.screen) != opening:
                bad.append('%s: the opening screen is not the original\'s' % what)
            k.patch = copy.copy(patch)
            k.patch.painted = False
        if what in ('no pack', 'a byte in the middle of picture 3'):
            _k, ex, _c = play(k.patch, snap, z80, 'any move', check=k, frames=frames)
            bad += ['%s: %s' % (what, e) for e in ex]
        else:
            bad += ['%s: %s' % (what, e) for e in k.ex]
        c['starts'] += 1
    return c, bad


# ---------------------------------------------------------------------------------------------
# Ways into the middle of a site
# ---------------------------------------------------------------------------------------------

CODE = 0x8000, 0xBFFF                               # not-address: the game's code and tables; below and above are pictures, scenery and the buffer


def ways(patch, m):
    """Words, and relative jumps, that point behind a site's first byte: [(kind, place, target)]. m: the original's memory"""
    inside = {a + k for a, _old, new in patch.sites for k in range(1, len(new))}
    out = []
    for a in range(*CODE):
        to = (a + 2 + (m[a + 1] ^ 0x80) - 0x80) & 0xFFFF
        if word(m, a) in inside:
            out.append(('word', '%04X' % a, '%04X' % word(m, a)))
        if m[a] in (0x10, 0x18, 0x20, 0x28, 0x30, 0x38) and to in inside:      # not-address: the relative jumps
            out.append(('jump', '%04X' % a, '%04X' % to))
    return out


# ---------------------------------------------------------------------------------------------
# Planted faults
# ---------------------------------------------------------------------------------------------

def _put(patch, area, at, old, new):
    """Other bytes at one place. at: an address in the page as the hooks see it, or None: the old bytes are there once"""
    old, new = bytes.fromhex(old), bytes.fromhex(new)
    bank, half = {'page': (None, 0), 'low': (None, 0), 'paint': (None, 0), 'mus': (11, 0)}[area]        # not-address: banks (asm: shared)
    b = bytearray(getattr(patch, area) if bank is None else patch.more[bank][half * bc.PAGE:(half + 1) * bc.PAGE])
    if at is None:
        if b.count(old) != 1:
            raise ValueError('the bytes %s are in %s %d times' % (old.hex(), area, b.count(old)))
        at = b.index(old)
    elif area == 'page':
        at -= bc.PAGE
    if b[at:at + len(old)] != old:
        raise ValueError('%s has %s at %04X, not %s' % (area, b[at:at + len(old)].hex(), at, old.hex()))
    b[at:at + len(new)] = new
    if bank is None:
        setattr(patch, area, bytes(b))
    else:
        whole = bytearray(patch.more[bank])
        whole[half * bc.PAGE:(half + 1) * bc.PAGE] = b
        patch.more = {**patch.more, bank: bytes(whole)}


def _site(patch, name):
    n = len(patch.sites)
    patch.sites = [s for s in patch.sites if s[0] != S(name)]
    if len(patch.sites) != n - 1:
        raise ValueError('no site %s' % name)


def _next_rom(patch, rom=None):
    """The Next's own 48K ROM at slot 0; without its file Sinclair's with a bit wrong in every byte but the first"""
    import os
    from . import nextboot
    path = nextboot.next_rom()
    own = open(path, 'rb').read()[-hwaddr.BANK_SIZE:] if path and os.path.isfile(path) else bytes(v ^ 1 for v in patch.more[23])        # not-address: a bank
    patch.more = {**patch.more, 23: own}            # not-address: the same


def P(area, at, old, new):
    """at: a symbol of the clash fix's hooks, of the figures' (area low) or of the music's, an address, or None"""
    def plant(p):
        y = {**getattr(p, 'music_syms', {}), **getattr(p, 'fig_syms', {}), **p.syms}
        _put(p, area, y[at] if isinstance(at, str) else at, old, new)
    return plant


def _beside(p):
    """The hero's picture 0 lies a dot further to the right"""
    at = word(p.low, p.fig_syms['figtab'])
    b = bytearray(p.low)
    for k in (3, 5):                                # not-address: a record's bytes: its left edge, as it is and turned round
        b[at + k] = b[at + k] + 1 & 255
    p.low = bytes(b)


def _backwards(p):
    """The painted sprites go to the Next in the other order: who was behind is in front. In: B = 5 bytes a sprite, E = the sprites, C = the port"""
    free = 0x1F00                                   # not-address: nothing of the hooks is there
    if any(p.low[free:free + 32]):
        raise ValueError('no room for the fault')
    _put(p, 'low', free, '00' * 26, 'd521fb31160058 19d143 c50605edb301f6ff09c110f4 c9'.replace(' ', '') + '00' * 2)
    _put(p, 'low', None, '210032edb3', 'cd001f0000')


def _tune(p):
    """One bit of the packed tunes"""
    _put(p, 'mus', p.music_syms['M_TUNES'] + 1500, '', '')         # not-address: a place in the tunes
    b = bytearray(p.more[11])                       # not-address: the music's bank
    b[p.music_syms['M_TUNES'] + 1500] ^= 4          # not-address: the same place
    p.more = {**p.more, 11: bytes(b)}


ANY, FAST = 'any move', 'any move, the game at 14 MHz'
FAULTS = {                                          # name: (build, what finds it, the fault)
    'the clash fix does not wait for the original\'s time': ('fix', ANY, P('low', 0xCD, '47', 'c9')),         # not-address: hlib_pace_wait
    'the plotter\'s hook leaves 28 MHz': ('fix', ANY, P('page', 'neg_spd', 'f53a203ded9207', 'f53a203d000000')),
    'the copier\'s hook leaves 28 MHz': ('fix', ANY, P('page', 'neg_spc', 'f53a203ded9207', 'f53a203d000000')),
    'a hook gives back 3.5 MHz, not the speed it found': ('fix', FAST, P('page', 'neg_spc', 'f53a203ded9207', 'f53e0000ed9207')),
    'the sprites a line low': ('fix', ANY, P('page', 'neg_y', 'c620', 'c621')),
    'the sprites eight dots to the right': ('fix', ANY, P('page', 'neg_x', '112000', '112800')),
    'a scratch plane shifted': ('fix', ANY, P('page', 'neg_h0', '7cd63e', '7cd63d')),
    'a scratch plane not clean': ('fix', ANY, P('page', 'neg_pl1', '21ffff', '210000')),
    'dots of the figures in the picture below': ('fix', ANY, P('page', 'neg_and', '77', '00')),
    'sprites of the last picture stay': ('fix', ANY, P('page', 'neg_hide', 'ed913800', 'ed913880')),
    'the fighters\' colours changed over': ('fix', ANY, P('page', 'typepal', '1020', '2010')),
    'the plotter without its hook': ('fix', ANY, lambda p: _site(p, 'plotter.entry')),
    'the copier without its hook': ('fix', ANY, lambda p: _site(p, 'copier.entry')),
    'the Next\'s own ROM': ('fix', 'recording', _next_rom),
    'the painted figures do not wait for the original\'s time': ('figures', ANY, P('low', 0xCD, '47', 'c9')),  # not-address: the same
    'who is behind is in front': ('figures', ANY, _backwards),
    'a painted figure is never turned round': ('figures', ANY, P('low', None, '2804cbd82323', '1804cbd82323')),
    'a painting lies a dot beside its figure': ('figures', ANY, _beside),
    'painted sprites of the last picture stay': ('figures', ANY, P('low', None, '7e7393', '7e73af')),
    'an actor without its hook': ('figures', ANY, lambda p: _site(p, 'local.actor.picture')),
    'the other scenery is painted': ('painted', ANY, P('paint', None, '3e4c28023e52', '3e4c20023e52')),
    'each letter is the one before': ('painted', 'menu', P('paint', None, 'd607', 'd608')),
    'another life mark': ('painted', ANY, P('paint', None, 'ed44c602c9', 'ed44c601c9')),
    'the last life mark looks like the others': ('painted', 'recording', P('paint', None, 'fe3c3e03', 'fe3c3e00')),
    'a serpent does not hiss': ('painted', ANY, P('paint', None, '0e01fe0438', '0e00fe0438')),
    'the windows a line short': ('painted', 'the last fight lost', P('paint', None, '3e470619', '3e470618')),
    'a line of the new scenery is left out': ('painted', ANY, P('paint', None, '7d0608', '7d0607')),
    'a page\'s text comes up in other steps': ('painted', 'menu', P('paint', None, 'fe07d0343c', 'fe07d03400')),
    'a page\'s text is not taken away': ('painted', 'menu', P('paint', None, '3e500648', '3e500640')),
    'a page\'s warm letters begin a cell further': ('painted', 'menu', P('paint', None, 'fe1530', 'fe1630')),
    'a fight has the menu\'s tune': ('fix, music', ANY, P('mus', None, '1e01fe0328', '1e02fe0328')),
    'the pause is not silent': ('fix, music', 'menu', P('mus', None, 'fe04c03e01', 'fe04c03e00')),
    'steps are lost': ('fix, music', ANY, P('mus', None, 'fe0538023e04', 'fe0238023e01')),
    'the music\'s hook leaves 28 MHz': ('fix, music', ANY, P('mus', None, 'ed9207', '000000')),
    'the music\'s hook leaves its page at slot 0': ('fix, music', ANY, P('page', None, '3a623eed9250', '3a623e000000')),
    'the delay is longer by the music\'s time': ('fix, music', ANY, P('page', 'z_delay', 'f5cd653e06f5b7280dfe03060130070 64d1f300206a1'.replace(' ', ''),
                                                                 'f5cd653e0600b7280dfe0306003007 06001f30020600'.replace(' ', ''))),
    'the effects at their full level': ('fix, music', 'the last fight lost', lambda p: _site(p, 'local.beep.up')),
    'the tune stands under the rising sound': ('fix, music', 'the end', lambda p: _site(p, 'local.beep.rise')),
    'the beeper\'s tune sounds as well': ('fix, music', ANY, lambda p: _site(p, 'local.tune.menu')),
    'G and H do not silence it': ('fix, music', 'stands', P('mus', None, 'e610ca', 'f610ca')),
    'a bit of the tunes is another': ('fix, music', 'tunes', _tune),
}


def caught(name):
    """Is the fault found? -> what finds it, or None"""
    build, scene, plant = FAULTS[name]
    patch, snap, card = make(build, plant)
    if scene in ('stands', 'tunes'):
        bad = getattr(mc, scene)(patch, snap)[1]
        return bad and str(bad[0])
    if scene == 'recording':
        ex = bc.play(bc.Check(patch, snap, bp.folder(), card), rzx=HAVE['rzx'], stop=PART)[1]
        return ex and str(ex[0][1:])
    fast, scene = scene == FAST, ANY if scene == FAST else scene
    ex = play(patch, snap, HAVE['z80'], scene, card, bp.folder(), most=1, seed=3, speed=2 * fast, frames=900 if scene == ANY else None)[1]       # not-address: frames
    return ex and str(ex[0][1:])


# ---------------------------------------------------------------------------------------------
# All of it, side by side
# ---------------------------------------------------------------------------------------------

BUILDS = ('fix', 'figures', 'painted', 'fix, music', 'figures, music', 'painted, music')
PACK = 'c:/t/barbarian.nxb'                         # where the model's card has the pack
PART = 3200                                         # not-address: frames of a part of the recording, about
HAVE = {}                                           # the start state, the paintings, the tunes: a process of its own finds them here


def have(z80, *made):
    """The parent's: made once (made: the figures, the pack, the tunes, if they are there). -> the builds there can be: without the paintings or the tunes fewer"""
    from . import barbarian_the_ultimate_warrior as b
    figures, pack, music = made or (b.painted_figures(z80), b.painted_pack(), b.st_music())
    HAVE.update(z80=str(z80), prof=b.load_profile(), figures=figures, pack=pack, music=music)
    return [k for k in BUILDS if (HAVE['figures'] or k.startswith('fix')) and (HAVE['music'] or 'music' not in k)]


def make(build, plant=None):
    """-> (patch, the start state with it, the card)"""
    from . import barbarian_the_ultimate_warrior as b
    from .esxsim import Card
    from .z80tonex import Z80Snapshot
    painted, music = build.startswith('painted'), 'music' in build
    p = b.Patch(HAVE['prof'], figures=None if build.startswith('fix') else HAVE['figures'], painted=painted, pack_path=PACK, music=HAVE['music'] if music else None)
    if plant:
        plant(p)
    s = Z80Snapshot(HAVE['z80'])
    p.apply(s)
    return p, s, Card({PACK: HAVE['pack'][0]}) if painted else None


def _recording(build, rzx, start, end, stop=None, most=4):
    """A part of the recording: from the first change of the scenery behind frame `start` to the one behind `end`, or to the frame `stop`"""
    import os
    import tempfile
    from . import rzx as rz
    patch, snap, card = make(build)
    with tempfile.TemporaryDirectory(prefix='barbarian-') as d:
        if start:
            cut = os.path.join(d, 'part.rzx')
            rz.cut(str(rzx), start, 1 << 30, cut)
        c = (mc.MusicCheck if patch.music else bc.Check)(patch, snap, bp.folder(), card, most=most, begin=bool(start), end=end and end - start + 2)
        k, ex = bc.play(c, rzx=cut if start else rzx, stop=stop)
    return k, [(e[0] + start,) + e[1:] for e in ex]


def _scene(build, scene, seed=1, speed=0):
    patch, snap, card = make(build)
    k, ex, c = play(patch, snap, HAVE['z80'], scene, card, bp.folder(), seed=seed, speed=speed)
    k['different pictures (most)'] = len(c.pictures)
    return k, ex


def _starts(build):
    k, bad = starts(lambda: make(build)[:2], HAVE['z80'], PACK, HAVE['pack'][0], bp.folder())
    return k, bad


def _sound(what):
    return getattr(mc, what)(*make('fix, music')[:2])


def _caught(name):
    r = caught(name)
    return collections.Counter(), r


def _job(job):
    import time
    t = time.time()
    label, f, args = job
    k, ex = globals()[f](*args)
    return label, k, ex, time.time() - t


def run(jobs, workers=None):
    """[(label, function, arguments)] -> the results as they come: (label, Counter, examples, seconds). NEXCLASH_WORKERS: processes, 3 if not set"""
    import multiprocessing
    import os
    n = workers or int(os.environ.get('NEXCLASH_WORKERS') or 3)         # not-address: processes
    if n < 2 or 'fork' not in multiprocessing.get_all_start_methods():
        yield from map(_job, jobs)
        return
    with multiprocessing.get_context('fork' if 'fork' in multiprocessing.get_all_start_methods() else 'spawn').Pool(n, maxtasksperchild=1) as pool:
        yield from pool.imap_unordered(_job, jobs)


def jobs(builds, rzx, frames, quick=None, faults=True):
    """What a run of the verify does. Every build over the whole recording but two, whose lines the others have"""
    HAVE['rzx'] = rzx
    whole = [k for k in builds if k not in ('fix, music', 'figures, music')]
    out = []
    for k in builds:
        starts_ = range(0, quick or frames, PART) if k in whole else (0,)
        for s in starts_:
            last = s + PART >= (quick or frames)
            out.append(('recording: ' + k, '_recording', (k, rzx, s, None if last else s + PART, quick if last and not s else None)))
        for name in ('menu',) if quick else SCENES:
            out.append(('scenes: ' + k, '_scene', (k, name)))
    if faults and not quick:
        out += [('fault: ' + n, '_caught', (n,)) for n, (k, _s, _p) in FAULTS.items() if k in builds]
    return out


def unit_tests(builds, quick=None):
    """More jobs: what neither a recording nor a scene comes to. The hooks entered at another speed, which each has to give back; the start with the
    pack missing or damaged; the player of the tunes alone"""
    out = []
    for speed in () if quick else (1, 2, 3):
        out += [('speeds: ' + k, '_scene', (k, ANY, 5 + speed, speed)) for k in (builds[0], builds[-1])]
    if 'painted' in builds:
        out.append(('starts: painted', '_starts', ('painted',)))
    if 'fix, music' in builds:
        out += [('music: ' + n, '_sound', (n,)) for n in ('stands', 'tunes')]
    return out
