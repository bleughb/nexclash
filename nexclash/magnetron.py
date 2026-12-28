"""Magnetron (Firebird 1988) - engine 'magnetron': the droids, shots and bursts in their own colours on Layer 2. Facts and decisions:
games/magnetron.md; hooks: asm/magnetron_hooks.asm; places: docs/sites/magnetron.json ("register": true; no game address stands
in this module).

For every figure that moved the game makes a window of 32 dots by up to 40 lines from the clean room and all figures that reach into it,
back to front, and copies it to the screen. The build leaves the figures out of the window and puts them, in the same order, on the
hidden one of two Layer 2 pictures, which is shown right behind the copy. The player and the body he left are put together from up to four pieces.

verify() replays the recording on the original. Every window, page, room and hit flash runs twice from the replay's state:
the original's code, and the build's real code on a model of the Next (8K slots, Layer 2 and its two palettes, speeds). The
window must hold what the game's pieces give, the build's screen the clean room, and Layer 2 the figures, worked out here from the game's
own bytes without the build's tables; Layer 2 is followed from one event to the next, so a figure left behind stays wrong. The replay
goes on with the registers the build leaves, so a register the game still needs would throw it off its track.
"""
import collections
import hashlib
import json
import os
import random

from . import enginekit, figoutline, hooklib, hwaddr, runchecks, scenerypaint, sitetable, spritecheck, visiblecheck

GAME = 'magnetron'
T = sitetable.load(GAME)
S = lambda n: T.site('local.' + n)
PAGE = hwaddr.BANK_SIZE // 2
ORG = 0x2000                                    # not-address: slot 1, where the alternate ROM is seen
CODE = 0x3000                                   # not-address: the hooks in it, behind the ROM bytes the game reads
ALT_PAGE, DATA_PAGE = 24, 25                    # not-address: Next pages: the alternate ROM image, the hooks' data
TRANS, BLACK = 0xE3, 0x00                       # not-address: Layer 2 colours RRRGGGBB
TAIL, TAIL_ROOM = S('tail.place'), 128          # not-address: a length
LINES, WIDE, COLS = 128, 32, 18                 # not-address: the view, a window, a picture with its margin
KINDS = ('player', 'left_body', 'droid', 'shot', 'burst', 'plate')
COLOUR = dict(zip(KINDS, (0xFF, 0x1F, 0xE7, 0xFC, 0xFC, 0xB6)))         # not-address: Layer 2 colours
NAMES = {0xFF: 'bright white', 0x1F: 'bright cyan', 0xE7: 'bright magenta', 0xFC: 'bright yellow', 0xB6: 'white'}                         # not-address
PARTS = ('body', 'inside', 'line')              # lit dots; the dots a picture clears; the 1-pixel line round it
_FREE = [i for i in range(256) if i & 0x21 == 0x21]     # not-address: the lowest bits of green and blue
ENTRY = {(k, p): _FREE[3 * i + j] for i, k in enumerate(KINDS) for j, p in enumerate(PARTS)}
BLACK_AT = _FREE[3 * len(KINDS)]
FLASH = (0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6)                # not-address: the inks as Layer 2 colours
# the entries of the game's table of pictures, first and behind the last; the others are the room's things and text
ENTRIES = 159                                   # not-address: words in the table
GROUPS = (('player', 1, 19), ('player', 19, 27), ('player', 105, 108), ('droid', 108, 112), ('shot', 123, 135), ('burst', 135, 143), ('droid', 143, 159))
PLATES = range(0, 32, 2)                        # the numbers of the 16 classes
JP, CALL = 0xC3, 0xCD                           # not-address: instructions
HOOKS = (('call.first', 'h_play', CALL), ('call.second', 'h_part', CALL), ('call.third', 'h_part', CALL), ('call.fourth', 'h_part', CALL),
         ('call.main', 'h_main', CALL), ('call.plate', 'h_plate', CALL), ('window.show', 'h_show', CALL), ('page.wipe', 'h_page', CALL),
         ('room.show', 'h_room', JP), ('shell.mark', 'h_shell', CALL),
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


BASE = lambda n: n < 6 or n >= 105              # not-address: the pictures of the player's whole body, always his first piece: they cut nothing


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
    for p in over if parts and not BASE(number) else ():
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
            at = (y[k] if isinstance(k, str) else y[k[0]] + k[1]) - CODE
            code[at:at + len(v)] = v
        self.code = bytes(code)
        self.regblock = CODE + len(code)
        self.slot1, self.altrom = (ALT_PAGE, self.regblock), (CODE, self.regblock + 20)
        page = bytearray(rom48()[PAGE:hwaddr.BANK_SIZE])
        page[CODE - ORG:CODE - ORG + len(code)] = code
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
            if not dots(columns(peek, word(peek, tab + 2 * i))):
                recs[i] = bytes(8)
        for kind, n, cols in groups(peek):
            for k in (kind, 'left_body') if kind == 'player' else (kind,):
                top, h, px, rim = picture(k, n, dots(cols), self.outline, self.cmap, y['CUT'])
                px += rim or b''
                i = next((i for i, p in enumerate(art) if len(p) + len(px) <= PAGE), None)
                if i is None:
                    i = len(art)
                    art.append(bytearray())
                row = bytes((y['PG_ART'] + i,)) + (y['ART'] + len(art[i])).to_bytes(2, 'little') + bytes((h, top & 255, (0x80 if rim else 0) | (0x40 if rim and not BASE(n) else 0)))       # not-address: flags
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
        m1 = bytearray()                                                                # the plotter's M1 cycles, for R
        for x in range(39):                                                             # not-address: the same places
            s, c = x & 7, x >> 3
            m1 += bytes((9, 94) if s == 7 else ((25, 29, 29, 29, 24)[c] - s, (106, 109, 109, 109, 107)[c]))   # not-address: M1 cycles
        put('COSTM', bytes(m1))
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
    if not {5, 2, 0, ALT_PAGE // 2, p.syms['PG_ART'] // 2} <= set(have) or bytes(have[ALT_PAGE // 2][CODE - ORG:CODE - ORG + len(p.code)]) != p.code:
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


# ---- the machines -------------------------------------------------------------------------------------------------------
RA, RF, RB, RC, RD, RE, RH, RL, RIX, RSP, RR, RPC, RT, RIFF = 0, 1, 2, 3, 4, 5, 6, 7, 8, 12, 15, 24, 25, 26      # not-address: SkoolKit's register numbers
MAIN = tuple(range(8)) + (8, 9) + tuple(range(16, 24))  # AF, BC, DE, HL, IX and the second set: what the plotter changes, too
KEPT = (10, 11, RSP, 14, RIFF)                          # IY, SP, I, the interrupts
CMP = MAIN + KEPT                                       # not compared: T, R, MEMPTR; behind a window MAIN: verify's replay goes on with the build's
ALL = 0x10000                                           # not-address: 64K
FAST28 = 6.4                                            # 28 MHz with memory that waits: what the hooks count with
CALLS = {S('call.' + n): n for n in ('first', 'second', 'third', 'fourth', 'main', 'plate')}
LIVE = {0: 0xFF, 2: 10, 3: 11, 4: 4, 5: 5, 6: 0, 7: 1}                                              # not-address: Next pages; 0xFF: the ROM


def _np():
    import numpy
    return numpy


class Next(hooklib.NextModel):
    """NextRegs, the 8K slots, Layer 2 with its window and its two palettes."""

    def __init__(self, sim, pages, **k):
        self.pages, self.slot = pages, dict(LIVE)
        self.pal, self.pal_at, self.clip, self.clip_at, self.shows = [[0] * 256, [0] * 256], 0, [0] * 4, 0, False
        hooklib.NextModel.__init__(self, sim, fast=FAST28, rom=(ORG, ORG + PAGE), **k)

    def put(self, s, v):
        m, at = self.sim.memory, slice(s * PAGE, s * PAGE + PAGE)
        if s not in self.slot or v not in self.pages:
            self.c['an unknown page!'] += 1
        elif v != self.slot[s]:
            if self.slot[s] not in (0xFF, None):            # not-address: the ROM
                self.pages[self.slot[s]] = m[at]
            for q in [q for q in self.slot if self.slot[q] == v]:
                self.pages[v] = m[q * PAGE:q * PAGE + PAGE]                         # one page in two slots: the other one must get its new page next
                self.slot[q] = None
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
        elif reg == 0x40:
            self.pal_at = v
        elif reg == 0x41:
            self.pal[self.nr.get(0x43, 0) >> 6 & 1][self.pal_at] = v
            self.pal_at = self.pal_at + 1 & 255
        hooklib.NextModel.nextreg(self, reg, v)

    def write_port(self, regs, port, value, *x):
        if port == hwaddr.PORT_LAYER2:
            self.shows = bool(value & 2)
            if value & ~2:
                self.c['a Layer 2 mapping!'] += 1
        else:
            hooklib.NextModel.write_port(self, regs, port, value, *x)


class Machine:
    """The original (patch None) or the build from the same memory and registers."""

    def __init__(self, patch, speed=0):
        from .build import rom48
        from .sk import rw_simulator
        from skoolkit.simulator import Simulator
        rom = rom48()
        self.patch, self.caller, self.bad, self.guard = patch, speed, [], False
        self.sim = (Simulator if patch is None else rw_simulator())(list(rom) + [0] * (ALL - hwaddr.SCREEN), dict())
        self.mem, self.R, self.nx = self.sim.memory, self.sim.registers, None
        if patch is None:
            return
        y = patch.syms
        self.sim.low_writes = True
        self.pages = {y['PG_L2'] + i: [0] * PAGE for i in range(10)}                # not-address: two pages behind them are mapped, never written
        self.pages.update({y['PG_ART'] + i: list(p) for i, p in enumerate(patch.art)})
        self.pages.update({0xFF: list(rom[:PAGE]), DATA_PAGE: list(patch.data)})    # not-address: the ROM
        self.pages.update({p: None for p in LIVE.values() if p != 0xFF})            # not-address: the ROM
        self.mem[ORG:ORG + PAGE] = list(patch.page)
        self.nx = Next(self.sim, self.pages, speed=speed)
        self.nx.pal[0] = list(patch.palette())                                      # as setup leaves them
        self.nx.nr[0x43], self.nx.clip = 0x10, [0, 255, 0, LINES - 1]               # not-address: NextReg 0x43
        self.y, self.wait = y, y['h_show.neg_wait']
        self.sites = [(a, list(new)) for a, _o, new in patch.sites]

    def load(self, mem, regs):
        self.mem[hwaddr.SCREEN:ALL] = mem[hwaddr.SCREEN:ALL]
        t = self.R[RT]
        self.R[:] = list(regs)[:len(self.R)]
        self.R[RT] = t
        if self.patch is not None:
            for a, new in self.sites:
                self.mem[a:a + 3] = new

    def now(self):
        return self.nx.now() if self.nx else self.R[RT]

    def data(self, sym, n=1):
        a = self.y[sym]
        return (self.mem if self.nx.slot[0] == DATA_PAGE else self.pages[DATA_PAGE])[a:a + n]

    def interrupt(self):
        """The game's IM 2 handler from here to its RET."""
        R, m, nx = self.R, self.mem, self.nx
        if nx is not None and nx.slot != LIVE:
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

    def run(self, stop, sp, see=None, inject=None):
        """On to stop with this stack pointer -> T at 3.5 MHz, or None. see: called at the plotter's calls. inject: an interrupt at the
        first place from that instruction on that lets it in."""
        R, ops, m = self.R, self.sim.opcodes, self.mem
        t0, wait = self.now(), getattr(self, 'wait', -1)
        for n in range(900000):                             # not-address: an instruction budget
            pc = R[RPC]
            if pc == stop and R[RSP] == sp:
                return self.now() - t0
            if see and pc in CALLS:
                see(CALLS[pc], R, m)
            if pc == wait:                                  # the hook's waiting loop: its rounds but the last few in one go
                hl = 256 * R[RH] + R[RL]
                k = hl // 4 - 3                             # not-address: units a round
                if k > 0 and m[wait + 4] == 0xDA:           # not-address: JP C: the loop is whole
                    hl -= 4 * k
                    R[RH], R[RL] = hl >> 8, hl & 255
                    R[RT] += 32 * k
            if inject is not None and n >= inject and R[RIFF]:
                inject = None
                self.interrupt()
            ops[m[pc]]()
        return None

    def view(self):
        """Layer 2 as the registers show it: 128 x 256 palette entries (0 = nothing)."""
        nx, np = self.nx, _np()
        if not nx.shows:
            return np.zeros((LINES, 256), np.uint8)
        first = 2 * nx.nr.get(0x12, 0)                      # not-address: NextReg 0x12: its 16K bank
        return np.array([self.pages[first + i] for i in range(4)], np.uint8).reshape(LINES, 256)

    def colours(self):
        nx = self.nx
        return bytes(nx.pal[nx.nr.get(0x43, 0) >> 2 & 1])   # not-address: NextReg 0x43: the Layer 2 palette on show


# ---- what the original shows, from its own pieces, places and order ------------------------------------------------------
KIND_AT = {i: kind for kind, lo, hi in GROUPS for i in range(lo, hi)}


class Truth:
    """The pieces of one window -> its bits, and the figures as palette entries; Layer 2 from one event to the next."""

    def __init__(self):
        np = _np()
        self.c, self.cache, self.shell, self.unknown = collections.Counter(), {}, None, []
        self.sheet, self.on, self.flash = np.zeros((LINES, 256), np.uint8), False, None
        self.who = None                                     # the figure (1..) on each dot of the last paint

    def begin(self):
        self.figs, self.unknown = [], []

    def art(self, mem, a, kind, n):
        """The picture at a -> (dots, {place: entry}, {places of its line}, {places it clears outside itself})."""
        cols = columns(mem.__getitem__, a)
        key = kind, a, repr(cols)
        if key not in self.cache:
            d = dots(cols)
            solid, line, over = layers(d, kind)
            if kind in ('player', 'left_body') and BASE(n):
                over = set()
            self.cache[key] = d, {p: ENTRY[kind, 'body' if d.get(p) else 'inside'] for p in solid}, line, over
        return self.cache[key]

    def see(self, call, R, mem):
        """The plotter is called: a piece of the window's next figure."""
        w = lambda a: mem[a] + 256 * mem[a + 1]
        hl = 256 * R[RH] + R[RL]
        a, x, y = w(hl), w(S('piece.x')), mem[S('piece.y')]
        x, y = x - (x >> 15) * ALL, (y + 96 & 255) - 96     # not-address: 16 bits; how far above the window a piece can stand
        at = w(S('walk.place'))
        if call == 'plate':
            kind = 'plate'
        else:
            n = hl - S('pictures') >> 1
            if not dots(columns(mem.__getitem__, a)):
                return
            kind = KIND_AT.get(n)
            if kind is None:
                self.unknown.append(a)
                return
        if call in ('first', 'main') and kind == 'player':
            if self.shell == (mem[S('walk.passes')], bytes(mem[at - 7:at + 1])):
                kind = 'left_body'
                self.c['pieces of the body left behind'] += 1
        elif call in ('second', 'third', 'fourth') and self.figs:
            kind = self.figs[-1][0]
        art = self.art(mem, a, kind, None if call == 'plate' else n)
        if call in ('first', 'main') or not self.figs:
            self.figs.append([kind, []])
            self.c['figures'] += 1
        self.figs[-1][1].append((x, y, kind, art))

    def paint(self, clean):
        """clean: the room in the window, bits -> (what the original's window holds, the entries of one line more)."""
        np = _np()
        h = len(clean)
        both, own = clean.copy(), np.zeros((h + 1, WIDE), np.uint8)
        who = self.who = np.zeros((h + 1, WIDE), np.int32)
        for i, (_kind, pieces) in enumerate(self.figs):
            for x, y, kind, (_d, _s, line, _o) in pieces:                           # the lines first: they lie under every piece of it
                for px, py in line:
                    if 0 <= x + px < WIDE and 0 <= y + py <= h:
                        own[y + py, x + px], who[y + py, x + px] = ENTRY[kind, 'line'], i + 1
            for x, y, kind, (d, solid, _l, over) in pieces:
                for (px, py), v in d.items():
                    if 0 <= x + px < WIDE and 0 <= y + py < h:
                        both[y + py, x + px] = v
                for (px, py), v in solid.items():
                    if 0 <= x + px < WIDE and 0 <= y + py <= h:
                        own[y + py, x + px], who[y + py, x + px] = v, i + 1
                if kind in ('player', 'left_body'):
                    for px, py in over:
                        if 0 <= x + px < WIDE and 0 <= y + py <= h and own[y + py, x + px] not in (0, ENTRY[kind, 'line']):
                            own[y + py, x + px] = ENTRY[kind, 'inside']
        return both, own

    def colours(self, patch):
        pal = Patch.palette(patch)
        return pal if self.flash is None else bytes(v if v in (TRANS, BLACK) else self.flash for v in pal)


_ROWS = []


def bitmap(mem, first, lines, cell, cells=4):
    """Those lines of the screen: lines x dots."""
    if not _ROWS:
        for y in range(192):
            _ROWS.append(hwaddr.SCREEN + ((y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2))      # not-address: the screen's line order
    np = _np()
    return np.unpackbits(np.array([mem[_ROWS[first + y] + cell:_ROWS[first + y] + cell + cells] for y in range(lines)], np.uint8), axis=1)


SLOW, LAG = 1.012, 60000                                # not-address: a run of windows against the original's; T the build may ever be behind (two pictures wiped)
EVENTS = {S('window.begin'): ('window', S('window.shown')), S('page.wipe'): ('page', S('page.goes')), S('room.show'): ('room', S('room.goes')),
          S('shell.mark'): ('shell', S('shell.goes')), S('hit.flash'): ('flash', S('hit.flashed')), S('hit.calm'): ('calm', S('hit.calmed'))}


class Pair:
    def __init__(self, patch, speed=0):
        self.patch, self.o, self.b, self.truth = patch, Machine(None, speed), Machine(patch, speed), Truth()
        self.o_all, self.b_all, self.lag, self.worst, self.n, self.last = 0.0, 0.0, 0.0, [9.0, 0.0], 0, (0, 0)
        self.want, self.seen, self.frame = None, spritecheck.Passes(), 0
        code = S('plot.entry')
        self.scratch = range(code, code + 0x180)        # not-address: the plotter keeps its notes in its own code

    def load(self, mem, regs):
        for q in (self.o, self.b):
            q.load(mem, regs)

    def step(self, kind, stop, sp, inject=None):
        """Both machines from the loaded state to there -> problems."""
        o, b, t, out, np = self.o, self.b, self.truth, [], _np()
        t.begin()
        miss = b.data('v_miss')[0]
        a_in = o.R[RA]
        to = o.run(stop, sp, see=t.see if kind == 'window' else None)
        tb = b.run(stop, sp, inject=inject)
        if to is None or tb is None:
            return ['%s: the %s does not come to its end' % (kind, 'original' if to is None else 'build')]
        out += b.bad + ['%s: %s' % (kind, k) for k in b.nx.c if k.endswith('!')]
        b.bad = []
        b.nx.c.clear()
        if b.nx.nr[7] & 3 != b.caller:
            out.append('%s: the speed is not the caller\'s' % kind)
        if b.nx.slot != LIVE:
            out.append('%s: the paging is not the game\'s' % kind)
        wrong = [r for r in (KEPT if kind in ('window', 'shell', 'flash', 'calm') else CMP) + (RR,) if o.R[r] != b.R[r]]   # R: the game's random numbers
        if kind == 'room':
            wrong = [r for r in wrong if r != RIFF]
        if wrong:
            out.append('%s: registers %s' % (kind, wrong))
        self.last = to, tb
        if kind == 'window' and inject is None:
            self.o_all, self.b_all, self.n = self.o_all + to, self.b_all + tb, self.n + 1
            self.lag = max(self.lag, self.b_all - self.o_all)
            self.worst = [min(self.worst[0], tb / to), max(self.worst[1], tb / to)]
        m, pk = o.mem, lambda n: o.mem[S(n)]
        cell, line, lines = pk('window.cell'), pk('window.line'), pk('piece.lines')
        if kind == 'window':
            clean = np.unpackbits(np.array([m[S('room.clean') + 32 * (line + y) + cell:S('room.clean') + 32 * (line + y) + cell + 4]
                                            for y in range(lines)], np.uint8), axis=1)
            both, own = t.paint(clean)
            n = int((bitmap(m, line, lines, cell) != both).sum())
            if n:
                out.append('model: the original shows something else (%d dots)' % n)
            n = int((bitmap(b.mem, line, lines, cell) != clean).sum())
            if n:
                out.append('room: the window on the screen is not the clean room (%d dots)' % n)
            own = own[:LINES - line]
            t.sheet[line:line + len(own), 8 * cell:8 * cell + WIDE] = own
            t.on = True
            self.want = own
            self.figures_seen(b.view()[line:line + len(own), 8 * cell:8 * cell + WIDE], own)
            if b.data('v_miss')[0] != miss or t.unknown:
                out.append('no picture: a figure shown without its picture (%s)' % ['%04X' % a for a in t.unknown[:4]])
        elif kind in ('page', 'room'):
            t.sheet[:] = 0
            t.on, t.flash = False, None if t.on else t.flash
        elif kind == 'shell':
            r = S('record')
            t.shell = pk('walk.passes'), bytes(m[r:r + 7]) + b'\xff'
        elif kind == 'flash':
            t.flash = FLASH[a_in & 7]
        elif kind == 'calm':
            t.flash = None
        n = int((b.view() != t.sheet).sum())
        if n:
            out.append('figures: Layer 2 is not the figures (%s, %d dots)' % (kind, n))
        if b.nx.shows != t.on:
            out.append('figures: Layer 2 is %s (%s)' % ('off' if t.on else 'on', kind))
        if b.colours() != t.colours(self.patch):
            out.append('colours: not the figures\' own (%s)' % kind)
        x, y = np.array(m[hwaddr.SCREEN:ALL], np.uint8), np.array(b.mem[hwaddr.SCREEN:ALL], np.uint8)
        left = [a for a in (np.nonzero(x != y)[0] + hwaddr.SCREEN).tolist() if not self.allowed(kind, a, cell, line, lines)]
        if left:
            out.append('%s: memory (%d, %s)' % (kind, len(left), ['%04X' % a for a in left[:6]]))
        return out

    def figures_seen(self, have, own):
        """The window's figures with a dot on show (one without a known picture too), and those whose own dots Layer 2 holds."""
        t = self.truth
        who = t.who[:len(own)]
        on = [i for i in range(len(t.figs)) if ((who == i + 1) & (own != 0)).any()]
        full = [i for i in on if (have[(who == i + 1) & (own != 0)] == own[(who == i + 1) & (own != 0)]).all()]
        self.seen.add(self.frame, on + ['%04X' % a for a in t.unknown], full)

    def allowed(self, kind, a, cell, line, lines):
        """What may differ behind an event: the hooked places, dead stack; behind a window the plotter's notes in its own code, the window's
        buffer and its place on the screen (compared as pictures)."""
        if any(s <= a < s + 3 for s, _n in self.b.sites) or self.o.R[RSP] - 200 <= a < self.o.R[RSP]:                   # not-address: dead stack
            return True
        if kind != 'window':
            return False
        if a in self.scratch or a - S('window.buffer') in range(160):               # not-address: 40 lines of 4 bytes
            return True
        a -= hwaddr.SCREEN
        return 0 <= a < 0x1000 and cell <= a & 31 < cell + 4 and line <= (a >> 5 & 0xC0 | a >> 8 & 7 | a >> 2 & 0x38) < line + lines    # not-address: the screen's order


def hook_times(checker):
    """-> T of the original and of the build in every window so far"""
    p = checker.pair
    return (p.o_all, p.b_all) if p else (0, 0)


def flat(mem):
    m = getattr(mem, 'memory', None)                        # a 128K's memory: the four banks in place
    return [b for k in m[:4] for b in k] if m else mem


def verify(patch, rzx_path, stop=None, collect=0, progress=None, seen=None):
    """-> (Counter, examples, states of windows for the unit cases, the Pair)"""
    from .simrun import play_rzx
    c, ex, states = collections.Counter(), collections.defaultdict(list), []
    inter = {a + k for a, _o, _n in patch.sites for k in (1, 2)}
    shown, ended = S('window.shown'), S('pass.end')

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
            last, h.last = h.last, pc
            if h.then and pc == shown and h.R[RSP] == h.then[0]:
                for r, v in zip(MAIN, h.then[1]):
                    h.R[r] = v                              # the replay goes on with the build's registers
                h.then = None
            if pc in inter and not 0 < pc - last < 3 and last not in inter:
                h.fail('jump: into a patched instruction (%04X %04X)' % (last, pc))
            if pc == ended and h.pair and h.pair.truth.on:
                h.whole()
            e = EVENTS.get(pc)
            if e is None:
                return
            kind, goal = e
            mem = flat(h.mem)
            if h.pair is None:
                patch.make(mem.__getitem__)
                h.pair = Pair(patch)
                h.pair.seen = h.pair.seen if seen is None else seen
            c['%s events' % kind] += 1
            sp = h.R[RSP]
            if kind == 'window' and collect and len(states) < collect and c['window events'] % 61 == 9:        # not-address: a stride
                states.append((list(h.R), bytes(mem)))
            h.pair.load(mem, h.R)
            h.pair.frame = h.frame
            for w in h.pair.step(kind, goal, sp):
                h.fail(w)
            if kind == 'window':
                h.then = sp, [h.pair.b.R[r] for r in MAIN]
                k = h.pair.want
                if k is not None and h.pair.truth.on:
                    c['figure dots compared'] += int((k > 0).sum())
                    c['visible colour cells checked'] += sum(bool(k[y:y + 8, x:x + 8].any()) for y in range(0, len(k), 8) for x in range(0, WIDE, 8))

        def whole(h):
            """The end of a pass: lit dots on Layer 2 that the original's screen does not have. (Its room can have changed under a figure.)"""
            np, t = _np(), h.pair.truth
            lit = np.isin(t.sheet, [ENTRY[k, 'body'] for k in KINDS])
            n = int((lit & (bitmap([0] * hwaddr.SCREEN + list(h.mem.banks[5]), 0, LINES, 0, 32) == 0)).sum())
            c['views'] += 1
            c['views with a lit dot the original does not show'] += n > 0
            c['lit dots the original does not show'] += n
            c['lit dots in views'] += int(lit.sum())

    h = H()
    c['frames'] = play_rzx(rzx_path, h, stop=stop)
    if h.pair:
        c.update(h.pair.truth.c)
        p = h.pair
        c['picture forms seen'] = len(p.truth.cache)
        if c['lit dots the original does not show'] * 500 > c['lit dots in views']:                                       # not-address: a five-hundredth
            h.fail('views: figures stand where the original has none (%d dots)' % c['lit dots the original does not show'])
        if p.n and p.b_all > p.o_all * SLOW + LAG:
            h.fail('time: the build is slower (%.4f)' % (p.o_all / p.b_all))
        if p.n and p.b_all < p.o_all / SLOW - LAG:
            h.fail('time: the build is faster (%.4f)' % (p.o_all / p.b_all))
        if p.lag > LAG + p.o_all / 500:                 # not-address: a five-hundredth of the time
            h.fail('time: the build falls behind (%d T)' % p.lag)
    return c, dict(ex), states, h.pair


# ---- unit cases --------------------------------------------------------------------------------------------------------------
class Bench:
    """Windows made up from a state of the recording: the game's own walk with records of our choice."""

    def __init__(self, patch, state, speed=0):
        self.regs, ram = state
        self.mem = list(ram)
        patch.make(self.mem.__getitem__)
        self.why, self.pair, self.owed = [], Pair(patch, speed), 0

    def event(self, kind, a=None, inject=None, poke=(), iff=1):
        """One hooked place by itself, from the state's memory."""
        mem, regs = list(self.mem), list(self.regs)
        for at, v in poke:
            mem[at] = v & 255
        pc = next(p for p, e in EVENTS.items() if e[0] == kind)
        regs[RPC], regs[RIFF] = pc, iff                     # interrupts are on there, but for a pass's first window, which has a piece to switch them on
        if a is not None:
            regs[RA] = a
        self.pair.load(mem, regs)
        self.why += self.pair.step(kind, EVENTS[pc][1], regs[RSP], inject=inject)

    def window(self, records=None, cell=10, line=40, lines=40, burst=0, inject=None, extra=()):
        """records: (entry of the picture table or (first, second, third, fourth) of the player, x and line on the screen, class or None), back to
        front; None: the state's own window."""
        poke = []
        if records is not None:
            poke = [(S('window.cell'), cell), (S('window.line'), line), (S('piece.lines'), lines), (S('piece.last'), lines - 1), (S('burst.on'), burst)]
            at = S('depth.list')
            for pic, x, y, plate_no in records:
                him = isinstance(pic, tuple)
                e = S('pictures') + 2 * (pic[0] if him else pic)
                poke += zip(range(at, at + 8), (y, 0x80 if him else 1, x & 255, x >> 8 & 255, y, e & 255, e >> 8, 0xFF if plate_no is None else plate_no))      # not-address: a record's fields
                if him:
                    for n, i in zip(HIS, pic):
                        e = S('pictures') + 2 * i
                        w = T.expected('local.' + n)
                        poke += [(w[1] + 256 * w[2], e & 255), (w[1] + 256 * w[2] + 1, e >> 8)]
                at += 8
            poke.append((at, 0xFF))                         # not-address: the list's end
        poke += list(extra)
        o0, b0 = self.pair.o_all, self.pair.b_all
        self.event('window', inject=inject, poke=poke)
        if inject is None:
            lo, hi = self.pair.b.data('v_debt', 2)
            owed, self.owed = self.owed, 8 * (lo + 256 * hi - (hi > 127) * ALL)     # not-address: a signed word
            d = self.pair.b_all - b0 - (self.pair.o_all - o0) + self.owed - owed
            if abs(d) > 9000:                               # not-address: T
                self.why.append('time: a window takes %d T more than the original\'s and the hooks do not know it' % d)


HIS = ('his.first', 'his.second', 'his.third', 'his.fourth')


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
    b = Bench(patch, states[-1])
    y = patch.syms
    if patch.data[y['PAL']:y['PAL'] + 256] != Patch(cmap={}).palette():
        b.why.append('palette: a kind has another colour')
    done('palette', b)
    b.window()
    b.window()
    done('own window', b)
    him, other = (1, 19, 12, 23), (107, 0, 0, 26)           # not-address: entries of the picture table
    droid = 109                                             # not-address: an entry of the picture table
    single = [i for kind, lo, hi in GROUPS for i in range(lo, hi)]
    for i, n in enumerate(single[::7 if few else 1]):       # every picture, at every shift, behind and in front of others
        b.window([(droid, 92, 74, None), (n, 90 + i % 8, 70 + i % 3, None), (n, 70 + i % 40, 79, None)])
        done('pictures', b)
    for n in PLATES:
        b.window([(droid, 96 + n // 2, 78, n)])
        done('plates', b)
    for i, first in enumerate((1, 2, 3, 4, 5, 105, 106, 107)[::5 if few else 1]):                       # not-address: his bodies
        for k in range(4):
            b.window([(droid, 90, 66, 4), ((first, (0, 19, 20, 21)[k], (0, 11, 13, 17)[k], 23 + k), 92 + i, 78, None), (124, 84, 74, None)])
        done('player', b)
    for burst in (1,):
        b.window([(other, 92, 78, None), (droid, 100, 76, None)], burst=burst)                          # his droid bursts: one piece of him
        done('player bursting', b)
    for cell, line, lines in ((0, 0, 32), (28, 0, 40), (0, 88, 40), (28, 96, 32), (12, 31, 40), (5, 63, 33), (7, 95, 33), (3, 104, 24)):
        for dx in range(-17, 42, 6 if not few else 20):
            for dy in range(-6, 62, 11 if not few else 30):
                b.window([(him, 8 * cell + dx, line + dy, None), (droid, 8 * cell + 24 - dx, line + dy, 8)], cell, line, lines)
        done('edges', b)
    b.window([(droid, 81 + 2 * i, 60 + i, 4) for i in range(8)] + [(him, 100, 79, None)])
    b.window([])
    b.window([])
    done('many, none', b)
    for first in ('page', 'room'):                          # both pictures wiped, then one window after the other
        b.window([(droid, 96, 78, 6)])
        b.event(first)
        for cell in (2, 20, 9):
            b.window([(him, 8 * cell + 16, 78, None)], cell)
        b.event(first)
        b.event(first)
        b.window([(him, 96, 78, None)])
        done('view wiped: %s' % first, b)
    for ink in (4, 5, 6, 7):
        b.event('flash', a=ink)
        b.window([(him, 96, 78, None), (droid, 90, 70, 4)])
    b.event('calm')
    b.event('flash', a=6)
    b.event('room')
    b.window([(him, 96, 78, None)])
    done('hit', b)
    r = S('record')
    rec = (78, 0x80, 96, 0, 78, 0x80, 0x80, 0xFF)           # not-address: a record's fields
    e = S('pictures') + 2 * him[0]
    rec = rec[:5] + (e & 255, e >> 8, 0xFF)                 # not-address: no plate
    b.event('shell', a=0x80, poke=list(zip(range(r, r + 8), rec)))
    b.window([(him, 96, 78, None), (him, 100, 79, None)])
    if few or b.pair.truth.c['pieces of the body left behind'] == 0:
        b.why.append('left body: not met') if not few else None
    done('left body', b)

    def r_only():                                           # made-up pictures: only the registers, R among them, are judged
        b.why = [w for w in b.why if 'come to its end' in w or ': registers' in w and '15' in w.split('registers')[1]]
    at, pic, rng = S('pictures') + 2 * droid, S('tail.place'), random.Random(28)
    for i in range(12 if few else 200):                     # every path of the plotter: the columns' count, place, height, cut, end
        data = [rng.randrange(1, 6)]
        for _k in range(data[0]):
            h = 0 if rng.randrange(6) == 0 else rng.randrange(1, 14)
            data += [rng.randrange(-24, 40) & 255, rng.randrange(-30, 46) & 255, h | rng.choice((0, 0x80))]
            data += [rng.randrange(256) for _j in range(h)]
        b.window([(droid, 80 + rng.randrange(-20, 40), 60 + rng.randrange(-30, 46), None)], lines=rng.randrange(24, 41),
                 extra=[(at, pic & 255), (at + 1, pic >> 8)] + list(zip(range(pic, pic + len(data)), data)))
        r_only()
        done('R: the plotter\'s paths', b)
    b.window([(droid, 80 + i % 24, 60, None) for i in range(42)])               # not-address: more pieces than the list takes: the game's own plotter runs
    r_only()
    done('R: a piece the game draws itself', b)
    for iff in (0, 1):
        b.window([(droid, 96, 78, None)])
        b.event('page', iff=iff)
        b.event('page', iff=iff)
        r_only()
        done('R: interrupts on and off', b)
    if few:
        return
    for speed in (1, 2):
        q = Bench(patch, states[-1], speed)
        q.window([(him, 96, 78, None)])
        q.event('room')
        q.why = [w for w in q.why if not w.startswith('time')]
        done('another speed', q)
    for n in range(0, 9000, 450):                           # not-address: an interrupt before that instruction
        b.window([(him, 96, 78, None), (droid, 90, 70, 4)], inject=n)
    b.why = [w for w in b.why if ': memory' not in w and ': registers' not in w]          # the handler's own counters move on in the build alone
    done('interrupts', b)
    for s in states[:-1]:
        q = Bench(patch, s)
        q.window()
        q.window()
        done('other windows', q)


def negative_patches():
    """-> [(what is broken, Patch)]"""
    nop = lambda n: bytes(n)

    class Hole(Patch):
        def make(self, peek):
            Patch.make(self, peek)
            d = bytearray(self.data)
            d[self.syms['RECS'] + 8 * 109] = 0xFF           # not-address: 0xFF: no picture
            self.data = bytes(d)
            return self

    class Tint(Patch):
        def palette(self):
            p = bytearray(Patch.palette(self))
            p[ENTRY['droid', 'body']] = COLOUR['player']
            return bytes(p)

    class Later(Patch):
        """A picture stands one line lower in its page."""
        def make(self, peek):
            Patch.make(self, peek)
            d = bytearray(self.data)
            at = self.syms['RECS'] + 8 * 109 + 1            # not-address: a picture's row
            v = d[at] + 256 * d[at + 1] + COLS
            d[at:at + 2] = v.to_bytes(2, 'little')
            self.data = bytes(d)
            return self
    out = [(what, Patch(cmap={}, poke=poke)) for what, poke in (
        ('no wait for the original\'s time', {('h_show.neg_wait', 4): b'\x21'}),
        ('the hidden picture is never shown', {('h_show.neg_flip', 1): b'\0'}),
        ('the last window is not taken over', {'compose.neg_sync': b'\xaf'}),
        ('the window\'s old figures stay', {'clear.neg_clear': b'\xc9'}),
        ('the game\'s own copy is left out', {'h_show.neg_copy': nop(3)}),
        ('the speed stays at 28 MHz', {'piece.neg_speed': nop(3)}),
        ('Layer 2 stays on under a page', {'off.neg_off': nop(2)}),
        ('no flash when the player is hit', {'h_flash.neg_flash': b'\xaf'}),
        ('the flash does not end', {'calm.neg_calm': nop(4)}),
        ('the left body in the player\'s colour', {'h_shell.neg_shell': nop(3)}),
        ('R: not the plotter\'s after a piece', {('piece.neg_rpiece', 1): b'\0'}),
        ('R: a piece the game draws itself', {('piece.neg_rmiss', 2): b'\0'}),
        ('R: a column cut at the bottom', {('owe.neg_rlow', 1): b'\0'}),
        ('R: the column that ends a picture', {('owe.neg_rend', 1): b'\0'}),
        ('R: before the game\'s copy', {('h_show.neg_rcopy', 2): b'\0'}),
        ('R: behind the game\'s copy', {('h_show.neg_rshow', 2): b'\0'}),
        ('R: a page or a room', {('off.neg_roff', 2): b'\0'}),
        ('R: the body left behind', {('h_shell.neg_rshell', 2): b'\0'}),
        ('R: the flash', {('h_flash.neg_rflash', 2): b'\0'}),
        ('R: the flash ends', {('h_calm.neg_rcalm', 2): b'\0'}))]
    return out + [('a figure is shown without a picture', Hole(cmap={})), ('droids in the player\'s colour', Tint(cmap={})),
                  ('a picture one line off', Later(cmap={}))]


# ---- auto ---------------------------------------------------------------------------------------------------------------
NEG_FRAMES = 1300                               # not-address: frames of a negative control's replay: the first windows
STATE_FRAMES = 3000                             # not-address: a short run takes its states from here
VIS_METHOD = 'the original\'s order and dots'
VIS_ZERO = 'every dot of every shown picture is compared with its figure\'s own colour'


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (figures on two Layer 2 pictures, in the game\'s own drawing order)' % GAME)
    ok, patch = build(z80, out, name, say)
    seen = spritecheck.Passes()
    say('Colours   : %s; black inside and line; all in the flash\'s ink while the player is hit' % ', '.join('%s %s' % (k.replace('_', ' '), NAMES[COLOUR[k]]) for k in KINDS))
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        patch = Patch(cmap={})                              # the figures' own colours: what the original's pictures give
        c, ex, states, pair = verify(patch, r, stop=quick, collect=8, seen=seen)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if len(states) < 8:                                 # not-address: a short run: its unit cases need windows of the game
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
        say('Verify    : %s  %d frames, %d windows, %d views, %d rooms, %d pages, %d figures, %d figure dots, windows with a figure without its picture %d -> %s' % (
            os.path.basename(str(r)), c['frames'], c['window events'], c['views'], c['room events'], c['page events'], c['figures'],
            c['figure dots compared'], c['no picture: a figure shown without its picture!'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        if pair and pair.n:
            say('            time of a window (drawing, copy): %.4f of the original (%d of them; single ones %.4f to %.4f); lit dots the original does not show: %d of %d' % (
                pair.o_all / pair.b_all, pair.n, 1 / pair.worst[1], 1 / pair.worst[0], c['lit dots the original does not show'], c['lit dots in views']))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:300]))
    if a.rzx:
        say('Sprites   : %s' % spritecheck.report(runchecks.RUN, seen))
        ok = ok and runchecks.RUN[-1]['status'] != 'fail'
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
