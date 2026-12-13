"""Karnov (48K) - engine 'karnov': every moving figure as hardware sprites.
Facts and decisions: games/karnov.md; hooks: asm/karnov_hooks.asm; places: docs/sites/karnov.json.

The game composes a frame in a back buffer (0x6400-0x76FF, one 8-byte cell after another, 19 rows of 32 cells) and an
attribute map (0x61A0-0x63FF, one byte per cell); a copier writes both to the screen. Its figure plotter 0x9F48 pops a
COMPILED stream (one record per cell: a code address as the opcode, then the cell's data words) and stores the cells
into the buffer. This module's first part is the build-time decoder of that stream; the proof against the plotter's own
stores is `check_plot`.
"""
import collections

# ---------------------------------------------------------------------------------------------
# The compiled figure stream
# ---------------------------------------------------------------------------------------------
FRAME_TABLE = 0xBE5C                   # not-address: frame pointer = FRAME_TABLE + type * 15 + frame * 2 (0x998C)
BUF, BUF_END = 0x6400, 0x7700          # not-address: the back buffer (19 rows x 256 bytes)
AMAP = 0x61A0                          # not-address: the attribute map (one byte per cell, 32 per row)
SCROLL_X, SCROLL_Y = 0x6176, 0x6151    # not-address: scroll position in cells
T_END, T_ROW, T_SKIP, T_TAB, T_AND = 0xA1C3, 0xA1B8, 0xA1CC, 0xA10D, 0xA0DC   # not-address: opcode addresses
ATTR_OPS = {0xA03F: 0x01, 0xA048: 0x41, 0xA051: 0x03, 0xA05A: 0x43, 0xA063: 0x04, 0xA06C: 0x44, 0xA075: 0x05,
            0xA07E: 0x45, 0xA087: 0x06, 0xA090: 0x46, 0xA099: 0x07, 0xA0A2: 0x47, 0xA0B0: 0x02, 0xA0B9: 0x42}
R_STORE, R_MASKOR, R_MASK = 0xA197, 0xA12D, 0xA166                         # not-address: table routines


def w16(mem, a):
    return mem[a] | mem[(a + 1) & 0xFFFF] << 8


def frame_ptr(mem, typ, frame):
    return w16(mem, FRAME_TABLE + typ * 15 + frame * 2)


def parse_stream(mem, p, limit=3000):
    """The figure stream at p -> dict(w, h, flag, offs, rows): rows = list of cell lists; a cell is
    ('skip',), ('set', attr, 8 bytes), ('and', 8 bytes), ('tab', table, [(E, D) x 8]). Raises ValueError on a word the
    plotter does not know."""
    flag, offs = mem[p - 2], mem[p - 1]
    w, hb = mem[p], mem[p + 1]
    a = p + 2
    rows = [[]]
    for _ in range(limit):
        t = w16(mem, a)
        a += 2
        if t == T_END:
            break
        if t == T_ROW:
            rows.append([])
        elif t == T_SKIP:
            rows[-1].append(('skip',))
        elif t in ATTR_OPS:
            d = bytes(mem[a + i] for i in range(8))
            a += 8
            rows[-1].append(('set', ATTR_OPS[t], d))
        elif t == T_AND:
            d = bytes(mem[a + i] for i in range(8))
            a += 8
            rows[-1].append(('and', d))
        elif t == T_TAB:
            tab = w16(mem, a)
            a += 2
            ed = [(mem[a + 2 * i], mem[a + 2 * i + 1]) for i in range(8)]
            a += 16
            rows[-1].append(('tab', tab, ed, bytes(mem[tab + i] for i in range(24))))
        else:
            raise ValueError('unknown stream word %04X at %04X' % (t, a - 2))
    else:
        raise ValueError('no end')
    if rows and not rows[-1]:
        rows.pop()
    return dict(w=w, h=(hb >> 3) & 0x1F, hb=hb, flag=flag, offs=offs, rows=rows, end=a)


def cell_ink(cell):
    """The 8 ink rows the cell's data holds (what a sprite shows): set cells their 8 bytes, table cells the D bytes."""
    if cell[0] == 'set':
        return cell[2]
    if cell[0] == 'tab':
        return bytes(d for _, d in cell[2])
    return bytes(8)


def plot_cell(cell, bg, attr):
    """What the plotter stores for one cell given the buffer's 8 bytes bg and the attribute byte there ->
    (new bytes, new attribute); the table cells pick their routine by the attribute's ink (table row = attr and 7)."""
    k = cell[0]
    if k == 'skip':
        return bg, attr
    if k == 'set':
        return cell[2], cell[1]
    if k == 'and':
        return bytes(b & m for b, m in zip(bg, cell[1])), attr
    tb = cell[3]
    ink = attr & 7
    new, routine = tb[3 * ink], tb[3 * ink + 1] | tb[3 * ink + 2] << 8
    ed = cell[2]
    if routine == R_STORE:
        out = bytes(d for _, d in ed)
    elif routine == R_MASKOR:
        out = bytes((b & e) | d for b, (e, d) in zip(bg, ed))
    elif routine == R_MASK:
        out = bytes(b & e for b, (e, _) in zip(bg, ed))
    else:
        raise ValueError('unknown table routine %04X' % routine)
    return out, new
