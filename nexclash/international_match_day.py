"""International Match Day (Ocean, 1986, 128K) engine 'international_match_day': every player, the keeper, the ball and
its shadow as hardware sprites; pitch, lines, goals, crowd, clock, score and menus stay on the ULA. Facts and design:
games/international_match_day.md; hooks: asm/international_match_day_hooks.asm; sites:
docs/sites/international_match_day.json.

The game draws each figure by XOR straight to the screen, old and new image in one pass, and repaints the colour cells
under it. The build makes those stores NOPs and hooks the draw (e_pl: the record's picture from the build's library), the
ball draw (e_ball), the match loop after its draws (e_commit: sprites in depth order) and the match loop's exit
(e_exit: all hidden). The library holds every picture of the game's two tables as 4-bit tiles with body, inside, outline
and socks as palette entries of their own, one copy a team; a palette row for each (team, strip, socks) in play. Hooks
live in alt ROM image 1 and map their own RAM page at MMU3 with interrupts on (the IM 2 handlers never touch
0x6000-0x7FFF); an interrupt inside a hook window goes through hlib_r_isr, so R gets the handler's fetches too. The engine brings its own verify and boot check (the generic ones are 48K only).
"""
import collections
import copy
import hashlib
import os

from . import enginekit, figoutline, hooklib, hwaddr, runchecks, scenerypaint, sitetable, simrun, spritecheck, visiblecheck

ENGINE = 'international_match_day'
T = sitetable.load(ENGINE)
S = T.site
CMP = list(hooklib.CMP_R)               # R included: the game reads R (local.r.read)

DRAW, BALL = S('local.draw.call'), S('local.ball.call')
COMMIT, EXIT = S('local.match.commit'), S('local.match.exit')
SCENE = S('local.scene.start')
XOR_LO, XOR_HI = S('local.xor.loops'), S('local.xor.end')
CELL_LO, CELL_HI = S('local.cell.paint'), S('local.cell.end')
CELL_STORE = CELL_LO + 8                # the first of its six stores
BALL_LO, BALL_HI = S('local.ball.loop'), S('local.ball.end')
RECS, ROWS = S('figure.table'), S('local.draw.rows')
B_SCR, S_SCR = S('local.ball.screen'), S('local.shadow.screen')
B_GFX, S_GFX = S('local.ball.gfx'), S('local.shadow.gfx')
PICS, ARMS, BALL_IMG, SCROLL = S('local.picture.table'), S('local.arms.table'), S('local.ball.image'), S('local.scroll')
TAIL = S('start.tail')
ISR_STACK = range(0x5E4B, 0x5E90)       # not-address: the handler's own stack
ISR_DEPTH = 96                          # not-address: stack bytes below SP an interrupted hook may leave different
PAINT, EDGE, KEY = S('local.draw.paint'), S('local.draw.edge'), S('local.draw.key')
NEW, OLD = S('local.draw.new'), S('local.draw.old')
PITCH_INK = S('local.pitch.ink')         # the pitch's own ink, set from the team menu's choice
VIEW_ROWS = range(4, 23)                # not-address: colour rows of the playing view between the crowd and the score line
STACK_TOP = S('local.stack')            # the match loop's stack: what lies below it is dead at the commit
TAIL_N = 60                             # not-address: the tail's free bytes (write-first in the recording and a free run)
NOPS_WANT = {'xor': (0x12, 32), 'cell': (0x77, 6), 'ball': (0x12, 4)}   # not-address: opcode and store count per range
ROM_ORG = 0x2300                        # not-address: the alt ROM image's hook origin (asm ROM_ORG)
ALT_PAGE, ALT_BANK = 24, 12             # not-address: alt ROM image 1's 8K pages, their 16K bank
STPAGE, ST_BANK, GAMEPAGE = 26, 13, 11  # not-address: hook RAM page (asm STPAGE), its bank, MMU3's game page
ST = 0x6000                             # not-address: MMU3's window (asm ST)
V_BUP = 20                              # not-address: hook RAM offset (asm): ball and shadow patterns are up
ST_N = 0x2000                           # not-address: the page's size
FIG, ENT, NENT, NFIG = 0x400, 32, 19, 17        # not-address: entry table offset in the page, entry size, entries, figures
BALL_E, SHAD_E = 17, 18                 # not-address: ball and shadow entries
E_SHOWN, V_BAD, V_TOFF, V_TBALL = 3, 22, 28, 30  # not-address: entry field, hook RAM offsets (asm)
PTGT, KIDX, BIDX, ROWK, ULA8, KBASE = 0x140, 0x200, 0x300, 0x380, 0x390, 0x3A0   # not-address: tables in the page (asm)
EDGEADD, TTAB = 0x144, 0x1200           # not-address: the draw's pace targets in the page (asm)
PACE_DEBT = 0x1D0 + 4                   # not-address: the pace library's debt in the page (asm HLIB_V_PACE + 4)
FRAME_T = 70908                         # not-address: T a 128K frame
DESC, DLEN = 0x800, 12                  # not-address: picture descriptions in the page (asm DESC)
LIB_PAGE = 28                           # not-address: the picture library's first page (asm LIBPAGE)
NPIC, NLEGS, NARMS, NROWS = 116, 72, 18, 12      # not-address: whole pictures, legs, raised arms, palette rows (asm)
PROWS, AROWS, LROWS = 28, 18, 14        # not-address: rows of a picture, of raised arms, of the legs under them
BODY, INSIDE, OUTLINE, SOCKS = 1, 2, 3, 4        # not-address: palette entries of every figure's row
SHIRT = 18                              # not-address: a picture's rows above the legs: slits of 1 or 2 pixels there are inside
TEAMS = ('team_1', 'team_2')
INK8 = (0x00, 0x03, 0xE0, 0xE3, 0x1C, 0x1F, 0xFC, 0xFF)      # not-address: the eight bright inks as RRRGGGBB
LINE8 = (0xFF, 0, 0, 0, 0, 0, 0, 0)     # not-address: strip ink -> colour of inside and outline: black, white in a black strip
FREE11 = (0x03, 0xE0, 0xE3, 0x1C, 0x1F, 0xFC, 0xFF, 0x92, 0x02, 0x88, 0xFA)      # not-address: entries 5-15, for painting
T_LINE = 228                            # not-address: T a video line, 128K timing
# The original's time of the ball draw, T at 3.5 MHz, shadow not shown / shown: the mean over the recording's first 9000
# frames (3,450 draws, interrupts inside them included). The XOR draw's time is worked out at build time (draw_times).
BALL_T = (1968, 2056)
ISR_T = 2043                            # not-address: T the game's interrupt handler takes (median of 1,984 draws it fell into)
WINDOW_T = 650                          # not-address: T a pace window's entry, exit and last poll take outside it (measured)
REC = 27                                # not-address: bytes a figure record
BANK_N = hwaddr.BANK_SIZE
MAX_CLEARANCE = 64                      # not-address: stack bytes below SP a hook may leave different
SCREEN_END = hwaddr.ATTR + hwaddr.ATTR_SIZE
KINDS = {DRAW: 'p', BALL: 'b', COMMIT: 'c', EXIT: 'x', SCENE: 's'}
INTERIORS = {a + k: a for a in KINDS for k in (1, 2)}
PCS = set(KINDS) | set(INTERIORS)


def load_profile():
    return enginekit.load_profile(ENGINE)


class _View:
    """A 64K view the sites table reads (the converter's snapshot carries no machine field)."""
    machine = '128K'

    def __init__(self, flat):
        self.memory = bytes(hwaddr.SCREEN) + bytes(flat)


def _paged(snap):
    return snap.port7ffd & 7 if snap.is128 else 0


def flat_of(snap):
    return bytes(snap.banks[5]) + bytes(snap.banks[2]) + bytes(snap.banks[_paged(snap)])


def is_international_match_day(snap):
    if getattr(snap, 'machine', None) is None and hasattr(snap, 'banks'):
        snap = _View(flat_of(snap))
    return T.accepts(snap)


def nop_sites(peek):
    """The screen and cell stores, found by instruction (never typed in): {address: original opcode}."""
    out = {}
    for key, lo, hi in (('xor', XOR_LO, XOR_HI), ('cell', CELL_LO, CELL_HI), ('ball', BALL_LO, BALL_HI)):
        op, want = NOPS_WANT[key]
        mem = [0] * hwaddr.SCREEN + [peek(a) for a in range(hwaddr.SCREEN, 0x10000)]   # not-address: 64K
        a, got = lo, []
        while a < hi:
            text, n = simrun.disasm(mem, a)
            if n == 1 and mem[a] == op:
                got.append(a)
            a += n
        if len(got) != want:
            raise ValueError('%s stores: %d found, %d expected' % (key, len(got), want))
        out.update({x: op for x in got})
    return out


# ---- the picture library -------------------------------------------------------------------------------------------------

def _bits(get, a, rows):
    """A picture of rows x 2 bytes -> {(x, y)} of its set dots, y from the top."""
    return {(x, y) for y in range(rows) for x in range(16) if (get(a + 2 * y) << 8 | get(a + 2 * y + 1)) >> (15 - x) & 1}


def inside(body, shirt):
    """The dots inside a figure: what no way leads to from around it (up, down, left, right). Above row `shirt` a slit of one
    or two dots between body dots of its row, or one dot between two of its column, is a drawn line, not a gap: closed.
    Below it (the legs) an open gap stays a gap: see-through."""
    if not body:
        return set()
    xs, ys = [x for x, _ in body], [y for _, y in body]
    x0, x1, y0, y1 = min(xs) - 1, max(xs) + 1, min(ys) - 1, max(ys) + 1
    box = {(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)}
    slit = {(x, y) for x, y in box - body if y < shirt and (
        (x, y - 1) in body and (x, y + 1) in body
        or any((x - k - 1, y) in body and (x - k + w, y) in body for w in (1, 2) for k in range(w)))}
    wall, seen, todo = body | slit, {(x0, y0)}, [(x0, y0)]
    while todo:
        x, y = todo.pop()
        for q in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if q in box and q not in seen and q not in wall:
                seen.add(q)
                todo.append(q)
    return box - seen - body


def parts(body, solid, socks=1000):     # not-address: no row is 1000
    """-> {(x, y): palette entry} of a figure: socks from row `socks` down."""
    out = {d: OUTLINE for d in figoutline.outline(body | solid)}
    out.update({d: INSIDE for d in solid})
    out.update({(x, y): SOCKS if y >= socks else BODY for x, y in body})
    return out


def _tile(px, ox, oy):
    dot = lambda x, y: px.get((ox + x, oy + y), 0)       # noqa: E731
    return bytes(dot(x, y) << 4 | dot(x + 1, y) for y in range(16) for x in range(0, 16, 2))


class Library:
    """Every picture of the two tables, cut into 16 x 16 tiles round its own dots (outline included).
    pix[i]: {(x, y): entry}, x from the picture's left column, y from its bottom row (0; above it below 0); desc: the
    hooks' descriptions; tiles: one team's tiles; i = 0-115 whole pictures, 116-187 legs, 188-205 raised arms."""

    def __init__(self, peek):
        P = [_bits(peek, PICS + 2 * PROWS * p, PROWS) for p in range(NPIC)]
        self.body = [{(x, y - PROWS + 1) for x, y in b} for b in P]
        self.arms = [_bits(peek, ARMS + 2 * AROWS * q, AROWS) for q in range(NARMS)]
        sock = PROWS - 8                         # not-address: the game paints the bottom colour cell in the socks' ink
        whole = [parts(P[p], inside(P[p], SHIRT), sock) for p in range(NLEGS)]
        for p in range(NLEGS, NPIC, 2):          # a dive: two halves side by side, one picture
            b = P[p] | {(x + 16, y) for x, y in P[p + 1]}
            px = parts(b, inside(b, PROWS))
            cut = 99 if not P[p + 1] else -99 if not P[p] else 16   # not-address: an empty half: all of it to the other
            whole += [{d: v for d, v in px.items() if d[0] < cut}, {(x - 16, y): v for (x, y), v in px.items() if x >= cut}]
        top = PROWS - LROWS
        legs = []
        for p in range(NLEGS):
            low = parts({d for d in P[p] if d[1] >= top}, {d for d in inside(P[p], SHIRT) if d[1] >= top}, sock)
            legs.append({d: v for d, v in low.items() if d[1] >= top})       # the raised arms' last row lies above
        self.pix = [{(x, y - PROWS + 1): v for (x, y), v in px.items()} for px in whole + legs]
        self.pix += [{(x, y - AROWS - LROWS + 1): v for (x, y), v in parts(b, inside(b, SHIRT)).items()} for b in self.arms]
        tiles, self.places, desc = [], [], bytearray()
        for px in self.pix:
            here, first = [], len(tiles)
            if px:
                x0, x1 = min(x for x, _ in px), max(x for x, _ in px)
                y0, y1 = min(y for _, y in px), max(y for _, y in px)
                for oy in range(y0, y1 + 1, 16):
                    for ox in range(x0, x1 + 1, 16):
                        t = _tile(px, ox, oy)
                        if any(t):
                            here.append((ox, oy, len(tiles)))
                            tiles.append(t)
            if len(here) > 4 or any(ox < -1 or oy > 0 for ox, oy, _ in here):
                raise ValueError('a picture does not fit its sprites')
            self.places.append(here)
            d = bytes([len(here)]) + first.to_bytes(2, 'little') + b'\0' + b''.join(bytes([ox + 1, -oy]) for ox, oy, _ in here)
            desc += d.ljust(DLEN, b'\0')
        self.count, self.desc = len(tiles), bytes(desc)
        ball = {(x, y) for y in range(5) for x in range(8) if peek(BALL_IMG - 9 + 2 * y) >> (7 - x) & 1}     # not-address: 5 rows
        small = [ball_row(peek, k) for k in range(3)]
        self.ball, self.small = ball, small
        tiles = 2 * tiles + [_tile(parts(ball, set()), -1, -1)] + [_tile({d: BODY for d in b}, -1, -1) for b in small]
        self.tiles = b''.join(tiles)
        n = hwaddr.BANK_SIZE
        self.banks = {LIB_PAGE // 2 + i: self.tiles[n * i:n * (i + 1)].ljust(n, b'\0') for i in range((len(self.tiles) + n - 1) // n)}


def ball_row(peek, k):
    """Shadow k at shift 0: 0 the ball's own bottom row, 1 and 2 the smaller ones."""
    return {(x, 0) for x in range(8) if peek(BALL_IMG + 2 * k - 1) >> (7 - x) & 1}


_LIBRARY = {}


def library(peek):
    key = bytes(peek(a) for a in range(PICS, ARMS + 2 * AROWS * NARMS)) + bytes(peek(a) for a in range(BALL_IMG - 9, BALL_IMG + 5))
    if key not in _LIBRARY:
        _LIBRARY[key] = Library(peek)
    return _LIBRARY[key]


def _screen(y, x):
    """Screen address of pixel row y, column x."""
    return hwaddr.SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x


_DRAWS = {}


def set_draw(o, R, d, clr, mode, dy, dx, rn, edge):
    """Make the memory o and the registers R the inputs of one XOR draw of class (d, clr, mode, rn, edge) at
    local.draw.call for the record in IX: the new place in a middle column, the old one dy rows up and dx columns left."""
    ix = R[8] << 8 | R[9]
    y, rows = 152 + rn, 32 if clr else 28       # not-address: a place in the view, clear of its edges
    new, old = _screen(y, 14), _screen(y - dy, 14 - dx)         # not-address: a middle column
    first, second = (old, new) if d == 7 else (new, old)        # not-address: DE, DE'
    o[PAINT:PAINT + 12] = bytes((255 * (mode & 1), 2, edge, 7, 0, new & 255, new >> 8, old & 255, old >> 8, 0,
                                 5 if d == 7 else d, rows | clr << 7))
    o[ix + 7], o[ix + 25] = y - 40 & 255, (mode >> 1) << 7
    R[2], R[3], R[4], R[5], R[6], R[7] = rows, 0, first >> 8, first & 255, 0xB7, 3      # not-address: an image buffer
    R[18], R[19], R[20], R[21], R[22], R[23] = 0, 0, second >> 8, second & 255, 0xB6, 0xA3      # not-address: the other


def draw_times(flat):
    """The original's time of the XOR draw (the CALL at local.draw.call to its return, interrupts left out), measured by
    running the dump's own routine once for every class that sets it: -> {(d, clr, mode, rows, col, rn, edge): T}.
    d 1-6 the dispatch (local.draw.key: old + new columns), 7 dispatch 5 with the new image the narrower one (IX+2 < 3:
    the game then hands the draw the two places the other way round, DE the old one); clr the clear bit of local.draw.rows (32 rows, else 28); mode = 2 x the old image
    painted (IX+25 bit 7) + the new one paints (local.draw.paint bit 7); rows 0 same pixel row as the old place, 1 one
    lower, 2 one higher, 3 further; col 0 / 1 the same / another column (mode 2 paints the old image one column to the
    left: there the same column means new = old - 1); rn the new place's row in its character; edge: local.draw.edge 1.
    The image bytes are not read for timing, so no recording is needed."""
    from .simpool import machine
    key = hashlib.md5(bytes(flat)).digest()
    if key in _DRAWS:
        return _DRAWS[key]
    Sim = _rw()
    base = bytearray(hwaddr.SCREEN) + bytearray(flat)
    ix, sp = RECS, STACK_TOP - 2                # not-address: a return address below the match loop's stack
    out = {}

    def run(d, clr, mode, dy, dx, rn, edge):
        o = bytearray(base)
        R = list(Sim(bytearray(0x10000), {}).registers)
        R[8], R[9], R[12] = ix >> 8, ix & 255, sp
        set_draw(o, R, d, clr, mode, dy, dx, rn, edge)
        R[24], R[25], R[26] = DRAW, 0, 0
        so = machine(Sim, o, list(R), 'o', copy=True)
        if not _run(so, lambda r: r[24] == DRAW + 3 and r[12] == sp, 200000):     # not-address: instruction budget
            raise ValueError('the XOR draw did not return')
        return so.registers[25]
    for d in range(1, 8):
        for clr in (0, 1):
            for mode in range(4):
                for rows, dys in enumerate(((0,), (1,), (-1,), (9, -9))):
                    for col, dx in enumerate((-1, 0) if mode == 2 else (0, 1)):
                        for rn in range(8):
                            t = [run(d, clr, mode, dy, dx, rn, 0) for dy in dys]
                            out[d, clr, mode, rows, col, rn, 0] = sum(t) / len(t)
    for mode in range(4):
        out[6, 0, mode, 0, 0, 7, 1] = run(6, 0, mode, 0, -1 if mode == 2 else 0, 7, 1)
    _DRAWS[key] = out
    return out


def draw_class(mem, ix):
    """The class of the draw about to run for record IX, as the hook reads it: (d, clr, mode, rows, col, rn, edge)."""
    new, old = mem[NEW] | mem[NEW + 1] << 8, mem[OLD] | mem[OLD + 1] << 8
    mode = (mem[ix + 25] >> 7) * 2 + (mem[PAINT] >> 7)
    rows = {0: 0, 1: 1, -1: 2}.get(_y_of(new) - _y_of(old), 3)
    col = int((new & 31) + (mode == 2) != old & 31)
    d = min(max(mem[KEY], 1), 6)
    if d == 5 and mem[ix + 2] < 3:              # not-address: the new image's columns
        d = 7
    return (d, mem[ROWS] >> 7, mode, rows, col, new >> 8 & 7, int(mem[EDGE] == 1))


def target(t):
    """A draw's time -> its pace target byte: (the time with the interrupts that fall into it - WINDOW_T) in 1/4 lines."""
    from .hooklib import lines16
    return min(255, max(0, (lines16(round(t * (1 + ISR_T / FRAME_T)) - WINDOW_T, T_LINE) + 2) // 4))   # not-address: a byte


def draw_table(flat):
    """-> (the hooks' table TTAB: a byte for (d, clr, mode, rows, col, rn); the 4 bytes by mode added for the edge mark)."""
    t = draw_times(flat)
    tab = bytes(target(t[d, clr, mode, rows, col, rn, 0]) for d in range(1, 8) for clr in (0, 1) for mode in range(4)
                for rows in range(4) for col in range(2) for rn in range(8))
    edge = bytes(target(t[6, 0, m, 0, 0, 7, 1]) - target(t[6, 0, m, 0, 0, 7, 0]) & 255 for m in range(4))
    return tab, edge


def ball_targets():
    """The ball's two pace targets (PTGT: shadow not shown, shown), 1/16 lines."""
    from .hooklib import lines16
    return [lines16(t - WINDOW_T, T_LINE) for t in BALL_T]


def state_page(lib, flat, lost=()):
    """The hook RAM page as the build loads it: entries hidden, tables, pace targets, the library's descriptions."""
    p = bytearray(ST_N)
    for k in range(NENT):
        p[FIG + k * ENT + E_SHOWN] = 0xFF
    p[V_TOFF:V_TOFF + 2], p[V_TBALL:V_TBALL + 2] = lib.count.to_bytes(2, 'little'), (2 * lib.count).to_bytes(2, 'little')
    for i, v in enumerate(ball_targets()):
        p[PTGT + 2 * i:PTGT + 2 * i + 2] = v.to_bytes(2, 'little')
    tab, p[EDGEADD:EDGEADD + 4] = draw_table(flat)
    p[TTAB:TTAB + len(tab)] = tab
    p[KIDX:KIDX + 256] = b'\xFF' * 256
    for k in range(NFIG):
        p[KIDX + (REC * k & 255)] = 0xFF if k in lost else k
    for shift in range(8):
        for k in range(3):
            p[BIDX + 14 * shift + 2 * k] = shift | k << 4            # not-address: 14 bytes an image of the ball
    p[ROWK:ROWK + NROWS] = b'\xFF' * NROWS
    p[ULA8:ULA8 + 16] = bytes(INK8) + bytes(LINE8)
    p[KBASE:KBASE + 22] = bytes(FREE11) * 2
    if DESC + len(lib.desc) > TTAB:
        raise ValueError('the picture descriptions reach the draw targets')
    p[DESC:DESC + len(lib.desc)] = lib.desc
    return bytes(p)


class Patch:
    name = 'International Match Day: players, keeper, ball and shadow -> hardware sprites (alt ROM hooks, MMU3 hook RAM, XOR stores NOPed)'

    def __init__(self, hooks=True, rom_code=None, keep_stores=False, lost=(), spoil=None, keep=()):
        self.hooks, self.lost, self.spoil, self.keep, self.lib = hooks, lost, spoil, keep, None
        self.prof = load_profile() if hooks else None
        self.rom_code = (rom_code or bytes.fromhex(self.prof['hooks']['rom'])) if hooks else b''
        self.syms = {k: int(v, 16) for k, v in self.prof['hooks']['syms'].items()} if hooks else {}
        self.stub_extra = bytes.fromhex(self.prof['hooks']['setup']) if hooks else b''
        self.setup_call = self.syms['setup'] if hooks else None
        self.hook_page_data = b''
        self.uses_printer_buffer = True         # the game reads 0x5B00 (A0): the tail goes elsewhere
        self.keep_printer_buffer = True
        self.keep_stores = keep_stores
        self.tail_addr = TAIL
        self.max_tail = TAIL_N
        self.regblock = ROM_ORG + len(self.rom_code)
        if self.regblock + 120 > 0x3D00:        # not-address: DivMMC traps from 0x3D00
            raise ValueError('ROM hooks too long')
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (0x2000, 0x4000)          # not-address: size, mask or offset
        from skoolkit import ROM128
        rom = open(ROM128[1], 'rb').read()
        page = bytearray(rom[0x2000:0x4000])    # not-address: size, mask or offset
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        self.page = bytes(page)
        self.altrom_low = (ALT_PAGE + 1, rom[:8192])
        self.sites = []
        self.extra_banks = {}

    def hook_sites(self, ram):
        s = self.syms
        c = lambda t: b'\xCD' + t.to_bytes(2, 'little')
        peek = lambda a: ram[a - hwaddr.SCREEN]
        want = [(DRAW, c(s['e_pl'])), (BALL, c(s['e_ball'])), (COMMIT, c(s['e_commit'])), (EXIT, c(s['e_exit'])),
            (SCENE, c(s['e_scene']))]
        if not self.keep_stores:
            want += [(a, b'\x00') for a in sorted(nop_sites(peek)) if a not in self.keep]
        return [(a, bytes(ram[a - hwaddr.SCREEN:a - hwaddr.SCREEN + len(n)]), n) for a, n in want]

    def apply(self, snap):
        ram = bytearray(flat_of(snap))
        clean = bytes(ram)
        bad = T.check(_View(ram))
        if bad:
            raise ValueError('not the International Match Day dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        if self.hooks:
            self.stores = nop_sites(lambda a: ram[a - hwaddr.SCREEN])
            self.sites = self.hook_sites(ram)
            for a, old, new in self.sites:
                ram[a - hwaddr.SCREEN:a - hwaddr.SCREEN + len(new)] = new
            snap.banks[5] = bytes(ram[:BANK_N])
            snap.banks[2] = bytes(ram[BANK_N:2 * BANK_N])
            top = snap.banks[0]
            self.banks = [bytes(snap.banks[b]) for b in range(8)]     # what the handlers page in
            self.lib = library(lambda a: top[a - 0xC000] if a >= 0xC000 else ram[a - hwaddr.SCREEN])     # not-address: bank 0's place
            self.page0 = state_page(self.lib, clean, self.lost)
            self.extra_banks[ST_BANK] = self.page0 + bytes(ST_N)
            self.tiles = bytearray(self.lib.tiles)
            if self.spoil:                              # a negative control's damage
                self.spoil(self.lib, self.tiles)
            n = BANK_N
            self.extra_banks.update({b: bytes(self.tiles[n * i:n * (i + 1)]).ljust(n, b'\0') for i, b in enumerate(sorted(self.lib.banks))})
        self.extra_banks[ALT_BANK] = self.page + self.altrom_low[1]


class PlainPatch(Patch):
    name = 'International Match Day plain conversion (alt ROM = Sinclair ROM 1)'

    def __init__(self):
        Patch.__init__(self, hooks=False)


# ---- the Next side and one hook event ------------------------------------------------------------------------------------

def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


def alt_of(patch):
    alt = bytearray(hwaddr.SCREEN)
    alt[:0x2000] = patch.altrom_low[1]          # not-address: size, mask or offset
    alt[0x2000:hwaddr.SCREEN] = patch.page      # not-address: size, mask or offset
    return alt


class Ns:
    """The Next side that lasts from event to event: sprites, patterns, palette, NextRegs, the hook RAM page."""

    def __init__(self, patch):
        self.attrs = [[0] * 5 for _ in range(128)]
        self.pattern = bytearray(16384)         # not-address: size, mask or offset
        self.nr = {7: 0, 0x15: 0}
        self.page = bytearray(patch.page0)
        self.lib = patch.tiles
        self.pal = [0] * 224 + list(patch.stub_extra[-32:])      # not-address: rows 14 and 15 from the loader's setup
        self.pace = collections.Counter()

    def copy(self):
        q = Ns.__new__(Ns)
        q.attrs = [list(a) for a in self.attrs]
        q.pattern, q.nr, q.page = bytearray(self.pattern), dict(self.nr), bytearray(self.page)
        q.lib, q.pal = self.lib, list(self.pal)
        q.pace = collections.Counter()
        return q


class _Next(hooklib.NextModel):
    """NextModel plus MMU3 (the hook RAM page and the library's pages in the simulator's 0x6000-0x7FFF) and the sprite palette."""

    def __init__(self, sim, ns, **kw):
        hooklib.NextModel.__init__(self, sim, **kw)
        self.ns, self.at3, self.under, self.bad = ns, GAMEPAGE, None, []

    @property
    def mapped(self):
        return self.at3 != GAMEPAGE

    def nextreg(self, reg, v):
        ns = self.ns
        if reg == 0x53:                         # not-address: NextReg MMU3
            m, was = self.sim.memory, self.at3
            if was == GAMEPAGE:
                self.under = bytes(m[ST:ST + ST_N])
            elif was == STPAGE:
                ns.page[:] = m[ST:ST + ST_N]
            n = ST_N * (v - LIB_PAGE)
            if v == STPAGE and was != STPAGE:
                m[ST:ST + ST_N] = ns.page
            elif v == GAMEPAGE and was == STPAGE:
                m[ST:ST + ST_N] = self.under
            elif was == STPAGE and 0 <= n < len(ns.lib):
                m[ST:ST + ST_N] = bytes(ns.lib[n:n + ST_N]).ljust(ST_N, b'\0')
                ns.pace['library pages'] += 1
            else:
                self.bad.append((v, was))
            self.at3 = v
        elif reg == 0x41:                       # not-address: NextReg palette value
            if ns.nr.get(0x43, 0) != 0x20:      # not-address: sprite palette, auto-increment
                self.bad.append(('palette', ns.nr.get(0x43)))
            i = self.nr.get(0x40, 0)            # not-address: NextReg palette index
            ns.pal[i], self.nr[0x40] = v, i + 1 & 255
        hooklib.NextModel.nextreg(self, reg, v)


def flat64(M):
    return bytearray(b''.join(bytes(M.memory[i]) for i in range(4)))


def patched_mem(patch, mem, alt):
    p = bytearray(mem)
    p[0:hwaddr.SCREEN] = alt
    for a, old, new in patch.sites:
        p[a:a + len(new)] = new
    return p


def _run(sim, stop, limit=3000000):   # not-address: instruction budget
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while not stop(R):
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return False
    return True


SITE_BYTES = set()


def _accept(sim):
    """The CPU takes an IM 2 interrupt before the next instruction."""
    R, m = sim.registers, sim.memory
    sp = R[12] = (R[12] - 2) & 0xFFFF
    m[sp], m[(sp + 1) & 0xFFFF] = R[24] & 255, R[24] >> 8
    v = R[14] << 8 | 0xFF                       # not-address: the bus byte
    R[24] = m[v] | m[(v + 1) & 0xFFFF] << 8
    R[26], R[15] = 0, R[15] & 0x80 | (R[15] + 1) & 0x7F


def _paging(sim, banks, held):
    """The interrupt handlers' OUT (C),A to port 0x7FFD, before it runs: the bank at 0xC000 in the flat memory (the game has
    bank 0 there at every hook). held: the banks as this run left them."""
    R, m = sim.registers, sim.memory
    pc = R[24]
    if m[pc] != 0xED or m[(pc + 1) & 0xFFFF] != 0x79 or (R[2], R[3]) != (0x7F, 0xFD):   # not-address: the port
        return
    was, new = held.get('at', 0), R[0] & 7
    if new != was:
        held[was] = bytes(m[0xC000:0x10000])                       # not-address: the paged bank
        m[0xC000:0x10000] = held.get(new, banks[new])              # not-address: the paged bank
        held['at'] = new


def hook_event(patch, kind, pc, mem, R, ns, alt, Sim, speed=0, irq=None, trace=None):
    """Run the original and the patched game from one state to the site's return (pc + 3, same SP).
    irq: an interrupt, taken by the original at the site and by the patched game before its instruction number irq; trace:
    a list, gets (PC, IFF) before every instruction of the patched run.
    -> (failures, original memory after, patched memory after)."""
    from .simpool import machine
    f = []
    sp0, back = R[12], pc + 3

    def stop(r):
        return r[24] == back and r[12] == sp0
    o = bytearray(mem)
    o[0:hwaddr.SCREEN] = alt
    so = machine(Sim, o, list(R), 'o', copy=True)
    if irq is not None:
        held, n = {}, 0
        _accept(so)
        while not stop(so.registers) and n < 3000000:          # not-address: instruction budget
            _paging(so, patch.banks, held)
            so.opcodes[so.memory[so.registers[24]]]()
            n += 1
    if not _run(so, stop):
        return ['original did not return'], None, None
    oa = bytes(so.memory)
    t_orig = so.registers[25] - R[25]
    sp = machine(Sim, patched_mem(patch, mem, alt), list(R), 'p', copy=True)
    ns.nr[7] = speed
    nm = _Next(sp, ns, speed=speed, t_line=228, lines=311)
    nm.attrs, nm.pattern, nm.nr = ns.attrs, ns.pattern, ns.nr
    low = [sp0]
    t0 = nm.now()
    try:
        n, ops, m, Rr = 0, sp.opcodes, sp.memory, sp.registers
        held = {}
        while not stop(Rr):
            if trace is not None:
                trace.append((Rr[24], Rr[26]))
            if irq is not None:
                if n == irq:
                    _accept(sp)
                _paging(sp, patch.banks, held)
            ops[m[Rr[24]]]()
            if irq is None and Rr[12] < low[0] and sp0 - Rr[12] < 0x8000:      # not-address: size, mask or offset
                low[0] = Rr[12]
            n += 1
            if n > 3000000:                                    # not-address: instruction budget
                return ['patched did not return'], None, None
    except Exception as e:                                     # a model failure is a failure of the case
        return ['patched code raised %s' % str(e)[:80]], None, None
    ns.pace[kind] += nm.now() - t0
    ns.pace[kind + '#'] += 1
    ns.pace[kind + 'o'] += t_orig
    pa = bytes(sp.memory)
    ro, rp = so.registers, sp.registers
    diff = [k for k in CMP if ro[k] != rp[k]]
    if diff:
        f.append(('registers differ', diff, [ro[k] for k in diff], [rp[k] for k in diff]))
    if sp0 - low[0] > MAX_CLEARANCE:
        f.append(('hook stack too deep', sp0 - low[0]))
    if ns.nr[7] != speed:
        f.append(('speed not restored', ns.nr[7], speed))
    if nm.mapped or nm.bad:
        f.append(('hook RAM page left mapped or mapped twice', nm.mapped, nm.bad[:2]))
    md, kept = [], 0
    for a in range(hwaddr.SCREEN, 0x10000):                    # not-address: 64K
        if oa[a] == pa[a]:
            continue
        if 0 < (sp0 - a) & 0xFFFF <= (MAX_CLEARANCE if irq is None else ISR_DEPTH) or a in SITE_BYTES:
            continue
        if irq is not None and a in ISR_STACK:
            continue
        if kind in 'pb' and hwaddr.SCREEN <= a < SCREEN_END and pa[a] == mem[a]:
            kept += 1                                          # a figure byte or cell the original drew: left alone
            continue
        md.append(a)
    if md:
        f.append(('memory differs', len(md), ['%04X' % a for a in md[:4]]))
    wrote = [a for a in range(hwaddr.SCREEN, SCREEN_END) if pa[a] != mem[a]]
    if wrote:
        f.append(('patched hook wrote the screen', len(wrote), '%04X' % wrote[0]))
    if kind in 'sx' and ns.nr.get(0x15, 0) & 1:
        f.append('sprites left on over a full-screen scene')
    if ns.page[V_BAD]:
        f.append(('no free pattern set', ns.page[V_BAD]))
    ns.kept = kept
    ns.cells = sum(1 for a in range(hwaddr.ATTR, SCREEN_END) if oa[a] != mem[a])
    return f, oa, pa


# ---- what the sprites must show (the design, from the game's own memory at the event) ------------------------------------

def _y_of(a):
    """Screen address -> pixel row."""
    return ((a >> 8) & 7) | ((a >> 2) & 0x38) | (((a >> 8) << 3) & 0xC0)


def team_of(mem, k):
    """The team whose library a record shows (asm .tk)."""
    if k < 16:                                  # not-address: a record's number
        return k >> 3
    return 1 if (mem[RECS + 14] ^ mem[RECS + REC * k + 14]) & 7 else 0


def place(mem, ix):
    """(x of the picture's left column, y of its bottom row) on the screen, from the record."""
    x = (mem[ix + 5] | mem[ix + 6] << 8) - 8 - (mem[SCROLL] | mem[SCROLL + 1] << 8) & 0xFFFE       # not-address: 16 bits, even
    return x - 0x10000 if x & 0x8000 else x, mem[ix + 7] + 40        # not-address: the view's first row


def game_dots(mem, ix, hl):
    """The dots of the new image the draw at local.draw.call puts on the screen for record IX, from the game's own buffer: its
    last byte is the record's +20 (bit 5 of +0 clear) or +22 (set); on the bottom-edge path (bit 6 set) the copy the game
    rebuilt and hands the draw in HL, less the columns cut at the right (proved on the whole recording's draws)."""
    rec = mem[ix:ix + REC]
    cols, a = rec[2], rec[8] | rec[9] << 8
    col, rows = a & 31, min(mem[ROWS] & 127, 32)
    left = col - 2 if cols < 3 and col < 16 else col - (cols - 1)
    yb = rec[7] + 40                            # not-address: the view's first row
    if rec[0] & 0x40:
        p = hl + (3 - cols if cols < 3 and col >= 16 else 0)
        rows, yb = rows - (yb - _y_of(a)), _y_of(a)
    else:
        p = (rec[22] | rec[23] << 8) if rec[0] & 0x20 else (rec[20] | rec[21] << 8)
    return {(left * 8 + 8 * j + i, yb - r) for r in range(rows) for j in range(3) for i in range(8)
            if mem[p - 3 * r - 2 + j & 0xFFFF] >> (7 - i) & 1}


def on_screen(dots):
    return {d for d in dots if 0 <= d[0] < 256 and 0 <= d[1] < 192}          # not-address: the screen in pixels


def figure_image(lib, mem, ix):
    """What the sprites must show for record IX: (key, {(x, y): (entry, colour)}, picture) or None (nothing on the screen)."""
    rec = mem[ix:ix + REC]
    if not rec[2]:
        return None
    x0, yb = place(mem, ix)
    p, q = rec[3], rec[16]
    px = dict(lib.pix[NPIC + NLEGS + q], **{}) if rec[0] & 1 else {}
    px.update(lib.pix[NPIC + p if rec[0] & 1 else p])
    s, line = INK8[rec[14] & 7], LINE8[rec[14] & 7]
    rgb = {BODY: s, INSIDE: line, OUTLINE: line, SOCKS: INK8[rec[15] & 7]}
    return yb, {(x0 + x, yb + y): (v, rgb[v]) for (x, y), v in px.items()}, (p, x0, mem[ix + 5] | mem[ix + 6] << 8)


def small_image(mem, scr, gfx, rows, shadow):
    """The ball or its shadow from the game's own shifted image, the ball with its outline."""
    a = mem[scr] | mem[scr + 1] << 8
    if not hwaddr.SCREEN <= a < hwaddr.ATTR:
        return None
    p = mem[gfx] | mem[gfx + 1] << 8
    yb, left = _y_of(a), (a & 31) - 1
    body = {(left * 8 + 8 * j + i, yb - r) for r in range(rows) for j in (0, 1) for i in range(8)
            if mem[p - 2 * r - 1 + j & 0xFFFF] >> (7 - i) & 1}
    if shadow:
        return yb, {d: (BODY, 0) for d in body}, None
    return yb, {d: (v, 0xFF if v == BODY else 0) for d, v in parts(body, set()).items()}, None


def composite(model):
    """model: {entry: (key, pixels, picture)} -> {(x, y): (entry, colour)} on the screen, in the build's depth order."""
    order = []
    if SHAD_E in model:
        order.append(SHAD_E)
    keys = {k: v[0] for k, v in model.items()}
    if SHAD_E in model and BALL_E in model:
        keys[BALL_E] = keys[SHAD_E]
    order += sorted((k for k in model if k != SHAD_E), key=lambda k: (keys[k], k))
    out = {}
    for k in order:
        out.update(model[k][1])
    return {d: v for d, v in out.items() if 0 <= d[0] < 256 and 0 <= d[1] < 192}       # not-address: the screen in pixels


def sprite_pixels(ns):
    """{(x, y): (entry, colour)} of the shown sprites on the screen (sprite 127 in front)."""
    out = {}
    if not ns.nr.get(0x15, 0) & 1:
        return out
    for a in ns.attrs:
        if not a[3] & 0x80:
            continue
        X, Y = a[0] | (a[2] & 1) << 8, a[1] | (a[4] & 1) << 8
        base, row = (a[3] & 63) * 256 + (128 if a[4] & 0x40 else 0), a[2] & 0xF0
        for n, b in enumerate(ns.pattern[base:base + 128]):
            if b:
                y = ((Y + (n >> 3)) & 511) - 32
                for i, v in ((0, b >> 4), (1, b & 15)):
                    x = ((X + 2 * (n & 7) + i) & 511) - 32
                    if v and 0 <= x < 256 and 0 <= y < 192:      # not-address: the screen in pixels
                        out[(x, y)] = v, ns.pal[row + v]
    return out


def model_event(lib, model, kind, mem, R):
    """The design's model of the shown figures, updated at an event (before the code runs: the draw's inputs).
    -> the difference between the library's drawing and the dots the game itself draws (0)."""
    if kind == 'p':
        ix = R[8] << 8 | R[9]
        d = ix - RECS
        if 0 <= d < NFIG * REC and not d % REC:
            img = figure_image(lib, mem, ix)
            if img is None:
                model.pop(d // REC, None)
            else:
                model[d // REC] = img
                return len(on_screen(game_dots(mem, ix, R[6] << 8 | R[7])) ^ on_screen(k for k, v in img[1].items() if v[0] in (BODY, SOCKS)))
    elif kind == 'x':
        model.clear()
    return 0


def model_ball(model, mem):
    for k, scr, gfx, rows in ((BALL_E, B_SCR, B_GFX, 5), (SHAD_E, S_SCR, S_GFX, 1)):
        img = small_image(mem, scr, gfx, rows, k == SHAD_E)
        if img is None:
            model.pop(k, None)
        else:
            model[k] = img


def bare_figures(model, ns):
    """Figures with a dot on the screen that have no sprite shown."""
    on = ns.nr.get(0x15, 0) & 1
    return [k for k, v in model.items() if not (on and ns.page[FIG + ENT * k]) and on_screen(v[1])]


def split_dives(model):
    """1 when a diving keeper's two halves do not lie side by side (the outline is drawn for the two together). Judged by the
    places the game's own records held when each half was drawn: the game may draw one half a pass before the other while the
    pitch scrolls, and then its own screen, like the sprites, holds them a scroll step apart for that pass. Where each half's
    sprites then stand is judged against the game's own dots."""
    b = model.get(16)
    if not b or not b[1] or b[2][0] < NLEGS:       # an empty half may stand anywhere
        return 0
    p, _, x = b[2]
    mates = [v for k, v in model.items() if k < 16 and v[1] and v[2][0] == p ^ 1]
    return int(not any(v[0] == b[0] and v[2][2] - x == (16 if v[2][0] & 1 else -16) for v in mates)) if mates else 0


# ---- verify ---------------------------------------------------------------------------------------------------------------

class Enough(Exception):
    pass


class Checker:
    """One replay: at every hook site the original and the patched game from the same state (on_pc)."""

    def __init__(self, patch, collect=0, enough=0):
        self.patch, self.collect, self.enough = patch, collect, enough
        self.c, self.ex = collections.Counter(), collections.defaultdict(list)
        self.alt, self.Sim, self.ns = alt_of(patch), _rw(), Ns(patch)
        SITE_BYTES.clear()
        for a, _old, new in patch.sites:
            SITE_BYTES.update(range(a, a + len(new)))
        self.states, self.model, self.hits = [], {}, collections.Counter()
        self.frame, self.fr, self.pace = 0, collections.Counter(), collections.defaultdict(list)
        self.o = self.b = 0                     # running totals of the hook sites' T, original and build
        self.marks = []                         # settled() and the cell paints at every MARK_EVERY-th pass
        self.cells = {a for a in patch.stores if CELL_LO <= a < CELL_HI}    # the original's cell stores, watched in its run
        self.paint = {}                         # square outside the view -> (what its last cell paint left, what it covered)
        self.drawn = set()                      # figures drawn since the last commit
        self.times = collections.deque(maxlen=PACE_PASSES + 1)     # (hooks' T, original's) at every pass
        self.drift = 0                          # the worst T a pass over PACE_PASSES passes
        self.seen = spritecheck.Passes()

    def figures_seen(self, want, got):
        """The original's figures with a dot nothing in front covers, and those whose own such dots the shown sprites hold."""
        own = composite({k: (v[0], dict.fromkeys(v[1], k), v[2]) for k, v in self.model.items()})      # dot -> figure in front
        lost = {k for d, k in own.items() if got.get(d) != want[d]}
        self.seen.add(self.frame, own.values(), set(own.values()) - lost)

    def fail(self, k, info=()):
        self.c[k + '!'] += 1
        if len(self.ex[k]) < 5:
            self.ex[k].append((self.frame,) + tuple(info))
        if self.enough and sum(v for n, v in self.c.items() if n.endswith('!')) >= self.enough:
            raise Enough

    def painted(self, sim):
        """The original's cell paint about to store: A into (HL); remembered for the squares outside the playing view."""
        a = sim.registers[6] << 8 | sim.registers[7]
        if hwaddr.ATTR <= a < SCREEN_END:
            note_paint(self.paint, (a - hwaddr.ATTR) // 32, (a - hwaddr.ATTR) % 32, sim.memory[a], sim.registers[0])   # not-address: 32 squares a row

    def on_pc(self, pc, sim):
        if pc in self.cells:
            self.painted(sim)
            return
        self.hits[pc] += 1
        if pc in INTERIORS:
            return
        c, ns, model, kind = self.c, self.ns, self.model, KINDS[pc]
        R = list(sim.registers)
        mem = flat64(sim.memory)
        if c['collected ' + kind] < self.collect:
            c['collected ' + kind] += 1
            self.states.append((kind, pc, R, bytes(mem), ns.copy(), dict(model)))
        off = model_event(self.patch.lib, model, kind, mem, R)
        if off:
            self.fail('p: the library\'s picture is not the one the game draws', (off,))
        c['events ' + kind] += 1
        was, was_o = ns.pace[kind], ns.pace[kind + 'o']
        fl, oa, pa = hook_event(self.patch, kind, pc, mem, R, ns, self.alt, self.Sim)
        o, b = ns.pace[kind + 'o'] - was_o, ns.pace[kind] - was
        self.o, self.b = self.o + o, self.b + b
        self.fr['T'] += b - o
        self.fr[kind] += 1
        if oa is not None:
            if kind == 'b':
                model_ball(model, oa)
            if kind in 'pb' and not fl:
                c['screen bytes kept out'] += ns.kept
                c['visible colour cells the original draw wrote'] += ns.cells
            c['visible colour cells a converted hook wrote (figure colour)'] += sum(
                1 for a in range(hwaddr.ATTR, SCREEN_END) if pa[a] != mem[a])
        if kind == 'p':
            self.drawn.add(R[8] << 8 | R[9])
        elif kind == 'b':
            self.drawn.add(0)
        elif kind == 'c':
            self.drawn.clear()
            c['passes'] += 1
            self.paced()
            if not c['passes'] % MARK_EVERY:
                self.marks.append(settled(self.patch, mem) + (dict(self.paint),))
            bare = bare_figures(model, ns)
            c['figures shown'] += len(model)
            if bare:
                self.fail('c: a figure without its sprite', bare)
            if split_dives(model):
                self.fail('c: a diving keeper\'s halves apart')
        elif self.drawn:                        # the match left with figures drawn and no pass that shows them
            self.fail('%s: figures drawn, never shown' % kind, (len(self.drawn),))
            self.drawn.clear()
        if kind == 'c' and not fl:
            want, got = composite(model), sprite_pixels(ns)
            self.figures_seen(want, got)
            c['sprite pixels compared'] += len(set(want) | set(got))
            c['most figures'] = max(c['most figures'], len(model))
            c['most sprites'] = max(c['most sprites'], sum(1 for a in ns.attrs if a[3] & 0x80))
            c['visible colour cells checked'] += len({(x >> 3, y >> 3) for x, y in want})
            if set(want) != set(got):
                fl.append(('sprite pixels differ from the figures', len(set(want) - set(got)), len(set(got) - set(want))))
            else:
                bad = sum(1 for k in want if want[k] != got[k])
                c['pixel colours checked'] += len(want)
                if bad:
                    fl.append(('sprite pixel colours differ from the figures', bad))
        for k in fl:
            self.fail('%s: %s' % (kind, k[0] if isinstance(k, tuple) else k), k[1:] if isinstance(k, tuple) else ())

    def paced(self):
        """Over every PACE_PASSES passes the draw, ball and commit hooks take the original's time (interrupts' share
        added to its draws and balls)."""
        p = self.ns.pace
        self.times.append((p['p'] + p['b'] + p['c'], (p['po'] + p['bo']) * (1 + ISR_T / FRAME_T) + p['co']))
        if len(self.times) > PACE_PASSES:
            (b0, o0), (b1, o1) = self.times[0], self.times[-1]
            d = abs((b1 - b0) - (o1 - o0)) / PACE_PASSES
            self.drift = max(self.drift, d)
            if d > PACE_BOUND:
                self.fail('c: the hooks\' time drifts from the original\'s', (int((b1 - b0) - (o1 - o0)) // PACE_PASSES,))

    def frame_end(self, sim):
        self.frame += 1
        for k in ('T', 'p', 'c'):
            self.pace[k].append(self.fr[k])
        self.fr.clear()


MARK_EVERY = 10                         # not-address: passes
PACE_PASSES, PACE_BOUND = 60, 1500      # not-address: passes; T a pass (of about 87,500) the hooks may differ over them
DRAW_BOUND = 300                        # not-address: T a draw hook may differ from the original's in the unit cases


def stores_of(patch):
    """The one-byte stores the build blanks: {address: original byte}."""
    return {a: old[0] for a, old, new in patch.sites if new == b'\0'}


def settled(patch, mem):
    """At a commit -> (digest of what must be the same with and without the figures' screen stores: all RAM above the screen but
    the stores themselves and the dead stack, and paper and brightness of every square; the squares outside the playing view)."""
    m = bytearray(mem)
    for a in patch.stores:
        m[a] = 0
    m[STACK_TOP - MAX_CLEARANCE:STACK_TOP] = bytes(MAX_CLEARANCE)
    outside = m[hwaddr.ATTR:hwaddr.ATTR + 32 * VIEW_ROWS[0]] + m[hwaddr.ATTR + 32 * VIEW_ROWS[-1] + 32:SCREEN_END]      # not-address: 32 squares a row
    return hashlib.md5(m[SCREEN_END:] + bytes(v & 0xF8 for v in m[hwaddr.ATTR:SCREEN_END])).digest(), bytes(outside)


def note_paint(paint, row, col, held, new):
    """One cell paint of the original on a square outside the view (the crowd rows above it, the score line below), into paint:
    {index in settled()'s outside squares: (the value the paint left, the game's own value it covered)}."""
    if row in VIEW_ROWS:
        return
    i = 32 * (row if row < VIEW_ROWS[0] else row - len(VIEW_ROWS)) + col        # not-address: 32 squares a row
    last, covered = paint.get(i, (None, None))
    paint[i] = new, covered if held == last else held


def crowd_wrong(was, now, paint):
    """Squares outside the view that the build has wrong: was (original's) and now (build's) differ, except where the original's
    own cell paint spoilt the square (it still holds what the paint left) and the build holds the value the paint covered."""
    return sum(1 for i, (v, w) in enumerate(zip(was, now)) if v != w and paint.get(i) != (v, w))


def squares(patch, rzx_path, marks, stop=None):
    """The build's own screen: the recording played with only the build's blanked stores (a NOP is one fetch like the store it
    replaces, so the recording stays in step). At every pass each square of the playing view must hold the pitch's own ink, and
    everything else must be as in the original run (marks), crowd, clock and score included: the game never reads a figure's dot or
    colour back. Outside the view the original's cell paint also reaches the crowd (a player near the top) and leaves it spoilt;
    there the build must hold the crowd's own colours (crowd_wrong). -> Counter"""
    from . import rzx as RZ
    c, st = collections.Counter(), {'frame': 0}
    blank = stores_of(patch)

    def on_pc(pc, sim):
        c['passes on the build\'s screen'] += 1
        mem = flat64(sim.memory)
        ink = mem[PITCH_INK]
        for row in VIEW_ROWS:
            cells = mem[hwaddr.ATTR + 32 * row:hwaddr.ATTR + 32 * row + 32]        # not-address: 32 squares a row
            c['pitch squares checked'] += 32
            c['pitch squares tinted!'] += sum(1 for v in cells if v & 7 != ink)
        n = c['passes on the build\'s screen']
        if not n % MARK_EVERY and n // MARK_EVERY <= len(marks):
            c['states compared'] += 1
            was, now = marks[n // MARK_EVERY - 1], settled(patch, mem)
            if now[0] != was[0]:
                c['the game reads a blanked dot or colour back!'] += 1
            c['crowd or score squares changed!'] += crowd_wrong(was[1], now[1], was[2])
            c['crowd squares the original spoils, kept whole'] += sum(1 for v, w in zip(was[1], now[1]) if v != w)

    def frame_end(sim):
        if not st['frame']:
            for a, old in blank.items():
                if sim.memory[a] != old:
                    raise ValueError('no store at %04X' % a)
                sim.memory[a] = 0
        st['frame'] += 1
    _, err = RZ.trace(rzx_path, {COMMIT}, on_pc, stop=stop, on_frame_end=frame_end)
    if err:
        c['replay on the build\'s screen stopped: %s!' % err] += 1
    if c['passes on the build\'s screen'] // MARK_EVERY < len(marks):
        c['passes lost on the build\'s screen!'] += 1
    return +c


def hook_times(checker):
    """Running totals of the hooks' T for looppace: (original, build)."""
    return checker.o, checker.b


def verify(patch, rzx_path, stop=None, collect=0, progress=None, enough=0, seen=None):
    """Replay the original (C simulator); at every hook site run original and patched from the same state and compare
    registers (R included) and memory; at each commit compare the shown sprites' pixels and colours with the design's model of
    the figures drawn, whose body is the game's own image, and count figures without a sprite (0). enough: stop after so many
    failures (a broken build). -> (Counter, examples[, states]); failures end in '!'."""
    from . import rzx as RZ
    k = Checker(patch, collect, enough)
    k.seen = k.seen if seen is None else seen
    c, ns, hits = k.c, k.ns, k.hits
    try:
        fc, err = RZ.trace(rzx_path, PCS | k.cells, k.on_pc, stop=stop, on_frame_end=k.frame_end)
    except Enough:
        fc, err = k.frame, None
    if err:
        c['replay stopped: %s!' % err] += 1
    for a, b in INTERIORS.items():
        if hits[a] > hits[b] + 1:
            c['jump into a patched instruction (%X)!' % a] += 1
    if not enough and k.marks:
        c.update(squares(patch, rzx_path, k.marks, stop=stop))
    c['frames'] = fc
    c['worst drift T a pass, 60 passes'] = int(k.drift)
    c['hooks never run'] = sum(1 for a in KINDS if not hits[a])
    c['pattern sets short'] = ns.page[V_BAD]
    for n in 'pbcxs':
        if ns.pace[n + '#']:
            c['hook T/call %s' % n] = int(ns.pace[n] / ns.pace[n + '#'])
            c['extra T/call %s' % n] = int((ns.pace[n] - ns.pace[n + 'o']) / ns.pace[n + '#'])
    if k.pace['T']:
        c['extra T a frame mean'] = int(sum(k.pace['T']) / len(k.pace['T']))
        c['extra T a frame worst'] = int(max(k.pace['T']))
    if progress:
        progress(fc, c)
    return (c, dict(k.ex), k.states) if collect else (c, dict(k.ex))


# ---- unit cases and broken builds ----------------------------------------------------------------------------------------

def unit_tests(patch, states, neg=None):
    """Every collected state again at the four speeds (speed given back, registers, memory, pixels at commits)."""
    c = collections.Counter()
    alt = alt_of(patch)
    Sim = _rw()
    SITE_BYTES.clear()
    for a, old, new in patch.sites:
        SITE_BYTES.update(range(a, a + len(new)))
    for kind, pc, R, mem, ns0, model0 in states:
        for speed in hooklib.CLOCKS:
            ns = ns0.copy()
            model = dict(model0)
            model_event(patch.lib, model, kind, mem, R)
            fl, oa, pa = hook_event(patch, kind, pc, bytearray(mem), R, ns, alt, Sim, speed=speed)
            c['cases'] += 1
            if kind == 'c' and not fl and composite(model) != sprite_pixels(ns):
                fl.append('sprite pixels differ from the figures')
            for k in fl:
                c['%s at speed %d: %s!' % (kind, speed, k[0] if isinstance(k, tuple) else k)] += 1
    isr_cases(patch, states, c, alt, Sim)
    crowd_cases(c)
    dive_cases(c)
    time_cases(patch, states, c, alt, Sim)
    draws, shows = ([v for v in states if v[0] == kind] for kind in 'pc')
    if draws and shows:
        picture_cases(patch, draws[-1], shows[-1], c, alt, Sim)
    return c


def isr_cases(patch, states, c, alt, Sim):
    """One interrupt at every instruction edge of each hook (the first and the last time each instruction runs; a figure and the
    ball also with their tiles to upload): R, registers, memory and sprites as with the interrupt taken at the site by the
    original. A quick run reaches no exit or full-screen scene: a commit's state at those sites. The planted fault, a build
    whose interrupts go straight to the game's routine, must be caught."""
    last = {v[0]: v for v in states}
    if 'p' in last:                     # the draw's figure put on the screen, so that its tiles go out
        v = last['p']
        m, ix = bytearray(v[3]), v[2][8] << 8 | v[2][9]
        x = (m[SCROLL] | m[SCROLL + 1] << 8) + 128
        m[ix + 2], m[ix + 5], m[ix + 6], m[ix + 7] = 3, x & 255, x >> 8 & 255, 80   # columns, x, row
        last['p'] = v[:3] + (bytes(m),) + v[4:]
    if 'c' in last:
        for k, pc in (('x', EXIT), ('s', SCENE)):
            last.setdefault(k, (k, pc) + last['c'][2:])
    bad = copy.copy(patch)
    bad.page = patch.page
    for i in ('30', '32'):                      # LD A,HOOK_I / LIB_I, LD I,A
        bad.page = bad.page.replace(bytes.fromhex('3E%sED47' % i), bytes.fromhex('3EC3ED47'))
    bad_alt, missed = alt_of(bad), True
    for kind, pc, R, mem, ns0, _model in last.values():
        if not R[26]:
            continue
        for fresh in ((False, True) if kind in 'pb' else (False,)):
            start = ns0.copy()
            if fresh:
                for k in range(NENT):
                    start.page[FIG + ENT * k] = 0           # E_VIS: hidden, so its picture is sent again
                start.page[V_BUP] = 0
            plain, trace = start.copy(), []
            hook_event(patch, kind, pc, bytearray(mem), R, plain, alt, Sim, trace=trace)
            first, then = {}, {}
            for n, (at, iff) in enumerate(trace):
                if iff:
                    first.setdefault(at, n)
                    then[at] = n
            for n in sorted(set(first.values()) | set(then.values())):
                ns = start.copy()
                fl = hook_event(patch, kind, pc, bytearray(mem), R, ns, alt, Sim, irq=n)[0]
                if not fl and (ns.attrs != plain.attrs or ns.pattern != plain.pattern):
                    fl = ['sprites differ']
                c['interrupt cases'] += 1
                c['interrupt cases with tiles to send'] += bool(plain.pace['library pages'])
                for k in fl:
                    c['%s interrupted: %s!' % (kind, k[0] if isinstance(k, tuple) else k)] += 1
            if missed:
                for n in sorted(first.values())[::7]:
                    if hook_event(bad, kind, pc, bytearray(mem), R, start.copy(), bad_alt, Sim, irq=n)[0]:
                        missed = False
                        break
    if last and missed:
        c['planted fault: an interrupt past hlib_r_isr not caught!'] += 1


def time_cases(patch, states, c, alt, Sim):
    """The draw hook's time against the original's (the interrupts' share added), class by class: the same place and a moved
    one, painting or not; and the planted fault the cases must catch, one mean target for a dispatch and clear bit."""
    draws = [v for v in states if v[0] == 'p']
    if not draws:
        return
    _, pc, R0, mem0, ns0, _ = draws[-1]
    means = bytearray(patch.page0[TTAB:TTAB + 7 * 512])     # not-address: 7 dispatches of 512 classes
    for a in range(0, len(means), 256):                     # not-address: a dispatch and clear bit
        means[a:a + 256] = bytes([sum(means[a:a + 256]) // 256]) * 256
    for planted in (False, True):
        off = []
        for d in (2, 5, 6, 7):
            for clr in (0, 1):
                for mode in range(4):
                    for dy in (0, 1, -1):
                        for dx in ((-1, 0) if mode == 2 else (0, 1)):
                            R, m = list(R0), bytearray(mem0)
                            set_draw(m, R, d, clr, mode, dy, dx, (d + mode + dy) % 8, 0)
                            ix = R[8] << 8 | R[9]
                            m[ix + 2] = 2 if d == 7 else 3      # not-address: the new image's columns
                            ns = ns0.copy()
                            ns.page[PACE_DEBT:PACE_DEBT + 2] = b'\0\0'
                            if planted:
                                ns.page[TTAB:TTAB + len(means)] = means
                            fl = hook_event(patch, 'p', pc, m, R, ns, alt, Sim)[0]
                            off.append(abs(ns.pace['p'] - ns.pace['po'] * (1 + ISR_T / FRAME_T)))
                            if not planted:
                                c['cases'] += 1
                                c['time cases'] += 1
                                for k in fl:
                                    c['time: %s!' % (k[0] if isinstance(k, tuple) else k)] += 1
        bad = sum(1 for v in off if v > DRAW_BOUND)
        if planted:
            c['cases'] += 1
            if not bad:
                c['time: the planted mean targets not caught!'] += 1
        else:
            c['time cases, worst T off the original'] = int(max(off))
            if bad:
                c['time: a draw\'s time off the original\'s!'] += bad


def dive_cases(c):
    """The rule for a diving keeper's halves: what it allows, and planted faults it must count."""
    p, x, y = NLEGS, 500, 103                   # not-address: the first dive's left half, a place
    half = lambda pic, at, row, seen: (row, {(seen, row): (BODY, 0)}, (pic, seen, at))
    for name, mate, want in (('side by side', half(p + 1, x + 16, y, 116), 0),
                             ('a half drawn a scroll step later', half(p + 1, x + 16, y, 118), 0),
                             ('the halves apart in the game\'s places', half(p + 1, x + 18, y, 118), 1),
                             ('the halves swapped', half(p + 1, x - 16, y, 84), 1),
                             ('the halves on different rows', half(p + 1, x + 16, y - 3, 116), 1)):
        c['cases'] += 1
        if split_dives({16: half(p, x, y, 100), 0: mate}) != want:
            c['dive rule: %s!' % name] += 1


def crowd_cases(c):
    """The rule for the squares outside the view: what it allows, and planted faults it must count."""
    paint, crowd, spoilt, i = {}, 0x47, 0x40, 32 * 2 + 15       # not-address: white on black, black on black; row 2
    note_paint(paint, 2, 15, crowd, spoilt)
    note_paint(paint, 2, 15, spoilt, spoilt)                    # painted again: it still covers the crowd's value
    note_paint(paint, VIEW_ROWS[0], 0, crowd, spoilt)           # inside the view: not kept
    n = 32 * (24 - len(VIEW_ROWS))                              # not-address: 24 rows of 32 squares
    was, good = bytearray([crowd]) * n, bytearray([crowd]) * n
    was[i] = spoilt
    bad_painted, bad_other = bytearray(good), bytearray(good)
    bad_painted[i] = 0x42                                       # not-address: the build left a player's ink there
    bad_other[i + 1] = spoilt                                   # the build blanked a square the game never painted
    for name, now, want in (('the crowd kept whole', good, 0), ('a figure colour in a crowd square', bad_painted, 1),
                            ('a crowd square the original never painted', bad_other, 1)):
        c['cases'] += 1
        if crowd_wrong(was, now, paint) != want or len(paint) != 1:
            c['crowd rule: %s!' % name] += 1


def picture_cases(patch, draw, show, c, alt, Sim):
    """Every picture of the library through the draw and the commit hook, one at a time: both teams, whole pictures, and every
    pair of raised arms with two pairs of legs; strip and socks inks in turn (the palette rows come round again)."""
    _, pc, R, mem, ns0, _ = draw
    _, pc2, R2, mem2, _, _ = show
    lib, n = patch.lib, 0
    todo = [(p, None) for p in range(NPIC)] + [((5 * q + 17 * j) % NLEGS, q) for q in range(NARMS) for j in (0, 1)]
    ns = ns0.copy()
    for a in range(FIG, FIG + ENT * NENT, ENT):
        ns.page[a] = 0
    for team in (0, 8):                         # not-address: a record of each team
        for p, q in todo:
            n += 1
            m = bytearray(mem)
            ix = RECS + REC * (team + n % 8)
            x = 57 + 2 * (n % 60) + (m[SCROLL] | m[SCROLL + 1] << 8)
            m[ix], m[ix + 2], m[ix + 3], m[ix + 16] = m[ix] & 0xBE | (q is not None), 3, p, q or 0
            m[ix + 5], m[ix + 6], m[ix + 7] = x & 255, x >> 8 & 255, 60 + n % 70
            m[ix + 14], m[ix + 15] = n % 8, n // 8 % 8
            r = list(R)
            r[8], r[9] = ix >> 8, ix & 255
            fl = hook_event(patch, 'p', pc, m, r, ns, alt, Sim)[0]
            fl += hook_event(patch, 'c', pc2, bytearray(mem2), R2, ns, alt, Sim)[0]
            want = {'k': figure_image(lib, m, ix)}
            if composite({0: want['k']}) != sprite_pixels(ns):
                fl.append('picture %d%s of team %d is not the library\'s' % (p, '' if q is None else ' under arms %d' % q, 1 + team // 8))
            if (ns.page[FIG + ENT * (team + n % 8)] == 0) != (not lib.pix[p] and q is None):
                fl.append('a picture without its sprite')
            c['cases'] += 1
            c['pictures'] += 1
            for k in fl:
                c['picture: %s!' % (k[0] if isinstance(k, tuple) else k)] += 1
            ns.page[FIG + ENT * (team + n % 8)] = 0


def _rom_with(patch, old, new, every=False):
    code = bytearray(patch.rom_code)
    if every:
        return bytes(code.replace(old, new))
    if code.count(old) != 1:
        raise ValueError('negative control: %s found %d times in the hooks' % (old.hex(), code.count(old)))
    i = code.find(old)
    code[i:i + len(old)] = new
    return bytes(code)


NEG_FRAMES = 4000                       # not-address: frames a negative control replays (the match starts near 3170)
TINT = 'a pitch line in a player\'s colour'
NEGATIVES = ('sprites never shown', 'figures left on the screen', 'R not handed back', 'socks colour ignored',
             'a player without his sprite', 'gaps between the legs filled', 'the old picture kept', TINT)


def _fill_gaps(lib, tiles):
    """A control's damage: the standing players' see-through dots between their legs become body."""
    for p in range(64, 72):                     # not-address: the standing pictures
        for ox, oy, t in lib.places[p]:
            for y in range(16):
                for x in range(16):
                    row = [lib.pix[p].get((ox + k, oy + y), 0) for k in range(16)]
                    if oy + y > -9 and not row[x] and any(row[:x]) and any(row[x:]):
                        for at in (t, t + lib.count):
                            tiles[128 * at + 8 * y + x // 2] |= 0x01 if x & 1 else 0x10     # not-address: bytes a tile, a row


def negative_patches(patch):
    out = []
    for n in NEGATIVES:
        if n == 'sprites never shown':
            p = Patch(rom_code=_rom_with(patch, b'\xF6\xC0', b'\xF6\x40'))         # pat5: OR 0xC0 -> OR 0x40
        elif n == 'figures left on the screen':
            p = Patch(keep_stores=True)
        elif n == 'socks colour ignored':
            p = Patch(rom_code=_rom_with(patch, b'\x3A\x08\x60', b'\x3A\x07\x60'))  # row: LD A,(V_SOCK) -> (V_STRIP)
        elif n == TINT:                         # one of the six colour stores left in: found on the build's own screen (squares)
            p = Patch(keep=(CELL_STORE,))
        elif n == 'a player without his sprite':
            p = Patch(lost=(5,))
        elif n == 'gaps between the legs filled':
            p = Patch(spoil=_fill_gaps)
        elif n == 'the old picture kept':
            p = Patch(rom_code=_rom_with(patch, b'\x2C\x78\xBE\x20', b'\x2C\x78\xBF\x20'))  # figure: CP (HL) -> CP A
        else:
            p = Patch(rom_code=_rom_with(patch, b'\xED\x4F', b'\x00\x00', every=True))  # every LD R,A: R left as the hooks leave it
        out.append((n, p))
    return out


def _applied(p, z80):
    from . import z80tonex as zt
    p.apply(zt.Z80Snapshot(z80))
    return p


# ---- painting ------------------------------------------------------------------------------------------------------------

COLOURS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'profiles', ENGINE + '_colours.json')
LEGS_OPEN = 'legs drawn under raised arms: their top row goes on in the arms\' picture'
RECOLOUR = {'game': ENGINE, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(banks=tuple(range(LIB_PAGE // 2, LIB_PAGE // 2 + 6)), body=BODY, inside=INSIDE, outline=OUTLINE,
                          bare={'shadow': 'a shadow on the ground, one row high'},
                          open={'%s:legs_%d' % (t, p): LEGS_OPEN for t in TEAMS for p in range(NLEGS)}),
            'note': 'figure parts (the "figures" section): each team has its own copy of every picture; entry 4 = socks'}
scenery_map = scenerypaint.ula_map      # the pitch, lines and crowd are the screen's cells


def paint_figures(nex):
    """The library of a build as figures: team_1:12 (a player), team_1:dive_74 (both halves), team_1:legs_12, team_1:arms_3."""
    from .recolour import nex_peek
    lib, out = library(nex_peek(nex)), {}
    for t, team in enumerate(TEAMS):
        at = lambda i, dx=0: [(x + dx, y, n + t * lib.count) for x, y, n in lib.places[i]]      # noqa: E731,B023
        for p in range(NLEGS):
            out['%s:%d' % (team, p)] = ('at', at(p))
            out['%s:legs_%d' % (team, p)] = ('at', at(NPIC + p))
        for p in range(NLEGS, NPIC, 2):
            out['%s:dive_%d' % (team, p)] = ('at', at(p) + at(p + 1, 16))
        for q in range(NARMS):
            out['%s:arms_%d' % (team, q)] = ('at', at(NPIC + NLEGS + q))
    n = 2 * lib.count
    out['ball'] = (1, [n])
    out.update({'shadow:%d' % k: (1, [n + 1 + k]) for k in range(3)})
    return out


def recolour(nex, cmap):
    """Painting goes by figure parts (the "figures" section, figpaint): the map of single dots stays empty."""
    from . import recolour as rc
    banks = rc.banks(nex)
    if any(b not in banks for b in RECOLOUR['roles']['banks']) or bytes(banks[ALT_BANK][ROM_ORG - 0x2000:][:64]) != Patch().rom_code[:64]:   # not-address: the image's origin
        raise ValueError('not this version\'s International Match Day sprite build')
    if cmap:
        raise ValueError('International Match Day: only the "figures" section can be painted')
    return nex, {'banks changed': []}


def colour_identity(peek):
    """What a paint file's names mean: the pictures of the game whose two picture tables these are."""
    d = hashlib.md5(bytes(peek(a) for a in range(PICS, ARMS + 2 * AROWS * NARMS)))
    return {'schema': 1, 'game': ENGINE, 'engine': ENGINE, 'keys': 'figure parts by team and picture', 'inputs': d.hexdigest(),
            'geometry': None}


def boot_check(nex, z80, patch=None):
    """Boot the .nex through the stub and tail, with and without NEXLOAD: every register and every RAM byte 0x4000-0xFFFF is the
    snapshot's own (patched sites included) except the start-up tail's bytes (A0: unused over the recording)."""
    import copy
    from . import z80tonex as zt, nextboot
    bad = []
    for nexload in (False, True):
        s = zt.Z80Snapshot(z80)
        p = copy.deepcopy(patch)
        p.apply(s)
        try:
            st = nextboot.boot(nex, s.pc, nexload=nexload, sysrom=nextboot.system_rom3()[0])
        except (ValueError, RuntimeError) as e:
            bad.append((nexload, 'boot never reached the game start', str(e)[:120]))
            continue
        R, mem = st['R'], st['mem']
        w = lambda h, l: R[h] * 256 + R[l]
        got = {'BC': w(2, 3), 'DE': w(4, 5), 'HL': w(6, 7), 'AF': w(0, 1), 'IX': w(8, 9), 'IY': w(10, 11), "BC'": w(18, 19),
               "DE'": w(20, 21), "HL'": w(22, 23), "AF'": w(16, 17), 'SP': R[12], 'I': R[14], 'IM': R[27], 'IFF': R[26]}
        exp = {'BC': s.bc, 'DE': s.de, 'HL': s.hl, 'AF': s.a * 256 + s.f, 'IX': s.ix, 'IY': s.iy, "BC'": s.bc_, "DE'": s.de_,
               "HL'": s.hl_, "AF'": s.a_ * 256 + s.f_, 'SP': s.sp, 'I': s.i, 'IM': s.im, 'IFF': s.iff1}
        bad += [(nexload, 'register at the game start', k, got[k], exp[k]) for k in exp if got[k] != exp[k]]
        ram = flat_of(s)
        diffs = [a for a in range(hwaddr.SCREEN, 0x10000) if mem[a] != ram[a - hwaddr.SCREEN] and not TAIL <= a < TAIL + TAIL_N]
        if diffs:
            bad.append((nexload, 'RAM at the game start differs', len(diffs), ['%04X' % a for a in diffs[:6]]))
    return bad


VIS_METHOD = ('attribute bytes each draw, ball, commit and exit event writes, original and hook build, at every event of the '
              'replay; cells checked = the screen cells each shown figure\'s pixels fall in at every commit')


def auto(a, z80, name, out, say):
    from . import z80tonex as zt
    say('Game      : %s' % name)
    say('Engine    : %s (players, keeper, ball and shadow -> sprites; pitch, lines, crowd, HUD and menus stay on the ULA)' % ENGINE)
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    pp = PlainPatch()
    zt.convert(z80, plain, TAIL, True, quiet=True, patch=pp)
    bad = boot_check(plain, z80, pp)
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = Patch()
    spr = os.path.join(out, name + '_sprites.nex')
    zt.convert(z80, spr, TAIL, True, quiet=True, patch=patch)
    bad2 = boot_check(spr, z80, patch)
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    ok = not bad and not bad2
    outcomes = {}
    quick = getattr(a, 'quick', None)
    negs = list(negative_patches(patch))     # built first: a control whose bytes are not found fails in seconds
    seen = spritecheck.Passes()
    for r in list(a.rzx or []):
        cc, ex, states = verify(patch, r, stop=quick, collect=3, seen=seen)
        fails = {k: v for k, v in cc.items() if k.endswith('!')}
        reached = cc['events c'] > 0                           # a quick run may end before the first match (about frame 3169)
        ok = ok and not fails and (reached or bool(quick))
        say('Verify    : %s  %d frames; draws %d, balls %d, commits %d, exits %d; %d screen bytes kept out; %d sprite pixels '
            'compared; most figures %d -> %s' % (os.path.basename(r), cc['frames'], cc['events p'], cc['events b'],
                                                 cc['events c'], cc['events x'], cc['screen bytes kept out'],
                                                 cc['sprite pixels compared'], cc['most figures'],
                                                 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:200]))
        say('            figures shown %d in %d passes, none without its sprite: %s; most sprites %d' % (
            cc['figures shown'], cc['passes'], not cc['c: a figure without its sprite!'], cc['most sprites']))
        say('            hook T per call: %s; extra over the original: %s; extra T a frame: mean %d, worst %d (of %d T a 128K frame)' % (
            {k[-1]: v for k, v in cc.items() if k.startswith('hook T/call')},
            {k[-1]: v for k, v in cc.items() if k.startswith('extra T/call')},
            cc['extra T a frame mean'], cc['extra T a frame worst'], 70908))
        say('            pitch squares on the build\'s own screen: %d checked in %d passes, %d tinted; %d states as the original\'s' % (
            cc['pitch squares checked'], cc['passes on the build\'s screen'], cc['pitch squares tinted!'], cc['states compared']))
        vis = (cc['visible colour cells checked'], cc['visible colour cells a converted hook wrote (figure colour)'] + cc['pitch squares tinted!'],
               cc['visible colour cells the original draw wrote'])
        vc = visiblecheck.report(runchecks.RUN, VIS_METHOD, vis[0], vis[1], vis[2])
        ok = ok and vc.get('status') != 'fail'
        say('Visible   : method %s; cells checked %d; still a figure colour %d; original %d' % (VIS_METHOD, vis[0], vis[1], vis[2]))
        u = unit_tests(patch, states)
        uf = {k: v for k, v in u.items() if k.endswith('!')}
        ok = ok and not uf and (u['cases'] > 0 or not reached)
        say('Unit      : %d cases (collected states x 4 speeds; %d pictures); %d with an interrupt inside a hook (%d sending tiles) -> %s' % (
            u['cases'], u['pictures'], u['interrupt cases'], u['interrupt cases with tiles to send'], 'PASS' if not uf else 'FAIL %s' % uf))
        for n, p in negs:
            _applied(p, z80)
            upto = min(quick or NEG_FRAMES, NEG_FRAMES)
            nc = squares(p, r, (), stop=upto) if n == TINT else verify(p, r, stop=upto, enough=5)[0]
            k = sum(v for kk, v in nc.items() if kk.endswith('!'))
            got = bool(k) if nc['events p'] or nc['events c'] or nc['pitch squares checked'] else None
            outcomes[n] = True if outcomes.get(n) or got else got if outcomes.get(n) is None else outcomes[n]
            say('Negative  : %s: %d failures -> %s' % (n, k, 'caught' if k else 'MISSED' if outcomes[n] is not None else 'never reached'))
    if a.rzx:
        say('Figures   : %s' % spritecheck.report(runchecks.RUN, seen))
        ok = ok and runchecks.RUN[-1]['status'] != 'fail'
        runchecks.negatives(runchecks.RUN, outcomes)
    else:
        say('Verify    : no recording: build only (a rebuild; the verify recipe replays the recording)')
    ok = ok and all(v for v in outcomes.values() if v is not None or not quick)   # quick: never reached = not measured
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
