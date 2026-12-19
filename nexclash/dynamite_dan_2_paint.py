"""Dynamite Dan II 1.1 Enhanced colours: Dan's painted poses (games/dynamite_dan_2.md "Version 1.1").

The owner's approved painting (keys 'dd2-composed-and-source-v1') keys Dan by his composed picture: the 96-byte window
the plot draws (3 columns x 32 rows, column-major) as 24 x 32 pixels trimmed to its ink; the pose's id is 'D' +
sha256('WxH:hex')[:16] (rows packed MSB first, padded right), a key is id:RR.B (row in hex, byte), bit 0 the leftmost
pixel. The composer (34158) fills 0x6500-0x669F with four copies of 104 bytes (the walk frames) from five flag bits;
the mirror (32485) turns one state into another. Running it for every combination gives 12 states, 48 poses: every
pose on the sheet. Per state s and copy c the build makes a pen plane (4 pattern bytes a copy byte, pixels 2m and
2m + 1 of the byte in pattern byte m, as the 1.0 tables) and the Fletcher sums of its windows (row offsets 0-8)
by which the hook finds the live window. Pen 1 is 1.0's bright cyan (an unpainted pixel, or a window no state has)."""
import hashlib
import itertools

# The first game's sheet palette (nexclash/dynamite_dan.py PALETTE, its Enhanced set): the series keeps its colours.
PALETTE = [0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF,
           0xF5, 0xCD, 0x88, 0xF0, 0x92, 0x2A, 0x90, 0xD4, 0xBB, 0x56]
DEFAULT = 13                    # an unpainted Dan pixel: bright cyan, 1.0's colour (pen 1)
KEYS = 'dd2-composed-and-source-v1'
START_MD5 = 'f2e0362acd3fc5df433c4de7c80ece22'      # the start snapshot the painting's layout names as its input
COMPOSER, MIRROR = 34158, 32485
BUF, COPY, COPIES = 0x6500, 104, 4
OFFSETS = tuple(range(9))       # the window's row offset in its copy (32519: 8 - C; the game uses the even ones)
NS_AT, HT, PT = 0x048A, 0x0800, 0x0D00              # hook page: state count, window sums, plane table
PLANE = 4 * COPY                # 416 bytes a pose
PLANE_PAGES = (26, 27, 28)      # banks 13 and 14, mapped at 0xE000 (MMU slot 7) during the upload
PER_PAGE = 8192 // PLANE
SCRATCH_IX = 0x5E10             # composer flags while building (never touched in the recording)


def compose_states(read):
    """The composer run for every combination of the flag bits it reads ((IX+0) bit 0, (IX+1) bits 4, 6, 7,
    (IX+19) bit 2) on the game's memory (read(a) -> byte) -> the distinct 416-byte buffers, in a fixed order."""
    from skoolkit.simulator import Simulator
    base = [read(a) for a in range(65536)]
    out = []
    for flip, b4, b6, b7, s2 in itertools.product(range(2), repeat=5):
        mem = list(base)
        mem[SCRATCH_IX], mem[SCRATCH_IX + 1], mem[SCRATCH_IX + 0x13] = flip, b4 << 4 | b6 << 6 | b7 << 7, s2 << 2
        mem[0x5D00] = mem[0x5D01] = 0
        sim = Simulator(mem, {})
        R = sim.registers
        R[24], R[12], R[8], R[9] = COMPOSER, 0x5D00, SCRATCH_IX >> 8, SCRATCH_IX & 255
        n = 0
        while R[24]:
            sim.opcodes[mem[R[24]]]()
            n += 1
            if n > 200000:
                raise ValueError('the composer did not return')
        buf = bytes(mem[BUF:BUF + COPIES * COPY])
        if buf not in out:
            out.append(buf)
    return out


def picture(window):
    """96 window bytes -> the set of ink pixels (x, y), x 0-23, y 0-31."""
    return {(8 * (j // 32) + b, j % 32) for j, v in enumerate(window[:96]) for b in range(8) if v & (0x80 >> b)}


def pose(window):
    """-> (id, x0, y0) of the window's trimmed picture, or None for an empty window."""
    px = picture(window)
    if not px:
        return None
    x0, y0 = min(x for x, _ in px), min(y for _, y in px)
    w, h = max(x for x, _ in px) - x0 + 1, max(y for _, y in px) - y0 + 1
    rows = bytearray()
    for y in range(h):
        for byte in range((w + 7) // 8):
            rows.append(sum(0x80 >> b for b in range(8) if (x0 + 8 * byte + b, y0 + y) in px))
    key = '%dx%d:%s' % (w, h, rows.hex())
    return 'D' + hashlib.sha256(key.encode()).hexdigest()[:16], x0, y0


def colour(cmap, ident, x0, y0, x, y):
    """The sheet index of window pixel (x, y) of pose ident: painted, DEFAULT when unpainted, 0 painted transparent."""
    from .coloursheet import state
    st = state(cmap, '%s:%02X.%d' % (ident, y - y0, (x - x0) // 8), (x - x0) % 8)
    return DEFAULT if st == 'D' else 0 if st == 'T' else st[1]


def fletcher(window):
    s1 = s2 = 0
    for v in window[:96]:
        s1 = (s1 + v) & 255
        s2 = (s2 + s1) & 255
    return s1, s2


def identity(read):
    """docs/COLOURS.md "Identity": the painting's (its layout names the start snapshot) when the composer makes this
    release's poses; else the composed buffers' MD5, which no painting of this game carries."""
    md5 = hashlib.md5(b''.join(compose_states(read))).hexdigest()
    inputs = {'snapshot_md5': START_MD5} if md5 == COMPOSED_MD5 else {'composed_md5': md5}
    return {'schema': 1, 'game': 'dynamite_dan_2', 'engine': 'dynamite_dan_2', 'keys': KEYS, 'inputs': inputs,
            'geometry': None}


COMPOSED_MD5 = '1c5c904e9ac16fdada0081229ada9cfd'     # the start snapshot's 12 composed buffers


class Enhanced:
    """The Enhanced data for a colour map: pens, palette, the pen planes, the hook page's tables."""

    def __init__(self, read, cmap, states=None):
        self.states = states or compose_states(read)
        if len(self.states) > 16:
            raise ValueError('%d composed states: the window table holds 16' % len(self.states))
        cmap = {k: v for k, v in (cmap or {}).items() if k != 'palette'}
        used = set()
        self.idx = {}           # (s, c) -> {(x, y): sheet index} of the copy's ink (window offset 0)
        self.ids = {}
        for s, buf in enumerate(self.states):
            for c in range(COPIES):
                cp = buf[COPY * c:COPY * (c + 1)]
                if any(cp[96:]) or any(cp[32 * col + r] for col in range(3) for r in range(8)):
                    raise ValueError('state %d copy %d has ink outside rows 8-31' % (s, c))
                ident, x0, y0 = pose(cp)
                self.ids[s, c] = ident
                m = {(x, y): colour(cmap, ident, x0, y0, x, y) for x, y in picture(cp)}
                self.idx[s, c] = m
                used |= set(m.values())
        for v in used:
            if not 0 <= v < len(PALETTE):
                raise ValueError('colour index %d is not on the sheet palette' % v)
        others = sorted(used - {0, DEFAULT}, key=lambda v: (PALETTE[v], v))
        if len(others) > 14:
            raise ValueError('Dan uses %d colours besides bright cyan: a 4-bit sprite holds 14' % len(others))
        self.pen = {0: 0, DEFAULT: 1}
        for i, v in enumerate(others):
            self.pen[v] = 2 + i
        self.palette = [0] * 16
        for v, p in self.pen.items():
            if p:
                self.palette[p] = PALETTE[v]
        self.planes = {}
        for (s, c), m in self.idx.items():
            pl = bytearray(PLANE)
            for (x, y), v in m.items():
                j = 32 * (x // 8) + y
                bit = x % 8
                pl[4 * j + bit // 2] |= self.pen[v] << (4 if bit % 2 == 0 else 0)
            self.planes[s, c] = bytes(pl)

    def slot(self, s, c):
        """-> (page, address at 0xE000) of pose (s, c)'s plane."""
        n = s * COPIES + c
        return PLANE_PAGES[n // PER_PAGE], 0xE000 + PLANE * (n % PER_PAGE)

    def pages(self):
        out = {p: bytearray(8192) for p in PLANE_PAGES}
        for (s, c), pl in self.planes.items():
            p, a = self.slot(s, c)
            out[p][a - 0xE000:a - 0xE000 + PLANE] = pl
        return {p: bytes(v) for p, v in out.items()}

    def banks(self):
        pg = self.pages()
        return {13: pg[26] + pg[27], 14: pg[28] + bytes(8192)}

    def page_data(self, tables):
        """The hook page: the 1.0 tables (the upload when no state has the window), the state count, the window
        sums by copy and offset, the planes' pages and addresses."""
        d = bytearray(8192)
        d[:len(tables)] = tables
        d[NS_AT] = len(self.states)
        for c, k in itertools.product(range(COPIES), OFFSETS):
            seen = {}
            for s, buf in enumerate(self.states):
                f = fletcher(buf[COPY * c + k:COPY * c + k + 96])
                if f in seen:
                    raise ValueError('copy %d offset %d: states %d and %d have the same window sum' % (c, k, seen[f], s))
                seen[f] = s
                a = HT + 32 * (9 * c + k) + 2 * s
                d[a:a + 2] = bytes(f)
        for s, c in itertools.product(range(len(self.states)), range(COPIES)):
            p, a = self.slot(s, c)
            d[PT + 16 * s + 4 * c:PT + 16 * s + 4 * c + 3] = bytes((p, a & 255, a >> 8))
        return bytes(d)

    def setup(self, code, pal_at):
        """The Enhanced setup with this palette: pens 1-15 in its NEXTREG 0x41 operands (pal_at: offset of 'pal')."""
        out = bytearray(code)
        for i in range(15):
            if out[pal_at + 4 * i:pal_at + 4 * i + 3] != b'\xED\x91\x41':
                raise ValueError('the Enhanced setup has no palette write at pen %d' % (i + 1))
            out[pal_at + 4 * i + 3] = self.palette[i + 1]
        return bytes(out)


def expected(cmap, window, x_off, y_off, ink):
    """The painting's colour for each of a plot's visible ink pixels -> {(x, y): 8-bit colour, or None when painted
    transparent}. window: the 96 bytes the plot drew from; (x_off, y_off): the window's top left on the screen."""
    p = pose(window)
    out = {}
    for x, y in ink:
        v = colour(cmap, p[0], p[1], p[2], x - x_off, y - y_off) if p else DEFAULT
        out[x, y] = PALETTE[v] if v else None
    return out


def sheet_checks(png, layout_path, hole_rule=((375, 101),)):
    """The owner's rules on a painted sheet (the layout's pixel codes: 0 see-through, 1 ink, 2 black detail):
    paint outside a figure (on its see-through pixels; hole_rule: holes the read-back keeps see-through as he asked),
    bright white on a figure's edge (a white ring), and each figure's black share inside its outline (black details
    plus ink painted black, over ink plus black details). -> (lines, faults)."""
    from PIL import Image
    from .coloursheet import load_layout
    lay = load_layout(layout_path)
    pal = [tuple(c) for c in lay['palette']]
    img = Image.open(png).convert('RGB')
    field = (150, 150, 175)
    outside, kept, ring, black = [], [], [], {}
    for comp in lay['composites']:
        part = comp['parts'][0]
        v = part['pixels']
        code = {}
        for i in range(0, len(v), 6):
            code[v[i], v[i + 1]] = v[i + 4]
        n_in = n_black = 0
        for (x, y), cd in code.items():
            rgb = img.getpixel((comp['x'] + x, comp['y'] + y))
            if cd == 0:
                if rgb != (100, 100, 100) and rgb != field:
                    (kept if (comp['x'] + x, comp['y'] + y) in hole_rule else outside).append((comp['label'], x, y))
                continue
            n_in += 1
            if cd == 2 or rgb == (0, 0, 0):
                n_black += 1
            if rgb == (255, 255, 255) and any(code.get((x + dx, y + dy), 0) == 0
                                             for dx, dy in ((0, -1), (-1, 0), (1, 0), (0, 1))):
                ring.append((comp['label'], x, y))
        black[comp['label']] = (comp['group'], n_black, n_in)
    faults = []
    lines = ['figures %d; paint outside a figure: %d%s; holes painted and kept see-through (the owner\'s rule): %s'
             % (len(black), len(outside), (' ' + str(outside[:5])) if outside else '', kept or 'none'),
             'white on a figure\'s edge (a white ring): %d%s' % (len(ring), (' ' + str(ring[:5])) if ring else '')]
    faults += ['paint outside %s' % (o,) for o in outside] + ['white ring %s' % (r,) for r in ring]
    groups = {}
    for lab, (g, b, n) in black.items():
        groups.setdefault(g, []).append((b / n if n else 0.0, lab))
    for g, lst in groups.items():
        lst.sort(reverse=True)
        mostly = [lab for share, lab in lst if share > 0.5]
        lines.append('black share inside the outline, %s (%d figures): highest %s, median %.0f%%, mostly black (over 50%%): %s'
                     % (g, len(lst), ', '.join('%s %.0f%%' % (lab, 100 * sh) for sh, lab in lst[:3]),
                        100 * lst[len(lst) // 2][0], ', '.join(mostly) or 'none'))
        faults += ['%s mostly black inside' % lab for lab in mostly]
    return lines, faults
