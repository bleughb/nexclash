"""Bomb Jack's "Atari ST music" (bomb_jack_music.py, asm/bomb_jack_music.asm), checked beside the original (bomb_jack_painted_check.Run has the
machine): which tune is due at a frame, and which of its frames, is told here from the original's own steps alone; every write to the AY is compared
with the kept trace, turned into the AY's numbers; memory and registers stay the original's. In the game's three waits and on its bonus page the
build has interrupts on, in IM 1, where the original has them off: that, and nothing else, differs there.

The scenes and the broken builds are bomb_jack_painted_scenes', the names with "music" in them, with $NEXCLASH_MUSIC and $NEXCLASH_PAINTINGS."""
import collections

from . import bomb_jack_music as mu

PLACE, LOOPS = 0xFF7F, 8                                # not-address: turns of a wait
G_ROW, H_ROW, BIT = 0xFDFE, 0xBFFE, 0x10                # not-address: the half-rows of G and H, their bit
WAITS = {0xC357: 'place', 0xC45F: 'over', 0xC494: 'over'}
ENDS = {0xC362, 0xC46A, 0xC49F, 0xED0F}
BEGINS = {0xC357, 0xC45F, 0xC494, 0xED02}
MENU, ROM, PLAY, BONUS, QUIT, NEW = 0xE7CD, 0x0038, 0xC38C, 0xED02, 0xC37C, 0xE765
STEPS = frozenset(WAITS) | ENDS | {MENU, ROM, PLAY, BONUS, QUIT, NEW}
# fetches of the original that a jump of the build stands for, beyond the first
FEWER = {PLAY: 2, 0xC35F: 1, 0xC467: 1, 0xC49C: 1, 0xED0B: 2, MENU: 2}
L = 7                                                   # not-address: SkoolKit's place of L


class Tune:
    """The AY as it is to be, from the original's steps"""

    def __init__(self, score):
        self.rows, self.now, self.n, self.wait, self.menu = score.rows, 0, 0, False, False
        self.due, self.c, self.still, self.held = [], collections.Counter(), 0, collections.Counter()
        self.bonus = False

    def start(self, tune, why):
        self.now, self.n = tune, 0
        self.c['tune %d begins: %s' % (tune, why)] += 1

    def silence(self):
        self.now = 0
        self.due += [(8, 0), (9, 0), (10, 0)]

    def step(self, pc, R, m, keys):
        if pc == MENU:
            self.menu = True
        elif pc == ROM:
            if self.menu:
                if self.now not in (mu.OWN, mu.OVER):
                    self.start(mu.OWN, 'a menu')
                self.tick(keys)
        elif pc == PLAY:
            if not self.now:
                self.start(self.place(m), 'play, without its beginning')
            self.tick(keys)
        elif pc in WAITS:
            if R[L] == LOOPS:
                self.start(self.place(m) if WAITS[pc] == 'place' else mu.OVER, WAITS[pc])
                self.wait = True
        elif pc in ENDS:
            self.wait = self.bonus = False
        elif pc == BONUS:
            self.start(mu.OWN, 'bonus')
            self.wait = self.bonus = True
        else:
            self.silence()

    @staticmethod
    def place(m):
        return mu.PLACES[m[PLACE] - 1] if 1 <= m[PLACE] <= 5 else mu.PLACES[0]

    def tick(self, keys):
        """A frame of the tune"""
        self.still = 0
        if not (keys(G_ROW) | keys(H_ROW)) & BIT:
            self.due += [(8, 0), (9, 0), (10, 0)]
            self.c['frames with G and H down'] += 1
            return
        row = self.rows[self.now][self.n]
        self.due += [(k, v) for k, v in enumerate(row[:14]) if k != 13 or v != 255]
        self.c['frames of tune %d' % self.now] += 1
        self.n += 1
        if self.n == mu.ROUND[self.now]:
            self.n = 0
            self.c['a tune goes round'] += 1
            if self.now == mu.OVER:
                self.start(mu.OWN, 'behind GAME OVER')

    def frame(self):
        """At a frame's end: how long a note stands without a frame of music"""
        if self.now:
            self.still += 1
            self.held[self.still] += 1


def pitches(path):
    """The AY's numbers against the trace's own, chip clocks 1.75 MHz (the Next's 28 / 16) and 8.010613 / 4: every tone, noise and
    envelope the nearest the AY has, volumes and mixer as they are, the envelope's shape written where the trace writes it -> (frames, problems)"""
    bad, n = [], 0
    raw, score = mu.load(path), mu.Music(path)
    for k, rows in score.rows.items():
        for f, (y, a) in enumerate(zip(raw[k], rows)):
            n += 1
            pairs = [('tone %d' % c, (y[2 * c + 1] & 15) << 8 | y[2 * c], (a[2 * c + 1] & 15) << 8 | a[2 * c]) for c in range(3) if y[8 + c] & 31]
            pairs += [('noise', y[6] & 31, a[6])] * (y[7] & 0x38 != 0x38) + [('envelope', y[12] << 8 | y[11], a[12] << 8 | a[11])] * any(v & 16 for v in y[8:11])
            for what, p, q in pairs:
                if p and abs(q - p * 1.75 / (8.010613 / 4)) > 0.5001 and q != 1:
                    bad.append((k, f, what, p, q))
            if [v & 31 for v in y[8:11]] != [v & 31 for v in a[8:11]] or (y[7] ^ a[7]) & 63 or y[13] != a[13]:
                bad.append((k, f, 'volumes, mixer or shape'))
    return n, bad


def apart(builds):
    """The line's bytes are the same beside every other line, and no other line changes one of them. builds: [(name, its banks, the same with the
    music)] -> problems"""
    out, first, others = [], None, set()
    for name, x, y in builds:
        d = {(b, k): v for b in y for k, v in enumerate(y[b]) if x[b][k] != v}
        first = first or d
        if d != first:
            out.append('%s: %d bytes are not as beside the first' % (name, sum(1 for k in {*d, *first} if d.get(k) != first.get(k))))
        others |= {(b, k) for b in x for k, v in enumerate(x[b]) if builds[0][1][b][k] != v}
    if others & set(first):
        out.append('%d bytes belong to another line too' % len(others & set(first)))
    return out
