"""Smooth scrolling, shared (asm/lib/glide.asm; use: docs/ENGINE_TEMPLATES.md): the check. A game's coarse scroll steps are shown as a glide of
a pixel or so a frame that a Copper list times. Here: the Copper, run instruction by instruction over as many frames as its list has;
the Reckoner, which works out by itself where the view and the hero must stand in every frame shown; the comparison of the two; planted
faults; the library's own test (selfcheck: selftest.py --tools) on asm/lib/glide_selftest.asm.

What a game is, it says in a View; nothing here knows a game. Its Screen derives from Copper (sprites, patterns, pages of its own), its
port model sends the registers it sees to Copper.port and reads NextReg 0x7F from Copper.shown_frames. At each event it calls follow()
before and after, tells the Reckoner the lists sent (sent) and the steps made (steps), and cut() at a new place.
"""
import collections
import copy
import math
import os

from . import hooklib, hwaddr, z80n

COUNTED = 12                            # frames counted after a step (asm GL_KMAX)
WAIT_UNIT = 4                           # T of 3.5 MHz in one step of a WAIT's place: 8 pixels
# What a game tells of itself. step: pixels a step; glide: its frames (GL_NMIN); edge, hero_max, hero_swing: as in the asm; frame, line: T of a
# frame, of a line; window: the view (left, top, right, bottom), pixels, right and bottom left out; hero_at(figs, peek): twice his place on
# the screen or None; is_hero(figure); x: where a figure's tuple holds its place across, at rest. The library's options: unit: 2 with GL_HALF
# (half pixels), nr68: the other bits of NextReg 0x68; own(figure): true if it goes its own way (GL_OWN), own_max: GL_FAR
View = collections.namedtuple('View', 'step glide edge hero_max hero_swing frame line window hero_at is_hero x unit nr68 own own_max',
                              defaults=(1, 0, None, 0))


def s8(v):
    return v - 256 if v > 127 else v


class Copper:
    """The Copper and what it writes, kept between a game's events. samples: what each frame shows from the view's first line on (only
    while a Reckoner, rk, follows). c: counts; a key that ends in '!' is a failure."""

    def __init__(self, view, clip=(0, 255, 0, 191), pal=None):
        self.v = view
        self.attrs = [[0] * 5 for _ in range(128)]
        self.cop, self.cadr, self.mode, self.done = bytearray(2048), 0, 0, 0
        self.pc, self.t, self.halted, self.spr, self.ula, self.l2 = 0, 0.0, True, 0, 0, 0
        self.samples, self.sampled, self.moved, self.lists, self.applied, self.number, self.rk = [], None, [], 0, 0, {}, None
        self.layer, self.clip, self.clip_n, self.sel, self.pal, self.half = 0, list(clip), 0, 0, dict(pal or {}), 0
        self.c = collections.Counter()

    def picture(self):
        """Layer 2's own bytes for a sample, or None: nothing to compare."""
        return None

    def end(self):
        """This screen with the list at its end, when all is at rest: what the comparisons with the original see."""
        e = copy.copy(self)
        e.attrs, e.clip, e.pal, e.c = [list(a) for a in self.attrs], list(self.clip), dict(self.pal), collections.Counter()
        while e.mode == 1 and not e.halted:
            e._do()
        if e.ula or e.half:
            self.c['the view does not come to rest!'] += 1
        return e

    @property
    def scroll(self):
        return self.end().l2

    def _do(self):
        r, v = self.cop[self.pc], self.cop[self.pc + 1]
        if (r, v) == (255, 255):
            self.halted = True
            return
        self.pc += 2
        if r & 0x80:
            return
        if r == 0x34:
            self.spr = v
        elif 0x35 <= r <= 0x39:
            self.attrs[self.spr][r - 0x35] = v
        elif 0x75 <= r <= 0x79:
            self.attrs[self.spr][r - 0x75] = v
            self.spr = (self.spr + 1) & 127
        elif r == 0x7F:
            self.done = v
            self.applied = self.number.get(v, self.applied)
        elif r == 0x40:
            self.sel = v
        elif r == 0x41:
            self.pal[self.sel] = v
        elif r == 0x1C:
            self.clip_n = 0 if v & 2 else self.clip_n
        elif r == 0x19:
            self.clip[self.clip_n] = v
            self.clip_n = (self.clip_n + 1) & 3
        elif r == 0x26:
            self.ula = v
        elif r == 0x68 and self.v.unit == 2:
            self.half = v >> 2 & 1
            if v & ~4 != self.v.nr68:
                self.c['NextReg 68 loses its other bits!'] += 1
        elif r == 0x16:
            self.l2 = v
        elif r:
            self.c['the Copper moves to NextReg %02X!' % r] += 1

    def _due(self):
        """When the next instruction runs: WAIT line, place / 8."""
        r, v = self.cop[self.pc], self.cop[self.pc + 1]
        if not r & 0x80 or (r, v) == (255, 255):
            return self.t
        line, h = (r & 1) << 8 | v, (r >> 1 & 63) * WAIT_UNIT
        frame = self.t // self.v.frame * self.v.frame
        first, last = frame + line * self.v.line + h, frame + (line + 1) * self.v.line
        return self.t if first <= self.t < last else first if self.t < first else first + self.v.frame

    def _look(self, until):
        """The frames that began to show the view up to a time."""
        top = self.v.window[1] * self.v.line
        n = (until - top) // self.v.frame
        while self.sampled is not None and self.sampled < n:
            self.sampled += 1
            if self.rk:
                self.samples.append(dict(t=self.sampled * self.v.frame + top, ula=s8(-self.ula & 255) - (self.half and 0.5), l2=self.l2, attrs=[list(a) for a in self.attrs],
                                         clip=list(self.clip), pal=dict(self.pal), applied=self.applied,
                                         ring=self.picture() if self.layer and self.ula and self.sampled % self.rk.every == 0 else None))
        if self.sampled is None:
            self.sampled = n

    def run(self, now):
        """The Copper up to now."""
        while self.mode == 1 and not self.halted:
            due = self._due()
            if due > now:
                break
            self._look(due)
            self.t = max(self.t, due)
            self._do()
        self._look(now)
        self.t = max(self.t, now)

    def start(self, now):
        """The CPU starts the Copper at the list's first word."""
        self.pc, self.t, self.halted = 0, now, False
        k = [q for q in range(0, 2046, 2) if self.cop[q] == 0x7F][:1]
        self.lists += bool(k and any(self.cop[q] == 0x34 for q in range(0, k[0], 2)))      # a list with the sprites in it
        if k:
            self.number[self.cop[k[0] + 1]] = self.lists
        self.c['lists shown'] += 1
        for bad in list_faults(self.cop):
            self.c[bad] += 1

    def port(self, reg, v, now):
        """A NextReg write of the CPU, now: a call that gives the time."""
        if reg == 0x61:
            self.cadr = self.cadr & 0x700 | v
        elif reg == 0x62:
            self.run(now())
            was, self.mode, self.cadr = self.mode, v >> 6, self.cadr & 0xFF | (v & 7) << 8
            if self.mode == 1 and was != 1:
                self.start(now())
            elif self.mode not in (0, 1):
                self.c['the Copper in another mode!'] += 1
        elif reg == 0x63:
            self.run(now())
            self.cop[self.cadr] = v
            self.cadr = (self.cadr + 1) & 2047
        elif reg == 0x69:
            self.layer = v & 0x80
        elif reg == 0x16:
            self.run(now())
            self.l2 = v
            self.moved.append((now(), v))
        elif reg == 0x26:
            self.run(now())
            self.ula = v
        elif reg == 0x1C:
            self.clip_n = 0 if v & 2 else self.clip_n
        elif reg == 0x19:
            self.clip[self.clip_n] = v
            self.clip_n = (self.clip_n + 1) & 3

    def shown_frames(self, now):
        """NextReg 0x7F, read by the CPU."""
        self.run(now)
        return self.done


def list_faults(cop):
    """What is wrong with a list as it is started, whole or a first part: at its HALT the view must stand at rest. Else a second part that
    comes too late finds the Copper halted with the view, and a panel below it, out of place. -> problems"""
    ula = 0
    for q in range(0, len(cop), 2):
        r, v = cop[q], cop[q + 1]
        if (r, v) == (255, 255):
            return ['a list ends in HALT with the view out of its place!'] if ula else []
        ula = v if r == 0x26 else ula & 255 | (v & 4) << 8 if r == 0x68 else ula
    return ['a list without a HALT!']


class Reckoner:
    """Where the view and the hero must be, frame by frame, from the steps and the figures the game drew; smooth False (the player's option):
    always at rest. back: Layer 2 at rest with the column that left beside it (beside). steps: (time, Layer 2's scroll at rest, the number of the
    first list after it, back, way in pixels, + = the picture goes left, figures before, after, peek), added by the game."""

    def __init__(self, view, smooth=True, every=6):
        self.v, self.smooth, self.every, self.grounds, self.back = view, smooth, every, {}, None
        self.view = self.hero = self.was_v = self.was_h = 0
        self.ways, self.was_own, self.own_moves = {}, {}, False
        self.n, self.k, self.figs, self.steps, self.rest, self.made, self.n_glide = view.glide, COUNTED, {0: {}}, [], 0, 0, 0

    def way(self, old, new, peek):
        """What the hero moved on the screen; None: a jump of another kind, or no hero."""
        a, b = self.v.hero_at(old, peek), self.v.hero_at(new, peek)
        if a is None or b is None or abs(a - b) > 2 * self.v.hero_max:
            return None
        s = (a - b) // 2 if self.v.unit == 1 else (a - b) / 2
        return 0 if -self.v.hero_swing <= s <= self.v.hero_swing else s

    def step(self, to, old, new, peek):
        slow = self.v.glide < self.k < COUNTED
        self.n, self.k = self.k if slow else self.v.glide, 0
        self.view = max(-self.v.edge, min(self.v.edge, to + self.was_v))
        w = self.way(old, new, peek)
        self.hero = self.view if w is None else w + self.was_h
        if self.v.own:                          # over the scenery: his way on the screen less the view's
            was, self.ways, lim = self.was_own, {}, 2 * self.v.own_max
            for a, f in new.items():
                w = old[a][self.v.x] - f[self.v.x] - to if a in old and self.v.own(f) else None
                if w is not None:               # further: a jump, he goes with the view
                    self.ways[a] = max(-lim, min(lim, w + was.get(a, 0))) if abs(w) <= self.v.own_max else 0
        if not self.smooth:
            self.view, self.hero, self.ways = 0, 0, {}

    def cut(self):
        self.view = self.hero = self.was_v = self.was_h = 0
        self.ways, self.was_own = {}, {}
        self.k = COUNTED

    def frame(self):
        """The next frame: (view, hero), exact."""
        self.k = min(self.k + 1, COUNTED)
        left = max(self.n - self.k, 0) / self.n
        v, h = self.view * left, self.hero * left
        u, share = self.v.unit, int(256 * left + 0.5) / 256         # rounded as the asm must: a half (4.5 of 5 at frame 1 of 10) hangs on the share's own rounding

        def near(way):
            q = int(abs(way) * share * u + 0.5) * (1 if way > 0 else -1)
            return q / u if u > 1 else q
        self.was_v, self.was_h, self.was_own = near(self.view), near(self.hero), {a: near(w) for a, w in self.ways.items()}
        self.own_moves = any(self.was_own.values())
        return v, h

    def sent(self, n, figs, ground=None):
        """List n is on its way: its figures (what differs by list, e.g. a colour: ground)."""
        for d, v in ((self.figs, figs), (self.grounds, ground)):
            for a in [a for a in d if a <= n - 4]:
                del d[a]
            if v is not None:
                d[n] = v

    def moved(self, figs, ula):
        """The figures of a list, at rest, where this frame must show them."""
        x, whole = self.v.x, math.floor         # a sprite stands on whole pixels: a half one rounds down
        return {a: f[:x] + (f[x] + whole(self.was_h if self.v.is_hero(f) else ula + self.was_own.get(a, 0)),) + f[x + 1:] for a, f in figs.items()}


def beside(view, old, new, left):
    """Layer 2 at rest after a step, 192 x 256, with the 8 pixels that left the view beside it. left: the picture went left."""
    o, (x0, _, x1, _) = new.copy(), view.window
    o[:, x0 - 8:x0] = old[:, x0:x0 + 8] if left else 0
    o[:, x1:x1 + 8] = 0 if left else old[:, x1 - 8:x1]
    return o


def kept(o, p, before, left, rows, cols):
    """The column that left (cols: the view's first and last, rows: a range) is in the column outside, colours too; then the two columns
    outside are given back to the comparison of original o and build p. -> bytes that differ"""
    bad = 0
    out = cols[0] - 1, cols[1] + 1
    for r in rows:
        for a in [hwaddr.SCREEN | (r & 24) << 8 | k << 8 | (r & 7) << 5 for k in range(8)] + [hwaddr.ATTR + 32 * r]:
            bad += p[a + out[not left]] != before[a + cols[not left]]
            for c in out:
                p[a + c] = o[a + c]
    return bad


def follow(scr, cutting, info, unlike, ready=None, ring_view=None, also=None):
    """The frames shown since the last event against the reckoning. cutting: a new place is being painted, Layer 2 is in between. The game's
    side: unlike(sample, figures where they must be) -> differing pixels or figures; ready(sample): the figures may be compared;
    ring_view(ring, scroll) -> 192 x 256, what Layer 2 shows of a sample's bytes; also(sample) -> failures of its own. -> failures"""
    import numpy as np
    bad, rk, (x0, y0, x1, y1) = [], scr.rk, scr.v.window
    for s in scr.samples:
        while rk.steps and rk.steps[0][0] <= s['t']:
            rk.rest, rk.made, rk.back = rk.steps[0][1:4]
            rk.step(*rk.steps.pop(0)[4:])
        v, h = rk.frame()
        ula, l2, applied = s['ula'], s['l2'], s['applied']
        info['frames shown'] += 1
        info['frames of a glide'] += bool(v or h)
        if abs(ula - v) > 0.51 / scr.v.unit:    # whole pixels, or halves
            bad.append(('shown: the view is not in its place', ula, round(v, 2)))
        if scr.layer and not cutting:
            if s8((rk.rest - l2) & 255) != math.floor(ula):
                bad.append(('shown: Layer 2 is not with the view', s8((rk.rest - l2) & 255), ula))
            if s['ring'] and rk.back is not None:
                want = np.zeros((192, 256), np.uint8)
                want[y0:y1, x0:x1] = np.roll(rk.back, math.floor(ula), 1)[y0:y1, x0:x1]
                got = ring_view(s['ring'], l2)
                info['gliding views of Layer 2 compared'] += 1
                info['colour pixels in them'] += int((want > 0).sum())
                if (got != want).any():
                    bad.append(('shown: the gliding Layer 2 is another picture', int((got != want).sum()), (rk.k, ula)))
        if also:
            bad += also(s)
        if applied < rk.made and rk.k == 1:
            info['figures a frame after the view'] += 1
        elif (v or h or rk.own_moves) and applied in rk.figs and (ready is None or ready(s)):
            rk.n_glide += 1
            if rk.n_glide % rk.every == 0:
                info['gliding pictures compared'] += 1
                n = unlike(s, rk.moved(rk.figs[applied], ula))
                if n:
                    bad.append(('shown: the gliding figures are not in their places', n, (rk.k, rk.was_v, rk.was_h)))
    scr.samples.clear()
    return bad


# Planted faults in the library's code: symbol, the first such bytes after it, what replaces them. Only a run over whole frames sees them.
FAULTS = {
    'the view on the wrong side': ('gl_band', b'\xED\x44', b'\0\0'),                  # NEG
    'Layer 2 left behind': ('gl_band', b'\x84\xDD', b'\0\xDD'),                       # ADD A,H
    'the hero goes with the view': ('gl_whose', b'\x48', b'\0'),                      # LD C,B
    'one frame, then rest': ('gl_tail', b'\xFE\x0C\x30', b'\xFE\x0C\x18'),            # CP GL_KMAX, JR NC
    'bit 8 of X left out': ('gl_sprites', b'\xE6\1\xB6', b'\xE6\0\xB6'),
    'what was left forgotten': ('gl_step', b'\x81\xB7', b'\x79\xB7')}                 # ADD A,C
OWN_FAULTS = {                          # and those of the library's own test
    'the wrong sign in one way only': ('gl_rem', b'\xC8\xED\x44\xC9', b'\xC8\0\0\xC9'),        # RET Z, NEG
    'a glide that does not end at 0': ('gl_share', b'\x20\0', b'\x20\x20'),                    # the share of the last frame, N = 8
    'the first part ends in HALT alone': ('gl_tail', b'\xDD\x36\0\xD0\xDD\x23\xDD\x36\0\xB7', b'\xDD\x36\0\xFF\xDD\x23\xDD\x36\0\xFF')}


OPTION_FAULTS = {                       # in the options' code: a game that uses one plants these too (GL_HALF: the first two, GL_OWN: the others)
    'a wrong half pixel': ('gl_band', b'\xE6\1\x87\x87', b'\xE6\0\x87\x87'),                      # AND 1, twice ADD A,A
    'sprites that count halves as pixels': ('gl_sprites', b'\xCB\x2F', b'\0\0'),                    # SRA A
    'a figure that judders against the scenery': ('gl_own', b'\xED\x52\xED\x34', b'\0\0\xED\x34'),       # SBC HL,DE (the view's step), ADD HL,nn
    'what was left of his own way forgotten': ('gl_own', b'\x78\x86', b'\x78\0'),                  # LD A,B, ADD A,(HL)
    'a figure that is new glides': ('gl_owns', b'\xE6\1\x87', b'\x3E\2\0')}                       # AND 1, ADD A,A: as if in the last list
LIST_FAULTS = {                         # seen only when a list is replaced before it was shown, by a check that knows the pictures
    'a waiting list taken for shown': ('gl_tail', b'\xA1\x4F', b'\0\x4F'),                          # AND C, LD C,A
    'the marks of the list on show given up': ('gl_tail', b'\xE6\5\x5F', b'\xE6\4\x5F')}              # AND 5


def with_fault(code, start, old, new):
    """The code with the first old bytes from start on replaced."""
    i = code.find(old, start)
    if i < 0 or len(old) != len(new):
        raise ValueError('negative control: bytes %s not in the code' % old.hex())
    return bytes(code[:i]) + new + bytes(code[i + len(old):])


# ------------------------------------------------------------------------ does a game fit? One line of its design notes says so

FACTS = {                               # what the line must state -> the words allowed (None: a number, or two, first the usual one: 3-7)
    'axis': ('across', 'down', 'both', 'slanted'),              # the way the view moves
    'step': None, 'frames': None,                               # pixels a step; frames of 50 a second from step to step
    'bands': None,                                              # parts of the view that move at speeds of their own: 1 = all as one
    'edge': ('spare', 'hidden', 'none'),                        # spare: a column beside the view is neither shown nor read; hidden: the
                                                                # step's pixels may be covered at each side; none: neither
    'figures': ('sprites', 'drawn'),                            # drawn: some moving picture stays in the game's own picture
    'ways': ('view', 'own'),                                    # own: figures that walk are to glide too, not only the view and the hero
    'walkers': None, 'sprites': None,                           # the most at once: figures with a way of their own; hardware sprites
    'room': ('yes', 'no')}                                      # 3K in one page the hooks can have in slot 0
LIST_WORDS, FRAME_WORDS = 1024, 9       # the Copper's memory; the words of a frame without its sprites


def fits(line):
    """'- Smooth scrolling facts: axis across; step 4; frames 5; ...' -> (verdict, options, reasons): 'fits the library', 'fits with ...',
    'needs own work: ...' or 'not known: ...'. It judges the facts; that they are true, the design must show."""
    said = dict(p.strip().split(None, 1) for p in line.split(':', 1)[-1].split(';') if len(p.split()) > 1)
    said, lacks, n = {k: v.strip().lower() for k, v in said.items()}, [], {}
    for k, words in FACTS.items():
        v = said.get(k, '?')
        if words is None:
            try:
                n[k] = [int(q) for q in v.split('-')]
            except ValueError:
                lacks.append(k)
        elif v not in words:
            lacks.append(k)
    lacks += sorted(set(said) - set(FACTS))
    if lacks:
        return 'not known: ' + ', '.join(lacks), [], lacks
    step, frames, own = max(n['step']), n['frames'][0], said['ways'] == 'own'
    words = 5 * n['sprites'][0] + (min(max(n['frames']), COUNTED - 1) - 1) * n['sprites'][0] * 5 // 4 + COUNTED * FRAME_WORDS
    no = [why for bad, why in (
        (said['axis'] != 'across', 'the view moves %s, the library only across' % said['axis']),
        (step > 8, 'steps of %d pixels, over 8' % step),
        (not 2 <= frames < COUNTED, 'a step in %d frames, the library has 2 to %d' % (frames, COUNTED - 1)),
        (n['bands'][0] != 1, '%d bands with speeds of their own' % n['bands'][0]),
        (said['edge'] == 'none', 'nothing hides the edge'),
        (said['figures'] == 'drawn', 'a moving picture is not a sprite'),
        (own and n['walkers'][0] > 31, 'over 31 figures with ways of their own'),
        (words > LIST_WORDS, 'the list needs about %d words of %d' % (words, LIST_WORDS)),
        (said['room'] == 'no', 'no page for the list')) if bad]
    if no:
        return 'needs own work: ' + '; '.join(no), [], no
    options = ['GL_HALF'] * any(q % frames for q in n['step']) + ['GL_OWN'] * own
    return 'fits with ' + ' and '.join(options) if options else 'fits the library', options, []


FITS = (                                # made-up lines and what must come out
    ('axis across; step 8; frames 8-11; bands 1; edge spare; figures sprites; ways view; walkers 0; sprites 40; room yes', 'fits the library'),
    ('axis across; step 4; frames 5; bands 1; edge hidden; figures sprites; ways own; walkers 8; sprites 30; room yes', 'fits with GL_HALF and GL_OWN'),
    ('axis across; step 2-4; frames 2; bands 1; edge hidden; figures sprites; ways own; walkers 8; sprites 30; room yes', 'fits with GL_OWN'),
    ('axis both; step 8; frames 4; bands 1; edge spare; figures sprites; ways view; walkers 0; sprites 20; room yes', 'needs own work: the view moves both'),
    ('axis across; step 8; frames 8; bands 3; edge none; figures drawn; ways view; walkers 0; sprites 20; room no', 'needs own work: 3 bands'),
    ('axis across; step 8; frames 11; bands 1; edge spare; figures sprites; ways view; walkers 0; sprites 90; room yes', 'needs own work: the list'),
    ('axis across; step ?; frames 8; bands 1; edge spare; figures sprites; ways view; walkers 0; sprites 20', 'not known: step, room'))


# --------------------------------------------------------------------------------------- the library's own test

HARNESS = os.path.join(hooklib.ROOT, 'asm', 'lib', 'glide_selftest.asm')
ORG, RAM, FIGS = 0x8000, 0xD000, 0xD020         # not-address: the test's code, its variables, its figures (asm V_, FIGS)
T_LINE, T_LINES = 224, 312                      # not-address: 48K
BEHIND = 190                                    # not-address: a line behind the view: where a step belongs
PORT_PATTERN = 0x5B
JUST, LATE = 18, 8                              # not-address: a line just before the view's, and lines that are too many from there


class _Model(hooklib.NextModel):
    def __init__(self, sim, scr):
        self.scr = scr
        super().__init__(sim, 3, t_line=T_LINE, lines=T_LINES)

    def nextreg(self, reg, v):
        self.scr.port(reg, v, self.now)
        super().nextreg(reg, v)

    def read_port(self, regs, port):
        if port == hwaddr.PORT_NEXT_REG_DATA and self.sel == 0x7F:
            return self.scr.shown_frames(self.now())
        return super().read_port(regs, port)

    def write_port(self, regs, port, value, *x):
        if port & 255 == PORT_PATTERN:                          # a picture sent: no sprite of the picture on show may use its slot
            self.scr.run(self.now())
            _, top, _, bottom = self.scr.v.window
            if top <= self.line() < bottom and any(a[3] == 0x80 | self.pidx >> 8 for a in self.scr.attrs):
                self.c['a picture on show was overwritten!'] += 1
        super().write_port(regs, port, value, *x)


class _Screen(Copper):
    slots = b''                                                 # the model's pattern memory

    def _look(self, until):
        n = len(self.samples)
        super()._look(until)
        for s in self.samples[n:]:
            s['slots'] = bytes(self.slots[::256])


def _test_view(step, glide, edge, half=False, own=False):
    return View(step, glide, edge, 12, 2, T_LINE * T_LINES, T_LINE, (8, 24, 248, 184),
                lambda figs, peek: 2 * figs[0][1] if 0 in figs else None, lambda f: f[0] == 1, 1,
                *(2, 8) if half else (1, 0), (lambda f: f[0] > 1) if own else None, 11)      # as in the asm: GL_NR68, GL_FAR


def _on_show(places, window):
    return sorted((x, y) for x, y in places if window[0] - 16 < x < window[2] and window[1] - 16 < y < window[3])


def glide_run(code, syms, way, layer2=True, step=8, glide=8, edge=9, every=(8, 8, 7, 10, 8, 14), steps=18, at=None, late=0, slow=0, smooth=True, figures=12,
              half=False, own=False, slots=False, again=1):
    """A made-up game that scrolls one way (+1: the picture goes left) for some steps; figure 0 is the hero, who walks with or against it.
    every: frames between steps, in turn; at: the line of every step (else behind the view); late: lines the step's list comes too late; slow: lines between the two parts of a list;
    half, own, slots: the library's options, as assembled; again: how often every list is made, so that most are replaced before they are shown.
    -> Counter, keys that end in '!' are failures"""
    from skoolkit.simulator import Simulator
    m = [0] * 65536
    m[ORG:ORG + len(code)] = code
    view, info, bad, stamps = _test_view(step, glide, edge, half, own), collections.Counter(), [], {}
    sim, scr = Simulator(m, {'SP': 0xFF00}), _Screen(view)
    m, nm = sim.memory, _Model(sim, scr)
    z80n.install(sim, nm.nextreg)
    scr.slots = nm.pattern

    def unlike(s, figs):
        seen = [((a[0] | (a[2] & 1) << 8) - 32, a[1] - 32, a[3] & 63) for a in s['attrs'] if a[3] & 0x80]
        if slots:                                               # and each with the picture that its list gave it
            info['pictures compared'] += len(seen)
            info.update(k for k, on in (("another list's picture!", s['slots'][p] != stamps[s['applied']] ^ y + 32) for x, y, p in seen) if on)
        return len(set(_on_show([p[:2] for p in seen], view.window)) ^ set(_on_show([f[1:3] for f in figs.values()], view.window)))

    def to(frame, line):
        nm.real += max(0.0, frame * view.frame + line * T_LINE - nm.now())

    def tell(figs):
        for a, v in ((RAM, 2 * figs[0][1]), (RAM + 2, slow), (RAM + 4, late)):
            m[a], m[a + 1] = v & 255, v >> 8 & 255
        m[RAM + 7] = len(figs)
        for k, (hero, x, y) in enumerate(figs.values()):
            m[FIGS + 4 * k:FIGS + 4 * k + 4] = [int(hero), x + 32 & 255, x + 32 >> 8 & 255, y + 32]

    def make(figs):
        for _ in range(again):
            n = scr.lists
            m[RAM + 8] = stamps[n + 1] = 37 * (n + 1) & 255
            hooklib.call(sim, syms['gt_list'])
            if scr.lists != n + 1:
                info['a list was not sent once (%d)!' % (scr.lists - n)] += 1
            scr.rk.sent(scr.lists, dict(figs))
    # the figures stand 40 pixels apart, some of them outside: they come in and leave at both edges, and cross 256
    figs = {k: (1 if k == 0 else k + 1 if own and k != 6 else 0, 120 if k == 0 else 40 * k - 130, 30 + 11 * k) for k in range(figures)}
    rest = 0
    m[RAM + 6] = rest
    tell(figs)
    hooklib.call(sim, syms['gt_setup'])
    nm.nextreg(0x69, 0x80 if layer2 else 0)
    if not smooth:
        m[syms['gl_on']] = 0
    scr.rk = Reckoner(view, smooth, 1)
    to(2, BEHIND)
    make(figs)
    frame = 5
    for i in range(steps):
        to(frame, BEHIND + 13 * i % 60 if at is None else at)
        scr.run(nm.now())
        bad += follow(scr, False, info, unlike)
        to_ = 0 if own and i % 7 == 5 else way * step           # with ways of their own the view may stand, the figures walk on
        rest = rest + to_ & 255
        m[RAM + 6] = rest
        scr.moved.clear()
        was, walk = dict(figs), (0, 0, to_ // 2, to_, -way * 3, 30)[i % 6]     # pixels he moves on the screen; 30: a jump
        t = nm.now()
        hooklib.call(sim, syms['gt_step'], {hooklib.C: to_ & 255})
        # over the scenery: some stand, some walk with or against the view, one keeps his place on the screen, one jumps
        paces = {k: (0, 2, -3, to_, -5 * way, 0, 0, 5, 40 * (i % 4 == 1), 1)[k % 10] if own else 0 for k in figs}
        figs = {k: (f[0], (f[1] + (walk if f[1] < 150 else -60) if f[0] == 1 else (f[1] - to_ + paces[k] + 160) % 480 - 160), f[2]) for k, f in figs.items()}
        if own and i % 3 == 0:
            figs[5] = (6, 100 + i, 85)                          # he is back, elsewhere: no way from where he was
        tell(figs)
        make(figs)
        scr.rk.steps.append((t, rest, scr.lists, None, to_, was, dict(figs), None))
        if i % 3 == 1:                                          # a list between two steps, at any line: he stands still, one figure is gone
            to(frame + 3, 40 * i % T_LINES)
            scr.run(nm.now())
            bad += follow(scr, False, info, unlike)
            figs = {k: (*f[:1], f[1] + 2 * (own and k == 3), f[2]) for k, f in figs.items() if k != 5}      # one walks between two steps
            tell(figs)
            make(figs)
        frame += every[i % len(every)]
    to(frame + 20, BEHIND)
    scr.run(nm.now())
    bad += follow(scr, False, info, unlike)
    scr.end()
    for b in bad:
        info[b[0] + '!'] += 1
        info.setdefault('first', b)
    info.update({k: v for k, v in list(scr.c.items()) + list(nm.c.items()) if k.endswith('!')})
    return info


def _fails(c):
    return ['%s (%d, %s)' % (k, c[k], c.get('first', '')) for k in c if str(k).endswith('!')]


FOUR = dict(step=4, glide=5, edge=5, every=(5, 5, 6, 4, 5, 9))
ALL = ('GL_LAYER2', 'GT_FOUR', 'GL_HALF', 'GL_OWN=16', 'GT_SLOTS'), dict(FOUR, half=True, own=True, slots=True, again=3)


def selfcheck():
    """-> [(name, failures)]: the library both ways and in several forms against the Reckoner, then the planted faults."""
    out, n = [], collections.Counter()
    forms = {'Layer 2': (('GL_LAYER2',), {}), 'no Layer 2': ((), dict(layer2=False)),
             'steps of 4 in 5 frames': (('GL_LAYER2', 'GT_FOUR'), FOUR),
             'steps of 4 in 3 frames': (('GT_THREE',), dict(layer2=False, step=4, glide=3, edge=6, every=(3, 3, 4, 3, 5))),
             'steps of 4 in 2 frames': (('GT_TWO',), dict(layer2=False, step=4, glide=2, edge=6, every=(2, 2, 3, 2, 4))),
             'half pixels': (('GL_LAYER2', 'GT_FOUR', 'GL_HALF'), dict(FOUR, half=True)),
             'own ways': (('GL_LAYER2', 'GL_OWN=16'), dict(own=True)),
             'pictures, lists replaced': (('GL_LAYER2', 'GT_SLOTS'), dict(slots=True, again=3)),
             'all together': ALL}
    bad = []
    for name, (defs, k) in forms.items():
        code, syms = hooklib.assemble(HARNESS, defs)
        for way in (1, -1):
            for more in ({}, dict(slow=170)) if name == 'Layer 2' else ({},):             # not-address: lines
                c = glide_run(code, syms, way, **k, **more)
                n.update({q: v for q, v in c.items() if isinstance(v, int)})
                bad += ['%s, way %d: %s' % (name, way, q) for q in _fails(c)]
                if not c['gliding pictures compared'] or not c['frames of a glide']:
                    bad.append('%s, way %d: nothing was compared!' % (name, way))
                if k.get('slots') and not c['pictures compared']:
                    bad.append('%s, way %d: no picture was compared!' % (name, way))
    code, syms = hooklib.assemble(HARNESS, ('GL_LAYER2',))
    for defs, k in ((('GL_LAYER2',), {}), ALL):
        c = glide_run(*hooklib.assemble(HARNESS, defs), 1, smooth=False, **k)
        bad += ['option off: ' + q for q in _fails(c)] + (['option off: the view glides!'] if c['frames of a glide'] else [])
    out.append(('glidecheck: smooth scrolling (asm/lib/glide.asm), %d frames both ways against the reckoning, %d of a glide, %d times its sprites; '
                'with and without Layer 2, half pixels, ways of their own, lists replaced, short steps, a late second part, the option off' % (
                    n['frames shown'], n['frames of a glide'], n['gliding pictures compared']), bad))
    view, sprites, layer = ('shown: the view is not in its place!', 'shown: the gliding figures are not in their places!',
                            'shown: Layer 2 is not with the view!')
    halt = 'a list ends in HALT with the view out of its place!'
    want = {'the view on the wrong side': view, 'Layer 2 left behind': layer, 'the hero goes with the view': sprites, 'one frame, then rest': view,
            'bit 8 of X left out': sprites, 'what was left forgotten': view, 'the wrong sign in one way only': view,
            'a glide that does not end at 0': view, 'the first part ends in HALT alone': halt}
    missed, caught = [], []
    for name, (sym, old, new) in {**FAULTS, **OWN_FAULTS}.items():
        broken, k = with_fault(code, syms[sym] - ORG, old, new), dict(slow=170) if 'HALT' in name else {}      # not-address: lines
        got = [glide_run(broken, syms, way, **k) for way in (1, -1)]
        hit = [g[want[name]] for g in got]
        fine = min(hit) == 0 < max(hit) if 'one way' in name else all(hit)       # the view is right in one way: a test of that way alone passes
        if 'HALT' in name:                                      # seen in the picture too, not only in the list
            fine = fine and all(g[view] for g in got)
        (caught if fine else missed).append('%s %r' % (name, hit))
    code, syms = hooklib.assemble(HARNESS, ALL[0])
    picture, over = "another list's picture!", 'a picture on show was overwritten!'
    for name, (sym, old, new) in {**OPTION_FAULTS, **LIST_FAULTS}.items():
        broken = with_fault(code, syms[sym] - ORG, old, new)
        got = [glide_run(broken, syms, way, **ALL[1]) for way in (1, -1)]
        hit = [g[picture] + g[over] if name in LIST_FAULTS else g[view if 'half' in name.split() else sprites] for g in got]
        (caught if all(hit) else missed).append('%s %r' % (name, hit))
    code, syms = hooklib.assemble(HARNESS, ('GL_LAYER2',))
    for way in (1, -1):
        good, c = (glide_run(code, syms, way, at=JUST, late=n_) for n_ in (0, LATE))      # the same lines, in time and too late
        (caught if c[view] and not _fails(good) else missed).append('a list too late for its line, way %d [%d]' % (way, c[view]))
    out.append(('glidecheck negative controls: %d broken builds and late lists caught (%s)' % (len(caught), '; '.join(caught)), ['%s: not caught' % q for q in missed]))
    wrong = ['%s -> %s' % (q, fits(q)[0]) for q, w in FITS if not fits('- Smooth scrolling facts: ' + q)[0].startswith(w)]
    out.append(('glidecheck: %d lines of design facts judged' % len(FITS), wrong))
    return out


if __name__ == '__main__':
    import sys
    if sys.argv[1:2] == ['--fits']:         # --fits "the line"
        sys.exit(print(fits(' '.join(sys.argv[2:]))[0]))
    res = selfcheck()
    for name_, fails in res:
        print('%-4s %s%s' % ('OK' if not fails else 'FAIL', name_, '' if not fails else ' (%s)' % fails))
    sys.exit(any(f for _, f in res))
