"""Enduro Racer, "Painted scenery": the pages outside the race (title, credits, menu with its two boxes, names and name entry) as paintings, and what each
has to show (games/enduro_racer.md). asm/enduro_racer_pages.asm draws them on the Next.

The paintings: the folder "pages" in $NEXCLASH_PAINTINGS (none: these pages stay the game's own). One dot of the game is a block of 6 x 6 of one colour:
    title.png credits.png menu.png scores.png   256 x 192 dots, 158 colours at most
    box_control.png 144 x 56, box_keys.png 128 x 80, bar.png 176 x 10 (behind the chosen line, (96,150,110) or black outside its slanted ends),
    frame.png 24 x 24 (round the chosen letter; (96,150,110) see-through)
    letters.png 128 x 32: cells of 8 x 8 in the order of SIGNS; four colours, EDGE LIGHT MIDDLE DARK, which stand for the four of a ramp
"""
import os
import struct

KEY, INK = (96, 150, 110), ((0, 0, 36), (255, 255, 219), (255, 182, 36), (219, 73, 0))
SIGNS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.,:;\'"!%()/-#=?'        # as the game writes them: # copyright, = rub out, ? the end sign
SIGN = {**{ord(c): i for i, c in enumerate(SIGNS)}, 0x40: SIGNS.index('%')}      # the game has its per cent sign at @; what is at % is a frame's piece
FRAME = b'[%\\+/])^()*/+&%$'                          # the pieces of the game's own frames
for _c in FRAME:
    SIGN.pop(_c, None)
RAMPS = {                                             # edge, light, middle, dark
    'gold': INK,
    'white': (INK[0], (255, 255, 255), (255, 255, 255), (146, 182, 255)),
    'ice': (INK[0], (255, 255, 255), (146, 219, 255), (73, 146, 255)),
    'green': (INK[0], (219, 255, 219), (109, 255, 109), (36, 182, 73)),
    'cyan': (INK[0], (255, 255, 255), (182, 255, 255), (73, 182, 255)),
    'red': (INK[0], (255, 219, 182), (255, 109, 73), (219, 36, 0)),
    'pink': (INK[0], (255, 255, 219), (255, 182, 182), (255, 73, 146))}
RAMP = {name: 160 + 4 * i for i, name in enumerate(RAMPS)}      # not-address: palette numbers
KIT, FREE = 188, 255                                  # the boxes', the bar's and the frame's own colours, from there on
PAGES = ('title', 'credits', 'menu', 'scores')
W, H = 256, 192
PAGE, ART, ART_PAGES, FRAMES = 8192, 24, 4, 52        # the asm's PG_ART, ART_PAGES, FRAMES
A_BAR, A_LIST, A_SIGNS, A_PAL, T_TITLE = 0x1000, 0x10B0, 0x12B0, 0x1A00, 0x1E00      # not-address: in its page
PIECES = ((0, 0), (0, 1), (0, 2), (1, 0), (1, 2), (2, 0), (2, 1), (2, 2))            # row, column of the frame's cells, as FRAME names the first eight
BOXES = {'box_control': (8, 88), 'box_keys': (12, 104)}         # column, dot row


def load(path, w, h):
    import numpy as np
    from PIL import Image
    a = np.array(Image.open(path).convert('RGB'))
    if a.shape != (6 * h, 6 * w, 3):
        raise ValueError('%s: %d x %d, %d x %d is wanted' % (path, a.shape[1], a.shape[0], 6 * w, 6 * h))
    b = a[::6, ::6]
    if (np.repeat(np.repeat(b, 6, 0), 6, 1) != a).any():
        raise ValueError('%s: a dot is a block of 6 x 6 of one colour' % path)
    return b.astype(int)


class Pages(object):
    """The paintings as numbers of a page's palette, and the palettes"""

    def __init__(self, folder):
        import numpy as np
        self.np, get = np, lambda n, w, h: load(os.path.join(folder, n + '.png'), w, h)
        whole = lambda a: a[..., 0] << 16 | a[..., 1] << 8 | a[..., 2]
        code = lambda c: c[0] << 16 | c[1] << 8 | c[2]
        kit = [(0, 0, 0)] * 256
        for name, r in RAMPS.items():
            kit[RAMP[name]:RAMP[name] + 4] = r
        used = {}

        def paint(a, empty=()):
            """Numbers of the shared colours"""
            v, out = whole(a), np.zeros(a.shape[:2], np.uint8)
            for c in np.unique(v):
                if c in empty:
                    continue
                if c not in used:
                    used[c] = KIT + len(used)
                    if used[c] > FREE:
                        raise ValueError('the boxes, the bar and the frame have too many colours')
                    kit[used[c]] = (int(c) >> 16, int(c) >> 8 & 255, int(c) & 255)
                out[v == c] = used[c]
            return out
        self.boxes = {'box_control': paint(get('box_control', 144, 56)), 'box_keys': paint(get('box_keys', 128, 80))}
        bar = get('bar', 176, 10)
        self.bar = paint(bar, (code(KEY), 0))
        self.frame = paint(get('frame', 24, 24), (code(KEY),))
        v, self.letters = whole(get('letters', 128, 32)), np.zeros((64, 8, 8), np.uint8)
        for i in range(64):
            c = v[i // 16 * 8:i // 16 * 8 + 8, i % 16 * 8:i % 16 * 8 + 8]
            for k, ink in enumerate(INK):
                self.letters[i][c == code(ink)] = k + 1
            if not np.isin(c, [code(KEY)] + [code(k) for k in INK]).all():
                raise ValueError('letters.png: another colour in cell %d' % i)
        blank = [SIGNS[i] for i in range(len(SIGNS)) if not self.letters[i].any()]
        if blank:
            raise ValueError('letters.png: nothing in %s' % ' '.join(blank))
        self.pictures, self.palettes = {}, {}
        for name in PAGES:
            a = whole(get(name, W, H))
            u, i = np.unique(a, return_inverse=True)
            if len(u) > RAMP['gold'] - 1:
                raise ValueError('%s.png: %d colours, %d at most' % (name, len(u), RAMP['gold'] - 1))
            self.pictures[name] = (i.reshape(H, W) + 1).astype(np.uint8)
            pal = list(kit)
            pal[1:1 + len(u)] = [(int(c) >> 16, int(c) >> 8 & 255, int(c) & 255) for c in u]
            self.palettes[name] = pal
        self.colours = len(used)

    def ground(self, box=None):
        """What is behind the letters: the menu with a box open, or a page's picture"""
        out = self.pictures['menu'].copy()
        if box:
            c, y = BOXES[box]
            b = self.boxes[box]
            out[y:y + b.shape[0], 8 * c:8 * c + b.shape[1]] = b
        return out

    def memory(self, zx0):
        """-> (the pages of memory from ART on, the title's six pages). zx0: what packs a stream"""
        from . import enduro_racer_painted as pp
        np, kit = self.np, bytearray(PAGE)
        for i in range(len(SIGNS)):
            kit[64 * i:64 * i + 64] = self.letters[i].tobytes()
        for i, (r, c) in enumerate(PIECES):
            kit[64 * (FRAMES + i):64 * (FRAMES + i) + 64] = self.frame[8 * r:8 * r + 8, 8 * c:8 * c + 8].tobytes()
        for r in range(10):
            kit[A_BAR + 256 * r:A_BAR + 256 * r + 176] = self.bar[r].tobytes()
        for i in range(64):
            kit[A_SIGNS + i] = SIGN.get(32 + i, 0xFE)
        kit[A_SIGNS] = 0xFF
        for i, code in enumerate(FRAME[:8]):
            kit[A_SIGNS + code - 32] = FRAMES + i
        colours = lambda n: b''.join(pp.pair(c) for c in self.palettes[n])
        kit[A_PAL:A_PAL + 1536] = b''.join(colours(n) for n in PAGES[1:])
        raw = [self.pictures[n].tobytes()[i:i + PAGE] for n in PAGES[1:] for i in range(0, W * H, PAGE)]
        keys = self.boxes['box_keys'].tobytes()
        raw += [self.boxes['box_control'].tobytes(), keys[:PAGE], keys[PAGE:]]
        packed = [zx0(b) for b in raw]
        store, room = [bytearray() for _ in range(ART_PAGES - 1)], [PAGE] * (ART_PAGES - 2) + [T_TITLE]
        for i in sorted(range(len(raw)), key=lambda i: -len(packed[i])):         # each whole in one page, the longest first
            free = [(room[p] - len(store[p]), p) for p in range(len(store)) if room[p] - len(store[p]) >= len(packed[i])]
            if not free:
                raise ValueError('the pages\' paintings take more than %d pages packed' % ART_PAGES)
            p = max(free)[1]
            kit[A_LIST + 3 * i:A_LIST + 3 * i + 3] = struct.pack('<BH', ART + 1 + p, 0x8000 + len(store[p]))  # not-address: the page in slot 4
            store[p] += packed[i]
        out = [bytes(kit)] + [bytes(b).ljust(PAGE, b'\0') for b in store]
        out[-1] = out[-1][:T_TITLE] + colours('title')
        self.room = [r - len(b) for r, b in zip(room, store)]
        title = self.pictures['title'].tobytes()
        return out, [title[i:i + PAGE] for i in range(0, len(title), PAGE)]
