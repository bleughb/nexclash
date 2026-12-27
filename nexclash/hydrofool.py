"""Hydrofool (Faster Than Light 1987, 128K): the diver, his air, the creatures and the things as hardware sprites over the game's
own clean rooms. Design: games/hydrofool.md. The hooks: asm/hydrofool_hooks.asm (the figures kept beside the game's view buffer)."""
import collections
import hashlib
import json
import os

from . import enginekit, hooklib, hwaddr, runchecks, scenerypaint, seethrough, sitetable, tailplace, visiblecheck

GAME = 'hydrofool'
T = sitetable.load(GAME)
S = T.site

ROM_ORG = 0x2100                # not-address: the stubs' place in alt ROM image 1 and in the hooks' page
ALT_PAGE = 24                   # not-address: Next page of alt ROM image 1
HOOK_PAGE, PLANE_PAGE = 26, 27  # not-address: the hooks' page and the planes' page (the asm's PG_HOOK, PG_PLANE)
PAGE = 0x2000                   # not-address: a Next memory page
BASE_AT = 0x4000                # not-address: where the 48K of game memory begins
TAIL = 0x5D61                   # not-address: free over the whole recording and in forced play (notes: Memory scan)
TAIL_ROOM = 128
KINDS = ('diver', 'air', 'thing', 'plug', 'jelly', 'fish', 'slug', 'seahorse', 'whale', 'ball', 'cloud')
COLOURS_OF = dict(diver=0xB6, air=0x1F, thing=0xFC, plug=0xFF, jelly=0xE3, fish=0x1F, slug=0xE0, seahorse=0x1C, whale=0x1C,
                  ball=0xFF, cloud=0xFF)        # not-address: RRRGGGBB: dark white; bright cyan, yellow, white, magenta, red, green
PICTURES = dict(diver=(1, 2, 3, 4, 5, 7, 8, 10, 21, 22, 23, 24, 25, 30), air=(90, 91, 92, 93),
                thing=(54, 56, 58, 60, 62, 64, 66, 68, 110, 112, 114, 116, 118, 120, 122), plug=(72,), jelly=(17, 18, 19),
                fish=(31, 32, 33, 34), slug=(35, 36, 37, 38), seahorse=(39, 40), whale=(41, 42, 43, 44),
                ball=(94, 95, 96, 98, 99, 100, 101, 102, 103), cloud=(15, 16, 20, 26, 27, 28, 29))
FILLED = (94, 95, 96, 98, 99, 100)              # the ball while it is whole: no mask of its own; 101-103 are its sparks
BODY, INSIDE, OUTLINE = 1, 2, 3                 # a dot's part, and its palette entry in its kind's row of 16
PAINTS = (0x00, 0xFF, 0xB6, 0xE0, 0xFC, 0x1C, 0x1F, 0x03, 0xE3, 0xF0, 0x92, 0x49)      # not-address: RRRGGGBB: entries 4-15, free for painting
NFIG, HALF = 10, 64
HOOKS = (('local.plot.loop', 'e_plot', 3), ('local.copy.rows', 'e_copy', 3), ('local.room.dark', 'e_dark', 5), ('local.room.lit', 'e_lit', 3))


def load_profile():
    return enginekit.load_profile(GAME)


def is_hydrofool(snap):
    """The unpatched game's bytes at every named site, in a SkoolKit snapshot or a z80tonex one."""
    if getattr(snap, 'machine', None) is None and hasattr(snap, 'banks'):
        from types import SimpleNamespace
        if not getattr(snap, 'is128', False):
            return False
        snap = SimpleNamespace(machine='128K', memory=bytes(hwaddr.BANK_SIZE) + bytes(snap.banks[5])
                               + bytes(snap.banks[2]) + bytes(snap.banks[0]), banks=snap.banks)
    return T.accepts(snap)


def pattern_tables():
    """Four pairs of pages: four dots (plane 0 x 16 + plane 1) -> two pattern bytes; +1 without the outline, +2 without the inside."""
    out = bytearray(4 * 512)
    for off in range(4):
        gone = [p for p, bit in ((OUTLINE, 1), (INSIDE, 2)) if off & bit]
        for v in range(256):
            e = [(v >> 7 - x & 1) | (v >> 3 - x & 1) << 1 for x in range(4)]
            e = [0 if p in gone else p for p in e]
            out[512 * off + v] = e[0] << 4 | e[1]
            out[512 * off + 256 + v] = e[2] << 4 | e[3]
    return bytes(out)


def palette():
    """256 RRRGGGBB bytes, 16 a kind: body in the kind's colour, inside and outline black, the rest free for painting."""
    out = bytearray(256)
    for i, k in enumerate(KINDS):
        out[16 * i + BODY] = COLOURS_OF[k]
        out[16 * i + 4:16 * i + 16] = bytes(PAINTS)
    return bytes(out)


def kind_table():
    """Per picture number: kind + 1, bit 7 = the ball's rows are filled; 0 = the picture belongs to the room."""
    out = bytearray(128)
    for i, k in enumerate(KINDS):
        for p in PICTURES[k]:
            out[p] = i + 1 | (0x80 if p in FILLED else 0)
    return bytes(out)


def look_table(syms, outline=True, solid=True):
    """Per kind the high byte of its pair of pages in pattern_tables()."""
    at = syms['PAT'] >> 8
    return bytes(at + 2 * (3 if k == 'ball' and not solid else 0 if outline else 1) for k in KINDS)


class Patch:
    name = 'Hydrofool figures -> hardware sprites from planes beside the view buffer (alt ROM stubs, two RAM pages)'
    uses_printer_buffer = False
    keep_printer_buffer = True
    hook_page_data = b''
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin, outside game memory
    tail_addr = TAIL

    def __init__(self, prof=None, outline=True, solid=True, poke=None):
        """solid=False: the ball as the original shows it (Original see-through). poke: {label or (label, offset): bytes} for a
        broken build."""
        from .build import rom48
        self.prof = prof or load_profile()
        self.outline, self.solid = outline, solid
        h = self.prof['hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        code = bytearray.fromhex(h['code'])
        for k, v in (poke or {}).items():
            at = y[k] if isinstance(k, str) else y[k[0]] + k[1]
            code[at - ROM_ORG:at - ROM_ORG + len(v)] = v
        self.code = bytes(code)
        self.rom_code = self.code[:len(bytes.fromhex(h['stub']))]
        self.regblock = ROM_ORG + len(self.rom_code)
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        page = bytearray(rom48()[PAGE:hwaddr.BANK_SIZE])
        page[ROM_ORG - PAGE:ROM_ORG - PAGE + len(self.rom_code)] = self.rom_code
        self.page = bytes(page)
        self.stub_extra = bytes.fromhex(h['setup'])
        hook = bytearray(PAGE)
        hook[ROM_ORG - PAGE:ROM_ORG - PAGE + len(self.code)] = self.code
        for at, data in ((y['PAT'], pattern_tables()), (y['PAL'], palette()), (y['KTAB'], kind_table()),
                         (y['KPAT'], look_table(y, outline, solid))):
            hook[at - PAGE:at - PAGE + len(data)] = data
        self.hook0 = bytes(hook)
        planes = bytearray(PAGE)
        planes[0x38:0x3B] = b'\xc3' + y['h_rst'].to_bytes(2, 'little')          # not-address: where the ROM's interrupt arrives
        self.planes = bytes(planes)
        self.sites = [(S(name), T.expected(name)[:n], (b'\xc3' + y[sym].to_bytes(2, 'little')).ljust(n, b'\0')) for name, sym, n in HOOKS]
        self.extra_banks = {}

    def apply(self, snap):
        if not is_hydrofool(snap):
            raise ValueError('Not the supported Hydrofool snapshot')
        n = hwaddr.BANK_SIZE
        ram = bytearray(snap.banks[5] + snap.banks[2])
        for a, old, new in self.sites:
            if bytes(ram[a - n:a - n + len(old)]) != old:
                raise ValueError('unexpected code at %04X' % a)
            ram[a - n:a - n + len(new)] = new
        snap.banks[5], snap.banks[2] = bytes(ram[:n]), bytes(ram[n:])
        half = bytes(PAGE)
        self.extra_banks = {ALT_PAGE // 2: self.page + half, HOOK_PAGE // 2: self.hook0 + self.planes}


class PlainPatch(tailplace.PlainAltrom):
    """The conversion alone, its start-up tail at the same place as the sprite build's: the usual place is read by the game."""
    tail_addr = TAIL

    def __init__(self):
        tailplace.PlainAltrom.__init__(self, keep_printer_buffer=True)


def build(z80, out, name, say=print):
    """Plain, sprite, outline-off and see-through builds, each boot-checked. -> (ok, {key: path})."""
    from . import z80tonex as zt
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    ok, files = True, {}
    for key, suffix, p in (('plain', '', PlainPatch()), ('sprites', '_sprites', Patch()), ('nooutline', '_nooutline', Patch(outline=False)),
                           ('seethrough', '_seethrough', Patch(solid=False))):
        files[key] = os.path.join(out, name + suffix + '.nex')
        zt.convert(z80, files[key], None, True, quiet=True, patch=p, keep_printer_buffer=True)
        bad = boot_check(files[key], z80, p)
        ok = ok and not bad
        say('%-10s: %s  %s  boot %s' % (key.capitalize(), os.path.basename(files[key]), md5(files[key]), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    return ok, files


def boot_check(nex, z80, patch):
    """Boot the .nex through its stub and tail, with and without NEXLOAD: paging as in the snapshot, every register and every RAM
    byte 0x4000-0xFFFF the snapshot's own (patched sites included) but for the tail's room."""
    import copy
    from . import nextboot, z80tonex as zt
    bad = []
    for nexload in (False, True):
        s = zt.Z80Snapshot(z80)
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
        ram = bytes(s.banks[5]) + bytes(s.banks[2]) + bytes(s.banks[0])
        diffs = [a for a in range(BASE_AT, 0x10000) if mem[a] != ram[a - BASE_AT] and not TAIL <= a < TAIL + TAIL_ROOM]      # not-address: 64K
        if diffs:
            bad.append((nexload, 'RAM at the game start differs', len(diffs), ['%04X' % a for a in diffs[:6]]))
    return bad


# ---- painting ------------------------------------------------------------------------------------------------------------

COLOURS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'profiles', GAME + '_colours.json')
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(made='sprites are put together from the figures at run time', kinds=KINDS, body=BODY, inside=INSIDE, outline=OUTLINE),
            'note': 'figure parts only (the "figures" section): body, inside, outline of ' + ', '.join(KINDS)}
scenery_map = scenerypaint.ula_map      # the room's colours are the screen's cells


def _hook_bank(nex):
    """-> the bytes of the bank with this engine's hooks and colour tables; ValueError for another build."""
    from . import recolour as rc
    data, patch = rc.banks(nex).get(HOOK_PAGE // 2), Patch()
    at = ROM_ORG - PAGE
    if data is None or data[at:at + len(patch.code)] != patch.code:
        raise ValueError('not this version\'s Hydrofool sprite build')
    return data


def dress_figures(nex, rules):
    """A paint file's "figures" section as data: a kind's own row of the palette, and which of its parts are drawn at all."""
    from . import figpaint, recolour as rc
    new, y = bytearray(_hook_bank(nex)), Patch().syms
    pal, look = y['PAL'] - PAGE, y['KPAT'] - PAGE
    for i, k in enumerate(KINDS):
        rule, row = figpaint.rule_for(rules, k), bytes(new[pal + 16 * i:pal + 16 * i + 16])
        off = new[look + i] - (y['PAT'] >> 8) >> 1
        for part, entry, bit in (('body', BODY, 0), ('inside', INSIDE, 2), ('outline', OUTLINE, 1)):
            if part not in rule:
                continue
            if not rule[part] and not bit:
                raise ValueError('Hydrofool: the body of %s cannot be left out' % k)
            off = off & ~bit | (0 if rule[part] else bit)
            if rule[part]:
                new[pal + 16 * i + entry] = row[rule[part]]
        new[look + i] = (y['PAT'] >> 8) + 2 * off
    return rc.splice(nex, {HOOK_PAGE // 2: bytes(new)})[0]


def recolour(nex, cmap):
    """The figures in the .nex are made at run time: the map holds only the "figures" section (dress_figures)."""
    _hook_bank(nex)
    if cmap:
        raise ValueError('Hydrofool: only the "figures" section can be painted')
    return nex, {'banks changed': []}


def colour_identity(peek):
    """What a paint file's keys mean: the kinds, in the game whose unpatched named code bytes these are."""
    hooked = {S(h[0]) for h in HOOKS}
    d = hashlib.md5()
    for k in sorted(T.sites):
        if k.startswith('local.routine.') and S(k) not in hooked:
            d.update(bytes(peek(S(k) + i) for i in range(len(T.expected(k)))))
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'figure kind: body, inside, outline', 'inputs': d.hexdigest(),
            'geometry': None}


# ---- the verifier ------------------------------------------------------------------------------------------------------
# Two replays of the recording side by side. One is the original. The other is the build's game: the same code, its figures
# plotted from an empty pair (mask 0, ink 0), which changes no time and leaves the clean room in the view buffer. At every hooked
# place of the second the original's code and the patched code run from one state to the same join: registers and memory must be
# the same; only a figure leaves the build's buffer as it was. Picture: a model made of the game's own picture table and of the
# original's plots (never of the hook's bytes): at every copy the original's whole screen must be the clean one with the model's
# figures on it, and the build's sprite layer must be the model's figures dot for dot.

ROWS, WIDE = 192, 32
VIEW, VIEW_LEN = S('local.var.view'), ROWS * WIDE
EMPTY = 0xA01A                  # not-address: 160 zeros, free over the whole recording (notes: Memory scan)
KEEP, BACK, COPYHEAD, COPIED = 0x80C6, 0x8107, 0x9CC0, 0x9D27        # not-address: places the model watches, nothing patched
KINDPC = {S('local.plot.loop'): 'plot', S('local.copy.rows'): 'copy', S('local.room.dark'): 'dark', S('local.room.lit'): 'lit'}
PCS = sorted(set(KINDPC) | {KEEP, BACK, COPYHEAD, COPIED})
KIND_OF = {p: i + 1 for i, k in enumerate(KINDS) for p in PICTURES[k]}
STACK_MAX = 48                  # bytes of stack a hook may use below the game's SP
STRETCH, SLOWEST = 50, 0.96     # passes, and the least pace of the original's over any so many in a row
FRAME_T = 311 * 228             # not-address: T of a frame
CMP = hooklib.CMP_R             # what every compare of the registers looks at: R too
SPARE = ((S('local.var.kept'), EMPTY), (0x5E24, 0x5EAC), (VIEW, VIEW + VIEW_LEN), (0x5D00, 0x5D3E))      # not-address: what the figures leave behind in the original: what they cover, the bytes beside them, the view, dead stack
EVERY = 25                      # of the plots of the room that touch no figure, each so many-th runs through the hook too
FAST = 6.4                      # what 28 MHz is worth beside 3.5 with the memory's wait states


def _np():
    import numpy
    return numpy


def _flat(banks):
    return bytearray(banks[5]) + bytearray(banks[2]) + bytearray(banks[0])


def _bits(data, wide):
    np = _np()
    return np.unpackbits(np.frombuffer(bytes(data), np.uint8).reshape(-1, wide), axis=1)


def screen_of(ram):
    """48K -> 192 x 256 dots of the screen."""
    np = _np()
    s = np.frombuffer(bytes(ram[:VIEW_LEN]), np.uint8)
    y = np.arange(ROWS)
    return np.unpackbits(s[((y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2)[:, None] + np.arange(WIDE)], axis=1)      # not-address: screen address bits


def parts_of(ink, mask, fill=False):
    """A picture as the design wants it, one dot wider on every side: 1 body, 2 inside, 3 outline (the rim of the solid part, and
    the empty dots beside a lit one), and which dots the original itself draws."""
    np = _np()
    i, s = np.pad(ink, 1) == 1, np.pad(ink | mask, 1) == 1
    solid = s.copy()
    if fill:
        for r in s:
            q = np.nonzero(r)[0]
            if len(q):
                r[q[0]:q[-1] + 1] = True
    beside = lambda a: (np.pad(a, 1)[:-2, 1:-1], np.pad(a, 1)[2:, 1:-1], np.pad(a, 1)[1:-1, :-2], np.pad(a, 1)[1:-1, 2:])
    u, d, l, r = beside(s)
    inner = u & d & l & r
    u, d, l, r = beside(i)
    out = np.zeros(i.shape, np.uint8)
    out[s & ~i] = INSIDE
    out[s & ~i & ~inner] = OUTLINE
    out[~s & (u | d | l | r)] = OUTLINE
    out[i] = BODY
    return out, solid


class Model:
    """What the figures must look like, a layer each, in the game's order."""

    def __init__(self, solid=True):
        self.solid, self.layers, self.saved = solid, [], None

    def copy(self):
        m = Model(self.solid)
        m.layers = [dict(q, part=q['part'].copy(), own=q['own'].copy()) for q in self.layers]
        return m

    def plot(self, R, ram):
        """The plotter's loop is about to run. -> (kind number or 0, faults)."""
        np = _np()
        at = lambda a: ram[a - BASE_AT]
        w = lambda h: R[h] << 8 | R[h + 1]
        mode, p = at(S('local.var.mode')), at(S('local.var.picture'))
        wide, rows = R[2], R[3]
        if mode == 1:
            k = S('local.var.kept')
            if not any(ram[k + 4 + at(k + 2) * at(k + 3) - BASE_AT:][:2]):      # the first thing kept: a new pass
                self.layers = []
        kind = KIND_OF.get(p, 0) if mode == 1 else 0
        if not kind:
            self.cut(w(6), _bits(ram[w(4) - BASE_AT:][:wide * rows], wide) | _bits(ram[w(8) - BASE_AT:][:wide * rows], wide))
            return 0, []
        # the figure from the game's own table: its place from the arguments, its picture from the unshifted bytes
        n = lambda q: S('local.pics.table') + 4 * q - BASE_AT
        ink_at, pw, ph = ram[n(p)] | ram[n(p) + 1] << 8, ram[n(p) + 3] & 127, 8 * (ram[n(p) + 2] & 127)
        q = ram[0x6C06 + p - BASE_AT]           # not-address: the game's table picture -> mask picture
        mask_at = ram[n(q)] | ram[n(q) + 1] << 8
        ink, mask = (_bits(ram[a - BASE_AT:][:pw * ph], pw) for a in (ink_at, mask_at))
        sp = R[12] - BASE_AT
        x, y = (ram[sp + 2] - 4 * pw) & 255, ram[sp + 3] - 76        # not-address: the game's first row
        top, bottom = max(0, at(0x610A) - 76), min(ROWS - 1, at(0x610C) - 76)       # not-address: the box's first and last row
        a, b = max(top - y, 0), min(bottom - y + 1, ph)
        ink, mask, y = ink[a:b], mask[a:b], y + a
        if q == p:
            mask = ink * 0
        part, own = parts_of(ink, mask, p in FILLED and self.solid)
        self.layers.append(dict(x=x, y=y, kind=kind, part=part, own=own, ink=np.pad(ink, 1), on=x & 7 == 0))
        place = VIEW + 32 * y + x // 8
        bad = [('the plotter\'s place is not the picture\'s', '%04X %04X' % (w(6), place))] if place != w(6) or rows != b - a else []
        if x // 8 + wide > 32:              # a picture on a half byte is one byte wider already
            bad.append(('a figure over the right edge', x, wide))
        return kind, bad

    def cut(self, at, dots):
        """Something of the room is plotted: every figure loses these dots."""
        np = _np()
        if not self.layers or not dots.any():
            return
        ys, xs = np.nonzero(dots)
        q = (at - VIEW) * 8 + 256 * ys + xs
        self._drop(q[(q >= 0) & (q < 256 * ROWS)])

    def _drop(self, q):
        for f in self.layers:
            h, w = f['part'].shape
            y, x = (q >> 8) - f['y'] + 1, (q & 255) - f['x'] + 1
            z = (y >= 1) & (y < h - 1) & (x >= 0) & (x < w)
            f['part'][y[z], x[z]] = 0
            z &= (x >= 1) & (x < w - 1)
            f['own'][y[z], x[z]] = False

    def keep(self, R, ram):
        """The game keeps the two bytes on either side of the box: what is plotted there until they come back leaves no trace."""
        np = _np()
        at = lambda a: ram[a - BASE_AT]
        a, n = (R[6] << 8 | R[7]) - 2 - VIEW, R[0]
        wide = (at(S('local.var.boxright')) - at(S('local.var.boxleft')) + 1 & 255) >> 3
        cells = np.array([c + 32 * r + k for c in (a, a + 2 + wide) for r in range(n) for k in (0, 1)])
        self.saved = cells, [(f, f['part'].copy(), f['own'].copy()) for f in self.layers]

    def back(self):
        np = _np()
        if self.saved is None:
            return
        cells, was = self.saved
        q = (cells[:, None] * 8 + np.arange(8)).ravel()
        for f, part, own in was:
            h, w = part.shape
            y, x = (q >> 8) - f['y'] + 1, (q & 255) - f['x'] + 1
            z = (y >= 0) & (y < h) & (x >= 0) & (x < w)
            f['part'][y[z], x[z]] = part[y[z], x[z]]
            f['own'][y[z], x[z]] = own[y[z], x[z]]
        self.saved = None

    def picture(self, off=()):
        """-> (sprite layer: 16 x kind number - 1 + part, dots the original draws: 0 none, 1 dark, 2 lit). off: parts not drawn, {kind: set}."""
        np = _np()
        lay, orig = np.zeros((ROWS + 2, 256 + 2), np.uint8), np.zeros((ROWS + 2, 256 + 2), np.uint8)
        for f in self.layers:
            part, (h, w) = f['part'].copy(), f['part'].shape
            body = part == BODY                 # outside the picture: beside the lit dots still seen, never cut on its own
            part[0], part[-1] = 0, 0
            part[0][body[1]] = OUTLINE
            part[-1][body[-2]] = OUTLINE
            if f['on']:
                part[1:-1, 0] = np.where(body[1:-1, 1], OUTLINE, 0)
                part[1:-1, -1] = np.where(body[1:-1, -2], OUTLINE, 0)
            for p in off.get(f['kind'], ()) if off else ():
                part[part == p] = 0
            y, x = f['y'], f['x']
            w = min(w, 256 + 2 - x)
            part, own, ink = part[:, :w], f['own'][:, :w], f['ink'][:, :w]
            a = lay[y:y + h, x:x + w]
            v = np.where(part > 0, 16 * (f['kind'] - 1) + part, 0)
            a[v > 0] = v[v > 0]
            orig[y:y + h, x:x + w][own] = 1 + ink[own]
        return lay[1:-1, 1:-1], orig[1:-1, 1:-1]


class Next(hooklib.NextModel):
    """hooklib's Next with the two slots the hooks page (0 and 1)."""

    HOME = {0: 0xFF, 1: 0xFF}                   # not-address: slot: page, as the game has them

    def __init__(self, sim, patch, **k):
        self.patch = patch
        self.pages = {HOOK_PAGE: bytearray(patch.hook0), PLANE_PAGE: bytearray(patch.planes)}
        self.slots, self.rompart, self.turned = dict(self.HOME), {}, []
        hooklib.NextModel.__init__(self, sim, t_line=228, lines=311, **k)

    def fresh(self, flat):
        """Another event: the machine's 64K are replaced; what the hooks keep stays."""
        self.sim.memory[:] = flat
        self.slots, self.rompart = dict(self.HOME), {}
        self.turned = []
        self.events.clear()

    def nextreg(self, reg, v):
        if reg == 0x38 and bool(v & 0x80) != bool(self.attrs[self.aidx][3] & 0x80):     # a sprite comes or goes: how much of the copy is done
            self.turned.append(self.sim.registers[6] << 8 | self.sim.registers[7])
        hooklib.NextModel.nextreg(self, reg, v)
        if reg not in (0x50, 0x51):             # not-address: NextReg numbers
            return
        s = reg - 0x50                          # not-address: NextReg number
        at, old = s * PAGE, self.slots[s]
        if old == v:
            return
        now = self.sim.memory[at:at + PAGE]
        if old in self.pages:
            self.pages[old][:] = now
        else:
            self.rompart[s] = now
        self.sim.memory[at:at + PAGE] = self.pages[v] if v in self.pages else self.rompart.pop(s)
        self.slots[s] = v

    def load(self, other):
        for k, v in other['pages'].items():
            self.pages[k][:] = v
        page, mine, y = self.pages[HOOK_PAGE], self.patch.hook0, self.patch.syms      # a state of another build: this one's code and tables
        for a, b in ((ROM_ORG, y['v_pace']), (y['PAT'], y['PAT'] + 2048), (y['KTAB'], y['KPAT'] + len(KINDS))):     # not-address: four pairs of pages
            page[a - PAGE:b - PAGE] = mine[a - PAGE:b - PAGE]
        self.attrs[:] = [list(a) for a in other['attrs']]
        self.pattern[:] = other['pattern']
        self.nr = dict(other['nr'])
        self._shown = None

    def save(self):
        return dict(pages={k: bytes(v) for k, v in self.pages.items()}, attrs=[list(a) for a in self.attrs],
                    pattern=bytes(self.pattern), nr=dict(self.nr))


def layer(nx):
    """The sprites on show as 192 x 256 palette entries, higher sprites in front."""
    np = _np()
    out = np.zeros((256 + 32, 512 + 32), np.uint8)      # not-address: sprite space
    for x, y, p, a, e in nx.attrs:
        if not a & 0x80:
            continue
        n = (a & 63) * 2 + (e >> 6 & 1)
        d = np.frombuffer(bytes(nx.pattern[128 * n:128 * n + 128]), np.uint8)
        d = np.stack((d >> 4, d & 15), 1).reshape(16, 16)
        x |= (p & 1) << 8
        at = out[y:y + 16, x:x + 16]
        at[d > 0] = d[d > 0] + (p & 0xF0)
    return out[32:32 + ROWS, 32:32 + 256]


class Pair:
    """The two machines of the differential test."""

    def __init__(self, patch, speed=0, fast=FAST):
        from .build import rom48
        from .sk import _rw_simulator
        Sim = _rw_simulator()
        rom = bytes(rom48())
        self.patch = patch
        self.rom_o = rom
        self.rom_p = rom[:PAGE] + patch.page
        self.so = Sim(bytearray(0x10000), {}, config={'int_active': 0})     # not-address: 64K; no interrupt falls into an event
        self.sp_ = Sim(bytearray(0x10000), {}, config={'int_active': 0})    # not-address: 64K
        self.nx = Next(self.sp_, patch, speed=speed, fast=fast)
        self.speed, self.depth, self.times, self.interrupt = speed, 0, (0, 0), None

    def run(self, sim, exits, limit=3000000):     # not-address: instruction budget
        R, ops, mem = sim.registers, sim.opcodes, sim.memory
        sp = low = R[12]
        hit = self.interrupt if sim is self.sp_ else 0 if self.interrupt is not None else None  # the original's at once: the same game code runs once in both
        turned = False
        for n in range(limit):
            if n == hit and (not R[26] or n and mem[R[24] - 1] == 0xFB):      # interrupts off, or behind an EI: it waits
                hit += 1
            if n == hit:                        # an interrupt after so many instructions (or at the join, the hook over by then)
                hit = None
                R[12] = R[12] - 2
                mem[R[12]], mem[R[12] + 1] = R[24] & 255, R[24] >> 8
                R[24] = S('local.var.vector') - 1 if R[27] == 2 else 0x38       # not-address: interrupt mode 1: the ROM's place
                R[26] = 0
                if sim is self.sp_ and R[27] == 2:             # the game's handler writes port 7FFD: the ROM is back in slots 0 and 1
                    turned = True
            if turned and R[24] == S('local.routine.interrupt'):
                turned = False
                self.nx.nextreg(0x50, 0xFF)     # not-address: NextReg number, the ROM
                self.nx.nextreg(0x51, 0xFF)     # not-address: NextReg number, the ROM
            ops[mem[R[24]]]()
            if BASE_AT <= R[12] < low:          # the hooks' own stack is not the game's
                low = R[12]
            if (R[24], R[12]) in exits:
                if hit is None or hit <= n:
                    self.steps = n
                    return sp - low
                hit = n + 1
        return None

    def event(self, kind, R, ram, figure=False):
        """One hooked place from one state (ram: the build's 48K). -> (faults, the original's 48K after)."""
        np = _np()
        f = []
        pc, sp = R[24], R[12]
        flat, pat = bytearray(self.rom_o) + ram, bytearray(self.rom_p) + ram
        for a, old, new in self.patch.sites:
            pat[a:a + len(new)] = new
        nx, so, sm = self.nx, self.so, self.sp_
        nx.fresh(pat)
        nx.nr[7] = self.speed
        so.memory[:] = flat
        so.registers[:] = R
        sm.registers[:] = R
        nx.t_last = sm.registers[25]
        t0, n0 = R[25], nx.now()
        join = {'plot': (0x8314, sp + 8), 'copy': (COPIED, sp), 'dark': (pc + 5, sp - 2),       # not-address: the RET behind the plotter's pops
                'lit': (ram[sp + 2 - BASE_AT] | ram[sp + 3 - BASE_AT] << 8, sp + 4)}[kind]
        try:
            depth = self.run(sm, {join})
        except Exception as e:                  # a model failure is a failure of the case
            return ['patched code raised %s %s' % (type(e).__name__, str(e)[:80])], None
        if depth is None:
            return ['patched code did not come back (PC %04X)' % sm.registers[24]], None
        if self.run(so, {join}) is None:
            return ['original did not reach the join %04X' % join[0]], None
        self.times = (so.registers[25] - t0) / (1 << self.speed), nx.now() - n0
        ro, rp = so.registers, sm.registers
        diff = [i for i in CMP if ro[i] != rp[i] and (i != 15 or self.interrupt is None)]      # R: an interrupt's own steps are not counted
        if diff:
            f.append(('registers differ', tuple(diff), [ro[i] for i in diff], [rp[i] for i in diff]))
        if nx.slots != nx.HOME:
            f.append(('memory slots not put back', dict(nx.slots)))
        if nx.nr[7] & 3 != self.speed:
            f.append(('speed not restored', nx.nr[7] & 3, self.speed))
        if depth > STACK_MAX:
            f.append(('stack deeper than allowed', depth))
        self.depth = max(self.depth, depth)
        om, pm = (np.frombuffer(bytes(s.memory), np.uint8).copy() for s in (so, sm))
        after = bytearray(om[BASE_AT:].tobytes())
        if (pm[:BASE_AT] != np.frombuffer(self.rom_p, np.uint8)).any():
            f.append(('written into the ROM', int((pm[:BASE_AT] != np.frombuffer(self.rom_p, np.uint8)).sum())))
        if figure:                              # the build's view stays as it was
            om[VIEW:VIEW + VIEW_LEN] = np.frombuffer(bytes(ram[VIEW - BASE_AT:VIEW - BASE_AT + VIEW_LEN]), np.uint8)
        d = om != pm
        d[:BASE_AT] = False
        for a, old, new in self.patch.sites:
            d[a:a + len(new)] = False
        d[join[1] - STACK_MAX:join[1]] = False      # below the game's SP at the join: nothing lives there
        if d.any():
            q = np.nonzero(d)[0]
            f.append(('memory differs', len(q), ['%04X' % a for a in q[:6]]))
        if nx.c['upload into a shown pattern!']:
            f.append(('a pattern on show was written', nx.c['upload into a shown pattern!']))
            nx.c['upload into a shown pattern!'] = 0
        return f, after


def _off(patch):
    """The parts the build leaves out, from the design (never from the build's own table)."""
    out = {} if patch.outline else {k + 1: {OUTLINE} for k in range(len(KINDS))}
    if not patch.solid:
        out[KINDS.index('ball') + 1] = {INSIDE, OUTLINE}
    return out


class Checker:
    """The verifier over the build's game: a recording's replay or a forced free run (then without the original beside it)."""

    def __init__(self, patch, collect=0, speed=0, every=1, original=None):
        self.pair = Pair(patch, speed)
        self.model, self.off = Model(patch.solid), _off(patch)
        self.c, self.ex = collections.Counter(), collections.defaultdict(list)
        self.states, self.collect, self.every, self.original = [], collect, every, original
        self.first, self.frame, self.dark, self.total, self.want = False, 0, False, [0.0, 0.0], None
        self.lag, self.passes = 0.0, []

    def fail(self, k, info=()):
        self.c[k + '!'] += 1
        if len(self.ex[k]) < 6:
            self.ex[k].append((self.frame,) + tuple(info))

    def on_pc(self, pc, sim):
        if pc == COPYHEAD:
            self.first = True
            return
        if pc == KINDPC_COPY and not self.first:
            return
        R = list(sim.registers)
        m = self.model
        if pc == BACK:
            m.back()
            return
        ram = _flat(sim.memory.banks)
        if pc == KEEP:
            m.keep(R, ram)
            return
        if pc == COPIED:
            self.copied(ram)
            return
        kind = KINDPC[pc]
        if R[27] != 2:
            self.c['places outside IM 2'] += 1
            if self.model.layers or kind != 'copy':
                self.fail('a figure or the room while the ROM takes the interrupts', (kind,))
        if self.collect and self.c['states ' + kind] < self.collect and (kind != 'plot' or m.layers or self.c['states plot'] < 4):
            self.c['states ' + kind] += 1
            self.states.append((kind, R, bytes(ram), self.pair.nx.save(), m.copy()))
        fl, figure, touched = [], 0, True
        if kind == 'plot':
            before = [f['part'].any() and f['part'].sum() for f in m.layers]
            figure, fl = m.plot(R, ram)
            touched = bool(figure) or before != [f['part'].any() and f['part'].sum() for f in m.layers]
            self.c['figure ' + KINDS[figure - 1] if figure else 'plots of the room'] += 1
        self.c['event ' + kind] += 1
        if kind != 'plot' or touched or m.layers and self.every == 1 or not self.c['event plot'] % self.every:
            f, _ = self.pair.event(kind, R, ram, bool(figure))
            fl = fl + f
            self.c['places run'] += 1
            o, n = self.pair.times
            y = self.pair.patch.syms
            self.waits = R[2] * R[3] * y['LOWCON'] * (R[8] < 0x80) if kind == 'plot' else 8 * R[0] * (0x100 - ram[S('local.var.stride') - BASE_AT]) * y['BYTECON']      # not-address: below bank 2
            self.time(kind, o, n)
        if kind == 'copy':
            self.first = False
            if not any(ram[S('local.var.kept') - BASE_AT:][:2]):
                m.layers = []
            fl = fl + self.show()
        elif kind == 'dark' and not ram[S('local.var.ink') - BASE_AT] & 7:
            self.dark = True
            fl = fl + self.show()
        elif kind == 'lit' and ram[S('local.var.ink') - BASE_AT] & 7:
            self.dark = False
            fl = fl + self.show()
        for x in fl:
            self.fail('%s: %s' % (kind, x[0] if isinstance(x, tuple) else x), x[1:] if isinstance(x, tuple) else ())
        if figure:                              # the build's game: this figure is plotted from the empty pair
            if any(ram[EMPTY - BASE_AT:][:R[2] * R[3]]):
                self.fail('the empty pair is not empty')
            r = sim.registers
            r[4], r[5], r[8], r[9] = (EMPTY >> 8, EMPTY & 255) * 2

    def time(self, kind, o, n):
        if kind in ('plot', 'copy'):            # the screen's memory waits for the picture on a 128K, in the original too
            o += self.waits
        self.total[0] += o
        self.total[1] += n
        if kind in ('plot', 'copy'):
            self.c['time %s, original T' % kind] += int(o)
            self.c['time %s, build T' % kind] += int(n)
            self.lag += n - o
            if kind == 'copy':
                self.passes.append((self.frame, self.lag))
                self.lag = 0.0

    def slowest(self):
        """The pace of the slowest stretch of STRETCH passes: the original's time over it and what the hooks took more (their skipped
        neighbours count as equal; the game's own wait for the third interrupt, which hides some of it, is left out)."""
        p, worst = self.passes, (1.0, 0)
        for i in range(0, len(p) - STRETCH, 10):
            t = (p[i + STRETCH][0] - p[i][0]) * FRAME_T
            more = sum(x[1] for x in p[i + 1:i + STRETCH + 1])
            if t:
                worst = min(worst, (t / (t + more), p[i][0]))
        return worst

    def show(self):
        """The sprites on show against the model, and what the original must look like."""
        np = _np()
        lay, orig = self.model.picture(self.off)
        self.want = orig
        got = layer(self.pair.nx)
        want = lay * 0 if self.dark else lay
        self.c['sprite pictures compared'] += 1
        self.c['figure dots compared'] += int((want > 0).sum())
        self.c['visible cells checked'] += int((want > 0).reshape(24, 8, 32, 8).any(axis=(1, 3)).sum())     # not-address: cells
        self.c['most sprites'] = max(self.c['most sprites'], sum(1 for a in self.pair.nx.attrs if a[3] & 0x80))
        self.c['most figures'] = max(self.c['most figures'], len(self.model.layers))
        if (got == want).all():
            return []
        y, x = np.nonzero(got != want)
        return [('sprites differ', len(y), 'x %d-%d y %d-%d' % (x.min(), x.max(), y.min(), y.max()),
                 'want %s got %s' % (sorted(set(want[y, x].tolist()))[:6], sorted(set(got[y, x].tolist()))[:6]))]

    def copied(self, ram):
        """Behind a copy: the original's whole screen is the build's with the model's figures on it."""
        self.first = False
        if self.original is None or self.want is None:
            return
        np = _np()
        q = self.original.get()
        if q is None:
            self.fail('the original\'s replay ended before the build\'s')
            self.original = None
            return
        frame, theirs = q
        s, w = screen_of(theirs), screen_of(ram)
        w = np.where(self.want > 0, self.want - 1, w)
        self.c['screens compared'] += 1
        if frame != self.frame:
            self.fail('the two replays do not meet', (frame,))
        if (s != w).any():
            y, x = np.nonzero(s != w)
            self.fail('the original\'s screen is not the model\'s', (len(y), 'x %d-%d y %d-%d' % (x.min(), x.max(), y.min(), y.max())))
        if len(theirs) > VIEW_LEN + 768:        # not-address: colour cells; now and then the whole memory comes too
            a, b = np.frombuffer(bytes(theirs), np.uint8).copy(), np.frombuffer(bytes(ram), np.uint8).copy()
            for lo, hi in SPARE + ((BASE_AT, BASE_AT + VIEW_LEN),):
                a[lo - BASE_AT:hi - BASE_AT] = b[lo - BASE_AT:hi - BASE_AT]
            self.c['memories compared'] += 1
            if (a != b).any():
                self.fail('the build\'s game has other memory than the original', ['%04X' % (BASE_AT + k) for k in np.nonzero(a != b)[0][:6]])
        elif bytes(theirs[VIEW_LEN:]) != bytes(ram[VIEW_LEN:VIEW_LEN + 768]):       # not-address: colour cells
            self.fail('the colours of the screen differ')

    def on_frame(self, sim=None):
        self.frame += 1

    def result(self):
        c = self.c
        c['frames'] = self.frame
        c['deepest stack'] = self.pair.depth
        if self.total[0]:
            c['time of the hooks, thousandths of the original'] = round(1000 * self.total[1] / self.total[0])
            pace, frame = self.slowest()
            c['pace of the slowest %d passes, thousandths' % STRETCH], c['their first frame'] = round(1000 * pace), frame
            if pace < SLOWEST:
                self.fail('a stretch of passes below the least pace', (round(pace, 4), frame))
        return c, dict(self.ex)


KINDPC_COPY = S('local.copy.rows')


class Original:
    """The untouched game's replay in a program of its own (two replays in one would share the replayer's hook): its screen at the
    end of every copy, every 50th with all memory."""

    def __init__(self, path, stop=None):
        import subprocess
        import sys
        self.p = subprocess.Popen([sys.executable, '-W', 'ignore', '-c', 'from nexclash import %s as g; g.play_original()' % GAME, path, str(stop or 0)],
                                  stdout=subprocess.PIPE, cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

    def get(self):
        import pickle
        return pickle.load(self.p.stdout) if self.p.stdout else None

    def close(self):
        self.p.kill()
        self.p.stdout.close()
        self.p.wait()


def play_original():
    """The program of Original: argv = recording, frames (0 = all)."""
    import pickle
    import sys
    from . import rzx as RZ
    out, frame, n = sys.stdout.buffer, [0], [0]

    def on_pc(pc, sim):
        b = sim.memory.banks
        n[0] += 1
        pickle.dump((frame[0], bytes(_flat(b)) if not n[0] % 50 else bytes(b[5][:VIEW_LEN + 768])), out)       # not-address: colour cells

    def on_frame(sim):
        frame[0] += 1
    RZ.trace(sys.argv[1], [COPIED], on_pc, stop=int(sys.argv[2]) or None, on_frame_end=on_frame)
    pickle.dump(None, out)
    out.flush()


def verify(patch, rzx_path, stop=None, collect=0, progress=None, every=1):
    """Replay the original and the build's game; see the head of this part. every: of the plots of the room that touch no figure
    only each so many-th runs through the hook. -> (Counter, examples[, states]); failures end in '!'."""
    from . import rzx as RZ
    original = Original(os.path.abspath(rzx_path), stop)
    chk = Checker(patch, collect, every=every, original=original)

    def frame_end(sim):
        chk.on_frame()
        if progress and not chk.frame % 2000:       # not-address: frames between progress lines
            progress(chk.frame, chk.c)
    try:
        n, err = RZ.trace(rzx_path, PCS, chk.on_pc, stop=stop, on_frame_end=frame_end)
    finally:
        original.close()
    chk.frame = n
    if err:
        chk.fail('replay stopped', (err,))
    c, ex = chk.result()
    return (c, ex, chk.states) if collect else (c, ex)



# ---- unit cases ----------------------------------------------------------------------------------------------------------

EXAMPLES = {}
FULL = (76, 0, 255, 255)                      # not-address: the widest box the game can name: top, left, bottom, right
OBJECT, SCENERY = 1, 0                          # the plotter's modes
LATE = 4                                        # raster lines a hook with nothing to draw may come late, or early, in the model
SCENES = (                                      # name, what is plotted in this order: (mode, picture, mirrored, x of its middle, y)
    ('two side by side', ((1, 1, 0, 60, 40), (1, 17, 0, 100, 44))),
    ('two over one another', ((1, 2, 0, 60, 40), (1, 18, 0, 68, 47))),
    ('the other one in front', ((1, 18, 0, 68, 47), (1, 2, 0, 60, 40))),
    ('four in a heap', ((1, 35, 0, 120, 80), (1, 1, 1, 124, 82), (1, 94, 0, 120, 90), (1, 72, 0, 128, 84))),
    ('a thing of the room in front', ((1, 1, 0, 60, 40), (0, 82, 0, 64, 50))),
    ('the same behind', ((0, 82, 0, 64, 50), (1, 1, 0, 60, 40))),
    ('a ball with a thing in front', ((1, 95, 0, 60, 40), (0, 82, 0, 60, 46))),
    ('wholly covered', ((1, 90, 0, 60, 40), (0, 82, 0, 56, 40), (0, 82, 0, 60, 40), (0, 82, 0, 64, 46), (0, 82, 0, 56, 50), (0, 82, 0, 60, 54))),
    ('a shadow first, then a figure', ((1, 76, 0, 60, 60), (1, 1, 0, 60, 40))),
    ('at the top and at the left', ((1, 1, 0, 16, 0), (1, 31, 0, 20, 0))),
    ('at the bottom and at the right', ((1, 1, 0, 236, 148), (1, 41, 0, 232, 144))),
)


HANDLER = bytes.fromhex('f53a785c3c32785cf1fbc9')        # PUSH AF; frames + 1; POP AF; EI; RET


class Enough(Exception):
    pass


class Case:
    """The game's plotter and copier driven from a state of a replay, the original (figures in its buffer) and the build side by side."""

    def __init__(self, patch, state, fail):
        self.pair, self.fail, self.off = Pair(patch), fail, _off(patch)
        self.R, self.ram, self.nxs = list(state[1]), bytearray(state[2]), state[3]
        self.speed = 0
        self.plain = type(self.pair.so)(bytearray(0x10000), {}, config={'int_active': 0})       # not-address: 64K

    def start(self, speed=0):
        """A new pass over an empty view."""
        self.speed = speed
        self.model = Model(self.pair.patch.solid)
        self.pair.nx.load(self.nxs)
        b = bytearray(self.ram)
        k = S('local.var.kept') - BASE_AT
        b[k:EMPTY - BASE_AT + 200] = bytes(EMPTY - BASE_AT + 200 - k)
        b[VIEW - BASE_AT:VIEW - BASE_AT + VIEW_LEN] = bytes((r * 37 + c * 91 & 255) & 0x81 for r in range(ROWS) for c in range(WIDE))    # not-address: a pattern for a room
        b[0x610A - BASE_AT:0x610E - BASE_AT] = bytes(FULL)      # not-address: the box
        self.o, self.b = b, bytearray(b)

    def step(self, ram, R, stop):
        sim = self.plain
        sim.memory[:] = bytearray(self.pair.rom_o) + ram
        sim.registers[:] = R
        ops, mem, r = sim.opcodes, sim.memory, sim.registers
        for _ in range(200000):                 # not-address: instruction budget
            if r[24] in stop:
                break
            ops[mem[r[24]]]()
        return r[24], list(r), bytearray(bytes(mem[BASE_AT:]))

    def plot(self, mode, picture, mirrored, x, y, interrupt=None):
        """The game's own plotter up to its loop, the loop in both, and the rest in the original. False: it plots nothing there."""
        R = list(self.R)
        R[12] = R[12] - 2
        back = S('local.routine.objects')        # any place outside the plotter
        for q in (self.o, self.b):
            q[R[12] - BASE_AT], q[R[12] + 1 - BASE_AT] = back & 255, back >> 8
        R[0], R[3], R[4], R[5], R[24] = mode | (0x80 if mirrored else 0), picture, y + 76, x, S('local.routine.plot')
        pc, r, self.o = self.step(self.o, R, {S('local.plot.loop'), back})
        if pc == back:
            return False
        self.o = self.step(self.o, r, {0x8314})[2]      # not-address: the RET behind the plotter's pops
        pc, r, b = self.step(self.b, R, {S('local.plot.loop'), back})
        kind, f = self.model.plot(r, b)
        self.event('plot', r, b, bool(kind), f, interrupt)
        return True

    def event(self, kind, r, b, figure=False, f=(), interrupt=None):
        p = self.pair
        p.speed, p.interrupt = self.speed, interrupt
        g, after = p.event(kind, r, b, figure)
        if after is None:
            self.fail('%s: %s' % (kind, g[0]))
            raise Enough
        view = slice(VIEW - BASE_AT, VIEW - BASE_AT + VIEW_LEN)
        if figure:
            after[view] = b[view]
        for x in list(f) + g:
            self.fail('%s: %s' % (kind, x))
        self.b = after

    def copy(self, rows=24, wide=32, at=(0, 0), ink=7, interrupt=None):
        """The view, or a rectangle of it, to the screen; then the picture."""
        R = list(self.R)
        y, x = at
        R[0], R[24] = rows, S('local.copy.rows')
        d, h = BASE_AT | (y & 24) << 8 | (y & 7) << 5 | x, VIEW + 256 * y + x
        R[4], R[5], R[6], R[7] = d >> 8, d & 255, h >> 8, h & 255
        k = S('local.var.stride') - BASE_AT
        for q in (self.o, self.b):
            q[k:k + 2] = (0x100 - wide).to_bytes(2, 'little')
            n = 0x9D14 - BASE_AT                # not-address: operand: the jump into the row of LDIs
            q[n:n + 2] = (0x9D08 - 2 * wide).to_bytes(2, 'little')      # not-address: the end of that row
        self.o = self.step(self.o, R, {COPIED})[2]
        self.event('copy', R, self.b, interrupt=interrupt)

    def look(self, dark=False):
        np = _np()
        lay, orig = self.model.picture(self.off)
        got, want = layer(self.pair.nx), lay * 0 if dark else lay
        if (got != want).any():
            y, x = np.nonzero(got != want)
            self.fail('sprites differ: %d dots, x %d-%d y %d-%d' % (len(y), x.min(), x.max(), y.min(), y.max()))
        s = screen_of(self.b)
        s = np.where(orig > 0, orig - 1, s)
        if (s != screen_of(self.o)).any():
            self.fail('the original\'s screen is not the model\'s')

    def colour(self, kind, ink):
        """The two places round the colours of the view."""
        R = list(self.R)
        R[24] = S('local.room.' + kind)
        self.b[S('local.var.ink') - BASE_AT] = self.o[S('local.var.ink') - BASE_AT] = 0x40 | ink        # not-address: bright paper black
        if kind == 'lit':
            sp = R[12] - BASE_AT
            self.b[sp:sp + 4] = bytes((1, 2)) + S('local.routine.objects').to_bytes(2, 'little')
        self.event(kind, R, bytearray(self.b))

    def timed(self, what):
        o, n = self.pair.times
        if what == 'copy':
            o += self.pair.patch.syms['BYTECON'] * VIEW_LEN / (1 << self.speed)
        if abs(n - o) > LATE * 228 / (1 << self.speed):
            self.fail('%s: time %d T, the original\'s %d' % (what, n, o))


def unit_tests(patch, states, enough=None):
    """Every picture in both shifts, both ways round, at the view's edges; scenes of figures and of the room in front; the
    copy in many sizes and in four speeds; the dark; interrupts inside the hooks; each collected state again. -> Counter,
    failures end in '!'."""
    c = collections.Counter()

    def fail(name):
        def f(text):
            c['failed!'] += 1
            EXAMPLES.setdefault(name, text)
            if enough and c['failed!'] >= enough:
                raise Enough
        return f
    try:
        _unit_cases(patch, states, fail, c)
    except Enough:
        c['cut short: enough failures'] += 1
    return c


def _unit_cases(patch, states, fail, c):
    name = ['']
    base = next(s for s in states if s[0] == 'plot')
    case = Case(patch, base, lambda text: fail(name[0])(text))

    def begin(n, speed=0):
        name[0] = n
        c['cases'] += 1
        case.start(speed)
    for speed in range(4):
        begin('nothing to draw, speed %d' % speed, speed)
        case.plot(SCENERY, 82, 0, 56, 40)
        if speed < 2:                           # faster than that the way in and out is longer than the game's loop
            case.timed('plot')
        case.copy()
        if speed < 3:
            case.timed('copy')
        case.look()
        for n, plots in SCENES:
            begin('%s, speed %d' % (n, speed), speed)
            for p in plots:
                case.plot(*p)
            case.copy()
            case.look()
    begin('nothing to draw, a shifted picture')
    case.plot(SCENERY, 82, 0, 60, 40)
    case.timed('plot')
    begin('the figures go with the next pass')
    case.plot(OBJECT, 1, 0, 60, 40)
    case.copy()
    case.look()
    k = slice(S('local.var.kept') - BASE_AT, EMPTY - BASE_AT)
    clean = bytes(EMPTY - S('local.var.kept'))
    v = slice(VIEW - BASE_AT, VIEW - BASE_AT + VIEW_LEN)
    for q in (case.o, case.b):
        q[k] = clean
        q[v] = case.b[v]
    case.plot(OBJECT, 17, 0, 92, 40)
    case.copy()
    case.look()
    for q in (case.o, case.b):
        q[k] = clean
        q[v] = case.b[v]
    case.model.layers = []
    case.copy()
    case.look()
    begin('a copy without a pass')
    case.plot(OBJECT, 1, 0, 60, 40)
    case.copy()
    case.copy(5, 7, (3, 4))
    case.look()
    for rows, wide, at in ((1, 1, (0, 0)), (1, 32, (23, 0)), (24, 1, (0, 31)), (9, 5, (4, 6)), (10, 16, (7, 13)), (3, 17, (15, 15)), (2, 2, (7, 30))):
        begin('copy of %d x %d cells' % (rows, wide))
        case.plot(SCENERY, 82, 0, 60, 40)
        case.copy(rows, wide, at)
        case.look()
    begin('the dark')
    case.plot(OBJECT, 1, 0, 60, 40)
    case.copy()
    case.look()
    for kind, ink, dark in (('dark', 5, False), ('lit', 5, False), ('dark', 0, True), ('lit', 0, True)):
        case.colour(kind, ink)
        case.look(dark)
    case.copy()
    case.look(True)
    for kind, ink, dark in (('dark', 6, True), ('lit', 6, False)):
        case.colour(kind, ink)
        case.look(dark)
    for i in range(24):                         # an interrupt somewhere in each hook, at its own speed
        begin('an interrupt, %d' % i, i % 4)
        n = 7 + i * 131
        for q in (case.o, case.b):              # the game's handler plays from another bank: here one that only counts
            at = S('local.routine.interrupt') - BASE_AT
            q[at:at + len(HANDLER)] = HANDLER
        case.plot(OBJECT, 1, 0, 60, 40, n)
        case.plot(SCENERY, 82, 0, 64, 50, n)
        case.copy(interrupt=n * 9)
        case.look()
    ends = 0                                    # the steps of one plot: known after the first
    for i in range(150):                        # and at every step of the way in, and of the way out
        begin('an interrupt at the edge, %d' % i)
        for q in (case.o, case.b):
            at = S('local.routine.interrupt') - BASE_AT
            q[at:at + len(HANDLER)] = HANDLER
        case.plot(SCENERY, 88, 0, 64, 50, i if i < 75 else ends - 150 + i)
        if not i:
            ends = case.pair.steps
    for i in range(12):
        begin('the ROM\'s interrupt in a copy before play, %d' % i, i % 4)
        case.R[27] = 1
        case.copy(interrupt=11 + i * 1100)
        case.R[27] = 2
        case.look()
    for kind in KINDS:
        for p in PICTURES[kind]:
            for shift in (0, 4):                # the plotter moves by half bytes only
                for m in (0, 1):
                    begin('picture %d (%s), shift %d%s' % (p, kind, shift, ', mirrored' if m else ''))
                    if case.plot(OBJECT, p, m, 96 + shift, 60):
                        case.copy(12, 12, (6, 8))
                        case.look()
    for i, (kind, R, ram, nx, model) in enumerate(states):
        name[0] = 'collected state %d (%s)' % (i, kind)
        c['cases'] += 1
        case.pair.nx.load(nx)
        case.speed, case.model = 0, model.copy()
        k, f = case.model.plot(R, ram) if kind == 'plot' else (0, ())
        case.event(kind, list(R), bytearray(ram), bool(k), f)


# ---- planted faults ------------------------------------------------------------------------------------------------------

NOP3, NOP4 = b'\0\0\0', b'\0\0\0\0'
NEGATIVES = (       # rule -> {label or (label, offset): bytes} written over the hooks
    ('a figure is not taken into the list', {'neg_fig': NOP3}),
    ('the last pass\'s figures stay', {'neg_fresh': b'\xc9'}),
    ('figures stay when none is kept', {'neg_empty': NOP3}),
    ('no rim where the figure ends below', {'neg_rim': NOP3}),
    ('the ball is not filled', {'neg_ball': NOP3}),
    ('no upper half of the copy', {'neg_half': NOP3}),
    ('the new sprites never come', {'neg_flip': NOP3}),
    ('no outline beside a figure on the byte grid', {'neg_sides': NOP3}),
    ('the old sprites stay', {'neg_off': NOP4}),
    ('sprites a row too high', {'neg_y': b'\x3d\xed\x92\x36'}),
    ('figures come back in the dark', {'neg_dark': b'\xcd'}),
    ('figures stay in the dark', {'neg_darkoff': NOP3}),
    ('no figures after the dark', {'neg_lit': NOP3}),
    ('R is wrong behind the plotter', {('neg_r', 1): b'\0'}),
    ('R is wrong behind the copy', {('neg_rc', 1): b'\0'}),
    ('R is wrong at the dark', {('neg_rd', 1): b'\0'}),
    ('R is wrong at the light', {('neg_rl', 1): b'\0'}),
    ('the plotter\'s time runs too fast', {'ptimes': bytes(34)}),
    ('the plotter\'s time runs too slow', {'ptimes': b'\0\x04' * 17}),
    ('the planes\' page is not put back after an interrupt', {'neg_irq': NOP4}),
    ('the hooks\' page is not put back at the edge', {'neg_edge': NOP4}),
    ('the ROM\'s interrupt finds no ROM', {'h_rst': NOP4}),
    ('nothing in front cuts a figure', {'neg_cut': b'\x7e'}),
    ('a shifted picture\'s time runs too slow', {'ltimes': b'\0\x04' * 17}),
    ('the copy\'s time runs too fast', {'ctimes': bytes(66)}),
    ('the copy\'s time runs too slow', {('ctimes', 64): b'\0\x20'}),
)


def negative_patches(patch=None):
    return [(name, Patch(poke=rule)) for name, rule in NEGATIVES]


# ---- auto ----------------------------------------------------------------------------------------------------------------

VIS_METHOD = ('at every copy of the view, the original\'s whole screen against the build\'s with the model\'s figures on it, dot for dot, and the '
              'sprites against the model; cells checked = the colour cells under the sprite figures')
VIS_ZERO = 'the game colours no cell for a figure: a figure\'s dots are ink of the room\'s colour'
NEG_WINDOW = 1500               # frames: enough of play to collect the unit cases' states and to fail a broken build no case catches


def applied(patch, z80):
    from . import z80tonex as zt
    patch.apply(zt.Z80Snapshot(z80))
    return patch


def auto(a, z80, name, out, say):
    from . import figoutline
    say('Game      : %s' % name)
    say('Engine    : %s (diver, creatures and things -> sprites over the game\'s own clean rooms)' % GAME)
    ok, files = build(z80, out, name, say)
    say('Colours   : diver dark white, a fixed colour for each other kind; insides and outlines black')
    with open(files['sprites'], 'rb') as f, open(files['nooutline'], 'rb') as g, open(files['seethrough'], 'rb') as h:
        done, bare, seen = f.read(), g.read(), h.read()
    same = dress_figures(done, {'*': {'outline': 0}}) == bare and dress_figures(done, {'ball': {'outline': 0, 'inside': 0}}) == seen
    ok = ok and same
    say('Options   : outline and the ball\'s inside taken off the finished build as paint, no assembling: %s' % ('the same files' if same else 'OTHER FILES'))
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        base = {k: os.path.basename(v) for k, v in files.items()}
        json.dump({'default': base['sprites'], 'plain': base['plain'],
                   'toggles': dict(figoutline.toggle(base['nooutline']), **seethrough.toggle(base['seethrough']))}, f, indent=1)
    patch = applied(Patch(), z80)
    outcomes = {}
    quick = getattr(a, 'quick', None)
    for r in list(a.rzx or []):
        EXAMPLES.clear()
        c, ex, states = verify(patch, r, stop=quick, collect=40, every=EVERY)
        short = quick is not None and quick < NEG_WINDOW
        if short:
            states = verify(patch, r, stop=NEG_WINDOW, collect=40)[2]
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        ok = ok and not fails and (c['screens compared'] > 0 or short)
        say('Verify    : %s  %d frames; %d copies compared (screen, sprite layer), %d hooked places run (registers, memory, time), %d whole '
            'memories; %d figure dots; most figures %d, sprites %d -> %s' % (
                os.path.basename(str(r)), c['frames'], c['screens compared'], c['places run'], c['memories compared'], c['figure dots compared'],
                c['most figures'], c['most sprites'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:200]))
        say('            figures %s; time of the hooks %.3f of the original' % (
            ', '.join('%s %d' % (k, c['figure ' + k]) for k in KINDS), c['time of the hooks, thousandths of the original'] / 1000))
        vc = visiblecheck.report(runchecks.RUN, VIS_METHOD, c['visible cells checked'], 0, 0, VIS_ZERO)
        ok = ok and vc.get('status') != 'fail'
        say('Visible   : cells checked %d; still a figure colour 0; original 0 (%s)' % (c['visible cells checked'], VIS_ZERO))
        for label, p in (('default', patch), ('no outlines', applied(Patch(outline=False), z80)), ('see-through', applied(Patch(solid=False), z80))):
            u = unit_tests(p, states)
            uf = {k: v for k, v in u.items() if k.endswith('!')}
            ok = ok and not uf and u['cases'] > 0
            say('Unit      : %s: %d cases (every picture, scenes, copies, the dark, interrupts; collected states) -> %s' % (
                label, u['cases'], 'PASS' if not uf else 'FAIL %s' % uf))
            for k, v in list(EXAMPLES.items())[:6] if uf else ():
                say('            %s: %s' % (k, v))
        for n, p in negative_patches():
            applied(p, z80)
            u = unit_tests(p, states, enough=3)
            k, got = sum(v for kk, v in u.items() if kk.endswith('!')), 'unit cases'
            if not k:
                nc = verify(p, r, stop=NEG_WINDOW)[0]
                k, got = sum(v for kk, v in nc.items() if kk.endswith('!')), 'replay'
            outcomes[n] = outcomes.get(n) or bool(k)
            say('Negative  : %s: %d failures (%s) -> %s' % (n, k, got, 'caught' if k else 'MISSED'))
    if a.rzx:
        runchecks.negatives(runchecks.RUN, outcomes)
    else:
        say('Verify    : no recording: build only (a rebuild; the verify recipe replays the recording)')
    ok = ok and all(outcomes.values())
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
