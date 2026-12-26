"""Turmoil (Bug-Byte, 1984, 48K) - engine 'turmoil': the player, the Arabs, the carried can, the falling drops and the
spilled oil as hardware sprites. Facts and design: games/turmoil.md; hooks: asm/turmoil_hooks.asm; the game's places:
docs/sites/turmoil.json (no address stands here).

The game runs free and stores each figure on the shown screen as an opaque box with its own colour in the cells under it.
The build sends the eight draws of moving figures to hooks: the figure's sprites are set at once, then a copy of the game's
own plotter runs whose stores are reads (the same time, nothing painted). A record or picture the build does not know is
drawn by the game's own plotter. Patterns are made by the build from the game's pictures: ink in one fixed colour a figure
type, black inside the body, a black outline of one pixel.

verify() replays the recording on the ORIGINAL game; at every hook site it runs the original and the patched code from the
same state and compares registers, memory, the sprites with a model built from the live memory, and the model with the
original's own screen. lockstep() replays the recording on the PATCHED game as a whole (hook instructions not counted) and
compares its memory and its picture (screen and sprites) with the original's at the top of every pass.
"""
import collections
import copy
import hashlib
import json
import os

from . import enginekit, figmask, figoutline, hooklib, hwaddr, runchecks, scenerypaint, sitetable, tailplace

ENGINE = RECORD_NAME = 'turmoil'
T = sitetable.load(ENGINE)
S = T.site
RAM = hwaddr.BANK_SIZE
SCREEN, ATTR = hwaddr.SCREEN, hwaddr.ATTR
SCREEN_END = ATTR + hwaddr.ATTR_SIZE
PTRS = S('local.picture.page')
PLAYER, ARABS, CAN, DROP, OIL = (S('local.record.' + n) for n in ('player', 'arabs', 'can', 'drop', 'oil'))
TOP, AFTER, COPY, PASS = S('main.loop'), S('local.main.after'), S('local.picture.copy'), S('local.pass')
END, AFTER_END, ERASE = S('local.drive'), S('local.drive.after'), S('local.erase')
STACK, IY = S('local.stack.top'), S('local.sysvars')
PLAIN, MIRROR, SMALL, SMALLM = (S(n) for n in ('plotter.entry', 'local.plotter.mirror', 'local.plotter.small', 'local.plotter.smallm'))
PAGE8K = 8192                   # not-address
ROM_ORG, WINDOW, SETUP_ORG = 0x3880, 0xA000, 0xD000     # not-address: the alt ROM hooks, slot 5, the loader stub's setup
ALT_PAGE, HPAGE, PATPAGE, SLOT5 = 24, 25, 22, 5         # 8K pages: alt ROM image, hook page, patterns; the game's slot 5
BIGT, INFO, SMALLT, PAYBIG, PAYSML = 0x500, 0x600, 0x730, 0x800, 0xC40                # not-address: the hook page's tables
STACK_SPAN = 64                 # not-address: bytes under the stack top that hold dead return addresses at a pass
# site: (hook, first byte of the patched instruction, wide picture, mirrored)
DRAWS = {S('local.player.mirrored'): ('e_mirror', 0xC2, True, True), S('local.player.plain'): ('e_plain', 0xC3, True, False),
         S('local.arab.plain'): ('e_plain', 0xCA, True, False), S('local.arab.mirrored'): ('e_mirror', 0xC3, True, True),
         S('local.can.plain'): ('e_small', 0xCA, False, False), S('local.can.mirrored'): ('e_smallm', 0xC3, False, True),
         S('local.drop.draw'): ('e_small', 0xC4, False, False), S('local.oil.draw'): ('e_small', 0xCD, False, False)}
OTHERS = {TOP: ('e_top', 0xC3), COPY: ('e_copy', 0xC3), END: ('e_end', 0xC3)}
INTERIORS = tuple(a + k for a in tuple(DRAWS) + tuple(OTHERS) for k in (1, 2))
CMP = hooklib.CMP_R             # R too: the hooks give it back
F = hooklib.F
INK, INSIDE, RING = 1, 2, 3     # the pattern values

# record: (figure type, first sprite, sprites); a higher sprite is in front (asm: recs)
RECS = {DROP: ('DROP', 0, 2), PLAYER: ('PLAYER', 20, 8), CAN: ('CAN', 28, 2)}
RECS.update({OIL + 9 * n: ('OIL', 2 + 2 * n, 2) for n in range(8)})
RECS[OIL + 72] = ('DROP', 18, 2)
RECS.update({ARABS + 11 * n: ('ARAB', 30 + 8 * n, 8) for n in range(3)})
FRONT = sorted(RECS, key=lambda r: RECS[r][1])
# the pictures: numbers in the pointer table (player, Arabs) and addresses (8 pixels wide), from the whole recording and, for the
# player's death (83 to 89, then the Arabs' puff 77, 79, 81, 91), which the recording never shows, from the game run alone
PLAYER_PICS = (83, 85, 87, 89, 93, 111, 113, 140, 142, 144, 146, 148, 150, 152)
ARAB_PICS = (67, 69, 71, 73, 75, 77, 79, 81, 91, 103, 105, 107, 109, 115, 117, 119, 121, 123, 125, 127, 129, 131, 133)
CAN_PIC, CAN_LEVELS = S('local.pictures.small') + 173, 6       # the game changes the can's picture as it fills (0 to 5)
SMALL_PICS = tuple(S('local.pictures.small') + n for n in (0, 5, 312, 322, 325, 328, 332, 337, 343, 350, 357, 364, 377, 390, 405, 414, 423, 433))
KEY = {n: 'PLAYER' for n in PLAYER_PICS}
KEY.update({n: 'ARAB' for n in ARAB_PICS})
NSPR = 54

# The sprite colours (RRRGGGBB), one fixed colour a figure type: change them here. The can alone has two: the game's own
# (empty white, filled yellow), which tell the player whether he carries oil.
WHITE, BLACK, MAGENTA, YELLOW, CYAN = 0xB6, 0x00, 0xA2, 0xB4, 0x16
FIGURES = ['PLAYER', 'ARAB', 'CAN', 'FULLCAN', 'DROP', 'OIL']
INKS = dict(zip(FIGURES, [CYAN, MAGENTA, WHITE, YELLOW, YELLOW, YELLOW]))
OUTLINE = BLACK                 # one colour for every figure's outline
PAINTS = [0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0xE0, 0x1C, 0x1F, 0xFC, 0xFF]   # entries 4-15 of every figure, for paint
VISIBLE_METHOD = ('per figure drawn, the colour cells under its ink: a cell holds a figure colour when the hooked draw wrote the '
                  'screen or its colour there; in the original, when its draw did')


def load_profile():
    return enginekit.load_profile(ENGINE)


def is_turmoil(snap):
    try:
        return T.accepts(snap)
    except Exception:           # noqa: BLE001 - any other snapshot kind is not this game
        return False


def _w(m, a):
    return m[a] | m[a + 1] << 8


# ---- the pictures ---------------------------------------------------------------------------------------------------

def picture_at(m, a, wide):
    """The picture at a: (height, width, {(x, y)} ink, y 0 the top line). Rows come from the bottom up."""
    h, w, n = m[a], m[a + 1], 2 if wide else 1
    ink = set()
    for r in range(h):
        v = int.from_bytes(bytes(m[a + 2 + n * r + k] for k in range(n)), 'big')
        ink.update((x, h - 1 - r) for x in range(w) if v >> (8 * n - 1 - x) & 1)
    return h, w, ink


def pictures(m):
    """{('PLAYER' | 'ARAB' | 'SMALL', number or address): (address, height, width, ink)}"""
    out = {}
    for name, nums in (('PLAYER', PLAYER_PICS), ('ARAB', ARAB_PICS)):
        for n in nums:
            a = _w(m, PTRS + n)
            out[name, n] = (a,) + picture_at(m, a, True)
    for a in SMALL_PICS:
        out['SMALL', a] = (a,) + picture_at(m, a, False)
    raw = bytearray(m[CAN_PIC + i] for i in range(2 + m[CAN_PIC]))
    for n in range(min(m[CAN], CAN_LEVELS - 1), 0, -1):     # back to the empty can
        _fill(raw, n)
    for n in range(CAN_LEVELS):
        if n:
            _fill(raw, n)
        out['CAN', n] = (CAN_PIC,) + picture_at(raw, 0, False)
    return out


def _fill(raw, n):
    """The can's picture between n - 1 and n parts full, as the game does it: two bits changed in two rows (0xD5A1)."""
    raw[2 + n + 1] ^= 0x18
    raw[2 + n + 2] ^= 0x18


def bodies(pics, notes=None):
    """{key: body mask}: the picture's shape (the game has no masks), with the notes' `- Figure mask:` lines."""
    if notes is None:
        notes = _notes()
    over, bad = figmask.overrides(notes)
    if bad:
        raise ValueError(bad[0])
    out = {}
    for name in ('PLAYER', 'ARAB', 'SMALL', 'CAN'):
        keys = [k for k in pics if k[0] == name]
        out.update(zip(keys, figmask.body_masks([(pics[k][2], pics[k][1], pics[k][3]) for k in keys], None, over.get(name, ()))))
    return out


def values(ink, body, outline=True):
    """{(x, y): INK | INSIDE | RING}: solid inside the body, a 1-pixel outline (up, down, left, right)."""
    v = {p: INSIDE for p in body}
    v.update({p: INK for p in ink})
    if outline and ink:
        v.update({p: RING for p in figoutline.outline(set(body)) if p not in v})
    return v


def key(k, row, byte):
    return '%s:%d:%d,%d' % (k[0], k[1], row, byte)


def check(vals):
    """The check byte of a colour map entry: the made values of its 8 pixels, folded."""
    n = 0
    for v in vals:
        n = (n * 5 + v) & 255
    return n


def pattern(k, v, cmap=None):
    """Pattern values -> 4-bit 16 x 16 patterns, row by row: 1 x 1 (8-pixel pictures), 1 x 2 or 2 x 2; its ink's left edge and
    the picture's top line are at (1, 1). cmap: a colour map (docs/COLOURS.md): key NAME:picture:line,byte of the field, 8 values (0: as made), 4th
    item: a mask of pixels painted see-through."""
    cw = spread(k, v)[1]
    cols, rows = columns(cw), 1 if k[0] in ('SMALL', 'CAN') else 2
    v = {(x - spread(k, v)[0], y): n for (x, y), n in v.items()}
    f = [[v.get((x - 1, y - 1), 0) for x in range(16 * cols)] for y in range(16 * rows)]
    if len([p for p in v if p[0] + 1 >= 16 * cols or p[1] + 1 >= 16 * rows]):
        raise ValueError('picture %s does not fit its patterns' % (k,))
    for y in range(16 * rows) if cmap else ():
        for b in range(2 * cols):
            e = cmap.get(key(k, y, b))
            if not e or e[0] != check(f[y][8 * b:8 * b + 8]):
                continue
            for i in range(8):
                n = int(e[2][i], 16) if isinstance(e[2], str) else e[2][i]
                if len(e) > 3 and e[3] >> (7 - i) & 1:
                    f[y][8 * b + i] = 0
                elif n:
                    f[y][8 * b + i] = n
    out = bytearray()
    for ty in range(rows):
        for tx in range(cols):
            for y in range(16):
                r = f[16 * ty + y][16 * tx:16 * tx + 16]
                out += bytes(r[i] << 4 | r[i + 1] for i in range(0, 16, 2))
    return bytes(out)


def painted(k, v, cmap):
    """A picture's values as its patterns hold them with a paint map (the checks' model)."""
    data, (x0, w) = pattern(k, v, cmap), spread(k, v)
    cols, out = columns(w), {}
    for t in range(len(data) // 128):
        for j, byte in enumerate(data[128 * t:128 * t + 128]):
            x, y = 16 * (t % cols) + 2 * (j % 8), 16 * (t // cols) + j // 8
            for i, n in enumerate((byte >> 4, byte & 15)):
                if n:
                    out[x + i - 1 + x0, y - 1] = n
    return out


def spread(k, v):
    """(first column, width) of the ink of a picture's values; an 8-pixel picture whole; an empty picture one column."""
    xs = [x for (x, y), n in v.items() if n == INK]
    if k[0] in ('SMALL', 'CAN'):
        return 0, 8
    return (min(xs), max(xs) - min(xs) + 1) if xs else (0, 1)


def columns(w):
    return 1 if w + 2 <= 16 else 2


BIG2, CANX = 289, 82           # T: a figure of two columns, the can
NOROW = 74                      # T: no row can be left out
PASSED = (99, 124)              # T: a line of the 8-pixel list searched past, another high byte / the same


def extra(k, a, lines, cols=1):
    """The T a picture's hook takes beyond HOOK_T: 2 bytes of its line. lines: the addresses searched before it."""
    t = BIG2 * (cols - 1) + sum(PASSED[b >> 8 == a >> 8] for b in lines) + (CANX if k[0] == 'CAN' else 0)
    return t.to_bytes(2, 'little')


def make(m, cmap=None, outline=True, notes=None):
    """-> (16K of patterns, {offset in the hook page: table bytes}, {key: first pattern})"""
    pics = pictures(m)
    body = bodies(pics, notes)
    pats, first, lines = b'', {}, []
    big, info, small = bytearray(b'\xFF' * 256), bytearray(), bytearray()
    for k, (a, h, w, ink) in pics.items():
        n = first[k] = len(pats) // 128
        v = values(ink, body[k].body, outline)
        pats += pattern(k, v, cmap)
        x0, cw = spread(k, v) if k[0] not in ('SMALL', 'CAN') else (0, w)
        if k[0] == 'CAN' and k[1]:
            pass                                # its patterns follow the empty can's
        elif k[0] in ('SMALL', 'CAN'):
            small += a.to_bytes(2, 'little') + bytes([n, h, w, 0, 0]) + extra(k, a, lines)
            lines.append(a)
        else:
            big[k[1]] = len(info) // 8
            info += bytes([n, columns(cw), h, cw, x0, w - x0 - cw]) + extra(k, a, (), columns(cw))
    if len(pats) > 2 * PAGE8K or len(info) > SMALLT - INFO:
        raise ValueError('too many pictures')
    return pats + bytes(2 * PAGE8K - len(pats)), {BIGT: bytes(big), INFO: bytes(info), SMALLT: bytes(small) + bytes(2)}, first


# the four plotters: (entry, bytes to its row loop, wide)
PLOTTERS = ((PLAIN, 0x17, True), (MIRROR, 0x17, True), (SMALL, 0x14, False), (SMALLM, 0x14, False))
MARGIN = 8000                   # not-address: T a wide figure's draw can pay back for the other hooks of the pass
HOOK_T = (2917, 2969, 2430, 2461)       # not-address: T a draw's hook takes beyond the jump it replaces (corrections: extra())
_rows = {}


def row_times(m):
    """{(plotter entry, width, x & 7): (T and fetches before the first row, T and fetches of a row)}, measured on the game's own
    plotters in the simulator."""
    from skoolkit.simulator import Simulator
    k0 = bytes(m[SMALL:SMALLM + 0x90])
    if k0 in _rows:
        return _rows[k0]
    out = {}
    pic, ix = 0x9000, PLAYER     # not-address: a scratch picture in this simulator's memory
    sim = Simulator(list(m), {})
    R, mem, ops = sim.registers, sim.memory, sim.opcodes
    mem[PTRS + 2], mem[PTRS + 3] = pic & 255, pic >> 8
    for entry, off, wide in PLOTTERS:
        for w in range(1, 17 if wide else 9):
            for x in range(8):
                mem[pic], mem[pic + 1] = 4, w
                for i, v in enumerate((0, 2, 0, 7, 100, 64 + x)):
                    mem[ix + i] = v
                if not wide:
                    mem[ix + 1], mem[ix + 2] = pic & 255, pic >> 8
                R[8], R[9], R[10], R[11], R[12], R[24], R[25] = ix >> 8, ix & 255, IY >> 8, IY & 255, STACK - 2, entry, 0
                n, at = 0, []
                while len(at) < 3:
                    if R[24] == entry + off:
                        at.append((R[25], n))
                    r0, op = R[15], mem[R[24]]
                    ops[op]()
                    n += (R[15] - r0) & 127
                out[entry, w, x] = at[0] + (at[1][0] - at[0][0], at[1][1] - at[0][1])
                if (at[2][0] - at[1][0], at[2][1] - at[1][1]) != out[entry, w, x][2:]:
                    raise ValueError('rows of one figure take different times')
    _rows[k0] = out
    return out


def pay_tables(m):
    """{offset in the hook page: bytes}: for every plotter, width and x & 7 the rows left out, the wait and the fetches left out."""
    t, both = row_times(m), {PAYBIG: b'', PAYSML: b''}
    for (entry, off, wide), cost in zip(PLOTTERS, HOOK_T):
        tab = bytearray()
        for w in range(1, 17 if wide else 9):
            for x in range(8):
                t0, n0, tr, nr = t[entry, w, x]
                k = max(0, -int(-(cost + (MARGIN if wide else 0) - t0) // tr))
                tab += bytes([k]) + (t0 + k * tr - cost).to_bytes(2, 'little') + bytes([(n0 + k * nr) & 127])
        t0, n0 = t[entry, 8, 0][:2]
        tab += bytes([0]) + (t0 - cost - NOROW & 0xFFFF).to_bytes(2, 'little') + bytes([n0 & 127])
        both[PAYBIG if wide else PAYSML] += bytes(tab)
    return both


def palette(inks=None, outline=OUTLINE):
    """The 6 x 16 sprite palette entries: a figure type's ink, the black inside it, the outline, the paint colours."""
    out = bytearray()
    for name in FIGURES:
        out += bytes([0, (inks or INKS)[name], BLACK, outline]) + bytes(PAINTS)
    return bytes(out)


# ---- the build ------------------------------------------------------------------------------------------------------

class Patch:
    name = 'Turmoil: player, Arabs, can, drops and oil -> hardware sprites (alt ROM hooks, their page at slot 5)'

    def __init__(self, prof=None, outline=True, cmap=None, inks=None):
        from .build import rom48
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code, self.page_code = bytes.fromhex(h['rom']), bytes.fromhex(h['page'])
        if len(self.page_code) > BIGT:
            raise ValueError('hook page code reaches its tables')
        setup = bytearray(bytes.fromhex(h['setup']))
        o = self.syms['colours'] - SETUP_ORG
        self.palette = palette(inks)
        setup[o:o + len(self.palette)] = self.palette
        self.stub_extra, self.setup_call, self.hook_page_data = bytes(setup), self.syms['setup'], b''
        self.uses_printer_buffer, self.keep_printer_buffer, self.tail_addr = True, True, None   # the game keeps data there
        self.regblock = ROM_ORG + len(self.rom_code)
        self.slot1, self.altrom = (ALT_PAGE, self.regblock), (ROM_ORG, self.regblock + 20)
        self.rom = rom48()
        if any(b != 0xFF for b in self.rom[ROM_ORG:self.regblock + 20 + 100]):
            raise ValueError('the hook range is not free ($FF) in the 48K ROM')
        self.outline, self.cmap = outline, cmap
        self.jumps = [(a, bytes([v[1]]) + self.syms[v[0]].to_bytes(2, 'little')) for a, v in list(DRAWS.items()) + list(OTHERS.items())]
        self.sites = [(a, None, new) for a, new in self.jumps]
        self.extra_banks = {}

    def set_art(self, m):
        self.pats, tables, self.first = make(m, self.cmap, self.outline)
        tables.update(pay_tables(m))
        page = bytearray(PAGE8K)
        page[:len(self.page_code)] = self.page_code
        for o, b in tables.items():
            page[o:o + len(b)] = b
        self.hpage = bytes(page)
        alt = bytearray(self.rom[PAGE8K:RAM])
        alt[ROM_ORG - PAGE8K:ROM_ORG - PAGE8K + len(self.rom_code)] = self.rom_code
        self.page = bytes(alt)

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Turmoil patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        mem = bytes(RAM) + bytes(ram)

        class View:
            machine, memory = '48K', mem
        bad = T.check(View)
        if bad:
            raise ValueError('not the Turmoil dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        self.set_art(mem)
        self.sites = [(a, mem[a:a + len(new)], new) for a, new in self.jumps]
        for a, old, new in self.sites:
            ram[a - RAM:a - RAM + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = (bytes(ram[k * RAM:(k + 1) * RAM]) for k in range(3))
        _tail(self, snap)
        self.extra_banks = {PATPAGE // 2: self.pats, ALT_PAGE // 2: self.page + self.hpage}


def _tail(p, snap):
    """The start-up tail in the printer buffer, its bytes put back from the alt ROM before the game starts (card
    patch.tail-restore): the converter's own place, the system variables under the stack, is read by the game's ROM calls
    (0x5C8F, frame 4,527 of the recording), and no other RAM is proved dead."""
    if getattr(p, 'tail_place', None) is None:
        p.tail_addr = tailplace.FALLBACK
        enginekit.restore_tail(p, snap)
        p.tail_place = {'mode': 'restore', 'tail': p.tail_addr, 'length': p.tail_restore_bytes, 'restore': (p.slot1[1] + 20, p.altrom[1]),
                        'why': 'temporary, put back from the alt ROM before the game starts'}
    else:
        enginekit.restore_tail(p, snap)


class PlainPatch(tailplace.PlainAltrom):
    name = 'Turmoil plain conversion (the start-up tail put back)'

    def __init__(self):
        tailplace.PlainAltrom.__init__(self, keep_printer_buffer=True)

    def apply(self, snap):
        _tail(self, snap)
        self.extra_banks = {self.PAGE // 2: self.page + bytes(PAGE8K)}


def _convert(z80, path, say, label, patch):
    from . import z80tonex as zt
    conv = zt.convert(z80, path, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
    bad = tailplace.boot_check(path, z80, patch) + tailplace.boot_check(path, z80, patch, nexload=True)
    say('%-10s: %s  %s  boot %s (start-up tail 0x%04X)' % (label, os.path.basename(path), hashlib.md5(open(path, 'rb').read()).hexdigest(),
                                                          'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200], conv[1]))
    return not bad


def colour_map():
    from . import coloursheet, recolour as rc
    p = rc.build_colours_path(COLOURS)
    p = p if os.path.isabs(p) else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), p)
    return coloursheet.load(p) if os.path.exists(p) else {}


def build(z80, out, name, say=print):
    """The plain and the sprite build with their boot checks. -> (ok, patch)"""
    cmap = colour_map()
    patch = Patch(cmap=cmap)
    ok = _convert(z80, os.path.join(out, name + '.nex'), say, 'Plain', PlainPatch())
    ok = _convert(z80, os.path.join(out, name + '_sprites.nex'), say, 'Sprites', patch) and ok
    return ok, patch


# ---- paint (docs/COLOURS.md, docs/ENGINE_CONTRACT.md) -----------------------------------------------------------------

COLOURS = 'docs/profiles/turmoil_colours.json'      # a painted colour map; none yet: the colours above
RECOLOUR = {'game': RECORD_NAME, 'output': 'sprites', 'colours': COLOURS, 'clear': True, 'figures': FIGURES,
            'roles': dict(banks=(PATPAGE // 2,), body=INK, inside=INSIDE, outline=RING),
            'note': 'key = PLAYER|ARAB|SMALL|CAN:picture (the can: how full):line,byte of its pattern field (the picture at 1,1); value 1 ink, 2 black '
                    'inside, 3 outline, 4-15 the paint colours; check = the made values of the 8 pixels'}
scenery_map = scenerypaint.ula_map


def colour_identity(peek):
    """The colour map's keys and the game bytes they follow: every picture."""
    class M:
        def __getitem__(self, a):
            return peek(a)
    h = hashlib.md5()
    for k, (a, rows, w, ink) in pictures(M()).items():
        h.update(repr((k, rows, w, sorted(ink))).encode())
    return {'schema': 1, 'game': RECORD_NAME, 'engine': ENGINE, 'keys': 'turmoil-1: FIGURE:picture:line,byte',
            'inputs': h.hexdigest(), 'geometry': None}


def recolour(nex, cmap):
    """This engine's sprite .nex + a colour map -> (new .nex, info): the pattern bank made again; anything else is refused."""
    from .recolour import banks, nex_peek, splice
    have, peek = banks(nex), nex_peek(nex)
    p = Patch(cmap=cmap)
    if not {PATPAGE // 2, ALT_PAGE // 2} <= set(have) or any(bytes(peek(a + i) for i in range(3)) != new for a, new in p.jumps):
        raise ValueError('not a Turmoil sprite build of this version')
    p.outline = any(b >> 4 == RING or b & 15 == RING for b in have[PATPAGE // 2])
    p.set_art([peek(a) for a in range(65536)])
    if have[ALT_PAGE // 2][PAGE8K:PAGE8K + len(p.page_code)] != p.page_code:
        raise ValueError('hook code differs from this version\'s')
    out, changed = splice(nex, {PATPAGE // 2: p.pats})
    return out, {'banks changed': changed, 'map entries': len(cmap)}


def paint_figures(nex):
    """The pictures of a build as their patterns (figpaint), laid out as make() lays them."""
    from .recolour import nex_peek
    m = [nex_peek(nex)(a) for a in range(65536)]
    pics = pictures(m)
    first, body = make(m)[2], bodies(pics)
    out = {}
    for k, (_a, _h, _w, ink) in pics.items():
        cols = columns(spread(k, values(ink, body[k].body))[1])
        rows = 1 if k[0] in ('SMALL', 'CAN') else 2
        out['%s:%d' % k] = (cols, list(range(first[k], first[k] + cols * rows)))
    return out


# ---- machines ------------------------------------------------------------------------------------------------------------

LIMIT = 200000                  # not-address: instructions of one hooked call
SLACK = 64                      # not-address: bytes below the final stack a call may leave different


class _Next(hooklib.NextModel):
    """hooklib.NextModel with the first sprite palette, the clip window and MMU 5: the hook page's bytes are swapped into the
    flat 64K while it is at slot 5."""

    def __init__(self, sim, patch, **k):
        self.pal, self.pal_i, self.clip, self.bad = {}, 0, [], []
        self.at, self.pages = SLOT5, {HPAGE: bytearray(patch.hpage), PATPAGE: bytearray(patch.pats[:PAGE8K]),
                                      PATPAGE + 1: bytearray(patch.pats[PAGE8K:])}
        hooklib.NextModel.__init__(self, sim, **k)

    def bind(self, sim):
        from .z80n import install
        self.real = self.now()
        self.sim, self.R, self.t_last = sim, sim.registers, sim.registers[25]
        install(sim, self.nextreg)
        sim.set_tracer(self)

    def nextreg(self, reg, v):
        if reg == hwaddr.NR_MMU0 + 5:
            if v != SLOT5 and v not in self.pages:
                self.bad.append('page %d at slot 5' % v)
            elif v != self.at:
                m = self.sim.memory
                self.pages[self.at] = bytearray(m[WINDOW:WINDOW + PAGE8K])
                m[WINDOW:WINDOW + PAGE8K] = self.pages[v]
                self.at = v
        elif reg == 0x40:
            self.pal_i = v
        elif reg == 0x41 and self.nr.get(0x43, 0) & 0x70 == 0x20:
            self.pal[self.pal_i] = v
            self.pal_i = (self.pal_i + 1) & 255
        elif reg == 0x1C and v & 2:
            self.clip = []
        elif reg == 0x19:
            self.clip.append(v)
        hooklib.NextModel.nextreg(self, reg, v)

    def layer(self, first=0, count=128):
        """{(x, y): sprite palette index} the Next shows from these sprites, the clip window applied, index 0 see-through."""
        out = {}
        if not self.nr.get(0x15, 0) & 1:
            return out
        x0, x1, y0, y1 = (self.clip if len(self.clip) == 4 else [0, 255, 0, 191])
        for a in self.attrs[first:first + count]:
            if not a[3] & 0x80:
                continue
            x, y = (a[0] | (a[2] & 1) << 8) - 32, (a[1] | (a[4] & 1) << 8) - 32
            n = ((a[3] & 63) << 1 | a[4] >> 6 & 1) * 128
            for r in range(16):
                if not y0 <= y + r <= y1:
                    continue
                for c in range(16):
                    q = 15 - c if a[2] & 8 else c
                    b = self.pattern[n + 8 * r + q // 2]
                    v = b & 15 if q & 1 else b >> 4
                    if v != self.nr.get(0x4B, 0xE3) & 15 and x0 <= x + c <= x1:
                        out[x + c, y + r] = (a[2] & 0xF0) + v
        return out


def _run(sim, stop, at=None, limit=LIMIT):
    """Run to stop (a set; at least one instruction); at = (nth instruction, callback) for the interrupt tests. -> returned"""
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while n == 0 or R[24] not in stop:
        if at and n == at[0]:
            at[1](sim)
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return False
    return True


class _NoPorts:
    def read_port(self, regs, port):
        return 0xFF

    def write_port(self, regs, port, value, *x):
        pass


class Rig:
    """The patched side of a verify run: the hook page, the sprites and NextReg 7 last from event to event."""

    def __init__(self, patch):
        from skoolkit.simulator import Simulator
        self.patch, self.Sim = patch, Simulator
        self.sites = patch.jumps
        self.alt = bytes(patch.rom[:PAGE8K]) + patch.page
        m = bytearray(65536)
        m[SETUP_ORG:SETUP_ORG + len(patch.stub_extra)] = patch.stub_extra
        sim = Simulator(m, {'SP': SETUP_ORG - 2, 'PC': patch.setup_call})
        self.nm = _Next(sim, patch, speed=0)
        self.nm.pages[HPAGE][:] = patch.hpage
        self.ok = _run(sim, {0}) and self.nm.at == SLOT5
        self.model = Model(patch)

    def run(self, mem, regs, stop, speed=None, at=None):
        from . import simpool
        sim = simpool.machine(self.Sim, mem, list(regs), slot='p', copy=True)
        m = sim.memory
        m[0:RAM] = self.alt
        for a, new in self.sites:
            m[a:a + 3] = new
        if speed is not None:
            self.nm.nr[7] = speed
        del self.nm.events[:]
        self.nm.bind(sim)
        t0 = self.nm.now()
        ok = _run(sim, stop, at)
        self.last_t = self.nm.now() - t0
        return ok, sim


def _orig(Sim, mem, regs, stop, at=None):
    from . import simpool
    sim = simpool.machine(Sim, mem, list(regs), slot='o', copy=True)
    sim.set_tracer(_NoPorts())
    return _run(sim, stop, at), sim


# ---- the model: what must be on the screen ------------------------------------------------------------------------------

class Model:
    def __init__(self, patch):
        self.outline, self.cmap, self.cache = patch.outline, patch.cmap, {}
        self.notes = _notes()
        self.over = figmask.overrides(self.notes)[0]
        self.base = None

    def shape(self, m, name, k, a, wide):
        """(height, width, ink, pattern values) of the picture at a, its bytes read from the live memory."""
        n = 2 + m[a] * (2 if wide else 1)
        raw = bytes(m[a:a + n])
        e = self.cache.get((name, k, raw))
        if e is None:
            h, w, ink = picture_at(m, a, wide)
            pics = pictures(m)
            key_ = (name, k)
            body = bodies(pics, self.notes)[key_].body if key_ in pics else None
            v = None if body is None else values(ink, body, self.outline)
            if v is not None and self.cmap:
                v = painted(key_, v, self.cmap)
            e = self.cache[name, k, raw] = (h, w, ink, v)
        return e

    def figure(self, m, ix, wide, mirrored):
        """-> (x, top, width, height, {(x, y)} ink on the screen, {(x, y): palette index} of the sprites), x not wrapped"""
        name = RECS[ix][0]
        if wide:
            k = m[ix + 1]
            a = _w(m, PTRS + k)
            h, w, ink, v = self.shape(m, KEY.get(k, '?'), k, a, True)
        else:
            a = _w(m, ix + 1)
            h, w, ink, v = self.shape(m, *(('CAN', m[ix]) if a == CAN_PIC else ('SMALL', a)), a, False)
        if name == 'CAN' and m[ix + 3] != 7:
            name = 'FULLCAN'
        x, top, base = m[ix + 5], m[ix + 4] - h + 1, 16 * FIGURES.index(name)
        turn = (lambda c: w - 1 - c) if mirrored else (lambda c: c)
        inks = {(x + turn(c) & 255, top + r) for c, r in ink}
        if v is None:
            return x, top, w, h, inks, None
        end = max([turn(c) for c, _ in ink] or [0]) + 1 if wide else w     # the hook looks at the ink's own width
        sp = {}
        for (c, r), n in v.items():
            q = x + turn(c)
            for q in (q, q - 256) if x + end > 256 else (q,):
                if 0 <= q < 256 and 0 <= top + r < 192:
                    sp[q, top + r] = base + n
        return x, top, w, h, inks, sp


def _addr(x, y):
    return SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x >> 3


def _bit(m, x, y):
    return m[_addr(x, y)] >> (7 - (x & 7)) & 1


# ---- one event -------------------------------------------------------------------------------------------------------------

def event(rig, pc, mem, R, c, speed=None, at=None):
    """The original and the patched code from the same state, compared. mem: 64K bytes. -> [faults]"""
    if pc in DRAWS:
        kind, stop = 'draw', {pc + 3, _w(mem, R[12])}
    else:
        kind, stop = {TOP: 'top', COPY: 'copy', END: 'end'}[pc], {pc + 3}
    ok1, so = _orig(rig.Sim, mem, R, stop)
    if kind == 'draw' and so.registers[24] == pc + 3 and so.registers[25] - R[25] <= 10:
        c['draws not taken'] += 1               # the condition of the jump or call is false: the same bytes run
        return []
    spd = rig.nm.nr[7] if speed is None else speed
    ok2, sp = rig.run(mem, R, stop, speed, at)
    if not ok1 or not ok2:
        return ['%s: no return (%s %s)' % (kind, ok1, ok2)]
    ro, rp = so.registers, sp.registers
    fl = ['%s: register %d %02X/%02X' % (kind, i, ro[i], rp[i]) for i in CMP if ro[i] != rp[i]]
    if ro[24] != rp[24]:
        fl.append('%s: ends at %04X/%04X' % (kind, ro[24], rp[24]))
    nm = rig.nm
    if nm.bad:
        fl.append('%s: %s' % (kind, nm.bad.pop()))
    if nm.nr[7] & 3 != spd & 3:
        fl.append('%s: the speed is not given back' % kind)
    if nm.at != SLOT5:
        fl.append('%s: slot 5 is not given back' % kind)
        nm.nextreg(hwaddr.NR_MMU0 + 5, SLOT5)
    om, pm, top = so.memory, sp.memory, ro[12]
    painted = kind == 'draw' and known(rig, mem, R, pc)
    want = bytearray(om)
    if painted:
        want[SCREEN:SCREEN_END] = mem[SCREEN:SCREEN_END]
    for a, new in rig.sites:
        want[a:a + 3] = new
    if want[SCREEN:] != pm[SCREEN:]:
        d = [a for a in range(SCREEN, 65536) if want[a] != pm[a] and not 0 < (top - a) & 0xFFFF <= SLACK]
        if d:
            fl.append('%s: %d bytes of memory differ, first %s' % (kind, len(d), ' '.join('%04X:%02X/%02X' % (a, want[a], pm[a]) for a in d[:4])))
    extra = int(rig.last_t - (ro[25] - R[25]))
    c[kind + 's'] += 1
    c['T ' + kind] += extra
    c['last T'] = extra
    c['worst T ' + kind] = max(c['worst T ' + kind], extra)
    if kind == 'copy' and nm.layer():
        fl.append('copy: sprites left over a new picture')
    if kind == 'draw':
        fl += look(rig, pc, mem, om, pm, R, c)
    return fl


def known(rig, mem, R, pc):
    ix, wide = R[8] << 8 | R[9], DRAWS[pc][2]
    k = (KEY.get(mem[ix + 1], '?'), mem[ix + 1]) if wide else ('SMALL', _w(mem, ix + 1))
    if k[1] == CAN_PIC and not wide:
        k = 'CAN', mem[ix]
    return ix in RECS and k in rig.patch.first


def look(rig, pc, mem, om, pm, R, c):
    """The figure just drawn: the original's picture against the model, the record's sprites against the model."""
    ix, wide, mirrored = R[8] << 8 | R[9], DRAWS[pc][2], DRAWS[pc][3]
    if not known(rig, mem, R, pc):
        c['figures left to the game (record or picture not known)'] += 1
        return []
    x, top, w, h, ink, want = rig.model.figure(mem, ix, wide, mirrored)
    fl = []
    box = {(x + i & 255, top + r) for i in range(w) for r in range(h)}
    bad = [q for q in box if _bit(om, *q) != (q in ink)]
    if bad:
        fl.append('draw: %d pixels of the original\'s picture are not the model\'s (first %s)' % (len(bad), bad[0]))
    first, count = RECS[ix][1:]
    have = rig.nm.layer(first, count)
    if have != want:
        d = [q for q in set(have) | set(want) if have.get(q) != want.get(q)]
        fl.append('draw: %d sprite pixels of %s differ from the model (first %s: %s, model %s)' % (
            len(d), RECS[ix][0], d[0], have.get(d[0]), want.get(d[0])))
    for i in {v for v in have.values()}:
        if i & 15 in (INK, INSIDE, RING) and rig.nm.pal.get(i) != WANT_PAL[i]:
            fl.append('draw: palette entry %d is %s, not %02X' % (i, rig.nm.pal.get(i), WANT_PAL[i]))
    c['drawn ' + RECS[ix][0]] += 1
    c['T of ' + RECS[ix][0]] += c['last T']
    c['drawn across the edge'] += x + w > 256
    c['picture pixels against the original'] += len(box)
    c['sprite pixels compared'] += len(want)
    cells = {(q[0] >> 3, q[1] >> 3) for q in ink}
    c['visible cells checked'] += len(cells)

    def wrote(m):
        n = 0
        for cx, cy in cells:
            a = ATTR + 32 * cy + cx
            n += m[a] != mem[a] or any(m[_addr(8 * cx, 8 * cy + r)] != mem[_addr(8 * cx, 8 * cy + r)] for r in range(8))
        return n
    c['visible cells original'] += wrote(om)
    c['visible cells figure'] += wrote(pm)
    return fl


WANT_PAL = palette()


def verify(patch, rzx_path, stop=None, collect=0, progress=None, abort=False):
    """Replay the RZX on the original; at every site the original and the patched code from the same state.
    -> (Counter, examples, states)"""
    from . import rzx
    c, ex, states = collections.Counter(), collections.defaultdict(list), collections.defaultdict(list)
    rig, st = Rig(patch), {'frame': 0}
    if not rig.ok:
        c['set-up did not return!'] += 1

    class Stop(Exception):
        pass

    def on_frame_end(sim):
        st['frame'] += 1
        if progress and st['frame'] % 500 == 0:
            progress(st['frame'])

    def on_pc(pc, sim):
        if pc in INTERIORS:
            c['jump into a patched instruction!'] += 1
            return
        R, mem = list(sim.registers), bytearray(sim.memory[0:65536])
        ix = R[8] << 8 | R[9]
        k = (pc, RECS.get(ix, '?')[0]) if pc in DRAWS else (pc, '')
        if collect and len(states[k]) < collect and (len(states[k]) < collect // 2 or st['frame'] % 7 == 0):
            states[k].append((pc, R, bytes(mem)))
        for f in event(rig, pc, mem, R, c):
            key_ = f.split(':')[0] + ' mismatch!'
            c[key_] += 1
            if len(ex[key_]) < 5:
                ex[key_].append((st['frame'], hex(pc), f))
            if abort:
                raise Stop
    try:
        n, err = rzx.trace(rzx_path, set(DRAWS) | set(OTHERS) | set(INTERIORS), on_pc, stop=stop, on_frame_end=on_frame_end)
        if err:
            c['replay desynchronised!'] += 1
            ex['replay desynchronised!'].append(str(err)[:80])
    except Stop:
        n = st['frame']
    c['frames'] = n
    return c, ex, states


# ---- the whole patched game on the recording ---------------------------------------------------------------------------------

def lockstep(patch, rzx_path, stop, progress=None):
    """The recording replayed on the original (C simulator) and, as a whole, on the patched game: a frame there ends after the
    same number of the game's own instructions, the hooks' not counted (the plotter copies are the game's, one for one). At
    the top of each pass every byte of memory must be the same but the screen, the patched jumps and the dead stack, and
    the picture must be: outside the figures the original's screen, inside a figure's box its own ink. -> (Counter, [faults])"""
    from skoolkit import rzxplay as rp
    from skoolkit.simulator import Simulator
    from skoolkit.simutils import from_snapshot
    from . import rzx
    import zlib
    c, bad, want = collections.Counter(), [], []

    def on_pc(pc, sim):
        m = bytes(sim.memory[0:65536])
        want.append((zlib.compress(m[SCREEN:SCREEN_END], 1), [zlib.crc32(m[a:a + 256]) for a in range(SCREEN_END, 65536, 256)]))
    n, err = rzx.trace(rzx_path, {TOP, END}, on_pc, stop=stop)
    if err:
        return c, ['the recording does not replay: %s' % err]
    blocks = rp.parse_rzx(rzx_path)
    snap = blocks[0].obj
    ctx = rp.RZXContext(None)
    ctx.snapshot = snap
    sim = from_snapshot(Simulator, snap, config={'int_active': 0})
    m, R, ops = sim.memory, sim.registers, sim.opcodes
    setup = Rig(patch)
    nm = setup.nm
    m[0:RAM] = list(setup.alt)
    for a, new in patch.jumps:
        m[a:a + 3] = list(new)
    nm.bind(sim)
    model = setup.model
    skipped = {a + k for a, new in patch.jumps for k in range(3)} | set(range(STACK - STACK_SPAN, STACK))
    # the fetches of the game's own instructions where the copy has others: a store and the load before it in the other order,
    # and a load of two for a store of one
    colour, swap = patch.syms['p_colour'], patch.syms['p_swap']
    lo_copy = patch.syms['p_small']             # the plotter copies: from here to the end of the hooks in the alt ROM
    hi_copy = ROM_ORG + len(patch.rom_code)
    st = {'pass': 0, 'live': {}, 'shot': None, 'drawn': set(), 'late': [], 'skip': [], 'hooked': False}

    def left_out(m, R, plotter):
        """The fetches of each instruction the original runs from its plotter's entry to the row the copy starts with."""
        o = spare.memory
        o[:] = m
        q, (entry, off, wide) = spare.registers, plotter
        q[:] = R
        q[24], out, line = entry, [], R[7]
        while q[24] != entry + off or q[7] != line:
            r0, op = q[15], o[q[24]]
            spare.opcodes[op]()
            out.append((q[15] - r0) & 127)
            if len(out) > 5000:
                raise ValueError('the original does not reach the row')
        return out
    spare = Simulator([0] * 65536, {})

    def at_top():
        i = st['pass']
        st['pass'] += 1
        st['shot'] = None
        if i >= len(want):
            return
        scr, crcs = want[i]
        o = bytearray(65536)
        o[SCREEN:SCREEN_END] = zlib.decompress(scr)
        now = bytearray(m)
        for a, old in zip([a for a, _ in patch.jumps], old_bytes):
            now[a:a + 3] = old
        for j, a in enumerate(range(SCREEN_END, 65536, 256)):
            if zlib.crc32(bytes(now[a:a + 256])) != crcs[j] and not any(q in skipped and q >> 8 == a >> 8 and STACK - STACK_SPAN <= q < STACK for q in range(a, a + 256)):
                bad.append('pass %d (frame %d): memory page %04X differs' % (i, c['frames'], a))
        c['passes compared'] += 1
        c['bytes compared'] += 65536 - SCREEN_END - STACK_SPAN
        st['shot'] = i, o, now

    def picture(i, o, now):
        if not st['live']:
            return
        boxes, own = {}, set().union(*st['late'])
        c['figures erased after their draw'] += len(st['late'])
        for ix in FRONT:
            f = st['live'].get(ix)
            if f:
                own |= f[4]
                x, top, w, h, ink, sp = f
                for q in [(x + a & 255, top + b) for a in range(w) for b in range(h)]:
                    boxes[q] = q in ink
        inks = {q for q, v in boxes.items() if v}
        have = nm.layer()
        # a figure's ink: shown by a sprite unless a figure in front covers it (its body or outline)
        lost = [q for q in inks if q not in have]
        if lost:
            bad.append('pass %d (frame %d): %d ink pixels have no sprite (first %s)' % (i, c['frames'], len(lost), lost[0]))
        extra = [q for q, v in have.items() if v & 15 == INK and q not in own]
        if extra:
            bad.append('pass %d (frame %d): %d sprite ink pixels that no figure of the pass has (first %s)' % (i, c['frames'], len(extra), extra[0]))
        c['ink pixels compared'] += len(inks)
        # the scenery: the build's own screen is the original's wherever no figure's box or cell is
        cells = {(x >> 3, y >> 3) for x, y in boxes}
        cells |= {((x + dx) & 31, y + dy) for x, y in cells for dx in (0, 1) for dy in (-1, 0, 1)}
        for cy in range(24):
            for cx in range(32):
                if (cx, cy) in cells:
                    c['cells under a figure'] += 1
                    continue
                a = ATTR + 32 * cy + cx
                p = [_addr(8 * cx, 8 * cy + r) for r in range(8)]
                if o[a] != now[a] or any(o[q] != now[q] for q in p):
                    c['scenery cells that differ'] += 1
                    if len(bad) < 5:
                        bad.append('pass %d (frame %d): the scenery cell %d,%d differs' % (i, c['frames'], cx, cy))
                c['scenery cells compared'] += 1
    old_bytes = [bytes(snap.ram(-1)[a - RAM:a - RAM + 3]) for a, _ in patch.jumps]
    where = {patch.syms[k]: k for k in ('p_plain', 'p_mirror', 'p_small', 'p_smallm')}
    for b in blocks[1:]:
        if not isinstance(b.obj, rp.InputRecording):
            continue
        tr = rp.RZXTracer.__new__(rp.RZXTracer)
        ctx.simulator = sim
        tr.context = ctx
        tr.set_input_rec(b.obj)

        class Both:
            def read_port(self, regs, port):
                return nm.read_port(regs, port) if port in (hwaddr.PORT_NEXT_REG_SELECT, hwaddr.PORT_NEXT_REG_DATA) else tr.read_port(regs, port)

            def write_port(self, regs, port, v, *x):
                nm.write_port(regs, port, v)
        sim.set_tracer(Both())
        left = tr.next_frame()
        while left >= 0:
            while left > 0:
                pc = R[24]
                if st['skip']:                  # fetches the original spends on what the build leaves out
                    left -= st['skip'].pop(0)
                    continue
                hook = pc < lo_copy and ROM_ORG <= pc or nm.at != SLOT5 and WINDOW <= pc < WINDOW + PAGE8K
                op = m[pc]
                if pc == TOP or pc == END:
                    at_top()
                    c['level ends compared'] += pc == END
                elif pc == AFTER or pc == AFTER_END:    # the hook behind it: the picture with its sprites
                    if st['shot']:
                        picture(*st['shot'])
                        st['shot'] = None
                    if pc == AFTER:
                        st['drawn'], st['late'] = set(), []
                elif pc == ERASE:
                    f = st['live'].pop(R[8] << 8 | R[9], None)
                    if f and R[8] << 8 | R[9] in st['drawn']:   # the player, hit after his draw: the original shows nothing
                        st['late'].append(f[4])                 # until the next pass, the build his last picture
                elif pc in where and R[2] and st['hooked']:       # the copy starts behind the hook, rows left out
                    st['hooked'] = False
                    ix, k = R[8] << 8 | R[9], where[pc]
                    st['skip'] = left_out(m, R, PLOTTERS[('p_plain', 'p_mirror', 'p_small', 'p_smallm').index(k)])
                    st['drawn'].add(ix)
                    st['live'][ix] = model.figure(m, ix, k in ('p_plain', 'p_mirror'), k in ('p_mirror', 'p_smallm'))
                    continue
                elif pc == COPY:
                    st['live'].clear()
                if op in (0xDD, 0xFD):
                    r0 = R[15]
                    ops[op]()
                    k = 2 - ((R[15] ^ r0) % 2)
                else:
                    ops[op]()
                    k = 2 if op in (0xCB, 0xED) else 1
                if not hook:
                    left -= {colour: 1, swap: 2, swap + 1: 1}.get(pc, k)
                c['hook instructions'] += hook
                st['hooked'] = hook
            c['frames'] += 1
            if len(nm.events) > 10000:
                del nm.events[:]
            if progress and c['frames'] % 500 == 0:
                progress(c['frames'])
            if c['frames'] >= stop or len(bad) > 4:
                break
            left = tr.next_frame()
            nm.t_last, R[25] = nm.t_last - R[25], 0
            if R[26]:
                if m[pc] == 0x76:
                    R[24] = (R[24] + 1) % 65536
                sim.accept_interrupt(R, m, 0)
        if c['frames'] >= stop or len(bad) > 4:
            break
    if not c['passes compared']:
        bad.append('no pass in the window')
    return c, bad


# ---- unit cases ----------------------------------------------------------------------------------------------------------------

def _varied(m, ix, wide):
    """Records made from a captured one: every picture, at the edges, over the middle; a picture the build does not know."""
    base = bytearray(m)
    name = RECS[ix][0]
    pics = (PLAYER_PICS + (77, 79, 81, 91) if name == 'PLAYER' else ARAB_PICS) if wide else (CAN_PIC,) if name == 'CAN' else SMALL_PICS
    spots = [(0, 60), (3, 183), (100, 90), (237, 120), (241, 150), (249, 40), (255, 100)]
    for n, k in enumerate(pics):
        for x, y in (spots[n % len(spots)], spots[(n + 3) % len(spots)]):
            q = bytearray(base)
            q[ix + 4], q[ix + 5] = y, x
            if wide:
                q[ix + 1] = k
            else:
                q[ix + 1], q[ix + 2] = k & 255, k >> 8
            yield 'picture %d at %d,%d' % (k, x, y), q
    q = bytearray(base)
    if wide:
        q[ix + 1] = 0                           # the car's first picture: no moving figure has it
    else:
        k = SMALL_PICS[0] + 1
        q[ix + 1], q[ix + 2] = k & 255, k >> 8
        q[ix + 4], q[ix + 5] = 100, 100
        q[k], q[k + 1] = 3, 8
    yield 'unknown picture', q


def _shown_junk(rig):
    """Every one of the hooks' sprites shown somewhere, every record alive: as an earlier picture left them."""
    for n in range(NSPR):
        rig.nm.attrs[n] = [40 + 3 * n, 60, 0x10, 0xC0, 0x80]
    o = rig.patch.syms['recs'] - WINDOW
    for i in range(len(RECS)):
        rig.nm.pages[HPAGE][o + 8 * i + 5] = 1
    rig.nm._shown = None


def unit_tests(patch, states, neg=None, full=True):
    """Captured events at every speed from every sprite shown; made-up records; an interrupt inside the hooks; the top of the
    loop after a pass that drew only some records."""
    u = collections.Counter()
    rig = Rig(patch)

    def go(label, pc, R, m, speed=None, at=None):
        _shown_junk(rig)
        try:
            fl = event(rig, pc, bytearray(m), R, collections.Counter(), speed, at)
        except (IndexError, KeyError) as e:
            fl = ['raised %r' % e]
        if pc in DRAWS and not fl and label.startswith('unknown') and rig.nm.layer(*RECS[R[8] << 8 | R[9]][1:]):
            fl = ['a sprite left where the game draws the figure itself']
        if pc == TOP and not fl and rig.nm.layer():
            fl = ['a figure not drawn in the pass still shows']
        if pc == END and not fl:
            shown = [ix for ix in RECS if rig.nm.attrs[RECS[ix][1]][3] & 0x80]
            due = [ix for ix in RECS if RECS[ix][0] in ('PLAYER', 'ARAB', 'CAN') or RECS[ix][0] == 'OIL' and m[ix]]
            if sorted(shown) != sorted(due):
                fl = ['at the end of a level the wrong figures show: %s, due %s' % (['%04X' % i for i in shown], ['%04X' % i for i in due])]
        rig.nm.nr[7] = 0
        u['%s %s' % (label.split(' at ')[0].split(' picture')[0], 'ok' if not fl else 'FAIL!')] += 1
        for f in fl[:1]:
            u['detail: %s: %s' % (label, f)] += 1
    done = set()
    for (pc, who), lst in sorted(states.items()):
        kind = 'draw' if pc in DRAWS else {TOP: 'top', COPY: 'copy', END: 'end'}[pc]
        for pc, R, mem in lst[:3]:
            for speed in hooklib.CLOCKS:
                go('%s, speed %d' % (kind, speed), pc, R, mem, speed)
        pc, R, mem = lst[0]
        if pc in DRAWS and full:
            R = list(R)
            op = DRAWS[pc][1]
            R[F] = R[F] & 0xBF | (0x40 if op == 0xCA else 0)        # the jump or call is taken
            ix = R[8] << 8 | R[9]
            if ix in RECS and (pc, RECS[ix][0]) not in done:
                done.add((pc, RECS[ix][0]))
                for label, m in _varied(mem, ix, DRAWS[pc][2]):
                    go(('unknown picture' if label.startswith('unknown') else 'made-up picture %s' % label), pc, R, m)
                for nth in (2, 9, 30, 77, 150, 260, 420, 1500):
                    go('interrupt', pc, R, mem, at=(nth, _interrupt))
        elif full:
            for nth in (2, 9, 40, 120, 300):
                go('interrupt', pc, R, mem, at=(nth, _interrupt))
    return u


def _interrupt(sim):
    """An IM 2 interrupt accepted now, its handler run to the end; what it changed outside the stack is put back, so the event is
    compared as usual: the handler must return to the hook, and the hook must not notice it."""
    R, mem, ops = sim.registers, sim.memory, sim.opcodes
    keep = bytes(mem)
    sp, back, iff = (R[12] - 2) & 0xFFFF, R[24], R[26]
    regs = list(R)
    mem[sp], mem[(sp + 1) & 0xFFFF] = back & 255, back >> 8
    R[12], R[24] = sp, mem[R[14] << 8 | 255] | mem[(R[14] << 8 | 255) + 1] << 8
    n = 0
    while R[24] != back or R[12] != (sp + 2) & 0xFFFF:
        ops[mem[R[24]]]()
        n += 1
        if n > LIMIT:
            raise ValueError('the interrupt handler does not return')
    if any(R[i] != regs[i] for i in CMP if i not in (15, 26)):
        raise ValueError('the interrupt handler changes a register')
    for a in range(SCREEN, 65536):
        if mem[a] != keep[a]:
            if WINDOW <= a < WINDOW + PAGE8K and not WINDOW + 0x1700 <= a < WINDOW + 0x1800:     # not-address: the hooks' own stack
                raise ValueError('the interrupt handler writes slot 5 at %04X' % a)
            if not 0 < (regs[12] - a) & 0xFFFF <= SLACK:
                mem[a] = keep[a]
    R[15], R[25], R[26] = regs[15], regs[25], iff


NEGATIVES = ('sprites never shown', 'stores left on', 'no second copy past the edge', 'dead figures stay', 'sprites left over a new picture',
             'erased oil stays at the end of a level', 'R not given back', 'wrong figure colour', 'outline missing', 'mirror flag lost', 'a counter not kept', 'one jump not redirected')


def _broken(patch, what):
    q = copy.copy(patch)
    rom, page, setup = bytearray(patch.rom_code), bytearray(patch.hpage), bytearray(patch.stub_extra)
    y = patch.syms

    def put(buf, base, sym, off, old, new):
        i = y[sym] - base + off
        if bytes(buf[i:i + len(old)]) != old:
            raise ValueError('negative control %s: %s holds %s' % (what, sym, bytes(buf[i:i + len(old)]).hex()))
        buf[i:i + len(new)] = new
    if what == 'sprites never shown':
        i = y['neg_show'] - WINDOW - 2
        assert page[i:i + 2] == b'\xF6\xC0'
        page[i + 1] = 0x40
    elif what == 'stores left on':
        i = rom.index(b'\x7E\xFD\x7E\x32', y['p_plain'] - ROM_ORG)
        rom[i] = 0x77                           # LD (HL),A again
    elif what == 'no second copy past the edge':
        put(page, WINDOW, 'neg_wrap', 0, b'\x30', b'\x18')          # JR NC -> JR
    elif what == 'dead figures stay':
        put(page, WINDOW, 'neg_top', 0, b'\xCD', b'\x00\x00\x00')
    elif what == 'sprites left over a new picture':
        put(page, WINDOW, 'neg_off', 0, b'\xCD', b'\x00\x00\x00')
    elif what == 'erased oil stays at the end of a level':
        put(page, WINDOW, 'neg_end', 0, b'\xCD', b'\x00\x00\x00')
    elif what == 'R not given back':
        i = rom.index(b'\xED\x4F')              # LD R,A of the first hook
        rom[i:i + 2] = bytes(2)
    elif what == 'wrong figure colour':
        setup[y['colours'] - SETUP_ORG + 1] ^= 0x02
    elif what == 'mirror flag lost':
        i = rom.index(b'\x16\x08')
        rom[i + 1] = 0
    elif what == 'a counter not kept':
        i = page.index(b'\xFD\x77\x42')
        page[i:i + 3] = bytes(3)
    q.rom_code, q.hpage, q.stub_extra = bytes(rom), bytes(page), bytes(setup)
    alt = bytearray(patch.page)
    alt[ROM_ORG - PAGE8K:ROM_ORG - PAGE8K + len(rom)] = rom
    q.page = bytes(alt)
    if what == 'one jump not redirected':
        a = S('local.arab.mirrored')
        q.jumps = [(b, new if b != a else T.expected('local.arab.mirrored')[:3]) for b, new in patch.jumps]
    elif what == 'outline missing':
        q.pats = patch.bare
    return q


def negative_patches(patch):
    return [(n, _broken(patch, n)) for n in NEGATIVES]


# ---- auto --------------------------------------------------------------------------------------------------------------------------

def _notes():
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'games', ENGINE + '.md')
    return open(path, encoding='utf-8').read() if os.path.exists(path) else ''


def _verify_rec(patch, r, quick, say, first):
    c, ex, states = verify(patch, r, stop=quick, collect=4)
    fails = {k: v for k, v in c.items() if k.endswith('!')}
    for k in ('draws', 'tops', 'copys', 'drawn PLAYER', 'drawn ARAB', 'drawn CAN', 'drawn DROP'):
        if not c[k]:
            fails['no %s in the window' % k] = 1
    if not states.get((END, '')) and states.get((TOP, '')):     # no level ends in a short window: the hook needs the records only
        states[END, ''] = [(END, R[:24] + [END] + R[25:], mem) for pc, R, mem in states[TOP, '']]
    u = unit_tests(patch, states)
    fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
    lc, lbad = lockstep(patch, r, min(quick or LOCK_FRAMES, LOCK_FRAMES))
    if lbad:
        fails['whole game'] = lbad[:3]
    if first:
        from . import visiblecheck
        visiblecheck.report(runchecks.RUN, VISIBLE_METHOD, c['visible cells checked'], c['visible cells figure'], c['visible cells original'])
        if c['visible cells figure'] or not c['visible cells original']:
            fails['visible colour cells'] = 1
        clean, outcome = not fails, {}
        for name, q in negative_patches(patch):
            uq = unit_tests(q, states, full=name in ('no second copy past the edge', 'mirror flag lost', 'outline missing'))
            caught = any(k.endswith('FAIL!') for k in uq)
            if not caught:
                caught = any(k.endswith('!') for k in verify(q, r, stop=min(quick or 2000, 2000), abort=True)[0])
            need = {'erased oil stays at the end of a level': END, 'sprites left over a new picture': COPY}.get(name)
            reached = need is None or any(k[0] == need for k in states)
            outcome[name] = caught if reached else None     # its broken path is not in this window: never a pass
        runchecks.negatives(runchecks.RUN, outcome if clean else {k: None for k in outcome},
                            why='' if clean else 'the build itself fails its verify: the controls do not count')
        missed = [k for k, v in outcome.items() if v is False]
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Negative  : %d of %d caught%s' % (sum(1 for v in outcome.values() if v), len(outcome), '' if clean else ' (not counted: the build fails its own verify)'))
    say('Unit      : %s' % ', '.join('%s %d' % (k, v) for k, v in sorted(u.items())))
    say('Verify    : %s  %d frames: %d draws (%s), %d tops, %d new pictures -> %s' % (os.path.basename(r), c['frames'], c['draws'], ', '.join(
        '%s %d' % (n, c['drawn ' + n]) for n in ('PLAYER', 'ARAB', 'CAN', 'DROP', 'OIL')), c['tops'], c['copys'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
    say('Whole game: %d frames replayed on the build, %d passes compared, %d ink pixels, %d scenery cells -> %s' % (
        lc['frames'], lc['passes compared'], lc['ink pixels compared'], lc['scenery cells compared'], 'IDENTICAL' if not lbad else 'FAILED %s' % lbad[:3]))
    say('Visible   : %d cells checked, %d hold a figure colour in the build, %d in the original' % (
        c['visible cells checked'], c['visible cells figure'], c['visible cells original']))
    for k in ('picture pixels against the original', 'sprite pixels compared', 'drawn across the edge', 'figures left to the game (record or picture not known)'):
        say('            %s: %d' % (k, c[k]))
    for k in ('draw', 'top', 'copy', 'end'):
        if c[k + 's']:
            say('Pace      : %s: %.2f calls a frame, %d T more a call (mean), %d (worst)' % (
                k, c[k + 's'] / max(1, c['frames']), c['T ' + k] / c[k + 's'], c['worst T ' + k]))
    for k, v in ex.items():
        say('            %s %s' % (k, str(v)[:400]))
    return not fails


LOCK_FRAMES = 5000              # not-address: the whole game's window: the first level, its end and the next one's start


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (moving figures as sprites, set at each draw; car, scenery and text stay on the ULA)' % ENGINE)
    ok, patch = build(z80, out, name, say)
    bare = Patch(outline=False, cmap=patch.cmap)
    bare.set_art(_flat(z80))
    patch.bare = bare.pats
    outs = {'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': {}}     # the outline's on/off option: figpaint
    json.dump(outs, open(os.path.join(out, name + '_outputs.json'), 'w'), indent=1)
    for i, r in enumerate(list(a.rzx or [])):
        ok = _verify_rec(patch, r, getattr(a, 'quick', None), say, i == 0) and ok
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok


def _flat(z80):
    from .z80tonex import Z80Snapshot
    s = Z80Snapshot(z80)
    return bytes(RAM) + bytes(s.banks[5] + s.banks[2] + s.banks[0])
