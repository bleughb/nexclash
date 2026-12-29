"""Does something small walk across the screen? Read from the pictures, not from how many bytes were written.

The survey's "Moving figures" counts redraws, and a page of text, a scrolling line or a clock redraws too, while a small man who walks for
a few seconds hardly shows. So every STEP frames the shown screen is compared with the last look: the character cells that changed fall into
groups; a group no larger than a figure that turns up again beside its last place, look after look, until it has come TRAVEL cells from
where it started is a WALKER. Typed text is one row high, a counter stays where it is, a scroll or a new picture changes too much at once.
Limits: a pointer or a cursor block moved about the screen is a walker too; a figure held in the middle of a scrolling view is none.
"""
STEP = 4                    # frames between two looks
LOST = 4                    # looks a group may stay away (it stands still) before its track ends
NEAR = 3.0                  # cells a group moves at most between two looks
TRAVEL = 5.0                # cells from its first place
STEPS = 5                   # looks in which it moved
SMALL = (2, 40)             # cells of a group: under it a dot, over it a view
VIEW = 200                  # changed cells of a look over which the view moved (a scroll, a new picture)


def groups(cells):
    """[(x, y, cells, rows)] of the touching groups in a set of (row, column)."""
    left, out = set(cells), []
    while left:
        todo, part = [left.pop()], []
        while todo:
            r, c = todo.pop()
            part.append((r, c))
            for q in ((r + i, c + j) for i in (-1, 0, 1) for j in (-1, 0, 1)):
                if q in left:
                    left.remove(q)
                    todo.append(q)
        rows = {r for r, _ in part}
        out.append((sum(c for _, c in part) / len(part), sum(r for r, _ in part) / len(part), len(part), len(rows)))
    return out


class Tracker:
    """simrun hooks: on_sim, on_frame. Also look(screen bytes) by hand."""

    def __init__(self):
        self.sim, self.last, self.n, self.looks, self.view, self.live, self.tracks, self.walks, self.seconds = None, None, 0, 0, 0, 0, [], 0, set()

    def on_sim(self, sim):
        self.sim, self.last, self.tracks = sim, None, []

    def on_frame(self, n):
        self.n += 1
        if self.n % STEP:
            return
        m = self.sim.memory
        banks = getattr(m, 'banks', None)
        self.look(bytes(banks[7 if getattr(m, 'o7ffd', 0) & 8 else 5][:6144]) if banks and banks[5] is not None else
                  bytes(m.m[0x4000:0x5800] if hasattr(m, 'm') else m[0x4000:0x5800]))

    def look(self, now):
        was, self.last = self.last, now
        if was is None:
            return
        self.looks += 1
        cells = set()
        if now != was:
            for r in range(0, 6144, 32):
                if now[r:r + 32] != was[r:r + 32]:
                    row = (r >> 11) * 8 + (r >> 5 & 7)
                    cells.update((row, c) for c in range(32) if now[r + c] != was[r + c])
        k = self.looks
        if len(cells) > VIEW:
            self.view += 1
            self.tracks = []
            return
        self.live += bool(cells)
        free = [g for g in groups(cells) if SMALL[0] <= g[2] <= SMALL[1] and g[3] > 1]
        for t in self.tracks:                              # [first x, y, last x, y, last look, moves, counted]
            near = min(free, key=lambda g: abs(g[0] - t[2]) + abs(g[1] - t[3]), default=None)
            if near is None or max(abs(near[0] - t[2]), abs(near[1] - t[3])) > NEAR:
                continue
            free.remove(near)
            t[5] += abs(near[0] - t[2]) + abs(near[1] - t[3]) >= .2
            t[2], t[3], t[4] = near[0], near[1], k
            if t[5] >= STEPS and max(abs(t[2] - t[0]), abs(t[3] - t[1])) >= TRAVEL:
                self.walks += not t[6]
                t[6] = True
            if t[6]:
                self.seconds.add(k * STEP // 50)
        self.tracks = [t for t in self.tracks if k - t[4] <= LOST] + [[x, y, x, y, k, 0, False] for x, y, _, _ in free]

    def numbers(self):
        n = max(1, self.looks)
        return {'walks': self.walks, 'walk_seconds': len(self.seconds), 'seconds': self.looks * STEP // 50, 'view_share': round(self.view / n, 3),
                'changing_share': round((self.live + self.view) / n, 3)}
