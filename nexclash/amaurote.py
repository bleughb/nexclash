"""Amaurote (Mastertronic 1987, 128K) - engine 'amaurote': figures and sparks as hardware sprites over the game's own clean view.
Facts and decisions: games/amaurote.md; hooks: asm/amaurote_hooks.asm; places: docs/sites/amaurote.json ("register": true; no game
address stands in this module).

The game plots its figures into a buffer of the view, draws the scenery in front of each over it, copies rectangles to the screen
and puts the kept background back. The build leaves out only the plotter's stores: buffer and screen hold the bare scenery.
Every pass the hooks make each figure's four patterns, less what stands in front, and set the sprites.

verify() replays the recording on the original. A model (class Model) follows buffer and screen dot for dot: which dot of the
view belongs to which figure, spark or to the scenery, compared with the original's own screen after every pass. At every patched
place the build's real code runs on a model of the Next from the replay's state: registers, R, memory, SP and interrupts must be
the original's behind it, and after every pass the sprites must show just the dots the model says.
"""
import collections
import hashlib
import json
import os

from . import enginekit, figoutline, hooklib, hwaddr, lookcheck, runchecks, scenerypaint, sitetable, spritecheck, startauto, startpics, visiblecheck

GAME = 'amaurote'
T = sitetable.load(GAME)
S = lambda n: T.site(n if n.startswith('start.') else 'local.' + n)
SIZE = {'plot.entry': 3, 'plot.call': 3, 'erase.figure': 3, 'pass.copy': 3, 'full.begin': 3, 'view.dissolve': 3,     # bytes replaced, where the table holds more
        'view.clear': 3, 'store.reset': 2, 'store.drawn': 1, 'store.turned': 1, 'isr.first': 3, 'isr.end': 3}
PAGE, RAM = hwaddr.BANK_SIZE // 2, hwaddr.BANK_SIZE
PG_HOOK, PG_FRAME, PG_PIC = 24, 25, 26          # not-address: Next pages
KINDS = ('player', 'insect', 'bomb', 'supply')
SPARK = 5                                       # palette rows: a kind's number + 1; sparks 5 (lit) and 6 (dark)
BODY, INSIDE, OUTLINE = 1, 2, 3                 # entries of a row
# 9-bit colours RRRGGGBBB. The view is one ink on black in every district: white, yellow, bright cyan or green (games/amaurote.md)
WHITE, DARK_RED, DARK_MAGENTA, BLACK = 0x1FF, 0x140, 0x145, 0     # not-address: colours
COLOUR = dict(player=WHITE, insect=DARK_RED, bomb=WHITE, supply=DARK_MAGENTA)
SPARK_LIT = WHITE
SPARKS = (128, 224, 248, 254, 62, 14, 2, 1)     # not-address: the eight bytes of dots; set_art compares them with the game's
H, W = 128, 28                                  # the view: lines, bytes
TOP, LEFT = 16, 16                              # its place on the screen, dots
NPICS = 24
JP, CALL = 0xC3, 0xCD                           # not-address: instructions
CALLS = ('erase.figure', 'pass.copy', 'full.begin', 'full.copy', 'view.dissolve', 'view.clear', 'view.fill', 'spark.draw',
         'spark.low', 'spark.side')
FAST = 6.5                                      # 28 MHz over 3.5 with the memory's waits, the slower core's
UNIT = 32                                       # T at 3.5 MHz: the hooks' unit of time
FRONT_T = 216                                   # T of a line of scenery drawn over the buffer
ROW_T = (364, 455)                              # T of a figure's line in the plotter: as drawn, turned round
COSTS = (45, 60, 49, 70, 18, 77, 97, 28, 46)   # c_fig, c_hid, c_blk, c_pass, c_spk, c_un, c_mir, c_front, c_line (asm); fitted to the simulator
COLOURS = 'docs/profiles/amaurote_colours.json'
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(banks=(PG_PIC // 2,), count=4 * NPICS, body=BODY, inside=INSIDE, outline=OUTLINE),
            'note': 'key = KIND:picture:line,byte of the picture as drawn; eight values 1-15, 0 = the default; the picture turned round follows'}
scenery_map = scenerypaint.ula_map


def old(n):
    """The game's bytes a hook or a change replaces at a place (the table holds more where they are few)"""
    b = T.expected('local.' + n)
    return b[:SIZE.get(n, len(b))]


def _np():
    import numpy
    return numpy


def load_profile():
    return enginekit.load_profile(GAME)


def is_amaurote(snap):
    """The unpatched game's bytes at every named site, in a SkoolKit snapshot or a z80tonex one."""
    if getattr(snap, 'machine', None) is None and hasattr(snap, 'banks'):
        from types import SimpleNamespace
        if not getattr(snap, 'is128', False):
            return False
        snap = SimpleNamespace(machine='128K', memory=bytes(RAM) + bytes(snap.banks[5]) + bytes(snap.banks[2])
                               + bytes(snap.banks[snap.port7ffd & 7]), banks=snap.banks)
    return T.accepts(snap)


# ---- pictures ----------------------------------------------------------------------------------------------------------------------
def own_pages(m):
    """A replayed machine -> get(address) with the pictures' bank (0) at 0xC000, whichever bank is paged at that moment: a recording
    may begin while the game has another one there. Only for a verify() without the build's snapshot: a state in the middle of a game
    may also hold an interrupt's return address inside a picture or the frame (the game's handler puts those two bytes back)"""
    v = m.view().copy()
    v[3 * RAM:] = m.mem[:RAM]
    return v.tolist().__getitem__


def entries(get):
    """The game's two tables, place / 3 -> (address, lines)"""
    a = S('pictures')
    return [(get(a + 3 * t) | get(a + 3 * t + 1) << 8, get(a + 3 * t + 2)) for t in range(29)]


def pictures(get):
    """-> [(kind, number in its kind, address, lines)], {place in the tables: picture}"""
    out, where, n = [], {}, collections.Counter()
    for t, (a, h) in enumerate(entries(get)):
        kind = 'player' if t < 8 else 'insect' if t < 24 else 'bomb' if t < 28 else 'supply'
        if t == 7:                              # the machine's eighth entry points at the bombs and is never drawn
            continue
        old = next((i for i, p in enumerate(out) if p[2:] == (a, h)), None)
        if old is None:
            old = len(out)
            out.append((kind, n[kind], a, h))
            n[kind] += 1
        where[t] = old
    return out, where


def dots(get, a, h):
    """A picture -> its ink dots, every dot its mask clears or its ink sets; lines stand from the lowest up, ink and mask in turn"""
    ink, cover = set(), set()
    for r in range(h):
        for c in range(4):
            i, k = get(a + 8 * r + 2 * c), get(a + 8 * r + 2 * c + 1)
            for b in range(8):
                p = 8 * c + b, h - 1 - r
                if i >> 7 - b & 1:
                    ink.add(p)
                if (i | ~k) >> 7 - b & 1:
                    cover.add(p)
    return ink, cover


def picture(get, a, h):
    """-> {(x, y): entry}: the ink the body, black enclosed by it the inside, the rest of what the mask clears the outline"""
    ink, cover = dots(get, a, h)
    body, line = figoutline.trim(ink, cover)
    px = {p: BODY if p in ink else INSIDE for p in body}
    px.update((p, OUTLINE) for p in line & cover)
    px.update((p, OUTLINE) for p in cover - body - line)         # the mask's corner dots: black in the original over whatever stands there
    return px


def packed(px):
    """32 x 32 dots -> four patterns: upper left, upper right, lower left, lower right"""
    return b''.join(bytes(px.get((tx + x, ty + y), 0) << 4 | px.get((tx + x + 1, ty + y), 0) for y in range(16) for x in range(0, 16, 2))
                    for ty in (0, 16) for tx in (0, 16))


def hides(get):
    """PG_FRAME: a set bit hides a figure's dot: the frame of hexagons, and everything outside the view. 192 lines from 32 above
    the view, 40 bytes each, 4 of them left of it."""
    v, m, f = S('frame.data'), [[255] * W for _ in range(H)], [[0] * W for _ in range(H)]

    def lay(y, x, a):
        k, i = get(a), get(a + 1)
        m[y][x] &= k
        f[y][x] = f[y][x] & k | i
    for n in range(16 * W):
        lay(n // W, n % W, v + 2 * n)
        lay(H - 1 - n // W, n % W, v + 2 * n)
    for a, x in ((v + 32 * W, 0), (v + 32 * W + 96, W - 1)):
        for k in range(48):
            lay(16 + k, x, a + 2 * k)
            lay(H - 17 - k, x, a + 2 * k)
    out = bytearray(b'\xff' * (192 * 40))
    for y in range(H):
        for x in range(W):
            out[(y + 32) * 40 + x + 4] = ~m[y][x] & 255 | f[y][x]
    return bytes(out)


def palette():
    rows = [[0] * 16 for _ in range(7)]
    for i, k in enumerate(KINDS):
        rows[i + 1] = [0, COLOUR[k], BLACK, BLACK] + [COLOUR[k]] * 12
    rows[SPARK], rows[SPARK + 1] = [SPARK_LIT] * 16, [BLACK] * 16
    return b''.join(bytes((c >> 1, c & 1)) for r in rows for c in r)


class Patch:
    name = 'Amaurote figures and sparks -> hardware sprites (the plotter keeps and restores, but no longer draws)'
    hook_page_data = b''
    uses_printer_buffer = False
    setup_call = 0xD000                         # not-address: the loader stub's own setup origin
    tail_addr = S('start.tail')

    def __init__(self, prof=None, cmap=None, poke=None, unhook=()):
        """poke: {label or (label, offset): bytes} for a broken build; unhook: places left as the game's."""
        self.prof, self.cmap = prof or load_profile(), cmap or {}
        h = self.prof['hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        parts = {k: (bytearray.fromhex(h[k]), y[o]) for k, o in (('com', 'com'), ('page', 'page'), ('setup', 'setup'))}

        def put(at, data):
            for b, org in parts.values():
                if org <= at < org + len(b):
                    b[at - org:at - org + len(data)] = data
                    return
            raise ValueError('no such place in the hooks')
        for v in range(256):
            put(y['REV'] + v, bytes((int(format(v, '08b')[::-1], 2),)))
            for k in range(4):
                two = v >> 6 - 2 * k & 3
                put(y['EXPAND'] + 256 * k + v, bytes(((0xF0 if two & 2 else 0) | (0x0F if two & 1 else 0),)))
        put(y['PALS'], bytes([1] + [2] * 12 + [4, 3, 1]))       # the game's number of a thing: 0 (255) player, 1-12, 13 supply, 14 bomb
        put(y['COSTS'], bytes(COSTS))
        put(y['colours'], palette())
        put(y['sparks'], b''.join(bytes(((BODY << 4 if self.spark(i) >> 7 - x & 1 else 0) | (BODY if self.spark(i) >> 6 - x & 1 else 0))
                                        for x in range(0, 8, 2)) for i in range(8)))
        self.put = put
        for k, v in (poke or {}).items():
            put(y[k] if isinstance(k, str) else y[k[0]] + k[1], v)
        self.parts = parts
        call = lambda n: bytes((CALL,)) + y['com'].to_bytes(2, 'little') + bytes(len(old(n)) - 3)
        jump = lambda e, n: bytes((JP,)) + y[e].to_bytes(2, 'little') + bytes(n - 3)
        back = [S(n) + 3 & 255 for n in CALLS] + [y['ret_plot'] & 255, y['ret_front'] & 255]
        if len(set(back)) != len(back):
            raise ValueError('two places share the low byte of their return address')
        self.sites = [(S(n), old(n), call(n)) for n in CALLS if n not in unhook]
        self.sites += [(S('plot.entry'), old('plot.entry'), jump('plot_in', 3)),
                       (S('plot.done'), old('plot.done')[:4], jump('plot_out', 4)),
                       (S('front.entry'), old('front.entry'), jump('front_in', 4)),
                       (S('front.done'), old('front.done')[:4], jump('front_out', 4))]
        self.sites = [s for s in self.sites if s[0] not in [S(n) for n in unhook]]
        keep = old('store.drawn')
        self.stores = [(S('store.reset') + 1, old('store.reset')[1:], b'\0'),
                       (S('store.table'), old('store.table'), bytes(20))]
        self.stores += [(S('store.drawn') + 11 * i, keep, b'\0') for i in range(4)]
        self.stores += [(S('store.turned') + 13 * i, keep, b'\0') for i in range(4)]
        if 'store.reset' not in unhook:
            self.sites += self.stores
        self.extra_banks, self.pages = {}, None

    @staticmethod
    def spark(i):
        return SPARKS[i]

    def set_art(self, get):
        """The pages, from the game's own pictures."""
        self.art = get                          # what the pages are made of: the model reads the same
        self.pics, where = pictures(get)
        if len(self.pics) != NPICS:
            raise ValueError('%d pictures' % len(self.pics))
        if bytes(get(S('spark.dots') + i) for i in range(8)) != bytes(SPARKS):
            raise ValueError('other spark dots')
        index = bytearray(b'\xff' * 88)
        for t, p in where.items():
            index[3 * t] = p
        self.put(self.syms['PIDX'], bytes(index))
        tiles = b''
        self.px = {}
        for kind, n, a, h in self.pics:
            px = picture(get, a, h)
            for (x, y), v in list(px.items()):
                new = self.cmap.get((kind, n, y, x // 8))
                if new and new[x % 8]:
                    px[x, y] = new[x % 8]
            self.px['%s:%d' % (kind, n)] = px
            tiles += packed(px)
        self.com, self.setup, page = (bytes(self.parts[k][0]) for k in ('com', 'setup', 'page'))
        self.stub_extra = self.setup
        self.pages = {PG_HOOK: page.ljust(PAGE, b'\0'), PG_FRAME: hides(get).ljust(PAGE, b'\0'),
                      PG_PIC: tiles[:PAGE], PG_PIC + 1: tiles[PAGE:].ljust(PAGE, b'\0')}

    def apply(self, snap):
        if not is_amaurote(snap):
            raise ValueError('Not the supported Amaurote snapshot')
        ram = bytearray(bytes(RAM) + snap.banks[5] + snap.banks[2] + snap.banks[0])
        self.set_art(ram.__getitem__)
        for a, old, new in self.sites:
            if bytes(ram[a:a + len(old)]) != old:
                raise ValueError('unexpected code at %04X' % a)
            ram[a:a + len(new)] = new
        a = self.syms['com']
        ram[a:a + len(self.com)] = self.com
        snap.banks[5], snap.banks[2] = bytes(ram[RAM:2 * RAM]), bytes(ram[2 * RAM:3 * RAM])
        self.extra_banks = {p // 2: self.pages[p] + self.pages[p + 1] for p in (PG_HOOK, PG_PIC)}
        self.start_pictures = startauto.auto(self.figures(), RECOLOUR['roles'], keep=GAME, plain=self.cmap and (lambda: self.unpainted(bytes(ram))))

    def figures(self):
        return {'%s:%d' % (k, n): (2, [4 * i + j if j < 2 or h > 16 else None for j in range(4)]) for i, (k, n, _a, h) in enumerate(self.pics)}

    def unpainted(self, ram):
        """{bank: bytes} of the pictures without the colour map (startauto.py)"""
        p = Patch(self.prof)
        p.set_art(ram.__getitem__)
        return {PG_PIC // 2: p.pages[PG_PIC] + p.pages[PG_PIC + 1]}


# ---- painting (docs/COLOURS.md) ----------------------------------------------------------------------------------------------------
def map_key(k):
    kind, n, at = k.split(':')
    y, b = at.split(',')
    return kind, int(n), int(y), int(b)


def colour_map():
    from . import coloursheet, recolour as rc
    p = rc.build_colours_path(COLOURS)
    p = p if os.path.isabs(p) else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), p)
    return {map_key(k) if isinstance(k, str) else k: v for k, v in coloursheet.load(p).items()} if os.path.isfile(p) else {}


def _peek(have):
    return (bytes(RAM) + bytes(have[5]) + bytes(have[2]) + bytes(have[0])).__getitem__


def nex_peek(nex):
    from . import recolour as rc
    return _peek(rc.banks(nex))


def colour_identity(peek):
    b = hashlib.md5()
    for kind, n, a, h in pictures(peek)[0]:
        b.update(repr((kind, n, h, bytes(peek(a + i) for i in range(8 * h)))).encode())
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'amaurote-dots-1: kind:picture:line,byte', 'inputs': b.hexdigest(),
            'geometry': None}


def _build_of(nex, cmap=None):
    from .recolour import banks
    have, p = banks(nex), Patch(cmap=cmap)
    if PG_HOOK // 2 not in have or PG_PIC // 2 not in have:
        raise ValueError('not an Amaurote sprite build')
    p.set_art(_peek(have))
    if have[PG_HOOK // 2] != p.pages[PG_HOOK] + p.pages[PG_FRAME]:
        raise ValueError('not an Amaurote sprite build of this version')
    return p


def recolour(nex, cmap):
    """This engine's sprite .nex + a colour map -> (new .nex, info): the patterns made again; anything else is refused."""
    from .recolour import splice
    p = _build_of(nex, {map_key(k) if isinstance(k, str) else k: v for k, v in cmap.items()})
    out, changed = splice(nex, {PG_PIC // 2: p.pages[PG_PIC] + p.pages[PG_PIC + 1]})
    return out, {'banks changed': changed, 'map entries': len(cmap)}


def paint_figures(nex):
    """The pictures of a build as their patterns (figpaint)."""
    return _build_of(nex).figures()


# ---- the verifier's model: which dot of the view is whose ----------------------------------------------------------------------------
P = {k: S(k) for k in ('plot.entry', 'plot.done', 'front.done', 'erase.figure', 'pass.copy', 'full.begin', 'full.copy', 'view.dissolve',
                       'view.clear', 'view.fill', 'spark.draw', 'spark.low', 'spark.side', 'pass.begin')}
P.update(frame_done=S('frame.done'), loop=S('loop'), plot=S('plot.figure'), front=S('front.entry'), restored=S('buffer.filled'), copies=S('copies'),
         wide=S('copy.wide'), narrow=S('copy.narrow'), full=S('full.start'), full_go=S('full.go'), full_end=S('full.end'), dissolve=S('dissolve.begin'),
         dissolve_step=S('dissolve.step'), dissolve_end=S('dissolve.end'), pass_end=S('pass.end'), sparks=S('sparks.start'),
         spark_erase=S('spark.erase'), spark_dots=S('spark.lit'), sparks_end=S('sparks.end'), rows=S('plot.rows'))
SPARK_OWNER = 30                                # not-address: above every figure's number
LINE = 4                                        # an outline dot in the model's ink: 1 ink, 0 inside


def _dissolve(c0, H=H, W=W):
    """The dots a step of the dissolve copies."""
    np = _np()
    out, c = np.zeros((H, W), np.uint8), c0
    rl, rr = lambda c: (c << 1 | c >> 7) & 255, lambda c: (c >> 1 | c << 7) & 255
    for o in (0, 1):
        for y in range(H // 2):
            c = rl(c)
            for x in range(0, W, 2):
                c = rl(c)
                out[2 * y + o, x] = c
                c = rr(rr(rr(c)))
                out[2 * y + o, x + 1] = c
    return np.unpackbits(out, axis=1) == 1


class Model:
    """Buffer and screen of the original, every dot with its owner: 0 scenery, 1-15 a figure's place in the pass, SPARK_OWNER."""

    def __init__(self, get, say):
        np = _np()
        self.say = say                              # say(what, dots): a dot the model does not explain
        z = lambda: np.zeros((H, 8 * W), np.uint8)
        self.clean, self.ink, self.own = z(), z(), z()          # the buffer: scenery, figures' dots (0, 1, LINE), whose
        self.s_clean, self.s_ink, self.s_own = z(), z(), z()    # the view on the screen
        self.kind, self.saved, self.place = {}, {}, {}
        self.kinds = {0: None}
        self.over = np.zeros((H, 8 * W), bool)
        self.lit = None                             # the original's own screen at the last comparison
        self.on = self.play = self.dissolving = self.full = False
        self.busy, self.n, self.sparks, self.steps = 0, 0, {}, {}
        self.pics = {}
        for (kind, _n, a, h) in pictures(get)[0]:
            ink, cover = dots(get, a, h)
            px = picture(get, a, h)
            i, c = np.zeros((h, 32), np.uint8), np.zeros((h, 32), bool)
            for x, y in cover:
                c[y, x] = True
                i[y, x] = 1 if (x, y) in ink else LINE if px[x, y] == OUTLINE else 0
            self.pics[a] = kind, i, c
        f = hides(get)
        frame = np.frombuffer(f, np.uint8).reshape(192, 40)[32:32 + H, 4:4 + W]
        self.frame_dots = np.unpackbits(frame, axis=1) == 1
        v = S('frame.data')
        m, ink = np.full((H, W), 255, np.uint8), np.zeros((H, W), np.uint8)
        for at, y, x in ([(v + 2 * n, n // W, n % W) for n in range(16 * W)] + [(v + 2 * n, H - 1 - n // W, n % W) for n in range(16 * W)]
                         + [(a + 2 * k, y, x) for a, x in ((v + 32 * W, 0), (v + 32 * W + 96, W - 1)) for k in range(48) for y in (16 + k, H - 17 - k)]):
            m[y, x] &= get(at)
            ink[y, x] = ink[y, x] & get(at) | get(at + 1)
        self.frame_ink = np.unpackbits(ink, axis=1)
        rows = [((y & 0xC0) << 5) | (y & 7) << 8 | (y & 0x38) << 2 for y in range(TOP, TOP + H)]        # not-address: the screen's lines
        self.rows = np.array(rows)[:, None] + np.arange(2, 2 + W)[None, :]
        self.line = {hwaddr.SCREEN + a: y for y, a in enumerate(rows)}

    def shot(self):
        """What a look needs, for later"""
        from types import SimpleNamespace
        return SimpleNamespace(s_own=self.s_own.copy(), s_ink=self.s_ink.copy(), over=self.over.copy(), kinds=dict(self.kinds), sparks=dict(self.sparks), n=self.n, lit=self.lit)

    def screen(self, m):
        return _np().unpackbits(m.view()[hwaddr.SCREEN:hwaddr.SCREEN + 6144][self.rows], axis=1)          # not-address: bytes of dots

    def buffer(self, m):
        a = S('view.base')
        return _np().unpackbits(m.view()[a:a + H * W].reshape(H, W), axis=1)

    def check(self, m):
        np = _np()
        self.lit = s = self.screen(m)
        z = s != np.where(self.s_own > 0, self.s_ink & 1, self.s_clean)
        if z.any():
            self.say('a dot of the screen the model does not explain', int(z.sum()))
            self.s_clean[z], self.s_own[z] = s[z], 0

    def take(self, m):
        """Another writer (text, map, a new district) may have drawn into the buffer: scenery."""
        np = _np()
        b = self.buffer(m)
        z = b != np.where(self.own > 0, self.ink & 1, self.clean)
        self.over = z & (self.own > 0)              # text laid over the title's machine
        self.clean[z], self.own[z] = b[z], 0

    def lay(self, hl, ink, cover, on, own):
        """Lines from the top; the lowest lands at the buffer's address hl; on: the columns that are stored."""
        np = _np()
        h = len(ink)
        y0, x0 = divmod(hl - S('view.base') + 1024 * W, W)
        y0 -= 1024
        for c in range(4):
            if on[c]:
                x, y1 = (x0 + c) % W, y0 + (x0 + c) // W
                r = np.arange(y1 - h + 1, y1 + 1)
                ok = (r >= 0) & (r < H)
                g = np.ix_(r[ok], range(8 * x, 8 * x + 8))
                s, i = cover[ok, 8 * c:8 * c + 8], ink[ok, 8 * c:8 * c + 8]
                self.own[g] = np.where(s, own, self.own[g])
                if own:
                    self.ink[g] = np.where(s, i, self.ink[g])
                else:
                    self.clean[g] = np.where(s, i, self.clean[g])

    def box(self, hl, h):
        y0, x0 = divmod(hl - S('view.base') + 1024 * W, W)
        y0 -= 1024
        out = []
        for c in range(4):
            x, y = (x0 + c) % W, y0 + (x0 + c) // W
            a, b = max(y - h + 1, 0), min(y + 1, H)
            if a < b:
                g = slice(a, b), slice(8 * x, 8 * x + 8)
                out.append((g, self.clean[g].copy()))
        return out

    def figure(self, m):
        a, lines = m.peekw(m.reg('ix')), m.peek(m.reg('ix') + 2)
        h, skip = m.peek(m.reg('iy')), m.peek(S('plot.skip'))
        if a not in self.pics:
            return self.say('a picture that is in no table', 1)
        _kind, ink, cover = self.pics[a]
        turned = m.peek(S('plot.way')) == S('plot.turned') & 255
        at = [S('store.turned') + 13 * (3 - i) for i in range(4)] if turned else [S('store.drawn') + 11 * i for i in range(4)]
        on = [m.peek(q) == 0x77 for q in at]                    # not-address: LD (HL),A
        ink, cover = ink[lines - skip - h:lines - skip], cover[lines - skip - h:lines - skip]
        if turned:
            ink, cover = ink[:, ::-1], cover[:, ::-1]
        iy = m.reg('iy')
        self.n += 1
        self.kinds[self.n], self.place[iy] = self.who, self.n
        self.saved[iy] = self.box(m.reg('hl'), h)
        self.lay(m.reg('hl'), ink, cover, on, self.n)

    def copy(self, z=slice(None)):
        self.s_clean[z], self.s_own[z], self.s_ink[z] = self.clean[z], self.own[z], self.ink[z]

    def hit(self, pc, m):
        """-> 'pass', 'sparks', 'full', 'dissolved' when the screen is whole again, else None"""
        np = _np()
        if not self.on:
            if not (pc in (P['loop'], P['restored']) or pc == P['plot'] and m.peekw(m.reg('sp')) != S('plot.call') + 3):
                return None
            self.on = True
            self.s_clean[:], self.clean[:] = self.screen(m), self.buffer(m)
        if pc == P['front']:
            sp, h = m.reg('sp'), m.reg('b')
            d = m.view()[sp:sp + 8 * h].reshape(h, 4, 2)[::-1]
            on = [m.peek(P['front'] + 11 + 6 * i) == 0x77 for i in range(4)]         # not-address: LD (HL),A
            ink = np.unpackbits(d[:, :, 0], axis=1)
            self.lay((m.reg('hl') - 4) & 0xFFFF, ink, (np.unpackbits(d[:, :, 1], axis=1) == 0) | (ink == 1), on, 0)    # not-address: 16 bits
        elif pc == P['rows']:
            self.figure(m)
        elif pc == P['plot']:
            sp = m.reg('sp')
            if m.peekw(sp) != S('plot.call') + 3:
                self.own[:], self.n, self.who = 0, 0, 'player'
                self.clean[:] = self.buffer(m)
            else:
                num = m.peek(m.peekw(sp + 2))
                self.who = 'supply' if num == 13 else 'bomb' if num == 14 else 'insect' if 1 <= num <= 12 else 'player'
        elif pc == P['erase.figure']:
            iy = m.reg('iy')
            self.own[self.own == self.place.pop(iy, 99)] = 0
            for g, v in self.saved.pop(iy, ()):
                self.clean[g] = v
            if not self.place:
                self.n = 0
        elif pc in (P['restored'], P['view.clear']):
            self.clean[:], self.own[:], self.n = self.buffer(m) if pc == P['restored'] else 0, 0, 0
            self.saved.clear()
            self.place.clear()
        elif pc == P['frame_done']:
            z = self.frame_dots
            self.own[z], self.clean[z] = 0, self.frame_ink[z]
        elif pc == P['copies']:
            b = self.buffer(m)
            z = b != np.where(self.own > 0, self.ink & 1, self.clean)
            if z.any():
                self.say('a dot of the buffer the model does not explain', int(z.sum()))
                self.clean[z], self.own[z] = b[z], 0
            self.busy = 1
        elif pc in (P['wide'], P['narrow']):
            self.head = m.reg('hl'), m.reg('de'), 5 if pc == P['wide'] else 4
        elif pc in (P['wide'] + 1, P['narrow'] + 1):
            a, d, w = self.head
            h = 2 * m.reg('b')
            if h:
                y, x = divmod(a - S('view.base'), W)
                self.copy((slice(y, y + h), slice(8 * x, 8 * (x + w))))
        elif pc == P['full']:
            self.busy, self.caller = 1, m.peekw(m.reg('sp'))
        elif pc == P['full_go']:
            self.take(m)
            self.copy()
        elif pc == P['full_end']:
            self.play = True
            self.sparks.clear()
            self.check(m)
            self.busy = 0
            return 'full'
        elif pc == P['dissolve']:
            if not self.dissolving:
                self.dissolving, self.busy = True, 1
                self.take(m)
            self.step = m.reg('c')
        elif pc == P['dissolve_step']:
            if self.step not in self.steps:
                self.steps[self.step] = _dissolve(self.step)
            self.copy(self.steps[self.step])
        elif pc == P['dissolve_end']:
            self.dissolving, self.busy, self.play = False, 0, True
            self.sparks.clear()
            self.check(m)
            return 'dissolved'
        elif pc in (P['pass_end'], P['sparks']):
            if self.busy == 1:
                self.busy, self.play = 0, True
                self.check(m)
                return 'pass'
        elif pc == P['spark_dots']:
            d, a = m.reg('hl'), m.reg('de')
            y, x = self.line.get(d & 0xFFE0, -1), (d & 31) - 2                    # not-address: a line's first byte
            if y < 0 or not 0 <= x < W:
                self.say('a spark outside the view', 1)
            else:
                self.sparks[m.reg('ix')] = y, x, m.peek(a), m.peek(m.reg('ix') + 1) >> 3 & 1
                q = y, slice(8 * x, 8 * x + 8)
                k = np.unpackbits(np.uint8([m.peek(a)])) == 1
                self.s_own[q][k], self.s_ink[q][k] = SPARK_OWNER, m.peek(m.reg('ix') + 1) >> 3 & 1
        elif pc == P['spark_erase']:
            a, d, ix = m.reg('hl') - S('view.base'), m.reg('de'), m.reg('ix')
            y, x = self.line.get(d & 0xFFE0, -1), (d & 31) - 2                    # not-address: a line's first byte
            self.sparks.pop(ix, None)
            if y >= 0 and 0 <= x < W and 0 <= a < H * W:
                q, g = (y, slice(8 * x, 8 * x + 8)), (a // W, slice(8 * (a % W), 8 * (a % W) + 8))
                self.s_clean[q], self.s_own[q], self.s_ink[q] = self.clean[g], self.own[g], self.ink[g]
        elif pc == P['sparks_end']:
            self.check(m)
            return 'sparks'
        return None


# ---- the build on a model of the Next ----------------------------------------------------------------------------------------------------
RSP, RR, RT, RPC, RIFF = 12, 15, 25, 24, 26     # SkoolKit's registers
CMP = tuple(i for i in range(28) if i not in (13, RT))          # not-address: all registers but MEMPTR and T, R and interrupts too
LINE_T, LINES, INT_LINE = 228, 311, 248         # not-address: the 128K's T a line, lines a frame, the interrupt's line
TAPE, TAPE_FROM = 700, 2500                     # places in a tape at most; the frame it begins behind
PLOTS = 23                                      # one plot in so many is run whole
BELOW = 8                                       # bytes under the game's SP a hook may use


class Next(hooklib.NextModel):
    """hooklib's Next with slots 0 and 1."""

    def __init__(self, sim, patch, rom, **k):
        self.pages = {p: bytearray(b) for p, b in patch.pages.items()}
        self.rom, self.slots = rom, {0: 0xFF, 1: 0xFF}
        self.half = 0
        hooklib.NextModel.__init__(self, sim, t_line=LINE_T, lines=LINES, **k)
        for i in range(8):                      # the stub's part: the sparks' patterns
            p = 60 + i if i < 4 else 120 + i
            at = p * 128
            self.pattern[at:at + 128] = bytes((v & 15 for v in ())) + SPARK_TILES[i] + bytes(124)

    def nextreg(self, reg, v):
        hooklib.NextModel.nextreg(self, reg, v)
        if reg in (0x50, 0x51):                 # not-address: slots 0 and 1
            s, m = reg - 0x50, self.sim.memory  # not-address: NextReg number
            old = self.slots[s]
            if old != v:
                if old == PG_HOOK:
                    self.pages[old][:] = m[s * PAGE:s * PAGE + PAGE]
                elif not self.handler and bytes(m[s * PAGE:s * PAGE + PAGE]) != (self.rom[s * PAGE:s * PAGE + PAGE] if old == 0xFF else bytes(self.pages[old])):
                    self.c['a page of pictures or the ROM was written!'] += 1
                m[s * PAGE:s * PAGE + PAGE] = self.rom[s * PAGE:s * PAGE + PAGE] if v == 0xFF else self.pages[v]
                self.slots[s] = v

    def write_port(self, regs, port, value, *x):
        if port & 255 == 0x5B:                  # not-address: the pattern port
            if self.pidx >> 13 == self.half and self.showing:
                self.c['upload into a shown pattern!'] += 1
            self.pattern[self.pidx] = value
            self.pidx = self.pidx + 1 & 0x3FFF  # not-address: the size of the pattern memory
        elif port == 0x7FFD and self.banks:     # not-address: the 128K's paging; a Next puts the ROM into slots 0 and 1 with it
            if self.kept is None:
                self.kept = bytes(self.sim.memory[3 * RAM:])
            self.sim.memory[3 * RAM:] = self.kept if value & 7 == 0 else self.banks[value & 7]
            self.nextreg(0x50, 0xFF)            # not-address: NextRegs
            self.nextreg(0x51, 0xFF)            # not-address: NextRegs
        elif port == hwaddr.PORT_SPRITE_SLOT:
            self.showing = {(self.attrs[n][3] & 63) << 1 | self.attrs[n][4] >> 6 & 1 for n in range(64) if self.attrs[n][3] & 128}
            self.half = next(iter(self.showing)) >> 6 if self.showing else 0
            self.pidx = (value & 63) << 8 | (value & 128)
            self.aidx, self.abyte = value & 127, 0
        else:
            hooklib.NextModel.write_port(self, regs, port, value, *x)

    showing, banks, handler = (), None, False           # handler: it puts two dead bytes back under SP, lost where the ROM stands

    def var(self, y, name, n=1):
        b = self.pages[PG_HOOK]
        at = y[name] - PAGE
        return int.from_bytes(b[at:at + n], 'little')

    def sprites(self, which):
        """-> (sprite + 1, palette row, entry) of the topmost dot at every dot of the view"""
        np = _np()
        who, row, ent = (np.zeros((H + 64, 8 * W + 64), np.uint8) for _ in range(3))
        for n in which:
            x, y, a2, a3, a4 = self.attrs[n]
            if not a3 & 128:
                continue
            p = ((a3 & 63) << 1 | a4 >> 6 & 1) * 128
            d = np.frombuffer(bytes(self.pattern[p:p + 128]), np.uint8).reshape(16, 8)
            t = np.stack([d >> 4, d & 15], axis=2).reshape(16, 16)
            if a2 & 8:
                t = t[:, ::-1]
            x, y = (x | (a2 & 1) << 8) - 32 - LEFT + 32, y - 32 - TOP + 32
            if not 0 <= x <= 8 * W + 48 or not 0 <= y <= H + 48:
                continue
            q, z = (slice(y, y + 16), slice(x, x + 16)), t > 0
            who[q][z], row[q][z], ent[q][z] = n + 1, a2 >> 4, t[z]
        q = slice(32, 32 + H), slice(32, 32 + 8 * W)
        return who[q], row[q], ent[q]


SPARK_TILES = [bytes((BODY << 4 if v >> 7 - x & 1 else 0) | (BODY if v >> 6 - x & 1 else 0) for x in range(0, 8, 2)) for v in SPARKS]


def quick_run(mem, regs, start, stop):
    """The game's own code on SkoolKit's compiled simulator -> (memory, registers)"""
    from skoolkit import CSimulator
    s = CSimulator(bytearray(mem))
    for i in range(len(regs)):
        s.registers[i] = regs[i]
    s.run(start, stop)
    return s.memory, list(s.registers)


class Checker:
    """Original and build from one state at every patched place."""

    def __init__(self, patch, speed=0, collect=0):
        from .build import rom48
        from .sk import _rw_simulator
        self.patch, self.y, self.speed = patch, patch.syms, speed
        self.rom = bytes(rom48())
        self.sim = _rw_simulator()(bytearray(0x10000), {}, config={'int_active': 0})       # not-address: 64K
        self.sim.memory[:RAM] = self.rom
        self.nx = Next(self.sim, patch, self.rom, speed=speed, fast=FAST)
        y = self.y                              # what the hooks keep in the game's memory: address -> bytes
        self.own = {y['com']: bytes(patch.com), y['isr_in']: bytes(y['isr_end'] - y['isr_in']),
                    S('isr.first'): old('isr.first'), S('isr.end'): old('isr.end')}
        self.c, self.ex = collections.Counter(), collections.defaultdict(list)
        self.model, self.frame, self.passes, self.rich = None, 0, 0, 0
        self.times, self.parts = [0.0, 0.0], collections.defaultdict(lambda: [0, 0.0, 0])
        self.seen, self.lone, self.ways = spritecheck.Passes(), figoutline.Hidden(), lookcheck.Ways()
        self.dots = lookcheck.Own()
        self.collect, self.states, self.tape = collect, [], None
        self.inject = 0

    def fail(self, k, info=()):
        self.c[k + '!'] += 1
        if len(self.ex[k]) < 4:                 # examples kept
            self.ex[k].append((self.frame,) + tuple(info))

    # --- one patched place
    def place(self, pc, regs, mem, since=None, inject=0, banks=None):
        """regs, mem: the original's in front of the place; since: T since the frame's interrupt; inject: an interrupt every so many
        of the hook's instructions, served by the game's own handler (banks: the machine's, for its paging)"""
        y, nx, sim, c = self.y, self.nx, self.sim, self.c
        m, r = sim.memory, sim.registers
        name = NAMES[pc]
        c[name] += 1
        sp = regs[RSP]
        word = lambda q, a: q[a] | q[a + 1] << 8
        low = sp
        if name in ('plot.done', 'front.done'):
            low = word(mem, S('sp.kept'))
            stop = word(mem, low)
        else:
            stop = {'pass.copy': S('frame.draw')}.get(name, pc + len(old(name)))
        want_m, want_r = quick_run(mem, regs, pc, stop)
        m[RAM:] = mem[RAM:]
        for a, _old, new in self.patch.sites:
            m[a:a + len(new)] = new
        for a, b in self.own.items():
            m[a:a + len(b)] = b
        nx.banks, nx.kept = banks, None
        r[:] = list(regs) + [0] * (len(r) - len(regs))
        nx.t_last = r[RT]
        if since is not None:
            nx.real = INT_LINE * LINE_T + since
        t0, r0 = nx.now(), r[RT]
        if name in ('plot.done', 'front.done'):
            r[RR] = r[RR] & 128 | r[RR] + self.extra & 127                      # not-address: the refresh counter
        if name not in ('plot.done', 'front.done') and nx.nr[7] & 3 != self.speed:
            self.fail('a place starts at another speed', (name,))
        r[RPC], ops, off, longest, count = pc, sim.opcodes, None, 0, 0
        for _ in range(400000):                # not-address: instruction budget
            p = r[RPC]
            if p == stop:
                break
            ops[m[p]]()
            if r[RIFF]:
                if off is not None:
                    longest, off = max(longest, nx.now() - off), None
                count += 1
                if inject and count % inject == 0:
                    bad = self.interrupt()
                    if bad:
                        self.fail(bad, (name,))
            elif off is None:
                off = nx.now()
        else:
            return self.fail('the patched code did not come back', (name,))
        if regs[RIFF] != 1:
            self.fail('interrupts are off at a place', (name,))
        if nx.slots != {0: 0xFF, 1: 0xFF}:
            self.fail('the ROM is not back', (name,))
        c['longest part without interrupts, T'] = max(c['longest part without interrupts, T'], int(longest))
        if nx.nr[7] & 3 != (3 if name in ('plot.entry', 'front.entry') else self.speed):
            self.fail('the speed is not back', (name,))
        for a in self.own:
            self.own[a] = bytes(m[a:a + len(self.own[a])])
        a, b = list(r), want_r
        if name in ('plot.entry', 'front.entry'):
            self.extra = a[RR] - b[RR] & 127                                    # not-address: made good behind the rows
            skip = {0, 1, 4, 5, RR}             # A, F, DE: loaded anew by the first line
        else:
            skip = {RR} if inject else set()    # the handler's own fetches
        diff = [i for i in CMP if i not in skip and a[i] != b[i]]
        if diff:
            self.fail('registers', (name, [(i, a[i], b[i]) for i in diff[:6]]))
        have, want = bytearray(m[RAM:]), bytearray(want_m[RAM:])
        for a_, _old, new in self.patch.sites:
            have[a_ - RAM:a_ - RAM + len(new)] = want[a_ - RAM:a_ - RAM + len(new)]
        for a_, b_ in self.own.items():
            have[a_ - RAM:a_ - RAM + len(b_)] = want[a_ - RAM:a_ - RAM + len(b_)]
        end = a[RSP]
        top = min(low, end) if name not in ('plot.entry', 'front.entry') else None
        if top:
            have[top - BELOW - RAM:top - RAM] = want[top - BELOW - RAM:top - RAM]
        if name == 'spark.draw':
            d = word(regs[6:8][::-1], 0)
            if have[d - RAM] != mem[d]:
                self.fail('a spark was drawn on the screen')
            have[d - RAM] = want[d - RAM]
        if have != want and not inject:
            w = [i + RAM for i in range(len(have)) if have[i] != want[i]]
            self.fail('memory', (name, len(w), ['%04X' % i for i in w[:5]]))
        t = nx.now() - t0
        orig = want_r[RT] - regs[RT]
        q = self.parts[name]
        q[0], q[1], q[2] = q[0] + 1, q[1] + t, q[2] + orig
        self.times[0] += t
        self.times[1] += orig
        if name == 'plot.done':
            h, turned = self.lines, mem[S('plot.way')] == S('plot.turned') & 255
            self.times[0] += h * (ROW_T[turned] - 12) / FAST                   # four NOPs for the stores
            self.times[1] += h * ROW_T[turned]
        elif name == 'front.done':
            self.times[0] += self.lines * FRONT_T / FAST
            self.times[1] += self.lines * FRONT_T
        for k in [k for k in nx.c if k.endswith('!')]:
            c[k] += nx.c.pop(k)

    def interrupt(self):
        """The game's own handler from the machine's state -> what it did not leave as it found it, or None"""
        nx, m, r, ops = self.nx, self.sim.memory, self.sim.registers, self.sim.opcodes
        was, speed, back = list(r), nx.nr[7] & 3, r[RPC]
        nx.handler = True
        sp = r[RSP] - 2
        m[sp], m[sp + 1] = back & 255, back >> 8
        r[RSP], r[RPC], r[RIFF] = sp, S('isr.start'), 0
        r[RR] = r[RR] & 128 | r[RR] + 1 & 127                                   # not-address: the interrupt's own fetch
        self.c['interrupts inside a hook'] += 1
        for _ in range(200000):                 # not-address: instruction budget
            if r[RPC] == back and r[RIFF]:
                break
            if r[RPC] == S('isr.repair') and self.own_ready():
                if nx.slots != {0: 0xFF, 1: 0xFF} or nx.nr[7] & 3 != self.speed and self.latched():
                    return 'the handler runs with our pages or at our speed'
            ops[m[r[RPC]]]()
        else:
            return 'the handler did not come back'
        nx.handler = False
        fast = m[self.y['v_fast']]
        if self.own_ready() and nx.slots != {0: m[self.y['v_s0']], 1: m[self.y['v_s1']]} or nx.nr[7] & 3 != (fast if fast < 4 else speed):
            return 'an interrupt lost our pages or our speed'
        return 'an interrupt changed the registers' if [i for i in range(24) if i != RR and r[i] != was[i]] else None

    def own_ready(self):
        return self.sim.memory[S('isr.first') + 1] == self.y['isr_in'] & 255

    def latched(self):
        return self.sim.memory[self.y['v_fast']] == 3

    # --- the look
    def look(self, what):
        np, md, nx = _np(), self.model, self.nx
        want, ink = md.s_own, md.s_ink
        fig = (want > 0) & (want != SPARK_OWNER)
        who, row, ent = nx.sprites(range(64))
        owner = np.where(who > 0, (who - 1) // 4 + 1, 0)
        self.c['screens compared'] += 1
        body = fig & (ink < 2)
        lost = fig & (owner != want)
        sparks = want == SPARK_OWNER
        added = ~fig & ~sparks & (owner > 0)
        self.c['dots of the title\'s text the machine stands on'] += int((added & md.over).sum())
        added &= ~md.over
        entry = np.choose(np.minimum(ink, 4), [INSIDE, BODY, 0, 0, OUTLINE])
        rows = np.zeros(32, np.uint8)
        for n, k in md.kinds.items():
            rows[n] = 0 if k is None else KINDS.index(k) + 1
        same = fig & (owner == want)
        wrong = same & ((ent != entry) | (row != rows[np.where(want < 32, want, 0)]))
        self.c['figure dots compared'] += int(same.sum())
        for k, z in (('a figure dot without its sprite', lost), ('a sprite dot where the original shows none', added), ('a figure dot in another colour', wrong)):
            if z.any():
                self.fail(k, (what, int(z.sum()), tuple(int(v) for v in np.argwhere(z)[0])))
        shown = set(np.unique(want[body]).tolist())
        self.rich = len(shown)
        have = set(np.unique(want[same & (ink < 2)]).tolist())
        self.seen.add(self.frame, shown, have)
        for n in shown:
            self.ways.add(self.frame, md.kinds.get(n), 'sprite')
        if what != 'pass':
            self.spark_look(what)
        self.c['most sprites'] = max(self.c['most sprites'], sum(1 for q in nx.attrs if q[3] & 128))
        if self.c['screens compared'] % 25 == 1 and shown:
            self.lone_look(owner, ent)
            for n in sorted(shown):
                pts = lambda z: set(map(tuple, np.argwhere(z).tolist()))
                self.dots.add(self.frame, md.kinds.get(n), pts((owner == n) & (ent == BODY)), pts((want == n) & (md.lit == 1)),
                              covered=pts(sparks))

    def lone_look(self, owner, ent):
        """Outline dots left alone beside a covered part: every figure's whole body from its picture, the dots on show from the sprites"""
        np, out = _np(), []
        for n in np.unique(owner[owner > 0]).tolist():
            pts = lambda z: {(int(x), int(y)) for y, x in np.argwhere(z)}
            solo = self.nx.sprites(range(4 * (n - 1), 4 * n))[2]
            all_ = pts((solo == BODY) | (solo == INSIDE))
            mine = owner == n
            out.append((all_, pts(mine & ((ent == BODY) | (ent == INSIDE))), pts(mine & (ent == OUTLINE))))
        self.lone.add(self.frame, out)

    def spark_look(self, what):
        np, md = _np(), self.model
        who, row, _e = self.nx.sprites(range(64, 114))
        z = np.zeros((H, 8 * W), np.uint8)
        for y, x, v, lit in md.sparks.values():
            k = np.unpackbits(np.uint8([v])) == 1
            z[y, 8 * x:8 * x + 8][k] = SPARK if lit else SPARK + 1
        self.c['spark dots compared'] += int((z > 0).sum())
        if ((who > 0) != (z > 0)).any() or (row[z > 0] != z[z > 0]).any():
            self.fail('sparks', (what, int(((who > 0) != (z > 0)).sum())))

    # --- the replay
    def stop(self, n, m):
        pc = m.reg('pc')
        self.frame = n
        if self.model is None:
            self.model = Model(self.patch.art, lambda k, d: self.fail(k, (d,)))
        if pc in NAMES and self.model.on:
            from . import designsim as sim
            regs = list(m.R)
            if pc in (P['plot.done'], P['front.done']):
                self.lines = self.rows_done
            self.keep('place', pc, regs[:28], m.view().tobytes(), sim.T(m) - m.t0)
            self.place(pc, regs[:28], m.view().tobytes(), sim.T(m) - m.t0)
        elif pc == P['plot'] and self.model.on and (self.tape is not None or self.c['plot.done'] % PLOTS == 0):
            self.keep('plot', list(m.R)[:28], m.view().tobytes())
            self.plotter(list(m.R)[:28], m.view().tobytes())
        if self.collect and not self.states:
            self.taping(pc, m)
        if pc == P['plot.entry']:
            self.rows_done = m.peek(m.reg('iy'))
        elif pc == P['front']:
            self.rows_done = m.reg('b')
        got = self.model.hit(pc, m)
        if got:
            self.passes += 1
            if self.tape is not None:
                self.tape.append(('look', got, self.model.shot()))
            self.look(got)

    # --- a tape of places for the unit cases
    def taping(self, pc, m):
        """Some whole passes with several figures, something in front and sparks, whole passes only"""
        if pc != P['pass.begin'] or not self.model.on:
            return
        if self.tape is not None:
            self.left -= 1
            if not self.left or len(self.tape) > TAPE:
                self.states, self.tape = [(self.start, self.tape, [bytes(m.mem[b * RAM:b * RAM + RAM]) for b in range(8)])], None
        elif self.seen.passes and self.busy_pass():
            self.tape, self.left = [], self.collect
            self.start = {k: bytes(v) for k, v in self.nx.pages.items()}, [list(q) for q in self.nx.attrs], bytes(self.nx.pattern), dict(self.own)

    def busy_pass(self):
        return self.rich >= 3 and self.nx.var(self.y, 'v_max') > 0 and self.frame > TAPE_FROM

    def keep(self, *what):
        if self.tape is not None:
            self.tape.append(what)

    def play_tape(self, state, inject=0, few=False):
        """The kept places again, with this checker's patch"""
        (pages, attrs, pattern, own), tape, banks = state
        for k in ('v_n', 'v_nf', 'v_dirty', 'v_ready', 'v_on', 'v_new', 'v_half', 'v_spks', 'v_bal', 'v_inst', 'v_fast', 'com_di'):
            a = self.y[k]
            if PAGE <= a < RAM:
                self.nx.pages[PG_HOOK][a - PAGE] = pages[PG_HOOK][a - PAGE]
        self.nx.pages[PG_HOOK][self.y['v_bal'] - PAGE + 1] = pages[PG_HOOK][self.y['v_bal'] - PAGE + 1]
        self.nx.attrs, self.nx.pattern[:] = [list(q) for q in attrs], pattern
        block = self.y['isr_block'] - PAGE
        self.own = {a: bytes(b) for a, b in own.items()}
        self.own[self.y['com']] = own[self.y['com']][:1] + b'\0' + self.patch.com[2:]
        n = self.y['isr_end'] - self.y['isr_in']
        self.own[self.y['isr_in']] = bytes(self.nx.pages[PG_HOOK][block:block + n])
        for e in tape:
            if few and self.ex:
                return
            if e[0] == 'place':
                _w, pc, regs, mem, since = e
                if pc in (P['plot.done'], P['front.done']):
                    self.lines = self.rows_done
                self.place(pc, regs, mem, since, inject, banks if inject else None)
                if pc == P['plot.entry']:
                    self.rows_done = mem[regs[10] << 8 | regs[11]]
                elif pc == P['front']:
                    self.rows_done = regs[2]
            elif e[0] == 'plot':
                self.plotter(*e[1:])
            else:
                self.model = e[2]
                self.look(e[1])

    def plotter(self, regs, mem):
        """The game's whole plotter with the build's changes: the buffer stays as it is, all else as in the original"""
        nx, m, r = self.nx, self.sim.memory, self.sim.registers
        stop = mem[regs[RSP]] | mem[regs[RSP] + 1] << 8
        want, _r = quick_run(mem, regs, P['plot'], stop)
        saved = bytes(nx.pages[PG_HOOK]), dict(self.own), dict(nx.nr)
        m[RAM:] = mem[RAM:]
        mine = [(a, new) for a, _o, new in self.patch.sites] + list(self.own.items())
        for a, new in mine:
            m[a:a + len(new)] = new
        r[:] = list(regs) + [0] * (len(r) - len(regs))
        nx.t_last = r[RT]
        for _ in range(200000):                 # not-address: instruction budget
            if r[RPC] == stop and r[RSP] == regs[RSP] + 2:
                break
            self.sim.opcodes[m[r[RPC]]]()
        have, want = bytearray(m[RAM:]), bytearray(want[RAM:])
        v = S('view.base') - RAM
        if have[v:v + H * W] != mem[v + RAM:v + RAM + H * W]:
            self.fail('the plotter still draws into the buffer')
        have[v:v + H * W + W] = want[v:v + H * W + W]          # and the line behind the view, where a figure at its foot reaches
        for a, new in mine:
            have[a - RAM:a - RAM + len(new)] = want[a - RAM:a - RAM + len(new)]
        for i in range(4):                      # its own switches
            for a in (S('store.drawn') + 11 * i, S('store.turned') + 13 * i):
                have[a - RAM] = want[a - RAM]
        sp = regs[RSP] - RAM
        have[sp - 16:sp] = want[sp - 16:sp]     # not-address: bytes of the stack
        if have != want:
            w = [i + RAM for i in range(len(have)) if have[i] != want[i]]
            self.fail('memory behind the plotter', (len(w), ['%04X' % i for i in w[:5]]))
        self.c['whole runs of the plotter'] += 1
        nx.pages[PG_HOOK][:], self.own, nx.nr = saved[0], saved[1], saved[2]

    def result(self):
        self.c['most pieces in front noted'] = self.nx.var(self.y, 'v_max')
        if self.nx.var(self.y, 'v_lost'):
            self.fail('a list of the hooks was full')
        return self.c, dict(self.ex)


NAMES = {S(n): n for n in CALLS + ('plot.entry', 'plot.done', 'front.entry', 'front.done')}
STOPS = sorted(set(NAMES) | {P[k] for k in ('frame_done', 'loop', 'plot', 'front', 'restored', 'copies', 'wide', 'narrow', 'full', 'full_go', 'full_end',
                                            'dissolve', 'dissolve_step', 'dissolve_end', 'pass_end', 'sparks', 'spark_erase', 'spark_dots', 'sparks_end', 'rows')}
               | {P['pass.begin'], P['wide'] + 1, P['narrow'] + 1})


def verify(patch, rzx_path, stop=None, collect=0, progress=None, keep=None):
    """-> (Counter, examples, states, the Checker)"""
    from . import designsim as sim
    if patch.pages is None:
        patch.set_art(own_pages(sim.openstart(rzx_path)))
    ck = Checker(patch, collect=collect)
    if keep is not None:
        keep.append(ck)

    def each(n, m):
        if progress and n % 1000 == 0:
            progress(n, ck.c)
    _m, n, err = sim.walk(rzx_path, STOPS, ck.stop, each=each, last=stop)
    ck.c['frames'] = n
    if err:
        ck.fail('the replay lost its track', (err,))
    c, ex = ck.result()
    return c, ex, ck.states, ck


def hook_times(checker):
    """(the original's time, the build's) in all patched places so far (nexclash.looppace)."""
    return checker.times[1], checker.times[0]                 # times: [the build's, the original's]


# ---- unit cases ------------------------------------------------------------------------------------------------------------------------
def crowd(ck, state, seed, n=15):
    """n figures at made-up places with pieces of scenery between them, straight in the hooks' lists: every picture, both ways round,
    every edge -> the figures whose sprites do not show what the game's masks say"""
    import random
    np, rnd, y, nx = _np(), random.Random(seed), ck.y, ck.nx
    _w, pc, regs, mem, since = next(e for e in state[1] if e[0] == 'place' and e[1] == P['pass.copy'])
    page, bank = nx.pages[PG_HOOK], nx.pages[PG_PIC + 1]
    figs, fronts, want = b'', b'', []
    get = mem.__getitem__
    table = [e for e in ck.scenery if e[1] * 8 <= 64]                           # not-address: lines
    over = np.pad(np.zeros((H, 8 * W), bool), 64, constant_values=True)
    fr = np.frombuffer(bytes(ck.patch.pages[PG_FRAME][:192 * 40]), np.uint8).reshape(192, 40)[32:32 + H, 4:4 + W]
    over[64:64 + H, 64:64 + 8 * W] = np.unpackbits(fr, axis=1) == 1
    laid = []
    for k in range(n):
        i = (seed * n + k) % NPICS
        kind, _n, _a, h = ck.patch.pics[i]
        x, line, turned = rnd.randint(-3, W - 1), rnd.randint(-h + 1, H - 1), rnd.randint(0, 1)
        figs += bytes((i, KINDS.index(kind) + 1, x & 255, line & 255, h, turned, 0, k))
        want.append((i, x, line, h, turned))
        for _ in range(rnd.randint(0, 3)):
            a, rows = rnd.choice(table)
            bx, by, low = max(-3, min(W - 1, x + rnd.randint(-4, 4))), rnd.randint(0, 15) * 8 + 1, rnd.randint(0, rows - 1)
            shown = rows - low
            data = a + 64 * low
            on = rnd.choice((0xF0, 0xF0, 0x80, 0xC0, 0xE0, 0x70, 0x30, 0x10, 0x60))         # not-address: the columns the game stores
            fronts += bytes((k + 1, bx & 255, by, 8 * shown, data & 255, data >> 8, on, 0))
            d = np.uint8([[get(data + 8 * r + c) for c in range(8)] for r in range(8 * shown)])[::-1]
            z = np.unpackbits(d[:, ::2] | ~d[:, 1::2], axis=1) == 1
            laid.append((k, bx, by, z & np.repeat([on >> 7 - q & 1 == 1 for q in range(4)], 8)))
    put = lambda name, data: page.__setitem__(slice(y[name] - PAGE, y[name] - PAGE + len(data)), data)
    put('figs', figs)
    put('fronts', fronts)
    put('v_n', bytes((n, len(fronts) // 8, 1)))
    ck.place(pc, regs, mem, since)
    wrong = []
    for k, (i, x, line, h, turned) in enumerate(want):
        kind, m, _a, _h = ck.patch.pics[i]
        px = np.zeros((32, 32), np.uint8)
        for (dx, dy), v in ck.patch.px['%s:%d' % (kind, m)].items():
            px[dy, dx] = v
        px = px[:, ::-1] if turned else px
        hid = over[64 + line:96 + line, 64 + 8 * x:96 + 8 * x].copy()           # not-address: 32 dots
        for j, bx, by, z in laid:
            if j >= k:
                big = np.zeros_like(over)
                big[64 + by:64 + by + len(z), 64 + 8 * bx:96 + 8 * bx] = z      # not-address: 32 dots
                hid |= big[64 + line:96 + line, 64 + 8 * x:96 + 8 * x]          # not-address: 32 dots
        show = np.where(hid, 0, px)
        full = np.zeros(over.shape, np.uint8)
        full[64 + line:96 + line, 64 + 8 * x:96 + 8 * x] = show                 # not-address: 32 dots
        if (nx.sprites(range(4 * k, 4 * k + 4))[2] != full[64:64 + H, 64:64 + 8 * W]).any():
            wrong.append((k, i, x, line, turned))
    return wrong


def rect_cases(ck, state, some=70):
    """A figure in a made-up thing's record among other things: the game's own copier, run on a buffer full of ink, says which cells of the
    screen this pass renews; the sprites must show the figure there and nowhere else -> (cases shown wrongly, cases with a cut figure)"""
    import random
    np, rnd, y, nx = _np(), random.Random(7), ck.y, ck.nx
    _w, pc, regs, mem, since = next(e for e in state[1] if e[0] == 'place' and e[1] == P['pass.copy'])
    page, bad, cut, rows = nx.pages[PG_HOOK], [], 0, Model(mem.__getitem__, lambda *a: None).rows
    put = lambda name, data: page.__setitem__(slice(y[name] - PAGE, y[name] - PAGE + len(data)), data)
    word = lambda a: mem[a] | mem[a + 1] << 8
    table = word(S('thing.find') + 16)
    things = [word(table + 2 * k) for k in range(15)]
    at, key = things[3], 0xFF00                  # not-address: a pointer no thing holds
    fr = np.frombuffer(bytes(ck.patch.pages[PG_FRAME][:192 * 40]), np.uint8).reshape(192, 40)[32:32 + H, 4:4 + W]
    frame = np.unpackbits(fr, axis=1) == 1
    names = 0x0C, 0x0D, 0x11, 0x13, 0x12, 0x1A, 0x0B
    # column, line, lines of the figure; the thing's column and line, the old ones, moved, height, there
    fixed = [(8, 40, 32, 12, 5, 0, 0, 0, 24, 1), (8, 40, 32, 12, 12, 0, 0, 0, 24, 1), (8, 40, 32, 20, 5, 0, 0, 0, 24, 1),
             (8, 1, 8, 12, 0, 13, 4, 1, 24, 1), (16, 40, 32, 24, 16, 12, 5, 1, 24, 1), (8, 40, 32, 13, 6, 12, 5, 1, 24, 1),
             (8, 1, 8, 4, 0, 4, 0, 1, 24, 1), (15, 40, 32, 16, 5, 0, 0, 0, 24, 1), (16, 40, 32, 16, 5, 0, 0, 0, 24, 1),
             (-1, -20, 24, 4, 0, 0, 0, 0, 24, 1), (24, 70, 24, 31, 13, 28, 8, 1, 24, 1), (8, 40, 24, 12, 5, 12, 5, 1, 24, 0)]
    for n in range(some):
        x, line, h = rnd.randint(-3, W - 1), rnd.randint(-20, H - 1), rnd.choice((24, 32))
        cell = lambda v: max(-3, min(15, v))                                    # not-address: farther out the game stops itself (0x9A41)
        near = lambda q: rnd.choice((0, 0, 0, -1, 1, rnd.randint(-q, q)))
        tx, ty = x + 4 + near(4), cell((line >> 3) + near(3))
        fixed.append((x, line, h, tx, ty, tx + near(2), cell(ty + near(2)), rnd.randint(0, 1), h - 8 * rnd.randint(0, 1), rnd.choice((1, 1, 1, 0))))
    for n, (x, line, h, *own) in enumerate(fixed):
        m = bytearray(mem)
        for t in things:
            for k in (4, 5, 0x0B, 0x12):
                m[t + k] = 0
        for t in things[4:4 + (rnd.randint(0, 3) if n >= 12 else 0)]:           # not-address: the fixed cases stand alone
            for k, v in zip(names, (x + 4 + rnd.randint(-3, 3), cell((line >> 3) + rnd.randint(-3, 3)), x + 4, cell(line >> 3), rnd.randint(0, 1), 24, 1)):
                m[t + k] = v & 255
        m[at + 4], m[at + 5] = key & 255, key >> 8
        for k, v in zip(names, own):
            m[at + k] = v & 255
        full = bytearray(m)
        full[S('view.base'):S('view.base') + H * W] = bytes([255]) * (H * W)
        full[hwaddr.SCREEN:hwaddr.SCREEN + 6144] = bytes(6144)                  # not-address: bytes of dots
        got = np.frombuffer(bytes(quick_run(full, regs, pc + 3, P['pass_end'])[0]), np.uint8)
        there = np.unpackbits(got[hwaddr.SCREEN:hwaddr.SCREEN + 6144][rows], axis=1) == 1              # not-address: bytes of dots
        i = next(i for i, e in enumerate(ck.patch.pics) if e[3] == h)
        kind, k, _a, _h = ck.patch.pics[i]
        want = np.zeros((H, 8 * W), np.uint8)
        for (dx, dy), v in ck.patch.px['%s:%d' % (kind, k)].items():
            if 0 <= line + dy < H and 0 <= 8 * x + dx < 8 * W:
                want[line + dy, 8 * x + dx] = v
        want[frame] = 0
        cut += bool((want[~there] > 0).any()) and bool((want[there] > 0).any())
        want[~there] = 0
        put('figs', bytes((i, 1, x & 255, line & 255, h, 0, key & 255, key >> 8)))
        put('v_n', bytes((1, 0, 1)))
        ck.place(pc, regs, bytes(m), since)
        if (nx.sprites(range(4))[2] != want).any():
            bad.append((n, x, line, h, own))
    return bad, cut


def spark_cases(ck, state):
    """Sparks at made-up places, first drawn, then over -> what is wrong"""
    np, bad = _np(), []
    _w, _pc, regs, mem, since = next(e for e in state[1] if e[0] == 'place' and e[1] == P['pass.copy'])
    for k, (count, x, y) in enumerate(((50, 0, 0), (1, 223, 127), (17, 101, 60), (33, 9, 3), (2, 212, 90), (49, 46, 77), (25, 135, 126), (8, 170, 31))):
        m, r = bytearray(mem), list(regs)
        ix, line, column = S('spark.list') + 11 * (50 - count), y + TOP, (x >> 3) + 2
        m[ix + 1], m[ix + 5] = x, y
        r[RSP] -= 2
        m[r[RSP]], m[r[RSP] + 1] = 0, count
        at = hwaddr.SCREEN + ((line & 0xC0) << 5 | (line & 7) << 8 | (line & 0x38) << 2) + column           # not-address: the screen's lines
        dots_ = S('spark.dots') + (x & 7)
        r[4], r[5], r[6], r[7], r[8], r[9] = dots_ >> 8, dots_ & 255, at >> 8, at & 255, ix >> 8, ix & 255
        ck.place(P['spark.draw'], r, bytes(m), since)
        n, z = 64 + 50 - count, np.zeros((H, 8 * W), np.uint8)
        z[y, x & 0xF8:(x & 0xF8) + 8][np.unpackbits(np.uint8([m[dots_]])) == 1] = SPARK if x & 8 else SPARK + 1
        who, row, _e = ck.nx.sprites([n])
        if (np.where(who > 0, row, 0) != z).any():
            bad.append(('drawn', count, x, y))
        ck.place(P['spark.side' if k & 1 else 'spark.low'], r, bytes(m), since)
        if ck.nx.attrs[n][3] & 128:
            bad.append(('still there', count, x, y))
    return bad


CROWDS = 24


def unit_tests(patch, states, few=False):
    """The kept passes again, bare and with the game's interrupt falling into the hooks; made-up crowds -> Counter ('...FAIL!')"""
    c = collections.Counter()
    mid = 'kept passes with interrupts inside the hooks'
    for what, inject in (('kept passes', 0), (mid, 37), (mid, 29), (mid, 19), (mid, 41)):      # the spacings a race once fell on
        ck = Checker(patch)
        ck.play_tape(states[0], inject, few)
        got, ex = ck.result()
        c[what] += 1
        c['interrupts inside a hook'] += got['interrupts inside a hook']
        if inject and not got['interrupts inside a hook']:
            c['no interrupt fell into a hook FAIL!'] += 1
        for k in got:
            if k.endswith('!'):
                c['%s: %s FAIL!' % (what, k[:-1])] += got[k]
                c['  %s: %s' % (k, str(ex.get(k[:-1]))[:200])] += 1
        if few and any(k.endswith('FAIL!') for k in c):
            return c
    ck = Checker(patch)
    ck.play_tape((states[0][0], [], states[0][2]))
    mem = next(e for e in states[0][1] if e[0] == 'place')[3]
    ck.scenery, a = [], S('scenery.table') + 3
    while 0 < mem[a + 2] <= 8 and (mem[a] | mem[a + 1] << 8) >= RAM:            # not-address: rows of cells
        ck.scenery.append((mem[a] | mem[a + 1] << 8, mem[a + 2]))
        a += 3
    c['pieces of scenery'] = len(ck.scenery)
    for seed in range(4 if few else CROWDS):
        wrong = crowd(ck, states[0], seed)
        c['figures in made-up crowds'] += 15    # not-address: figures
        if wrong:
            c['made-up crowds FAIL!'] += len(wrong)
            c['  %s' % (wrong[:3],)] += 1
    wrong, c['figures cut by the rectangles of a pass'] = rect_cases(ck, states[0])
    if wrong:
        c['figures and their rectangles FAIL!'] += len(wrong)
        c['  %s' % (wrong,)] += 1
    wrong = spark_cases(ck, states[0])
    c['made-up sparks'] += 8                    # not-address: sparks
    if wrong:
        c['made-up sparks FAIL!'] += len(wrong)
        c['  %s' % (wrong[:4],)] += 1
    for k in ck.c:
        if k.endswith('!'):
            c['made-up crowds: %s FAIL!' % k[:-1]] += ck.c[k]
    return c


def negative_patches():
    """-> [(what is broken, Patch)]: each must fail the unit cases"""
    return [
        ('scenery drawn before a figure hides it too', Patch(poke={'piece.neg_piece': b'\0'})),
        ('a piece in front hides in columns the game leaves out too', Patch(poke={'piece.neg_on': b'\x7e'})),              # LD A,(HL)
        ('nothing in front hides a figure', Patch(poke={'one.neg_hidden': bytes(3)})),
        ('the mask in front is not turned with the picture', Patch(poke={'shape.neg_turn': bytes(3)})),
        ('a figure stands a line too low', Patch(poke={('attrs.neg_line', 1): b'\x31'})),
        ('pictures go into the patterns on show', Patch(poke={('hide_sprites.neg_half', 1): b'\0'})),
        ('an interrupt takes our page away', Patch(poke={'neg_slot': bytes(3)})),
        ('R is one short behind a figure taken out', Patch(poke={('h_erase.neg_r', 1): bytes((-16 & 255,))})),
        ('insects in the player\'s colour', Patch(poke={('PALS', 1): b'\1' * 12})),
        ('a figure with something in front loses all its dots', Patch(poke={'shape.neg_cover': b'\xaf'})),
        ('a figure shows before the game has copied it', Patch(poke={'one.neg_part': bytes(3)})),
        ('a dot beside a covered one is left off', Patch(poke={'shape.neg_beside': b'\x4f\x0f\xa1'})),       # LD C,A: RRCA: AND C
        ('a dead spark stays', Patch(poke={'s_end.neg_spark': bytes(4)})),
        ('the plotter still draws', Patch(unhook=('store.reset',)))]


# ---- build and auto ------------------------------------------------------------------------------------------------------------------------
TAIL, TAIL_ROOM = S('start.tail'), 101          # not-address: bytes
VIS_METHOD = 'every dot of the view from a model proved against the original\'s own screen'
VIS_ZERO = 'every dot of every figure is compared with its picture\'s own entry and its kind\'s palette row'


def build(z80, out, name, say=print):
    from . import z80tonex as zt
    ok, first = True, None
    for suffix, what, p in (('', 'Plain     ', None), ('_sprites', 'Sprites   ', Patch(cmap=colour_map()))):
        f = os.path.join(str(out), name + suffix + '.nex')
        zt.convert(str(z80), f, TAIL, True, quiet=True, patch=p, keep_printer_buffer=True)      # both files: the converter's own place is game code (0x8B53)
        bad = boot_check(f, z80, p)
        ok, first = ok and not bad, first or p
        with open(f, 'rb') as h:
            say('%s: %s  %s  boot %s' % (what, os.path.basename(f), hashlib.md5(h.read()).hexdigest(), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
    ok = startpics.told(f, p, say) and ok
    return ok, first


def boot_check(nex, z80, patch):
    """Boot the .nex through its stub and tail, with and without NEXLOAD: registers, paging and every RAM byte the snapshot's own
    (patched places included) but the tail's dead bytes."""
    import copy
    from . import nextboot, z80tonex as zt
    bad = []
    for nexload in (False, True):
        s = zt.Z80Snapshot(str(z80))
        if patch:
            copy.deepcopy(patch).apply(s)
        try:
            st = nextboot.boot(nex, s.pc, nexload=nexload, sysrom=nextboot.system_rom3()[0])
        except (ValueError, RuntimeError) as e:
            bad.append((nexload, 'boot never reached the game start', str(e)[:120]))
            continue
        r, mem = st['R'], st['mem']
        w = lambda h, lo: r[h] * 256 + r[lo]
        got = {'BC': w(2, 3), 'DE': w(4, 5), 'HL': w(6, 7), 'AF': w(0, 1), 'IX': w(8, 9), 'IY': w(10, 11), "BC'": w(18, 19),
               "DE'": w(20, 21), "HL'": w(22, 23), "AF'": w(16, 17), 'SP': r[12], 'I': r[14], 'IM': r[27], 'IFF': r[26],
               '7FFD': st['p7ffd'] & 0x3F}                         # not-address: port value
        exp = {'BC': s.bc, 'DE': s.de, 'HL': s.hl, 'AF': s.a * 256 + s.f, 'IX': s.ix, 'IY': s.iy, "BC'": s.bc_, "DE'": s.de_,
               "HL'": s.hl_, "AF'": s.a_ * 256 + s.f_, 'SP': s.sp, 'I': s.i, 'IM': s.im, 'IFF': s.iff1,
               '7FFD': s.port7ffd & 0x3F}                          # not-address: port value
        bad += [(nexload, 'register at the game start', k, got[k], exp[k]) for k in exp if got[k] != exp[k]]
        ram = bytes(RAM) + bytes(s.banks[5]) + bytes(s.banks[2]) + bytes(s.banks[s.port7ffd & 7])
        diffs = [a for a in range(hwaddr.SCREEN, len(ram)) if mem[a] != ram[a] and not TAIL <= a < TAIL + TAIL_ROOM]
        if diffs:
            bad.append((nexload, 'RAM at the game start differs', len(diffs), ['%04X' % a for a in diffs[:6]]))
    return bad


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (figures and sparks as sprites; buffer and screen hold the bare scenery)' % GAME)
    ok, _p = build(z80, out, name, say)
    from .z80tonex import Z80Snapshot
    art = _peek(Z80Snapshot(str(z80)).banks)    # the pictures as the build holds them, not as a recording's own start state has them

    def made(p):
        p.set_art(art)
        return p
    say('Colours   : machine and bombs bright white, insects dark red, supplies dark magenta, sparks bright white; 1-pixel black outline')
    kept = None                                 # a busy pass for the unit cases: a stretch without one takes an earlier stretch's
    mine, dots_all, empty = 0, 0, []            # this stretch's first check in runchecks.RUN; figure dots of all; stretches with none
    for rz in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        c, ex, states, ck = verify(made(Patch()), rz, stop=quick, collect=6)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        states = states or kept or verify(made(Patch()), rz, stop=STATE_FRAMES, collect=6)[2]
        kept = states
        if not states:
            say('Verify    : %s: no busy pass for the unit cases -> FAILED' % os.path.basename(str(rz)))
            ok = False
            continue
        dots_all += c['figure dots compared']
        if not c['figure dots compared']:
            empty.append(os.path.basename(str(rz)))
        u = unit_tests(made(Patch()), states)
        fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
        caught = {}
        for nm, q in negative_patches():
            made(q)
            caught[nm] = any(k.endswith('FAIL!') for k in unit_tests(q, states, few=True))
        runchecks.negatives(runchecks.RUN, caught)
        missed = [nm for nm, hit in caught.items() if not hit]
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Unit      : %s; negative controls: %d of %d caught' % (
            ', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if not k.startswith('  ')), len(caught) - len(missed), len(caught)))
        for line in (spritecheck.report(runchecks.RUN, ck.seen), figoutline.report(runchecks.RUN, ck.lone, max(1, ck.lone.passes // 10), LONE_WHY),
                     lookcheck.own(runchecks.RUN, ck.dots), lookcheck.ways(runchecks.RUN, ck.ways)):
            say('Look      : %s' % line)
        fails.update({q['check']: 1 for q in runchecks.RUN[mine:] if q.get('status') == 'fail'})    # this stretch's own
        vc = visiblecheck.report(runchecks.RUN, VIS_METHOD, c['figure dots compared'], 0, 0, VIS_ZERO)
        if vc.get('status') == 'fail':
            fails['visible colour cells: %s' % vc.get('why')] = 1
        say('Visible   : method %s; cells checked %d; still a figure colour 0; original 0 (%s)' % (VIS_METHOD, c['figure dots compared'], VIS_ZERO))
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d screens, %d figure dots -> %s' % (os.path.basename(str(rz)), c['frames'], c['screens compared'],
                                                                             c['figure dots compared'], 'FAILED %s' % fails if fails else 'IDENTICAL' if c['figure dots compared']
                                                                             else 'IDENTICAL, no figure shown: the figure checks not measured'))
        mine = len(runchecks.RUN)
        say('            time in the patched places: %.4f of the original' % (ck.times[0] / max(1, ck.times[1])))
        for k in sorted(c):
            if not k.endswith('!'):
                say('            %s: %d' % (k, c[k]))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:300]))
    if empty:
        if not dots_all:
            ok = False
            say('Verify    : no figure compared in any recording: nothing verified -> FAILED')
        else:                                   # a stretch with no figure says nothing of them: the others' measurements stand
            passed = {q['check'] for q in runchecks.RUN if q['status'] == 'pass'}
            runchecks.RUN[:] = [q for q in runchecks.RUN if not (q['status'] == 'not measured' and q['check'] in passed)]
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok


STATE_FRAMES = 9000                             # not-address: a short run takes its places from here
LONE_WHY = ('black outline dots beside a part that scenery covers: the original\'s masks clear every one of them '
            '(the screen is compared dot by dot), and the black sprite dot gives the same')
