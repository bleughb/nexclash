"""What the design checker's steps "list" and "hidden" share: the figures the ORIGINAL draws (the design's "draws", their dots by
Design.shape) and whether they stand on the screen the original shows. Positions are screen dots, top left. Nothing here knows a game.
"""
import numpy as np

from .designfile import SCREEN_ROW

FRAMES = 20000                           # of each recording, unless the design's "figure_frames" says other (0: the whole of it)


def window(d):
    """-> (the last frame to replay or None, the words for it)"""
    n = int(d.conf.data.get('figure_frames', FRAMES))
    return (n, 'the first %d frames' % n) if n else (None, 'the whole recording')


class Figure:
    """One figure drawn: its kind, its box on the screen and its dots (ink: the screen's bit; body: the dots that are figure)."""

    def __init__(self, kind, x, y, ink, body):
        self.kind, self.x, self.y = kind, x, y
        self.ink, self.body = np.asarray(ink).astype(bool), np.asarray(body).astype(bool)
        h, w = self.body.shape
        y0, x0, y1, x1 = max(y, 0), max(x, 0), min(y + h, 192), min(x + w, 256)
        self.on = y1 > y0 and x1 > x0
        if self.on:
            self.at = slice(y0, y1), slice(x0, x1)
            cut = slice(y0 - y, y1 - y), slice(x0 - x, x1 - x)
            self.ink, self.body = self.ink[cut], self.body[cut]
            self.lit = self.ink & self.body


def drawn(d, m):
    """-> [((x, y, picture), Figure)] of the draws at the address the machine stands at"""
    out = []
    for q in d.conf.draw_at.get(m.reg('pc'), ()):
        if not q.when(m):
            continue
        a = q.picture(m)
        got = d.conf.shape(m, a)
        if got is None:
            continue
        kind, ink, body, dx, dy = got
        if q.mirror(m):
            ink, body = np.asarray(ink)[:, ::-1], np.asarray(body)[:, ::-1]
        x, y = q.x(m) + dx, q.y(m) + dy
        f = Figure(kind, x, y, ink, body)
        if f.on:
            out.append(((x, y, a), f))
    return out


class Screen:
    """The screen shown now: its bits, and where ink and paper differ."""

    def __init__(self, m):
        s = np.array(m.scr())
        at = s[6144:].reshape(24, 32).repeat(8, 0).repeat(8, 1)
        self.bits = np.unpackbits(s[SCREEN_ROW[:, None] + np.arange(32)[None, :]], axis=1).astype(bool)
        self.seen = (at & 7) != (at >> 3 & 7)

    def match(self, f):
        """-> (the part of the figure's dots that the screen has as the figure says, its set dots that show)"""
        bits = self.bits[f.at]
        n = int(f.body.sum())
        return (int(((bits == f.ink) & f.body).sum()) / n if n else 0.0), f.lit & bits & self.seen[f.at]


def shows(f, shown):
    """Enough of a figure's set dots show to speak of it: 8 of them, and a tenth of its body."""
    return int(shown.sum()) >= max(8, int(f.body.sum()) // 10)


def picture(d, m, f):
    """The screen with a box round the figure."""
    from PIL import ImageDraw
    im = d.img(np.array(m.scr()))
    ImageDraw.Draw(im).rectangle((f.x - 1, f.y - 1, f.x + f.body.shape[1], f.y + f.body.shape[0]), outline=(255, 0, 255))
    return im
