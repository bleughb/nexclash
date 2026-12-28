"""Escape from the Planet of the Robot Monsters (Domark 1990, 128K) - engine 'escape_from_the_planet_of_the_robot_monsters': figures in
their own colours on Layer 2. Facts and decisions: games/escape_from_the_planet_of_the_robot_monsters.md; hooks: asm/..._hooks.asm;
places: docs/sites/... .json ("register": true; no game address stands in this module).

Every pass the game draws its records, far to near, into a buffer and copies that to the screen. The build leaves the figures out
of the buffer and puts them, in the same order, on a hidden Layer 2 picture that is shown right after the copy. Things that are part of
the room (desks, crates, doors, fences, gates, shadows, lift beams) stay the game's own drawing in the room's colours; where they
stand in front, their solid dots are taken off the figures.

verify() replays the recording on the original. Every pass (drawing, copy, cleaning of the buffer) and every other use of the copy
runs twice from the replay's state: the original's code, and the build's real code on a model of the Next (8K slots, the 128K's
paging port, Layer 2, speeds). Registers and memory must be the original's, the screen must hold the room with its own things, and
Layer 2 what the game's pictures, masks and order give, worked out here without the build's tables. The replay then goes on with
the registers the build leaves, so a register the game still needs would throw it off its track.
"""
import collections
import hashlib
import json
import os

from . import enginekit, figoutline, hooklib, hwaddr, runchecks, scenerypaint, sitetable, spritecheck, visiblecheck

GAME = 'escape_from_the_planet_of_the_robot_monsters'
T = sitetable.load(GAME)
S = lambda n: T.site('local.' + n)
PAGE = hwaddr.BANK_SIZE // 2
ORG = 0x2000                                    # not-address: slot 1, where the alternate ROM is seen
ALT_PAGE, DATA_PAGE = 24, 25                    # not-address: Next pages: the alternate ROM image, the hooks' data
TRANS, BLACK = 0xE3, 0x00                       # not-address: Layer 2 colours RRRGGGBB
TAIL, TAIL_ROOM = S('tail.room'), 256           # not-address: a length
BUF, LINES, WIDE, TOP = S('level.room') + 0x2500, 112, 32, 16       # not-address: the view's buffer behind the level's data; its size and place
COLS = 18                                       # a figure's picture with its margin
KINDS = ('jake', 'duke', 'robot', 'big_robot', 'hostage', 'pod', 'mine', 'ray', 'ring', 'smoke', 'sparks', 'item', 'points')
COLOUR = dict(zip(KINDS, (0xB6, 0x72, 0x92, 0x6D, 0xB1, 0x71, 0x8E, 0xDA, 0x92, 0x92, 0xD1, 0x8E, 0xDA)))    # not-address: Layer 2 colours
NAMES = dict(zip(KINDS, ('dark white', 'blue-grey', 'cool grey', 'mid grey', 'tan', 'sage', 'violet', 'ivory',
                         'cool grey', 'grey', 'skin', 'violet', 'ivory')))
INKS = bytes.fromhex('0002a0a21416b4b60003e0e71c1ffcff')          # the ULA's colours on the Next: ink 0-7, then bright
FIRST_INK = 3                                   # the first level's ink: the line's colour until the game paints a level
PARTS = ('body', 'inside', 'line', 'edge')      # lit dots; the mask's black; the lit ring round it; its outer dark dots
_FREE = [i for i in range(256) if i & 0x21 == 0x21]     # not-address: the lowest bits of green and blue
ENTRY = {(k, p): _FREE[len(PARTS) * i + j] for i, k in enumerate(KINDS) for j, p in enumerate(PARTS)}
BLACK_AT = _FREE[len(PARTS) * len(KINDS)]
# site, kind (None: part of the room), pictures, lines, bytes from one to the next, 32 dots wide
GROUPS = (('jake', 'jake', 15, 29, 116, 0), ('thrown_jake', 'jake', 3, 32, 128, 0), ('fall', 'jake', 1, 29, 116, 0),
          ('more_fall', 'jake', 4, 29, 120, 0), ('ladder_jake', 'jake', 2, 30, 120, 0), ('duke', 'duke', 15, 29, 116, 0),
          ('thrown_duke', 'duke', 3, 32, 128, 0), ('ladder_duke', 'duke', 2, 30, 120, 0), ('robot', 'robot', 6, 27, 108, 0),
          ('other_robot', 'robot', 6, 29, 116, 0), ('hostage', 'hostage', 3, 29, 116, 0), ('other_hostage', 'hostage', 1, 26, 104, 0),
          ('mine.flying', 'mine', 4, 23, 92, 0), ('mine.rolling', 'mine', 1, 16, 64, 0), ('grenade', 'mine', 1, 14, 56, 0),
          ('ray', 'ray', 10, 8, 32, 0), ('ring', 'ring', 6, 21, 84, 0), ('smoke', 'smoke', 4, 30, 120, 0), ('sparks', 'sparks', 3, 23, 92, 0),
          ('item', 'item', 2, 22, 88, 0), ('points', 'points', 1, 9, 36, 0), ('big_robot', 'big_robot', 4, 64, 256, 0),
          ('pod', 'pod', 3, 31, 124, 0), ('door', None, 2, 32, 128, 0), ('fence', None, 2, 28, 112, 0), ('gate', None, 2, 30, 120, 0),
          ('other_gate', None, 1, 16, 64, 0), ('shadow', None, 1, 8, 32, 0), ('beam', None, 3, 32, 128, 0), ('desk', None, 3, 29, 192, 1),
          ('crate', None, 2, 29, 192, 1), ('broken', None, 6, 25, 160, 1))
# pictures with a dithered shadow below the figure: (kind, number) -> its first line
SHADOWS = {('jake', 18): 25, ('jake', 19): 25, ('jake', 20): 25, ('jake', 21): 25, ('mine', 3): 15, ('mine', 5): 11,
           ('sparks', 0): 20, ('sparks', 1): 20, ('sparks', 2): 20}
HALVES = ('big_robot', 'ring')                  # one half of the thing: the other half stands beside it
POD_LEVEL, POD_AT = 10, 0x2DA                   # not-address: the level whose block holds 3 more pictures of a kind, and where in it
FALLS = ('fall', 'more_fall')                   # drawn for both players
DUKE_FALLS = 5                                  # the kind number of the second player's fall
JP, CALL = 0xC3, 0xCD                           # not-address: instructions
HOOKS = (('draw.entry', 'h_fig', JP), ('pass.copy', 'h_show', CALL), ('copy.entry', 'h_other', JP), ('over.black', 'h_black', CALL),
         ('level.paint', 'h_ink', CALL))
# T of the original's drawing of one record: a line, the rest; by dot shift, mirrored, black; then 32 dots wide, plain and mirrored
COSTS = ((144, 395), (297, 410), (196, 375), (356, 400), (136, 408), (225, 423), (162, 395), (258, 412), (175, -510), (290, -968))
COLOURS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'profiles', GAME + '_colours.json')
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(made='every kind has its own palette entries', kinds=KINDS, body=1, inside=2, outline=3,
                          entries={k: tuple(ENTRY[k, p] for p in PARTS) for k in KINDS}),
            'note': 'Key kind:picture:line:byte (kind as in "figures"; picture: its number among the kind\'s own; byte 0-1 from the left): '
                    '[its ink and mask bytes, its 8 colours RRRGGGBB; 0 = the figure\'s own colour, 256 = black]'}
scenery_map = scenerypaint.ula_map              # the room's colours are the screen's cells


def load_profile():
    return enginekit.load_profile(GAME)


def is_escape_from_the_planet_of_the_robot_monsters(snap):
    """The unpatched game's bytes at every named site, in a SkoolKit snapshot or a z80tonex one."""
    if getattr(snap, 'machine', None) is None and hasattr(snap, 'banks'):
        from types import SimpleNamespace
        if not getattr(snap, 'is128', False):
            return False
        snap = SimpleNamespace(machine='128K', memory=bytes(hwaddr.BANK_SIZE) + bytes(snap.banks[5])
                               + bytes(snap.banks[2]) + bytes(snap.banks[0]), banks=snap.banks)
    return T.accepts(snap)


# ---- pictures -------------------------------------------------------------------------------------------------------------
def groups(peek, bank6):
    """-> [(kind or None, number among the kind's own, address in play, lines, wide, bytes)]: every picture the game draws."""
    out, count = [], collections.Counter()
    tab = S('level.blocks') + 2 * POD_LEVEL
    pod = (peek(tab) + 256 * peek(tab + 1)) % hwaddr.BANK_SIZE + POD_AT
    rows = [(S('pic.' + g), kind, n, h, step, wide, None, g) for g, kind, n, h, step, wide in GROUPS]
    rows.append((S('level.room') + POD_AT, 'pod', 3, 32, 128, 0, pod, 'pod.level'))
    for first, kind, n, h, step, wide, own, g in rows:
        size = 8 * h - 40 if wide else 4 * h            # not-address: ten lines of a wide thing have no mask
        for i in range(n):
            a = first + step * i
            data = bytes(bank6[own + step * i + j] for j in range(size)) if own is not None else bytes(peek(a + j) for j in range(size))
            for k in ((kind, 'duke') if g in FALLS else (kind,)):
                out.append((k, count[k], a, h, wide, data))
                count[k] += 1
    return out


def dots(data, h, wide):
    """-> (ink, body) as sets of (x, y): what the game's masks and ink bytes give."""
    ink, body = set(), set()
    p = 0
    for y in range(h):
        if not wide:
            i, m = (data[p + 1], data[p]), (data[p + 3], data[p + 2])
            p += 4
        elif h - 18 <= y < h - 8:                       # not-address: these lines take the place of the buffer's
            q = data[p:p + 4]
            i, m = (q[1], q[0], q[3], q[2]), (255,) * 4
            p += 4
        else:
            q = data[p:p + 8]
            i, m = q[0::2], [255 - b for b in q[1::2]]
            p += 8
        for c, (a, b) in enumerate(zip(i, m)):
            for x in range(8):
                if a >> 7 - x & 1:
                    ink.add((8 * c + x, y))
                if (a | b) >> 7 - x & 1:
                    body.add((8 * c + x, y))
    return ink, body


def paint_entry(colour):
    """A painter's colour -> a palette entry that shows it, or the nearest one."""
    if colour > 255:                                    # not-address: black, as 0 is the figure's own colour
        return BLACK_AT
    c = colour - 2 if colour == TRANS else colour
    return c & ~0x01 if c & 0x21 == 0x21 else c         # not-address: the lowest bit of blue


def shape(ink, body, half=False):
    """A figure's dots by the picture's own bytes (lit: ink; dark: mask without ink) -> {part: dots}, and 'added'.
    line: the lit dots outside the dark line, reached from outside the figure through lit or empty dots (up, down, left, right; a
    one-dot gap in the dark line lets nothing in) and touching a dark dot: the ring the game shows in the floor's colour.
    body: the other lit dots. edge: the dark dots that meet the outside, the game's own dark line. inside: the other dark dots,
    and every dot of a shadow (a piece of the mask with no lit dot, or single dots dithered below the feet).
    added: dots outside the figure where a lit body dot would touch the scenery: black, ours, the only ones not in the picture.
    half: the picture is drawn beside another half of the same thing (HALVES): its left and right edges are not the outside."""
    left, shade = set(body), set()
    while left:
        piece = [left.pop()]
        for x, y in piece:                              # grows while it is read
            for at in [(x + i, y + j) for i in (-1, 0, 1) for j in (-1, 0, 1)]:
                if at in left:
                    left.discard(at)
                    piece.append(at)
        if ink.isdisjoint(piece):
            shade.update(piece)
    body, dark = body - shade, body - ink - shade
    near = lambda x, y: [(x + i, y + j) for i, j in figoutline.NEAR4]
    out = lambda q: q not in body and q not in shade and not (half and not 0 <= q[0] < 16)
    start = {p for p in ink if any(map(out, near(*p)))}
    gaps = {(x, y) for x, y in ink - start if {(x - 1, y), (x + 1, y)} <= dark or {(x, y - 1), (x, y + 1)} <= dark}
    reached, todo = set(start), list(start)
    for p in todo:                                      # grows while it is read
        for q in near(*p):
            if q in ink and q not in reached and q not in gaps:
                reached.add(q)
                todo.append(q)
    line = {(x, y) for x, y in reached if any((x + i, y + j) in dark for i in (-1, 0, 1) for j in (-1, 0, 1))}
    lit = ink - line
    edge = {p for p in dark if any(map(out, near(*p))) and any(q in body for q in near(*p))}
    added = {q for p in lit for q in near(*p) if out(q)}
    return {'body': lit, 'line': line, 'edge': edge, 'inside': dark - edge | shade, 'added': added}


def picture(kind, number, h, wide, data, outline, cmap, skip):
    """The bytes of a picture as the hooks copy them: a figure with its margin, a room thing as holes."""
    ink, body = dots(data, h, wide)
    if kind is None:
        return bytes(0 if (x, y) in body else skip for y in range(h) for x in range(32 if wide else 16))
    parts = shape(ink, body, kind in HALVES)
    solid = parts['body'] | parts['inside'] | parts['edge']
    px = bytearray(COLS * (h + 2))
    for y in range(h + 2):
        for x in range(COLS):
            at = (x - 1, y - 1)
            part = next((p for p in PARTS if at in parts[p]), None)
            if not outline and part == 'line':
                part = None
            if outline and at in parts['added']:
                part = 'edge'
            if part:
                px[COLS * y + x] = ENTRY[kind, part]
    for y in range(h):
        for b in range(2):
            paint = (cmap or {}).get('%s:%d:%d:%d' % (kind, number, y, b))
            for x, c in enumerate(paint[2] if paint else ()):
                if c and (8 * b + x, y) in solid:
                    px[COLS * (y + 1) + 8 * b + x + 1] = paint_entry(c)
    return bytes(px)


def load_colours():
    from . import coloursheet, recolour as rc
    return coloursheet.load(rc.build_colours_path(COLOURS))


# ---- the patch --------------------------------------------------------------------------------------------------------
class Patch:
    name = 'Robot Monsters figures -> two Layer 2 pictures in the game\'s own drawing order (hooks in the alternate ROM)'
    uses_printer_buffer = False
    keep_printer_buffer = True
    hook_page_data = b''
    tail_addr = TAIL                    # the tape version's prompts: never read in a 128K's memory

    def __init__(self, prof=None, outline=True, cmap=None, poke=None, bare=()):
        """outline False: no line round the figures (bare: these kinds only); poke: {label or (label, offset): bytes} for a broken build."""
        from .build import rom48
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        self.outline, self.bare = outline, bare
        self.cmap = load_colours() if cmap is None else cmap
        code = bytearray.fromhex(h['code'])
        code[y['h_fig.ink'] + 1 - ORG] = BLACK_AT
        at = y['v_follow'] - ORG
        code[at:at + len(KINDS)] = bytes(ENTRY[k, 'line'] for k in KINDS)
        for k, v in (poke or {}).items():
            at = (y[k] if isinstance(k, str) else y[k[0]] + k[1]) - ORG
            code[at:at + len(v)] = v
        self.code = bytes(code)
        self.regblock = ORG + len(code)
        self.slot1, self.altrom = (ALT_PAGE, self.regblock), (ORG, self.regblock + 20)
        page = bytearray(rom48()[PAGE:hwaddr.BANK_SIZE])
        page[:len(code)] = code
        self.page = bytes(page)
        self.stub_extra, self.setup_call = bytes.fromhex(h['setup']), y['setup']
        self.sites = []
        for name, sym, op in HOOKS:
            self.sites.append((S(name), T.expected('local.' + name)[:3], bytes((op,)) + y[sym].to_bytes(2, 'little')))
        self.extra_banks = {}

    def palette(self):
        pal = bytearray(range(256))
        for (k, p), i in ENTRY.items():
            pal[i] = COLOUR[k] if p == 'body' else INKS[FIRST_INK] if p == 'line' else BLACK
        pal[0], pal[BLACK_AT] = TRANS, BLACK
        return bytes(pal)

    def make(self, peek, bank6):
        """The data page and the pictures' pages from the unpatched game."""
        y, data = self.syms, bytearray(PAGE)
        put = lambda sym, b, off=0: data.__setitem__(slice(y[sym] + off, y[sym] + off + len(b)), b)
        w = lambda v: (v & 0xFFFF).to_bytes(2, 'little')                                # not-address: 16 bits
        art, recs, chunk, twin = [bytearray()], [], [0xFF] * y['CHUNKS'], {}
        for kind, n, a, h, wide, raw in sorted(groups(peek, bank6), key=lambda e: (e[2], e[0] == 'duke')):
            px = picture(kind, n, h, wide, raw, self.outline and kind not in self.bare, self.cmap, y['SKIP'])
            i = next((i for i, p in enumerate(art) if len(p) + len(px) <= PAGE), None)
            if i is None:
                i = len(art)
                art.append(bytearray())
            row = [a, (0x80 if kind is None else 0) | (0x40 if wide else 0), h, y['PG_ART'] + i, y['ART'] + len(art[i]), 0, len(raw)]   # not-address: flag bits
            art[i] += px
            if recs and recs[-1][0] == a:                                               # the second player's copy of a fall
                twin[len(recs) - 1] = row
            else:
                recs.append(row)
        for i, row in sorted(twin.items()):
            recs[i][1] |= 1 << y['F_DUKE']
            recs[i][5] = len(recs)
            recs.append(row)
        base = y['FROM']
        for i, (a, _f, _h, _p, _at, _t, size) in enumerate(recs[:len(recs) - len(twin)]):
            for c in range(a - base >> 5, (a + size - 1 - base >> 5) + 1):
                chunk[c] = i
        if len(recs) > (y['COST'] - y['RECS']) // 8 or len(art) > 16:                    # not-address: places in the page, pages
            raise ValueError('too many pictures')
        self.art = [bytes(p).ljust(PAGE, b'\0') for p in art]
        put('CHUNK', bytes(chunk))
        put('RECS', b''.join(w(a) + bytes((f, h, p)) + w(at) + bytes((t,)) for a, f, h, p, at, t, _s in recs))
        put('COST', b''.join(bytes((r // 2,)) + w(b // 4) for r, b in COSTS))
        put('PAL', self.palette())
        put('v_back', bytes((y['PG_L2'] + 4,)))
        put('v_box', w(y['boxb']))
        self.data = bytes(data)
        return self

    def apply(self, snap):
        if not is_escape_from_the_planet_of_the_robot_monsters(snap):
            raise ValueError('Not the supported Robot Monsters snapshot')
        n = hwaddr.BANK_SIZE
        ram = bytearray(bytes(n) + snap.banks[5] + snap.banks[2] + snap.banks[0])
        for a, old, _new in self.sites:
            if bytes(ram[a:a + 3]) != old:
                raise ValueError('unexpected code at %04X' % a)
        self.make(bytes(ram).__getitem__, bytes(snap.banks[6]))
        for a, _old, new in self.sites:
            ram[a:a + 3] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = (bytes(ram[k * n:k * n + n]) for k in (1, 2, 3))
        self.extra_banks = {ALT_PAGE // 2: self.page + self.data}
        self.extra_banks.update(self.artbanks())

    def artbanks(self):
        a = b''.join(self.art)
        n = hwaddr.BANK_SIZE
        a += bytes(-len(a) % n)
        return {self.syms['PG_ART'] // 2 + k // n: a[k:k + n] for k in range(0, len(a), n)}


class PlainPatch:
    """The conversion alone, its start-up tail at the same place as the sprite build's."""
    name, stub_extra, setup_call, hook_page_data, sites = 'plain conversion', b'', None, b'', []
    uses_printer_buffer, tail_addr = False, TAIL

    def __init__(self):
        self.extra_banks = {}

    def apply(self, snap):
        if not is_escape_from_the_planet_of_the_robot_monsters(snap):
            raise ValueError('Not the supported Robot Monsters snapshot')


def build(z80, out, name, say=print):
    from . import z80tonex as zt
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    ok, files, first = True, {}, None
    for key, suffix, p in (('Plain', '', PlainPatch()), ('Sprites', '_sprites', Patch()), ('No outline', '_nooutline', Patch(outline=False))):
        f = os.path.join(str(out), name + suffix + '.nex')
        zt.convert(str(z80), f, None, True, quiet=True, patch=p, keep_printer_buffer=True)
        bad = boot_check(f, z80, p)
        ok = ok and not bad
        files[key] = os.path.basename(f)
        first = p if key == 'Sprites' else first
        say('%-10s: %s  %s  boot %s' % (key, files[key], md5(f), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
    with open(os.path.join(str(out), name + '_outputs.json'), 'w') as f:
        json.dump({'default': files['Sprites'], 'plain': files['Plain'], 'toggles': dict(figoutline.toggle(files['No outline']))}, f, indent=1)
    return ok, first


def boot_check(nex, z80, patch):
    """Boot the .nex through its stub and tail, with and without NEXLOAD: paging as in the snapshot, every register and every RAM
    byte 0x4000-0xFFFF the snapshot's own (patched sites included) but for the tail's room."""
    import copy
    from . import nextboot, z80tonex as zt
    bad = []
    for nexload in (False, True):
        s = zt.Z80Snapshot(str(z80))
        copy.deepcopy(patch).apply(s)
        try:
            st = nextboot.boot(nex, s.pc, nexload=nexload, sysrom=nextboot.system_rom3()[0])
        except (ValueError, RuntimeError) as e:
            bad.append((nexload, 'boot never reached the game start', str(e)[:120]))
            continue
        R, mem = st['R'], st['mem']
        w = lambda h, l: R[h] * 256 + R[l]
        got = {'BC': w(2, 3), 'DE': w(4, 5), 'HL': w(6, 7), 'AF': w(0, 1), 'IX': w(8, 9), 'IY': w(10, 11), "BC'": w(18, 19),
               "DE'": w(20, 21), "HL'": w(22, 23), "AF'": w(16, 17), 'SP': R[12], 'I': R[14], 'IM': R[27], 'IFF': R[26],
               '7FFD': st['p7ffd'] & 0x3F}                         # not-address: port value
        exp = {'BC': s.bc, 'DE': s.de, 'HL': s.hl, 'AF': s.a * 256 + s.f, 'IX': s.ix, 'IY': s.iy, "BC'": s.bc_, "DE'": s.de_,
               "HL'": s.hl_, "AF'": s.a_ * 256 + s.f_, 'SP': s.sp, 'I': s.i, 'IM': s.im, 'IFF': s.iff1,
               '7FFD': s.port7ffd & 0x3F}                         # not-address: port value
        bad += [(nexload, 'register at the game start', k, got[k], exp[k]) for k in exp if got[k] != exp[k]]
        ram = bytes(hwaddr.BANK_SIZE) + bytes(s.banks[5]) + bytes(s.banks[2]) + bytes(s.banks[0])
        diffs = [a for a in range(hwaddr.SCREEN, len(ram)) if mem[a] != ram[a] and not TAIL <= a < TAIL + TAIL_ROOM]
        if diffs:
            bad.append((nexload, 'RAM at the game start differs', len(diffs), ['%04X' % a for a in diffs[:6]]))
    return bad


# ---- painting -----------------------------------------------------------------------------------------------------------
def colour_identity(peek):
    """The figures' own bytes, but for the last level's three (they are not in the memory a map is made from)."""
    b = hashlib.md5()
    for kind, n, a, h, wide, data in groups(peek, bytes(hwaddr.BANK_SIZE)):
        if kind is not None and a >= S('pic.item'):
            b.update(repr((kind, n, h, data)).encode())
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'robot-monsters-bytes-1: kind:picture:line:byte', 'inputs': b.hexdigest(),
            'geometry': None}


def _unfollowed(p, code):
    """The hooks' code but for the bytes a paint file clears: the line entries that follow the level."""
    at = p.syms['v_follow'] - ORG
    return bytes(code[:at]) + bytes(code[at + len(KINDS):len(p.code)])


def _built(nex):
    """A built sprite .nex -> (its banks, the unpatched game's bytes)."""
    from . import recolour as rc
    have, p = rc.banks(nex), Patch(cmap={})
    if not {5, 2, 0, 6, ALT_PAGE // 2, p.syms['PG_ART'] // 2} <= set(have) or bytes(_unfollowed(p, have[ALT_PAGE // 2])) != _unfollowed(p, p.code):
        raise ValueError('not this version\'s Robot Monsters sprite build')
    built, fix = rc.nex_peek(nex), {}
    for a, old, new in p.sites:
        if bytes(built(a + k) for k in range(3)) != new:
            raise ValueError("patch site 0x%04X does not hold this build's hook" % a)
        fix.update({a + k: b for k, b in enumerate(old)})
    return have, lambda a: fix.get(a, built(a))


# the colours a "figures" section names, 1-15: 1 = the figure's own, 2 and 3 black (inside, outline), then white, dark white, dark red, red,
# orange, yellow, green, dark green, cyan, blue, dark magenta, magenta
PAINTS = (None, BLACK, BLACK, 0xFF, 0xB6, 0xA0, 0xE0, 0xF0, 0xFC, 0x1C, 0x14, 0x1F, 0x03, 0xA2, 0xE7)                # not-address: RRRGGGBB


def dress_figures(nex, rules):
    """A paint file's "figures" section on a built sprite .nex: every kind's body, inside and outline are palette entries of its own;
    without an outline its dots are open in the pictures, with one they are the pictures' own again."""
    from . import figpaint, recolour as rc
    have, peek = _built(nex)
    full = Patch(cmap={}).make(peek, bytes(have[6])).artbanks()
    y = Patch(cmap={}).syms
    if any(':' in k for k in rules):
        raise ValueError('figures: a whole kind takes a colour here; one picture is painted byte by byte ("entries")')
    bare = Patch(cmap={}, outline=False).make(peek, bytes(have[6])).artbanks()
    out = {b: bytearray(have[b]) for b in (ALT_PAGE // 2, *full)}
    built = Patch(cmap={}).palette()
    for k in KINDS:
        rule = figpaint.rule_for(rules, k)
        for part, places in (('body', ('body',)), ('inside', ('inside',)), ('outline', ('line', 'edge'))):
            if part not in rule:
                continue
            n, entries = rule[part], [ENTRY[k, p] for p in places]
            for e in entries:                           # an outline that goes takes its colour with it: the build's own again
                colour = built[e] if part == 'outline' and not n else BLACK if not n else COLOUR[k] if n == 1 else PAINTS[n - 1]
                out[ALT_PAGE // 2][PAGE + y['PAL'] + e] = colour
            if part != 'outline':
                continue
            # a ring of a colour of its own no longer follows the level
            out[ALT_PAGE // 2][y['v_follow'] - ORG + KINDS.index(k)] = 0 if n else ENTRY[k, 'line']
            for b in full:                              # without an outline: the ring and our dots open, the game's dark line stays
                out[b] = bytearray(v if o not in entries or z == o else (o if n else z) for v, o, z in zip(out[b], full[b], bare[b]))
    return rc.splice(nex, {b: bytes(v) for b, v in out.items()})[0]


def recolour(nex, cmap):
    """Built sprite .nex bytes + colour map -> (new .nex bytes, info). Only the pictures change."""
    from .recolour import splice
    have, peek = _built(nex)
    for outline in (True, False):
        old = Patch(cmap={}, outline=outline).make(peek, bytes(have[6])).artbanks()
        if all(bytes(have[b]) == v for b, v in old.items()):
            break
    else:
        raise ValueError("the pictures differ from this version's (rebuild with nexclash.py auto)")
    banks = Patch(cmap=cmap, outline=outline).make(peek, bytes(have[6])).artbanks()
    out, changed = splice(nex, banks)
    used = sum(1 for k in cmap if k.count(':') == 3)
    return out, {'banks changed': changed, 'map entries used': used, 'map entries ignored': len(cmap) - used}


# ---- the machines -------------------------------------------------------------------------------------------------------
RA, RF, RB, RC, RD, RE, RH, RL, RIX, RSP, RPC, RT, RIFF = 0, 1, 2, 3, 4, 5, 6, 7, 8, 12, 24, 25, 26      # not-address: SkoolKit's register numbers
MAIN = tuple(range(8)) + tuple(range(18, 24))           # AF, BC, DE, HL and the second BC, DE, HL
KEPT = (8, 9, 10, 11, RSP, 14)                          # IX, IY, SP, I
CMP = MAIN + KEPT + (RIFF,)                             # not compared: T, R, MEMPTR; A', F': the drawer leaves them as they fall (verify swaps them in)
ALL = 0x10000                                           # not-address: 64K
FAST28 = 6.4                                            # 28 MHz with memory that waits: what the hooks count with
P = {n: S(n) for n in ('pass.draw', 'pass.copy', 'pass.copied', 'pass.cleaned', 'draw.list', 'draw.entry', 'copy.entry', 'over.black', 'draw.next', 'level.paint')}


class Next(hooklib.NextModel):
    """NextRegs, the 8K slots, the 128K's paging port, Layer 2 with its window and scroll."""

    def __init__(self, sim, pages, **k):
        self.pages, self.slot = pages, {0: 0xFF, 2: 10, 3: 11, 4: 4, 5: 5, 6: 0, 7: 1}          # not-address: Next pages; 0xFF: the ROM
        self.colours, self.pal_at, self.clip, self.clip_at, self.shows = [0] * 256, 0, [0] * 4, 0, False
        hooklib.NextModel.__init__(self, sim, fast=FAST28, rom=(ORG, ORG + PAGE), **k)

    def put(self, s, v):
        m, at = self.sim.memory, slice(s * PAGE, s * PAGE + PAGE)
        if s not in self.slot or v != 0xFF and (v not in self.pages or v in self.slot.values() and v != self.slot[s]):     # not-address: the ROM
            self.c['an unknown page, or one page in two slots!'] += 1
        elif v != self.slot[s]:
            if self.slot[s] != 0xFF:                        # not-address: the ROM
                self.pages[self.slot[s]] = m[at]
            m[at] = self.pages[v]
            self.slot[s] = v

    def nextreg(self, reg, v):
        if hwaddr.NR_MMU0 <= reg < hwaddr.NR_MMU0 + 8:
            self.put(reg - hwaddr.NR_MMU0, v)
        elif reg == 0x1C:                                   # not-address: NextReg numbers
            self.clip_at = 0
        elif reg == 0x18:
            self.clip[self.clip_at] = v
            self.clip_at = self.clip_at + 1 & 3
        elif reg == 0x40:                                   # not-address: NextReg numbers: the palette's index and value
            self.pal_at = v
        elif reg == 0x41:                                   # not-address
            self.colours[self.pal_at] = v
            self.pal_at = self.pal_at + 1 & 255              # not-address
        hooklib.NextModel.nextreg(self, reg, v)

    def write_port(self, regs, port, value, *x):
        if port == hwaddr.PORT_LAYER2:
            self.shows = bool(value & 2)
            if value & ~2:
                self.c['a Layer 2 mapping!'] += 1
        elif not port & 0x8002:                             # not-address: the 128K's paging port, partly decoded; the ROM comes back too
            bank = value & 7
            for s, v in ((0, 0xFF), (6, 2 * bank), (7, 2 * bank + 1)):
                if v != self.slot[s]:
                    self.put(s, v)
        else:
            hooklib.NextModel.write_port(self, regs, port, value, *x)


class Paging:
    """The original's paging port."""

    def __init__(self, sim, pages):
        self.sim, self.pages, self.bank = sim, pages, 0

    def read_port(self, regs, port):
        return 0xFF                                         # not-address: no key

    def write_port(self, regs, port, value, *x):
        if not port & 0x8002 and value & 7 != self.bank:    # not-address: the 128K's paging port
            m, n = self.sim.memory, 6 * PAGE
            for i in (0, 1):
                at = slice(n + i * PAGE, n + i * PAGE + PAGE)
                self.pages[2 * self.bank + i] = m[at]
                m[at] = self.pages[2 * (value & 7) + i]
            self.bank = value & 7


class Machine:
    """The original (patch None) or the build from the same memory and registers."""

    def __init__(self, patch, mem, banks, speed=0):
        from .build import rom48
        from .sk import rw_simulator
        from skoolkit.simulator import Simulator
        rom = rom48()
        self.patch, self.caller, self.bad, self.guard = patch, speed, [], False
        self.sim = (Simulator if patch is None else rw_simulator())(list(rom) + list(mem[hwaddr.SCREEN:ALL]), dict())
        self.mem, self.R, self.nx, self.pages = self.sim.memory, self.sim.registers, None, {0: None, 1: None}
        for b, v in banks.items():
            if b not in (0, 2, 5):
                self.pages[2 * b], self.pages[2 * b + 1] = list(v[:PAGE]), list(v[PAGE:])
        if patch is None:
            self.port = Paging(self.sim, self.pages)
            self.sim.set_tracer(self.port)
            return
        y = patch.syms
        self.sim.low_writes = True
        self.pages.update({y['PG_L2'] + i: [0] * PAGE for i in range(9)})         # not-address: one page behind them is mapped, never written
        self.pages.update({y['PG_ART'] + i: list(p) for i, p in enumerate(patch.art)})
        self.pages.update({0xFF: list(rom[:PAGE]), DATA_PAGE: list(patch.data), 4: None, 5: None, 10: None, 11: None})      # not-address: pages
        self.mem[ORG:ORG + PAGE] = list(patch.page)
        self.nx = Next(self.sim, self.pages, speed=speed)
        self.nx.colours = list(patch.data[y['PAL']:y['PAL'] + 256])             # as the set-up writes them
        self.y, self.wait = y, y['h_show.neg_wait']
        self.sites = [(a, list(new)) for a, _o, new in patch.sites]

    def load(self, mem, regs, music):
        """The original's memory and registers. music: the player's bank."""
        self.mem[hwaddr.SCREEN:ALL] = mem[hwaddr.SCREEN:ALL]
        self.pages[8], self.pages[9] = list(music[:PAGE]), list(music[PAGE:])           # not-address: bank 4
        t = self.R[RT]
        self.R[:] = list(regs)[:len(self.R)]
        self.R[RT] = t
        if self.patch is not None:
            for a, new in self.sites:
                self.mem[a:a + 3] = new

    def now(self):
        return self.nx.now() if self.nx else self.R[RT]

    def data(self, sym, n=1):
        """n bytes of the hooks' data page."""
        a = self.y[sym]
        return (self.mem if self.nx.slot[0] == DATA_PAGE else self.pages[DATA_PAGE])[a:a + n]

    def interrupt(self):
        """The game's IM 2 handler from here to its RET."""
        R, m, nx = self.R, self.mem, self.nx
        if nx is not None and (nx.slot[0], nx.slot[5], nx.slot[6], nx.slot[7]) != (0xFF, 5, 0, 1):      # not-address: the game's own paging
            self.bad.append('interrupt: the hooks\' paging is on (%s)' % nx.slot)
            return
        sp, back, v = R[RSP], R[RPC], 256 * R[14] + 255     # not-address: the vector
        R[RSP] = sp - 2 & 0xFFFF                            # not-address: 16 bits
        m[R[RSP]], m[R[RSP] + 1] = back & 255, back >> 8
        R[RPC], R[RIFF] = m[v] + 256 * m[v + 1], 0
        for _n in range(400000):                            # not-address: an instruction budget
            if R[RPC] == back and R[RSP] == sp:
                return
            self.sim.opcodes[m[R[RPC]]]()
        self.bad.append('interrupt: the handler does not come back')

    def run(self, stop, sp, limit=4000000, see=None, inject=None):
        """On to stop with this stack pointer -> T at 3.5 MHz, or None. see: called at the drawer's record. inject: an interrupt at the first
        place from that instruction on that lets it in."""
        R, ops, m = self.R, self.sim.opcodes, self.mem
        t0, at, wait = self.now(), P['draw.entry'], getattr(self, 'wait', -1)
        held = []
        for n in range(limit):                              # not-address: an instruction budget
            pc = R[RPC]
            if pc == stop and R[RSP] == sp:
                return self.now() - t0
            if pc == at and see:
                see(R, m)
            if wait > 0 and pc == wait + 2 and R[RIFF] and not held:        # behind the loop's first two instructions
                held.append(pc)                             # the original's drawing loses most interrupts, so must the wait
                self.bad.append('the wait lets interrupts in')
            if pc == wait and inject is None:               # the hook's waiting loop: its rounds but the last few in one go
                k = (256 * R[RH] + R[RL]) // 4 - 3          # not-address: units a round
                if k > 0 and m[wait + 4] == 0xDA:           # not-address: JP C: the loop is whole
                    hl = 256 * R[RH] + R[RL] - 4 * k
                    R[RH], R[RL] = hl >> 8, hl & 255
                    R[RT] += 32 * k
            if inject is not None and n >= inject and R[RIFF]:
                inject = None
                self.interrupt()
            ops[m[pc]]()
        return None

    def view(self):
        """Layer 2 as the registers show it: 192 x 256 palette entries (0 = nothing)."""
        nx, np = self.nx, _np()
        a = np.zeros((192, 256), np.uint8)
        if nx.shows and not nx.nr.get(0x15, 0) & 0x1C:      # not-address: NextReg 0x15: Layer 2 on top
            first = 2 * nx.nr.get(0x12, 0)                  # not-address: NextReg 0x12: its 16K bank
            sheet = np.array([v for i in range(4) for v in self.pages[first + i]], np.uint8).reshape(128, 256)
            x1, x2, y1, y2 = nx.clip
            for y in range(y1, y2 + 1):
                r = (y + nx.nr.get(0x17, 0)) % 192          # not-address: the scroll register
                if r < 128:
                    a[y, x1:x2 + 1] = sheet[r, x1:x2 + 1]
                else:
                    self.bad.append('a line behind the picture is on show')
        return a


def _np():
    import numpy
    return numpy


# ---- what the original shows, from its own records, masks and order ----------------------------------------------------------
class Truth:
    """The records of one drawing -> the room with its things (bits), the figures (palette entries), and both as one picture (bits)."""

    def __init__(self):
        self.c, self.cache, self.found = collections.Counter(), {}, {}
        self.items, self.unknown = [], []
        self.who = None                                     # the figure (1..) on each dot of the last paint

    def begin(self, mem):
        self.items, self.unknown = [], []

    def _decoded(self, mem, start, h, wide, kind):
        """-> (ink, body, entries, mask): the whole picture in memory, a figure with a margin of one dot all round."""
        np = _np()
        raw = bytes(mem[start:start + (8 * h - 40 if wide else 4 * h)])                 # not-address: ten lines have no mask
        key = start, kind, raw
        if key not in self.cache:
            b = np.frombuffer(raw, np.uint8)
            if wide:
                p = b[:8 * (h - 18)].reshape(-1, 8), b[8 * (h - 18):8 * (h - 18) + 40].reshape(10, 4), b[8 * (h - 18) + 40:].reshape(8, 8)
                ink = np.vstack((p[0][:, ::2], p[1][:, [1, 0, 3, 2]], p[2][:, ::2]))
                mask = np.vstack((~p[0][:, 1::2], np.full((10, 4), 255, np.uint8), ~p[2][:, 1::2]))
            else:
                b = b.reshape(h, 4)
                ink, mask = b[:, [1, 0]], b[:, [3, 2]]
            ink, mask = np.unpackbits(ink, axis=1) == 1, np.unpackbits(mask, axis=1) == 1
            body = ink | mask
            entry = None
            if kind:
                pts = lambda a: {(int(x), int(y)) for y, x in zip(*np.nonzero(a))}
                parts = shape(pts(ink), pts(body), kind in HALVES)
                entry = np.zeros((h + 2, COLS), np.uint8)
                for part, at in [('edge', parts['added'])] + [(p, parts[p]) for p in PARTS]:
                    for x, y in at:
                        entry[y + 1, x + 1] = ENTRY[kind, part]
            self.cache[key] = ink, body, entry, mask
        return self.cache[key]

    def places(self, mem):
        """Address -> (kind, first line's address, lines, wide), from the table of the game's pictures."""
        if not self.found:
            for kind, _n, a, h, wide, data in groups(mem.__getitem__, bytes(hwaddr.BANK_SIZE)):
                for k in range(0, len(data), 4):
                    self.found.setdefault(a + k, (kind, a, h, wide))
        return self.found

    def see(self, R, mem):
        """The drawer has a record in IX."""
        ix = 256 * R[RIX] + R[RIX + 1]
        r = mem[ix:ix + 14]                                 # not-address: a record's fields
        wide = r[12] >> 1 & 1
        if not wide and r[12] & 4:
            return
        a = r[7] & 0xFE | r[8] << 8                         # not-address: bit 0 of the address turns the picture round
        rows, at = r[9] if wide else r[13], self.places(mem).get(a)
        if at is None or at[3] != wide:
            self.unknown.append(a)
            return
        kind, start, h, _w = at
        if kind == 'jake' and r[6] == DUKE_FALLS:
            kind = 'duke'
        top = a - start >> 2
        if top + rows > h or not rows or wide and top:
            self.unknown.append(a)
            return
        black = not wide and r[12] >> 4 & 1
        ink, body, entry, mask = (None if q is None else q[top:top + rows] if i != 2 else q
                                  for i, q in enumerate(self._decoded(mem, start, h, wide, kind)))
        shade = mask if black else body                     # all black: the game leaves out the ink, also where no mask stands under it
        y, x = r[4], r[3] & (0xF8 if wide else 0xFE)        # not-address: a wide thing stands on whole cells
        if entry is not None:
            lo, hi = top + (top > 0), top + rows + 1 + (top + rows == h)
            entry = entry[lo:hi]
            if black:
                entry = _np().where(entry > 0, BLACK_AT, 0).astype(_np().uint8)
        if black:
            ink = _np().zeros_like(ink)
        if r[7] & 1 or not wide and r[12] & 8:
            ink, body, shade = ink[:, ::-1], body[:, ::-1], shade[:, ::-1]
            entry = None if entry is None else entry[:, ::-1]
        self.items.append((kind, x, y, ink, body, entry, y - (top == 0), shade))
        self.c['figures' if kind else 'room things'] += 1

    def paint(self, buf):
        """buf: the view's buffer before the drawing -> (room, figures, all) of 112 x 256"""
        np = _np()
        pad = 80                                            # not-address: room for what stands over an edge
        whole = lambda v, t: np.pad(v, ((pad, pad), (pad, pad))).astype(t)
        clean = np.unpackbits(np.array(buf, np.uint8).reshape(LINES, WIDE), axis=1)
        room, both, own = whole(clean, np.uint8), whole(clean, np.uint8), whole(np.zeros_like(clean), np.uint8)
        who = whole(np.zeros_like(clean), np.int32)
        for i, (kind, x, y, ink, body, entry, top, shade) in enumerate(self.items):
            at = slice(y + pad, y + pad + ink.shape[0]), slice(x + pad, x + pad + ink.shape[1])
            both[at][shade] = ink[shade]
            if kind and not x:
                continue                                    # whole in the dark columns
            if kind:
                e = slice(top + pad, top + pad + entry.shape[0]), slice(x - 1 + pad, x - 1 + pad + COLS)
                own[e][entry > 0] = entry[entry > 0]
                who[e][entry > 0] = i + 1
            else:
                room[at][shade] = ink[shade]
                own[at][body] = 0
                who[at][body] = 0
        cut = slice(pad, pad + LINES), slice(pad, pad + 256)
        self.who = who[cut]
        return room[cut], own[cut], both[cut]


_ROWS = []


def bitmap(mem, first):
    """The 112 lines from that one of the screen: 112 x 256 bits."""
    if not _ROWS:
        for y in range(192):
            a = hwaddr.SCREEN + ((y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2)      # not-address: the screen's line order
            _ROWS.append(slice(a, a + 32))
    np = _np()
    return np.unpackbits(np.array([mem[_ROWS[first + y]] for y in range(LINES)], np.uint8), axis=1)


SLOW, LAG = 1.012, 12000                                # a run of passes against the original's; T the build may ever be behind, and a five-hundredth of the time
SHOWN = slice(16, 240)                                  # not-address: the columns with colour cells of their own
EVENTS = ('pass', 'copy', 'black')


class Pair:
    def __init__(self, patch, mem, banks, speed=0):
        self.o, self.b, self.truth = Machine(None, mem, banks, speed), Machine(patch, mem, banks, speed), Truth()
        self.o_all, self.b_all, self.lag, self.worst, self.n, self.view = 0.0, 0.0, 0.0, [9.0, 0.0], 0, None
        self.seen, self.frame = spritecheck.Passes(), 0
        at = S('copy.rest') + 2
        self.saved = mem[at] + 256 * mem[at + 1]            # where the copy keeps SP: the build calls it from one place deeper

    def load(self, mem, regs, music):
        for q in (self.o, self.b):
            q.load(mem, regs, music)

    def step(self, kind, stop, sp, inject=None):
        """Both machines from the loaded state to there -> problems."""
        o, b, out = self.o, self.b, []
        before = o.mem[BUF:BUF + LINES * WIDE]
        self.truth.begin(o.mem)
        miss = b.data('v_miss')[0]
        to = o.run(stop, sp, see=self.truth.see)
        tb = b.run(stop, sp, inject=inject)
        if to is None or tb is None:
            return ['%s: the %s does not come to its end' % (kind, 'original' if to is None else 'build')]
        bad = b.bad + ['%s: %s' % (kind, k) for k in b.nx.c if k.endswith('!')]
        b.bad = []
        b.nx.c.clear()
        out += bad
        if b.nx.nr[7] & 3 != b.caller:
            out.append('%s: the speed is not the caller\'s' % kind)
        if (b.nx.slot[0], b.nx.slot[5], b.nx.slot[6], b.nx.slot[7]) != (0xFF, 5, 2 * o.port.bank, 2 * o.port.bank + 1):     # not-address: pages
            out.append('%s: the paging is not the game\'s' % kind)
        wrong = [r for r in CMP if o.R[r] != b.R[r]]
        if wrong:
            out.append('%s: registers %s' % (kind, wrong))
        np = _np()
        if kind == 'pass':
            out += self.shown(before, miss)
            if inject is None:
                self.o_all, self.b_all, self.n = self.o_all + to, self.b_all + tb, self.n + 1
                self.lag = max(self.lag, self.b_all - self.o_all)
                self.worst = [min(self.worst[0], tb / to), max(self.worst[1], tb / to)]
        elif b.nx.shows and kind != 'paint':
            out.append('%s: Layer 2 is still on' % kind)
        x, y = np.array(o.mem[hwaddr.SCREEN:ALL], np.uint8), np.array(b.mem[hwaddr.SCREEN:ALL], np.uint8)
        d = np.nonzero(x != y)[0] + hwaddr.SCREEN
        left = [a for a in d.tolist() if not self.allowed(kind, a)]
        if left:
            out.append('%s: memory (%d, %s)' % (kind, len(left), ['%04X' % a for a in left[:6]]))
        return out

    def allowed(self, kind, a):
        """What may differ behind a pass: the hooked places, dead stack, the drawer's own notes in its code, the view on the screen (compared
        as a picture), the buffer's columns that no colour cell shows."""
        if any(s <= a < s + 3 for s, _n in self.b.sites) or self.o.R[RSP] - 200 <= a < self.o.R[RSP]:                   # not-address: dead stack
            return True
        if kind != 'pass':
            return False
        if a - P['draw.next'] in range(0x400) or a in range(self.saved, self.saved + 2):        # not-address: the drawer's length
            return True
        if BUF <= a < BUF + LINES * WIDE:
            return a & 31 in (0, 1, 30, 31)
        return hwaddr.SCREEN <= a < hwaddr.SCREEN + 0x1800  # not-address: the lines, compared as pictures

    def shown(self, before, miss):
        """The pictures of this pass against the original's."""
        np, o, b, t, out = _np(), self.o, self.b, self.truth, []
        low = o.mem[S('copy.shift') + 1] // 2
        room, figures, both = t.paint(before)
        got = bitmap(o.mem, TOP + low)
        if (got != both)[:, SHOWN].any():
            out.append('model: the original shows something else (%d dots)' % (got != both)[:, SHOWN].sum())
        n = (bitmap(b.mem, TOP + low) != room)[:, SHOWN].sum()
        if n:
            out.append('room: the screen is not the room (%d dots)' % n)
        rest = [y for y in range(192) if not TOP + low <= y < TOP + low + LINES]
        if any(o.mem[_ROWS[y]] != b.mem[_ROWS[y]] for y in rest):
            out.append('room: the lines round the view differ')
        self.view = b.view()
        out += b.bad
        b.bad = []
        want = np.zeros((192, 256), np.uint8)
        want[TOP + low:TOP + low + LINES, SHOWN] = figures[:, SHOWN]
        n = int((self.view != want).sum())
        if n:
            out.append('figures: Layer 2 is not the figures (%d dots)' % n)
        self.figures_seen(want, low)
        if not b.nx.shows:
            out.append('figures: Layer 2 is off')
        if b.data('v_miss')[0] != miss or t.unknown:
            out.append('no picture: shown without one (%s)' % ['%04X' % a for a in t.unknown[:4]])
        for y in range(TOP // 8, TOP // 8 + LINES // 8):
            a = hwaddr.ATTR + 32 * y
            if any(o.mem[a + x] & 7 != o.mem[a + x] >> 3 & 7 for x in (0, 1, 30, 31)):
                out.append('edge: a column of cells beside the view is lit')
                break
        self.want = want
        return out

    def figures_seen(self, want, low):
        """The original's figures with a dot on show (one without a known picture too), and those whose own dots Layer 2 holds."""
        t = self.truth
        cut = slice(TOP + low, TOP + low + LINES), SHOWN
        who, have, mine = t.who[:, SHOWN], self.view[cut], want[cut]
        on = [i for i in range(len(t.items)) if (who == i + 1).any()]
        full = [i for i in on if (have[who == i + 1] == mine[who == i + 1]).all()]
        self.seen.add(self.frame, on + ['%04X' % a for a in t.unknown], full)


def hook_times(checker):
    """-> T of the original and of the build in every hooked stretch so far"""
    p = checker.pair
    return (p.o_all, p.b_all) if p else (0, 0)


def flat(mem):
    m = getattr(mem, 'memory', None)                        # a 128K's memory: the four banks in place
    return [b for k in m[:4] for b in k] if m else mem


def verify(patch, rzx_path, stop=None, collect=0, progress=None, seen=None):
    """-> (Counter, examples, states of passes for the unit cases, the Pair)"""
    from .simrun import play_rzx
    c, ex, states = collections.Counter(), collections.defaultdict(list), []
    inter = {a + k for a, _o, _n in patch.sites for k in (1, 2)}
    begin, copy, black = P['pass.draw'], P['copy.entry'], P['over.black']

    class H:
        frame, pair, last, then = 0, None, 0, None

        def on_sim(h, sim):
            h.R, h.mem = sim.registers, sim.memory

        def fail(h, w):
            k = w.split(' (')[0]
            c[k + '!'] += 1
            if len(ex[k]) < 4:
                ex[k].append((h.frame, w[:200]))

        def on_desync(h, *a):
            h.fail('replay: it lost its track (%s)' % (a[:2],))

        def on_frame(h, n):
            h.frame = n
            if progress and n % 1000 == 0:
                progress(n, c)

        def before(h, pc):
            if h.then and pc == P['pass.cleaned'] and h.R[RSP] == h.then[0]:
                for r, v in zip(MAIN + (16, 17), h.then[1]):                # not-address: A', F'
                    h.R[r] = v                              # the replay goes on with the build's registers
                h.then = None
            last, h.last = h.last, pc
            if pc in inter and pc < 0xC000 and not 0 < pc - last < 3 and last not in inter:                   # not-address: bank 0 is not always there
                h.fail('jump: into a patched instruction (%04X %04X)' % (last, pc))
            if pc != begin and pc != copy and pc != black:
                return
            banks = h.mem.banks
            if pc >= 0xC000 and h.mem.memory[3] is not banks[0]:            # not-address: another bank's code at that address
                return
            sp = h.R[RSP]
            back = h.mem[sp] + 256 * h.mem[sp + 1]
            if pc == copy and back == P['pass.copied']:
                return                                      # part of a pass
            mem = flat(h.mem)
            if h.pair is None:
                patch.make(mem.__getitem__, bytes(banks[6]))
                h.pair = Pair(patch, mem, {i: v for i, v in enumerate(banks) if v})
                h.pair.b.nx.shows = False
                h.pair.seen = h.pair.seen if seen is None else seen
            kind = 'pass' if pc == begin else 'copy' if pc == copy else 'black'
            c['%s events' % kind] += 1
            if kind == 'pass' and collect and len(states) < collect and c['pass events'] % 97 == 1:       # not-address: a stride
                states.append((list(h.R), bytes(mem), [bytes(v) if v else None for v in banks]))
            h.pair.load(mem, h.R, banks[4])
            h.pair.frame = h.frame
            goal = (P['pass.cleaned'], sp) if kind == 'pass' else (back, sp + 2) if kind == 'copy' else (black + 3, sp)
            for w in h.pair.step(kind, *goal):
                h.fail(w)
            if kind == 'pass':
                h.then = sp, [h.pair.b.R[r] for r in MAIN + (16, 17)]       # not-address: A', F'
                k = h.pair.want > 0
                c['figure dots compared'] += int(k.sum())
                c['visible colour cells checked'] += int(k.reshape(24, 8, 32, 8).any(axis=(1, 3)).sum())

    h = H()
    c['frames'] = play_rzx(rzx_path, h, stop=stop)
    if h.pair:
        c.update(h.pair.truth.c)
        c['picture forms seen'] = len(h.pair.truth.cache)
        p = h.pair
        if p.n and p.b_all > p.o_all * SLOW:
            h.fail('time: the build is slower (%.4f)' % (p.o_all / p.b_all))
        if p.n and p.b_all < p.o_all / SLOW - LAG:
            h.fail('time: the build is faster (%.4f)' % (p.o_all / p.b_all))
        if p.lag > LAG + p.o_all / 500:                 # not-address: a five-hundredth of the time
            h.fail('time: the build falls behind (%d T)' % p.lag)
    return c, dict(ex), states, h.pair


# ---- unit cases --------------------------------------------------------------------------------------------------------------
class Bench:
    """Passes made up from a state of the recording: the game's own drawer with records of our choice."""

    def __init__(self, patch, state, speed=0):
        self.regs, ram, self.banks = state
        self.mem = list(ram)
        patch.make(self.mem.__getitem__, self.banks[6])
        self.patch, self.why = patch, []
        self.pair = Pair(patch, self.mem, {i: v for i, v in enumerate(self.banks) if v}, speed)
        at, w = P['draw.list'], lambda a: self.mem[a] + 256 * self.mem[a + 1]
        self.owed = self.lines = 0
        self.order, self.count, self.table = w(at + 11), w(at + 14), 256 * self.mem[at + 31]            # not-address: operands in the drawer

    def go(self, records=None, pc=None, goal=None, kind='pass', inject=None, shift=0, poke=()):
        """records: (kind, first line's address, x, y, lines, lines drawn, flags, turned round) far to near; None: the state's own"""
        mem, regs = list(self.mem), list(self.regs)
        if records is not None:
            at = S('clean.entry') + 10                      # not-address: LD HL,n: the marks of the view's 49 tiles
            marks = mem[at] + 256 * mem[at + 1]
            mem[marks:marks + 49] = [0] * 49                # not-address: all to be drawn anew
            mem[self.count] = len(records)
            for i, r in enumerate(records):
                at = TAIL + 14 * (i % 16)                   # not-address: a record's bytes
                kind_no, a, x, y, h, rows, flags, turn = r
                mem[at:at + 14] = [0, 0, 0, x, y, 0, kind_no, a & 0xFE | turn, a >> 8, h, 0, 0, flags, rows]
                mem[self.order + 2 * i], mem[self.order + 2 * i + 1] = i, 0x80 + 2 * i          # not-address: places in the table
                mem[self.table + 0x80 + 2 * i], mem[self.table + 0x81 + 2 * i] = at & 255, at >> 8
        mem[S('copy.shift') + 1] = shift
        for a, v in poke:
            mem[a] = v
        sp = regs[RSP]
        if kind == 'copy':                                  # another user of the copy
            sp -= 2
            mem[sp], mem[sp + 1] = STOPAT & 255, STOPAT >> 8
        regs[RSP], regs[RPC] = sp, pc or P['pass.draw']
        self.pair.load(mem, regs, self.banks[4])
        before = self.pair.b.now(), self.pair.o.now()
        self.why += self.pair.step(kind, *(goal or (P['pass.cleaned'], sp)), inject=inject)
        if kind == 'pass' and inject is None:
            d = (self.pair.b.now() - before[0]) - (self.pair.o.now() - before[1])
            owed, self.owed = self.owed, self.debt()
            d += self.owed - owed                           # what the hooks know they are behind
            lines = sum(len(i[3]) + 2 for i in self.pair.truth.items if i[0])
            d += 36 * (lines - self.lines)                  # not-address: T a line: this pass pays for its clearing, which the next one does
            self.lines = lines
            if abs(d) > 5000:                               # not-address: T
                self.why.append('time: a pass takes %d T more than the original\'s and the hooks do not know it' % d)

    def debt(self):
        lo, hi = self.pair.b.data('v_debt', 2)
        return 8 * (lo + 256 * hi - (hi > 127) * ALL)       # not-address: a signed word


STOPAT = 0x5BFC                                             # not-address: a return address of a unit case, never run


class Enough(Exception):
    """A broken build has been caught."""


def unit_tests(patch, states, few=False):
    """Cases the recording misses -> Counter; failures end in FAIL!"""
    u = collections.Counter()

    def done(name, bench):
        u[name] += 1
        for w in bench.why[:2]:
            u['%s FAIL!' % name] += 1
            u['  %s: %s' % (name, w)] += 1
        if bench.why and few:
            raise Enough
        bench.why = []
    try:
        _cases(patch, states, few, done)
    except Enough:
        pass
    return u


def _cases(patch, states, few, done):
    state = states[-1]
    b = Bench(patch, state)
    y = patch.syms
    want = Patch(cmap={}).palette()
    if patch.data[y['PAL']:y['PAL'] + 256] != want:
        b.why.append('palette: a kind has another colour')
    done('palette', b)
    # a level is painted: the line takes its ink; the shadows are the game's own black dots
    at, sp = P['level.paint'], b.regs[RSP]
    for attr in (0x42, 0x07, 0x04, 0x0F, 0x05, 0x03, 0x47):             # not-address: the levels' attributes, and a bright one
        regs = list(b.regs)
        b.regs[RA], b.regs[RB], b.regs[RC], b.regs[RH], b.regs[RL] = attr, 28, 14, 2, 2                 # not-address: the call's own
        b.go([], pc=at, goal=(at + 3, sp), kind='paint')
        b.regs = regs
        want = INKS[(attr & 7) | (attr >> 3 & 8)]                       # not-address: bit 6 is BRIGHT
        if any(b.pair.b.nx.colours[ENTRY[k, 'line']] != want for k in KINDS):
            b.why.append('level colour: the line has not the ink of attribute %02X' % attr)
        if any(b.pair.b.nx.colours[ENTRY[k, 'body']] != COLOUR[k] for k in KINDS):
            b.why.append('level colour: a figure\'s own colour was written')
    done('level colour', b)
    seen = set()
    for kind, n, a, h, wide, raw in groups(b.mem.__getitem__, b.banks[6]):
        top = SHADOWS.get((kind, n))
        if top is None or a in seen:
            continue
        seen.add(a)
        ink, body = dots(raw, h, wide)
        row = b.patch.data[y['RECS']:y['COST']]
        r = next(row[i:i + 8] for i in range(0, len(row), 8) if row[i] + 256 * row[i + 1] == a)
        art, off = b.pair.b.pages[r[4]], r[5] + 256 * r[6] - y['ART']
        want = [ENTRY[kind, 'inside'] if (u, v) in body - ink else 0 for v in range(top + 1, h) for u in range(16)]
        if [art[off + COLS * (v + 1) + u + 1] for v in range(top + 1, h) for u in range(16)] != want:
            b.why.append('shadow: %s %d has not the game\'s own dots and the floor between them' % (kind, n))
    if len(seen) != len(SHADOWS):
        b.why.append('shadow: %d of %d pictures with one seen' % (len(seen), len(SHADOWS)))
    done('shadows', b)
    # dot for dot: with the level's own colours a sprite is the game's picture (every picture of the table)
    seen, ours = set(), 0
    for kind, n, a, h, wide, raw in groups(b.mem.__getitem__, b.banks[6]):
        if kind is None or a in seen or not b.patch.outline:
            continue
        seen.add(a)
        ink, body = dots(raw, h, wide)
        row = b.patch.data[y['RECS']:y['COST']]
        r = next(row[i:i + 8] for i in range(0, len(row), 8) if row[i] + 256 * row[i + 1] == a)
        art, off = b.pair.b.pages[r[4]], r[5] + 256 * r[6] - y['ART']
        at = {(x - 1, v - 1): art[off + COLS * v + x] for v in range(h + 2) for x in range(COLS)}
        e = {p: ENTRY[kind, p] for p in PARTS}
        near = lambda u, v: [(u + i, v + j) for i, j in figoutline.NEAR4]
        out = lambda q: q not in body and not (kind in HALVES and not 0 <= q[0] < 16)
        dark = body - ink
        solid = {q for q in dark if any(r in body for r in near(*q))}           # not a dithered shadow's single dots
        wrong = []
        if any(at[p] not in (e['inside'], e['edge']) for p in dark):
            wrong.append('a dark dot is not black')
        if any(at[p] not in (e['body'], e['line']) for p in ink):
            wrong.append('a lit dot is not lit')
        if any(at[p] != e['edge'] for p in solid if any(map(out, near(*p))) and any(q in ink for q in body)
               and any(q in ink for u in near(*p) for q in near(*u))):
            wrong.append('the outer dark line is missing')
        if any(at[p] != e['line'] for p in ink if any(map(out, near(*p)))
               and any((p[0] + i, p[1] + j) in solid for i, j in figoutline.NEAR4)):
            wrong.append("a lit dot outside the dark line is not the ring")
        added = {p for p, c in at.items() if c and p not in body}
        ours += len(added)
        if any(at[p] != e['edge'] or not any(at.get(q) == e['body'] and q in ink for q in near(*p)) for p in added):
            wrong.append('a dot of ours beside no lit body dot: a second ring')
        if wrong:
            b.why.append('dots: %s %d: %s' % (kind, n, ', '.join(wrong)))
    done('dot for dot', b)
    b.go()
    b.go()
    done('own pass', b)
    # the last level's block holds pictures of its own
    level = S('level.blocks') + 2 * POD_LEVEL
    at = (b.mem[level] + 256 * b.mem[level + 1]) % hwaddr.BANK_SIZE
    room = S('level.room')
    b.mem[room + POD_AT:room + POD_AT + 384] = list(b.banks[6][at + POD_AT:at + POD_AT + 384])                          # not-address: 3 pictures
    seen, things = set(), []
    for kind, _n, a, h, wide, _d in groups(b.mem.__getitem__, b.banks[6]):
        if a not in seen:
            seen.add(a)
            things.append((kind, a, h, wide))
    desk = next(t for t in things if t[3])
    beam = next(t for t in things if t[0] is None and not t[3])
    who = next(t for t in things if t[0] == 'jake')
    big = next(t for t in things if t[0] == 'big_robot')
    rec = lambda t, x, y, flags=0, turn=0, no=0, top=0, rows=None: (no, t[1] + 4 * top, x, y, t[2], t[2] - top if rows is None else rows,
                                                                    flags | (2 if t[3] else 0), turn)
    step = 1 if not few else 7                              # not-address: a broken build shows itself sooner
    for i in range(0, len(things), 2 * step):               # every picture, plain and turned round, at every shift, a room thing across it
        two = things[i:i + 2]
        for flags, turn in ((0, 0), (8, 0), (0, 1), (16, 0), (24, 1)):                                  # not-address: flag bits
            r = []
            for k, t in enumerate(two):
                x = (40 + 2 * (i % 4) + 90 * k) & (0xF8 if t[3] else 0xFE)
                r += [rec(who, x + 6, 20), rec(t, x, 30, flags if not t[3] else 0, turn), rec(desk, x + 8 & 0xF8, 50, 0, turn)]
            b.go(r)
        done('pictures', b)
    for t in [e for e in things if e[1] - S('pic.fall') in range(0x260)][::step]:                       # not-address: the falls' bytes
        b.go([rec(t, 60, 40, no=DUKE_FALLS), rec(t, 100, 40, no=4)])
        done('second player\'s fall', b)
    for t in (who, big, beam):
        for x in (0, 2, 14, 16, 126, 222, 224, 230, 238):                                               # not-address: dots
            b.go([rec(who, 120, 0), rec(t, x, 47, flags=x & 8), rec(beam, x & 0xFE, 60)])
        for top in range(0, t[2], 9):
            b.go([rec(t, 100, 0, top=top), rec(t, 140, 0, 8, top=top), rec(t, 180, 0, 16, top=top)])
        for y0 in range(112 - t[2], 112, 5):
            b.go([rec(t, 100, y0, rows=min(t[2], 112 - y0)), rec(t, 150, y0, 8, rows=min(t[2], 112 - y0))])
        for y0 in range(0, 50, 3):
            b.go([rec(t, 100, y0, rows=min(t[2], 112 - y0)), rec(t, 131, y0, 8, rows=min(t[2], 112 - y0)), rec(desk, 96, y0 + 12), rec(desk, 128, y0 + 20, turn=1)])
        done('edges', b)
    b.go([rec(who, 8 * i, 3 * i) for i in range(16)] + [rec(who, 100, 60)] * 8)
    b.go([rec(who, 200, 60, flags=4), rec(who, 100, 60, flags=4 | 16)])         # not-address: outside the view: not drawn
    b.go([])
    b.go([])
    done('many, none', b)
    at = S('clean.entry') + 10                              # not-address: LD HL,n: the marks of the view's 49 tiles
    marks = b.mem[at] + 256 * b.mem[at + 1]
    used = [(marks + i, 0x27) for i in range(49)]           # not-address: 49 tiles marked used: none is drawn anew
    b.go([], poke=used)
    done('nothing to clean', b)
    for s in (2, 4, 6, 0):
        b.go(shift=s)
        b.go([rec(who, 100, 80), rec(desk, 96, 83)], shift=s)
    done('shaking', b)
    b.go()
    copy, sp = P['copy.entry'], b.regs[RSP]
    b.go(pc=copy, goal=(STOPAT, sp), kind='copy')
    done('other copy', b)
    b.go()
    b.go(pc=P['over.black'], goal=(P['over.black'] + 3, sp), kind='black')
    done('black view', b)
    b.go()
    if not few:
        for speed in (1, 2):
            q = Bench(patch, state, speed)
            q.go()
            q.why = [w for w in q.why if not w.startswith('time')]
            q.go(pc=copy, goal=(STOPAT, sp), kind='copy')
            done('another speed', q)
        for n in range(0, 26000, 650):                      # not-address: an interrupt before that instruction
            b.go(inject=n)
        b.why = [w for w in b.why if ': memory' not in w and ': registers' not in w]      # the handler's own counters and music move on in the build alone
        done('interrupts', b)
        for i, s in enumerate(states[:-1]):
            q = Bench(patch, s)
            q.go()
            q.go()
            done('other passes', q)


def negative_patches():
    """-> [(what is broken, Patch)]"""
    nop = lambda n: bytes(n)

    class Hole(Patch):
        def make(self, peek, bank6):
            Patch.make(self, peek, bank6)
            y, d = self.syms, bytearray(self.data)
            at = y['CHUNK'] + (S('pic.jake') - y['FROM'] >> 5)
            d[at:at + 8] = b'\xff' * 8                      # not-address: pieces of the first pictures
            self.data = bytes(d)
            return self

    class Tint(Patch):
        def palette(self):
            p = bytearray(Patch.palette(self))
            p[ENTRY['robot', 'body']] = COLOUR['jake']
            return bytes(p)

    class Later(Patch):
        """A picture stands one line lower in its page."""
        def make(self, peek, bank6):
            Patch.make(self, peek, bank6)
            y, d = self.syms, bytearray(self.data)
            at = d.index(S('pic.jake').to_bytes(2, 'little'), y['RECS']) + 5            # not-address: the place in its page
            d[at] = d[at] + COLS & 255
            self.data = bytes(d)
            return self
    def drawn_as(fault):
        """The pictures made with another shape()."""
        class Faulty(Patch):
            def make(self, peek, bank6):
                global shape
                good, shape = shape, lambda ink, body, half=False: fault(ink, body, good(ink, body, half))
                try:
                    return Patch.make(self, peek, bank6)
                finally:
                    shape = good
        return Faulty(cmap={})
    ringed = lambda r, at: {(x + i, y + j) for x, y in at for i, j in figoutline.NEAR4} - at
    solid = lambda r: r['body'] | r['inside'] | r['edge'] | r['line']
    filled = drawn_as(lambda ink, body, r: dict(r, added=r['added'] | ringed(r, r['inside'])))
    bare = drawn_as(lambda ink, body, r: dict(r, edge=set()))
    own_colour = drawn_as(lambda ink, body, r: dict(r, body=ink, line=set()))
    twice = drawn_as(lambda ink, body, r: dict(r, added=r['added'] | ringed(r, solid(r))))
    out = [(what, Patch(cmap={}, poke=poke)) for what, poke in (
        ('no wait for the original\'s time', {('h_show.neg_wait', 4): b'\x21'}),
        ('the wait lets interrupts in', {('h_show.neg_wait', 1): b'\xfb'}),
        ('the hidden picture is never shown', {('h_show.neg_flip', 1): b'\0'}),
        ('old figures are not cleared', {'h_show.neg_clear': b'\xaf'}),
        ('the second player falls in the first one\'s colour', {('h_fig.neg_duke', 1): b'\xfe'}),
        ('a thing in front does not cut', {('room.neg_cut', 1): b'\0'}),
        ('room things are left out', {'own.neg_own': nop(3)}),
        ('the speed stays at 28 MHz', {'h_fig.neg_speed': nop(3)}),
        ('the copy\'s registers are not given back', {('h_show.neg_keep', 2): b'\xe1'}),
        ('Layer 2 stays on under texts', {'h_other.neg_other': nop(3)}),
        ('Layer 2 stays on when the view goes black', {'h_black': nop(3)}),
        ('the line keeps one level\'s colour', {'h_ink': bytes((JP,)) + S('cells.fill').to_bytes(2, 'little')}))]
    return out + [('a figure is shown without a picture', Hole(cmap={})), ('robots in the player\'s colour', Tint(cmap={})),
                  ('a picture one line off', Later(cmap={})),
                  ('a shadow filled black', filled),
                  ('the game\'s outer dark line is missing', bare), ('the picture\'s own ring in the body\'s colour', own_colour),
                  ('a second ring', twice)]


# ---- auto ---------------------------------------------------------------------------------------------------------------
NEG_FRAMES = 1300                               # not-address: frames of a negative control's replay: the first passes
STATE_FRAMES = 6000                             # not-address: a short run takes its states from here
VIS_METHOD = 'the original\'s order, ink and masks'
VIS_ZERO = 'every dot of every shown picture is compared with its figure\'s own colour'


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (figures on two Layer 2 pictures, in the game\'s own drawing order)' % GAME)
    ok, patch = build(z80, out, name, say)
    seen = spritecheck.Passes()
    say('Colours   : %s; the game\'s dark line black; its lit ring in the level\'s ink; things of the room in the room\'s colours' % ', '.join('%s %s' % (k.replace('_', ' '), NAMES[k]) for k in KINDS))
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        patch = Patch(cmap={})                              # the figures' own colours: what the original's pictures give
        c, ex, states, pair = verify(patch, r, stop=quick, collect=8, seen=seen)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if len(states) < 8:                                 # not-address: a short run: its unit cases need passes of the game
            states = verify(Patch(cmap={}), r, stop=STATE_FRAMES, collect=8)[2]
        if not quick and not c['figure dots compared']:
            fails['no figure compared: nothing verified'] = 1
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
        caught = {}
        for nm, q in negative_patches():
            caught[nm] = any(k.endswith('FAIL!') for k in unit_tests(q, states, few=True))
            if not caught[nm]:
                caught[nm] = any(k.endswith('!') for k in verify(q, r, stop=NEG_FRAMES)[0])
        runchecks.negatives(runchecks.RUN, caught)
        missed = [nm for nm, hit in caught.items() if not hit]
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Unit      : %s; negative controls: %d of %d caught' % (
            ', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if not k.startswith('  ')), len(caught) - len(missed), len(caught)))
        for k in sorted(u):
            if k.startswith('  ') and ':' in k:
                say('           %s' % k[:240])
        cells = c['visible colour cells checked'] or (quick and u['pictures'])
        vc = visiblecheck.report(runchecks.RUN, VIS_METHOD, cells, 0, 0, VIS_ZERO)
        if vc.get('status') == 'fail':
            fails['visible colour cells: %s' % vc.get('why')] = 1
        say('Visible   : method %s; cells checked %d; still a figure colour 0; original 0 (%s)' % (VIS_METHOD, cells, VIS_ZERO))
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d passes, %d other copies, %d figures, %d room things, %d figure dots, passes with a figure without its picture %d -> %s' % (
            os.path.basename(str(r)), c['frames'], c['pass events'], c['copy events'], c['figures'], c['room things'],
            c['figure dots compared'], c['no picture: shown without one!'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        if pair and pair.n:
            say('            time of a pass (drawing, copy, cleaning): %.4f of the original (%d of them; single ones %.4f to %.4f)' % (
                pair.o_all / pair.b_all, pair.n, 1 / pair.worst[1], 1 / pair.worst[0]))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:300]))
    if a.rzx:
        say('Sprites   : %s' % spritecheck.report(runchecks.RUN, seen))
        ok = ok and runchecks.RUN[-1]['status'] != 'fail'
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
