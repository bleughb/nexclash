"""The Next's tilemap at a moment of a build's run in the simulator, as dots over the 256 x 192 paper: scenery for the look check's "after" picture
(tools/bulkmode.py shown_layer()). Development only.

Read from the Next model's state (st: 'nr', 'nrlog', 'pages'): NextReg 0x6B (on, one byte a cell with the attribute of 0x6C, second palette, text
mode, 512 tiles, over the screen), the map 0x6E and the tiles 0x6F in bank 5 or 7, the scroll 0x2F-0x31, the clip window 0x1B (index: 0x1C bit 3),
the palettes (0x43, 0x40, 0x41, 0x44), the see-through index 0x4C (in text mode the see-through colour 0x14), and the layer order 0x15. A tile that
lies under the screen shows where the screen's own dot is see-through: its colour is that of 0x14, the screen is off (0x68) or clipped (0x1A).
Not drawn, and said so (.why): 80 columns, 512 tiles under the screen, a blended order, stencil mode, ULANext colours over a tile, a Copper list
that moves the tilemap."""
import numpy as np

W, H, WIDE, HIGH, EDGE = 256, 192, 320, 256, 32             # the paper; the tilemap with the border round it
PAGES = {0: (10, 11), 0x80: (14,)}                           # bank 5; bank 7, whose first 8K alone the tilemap reads
REGS = {0x1B, 0x2F, 0x30, 0x31, 0x4C, 0x6B, 0x6C, 0x6E, 0x6F}
SCREEN_FRONT, LAYER2_BACK = (3, 4, 5), (2, 4, 5)             # orders of 0x15 bits 4-2: screen and tilemap before the sprites; Layer 2 behind them


class TileTap:
    """.dots(screen) -> {(x, y): rgb} of the tiles that show, {} for none; .why: the tilemap is on and not drawn, for this reason, else None"""

    def __init__(self, st):
        self.st, self.seen, self.why = st, 0, None
        self.log, self.pal = [], [[(i << 1) | (1 if i & 3 else 0) for i in range(256)] for _ in range(2)]
        self.control = self.index = 0
        self.half, self.clip, self.at = None, {0x1B: [0, 159, 0, 255], 0x1A: [0, 255, 0, 191]}, {0x1B: 0, 0x1A: 0}

    def sync(self):
        log = (self.st or {}).get('nrlog') or []
        for reg, val in log[self.seen:]:
            if reg in (0x43, 0x40):
                self.half = None
                if reg == 0x43:
                    self.control = val
                else:
                    self.index = val
            elif reg in self.clip:
                self.clip[reg][self.at[reg]] = val
                self.at[reg] = (self.at[reg] + 1) & 3
            elif reg == 0x1C:
                for r, bit in ((0x1B, 8), (0x1A, 4)):
                    self.at[r] = 0 if val & bit else self.at[r]
            elif reg in (0x41, 0x44):
                if reg == 0x44 and self.half is None:
                    self.half = val
                    continue
                if self.control & 0x30 == 0x30:              # not-address: 3 and 7 are the tilemap's palettes
                    self.pal[self.control >> 6 & 1][self.index] = (val << 1) | (1 if val & 3 else 0) if reg == 0x41 else (self.half << 1) | (val & 1)
                self.half = None
                if not self.control & 0x80:
                    self.index = (self.index + 1) & 0xFF
        self.seen = len(log)

    def on(self):
        return bool(self.st and self.st['nr'].get(0x6B, 0) & 0x80)

    def _unread(self, copper):
        nr = self.st['nr']
        mode, order = nr[0x6B], nr.get(0x15, 0) >> 2 & 7
        return ('80 columns' if mode & 0x40 else 'a blended layer order (NR 0x15 = 0x%02X)' % nr[0x15] if order > 5 else
                'stencil mode' if nr.get(0x68, 0) & 1 else '512 tiles under the screen' if mode & 3 == 2 else
                'a Copper list writes its registers' if REGS & set(copper) else None)

    def dots(self, screen, copper=()):
        """screen: the 6912 bytes on show; copper: the registers a running Copper list writes"""
        self.why = None
        if not self.on():
            return {}
        self.sync()
        self.why = self._unread(copper)
        if self.why:
            return {}
        nr = self.st['nr']
        mode, text = nr[0x6B], nr[0x6B] & 8
        x0, x1, y0, y1 = self.clip[0x1B]
        sx, sy = np.arange(W) + EDGE, np.arange(H) + EDGE
        inside = ((sy >= y0) & (sy <= y1))[:, None] & ((sx >= 2 * x0) & (sx <= 2 * x1 + 1))[None, :]
        x = ((sx + (nr.get(0x2F, 0) & 3) * 256 + nr.get(0x30, 0)) % WIDE)[None, :]
        y = ((sy + nr.get(0x31, 0)) % HIGH)[:, None]
        pages, cell = self.st.get('pages') or {}, y // 8 * 40 + x // 8

        def bank(reg, start):
            v = nr.get(reg, start)
            got = np.frombuffer(b''.join(bytes(pages.get(p) or bytes(8192)) for p in PAGES[v & 0x80]), np.uint8)
            return lambda at: got[((v & 0x3F) * 256 + at) % len(got)].astype(np.int32)
        there, tiles = bank(0x6E, 0x2C), bank(0x6F, 0x0C)
        if mode & 0x20:                                      # one byte a cell
            tile, attr = there(cell), np.full((H, W), nr.get(0x6C, 0), np.int32)
        else:
            tile, attr = there(cell * 2), there(cell * 2 + 1)
        tile = tile + ((attr & 1) << 8 if mode & 2 else 0)
        i, j = np.broadcast_to(x % 8, (H, W)), np.broadcast_to(y % 8, (H, W))
        if text:                                             # one bit a dot, seven bits of colour, no turning
            index = (attr & 0xFE) | tiles(tile * 8 + j) >> (7 - i) & 1
        else:                                                # as a sprite: turned = lines and columns change places, the X mirror inverted
            turn = attr & 2 != 0
            i, j = np.where((attr & 8 != 0) != turn, 7 - i, i), np.where(attr & 4 != 0, 7 - j, j)
            i, j = np.where(turn, j, i), np.where(turn, i, j)
            index = tiles(tile * 32 + j * 4 + i // 2) >> np.where(i & 1, 0, 4) & 15
            inside = inside & (index != nr.get(0x4C, 15) & 15)
            index = (attr & 0xF0) | index
        colour = np.array(self.pal[mode >> 4 & 1], np.int32)[index]
        if text:
            inside = inside & (colour >> 1 != nr.get(0x14, 0xE3))
        under = np.zeros((H, W), bool) if mode & 1 else attr & 1 != 0
        if (inside & under).any():
            clear = self._clear(screen)
            if clear is None:
                self.why = 'tiles under a screen in ULANext colours'
                return {}
            inside = inside & (~under | clear)
        ys, xs = np.nonzero(inside)
        c = colour[ys, xs]
        rgb = [(v * 255 // 7).tolist() for v in (c >> 6, c >> 3 & 7, c & 7)]
        return dict(zip(zip(xs.tolist(), ys.tolist()), zip(*rgb)))

    def _clear(self, screen):
        """Where the screen's own dot is see-through, or None: its colours are not read"""
        from . import setupcheck
        nr = self.st['nr']
        control, see = nr.get(0x43, 0), nr.get(0x14, setupcheck.SEE)
        if nr.get(0x68, 0) & 0x80:
            return np.ones((H, W), bool)
        if control & 1:
            return None
        written = setupcheck.Palette(self.st.get('nrlog') or []).written[control >> 1 & 1]
        gone = np.array([written.get(e, setupcheck.FOUND[e]) == see for e in range(32)])
        scr = np.frombuffer(bytes(screen), np.uint8)
        lines = np.array([(y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 for y in range(H)])
        ink = np.unpackbits(scr[lines[:, None] + np.arange(32)[None, :]], axis=1) != 0
        attr = scr[6144:6912].reshape(24, 32).repeat(8, 0).repeat(8, 1)
        x0, x1, y0, y1 = self.clip[0x1A]
        out = gone[(attr >> 3 & 8) + np.where(ink, attr & 7, 16 + (attr >> 3 & 7))]
        out[:y0], out[y1 + 1:], out[:, :x0], out[:, x1 + 1:] = True, True, True, True
        return out


def selfcheck():
    """Made-up tilemaps, each fact a dot at its place. -> failures"""
    bad, white, red = [], (255, 255, 255), (255, 0, 0)

    def want(ok, text):
        if not ok:
            bad.append('tilelayer: ' + text)
    page = bytearray(8192)
    page[2 * (4 * 40 + 4)] = 1                               # the paper's first cell: tile 1, colours 1
    page[2 * (4 * 40 + 4) + 1] = 0x10
    page[4096 + 32] = 0x20                                   # tile 1: its first dot alone, colour 2
    tone = [(0x43, 0x30), (0x40, 0x12), (0x41, 0xFF), (0x40, 0x22), (0x44, 0xE0), (0x44, 0)]
    regs = {0x6B: 0x81, 0x6E: 0x80, 0x6F: 0x90, 0x4C: 0}
    blank, solid = bytes(6144) + bytes([0x38]) * 768, bytes([255]) * 6144 + bytes([0x38]) * 768

    def got(nr=(), put=(), log=(), screen=blank, pages=None, copper=()):
        p = bytearray(page)
        for a, v in dict(put).items():
            p[a] = v
        t = TileTap({'nr': {**regs, **dict(nr)}, 'nrlog': tone + list(log), 'pages': pages or {14: p}})
        return t.dots(screen, copper), t.why
    at, first = 2 * (4 * 40 + 4), {(0, 0): white}
    for what, a, dots in (
            ('a dot over the screen', {}, first),
            ('the tilemap is off', dict(nr={0x6B: 1}), {}),
            ('nine-bit colours', dict(put={at + 1: 0x20}), {(0, 0): red}),
            ('mirrored left to right', dict(put={at + 1: 0x18}), {(7, 0): white}),
            ('mirrored top to bottom', dict(put={at + 1: 0x14}), {(0, 7): white}),
            ('turned: 90 degrees clockwise', dict(put={at + 1: 0x12}), {(7, 0): white}),
            ('turned, its fourth dot down the right side', dict(put={at + 1: 0x12, 4096 + 32: 0, 4096 + 33: 0x02}), {(7, 3): white}),
            ('scrolled by three dots', dict(nr={0x30: 317 & 255, 0x2F: 1, 0x31: 254}), {(3, 2): white}),
            ('another see-through index', dict(nr={0x4C: 2}), 'all'),
            ('one byte a cell, the attribute of 0x6C', dict(nr={0x6B: 0xA1, 0x6C: 0x20}, put={at: 0, 4 * 40 + 4: 1}), {(0, 0): red}),
            ('cut by the clip window, its index set back first', dict(log=[(0x1B, 9), (0x1C, 8), (0x1B, 17), (0x1B, 159),
                                                                                (0x1B, 0), (0x1B, 255)]), {}),
            ('inside the clip window', dict(log=[(0x1C, 8), (0x1B, 16), (0x1B, 16), (0x1B, 32), (0x1B, 32)]), first),
            ('text mode, 512 tiles', dict(nr={0x6B: 0x8B}, put={at: 0, at + 1: 0x13, 4096 + 256 * 8: 0x80},
                                          log=[(0x43, 0x30), (0x40, 0x13), (0x41, 0xFF), (0x40, 0), (0x41, 0xE3), (0x40, 0x12), (0x41, 0xE3)]),
             first),
            ('the second palette', dict(nr={0x6B: 0x91}, log=[(0x43, 0x70), (0x40, 0x12), (0x41, 0xE0)]), {(0, 0): (255, 0, 0)}),
            ('under the screen: its paper hides it', dict(nr={0x6B: 0x80}, put={at + 1: 0x11}), {}),
            ('under the screen, forced over it', dict(put={at + 1: 0x11}), first),
            ('under a see-through paper', dict(nr={0x6B: 0x80}, put={at + 1: 0x11}, log=[(0x43, 0), (0x40, 23), (0x41, 0xE3)]), first),
            ('under ink on a see-through paper', dict(nr={0x6B: 0x80}, put={at + 1: 0x11}, screen=solid,
                                                      log=[(0x43, 0), (0x40, 23), (0x41, 0xE3)]), {}),
            ('under a screen that is off', dict(nr={0x6B: 0x80, 0x68: 0x80}, put={at + 1: 0x11}), first)):
        d, why = got(**a)
        d = {p: c for p, c in d.items() if c != (0, 0, 0)} if dots == first and 'text' in what else d
        want(why is None and (len(d) > 40000 if dots == 'all' else d == dots), '%s: %s %r' % (what, sorted(d.items())[:3], why))
    b5 = {10: page[:4096] + bytes(4096), 11: page[4096:] + bytes(4096)}
    want(got(nr={0x6E: 0, 0x6F: 0x20}, pages=b5)[0] == first, 'map and tiles in bank 5')
    for what, a in (('80 columns', dict(nr={0x6B: 0xC1})), ('512 tiles', dict(nr={0x6B: 0x82})), ('blended', dict(nr={0x15: 0x19})),
                    ('stencil', dict(nr={0x68: 1})), ('Copper', dict(copper=(0x30,))),
                    ('ULANext', dict(nr={0x6B: 0x80, 0x43: 1}, put={at + 1: 0x11}))):
        d, why = got(**a)
        want(not d and what in (why or ''), 'what is not drawn is not said, %s: %d dots, %r' % (what, len(d), why))
    return bad
