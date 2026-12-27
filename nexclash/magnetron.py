"""Magnetron (Firebird 1988) - engine 'magnetron': the droids, shots and bursts in their own colours on Layer 2. Facts and decisions:
games/magnetron.md; hooks: asm/magnetron_hooks.asm; places: docs/sites/magnetron.json ("register": true; no game address stands
in this module).

For every figure that moved the game makes a window of 32 dots by up to 40 lines from the clean room and all figures that reach into it,
back to front, and copies it to the screen. The build leaves the figures out of the window and puts them, in the same order, on the
hidden one of two Layer 2 pictures, which is shown right behind the copy. The player and the body he left are put together from up to four pieces.

verify() replays the recording on the original. Every window, page, room, corner picture and hit flash runs twice from the replay's state:
the original's code, and the build's real code on a model of the Next (8K slots, Layer 2 and its two palettes, speeds). The
window must hold what the game's pieces give, the build's screen the clean room, and Layer 2 the figures, worked out here from the game's
own bytes without the build's tables; Layer 2 is followed from one event to the next, so a figure left behind stays wrong. The replay
goes on with the registers the build leaves, so a register the game still needs would throw it off its track.
"""
import collections
import hashlib
import json
import os

from . import enginekit, figoutline, hooklib, hwaddr, runchecks, scenerypaint, sitetable, visiblecheck

GAME = 'magnetron'
T = sitetable.load(GAME)
S = lambda n: T.site('local.' + n)
PAGE = hwaddr.BANK_SIZE // 2
ORG = 0x2000                                    # not-address: slot 1, where the alternate ROM is seen
ALT_PAGE, DATA_PAGE = 24, 25                    # not-address: Next pages: the alternate ROM image, the hooks' data
TRANS, BLACK = 0xE3, 0x00                       # not-address: Layer 2 colours RRRGGGBB
TAIL, TAIL_ROOM = S('tail.place'), 128          # not-address: a length
LINES, WIDE, COLS = 128, 32, 18                 # not-address: the view, a window, a picture with its margin
KINDS = ('player', 'left_body', 'droid', 'shot', 'burst', 'plate')
COLOUR = dict(zip(KINDS, (0xFF, 0x16, 0xB4, 0xB6, 0xB6, 0xB6)))         # not-address: Layer 2 colours
NAMES = {0xFF: 'bright white', 0x16: 'cyan', 0xB4: 'yellow', 0xB6: 'white'}                         # not-address
PARTS = ('body', 'inside', 'line')              # lit dots; the dots a picture clears; the 1-pixel line round it
_FREE = [i for i in range(256) if i & 0x21 == 0x21]     # not-address: the lowest bits of green and blue
ENTRY = {(k, p): _FREE[3 * i + j] for i, k in enumerate(KINDS) for j, p in enumerate(PARTS)}
BLACK_AT = _FREE[3 * len(KINDS)]
FLASH = (0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6)                # not-address: the inks as Layer 2 colours
# the entries of the game's table of pictures, first and behind the last; the others are the room's things and text
ENTRIES = 159                                   # not-address: words in the table
GROUPS = (('player', 1, 19), ('player', 19, 27), ('player', 105, 108), ('droid', 108, 112), ('shot', 123, 135), ('burst', 135, 143), ('droid', 143, 159))
PLATES = range(4, 28, 2)                        # the class numbers the game's records name
JP, CALL = 0xC3, 0xCD                           # not-address: instructions
HOOKS = (('call.first', 'h_play', CALL), ('call.second', 'h_part', CALL), ('call.third', 'h_part', CALL), ('call.fourth', 'h_part', CALL),
         ('call.main', 'h_main', CALL), ('call.plate', 'h_plate', CALL), ('window.show', 'h_show', CALL), ('page.wipe', 'h_page', CALL),
         ('room.show', 'h_room', JP), ('inset.left', 'h_inset', CALL), ('inset.right', 'h_inset', CALL), ('shell.mark', 'h_shell', CALL),
         ('hit.flash', 'h_flash', CALL), ('hit.calm', 'h_calm', CALL))
COLOURS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'profiles', GAME + '_colours.json')
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(made='every kind has its own palette entries', kinds=KINDS, body=1, inside=2, outline=3,
                          entries={k: tuple(ENTRY[k, p] for p in PARTS) for k in KINDS}),
            'note': 'Key kind:picture:line:byte (kind as in "figures"; picture: its number in the game\'s table, a plate its class; line from '
                    'the picture\'s first; byte 0-1 from the left): [its lit and its cleared dots, its 8 colours RRRGGGBB; 0 = the figure\'s own, 256 = black]'}
scenery_map = scenerypaint.ula_map              # the room's colours are the screen's cells


def load_profile():
    return enginekit.load_profile(GAME)


def is_magnetron(snap):
    """The unpatched game's bytes at every named site, in a SkoolKit snapshot or a z80tonex one."""
    if getattr(snap, 'machine', None) is None and hasattr(snap, 'banks'):
        from types import SimpleNamespace
        if not getattr(snap, 'is128', False):
            return False
        snap = SimpleNamespace(machine='128K', memory=bytes(hwaddr.BANK_SIZE) + bytes(snap.banks[5])
                               + bytes(snap.banks[2]) + bytes(snap.banks[0]), banks=snap.banks)
    return T.accepts(snap)


# ---- pictures -------------------------------------------------------------------------------------------------------------
def columns(peek, a):
    """A picture's columns at a -> [(clears, dx, dy, bytes)]. Bit 7 of the height: the column clears dots; height 0 ends the picture."""
    n, a, out = peek(a), a + 1, []
    for _ in range(n):
        dx, dy, f = peek(a), peek(a + 1), peek(a + 2)
        h = f & 63                                      # not-address: the height's bits
        if not h:
            break
        out.append((f >> 7, dx - 2 * (dx & 128), dy - 2 * (dy & 128), bytes(peek(a + 3 + i) for i in range(h))))
        a += 3 + h
    return out


def dots(cols):
    """-> {(x, y): 1 lit or 0 cleared}, a later column over an earlier one."""
    d = {}
    for clears, dx, dy, data in cols:
        for y, b in enumerate(data):
            d.update({(dx + x, dy + y): 1 - clears for x in range(8) if b >> 7 - x & 1})
    return d


def word(peek, a):
    return peek(a) + 256 * peek(a + 1)


def plate(peek, n):
    """The columns of a class plate as the game makes them from its characters."""
    out = []
    for i, dx in enumerate((-8, 0)):
        a = S('font') + peek(S('plates') + n + i)
        out.append((0, dx, -16, bytes(peek(a + k) for k in range(8))))
    return out


def groups(peek):
    """-> [(kind, number, columns)]: every figure picture of the game."""
    tab = S('pictures')
    return [(kind, i, columns(peek, word(peek, tab + 2 * i))) for kind, lo, hi in GROUPS for i in range(lo, hi)] + \
           [('plate', n, plate(peek, n)) for n in PLATES]


def paint_entry(colour):
    """A painter's colour -> a palette entry that shows it, or the nearest one."""
    if colour > 255:                                    # not-address: black, as 0 is the figure's own colour
        return BLACK_AT
    c = colour - 2 if colour == TRANS else colour
    return c & ~0x01 if c & 0x21 == 0x21 else c         # not-address: the lowest bit of blue


def layers(d, kind):
    """A picture's dots -> (solid dots, line round them, cleared dots outside them)."""
    ink = {p for p in d if d[p]}
    if kind == 'plate':
        return set(d), set(), set()                     # it stands on a droid, whose line goes round both
    solid, line = figoutline.trim(ink, set(d)) if ink else (set(), set())
    return solid & set(d), line, set(d) - solid


def picture(kind, number, d, outline, cmap, cut):
    """-> (first line, lines, dots, the line's dots or None): a picture as the hooks copy it. A part of the player keeps the line round it
    apart, as his pieces are put together at run time, and its cleared dots outside itself cut the pieces under it."""
    solid, line, over = layers(d, kind)
    parts = kind in ('player', 'left_body')
    top = min(y for _x, y in d) - 1
    h = max(y for _x, y in d) + 2 - top
    px, rim = bytearray(COLS * h), bytearray(COLS * h)
    at = lambda x, y: COLS * (y - top) + x + 9
    for p in line if outline else ():
        (rim if parts else px)[at(*p)] = ENTRY[kind, 'line']
    for p in over if parts else ():
        px[at(*p)] = cut
    first = min(y for _x, y in d)
    for x, y in solid:
        px[at(x, y)] = ENTRY[kind, 'body' if d.get((x, y)) else 'inside']
        paint = (cmap or {}).get('%s:%d:%d:%d' % (kind, number, y - first, x + 8 >> 3))
        c = paint[2][x + 8 & 7] if paint else 0
        if c:
            px[at(x, y)] = paint_entry(c)
    return top, h, bytes(px), bytes(rim) if parts else None


def load_colours():
    from . import coloursheet, recolour as rc
    return coloursheet.load(rc.build_colours_path(COLOURS))


# ---- the patch --------------------------------------------------------------------------------------------------------
class Patch:
    name = 'Magnetron figures -> two Layer 2 pictures in the game\'s own drawing order (hooks in the alternate ROM)'
    uses_printer_buffer = False
    keep_printer_buffer = True
    hook_page_data = b''
    tail_addr = TAIL                    # never read, run or written in the recording

    def __init__(self, prof=None, outline=True, cmap=None, poke=None):
        """outline False: no line round the figures; poke: {label or (label, offset): bytes} for a broken build."""
        from .build import rom48
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        self.outline = outline
        self.cmap = load_colours() if cmap is None else cmap
        code = bytearray.fromhex(h['code'])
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
        self.sites = [(S(name), T.expected('local.' + name)[:3], bytes((op,)) + y[sym].to_bytes(2, 'little')) for name, sym, op in HOOKS]
        self.extra_banks = {}

    def palette(self):
        pal = bytearray(range(256))
        for (k, p), i in ENTRY.items():
            pal[i] = COLOUR[k] if p == 'body' else BLACK
        pal[0], pal[BLACK_AT] = TRANS, BLACK
        return bytes(pal)

    def make(self, peek):
        """The data page and the pictures' pages from the unpatched game."""
        y, data = self.syms, bytearray(PAGE)
        put = lambda sym, b, off=0: data.__setitem__(slice(y[sym] + off, y[sym] + off + len(b)), b)
        art, recs = [bytearray()], [bytes((0xFF,)) * 8 for _ in range(256)]             # not-address: 0xFF: no picture
        tab, twin = S('pictures'), y['PLATES'] + 32
        for i in range(ENTRIES):                                                        # the empty picture draws nothing
            if not columns(peek, word(peek, tab + 2 * i)):
                recs[i] = bytes(8)
        for kind, n, cols in groups(peek):
            for k in (kind, 'left_body') if kind == 'player' else (kind,):
                top, h, px, rim = picture(k, n, dots(cols), self.outline, self.cmap, y['CUT'])
                px += rim or b''
                i = next((i for i, p in enumerate(art) if len(p) + len(px) <= PAGE), None)
                if i is None:
                    i = len(art)
                    art.append(bytearray())
                row = bytes((y['PG_ART'] + i,)) + (y['ART'] + len(art[i])).to_bytes(2, 'little') + bytes((h, top & 255, 0x80 if rim else 0))       # not-address: flags
                art[i] += px
                if k == 'left_body':
                    recs[n] = recs[n][:6] + bytes((twin, 0))
                    recs[twin] = row + bytes(2)
                    twin += 1
                else:
                    recs[y['PLATES'] + n // 2 if k == 'plate' else n] = row + bytes(2)
        self.art = [bytes(p).ljust(PAGE, b'\0') for p in art]
        put('RECS', b''.join(recs))
        cost = bytearray()
        for x in range(39):                                                             # not-address: places in a window, left of it too
            s, c = x & 7, x >> 3
            line, rest = ((194, 120), (216, 150), (216, 150), (216, 150), (188, 133))[c]            # not-address: T
            cost += bytes((71, 0) if s == 7 else (line - 11 * s, rest))                 # not-address: T
        put('COST', bytes(cost))
        put('PAL', self.palette())
        put('v_back', bytes((y['PG_L2'] + 4,)))
        put('v_at', y['LIST'].to_bytes(2, 'little'))
        put('v_inks', bytes(ENTRY[k, p] for k in ('player', 'left_body') for p in ('line', 'inside')))
        put('v_may', b'\1')
        self.data = bytes(data)
        return self

    def apply(self, snap):
        if not is_magnetron(snap):
            raise ValueError('Not the supported Magnetron snapshot')
        n = hwaddr.BANK_SIZE
        ram = bytearray(bytes(n) + snap.banks[5] + snap.banks[2] + snap.banks[0])
        for a, old, _new in self.sites:
            if bytes(ram[a:a + 3]) != old:
                raise ValueError('unexpected code at %04X' % a)
        self.make(bytes(ram).__getitem__)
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
        if not is_magnetron(snap):
            raise ValueError('Not the supported Magnetron snapshot')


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
    """The figures' own bytes."""
    b = hashlib.md5(repr(groups(peek)).encode())
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'magnetron-bytes-1: kind:picture:line:byte', 'inputs': b.hexdigest(), 'geometry': None}


def _built(nex):
    """A built sprite .nex -> (its banks, the unpatched game's bytes)."""
    from . import recolour as rc
    have, p = rc.banks(nex), Patch(cmap={})
    if not {5, 2, 0, ALT_PAGE // 2, p.syms['PG_ART'] // 2} <= set(have) or bytes(have[ALT_PAGE // 2][:len(p.code)]) != p.code:
        raise ValueError('not this version\'s Magnetron sprite build')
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
    full = Patch(cmap={}).make(peek).artbanks()
    y = Patch(cmap={}).syms
    if any(':' in k for k in rules):
        raise ValueError('figures: a whole kind takes a colour here; one picture is painted byte by byte ("entries")')
    out = {b: bytearray(have[b]) for b in (ALT_PAGE // 2, *full)}
    for k in KINDS:
        rule = figpaint.rule_for(rules, k)
        for part, place in (('body', 'body'), ('inside', 'inside'), ('outline', 'line')):
            if part not in rule:
                continue
            n, e = rule[part], ENTRY[k, place]
            out[ALT_PAGE // 2][PAGE + y['PAL'] + e] = BLACK if not n else COLOUR[k] if n == 1 else PAINTS[n - 1]
            if part != 'outline':
                continue
            for b in full:
                if not n:
                    out[b] = bytearray(out[b].replace(bytes((e,)), b'\0'))
                elif out[b].count(e) < full[b].count(e):
                    out[b] = bytearray(e if v == e and not o else o for o, v in zip(out[b], full[b]))
    return rc.splice(nex, {b: bytes(v) for b, v in out.items()})[0]


def recolour(nex, cmap):
    """Built sprite .nex bytes + colour map -> (new .nex bytes, info). Only the pictures change."""
    from .recolour import splice
    have, peek = _built(nex)
    for outline in (True, False):
        old = Patch(cmap={}, outline=outline).make(peek).artbanks()
        if all(bytes(have[b]) == v for b, v in old.items()):
            break
    else:
        raise ValueError("the pictures differ from this version's (rebuild with nexclash.py auto)")
    banks = Patch(cmap=cmap, outline=outline).make(peek).artbanks()
    out, changed = splice(nex, banks)
    used = sum(1 for k in cmap if k.count(':') == 3)
    return out, {'banks changed': changed, 'map entries used': used, 'map entries ignored': len(cmap) - used}


