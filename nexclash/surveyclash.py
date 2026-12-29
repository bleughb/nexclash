"""A measured colour-clash number for the survey (a WARNING for the person deciding, never a decision).

One tracker rides along the survey's replay and watches the screen writes (bank 7 too). Per 8x8 cell it keeps the
ink (and bright) of the attribute shown, and for each of the cell's 8 pixel rows the ink that was shown when the row's
set pixels were drawn and which routine drew them. A CLASH CELL is a cell that holds set pixels drawn under an ink
other than the one its attribute shows now, by a routine other than the one that rewrote the attribute: the game
repainted a cell that still holds something drawn in a different colour (a figure over scenery: one attribute, two
things that want two inks). A routine that rewrites the attribute of pixels it drew itself is not a clash (it moves
whole cells with their own attribute). Counted once per displayed frame (the cells in that state when the frame ends).
Numbers: frames_pct (frames with any clash cell), mean_cells and worst_cells per frame, distinct_cells ever.
Word (NONE / SLIGHT / CLEAR) from `word()`; the thresholds are calibrated on the gate verdicts and converted games
(see the pull request that added this), not guessed. Limits: a game that draws and recolours through ONE routine
(a compositor copying a buffer with its colours) reads low; a figure drawn in the scenery's own ink reads zero.
Game-independent; no game's dependency (docs/records): changing it re-verifies nothing.
"""

THRESH = {'none_pct': 0.5, 'none_standing': 5.0, 'clear_pct': 1.0}      # see word(); set by calibration (PR text)


class Tracker:
    """Hooks for simrun (on_sim, on_write, on_frame). `pt` = the survey's PlotTracker (shadow call stack, shown bank).
    Two readings from the same writes. EVENT (the headline numbers): an attribute rewrite that changes a cell's ink while
    the cell holds pixels another routine drew under another ink. STANDING (a second opinion): the same, but counting only
    pixels whose drawer also set the cell's attribute itself (it asserted its colour), and kept until they are erased."""

    def __init__(self, pt):
        self.pt = pt
        self.ink = bytearray(768)
        self.want = [-1] * 6144                    # per (cell, row): ink shown when its set pixels were drawn, -1 = none
        self.sw = [-1] * 6144                      # the same, -2 where the drawer did not set the attribute itself
        self.who = [None] * 6144                   # per (cell, row): the routine that drew them
        self.awho = [None] * 768                   # per cell: the routine that last rewrote its attribute
        self.px = bytearray(6144)
        self.sclash = set()
        self.frames = self.sframes = self.stotal = 0
        self.ev = self.evframes = self.evtotal = self.evworst = 0
        self.evcells = set()

    def on_sim(self, sim):
        m = sim.memory
        self.ink[:] = bytes(m[0x5800 + i] & 0x47 for i in range(768))
        self.want = [-1] * 6144
        self.sw = [-1] * 6144
        self.who = [None] * 6144
        self.awho = [None] * 768
        self.px = bytearray(6144)
        self.sclash = set()
        for cell in range(768):
            base = 0x4000 + (cell >> 8 << 11) + ((cell >> 5 & 7) << 5) + (cell & 31)
            for r in range(8):
                v = m[base + (r << 8)]
                if v:
                    i = cell * 8 + r
                    self.px[i], self.want[i], self.sw[i] = v, self.ink[cell], -2

    def on_write(self, a, v, pc, mem):
        if a < 0x5B00:
            if a < 0x4000 or not self.pt.normal_shown:
                return
        elif a >= 0xC000 and a < 0xDB00 and getattr(mem, 'o7ffd', 0) & 7 == 7:
            if not getattr(self.pt, 'shadow_shown', True):
                return                             # bank 7 has not been on show: the game's own memory (a sound driver)
            a -= 0x8000
        else:
            return
        st = self.pt.stack
        who = st[-1][0] if st else 'top'
        if a < 0x5800:
            cell = (a >> 11 & 3) << 8 | (a >> 5 & 7) << 5 | a & 31
            i = cell << 3 | a >> 8 & 7
            old = self.px[i]
            self.px[i] = v
            if v:
                if not old or self.who[i] == who:      # over another routine's pixels the first drawer stays the owner
                    ink = self.ink[cell]
                    self.want[i], self.who[i] = ink, who
                    self.sw[i] = ink if self.awho[cell] == who else -2
            else:
                self.want[i] = self.sw[i] = -1
                if cell in self.sclash:
                    ink = self.ink[cell]
                    if not any(w >= 0 and w != ink for w in self.sw[cell << 3:cell << 3 | 8]):
                        self.sclash.discard(cell)
            return
        cell = a - 0x5800
        new = v & 0x47
        if self.ink[cell] == new:
            return
        self.ink[cell] = new
        self.awho[cell] = who
        bad = sbad = False
        want, sw, wh = self.want, self.sw, self.who
        for i in range(cell << 3, cell << 3 | 8):
            w = want[i]
            if w != -1:
                if wh[i] == who:
                    want[i] = new
                    if sw[i] != -1:
                        sw[i] = new
                else:
                    if w != new:
                        bad = True
                    if sw[i] >= 0 and sw[i] != new:
                        sbad = True
        if bad:
            self.ev += 1
            self.evcells.add(cell)
        if sbad:
            self.sclash.add(cell)
        else:
            self.sclash.discard(cell)

    def on_frame(self, n):
        self.frames += 1
        if self.ev:
            self.evframes += 1
            self.evtotal += self.ev
            self.evworst = max(self.evworst, self.ev)
            self.ev = 0
        if self.sclash:
            self.sframes += 1
            self.stotal += len(self.sclash)

    def numbers(self):
        f = self.frames or 1
        return {'frames': self.frames, 'frames_pct': round(100.0 * self.evframes / f, 1),
                'mean_cells': round(self.evtotal / f, 2), 'worst_cells': self.evworst, 'distinct_cells': len(self.evcells),
                'standing_pct': round(100.0 * self.sframes / f, 1), 'standing_mean': round(self.stotal / f, 2)}


def word(nums):
    """NONE / SLIGHT / CLEAR from the numbers (thresholds THRESH)."""
    p = nums['frames_pct']
    if p < THRESH['none_pct'] and nums['standing_pct'] < THRESH['none_standing']:
        return 'NONE'
    return 'CLEAR' if p >= THRESH['clear_pct'] else 'SLIGHT'


def line(nums):
    """The survey.md line: numbers, the word, and what it is (a warning, not a verdict)."""
    return ('- Clash: %s - %.1f%% of %d frames show a cell repainted over pixels drawn in another ink (mean %.2f, worst %d '
            'cells per frame; %d distinct cells). A measure, not a verdict: a compositor that recolours its own pixels '
            'reads low. Low clash never drops a game: any game can be improved, and with little clash the route is '
            '"original pace, smooth view" (games/hard_drivin.md, games/castle_master.md; cards patch.inbetween-views, '
            'patch.substep-updates, patch.figure-glide): name it in the design.' % (word(nums), nums['frames_pct'], nums['frames'], nums['mean_cells'],
                                                    nums['worst_cells'], nums['distinct_cells']))


def selfcheck(cls=None):
    """Made-up frames, no game data (cls: the tracker class, so a planted wrong one can be fed in). -> failures."""
    bad = []

    class Pt:
        normal_shown = True
        stack = []

    class Mem(dict):
        def __getitem__(s, k):
            return s.get(k, 0)

    class Sim:
        memory = Mem()

    def make():
        pt = Pt()
        pt.stack = []
        t = (cls or Tracker)(pt)
        t.on_sim(Sim())
        return pt, t

    def draw(pt, t, who, cell, ink, rows=range(8)):
        pt.stack = [[who]]
        base = 0x4000 + (cell >> 8 << 11) + ((cell >> 5 & 7) << 5) + (cell & 31)
        for r in rows:
            t.on_write(base + (r << 8), 0xFF, 0, None)
        t.on_write(0x5800 + cell, ink, 0, None)

    def frames(t, n):
        for k in range(n):
            t.on_frame(k + 1)
    # 1. scenery in ink 2 by routine A; a figure by routine B repaints the cell (ink 4, 5, 4 ...) each frame: a clash each frame
    pt, t = make()
    draw(pt, t, 'A', 100, 2)
    for k in range(10):
        draw(pt, t, 'B', 100, 4 + k % 2)
        t.on_frame(k + 1)
    n = t.numbers()
    if n['frames_pct'] != 100.0 or n['worst_cells'] != 1 or n['distinct_cells'] != 1 or word(n) != 'CLEAR' or n['standing_pct'] != 100.0:
        bad.append('clash not counted: %s' % n)
    # 2. the same routine draws and recolours its own cells, moving whole cells: never a clash
    pt, t = make()
    for k in range(20):
        draw(pt, t, 'B', 50 + k, 4)
        draw(pt, t, 'B', 50 + k, 5)
        t.on_frame(k + 1)
    n = t.numbers()
    if n['frames_pct'] != 0 or word(n) != 'NONE':
        bad.append('own-cell move counted: %s' % n)
    # 3. monochrome: attribute never changes: zero
    pt, t = make()
    draw(pt, t, 'A', 7, 7)
    pt.stack = [['B']]
    t.on_write(0x4000 + 7, 0x0F, 0, None)
    frames(t, 5)
    if t.numbers()['frames_pct'] != 0:
        bad.append('monochrome counted: %s' % t.numbers())
    # 4. the clash ends when the scenery pixels are erased
    pt, t = make()
    draw(pt, t, 'A', 100, 2, rows=[0])
    draw(pt, t, 'B', 100, 4)
    t.on_frame(1)
    pt.stack = [['A']]
    t.on_write(0x4000 + 100, 0, 0, None)
    t.on_frame(2)
    if t.sframes != 1:
        bad.append('erased clash still counted: %d' % t.sframes)
    # 5. planted wrong case: a clash must NOT read NONE (the word function must see it)
    if (word({'frames_pct': 80.0, 'standing_pct': 0.0}) != 'CLEAR' or word({'frames_pct': 0.0, 'standing_pct': 0.0}) != 'NONE' or
            word({'frames_pct': 0.1, 'standing_pct': 9.0}) != 'SLIGHT'):
        bad.append('word thresholds wrong')
    return bad


def planted():
    """A tracker that never sees a clash and one that sees every repaint: the self-check must fail both. -> failures."""
    class Blind(Tracker):
        def on_frame(self, n):
            self.frames += 1
            self.ev = 0

    class Jumpy(Tracker):                              # ignores who drew what: every attribute change is a clash
        def on_write(self, a, v, pc, mem):
            was = self.ink[a - 0x5800] if 0x5800 <= a < 0x5B00 else None
            Tracker.on_write(self, a, v, pc, mem)
            if was is not None and (v & 0x47) != was:
                self.ev += 1
                self.evcells.add(a - 0x5800)
    return [n for n, c in (('blind', Blind), ('jumpy', Jumpy)) if not selfcheck(c)]
