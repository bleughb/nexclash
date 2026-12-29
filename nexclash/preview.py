"""`nexclash.py preview GAME.z80 --rzx R [--every N | --at F,F,...] [--plot ADDR ...] [--buffer
ADDR:STRIDE:LINES] -o sheet.png` - what the game draws, for the design round with the user
(PLAYBOOK 3b) and for finding which routine draws which figure.

Renders the ULA screen at the chosen frames (a contact sheet). With --plot (routine entry
addresses, repeatable): every call is followed from its entry until it returns (SP back above the
entry SP) and the bytes it writes are attributed to (entry, caller) - the caller is the first word
on the stack that follows a CALL instruction. Those bytes are coloured per group, on the screen
or, with --buffer, on a linear back buffer (ADDR = first byte, STRIDE = bytes per line, LINES)
drawn next to each screen. Prints the groups: calls, bytes written, x/y ranges of the writes.

The true pixels of a masked figure (ink / opaque / transparent) need the plot run twice on a
cleared and a filled buffer - engine-specific (midres.truth); this command shows the bytes drawn.
Game-independent; extend freely (keep existing report lines; add new ones) and run
`python selftest.py --tools`.
"""
import collections
from .simrun import run
from .ulaimg import PAL, GROUP_COL, screen_img as _screen_img      # shared with an engine's own frame preview: not a dependency on this file

CALLOPS = {0xCD, 0xC4, 0xCC, 0xD4, 0xDC, 0xE4, 0xEC, 0xF4, 0xFC}


def screen_xy(a):
    """ULA pixel address -> (column 0-31, line 0-191)."""
    o = a - 0x4000
    return o & 31, ((o >> 8) & 7) | ((o >> 2) & 0x38) | ((o >> 5) & 0xC0)


class Preview:
    def __init__(self, frames, plots, buffer):
        self.want = set(frames)
        self.plots = set(plots or ())
        self.frame_only = not self.plots
        if self.frame_only:
            self.before = self.on_write = None      # plain contact sheets need only frame boundaries
        self.buffer = buffer                        # (addr, stride, lines) or None
        self.sim = None
        self.frame = 0
        self.stack = []                             # open calls: (entry, caller, sp)
        self.drawn = {}                             # address -> group of the plot that wrote it last
        self.groups = collections.OrderedDict()     # (entry, caller) -> stats
        self.shots = []

    def on_sim(self, sim):
        self.sim = sim

    def _caller(self, sp):
        m = self.sim.memory
        for i in range(8):                          # the return address, or (JP-entered) a deeper one
            w = m[(sp + 2 * i) & 0xFFFF] | m[(sp + 2 * i + 1) & 0xFFFF] << 8
            if w >= 3 and m[w - 3] in CALLOPS:
                return w
        return None

    def before(self, pc):
        R = self.sim.registers
        while self.stack and R[12] > self.stack[-1][2]:
            self.stack.pop()
        if pc in self.plots:
            sp = R[12]
            key = (pc, self._caller(sp))
            g = self.groups.setdefault(key, {'calls': 0, 'bytes': 0, 'x': [999, -1], 'y': [999, -1]})
            g['calls'] += 1
            self.stack.append((pc, key, sp))

    def on_write(self, a, v, pc, mem):
        s = a                                       # the address in the shown screen, as 0x4000 + offset
        o = getattr(mem, 'o7ffd', 0)
        if o & 8:                                   # 7FFD bit 3: bank 7 is shown, written at 0xC000 when paged in
            s = a - 0x8000 if a >= 0xC000 and o & 7 == 7 else 0
        if not self.stack:
            self.drawn.pop(a, None)                 # overwritten by something else (scenery, a clear)
            self.drawn.pop(s, None)
            return
        key = self.stack[-1][1]
        g = self.groups[key]
        if self.buffer and self.buffer[0] <= a < self.buffer[0] + self.buffer[1] * self.buffer[2]:
            y, x = divmod(a - self.buffer[0], self.buffer[1])
            s = a
        elif 0x4000 <= s < 0x5800:
            x, y = screen_xy(s)
        else:
            return
        g['bytes'] += 1
        g['x'] = [min(g['x'][0], x * 8), max(g['x'][1], x * 8 + 7)]
        g['y'] = [min(g['y'][0], y), max(g['y'][1], y)]
        self.drawn[s] = list(self.groups).index(key)

    def on_frame(self, n):
        self.frame = n
        if n in self.want:
            m = self.sim.memory
            buf = None
            if self.buffer:
                a, st, ln = self.buffer
                buf = bytes(m[a + i] for i in range(st * ln))
            if getattr(m, 'o7ffd', 0) & 8:          # the shadow screen is the one shown
                scr = bytes(m.banks[7][:6912])
            else:
                scr = bytes(m[0x4000 + i] for i in range(6912))
            self.shots.append((n, scr, buf, dict(self.drawn)))


def _buffer_img(buf, buffer, drawn):
    from PIL import Image
    a0, st, ln = buffer
    im = Image.new('RGB', (st * 8, ln))
    px = im.load()
    for y in range(ln):
        for cx in range(st):
            v = buf[y * st + cx]
            g = drawn.get(a0 + y * st + cx)
            for i in range(8):
                on = v & (0x80 >> i)
                if g is None:
                    c = (170, 170, 170) if on else (40, 40, 40)
                else:
                    gc = GROUP_COL[g % len(GROUP_COL)]
                    c = gc if on else tuple(k // 4 for k in gc)
                px[cx * 8 + i, y] = c
    return im


NOT_COLOURS = 'NOT GAME COLOURS: what a plot routine drew is tinted per routine and caller.'
AGO = 12                # frames between a moment of screens.png and the screen it is compared with
LATER = 100             # frames after a moment at which the screen is taken again (a picture that was being drawn is done then)
FILLED = 40             # cells empty at the moment and drawn LATER frames on: it was being drawn (a scroll empties as many as it fills)
KEEP = 240              # moments kept at most; over that, every second one goes (so 120-240 stay, spread evenly)


class Moments:
    """Tracker for screens.png: copies of the shown screen (6912 bytes, 128K: the shadow screen when it is shown)
    spread evenly over the frames of a run whose length it need not know, each with the screen AGO frames before."""

    def __init__(self):
        self.n, self.step, self.memory, self.prev, self.kept = 0, AGO, None, None, []
        self.later, self.due = {}, {}               # moment -> the screen LATER frames after it; frame -> its moment

    def on_sim(self, sim):
        self.memory = sim.memory

    def screen(self):
        m = self.memory
        return bytes(m.banks[7][:6912]) if getattr(m, 'o7ffd', 0) & 8 else bytes(m[0x4000:0x5B00])

    def on_frame(self, n):
        self.n = f = self.n + 1                     # own count: n starts again with every recording
        if f in self.due:
            self.later[self.due.pop(f)] = self.screen()
        if not f % self.step and self.prev and self.prev[0] == f - AGO:
            self.kept.append((f, self.screen(), self.prev[1]))
            self.due[f + LATER] = f
            if len(self.kept) >= KEEP:
                self.step *= 2
                self.kept = [q for q in self.kept if not q[0] % self.step]
                self.later = {k: v for k, v in self.later.items() if not k % self.step}
                self.due = {k: v for k, v in self.due.items() if not v % self.step}
        if not (f + AGO) % self.step:
            self.prev = (f, self.screen())


def changed_cells(a, b):
    """The character cells (0-767) whose bytes or attribute differ between two screens."""
    out = set()
    for c in range(768):
        o = ((c >> 8) << 11) | (c & 0xFF)           # the cell's first pixel line
        if a[6144 + c] != b[6144 + c] or a[o:o + 2048:256] != b[o:o + 2048:256]:
            out.add(c)
    return out


def pick_moments(kept, want=4, not_near=(), span=0):
    """Of (frame, screen, screen AGO before): `want` moments of play, unlike each other -> [(frame, screen, changed cells)].
    Play = something small moves on a screen that is not nearly empty, and the panel (lower third) is that of many
    other such moments, so titles and menus drop out. not_near: frames already shown; moments within `span` of one are
    left out while enough remain, and the first pick is then the busiest (not the most ordinary) screen."""
    all_ = [(f, s, changed_cells(s, b), bin(int.from_bytes(s[:6144], 'big')).count('1') / 49152) for f, s, b in kept]
    play = [q for q in all_ if 2 <= len(q[2]) <= 260 and q[3] > .02]
    if len(play) < want:
        play = [q for q in all_ if len(q[2]) >= 2 and q[3] > .01]
    if len(play) < want:
        play = all_
    if not play:
        return []

    def near(q):
        return sum(sum(x == y for x, y in zip(q[1][6656:], p[1][6656:])) > .55 * 256 for p in play)
    like = {q[0]: near(q) for q in play}
    good = [q for q in play if like[q[0]] >= .4 * max(like.values())]
    good = good if len(good) >= want else play
    if not_near:
        far = [q for q in good if all(abs(q[0] - f) > span for f in not_near)]
        good = far if len(far) >= want else good
    pick = [max(good, key=lambda q: min(len(q[2]), 150) if not_near else like[q[0]])]
    rest, unlike = [q for q in good if q is not pick[0]], {}
    while rest and len(pick) < want:
        for q in rest:                              # its distance to the nearest pick so far
            unlike[q[0]] = min(unlike.get(q[0], 768), len(changed_cells(q[1], pick[-1][1])))
        pick.append(max(rest, key=lambda q: unlike[q[0]]))
        rest = [q for q in rest if q is not pick[-1]]
    return [(f, s, c) for f, s, c, _ in sorted(pick, key=lambda q: q[0])]


def filling(scr, later):
    """Was the screen being drawn? Many empty cells of `scr` hold something in `later`, and few the other way round."""
    def empty(s):
        rows = [s[((c >> 8) << 11) | (c & 0xFF):][:2048:256] for c in range(768)]
        return {c for c, r in enumerate(rows) if len(set(r)) == 1}
    a, b = empty(scr), empty(later)
    return len(a - b) >= FILLED and len(b - a) * 3 < len(a - b)


def later_sheet(moments, out, shown):
    """screens_later.png when most of the `shown` moments caught the screen being drawn: the same moments LATER frames on.
    -> the frames shown ([] = not needed, nothing written)."""
    from PIL import Image
    at = {f: s for f, s, _ in moments.kept}
    slow = [f for f in shown if f in at and f in moments.later and filling(at[f], moments.later[f])]
    if len(slow) * 2 <= len(shown):
        return []
    grey = (90, 90, 90)
    sheet = Image.new('RGB', (2 * 516 - 4, ((len(shown) + 1) // 2) * (384 + 26)), grey)
    done = [f for f in shown if f in moments.later]
    for i, f in enumerate(done):
        sheet.paste(_captioned(game_img(moments.later[f]).resize((512, 384), Image.NEAREST), 'frame %d (%d later)' % (f + LATER, LATER), grey),
                    (i % 2 * 516, i // 2 * 410))
    sheet.save(out)
    return [f + LATER for f in done]


def game_img(scr):
    """A screen in its real colours, BRIGHT included."""
    from PIL import Image
    px = bytearray(256 * 192 * 3)
    for y in range(192):
        base = ((y & 0xC0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2)
        for cx in range(32):
            v, at = scr[base + cx], scr[0x1800 + (y >> 3) * 32 + cx]
            ink, paper = (bytes(255 if k and at & 64 else k for k in PAL[c]) for c in (at & 7, (at >> 3) & 7))
            o = (y * 256 + cx * 8) * 3
            px[o:o + 24] = b''.join(ink if v & (0x80 >> i) else paper for i in range(8))
    return Image.frombytes('RGB', (256, 192), bytes(px))


def _captioned(im, text, gap=(20, 20, 20)):
    """`im` with a line of text (twice the built-in font's size) above it."""
    from PIL import Image, ImageDraw
    line = Image.new('RGB', (int(ImageDraw.Draw(im).textlength(text)) + 8, 12), gap)
    ImageDraw.Draw(line).text((4, 0), text, fill=(255, 255, 255))
    line = line.resize((line.width * 2, line.height * 2), Image.NEAREST)
    out = Image.new('RGB', (max(im.width, line.width), im.height + line.height), gap)
    out.paste(line, (0, 0))
    out.paste(im, (0, line.height))
    return out


def screens_sheet(kept, out):
    """screens.png: 4 moments of play at twice the size in the game's colours, at the right of each a small view with
    only the cells that changed in the last AGO frames. -> the frames shown ([] = no moment, nothing written)."""
    from PIL import Image
    pick = pick_moments(kept)
    if not pick:
        return []
    w, h, grey = 512 + 4 + 256, 384 + 26, (90, 90, 90)
    sheet = Image.new('RGB', (2 * w + 12, ((len(pick) + 1) // 2) * h), grey)
    for i, (f, scr, cells) in enumerate(pick):
        im = game_img(scr)
        moved = Image.new('RGB', (256, 192), (70, 70, 70))
        for c in cells:
            box = (c % 32 * 8, c // 32 * 8, c % 32 * 8 + 8, c // 32 * 8 + 8)
            moved.paste(im.crop(box), box)
        tile = Image.new('RGB', (w, 384), grey)
        tile.paste(im.resize((512, 384), Image.NEAREST), (0, 0))
        tile.paste(moved, (516, 0))
        sheet.paste(_captioned(tile, 'frame %d; small: changed in %d frames' % (f, AGO), grey), (i % 2 * (w + 12), i // 2 * h))
    sheet.save(out)
    return [q[0] for q in pick]


def more_sheet(kept, out, shown, span):
    """screens2.png: up to 9 further moments of play (away from the `shown` ones by over `span` frames where there are
    enough), 3 across, at twice the size. -> the frames shown ([] = no moment, nothing written)."""
    from PIL import Image
    pick = pick_moments(kept, 9, shown, span)
    if not pick:
        return []
    grey = (90, 90, 90)
    sheet = Image.new('RGB', (3 * 516 - 4, ((len(pick) + 2) // 3) * (384 + 26)), grey)
    for i, (f, scr, _) in enumerate(pick):
        sheet.paste(_captioned(game_img(scr).resize((512, 384), Image.NEAREST), 'frame %d' % f, grey), (i % 3 * 516, i // 3 * 410))
    sheet.save(out)
    return [q[0] for q in pick]


def preview(z80, rzx=None, out='preview.png', at=None, every=None, plots=None, buffer=None, frames=None,
            keys=None, stop=None, note=''):
    """-> (report text, result dict). Writes the contact sheet to `out` (PNG). With --plot the sheet says on itself
    that its colours are not the game's (`note` is added to that line)."""
    from PIL import Image
    want = list(at or [])
    if not want:
        n = stop or frames or 500
        step = every or max(1, n // 8)
        want = list(range(step, n + 1, step))[:24]
    stop = stop or (max(want) + 1 if rzx else None)
    pv = Preview(want, plots, buffer)
    nfr = run(z80, rzx, pv, frames=frames or max(want) + 1, keys=keys, stop=stop)
    tiles = []
    for n, scr, buf, drawn in pv.shots:
        im = _screen_img(scr, drawn)
        if buf is not None:
            b = _buffer_img(buf, buffer, drawn)
            row = Image.new('RGB', (256 + 8 + b.width, max(192, b.height)), (30, 30, 30))
            row.paste(im, (0, 0))
            row.paste(b, (264, 0))
            im = row
        tiles.append(im)
    lines = ['Source    : %s, %d frames; shots at %s' % (', '.join(rzx) if rzx else 'free run', nfr,
                                                         ', '.join(str(s[0]) for s in pv.shots) or 'none')]
    if tiles:
        cols = 2 if tiles[0].width > 300 else 4
        w, h = tiles[0].width, max(t.height for t in tiles)
        sheet = Image.new('RGB', (cols * (w + 4), ((len(tiles) + cols - 1) // cols) * (h + 4)), (20, 20, 20))
        for i, t in enumerate(tiles):
            sheet.paste(t, ((i % cols) * (w + 4), (i // cols) * (h + 4)))
        if pv.plots:
            sheet = _captioned(sheet, NOT_COLOURS + note)
        sheet.save(out)
        lines.append('Sheet     : %s (%d x %d)' % (out, sheet.width, sheet.height))
    for k, ((entry, caller), g) in enumerate(pv.groups.items()):
        lines.append('Group %-3d : plot %d (0x%04X) from %s: %d calls, %d bytes drawn, x %s, y %s (colour %s)' % (
            k, entry, entry, '%d (0x%04X)' % (caller, caller) if caller is not None else '?', g['calls'], g['bytes'],
            '%d-%d' % tuple(g['x']) if g['bytes'] else '-', '%d-%d' % tuple(g['y']) if g['bytes'] else '-',
            GROUP_COL[k % len(GROUP_COL)]))
    return '\n'.join(lines), {'shots': [s[0] for s in pv.shots], 'groups': {k: dict(v) for k, v in pv.groups.items()}}
