"""RoboCop 2 (Ocean 1990, 128K): every figure of the platform stages as hardware sprites over the game's own clean scenery.
Design: games/robocop_2.md. The hooks: asm/robocop_2_hooks.asm (the game's drawer on a spare page, its 22 records as sprites)."""
import collections
import hashlib
import json
import os

from . import enginekit, hooklib, hwaddr, runchecks, scenerypaint, sitetable, tailplace, visiblecheck

GAME = 'robocop_2'
T = sitetable.load(GAME)
S = T.site

PAGE = 0x2000                   # not-address: a Next memory page
BASE_AT = 0x4000                # not-address: where the 48K of game memory begins
ALT_PAGE = 24                   # not-address: Next page of alt ROM image 1
HOOK_PAGE, META_PAGE, SPARE_PAGE = 26, 27, 28       # not-address: the asm's PG_HOOK, PG_META, PG_SPARE
CUR_PAGE, FULL_PAGE, LIB_PAGE, LIB_PAGES = 30, 32, 34, 5          # not-address: PG_CUR, PG_FULL (2 each), PG_LIB
KIND_TABLE, LISTS, SLOT_TABLE = 0x0400, 0x0500, 0x1C00            # not-address: places in the META page (the asm's KINDS, SLOTS)
LISTS_END = 0x1800              # not-address: the covers' patterns begin (the asm's COVER)
LEG_INDEX = 256                 # the legs' lists, 16 a kind, behind the game's 256 pictures
FIG_SLOTS, NCOVER = 56, 120     # patterns a half has for figures; the first sprite of the covers
TAIL, TAIL_ROOM = S('local.spare.bytes'), 88        # filler bytes of the game nothing reads or writes over the whole recording
HOOKS = (('local.draw.play', 'e_draw', 0xCD), ('local.draw.start', 'e_draw', 0xCD), ('local.draw.door', 'e_draw', 0xCD),
         ('local.copy', 'e_copy', 0xCD), ('local.melt.loop', 'e_melt', 0xC3), ('local.doorline.a', 'e_line', 0xCD),
         ('local.doorline.b', 'e_line', 0xCD), ('local.door.out', 'e_out', 0xCD), ('local.door.in', 'e_in', 0xCD))     # not-address: CALL and JP


def _np():
    import numpy
    return numpy


def load_profile():
    return enginekit.load_profile(GAME)


def is_robocop_2(snap):
    """The unpatched game's bytes at every named site, in a SkoolKit snapshot or a z80tonex one."""
    if getattr(snap, 'machine', None) is None and hasattr(snap, 'banks'):
        from types import SimpleNamespace
        if not getattr(snap, 'is128', False):
            return False
        snap = SimpleNamespace(machine='128K', memory=bytes(hwaddr.BANK_SIZE) + bytes(snap.banks[5])
                               + bytes(snap.banks[2]) + bytes(snap.banks[0]), banks=snap.banks)
    return T.accepts(snap)


# ---- the pictures ----------------------------------------------------------------------------------------------------------
# The game's table (bank 4, 0xC000): 4 bytes a picture: address, lines, bytes a line and in bit 7 the side it looks to. Lines from
# the bottom up, each byte as mask (a set bit keeps the scenery) and ink. Figures up to 0x37 lie in bank 1, the others in bank 4.

KINDS = ('robocop', 'gunman', 'punk', 'croucher', 'machine_gunner', 'sniper', 'rocket_man', 'small_robot', 'big_robot', 'bullet',
         'mine', 'missile', 'item', 'explosion')                                    # the number = the palette row
LEGS = 14                       # they belong to the body in the record before them
OF_PICTURE = ((0, 23, 0), (24, 55, 8), (56, 71, LEGS), (72, 87, 7), (88, 91, 9), (92, 95, 1), (96, 99, 2), (100, 103, 3), (104, 104, 1),
              (105, 105, 2), (106, 106, 3), (108, 111, 4), (112, 115, 5), (116, 119, 6), (120, 120, 4), (121, 121, 5), (122, 122, 6),
              (124, 131, 7), (132, 135, 10), (136, 147, 11), (148, 191, 12), (192, 195, 11), (196, 198, 13))
KIND_OF = {b: k for a, z, k in OF_PICTURE for b in range(a, z + 1)}
WITH_LEGS = (1, 2, 3, 4, 5, 6)                  # kinds whose legs are pictures 56-71
SECOND = frozenset((*range(8), 13, 14, 15, 17, *range(20, 24), *range(40, 56), *range(56, 72), *range(72, 88)))
#   the lower halves of two-part figures: their outline goes behind the upper half, so it needs tiles of its own
COLOURS_OF = {'robocop': 15, 'gunman': 10, 'punk': 11, 'croucher': 10, 'machine_gunner': 11, 'sniper': 10, 'rocket_man': 10,
              'small_robot': 10, 'big_robot': 11, 'bullet': 15, 'mine': 11, 'missile': 10, 'item': 15, 'explosion': 10}      # the computer's own 16 colours; bright ones only: its screen shows no dark red or magenta
INSIDE_OF = {'bullet': 15}      # a shot is black but for one dot: white inside its black edge; every other inside stays black
MIRROR = bytes(int('{:08b}'.format(i)[::-1], 2) for i in range(256))


def picture(banks, p):
    """Picture p -> (ink, inside) as h x w dots (0/1), top line first, and its side bit; None: an empty entry."""
    np = _np()
    b4 = banks[4]
    at, h, w = b4[4 * p] | b4[4 * p + 1] << 8, b4[4 * p + 2], b4[4 * p + 3]
    side, w = w & 0x80, w & 0x7F
    if p not in KIND_OF:
        return None
    a = at & (hwaddr.BANK_SIZE - 1)
    d = np.frombuffer(bytes(banks[1 if p < 0x38 else 4][a:a + 2 * w * h]), np.uint8).reshape(h, w, 2)[::-1]
    ink = np.unpackbits(d[:, :, 1], axis=1)
    return ink, (np.unpackbits(d[:, :, 0], axis=1) == 0) & (ink == 0), side


def half(p):
    """1: an upper half (its lower side is a joint), -1: a lower half (its upper side is), 0: a figure of one picture."""
    return -1 if p in SECOND else 1 if KIND_OF[p] < KINDS.index('bullet') else 0


def beside(b):
    """Dots above, below, left or right of a dot of b."""
    n = _np().zeros_like(b)
    n[1:] |= b[:-1]
    n[:-1] |= b[1:]
    n[:, 1:] |= b[:, :-1]
    n[:, :-1] |= b[:, 1:]
    return n


def parts(ink, inside, joint=0):
    """-> (h + 2) x (w + 2) dots: 0 nothing, 1 body, 2 inside, 3 outline beside a dot of the body where the figure is not solid,
    4 outline of the game's own: a black dot of the mask with nothing above, below, left or right of it. joint: half()."""
    np = _np()
    e = np.pad(np.where(ink == 1, 1, np.where(inside, 2, 0)).astype(np.uint8), 1)
    out = e == 0
    if joint:
        out[-1 if joint > 0 else 0] = False         # the other half goes on there
    edge = (e == 2) & beside(out)
    e[(e == 0) & beside(e == 1)] = 3
    e[edge] = 4
    return e


def cut(e):
    """Dots with a margin of 1 -> [(x, y, 16 x 16 dots)] that hold them all, x and y from the picture's own corner, x even."""
    np = _np()
    if not e.any():
        return []
    h, w = e.shape
    big = np.zeros((h + 32, w + 48), np.uint8)
    big[16:16 + h, 16:16 + w] = e                   # dot (0, 0) of the picture: (17, 17)
    lines = np.nonzero(big.any(1))[0]
    best = None
    for top in range(lines[0] - 15, lines[0] + 1):
        out = []
        for y in range(top, lines[-1] + 1, 16):
            band = big[y:y + 16]
            cols = np.nonzero(band.any(0))[0]
            if not len(cols):
                continue
            rows = []
            for left in range(cols[0] - 15, cols[0] + 1):
                if (left - 17) % 2 == 0:
                    rows.append([(x - 17, y - 17, x) for x in range(left, cols[-1] + 1, 16) if band[:, x:x + 16].any()])
            out += [(a, b, big[b + 17:b + 33, x:x + 16]) for a, b, x in min(rows, key=len)]
        if best is None or len(out) < len(best):
            best = out
    return [(x, y, np.pad(t, ((0, 16 - t.shape[0]), (0, 16 - t.shape[1])))) for x, y, t in best]


def library(banks, roles=None):
    """-> (the lists' page, the tiles' bytes, {picture index: (kind, w, h, side, [behind], [front])}). roles: {kind number:
    (body, inside, outline)} palette entries, 0 = not drawn."""
    np = _np()
    page, tiles, seen, looks = bytearray(PAGE), [], {}, {}
    page[KIND_TABLE:LISTS] = bytes(KIND_OF.get(b, 0) for b in range(256))
    page[SLOT_TABLE:] = b'\xff' * (PAGE - SLOT_TABLE)
    at = LISTS
    want = [(p, p, k) for p, k in sorted(KIND_OF.items())]
    want += [(LEG_INDEX + 16 * (k - 1) + i, 56 + i, k) for k in WITH_LEGS for i in range(16)]

    def tile(kind, t):
        lut = np.array([(0,) + tuple((roles or {}).get(kind, (1, 2, 3)))], np.uint8)[0][[0, 1, 2, 3, 3]]
        key = (kind, t.tobytes())
        if key not in seen:
            seen[key] = len(tiles)
            v = lut[t]
            tiles.append((v[:, ::2] << 4 | v[:, 1::2]).astype(np.uint8).tobytes())
        return seen[key]
    for index, p, kind in want:
        ink, inside, side = picture(banks, p)
        e = parts(ink, inside, half(p))
        if kind == LEGS:                                # only its size: the list is that of its kind
            back, front = [], []
        elif p in SECOND:
            back, front = cut(np.where(e == 3, 3, 0)), cut(np.where(e == 3, 0, e))
        else:
            back, front = [], cut(e)
        h, w = ink.shape
        rec = bytearray((w, h, side))
        named = []
        for group in (back, front):
            rec.append(len(group))
            named.append([(x, y, tile(kind, t)) for x, y, t in group])
            for x, y, n in named[-1]:
                rec += bytes((x & 255, y & 255, n & 255, n >> 8))
        page[2 * index:2 * index + 2] = at.to_bytes(2, 'little')
        page[at:at + len(rec)] = rec
        at += len(rec)
        looks[index] = (kind, w, h, side, *named)
    if at > LISTS_END or len(tiles) > 64 * LIB_PAGES:
        raise ValueError('too many tiles or lists: %d, %d bytes' % (len(tiles), at - LISTS))
    return bytes(page), b''.join(tiles), looks


# ---- the build -------------------------------------------------------------------------------------------------------------

ROLES = (1, 2, 3)               # body, inside, outline in every kind's palette row; 4-15 are free for painting
COVER_ROW = 15                  # the palette row of the sign and the energy box: the computer's 16 colours, 8 = black
BOX_MASK, BOX_LINES, BOX_WORDS = 0xFE2A, 14, 6                    # not-address: its mask words in bank 0, bottom line first
LEVEL = (0, 6, 7)               # a colour gun of the Next's palette: off, on, bright


def rgb9(c):
    """The computer's colour 0-15 as the Next's two palette bytes."""
    v = [LEVEL[(2 if c & 8 else 1) if c >> s & 1 else 0] for s in (1, 2, 0)]        # red, green, blue
    return bytes((v[0] << 5 | v[1] << 2 | v[2] >> 1, v[2] & 1))


def palette():
    """256 x 2 bytes: a row of 16 a kind; body in the kind's colour, inside (INSIDE_OF) and outline black, the rest free: the 12 colours below."""
    free = (7, 1, 2, 3, 4, 5, 6, 9, 10, 12, 13, 14)
    out = b''
    for row in range(16):
        cols = [0] * 16
        if row < len(KINDS):
            cols[ROLES[0]] = COLOURS_OF[KINDS[row]]
            cols[ROLES[1]] = INSIDE_OF.get(KINDS[row], 0)
            cols[4:16] = free
        elif row == COVER_ROW:
            cols = [0, *range(1, 8), 0, *range(9, 16)]
        out += b''.join(rgb9(c) for c in cols)
    return out


class Patch:
    name = 'RoboCop 2 figures -> hardware sprites (stubs in filler bytes, the game\'s drawer on a spare page)'
    uses_printer_buffer = False
    keep_printer_buffer = True
    hook_page_data = b''
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin, outside game memory
    tail_addr = TAIL

    def __init__(self, prof=None, outline=True, poke=None):
        """poke: {label or (label, offset): bytes} for a broken build."""
        from .build import rom48
        self.prof = prof or load_profile()
        self.outline = outline
        h = self.prof['hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        code, stub = bytearray.fromhex(h['code']), bytearray.fromhex(h['stub'])
        for k, v in (poke or {}).items():
            at = y[k] if isinstance(k, str) else y[k[0]] + k[1]
            to, org = (stub, y['STUBS']) if at >= BASE_AT else (code, y['code'])
            to[at - org:at - org + len(v)] = v
        self.page = bytes(rom48()[PAGE:hwaddr.BANK_SIZE])       # alt ROM: Sinclair's own, its spare bytes hold the start-up registers
        plain = tailplace.PlainAltrom
        self.slot1, self.altrom = (ALT_PAGE, plain.ORG), (plain.ORG, plain.ORG + 20)
        setup = bytearray.fromhex(h['setup'])
        setup[y['pal'] - y['setup']:y['pal'] - y['setup'] + 512] = palette()
        self.stub_extra = bytes(setup)
        self.code = bytes(code)
        self.sites = [(S(name), T.expected(name), bytes((op,)) + y[sym].to_bytes(2, 'little')) for name, sym, op in HOOKS]
        self.sites.append((y['STUBS'], T.expected('local.spare.bytes')[y['STUBS'] - TAIL:][:len(stub)], bytes(stub)))
        self.extra_banks, self.pages = {}, {}

    def apply(self, snap):
        if not is_robocop_2(snap):
            raise ValueError('Not the supported RoboCop 2 snapshot')
        n = hwaddr.BANK_SIZE
        banks = {b: bytes(snap.banks[b]) for b in range(8)}
        ram = bytearray(banks[5] + banks[2] + banks[0])
        spare = bytes(banks[2][:PAGE])          # with the game's own bytes: no hook lies in it but the doors' two, which the drawer never runs
        for a, old, new in self.sites:
            if bytes(ram[a - n:a - n + len(old)]) != old:
                raise ValueError('unexpected code at %04X' % a)
            ram[a - n:a - n + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:n]), bytes(ram[n:2 * n]), bytes(ram[2 * n:])
        self.fill(banks, spare)
        self.extra_banks = {ALT_PAGE // 2: self.page + bytes(PAGE)}
        for b in range(HOOK_PAGE // 2, (LIB_PAGE + LIB_PAGES + 1) // 2):
            self.extra_banks[b] = b''.join(bytes(self.pages.get(2 * b + i, bytes(PAGE))) for i in (0, 1))

    def fill(self, banks, spare):
        """The pages behind the hooks: code and variables, lists, spare page, tiles."""
        y, hook = self.syms, bytearray(PAGE)
        hook[:len(self.code)] = self.code
        for lst, half in ((y['LIST0'], 0), (y['LIST1'], 1)):
            hook[lst - PAGE:lst - PAGE + 640] = bytes((0, 0, 0, 0x40, 0)) * 128      # not-address: attributes: off, five bytes each
            for i in range(8):                              # the covers: sign x 5, energy box x 3
                x, p = 32 + (24 + 16 * i if i < 5 else 176 + 16 * (i - 5)), 64 * half + FIG_SLOTS + i
                at = lst - PAGE + 5 * (NCOVER + i)
                hook[at:at + 5] = bytes((x, 32 + 4, COVER_ROW << 4, 0x40 | p >> 1, 0x80 | (p & 1) << 6))      # not-address: attribute bits
        at = BOX_MASK - 0xC000                              # not-address: bank 0's place
        for r in range(BOX_LINES):                          # line 18 first
            for w in range(BOX_WORDS):
                hook[y['opaque'] - PAGE + 32 * (5 + w // 2) + 2 * (14 - r) + (w & 1)] = banks[0][at + 2 * (BOX_WORDS * r + w)] ^ 0xFF
        meta, tiles, self.looks = library(banks, None if self.outline else {k: ROLES[:2] + (0,) for k in range(len(KINDS))})
        self.pages = {HOOK_PAGE: bytes(hook), META_PAGE: meta, SPARE_PAGE: spare}
        for i in range(LIB_PAGES):
            self.pages[LIB_PAGE + i] = tiles[PAGE * i:PAGE * (i + 1)].ljust(PAGE, b'\0')


class PlainPatch(tailplace.PlainAltrom):
    """The conversion alone, its start-up tail at the same place as the sprite build's."""
    tail_addr = TAIL

    def __init__(self):
        tailplace.PlainAltrom.__init__(self, keep_printer_buffer=True)


def build(z80, out, name, say=print):
    """Plain, sprite and outline-off builds, each boot-checked. -> (ok, {key: path})."""
    from . import z80tonex as zt
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    ok, files = True, {}
    for key, suffix, p in (('plain', '', PlainPatch()), ('sprites', '_sprites', Patch()), ('nooutline', '_nooutline', Patch(outline=False))):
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


# ---- the verifier ----------------------------------------------------------------------------------------------------------
# Differential: at every hooked place (and where the sign and the energy box are drawn) the original and the patched code run from
# one state to the same join; registers and memory must be the same. The build's buffer, screen and the drawer's operands on the
# game's own page are the build's own and are carried from event to event. Picture: the model takes the figures from the 22 records
# as the drawer finds them, never from the hooks' lists; the original's own view must be the clean one with them on it, and the
# build's sprite layer must be the model's, dot for dot, after every copy, every line of a door and in the middle of a melt.

DRAWS = {S('local.draw.play'): 'play', S('local.draw.start'): 'start', S('local.draw.door'): 'door'}
KINDPC = {**{a: 'draw' for a in DRAWS}, S('local.copy'): 'copy', S('local.melt.loop'): 'melt', S('local.doorline.a'): 'line',
          S('local.doorline.b'): 'line', S('local.door.out'): 'out', S('local.door.in'): 'in', S('local.sign.draw'): 'front',
          S('local.box.draw'): 'front', 0xB542: 'scenery'}          # not-address: CALL 0x9227 in the main loop
SCENERY_END = S('local.draw.play')
MAIN, CLEAR = 0xB541, 0x9CDA                                # not-address: the main loop's first byte; the routine that empties the buffer
PCS = sorted(set(KINDPC) | {MAIN, CLEAR})
FRONT_HALVES = {2: 3, 4: 5, 6: 7, 20: 21}                   # records of one figure in two halves
STACK_MAX = 48                  # bytes of stack a hook may use below the game's SP
T_LINE, LINES, TOP = 228, 311, 63       # T a line, lines a frame, lines from the interrupt to the view
DRAW_SLACK = 2000               # not-address: T: the hook ends with the original's drawer; the shortest wait at the HALT behind it is under 5,000
DRAW_LEAST = 8000               # not-address: T: a drawer with next to nothing to draw (3,068 T, frame 11,781) leaves the longest waits behind it
# line after the interrupt: T of the game's copier, contention counted
COPY_T = (
    (0, 57000), (53, 56968), (60, 56806), (69, 56676), (77, 56479), (85, 56229), (94, 56176),        # not-address: line and T
    (96, 55960), (106, 55731), (110, 55755), (116, 55631), (122, 55507), (127, 55354), (135, 55283),        # not-address: line and T
    (143, 55106), (151, 55054), (162, 55112), (168, 55019), (175, 55183), (182, 55071), (189, 55046),        # not-address: line and T
    (193, 55446), (210, 55900),        # not-address: line and T
)
MELT_T = {0xFF00: 5587700, 0x1600: 5131044, 0x1D02: 5347600}         # not-address: IY; T of the melt, contention counted
SLOWEST, FASTEST = 1.02, 0.98   # a pass against those
WIN = (slice(0, 128), slice(16, 232))
BUF = S('local.var.buffer')
HALT = S('local.draw.play') + 4
CMP = hooklib.CMP_R                                         # every register and R
UPLOAD_SHOWN = 'upload into a shown pattern!'


def _view(at):
    """Index of byte (line, column) of the view, 128 x 32, from the address of its first byte: buffer or screen."""
    np = _np()
    y, x = np.arange(128)[:, None], np.arange(32)[None]
    if at == BUF:
        return BUF + ((y & 15) << 8) + ((y & 0x70) << 1) + x
    return hwaddr.SCREEN + ((y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2) + x       # not-address: screen address bits


BUF_AT = SCR_AT = None


def _maps():
    global BUF_AT, SCR_AT
    if BUF_AT is None:
        BUF_AT, SCR_AT = _view(BUF), _view(hwaddr.SCREEN)
    return BUF_AT, SCR_AT


def places():
    """The melt's 8,192 pieces in their order: (line, column, 1: the right half of the byte)."""
    v, out = 0, []
    for _ in range(PAGE):
        v = (v + 1) * 1365 * 1365 & 0x1FFF       # not-address: twice five steps of four times and one more
        a = v >> 1
        out.append(((a >> 8) & 15 | (a & 0xE0) >> 1, a & 31, 1 - (v & 1)))
    return out


class Next(hooklib.NextModel):
    """hooklib's Next with the memory slots and the 128K paging the hooks and the drawer use, and the sprites' clip window."""

    HOME = {0: 0xFF, 1: 0xFF, 3: 11, 4: 4}      # not-address: slot: page, as the game has them

    def __init__(self, sim, patch, **k):
        self.pages = {n: bytearray(v) for n, v in patch.pages.items()}
        for n in (CUR_PAGE, CUR_PAGE + 1, FULL_PAGE, FULL_PAGE + 1):
            self.pages[n] = bytearray(PAGE)
        self.slots, self.kept = dict(self.HOME), {}
        self.halves, self.sound, self.early = None, [], 0
        self.clipwin, self.cliprow = [16, 231, 0, 127], []
        self.banks, self.top = {}, 0
        hooklib.NextModel.__init__(self, sim, **k)

    def fresh(self, flat, banks, line):
        self.sim.memory[:] = flat
        self.slots, self.kept = dict(self.HOME), {}
        self.banks, self.top = banks, 0
        self.sound, self.early = [], 0
        self.events.clear()
        self.real, self.t_last = float(line * T_LINE), self.R[25]

    def slot_to(self, s, v):
        old = self.slots[s]
        if old == v:
            return
        at, mem = s * PAGE, self.sim.memory
        if v != 0xFF and v in self.slots.values():
            raise ValueError('page %d in two slots' % v)
        if old in self.pages:
            self.pages[old][:] = mem[at:at + PAGE]
        else:
            self.kept[(s, old)] = mem[at:at + PAGE]
        mem[at:at + PAGE] = self.pages[v] if v in self.pages else self.kept.pop((s, v))
        self.slots[s] = v

    def nextreg(self, reg, v):
        hooklib.NextModel.nextreg(self, reg, v)
        if reg == 0x1C and v & 2:               # not-address: the index of the sprites' clip register to 0
            self.cliprow = []
        elif reg == 0x19:                       # not-address: the sprites' clip register: x1, x2, y1, y2
            self.cliprow.append(v)
            if len(self.cliprow) == 4:
                self.clipwin, self.cliprow = self.cliprow, []
        elif 0x50 <= reg <= 0x54:               # not-address: NextReg numbers
            self.slot_to(reg - 0x50, v)         # not-address: NextReg number

    def write_port(self, regs, port, value, *x):
        if port & 1 == 0:
            self.sound.append((self.now(), value & 0x18))           # not-address: speaker and MIC bits
        elif not port & 0x8002:                 # not-address: the 128K's paging port
            page_in(self, value)
            for s in (0, 1):                    # the machine puts the ROM back into both
                self.slot_to(s, 0xFF)
        elif port & 255 == 0x5B:                # not-address: sprite patterns
            if self.halves is None:
                self.halves = self.shown_halves()
            if self.pidx >> 7 in self.halves:
                at = self.line()
                if at < 127 or at > LINES - 8:
                    self.early += 1
            self.pattern[self.pidx] = value
            self.pidx = (self.pidx + 1) & 0x3FFF        # not-address: the size of the pattern memory
        else:
            hooklib.NextModel.write_port(self, regs, port, value, *x)

    def _attr(self, n, k, v):
        self.halves = None
        self.attrs[n][k] = v
        self._shown = None

    def save(self):
        return dict(pages={k: bytes(v) for k, v in self.pages.items() if k not in range(LIB_PAGE, LIB_PAGE + LIB_PAGES)},
                    attrs=[list(a) for a in self.attrs], pattern=bytes(self.pattern), nr=dict(self.nr))

    def load(self, other):
        for k, v in other['pages'].items():
            self.pages[k][:] = v
        self.attrs[:] = [list(a) for a in other['attrs']]
        self.pattern[:] = other['pattern']
        self.nr, self.halves, self._shown = dict(other['nr']), None, None


def page_in(m, value):
    """The bank of a write to the 128K's paging port into the top slot."""
    b = value & 7
    if b != m.top:
        m.banks[m.top][:] = m.sim.memory[0xC000:]           # not-address: the paged bank's place
        m.sim.memory[0xC000:] = m.banks[b]                  # not-address: the paged bank's place
        m.top = b


class Old:
    """The original's machine: the paging port and the speaker."""

    def __init__(self, sim):
        self.sim, self.sound = sim, []
        self.banks, self.top = {}, 0
        sim.set_tracer(self)

    def read_port(self, regs, port):
        return 0xFF

    def write_port(self, regs, port, value, *x):
        if port & 1 == 0:
            self.sound.append((self.sim.registers[25], value & 0x18))       # not-address: speaker and MIC bits
        elif not port & 0x8002:                 # not-address: the 128K's paging port
            page_in(self, value)


class Pair:
    """The two machines of the differential test, and what is the build's own: its buffer, its view on the screen, operands."""

    def __init__(self, patch, speed=0):
        from .build import rom48
        from .sk import _rw_simulator
        Sim = _rw_simulator()
        rom = bytes(rom48())
        self.patch, self.rom_o, self.rom_p = patch, rom, rom[:PAGE] + patch.page
        self.so = Sim(bytearray(0x10000), {}, config={'int_active': 0})     # not-address: 64K; no interrupt falls into an event
        self.sp_ = Sim(bytearray(0x10000), {}, config={'int_active': 0})    # not-address: 64K
        self.old = Old(self.so)
        self.nx = Next(self.sp_, patch, speed=speed, t_line=T_LINE, lines=LINES)
        self.buffer = self.view = None          # 128 x 32 bytes; None: the original's
        self.operands = {}
        self.depth = 0
        self.t = (0, 0.0)

    def run(self, sim, exits, limit=30000000, watch=None):     # not-address: instruction budget
        R, ops, mem = sim.registers, sim.opcodes, sim.memory
        sp = low = R[12]
        own = range(PAGE, BASE_AT + 1)
        for _ in range(limit):
            pc = R[24]
            if watch and pc in watch:
                watch[pc]()
            ops[mem[pc]]()
            s = R[12]
            if s < low and s not in own:
                low = s
            if R[24] in exits and s >= sp + exits[R[24]]:
                return sp - low
        return None

    def event(self, kind, R, ram, banks, line=100, speed=None, watch=None):
        """One place from one state (ram: the original's 48K, bank 0 on top). -> (faults, the original's 48K after)."""
        np = _np()
        ba, sa = _maps()
        f, pc = [], R[24]
        if kind in ('out', 'in'):
            exits = {S('local.wipe'): -2}
        elif kind in ('front', 'melt'):         # to the caller
            sp = R[12] - BASE_AT
            exits = {ram[sp] | ram[sp + 1] << 8: 2}
        elif kind == 'scenery':
            exits = {SCENERY_END: 0}
        else:
            exits = {pc + 3: 0}
        flat, pat = bytearray(self.rom_o) + ram, bytearray(self.rom_p) + ram
        for a, old, new in self.patch.sites:
            pat[a:a + len(new)] = new
        for a, v in self.operands.items():
            pat[a] = v
        view = np.frombuffer(pat, np.uint8)
        if self.buffer is not None:
            view[ba] = self.buffer
        if self.view is not None:
            view[sa[:, 2:29]] = self.view[:, 2:29]      # the rest is no figure's
        del view
        nx, old = self.nx, self.old
        nx.fresh(pat, {b: bytearray(v) for b, v in banks.items()}, line)
        old.banks, old.top, old.sound = {b: bytearray(v) for b, v in banks.items()}, 0, []
        if speed is not None:
            nx.nr[7] = speed
        was = nx.nr[7] & 3
        so, sm = self.so, self.sp_
        so.memory[:] = flat
        so.registers[:] = R
        sm.registers[:] = R
        nx.t_last = sm.registers[25]
        t0, n0 = R[25], nx.now()
        try:
            depth = self.run(sm, exits, watch=watch)
        except Exception as e:                  # a model failure is a failure of the case
            return ['patched code raised %s %s at %04X' % (type(e).__name__, str(e)[:80], sm.registers[24])], None
        if depth is None:
            return ['patched code did not come back (PC %04X)' % sm.registers[24]], None
        own = self.run(so, exits)
        if own is None:
            return ['original did not reach the join'], None
        self.t = so.registers[25] - t0, nx.now() - n0
        self.start, ro, rp = n0, so.registers, sm.registers
        om, pm = np.frombuffer(bytes(so.memory), np.uint8), np.frombuffer(bytes(sm.memory), np.uint8)
        diff = [i for i in CMP if ro[i] != rp[i]]
        if kind == 'copy' and diff:             # the copier leaves the last bytes it moved: the build's are the clean picture's
            last = pm[S('local.var.lastline'):][:14]
            if [rp[i] for i in (17, 16, 19, 18, 21, 20, 9, 8, 3, 2, 5, 4)] == [int(last[i]) for i in (8, 9, 2, 3, 4, 5, 6, 7, 10, 11, 12, 13)]:
                diff = [i for i in diff if i not in (16, 17, 18, 19, 20, 21, 8, 9, 2, 3, 4, 5)]
        if diff:
            f.append(('registers differ', tuple(diff), [ro[i] for i in diff], [rp[i] for i in diff]))
        if nx.slots != nx.HOME or nx.top or nx.kept:
            f.append(('memory slots not put back', dict(nx.slots)))
        if nx.nr[7] & 3 != was:
            f.append(('speed not restored', nx.nr[7] & 3, was))
        if list(nx.clipwin) != [16, 231, 0, 127]:
            f.append(('the clip window is not the view', str(nx.clipwin)))
        if depth > max(STACK_MAX, own):          # (the drawer reads the pictures' table through SP)
            f.append(('stack deeper than allowed', depth))
        self.depth = max(self.depth, depth - own)
        self.obuf, self.oview, self.pbuf, self.pview = om[ba], om[sa], pm[ba], pm[sa]
        d = om != pm
        if (pm[:BASE_AT] != np.frombuffer(self.rom_p, np.uint8)).any():
            f.append(('written into the ROM', int((pm[:BASE_AT] != np.frombuffer(self.rom_p, np.uint8)).sum())))
        d[:BASE_AT] = False
        d[ba] = d[sa] = False                   # looked at by the caller
        for a, _, new in self.patch.sites:
            d[a:a + len(new)] = False
        d[ro[12] - STACK_MAX:ro[12]] = False    # below the game's SP at the join: nothing lives there
        if kind == 'draw':                      # the drawer's operands lie on the spare page now
            before, spare = np.frombuffer(bytes(flat), np.uint8), nx.pages[SPARE_PAGE]
            for a in np.nonzero(d[0x9000:0xA000])[0] + 0x9000:       # not-address: the page behind the buffer
                if om[a] == spare[a - BUF] and om[a] != before[a] or int(a) in self.operands and om[a] == spare[a - BUF]:
                    self.operands[int(a)] = int(pm[a])
        for a in self.operands:
            d[a] = False
        if d.any():
            q = np.nonzero(d)[0]
            f.append(('memory differs', len(q), ['%04X' % a for a in q[:6]]))
        return f, bytearray(om[BASE_AT:].tobytes())


def layer(nx):
    """The sprites on show inside the clip window: palette index a dot of the 128 lines of the view."""
    np = _np()
    out = np.zeros((192, 256), np.uint8)
    for a in nx.attrs:
        if not a[3] & 0x80:
            continue
        x, y, slot = (a[0] | (a[2] & 1) << 8) - 32, a[1] - 32, a[3] & 63
        if not (a[3] & 0x40 and a[4] & 0x80) or a[2] & 6:
            raise ValueError('a sprite that is not plain 4-bit')
        at = slot * 256 + 128 * (a[4] >> 6 & 1)
        d = np.frombuffer(bytes(nx.pattern[at:at + 128]), np.uint8).reshape(16, 8)
        px = np.empty((16, 16), np.uint8)
        px[:, 0::2], px[:, 1::2] = d >> 4, d & 15
        if a[2] & 8:
            px = px[:, ::-1]
        x0, x1, y0, y1 = max(x, 0), min(x + 16, 256), max(y, 0), min(y + 16, 192)
        if x0 < x1 and y0 < y1:
            part = px[y0 - y:y1 - y, x0 - x:x1 - x]
            np.copyto(out[y0:y1, x0:x1], part | a[2] & 0xF0, where=part != 0)
    x0, x1, y0, y1 = nx.clipwin
    out[:y0], out[y1 + 1:], out[:, :x0], out[:, x1 + 1:] = 0, 0, 0, 0
    return out[:128]


class Model:
    """What must be on show: the figures of the 22 records, from the game's own pictures and the rule of the drawer."""

    def __init__(self, outline=True):
        self.outline, self.body, self.shapes = outline, {}, {}

    def shape(self, banks, pose, turned):
        key = pose, turned
        if key not in self.shapes:
            q = picture(banks, pose)
            if q is None:
                return None
            ink, inside, _ = q
            if turned:
                ink, inside = ink[:, ::-1], inside[:, ::-1]
            self.shapes[key] = ink, parts(ink, inside, half(pose))
        return self.shapes[key]

    def figures(self, ram, banks):
        """ram: before the drawer. -> [(record, kind number, left dot, top line, ink, codes with a margin of 1, picture)], back to front."""
        out = []
        g = lambda a: ram[a - BASE_AT]
        blink = g(S('local.var.blink'))
        dx, dy = g(S('local.var.mover.x')), g(S('local.var.mover.y'))
        dx = dx >> 1 | dx & 0x80
        for i in range(20 if blink and (blink - 1) & 1 else 22):
            a = S('local.var.records') - 32 * i - BASE_AT
            q = ram[a:a + 32]
            b, x, y = q[0], q[1], q[2]
            if b == 0xFF:
                continue
            kind = KIND_OF[b]
            if kind != LEGS:
                self.body[i] = kind
            else:
                kind = self.body.get(i - 1, 1)
            pose = b
            if b >= 0x18:                       # not-address: the hero's pictures end
                y = (y - dy) & 255
                if q[0x16] == 0:
                    x = (x - dx) & 255
                    d = (x + 0x20) & 255
                    pose = (((~d if q[6] & 0x80 else d) & 3) + (((q[5] >> 1) * 4 + b) & 255 if 0x28 <= b < 0x51 else b)) & 255       # not-address: picture numbers
            if q[0x17] and not q[0x17] & 1:
                continue
            side = banks[4][4 * pose + 3] & 0x80
            s = self.shape(banks, pose, q[6] != side)
            if s is None or y >= 0xC0:          # not-address: below the view
                continue
            out.append((i, kind, 2 * ((x + 0x20) & 0xFC) - 64, y - s[0].shape[0] + 1, *s, b))
        return out

    def put(self, figs):
        """-> (the build's layer, solid dots of the figures, their ink), 128 x 256."""
        np = _np()
        lay, solid, ink = (np.zeros((512, 640), np.uint8) for _ in range(3))
        by, done = {f[0]: f for f in figs}, set()
        for f in figs:
            if f[0] in done:
                continue
            group = [f]
            j = FRONT_HALVES.get(f[0])
            if j in by and (j == 21 or KIND_OF[by[j][6]] in (7, 8, LEGS)):
                group.append(by[j])
                done.add(j)
            for ring in (True, False):          # one outline round both halves: it lies behind them
                for _, kind, x, y, _, e, _ in group:
                    at = slice(127 + y, 127 + y + e.shape[0]), slice(127 + x, 127 + x + e.shape[1])
                    if ring:
                        if self.outline:
                            lay[at][e == 3] = kind << 4 | 3
                        continue
                    s = (e == 1) | (e == 2) | (e == 4)
                    v = s if self.outline else (e == 1) | (e == 2)
                    lay[at][v] = (kind << 4 | np.minimum(e, 3))[v]
                    solid[at][s] = 1
                    ink[at][s] = (e == 1)[s]
        w = slice(128, 256), slice(128, 384)
        lay, solid, ink = lay[w].copy(), solid[w].copy(), ink[w].copy()
        for a in (lay, solid, ink):
            a[:, :WIN[1].start] = a[:, WIN[1].stop:] = 0
        return lay, solid, ink


def unread(pair, R, ram, banks):
    """The original from the copier's return on to the next HALT, twice: with the registers the copier leaves and with others.
    -> True: nothing reads them."""
    np, got = _np(), []
    for other in (False, True):
        m = bytearray(pair.rom_o) + ram
        pair.old.banks, pair.old.top = {b: bytearray(v) for b, v in banks.items()}, 0
        pair.so.memory[:] = m
        pair.so.registers[:] = R
        if other:
            for i in (2, 3, 4, 5, 8, 9, 16, 17, 18, 19, 20, 21):
                pair.so.registers[i] ^= 0xA5    # not-address: any other value
        if pair.run(pair.so, {HALT: 0}) is None:
            return False
        got.append((bytes(pair.so.memory[BASE_AT:pair.so.registers[12] - STACK_MAX]), list(pair.so.registers[:2])))
    return got[0][0] == got[1][0]


def bits(rows):
    return _np().unpackbits(rows, axis=1)


def between(line):
    """T of the game's copier for a start at this line after the interrupt."""
    a = [p for p in COPY_T if p[0] <= line][-1]
    b = next((p for p in COPY_T if p[0] > line), a)
    return a[1] if a == b else a[1] + (b[1] - a[1]) * (line - a[0]) / (b[0] - a[0])


def flips_of(pitch):
    """Which of the copier's 32 passes turn the speaker."""
    out, left, reload = [], pitch, pitch
    for n in range(1, 33):
        left = (left - 1) & 255
        if left == 0:
            out.append(n)
            left = reload
        if n == 16:
            reload = 0
    return out


class Checker:
    """The verifier over any source of (pc, simulator) events: a recording or made-up states."""

    def __init__(self, patch, collect=0, speed=0, scenery_every=8, full_melts=2):
        self.pair, self.model = Pair(patch, speed), Model(patch.outline)
        self.c, self.ex = collections.Counter(), collections.defaultdict(list)
        self.states, self.collect, self.frame = [], collect, 0
        self.lay = self.solid = self.ink = self.cover = None        # of the last drawer: what the next copy, melt or door shows
        self.shown = None                       # the layer on show now
        self.lines, self.mode = None, None      # a door in hand
        self.every, self.full_melts = scenery_every, full_melts
        self.quiet = 0
        self.order = None

    def fail(self, k, info=()):
        self.c[k + '!'] += 1
        if len(self.ex[k]) < 6:
            self.ex[k].append((self.frame,) + tuple(info))

    def on_pc(self, pc, sim):
        if pc in (MAIN, CLEAR):
            self.pair.buffer = None             # built anew
            return
        kind = KINDPC[pc]
        R, b = list(sim.registers), sim.memory.banks
        ram = bytearray(b[5]) + b[2] + b[0]
        self.step(kind, R, ram, {n: b[n] for n in (0, 1, 3, 4, 6, 7)}, int(R[25] // T_LINE) - TOP)

    def keep(self):
        """The whole state before an event, for the unit cases."""
        p = self.pair
        cp = lambda a: None if a is None else a.copy()
        return dict(nx=p.nx.save(), buffer=cp(p.buffer), view=cp(p.view), operands=dict(p.operands), lay=cp(self.lay), solid=cp(self.solid),
                    ink=cp(self.ink), cover=cp(self.cover), shown=cp(self.shown), lines=cp(self.lines), mode=self.mode, body=dict(self.model.body))

    def back(self, k):
        cp = lambda a: None if a is None else a.copy()
        self.pair.nx.load(k['nx'])
        n = self.pair.patch.syms['v_sp'] - PAGE              # a state may come from another build: this one's code
        self.pair.nx.pages[HOOK_PAGE][:n] = self.pair.patch.code[:n]
        self.pair.buffer, self.pair.view, self.pair.operands = cp(k['buffer']), cp(k['view']), dict(k['operands'])
        for n in ('lay', 'solid', 'ink', 'cover', 'shown', 'lines'):
            setattr(self, n, cp(k[n]))
        self.mode, self.model.body = k['mode'], dict(k['body'])

    def step(self, kind, R, ram, banks, line, speed=None):
        """One event. -> the original's 48K after it."""
        np = _np()
        p, c = self.pair, self.c
        c['event ' + kind] += 1
        if kind == 'scenery' and (c['event scenery'] % self.every or p.view is None):
            return None
        tag = kind + (' ' + DRAWS[R[24]] if kind == 'draw' else '')
        if kind == 'copy' and self.cover is not None and (self.lay & 0xF0).any():
            tag = 'copy full' if len(np.unique(self.lay >> 4)) > 3 else 'copy'
        if kind != 'scenery' and c['states ' + tag] < self.collect * (6 if kind == 'line' else 1) and (kind != 'melt' or self.shown is not None or tag in ('melt',)):
            c['states ' + tag] += 1
            self.states.append((kind, tag, list(R), bytes(ram), {k: bytes(v) for k, v in banks.items()}, line, self.keep()))
        early = p.nx.early
        if kind == 'draw':
            if (ram[S('local.var.mover.y') - BASE_AT] or ram[S('local.var.mover.x') - BASE_AT]):
                c['draws with the view moving'] += 1
            self.figs = self.model.figures(ram, banks)
            self.lay, self.solid, self.ink = self.model.put(self.figs)
            self.cover = np.zeros((128, 256), np.uint8)
            c['figures'] += len(self.figs)
            for g in self.figs:
                c['kind ' + KINDS[g[1]]] += 1
                c['picture %d' % g[6]] += 1
        if kind == 'scenery':
            was = p.buffer
            p.buffer = was if was is not None else np.random.RandomState(self.frame).randint(0, 256, (128, 32)).astype(np.uint8)
        watch = None
        melting = kind == 'melt' and (p.nx.shown() or self.lay is not None and self.mode is None)
        if melting:
            self.coming = not p.nx.shown() or self.pending(p.nx)
            self.goal = self.lay if self.coming else self.shown
            self.looks, self.order = 0, self.order or places()
            watch = {p.patch.syms['v_look']: self.look}
        if kind == 'melt' and c['event melt'] > self.full_melts:
            watch = {**(watch or {}), p.patch.syms['pace_w']: self.skip}
        fl, after = p.event(kind, R, ram, banks, line, speed, watch)
        for x in fl:
            self.fail('%s: %s' % (kind, x[0] if isinstance(x, tuple) else x), x[1:] if isinstance(x, tuple) else ())
        if after is None:
            return None
        getattr(self, 'on_' + kind)(R, ram, banks, line)
        if p.nx.early and kind != 'line':
            self.fail('%s: a pattern on show was written while the beam was in the view' % kind, (p.nx.early,))
        c['deepest stack'] = p.depth
        return after

    def pending(self, nx):
        return bool(nx.pages[HOOK_PAGE][self.pair.patch.syms['v_pend'] - PAGE])

    # what each event must have done
    def on_scenery(self, R, ram, banks, line):
        p = self.pair
        self.c['sceneries compared'] += 1
        if (p.obuf[:, 2:29] != p.pbuf[:, 2:29]).any():
            self.fail('scenery: the clean buffer does not come out the same')
        p.buffer = None

    def on_draw(self, R, ram, banks, line):
        np, p = _np(), self.pair
        o, n = p.t
        where = DRAWS[R[24]]
        self.c['draws ' + where] += 1
        self.c['most T the hook adds to a drawer'] = max(self.c['most T the hook adds to a drawer'], round(n - o))
        at35 = p.nx.nr[7] & 3 == 0              # a player at 7 to 28 MHz has the game faster
        if at35:
            self.c['most T the hook takes off a drawer'] = max(self.c['most T the hook takes off a drawer'], round(o - n))
        if n > max(o + DRAW_SLACK, DRAW_LEAST) or at35 and o - n > DRAW_SLACK:
            self.fail('draw: another time than the original', (round(n - o), round(o)))
        b = (_maps()[0] - BASE_AT)
        clean = np.frombuffer(bytes(ram), np.uint8)[b]
        if (p.pbuf != clean).any():
            self.fail('draw: the build\'s buffer is not the clean scenery', (int((p.pbuf != clean).sum()),))
        want = np.where(self.solid > 0, self.ink, bits(clean))
        if (want != bits(p.obuf))[WIN].any():
            q = np.argwhere((want != bits(p.obuf)) & (np.arange(256) >= 16) & (np.arange(256) < 232))
            self.fail('model: the original\'s figures', (len(q), q.min(0).tolist(), q.max(0).tolist()))
        p.buffer = clean.copy()
        if p.nx.sound:
            self.fail('draw: sound')
        self.compare('draw', self.shown)        # nothing on show may change yet

    def on_front(self, R, ram, banks, line):
        """The sign or the energy box into both buffers; which dots it covers: those that come out the same on black and on white."""
        np, p = _np(), self.pair
        if p.buffer is None or self.cover is None:
            return
        q, keep = [], p.buffer
        p.buffer = p.pbuf.copy()
        ba = _maps()[0]
        for fill in (0, 255):
            m = bytearray(p.rom_o) + ram
            v = np.frombuffer(m, np.uint8)
            v[ba] = fill
            del v
            p.old.banks, p.old.top = {k: bytearray(v) for k, v in banks.items()}, 0
            p.so.memory[:] = m
            p.so.registers[:] = R
            sp = R[12] - BASE_AT
            p.run(p.so, {ram[sp] | ram[sp + 1] << 8: 2})
            q.append(np.frombuffer(bytes(p.so.memory), np.uint8)[ba])
        fixed = bits(~(q[0] ^ q[1])) & 1
        self.cover |= fixed
        if (p.buffer[:, :2] != keep[:, :2]).any():
            self.fail('front: outside the view')
        self.c['fronts'] += 1

    def full(self, ram):
        """The layer with the sign and the energy box in front, in the colours of their cells."""
        np = _np()
        at = np.frombuffer(bytes(ram), np.uint8)[hwaddr.ATTR - BASE_AT:][:512].reshape(16, 32).repeat(8, 0).repeat(8, 1)
        p = self.pair
        dots = bits(p.buffer if p.buffer is not None else p.obuf)      # none after a hook that never came back
        col = np.where(dots == 1, at & 7, at >> 3 & 7)
        col = np.where(col == 0, 8, col + np.where(at & 0x40, 8, 0))        # not-address: the bright bit
        out = np.where(self.cover == 1, COVER_ROW << 4 | col, self.lay).astype(np.uint8)
        out[:, :WIN[1].start] = out[:, WIN[1].stop:] = 0
        return out

    def compare(self, what, want):
        np, p = _np(), self.pair
        got = layer(p.nx)
        self.got = got
        if want is None:
            want = np.zeros_like(got)
        if (got != want).any():
            q = np.argwhere(got != want)
            pick = [(hex(want[a, b]), hex(got[a, b])) for a, b in q[:2000:400]]
            self.fail('%s: sprites differ' % what, (len(q), q.min(0).tolist(), q.max(0).tolist(), 'want, got', pick))
        self.c['sprite layers compared'] += 1
        self.c['sprite dots compared'] += int((want > 0).sum())
        self.c['most sprites'] = max(self.c['most sprites'], sum(1 for a in p.nx.attrs if a[3] & 0x80))

    def picture(self, what, ram_attr):
        """The build's view under its sprites is the clean one; with the figures' dots it is the original's."""
        np, p = _np(), self.pair
        clean = p.buffer if p.buffer is not None else p.obuf
        if (p.pview[:, 2:29] != clean[:, 2:29]).any():
            self.fail('%s: the view is not the clean one' % what, (int((p.pview[:, 2:29] != clean[:, 2:29]).sum()),))
        if (np.delete(p.pview, range(2, 29), 1) != np.delete(p.oview, range(2, 29), 1)).any():
            q = np.argwhere(p.pview != p.oview)
            q = q[(q[:, 1] < 2) | (q[:, 1] > 28)]
            self.fail('%s: the screen beside the view' % what, (len(q), q[:5].tolist(), [(int(p.pview[a, b]), int(p.oview[a, b])) for a, b in q[:5]]))
        self.c['pictures compared'] += 1

    def sound(self, what):
        """The speaker: as many turns, the same values, each at its own time (a line or two at most beside it)."""
        p = self.pair
        o, n = p.old.sound, p.nx.sound
        if [v for _, v in o] != [v for _, v in n]:
            self.fail('%s: other turns of the speaker' % what, (len(o), len(n)))
            return
        self.c['speaker turns compared'] += len(o)
        return o, n

    def on_copy(self, R, ram, banks, line):
        np, p = _np(), self.pair
        if self.lay is None:
            return
        full = self.full(ram)
        self.picture('copy', ram)
        seen = np.where((self.solid > 0) & (self.cover == 0), self.ink, bits(p.buffer if p.buffer is not None else p.obuf))
        if (seen != bits(p.oview))[WIN].any():
            self.fail('model: the original\'s view', (int((seen != bits(p.oview))[WIN].sum()),))
        self.compare('copy', full)
        self.shown = full
        self.cells(bits(p.buffer if p.buffer is not None else p.obuf))
        p.view = p.pview.copy()
        pitch = ram[S('local.var.pitch') - BASE_AT]
        want = between(line + TOP) + 52 * len(flips_of(pitch))
        n = p.t[1]
        self.c['copies timed'] += 1
        self.c['copy, ten-thousandths of the original, slowest'] = max(self.c['copy, ten-thousandths of the original, slowest'], round(10000 * n / want))
        self.c['copy, ten-thousandths of the original, fastest'] = min(self.c['copy, ten-thousandths of the original, fastest'] or 99999, round(10000 * n / want))
        self.c['T of the copies'] += round(want)
        self.c['T of the copies, build'] += round(n)
        if not FASTEST <= n / want <= SLOWEST:
            self.fail('copy: another time than the original', (line, round(n), round(want), 'pitch', pitch))
        if p.nx.now() % (T_LINE * LINES) // T_LINE < 0:
            self.fail('copy: ends in another frame')
        s = self.sound('copy')
        if s:
            for (t, _), k in zip(s[1], flips_of(pitch)):
                off = (t - p.start) - want * k / 32
                self.c['speaker, most T beside its time'] = max(self.c['speaker, most T beside its time'], round(abs(off)))
                if abs(off) > 900:              # not-address: T: under four lines
                    self.fail('copy: the speaker turns at another time', (k, round(off)))
        self.mode = None
        if self.c['copies timed'] % 40 == 1:
            self.c['the copier\'s last registers changed, a pass each'] += 1
            if not unread(p, list(p.so.registers), bytearray(p.so.memory[BASE_AT:]), banks):
                self.fail('copy: something reads the registers the copier leaves')

    def cells(self, clean):
        """Colour cells a figure stands in: those whose dots on the screen are not the clean scenery's: there it is in the cell's colour."""
        p, there = self.pair, (self.solid > 0) & (self.cover == 0)
        there[:, :WIN[1].start] = there[:, WIN[1].stop:] = False
        cell = lambda m: m.reshape(16, 8, 32, 8).any((1, 3))
        self.c['visible cells checked'] += int(cell(there).sum())
        self.c['visible cells with a figure'] += int(cell(there & (bits(p.pview) != clean)).sum())
        self.c['visible cells with a figure, original'] += int(cell(there & (bits(p.oview) != clean)).sum())

    def part(self, goal, done):
        """goal where done (it comes) or where not (it goes)."""
        return _np().where(done if self.coming else ~done, goal, 0).astype(_np().uint8)

    def look(self):
        """In the middle of a melt, the changed patterns just sent: figures and scenery come and go piece by piece together."""
        np, p = _np(), self.pair
        self.looks += 1
        if self.looks % 16:
            return
        R = p.sp_.registers
        n = PAGE - (R[22] << 8 | R[23]) + 1     # its count is in the other HL
        done = np.zeros((128, 256), bool)
        for y, x, right in self.order[:n]:
            done[y, 8 * x + 4 * right:8 * x + 4 * right + 4] = True
        self.compare('melt, %s' % ('coming' if self.coming else 'going'), self.part(self.goal, done))
        self.c['looks into a melt'] += 1

    def skip(self):
        """A wait of the melt's loop in one step: later melts of a replay are not timed poll by poll."""
        nx = self.pair.nx
        at = self.pair.patch.syms['v_debt']
        m = nx.sim.memory
        debt = m[at] | m[at + 1] << 8
        if 1 < debt < 0x8000:                   # not-address: a positive number
            nx.real += (debt - 1) * T_LINE

    def on_melt(self, R, ram, banks, line):
        np, p = _np(), self.pair
        n, want = p.t[1], MELT_T[R[10] << 8 | R[11]]                # not-address: IY
        self.c['melt, ten-thousandths of the original, slowest'] = max(self.c['melt, ten-thousandths of the original, slowest'], round(10000 * n / want))
        self.c['melt, ten-thousandths of the original, fastest'] = min(self.c['melt, ten-thousandths of the original, fastest'] or 99999, round(10000 * n / want))
        if not FASTEST <= n / want <= SLOWEST:
            self.fail('melt: another time than the original', (round(n), round(want)))
        self.c['melts timed'] += 1
        if self.lay is None:
            return
        self.c['melts'] += 1
        figures = self.goal is not None and self.goal.any() if hasattr(self, 'goal') else False
        self.c['melts with figures'] += bool(figures)
        self.shown = self.goal.copy() if self.coming and self.goal is not None else None
        self.compare('melt', self.shown)
        clean = p.buffer if p.buffer is not None else p.obuf
        lo, hi = (2, 29) if R[10] == 0x1D else (0, 32)              # not-address: IY high: 0x1D02, the view alone
        if (p.pview[:, max(lo, 2):min(hi, 29)] != clean[:, max(lo, 2):min(hi, 29)]).any():
            self.fail('melt: the view is not the clean one')
        if self.coming:
            p.view = p.pview.copy()
        else:
            p.view, self.lay = None, None

    def on_out(self, R, ram, banks, line):
        self.mode, self.lines, self.coming = 'out', _np().zeros((128, 256), bool), False
        self.goal = self.shown
        self.compare('door', self.shown)
        self.wipe_time()

    def on_in(self, R, ram, banks, line):
        self.mode, self.lines, self.coming = 'in', _np().zeros((128, 256), bool), True
        self.goal = self.full(ram)
        self.compare('door', None)
        self.wipe_time()

    def wipe_time(self):
        n = round(self.pair.t[1])
        self.c['most T the hook adds to a door'] = max(self.c['most T the hook adds to a door'], n)

    def on_line(self, R, ram, banks, line):
        np, p = _np(), self.pair
        h, l = R[6], R[7]
        y = h & 15 | (l & 0xE0) >> 1            # not-address: a line of the buffer from its address
        self.c['door lines'] += 1
        n = round(p.t[1] - p.t[0])
        self.c['most T the hook adds to a line of a door'] = max(self.c['most T the hook adds to a line of a door'], n)
        if self.lines is None:
            return
        self.lines[y] = True
        goal = self.goal if self.goal is not None else np.zeros((128, 256), np.uint8)
        self.compare('door, %s' % ('coming' if self.coming else 'going'), self.part(goal, self.lines))
        clean = p.buffer if p.buffer is not None else p.obuf
        if (p.pview[y, 2:29] != clean[y, 2:29]).any():
            self.fail('door: a line is not the clean one', (y,))
        p.view = p.pview.copy()
        if self.lines.all():
            self.c['doors ' + self.mode] += 1
            self.shown = goal.copy() if self.coming else None
            if not self.coming:
                p.view = self.lay = None
            self.lines = None

    def on_frame(self, sim=None):
        self.frame += 1

    def result(self):
        self.c['frames'] = self.frame
        return self.c, dict(self.ex)


def verify(patch, rzx_path, stop=None, collect=0, progress=None, **k):
    """Replay the original; see the head of this part. -> (Counter, examples[, states]); failures end in '!'."""
    from . import rzx as RZ
    chk = Checker(patch, collect, **k)

    def frame_end(sim):
        chk.on_frame()
        if progress and not chk.frame % 2000:       # not-address: frames between progress lines
            progress(chk.frame, chk.c)
    n, err = RZ.trace(rzx_path, PCS, chk.on_pc, stop=stop, on_frame_end=frame_end)
    chk.frame = n
    if err:
        chk.fail('replay stopped', (err,))
    c, ex = chk.result()
    return (c, ex, chk.states) if collect else (c, ex)


# ---- painting ------------------------------------------------------------------------------------------------------------

COLOURS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'profiles', GAME + '_colours.json')
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(made='the legs belong to five kinds and lie in two layers', kinds=KINDS, body=1, inside=2, outline=3),
            'note': 'figure parts only (the "figures" section): body, inside, outline of the 14 kinds, a palette row of 16 each'}
scenery_map = scenerypaint.ula_map      # the scenery's colours are the screen's cells
_LAID = {}


def _build_of(nex):
    """-> (the .nex's banks, tiles as part codes, the kind of each, the tiles as they are now); ValueError for another build."""
    from . import recolour as rc
    np = _np()
    b = rc.banks(nex)
    hook = b.get(HOOK_PAGE // 2)
    patch = Patch()
    if hook is None or hook[:len(patch.code)] != patch.code:
        raise ValueError('not this version\'s RoboCop 2 sprite build')
    key = hashlib.md5(b[1] + b[4]).hexdigest()
    if key not in _LAID:
        page, tiles, looks = library(b)
        n = len(tiles) // 128
        kind = np.zeros(n, np.uint8)
        for k, _, _, _, back, front in looks.values():
            for _, _, t in back + front:
                kind[t] = k
        _LAID[key] = np.frombuffer(tiles, np.uint8).reshape(n, 128), kind
    code, kind = _LAID[key]
    now = b''.join(b[LIB_PAGE // 2 + i] for i in range((LIB_PAGES + 1) // 2))
    return b, code, kind, np.frombuffer(now[:code.size], np.uint8).reshape(code.shape)


def dress_figures(nex, rules):
    """A paint file's "figures" section as data: the tiles with other palette entries for a kind's body, inside or outline."""
    from . import figpaint, recolour as rc
    np = _np()
    b, code, kind, now = _build_of(nex)
    out = now.copy()
    for k, name in enumerate(KINDS):
        rule = figpaint.rule_for(rules, name)
        mine = np.nonzero(kind == k)[0]
        for role, part in zip(ROLES, figpaint.PARTS):
            if part not in rule or not len(mine):
                continue
            c, o = code[mine], out[mine]
            hi, lo = c >> 4 == role, c & 15 == role
            o = np.where(hi, o & 0x0F | rule[part] << 4, o)
            out[mine] = np.where(lo, o & 0xF0 | rule[part], o).astype(np.uint8)
    data, new = out.tobytes(), {}
    for i in range((LIB_PAGES + 1) // 2):
        part = data[i * hwaddr.BANK_SIZE:(i + 1) * hwaddr.BANK_SIZE]
        new[LIB_PAGE // 2 + i] = part + b[LIB_PAGE // 2 + i][len(part):]
    return rc.splice(nex, new)[0]


def recolour(nex, cmap):
    """The legs' tiles are shared by layers, not by figures: the map holds only the "figures" section (dress_figures)."""
    _build_of(nex)
    if cmap:
        raise ValueError('RoboCop 2: only the "figures" section can be painted')
    return nex, {'banks changed': []}


def colour_identity(peek):
    """What a paint file's keys mean: the 14 kinds, in the game whose unpatched named code bytes these are."""
    d = hashlib.md5()
    for k in ('local.drawer', 'local.copier', 'local.piece', 'local.sign.draw', 'local.box.draw'):
        d.update(bytes(peek(S(k) + i) for i in range(len(T.expected(k)))))
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'figure kind: body, inside, outline', 'inputs': d.hexdigest(),
            'geometry': None}




# ---- unit cases and broken builds ----------------------------------------------------------------------------------------


class Scene:
    """Whole passes made of the game's own events from one collected pass: records, sign, blink and pitch as a case wants them."""

    def __init__(self, chk, base, speed=0, line=60):
        self.chk, self.speed, self.line = chk, speed, line
        _, _, R, ram, banks, _, kept = base
        self.R, self.ram, self.banks = list(R), bytearray(ram), {k: bytearray(v) for k, v in banks.items()}
        chk.back(kept)
        self.wipe(S('local.var.records') - 32 * 21, 0xFF, 32 * 22, 32)
        for name in ('sign', 'sign2', 'blink', 'pitch', 'mover.x', 'mover.y'):
            self.poke(S('local.var.' + name), 0)

    def poke(self, a, *v):
        self.ram[a - BASE_AT:a - BASE_AT + len(v)] = bytes(v)

    def wipe(self, a, v, n, step=1):
        for i in range(0, n, step):
            self.ram[a - BASE_AT + i] = v

    def record(self, i, picture, x, bottom, faces=0, shifted=False, blink=0, pose=0):
        """x: the left dot of the picture (even); shifted: the drawer takes the fine place and the pose from the record."""
        q = bytearray(32)
        q[0], q[1], q[2], q[5], q[6], q[0x16], q[0x17] = picture, x // 2 & 255, bottom & 255, pose << 1, faces, 0 if shifted else 1, blink
        self.poke(S('local.var.records') - 32 * i, *q)

    def go(self, kind, pc, sp=0xBFFE, back=None, **r):      # not-address: the game's stack inside a routine of the main loop
        R = list(self.R)
        R[24], R[12] = pc, sp
        if back:
            self.poke(sp, back & 255, back >> 8)
        for k, v in r.items():
            h = {'hl': 6, 'de': 4, 'iy': 10}[k]
            R[h], R[h + 1] = v >> 8, v & 255
        after = self.chk.step(kind, R, bytearray(self.ram), self.banks, self.line, self.speed)
        if after is not None:
            self.ram = after

    def draw(self, where='play'):
        self.go('draw', {v: k for k, v in DRAWS.items()}[where], 0xC000)       # not-address: the game's stack in the main loop

    def fronts(self):
        for name in ('local.sign.draw', 'local.box.draw'):
            self.go('front', S(name), back=0xB56A)          # not-address: a return address in the main loop

    def show(self):
        """One pass: figures, sign, box, copy; then the scenery is made anew, as the game does."""
        clean = [self.ram[a - BASE_AT] for a in _maps()[0].flat]
        self.draw()
        self.fronts()
        self.go('copy', S('local.copy'), 0xC000)            # not-address: the game's stack in the main loop
        self.scenery(clean)

    def scenery(self, clean):
        self.chk.pair.buffer = None
        for a, v in zip(_maps()[0].flat, clean):
            self.ram[a - BASE_AT] = v

    def door(self, out):
        """The 128 lines of a door, in the order of the game: two a frame."""
        self.go('out' if out else 'in', S('local.door.out' if out else 'local.door.in'), 0xC000)     # not-address: the game's stack in the main loop
        ba, sa = _maps()
        for start in (0, 2):
            for y in range(start, 128, 4):
                for i in (0, 1):
                    self.go('line', S('local.doorline.b' if i else 'local.doorline.a'), 0xBFFC, hl=int(ba[y + i, 2]), de=int(sa[y + i, 2]))     # not-address: the stack inside the door's routine

    def melt(self, view, columns=0):
        self.poke(S('local.var.seed'), 0, 0)
        self.go('melt', S('local.melt.loop'), back=0xB520, iy=columns or (0x1D02 if view else 0xFF00), hl=0x5A00)     # not-address: columns; where it returns to; HL behind the loop before


class Enough(Exception):
    """A broken build has shown itself."""


def unit_tests(patch, states, enough=None):
    """Every picture at both sides and in every pose, at the view's edges; blinking, moving views, the sign and its letters, every
    pitch of the copier at early, middle and late lines; doors and melts with figures; four speeds; each collected state again. -> Counter, failures end in '!'."""
    chk = Checker(patch, full_melts=99)
    c = chk.c
    try:
        _unit_cases(chk, states, enough)
    except Enough:
        c['cut short: enough failures'] += 1
    UNIT_EX.clear()
    UNIT_EX.update(chk.ex)
    return c


UNIT_EX = {}


def _unit_cases(chk, states, enough):
    np = _np()
    c, rnd = chk.c, np.random.RandomState(2)
    base = next(s for s in states if s[1] == 'draw play')
    ends = {'cases': 0}

    def done(name):
        ends['cases'] += 1
        c['cases'] += 1
        c['cases ' + name] += 1
        if enough and sum(v for k, v in c.items() if k.endswith('!')) >= enough:
            raise Enough
    # a full pass with a robot, two men, bullets, an item, the hero; the sign over it; a door; the end of the stage and the next start
    def crowd(s, move=0):
        for i, (b, x, y, f) in enumerate(((148, 60, 90, 0), (94, 150, 60, 0), (60, 150, 80, 0), (74, 40, 40, 0x80), (72, 40, 55, 0x80),
                                          (24, 176, 30, 0), (44, 176, 50, 0), (196, 200, 126, 0), (88, 100, 20, 0), (140, 20, 135, 0))):
            s.record(i + 1, b, (x + move) & 0x1FC, y, f)
        s.record(20, 8, 104 + move & 0x1F8, 22)
        s.record(21, 1, 104 + move & 0x1F8, 43)
    for speed, sign in ((0, 1), (3, 2)):
        s = Scene(chk, base, speed)
        crowd(s)
        s.poke(S('local.var.sign' if sign == 1 else 'local.var.sign2'), 1)
        s.show()
        s.show()
        done('crowd and sign')
        s.poke(S('local.var.sign'), 0)
        s.poke(S('local.var.sign2'), 0)
        s.show()
        done('sign gone')
        clean = [s.ram[a - BASE_AT] for a in _maps()[0].flat]
        s.scenery([0] * len(clean))                                 # the emptied buffer
        s.door(True)
        done('door goes')
        s.scenery(clean)
        crowd(s, 24)
        s.draw('door')
        s.fronts()
        s.door(False)
        done('door comes')
        s.scenery(clean)
        crowd(s, 28)
        s.show()
        s.show()
        done('after the door')
        for view in (True, False):
            s.scenery([0] * len(clean))
            s.melt(view)
            done('melt goes')
            s.scenery(clean)
            crowd(s, 32)
            s.draw('start')
            s.melt(False)
            done('melt comes')
            s.scenery(clean)
            s.show()
            s.show()
            done('after the melt')
            if enough:
                break
    for view in (True, False):                                      # as many as the hooks have places for, in the same lines
        s = Scene(chk, base)
        for i in range(12):
            s.record(i + 1, (140, 132, 116, 148, 24, 132, 140, 196, 116, 88, 132, 116)[i], (28 + 17 * i) & 0xFC, 88 - i % 3 * 8)
        s.record(20, 8, 104, 92)
        s.record(21, 1, 104, 113)
        s.show()
        s.show()
        s.scenery([0] * len(_maps()[0].flat))
        s.melt(view)
        done('packed melt')
    s = Scene(chk, base)                                            # circuit and gallery: no figure, columns 0-21
    s.melt(False, 0x1600)                                           # not-address: columns
    done('melt of the other stages')
    # every picture, both sides
    names = [b for b in sorted(KIND_OF)]
    legs = [b for b in names if KIND_OF[b] == LEGS]
    rest = [b for b in names if KIND_OF[b] != LEGS and b > 0x17]    # not-address: the hero's own have their records
    heroes = [b for b in names if b < 0x18]                         # not-address: the hero's pictures
    edge = (0, 8, 12, 60, 120, 180, 216, 224, 228, 232)
    for n in range(0, len(rest), 5):
        for faces in (0, 0x80):
            s = Scene(chk, base, n % 4, (20, 60, 100, 125)[n % 4])
            for i, b in enumerate(rest[n:n + 5]):
                s.record(9 + i, b, int(edge[rnd.randint(len(edge))]), int(rnd.randint(4, 150)), faces)
            k = n // 5
            s.record(2, (92, 96, 100, 108, 112, 116)[k % 6], 80, 60, faces)
            s.record(3, legs[k % len(legs)], 80 + 4 * (k % 3), 80, faces)
            s.record(20, heroes[k % len(heroes)], 8 * int(rnd.randint(2, 26)), 90, faces)
            s.record(21, heroes[(k * 7 + 3) % len(heroes)], 8 * int(rnd.randint(2, 26)), 110, faces)
            s.show()
            done('pictures')
    # the drawer's own poses: fine place, facing, animation, the view on the move, blinking
    for n in range(24):
        s = Scene(chk, base, n & 3)
        s.poke(S('local.var.mover.x'), (0, 8, 0xF8, 4)[n & 3])
        s.poke(S('local.var.mover.y'), (0, 4, 0xFC)[n % 3])         # not-address: 4 lines up
        s.poke(S('local.var.blink'), n % 5)
        s.record(2, (92, 96, 100, 108, 112, 128)[n % 6], 40 + 2 * n, 60, 0x80 * (n & 1), True)
        s.record(3, (56, 60, 64, 68, 60, 72)[n % 6], 40 + 2 * n, 80, 0x80 * (n & 1), True)
        s.record(6, (24, 28, 32, 36)[n & 3], 140 - 2 * n, 60, 0x80 * (n >> 1 & 1), True)
        s.record(7, 40, 140 - 2 * n, 80, 0x80 * (n >> 1 & 1), True, 0, n & 3)
        s.record(12, 196, 100, 100, 0, False, (0, 1, 2, 0x80, 0x55, 0xAA)[n % 6])       # not-address: the turning byte
        s.record(20, 9, 96, 100, 0x80 * (n & 1))
        s.record(21, 2, 96, 120, 0x80 * (n & 1))
        s.show()
        s.show()
        done('poses')
    # the copier's sound at early, middle and late lines
    for n, pitch in enumerate((*range(1, 34), 64, 255) if not enough else (1, 3, 7, 18, 31)):
        s = Scene(chk, base, n & 3, (-13, 40, 90, 130)[n & 3])
        s.line, late = 60, s.line
        s.show()                                # the patterns behind the first copy are sent; that one is timed above
        s.line = late
        s.poke(S('local.var.pitch'), pitch)
        if n % 5 == 0:
            s.poke(S('local.var.sign'), 1)
        crowd(s)
        s.show()
        done('pitch')
    # each collected state again, at every speed
    for kind, tag, R, ram, banks, line, kept in states:
        if kind == 'scenery' or kind == 'melt' and enough:
            continue
        for speed in range(4) if kind != 'melt' else (0,):
            chk.back(kept)
            chk.step(kind, list(R), bytearray(ram), banks, line, speed)
            done('collected')


NEGATIVES = (       # rule -> {label or (label, offset): bytes} written over the hooks
    ('the drawer not lent its time', {'neg_lend': b'\0' * 4}),
    ('the drawer on the game\'s own page', {('neg_spare', 3): b'\x04'}),
    ('the refresh register not made up', {('neg_r', 1): b'\0'}),
    ('the hero shown while he blinks', {'neg_blink': b'\xb7'}),
    ('the lower half\'s outline over the upper', {'neg_under': b'\0\0\0'}),
    ('fine places not turned with the figure', {'neg_turn': b'\0'}),
    ('legs in the hero\'s colour', {'neg_legs': b'\0'}),
    ('a line too low', {('neg_y', 1): b'\x1f'}),
    ('no picture turned', {'neg_mirror': b'\xb7\0\0'}),
    ('old sprites left on show', {'neg_off': b'\0\0'}),
    ('the copy before the beam has left the view', {('neg_beam', 1): b'\0\0'}),
    ('the copier\'s time not waited out', {'neg_time': b'\0\0'}),
    ('the copier\'s pitch halved', {'neg_pitch': b'\xaf'}),
    ('the speaker still', {('neg_sound', 1): b'\0'}),
    ('the sign behind the figures', {'neg_sign': b'\0\0'}),
    ('the energy box behind the figures', {('neg_box', 1): b'\xbe'}),
    ('figures stay when a door goes', {'neg_line': b'\0\0\0'}),
    ('figures do not melt', {'neg_piece': b'\0\0\0'}),
    ('the melt without the game\'s time', {'neg_pace': b'\0\0'}),
    ('the memory slot not put back', {('x_ret', 3): bytes((HOOK_PAGE,))}),
)


def negative_patches():
    return [(name, Patch(poke=rule)) for name, rule in NEGATIVES]


# ---- auto ----------------------------------------------------------------------------------------------------------------

VIS_METHOD = ('at every copy, the colour cells of the screen a figure stands in, build and original: cells whose dots differ from the '
              'clean scenery show the figure in the cell\'s own colour')
NEG_WINDOW = 3500               # frames: the replay a broken build must fail in when no unit case catches it


def applied(patch, z80):
    from . import z80tonex as zt
    patch.apply(zt.Z80Snapshot(z80))
    return patch


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (the figures of the platform stages -> sprites over the game\'s own clean scenery)' % GAME)
    ok, files = build(z80, out, name, say)
    say('Colours   : %s; insides and outlines black, a shot\'s inside white' % ', '.join('%s %d' % (k, v) for k, v in COLOURS_OF.items()))
    with open(files['sprites'], 'rb') as f, open(files['nooutline'], 'rb') as g:
        same = dress_figures(f.read(), {'*': {'outline': 0}}) == g.read()
    ok = ok and same
    say('Outline   : taken off the finished build as paint, no assembling: %s' % ('the same file' if same else 'ANOTHER FILE'))
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump({'default': os.path.basename(files['sprites']), 'plain': os.path.basename(files['plain'])}, f, indent=1)
    patch, plainer = applied(Patch(), z80), applied(Patch(outline=False), z80)
    outcomes = {}
    quick = getattr(a, 'quick', None)
    for r in list(a.rzx or []):
        c, ex, states = verify(patch, r, stop=quick, collect=3)
        short = quick is not None and quick < NEG_WINDOW
        if short:                               # play begins at frame 1,180: the unit cases need states of it
            states = verify(patch, r, stop=NEG_WINDOW, collect=3)[2]
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        ok = ok and not fails and (c['copies timed'] > 0 or short)
        say('Verify    : %s  %d frames; %d pictures, %d sceneries, %d melts, %d + %d doors compared (registers, memory, screen, sprite '
            'layer, sound, time); %d sprite dots; most sprites %d -> %s' % (
                os.path.basename(str(r)), c['frames'], c['pictures compared'], c['sceneries compared'], c['melts'], c['doors out'],
                c['doors in'], c['sprite dots compared'], c['most sprites'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:200]))
        say('            copies: %.4f of the original\'s time (%.4f to %.4f); the drawer with its hook at most %d T longer, '
            '%d shorter; %d turns of the speaker, at most %d T beside their time; figures %s' % (
                c['T of the copies, build'] / max(1, c['T of the copies']), c['copy, ten-thousandths of the original, fastest'] / 10000,
                c['copy, ten-thousandths of the original, slowest'] / 10000, c['most T the hook adds to a drawer'], c['most T the hook takes off a drawer'],
                c['speaker turns compared'], c['speaker, most T beside its time'],
                ', '.join('%s %d' % (k, c['kind ' + k]) for k in KINDS)))
        vis = [c['visible cells ' + k] for k in ('checked', 'with a figure', 'with a figure, original')]
        vc = visiblecheck.report(runchecks.RUN, VIS_METHOD, *vis)
        ok = ok and vc.get('status') != 'fail'
        say('Visible   : cells a figure stands in %d; with the figure in the cell\'s colour %d; original %d' % tuple(vis))
        for label, p in (('outlines', patch), ('no outlines', plainer)):
            u = unit_tests(p, states if p is patch else verify(p, r, stop=NEG_WINDOW, collect=3)[2])
            uf = {k: v for k, v in u.items() if k.endswith('!')}
            ok = ok and not uf and u['cases'] > 0
            say('Unit      : %s: %d cases (every picture and pose, sign, pitch, doors, melts; collected states x 4 speeds) -> %s' % (
                label, u['cases'], 'PASS' if not uf else 'FAIL %s' % uf))
            for k, v in list(UNIT_EX.items())[:6] if uf else ():
                say('            %s: %s' % (k, str(v)[:200]))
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
