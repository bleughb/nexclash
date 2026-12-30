"""La Abadia del Crimen (Opera Soft, 1988, 128K): the figures as hardware sprites.

The game shows bank 7's screen and composes every sprite record's rectangle in a buffer, scenery tiles and figures
back to front by depth, then copies it to the screen. The hooks keep one owner bit beside every buffer bit (set by a
figure's opaque bits, cleared by a tile's and by the buffer clear), carry it to a screen-shaped plane at the copy,
and show each 16 x 16 screen cell's figure pixels as a sprite in front of the unchanged screen. Every game byte and
every screen write stay the original's. The hook bytes come from the profile (asm/abadia_del_crimen_hooks.asm,
tools/asm2profile.py); no game data is stored here.
"""
import math
import os
from . import enginekit, hwaddr, sitetable, z80tonex as zt

# Every place in the game comes from its sites table (docs/sites/abadia_del_crimen.json, docs/SITES.md); the points a
# hook meets the original at are those sites plus the replaced instructions' lengths.
T = sitetable.load('abadia_del_crimen')
S = T.site
BANK = hwaddr.BANK_SIZE                 # a 16K bank; the game sees bank 5 at BANK, bank 2 at 2 * BANK, a paged bank above
B2, BX = 2 * BANK, 3 * BANK
TOP = BX + 0x2000                       # the top 8K, MMU slot 7: where the engine maps its own pages
UPDATE_OPEN, UPDATE_EXIT = S('local.update.open'), S('local.update.exit')
CLEAR, TILE, FIGURE = S('local.buffer.clear'), S('local.tile.draw'), S('plotter.write')
COPY, ROW = S('local.copy.call'), S('local.copy.row')
DARK1, DARK2, DARK_AND = S('local.dark.fill1'), S('local.dark.fill2'), S('local.dark.and')
WINDOW, ROOM, SPIRAL = S('local.window.clear'), S('local.room.draw'), S('local.spiral')
BANK4, BANK7 = S('local.bank4'), S('local.bank7')
MIRROR = S('local.figure.mirror')
ATTR = S('local.attr.fill')             # the window's colours written (day or night, by floor)
STILE1, STILE2 = S('local.room.tile1'), S('local.room.tile2')   # full colour: a room's tiles straight onto the screen
STILE_DRAW = S('local.room.tiledraw')
KEY, KEYTAB = S('local.key.row'), S('local.key.table')   # the keyboard scan's row read; the key table (bank 5)
KEY_DONE = KEY + 4
PANEL_ROWS = tuple(S('local.panel.row%d' % i) for i in range(1, 9))   # the panel's writers' CALL 7657 after each row
COPY_DONE = COPY + 3                    # back from the copier's CALL

# address: (original bytes, opcode, veneer, kind, what the original does there)
SITES = {
    UPDATE_OPEN: ('ED7B406B', 0xC3, 'h_open', 'update', 'LD SP,(saved SP): the sprite update has a record to draw'),
    UPDATE_EXIT: ('CDDF8D', 0xC3, 'x_out', 'out', 'CALL the bank-4 helper: the update ends'),
    CLEAR: ('6B6213', 0xCD, 'h_clr', 'clear', 'LD L,E / LD H,D / INC DE: a buffer is cleared'),
    TILE: ('D96F2600', 0xCD, 'h_tile', 'tile', 'EXX / LD L,A / LD H,0: a tile into the buffer'),
    FIGURE: ('1AD9A1', 0xCD, 'h_byte', 'figure', 'LD A,(DE) / EXX / AND C: a figure byte into the buffer'),
    COPY: ('CDA88A', 0xCD, 'h_copy', 'copy', 'CALL the copier: a buffer to the screen'),
    ROW: ('E5D9D1', 0xCD, 'h_crow', 'row', 'PUSH HL / EXX / POP DE: one row of that copy'),
    DARK1: ('360013', 0xCD, 'h_dfill', 'dark', 'LD (HL),0 / INC DE: the lamp\'s darkness above its light'),
    DARK2: ('5D5413', 0xCD, 'h_dfill2', 'dark', 'LD E,L / LD D,H / INC DE: the darkness below it'),
    DARK_AND: ('DD7E00', 0xCD, 'h_dand', 'dark', 'LD A,(IX+0): a 4 x 4 block of the darkness'),
    WINDOW: ('06A0326255', 0xC3, 'h_hide1', 'hide', 'LD B,160 / LD (fill),A: the window cleared (from its entry or the JR at 0x5533)'),
    ROOM: ('CDDA8D', 0xCD, 'h_hide2', 'hide', 'CALL the bank-7 helper: the room drawn on the screen'),
    SPIRAL: ('210000', 0xCD, 'h_hide3', 'hide', 'LD HL,0: the spiral wipe'),
    MIRROR: ('3AFD8D', 0xCD, 'h_mirror', 'mirror', 'LD A,(8DFD): a figure\'s rows mirrored in place (its colours with them)'),
    ATTR: ('7E2100D8', 0xCD, 'h_attr', 'attr', 'LD A,(HL) / LD HL,D800: the window\'s colours written (Enhanced: the night\'s palette; unpainted: its paper and ink)'),
    STILE1: ('C4888D', 0xC4, 'h_stile', 'stile', 'CALL NZ,8D88: a cell\'s first tile onto the screen (full colour: into Layer 2 too)'),
    STILE2: ('C4888D', 0xC4, 'h_stile', 'stile', 'CALL NZ,8D88: its second tile'),
    KEY: ('ED78F6E0', 0xCD, 'h_key', 'key', 'IN A,(C) / OR 0xE0: a keyboard row (the Next\'s arrows, joysticks and pads added)'),
    **{a: ('CD5776', 0xCD, 'h_hud%d' % i, 'hudrow', 'CALL 7657 after a row of the panel: what its writer wrote there '
                                                    'into Layer 2 too (the painted panel), then the game\'s next line')
       for i, a in enumerate(PANEL_ROWS)},
    S('local.figure.copy'): ('EDB0E1', 0xCD, 'h_fcopy', 'fcopy', 'LDIR / POP HL: a figure copied out of bank 4 into a '
                                                              'buffer (the mirror\'s reflection), then mirrored in place'),
    S('local.isr.sound'): ('CD304B', 0xCD, 'h_music', 'music', 'CALL 4B30 in the interrupt handler: a frame of the music '
                                                               'on the second and third AY, then the game\'s own sound'),
}


from .detectors import is_abadia_del_crimen, abadia_del_crimen_load_profile as load_profile   # noqa: E402,F401


def _view(snap):
    """The 64K the game's code sees (ROM zeros; banks 5, 2 and the paged one)."""
    b = snap.banks
    return bytes(BANK) + bytes(b[5]) + bytes(b[2]) + bytes(b[snap.port7ffd & 7])


def _bank(a):
    if not BANK <= a < BX:
        raise ValueError('site %04X is in a paged bank' % a)
    return (5, a - BANK) if a < B2 else (2, a - B2)


# ---- Enhanced colours: the figures' painted colours -----------------------------------------------------------------
CT_PAGE, BC_PAGE, SC_PAGE = 30, 38, 40  # the colour table (8 pages), the buffer's colours (2), the screen's (6)
# Full colour (2026-12-09): the screen colour plane is Layer 2 (y x 256 + x, 16K banks 20-22, clipped to the window);
# the scenery tiles' colours in 4 pages from TT_PAGE; PAPER / INK: the window's blue and yellow (palette 1, 2)
TT_PAGE, PAPER, INK, WIN_LINES, TRANSP = 46, 1, 2, 160, 0xE3
# whole-room pictures (asm pic_get, pic_show, col_rect; see rooms_dir)
PR_PAGE, PIC_DIR_PAGE = 84, 90          # asm: the unpacked picture (5 pages), the pictures' palettes (day, night)
PIC_PAGES = (PIC_DIR_PAGE,)             # the room pictures themselves are in the .nxb beside the patch
BUF_PAGES, SD_PAGE = (78, 79), 74       # asm BUF0 / BUF1: a room's entry as read; SD_PAGE: the pack's reader, sd_room
TTM_PAGE = 80                           # asm: 4 pages, the tiles under a room's picture (PAPER at each opaque pixel)
MUSIC_PAGE = 89                         # asm MUSIC_PAGE: the music's player, its state, directory and unpacked chunk
SONG_PAGES = (16, 17, 18, 19, 22, 23, 62, 63, 61)    # the songs' chunks: pages under bank 48 no other use
ISR_SOUND, SOUND = S('local.isr.sound'), S('local.sound.entry')  # the interrupt's CALL 4B30, the game's sound routine
FCOPY = S('local.figure.copy')          # a figure copied into a buffer (the mirror's reflection): asm fcopy_body
ROOM_MAX = hwaddr.BANK_SIZE                       # asm: a room's entry fits the two read buffers
ESX_T_CALL, ESX_T_BYTE = 2100, 5.25     # a call's and a byte's time on the card, 3.5 MHz T (owner's KS3, 2026-12-10:
                                        # 27-28 ticks of 2.34 ms for 5 reads of 8K, 64 ms a 40K room)
PACK_TEST_PATH = 'c:/nxc/games/La Abadia del Crimen/La Abadia del Crimen.nxb'   # the models' card: the pack's path
ROOM_NO, ROOM_DARK = S('local.room.number'), S('local.room.dark')
DARKC = 0                               # the lamp's darkness with the pictures: palette 0, black
STRIP = 0x2000                          # a picture is 5 strips of 32 lines, each packed alone (dzx0 into one page)
PIC_PAL = 0x0780                        # asm: Layer 2's 256 colours by day, then at night, in the directory's page
NIGHT_ATTRS = (0x01, 0x03)              # the game's night colours (7D1F, 7D20): blue, magenta on black (the library's
                                        # red on black is the same by day and night: its lamp-lit rooms keep the day's)
ULA9 = (0x00, 0x00, 0x02, 0x01, 0xA0, 0x00, 0xA2, 0x01, 0x14, 0x00, 0x16, 0x01, 0xB4, 0x00, 0xB6, 0x01)   # asm ula9


def night_colour(c):
    """An RGB333 colour as the night shows it: darker, toward blue (moonlight)."""
    r, g, b = c >> 6 & 7, c >> 3 & 7, c & 7
    return int(r * 0.42 + 0.5) << 6 | int(g * 0.5 + 0.5) << 3 | min(7, int(b * 0.62 + 0.5) + (1 if c else 0))


def l2_palettes(pal, hud=()):
    """-> (day, night): Layer 2's 256 entries as 9-bit pairs (512 bytes each), as the pictures' build shows them: 0 and
    1 black (1: a dark room's fill), 2 the ink, then the painted colours from PAL_FIRST, then the painted panel's (the
    same by night: the panel is not in the abbey's dark)."""
    day = bytearray(512)
    day[0:6] = bytes((0x00, 0x00, 0x00, 0x00, 0xB4, 0x00))
    night = bytearray(day)
    for i, c in enumerate(pal):
        k = 2 * (PAL_FIRST + i)
        day[k:k + 2] = bytes((c >> 1 & 0xFF, c & 1))
        n = night_colour(c)
        night[k:k + 2] = bytes((n >> 1 & 0xFF, n & 1))
    for i, c in enumerate(hud):
        k = 2 * (PAL_FIRST + len(pal) + i)
        day[k:k + 2] = night[k:k + 2] = bytes((c >> 1 & 0xFF, c & 1))
    return bytes(day), bytes(night)
PAL_FIRST = 3                           # the painted colours' first sprite palette entry (0 transparent, 1 paper, 2 ink)
FIG_MASK, FIG_INK = 0x0800, 0x0900      # bank 4: the figure loop's tables (H' = 0xC8, 0xC9): a byte's transparent and
                                        # ink pixels, the same in both nibbles (pixel k of 4 at the nibble's bit 3 - k)


def _rgb_level(v):
    return (v * 7 + 127) // 255


def painted(folder):
    """The paint kit's fixed figures (<folder>/figure-4-XXXX.png: bank 4 at offset XXXX, 4 pixels a byte, rows of
    width / 4 bytes; transparent where alpha is 0) -> ({(offset, pixel): RGB333}, report); report['geometry'] is
    [(offset, bytes a row, rows)] for each figure."""
    from PIL import Image
    out, rep = {}, Counter()
    geom = []
    for name in sorted(os.listdir(folder)):
        if not (name.startswith('figure-4-') and name.endswith('.png')):
            continue
        off = int(name[9:-4], 16)
        im = Image.open(os.path.join(folder, name)).convert('RGBA')
        w, h = im.size
        if w % 4:
            raise ValueError('%s: width %d is not whole bytes' % (name, w))
        geom.append((off, w // 4, h))
        px = im.load()
        for y in range(h):
            for x in range(w):
                r, g, b, a = px[x, y]
                if not a:
                    continue
                key = (off + y * (w // 4) + x // 4, x % 4)
                c = _rgb_level(r) << 6 | _rgb_level(g) << 3 | _rgb_level(b)
                if key in out and out[key] != c:
                    rep['pixels two paintings colour differently (the first kept)'] += 1
                    continue
                out[key] = c
        rep['figures'] += 1
    rep['painted pixels'] = len(out)
    rep['geometry'] = geom
    return out, rep


def painted_tiles(folder):
    """The paint kit's scenery tiles (<folder>/tile-NNN.png, 16 x 8, transparent where alpha is 0) -> {(tile, x, y):
    RGB333}."""
    from PIL import Image
    out = {}
    for t in range(256):
        f = os.path.join(folder, 'tile-%03d.png' % t)
        if not os.path.exists(f):
            continue
        im = Image.open(f).convert('RGBA')
        if im.size != (16, 8):
            raise ValueError('%s is %d x %d, a tile 16 x 8' % (f, im.size[0], im.size[1]))
        px = im.load()
        for y in range(8):
            for x in range(16):
                r, g, b, a = px[x, y]
                if a:
                    out[(t, x, y)] = _rgb_level(r) << 6 | _rgb_level(g) << 3 | _rgb_level(b)
    return out


def tile_table(bank4, tpaint, idx):
    """-> (32K: each tile's 8 rows of 16 colours, report). An opaque pixel (mask bit clear in the buffer tiles, bank 4
    0x2000 + 32 x tile: mask, ink, mask, ink a row) gets its painted colour, one the painting left blank the nearest
    painted pixel's in its row, a tile with no painting INK / PAPER by its ink bit; the rest 0 (never written)."""
    t = bytearray(256 * 128)
    rep = Counter()
    for tile in range(256):
        base = 0x2000 + 32 * tile
        for y in range(8):
            for k in (0, 1):
                m, ink = bank4[base + 4 * y + 2 * k], bank4[base + 4 * y + 2 * k + 1]
                for j in range(8):
                    if m >> (7 - j) & 1:
                        continue
                    x = 8 * k + j
                    c = tpaint.get((tile, x, y))
                    if c is None:
                        for d in range(1, 16):
                            c = tpaint.get((tile, x - d, y)) or tpaint.get((tile, x + d, y))
                            if c is not None:
                                rep['tile holes filled from a neighbour'] += 1
                                break
                    t[tile * 128 + y * 16 + x] = idx[c] if c is not None else (INK if ink >> (7 - j) & 1 else PAPER)
                    rep['tile pixels painted' if c is not None else 'tile pixels unpainted'] += 1
    return t, rep


def l2_from_screen(screen):
    """Layer 2 as the original screen shows the window (a set bit INK, a clear one PAPER; below it 0): the start."""
    out = bytearray(6 * 0x2000)
    for off in range(hwaddr.SCREEN_SIZE):
        y = line_of(off)
        if y >= WIN_LINES:
            continue
        b, at = screen[off], y * 256 + (off & 31) * 8
        for k in range(8):
            out[at + k] = INK if b >> (7 - k) & 1 else PAPER
    return out


def colour_table(bank4, paint=None, extra=(), pal=None):
    """-> (the 64K table: four colours for each byte of bank 4, its RGB333 palette from PAL_FIRST, report). An opaque
    pixel gets its painted colour; one a painting left blank (a hole) the nearest painted pixel's in the same byte run
    of its figure; one no painting covers 2 (ink) or 1 (paper), as the original shows it. pal: the palette to use (every
    painted colour in it), else the painted colours and extra, sorted."""
    paint = paint or {}
    rep = Counter()
    if pal is None:
        pal = sorted(set(paint.values()) | set(extra))
    elif not set(paint.values()) <= set(pal):
        raise ValueError('a painted colour is not in the palette given')
    if len(pal) > 256 - PAL_FIRST:
        raise ValueError('%d painted colours: the sprite palette holds %d' % (len(pal), 256 - PAL_FIRST))
    idx = {c: PAL_FIRST + i for i, c in enumerate(pal)}
    t = bytearray(4 * BANK)
    painted_bytes = {o for o, k in paint}
    for o in range(BANK):
        v = bank4[o]
        m, ink = bank4[FIG_MASK + v], bank4[FIG_INK + v]
        for k in range(4):
            if m >> (7 - k) & 1:
                continue                                 # transparent: never written
            c = paint.get((o, k))
            if c is None and o in painted_bytes:
                c = _nearest(paint, o, k)
                rep['holes filled from a neighbour'] += 1
            t[4 * o + k] = idx[c] if c is not None else (2 if ink >> (7 - k) & 1 else 1)
    return bytes(t), pal, rep


def table_now(patch, bank4):
    """The colour table as the hooks hold it when bank 4 is as given (a chunk of the recording starts after
    characters have turned: their graphics are mirrored in place, and the table with them): each painted figure
    whose rows are all the game's mirror of the start's (0x7053) has its painting mirrored; bank 4 itself gives the
    unpainted colours. -> (table, report)"""
    rev = bank4[0x700:0x800]
    rep = Counter()
    paint = dict(patch.paint_px)
    for o, wb, h in patch.paint_geom:
        rows = [(bytes(patch.bank4[o + y * wb:o + y * wb + wb]), bytes(bank4[o + y * wb:o + y * wb + wb])) for y in range(h)]
        if all(a == b for a, b in rows):
            continue
        if all(bytes(rev[x] for x in reversed(a)) == b for a, b in rows):
            rep['figures mirrored'] += 1
            for y in range(h):
                for xb in range(wb):
                    for k in range(4):
                        c = patch.paint_px.get((o + y * wb + xb, k))
                        key = (o + y * wb + wb - 1 - xb, 3 - k)
                        if c is None:
                            paint.pop(key, None)
                        else:
                            paint[key] = c
        else:
            rep['figures neither as at the start nor mirrored'] += 1
    t, pal, r = colour_table(bank4, paint, patch.tile_cols)
    if pal != patch.pal:
        rep['palette differs'] += 1
    return t, rep


def _nearest(paint, o, k):
    """The painted colour nearest pixel k of byte o along its row (the same byte's pixels first, then the bytes beside)."""
    for d in range(1, 16):
        for oo, kk in ((o, k - d), (o, k + d), (o + (k - d) // 4, (k - d) % 4), (o + (k + d) // 4, (k + d) % 4)):
            c = paint.get((oo, kk))
            if c is not None:
                return c
    return None


def pal9(pal):
    """The painted palette for the setup (pal9): a count, then the Next's two bytes for each (RRRGGGBB, then B's low bit)."""
    return bytes((len(pal),)) + b''.join(bytes((c >> 1 & 0xFF, c & 1)) for c in pal)


CODE_PAGE, ROM_PAGE, DATA_PAGE, BACKUP_PAGE, ART_PAGE = 24, 25, 26, 27, 28
FRONT_BANK = 28                         # 16K: the front end's page (56), the loading picture (57, abadia_hold.inc PIC_PAGE)
ENH_PAPER = (0x49, 0x00)                # the Enhanced build's window background, 9-bit: dark grey (73, 73, 73), the
                                        # colour of the 'air' pieces too (Jon, 2026-12-09; darker at night: to come)
HOLD_FRAMES = 200                       # the loading picture held at the start: 4 s, or a key (Jon, 2026-12-09)
INTRO_BANK = 25                         # the start's Layer 2 (abadia_hold.inc): 16K banks 25-27
SCREEN_PAGE, ROWS_PAGE, MISC_PAGE = 58, 64, 69  # the front end's art (asm abadia_front.inc)
SCREEN_PAGES = (58, 59, 60)             # the title screen and the controls page, zx0 (f_screen): a directory at
                                        # SCREEN_PAGE's start (screen x 6 Layer 2 pages: page, address at slot 6),
                                        # then the streams, none across a page
STOCK_SITES = {UPDATE_EXIT: SITES[UPDATE_EXIT], KEY: SITES[KEY]}   # the original graphics: the menu's hook and the controls

# ---- the Next's controls (kread in the hooks): what the game's keyboard scan is given ---------------------------------
K_FWD, K_LEFT, K_RIGHT, K_ADSO, K_SPACE = 0x45, 0x25, 0x24, 0x47, 0x2F   # the actions' Amstrad key numbers (asm K_*)
T_ARROW = ((3, 0x10, K_LEFT), (4, 0x10, K_ADSO), (4, 0x08, K_FWD), (4, 0x04, K_RIGHT))      # Caps + 5 6 7 8
T_SIN2 = ((3, 0x01, K_LEFT), (3, 0x02, K_RIGHT), (3, 0x04, K_ADSO), (3, 0x08, K_FWD), (3, 0x10, K_SPACE))
T_LOW = T_SIN2[:4] + ((3, 0x10, K_LEFT),)                                                    # 5: a cursor joystick's left
T_SIN1 = ((4, 0x10, K_LEFT), (4, 0x08, K_RIGHT), (4, 0x04, K_ADSO), (4, 0x02, K_FWD), (4, 0x01, K_SPACE))
T_CUR = ((4, 0x10, K_ADSO), (4, 0x08, K_FWD), (4, 0x04, K_RIGHT), (4, 0x01, K_SPACE))
T_PAD = ((8, 0x08, K_FWD), (8, 0x02, K_LEFT), (8, 0x01, K_RIGHT), (8, 0x04, K_ADSO), (8, 0x10, K_SPACE), (8, 0x40, K_ADSO),
         (8, 0x20, K_SPACE), (8, 0x80, K_SPACE))
ROW_HI = (0xFE, 0xFD, 0xFB, 0xF7, 0xEF, 0xDF, 0xBF, 0x7F)   # k_rows + k: the row whose port high byte is ROW_HI[k]


def key_modes(nr05):
    """NR $05 -> bit n set for a joystick in mode n (0 Sinclair 2, 1 Kempston 1, 2 cursor, 3 Sinclair 1, 4 Kempston 2,
    5 MD 1, 6 MD 2, 7 keys)."""
    j1 = (nr05 >> 6 & 3) | (4 if nr05 & 8 else 0)
    j2 = (nr05 >> 4 & 3) | (4 if nr05 & 2 else 0)
    return 1 << j1 | 1 << j2


def key_rows(rows, nr05, keytab, pad1f=0, pad37=0):
    """rows: the 8 rows as read (k: port high byte ROW_HI[k]); keytab: the game's key table (0x6EC6, by Amstrad key
    number); pad1f / pad37: those ports' bytes (active high). -> the 8 rows the game is given (kread's model)."""
    k = [v & 0xFF for v in rows] + [0xFF]
    if not k[7] & 2:                                    # Symbol Shift: the game's own
        return k[:8]
    modes = key_modes(nr05)

    def kmap(table):
        n = 0
        for row, bit, act in table:
            if not k[row] & bit:
                k[row] |= bit
                n += 1
                v = keytab[act]
                if v != 0xFE:
                    k[v & 7] &= ~(1 << (v >> 3 & 7)) & 0xFF
        return n
    if not k[0] & 1:                                    # Caps: the arrows (and their Caps hidden)
        if kmap(T_ARROW):
            k[0] |= 1
    else:
        kmap(T_SIN2 if modes & 1 else T_LOW)
        kmap(T_SIN1 if modes & 8 else T_CUR)
    e = (pad1f if modes & 0x22 else 0) | (pad37 if modes & 0x50 else 0)
    k[8] = ~e & 0xFF
    if e:
        kmap(T_PAD)
    return k[:8]


# ---- the game's text, and its English --------------------------------------------------------------------------------
# The dialogue: 56 phrases at 0xC000 in bank 3, each a run of word numbers ending 0xFF (0xF9: the next word follows with
# no space; 0xFA-0xFE: one punctuation mark each, the characters at 0x73BB), then the words at 0xC3E8 (the operand of
# 0x7896's LD HL), each ending in a character with bit 7 set. The decoder takes at most 248 words (0xF9 and up are
# codes). 0x96AA holds a byte for each phrase that is not text (kept).
TEXT_BANK = T.data['sites'][[x['name'] for x in T.data['sites']].index('local.text.phrases')]['bank']
PHRASES, WORDS_AT, WORDS_OPERAND = S('local.text.phrases'), S('local.text.words'), S('local.text.words_ld') + 1
TEXT_END = S('local.text.end')          # the end of the Spanish words: the English must end before it
PUNCT = {',': 0xFE, '.': 0xFD, '?': 0xFB}   # the game's own marks ('<' comma, '=' full stop, '?')
MAXWORDS = 249
NPHRASES = 56
# strings printed by 0x8FC5 from the bytes after its CALL, up to 0xFF: a translation has the same length
FIXED = {
    S('local.text.load'): ('CARGA DE SITUACIONES', 'LOAD A SAVED GAME   '),
    S('local.text.tape'): ('PON EL CASSETTE EN MARCHA', 'PRESS PLAY ON THE TAPE   '),
    S('local.text.press_l'): ('PULSA L', 'PRESS L'),
    S('local.text.solved'): ('HAS RESUELTO EL', 'YOU HAVE SOLVED'),
    S('local.text.percent'): ('  0  POR CIENTO', '  0  PER CENT  '),
    S('local.text.inquiry'): ('DE LA INVESTIGACION', 'OF THE INQUIRY     '),
    S('local.text.start'): ('PULSA ESPACIO PARA EMPEZAR', 'PRESS SPACE TO START      '),
    S('local.text.space'): ('         PULSA ESPACIO', '         PRESS SPACE  '),
    S('local.text.read_error'): ('ERROR DE LECTURA', '   READ ERROR   '),
}
# Not translated: 0xAAE0-0xAB3F is a dead copy of 0x8112-0x8171 (nothing refers to it) and 0xAB40 starts a 255-byte
# buffer the game fills (0x70A4); "S:N" at 0x9076 only shows which key answers yes, and the key is read elsewhere.
# the hours of the day: seven fields of 7 at 0x8F93 (the Spanish with joined letters in the font's '-' '.' '/' '>')
HOURS_AT = S('local.text.hours')
HOURS = {'es': ' NOCHE  PRIMA TERCIA  SEXTA  NONA  V>PERASCOM-./>', 'en': ' NIGHT  PRIME  TERCE  SEXT   NONE  VESPERSCOMPLIN'}
FONT_AT = S('local.font')               # 8 bytes a glyph from '-' (0x2D); ' ' is drawn from its own glyph elsewhere
MARKS_AT = S('local.text.marks')        # the five marks phrase codes 0xFA-0xFE print
# The NXC language standard (Fred, El Capitan Trueno; docs/formats/NXCR-EXPORT.md "Original graphics with translations"):
# the patch's default build is English (INF1 game_language=en, game_language_name=English, set by nxcout), every other
# language a SET2 language entry; the original release's identity stays in the target. The release is Spanish.
LANGUAGES = {'es': 'Spanish', 'ru': 'Russian'}   # the language sets: the release's own text; our Russian
RELEASE_LANGUAGE = 'es'
ENGLISH = (
    'SECRETUM FINIS AFRICAE, MANUS SUPRA AAA IDOLUM AGE PRIMUM ET SEPTIMUM DE QUATUOR',
    'WELCOME TO THIS ABBEY, BROTHER. I BEG YOU TO FOLLOW ME. SOMETHING TERRIBLE HAS HAPPENED',
    'I FEAR THAT ONE OF THE MONKS HAS COMMITTED A CRIME. I BEG YOU TO FIND HIM BEFORE BERNARD GUI ARRIVES, FOR I DO NOT WISH THE NAME OF THIS ABBEY TO BE STAINED',
    'YOU MUST OBEY MY ORDERS AND THOSE OF THE ABBEY. ATTEND THE OFFICES AND THE MEALS. AT NIGHT YOU MUST BE IN YOUR CELL',
    'LEAVE THE MANUSCRIPT OF VENANTIUS OR I WILL TELL THE ABBOT',
    'GIVE ME THE MANUSCRIPT, BROTHER WILLIAM',
    'YOU ARE LATE, BROTHER WILLIAM',
    'THIS IS YOUR CELL. I MUST GO',
    'I ORDER YOU TO COME',
    'YOU MUST LEAVE THE BUILDING, BROTHER',
    'I WILL TELL THE ABBOT',
    'WE MUST GO TO THE CHURCH, MASTER',
    'WE MUST GO TO THE REFECTORY, MASTER',
    'YOU MAY GO TO YOUR CELLS',
    'YOU HAVE NOT OBEYED MY ORDERS. LEAVE THIS ABBEY FOR EVER',
    'LISTEN, BROTHER, I HAVE FOUND A STRANGE BOOK IN MY CELL',
    'GO INTO YOUR CELL, BROTHER WILLIAM',
    'BERNARD HAS ARRIVED. YOU MUST ABANDON THE INVESTIGATION',
    'SHALL WE SLEEP, MASTER?',
    'WE MUST FIND A LAMP, MASTER',
    'COME HERE, BROTHER WILLIAM',
    'BROTHERS, VENANTIUS HAS BEEN MURDERED',
    'YOU MUST KNOW THAT THE LIBRARY IS A SECRET PLACE. ONLY MALACHI MAY ENTER IT. YOU MAY GO',
    'LET US PRAY',
    'BROTHERS, BERENGAR HAS DISAPPEARED. I FEAR THAT ANOTHER CRIME HAS BEEN COMMITTED',
    'YOU MAY EAT, BROTHERS',
    'BROTHERS, BERENGAR HAS BEEN FOUND MURDERED',
    'COME, BROTHER WILLIAM, WE MUST FIND SEVERINUS',
    'DEAR GOD... THEY HAVE MURDERED SEVERINUS AND LOCKED HIM IN',
    'BERNARD WILL LEAVE THE ABBEY TODAY',
    'TOMORROW YOU WILL LEAVE THE ABBEY',
    'IT WAS TRUE, IT HAD THE POWER OF A THOUSAND SCORPIONS',
    'MALACHI IS DEAD',
    'IT IS YOU, WILLIAM... COME IN, I WAS WAITING FOR YOU. TAKE IT, HERE IS YOUR REWARD',
    'YOU ARE DEAD, BROTHER WILLIAM, YOU HAVE FALLEN INTO THE TRAP',
    'VENERABLE JORGE, YOU CANNOT SEE IT, BUT MY MASTER IS WEARING GLOVES. TO TURN THE PAGES HE WOULD HAVE TO WET HIS FINGERS ON HIS TONGUE UNTIL HE HAD TAKEN ENOUGH POISON',
    'HE IS EATING THE BOOK, MASTER',
    'YOU MUST LEAVE THE ABBEY NOW',
    'IT IS VERY STRANGE, BROTHER WILLIAM. BERENGAR HAD BLACK STAINS ON HIS TONGUE AND ON HIS FINGERS',
    'IT WILL SOON BE DAWN, MASTER',
    'THE LAMP IS RUNNING OUT',
    'YOU HAVE ENTERED MY CELL',
    'THE LAMP HAS RUN OUT',
    'WE WILL NEVER GET OUT OF HERE',
    'WAIT, BROTHER',
    'TAKE YOUR PLACE, BROTHER WILLIAM',
    'IT IS THE COENA CIPRIANI OF ARISTOTLE. NOW YOU WILL UNDERSTAND WHY I HAD TO PROTECT IT. EVERY WORD WRITTEN BY THE PHILOSOPHER HAS DESTROYED A PART OF THE LEARNING OF CHRISTENDOM. I KNOW THAT I HAVE ACTED BY THE WILL OF THE LORD... READ IT, THEN, BROTHER WILLIAM. AFTERWARDS I WILL SHOW IT TO YOU, BOY',
    'IT WAS A GOOD IDEA, WAS IT NOT? BUT NOW IT IS TOO LATE',
    'I WISH YOU TO MEET THE OLDEST AND WISEST MAN IN THE ABBEY',
    'VENERABLE JORGE, THE MAN BEFORE YOU IS BROTHER WILLIAM, OUR GUEST',
    'WELCOME, VENERABLE BROTHER, AND LISTEN TO WHAT I TELL YOU. THE WAYS OF THE ANTICHRIST ARE SLOW AND CROOKED. HE COMES WHEN YOU LEAST EXPECT HIM. DO NOT WASTE THE LAST DAYS',
    'I AM SORRY, VENERABLE BROTHER, YOU MAY NOT GO UP TO THE LIBRARY',
    'IF YOU WISH, BERENGAR WILL SHOW YOU THE SCRIPTORIUM',
    'HERE WORK THE BEST COPYISTS OF THE WEST',
    'VENANTIUS WORKED HERE',
    'VENERABLE BROTHER, I AM SEVERINUS, IN CHARGE OF THE INFIRMARY. I WISH TO WARN YOU THAT VERY STRANGE THINGS HAPPEN IN THIS ABBEY. SOMEONE DOES NOT WANT THE MONKS TO DECIDE FOR THEMSELVES WHAT THEY SHOULD KNOW',
)


def _words(text):
    import re
    return re.findall(r"\.\.\.|[A-Z0-9]+|[,.?]", text)


def phrase_tokens(text):
    """-> [word or mark]; '...' is three full stops."""
    out = []
    for w in _words(text):
        out += ['.'] * 3 if w == '...' else [w]
    return out


def encode(phrases):
    """English phrases -> (phrase bytes, word bytes) as the game's decoder reads them. Words by frequency, so the
    decoder's walk to a word is short for the common ones."""
    from collections import Counter as C
    toks = [phrase_tokens(t) for t in phrases]
    freq = C(w for t in toks for w in t if w not in PUNCT)
    words = sorted(freq, key=lambda w: (-freq[w], w))
    if len(words) > MAXWORDS:
        raise ValueError('%d words: the decoder takes %d' % (len(words), MAXWORDS))
    index = {w: i for i, w in enumerate(words)}
    pb = bytearray()
    for t in toks:
        for w in t:
            pb.append(PUNCT[w] if w in PUNCT else index[w])
        pb.append(0xFF)
    wb = bytearray()
    for w in words:
        if not all(ch.isdigit() or 'A' <= ch <= 'Z' for ch in w):
            raise ValueError('no glyph for a character of %r' % w)
        wb += w[:-1].encode('ascii') + bytes((ord(w[-1]) | 0x80,))
    return bytes(pb), bytes(wb)


def decode(view, words_at=None):
    """The game's phrases as its decoder (0x7870-0x78C2) reads them from a 64K view with the text bank at 0xC000:
    -> [text], marks as ',' '.' '?' (others as the character the game draws for them)."""
    words_at = words_at or (view[WORDS_OPERAND] | view[WORDS_OPERAND + 1] << 8)
    marks = {0xFA + i: chr(view[MARKS_AT + i] & 0x7F) for i in range(5)}
    shown = {'<': ',', '=': '.', '?': '?'}
    out, a = [], PHRASES
    for n in range(NPHRASES):
        t, space = '', True
        while True:
            c = view[a]
            a += 1
            if c == 0xFF:
                break
            if c >= 0xFA:
                t += shown.get(marks[c], marks[c])
                continue
            if c == 0xF9:
                c, space = view[a], False
                a += 1
            w, k = '', words_at
            for _ in range(c):
                while not view[k] & 0x80:
                    k += 1
                k += 1
            while True:
                w += chr(view[k] & 0x7F)
                if view[k] & 0x80:
                    break
                k += 1
            t += (' ' if space and t else '') + w
            space = True
        out.append(t.replace(' ,', ',').replace(' .', '.'))
    return out


def w_glyph(view):
    """The font's W draws an N with a tilde (the Spanish words spell their N-tilde with W): an English W is the
    font's own M upside down."""
    m = FONT_AT + (ord('M') - 0x2D) * 8
    return bytes(view[m + 7 - r] for r in range(8))


# ---- Russian (2026-12-10): our translation (abadia_del_crimen_ru, reviewed), Leonis's Trueno convention: А В С Е Н М О
# Р Т Х share the Latin glyphs, the other letters have codes from 0x5B the release's font never had, so the font moves
# to the alt ROM's old character set (RU_FONT_AT: nothing reads it) and the printer's base with it (FONT_BASE)
RU_SHARED = dict(zip('АВСЕНМОРТХ', 'ABCEHMOPTX'))
RU_OWN = 'БГДЁЖЗИЙКЛПУФЦЧШЩЪЫЬЭЮЯ'
RU_LIGATURES = ('⟨ЧЕ⟩', '⟨РИ⟩')         # the hours' joined letters (ПОВЕЧЕРИЕ in 7 cells)
RU_CODES = {**{c: ord(l) for c, l in RU_SHARED.items()}, **{c: 0x5B + i for i, c in enumerate(RU_OWN)},
            **{l: 0x5B + len(RU_OWN) + i for i, l in enumerate(RU_LIGATURES)},
            '%': 0x5B + len(RU_OWN) + len(RU_LIGATURES), '-': 0x2D, ' ': 0x20,
            **{ch: ord(ch) for ch in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789'}}
RU_FONT_AT = 0x3D00                     # the Russian font in the alt ROM (code 0x2D's glyph there; 0x7E's at 0x3F88)
FONT_BASE = S('local.font.base') + 1    # the printer's LD DE,font: its operand


def ru_codes(text):
    """Russian text (uppercase, the hours' joined letters as tokens) -> the game's codes."""
    out, i = bytearray(), 0
    while i < len(text):
        k = text[i:i + 4] if text[i] == '⟨' else text[i]
        if k not in RU_CODES:
            raise ValueError('no glyph for %r in %r' % (k, text))
        out.append(RU_CODES[k])
        i += len(k)
    return bytes(out)


def ru_encode(phrases):
    """As encode(), the words through RU_CODES: words by frequency, at most MAXWORDS."""
    import re
    from collections import Counter as C
    toks = []
    for t in phrases:
        tk = []
        for w in re.findall(r'\.\.\.|⟨..⟩|[A-ZА-ЯЁ0-9-]+(?:⟨..⟩[A-ZА-ЯЁ0-9-]*)*|[,.?]', t):
            tk += ['.'] * 3 if w == '...' else [w]
        toks.append(tk)
    freq = C(w for t in toks for w in t if w not in PUNCT)
    words = sorted(freq, key=lambda w: (-freq[w], w))
    if len(words) > MAXWORDS:
        raise ValueError('%d Russian words: the decoder takes %d' % (len(words), MAXWORDS))
    index = {w: i for i, w in enumerate(words)}
    pb = bytearray()
    for t in toks:
        for w in t:
            pb.append(PUNCT[w] if w in PUNCT else index[w])
        pb.append(0xFF)
    wb = bytearray()
    for w in words:
        b = ru_codes(w)
        wb += b[:-1] + bytes((b[-1] | 0x80,))
    return bytes(pb), bytes(wb), toks


def translation(banks, lang):
    """-> [(bank, offset, new bytes)] for a language build (none for Spanish, the game's own). Every changed range's
    original bytes are checked first. Russian's font itself is not a game bank's: Patch puts it in the ROM page."""
    if lang == 'es':
        return []
    if lang not in ('en', 'ru'):
        raise ValueError('no such language: %s' % lang)
    view = bytes(BANK) + bytes(banks[5]) + bytes(banks[2]) + bytes(banks[TEXT_BANK])
    if lang == 'ru':
        from . import abadia_del_crimen_ru as RU
        pb, wb, _t = ru_encode(RU.PHRASES)
        at = PHRASES + len(pb)
        if at + len(wb) > TEXT_END:
            raise ValueError('the Russian text needs %d bytes, %d are free' % (len(pb) + len(wb), TEXT_END - PHRASES))
        if view[WORDS_OPERAND:WORDS_OPERAND + 2] != zt.w16(WORDS_AT) or view[FONT_BASE:FONT_BASE + 2] != zt.w16(FONT_AT):
            raise ValueError('the dictionary pointer or the font\'s base is not the release\'s')
        out = [(TEXT_BANK, PHRASES - BX, pb + wb), _bank(WORDS_OPERAND) + (zt.w16(at),),
               _bank(FONT_BASE) + (zt.w16(RU_FONT_AT),)]
        for key, (es, en, ru) in RU.FIXED.items():
            a = S('local.text.' + key)
            if len(ru) != len(es) or view[a:a + len(es)] != es.encode('latin-1') or view[a + len(es)] != 0xFF:
                raise ValueError('the text at %04X is not the release\'s, or its Russian has another length' % a)
            out.append(_bank(a) + (ru_codes(ru),))
        hours = ru_codes(''.join(RU.HOURS))
        if view[HOURS_AT:HOURS_AT + 49] != HOURS['es'].encode('latin-1') or len(hours) != 49:
            raise ValueError('the hours of the day are not the release\'s, or the Russian is not 7 x 7')
        out.append(_bank(HOURS_AT) + (hours,))
        return out
    pb, wb = encode(ENGLISH)
    at = PHRASES + len(pb)
    if at + len(wb) > TEXT_END:
        raise ValueError('the English text needs %d bytes, %d are free' % (len(pb) + len(wb), TEXT_END - PHRASES))
    if view[WORDS_OPERAND:WORDS_OPERAND + 2] != zt.w16(WORDS_AT):
        raise ValueError('the dictionary pointer is not the release\'s')
    out = [(TEXT_BANK, PHRASES - BX, pb + wb), _bank(WORDS_OPERAND) + (zt.w16(at),)]
    for a, (es, en) in FIXED.items():
        if len(es) != len(en) or view[a:a + len(es)] != es.encode('latin-1') or view[a + len(es)] != 0xFF:
            raise ValueError('the text at %04X is not the release\'s, or its English has another length' % a)
        out.append(_bank(a) + (en.encode('ascii'),))
    if view[HOURS_AT:HOURS_AT + 49] != HOURS['es'].encode('latin-1'):
        raise ValueError('the hours of the day are not the release\'s')
    out.append(_bank(HOURS_AT) + (HOURS['en'].encode('ascii'),))
    w = FONT_AT + (ord('W') - 0x2D) * 8
    out.append(_bank(w) + (w_glyph(view),))
    return out


MENU_TEXT = {'en': ('LA ABADIA DEL CRIMEN', 'GAME PAUSED', 'ENTER   RESUME', '2       OPTIONS', 'OPTIONS',
                    ('3 INFINITE OBEDIENCE', '4 INFINITE DAYS', '5 REDEFINE KEYS'), '1  BACK', 'ENTER  RESUME'),
             'es': ('LA ABADIA DEL CRIMEN', 'JUEGO EN PAUSA', 'ENTER   CONTINUAR', '2       OPCIONES', 'OPCIONES',
                    ('3 OBEDIENCIA INFINITA', '4 DIAS INFINITOS', '5 REDEFINIR TECLAS'), '1  VOLVER', 'ENTER  CONTINUAR')}
# Options' 5 (asm pz_redef): a prompt for each move (20 characters at most), then the names of ENTER and SPACE (7)
REDEFINE = {'en': (('KEY FOR FORWARD', 'KEY FOR TURN LEFT', 'KEY FOR TURN RIGHT', 'KEY FOR ADSO'), 'ENTER', 'SPACE'),
            'es': (('TECLA PARA AVANZAR', 'TECLA GIRO IZQUIERDA', 'TECLA GIRO DERECHA', 'TECLA PARA ADSO'), 'ENTER', 'ESPACIO')}
from . import abadia_del_crimen_ru as _RU          # noqa: E402  Russian: the menu's and the prompts' (RU_CODES)
MENU_TEXT['ru'] = tuple(tuple(x) if isinstance(x, list) else x for x in _RU.PAUSE_MENU)
REDEFINE['ru'] = (tuple(_RU.REDEFINE[0]), _RU.REDEFINE[1], _RU.REDEFINE[2])


PITCH = 12                              # lines a line of the front end's text (asm abadia_front.inc PITCH)
ACUTE = {'Á': 'A', 'É': 'E', 'Í': 'I', 'Ó': 'O', 'Ú': 'U'}     # a game letter with an acute accent in its free row 0


def hold_image(screen):
    """The loading picture as the hold draws it: 192 rows of 256 Layer 2 indices (the ULA's colours, 8-15 bright)."""
    rows = []
    for y in range(192):
        off = (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2
        row = bytearray()
        for col in range(32):
            at = screen[hwaddr.SCREEN_SIZE + (y >> 3) * 32 + col] if screen else 0
            b = screen[off + col] if screen else 0
            ink, paper = (at & 7) | (at >> 3 & 8), (at >> 3 & 7) | (at >> 3 & 8)
            row += bytes(ink if b >> (7 - k) & 1 else paper for k in range(8))
        rows.append(bytes(row))
    return rows


def hold_cases(nex, z80, patch):
    """The start's hold through the boot (nextboot, NextZXOS's ROM 3), with the keyboard held as each case says (frames
    from the first raster read): Layer 2 at the game start against hold_image, still on show (port 0x123B 2, its second
    palette, INTRO_BANK), slots 0 and 1 back to the ROM, and the frames it took. 1. no key: HOLD_FRAMES; 2. a key held
    to frame 10 (the NXC menu's ENTER), none, then one at frame 60: about 60; 3. a key held throughout: HOLD_FRAMES.
    A broken build (neg_hold: the hold never waits) must be caught. -> Counter"""
    import copy
    import tempfile
    from . import nextboot
    c = Counter()
    s = zt.Z80Snapshot(str(z80))
    want = hold_image(patch.screen)

    def run(nexfile, keys):
        orig, origw = nextboot.NextPorts.read_port, nextboot.NextPorts.write_port
        reads = [0]
        ay = {'sel': 0}

        def rp(self, regs, port):
            if port == hwaddr.PORT_NEXT_REG_DATA and self.st['sel'] == 0x1F:
                reads[0] += 1
            if port & 0xFF == 0xFE:
                return 0xFE if keys(reads[0] // nextboot.RASTER_LINES) else 0xFF
            return orig(self, regs, port)

        def wp(self, regs, port, value, *x):
            if port == hwaddr.PORT_AY_REG:
                ay['sel'] = value
            elif port == hwaddr.PORT_AY_DATA:
                ay[ay['sel'] & 15] = value
            return origw(self, regs, port, value, *x)
        nextboot.NextPorts.read_port, nextboot.NextPorts.write_port = rp, wp
        try:
            st = nextboot.boot(str(nexfile), s.pc, sysrom=nextboot.system_rom3()[0])
        finally:
            nextboot.NextPorts.read_port, nextboot.NextPorts.write_port = orig, origw
        st['ay'] = ay
        mmu0 = st['mmu'][0]
        rows = []
        for r in range(192):
            st['mmu'][0] = INTRO_BANK * 2 + r // 32
            rows.append(bytes(st['mem'][(r % 32) * 256 + x] for x in range(256)))
        st['mmu'][0] = mmu0
        return st, rows, reads[0] // nextboot.RASTER_LINES

    on = bool(patch.screen)
    cases = (('no key', lambda f: False, HOLD_FRAMES), ('a key after the NXC menu\'s ENTER let go', lambda f: f < 10 or f >= 60, 60),
             ('a key held throughout', lambda f: True, HOLD_FRAMES))
    for name, keys, frames in cases:
        st, rows, got = run(nex, keys)
        if rows != want:
            c['hold, %s: Layer 2 not the picture (%d rows)!' % (name, sum(1 for a, b in zip(rows, want) if a != b))] += 1
        if st['ports'].get(hwaddr.PORT_LAYER2) != 2 or st['nr'].get(0x12) != INTRO_BANK or not st['nr'].get(0x43, 0) & 4:
            c['hold, %s: the picture not left on show!' % name] += 1
        if st['mmu'][0] != 0xFF or st['mmu'][1] != 0xFF:
            c['hold, %s: slots 0 and 1 not back to the ROM!' % name] += 1
        if any(st['ay'].get(r, 1) & 15 for r in (8, 9, 10)):
            c['hold, %s: the AY still sounding at the game start (a screech)!' % name] += 1
        if on and not frames - 2 <= got <= frames + 2:
            c['hold, %s: %d frames, not %d!' % (name, got, frames)] += 1
        c['hold, %s: cases (%d frames)' % (name, got)] += 1
        if not on:
            break
    if on:
        b = copy.deepcopy(patch)                                # the control: the hold's wait never called
        a = b.syms['neg_hold'] - b.syms['setup']
        b.stub_extra = b.stub_extra[:a] + b'\x00' * 3 + b.stub_extra[a + 3:]
        with tempfile.TemporaryDirectory() as tmp:
            f = os.path.join(tmp, 'broken.nex')
            zt.convert(str(z80), f, patch=b, quiet=True)
            _st, _rows, got = run(f, lambda f: False)
            c['hold: a broken build caught' if got < HOLD_FRAMES - 2 else 'hold: a broken build MISSED!'] += 1
    return c


def redefine_text(lang):
    """The bytes at REDEF_TEXT in the pictures' page: 4 prompts of 20 characters and 0, two names of 7 and 0 (in the
    game's codes: Russian's through RU_CODES, printed from REDEF_FONT, menu_font)."""
    prompts, enter, space = REDEFINE[lang]
    enc = ru_codes if lang == 'ru' else (lambda t: t.encode('ascii'))
    out = b''
    for t in prompts:
        if len(t) > 20:
            raise ValueError('redefine prompt too long: %r' % t)
        out += enc(t.ljust(20)) + b'\x00'
    for t in (enter, space):
        if len(t) > 7:
            raise ValueError('key name too long: %r' % t)
        out += enc(t.ljust(7)) + b'\x00'
    return out


def menu_font(lang):
    """The in-game menu's glyphs for a language, 96 x 8 bytes from space (asm REDEF_FONT): the shared menu font (space
    to Z), or for Russian the game's own font's letters from 0x2D (abadia_del_crimen_ru.FONT), so its prompts and pictures
    are all in one hand."""
    from . import pausemenu
    base = pausemenu.FONT.read_bytes()
    if lang != 'ru':
        return base.ljust(96 * 8, b'\x00')
    t = bytearray(base[:(0x2D - 0x20) * 8].ljust((0x2D - 0x20) * 8, b'\x00'))
    t += ru_font()
    return bytes(t.ljust(96 * 8, b'\x00'))
T_OBEY, T_DAYS = S('local.trainer.obedience'), S('local.trainer.days')
TRAINERS = (('Infinite obedience', T_OBEY, 0x32, 0x3A), ('Infinite days', T_DAYS, 0x3C, 0x00))   # name, address, off, on


STATUS_COL = 25                         # a trainer's ON / OFF in the Options picture (asm pz_menu: HW_ATTR + 32 x row + 25)


def menu_art(lang):
    """The in-game menu's Home and Options pictures: the shared ones (pausemenu.pictures), or for Russian the same layout
    in menu_font('ru') with the text in the game's codes."""
    from . import pausemenu
    for t in MENU_TEXT[lang][5][:len(TRAINERS)]:    # a trainer's line ends before its ON / OFF (asm: column 25)
        if 3 + len(t) > STATUS_COL:
            raise ValueError('the menu line %r runs into its ON / OFF at column %d' % (t, STATUS_COL))
    if lang != 'ru':
        (hp, _h), (op, _o) = pausemenu.pictures(*MENU_TEXT[lang])
        return hp, op
    font = menu_font('ru')
    c = lambda t: ru_codes(t).decode('latin-1')
    title, paused, resume, options, head, trainers, back, resume2 = MENU_TEXT['ru']
    hp, _h = pausemenu.screen(font, c(title), [(7, c(paused), 0o15), (13, c(resume), 0o17), (15, c(options), 0o17)])
    n = len(trainers)
    op, _o = pausemenu.screen(font, c(head), [(r, c(t), 0o17) for r, t in zip(pausemenu.trainer_rows(n), trainers)]
                              + [(17 + 3 * max(0, n - 3), c(back), 0o17), (19 + 3 * max(0, n - 3), c(resume2), 0o17)])
    return hp, op


class Patch:
    name = 'La Abadia del Crimen: the figures as hardware sprites'
    uses_printer_buffer = True          # the game's code runs in 0x5B00-0x5BFF
    keep_printer_buffer = True
    hook_page_data = b''
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin, outside game memory

    def __init__(self, source=None, palette=None, stock=False, lang='en', paint=None, screen=None, rooms=None, hud=None,
                 music=True, scenery=False, pack_path=None):
        """paint: Enhanced colours, the painted figures (paint_dir(); '' = the game's own two colours). scenery: Painted
        scenery, the whole-room pictures (rooms_dir()) read from the .nxb beside the patch, and the painted panel
        (hud_dir()). The two are independent (owner, 2026-12-15: "Enhanced Colours are Sprites and indivudals items in
        the scenery not the blanket painted backdrop"), so every build lays Layer 2's palette out the same way, from all
        the paintings there are, and lists the same banks: each option then changes only its own bytes (a colour set and
        a toggle). pack_path: the pack's path written into the build (a test build for a loader that does not write it)."""
        from .build import rom48
        self.source = str(source) if source else None
        self.stock, self.lang = bool(stock), lang
        h = load_profile()['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.ven = bytearray.fromhex(h['ven'])
        setup = bytearray(bytes.fromhex(h['setup']))
        if palette:                                     # (paper, ink) as Next 8-bit colours, for a look at the layer
            at = self.syms['pal'] + 2 - self.syms['setup']
            setup[at:at + 4] = bytes(b for v in palette for b in (v, (v | v >> 1) & 1))   # 9-bit pairs, as 8-bit writes
        self.table = self.pal = None
        self.tile_cols, self.ttable, self.l2 = (), None, None
        self.pictures, self.pic_report = {}, Counter()  # with Painted scenery: {room: Layer 2 bytes}
        self.all_pictures = {}                          # every room's picture, the option on or not (the pack's)
        self.pack, self.pack_made = b'', []             # the .nxb's bytes and what each entry is made from
        self.pack_fits = None
        self.pack_path = pack_path
        self.dark = PAPER                               # the lamp's darkness colour (DARKC with the pictures)
        self.pal_day = self.pal_night = None            # with the rooms' pictures: Layer 2's colours by day and at night
        self.hud = self.hud_all = None                  # the painted panel (hud_build): with Painted scenery
        if paint is None:                               # the Enhanced colours: paint_dir(); '' = unpainted (the
            paint = paint_dir()                         # original's two colours)
        self.scenery = bool(scenery)
        self.ula = not paint and not palette and not stock and source is not None   # the unpainted build: the window's
                                                        # paper and ink follow the game's own (attr_body; the pictures'
                                                        # palette goes first with Painted scenery)
        if rooms is None:                               # the whole-room pictures: rooms_dir(); '' = none
            rooms = rooms_dir()
        if source and not stock:                        # the table from bank 4, the paintings, the rooms
            snap = zt.Z80Snapshot(str(source))
            self.bank4 = bytes(snap.banks[4])
            if IMPORTED:                                # the game's graphics as read back: the tables follow them
                b4 = bytearray(self.bank4)
                for b, at, new in imported_game({}, lang):
                    if b == 4:
                        b4[at:at + len(new)] = new
                self.bank4 = bytes(b4)
            self.paint_report = Counter()
            pnt = {}
            imp = bool(IMPORTED)                        # a rebuild from a recipe's export: no painting is read
            if paint and not imp:
                pnt, self.paint_report = _painted_cached(paint)
                self.paint_report = Counter(self.paint_report)
            self.paint_px, self.paint_geom = pnt, self.paint_report.pop('geometry', [])
            pics = _room_pictures_cached(rooms) if rooms and not imp else {}
            kit = paint or paint_dir()                  # the palette's layout: every painting there is, the build's own
            self.pal = (_nine_colours(IMPORTED['palette-painted']) if imp   # options or not (the same in every build)
                        else shared_palette(kit, pics))
            self.table, _pal, r = colour_table(self.bank4, pnt, pal=self.pal)
            if imp and paint:                           # the painted figures as read back; the rest is derived
                t = bytearray(self.table)
                for _b, off, fw, fh, _part in FIGURES:
                    t[4 * off:4 * (off + fw * fh)] = IMPORTED['figure-colours-%04x' % off]
                self.table = bytes(t)
            self.paint_report.update(r)
            idx = {c: PAL_FIRST + i for i, c in enumerate(self.pal)}
            tpnt = _painted_tiles_cached(paint) if paint and not imp else {}
            self.tile_cols = tuple(sorted(set(tpnt.values())))   # Enhanced colours: the scenery's pieces painted too
            self.ttable, r = tile_table(self.bank4, tpnt, idx)   # (a room with its picture shows the picture there:
                                                                 # the paper from TTM_PAGE, v_ttp)
            if imp and paint:
                self.ttable = bytes(IMPORTED['tiles-painted'])
            self.paint_report.update(r)
            room_px = {int(k[5:]): v for k, v in IMPORTED.items() if k.startswith('room-')}
            if pics or room_px:
                if imp:                                 # the panel as read back (its colours: palette-panel)
                    self.hud_all = hud_from_import(self.bank4, _nine_colours(IMPORTED['palette-panel']),
                                                   IMPORTED['panel-painted'], IMPORTED['panel-drawn']) \
                        if 'panel-painted' in IMPORTED else None
                else:
                    if hud is None:                     # the painted panel: hud_dir(); '' = the original's
                        hud = hud_dir()
                    if hud:                             # its colours after the painted ones, the same by night
                        self.hud_all = hud_build(hud, self.bank4, PAL_FIRST + len(self.pal))
                self.pal_day, self.pal_night = l2_palettes(self.pal, self.hud_all['cols'] if self.hud_all else ())
                key = ('rooms', pack_fits(self.pal), rooms if not imp else 'imported')   # the same in every build
                if key not in _CACHE:
                    allp = room_px if imp else {n: bytes(idx[c] for c in px) for n, px in pics.items()}
                    _CACHE[key] = (allp,) + pack_rooms(allp, key[1], None if imp else rooms)
                self.all_pictures, self.pack, self.pack_made, self.pic_report = _CACHE[key]
                self.pack_fits = key[1]
            if (pics or room_px) and self.scenery:      # Painted scenery: the rooms' pictures, the painted panel
                self.pictures = self.all_pictures
                self.hud = self.hud_all
                self.dark = DARKC
            hud_cols = self.hud_all['cols'] if self.hud_all else []
            if PAL_FIRST + len(self.pal) + len(hud_cols) > 255:
                raise ValueError('col_rect\'s LDIRX skips 0xFF: at most %d colours' % (255 - PAL_FIRST))
            if TRANSP in {0x00, 0x02, 0xB4} | {c >> 1 for c in self.pal + hud_cols}:
                raise ValueError('a palette colour is Layer 2\'s transparency colour 0x%02X (asm TRANSP)' % TRANSP)
            shown = bytes(snap.banks[7][:hwaddr.SCREEN_SIZE])
            self.l2 = l2_from_screen(shown)
            if self.hud:                                # the panel as the start shows it, painted
                self.l2[HUD_TOP * 256:] = hud_l2(self.hud, shown)
            setup += pal9(self.pal + hud_cols)
        if IMPORTED and not palette and not stock:      # the window's colours as read back
            at = self.syms['pal'] - self.syms['setup']
            setup[at:at + 6] = IMPORTED['window-colours']
        if paint and not palette:                       # the window's background (9-bit pair): Enhanced colours dark
            at = self.syms['pal'] + 2 - self.syms['setup']   # grey, as the remake; neither: the blue. (Painted scenery
            setup[at:at + 2] = bytes(IMPORTED.get('window-paper-enhanced', ENH_PAPER))   # leaves it: a room's pictures
                                                             # bring their palettes, PIC_PAL, whose paper is black; its
                                                             # bytes are Enhanced colours' own)
        lo = self.syms['HOLD_DATA'] - self.syms['setup']      # the hold's data (abadia_hold.inc) after the set-up
        if len(setup) > lo:
            raise ValueError('the set-up runs into the hold\'s data')
        if screen is not None and len(screen) != hwaddr.SCREEN_SIZE + hwaddr.ATTR_SIZE:
            raise ValueError('the loading picture is %d bytes, not 6,912' % len(screen))
        self.screen = bytes(screen) if screen else None
        self.art = load_art(art_dir())
        self.stub_extra = bytes(setup).ljust(lo, b'\x00') + bytes((1 if screen else 0,)) + zt.w16(HOLD_FRAMES)
        if stock:                                       # no sprite is ever shown: nothing to set up
            self.name = 'La Abadia del Crimen: the original graphics, with the in-game menu'
            self.setup_call = None
            self.stub_extra = b''
        lo, hi = self.syms['ven'], self.syms['ven_end']
        rom = rom48()
        if set(rom[lo:hi]) != {0xFF}:
            raise ValueError('the veneers would overwrite ROM code')
        self.slot1 = (ROM_PAGE, self.syms['regblock'])
        self.altrom = (lo, hwaddr.BANK_SIZE)                      # image 1 from the veneers to the end: the ROM page's bytes (the
        self.altrom0 = (lo, hi)                         # ROM's own but the veneers, and Russian's font at RU_FONT_AT)
        self.ram = bytearray(8192)
        code = bytes.fromhex(h['page'])
        self.ram[:len(code)] = code
        self.ram[lo - 0x2000:hi - 0x2000] = self.ven
        pics_code = bytes.fromhex(h['pics'])            # the pictures' code (the code page only, 0x3D00 up)
        self.ram[self.syms['pics'] - 0x2000:self.syms['pics'] - 0x2000 + len(pics_code)] = pics_code
        if self.ula:
            self.ram[self.syms['v_ula'] - 0x2000] = 1
        if self.pictures:                               # (v_pr and v_skip: each room's, sd_room)
            self.ram[self.syms['v_pics'] - 0x2000] = 1
            self.ram[self.syms['v_dark'] - 0x2000] = DARKC
        if self.hud:                                    # the painted panel: repainted at its writers' rows, shown
            self.ram[self.syms['v_hud'] - 0x2000] = 1
            self.ven[self.syms['v_clip'] - lo] = HUD_TOP + HUD_LINES - 1
            self.ram[lo - 0x2000:hi - 0x2000] = self.ven
        self.page = bytearray(rom[0x2000:BANK])
        self.page[lo - 0x2000:hi - 0x2000] = self.ven
        if lang == 'ru':                                # the Russian font, the printer's base pointing at it (translation)
            from . import abadia_del_crimen_ru as RU
            if RU_FONT_AT < hi or RU_FONT_AT + len(RU.FONT) > BANK:
                raise ValueError('the Russian font does not fit the ROM page past the veneers')
            self.page[RU_FONT_AT - 0x2000:RU_FONT_AT - 0x2000 + len(RU.FONT)] = ru_font()
        art = bytearray(BANK)
        for sym, pic in zip(('HOME_ART', 'OPTIONS_ART'), menu_art(lang)):
            a = self.syms[sym]
            if a + len(pic) > (self.syms['REDEF_TEXT'] if sym == 'OPTIONS_ART' else a + 0x1000):
                raise ValueError('the in-game menu\'s picture does not fit at %s' % sym)
            art[a:a + len(pic)] = pic
        rt = redefine_text(lang)
        if IMPORTED:                                    # the prompts as read back (each slot with its 0)
            rt = b''.join(IMPORTED['redefine-%s-%d' % (lang, k)] for k in range(1, 7))
        art[self.syms['REDEF_TEXT']:self.syms['REDEF_TEXT'] + len(rt)] = rt
        if self.syms['REDEF_TEXT'] + len(rt) > self.syms['REDEF_FONT']:
            raise ValueError('the redefine prompts run into their glyphs')
        art[self.syms['REDEF_FONT']:self.syms['REDEF_FONT'] + 96 * 8] = IMPORTED.get(
            'menu-font-' + ('ru' if lang == 'ru' else 'en'), menu_font(lang))
        self.extra_banks = {CODE_PAGE // 2: bytes(self.ram) + bytes(self.page), DATA_PAGE // 2: bytes(BANK),
                            ART_PAGE // 2: bytes(art),
                            # the front end's page, then the loading picture (abadia_hold.inc PIC_PAGE)
                            FRONT_BANK: front_data(lang, self.art, bytes.fromhex(h['front']))
                                        + (self.screen or b'').ljust(0x2000, b'\x00')}
        self.extra_banks.update(front_banks(lang, self.art))
        if self.table:
            for i in range(4):
                self.extra_banks[CT_PAGE // 2 + i] = self.table[i * BANK:(i + 1) * BANK]
            self.extra_banks[BC_PAGE // 2] = bytes(BANK)                    # the buffer colours
            for i in range(3):                                              # Layer 2: the window as the start shows it
                self.extra_banks[SC_PAGE // 2 + i] = bytes(self.l2[i * BANK:(i + 1) * BANK])
            for i in range(2):                                              # the tiles' colours
                self.extra_banks[TT_PAGE // 2 + i] = bytes(self.ttable[i * BANK:(i + 1) * BANK])
        self.sd_page = self.reader_page()                   # the pack's reader (lib/nxb_reader.asm), the room job and
        pages = {SD_PAGE: bytes(self.sd_page)}              # the figures' copies' notes (fcopy_body: the reflection)
        if self.all_pictures:                               # every build lists what Painted scenery uses, so the toggle
            for b in range(PR_PAGE // 2, PR_PAGE // 2 + 3):  # changes bytes only (the unpacked picture, the buffers, the
                self.extra_banks[b] = bytes(BANK)            # pictures' palettes by day and at night)
            pal_page = bytearray(0x2000)
            pal_page[PIC_PAL:PIC_PAL + 1024] = self.pal_day + self.pal_night
            pages.update({PIC_DIR_PAGE: bytes(pal_page), **{pg: bytes(0x2000) for pg in BUF_PAGES}})
            if self.ttable is not None:                     # the tiles under a picture: the paper where they are opaque
                mask = bytes(PAPER if v else 0 for v in self.ttable)
                pages.update({TTM_PAGE + i: mask[i * 0x2000:(i + 1) * 0x2000] for i in range(4)})
        for pg, data in pages.items():                                      # page by page: banks are shared
            b = bytearray(self.extra_banks.get(pg // 2, bytes(BANK)))
            b[(pg & 1) * 0x2000:(pg & 1) * 0x2000 + len(data)] = data
            self.extra_banks[pg // 2] = bytes(b)
        folder = music_dir() if not stock else None             # the music: its player's page always (the interrupt's
        self.music_pages, self.music_page, self.music_report = (       # hook maps it), the songs when there are some
            pack_music(folder, bytes.fromhex(h['music'])) if folder else ({}, bytes.fromhex(h['music']), Counter()))
        mp = bytearray(self.music_page)
        mp[self.syms['music.on'] - TOP] = 1 if folder and music else 0     # the Music line (OFF: its toggle's set)
        self.music_page, self.music_on = bytes(mp), bool(folder and music)
        for pg, data in {**self.music_pages, MUSIC_PAGE: self.music_page}.items():
            b = bytearray(self.extra_banks.get(pg // 2, bytes(BANK)))
            b[(pg & 1) * 0x2000:(pg & 1) * 0x2000 + len(data)] = data
            self.extra_banks[pg // 2] = bytes(b)
        if self.hud_all:                                                    # the painted panel's page (shown with
            self.hud_page = hud_page(bytes.fromhex(h['hud']), self.hud_all)  # Painted scenery: v_hud), in every build
            b = bytearray(self.extra_banks.get(HUD_PAGE // 2, bytes(BANK)))
            b[(HUD_PAGE & 1) * 0x2000:(HUD_PAGE & 1) * 0x2000 + 0x2000] = self.hud_page
            self.extra_banks[HUD_PAGE // 2] = bytes(b)
        table = STOCK_SITES if stock else SITES
        self.kinds = {a: kind for a, (old, op, sym, kind, what) in table.items()}
        self.sites = [(a, bytes.fromhex(old), (bytes((op,)) + zt.w16(self.syms[sym])).ljust(len(old) // 2, b'\x00'))
                      for a, (old, op, sym, kind, what) in table.items()]

    def reader_page(self):
        """SD_PAGE as the build lists it: the shared reader with its CRC-32 tables and, in a test build, the pack's path
        (nxb.reader_page); the room job and the figures' copies' notes after it."""
        from . import nxb
        fits = self.pack_fits or (pack_fits(self.pal) if self.pal else 'rooms.none')   # the pack it reads: the game
        return nxb.reader_page(bytes.fromhex(load_profile()['hooks']['sd']), self.syms, TOP,  # refuses any other
                               (PACK_GAME_ID, fits, ROOM_CODEC), self.pack_path)

    def apply(self, snap):
        if not is_abadia_del_crimen(snap):
            raise ValueError('Not the supported La Abadia del Crimen snapshot')
        banks = {i: bytearray(snap.banks[i]) for i in snap.banks}
        for a, old, new in self.sites:
            b, at = _bank(a)
            if bytes(banks[b][at:at + len(old)]) != old:
                raise ValueError('Original bytes differ at %04X' % a)
            banks[b][at:at + len(new)] = new
        for b, at, new in translation(banks, self.lang):
            banks[b][at:at + len(new)] = new
        if IMPORTED:                                    # the game's graphics and the language's text as read back
            for b, at, new in imported_game(banks, self.lang) + imported_text(banks, self.lang):
                banks[b][at:at + len(new)] = new
        snap.banks = type(snap.banks)((i, bytes(banks[i])) for i in banks)


def build(source, destination, palette=None, stock=False, lang='en', paint=None, screen=None, rooms=None, hud=None,
          music=True, scenery=False, pack_path=None):
    p = Patch(source, palette, stock, lang, paint, screen, rooms, hud, music, scenery, pack_path)
    zt.convert(str(source), str(destination), patch=p, quiet=True)
    data = bytearray(open(destination, 'rb').read())
    if any(data[18 + b] for b in range(48, 112)) and not data[8]:
        data[8] = 1                     # "needs 2MB": the converter writes 0 whatever the banks
    open(destination, 'wb').write(data)
    return p


def nex_bank_at(data, bank):
    """-> the file offset of a bank a .nex lists, and the offset just past its last bank."""
    from . import nxc
    at, where = 512 + nxc.screen_size(data[10]), None
    for b in nxc.ORDER:
        if data[18 + b]:
            if b == bank:
                where = at
            at += BANK
    return where, at


# ---- the machine a hook runs on ------------------------------------------------------------------------------------
from collections import Counter, defaultdict     # noqa: E402
from . import hooklib, simpool                   # noqa: E402

CMP = tuple(hooklib.CMP_R)
BUF_LO = S('buffer.base')               # the game's sprite buffers
BUF_HI = BUF_LO + S('buffer.size')
OWN = hwaddr.SCREEN_SIZE                # their owner bits in the data page, after the screen-shaped plane at 0
G_STRIDE, G_CNT = S('local.tile.step') + 1, S('local.copy.count') + 1   # operands the game writes: tile row step - 1, bytes a row
SHADOW, SHADOW_END = BX, BX + hwaddr.SCREEN_SIZE   # the shown screen (bank 7) at 0xC000 when paged in
TILES_BUF = S('local.tiles.buffer') - 32   # the buffer tiles' first, tile 0 (the table compares tile 1)
TILES_SCR = S('local.tiles.screen') - 32   # the screen tiles' (bank 7 at 0xC000)
FRAME_T = 70908
DEAD = 32                               # stack bytes below SP a hook may leave different (its own calls and pushes)
FAST = 6.5                              # 28 MHz's real factor with the read wait states (hooklib.NextModel)
# where the original's code and the patched code are compared, for each site (the copy: back at its caller, same SP)
MEET = {UPDATE_OPEN: UPDATE_OPEN + 4, UPDATE_EXIT: BANK4, CLEAR: CLEAR + 3, TILE: TILE + 4, FIGURE: FIGURE + 3,
        COPY: COPY_DONE, DARK1: DARK1 + 3, DARK2: DARK2 + 3, DARK_AND: DARK_AND + 3, WINDOW: WINDOW + 5, ROOM: BANK7,
        SPIRAL: SPIRAL + 3, MIRROR: MIRROR + 3, STILE1: STILE1 + 3, STILE2: STILE2 + 3, KEY: KEY_DONE, ATTR: ATTR + 4,
        **{a: a + 3 for a in PANEL_ROWS}, ISR_SOUND: SOUND, FCOPY: FCOPY + 3}
# the original's own instructions inside each changed span, after the first: run in sequence, never jumped to
SEQUELS = {CLEAR: (CLEAR + 1, CLEAR + 2), TILE: (TILE + 1, TILE + 2), FIGURE: (FIGURE + 1, FIGURE + 2), ROW: (ROW + 1, ROW + 2),
           DARK1: (DARK1 + 2,), DARK2: (DARK2 + 1, DARK2 + 2), WINDOW: (WINDOW + 2,), KEY: (KEY + 2,), ATTR: (ATTR + 1,),
           FCOPY: (FCOPY + 2,)}
INTERIORS = {a + i: a for a, (old, *_) in SITES.items() for i in range(1, len(old) // 2)}
# how many of each kind are run through the real hook code: the first FIRST, then one in EVERY (the others' effect on
# the owner planes is applied from the game's own state, the same reading the simulated ones are checked against)
FIRST = {'tile': 3000, 'figure': 3000, 'dark': 2000, 'stile': 3000, 'hudrow': 2000, 'music': 3000}
EVERY = {'tile': 50, 'figure': 400, 'dark': 20, 'stile': 50, 'hudrow': 20, 'music': 100}
TIMED_FIRST, TIMED_EVERY = 40, 50          # updates run whole, every hook in them, and timed


class View:
    """64K as the patched game sees it: game RAM with the sites changed, the ROM with the veneers, and the code and
    data pages when a hook maps them."""
    def __init__(self, mem, patch, st):
        self.mem = bytearray(mem)
        self.patch, self.st = patch, st
        self.model = None
        self.romw = 0

    def __len__(self):
        return 65536

    def __getitem__(self, a):
        if isinstance(a, slice):
            return bytes(self[i] for i in range(*a.indices(65536)))
        nr = self.model.nr
        if a >= BX and nr.get(0x56 if a < TOP else 0x57) in FRONT_PAGES:     # the front end's pages
            return self.st.fpage(nr[0x56 if a < TOP else 0x57])[a & 0x1FFF]
        if a < 0x2000 and nr.get(0x50) in FRONT_PAGES:
            return self.st.fpage(nr[0x50])[a]
        if a >= BANK:
            if BX <= a < BX + 0x2000 and nr.get(0x56) == BACKUP_PAGE:
                return self.st.backup[a - BX]
            if a >= TOP and SC_PAGE <= nr.get(0x57, 0) < SC_PAGE + 6:    # the screen colours through slot 7
                return self.st.scol[(nr[0x57] - SC_PAGE) * 0x2000 + a - TOP]
            if a >= TOP and CT_PAGE <= nr.get(0x57, 0) < CT_PAGE + 8 and self.st.table is not None:   # the table
                return self.st.table[(nr[0x57] - CT_PAGE) * 0x2000 + a - TOP]
            if a >= TOP and TT_PAGE <= nr.get(0x57, 0) < TT_PAGE + 4 and self.patch.ttable is not None:   # tiles
                return self.patch.ttable[(nr[0x57] - TT_PAGE) * 0x2000 + a - TOP]
            return self.mem[a]
        if a >= 0x2000:
            return self.st.code[a - 0x2000] if nr.get(0x51, 255) == CODE_PAGE else self.patch.page[a - 0x2000]
        p0 = nr.get(0x50, 255)
        if p0 == DATA_PAGE:
            return self.st.data[a]
        if p0 == HUD_PAGE and self.patch.hud:              # the painted panel's page
            return self.patch.hud_page[a]
        if p0 == ART_PAGE:                                 # the menu's pictures
            return self.patch.extra_banks[ART_PAGE // 2][a]
        if CT_PAGE <= p0 < CT_PAGE + 8 and self.st.table is not None:
            return self.st.table[(p0 - CT_PAGE) * 0x2000 + a]
        if BC_PAGE <= p0 < BC_PAGE + 2:
            return self.st.bcol[(p0 - BC_PAGE) * 0x2000 + a]
        if SC_PAGE <= p0 < SC_PAGE + 6:
            return self.st.scol[(p0 - SC_PAGE) * 0x2000 + a]
        return 0xFF

    def __setitem__(self, a, v):
        nr = self.model.nr
        if a >= BX and nr.get(0x56 if a < TOP else 0x57) in FRONT_PAGES:
            self.st.fpage(nr[0x56 if a < TOP else 0x57])[a & 0x1FFF] = v
            return
        if a < 0x2000 and nr.get(0x50) in FRONT_PAGES:
            self.st.fpage(nr[0x50])[a] = v
            return
        if a >= BANK:
            if BX <= a < BX + 0x2000 and nr.get(0x56) == BACKUP_PAGE:
                self.st.backup[a - BX] = v
            elif a >= TOP and SC_PAGE <= nr.get(0x57, 0) < SC_PAGE + 6:
                self.st.scol[(nr[0x57] - SC_PAGE) * 0x2000 + a - TOP] = v
            elif a >= TOP and CT_PAGE <= nr.get(0x57, 0) < CT_PAGE + 8 and self.st.table is not None:
                self.st.table[(nr[0x57] - CT_PAGE) * 0x2000 + a - TOP] = v
            else:
                self.mem[a] = v
            return
        if a >= 0x2000 and nr.get(0x51, 255) == CODE_PAGE:
            self.st.code[a - 0x2000] = v
        elif a < 0x2000 and nr.get(0x50, 255) == DATA_PAGE:
            self.st.data[a] = v
        elif a < 0x2000 and CT_PAGE <= nr.get(0x50, 255) < CT_PAGE + 8 and self.st.table is not None:
            self.st.table[(nr[0x50] - CT_PAGE) * 0x2000 + a] = v
        elif a < 0x2000 and BC_PAGE <= nr.get(0x50, 255) < BC_PAGE + 2:
            self.st.bcol[(nr[0x50] - BC_PAGE) * 0x2000 + a] = v
        elif a < 0x2000 and SC_PAGE <= nr.get(0x50, 255) < SC_PAGE + 6:
            self.st.scol[(nr[0x50] - SC_PAGE) * 0x2000 + a] = v
        else:
            self.romw += 1


class Model(hooklib.NextModel):
    """hooklib's Next with the sprite state kept between hooks; an upload is checked against the 4-bit patterns on show."""
    def __init__(self, sim, st, speed=0):
        self.st = st
        super().__init__(sim, speed, t_line=228, lines=311, fast=FAST)
        self.real = st.real
        self.nr[0x50] = self.nr[0x51] = 255
        # the MMU and display registers as the game leaves them (a register read back must give the Next's value):
        # banks 5 and 2 at 0x4000 and 0x8000, a bank at 0xC000, the shadow screen shown (7FFD bit 3 = NR 0x69 bit 6)
        self.nr.update({0x52: 10, 0x53: 11, 0x54: 4, 0x55: 5, 0x56: st.mmu6, 0x57: st.mmu6 + 1, 0x69: 0x40, 0x68: 0,
                        0x6B: 0, 0x43: 0, 0x40: 0,
                        0x0A: 0x01, 0x8C: 0x80, 0xC8: 0})   # automap off (the stub), the alt ROM on, no interrupt latched
        self.nr[0x15] = st.layer
        self.nr[0x05] = st.nr05
        self.pads = {0x1F: st.pads[0], 0x37: st.pads[1]}
        self.pattern, self.attrs = st.pattern, st.attrs
        self._shown = None
        self.io = []
        self.uploads = set()
        self.keyboard = None                    # f(high byte) -> the half-row (the in-game menu's cases); none held
        self.ay = st.ay
        self.ay_sel = 0
        self.ay_chip = st.ay_chip
        self.ay_sels = {2: 0, 1: 0}
        self.nr[0x08] = st.nr08

    def nextreg(self, reg, v):
        """Layer 2's first palette kept in the state as the hooks write it (NR 0x40 the entry, 0x44 its two bytes);
        NR 0xC8's latches cleared by the bits written (a 1 clears)."""
        if reg == 0xC8:
            self.nr[0xC8] = self.nr.get(0xC8, 0) & ~v & 0xFF
            return
        if reg == 0x08:
            self.st.nr08 = v
        if reg == 0x40:
            self.st.pal_at = [v, 0]
        elif reg == 0x44 and (self.nr.get(0x43, 0) >> 4 & 7) == 1:
            i, k = self.st.pal_at
            self.st.l2pal[2 * i + k] = v
            self.st.pal_at = [(i + (k == 1 and not self.nr.get(0x43, 0) & 0x80)) & 255, k ^ 1]
        super().nextreg(reg, v)

    def read_port(self, regs, port):
        if port & 0xFF == 0xFE:
            return self.keyboard(port >> 8) if self.keyboard else 0xFF
        if port in self.pads:                   # a Kempston / MD pad, read only when NR $05 puts one there
            if not key_modes(self.nr[0x05]) & (0x22 if port == 0x1F else 0x50):
                self.c['a pad port read with no pad there!'] += 1
            return self.pads[port]
        if port == hwaddr.PORT_AY_REG:
            if self.ay_chip != 3:
                return self.st.ays[self.ay_chip][self.ay_sels[self.ay_chip] & 15]
            return self.ay[self.ay_sel & 15]
        return super().read_port(regs, port)

    def shown4(self):
        """The 128-byte pattern units on show: a 4-bit pattern's one, an 8-bit pattern's two."""
        if not self.nr.get(0x15, 0) & 1:
            return set()
        out = set()
        for a in self.attrs:
            if a[3] & 0x80:
                if a[3] & 0x40 and a[4] & 0x80:
                    out.add((a[3] & 63) << 1 | (a[4] >> 6 & 1))
                else:
                    out.update(((a[3] & 63) << 1, (a[3] & 63) << 1 | 1))
        return out

    def write_port(self, regs, port, v, *args):
        if port & 255 == 0x5B:
            p = self.pidx >> 7
            if p not in self.uploads:
                self.uploads.add(p)
                if p in self.shown4():
                    self.c['upload into a pattern on show!'] += 1
            if not self.events or self.events[-1] != ('p', p):
                self.events.append(('p', p))
            self.pattern[self.pidx] = v
            self.pidx = (self.pidx + 1) & 0x3FFF
            self.c['pattern bytes'] += 1
        elif port in (hwaddr.PORT_NEXT_REG_SELECT, hwaddr.PORT_NEXT_REG_DATA, hwaddr.PORT_SPRITE_SLOT) or port & 255 == 0x57:
            super().write_port(regs, port, v, *args)
        elif port == hwaddr.PORT_LAYER2:                    # Layer 2 shown (2) or hidden (0): the in-game menu
            self.l2port = v
            self.c['Layer 2 port writes'] += 1
        elif port == hwaddr.PORT_AY_REG:
            if self.nr.get(0x08, 0) & 2 and v & 0x9C == 0x9C:    # TurboSound on: 1 L R 1 1 1 N N selects AY N
                self.ay_chip = self.st.ay_chip = v & 3
                self.c['AY chip selects'] += 1
            elif self.ay_chip != 3:
                self.ay_sels[self.ay_chip] = v
            else:
                self.ay_sel = v
                self.c['AY selects'] += 1
        elif port == hwaddr.PORT_AY_DATA:
            if self.ay_chip == 0:
                self.c['an AY written with no AY selected!'] += 1
            elif self.ay_chip != 3:
                self.st.ays[self.ay_chip][self.ay_sels[self.ay_chip] & 15] = v
                self.c['music AY writes'] += 1
            else:
                self.ay[self.ay_sel & 15] = v
                self.c['AY writes'] += 1
        else:
            self.io.append((port, v))


REPLAY_NR05 = 0x48                      # the replay's Next: joystick 1 an MD pad (port 0x1F, untouched), joystick 2 Sinclair 2


FRONT_PAGES = frozenset(range(2 * INTRO_BANK, 84)) | frozenset(range(PR_PAGE, PR_PAGE + 5)) | frozenset(PIC_PAGES) \
    | frozenset(SONG_PAGES + (MUSIC_PAGE,))
                                    # the start's Layer 2 (50-55), the front page and picture (56, 57), the art and text
                                    # (58-73, 76: front_banks); the pack's reader (74: SD_PAGE) and its buffers (78, 79:
                                    # BUF_PAGES); the rooms' unpacked picture (84-88) and their palettes (PIC_PAGES)


class State:
    """What persists between hooks: the code page (the hooks' state), the data page (the two owner planes), the sprite
    attributes and patterns, the layer switch, the clock."""
    def __init__(self, patch):
        self.code = bytearray(patch.ram)
        self.code[patch.syms['v_start'] - 0x2000] = 0   # the start menu: the replay's player pressed ENTER there
        self.data = bytearray(8192)
        self.bcol = bytearray(8 * (BUF_HI - BUF_LO))    # pages BC_PAGE: a colour for each pixel of the sprite buffers
        self.scol = bytearray(8 * hwaddr.SCREEN_SIZE)   # pages SC_PAGE: and of the screen-shaped plane
        self.table = bytearray(patch.table) if patch.table else None   # pages CT_PAGE: mirrored with the figures
        self.pattern = bytearray(BANK)
        self.attrs = [[0] * 5 for _ in range(128)]
        self.layer = 1                          # the setup turns the layer on
        self.real = 0.0                         # real time so far, 3.5 MHz T
        self.speed = 0                          # NR 7 as the game runs now: 3 inside the update
        self.backup = bytearray(8192)           # page 27: the in-game menu's copy of the screen
        self.mmu6 = 8                           # the page at the top slot (bank 4 at the update's end)
        self.ay = bytearray(16)                 # the AY's registers
        self.t_last = None                      # the original's time at the last event
        self.patch = patch
        self.pages = {}                         # the front end's pages as they run (fpage)
        self.timed = False                      # this update's events move the clock as the original's time does
        self.nr05 = REPLAY_NR05                 # the Next's joystick modes (NR $05) and the pads (ports 0x1F, 0x37)
        self.l2pal = bytearray((patch.pal_day if patch.pictures else None) or bytes((0x00, 0x00, 0x02, 0x01, 0xB4, 0x00))
                               .ljust(512, b'\x00'))
        self.pal_at = [0, 0]                    # Layer 2's first palette as the setup leaves it; the next entry written
        self.pads = (0, 0)
        self.ay_chip = 3                        # TurboSound's AY selected: 3 the first (the game's), 2 and 1 the music's
        self.ays = {2: bytearray(16), 1: bytearray(16)}   # the music's two AYs' registers
        self.nr08 = 0                           # NR 0x08 as the hooks leave it (bit 1: TurboSound)
        self.esx_calls = Counter()              # the card's API calls (asm/lib/nxb_reader.asm's) by service
        self.files = {}                         # the files they opened: handle -> [bytes, position]
        self.card = {}                          # the card's files by path
        if patch.pictures:                      # Painted scenery on: the pack on the card, its path in nxb_path as the
            self.card[PACK_TEST_PATH] = patch.pack  # loader writes it (or the test build's own)
            if not patch.pack_path:
                self.set_path(PACK_TEST_PATH)

    def set_path(self, path):
        """nxb_path as the loader writes it (None: zero, no pack)."""
        at = self.patch.syms['nxb_path'] - TOP
        raw = (path.encode('ascii') if path else b'') + bytes(256)
        self.fpage(SD_PAGE)[at:at + 256] = raw[:256]


    def fpage(self, n):
        """An 8K page of the front end's, as it runs: from the build's banks the first time (the start's Layer 2: 0)."""
        pg = self.pages.get(n)
        if pg is None:
            bank = self.patch.extra_banks.get(n // 2)
            pg = self.pages[n] = bytearray(bank[(n & 1) * 0x2000:(n & 1) * 0x2000 + 0x2000] if bank else bytes(0x2000))
        return pg

def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


def run_hook(patch, st, mem, regs, stop_pc, stop_sp=None, limit=4000000, view=None, keyboard=None, nr=None):
    """Run the patched code from regs to stop_pc (and stop_sp). -> (registers, view, model, real T at 3.5 MHz).
    keyboard: f(high byte) -> half-row (pausemenu.keyboard); none held without it. nr: NextRegs to start with (a unit
    case entering code-page code directly: {0x51: CODE_PAGE})."""
    v = view or View(mem, patch, st)
    s = simpool.machine(_rw(), v, list(regs), 'abadia-hook')
    s.low_writes = True                         # slot 0 holds a RAM page while a hook maps one: LDIX writes it (the View
    m = Model(s, st, st.speed)                  # keeps the ROM itself unwritable)
    m.keyboard = keyboard
    if nr:
        m.nr.update(nr)
    v.model = m
    R = s.registers
    t0 = m.now()
    n = 0
    ops = s.opcodes
    nr = m.nr
    while n == 0 or R[24] != stop_pc or (stop_sp is not None and R[12] != stop_sp):
        op = v[R[24]]
        if op == 0xCF and nr.get(0x0A, 0) & 0x10 and nr.get(0x50) == 0xFF and nr.get(0x51) == 0xFF:
            esx_call(patch, v, m, R)            # automap on, the ROM in: the card's API
        else:
            ops[op]()
        n += 1
        if n > limit:
            raise AssertionError('hook did not reach %04X (at %04X)' % (stop_pc, R[24]))
    st.real = m.now()
    st.layer = m.nr.get(0x15, 0)
    return list(R), v, m, m.now() - t0


def esx_call(patch, v, m, R):
    """RST 8 with DivMMC automap on: NextZXOS's esxDOS API as the shared reader calls it (asm/lib/nxb_reader.asm, as
    the card test proved them on a Next): F_OPEN (A = '*', IX = the path, B = 1: read), F_SEEK (A = handle, BCDE =
    offset, IXL = 0: from the start), F_READ (A = handle, IX = where, BC = bytes -> BC = bytes read), F_CLOSE, on the
    card the State holds (st.card), each taking the owner's KS3's time (ESX_T_CALL, ESX_T_BYTE a byte read). A missing
    file, a bad handle: carry and an error code. Its AF and BC as the API gives them; DE, HL, the alternate set
    scrambled. Anything else (a call not from SD_PAGE at slot 7, with the ROM or the alternate ROM or the interrupts
    not as the card test had them, another service): AssertionError. The unit cases' faults: v.esx_fail = a service
    answered with the card's error; v.esx_latch: a frame interrupt latched (NR 0xC8) during F_READ."""
    pc = R[24]
    service = v[(pc + 1) & 0xFFFF]
    st = v.st
    if pc < TOP or m.nr.get(0x57) != SD_PAGE:
        raise AssertionError('an esxDOS call from %04X, not the reader\'s page' % pc)
    if m.nr.get(0x8C, 0) & 0x80 or R[26]:
        raise AssertionError('esxDOS call %02X with the alternate ROM or the interrupts on' % service)
    st.esx_calls[service] += 1
    a, ix, bc = R[0], R[8] << 8 | R[9], R[2] << 8 | R[3]
    carry, out_a, out_bc = False, a, bc
    if service == getattr(v, 'esx_fail', None):
        carry, out_a = True, 5                  # the card's error
    elif service == 0x9A:
        name = bytearray()
        while v[(ix + len(name)) & 0xFFFF] and len(name) < 256:
            name.append(v[(ix + len(name)) & 0xFFFF])
        if a != 0x2A or R[2] != 1:
            raise AssertionError('F_OPEN not as the card test made it (A %02X, B %02X)' % (a, R[2]))
        data = st.card.get(name.decode('latin-1'))
        if data is None:
            carry, out_a = True, 5              # no such file
        else:
            h = 1 + max(st.files, default=0)
            st.files[h] = [data, 0]
            out_a = h
    elif service == 0x9F:
        if a not in st.files or R[9] != 0:
            carry, out_a = True, 0x0B
        else:
            st.files[a][1] = R[2] << 24 | R[3] << 16 | R[4] << 8 | R[5]
    elif service == 0x9D:
        if a not in st.files or ix < hwaddr.SCREEN or ix + bc > 0x10000:
            raise AssertionError('F_READ of %d bytes to %04X (handle %02X)' % (bc, ix, a))
        f = st.files[a]
        part = f[0][f[1]:f[1] + bc]
        for i, b in enumerate(part):
            v[(ix + i) & 0xFFFF] = b
        f[1] += len(part)
        out_bc = len(part)
        m.real += ESX_T_BYTE * len(part)
        if getattr(v, 'esx_latch', False):
            m.nr[0xC8] = m.nr.get(0xC8, 0) | 1
    elif service == 0x9B:
        if st.files.pop(a, None) is None:
            carry, out_a = True, 0x0B
    else:
        raise AssertionError('esxDOS call %02X: the reader makes only F_OPEN, F_SEEK, F_READ and F_CLOSE' % service)
    m.real += ESX_T_CALL
    R[0], R[2], R[3] = out_a & 255, out_bc >> 8, out_bc & 255
    R[1] = (R[1] & 0xFE) | int(carry)
    for i in (4, 5, 6, 7, 10, 11) + tuple(range(16, 24)):
        R[i] = (R[i] * 7 + 0x5A + i) & 255      # DE, HL, IY and the alternate set: changed
    R[24] = (pc + 2) & 0xFFFF


def run_original(mem, regs, stop_pc, stop_sp=None, limit=4000000):
    """The original code from regs to stop_pc (and stop_sp) on a copy of mem. -> (registers, memory, T)."""
    from skoolkit.simulator import Simulator
    s = simpool.machine(Simulator, bytearray(mem), list(regs), 'abadia-ref', copy=True)    # pooled: building one costs
    R = s.registers                                                                       # more than the code it runs
    n = 0
    ops, m = s.opcodes, s.memory
    while n == 0 or R[24] != stop_pc or (stop_sp is not None and R[12] != stop_sp):
        ops[m[R[24]]]()
        n += 1
        if n > limit:
            raise AssertionError('the original did not reach %04X (at %04X)' % (stop_pc, R[24]))
    return list(R), bytes(m), R[25] - regs[25]


def flat(sim):
    """The 64K the original sees now, as bytes, and 7FFD."""
    m = sim.memory
    banks = getattr(m, 'banks', None)
    if banks is not None:
        o = m.o7ffd
        return bytes(BANK) + bytes(banks[5]) + bytes(banks[2]) + bytes(banks[o & 7]), o
    return bytes(m[a] for a in range(65536)), 0


# ---- the owner planes, read from the game's own state at each site -------------------------------------------------
def own_clear(arr, base, regs):
    de, bc = regs[4] << 8 | regs[5], regs[2] << 8 | regs[3]
    if BUF_LO <= de and de + bc <= BUF_HI:
        arr[base + de - BUF_LO:base + de - BUF_LO + bc] = bytes(bc)


def own_tile(arr, base, regs, m):
    de = regs[20] << 8 | regs[21]
    if not BUF_LO <= de < BUF_HI:
        return
    t = TILES_BUF + regs[0] * 32
    step = m[G_STRIDE] + 1
    for r in range(8):
        a = de + r * step
        for k in (0, 1):
            if BUF_LO <= a + k < BUF_HI:
                arr[base + a + k - BUF_LO] &= m[t + 4 * r + 2 * k]


def own_figure(arr, base, regs):
    de = regs[4] << 8 | regs[5]
    if BUF_LO <= de < BUF_HI:
        arr[base + de - BUF_LO] |= ~regs[19] & 0xFF


def own_fill(arr, base, regs):
    hl, bc = regs[6] << 8 | regs[7], regs[2] << 8 | regs[3]
    if BUF_LO <= hl < BUF_HI:
        n = min(bc + 1, BUF_HI - hl)
        arr[base + hl - BUF_LO:base + hl - BUF_LO + n] = bytes(n)


def own_and(arr, base, regs):
    ix = regs[8] << 8 | regs[9]
    if BUF_LO <= ix < BUF_HI:
        for k in (0, 10, 20, 30):
            if ix + k < BUF_HI:
                arr[base + ix + k - BUF_LO] &= regs[3]


def own_row(scr, own, obase, regs, m):
    hl, src, n = regs[6] << 8 | regs[7], regs[22] << 8 | regs[23], m[G_CNT]
    if SHADOW <= hl and hl + n <= SHADOW_END and BUF_LO <= src and src + n <= BUF_HI:
        scr[hl - SHADOW:hl - SHADOW + n] = own[obase + src - BUF_LO:obase + src - BUF_LO + n]


def fslot_source(slots, a):
    """A figure byte read from below 0xC000: if it lies in a noted copy (asm fcopy_body: [dst, src, length, bytes a row,
    mirrored]), (its bank-4 source byte, mirrored); else None. A mirrored copy's byte in row r, column k is the source's
    in row r, column C - 1 - k, its pixels the other way round (0x7053 mirrors a row's bytes and each byte's pixels)."""
    for dst, src, n, w, mir in slots:
        off = a - dst
        if 0 <= off < n and w:
            return (src + off + w - 1 - 2 * (off % w) if mir else src + off), mir
    return None


def col_figure(plane, regs, m, table, bank4, c=None, slots=()):
    """A figure byte's colours (fcol): each opaque pixel of its nibble gets the table's colour for the byte the game
    read (HL); below 0xC000, a noted copy's (slots: fslot_source) its source's, else 2 or 1 by the ink bits it writes
    (L'). c: a Counter for a byte that is not bank 4's."""
    de, src = regs[4] << 8 | regs[5], regs[6] << 8 | regs[7]
    if not BUF_LO <= de < BUF_HI:
        return
    opaque = ~regs[19] & 0xFF
    hi = bool(opaque & 0xF0)
    copy = fslot_source(slots, src) if src < BX else None
    if copy:
        four = table[4 * (copy[0] - BX):4 * (copy[0] - BX) + 4]
        if copy[1]:
            four = four[::-1]
    elif src >= BX:
        four = table[4 * (src - BX):4 * (src - BX) + 4]
        if c is not None and m[src] != bank4[src - BX]:
            c['figure byte not bank 4\'s!'] += 1
    else:
        ink = regs[23] if hi else regs[23] << 4 & 0xFF
        four = bytes(2 if ink >> (7 - k) & 1 else 1 for k in range(4))
    base = 8 * (de - BUF_LO)
    for j in range(8):
        if opaque >> (7 - j) & 1:
            plane[base + j] = four[j & 3]


def mirror_rows(arr, regs, width=1):
    """The game's mirror (0x7053) as it applies to arr: B rows of C bytes from HL (bank 4), each row's bytes (width
    entries each: 4 for the colour table) in reverse order. Bank 4's own bytes go through the game's table too
    (width 1: arr is bank 4, rev the table at 0xC700 read from it)."""
    hl, b, c = regs[6] << 8 | regs[7], regs[2] or 256, regs[3]
    if hl < BX or not 0 < c < 64:
        return
    rev = bytes(arr[0x700:0x800]) if width == 1 else None
    for r in range(b):
        o = (hl - BX + r * c) * width
        if o + c * width > len(arr):
            return
        row = arr[o:o + c * width][::-1]
        arr[o:o + c * width] = bytes(rev[x] for x in row) if rev else row


def l2_at(off):
    """Layer 2's offset of a screen byte's first pixel (y x 256 + x)."""
    return line_of(off) * 256 + (off & 31) * 8


def col_row(scol, bcol, regs, m, prist=None):
    """A copied row's colours, buffer plane to Layer 2 (the screen's line). With the pictures (prist: the unpacked
    picture) the picture's row first, then every colour of the row but PAPER ("the picture shows here") over it."""
    hl, src, n = regs[6] << 8 | regs[7], regs[22] << 8 | regs[23], m[G_CNT]
    if SHADOW <= hl and hl + n <= SHADOW_END and BUF_LO <= src and src + n <= BUF_HI:
        at = l2_at(hl - SHADOW)
        row = bcol[8 * (src - BUF_LO):8 * (src - BUF_LO + n)]
        if prist is None:
            scol[at:at + 8 * n] = row
            return
        scol[at:at + 8 * n] = prist[at:at + 8 * n]
        for i, v in enumerate(row):
            if v != PAPER:
                scol[at + i] = v


def col_tile(plane, regs, m, ttable):
    """A buffer tile's colours (tcol): where its mask is clear, the tile's colour (DE' its first byte, A the tile; rows
    as own_tile)."""
    de, tile = regs[20] << 8 | regs[21], regs[0]
    if not BUF_LO <= de < BUF_HI:
        return
    t = TILES_BUF + tile * 32
    step = m[G_STRIDE] + 1
    for r in range(8):
        a = de + r * step
        for k in (0, 1):
            if BUF_LO <= a + k < BUF_HI:
                mb = m[t + 4 * r + 2 * k]
                at = 8 * (a + k - BUF_LO)
                for j in range(8):
                    if not mb >> (7 - j) & 1:
                        plane[at + j] = ttable[tile * 128 + r * 16 + 8 * k + j]


def col_clear(plane, regs):
    de, bc = regs[4] << 8 | regs[5], regs[2] << 8 | regs[3]
    if BUF_LO <= de and de + bc <= BUF_HI:
        plane[8 * (de - BUF_LO):8 * (de - BUF_LO + bc)] = bytes((PAPER,)) * (8 * bc)


def col_fill(plane, regs, dark=PAPER):
    """The lamp's darkness (a fill): its colour the paper, or black with the pictures (dark)."""
    hl, bc = regs[6] << 8 | regs[7], regs[2] << 8 | regs[3]
    if BUF_LO <= hl < BUF_HI:
        n = min(bc + 1, BUF_HI - hl)
        plane[8 * (hl - BUF_LO):8 * (hl - BUF_LO + n)] = bytes((dark,)) * (8 * n)


def col_and(plane, regs, dark=PAPER):
    ix, mask = regs[8] << 8 | regs[9], regs[3]
    if BUF_LO <= ix < BUF_HI:
        for k in (0, 10, 20, 30):
            if ix + k < BUF_HI:
                for j in range(8):
                    if not mask >> (7 - j) & 1:
                        plane[8 * (ix + k - BUF_LO) + j] = dark


def col_stile(scol, regs, m, ttable, pictures=False):
    """A room tile straight onto the screen (8D88), its colours into Layer 2 where its mask (bank 7, 0xDB00) is clear:
    A the tile, DE its first screen byte; two bytes a row (INC E), the next line (INC D). With the pictures none: the
    room's picture is there already (pic_show at the room draw)."""
    if pictures:
        return
    tile, de = regs[0], regs[4] << 8 | regs[5]
    t = TILES_SCR + tile * 32
    for r in range(8):
        for k in (0, 1):
            a = ((de + 256 * r) & 0xFF00) | ((de + k) & 0xFF)  # not-address: a high byte's mask, or the last page
            if not SHADOW <= a < SHADOW_END:
                continue
            mb = m[t + 4 * r + 2 * k]
            at = l2_at(a - SHADOW)
            for j in range(8):
                if not mb >> (7 - j) & 1:
                    scol[at + j] = ttable[tile * 128 + r * 16 + 8 * k + j]


def col_wclr(scol, fill):
    """The window clear: Layer 2's window lines with the fill byte, a set bit INK, a clear one PAPER."""
    pat = bytes(INK if fill >> (7 - k) & 1 else PAPER for k in range(8)) * 32
    for y in range(WIN_LINES):
        scol[y * 256:y * 256 + 256] = pat


# the game's own pixels, modelled beside the colours: every buffer and screen write the colours follow, so the model
# equals the game's buffer and window at each copy (an unmodelled writer would show here)
def bits_tile(bits, regs, m):
    de, tile = regs[20] << 8 | regs[21], regs[0]
    if not BUF_LO <= de < BUF_HI:
        return
    t = TILES_BUF + tile * 32
    step = m[G_STRIDE] + 1
    for r in range(8):
        a = de + r * step
        for k in (0, 1):
            if BUF_LO <= a + k < BUF_HI:
                bits[a + k - BUF_LO] = bits[a + k - BUF_LO] & m[t + 4 * r + 2 * k] | m[t + 4 * r + 2 * k + 1]


def bits_figure(bits, regs):
    de = regs[4] << 8 | regs[5]
    if BUF_LO <= de < BUF_HI:
        bits[de - BUF_LO] = bits[de - BUF_LO] & regs[19] | regs[23]


def bits_stile(sbits, regs, m):
    tile, de = regs[0], regs[4] << 8 | regs[5]
    t = TILES_SCR + tile * 32
    for r in range(8):
        for k in (0, 1):
            a = ((de + 256 * r) & 0xFF00) | ((de + k) & 0xFF)  # not-address: a high byte's mask, or the last page
            if SHADOW <= a < SHADOW_END:
                sbits[a - SHADOW] = sbits[a - SHADOW] & m[t + 4 * r + 2 * k] | m[t + 4 * r + 2 * k + 1]


def window_bytes(screen):
    """The window's bytes of a screen (lines 0-159): the first two thirds whole, then the third's first four character
    rows of each line."""
    return bytes(screen[:0x1000]) + b''.join(bytes(screen[0x1000 + 256 * l:0x1000 + 256 * l + 128]) for l in range(8))


# each buffer writer's colours (the figure's: col_figure)
COLOURS = {CLEAR: lambda p, r, m, pt, pic: col_clear(p, r),
           TILE: lambda p, r, m, pt, pic: col_tile(p, r, m, tiles_now(pt, pic)),
           DARK1: lambda p, r, m, pt, pic: col_fill(p, r, pt.dark), DARK2: lambda p, r, m, pt, pic: col_fill(p, r, pt.dark),
           DARK_AND: lambda p, r, m, pt, pic: col_and(p, r, pt.dark)}


def tiles_now(patch, picture):
    """The colours a buffer tile writes (tcol): under a room's picture (v_pr) the paper wherever the tile is (TTM_PAGE,
    v_ttp: the picture shows there), else the tiles' own (TT_PAGE)."""
    if not picture or patch.ttable is None:
        return patch.ttable
    if getattr(patch, 'tmask', None) is None:
        patch.tmask = bytes(PAPER if v else 0 for v in patch.ttable)
    return patch.tmask
OWNERS = {CLEAR: lambda a, b, r, m: own_clear(a, b, r), TILE: own_tile, FIGURE: lambda a, b, r, m: own_figure(a, b, r),
          DARK1: lambda a, b, r, m: own_fill(a, b, r), DARK2: lambda a, b, r, m: own_fill(a, b, r),
          DARK_AND: lambda a, b, r, m: own_and(a, b, r)}


def line_of(off):
    return ((off >> 8) & 7) | ((off >> 2) & 0x38) | ((off >> 5) & 0xC0)


def expected_layer(scr, screen, scol=None):
    """{(x, y): colour} for every window pixel a figure owns: its painted colour (scol, PAL_FIRST up), else 1 paper |
    2 ink by the screen bit. scr the owners in screen layout, screen the 6,144 bitmap bytes shown."""
    out = {}
    for off in range(hwaddr.SCREEN_SIZE):
        o = scr[off]
        if not o:
            continue
        y = line_of(off)
        if y >= 160:
            continue
        x, b = (off & 31) * 8, screen[off]
        for k in range(8):
            if o & (0x80 >> k):
                v = scol[8 * off + k] if scol is not None else 0
                out[(x + k, y)] = v if v >= PAL_FIRST else (2 if b & (0x80 >> k) else 1)
    return out


def sprite_layer(st, problems=None):
    """{(x, y): colour} the sprites show inside the window: 8-bit patterns (the Enhanced colours), colour 0
    transparent, sprite 0 behind."""
    out = {}
    if not st.layer & 1:
        return out
    for n in range(127, -1, -1):
        a = st.attrs[n]
        if not a[3] & 0x80:
            continue
        if not a[3] & 0x40 or a[4] & 0xC0:
            if problems is not None:
                problems.append('sprite %d is not an 8-bit pattern' % n)
            continue
        x0, y0 = (a[0] | (a[2] & 1) << 8) - 32, (a[1] | (a[4] & 1) << 8) - 32
        at = (a[3] & 63) << 8
        for py in range(16):
            for px in range(16):
                v = st.pattern[at + py * 16 + px]
                if v and 0 <= x0 + px < 256 and 0 <= y0 + py < 160:
                    if problems is not None and (x0 + px, y0 + py) in out:
                        problems.append('two sprites on one pixel')
                    out[(x0 + px, y0 + py)] = (v + (a[2] >> 4) * 16) & 0xFF
    return out


def _patched(mem, patch):
    p = bytearray(mem)
    for a, old, new in patch.sites:
        p[a:a + len(new)] = new
    return p


def _regs_differ(want, got, skip=()):
    return [i for i in CMP if i not in skip and (bool(want[i]) != bool(got[i]) if i == 26 else want[i] != got[i])]


def verify(patch, rzx_path, stop=None, collect=0, progress=None, start=0, warm=0, raw=False):
    """Replay the original recording. At every changed site the game's own state says what the owner planes become
    (the buffer's and, at each copied row, the screen's). Every update start and end, buffer clear, copy and hide,
    and a sample of the tile, figure and darkness sites, also run the patched code on a copy of the original's state:
    every register and all RAM against the original's own instructions there (but DEAD bytes of stack below SP), the
    hook's two planes against that reading, and after each copy the sprite layer against the figure pixels the
    planes and the screen give. MMU, clock, port and ROM writes are checked at every hook run.
    A chunk of a longer recording (verify_parallel): start = its first frame in the whole recording (for the reports),
    warm = frames at its head that are run but not counted (the chunk before checks them); raw = the pace, hook time
    and R sums in the examples for merging."""
    from .rzx import trace
    c = Counter()
    examples = defaultdict(list)
    states = []
    st = State(patch)
    own = bytearray(BUF_HI - BUF_LO)            # the reading of the game's state: buffer owners
    scr = bytearray(hwaddr.SCREEN_SIZE)                       # and screen owners
    bcolm = bytearray(8 * (BUF_HI - BUF_LO))    # and their colours (the Enhanced colours' planes)
    scolm = bytearray(8 * hwaddr.SCREEN_SIZE)
    prm, proom = bytearray(5 * STRIP), [0xFF]   # the pictures: the unpacked one modelled (the build: zeros), its room
    pr = [False]                                # and whether it is that room's (asm v_pr)
    fslots, fnext = [[0] * 5, [0] * 5], [1]     # the figure copies noted (asm v_fslot, v_fnext): the reflection's
    fcont = [None]                              # the copy's LDIR going on: the DE and BC of its next byte
    tablem = bytearray(patch.table) if patch.table else None      # the colour table, mirrored with the figures
    started = [False]
    b4m = bytearray(patch.bank4) if patch.table else None        # bank 4 as the game's mirrors leave it
    full = patch.ttable is not None             # full colour: Layer 2 and the game's own pixels modelled
    bbits = bytearray(BUF_HI - BUF_LO)          # the buffers' bytes as the modelled writes leave them
    sbits = bytearray(hwaddr.SCREEN_SIZE)       # and the shown screen's (bank 7)
    inited = [False]
    frame = [0]
    seq = [None, 0]                             # the site whose own instructions are running, how many are left
    copy = [None]                               # the copy in hand: (regs, mem, o7ffd)
    rdelta = defaultdict(Counter)
    opened = [False]                            # the update's window is open
    rows0 = [0]
    tlast = [0, 0]                              # frames' worth of T passed, the last T seen
    tsum = defaultdict(float)                   # real time (3.5 MHz T) the hooks of each kind took
    t_in = [0.0]
    pace = {'orig': 0.0, 'patched': 0.0, 'n': 0, 't0': None, 'r0': None}
    table = {a: SITES[a] for a, *_ in patch.sites}
    interiors = {a + i: a for a, (old, *_) in table.items() for i in range(1, len(old) // 2)}
    scan = []                                   # the keyboard scan in hand: [registers at KEY, at KEY_DONE] a row
    scan_mem = [None]

    base = {}

    def on_frame_end(sim):
        frame[0] += 1
        if warm and frame[0] == warm:           # the lead-in ends: what follows is this chunk's own
            base.update(c=Counter(c), tsum=dict(tsum), pace=dict(pace), rdelta={k: Counter(v) for k, v in rdelta.items()})

    def fail(key, detail):
        if frame[0] < warm:                     # a lead-in starts from no owners and no sprites: not this chunk's to judge
            return
        c[key + '!'] += 1
        if len(examples[key]) < 4:
            examples[key].append(detail)

    def common(kind, pc, model, v, want_speed):
        if model.nr.get(0x51) != 255 or model.nr.get(0x50) != 255 or model.nr.get(0x57) != st.mmu6 + 1:
            fail('MMU not restored', {'pc': hex(pc), 'slot 7': model.nr.get(0x57)})
        if model.nr[7] != want_speed:
            fail('clock differs', {'pc': hex(pc), 'value': model.nr[7], 'want': want_speed})
        if model.io:
            fail('extra port writes', {'pc': hex(pc), 'io': model.io[:4]})
        if v.romw:
            fail('hook wrote the ROM', {'pc': hex(pc), 'writes': v.romw})
        for k, n in model.c.items():
            if k.endswith('!'):
                fail(k[:-1], {'pc': hex(pc), 'n': n})
        if not model.burst_ok():
            fail('attribute writes not in one run', {'pc': hex(pc)})
        c['pattern bytes uploaded'] += model.c['pattern bytes']
        c['hooks run'] += 1
        c['hooks run ' + kind] += 1
        tsum[kind] += model.now() - t_in[0]

    def planes(pc):
        if patch.stock:
            return
        if st.data[OWN:OWN + len(own)] != own:
            bad = [i for i in range(len(own)) if st.data[OWN + i] != own[i]]
            fail('buffer owners differ', {'pc': hex(pc), 'count': len(bad), 'first': hex(BUF_LO + bad[0])})
            st.data[OWN:OWN + len(own)] = own
        if st.data[:hwaddr.SCREEN_SIZE] != scr:
            bad = [i for i in range(hwaddr.SCREEN_SIZE) if st.data[i] != scr[i]]
            fail('screen owners differ', {'pc': hex(pc), 'count': len(bad), 'first': hex(bad[0])})
            st.data[:hwaddr.SCREEN_SIZE] = scr
        c['plane bytes compared'] += len(own) + hwaddr.SCREEN_SIZE
        if st.bcol != bcolm:
            bad = [i for i in range(len(bcolm)) if st.bcol[i] != bcolm[i]]
            fail('buffer colours differ', {'pc': hex(pc), 'count': len(bad), 'first': hex(BUF_LO + bad[0] // 8)})
            st.bcol[:] = bcolm
        if st.scol != scolm:
            bad = [i for i in range(len(scolm)) if st.scol[i] != scolm[i]]
            fail('screen colours differ', {'pc': hex(pc), 'count': len(bad), 'first': hex(bad[0] // 8)})
            st.scol[:] = scolm
        c['colour bytes compared'] += len(bcolm) + len(scolm)

    def compare(kind, pc, regs, mem, sp_same=False):
        """Run the original and the patched code from this state to the meeting point and compare."""
        meet = MEET[pc]
        t_in[0] = st.real
        want, omem, t_orig = run_original(mem, regs, meet, regs[12] if sp_same else None)
        if st.t_last is not None:
            st.t_last += t_orig                 # the patched run below takes this span's time itself
        got, v, model, t = run_hook(patch, st, _patched(mem, patch), regs, meet, regs[12] if sp_same else None)
        bad = _regs_differ(want, got, skip=(15,))
        if bad:
            fail('registers differ', {'pc': hex(pc), 'reg': bad[:6], 'orig': [want[i] for i in bad[:6]],
                                      'got': [got[i] for i in bad[:6]]})
        if want[15] != got[15]:
            rdelta[kind if kind != 'copy' else 'copy of %d rows' % (c['rows'] - rows0[0])][hooklib.r_check(want[15], got[15])] += 1
            fail('R differs', {'pc': hex(pc), 'add': hooklib.r_check(want[15], got[15])})
        c['R comparisons'] += 1
        expected = bytearray(omem[BANK:0x10000])
        for a, old, new in patch.sites:
            expected[a - BANK:a - BANK + len(new)] = new
        actual = v.mem[BANK:]
        sp = want[12]
        expected[sp - DEAD - BANK:sp - BANK] = actual[sp - DEAD - BANK:sp - BANK]
        if actual != expected:
            bad = [a + BANK for a, (x, y) in enumerate(zip(expected, actual)) if x != y]
            fail('RAM differs', {'pc': hex(pc), 'kind': kind, 'count': len(bad), 'addresses': [hex(x) for x in bad[:8]]})
        c['RAM bytes compared'] += len(expected)
        return want, got, v, model, t_orig, t

    def clock(regs):
        """The original's time now. The frame count and the T register do not turn over together in a replay, so
        the time is carried from T alone: a smaller T is the next frame's (events inside an update are far less than
        a frame apart; outside one the time is not used)."""
        t = regs[25]
        if t < tlast[1]:
            tlast[0] += FRAME_T
        tlast[1] = t
        now = tlast[0] + t
        if st.t_last is not None and now >= st.t_last:      # always: in an update not run whole, the pace library
            st.real += (now - st.t_last) / (FAST if st.speed == 3 else 1.0)    # would bank credit it never spends
        st.t_last = now
        return now

    def key_scan():
        """A whole keyboard scan (8 rows): what the hook gives the game against kread's model of the rows the
        recording read; a sample run through the hook's code, row by row, every register and the RAM compared."""
        c['keyboard scans'] += 1
        if [r[0][2] for r in scan] != list(ROW_HI[::-1]):
            fail('a keyboard scan out of order', {'frame': start + frame[0], 'rows': [hex(r[0][2]) for r in scan]})
            return
        read = {r[0][2]: r[1][0] for r in scan}            # high byte -> the row as the original read it (| 0xE0)
        rows = [read[h] for h in ROW_HI]
        mem = scan_mem[0]
        model = [v | 0xE0 for v in key_rows(rows, st.nr05, mem[KEYTAB:KEYTAB + 0x50], *st.pads)]
        if model != rows:
            c['keyboard scans the controls change'] += 1
            if len(examples['keyboard scans the controls change']) < 4:
                examples['keyboard scans the controls change'].append({'frame': start + frame[0],
                                                                       'read': bytes(rows).hex(), 'given': bytes(model).hex()})
        n = c['keyboard scans']
        if n > 300 and n % 50:
            return
        pm = _patched(mem, patch)
        for (r_in, r_out), h in zip(scan, ROW_HI[::-1]):
            res = model[ROW_HI.index(h)]
            want = list(r_out)
            want[0] = res
            want[1] = 0x80 | (res & 0x28) | (0 if bin(res).count('1') & 1 else 4)   # OR 0xE0's flags
            if res == r_out[0] and want[1] != r_out[1]:
                fail('the key model\'s flags', {'frame': start + frame[0], 'row': hex(h)})
            t_in[0] = st.real
            got, v, mdl, t = run_hook(patch, st, pm, r_in, KEY_DONE, keyboard=lambda hi: read.get(hi, 0xFF))
            bad = _regs_differ(want, got, skip=(15,))
            if bad:
                fail('registers differ', {'pc': hex(KEY), 'row': hex(h), 'reg': bad[:6], 'orig': [want[i] for i in bad[:6]],
                                          'got': [got[i] for i in bad[:6]]})
            if want[15] != got[15]:
                rdelta['key'][hooklib.r_check(want[15], got[15])] += 1
                fail('R differs', {'pc': hex(KEY), 'add': hooklib.r_check(want[15], got[15])})
            c['R comparisons'] += 1
            sp = want[12]
            if v.mem[BANK:sp - DEAD] != pm[BANK:sp - DEAD] or v.mem[sp:] != pm[sp:]:
                fail('RAM differs', {'pc': hex(KEY), 'kind': 'key'})
            c['RAM bytes compared'] += 0x10000 - BANK - DEAD
            common('key', KEY, mdl, v, st.speed)
        c['keyboard scans run'] += 1

    def bits_check(where, mem_banks, buffers=True):
        """The modelled pixels against the game's: the buffers (at a copy) and the window."""
        if buffers:
            got = bytes(mem_banks[2][BUF_LO - B2:BUF_HI - B2])
            if got != bytes(bbits):
                bad = [i for i in range(len(got)) if got[i] != bbits[i]]
                fail('buffer pixels not as the colours\' writes leave them', {'where': where, 'frame': start + frame[0],
                                                                             'count': len(bad), 'first': [
                                                                                 (hex(BUF_LO + i), bbits[i], got[i]) for i in bad[:6]]})
                bbits[:] = got
            c['buffer bytes checked'] += len(got)
        shown = bytes(mem_banks[7][:hwaddr.SCREEN_SIZE])
        if window_bytes(shown) != window_bytes(sbits):
            bad = [i for i in range(hwaddr.SCREEN_SIZE) if line_of(i) < WIN_LINES and shown[i] != sbits[i]]
            fail('window pixels not as the colours\' writes leave them', {'where': where, 'frame': start + frame[0],
                                                                         'count': len(bad), 'first': hex(bad[0]) if bad else None})
            sbits[:] = shown
        c['window bytes checked'] += 5120

    def on_pc(pc, sim):
        if full and not inited[0]:                 # Layer 2 and the pixel models from the state at the first event
            inited[0] = True
            mb = sim.memory.banks
            screen0 = bytes(mb[7][:hwaddr.SCREEN_SIZE])
            bbits[:] = bytes(mb[2][BUF_LO - B2:BUF_HI - B2])
            sbits[:] = screen0
            if warm:                               # a chunk: the window as its first frame shows it (the start: the build's)
                scolm[:] = l2_from_screen(screen0)
                if patch.hud:                      # and the panel as it shows then, painted
                    scolm[HUD_TOP * 256:] = hud_l2(patch.hud, screen0)
                st.scol[:] = scolm
            else:
                scolm[:] = patch.l2
                st.scol[:] = patch.l2
        if warm and tablem is not None and not started[0]:     # a chunk: the table as it stands at its first frame
            started[0] = True
            now = bytes(sim.memory.banks[4])
            t, r = table_now(patch, now)
            tablem[:] = t
            st.table[:] = t
            b4m[:] = now
            c.update({'chunk start: ' + k: v for k, v in r.items()})
        owner = interiors.get(pc)
        if owner is not None:
            if seq[0] == owner and pc in SEQUELS.get(owner, ()):
                seq[1] -= 1
                if not seq[1]:
                    seq[0] = None
            else:
                fail('jump into a changed instruction', {'pc': hex(pc)})
            return
        regs = list(sim.registers)
        m = sim.memory
        if pc == FCOPY:                                         # an LDIR runs its own address again for each byte: a
            de, bc = regs[4] << 8 | regs[5], regs[2] << 8 | regs[3]     # copy is met once, at its first
            going, fcont[0] = fcont[0] == (de, bc), ((de + 1) & 0xFFFF, bc - 1) if bc > 1 else None
            if going:
                return
        if pc == COPY_DONE:                                     # the copy in hand is done
            if copy[0] is None:
                return
            regs0, mem0 = copy[0]
            copy[0] = None
            clock(regs0)
            want, got, v, model, t_orig, t = compare('copy', COPY, regs0, mem0, sp_same=True)
            common('copy', COPY, model, v, st.speed)
            planes(COPY)
            if full:
                bits_check('copy', sim.memory.banks, buffers=False)
                if any(a[3] & 0x80 for a in st.attrs):
                    fail('a sprite on show (full colour shows none)', {'frame': start + frame[0]})
                c['Layer 2 pixels compared'] += 256 * WIN_LINES
            c['copies'] += 1
            return
        if pc == ROW:
            seq[0], seq[1] = pc, len(SEQUELS[pc])
            if copy[0] is not None:
                own_row(scr, own, 0, regs, m)
                col_row(scolm, bcolm, regs, m, prm if pr[0] else None)
                if full:                    # the row the game copies: its bytes as the modelled writes leave them
                    src, n = regs[22] << 8 | regs[23], m[G_CNT]
                    if BUF_LO <= src and src + n <= BUF_HI:
                        got = bytes(m[a] for a in range(src, src + n))
                        if got != bytes(bbits[src - BUF_LO:src - BUF_LO + n]):
                            fail('a copied row not as the colours\' writes leave it', {
                                'frame': start + frame[0], 'row': hex(src),
                                'model': bytes(bbits[src - BUF_LO:src - BUF_LO + n]).hex(), 'game': got.hex()})
                            bbits[src - BUF_LO:src - BUF_LO + n] = got
                        c['copied row bytes checked'] += n
                    own_row(sbits, bbits, 0, regs, m)
                c['rows'] += 1
            else:
                fail('a row copied outside the copy', {'frame': start + frame[0]})
            return
        if pc == KEY_DONE:                                      # a row read: the scan's rows gathered
            if scan and scan[-1][1] is None:
                scan[-1][1] = regs
                if len(scan) == 8:
                    key_scan()
                    scan.clear()
            return
        if pc == KEY:
            if bytes(m[pc + i] for i in range(4)) != bytes.fromhex(SITES[KEY][0]):
                fail('site bytes changed', {'pc': hex(pc)})
                return
            seq[0], seq[1] = pc, len(SEQUELS[pc])
            c['sites key'] += 1
            if regs[2] == 0x7F:                                 # a scan's first row
                scan.clear()
                scan_mem[0] = flat(sim)[0]
                if collect and sum(1 for x in states if x[0] == KEY) < collect:
                    states.append((KEY, regs, scan_mem[0], bytes(st.code), bytes(st.data)))
            scan.append([regs, None])
            return
        old, op, sym, kind, what = SITES[pc]
        n = len(old) // 2
        if bytes(m[pc + i] for i in range(n)) != bytes.fromhex(old):
            fail('site bytes changed', {'pc': hex(pc)})
            return
        if pc in SEQUELS:
            seq[0], seq[1] = pc, len(SEQUELS[pc])
        c['sites ' + kind] += 1
        now = clock(regs)
        if kind == 'copy':
            copy[0] = (regs, flat(sim)[0])
            rows0[0] = c['rows']
            if collect and sum(1 for x in states if x[0] == pc) < collect:
                states.append((pc, regs, copy[0][1], bytes(st.code), bytes(st.data)))
            return
        if pc in OWNERS:
            OWNERS[pc](own, 0, regs, m)
            if pc == FIGURE and not patch.stock:
                odd = Counter()
                col_figure(bcolm, regs, m, tablem, b4m, odd, fslots)
                if odd:
                    fail('figure byte not bank 4\'s', {'frame': start + frame[0], 'hl': hex(regs[6] << 8 | regs[7])})
                c['figure bytes from bank 4' if (regs[6] << 8 | regs[7]) >= BX else 'figure bytes below BX'] += 1
                if patch.paint_px:                      # pixels shown in the original's colours (no painting covers them)
                    fsrc, fop = regs[6] << 8 | regs[7], ~regs[19] & 0xFF
                    fcp = fslot_source(fslots, fsrc) if fsrc < BX else None
                    fat = fcp[0] if fcp else fsrc
                    f4 = tablem[4 * (fat - BX):4 * (fat - BX) + 4] if fat >= BX else b'\x02\x02\x02\x02'
                    fn = sum(1 for j in range(8) if fop >> (7 - j) & 1 and f4[j & 3] in (1, 2))
                    if fn:
                        c['figure pixels in the original\'s colours'] += fn
                        c['unpainted figure byte %04x' % fsrc] += fn
            if full:
                if pc in COLOURS:
                    COLOURS[pc](bcolm, regs, m, patch, pr[0])
                if pc == TILE:
                    bits_tile(bbits, regs, m)
                elif pc == FIGURE:
                    bits_figure(bbits, regs)
                else:
                    OWNERS[pc](bbits, 0, regs, m)      # the clear and the darkness: the game's own bits as the owners'
        elif kind == 'stile' and full and regs[1] & 0x40:
            c['room tile calls not taken (Z)'] += 1
        elif kind == 'stile' and full:
            col_stile(scolm, regs, m, patch.ttable, pr[0])
            bits_stile(sbits, regs, m)
            c['room tiles'] += 1
            if opened[0]:
                c['room tiles inside an update' + (' timed' if st.timed else '')] += 1
        elif kind == 'hudrow' and patch.hud:     # a row of the panel written: the painted panel's row repainted
            if hud_row_model(scolm, regs[6] << 8 | regs[7], m, patch.hud, pc):
                c['panel rows repainted'] += 1
            else:
                c['panel writers\' rows elsewhere'] += 1
        elif kind == 'hide':
            scr[:] = bytes(hwaddr.SCREEN_SIZE)
            if full and patch.pictures and pc in (WINDOW, ROOM) and m[ROOM_NO] != proom[0]:
                proom[0] = m[ROOM_NO]               # pic_get: the room's picture read from the pack and unpacked; a
                pr[0] = proom[0] in patch.pictures  # room the pack does not give keeps the PR pages, and its tiles show
                if pr[0]:
                    prm[:] = patch.pictures[proom[0]]
                c['rooms read from the pack' if pr[0] else 'rooms the pack does not give'] += 1
            if full and pr[0] and pc == ROOM:
                scolm[:5 * STRIP] = prm             # pic_show: a lit room drawn, its picture into the window
                c['room pictures shown'] += 1
            if full and pc == WINDOW:
                col_wclr(scolm, regs[0])
                for off in range(hwaddr.SCREEN_SIZE):
                    if line_of(off) < WIN_LINES:
                        sbits[off] = regs[0]
                c['window clears'] += 1
        elif kind == 'mirror' and tablem is not None:
            mirror_rows(tablem, regs, 4)
            mirror_rows(b4m, regs)
            c['mirrors'] += 1
            for sl in fslots:                   # a noted copy mirrored in place (the reflection): its bytes' order flips
                if sl[0] == regs[6] << 8 | regs[7]:
                    sl[4] ^= 1
                    c['copies mirrored'] += 1
        elif kind == 'fcopy':                   # a figure copied into a buffer: noted in the slot of its address, else
            dst = regs[4] << 8 | regs[5]        # the other in turn (asm fcopy_body)
            ix = regs[8] << 8 | regs[9]
            new = [dst, regs[6] << 8 | regs[7], regs[2] << 8 | regs[3], m[(ix + 5) & 0xFFFF], 0]
            at = next((i for i, sl in enumerate(fslots) if sl[0] == dst), None)
            if at is None:
                fnext[0] ^= 1
                at = 0 if fnext[0] == 0 else 1
            fslots[at] = new
            c['figure copies noted'] += 1
        if kind == 'update' and not opened[0]:
            opened[0] = True
            c['updates'] += 1
            if full:
                bits_check('update', sim.memory.banks, buffers=False)
            st.timed = c['updates'] <= TIMED_FIRST or c['updates'] % TIMED_EVERY == 0     # a timed update: every hook of it is run
            pace['t0'], pace['r0'] = now, st.real
        sampled = st.timed or kind not in FIRST or c['sites ' + kind] <= FIRST[kind] or c['sites ' + kind] % EVERY[kind] == 0
        if not sampled:
            if pc in OWNERS:
                OWNERS[pc](st.data, OWN, regs, m)
                if pc == FIGURE and not patch.stock:
                    col_figure(st.bcol, regs, m, st.table, b4m, slots=fslots)
                if full and pc in COLOURS:
                    COLOURS[pc](st.bcol, regs, m, patch, bool(st.code[patch.syms['v_pr'] - 0x2000]))
            elif kind == 'stile' and not regs[1] & 0x40:
                col_stile(st.scol, regs, m, patch.ttable, bool(st.code[patch.syms['v_pr'] - 0x2000]))
            elif kind == 'hudrow' and patch.hud:
                hud_row_model(st.scol, regs[6] << 8 | regs[7], m, patch.hud, pc)
            return
        mem = flat(sim)[0]
        if collect and sum(1 for x in states if x[0] == pc) < collect:
            states.append((pc, regs, mem, bytes(st.code), bytes(st.data)))
        want_speed = {'update': 3, 'out': 0}.get(kind, st.speed)
        was_open = opened[0]
        if kind == 'out':
            opened[0] = False
        want, got, v, model, t_orig, t = compare(kind, pc, regs, mem)
        st.speed = want_speed
        common(kind, pc, model, v, want_speed)
        if kind != 'music':                     # the interrupt comes anywhere, mid-copy too: the planes are compared
            planes(pc)                          # at the drawing's own sites
        if kind == 'attr':                      # the window's colours: Layer 2's palette as the time of day shows it
            a = m[regs[6] << 8 | regs[7]] if (regs[6] << 8 | regs[7]) < BX else mem[regs[6] << 8 | regs[7]]
            if patch.pictures:
                want = patch.pal_night if a in NIGHT_ATTRS else patch.pal_day
                if bytes(st.l2pal) != want:
                    fail('Layer 2\'s colours not the time of day\'s', {'frame': start + frame[0], 'attr': hex(a)})
                    st.l2pal[:] = want
                c['night palettes' if a in NIGHT_ATTRS else 'day palettes'] += 1
            elif patch.ula:
                want = bytes(ULA9[2 * (a >> 3 & 7):2 * (a >> 3 & 7) + 2] + ULA9[2 * (a & 7):2 * (a & 7) + 2])
                if bytes(st.l2pal[2:6]) != want:
                    fail('the window\'s paper and ink not the game\'s', {'frame': start + frame[0], 'attr': hex(a)})
                    st.l2pal[2:6] = want
            c['window colours written'] += 1
        if kind == 'mirror' and tablem is not None and st.table != tablem:
            bad = [i for i in range(len(tablem)) if st.table[i] != tablem[i]]
            fail('colour table differs after a mirror', {'pc': hex(pc), 'count': len(bad), 'first': hex(BX + bad[0] // 4)})
            st.table[:] = tablem
        if kind == 'hide':
            if any(a[3] & 0x80 for a in st.attrs):
                fail('a sprite left on show after the window was drawn again', {'pc': hex(pc)})
            c['hides'] += 1
        elif kind == 'music':                   # a frame of the music: the game's AY selected again, never written
            if model.ay_chip != 3:
                fail('the music left another AY selected', {'pc': hex(pc), 'chip': model.ay_chip})
            if model.c['AY writes'] or model.c['AY selects']:
                fail('the music wrote the game\'s AY', {'pc': hex(pc)})
            c['music frames played' if model.c['music AY writes'] or not patch.music_on else 'music frames silent'] += 1
        elif kind == 'out' and was_open and st.timed and pace['t0'] is not None:
            pace['orig'] += now - pace['t0']
            pace['patched'] += st.real - pace['r0']
            pace['n'] += 1
        if progress and c['hooks run'] % 20000 == 0:   # not-address: a progress line every so many hooks
            progress(start + frame[0], c['hooks run'])

    pcs = set(table) | set(interiors) | (set() if patch.stock else {ROW, COPY_DONE}) | {KEY_DONE}
    frames, err = trace(str(rzx_path), pcs, on_pc, stop, on_frame_end=on_frame_end)
    c['frames'] = frames
    if err:
        frame[0] = max(frame[0], warm)
        fail('the recording lost sync', {'message': str(err)[:200]})
    if warm:
        if not base:                            # the chunk ended inside its lead-in: nothing of its own
            base.update(c=Counter(c), tsum=dict(tsum), pace=dict(pace), rdelta={k: Counter(v) for k, v in rdelta.items()})
        for k, v in base['c'].items():
            if not k.endswith('!') and k != 'most sprites on show':
                c[k] -= v
        c['frames'] = max(0, frames - warm)
        for k, v in base['tsum'].items():
            tsum[k] -= v
        for k in ('orig', 'patched', 'n'):
            pace[k] -= base['pace'][k]
        for k, d in base['rdelta'].items():
            rdelta[k].subtract(d)
            rdelta[k] = +rdelta[k]
    if raw:
        examples['_raw'] = [{'tsum': dict(tsum), 'pace': {k: pace[k] for k in ('orig', 'patched', 'n')},
                             'rdelta': {k: dict(d) for k, d in rdelta.items()}}]
    for kind, d in rdelta.items():
        if not d:
            continue
        examples['R to add, by kind'].append({kind: dict(d)})
    examples['hook time, real T at 3.5 MHz, a run'].append({k: round(v / max(1, c['hooks run ' + k]), 1) for k, v in tsum.items()})
    _report(examples, c, tsum, pace, rdelta, done=True)
    return (c, dict(examples), states) if collect else (c, dict(examples))


def _report(examples, c, tsum, pace, rdelta, done=False):
    """The summary examples: hook time by kind, the pace, R to add by kind (rdelta already reported when done)."""
    if not done:
        for kind, d in rdelta.items():
            if d:
                examples['R to add, by kind'].append({kind: dict(d)})
        examples['hook time, real T at 3.5 MHz, a run'].append({k: round(v / max(1, c['hooks run ' + k]), 1) for k, v in tsum.items()})
    if pace['n']:
        examples['pace'].append({'updates timed': pace['n'], 'original T': int(pace['orig']), 'patched T': int(pace['patched']),
                                 'penalty %': round(100.0 * (pace['patched'] / pace['orig'] - 1), 2)})


PAR_MIN = 20000                         # not-address: a replay this long or longer runs in chunks side by side
WARM = 1500                             # not-address: each chunk's lead-in (30 s of play, about 150 updates)


def _chunk(args):
    """One chunk of verify_parallel: the recording from frame start - WARM cut (rzx.cut, the C simulator, seconds), then
    verify with the lead-in run but not counted."""
    import shutil
    import tempfile
    from . import rzx as RZ
    patch, rzx_path, start, frames, collect = args
    if start == 0:
        got = verify(patch, rzx_path, stop=frames, collect=collect, raw=True)
        return got if collect else got + ([],)
    lead = min(WARM, start)
    d = tempfile.mkdtemp(prefix='abadia-chunk-')
    try:
        cut = os.path.join(d, 'chunk.rzx')
        RZ.cut(str(rzx_path), start - lead, lead + frames, cut)
        got = verify(patch, cut, collect=collect, start=start - lead, warm=lead, raw=True)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    return got if collect else got + ([],)


def verify_parallel(patch, rzx_path, stop=None, collect=0, workers=None):
    """verify() over the recording in chunks side by side (NEXCLASH_WORKERS, default the cores less two, at most 24).
    Each chunk replays from the recording's own state WARM frames before its first frame and counts from its first
    frame, so every frame is checked with at least WARM frames of the patch's own state behind it (owner planes and
    sprites start empty in a chunk, the same in the hooks and in the reading). -> verify's (Counter, examples, states)."""
    import multiprocessing as mp
    from . import rzx as RZ
    total = RZ.frame_count(str(rzx_path))
    if stop:
        total = min(total, stop)
    workers = workers or int(os.environ.get('NEXCLASH_WORKERS', 0)) or max(1, min(24, (os.cpu_count() or 2) - 2))
    size = max(WARM, -(-total // workers))
    jobs = [(patch, rzx_path, s, min(size, total - s), collect) for s in range(0, total, size)]
    c, ex, states = Counter(), defaultdict(list), []
    tsum, pace, rdelta = defaultdict(float), {'orig': 0.0, 'patched': 0.0, 'n': 0}, defaultdict(Counter)
    with mp.get_context('fork' if 'fork' in mp.get_all_start_methods() else 'spawn').Pool(min(workers, len(jobs))) as pool:
        for cc, ee, ss in pool.imap(_chunk, jobs):
            for k, v in cc.items():
                c[k] = max(c[k], v) if k == 'most sprites on show' else c[k] + v
            for k, v in ee.items():
                if k == '_raw':
                    r = v[0]
                    for kk, vv in r['tsum'].items():
                        tsum[kk] += vv
                    for kk in pace:
                        pace[kk] += r['pace'][kk]
                    for kk, dd in r['rdelta'].items():
                        rdelta[kk].update(dd)
                elif k not in ('pace', 'hook time, real T at 3.5 MHz, a run', 'R to add, by kind') and len(ex[k]) < 4:
                    ex[k].extend(v[:4 - len(ex[k])])
            for x in ss:
                if sum(1 for y in states if y[0] == x[0]) < collect:
                    states.append(x)
    c['chunks'] = len(jobs)
    _report(ex, c, tsum, pace, rdelta)
    return c, dict(ex), states


# ---- boot ------------------------------------------------------------------------------------------------------------
def boot_check(nex, source, patch):
    """Boot the .nex in the Next model (nextboot.boot, NextZXOS's ROM 3 when given), with and without NEXLOAD's
    leftovers in the printer buffer: every register and the 48K the game sees at its first instruction (the sites
    changed, a language's bytes written, the start-up tail's own bytes excepted), the paged bank, and both alt ROM
    images. patch None: the plain conversion. -> problems"""
    import copy
    from . import nextboot
    s = zt.Z80Snapshot(str(source))
    want_banks = {b: bytearray(s.banks[b]) for b in s.banks}
    if patch is not None:
        for a, old, new in patch.sites:
            b, at = _bank(a)
            want_banks[b][at:at + len(new)] = new
        for b, at, new in translation(want_banks, patch.lang):
            want_banks[b][at:at + len(new)] = new
    want = bytes(want_banks[5]) + bytes(want_banks[2]) + bytes(want_banks[s.port7ffd & 7])
    conv = zt.convert(str(source), os.devnull, patch=copy.deepcopy(patch) if patch is not None else None, quiet=True,
                      keep_printer_buffer=patch is None)
    tail_lo, tail = conv[1], conv[2]
    if patch is not None:                       # the start-up tail writes its register block into the image (regblock)
        regs = zt.build_tail(zt.Z80Snapshot(str(source)), tail_lo, patch.slot1, True)[3]
        rom_patch = copy.copy(patch)
        page = bytearray(patch.page)
        at = patch.syms['regblock'] - 0x2000
        page[at:at + len(regs)] = regs
        rom_patch.page = page
    bad = []
    for nl in (False, True):
        try:
            st = nextboot.boot(str(nex), s.pc, nexload=nl, sysrom=nextboot.system_rom3()[0])
        except (ValueError, RuntimeError, AssertionError) as e:
            bad.append(('boot never reached the game start', nl, str(e)[:160]))
            continue
        R, mem = st['R'], st['mem']
        w = lambda hi, lo: R[hi] * 256 + R[lo]
        got = {'BC': w(2, 3), 'DE': w(4, 5), 'HL': w(6, 7), 'AF': w(0, 1), 'IX': w(8, 9), 'IY': w(10, 11),
               "BC'": w(18, 19), "DE'": w(20, 21), "HL'": w(22, 23), "AF'": w(16, 17), 'SP': R[12], 'I': R[14],
               'R': R[15], 'IM': R[27], 'IFF': bool(R[26])}
        exp = {'BC': s.bc, 'DE': s.de, 'HL': s.hl, 'AF': s.a * 256 + s.f, 'IX': s.ix, 'IY': s.iy,
               "BC'": s.bc_, "DE'": s.de_, "HL'": s.hl_, "AF'": s.a_ * 256 + s.f_, 'SP': s.sp, 'I': s.i,
               'R': s.r, 'IM': s.im, 'IFF': bool(s.iff1)}
        bad += [('register at the game start', nl, k, got[k], exp[k]) for k in exp if got[k] != exp[k]]
        diffs = [a for a in range(BANK, 0x10000) if mem[a] != want[a - BANK] and not tail_lo <= a < tail_lo + len(tail)]
        if diffs:
            bad.append(('RAM at the game start differs', nl, len(diffs), ['%04X' % a for a in diffs[:6]]))
        if st.get('p7ffd', s.port7ffd) & 0x1F != s.port7ffd & 0x1F:
            bad.append(('7FFD at the game start', nl, '%02X' % st.get('p7ffd'), '%02X' % s.port7ffd))
        if patch is not None:
            for n, img in ((0, nextboot.alt_image0(rom_patch)), (1, nextboot.alt_image(rom_patch))):
                if bytes(st['alt'][n]) != bytes(img):
                    bad.append(('alt ROM image differs', nl, n))
            bad += [('ROM access', nl, x) for x in st['bad']]
    return bad


# ---- cases the recording does not reach, the broken builds, the in-game menu ----------------------------------------
def _state(patch, st_code, st_data, speed=0):
    """A hook state from a captured one: only the run-time state (state_lo to state_end: variables, pool, pending list,
    the pace library's, the stack) and the data page are copied; the code is the patch's own, so a broken build's
    fault is never replaced by the good build's bytes (the Smash TV lesson)."""
    st = State(patch)
    lo, hi = patch.syms['state_lo'] - 0x2000, patch.syms['state_end'] - 0x2000
    st.code[lo:hi] = st_code[lo:hi]
    st.data[:] = st_data
    st.speed = speed
    return st


def _sym(patch, st, name, n=1):
    a = patch.syms[name] - 0x2000
    return st.code[a:a + n]


def unit_tests(patch, states, neg=True):
    """Cases the recording does not reach, from states verify collected (pc, regs, mem, code page, data page):
    1. every self-contained hook entered at each of the four CPU speeds: the same registers, RAM, owner planes and
       sprite layer, and the incoming speed back at its exit (hooklib.every_site);
    2. the sprite pool empty at a copy: no sprite is taken, the cells that had one keep it, registers and RAM as the
       original's;
    3. the three window-redraw hooks with every sprite shown first: none left shown (hooklib.hide_cases);
    4. the update's window entered at each speed: back at that speed at the update's end.
    -> Counter, failures end in '!'"""
    c = Counter()
    by = defaultdict(list)
    for x in states:
        by[x[0]].append(x)

    def run(pc, x, speed, tweak=None):
        _, regs, mem, code, data = x
        st = _state(patch, code, data, speed)
        if tweak:
            tweak(st)
        meet = MEET[pc]
        want, omem, _t = run_original(mem, regs, meet, regs[12] if pc == COPY else None)
        got, v, model, _t = run_hook(patch, st, _patched(mem, patch), regs, meet, regs[12] if pc == COPY else None)
        return want, omem, got, v, model, st

    def same_as_original(name, want, omem, got, v):
        bad = _regs_differ(want, got)
        if bad:
            c[name + ': registers differ!'] += 1
        expected = bytearray(omem[BANK:0x10000])
        for a, old, new in patch.sites:
            expected[a - BANK:a - BANK + len(new)] = new
        sp = want[12]
        actual = v.mem[BANK:]
        expected[sp - DEAD - BANK:sp - BANK] = actual[sp - DEAD - BANK:sp - BANK]
        if actual != expected:
            c[name + ': RAM differs!'] += 1

    # 1. every site at every speed
    selfc = [pc for pc in (CLEAR, TILE, FIGURE, DARK1, DARK2, DARK_AND, COPY, WINDOW, ROOM, SPIRAL, MIRROR, STILE1, STILE2,
                           KEY) + PANEL_ROWS if by.get(pc)]

    def every(pc, k):
        want, omem, got, v, model, st = run(pc, by[pc][0], k)
        mem = bytearray(v.mem[BANK:])
        sp = got[12]
        mem[sp - DEAD - BANK:sp - BANK] = bytes(DEAD)      # dead stack: the speed macros leave NR 7's value there
        return model.nr[7], (tuple(got[i] for i in CMP), bytes(mem), bytes(st.data), bytes(st.bcol), bytes(st.scol),
                             bytes(st.table or b''), tuple(sorted(sprite_layer(st).items())))
    ec, rows = hooklib.every_site(selfc, every)
    for k, v in ec.items():
        c['every site, every speed: ' + k] += v
    for r in rows:
        if not r['ok'] and c['  every-site example'] < 3:
            c['  every-site example'] += 1
            c['  every site: %04X at speed %d' % (r['site'], r['clock'])] += 1
    # 2. the pool empty at a copy
    NCELL = patch.syms['NCELL']
    for x in by.get(COPY, [])[:6]:
        def empty(st):
            st.code[patch.syms['v_nfree'] - 0x2000] = 0
        before = _state(patch, x[3], x[4])
        had = {i: before.code[patch.syms['cell_spr'] - 0x2000 + i] for i in range(NCELL)}
        want, omem, got, v, model, st = run(COPY, x, 3, empty)
        same_as_original('pool empty at a copy', want, omem, got, v)
        now = {i: st.code[patch.syms['cell_spr'] - 0x2000 + i] for i in range(NCELL)}
        if any(now[i] != 0xFF and now[i] != had[i] for i in now):
            c['pool empty at a copy: a sprite was taken!'] += 1
        c['pool empty at a copy: cases'] += 1
    # 3. window redraws with every sprite shown
    hides = {pc: name for pc, name in ((WINDOW, 'window clear'), (ROOM, 'room drawn'), (SPIRAL, 'spiral wipe')) if by.get(pc)}

    def hide(pc, x, speed):
        def all_shown(st):
            for n in range(128):
                st.attrs[n] = [32, 32, 0, 0xC0 | (n >> 1), 0x80 | (n & 1) << 6]
            st.layer = 1
        want, omem, got, v, model, st = run(pc, x, speed, all_shown)
        fl = ['registers differ'] if _regs_differ(want, got) else []
        if model.nr[7] != speed:
            fl.append('exit speed')
        return fl, {n for n, a in enumerate(st.attrs) if a[3] & 0x80}
    c.update(hooklib.hide_cases([by[pc][0] for pc in hides][:1] * 0 + [x for pc in hides for x in by[pc][:2]], hides,
                                lambda pc, x, sp: hide(pc, x if x[0] == pc else by[pc][0], sp)))
    # 4. the update's window at each speed: open, then straight to its end
    for x in by.get(UPDATE_OPEN, [])[:2]:
        for k in range(4):
            _, regs, mem, code, data = x
            st = _state(patch, code, data, k)
            got, v, model, _t = run_hook(patch, st, _patched(mem, patch), regs, MEET[UPDATE_OPEN])
            close = [y for y in by.get(UPDATE_EXIT, [])][:1]
            if not close:
                break
            _, r2, m2, _c2, _d2 = close[0]
            st.speed = 3
            got2, v2, model2, _t = run_hook(patch, st, _patched(m2, patch), r2, MEET[UPDATE_EXIT])
            c['update window at speed %d: cases' % k] += 1
            if model2.nr[7] != k:
                c['update window: the incoming speed not back at its end!'] += 1
    # 5. the controls: a scan's 8 rows through the hook for each case, against the keys the case means
    for x in by.get(KEY, [])[:1]:
        c.update(key_cases(patch, x))
    # 6. the card (sd_room): the ways the recording never takes
    if patch.pictures:
        for x in by.get(WINDOW, [])[:1]:
            c.update(sd_cases(patch, x, neg=neg))
    # 7. the music: each song through the interrupt's hook against the stream it was composed with
    if patch.music_on:
        for x in by.get(ISR_SOUND, [])[:1]:
            c.update(music_cases(patch, x, neg=neg))
    return c


def music_cases(patch, x, neg=True, frames=1100):
    """The music through the interrupt's hook (h_music) from a state the recording met there, a frame a hook run, the
    hour (or the game's end) set in its RAM: after each frame the second and third AY's registers must be the song's
    stream's for that frame (music_regs, from the model it was composed with; register 13 when the stream writes it).
    1. each song the game plays, its first `frames` frames (past a chunk's end), one after another (each a change of
       song mid-chunk); 2. the end's song whole, through its last chunk and back to its loop; 3. the Music line OFF:
    no AY written. The control: a chunk never unpacked (neg_music) must be caught. -> Counter, failures end in '!'"""
    import copy
    import json
    c = Counter()
    _, regs, mem, code, data = x
    folder = music_dir()
    want = {n: music_regs(json.load(open(os.path.join(folder, n + '.json')))) for n in MUSIC_SONGS}
    loops = {n: json.load(open(os.path.join(folder, n + '.json'))).get('loop', 0) or 0 for n in MUSIC_SONGS}

    def play(p, st, hour, over, n, song, first=0, count=None):
        """n frames with that hour / end: each against `song`'s stream from frame `first` (wrapping to its loop).
        -> the frames that differed."""
        m = bytearray(mem)
        m[G_HOUR], m[G_OVER] = hour, over
        pm = _patched(m, p)
        bad, f = 0, first
        stream = want[song]
        for k in range(n):
            st.ays[2][13] = st.ays[1][13] = 0xFF            # register 13 (the envelope's shape): written only when the
            got, v, model, _t = run_hook(p, st, pm, regs, SOUND)    # stream writes it (a write restarts the envelope)
            if count is not None:
                count[0] += model.c['music AY writes'] + model.c['AY writes']
                continue
            for chip, ay in ((0, st.ays[2]), (1, st.ays[1])):
                r = stream[f][chip]
                okr = all(ay[i] == r[i] for i in range(13)) and ay[13] == (0xFF if r[13] is None else r[13])
                if not okr:
                    bad += 1
                    if bad <= 2:
                        c['  music %s frame %d chip %d: %s, not %s' % (song, f, chip, bytes(ay[:14]).hex(),
                                                                        bytes(v_ if v_ is not None else 0xFF for v_ in r).hex())] += 1
            f += 1
            if f == len(stream):
                f = loops[song]
        return bad

    st = _state(patch, code, data)
    # registers the chips keep between frames: a frame writes only what changes, so the comparison is of the AY's state
    st.ays[2][:] = st.ays[1][:] = bytes(16)
    for hour in (4, 2, 0, 6, 1):            # None, Terce, Night, Compline (night's song carries on: no restart),
        song = MUSIC_SONGS[(2, 3, 4, 3, 5, 3, 2)[hour]]    # Prime (the bells)
        bad = play(patch, st, hour, 0, frames if hour != 6 else 50, song,
                   first=0 if hour != 6 else frames)
        c['music, %s at hour %d: %d frames' % (song, hour, frames if hour != 6 else 50) if not bad
          else 'music, %s at hour %d: %d frames differ!' % (song, hour, bad)] += 1
    # the pause menu's mute and resume (pause_sound / resume_sound) with the music playing: its two AYs' volumes 0, then
    # registers 0-12 back as the stream left them (bells, frame frames - 1), the game's AY selected again
    def helper(name):
        r = list(regs)
        r[12] = 0xBF00                          # a scratch stack in bank 2: the call's return 0 (the stop) # not-address: a scratch stack for the call, outside the game's
        m = bytearray(mem)
        m[0xBF00:0xBF02] = b'\x00\x00'  # not-address: a scratch stack for the call, outside the game's
        r[24] = patch.syms[name]
        got, v, model, _t = run_hook(patch, st, _patched(m, patch), r, 0x0000, nr={0x51: CODE_PAGE})
        return model
    model = helper('mu_mute')
    if any(st.ays[k][i] for k in (2, 1) for i in (8, 9, 10)) or model.ay_chip != 3:
        c['music, the pause menu: its AYs not silenced!'] += 1
    model = helper('mu_resume')
    last = want['bells'][frames - 1]
    if any(st.ays[2][i] != last[0][i] or st.ays[1][i] != last[1][i] for i in range(13)) or model.ay_chip != 3:
        c['music, the pause menu: its AYs not given back!'] += 1
    else:
        c['music, the pause menu: silenced, then given back'] += 1
    final = want['final']
    bad = play(patch, st, 4, 1, len(final) + 120, 'final')
    c['music, the end\'s song whole and round its loop: %d frames' % (len(final) + 120) if not bad
      else 'music, the end\'s song: %d frames differ!' % bad] += 1
    q = copy.deepcopy(patch)
    mp = bytearray(q.music_page)
    mp[q.syms['music.on'] - TOP] = 0
    bk = bytearray(q.extra_banks[MUSIC_PAGE // 2])
    bk[(MUSIC_PAGE & 1) * 0x2000:(MUSIC_PAGE & 1) * 0x2000 + len(mp)] = mp
    q.extra_banks = dict(q.extra_banks)
    q.extra_banks[MUSIC_PAGE // 2] = bytes(bk)
    n = [0]
    play(q, _state(q, code, data), 4, 0, 20, 'day2', count=n)
    c['music, the line OFF: silent' if not n[0] else 'music, the line OFF: %d AY writes!' % n[0]] += 1
    if neg:
        b = copy.deepcopy(patch)                    # the control: a chunk never unpacked (CALL dzx0 gone)
        a = b.syms['music.neg_music'] - TOP
        mp = bytearray(b.music_page)
        mp[a:a + 3] = b'\x00\x00\x00'
        bk = bytearray(b.extra_banks[MUSIC_PAGE // 2])
        bk[(MUSIC_PAGE & 1) * 0x2000:(MUSIC_PAGE & 1) * 0x2000 + len(mp)] = mp
        b.extra_banks = dict(b.extra_banks)
        b.extra_banks[MUSIC_PAGE // 2] = bytes(bk)
        bst = _state(b, code, data)
        bst.ays[2][:] = bst.ays[1][:] = bytes(16)
        try:
            caught = play(b, bst, 4, 0, 40, 'day2') > 0
        except AssertionError:
            caught = True
        c['music: a broken build (a chunk never unpacked) caught' if caught else 'music: a broken build MISSED!'] += 1
    return c


def sd_cases(patch, x, neg=True):
    """The pack's ways the recording never takes (Painted scenery on), at a window clear whose pic_get reads its room
    (v_proom made 0xFF), each a new session (the reader's page as built):
    1. read: the room's picture in the PR pages, v_pr 1, v_skip PAPER, v_ttp TTM_PAGE, the original's registers and RAM; read again in
       the same session: no F_OPEN (the pack stays open), the same picture;
    2. no path (no pack, or a loader that writes none): no card call, v_pr 0, v_skip 0xFF (the game's own tiles);
    3. no file at the path: v_pr 0, and no card call for the next room (no pictures this session);
    4. its entry damaged on the card (one byte): v_pr 0, its bit in nxb_bad; 5. an entry longer than the buffers
       (ROOM_MAX): refused unread, v_pr 0;
    6. the card's error at F_SEEK, 7. at F_READ: v_pr 0; each with the original's registers and RAM;
    8. a frame interrupt latched while it reads, interrupts on: the game's handler run once after, through its own
       vector (its RAM as the original's handler run once after the original), the latch cleared, interrupts on;
    9. the same with interrupts off: no handler, the latch cleared, interrupts still off.
    The control: the handler's call made a RET (sd_isr) must miss 8. -> Counter, failures end in '!'"""
    import copy
    from . import nxb
    c = Counter()
    if not patch.pictures:
        return c
    _, regs, mem, code, data = x
    room = mem[ROOM_NO]
    meet = MEET[WINDOW]
    pic = bytes(patch.pictures.get(room, b''))
    if not pic:
        c['card: the start\'s room has no picture to read!'] += 1
        return c
    place = sorted(patch.pictures).index(room)
    v_pr, v_skip, v_ttp = (patch.syms[k] - 0x2000 for k in ('v_pr', 'v_skip', 'v_ttp'))

    def go(p, iff, path=PACK_TEST_PATH, card=None, fail=None, latch=False, st=None):
        st = st or _state(p, code, data)
        st.code[p.syms['v_proom'] - 0x2000] = 0xFF
        st.card = {PACK_TEST_PATH: p.pack} if card is None else card
        st.set_path(path)
        r = list(regs)
        r[26] = iff
        v = View(_patched(mem, p), p, st)
        v.esx_fail, v.esx_latch = fail, latch
        got, v, m, _t = run_hook(p, st, None, r, meet, view=v)
        want, omem, _t = run_original(mem, r, meet)
        pr = b''.join(bytes(st.fpage(PR_PAGE + i)) for i in range(5))
        return got, want, omem, v, m, st, pr

    def isr_after(m0, n):
        """The original's handler run n times on m0 (its stack at 0xFFF0, put back): -> the RAM."""
        m1 = bytearray(m0)
        vec = (regs[14] << 8) | 0xFF
        entry = m1[vec] | m1[(vec + 1) & 0xFFFF] << 8
        for _ in range(n):
            keep = bytes(m1[0xFF00:0x10000])  # not-address: a high byte's mask, or the last page
            m1[0xFFF0:0xFFF2] = b'\x00\x00'              # it returns to 0: the stop # not-address: a scratch stack for the call
            r = list(regs)
            r[24], r[12], r[26] = entry, 0xFFF0, 0  # not-address: a scratch stack for the call
            _r, m2, _t = run_original(m1, r, 0x0000)
            m1 = bytearray(m2)
            m1[0xFF00:0x10000] = keep  # not-address: a high byte's mask, or the last page
        return m1

    def ram_ok(name, got, want, omem, v, n_isr=0):
        if _regs_differ(want, got):
            c['card, %s: registers differ!' % name] += 1
        expected = bytearray(isr_after(omem, n_isr)[BANK:0x10000] if n_isr else omem[BANK:0x10000])
        for a, old, new in patch.sites:
            expected[a - BANK:a - BANK + len(new)] = new
        sp = want[12]
        actual = v.mem[BANK:]
        expected[sp - DEAD - BANK:sp - BANK] = actual[sp - DEAD - BANK:sp - BANK]
        if actual != expected:
            c['card, %s: RAM differs (%d bytes)!' % (name, sum(1 for a, b in zip(actual, expected) if a != b))] += 1

    def none(name, st, calls=None):
        if st.code[v_pr] or st.code[v_skip] != 0xFF or st.code[v_ttp] != TT_PAGE:
            c['card, %s: not the game\'s own tiles (v_pr %d, v_skip %02X, v_ttp %d)!' % (
                name, st.code[v_pr], st.code[v_skip], st.code[v_ttp])] += 1
        if calls is not None and sum(st.esx_calls.values()) != calls:
            c['card, %s: %d card calls, not %d!' % (name, sum(st.esx_calls.values()), calls)] += 1

    got, want, omem, v, m, st, pr = go(patch, 1)
    if pr != pic or not st.code[v_pr] or st.code[v_skip] != PAPER or st.code[v_ttp] != TTM_PAGE or st.esx_calls[0x9A] != 1:
        c['card, read: not the room\'s picture!'] += 1
    else:
        c['card, read: the room\'s picture (%d card calls)' % sum(st.esx_calls.values())] += 1
    ram_ok('read', got, want, omem, v)
    st.esx_calls.clear()
    got, want, omem, v, m, st, pr = go(patch, 1, st=st)
    c['card, read again: no F_OPEN, the same picture' if pr == pic and not st.esx_calls[0x9A] and st.code[v_pr]
      else 'card, read again: not as the first!'] += 1
    got, want, omem, v, m, st, pr = go(patch, 1, path=None)
    none('no path', st, 0)
    ram_ok('no path', got, want, omem, v)
    got, want, omem, v, m, st, pr = go(patch, 1, card={})
    none('no file', st, 1)
    ram_ok('no file', got, want, omem, v)
    st.esx_calls.clear()
    got, want, omem, v, m, st, pr = go(patch, 1, card={}, st=st)
    none('no file, the next room', st, 0)
    off, length, _crc = nxb.find(patch.pack, nxb.key(nxb.KIND_PLACE, room))
    bad = bytearray(patch.pack)
    bad[off + length // 2] ^= 0x55
    got, want, omem, v, m, st, pr = go(patch, 1, card={PACK_TEST_PATH: bytes(bad)})
    none('a damaged entry', st)
    if not st.fpage(SD_PAGE)[patch.syms['nxb_bad'] - TOP + (place >> 3)] & 1 << (place & 7):
        c['card, a damaged entry: not marked failed!'] += 1
    ram_ok('a damaged entry', got, want, omem, v)
    entries = {k: nxb.entry(patch.pack, k) for k, _o, _l, _c in nxb.table(patch.pack)}
    entries[nxb.key(nxb.KIND_PLACE, room)] = pic[:ROOM_MAX + 1]
    long_pack = nxb.write(None, PACK_SYSTEM, PACK_GAME_ID, patch.pack_fits, ROOM_CODEC, entries)
    got, want, omem, v, m, st, pr = go(patch, 1, card={PACK_TEST_PATH: long_pack})
    none('an entry longer than the buffers', st)
    if st.esx_calls[0x9D] > 2:
        c['card, an entry longer than the buffers: read (%d reads)!' % st.esx_calls[0x9D]] += 1
    ram_ok('an entry longer than the buffers', got, want, omem, v)
    for name, svc in (('error at F_SEEK', 0x9F), ('error at F_READ', 0x9D)):
        got, want, omem, v, m, st, pr = go(patch, 1, fail=svc)
        none(name, st)
        ram_ok(name, got, want, omem, v)
    c['card: cases with no picture (no path, no file, damaged, too long, F_SEEK, F_READ)'] += 6
    for name, iff in (('interrupt latched, on', 1), ('interrupt latched, off', 0)):
        got, want, omem, v, m, st, pr = go(patch, iff, latch=True)
        if pr != pic:
            c['card, %s: not the room\'s picture!' % name] += 1
        if m.nr.get(0xC8, 0) & 1:
            c['card, %s: the latch left set!' % name] += 1
        if got[26] != iff:
            c['card, %s: interrupts %s at the end!' % (name, 'on' if got[26] else 'off')] += 1
        ram_ok(name, got, want, omem, v, 1 if iff else 0)
        c['card, %s: cases' % name] += 1
    if neg:
        b = copy.deepcopy(patch)                    # the control: the handler's call a RET (straight back)
        a = b.syms['sd_isr'] - TOP
        b.sd_page[a] = 0xC9
        bk = bytearray(b.extra_banks[SD_PAGE // 2])
        bk[(SD_PAGE & 1) * 0x2000:(SD_PAGE & 1) * 0x2000 + len(b.sd_page)] = b.sd_page
        b.extra_banks = dict(b.extra_banks)
        b.extra_banks[SD_PAGE // 2] = bytes(bk)
        before = sum(v for k, v in c.items() if k.endswith('!'))
        patch, keep = b, patch
        got, want, omem, v, m, st, pr = go(b, 1, latch=True)
        ram_ok('control', got, want, omem, v, 1)
        patch = keep
        caught = sum(v for k, v in c.items() if k.endswith('!')) > before
        for k in [k for k in c if k.startswith('card, control')]:
            del c[k]
        c['card: a broken build (the handler never run) caught' if caught else 'card: a broken build MISSED!'] += 1
    return c


KEY_NAMES = (('CAPS', 'Z', 'X', 'C', 'V'), ('A', 'S', 'D', 'F', 'G'), ('Q', 'W', 'E', 'R', 'T'), ('1', '2', '3', '4', '5'),
             ('0', '9', '8', '7', '6'), ('P', 'O', 'I', 'U', 'Y'), ('ENTER', 'L', 'K', 'J', 'H'), ('SPACE', 'SYM', 'M', 'N', 'B'))
KEY_AT = {n: (r, b) for r, names in enumerate(KEY_NAMES) for b, n in enumerate(names)}
# (what, NR $05, keys held, port 0x1F, port 0x37, table changes {Amstrad key: entry}, the keys the game must see)
KEY_CASES = (
    ('the arrows: up', 0x48, {'CAPS', '7'}, 0, 0, {}, {'A'}),
    ('the arrows: left', 0x48, {'CAPS', '5'}, 0, 0, {}, {'K'}),
    ('the arrows: right', 0x48, {'CAPS', '8'}, 0, 0, {}, {'L'}),
    ('the arrows: down sends Adso', 0x48, {'CAPS', '6'}, 0, 0, {}, {'Z'}),
    ('two arrows', 0x48, {'CAPS', '7', '8'}, 0, 0, {}, {'A', 'L'}),
    ('Caps + 1 loads a position', 0x48, {'CAPS', '1'}, 0, 0, {}, {'CAPS', '1'}),
    ('Caps + 9 loads a position', 0x48, {'CAPS', '9'}, 0, 0, {}, {'CAPS', '9'}),
    ('Symbol + 5 saves a position', 0x48, {'SYM', '5'}, 0x08, 0, {}, {'SYM', '5'}),
    ('the original keys', 0x48, {'A', 'K', 'Z', 'SPACE', 'S', 'N'}, 0, 0, {}, {'A', 'K', 'Z', 'SPACE', 'S', 'N'}),
    ('Sinclair 2: 1 2 3 4', 0x00, {'1', '2', '3', '4'}, 0, 0, {}, {'K', 'L', 'Z', 'A'}),
    ('Sinclair 2: 5 fire', 0x00, {'5'}, 0, 0, {}, {'SPACE'}),
    ('cursor joystick: 5 6 7 8 0', 0x90, {'5', '6', '7', '8', '0'}, 0, 0, {}, {'K', 'Z', 'A', 'L', 'SPACE'}),
    ('cursor joystick: 9 is no key of it', 0x90, {'9'}, 0, 0, {}, {'9'}),
    ('Sinclair 1: 6 7 8 9 0', 0xC0, {'6', '7', '8', '9', '0'}, 0, 0, {}, {'K', 'L', 'Z', 'A', 'SPACE'}),
    ('Kempston 1: up left', 0x40, set(), 0x0A, 0, {}, {'A', 'K'}),
    ('Kempston 1: right down fire', 0x40, set(), 0x15, 0, {}, {'L', 'Z', 'SPACE'}),
    ('MD 1: A C start', 0x48, set(), 0xE0, 0, {}, {'Z', 'SPACE'}),
    ('MD 2 on joystick 2: up and A', 0x22, set(), 0, 0x48, {}, {'A', 'Z'}),
    ('Kempston 2 on joystick 1: fire', 0x08, set(), 0, 0x10, {}, {'SPACE'}),
    ('no pad mode: the pad ports never read', 0x00, set(), 0xFF, 0xFF, {}, set()),
    ('a redefined forward key follows', 0x48, {'CAPS', '7'}, 0x08, 0, {K_FWD: 0x02}, {'Q'}),
    ('a pad with the arrows', 0x48, {'CAPS', '5'}, 0x08, 0, {}, {'K', 'A'}),
)


def _keyboard(script, hold=64):
    """A keyboard for a hook machine (pausemenu.keyboard's, by KEY_NAMES and for any port that selects several rows):
    each entry of script (the keys held) lasts `hold` reads; then no key."""
    n = [0]

    def read(high):
        k = n[0] // hold
        n[0] += 1
        v = 0xFF
        for key in (script[k] if k < len(script) else ()):
            row, bit = KEY_AT[key]
            if not high >> row & 1:
                v &= ~(1 << bit) & 0xFF
        return v
    return read


def key_cases(patch, x):
    """KEY_CASES through the hook (a scan's 8 rows in turn, each row's registers the state's own with B the row) and
    through key_rows: the rows the game is given must hold exactly the case's keys, the other registers as they were."""
    c = Counter()
    _, regs, mem, code, data = x
    for what, nr05, held, p1f, p37, tab, want_keys in KEY_CASES:
        rows = [0xFF] * 8
        for k in held:
            r, b = KEY_AT[k]
            rows[r] &= ~(1 << b) & 0xFF
        m = bytearray(_patched(mem, patch))
        for code_, v in tab.items():
            m[KEYTAB + code_] = v
        st = _state(patch, code, data)
        st.nr05, st.pads = nr05, (p1f, p37)
        given = []
        ok = True
        for h in ROW_HI[::-1]:
            r = list(regs)
            r[2] = h
            got, v, model, _t = run_hook(patch, st, m, r, KEY_DONE, keyboard=lambda hi: rows[ROW_HI.index(hi)])
            given.append(got[0])
            diff = [i for i in CMP if i not in (0, 1, 15, 24) and got[i] != r[i]]
            if got[15] != (r[15] & 0x80) | ((r[15] + 3) & 0x7F):       # R: the original's IN A,(C) / OR 0xE0, 3 M1s
                diff.append(15)
            if diff:
                ok = False
            if any(k.endswith('!') for k, n in model.c.items() if n):
                c['controls: %s: %s' % (what, [k for k, n in model.c.items() if n and k.endswith('!')][0])] += 1
            if model.io:
                c['controls: %s: port writes!' % what] += 1
        given = given[::-1]                     # by ROW_HI
        seen = {n for r, names in enumerate(KEY_NAMES) for b, n in enumerate(names) if not given[r] & (1 << b)}
        if seen != want_keys:
            c['controls: %s: the game sees %s, not %s!' % (what, sorted(seen), sorted(want_keys))] += 1
        if [g | 0xE0 for g in key_rows(rows, nr05, m[KEYTAB:KEYTAB + 0x50], p1f, p37)] != given:
            c['controls: %s: the hook and the model differ!' % what] += 1
        if not ok:
            c['controls: %s: registers changed!' % what] += 1
        if any(g & 0xE0 != 0xE0 for g in given):
            c['controls: %s: bits 5-7 not set!' % what] += 1
        c['controls cases'] += 1
    return c


# the broken builds: (name, label in the code page, byte offset, new bytes)
NEGATIVES = (
    ('owner bits never set', 'neg_byte', 0, b'\x00'),                   # CPL: the mask itself, not the opaque bits
    ('a copied row\'s owners lost', 'neg_row', 0, b'\x00\x00'),
    # full colour (the sprite pass is gone: its sprite negatives with it)
    ('a buffer tile\'s opaque row keeps its old colours', 'neg_tcol', 0, b'\x00\x00'),    # LDI
    ('the darkness leaves its colours', 'neg_dcol', 0, b'\x00'),                          # LD (HL),E
    ('a cleared buffer keeps its colours', 'neg_bfill', 0, b'\x00\x00\x00'),              # CALL pfill
    ('the window clear leaves Layer 2 as it was', 'neg_l2fill', 0, b'\x00\x00\x00'),      # CALL pfill
    ('a room tile\'s opaque row never coloured', 'neg_lcol', 0, b'\x00\x00'),             # LDI
    ('the update window never waits', 'neg_wait', 0, b'\x00\x00\x00'),
    ('the caller\'s speed not restored', 'neg_spd', 0, None),
    ('R off by one at the update', 'neg_rin', 1, None),
    ('the small hooks\' time not credited', 'neg_debt', 0, b'\x00\x00\x00'),
    ('a figure byte\'s first colour never written', 'neg_col', 0, b'\x00'),    # LD (HL),A
    ('a copied row\'s colours lost', 'neg_ccopy', 0, b'\x00\x00'),          # LDIRX
    # whole-room pictures (asm pic_get, pic_show, col_rect): only with them (negative_patches leaves these out without)
    ('a copied row leaves the picture under it as it was', 'neg_prow', 0, b'\x00\x00'),   # LDIR
    ('a lit room\'s picture never shown', 'neg_pshow', 0, b'\x00\x00'),                  # LDIR
    ('a room\'s picture never unpacked', 'neg_pget', 0, b'\x00\x00\x00'),               # CALL dzx0
    ('a room never read from the pack', 'neg_sdread', 0, b'\x00\x00\x00'),            # CALL nxb_load
    ('a buffer tile under a picture takes its own colours', 'neg_ttp', 0, b'\x00\x00\x00'),   # LD (v_ttp),A
    ('the night\'s colours never loaded', 'neg_night', 0, b'\x00\x00\x00'),             # NEXTREG 0x44,A
    ('a mirror\'s colours half reversed', 'neg_mirror', 0, b'\x00'),          # LD (DE),A
    ('a figure\'s copy never noted (the reflection in the original\'s colours)', 'neg_fcopy', 0, b'\x00\x00\x00'),   # CALL fslot_put
    ('the controls never press a key', 'neg_key', 0, b'\x00\x00'),           # AND (HL) / LD (HL),A
    # the painted panel (only with it)
    ('a panel row never repainted', 'neg_hud', 0, b'\x00\x00\x00'),        # CALL HUD_ROW
)
NEG_STOP = 1200
# a broken build whose fault only shows where its hook runs: also through a chunk of the recording there (start, frames)
NEG_CHUNK = {'the darkness leaves its colours': (239000, 600),      # the lamp-lit library: the darkness's blocks
             'the night\'s colours never loaded': (14000, 4000),  # the first night falls in it (7 night colours)
             'a figure\'s copy never noted (the reflection in the original\'s colours)': (234100, 600)}   # the mirror, day VII
PACE_LIMIT = 2.0                # per cent: a timed update's total against the original's, as the pace meter's limit


PICTURE_NEGATIVES = ('neg_prow', 'neg_pshow', 'neg_pget', 'neg_night', 'neg_sdread', 'neg_fcopy', 'neg_ttp')
SD_NEGATIVES = ('neg_sdread', 'neg_ttp')   # in the read routine's page (SD_PAGE at slot 7)
TILE_NEGATIVES = ('neg_lcol', 'neg_tcol')


def negative_patches(patch):
    """-> {name: a Patch whose code page has that one fault}."""
    import copy
    out = {}
    for name, label, off, new in NEGATIVES:
        if label in PICTURE_NEGATIVES and not patch.pictures:
            continue
        if label == 'neg_hud' and not patch.hud:
            continue
        if label in TILE_NEGATIVES and patch.pictures:  # under a picture a room tile takes no colours (stile_body) and a
            continue                                    # buffer tile the paper (TTM_PAGE): the build without them
        p = copy.deepcopy(patch)
        if label in SD_NEGATIVES:       # in the read routine's page (SD_PAGE at slot 7)
            a = p.syms[label] - TOP + off
            p.sd_page[a:a + len(new)] = new
            b = bytearray(p.extra_banks[SD_PAGE // 2])
            b[(SD_PAGE & 1) * 0x2000:(SD_PAGE & 1) * 0x2000 + len(p.sd_page)] = p.sd_page
            p.extra_banks = dict(p.extra_banks)
            p.extra_banks[SD_PAGE // 2] = bytes(b)
            out[name] = p
            continue
        a = p.syms[label] - 0x2000 + off
        if label == 'neg_spd':          # HLIB_SPEED_OUT: its NEXTREG 7 never written
            i = bytes(p.ram).find(b'\xED\x92\x07', a)
            new, a = b'\x00\x00\x00', i
        elif label == 'neg_rin':        # R_SET R_IN: the constant one more
            new = bytes(((p.ram[a] + 1) & 0x7F,))
        p.ram[a:a + len(new)] = new
        p.extra_banks = dict(p.extra_banks)
        p.extra_banks[CODE_PAGE // 2] = bytes(p.ram) + bytes(p.page)
        out[name] = p
    return out


def run_negative(broken, rzx, stop, states, chunk=None):
    """A broken build through the replay (and a chunk of it, NEG_CHUNK) and the unit cases: -> the failure keys that
    caught it. A hook that never comes back (run_hook's limit: a room never read unpacks whatever the buffers hold,
    and dzx0 on that may run away, as the Next would hang) is caught as that."""
    try:
        c, ex = verify(broken, rzx, stop=stop)
    except AssertionError as e:
        if 'hook did not reach' not in str(e):
            raise
        return ['a hook never came back (%s)!' % e]
    keys = [k for k, v in c.items() if k.endswith('!') and v]
    if chunk:
        import tempfile
        from . import rzx as RZ
        first, n = chunk
        lead = 300
        with tempfile.TemporaryDirectory() as d:
            cut = os.path.join(d, 'chunk.rzx')
            RZ.cut(str(rzx), first - lead, lead + n, cut)
            c2, _ = verify(broken, cut, start=first - lead, warm=lead)
        keys += ['%s (frames %d on)' % (k, first) for k, v in c2.items() if k.endswith('!') and v]
    pace = ex.get('pace')
    if pace and abs(pace[0]['penalty %']) > PACE_LIMIT:
        keys.append('pace %+.1f%%' % pace[0]['penalty %'])
    u = unit_tests(broken, states, neg=False)
    keys += [k for k, v in u.items() if k.endswith('!') and v]
    return keys


def menu_tests(z80, states):
    """The in-game menu at the update's end (8796), from the states verify collected there, in the sprite build of
    each language: with G and H held the menu opens; Options; 3 and 4 switch both
    trainers on; ENTER resumes. Against the same hook with no key: the same registers and R, the same RAM but the two
    trainer bytes, the AY's volumes back, the MMU and the display registers back. The controls: a hook that never calls
    the menu (no trainer changes) and R one off are both caught. -> Counter"""
    from . import pausemenu
    c = Counter()
    xs = [x for x in states if x[0] == UPDATE_EXIT][:3]
    script = (('g', 'h'), (), ('2',), (), ('3',), (), ('4',), (), ('enter',))
    for stock in (False,):                     # the builds the patch offers: hardware sprites, each language
        for lang in ('es', 'en', 'ru'):
            p = Patch(z80, stock=stock, lang=lang)
            for x in xs:
                _, regs, mem, code, data = x
                pm = _patched(mem, p)
                st0 = _state(p, code, data, 3)
                st0.ay[8:11] = b'\x0F\x0C\x0A'
                want, v0, m0, _t = run_hook(p, st0, pm, regs, MEET[UPDATE_EXIT])
                st1 = _state(p, code, data, 3)
                st1.ay[8:11] = b'\x0F\x0C\x0A'
                got, v1, m1, _t = run_hook(p, st1, pm, regs, MEET[UPDATE_EXIT], limit=40000000,
                                           keyboard=pausemenu.keyboard(script, hold=96))
                name = 'in-game menu (%s, %s)' % ('original graphics' if stock else 'sprites', lang)
                if _regs_differ(want, got):
                    c[name + ': registers or R differ from the hook with no key!'] += 1
                if v1.mem[T_OBEY] != 0x3A or v1.mem[T_DAYS] != 0x00:
                    c[name + ': the trainers were not switched on!'] += 1
                diff = [a for a in range(BANK, 0x10000) if v1.mem[a] != v0.mem[a] and a not in (T_OBEY, T_DAYS)
                        and not want[12] - DEAD <= a < want[12]]
                if diff:
                    c[name + ': RAM differs!'] += 1
                if bytes(st1.ay[8:11]) != b'\x0F\x0C\x0A' or not m1.c['AY writes']:
                    c[name + ': the AY\'s volumes not kept or not silenced!'] += 1
                if any(m1.nr.get(r) != m0.nr.get(r) for r in (0x50, 0x51, 0x52, 0x56, 0x69, 0x15, 0x68)):
                    c[name + ': MMU or display registers not restored!'] += 1
                c[name + ': opened, both trainers switched on, resumed: cases'] += 1
    # Options' 5: Caps, 1 and a key already given refused; Q O P M become forward, left, right, Adso
    script2 = (('G', 'H'), (), ('2',), (), ('5',), (), ('CAPS',), (), ('1',), (), ('Q',), (), ('Q',), (), ('O',), (), ('P',), (),
               ('M',), (), ('ENTER',))
    want_tab = {0x00: 0x02, K_FWD: 0x02, 0x08: 0x0D, K_LEFT: 0x0D, 0x01: 0x05, K_RIGHT: 0x05, 0x02: 0x17, K_ADSO: 0x17}
    for lang in ('es', 'en', 'ru'):
        p = Patch(z80, lang=lang)
        for x in xs[:1]:
            _, regs, mem, code, data = x
            pm = _patched(mem, p)
            st0 = _state(p, code, data, 3)
            want, v0, m0, _t = run_hook(p, st0, pm, regs, MEET[UPDATE_EXIT])
            st1 = _state(p, code, data, 3)
            got, v1, m1, _t = run_hook(p, st1, pm, regs, MEET[UPDATE_EXIT], limit=80000000, keyboard=_keyboard(script2, 96))
            name = 'redefine keys (%s)' % lang
            if _regs_differ(want, got):
                c[name + ': registers or R differ from the hook with no key!'] += 1
            tab = {k: v1.mem[KEYTAB + k] for k in want_tab}
            if tab != want_tab:
                c[name + ': the table is %s, not %s!' % ({hex(k): hex(v) for k, v in tab.items()},
                                                         {hex(k): hex(v) for k, v in want_tab.items()})] += 1
            diff = [a for a in range(BANK, 0x10000) if v1.mem[a] != v0.mem[a] and a - KEYTAB not in want_tab
                    and not want[12] - DEAD <= a < want[12]]
            if diff:
                c[name + ': RAM differs beyond the table! %s' % [hex(a) for a in diff[:4]]] += 1
            st2 = _state(p, code, data)                     # then the arrows and a pad follow the new keys
            st2.nr05, st2.pads = 0x48, (0x04, 0)
            kx = [y for y in states if y[0] == KEY][:1]
            if kx:
                _, kr, kmem, kc, kd = kx[0]
                m2 = bytearray(_patched(kmem, p))
                for k, v in tab.items():
                    m2[KEYTAB + k] = v
                rows = [0xFF] * 8
                rows[0] &= 0xFE
                rows[4] &= ~0x08 & 0xFF                     # Caps + 7: up
                given = []
                for h in ROW_HI[::-1]:
                    r = list(kr)
                    r[2] = h
                    g, _v, _m, _t = run_hook(p, st2, m2, r, KEY_DONE, keyboard=lambda hi: rows[ROW_HI.index(hi)])
                    given.append(g[0])
                given = given[::-1]
                seen = {n for r, names in enumerate(KEY_NAMES) for b, n in enumerate(names) if not given[r] & (1 << b)}
                if seen != {'Q', 'M'}:
                    c[name + ': up and the pad\'s down give %s, not Q and M!' % sorted(seen)] += 1
            c[name + ': cases'] += 1
    # the controls
    x = xs[0] if xs else None
    if x:
        import copy
        p = Patch(z80)
        b = copy.deepcopy(p)
        a = b.syms['neg_pz'] - 0x2000
        b.ram[a:a + 3] = b'\x00\x00\x00'
        b.extra_banks = dict(b.extra_banks)
        b.extra_banks[CODE_PAGE // 2] = bytes(b.ram) + bytes(b.page)
        _, regs, mem, code, data = x
        st = _state(b, code, data, 3)
        got, v, m, _t = run_hook(b, st, _patched(mem, b), regs, MEET[UPDATE_EXIT], limit=40000000,
                                 keyboard=pausemenu.keyboard(script, hold=96))
        c['in-game menu: a hook that never calls it caught' if v.mem[T_OBEY] != 0x3A else 'in-game menu: a hook that never calls it MISSED!'] += 1
        b = copy.deepcopy(p)                    # redefine: the Amstrad cursor key's entry never written
        a = b.syms['neg_redef'] - 0x2000
        b.ram[a] = 0x00
        b.extra_banks = dict(b.extra_banks)
        b.extra_banks[CODE_PAGE // 2] = bytes(b.ram) + bytes(b.page)
        st = _state(b, code, data, 3)
        got, v, m, _t = run_hook(b, st, _patched(mem, b), regs, MEET[UPDATE_EXIT], limit=80000000, keyboard=_keyboard(script2, 96))
        ok = all(v.mem[KEYTAB + k] == w for k, w in want_tab.items())
        c['redefine keys: a half-written table MISSED!' if ok else 'redefine keys: a half-written table caught'] += 1
    return c


# ---- the .nxc: trainers, the release tapes -----------------------------------------------------------------------------
# The release tapes a player may have that load to the recording's start state (tried with nxc.add_target: each gives
# every build byte for byte). Refused, other data: the MCM re-release, [a3], [m] (also sold as (es)[a].tzx and .Tzx).
TAPES = (('Abadia del Crimen, La (1988)(Opera Soft)(128K)(ES)[a].tzx', '1ceff29b318a74f604162c64041a8fc8448a545735f7fb3e2d5135b9f15ed87d'),
         ('Abadia del Crimen, La (1988)(Opera Soft)(128K)(ES)[a2].tzx', 'd25939029066b84cf4cc003e700f97642c406bba53165c64633f2d13026c01e1'),
         ('Abadia del Crimen, La (1988)(Opera Soft)(128K)(ES)[a].tap', '919818e1fde6a5bbcce6c44bd0c801b0571a842e6bd36af61d234be0e7357cf8'))
TAPE_RESIDUAL = BANK + 0x1400          # not-address: the start state's bytes no tape block holds, at most (20,802 measured:
                                        # the game's state after its loader and set-up; Light Force's is 17,408)
LOADING = 'd8bf32d58f76fdc926bff5b2911d1dc45f293cecf2b5900b6bf77dabce329128'   # the loading picture as the tapes hold it
TESTED = ('Test build: its whole recording replayed identical (277,028 frames) with every option on, the rooms read '
          'from the .nxb as the card would give them, and with Enhanced colours alone; the intro, the title, the start '
          'and pause menus, the controls and every way a room read can fail by their own cases; not yet played on a ZX '
          'Spectrum Next.')
                                                                                # INF1 tested: every published patch says how
RELEASE = '1.1'
DISPLAY_MODEL = ('the play window redrawn on Layer 2 from the game\'s own drawing; play area has no colour clash (the '
                 'original is monochrome)')
CHANGES = ('1.1: Painted scenery (off at first): every room a painted picture, read as it is entered from the .nxb '
           'beside the patch (any Next), and the painted panel; Enhanced colours: the figures outlined in black in the '
           'remake\'s colours, the mirror\'s reflection too, and the scenery\'s pieces painted; music on the Next\'s second '
           'and third AY, with a Music line on the menu (on at first); Russian; at the start the tape\'s loading picture '
           'held, the story on a scroll and a title screen')
EXTENSUM = ('the figures\' colours and objects after La Abadia del Crimen Extensum (2016, Daniel Celemin and Manuel '
            'Pazos), and its music by David Canadas: the two parchment themes arranged for the AY; used with their '
            'permission, never to be sold')
SUNSOFT = ('the Russian letters after Sunsoft\'s (Chelyabinsk, 1994), drawn for their Russian Spellbound Dizzy '
           'in the font the two games share')
NOTES = ('Start: the tape\'s loading picture while it builds, held a few seconds (any key); the story on a scroll (any key '
         'skips it); the title (ENTER plays, 1 controls and keys, 2 the story). Keys: A forward, K and L turn, Z moves '
         'Adso, Space drops an object; the Next\'s arrows the same (Down: Adso); Kempston, Mega Drive, Sinclair and '
         'cursor joysticks as the Next\'s setting has them (fire: Space). G and H together: the pause menu (Infinite '
         'obedience, Infinite days, Redefine keys). Enhanced colours ON: every figure and the scenery\'s pieces '
         'painted; OFF: the original\'s two colours. Painted scenery ON: each room a painted picture, read from the .nxb '
         'beside the patch as it is entered (any Next; keep the card in), and the painted panel. Music, on at first, on the Next\'s second and third AY: the remake\'s parchment themes (La Abadia '
         'del Crimen Extensum, music by David Canadas, used with permission) at the start and the end, four new pieces '
         'for the hours. Language: English, Spanish (the release\'s) or Russian.')


def loading_screen(a, z80):
    """The release tape's loading picture (6,912 bytes) for the start's hold: from --tape, else a release tape (TAPES)
    beside the snapshot; None without one."""
    import hashlib
    from pathlib import Path
    from . import nxc
    given = [Path(t) for t in (getattr(a, 'tape', None) or [])]
    folder = given[0].parent if given else Path(z80).parent
    for t in given + [folder / n for n, _h in TAPES]:
        if t.is_file():
            data = t.read_bytes()
            if hashlib.sha256(data).hexdigest() in {h for _n, h in TAPES}:
                at = _loading(data, nxc)
                if at is not None:
                    return data[at:at + 6912]
    return None


def _loading(tape, nxc):
    """-> the offset in the tape file of the loading picture, or None: the 6,912 bytes after the flag of its screen block."""
    import hashlib
    for at, n in nxc.tape_blocks(tape, nxc.kind_of_name('t.tzx' if tape[:7] == b'ZXTape!' else 't.tap')):
        if n == 6914 and hashlib.sha256(tape[at + 1:at + 6913]).hexdigest() == LOADING:
            return at + 1
    return None


def package(a, z80, out, name, spr, rep, say, colours=None, toggles=None, checks=None, needs=()):
    """The .nxc: nxcout.make's for the start snapshot (the trainers from GAME.pok), then each trainer checked against the
    game's code and against every build (it changes only its own byte), "untested on a Next", and every release tape of
    TAPES found beside --tape or beside the snapshot whose loading picture is where the first's is (build_screen is one
    offset) as one more file it accepts, each checked to give every build and
    every trainer's build byte for byte. With a tape the recipe names the tape, what a player has, and maps its loading
    picture."""
    import hashlib
    from pathlib import Path
    from . import nxc, nxcout
    dst = Path(nxcout.make(a, z80, out, name, spr, rep, say, colours, toggles, checks, needs))
    game, want = Path(z80).read_bytes(), Path(spr).read_bytes()
    s = zt.Z80Snapshot(str(z80))
    for tname, ad, off, on in TRAINERS:
        b, at = _bank(ad)
        if s.banks[b][at] != off:
            raise ValueError('%s: the game\'s byte at %04X is not the one the trainer replaces' % (tname, ad))
    f = dst.read_bytes()
    got = {n.lower(): n for _flags, n, _p in nxc.trainers(f)}
    if sorted(got) != sorted(t[0].lower() for t in TRAINERS):
        raise ValueError('the .nxc\'s trainers are %s, not this engine\'s' % sorted(got))
    if any(e['name'] == MUSIC_TOGGLE.encode() for e in nxc.sets(f)):     # owner, 2026-12-10: the Music line, ON at first
        f = nxc.set_field(f, game, 'toggle_on_%d' % next(e['choice'] for e in nxc.sets(f) if e['name'] == MUSIC_TOGGLE.encode()),
                          MUSIC_LINE)
    f = nxc.set_field(f, game, 'main_line', 'none')      # owner, 2026-12-10: "a monochrome game doesnt have colour clash,
                                                          # thats just hardware sprites they are always on": no main line
    f = nxc.set_field(f, game, 'cheats_source', 'the archive POKEs for the release, each checked against the game\'s code')
    f = nxc.set_field(f, game, 'hardware', 'Untested on a physical Next.')
    f = nxc.set_field(f, game, 'tested', TESTED)
    f = nxc.set_field(f, game, 'notes', NOTES)
    f = nxc.set_field(f, game, 'changes', CHANGES)
    f = nxc.set_field(f, game, 'version', RELEASE)     # (the record's is taken only for a build it has stamped)
    credit = nxc.text_fields(f, b'INF1').get('credit', '')
    whole = '; '.join(x for x in (credit.split('; ')[0], EXTENSUM, SUNSOFT) if x)   # the remake's team (Daniel Celemin:
    if credit != whole:                 # never sold) and the Russian letters' (the wiki's languages page), in the .nfo
        f = nxc.set_field(f, game, 'credit', whole)
    profile = getattr(a, 'nxc_language_profile', None)
    choices = [(dict(), want)]
    if profile:
        if profile.get('stock'):
            choices.append((dict(colours='Original graphics'), Path(profile['stock']).read_bytes()))
        for lname, item in profile['translations'].items():
            choices += [(dict(language=lname, **({'colours': colour} if colour else {})), Path(ref).read_bytes())
                        for colour, ref in item['builds'].items()]

    def check(src, label):
        for kw, ref in choices:
            if nxc.apply(f, game=src, **kw) != ref:
                raise ValueError('applied to %s with %s the .nxc does not give that build' % (label, kw or 'the default'))
            for tname, ad, off, on in TRAINERS:
                exp = {k: bytearray(v) for k, v in nxc.nex_banks(ref).items()}
                b, at = _bank(ad)
                if exp[b][at] != off:
                    raise ValueError('%s: the build\'s byte at %04X is not the game\'s' % (tname, ad))
                exp[b][at] = on
                with_it = nxc.apply(f, game=src, chosen=(got[tname.lower()],), **kw)
                if {k: bytes(v) for k, v in exp.items()} != nxc.nex_banks(with_it) or len(with_it) != len(ref):
                    raise ValueError('applied to %s with %s the trainer %s changes more than its own byte' % (label, kw, tname))
    check(game, 'the start snapshot')
    sha = lambda b: hashlib.sha256(b).hexdigest()
    known = {h: n for n, h in TAPES}
    given = [Path(t) for t in (getattr(a, 'tape', None) or [])]
    if len(given) > 1:
        raise ValueError('La Abadia del Crimen: one --tape, the release the recipe names; other releases are found beside it')
    found = []
    if given:
        if sha(given[0].read_bytes()) not in known:
            raise ValueError('--tape %s is not a release this engine knows (TAPES in nexclash/abadia_del_crimen.py)' % given[0].name)
        found.append((given[0], given[0].read_bytes()))
    folder = given[0].parent if given else Path(z80).parent
    for tname, h in TAPES:
        t = folder / tname
        if t.is_file():
            data = t.read_bytes()
            if sha(data) == h and all(data != d for _p, d in found):
                found.append((t, data))
    # build_screen is one offset for every target (NXC-FORMAT, INF1): a release whose loading picture is elsewhere would
    # show the wrong bytes while it patches. The release the recipe names (the first) sets it; one that disagrees is
    # left out (the [a].tap's picture is at 410, the two .tzx releases' at 447)
    first_at = _loading(found[0][1], nxc) if found else None
    left_out = [known[sha(d)] for _p, d in found if _loading(d, nxc) != first_at]
    found = [(p_, d) for p_, d in found if _loading(d, nxc) == first_at]
    if left_out:
        say('            not accepted: %s (its loading picture is not where the others\' is: build_screen is one offset)'
            % ', '.join(left_out))
    screens = {}
    for _path, data in found:
        tname = known[sha(data)]
        f = nxc.add_target(f, game, data, nxc.kind_of_name(tname.lower()), dict(file=tname, title='La Abadia del Crimen'), TAPE_RESIDUAL)
        at = _loading(data, nxc)                # the tape's loading picture, shown by the loader while it builds
        if at is not None:
            f = nxc.set_field(f, data, 'build_screen', str(at))
            screens[tname] = at
        check(data, tname)
    pack = getattr(a, 'nxc_pack', None)
    if pack:                            # INF1 nxb again, once every menu line is set (build_screen is one): after them,
        from . import nxb               # refused unless it ends within what a loader reads at the menu
        f = nxb.set_inf1(f, game, pack['inf1'])
        for _path, data in found:
            check(data, known[sha(data)])
    check(game, 'the start snapshot')
    dst.write_bytes(f)
    say('            trainers: %s (off unless chosen; each changes only its own byte, checked in every build)' % ', '.join(sorted(got.values())))
    if found:
        first = found[0][1]
        a.nxcr_media = [str(found[0][0])]                    # the recipe names what a player has: the tape
        at = _loading(first, nxc)
        if at is not None and isinstance(getattr(a, 'nxcr_features', None), dict):
            tid = 'target-%d' % nxc.check_key(f, first).target['index']
            a.nxcr_features['loading-screen'] = dict(
                label='Loading screen', binding='base', effect='display', categories=['loading-screens'],
                description='The tape\'s loading picture: its 6,912-byte screen block (byte %d of %s). The loader shows it '
                            'while it builds from the tape (build_screen); the build then starts at the game\'s intro. Mapped '
                            'for export from the player\'s tape; preview only.' % (at, known[sha(first)]),
                source='nexclash/abadia_del_crimen.py: LOADING', verification='Load the tape and compare the picture.',
                mapped={'loading-screen': dict(label='Loading screen', kind='loading-screens', access='preview', file='loading-screen.png',
                                               codec='nxc.spectrum-loading-screen@1',
                                               params=dict(source='first-original', offset=at, sha256={tid: LOADING}), spans=[])})
        say('            also accepts %d tape(s): %s; each gives every build and every trainer\'s build byte for byte (%d bytes in all)'
            % (len(found), ', '.join(known[sha(d)] for _p, d in found), len(f)))
        say('            loading picture shown while building: %s' % (', '.join('%s (byte %d)' % (n, at) for n, at in screens.items())
                                                                         or 'none found'))
    else:
        say('            accepts the start snapshot only: no release tape (TAPES) was given with --tape or found beside the snapshot')
    return str(dst)


# ---- nexclash.py auto -------------------------------------------------------------------------------------------------
PUBLISHER = 'Opera Soft, 1988'
# the builds (auto): Enhanced colours OFF (the play window's two colours, as the original) and ON (painted), each language;
# no Original graphics line (a monochrome game: no colour to clash; owner, 2026-12-08)


# ---- the front end (asm abadia_front.inc): the story scroll, the title screen, the controls page --------------------
# Our own words; the game's own lettering (read from the player's game at run time); the art is ours (art_dir()).
# Our own words, in smooth lettering (Noto Serif, SIL Open Font Licence: the files beside the art, art_dir()/fonts); the
# art is ours (art_dir()). Everything a screen shows is composed here; the code only copies lines and blends masks in.
STORY = {
    'en': ('La Abadía del Crimen',
           ('Italy, 1327. You are Brother William, a Franciscan, and Adso is your young novice.',
            'At a great abbey the abbot fears that one of his monks has committed a crime. Find the truth before '
            'Bernard Gui of the Inquisition arrives.',
            'Obey the Rule. Follow the abbot when he calls you, go to church and to meals at the hours, and sleep in '
            'your cell.',
            'The bar at the foot of the screen is your obsequium. Every fault takes some away. Lose it all and you are '
            'sent from the abbey.',
            'Talk little, watch much. The library is forbidden, and it keeps its secrets at night.')),
    'es': ('La Abadía del Crimen',
           ('Italia, 1327. Eres fray Guillermo, franciscano, y Adso es tu joven novicio.',
            'En una gran abadía el abad teme que uno de sus monjes haya cometido un crimen. Descubre la verdad antes de '
            'que llegue Bernardo Gui, de la Inquisición.',
            'Obedece la Regla. Sigue al abad cuando te llame, ve a la iglesia y al refectorio a su hora, y duerme en tu '
            'celda.',
            'La barra al pie de la pantalla es tu obsequium. Cada falta la reduce. Si se agota, serás expulsado de la '
            'abadía.',
            'Habla poco y observa mucho. La biblioteca está prohibida, y de noche guarda sus secretos.')),
}
FRONT_TEXT = {
    'en': dict(title=('La Abadía', 'del Crimen'), menu=('ENTER    Play', '1    Controls and keys', '2    The story'),
               head='Controls', moves=('Walk', 'Turn left', 'Turn right', 'Move Adso'),
               also=('Arrows and joysticks work too.', 'Space:  drop an object', 'G and H:  pause'),
               bottom='5  Redefine     ENTER  Back', prompts=('Key to walk?', 'Key to turn left?', 'Key to turn right?',
                                                         'Key to move Adso?'), enter='ENTER', space='SPACE'),
    'es': dict(title=('La Abadía', 'del Crimen'), menu=('ENTER    Jugar', '1    Controles y teclas', '2    La historia'),
               head='Controles', moves=('Avanzar', 'Girar a la izquierda', 'Girar a la derecha', 'Mover a Adso'),
               also=('También flechas y joystick.', 'Espacio:  dejar un objeto', 'G y H:  pausa'),
               bottom='5  Redefinir     ENTER  Volver', prompts=('¿Tecla para avanzar?', '¿Tecla para girar a la izquierda?',
                                                             '¿Tecla para girar a la derecha?', '¿Tecla para mover a Adso?'),
               enter='ENTER', space='ESPACIO'),
}
STORY['ru'] = (_RU.STORY[0], tuple(_RU.STORY[1]))     # Russian: the front end's (Noto Serif has every letter)
FRONT_TEXT['ru'] = {k: tuple(v) if isinstance(v, list) else v for k, v in _RU.FRONT.items()}
SMOOTH = dict(text=('NotoSerif-Regular.ttf', 11), head=('NotoSerif-Bold.ttf', 13), title=('NotoSerif-Bold.ttf', 20),
              initial=('NotoSerif-Bold.ttf', 22))
LINE_PITCH = 13                         # lines a line of the story's text
FRONT_SPEED, FRONT_HOLD = 1, 150        # frames a line of scroll (a smooth glide); frames held at the end
PAUSE_PER_LINE = 40                     # frames the glide stops for each line of a paragraph as it comes into view
FRONT_TOPM = 10                         # parchment lines above the story's title
TEXT_X0, TEXT_W = 32, 196               # the story's mask columns (the parchment runs from x 31 to 227)
TEXT_L, TEXT_R = 40, 216                # where its lines may go
MASK_ROW = 64                           # bytes a row of the story's masks: 49 of pixels (2 bits each), then its colour
ITEXT_PAGE, ITEXT_PAGES = 70, 4         # the story's mask rows (128 a page): Russian's 407 take all four; 74 is the
                                        # pack's reader (SD_PAGE), whose path area must be in its 16K bank's first 8K
CMASK_PAGE = 76                         # the controls page's masks: 28 key names, the last line's five
MISC_CTRL_PAL = 0x1000                  # the controls page's palette in MISC_PAGE
# the fixed colours (every palette's 0-15; the art's from ART_FIRST): 0 black; 1-3 ink over the parchment, a third, two
# thirds, all of it; 4-6 red over the parchment; 7-9 gold over the initial's red
C_INK, C_RED, C_GOLD = 1, 4, 7
ART_FIRST = 16                          # the art's colours from here (240 at most)
INK_RGB, RED_RGB, GOLD_RGB, LIGHT_RGB, SHADOW_RGB = (72, 36, 0), (182, 0, 0), (255, 218, 72), (255, 236, 182), (16, 12, 8)


_NO_RAQM = []                           # warned once


def _ttf(kind):
    from PIL import ImageFont, features
    if not features.check('raqm') and not _NO_RAQM:  # the record's text pages are laid out with Raqm
        _NO_RAQM.append(1)
        print('WARNING abadia_del_crimen: Pillow has no Raqm text layout here: the text pages get words a pixel apart and '
              'every sprite build another MD5 than recorded. Windows: a fribidi-0.dll folder on PATH.', flush=True)
    name, size = SMOOTH[kind]
    d = art_dir()
    for p in ((os.path.join(d, 'fonts', name) if d else ''), os.path.join('/usr/share/fonts/noto', name)):
        if p and os.path.isfile(p):
            return ImageFont.truetype(p, size)
    raise FileNotFoundError('the front end\'s font %s: not beside the art (art_dir()/fonts) nor installed' % name)


def _snap9(c):
    return tuple(round(round(v * 7 / 255) * 255 / 7) for v in c)


def _blend(bg, fg, k):
    return _snap9(tuple(bg[i] + (fg[i] - bg[i]) * k for i in range(3)))


def art_dir():
    """The fitted art (probes/enh/ab_art_fit.py's output: title.png, scroll_top / _body / _bottom.png, initial.png,
    ornament.png, and fonts/ with the front end's lettering): the record's staged inputs, the maintainers' reference
    repo (reference/abadia_del_crimen/art), or $NXC_ABADIA_ART; None: plain stand-ins (art_stand_ins)."""
    from .common import reference_dir
    for p in (os.path.join(os.environ.get('NEXCLASH_INPUT_ROOT') or '', 'assets', 'art'),
              os.path.join(reference_dir(), 'abadia_del_crimen', 'art'), os.environ.get('NXC_ABADIA_ART') or ''):
        if p and os.path.isfile(os.path.join(p, 'title.png')):
            return p
    return None


def load_art(folder=None):
    """-> dict of RGB pictures (Pillow): title (256 x 192), top, body (256 x 64, tiles vertically), bottom (the rollers),
    initial (32 x 32), ornament (160 x 12) with orn_mask (its transparent pixels 0); and scroll_pal (the scroll's colours,
    9-bit RGB) and rows (its lines as the scroll's palette numbers, ART_FIRST on), T, B. Without a folder: stand-ins."""
    from PIL import Image
    if folder is None:
        return art_stand_ins()
    ld = lambda n: Image.open(os.path.join(folder, n + '.png'))
    t = ld('title')
    if t.size != (256, 192):
        raise ValueError('the title is %s, not 256 x 192' % (t.size,))
    top, body, bot, ini, orn = (ld(n) for n in ('scroll_top', 'scroll_body', 'scroll_bottom', 'initial', 'ornament'))
    if body.size != (256, 64) or top.width != 256 or bot.width != 256 or ini.size != (32, 32) or orn.size != (160, 12):
        raise ValueError('the scroll\'s pieces are not 256 wide, its band 64 lines, the initial 32 x 32, the ornament 160 x 12')
    if top.height + bot.height > 96:
        raise ValueError('the rollers take %d lines: 96 at most' % (top.height + bot.height))
    p = top.getpalette()[:3 * 239]
    spal = [tuple(p[3 * k:3 * k + 3]) for k in range(239)]
    if [tuple(orn.getpalette()[3 * k:3 * k + 3]) for k in range(1, 240)] != spal:
        raise ValueError('the ornament\'s palette is not the scroll\'s (index 0 its transparent colour, then the scroll\'s)')
    shift = lambda im: bytes(ART_FIRST + v for v in im.tobytes())
    return dict(title=t.convert('RGB'), top=top.convert('RGB'), body=body.convert('RGB'), bottom=bot.convert('RGB'),
                initial=ini.convert('RGB'), ornament=orn.convert('RGB'), orn_mask=bytes(orn.tobytes()),
                initial_idx=shift(ini), ornament_idx=bytes(0 if v == 0 else ART_FIRST + v - 1 for v in orn.tobytes()),
                rows=shift(top) + shift(body) + shift(bot), T=top.height, B=bot.height, scroll_pal=spal)


def art_stand_ins():
    """Plain stand-ins for the art: the front end works without it."""
    from PIL import Image
    T, B = 24, 24
    par, wood = (226, 204, 150), (110, 70, 30)
    band = Image.new('RGB', (256, 64))
    band.paste(par, (31, 0, 228, 64))
    top, bot = Image.new('RGB', (256, T), wood), Image.new('RGB', (256, B), wood)
    title = Image.new('RGB', (256, 192), (10, 10, 40))
    ini = Image.new('RGB', (32, 32), (140, 20, 20))
    orn = Image.new('RGB', (160, 12), par)
    spal = [_snap9(c) for c in ((0, 0, 0), par, wood, (140, 20, 20))]
    idx = {c: ART_FIRST + i for i, c in enumerate(spal)}
    rowsof = lambda im: bytes(idx[_snap9(c)] for c in im.getdata())
    return dict(title=title, top=top, body=band, bottom=bot, initial=ini, ornament=orn, orn_mask=bytes(1920),
                initial_idx=rowsof(ini), ornament_idx=bytes(1920), rows=rowsof(top) + rowsof(band) + rowsof(bot),
                T=T, B=B, scroll_pal=spal)


def _parchment_rgb(art):
    """The parchment's mean colour (the band's middle) and the initial's red (its centre): what the masks blend over."""
    b = art['body']
    px = [b.getpixel((x, y)) for y in range(0, 64, 4) for x in range(48, 208, 4)]
    par = tuple(sum(c[i] for c in px) // len(px) for i in range(3))
    q = [art['initial'].getpixel((x, y)) for y in range(10, 22) for x in range(10, 22)]
    red = tuple(sum(c[i] for c in q) // len(q) for i in range(3))
    return par, red


def fixed_colours(art):
    """The palettes' 16 fixed colours: black, then ink and red over the parchment and gold over the initial, 3 steps each."""
    par, red = _parchment_rgb(art)
    cs = [(0, 0, 0)]
    for fg, bg in ((INK_RGB, par), (RED_RGB, par), (GOLD_RGB, red)):
        cs += [_blend(bg, fg, k / 3) for k in (1, 2, 3)]
    return cs + [(0, 0, 0)] * (ART_FIRST - len(cs))


def _pal_bytes(fixed, colours):
    cs = list(fixed) + list(colours)
    cs += [(0, 0, 0)] * (256 - len(cs))
    out = b''
    for c in cs[:256]:
        r, g, b = (round(v * 7 / 255) for v in c)
        out += bytes(((r << 5) | (g << 2) | (b >> 1), b & 1))
    return out


def _quant(im, fixed):
    """An RGB picture -> (its 49,152 colour numbers from ART_FIRST, its 240 colours), the 9-bit grid."""
    from PIL import Image
    q = im.quantize(colors=240, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    p = q.getpalette()[:720]
    pal = [_snap9(tuple(p[3 * k:3 * k + 3])) for k in range(240)]
    return bytes(ART_FIRST + v for v in q.tobytes()), pal


def smooth_mask(text, kind):
    """text in the front end's lettering -> (width, height, rows of coverage 0-3), its ink from row 0."""
    from PIL import Image, ImageDraw
    f = _ttf(kind)
    asc, desc = f.getmetrics()
    w = max(1, int(-(-f.getlength(text) // 1)) + 1)
    im = Image.new('L', (w, asc + desc))
    ImageDraw.Draw(im).text((0, 0), text, font=f, fill=255)
    top = f.getbbox('ÁÉÍÓÚÑÀ')[1]
    px = im.load()
    rows = [bytes(round(px[x, y] / 255 * 3) for x in range(w)) for y in range(top, asc + desc)]
    while rows and not any(rows[-1]):
        rows.pop()
    return w, len(rows), rows


def _draw_aa(im, xy, text, kind, colour, shadow=None):
    """Smooth text onto an RGB picture: the true blend (the picture is quantized after)."""
    from PIL import Image, ImageDraw
    f = _ttf(kind)
    for dx, col in (((1, shadow),) if shadow else ()) + ((0, colour),):
        m = Image.new('L', im.size)
        top = f.getbbox('ÁÉÍÓÚÑÀ')[1]
        ImageDraw.Draw(m).text((xy[0] + dx, xy[1] + dx - top), text, font=f, fill=255)
        im.paste(Image.new('RGB', im.size, col), (0, 0), m)


def _wrap_px(text, kind, width, first=None, first_n=0):
    """Words into lines no wider than width pixels (the first first_n lines no wider than first)."""
    f = _ttf(kind)
    lines, cur = [], ''
    for w in text.split():
        t = (cur + ' ' + w).strip()
        lim = first if first is not None and len(lines) < first_n else width
        if f.getlength(t) <= lim or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def title_screen(lang, art):
    """The title screen, composed: the art, the title in gold with a shadow, the choices. -> (colour numbers, colours)."""
    from PIL import ImageDraw
    ft = FRONT_TEXT[lang]
    im = art['title'].copy()
    f = _ttf('title')
    for i, t in enumerate(ft['title']):
        _draw_aa(im, ((256 - f.getlength(t)) // 2, 6 + 26 * i), t, 'title', GOLD_RGB, SHADOW_RGB)
    for i, t in enumerate(ft['menu']):
        _draw_aa(im, (40, 134 + 16 * i), t, 'text', LIGHT_RGB, SHADOW_RGB)
    return _quant(im, None)


def ctrl_screen(lang, art):
    """The controls page, composed: the rollers, the parchment, its heading, the moves, the other controls (the keys'
    names and its last line are masks, drawn over it). -> (colour numbers, colours, (y, x) of each key's name, last
    line's y)."""
    from PIL import Image
    ft = FRONT_TEXT[lang]
    T, B = art['T'], art['B']
    im = Image.new('RGB', (256, 192))
    for y in range(T, 192 - B, 64):
        im.paste(art['body'], (0, y))
    im.paste(art['top'], (0, 0))
    im.paste(art['bottom'], (0, 192 - B))
    fh = _ttf('head')
    _draw_aa(im, ((256 - fh.getlength(ft['head'])) // 2, T + 2), ft['head'], 'head', RED_RGB)
    keys = []
    for i, m in enumerate(ft['moves']):
        y = T + 17 + 13 * i
        _draw_aa(im, (TEXT_L, y), m, 'text', INK_RGB)
        keys.append((y, 176))
    f = _ttf('text')
    for i, t in enumerate(ft['also']):
        if TEXT_L + f.getlength(t) > TEXT_R:
            raise ValueError('a line of the controls page is off the parchment: %r' % t)
    for i, t in enumerate(ft['also']):
        _draw_aa(im, (TEXT_L, T + 70 + 11 * i), t, 'text', INK_RGB)
    last_y = 192 - B - 14
    if T + 70 + 11 * len(ft['also']) > last_y - 1:
        raise ValueError('the controls page\'s lines run into its last line')
    idx, pal = _quant(im, None)
    return idx, pal, keys, last_y


def _pack_mask(w, h, rows, x=0):
    """A mask record: bytes a row, rows, x, then 2 bits a pixel, 4 a byte, the first in the top bits."""
    wb = (w + 3) // 4
    out = bytearray((wb, h, x))
    for r in rows:
        r = r.ljust(4 * wb, b'\x00')
        out += bytes(r[4 * i] << 6 | r[4 * i + 1] << 4 | r[4 * i + 2] << 2 | r[4 * i + 3] for i in range(wb))
    return bytes(out)


LETTER_NAMES = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'    # then ENTER, SPACE: the names a redefined key can have (asm f_names)


def ctrl_masks(lang):
    """The controls page's masks page: a directory (33 words: the 26 letters, ENTER, SPACE, the last line, the four
    prompts) and the records."""
    ft = FRONT_TEXT[lang]
    recs = [smooth_mask(c, 'text') for c in LETTER_NAMES] + [smooth_mask(ft['enter'], 'text'), smooth_mask(ft['space'], 'text')]
    packed = [_pack_mask(*r) for r in recs]
    f = _ttf('text')
    for t in (ft['bottom'],) + tuple(ft['prompts']):
        w, h, rows = smooth_mask(t, 'text')
        if w > TEXT_R - TEXT_L:
            raise ValueError('the controls page\'s last line is too wide: %r' % t)
        packed.append(_pack_mask(w, h, rows, (256 - w) // 2))
    page = bytearray(0x2000)
    at = 2 * len(packed)
    for i, r in enumerate(packed):
        page[2 * i:2 * i + 2] = zt.w16(BX + at)
        page[at:at + len(r)] = r
        at += len(r)
    if at > 0x2000:
        raise ValueError('the controls page\'s masks take %d bytes' % at)
    return bytes(page)


def story_layout(lang, art):
    """The story on the parchment: -> dict(rows: H rows of coverage (TEXT_W each, 0-3) and colour (0 none, C_INK,
    C_RED), H, overlays [(row, kind 0 initial / 1 ornament, x)], initial picture (32 x 32 numbers, its letter in gold),
    pauses [(scroll step, frames)]). Every line stays inside the parchment: x TEXT_L-TEXT_R, rows 0-H."""
    title, paras = STORY[lang]
    T = art['T']
    rows = []
    colours = []

    def put(y, x, w, h, cov, colour):
        while len(rows) < y + h:
            rows.append(bytearray(TEXT_W))
            colours.append(0)
        if x < TEXT_L or x + w > TEXT_R + 1:
            raise ValueError('a story line falls off the parchment (x %d to %d)' % (x, x + w))
        for r in range(h):
            for i, v in enumerate(cov[r]):
                if v:
                    rows[y + r][x - TEXT_X0 + i] = max(rows[y + r][x - TEXT_X0 + i], v)
            if colours[y + r] not in (0, colour):
                raise ValueError('two colours on one row of the story')
            colours[y + r] = colour
    y = FRONT_TOPM
    w, h, cov = smooth_mask(title, 'head')
    put(y, (256 - w) // 2, w, h, cov, C_RED)
    y += h + 4
    overlays = [(y, 1, 48)]
    y += 12 + 8
    pauses = []
    initial = None
    for k, para in enumerate(paras):
        first_y = y
        if k == 0:
            letter, rest = para[0], para[1:]
            lines = _wrap_px(rest, 'text', TEXT_R - TEXT_L, TEXT_R - TEXT_L - 40, 3)
            overlays.append((y - 2, 0, TEXT_L))
            initial = letter
        else:
            lines = _wrap_px(para, 'text', TEXT_R - TEXT_L)
        for i, line in enumerate(lines):
            w, h, cov = smooth_mask(line, 'text')
            put(y, TEXT_L + (40 if k == 0 and i < 3 else 0), w, h, cov, C_INK)
            y += LINE_PITCH
        while len(rows) < y:
            rows.append(bytearray(TEXT_W))
            colours.append(0)
        pauses.append((max(0, T + y - 184), PAUSE_PER_LINE * len(lines)))
        y += 8
    overlays.append((y, 1, 48))
    y += 12 + 10
    while len(rows) < y:
        rows.append(bytearray(TEXT_W))
        colours.append(0)
    merged = {}
    for step, frames in pauses:
        merged[step] = merged.get(step, 0) + frames
    # the initial: its frame with the letter in gold over it (the fixed colours 7-9)
    from PIL import Image, ImageDraw
    f = _ttf('initial')
    ini = bytearray(art['initial_idx'])
    m = Image.new('L', (32, 32))
    asc, desc = f.getmetrics()
    bb = f.getbbox(initial)
    ImageDraw.Draw(m).text(((32 - (bb[2] - bb[0])) // 2 - bb[0], (32 - (bb[3] - bb[1])) // 2 - bb[1]), initial, font=f, fill=255)
    for i, v in enumerate(m.tobytes()):
        lv = round(v / 255 * 3)
        if lv:
            ini[i] = C_GOLD + lv - 1
    return dict(rows=rows, colours=colours, H=y, overlays=overlays, initial=bytes(ini),
                pauses=sorted(merged.items()))


def front_data(lang, art, code):
    """The front end's page: its code at 0, its data at FRONT_DATA (asm abadia_front.inc's layout)."""
    page = bytearray(0x2000)
    if len(code) > 0x1000:
        raise ValueError('the front end\'s code is %d bytes: 4,096 at most' % len(code))
    page[:len(code)] = code
    T, B = art['T'], art['B']
    st = story_layout(lang, art)
    H = st['H']
    if H > 128 * ITEXT_PAGES:
        raise ValueError('the story takes %d lines: %d at most' % (H, 128 * ITEXT_PAGES))
    end = max(0, T + H + B + 8 - 192)
    _i, _p, keys, last_y = ctrl_screen(lang, art)
    head = bytearray(128)
    head[0], head[1] = T, B
    head[2:4], head[4:6] = zt.w16(H), zt.w16(end)
    head[6], head[7:9], head[9] = FRONT_SPEED, zt.w16(FRONT_HOLD), len(st['overlays'])
    data = bytearray(head)
    pauses = b''.join(zt.w16(min(s, end)) + zt.w16(f) for s, f in st['pauses'] if s <= end) + b'\xFF\xFF'
    data[16:18] = zt.w16(0x1000 + len(data))
    data += pauses
    data[18:20] = zt.w16(0x1000 + len(data))
    for row, kind, x in st['overlays']:
        data += zt.w16(row) + bytes((kind, x))
    for i, (y, x) in enumerate(keys):
        data[30 + 2 * i], data[31 + 2 * i] = y, x
    data[40] = last_y
    if 0x1000 + len(data) > 0x2000:
        raise ValueError('the front end\'s data is %d bytes' % len(data))
    page[0x1000:0x1000 + len(data)] = data
    return bytes(page)


def pack_screens(screens):
    """[48K Layer 2 screen] -> {page: bytes} of SCREEN_PAGES: the directory (screen x 6 entries: page, address at slot 6)
    at SCREEN_PAGE's start, then each Layer 2 page's zx0 stream, none across a page. Each is unpacked again here."""
    from . import nxc
    pages = {pg: bytearray(0x2000) for pg in SCREEN_PAGES}
    k, at = 0, 18 * len(screens)
    for s_, scr in enumerate(screens):
        for i in range(6):
            raw = bytes(scr[i * 0x2000:(i + 1) * 0x2000])
            z = _zx0_cached(raw)
            if nxc.unzx0(z, 0x2000) != raw:
                raise ValueError('screen %d page %d: zx0 does not give it back' % (s_, i))
            if at + len(z) > 0x2000:
                k, at = k + 1, 0
                if k >= len(SCREEN_PAGES):
                    raise ValueError('the front end\'s screens need more than %d pages' % len(SCREEN_PAGES))
            pg = SCREEN_PAGES[k]
            pages[pg][at:at + len(z)] = z
            pages[SCREEN_PAGE][18 * s_ + 3 * i:18 * s_ + 3 * i + 3] = bytes((pg, (BX + at) & 0xFF, (BX + at) >> 8))
            at += len(z)
    return {pg: bytes(v) for pg, v in pages.items()}


def front_screen(patch, n):
    """The front end's screen n (0 the title, 1 the controls page) as f_screen unpacks it from the build's pages."""
    from . import nxc
    page = lambda pg: patch.extra_banks[pg // 2][(pg & 1) * 0x2000:(pg & 1) * 0x2000 + 0x2000]
    d, out = page(SCREEN_PAGE), b''
    ents = [(d[k], _w(d, k + 1)) for k in range(0, 36, 3)]
    for i in range(6):
        pg, a = ents[6 * n + i]
        if pg not in SCREEN_PAGES or not BX <= a < TOP:
            raise ValueError('screen %d page %d: no stream' % (n, i))
        # dzx0 stops at the stream's end mark; unzx0 wants the stream exactly: it ends before the next one on its
        # page, or, the page's last, at its last bytes before the padding
        src = page(pg)[a - BX:min([b for p, b in ents if p == pg and b > a] + [TOP]) - BX]
        nz = len(src.rstrip(b'\0'))
        for ln in range(nz, len(src) + 1):
            try:
                out += nxc.unzx0(src[:ln], 0x2000)
                break
            except nxc.Wrong:
                continue
        else:
            raise ValueError('screen %d page %d: the stream is damaged' % (n, i))
    return out


def front_banks(lang, art):
    """-> {16K bank: bytes}: the title and the controls page, composed and packed (SCREEN_PAGES 58-60: pack_screens);
    the scroll's lines (64-68); the palettes, the initial and the ornament (69); the story's masks (70-73); the
    controls page's masks (76). 74 is the pack's reader, 78 and 79 its buffers. A rebuild from a recipe's export
    (IMPORTED) takes the pictures, the palettes, the scroll, the initial and the ornament as read back."""
    fixed = fixed_colours(art)
    tidx, tpal = title_screen(lang, art)
    cidx, cpal, _k, _y = ctrl_screen(lang, art)
    st = story_layout(lang, art)
    rows = IMPORTED.get('scroll') or art['rows'].ljust(5 * 0x2000, bytes([ART_FIRST]))
    got = lambda k, v: IMPORTED.get(k) or v     # a rebuild from a recipe's export: its pictures and colours
    misc = bytearray(0x2000)
    misc[0:0x200] = got('title-palette-' + lang, _pal_bytes(fixed, tpal))
    misc[0x200:0x400] = got('scroll-palette', _pal_bytes(fixed, art['scroll_pal']))
    misc[0x400:0x800] = got('initial-' + lang, st['initial'])
    misc[0x800:0x800 + 1920] = got('ornament', art['ornament_idx'])
    misc[MISC_CTRL_PAL:MISC_CTRL_PAL + 0x200] = got('controls-palette-' + lang, _pal_bytes(fixed, cpal))
    tidx, cidx = got('title-' + lang, tidx), got('controls-' + lang, cidx)
    itext = bytearray(0x2000 * ITEXT_PAGES)
    for r, (cov, col) in enumerate(zip(st['rows'], st['colours'])):
        if col:
            at = r * MASK_ROW
            for i in range(TEXT_W // 4):
                itext[at + i] = cov[4 * i] << 6 | cov[4 * i + 1] << 4 | cov[4 * i + 2] << 2 | cov[4 * i + 3]
            itext[at + 49] = col
    pages = pack_screens((tidx, cidx))
    pages.update({ROWS_PAGE + i: rows[i * 0x2000:(i + 1) * 0x2000] for i in range(5)})
    pages[MISC_PAGE] = bytes(misc)
    pages.update({ITEXT_PAGE + i: bytes(itext[i * 0x2000:(i + 1) * 0x2000]) for i in range(ITEXT_PAGES)})
    pages[CMASK_PAGE] = ctrl_masks(lang)
    return {b: pages.get(2 * b, bytes(0x2000)) + pages.get(2 * b + 1, bytes(0x2000)) for b in sorted({pg // 2 for pg in pages})}


# ---- the front end's models (what its code shows), for front_cases
def _w(page, at):
    return page[at] | page[at + 1] << 8


def _rows_of(idx):
    return [bytes(idx[256 * y:256 * y + 256]) for y in range(192)]


def front_mask(rows, rec_page, rec_at, y, x, colour):
    """f_mblit in Python: the mask record at rec_at (its address at slot 6) blended over rows at y, x."""
    o = rec_at - BX
    wb, h, rx = rec_page[o], rec_page[o + 1], rec_page[o + 2]
    for r in range(h):
        for i in range(wb):
            b = rec_page[o + 3 + r * wb + i]
            for k in range(4):
                lv = b >> (6 - 2 * k) & 3
                if lv:
                    rows[y + r][(x + 4 * i + k) & 255] = colour + lv - 1


def front_title_model(patch):
    return _rows_of(front_screen(patch, 0))


def front_ctrl_model(patch, keytab, last=0):
    """f_page and the last line: last 0 the page's own (5 redefine, ENTER back), 1-4 that move's prompt."""
    fp = patch.extra_banks[FRONT_BANK][:0x2000]
    rows = [bytearray(r) for r in _rows_of(front_screen(patch, 1))]
    mp = patch.extra_banks[CMASK_PAGE // 2][:0x2000]
    d = lambda i: mp[2 * i] | mp[2 * i + 1] << 8
    for m in range(4):
        e = keytab[(0x45, 0x25, 0x24, 0x47)[m]]
        k = '?ZXCVASDFGQWERT1234509876POIUYeLKJHs?MNB'[(e & 7) * 5 + (e >> 3 & 7)]
        i = 26 if k == 'e' else 27 if k == 's' else LETTER_NAMES.index(k)
        y, x = fp[0x1000 + 30 + 2 * m], fp[0x1000 + 31 + 2 * m]
        front_mask(rows, mp, d(i), y, x, C_INK)
    at = d(28 + last)
    front_mask(rows, mp, at, fp[0x1000 + 40], mp[at - BX + 2], C_RED)
    return [bytes(r) for r in rows]


def front_intro_lines(patch, n):
    """The intro's first n picture lines as f_iline draws them: the rollers', the parchment's (the band, the overlays,
    the text's masks), then black."""
    fp = patch.extra_banks[FRONT_BANK][:0x2000]
    art = patch.art
    T, B, H = fp[0x1000], fp[0x1001], fp[0x1002] | fp[0x1003] << 8
    novl = fp[0x1009]
    oat = (fp[0x1012] | fp[0x1013] << 8) - 0x1000 + 0x1000
    ovl = [(fp[oat + 4 * i] | fp[oat + 4 * i + 1] << 8, fp[oat + 4 * i + 2], fp[oat + 4 * i + 3]) for i in range(novl)]
    misc = patch.extra_banks[MISC_PAGE // 2][(MISC_PAGE & 1) * 0x2000:(MISC_PAGE & 1) * 0x2000 + 0x2000]
    it = b''.join(patch.extra_banks[ITEXT_PAGE // 2 + i] for i in range(ITEXT_PAGES // 2))
    out = []
    for k in range(n):
        if k < T:
            out.append(bytes(art['rows'][256 * k:256 * k + 256]))
            continue
        r = k - T
        if r >= H:
            b = r - H
            out.append(bytes(art['rows'][256 * (T + 64 + b):256 * (T + 64 + b) + 256]) if b < B else bytes(256))
            continue
        src = T + (r & 63)
        row = bytearray(art['rows'][256 * src:256 * src + 256])
        for orow, kind, x in ovl:
            if kind == 0 and orow <= r < orow + 32:
                row[x:x + 32] = misc[0x400 + 32 * (r - orow):0x400 + 32 * (r - orow) + 32]
            elif kind == 1 and orow <= r < orow + 12:
                for i in range(160):
                    v = misc[0x800 + 160 * (r - orow) + i]
                    if v:
                        row[(x + i) & 255] = v
        col = it[r * MASK_ROW + 49]
        if col:
            for i in range(49):
                b = it[r * MASK_ROW + i]
                for q in range(4):
                    lv = b >> (6 - 2 * q) & 3
                    if lv:
                        row[TEXT_X0 + 4 * i + q] = col + lv - 1
        out.append(bytes(row))
    return out


def front_cases(patch, x):
    """The front end at the game's first update (x: a state verify collected at its end, 8796), run through the hook
    with the keyboard as each case presses it, by frames from its first key read; the screens it shows at chosen
    frames against front_title_model / front_ctrl_model / front_intro_lines. Against the same hook with no front end
    (v_start 0): the same registers and R, the same RAM but the keys a redefine writes, the MMU and the clock back,
    and Layer 2 as the game shows it (game_l2). Three broken builds (no front end; the game's Layer 2 never put back;
    a redefine that writes half the table) must be caught. -> Counter"""
    import copy
    c = Counter()
    _, regs, mem, code, data = x
    pm = _patched(mem, patch)
    page = bytes(patch.extra_banks[FRONT_BANK][:0x2000])
    st0 = _state(patch, code, data, 3)
    want, v0, m0, _t = run_hook(patch, st0, pm, regs, MEET[UPDATE_EXIT])

    def run(q, script, captures):
        st = _state(q, code, data, 3)
        st.code[q.syms['v_start'] - 0x2000] = 1
        v = View(pm, q, st)
        shots = {}
        t0 = []

        def kb(hi):
            now = v.model.now()
            if not t0:
                t0.append(now)
            f = (now - t0[0]) / FRAME_T
            for name, at in captures:
                if name not in shots and f >= at:
                    l2 = [bytes(st.fpage(2 * INTRO_BANK + r // 32)[256 * (r % 32):256 * (r % 32) + 256]) for r in range(192)]
                    shots[name] = (l2, v.model.nr.get(0x17, 0))
            val = 0xFF
            for a, b, keys in script:
                if a <= f < b:
                    for key in keys:
                        row, bit = KEY_AT[key]
                        if not hi >> row & 1:
                            val &= ~(1 << bit) & 0xFF
            return val
        got, v, m, _t = run_hook(q, st, pm, regs, MEET[UPDATE_EXIT], limit=400000000, view=v, keyboard=kb)
        return got, v, m, shots

    def same(name, got, v, m, keys_written=()):
        if _regs_differ(want, got):
            c[name + ': registers or R differ from the hook with no front end!'] += 1
        allowed = {KEYTAB + k for k in keys_written}
        diff = [a for a in range(BANK, 0x10000) if v.mem[a] != v0.mem[a] and a not in allowed and not want[12] - DEAD <= a < want[12]]
        if diff:
            c[name + ': RAM differs! %s' % [hex(a) for a in diff[:4]]] += 1
        game = {0x12: SC_PAGE // 2, 0x13: SC_PAGE // 2, 0x14: TRANSP, 0x15: 0, 0x16: 0, 0x17: 0, 0x43: 0, 0x68: 0}
        if any(m.nr.get(r) != val for r, val in game.items()) or getattr(m, 'l2port', None) != 2:
            c[name + ': Layer 2 not as the game shows it!'] += 1
        if any(m.nr.get(r) != m0.nr.get(r) for r in (0x07, 0x50, 0x51, 0x52, 0x53, 0x54, 0x55, 0x56, 0x57)):
            c[name + ': the MMU or the clock not put back!'] += 1

    keytab0 = bytes(pm[KEYTAB:KEYTAB + 0x50])
    # 0. the story stays on the parchment: every pixel of its text, ornaments and initial inside the parchment's lines
    #    (between the rollers) and columns (x 31-227); and the scroll ends with the bottom roller on the screen
    T, B, H, end = page[0x1000], page[0x1001], _w(page, 0x1002), _w(page, 0x1004)
    lines = front_intro_lines(patch, T + H + B)
    plain = [bytes(patch.art['rows'][256 * (T + (r & 63)):256 * (T + (r & 63)) + 256]) for r in range(H)]
    off = [(T + r, x) for r in range(H) for x in range(256) if lines[T + r][x] != plain[r][x] and not 31 <= x <= 227]
    off += [(n, x) for n in list(range(T)) + list(range(T + H, T + H + B))
            for x in range(256) if lines[n][x] != patch.art['rows'][256 * (n if n < T else n - H + 64):][:256][x]]
    if off:
        c['front end: the story off the parchment at %s!' % off[:4]] += 1
    if T + H + B - end > 192 or T + H + B - end < 192 - 16:
        c['front end: the scroll does not end with its bottom roller at the screen\'s foot!'] += 1
    c['front end: story lines kept on the parchment: %d' % H] += 1
    # 1. the intro skipped in its hold, the title, ENTER
    got, v, m, shots = run(patch, [(5, 7, ['SPACE']), (16, 18, ['ENTER'])], [('title', 13)])
    if 'title' not in shots or shots['title'][0] != front_title_model(patch):
        c['front end: the title screen not as the model!'] += 1
    same('front end, skip and play', got, v, m)
    c['front end: skip and play: cases'] += 1
    # 2. the controls page, Redefine keys Q O P M, back, play
    script = [(5, 7, ['SPACE']), (12, 14, ['1']), (20, 22, ['5']), (28, 30, ['Q']), (36, 38, ['O']), (44, 46, ['P']),
              (52, 54, ['M']), (60, 62, ['ENTER']), (68, 70, ['ENTER'])]
    got, v, m, shots = run(patch, script, [('controls', 18), ('prompt', 25), ('redefined', 58)])
    want_tab = {0x00: 0x02, K_FWD: 0x02, 0x08: 0x0D, K_LEFT: 0x0D, 0x01: 0x05, K_RIGHT: 0x05, 0x02: 0x17, K_ADSO: 0x17}
    tab = {k: v.mem[KEYTAB + k] for k in want_tab}
    if tab != want_tab:
        c['front end: redefine wrote %s, not %s!' % ({hex(k): hex(x) for k, x in tab.items()}, {hex(k): hex(x) for k, x in want_tab.items()})] += 1
    kt = bytearray(keytab0)
    if shots.get('controls', (None,))[0] != front_ctrl_model(patch, kt):
        c['front end: the controls page not as the model!'] += 1
    if shots.get('prompt', (None,))[0] != front_ctrl_model(patch, kt, 1):
        c['front end: the first prompt not as the model!'] += 1
    for k, val in want_tab.items():
        kt[k] = val
    if shots.get('redefined', (None,))[0] != front_ctrl_model(patch, kt):
        c['front end: the page after Redefine keys not as the model!'] += 1
    same('front end, redefine', got, v, m, want_tab)
    c['front end: controls, redefine, back, play: cases'] += 1
    # 3. the intro scrolling (its hold, then some lines), skipped, play
    got, v, m, shots = run(patch, [(FRONT_HOLD + 40, FRONT_HOLD + 42, ['SPACE']), (FRONT_HOLD + 50, FRONT_HOLD + 52, ['ENTER'])],
                           [('intro', FRONT_HOLD + 38)])
    if 'intro' in shots:
        l2, k = shots['intro']
        lines = front_intro_lines(patch, 192 + k)
        exp = [None] * 192
        for n, ln in enumerate(lines):
            exp[n % 192] = ln
        if l2 != exp or not k:
            c['front end: the intro not as the model (%d lines scrolled)!' % k] += 1
        c['front end: intro lines compared: %d' % (192 + k)] += 1
    else:
        c['front end: the intro never shown!'] += 1
    same('front end, intro', got, v, m)
    c['front end: intro, skip, play: cases'] += 1
    # the broken builds
    def broken(label, n, where):
        b = copy.deepcopy(patch)
        a = b.syms[label] - (0x2000 if where == 'code' else 0)
        if where == 'code':
            b.ram[a:a + n] = bytes(n)
            b.extra_banks = dict(b.extra_banks)
            b.extra_banks[CODE_PAGE // 2] = bytes(b.ram) + bytes(b.page)
        else:
            fb = bytearray(b.extra_banks[FRONT_BANK])
            fb[a:a + n] = bytes(n)
            b.extra_banks = dict(b.extra_banks)
            b.extra_banks[FRONT_BANK] = bytes(fb)
        return b
    got, v, m, shots = run(broken('neg_start', 3, 'code'), [(5, 7, ['SPACE']), (16, 18, ['ENTER'])], [('title', 13)])
    c['front end: a hook that never runs it caught' if 'title' not in shots else 'front end: a hook that never runs it MISSED!'] += 1
    got, v, m, shots = run(broken('neg_fl2', 3, 'front'), [(5, 7, ['SPACE']), (16, 18, ['ENTER'])], [])
    c['front end: the game\'s Layer 2 never put back caught' if m.nr.get(0x12) != SC_PAGE // 2 or m.nr.get(0x43) != 0
      else 'front end: the game\'s Layer 2 never put back MISSED!'] += 1
    got, v, m, shots = run(broken('neg_fredef', 1, 'front'), script, [])
    c['front end: a half-written redefine caught' if any(v.mem[KEYTAB + k] != val for k, val in want_tab.items())
      else 'front end: a half-written redefine MISSED!'] += 1
    return c



def paint_dir():
    """The painted figures and tiles (the paint kit's fixed folder): the record's staged inputs, the maintainers'
    reference repo (reference/abadia_del_crimen/paint), or $NXC_ABADIA_PAINT; None: no Enhanced colours build."""
    from .common import reference_dir
    for p in (os.path.join(os.environ.get('NEXCLASH_INPUT_ROOT') or '', 'assets', 'paint'),
              os.path.join(reference_dir(), 'abadia_del_crimen', 'paint'), os.environ.get('NXC_ABADIA_PAINT') or ''):
        if p and os.path.isdir(p):
            return p
    return None


# ---- whole-room pictures (2026-12-10, owner: "flips or scrolls, the flattening and painting the rooms/levels as a
# complete item and not piece by piece"): each room is one painted picture, shown when the game draws the room; the
# copies put it back under each copied row and the figures over it (asm pic_get, pic_show, col_rect)


def rooms_dir():
    """The whole-room pictures (room_NNN.png, 256 x 160): the record's staged inputs, the maintainers' reference repo
    (reference/abadia_del_crimen/rooms), or $NXC_ABADIA_ROOMS; None: the tiles' own colours (the earlier build)."""
    from .common import reference_dir
    for p in (os.path.join(os.environ.get('NEXCLASH_INPUT_ROOT') or '', 'assets', 'rooms'),
              os.path.join(reference_dir(), 'abadia_del_crimen', 'rooms'), os.environ.get('NXC_ABADIA_ROOMS') or ''):
        if p and os.path.isdir(p):
            return p
    return None


# ---- the painted panel (2026-12-10, owner: "the hud is still the original speccy hud not the updated one"; variant B,
# ice and gold). The design: the painted panel is Layer 2's
# lines 160-191 and only the bytes the game draws are repainted, each pixel from two colours (a clear bit's, a set
# bit's); here at the writers' row step (the 8 CALL 7657 after each row), so the panel costs nothing between changes
HUD_PAGE, HUD_L2, HUD_TOP, HUD_LINES = 91, SC_PAGE + 5, 160, 32    # asm: the panel's page; Layer 2's lines 160-191
HUD_ROWS = 0x0200                       # asm: in HUD_PAGE, 32 x (count, address of the first record); then the records
HUD_DOWN = S('local.panel.down')        # the game's next screen line (0x7657), where PANEL_ROWS' hook goes on
HUD_DRAWN = tuple(sorted(
    [(y, xb) for y in range(4, 12) for xb in list(range(4, 7)) + list(range(8, 24))]        # the day's numeral, messages
    + [(y, xb) for y in range(16, 24) for xb in list(range(0, 7)) + list(range(27, 31))]   # the hour's name, the bar
    + [(y, xb) for y in range(16, 28) for xb in (7, 8, 10, 11, 13, 14, 17, 18, 20, 21, 23, 24)]))   # the 6 slots
    # (measured: every byte the whole recording draws, 376 by 8 writers, is in these 384)


def hud_dir():
    """The painted panel (hud_clear.png and hud_set.png, 256 x 32): the record's staged inputs, the maintainers'
    reference repo (reference/abadia_del_crimen/hud), or $NXC_ABADIA_HUD; None: the original's panel."""
    from .common import reference_dir
    for p in (os.path.join(os.environ.get('NEXCLASH_INPUT_ROOT') or '', 'assets', 'hud'),
              os.path.join(reference_dir(), 'abadia_del_crimen', 'hud'), os.environ.get('NXC_ABADIA_HUD') or ''):
        if p and os.path.isdir(p):
            return p
    return None


def hud_line_offset(y, xb=0):
    """The screen offset of the panel's line y (0-31, screen line 160 + y), column xb."""
    return 0x1000 + ((y & 7) << 8) + ((4 + (y >> 3)) << 5) + xb


def hud_build(folder, bank4, first):
    """The painted panel from <folder>: hud_clear.png and hud_set.png (256 x 32, Next colours), the colour each pixel
    shows when the screen's bit there is clear and when it is set (the art decides, for each place the game draws,
    which way round it draws: the day's numeral, say, is the bits it leaves clear in a box it fills) -> dict(cols: the
    RGB333 colours, palette numbers from `first`; static: Layer 2's 8,192 lines 160-191 with the clean panel (bank 4
    0x0000) shown; recs: {(line, column): (8 for a clear bit, 8 for a set one)}; rows: {line: [columns]})."""
    from PIL import Image
    pics = []
    for name in ('hud_clear.png', 'hud_set.png'):
        im = Image.open(os.path.join(folder, name)).convert('RGB')
        if im.size != (256, HUD_LINES):
            raise ValueError('%s is %d x %d, the panel 256 x %d' % (name, im.size[0], im.size[1], HUD_LINES))
        px = []
        for r, g, b in im.getdata():
            if any(v not in (0, 36, 73, 109, 146, 182, 219, 255) for v in (r, g, b)):
                raise ValueError('%s: (%d, %d, %d) is not a Next colour' % (name, r, g, b))
            px.append(_rgb_level(r) << 6 | _rgb_level(g) << 3 | _rgb_level(b))
        pics.append(px)
    c0, c1 = pics
    cols = sorted(set(c0) | set(c1))
    if first + len(cols) > 256:
        raise ValueError('the panel\'s %d colours do not fit Layer 2\'s palette after %d' % (len(cols), first))
    idx = {c: first + i for i, c in enumerate(cols)}
    static = bytes(idx[(c1 if bank4[i // 256 * 32 + i % 256 // 8] >> (7 - i % 8) & 1 else c0)[i]]
                   for i in range(256 * HUD_LINES))
    rows, recs = {}, {}
    for y, xb in HUD_DRAWN:
        rows.setdefault(y, []).append(xb)
        at = y * 256 + xb * 8
        recs[(y, xb)] = (bytes(idx[c] for c in c0[at:at + 8]), bytes(idx[c] for c in c1[at:at + 8]))
    return dict(cols=cols, static=static, rows=rows, recs=recs)


def hud_page(code, hud):
    """HUD_PAGE: the code (asm hud_page) at 0, the rows' table at HUD_ROWS, then the records (a column, then 8 pairs)."""
    page = bytearray(0x2000)
    page[:len(code)] = code
    at = HUD_ROWS + 3 * HUD_LINES
    for y in range(HUD_LINES):
        cols = hud['rows'].get(y, [])
        page[HUD_ROWS + 3 * y:HUD_ROWS + 3 * y + 3] = bytes((len(cols), at & 0xFF, at >> 8))
        for xb in cols:
            c0, c1 = hud['recs'][(y, xb)]
            page[at:at + 17] = bytes((xb,)) + bytes(v for pair in zip(c0, c1) for v in pair)
            at += 17
    if len(code) > HUD_ROWS or at > 0x2000:
        raise ValueError('the panel\'s page overflows')
    return bytes(page)


HUD_SPANS = dict(zip(PANEL_ROWS, ((0, 1), (-1, 15), (0, 16), (0, 2), (0, 2), (-1, 6), (0, 1), (0, 1))))
    # asm SPANS: what each writer writes in a row, from the column of HL at its CALL 7657: the font printer's byte, the
    # message line's scroll (15 bytes one to the left) and clear (16), a slot, an icon, the hour's name's scroll (6),
    # the day's numeral, the bar (a byte down a column)


def hud_bytes(out, base, hud, screen, y, lo=0, hi=32):
    """The drawn bytes of the panel's line y in columns lo to hi - 1 repainted into out (Layer 2, y x 256 + x from out's
    line 0 at base) from screen (an offset -> the byte shown there)."""
    for xb in hud['rows'].get(y, ()):
        if not lo <= xb < hi:
            continue
        v = screen(hud_line_offset(y, xb))
        c0, c1 = hud['recs'][(y, xb)]
        at = base + y * 256 + xb * 8
        for k in range(8):
            out[at + k] = c1[k] if v >> (7 - k) & 1 else c0[k]


def hud_l2(hud, screen):
    """Layer 2's lines 160-191 as the start shows them: the painting, then each drawn byte from the shown screen."""
    out = bytearray(hud['static'])
    for y in range(HUD_LINES):
        hud_bytes(out, 0, hud, lambda o: screen[o], y)
    return out


PAGED = S('local.bank.current')          # the game's note of the bank at 0xC000 (its paging helper writes it)


def hud_row_model(scol, hl, m, hud, site):
    """hud_row (HUD_PAGE): HL = an address in the row the writer at `site` has just written; with bank 7 at 0xC000 (the
    game's note of it, PAGED) and HL in the panel (0xD080-0xD7FF, the low byte from 0x80), the bytes it wrote in that
    line (HUD_SPANS) repainted into scol (Layer 2)."""
    if hl & 0xF800 != 0xD000 or hl & 0xFF < 0x80 or m[PAGED] != 7:          # not-address: the last third of bank 7's screen at 0xC000, the ULA's layout
        return False
    y = (hl & 0x60) >> 2 | (hl >> 8 & 7)
    off, n = HUD_SPANS[site]
    lo = ((hl & 31) + off) & 0xFF
    hud_bytes(scol, HUD_TOP * 256, hud, lambda o: m[BX + o], y, lo, lo + n)
    return True


def room_pictures(folder):
    """{room: 40,960 RGB333 colours (y x 256 + x)} from <folder>/room_NNN.png (256 x 160, Next colours only)."""
    from PIL import Image
    out = {}
    for name in sorted(os.listdir(folder)):
        if not (name.startswith('room_') and name.endswith('.png') and name[5:-4].isdigit()):
            continue
        n = int(name[5:-4])
        if not 0 < n < 128:
            raise ValueError('%s: rooms are 1 to 127' % name)
        im = Image.open(os.path.join(folder, name)).convert('RGB')
        if im.size != (256, WIN_LINES):
            raise ValueError('%s is %d x %d, a room 256 x %d' % (name, im.size[0], im.size[1], WIN_LINES))
        px = []
        for r, g, b in im.getdata():
            if any(v not in (0, 36, 73, 109, 146, 182, 219, 255) for v in (r, g, b)):
                raise ValueError('%s: (%d, %d, %d) is not a Next colour' % (name, r, g, b))
            px.append(_rgb_level(r) << 6 | _rgb_level(g) << 3 | _rgb_level(b))
        out[n] = px
    return out


def _zx0_cached(raw):
    """raw packed by the pinned zx0, kept in the user's cache by its SHA-1. A run that proves it reads only its declared
    inputs (selftest sets NEXCLASH_INPUT_AUDIT) packs for itself: the cache is no input of the record."""
    import hashlib
    d = os.path.join(os.environ.get('XDG_CACHE_HOME') or os.path.expanduser('~/.cache'), 'nexclash', 'abadia_rooms')
    f = os.path.join(d, hashlib.sha1(raw).hexdigest() + '.zx0')
    if os.path.exists(f) and not os.environ.get('NEXCLASH_INPUT_AUDIT'):
        return open(f, 'rb').read()
    from . import nxc, nxcout
    nxc.ZX0_DIR = nxcout.zx0_dir()
    packed = nxc.zx0(raw)
    os.makedirs(d, exist_ok=True)
    open(f, 'wb').write(packed)
    return packed


# ---- the rooms' pack (2026-12-16; owner, 2026-12-15: "Enhanced Colours are Sprites and indivudals items in the scenery
# not the blanket painted backdrop"): the whole-room pictures are Painted scenery, read from the .nxb beside the patch
# (docs/formats/NXB.md) by the shared reader (asm/lib/nxb_reader.asm) in SD_PAGE
PACK_GAME_ID = 'la-abadia-del-crimen-1988'   # the game's ID both sides of the 0.2 ingredients agreed
PACK_SYSTEM = 'spectrum-next'
PACK_TOGGLE = 'Painted scenery'
PACK_WHAT = ('Each room of the abbey as one painted picture, read from the .nxb beside the patch as it is entered, and '
             'the painted panel')
ROOM_CODEC = 'nxc.layer2-256x160-zx0@1'  # an entry: 5 x u16, each strip's stream length (0: the strip is all the
ROOM_HEAD = 10                                  # window's paper), then the streams; each unpacks to 8,192 bytes of
                                                # Layer 2 (32 lines), palette numbers of the patch's own layout (fits)
_CACHE = {}


def _cached(fn, *args):
    k = (fn.__name__,) + args
    if k not in _CACHE:
        _CACHE[k] = fn(*args)
    return _CACHE[k]


def _painted_cached(folder):
    return _cached(painted, folder)


def _painted_tiles_cached(folder):
    return _cached(painted_tiles, folder)


def _room_pictures_cached(folder):
    return _cached(room_pictures, folder)


def shared_palette(paint, pics):
    """Layer 2's painted colours from PAL_FIRST, one layout for every build: the painted figures' and tiles' (paint: the
    paint kit, or None) and every room picture's (pics: room_pictures()), sorted. A build's options then change which
    numbers it writes, never what a number is, and the rooms' pack (numbers of this layout) fits every build."""
    cols = set()
    if paint:
        cols |= set(_painted_cached(paint)[0].values()) | set(_painted_tiles_cached(paint).values())
    for px in pics.values():
        cols |= set(px)
    pal = sorted(cols)
    if len(pal) > 256 - PAL_FIRST:
        raise ValueError('%d painted colours: the palette holds %d' % (len(pal), 256 - PAL_FIRST))
    return pal


def pack_fits(pal):
    """INF1 pack_fits and the pack's fits: the rooms' numbers are this palette layout's (a pack made for another is the
    loader's "other build")."""
    from . import nxb
    return 'rooms.%08x' % nxb.crc(pal9(pal))      # game_id names the game; INF1's pack keys and the menu's lines share 252 bytes


def room_entry(pic):
    """A room's picture (40,960 palette numbers) -> its pack entry (ROOM_CODEC): each strip packed (zx0) unless it is all
    the paper, unpacked again here and compared."""
    from . import nxc
    head, body = bytearray(), bytearray()
    for k in range(5):
        raw = bytes(pic[k * STRIP:(k + 1) * STRIP])
        if set(raw) == {PAPER}:
            head += zt.w16(0)
            continue
        z = _zx0_cached(raw)
        if nxc.unzx0(z, STRIP) != raw:
            raise ValueError('a strip: zx0 does not give it back')
        head += zt.w16(len(z))
        body += z
    return bytes(head + body)


def room_decode(entry):
    """A pack entry (ROOM_CODEC) -> the room's 40,960 palette numbers; ValueError if it is not one."""
    from . import nxc
    if len(entry) < ROOM_HEAD or len(entry) > ROOM_MAX:
        raise ValueError('a room entry is %d bytes: %d to %d' % (len(entry), ROOM_HEAD, ROOM_MAX))
    out, at = bytearray(), ROOM_HEAD
    for k in range(5):
        n = entry[2 * k] | entry[2 * k + 1] << 8
        if not n:
            out += bytes((PAPER,)) * STRIP
            continue
        out += nxc.unzx0(entry[at:at + n], STRIP)
        at += n
    if at != len(entry):
        raise ValueError('a room entry\'s lengths do not add up to it')
    return bytes(out)


def pack_rooms(pictures, fits, folder=None):
    """{room: 40,960 palette numbers} -> (the .nxb's bytes, what each entry is made from for the .nxcr, report). Kind 0
    (the game's places), numbered as the game numbers its rooms (local.room.number); each entry at most ROOM_MAX bytes,
    what the read buffers hold."""
    import hashlib
    from concurrent.futures import ThreadPoolExecutor
    from . import nxb
    rooms = sorted(pictures)
    with ThreadPoolExecutor(8) as ex:
        entries = dict(zip(rooms, ex.map(lambda n: room_entry(pictures[n]), rooms)))
    rep = Counter()
    made = []
    for n in rooms:
        if not 0 < n < 128:
            raise ValueError('room %d: rooms are 1 to 127' % n)
        if len(entries[n]) > ROOM_MAX:
            raise ValueError('room %d: %d bytes, more than the read buffers\' %d' % (n, len(entries[n]), ROOM_MAX))
        rep['packed bytes'] += len(entries[n])
        rep['largest room'] = max(rep['largest room'], len(entries[n]))
        rep['strips all paper'] += sum(1 for k in range(5) if not entries[n][2 * k] | entries[n][2 * k + 1])
        src = os.path.join(folder, 'room_%03d.png' % n) if folder else None
        made.append(dict(key=nxb.key(nxb.KIND_PLACE, n), kind=nxb.KIND_PLACE, number=n, what='room %d' % n,
                         **{'from': [dict(file='rooms/room_%03d.png' % n, sha256=hashlib.sha256(
                             open(src, 'rb').read()).hexdigest())] if src and os.path.exists(src) else []}))
    keyed = {nxb.key(nxb.KIND_PLACE, n): entries[n] for n in rooms}
    data, made = nxb.build(PACK_SYSTEM, PACK_GAME_ID, fits, ROOM_CODEC, keyed, made)
    for m in made:
        if room_decode(nxb.entry(data, m['key'])) != bytes(pictures[m['number']]):
            raise ValueError('room %d: its entry does not give the picture back' % m['number'])
    rep['rooms'] = len(rooms)
    rep['pack bytes'] = len(data)
    return data, made, rep


# ---- the music (2026-12-10; owner: "wheres the music? that should be an option in the nxc menu"; the "Music" line
# starts ON). Each song is the AY register stream of the model it was composed and approved with: the parchment themes
# (David Canadas's, from the remake, by permission) with the pluck model of probes/enh/ab_music_render.py, the four
# written for the game with the instrument model of exports/music_compose/ab_music_render3.py (both copied here, exact:
# the same tables, the same rounding). Two chips: voices 0-2 the Next's second AY, 3-5 its third (the game keeps the
# first). asm music.* plays it, a chunk of up to MUSIC_CHUNK frames at a time.
MUSIC_SONGS = ('intro', 'final', 'night', 'bells', 'day1', 'day2')    # asm SONG_*, music.hours: the directory's order
MUSIC_CHUNK = 1024
MU_BUF_AT = 0x0600                      # asm MU_BUF - 0xE000: the chunk being played
G_HOUR, G_OVER = S('local.hour'), S('local.game.over')
MUSIC_TOGGLE = 'Music off'              # the toggle's set: the music silent; its line under INF1 toggle_on_1 = 'Music'
MUSIC_LINE = 'Music'
MUSIC_WHAT = ('the music on the Next\'s second and third AY (the parchment themes at the start and the end, the four '
              'pieces for the hours) silent: the game\'s own sounds play as ever')
MU_CLOCK = 1750000                      # the AY's clock on the Next (the models')
_ramp = lambda a, b, n: [round(a + (b - a) * i / max(1, n - 1)) for i in range(n)]
MU_PRESETS = {                          # ab_music_render3.PRESETS
    'pluck': {'vol': _ramp(15, 0, 26)}, 'harp': {'vol': _ramp(15, 0, 70)},
    'pad': {'vol': _ramp(1, 14, 30), 'release': _ramp(13, 0, 25)},
    'choir': {'vol': _ramp(1, 13, 45), 'vib': [14, 20, 25], 'release': _ramp(12, 0, 35)},
    'drone': {'vol': _ramp(1, 12, 60), 'release': _ramp(11, 0, 60)},
    'organ': {'vol': [13], 'release': [9, 6, 3, 1]},
    'cello': {'vol': _ramp(4, 13, 10) + [12], 'vib': [22, 16, 12], 'release': _ramp(11, 0, 12)},
    'flute': {'vol': _ramp(3, 12, 6) + [11], 'vib': [12, 14, 10], 'release': [7, 4, 2, 1]},
    'lead': {'vol': [12, 15, 14, 13, 12], 'vib': [18, 16, 14], 'release': [8, 5, 3, 1]},
    'bell': {'vol': _ramp(15, 0, 140), 'arp': [19, 12, 0], 'arp_loop': 2, 'vib': [6, 23, 0]},
    'toll': {'vol': _ramp(15, 0, 220), 'arp': [24, 12, 0, 0], 'arp_loop': 3, 'vib': [9, 31, 0]},
    'chime': {'vol': _ramp(13, 0, 45), 'arp': [12, 0], 'arp_loop': 1},
    'arp_min': {'vol': [13, 12], 'arp': [0, 3, 7], 'release': [8, 5, 2]},
    'arp_maj': {'vol': [13, 12], 'arp': [0, 4, 7], 'release': [8, 5, 2]},
    'arp_sus': {'vol': [13, 12], 'arp': [0, 5, 7], 'release': [8, 5, 2]},
    'arp_oct': {'vol': [13, 12], 'arp': [0, 12], 'release': [8, 5, 2]},
    'bass': {'vol': [14, 13, 12, 12, 11], 'release': [7, 4, 2]},
    'buzz_bass': {'buzzer': {'shape': 8}}, 'tri_bass': {'buzzer': {'shape': 10}},
    'kick': {'vol': [15, 14, 12, 10, 7, 4, 2, 0], 'pitch': [0, -5, -10, -15, -19, -22, -24], 'noise': [3, 0]},
    'snare': {'vol': [15, 13, 11, 9, 7, 5, 3, 2, 1, 0], 'noise': [5, 6, 7, 8, 9, 10], 'pitch': [0, -2, -4, -6]},
    'hat': {'vol': [10, 6, 3, 0], 'noise': [1], 'tone': False},
    'wind': {'vol': _ramp(1, 9, 50), 'noise': [16, 17, 18, 20, 22, 23, 22, 20, 18, 17], 'noise_loop': 0, 'tone': False,
             'release': _ramp(8, 0, 40)},
}


def music_dir():
    """The songs (intro.json, final.json, night.json, bells.json, day1.json, day2.json: the composers' note files): the
    record's staged inputs, the maintainers' reference repo (reference/abadia_del_crimen/music), or $NXC_ABADIA_MUSIC;
    None: no music."""
    from .common import reference_dir
    for p in (os.path.join(os.environ.get('NEXCLASH_INPUT_ROOT') or '', 'assets', 'music'),
              os.path.join(reference_dir(), 'abadia_del_crimen', 'music'), os.environ.get('NXC_ABADIA_MUSIC') or ''):
        if p and all(os.path.isfile(os.path.join(p, n + '.json')) for n in MUSIC_SONGS):
            return p
    return None


def _mu_table(t, k, loop=None):
    if k < len(t):
        return t[k]
    if loop is None:
        return t[-1]
    return t[loop + (k - loop) % (len(t) - loop)]


def music_regs(song):
    """A song (its note file's JSON) -> [frame: [chip: 14 register values]], two chips; register 13 (the envelope's
    shape) None unless written that frame (a write restarts the envelope)."""
    nf = song['frames']
    regs = [[[0] * 13 + [None] for _ in range(2)] for _ in range(nf)]
    pluck = 'instruments' not in song and all(len(n) <= 4 for v in song['voices'] for n in v)
    if pluck:                                           # ab_music_render.py: three voices on the first chip
        attack, sustain = (15, 12, 12), (10, 9, 7)
        per = [[0, 0, 0] for _ in range(nf)]
        vol = [[0, 0, 0] for _ in range(nf)]
        for v, notes in enumerate(song['voices'][:3]):
            for note in notes:
                start, n, pitch = note[:3]
                peak = note[3] if len(note) > 3 else attack[v]
                pp = min(4095, round(MU_CLOCK / (16 * 440 * 2 ** ((pitch - 69) / 12))))
                for k in range(n):
                    f = start + k
                    if 0 <= f < nf:
                        per[f][v] = pp
                        vol[f][v] = max(min(sustain[v], peak), peak - k // 3) if k < n - 1 else max(0, min(sustain[v], peak) - 3)
        for f in range(nf):
            r0, r1 = regs[f]
            mix = 0x3F
            for c in range(3):
                on = vol[f][c] > 0
                r0[2 * c], r0[2 * c + 1] = (per[f][c] & 255, per[f][c] >> 8) if on else (0, 0)
                r0[8 + c] = vol[f][c]
                if on:
                    mix &= ~(1 << c) & 0x3F
            r0[7], r0[6] = mix, 16
            r1[7], r1[6] = 0x3F, 16
        return regs
    inst = dict(MU_PRESETS)                             # ab_music_render3.build
    inst.update(song.get('instruments', {}))
    voices = song['voices']
    if len(voices) > 6:
        raise ValueError('a song has at most six voices (two chips)')
    tp = [[[1] * 3 for _ in range(nf)] for _ in range(2)]
    vol = [[[0] * 3 for _ in range(nf)] for _ in range(2)]
    ton = [[[False] * 3 for _ in range(nf)] for _ in range(2)]
    non = [[[False] * 3 for _ in range(nf)] for _ in range(2)]
    nset = [[-1] * nf for _ in range(2)]
    emode = [[[False] * 3 for _ in range(nf)] for _ in range(2)]
    eshape = [[-1] * nf for _ in range(2)]
    eper = [[1] * nf for _ in range(2)]
    for vi, notes in enumerate(voices):
        c, ch = vi // 3, vi % 3
        notes = sorted(notes, key=lambda n: n[0])
        for ni, note in enumerate(notes):
            start, length, midi = int(note[0]), int(note[1]), note[2]
            peak = note[3] if len(note) > 3 else 12
            name = note[4] if len(note) > 4 else 'pluck'
            if name not in inst:
                raise ValueError('voice %d, frame %d: no instrument %r' % (vi, start, name))
            I = inst[name]
            nxt = notes[ni + 1][0] if ni + 1 < len(notes) else nf
            if nxt < start + length:
                raise ValueError('voice %d plays two notes at frame %d' % (vi, nxt))
            rel = I.get('release', [])
            for f in range(start, min(nxt, start + length + len(rel), nf)):
                k = f - start
                v = _mu_table(I.get('vol', [12]), k, I.get('vol_loop')) if k < length else rel[k - length]
                semis = (midi or 60) + _mu_table(I.get('arp', [0]), k, I.get('arp_loop', 0)) \
                    + _mu_table(I.get('pitch', [0]), k, I.get('pitch_loop'))
                if I.get('vib'):
                    cents, per_, delay = I['vib']
                    if k >= delay:
                        semis += cents / 100 * math.sin(2 * math.pi * (k - delay) / per_)
                hz = 440 * 2 ** ((semis - 69) / 12)
                tp[c][f][ch] = max(1, min(4095, round(MU_CLOCK / (16 * hz))))
                ton[c][f][ch] = bool(I.get('tone', True)) and midi is not None
                if I.get('noise'):
                    nz = _mu_table(I['noise'], k, I.get('noise_loop'))
                    if nz:
                        non[c][f][ch] = True
                        nset[c][f] = nz
                if 'buzzer' in I:
                    shape = I['buzzer']['shape']
                    if k < length:
                        emode[c][f][ch] = True
                        eper[c][f] = max(1, round(MU_CLOCK / ((256 if shape in (8, 12) else 512) * hz)))
                        if k == 0:
                            eshape[c][f] = shape
                        ton[c][f][ch] = bool(I['buzzer'].get('tone', False))
                    vol[c][f][ch] = 0
                else:
                    vol[c][f][ch] = int(max(0, min(15, round(v * peak / 15))))
    for c in range(2):
        cur = 16
        for f in range(nf):
            if nset[c][f] > 0:
                cur = nset[c][f]
            r = regs[f][c]
            mix = 0x3F
            for ch in range(3):
                r[2 * ch], r[2 * ch + 1] = tp[c][f][ch] & 255, tp[c][f][ch] >> 8
                r[8 + ch] = 16 if emode[c][f][ch] else vol[c][f][ch]
                if ton[c][f][ch]:
                    mix &= ~(1 << ch)
                if non[c][f][ch]:
                    mix &= ~(8 << ch)
            r[7], r[6] = mix & 0x3F, cur & 31
            r[11], r[12] = eper[c][f] & 255, eper[c][f] >> 8
            r[13] = eshape[c][f] if eshape[c][f] >= 0 else None
    return regs


def music_chunk(regs, a, b):
    """Frames a to b-1 as the player reads them: for each frame, for each chip, a mask of the registers written (2
    bytes, bit n register n), then their values; frame a writes every register (13 only when the song writes it)."""
    out = bytearray()
    for f in range(a, b):
        for c in range(2):
            mask, vals = 0, []
            for r in range(14):
                v = regs[f][c][r]
                if r == 13:
                    if v is not None:
                        mask |= 1 << r
                        vals.append(v)
                elif f == a or v != regs[f - 1][c][r]:
                    mask |= 1 << r
                    vals.append(v)
            out += bytes((mask & 255, mask >> 8)) + bytes(vals)
    return bytes(out)


def pack_music(folder, code):
    """The songs -> ({8K page: bytes}: the songs' chunks, packed (zx0) and placed in SONG_PAGES none across a page;
    the player's page (code, asm music.*, with its directory filled), report). Each chunk opens at a chunk boundary
    or the song's loop; each packed chunk unpacked again here must give its frames back."""
    import json
    from . import nxc
    syms = {k: int(v, 16) for k, v in load_profile()['hooks']['syms'].items()}
    page = bytearray(code)
    page += bytes(0x2000 - len(page))
    dir_at = syms['music.dir'] - TOP
    tables_at = len(code)
    chunks, rep = [], Counter()
    for si, name in enumerate(MUSIC_SONGS):
        song = json.load(open(os.path.join(folder, name + '.json')))
        regs = music_regs(song)
        nf = len(regs)
        loop = song.get('loop', 0) or 0
        if not 0 <= loop < nf:
            raise ValueError('%s: its loop frame %d is not in its %d frames' % (name, loop, nf))
        bounds = sorted(set([0, loop, nf] + list(range(loop, nf, MUSIC_CHUNK)) + list(range(0, loop, MUSIC_CHUNK))))
        mine = []
        for a, b in zip(bounds, bounds[1:]):
            raw = music_chunk(regs, a, b)
            if len(raw) > 0x2000 - MU_BUF_AT:
                raise ValueError('%s frames %d-%d: %d bytes, more than the player\'s buffer' % (name, a, b, len(raw)))
            z = _zx0_cached(raw)
            if nxc.unzx0(z, len(raw)) != raw:
                raise ValueError('%s frames %d-%d: zx0 does not give it back' % (name, a, b))
            mine.append([a, b, z])
            rep['music raw bytes'] += len(raw)
            rep['largest chunk'] = max(rep['largest chunk'], len(raw))
        loop_chunk = [a for a, b, z in mine].index(loop)
        page[dir_at + 4 * si:dir_at + 4 * si + 4] = bytes((len(mine), loop_chunk)) + zt.w16(TOP + tables_at)
        for a, b, z in mine:
            chunks.append((si, len(chunks), tables_at, b - a, z))
            tables_at += 5
        rep['songs'] += 1
    if tables_at > MU_BUF_AT:
        raise ValueError('the songs\' chunk tables run into the player\'s buffer')
    at = {pg: 0 for pg in SONG_PAGES}
    pages = {pg: bytearray(0x2000) for pg in SONG_PAGES}
    for si, n, t_at, frames, z in sorted(chunks, key=lambda c: -len(c[4])):   # best fit, largest first
        fits = [pg for pg in SONG_PAGES if at[pg] + len(z) <= 0x2000]
        if not fits:
            raise ValueError('the songs need more than %d pages' % len(SONG_PAGES))
        pg = min(fits, key=lambda q: (0x2000 - at[q] - len(z), SONG_PAGES.index(q)))
        pages[pg][at[pg]:at[pg] + len(z)] = z
        page[t_at:t_at + 5] = bytes((pg,)) + zt.w16(BX + at[pg]) + zt.w16(frames)
        at[pg] += len(z)
        rep['music packed bytes'] += len(z)
    used = {pg: bytes(pages[pg]) for pg in SONG_PAGES if at[pg]}
    rep['music pages'] = len(used)
    return used, bytes(page[:MU_BUF_AT]), rep


def pristine_of(patch, room):
    """The PR pages after pic_get for this room: its picture, or the paper (no picture)."""
    pic = patch.pictures.get(room)
    return bytearray(pic) if pic is not None else bytearray((PAPER,)) * (5 * STRIP)


def proof_patch(z80, scenery=True):
    """The build the replay, the unit cases and the broken builds run on: every option, Enhanced colours (paint_dir;
    unpainted without it) and Painted scenery (the rooms' pictures read from the pack on the models' card), with the
    release's own text; scenery=False: Enhanced colours alone (the scenery's painted tiles, the tiles' own paths). Any
    recording of the Spanish game loses sync once English text is decoded (the decoder's time changes), so the English
    default is tied to it by translation_only() instead: the same bytes but the translation's; the unpainted build by
    colours_only() and the builds without Painted scenery by scenery_only(): the same but the option's own bytes."""
    return Patch(z80, lang=RELEASE_LANGUAGE, paint=paint_dir() or '', scenery=scenery)


def translation_only(a_nex, b_nex, z80, lang='es'):
    """-> the bytes two builds differ in outside the translation's ranges and the in-game menu's pictures (none expected
    between a language's build and the release-text build of the same graphics)."""
    from . import nextboot
    ba, bb = nextboot.load_nex(str(a_nex))[0], nextboot.load_nex(str(b_nex))[0]
    s = zt.Z80Snapshot(str(z80))
    banks0 = {k: bytes(v) for k, v in s.banks.items()}
    ranges = [(b, at, at + len(new)) for b, at, new in translation(banks0, 'en') + translation(banks0, lang)]
    if lang == 'ru':                        # its font in the ROM page (the code bank's second half)
        from . import abadia_del_crimen_ru as RU
        ranges.append((CODE_PAGE // 2, RU_FONT_AT, RU_FONT_AT + len(RU.FONT)))
    p = Patch(str(z80), paint='')           # and the menus' pictures and prompts and the intro, each language's own
    for sym in ('HOME_ART', 'OPTIONS_ART'):
        ranges.append((ART_PAGE // 2, p.syms[sym], p.syms[sym] + 0x1000))
    ranges.append((ART_PAGE // 2, 0x2000, BANK))                               # the start menu's page
    ranges.append((FRONT_BANK, 0, 0x2000))                                     # the front end's page and its text
    for pg in SCREEN_PAGES + tuple(range(ROWS_PAGE, ITEXT_PAGE + ITEXT_PAGES)) + (CMASK_PAGE,):   # screens and masks
        ranges.append((pg // 2, (pg & 1) * 0x2000, (pg & 1) * 0x2000 + 0x2000))
    out = []
    for bank in sorted(set(ba) | set(bb)):
        x, y = ba.get(bank, b''), bb.get(bank, b'')
        for i in range(max(len(x), len(y))):
            if (x[i] if i < len(x) else None) != (y[i] if i < len(y) else None) and \
                    not any(bank == b and lo <= i < hi for b, lo, hi in ranges):
                out.append((bank, i))
    return out


def _differ_outside(a_nex, b_nex, banks, ranges):
    """-> the (bank, offset) two .nex files differ at outside whole banks and (bank, lo, hi) ranges."""
    from . import nextboot
    ba, bb = nextboot.load_nex(str(a_nex))[0], nextboot.load_nex(str(b_nex))[0]
    out = []
    for bank in sorted(set(ba) | set(bb)):
        if bank in banks:
            continue
        x, y = ba.get(bank, b''), bb.get(bank, b'')
        for i in range(max(len(x), len(y))):
            if (x[i] if i < len(x) else None) != (y[i] if i < len(y) else None) and \
                    not any(bank == bk and lo <= i < hi for bk, lo, hi in ranges):
                out.append((bank, i))
    return out


def _paper_at(p):
    """(STUB_BANK, lo, hi): the window's paper in the set-up (pal's entry 1, a 9-bit pair), as the stub bank holds it."""
    lo = 0x1000 + p.syms['pal'] + 2 - p.syms['setup']
    return (zt.STUB_BANK, lo, lo + 2)


def colours_only(off_nex, on_nex, z80):
    """-> the bytes the unpainted and the Enhanced colours build differ in outside the colours (none expected): the
    colour table's banks, the tiles', the window's paper in the set-up (ENH_PAPER) and v_ula. The same code, intro,
    menus, rooms' pages and panel."""
    p = Patch(str(z80), paint='')
    colour_banks = set(range(CT_PAGE // 2, CT_PAGE // 2 + 4)) | set(range(TT_PAGE // 2, TT_PAGE // 2 + 2))
    ranges = [_paper_at(p), (CODE_PAGE // 2, p.syms['v_ula'] - 0x2000, p.syms['v_ula'] - 0x2000 + 1)]
    return _differ_outside(off_nex, on_nex, colour_banks, ranges)


def scenery_only(off_nex, on_nex, z80):
    """-> the bytes a build without and with Painted scenery differ in outside the option's own (none expected): v_pics,
    v_dark and v_hud in the code page, the panel's clip (v_clip) in the code page's and the ROM page's veneers, Layer
    2's lines 160-191 (the painted panel as the start shows it). The pack's reader, the buffers, the pictures' pages and
    palettes, the tiles' paper table and the panel's page are in every build, the same; none of these bytes is one
    Enhanced colours changes (the packager refuses two options that can be on together changing the same byte)."""
    p = Patch(str(z80), paint='')
    ranges = [(HUD_L2 // 2, (HUD_L2 & 1) * 0x2000, (HUD_L2 & 1) * 0x2000 + 0x2000)]
    for k in ('v_pics', 'v_dark', 'v_hud', 'v_clip'):
        ranges.append((CODE_PAGE // 2, p.syms[k] - 0x2000, p.syms[k] - 0x2000 + 1))
    ranges.append((CODE_PAGE // 2, p.syms['v_clip'], p.syms['v_clip'] + 1))
    return _differ_outside(off_nex, on_nex, set(), ranges)


def _replay(z80, rzx, stop, collect, scenery=True):
    if not stop or stop >= PAR_MIN:
        return verify_parallel(proof_patch(z80, scenery), rzx, stop=stop, collect=collect)
    got = verify(proof_patch(z80, scenery), rzx, stop=stop, collect=collect)
    return got if collect else (got[0], got[1], [])


def _negative(z80, name, rzx, stop, states, scenery=True):
    return name, run_negative(negative_patches(proof_patch(z80, scenery))[name], rzx, stop, states, NEG_CHUNK.get(name))


def auto(a, z80, name, out, say):
    """nexclash.py auto: the plain conversion and the builds (Enhanced colours OFF and ON, each language), each
    boot-checked with the intro run through; with --rzx the replay proof, the unit cases, the menus' and the intro's
    cases and the broken builds."""
    import concurrent.futures
    import hashlib
    import json
    from pathlib import Path
    from . import nxb, runchecks
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    if not getattr(a, 'publisher', None):
        a.publisher = PUBLISHER
    a.nxcr_features = features(zt.Z80Snapshot(str(z80)))
    a.tape_packager = package
    a.display_model = DISPLAY_MODEL             # PRF1: the .nfo says so (make_nfo's NO_CLASH)
    md5 = lambda f: hashlib.md5(Path(f).read_bytes()).hexdigest()
    say('Game      : La Abadia del Crimen (Opera Soft, 1988, 128K)')
    say('Engine    : abadia_del_crimen; the play window on Layer 2 from the game\'s own drawing (no sprites): Enhanced '
        'colours ON paints the abbey and every figure, OFF shows the original\'s two colours; original pace. Always: '
        'the tape\'s loading picture while it builds, an intro scroll, a start menu, the Next\'s arrow keys and joysticks, '
        'G+H in play: the pause menu (trainers, redefine keys)')
    ok = True
    plain = out / (name + '.nex')
    zt.convert(str(z80), str(plain), quiet=True, keep_printer_buffer=True)
    bad = boot_check(plain, z80, None)
    ok = ok and not bad
    say('Plain     : %s  %s  boot %s' % (plain.name, md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    paint = paint_dir()
    screen = loading_screen(a, z80)
    say('Picture   : %s' % ('the tape\'s loading picture, held at the start (%d frames or a key)' % HOLD_FRAMES if screen
                             else 'none (no release tape given with --tape or beside the snapshot): no hold'))
    adir = art_dir()
    say('Art       : %s' % (adir or 'none found (art_dir: the reference repo\'s abadia_del_crimen/art or $NXC_ABADIA_ART): plain stand-ins'))
    if not paint:
        say('Enhanced  : no painting found (paint_dir: the reference repo\'s abadia_del_crimen/paint or $NXC_ABADIA_PAINT); '
            'the unpainted builds only')
    pack_path = getattr(a, 'pack_path', None) or os.environ.get('NEXCLASH_PACK_PATH') or None
    a.pack_path = pack_path                     # a test build for a loader that does not write the pack's path yet
    rooms = rooms_dir()
    if not rooms:
        say('Scenery   : no room pictures found (rooms_dir: the reference repo\'s abadia_del_crimen/rooms or '
            '$NXC_ABADIA_ROOMS); no Painted scenery')
    given = os.environ.get('NEXCLASH_ASSETS_FROM')
    if given:                           # a rebuild from a recipe's export: every asset read back, the cheats too
        say('Assets    : %d read back from the recipe\'s export in %s: every build and the pack made from them' % (
            import_recipe(given), given))
        a.pok = str(out / (name + '_from_recipe.pok'))
        imported_pok(a.pok, zt.Z80Snapshot(str(z80)))
    enh = (False, True) if paint else (False,)
    builds, patches = {}, {}

    def one(f, label, what, **kw):
        nonlocal ok
        kw = dict(dict(lang='en', screen=screen, pack_path=pack_path), **kw)
        build(z80, f, **kw)
        p = Patch(z80, **kw)
        bad = boot_check(f, z80, p)
        ok = ok and not bad
        say('%-10s: %s  %s  boot %s  (%s)' % (
            label, f.name, md5(f), 'OK (the hold run through; registers with R, the 48K the game sees, 7FFD, both alt '
            'ROM images; converter loader and NEXLOAD)' if not bad else 'MISMATCH %s' % str(bad[:3])[:200], what))
        return p

    for enhanced in enh:
        for lang in ('en',) + tuple(LANGUAGES):
            f = out / (name + ('_enhanced' if enhanced else '_off') + ('' if lang == 'en' else '_' + lang) + '.nex')
            p = one(f, 'Enhanced' if enhanced else 'Build', '%s, %s' % (
                'Enhanced colours ON' if enhanced else 'Enhanced colours OFF', LANGUAGES.get(lang, 'English')),
                lang=lang, paint=paint if enhanced else '')
            builds[(enhanced, lang)] = f
            patches[(enhanced, lang)] = p
            if not enhanced:
                hc = hold_cases(f, z80, p)
                fail = {k: v for k, v in hc.items() if k.endswith('!')}
                ok = ok and not fail and (not screen or bool(hc.get('hold: a broken build caught')))
                say('            hold: %s: %s' % ('PASSED' if not fail else 'FAILED', dict(hc)))
    nex = builds[(False, 'en')]
    colours = {'Enhanced': {'default': builds[(True, 'en')].name, 'loading': None}} if paint else {}
    toggles = {}
    other = []
    if music_dir():                     # the Music line: the music's toggle is the music off (INF1 toggle_on_1 shows it
        off = {}                        # as "Music", ON with it not chosen)
        for enhanced in enh:
            f = out / (name + ('_enhanced' if enhanced else '_off') + '_musicoff.nex')
            one(f, 'Music off', 'the Music line OFF%s' % (', Enhanced colours ON' if enhanced else ''),
                paint=paint if enhanced else '', music=False)
            off[enhanced] = f
        toggles[MUSIC_TOGGLE] = dict(logic=False, what=MUSIC_WHAT, default=off[False].name, loading=None,
                                     colours={'Enhanced': {'default': off[True].name, 'loading': None}} if paint else {})
    scen, pt = {}, None
    if rooms or given:                  # Painted scenery: the rooms' pictures from the .nxb and the painted panel
        for enhanced in enh:
            f = out / (name + ('_enhanced' if enhanced else '_off') + '_scenery.nex')
            pt = one(f, 'Scenery', 'Painted scenery ON%s' % (', Enhanced colours ON' if enhanced else ''),
                     paint=paint if enhanced else '', scenery=True)
            scen[enhanced] = f
        toggles[PACK_TOGGLE] = dict(logic=False, what=PACK_WHAT, default=scen[False].name, loading=None,
                                    colours={'Enhanced': {'default': scen[True].name, 'loading': None}} if paint else {})
        pack_file = out / (name + '.nxb')
        pack_file.write_bytes(pt.pack)
        other.append(pack_file.name)
        say('Pack      : %s  %d bytes, %d rooms (kind 0, the game\'s room numbers), largest %d, SHA-256 %s  (%s, fits %s)'
            % (pack_file.name, len(pt.pack), len(pt.pack_made), pt.pic_report['largest room'],
               hashlib.sha256(pt.pack).hexdigest(), ROOM_CODEC, pt.pack_fits))
        if pack_path:
            say('            NOT FOR RELEASE: the pack\'s path written into every build: %s' % pack_path)
        a.nxc_no_cap = True             # Music off, Painted scenery and the trainers: any of them on together (OPR1)
        if SD_PAGE & 1:                 # INF1 nxb's bank:offset: the path area in its 16K bank's first 8K
            raise ValueError('SD_PAGE must be the first 8K of its 16K bank')
        a.nxc_pack = nxb.declare(pt.pack, pt.pack_made, PACK_TOGGLE, SD_PAGE // 2, path=pack_path,
                                 rebuild='python nexclash.py auto <game>.z80 writes <game>.nxb beside the builds from '
                                         'the room pictures (rooms_dir: room_NNN.png, 256 x 160, Next colours) in the '
                                         'patch\'s palette layout (fits)')
    extra, a.nxcr_pending, a.nxcr_coverage = recipe_features(   # the recipe: what the builds and the pack add
        patches, pt, patches[(False, 'en')].syms, name + '.nxb', zt.Z80Snapshot(str(z80)))
    a.nxcr_features.update(extra)
    a.nxcr_credits = [                  # the recipe's credits beyond the patch's own (INF1 credit says the same)
        dict(who='Daniel Celemín and Manuel Pazos', role='The figures\' colours and objects after La Abadía del Crimen '
             'Extensum (2016): used with their permission, never to be sold'),
        dict(who='David Cañadas', role='The two parchment themes, from Extensum\'s music, arranged for the AY: used with '
             'his permission, never to be sold'),
        dict(who='Sunsoft (Chelyabinsk, 1994)', role='The Russian letters, after their Russian Spellbound Dizzy, in the '
             'font the two games share')]
    (out / (name + '_outputs.json')).write_text(json.dumps(dict(default=nex.name, plain=plain.name, colours=colours,
                                                                toggles=toggles, other=other), indent=1))
    a.nxc_language_profile = dict(translations={LANGUAGES[code]: dict(code=code, builds={
        None: str(builds[(False, code)]), **({'Enhanced': str(builds[(True, code)])} if paint else {})}) for code in LANGUAGES})
    for enhanced in enh:
        for code in LANGUAGES:
            extra = translation_only(builds[(enhanced, 'en')], builds[(enhanced, code)], z80, code)
            ok = ok and not extra
            say('Languages : %s English and %s builds differ only in the translation\'s bytes: %s' % (
                'Enhanced' if enhanced else 'unpainted', LANGUAGES[code], 'YES' if not extra else 'NO, also at %s' % extra[:6]))
    if paint:
        for lang in ('en',) + tuple(LANGUAGES):
            extra = colours_only(builds[(False, lang)], builds[(True, lang)], z80)
            ok = ok and not extra
            say('Colours   : %s unpainted and Enhanced builds differ only in the colours\' bytes: %s' % (
                LANGUAGES.get(lang, 'English'), 'YES' if not extra else 'NO, also at %s' % extra[:6]))
    for enhanced, f in scen.items():
        extra = scenery_only(builds[(enhanced, 'en')], f, z80)
        ok = ok and not extra
        say('Scenery   : %s builds without and with Painted scenery differ only in the option\'s bytes: %s' % (
            'Enhanced' if enhanced else 'unpainted', 'YES' if not extra else 'NO, also at %s' % extra[:6]))
    pb, wb = encode(ENGLISH)
    view = bytes(BANK)
    s2 = zt.Z80Snapshot(str(z80))
    banks = {b: bytearray(s2.banks[b]) for b in s2.banks}
    for b, at, new in translation(banks, 'en'):
        banks[b][at:at + len(new)] = new
    view = bytes(BANK) + bytes(banks[5]) + bytes(banks[2]) + bytes(banks[TEXT_BANK])
    got = decode(view)
    want = [' '.join(phrase_tokens(t)).replace(' ,', ',').replace(' .', '.').replace(' ?', '?') for t in ENGLISH]
    tbad = [i for i in range(NPHRASES) if got[i].replace(' ?', '?') != want[i]]
    ok = ok and not tbad
    say('English   : %d phrases, %d words (the decoder takes %d), %d of %d text bytes; read back by the game\'s rules: %s'
        % (NPHRASES, len(set(w for t in ENGLISH for w in phrase_tokens(t) if w not in PUNCT)), MAXWORDS, len(pb) + len(wb),
           TEXT_END - PHRASES, 'IDENTICAL' if not tbad else 'DIFFERS at %s' % tbad[:6]))
    rpb, rwb, rtoks = ru_encode(_RU.PHRASES)          # Russian, the same way: its words through RU_CODES
    banks = {b: bytearray(s2.banks[b]) for b in s2.banks}
    for b, at, new in translation(banks, 'ru'):
        banks[b][at:at + len(new)] = new
    got = decode(bytes(BANK) + bytes(banks[5]) + bytes(banks[2]) + bytes(banks[TEXT_BANK]))
    rwant = [' '.join(ru_codes(w).decode('latin-1') if w not in PUNCT else w for w in t).replace(' ,', ',')
             .replace(' .', '.').replace(' ?', '?') for t in rtoks]
    rbad = [i for i in range(NPHRASES) if got[i].replace(' ?', '?') != rwant[i]]
    ok = ok and not rbad
    say('Russian   : %d phrases, %d words (the decoder takes %d), %d of %d text bytes; read back by the game\'s rules: %s'
        % (NPHRASES, len(set(w for t in rtoks for w in t if w not in PUNCT)), MAXWORDS, len(rpb) + len(rwb),
           TEXT_END - PHRASES, 'IDENTICAL' if not rbad else 'DIFFERS at %s' % rbad[:6]))
    rzxs = list(getattr(a, 'rzx', None) or [])
    if not rzxs:
        say('Verify    : not requested; boot evidence only')
        say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
        return bool(ok)
    quick = getattr(a, 'quick', None)
    scenery = bool(rooms)               # the proof: every option on (Painted scenery from the pack on the models' card);
    runs = [(r, scenery) for r in rzxs]  # then Enhanced colours alone (the tiles' own colours, painted)
    if scenery:
        runs.append((rzxs[0], False))
    if len(runs) == 1:                  # one recording: its replay runs here, in chunks side by side when long
        done = [_replay(z80, rzxs[0], quick, 3, scenery)]
    else:
        done = [_replay(z80, r, quick, 3 if i == 0 or not sc else 0, sc) for i, (r, sc) in enumerate(runs)]
    states, states_tiles = [], []
    for (path, sc), (c, ex, got) in zip(runs, done):
        if sc == scenery:
            states += got
        else:
            states_tiles += got
        fail = {k: v for k, v in c.items() if k.endswith('!')}
        pace = (ex.get('pace') or [{}])[0]
        pace_ok = abs(pace.get('penalty %', 0.0)) <= PACE_LIMIT
        ok = ok and not fail and pace_ok and c['copies'] > 0
        say('Verify    : %s %d frames%s (the %s build with the release\'s Spanish text): %d hooks run (%d sites met), %d updates, %d copies, %d R comparisons, %d RAM bytes, '
            '%d owner-plane bytes, %d colour bytes, %d Layer 2 pixels compared, %d keyboard scans (%d run through the hook): %s' % (
                Path(path).name, c['frames'], ' (stop %d)' % quick if quick else '',
                ('Enhanced colours' if paint else 'unpainted') + (' and Painted scenery (%d rooms read from the pack, '
                '%d pictures shown)' % (c['rooms read from the pack'], c['room pictures shown']) if sc else ''),
                c['hooks run'], sum(v for k, v in c.items() if k.startswith('sites ')), c['updates'], c['copies'],
                c['R comparisons'], c['RAM bytes compared'], c['plane bytes compared'], c['colour bytes compared'],
                c['Layer 2 pixels compared'], c['keyboard scans'], c['keyboard scans run'],
                'IDENTICAL' if not fail else 'FAILED %s' % fail))
        say('            pace over %d timed updates %+.2f%% (limit %.0f%%)%s'
            % (pace.get('updates timed', 0), pace.get('penalty %', 0.0), PACE_LIMIT, '' if pace_ok else ' BEYOND THE LIMIT'))
        if paint:
            unp = sorted(((v, k[-4:]) for k, v in c.items() if k.startswith('unpainted figure byte ')), reverse=True)
            say('            figure pixels in the original\'s colours (no painting): %d%s' % (
                c['figure pixels in the original\'s colours'],
                ('; the bytes most drawn: ' + ', '.join('%s x%d' % (a, v) for v, a in unp[:16])) if unp else ''))
        for k, v in ex.items():
            if k != 'pace':
                say('            %s: %s' % (k, str(v)[:300]))
    for sc, sts in ((scenery, states), (False, states_tiles)) if scenery else ((False, states),):
        counts = unit_tests(proof_patch(z80, sc), sts)
        fail = {k: v for k, v in counts.items() if k.endswith('!')}
        ok = ok and not fail and bool(counts.get('every site, every speed: cases'))
        say('Unit      : %s%s: %s' % ('(Enhanced colours alone) ' if scenery and not sc else '',
                                      'PASSED' if not fail else 'FAILED', dict(counts)))
    mc = menu_tests(z80, states)
    fail = {k: v for k, v in mc.items() if k.endswith('!')}
    ok = ok and not fail
    say('Menu      : %s: %s' % ('PASSED' if not fail else 'FAILED', dict(mc)))
    fc = Counter()
    xs = [x for x in states if x[0] == UPDATE_EXIT][:1]
    for lang in ('en',) + tuple(LANGUAGES):
        for x in xs:
            fc.update({'%s: %s' % (lang, k): v for k, v in front_cases(Patch(z80, lang=lang, paint=paint or '', screen=screen), x).items()})
    fail = {k: v for k, v in fc.items() if k.endswith('!')}
    ok = ok and not fail and bool(xs)
    say('Front     : %s: %s' % ('PASSED' if not fail and xs else 'FAILED', dict(fc)))
    names = [(n, scenery) for n in negative_patches(proof_patch(z80, scenery))]
    if scenery:                         # the tiles' own colours' faults: on the build without the pictures
        names += [(x[0], False) for x in NEGATIVES if x[1] in TILE_NEGATIVES]
    stop = min(x for x in (quick, NEG_STOP) if x)
    with concurrent.futures.ProcessPoolExecutor(min(len(names), os.cpu_count() or 1)) as pool:
        neg = list(pool.map(_negative, [z80] * len(names), [n for n, _ in names], [rzxs[0]] * len(names),
                            [stop] * len(names), [states if sc == scenery else states_tiles for _, sc in names],
                            [sc for _, sc in names]))
    missed = [n for n, keys in neg if not keys]
    ok = ok and not missed
    outcomes = {n: bool(keys) for n, keys in neg}
    outcomes['a hook that never calls the in-game menu'] = bool(mc.get('in-game menu: a hook that never calls it caught'))
    outcomes['a redefine that writes half the table'] = bool(mc.get('redefine keys: a half-written table caught'))
    for k in ('a hook that never runs it', 'the game\'s Layer 2 never put back', 'a half-written redefine'):
        outcomes['front end: ' + k] = bool(fc.get('en: front end: %s caught' % k))
    runchecks.negatives(runchecks.RUN, outcomes)
    say('Negatives : %d of %d broken builds caught (%s, %d frames, then the unit cases)%s' % (
        len(neg) - len(missed), len(neg), Path(rzxs[0]).name, stop, '; MISSED %s' % missed if missed else ''))
    for n, keys in neg:
        say('            %s: %s' % (n, ', '.join(keys)[:150] or 'NOT CAUGHT'))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return bool(ok)


# ---- the contributor recipe (a.nxcr_features) ---------------------------------------------------------------------------
HUD_AT, HUD_LINES = 0x0000, 32          # bank 4: the panel's 32 lines of 32 bytes, top to bottom (screen lines 160-191)
HUD_ATTR_AT = 0x0400                    # bank 4: its 4 rows of attributes
TILES = ((4, 0x2000, 'drawn into the sprite buffers (0x8DAA)'), (7, 0x1B00, 'drawn straight onto the screen (0x8D88)'))
FONT_BANK_OFFSET, FONT_GLYPHS = FONT_AT - BANK, 0x5A - 0x2D + 1   # bank 5: '-' to 'Z'
TEXT_GLYPHS = ''.join(chr(c) for c in range(0x20, 0x5B))           # the bytes the game prints are their own ASCII codes
WORD_GLYPHS = TEXT_GLYPHS + 'abcdefghijklmnopqrstuvwxyz'             # and a word's last letter (bit 7 set) as lower case
PRIVATE_USE = 0xE000                    # not-address: the Unicode private-use area, glyphs for bytes no word uses
# the figure graphics the game draws over the whole recording (probes/figure_bases.py at 0x8931: the record's pointer
# IY+7, bytes a row IY+5, lines IY+6, the largest the game gives each): (bank, offset, bytes a row, lines, part). Some
# overlap: frames of one animation share rows. A record whose byte 11 has bit 7 clear is drawn in two parts (0x89A5):
# its first 10 rows from IY+7 (a head), the rest from the body table at 0x8713 indexed by byte 11 (16 entries, 12
# bodies, stored one after another from bank 4 0x1459; each body's lines are the gap to the next).
FIGURE_HEAD_ROWS = 10                   # not-address: rows 0x89A7 compares with
FIGURES = (
    (4, 0x0C00, 5, 36, 'whole'),
    (4, 0x0CB4, 5, 34, 'whole'),
    (4, 0x0D5E, 5, 34, 'whole'),
    (4, 0x0E08, 5, 35, 'whole'),
    (4, 0x0EB7, 5, 33, 'whole'),
    (4, 0x0F66, 4, 33, 'whole'),
    (4, 0x0FEA, 5, 32, 'whole'),
    (4, 0x108A, 5, 32, 'whole'),
    (4, 0x112A, 5, 31, 'whole'),
    (4, 0x11C5, 4, 30, 'whole'),
    (4, 0x123D, 4, 30, 'whole'),
    (4, 0x12B5, 4, 30, 'whole'),
    (4, 0x1349, 6, 40, 'whole'),
) + tuple((4, 0x1459 + o, 5, n, 'body') for o, n in (
    (0x000, 26), (0x082, 24), (0x0FA, 24), (0x172, 25), (0x1EF, 23), (0x262, 23), (0x2D5, 26), (0x357, 24), (0x3CF, 24),
    (0x447, 25), (0x4C4, 23), (0x537, 23))) + tuple((4, 0x1A03 + 0x32 * k, 5, FIGURE_HEAD_ROWS, 'head') for k in range(14)) + (
    (4, 0x25C0, 4, 12, 'whole'),
    (4, 0x25F0, 4, 12, 'whole'),
    (4, 0x3C80, 4, 12, 'whole'),
    (4, 0x3CB0, 4, 12, 'whole'),
    (4, 0x3CE0, 4, 12, 'whole'),
    (4, 0x3D10, 4, 12, 'whole'),
)
FIGURE_PART = {'whole': 'Figure graphic', 'head': 'Head graphic (a two-part figure\'s first 10 rows)',
               'body': 'Body graphic (a two-part figure\'s rows from 10 on, through the table at 0x8713)'}


def _span(bank, offset, length):
    return dict(bank=bank, offset=offset, length=length)


def _fixed_slot(at, n, label, glyphs=TEXT_GLYPHS):
    b, off = _bank(at)
    return dict(label=label, kind='text', access='editable', file='text-%04x.txt' % at, codec='nxcr.text-slot@1',
                params=dict(glyphs=glyphs, first=0x20, end='terminator', terminator=0xFF), spans=[_span(b, off, n + 1)],
                notes='Printed by 0x8FC5 from the bytes after its CALL; the code goes on after the 0xFF, so a new text has '
                      'the same length. < prints a comma, = a full stop.')


def _text_assets(view, lang, words=None, glyphs=TEXT_GLYPHS):
    """The dialogue's word dictionary and the fixed strings, as a build of lang holds them. words, glyphs: the codec's
    glyph maps for the words (bit 7: a word's last letter) and for the rest (Russian's: _ru_glyphs)."""
    tag = '-' + lang                                    # every text asset carries its language (up-ru, continue-es)
    words_at = view[WORDS_OPERAND] | view[WORDS_OPERAND + 1] << 8
    n_words = max(b for b in view[PHRASES:words_at] if b < 0xF9) + 1   # as many as the phrases use: the release's
    k = words_at                                                        # dictionary is followed by other bytes
    for _ in range(n_words):
        while not view[k] & 0x80:
            k += 1
        k += 1
    if k > TEXT_END:
        raise ValueError('the dictionary runs past the text\'s end')
    out = {}
    # the words: bytes 0x20-0x5A as themselves, 0xC1-0xDA (a word's last letter) as a-z, the bytes between (never used)
    # as private-use characters, so that every glyph is unique as the codec asks
    out['words' + tag] = dict(
        label='Dialogue words (%d)' % n_words, kind='text', access='editable', file='words%s.txt' % tag, codec='nxcr.text@1',
        params=dict(glyphs=words or ''.join(chr(c) if 0x20 <= c <= 0x5A else ('abcdefghijklmnopqrstuvwxyz'[c - 0xC1] if 0xC1 <= c <= 0xDA
                                   else chr(PRIVATE_USE + c)) for c in range(0x20, 0xDB)), first=0x20, pad=' '),   # unused bytes:
                                                                                                        # private-use glyphs
        spans=[_span(TEXT_BANK, words_at - BX, k - words_at)],
        notes='Every word the phrases use, one after another; a lower-case letter is a word\'s last (bit 7 set). The 56 '
              'phrases at 0xC000 in bank 3 are word numbers (0xF9 joins the next word with no space; 0xFA-0xFE a mark; '
              '0xFF ends a phrase) and are not mapped: no NXCR codec reads them.')
    for at, (es, en) in FIXED.items():
        out['text-%04x%s' % (at, tag)] = dict(_fixed_slot(at, len(es), 'Message at %04X' % at, glyphs),
                                              file='text-%04x%s.txt' % (at, tag))
    b, off = _bank(HOURS_AT)
    out['hours' + tag] = dict(label='Hours of the day', kind='hud', access='editable', file='hours%s.txt' % tag, codec='nxcr.text@1',
                              params=dict(glyphs=glyphs, first=0x20, pad=' '), spans=[_span(b, off, 49)],
                              notes='Seven fields of 7 characters shown on the panel. The Spanish joins letters in the font\'s '
                                    '- . / > glyphs to fit VISPERAS and COMPLETAS.')
    return out


def features(snap):
    """a.nxcr_features: where the game's figures, scenery tiles, panel, font and text are in the build's banks, read from
    this snapshot. Each is editable, its owner its feature's binding. What the builds add (the painted figures and
    tiles, the palettes, the painted panel, the Russian text and font, the front end) is not declared here yet."""
    banks = {b: bytes(snap.banks[b]) for b in snap.banks}
    src = 'nexclash/abadia_del_crimen.py: features'
    figs = {}
    for bank, off, w, h, part in FIGURES:
        figs['figure-%d-%04x' % (bank, off)] = dict(
            label='%s, bank %d at %04X, %d x %d' % (FIGURE_PART[part], bank, BX + off if bank not in (5, 2) else B2 + off if bank == 2 else BANK + off, 4 * w, h),
            kind='sprites', access='editable', file='figure-%d-%04x.png' % (bank, off), codec='nxcr.mono@1',
            params=dict(width=8 * w, height=h), spans=[_span(bank, off, w * h)],
            notes='Two bits a pixel, four pixels a byte; the game turns each byte into a mask and an ink nibble through '
                  'its tables at 0xC800 and 0xC900 in bank 4. The sheet shows the bits as they are stored.')
    tiles = {}
    for bank, off, use in TILES:
        tiles['tiles-bank%d' % bank] = dict(
            label='Scenery tiles, 256 of 16 x 8 (bank %d)' % bank, kind='tiles', access='editable', file='tiles-bank%d.png' % bank,
            codec='nxcr.mono@1', params=dict(width=32, height=8 * 256), spans=[_span(bank, off, 8192)],
            notes='Each 32-pixel line is one tile line: mask, ink, mask, ink (a clear mask bit is the tile). Tile n is lines '
                  '8n to 8n+7. The same 256 tiles are in bank 4 (%s) and bank 7 (%s): change both.' % (TILES[0][2], TILES[1][2]))
    hud = dict(label='Panel, 256 x 32', kind='hud', access='editable', file='panel.png', codec='nxcr.mono@1',
               params=dict(width=256, height=HUD_LINES), spans=[_span(4, HUD_AT, 32 * HUD_LINES)],
               notes='The panel under the play window, screen lines 160-191, one line after another; its attributes follow '
                     'in bank 4 at 0xC400 (4 rows of 32, not mapped: no attribute codec). The hour, the day, the obsequium bar '
                     'and the objects are drawn over it in play.')
    font = dict(label='Game font, \'-\' to \'Z\'', kind='fonts', access='editable', file='font.png', codec='nxcr.mono@1',
                params=dict(width=8, height=8 * FONT_GLYPHS), spans=[_span(5, FONT_BANK_OFFSET, 8 * FONT_GLYPHS)],
                notes='Glyphs for codes 0x2D to 0x5A, 8 bytes each, as the default (English) build holds them: there W is the '
                      'font\'s own M upside down; in the release (the Spanish builds) W draws an N with a tilde. < a comma, '
                      '= a full stop, @ an opening question mark; - . / > are joined letters for the Spanish hours. A space '
                      'is drawn from 0x73C0.')
    view_es = bytes(BANK) + banks[5] + banks[2] + banks[TEXT_BANK]
    en = {b: bytearray(v) for b, v in banks.items()}
    for b, at, new in translation(en, 'en'):
        en[b][at:at + len(new)] = new
    view_en = bytes(BANK) + bytes(en[5]) + bytes(en[2]) + bytes(en[TEXT_BANK])
    out = {
        'figures': dict(label='Monks, Adso, William and every other figure', binding='base', effect='display',
                        categories=['sprites', 'animations'],
                        description='%d figure graphics the game draws in the recording, shown as hardware sprites in front of '
                                    'the unchanged screen. Which pictures make which animation is not decoded.' % len(figs),
                        source=src, verification='Export a sheet and compare it with the figure in play; preview only.',
                        mapped=figs),
        'scenery': dict(label='Scenery tiles', binding='base', effect='display', categories=['tiles', 'playfields'],
                        description='The 256 isometric tiles every room is built from, in both of their copies.',
                        source=src, verification='Export a sheet and compare a tile with a room in play; preview only.',
                        mapped=tiles),
        'hud': dict(label='Panel', binding='base', effect='display', categories=['hud'],
                    description='The panel under the play window: day, hour, the message strip, the objects, obsequium.',
                    source=src, verification='Export it and compare with the bottom of the screen; preview only.',
                    mapped={'panel': hud, 'hours-en': _text_assets(view_en, 'en')['hours-en']}),
        'font': dict(label='Game font', binding='base', effect='display', categories=['fonts'],
                     description='The 46 glyphs the messages and the panel use.', source=src,
                     verification='Export the sheet and read the glyphs top to bottom; preview only.', mapped={'font': font}),
        'game-text': dict(label='English text', binding='base', effect='display', categories=['text'],
                          description='The default build\'s words: a new dictionary and phrase table in the release\'s own '
                                      'pool (1,942 of its 2,276 bytes), the fixed strings at the release\'s lengths, the hours, '
                                      'and the font\'s W. My own translation from the Spanish.', source=src,
                          verification='Read back by the game\'s rules in every build; shown on screen through the game\'s '
                                       'own scroller (games/abadia_del_crimen.md); preview only.',
                          mapped={k: v for k, v in _text_assets(view_en, 'en').items() if k != 'hours-en'}),
        'text-es': dict(label='Spanish text', binding='Spanish', effect='display', categories=['text', 'hud'],
                        description='The release\'s own words (Opera Soft, 1988), in the Spanish builds: the dialogue\'s '
                                    'dictionary, the end screen, the tape messages, the hours.', source=src,
                        verification='The release\'s bytes, unchanged; the replay proof runs on the Spanish build; preview '
                                     'only.', mapped=_text_assets(view_es, 'es')),
        'pause-menu': dict(label='In-game menu', binding='base', effect='input',
                           description='G and H together in play: the shared NexClash menu. ENTER resumes; Options switches '
                                       'Infinite obedience and Infinite days on and off in the running game. In every build: '
                                       'each language (its labels are that language\'s).',
                           source='asm/pause; asm/abadia_del_crimen_hooks.asm',
                           verification='Open it in play, switch each trainer on and off, resume.'),
        'rooms': dict(label='Rooms of the abbey', binding='base', effect='logic', categories=['maps', 'playfields'],
                      description='Each room is built into a table of tile layers (pointer at 0x6B45, 96 bytes a row) from '
                                  'the abbey\'s room data when the player walks in. The room data itself is not decoded: '
                                  'nothing mapped.', source='games/abadia_del_crimen.md', verification='None: not mapped.'),
        'loading-screen': dict(label='Loading screen', binding='base', effect='display', categories=['title'],
                               description='On the original tape only. This build starts from the recording\'s snapshot and '
                                           'carries no loading screen: nothing mapped.', source='games/abadia_del_crimen.md',
                               verification='None: not mapped.'),
        'music': dict(label='Music and sound', binding='base', effect='audio', categories=['music', 'sfx'],
                      description='The game\'s own AY sounds (0x67FB, 0x4B30), unchanged. Added: six songs on the Next\'s '
                                  'second and third AY (the parchment themes, David Cañadas\'s from the remake, by '
                                  'permission; four for the hours, written for this patch), their AY register frames in '
                                  'zx0 chunks (pages %s) and their player (page %d): not mapped, no NXCR codec reads two '
                                  'chips\' register frames yet.' % (', '.join(map(str, SONG_PAGES)), MUSIC_PAGE),
                      source='nexclash/abadia_del_crimen.py: pack_music', verification='None: not mapped.'),
    }
    return out


# ---- the recipe both ways (2026-12-16): every asset the builds and the pack add, each exported and read back ----------
# Exported by the nxc tools (nxcr_preview, NXC Workbench) or, for a codec they lack yet, by nexclash/recipe_codecs.py
# (pending_assets); read back by recipe_codecs. NEXCLASH_ASSETS_FROM=FOLDER (an export with its recipe beside it as
# recipe.nxcr): auto reads every asset back into IMPORTED, and the builds and the pack are made from them, not from the
# paintings: the figures' and the tiles' colours, the palette, the rooms, the panel, the fonts, the text, the front
# end's pictures. What the build derives from them (the tiles' paper under a room, the rooms' night palette, the panel's
# records, the story's masks) is made again from what was read. Read back unchanged, they give the same builds and
# pack byte for byte.
IMPORTED = {}
SETUP_BANK, SETUP_AT = 10, 0x1000       # the stub bank: the set-up (stub_extra) from 0x1000 (z80tonex), 0xD000 there
CT_BANK, TT_BANK = CT_PAGE // 2, TT_PAGE // 2
PIC_PAL_SPAN = dict(bank=PIC_DIR_PAGE // 2, offset=(PIC_DIR_PAGE & 1) * 0x2000 + PIC_PAL, length=512)
HUD_L2_SPAN = dict(bank=HUD_L2 // 2, offset=(HUD_L2 & 1) * 0x2000, length=256 * HUD_LINES)
MISC_AT = (MISC_PAGE & 1) * 0x2000      # MISC_PAGE in its 16K bank


def _page_span(page, offset, length):
    return dict(bank=page // 2, offset=(page & 1) * 0x2000 + offset, length=length)


def _setup_span(sym_at, length):
    return dict(bank=SETUP_BANK, offset=SETUP_AT + sym_at - 0xD000, length=length)  # not-address: where the set-up runs, in the Next's own page


def _nine_colours(data):
    """9-bit pairs (RRRGGGBB, B's low bit) -> the colours as the build keeps them (RRRGGGBBB)."""
    return [data[i] << 1 | data[i + 1] & 1 for i in range(0, len(data), 2)]


def ru_font():
    """The Russian letters (Sunsoft's, 1994): as abadia_del_crimen_ru has them, or read back from a recipe's export."""
    from . import abadia_del_crimen_ru as RU
    return IMPORTED.get('font-ru', RU.FONT)


def _ru_glyphs(words=False):
    """Russian's one-byte glyph map from 0x20 (nxcr.text): the game's codes as Russian letters (the ten letters shared
    with the Latin ones as Cyrillic), the hours' two joined letters and the codes nothing uses as private-use characters;
    words=True: on to 0xF4, a word's last letter (bit 7) as the lower case."""
    inv = {}
    for ch, c in RU_CODES.items():
        if len(ch) == 1 and (c not in inv or ch in RU_SHARED):
            inv[c] = ch
    for i, lig in enumerate(RU_LIGATURES):
        inv[RU_CODES[lig]] = chr(PRIVATE_USE + 0x100 + i)
    top = 0xF5 if words else 0x80
    out = []
    for c in range(0x20, top):
        base = inv.get(c & 0x7F) if (c < 0x80 or words) else None
        if c >= 0x80 and base is not None:
            low = base.lower()
            base = low if low != base else chr(PRIVATE_USE + 0x200 + c)
        out.append(base if base is not None else chr(PRIVATE_USE + c))
    if len(set(out)) != len(out):
        raise ValueError('the Russian glyph map has a glyph twice')
    return ''.join(out)


def _cb(off):
    """A byte of bank 4 -> where its four colours start in the colour table: (16K bank, offset)."""
    i = 4 * off
    return CT_BANK + i // BANK, i % BANK


def _ct_spans(off, n):
    """The colour table's bytes for n bytes of bank 4 from off: one span a bank."""
    out, i, end = [], 4 * off, 4 * (off + n)
    while i < end:
        b, o = CT_BANK + i // BANK, i % BANK
        k = min(end - i, BANK - o)
        out.append(_span(b, o, k))
        i += k
    return out


def _palettes():
    """indexed-blocks palettes: the window's three colours from 0, the painted ones from PAL_FIRST (the set-up's)."""
    return lambda n: [dict(span=_setup_span(0xD042, 6), first=0), dict(span=_setup_span(0xD196, 2 * n), first=PAL_FIRST)]  # not-address: the set-up's own data


def _blocks(label, kind, file, w, h, spans, palettes, notes, runs=None, **extra):
    return dict(label=label, kind=kind, access='editable', file=file, codec='nxc.indexed-blocks@1',
                params=dict(width=w, height=h, runs=runs or [dict(w=w, h=h, rows=1, cols=1)], palettes=palettes, **extra),
                spans=spans, notes=notes)


def lang_view(snap, lang):
    """The game's 48K and its text bank as a build of lang holds them (translation): 0x0000-0x3FFF zeros, then banks
    5, 2 and the text bank, so an address is its own offset."""
    banks = {b: bytearray(snap.banks[b]) for b in snap.banks}
    for b, at, new in translation(banks, lang):
        banks[b][at:at + len(new)] = new
    return bytes(BANK) + bytes(banks[5]) + bytes(banks[2]) + bytes(banks[TEXT_BANK])


def phrases_length(view):
    """The phrase table's bytes: from PHRASES to the end of its NPHRASES-th phrase (the release has 76 bytes more
    before its dictionary, which nothing reads)."""
    ends = [i for i, b in enumerate(view[PHRASES:TEXT_END]) if b == 0xFF]
    return ends[NPHRASES - 1] + 1



def imported_game(banks, lang):
    """The game's own graphics as read back from a recipe's export (IMPORTED): the panel, the tiles (both copies), the
    figures and the font (the English build's; the Spanish build's is the release's, font-es; the Russian prints from
    its own) -> [(bank, offset, bytes)]. The figures go last: some lie among the tiles."""
    at = dict([('panel', (4, HUD_AT))] + [('tiles-bank%d' % b, (b, off)) for b, off, _u in TILES]
              + [('figure-%d-%04x' % (b, off), (b, off)) for b, off, _w, _h, _p in FIGURES])
    if lang == 'en':
        at['font'] = (5, FONT_BANK_OFFSET)
    return [at[k] + (IMPORTED[k],) for k in at if k in IMPORTED]


def imported_text(banks, lang):
    """A language's text as read back from a recipe's export (IMPORTED): [(bank, offset, bytes)] at the spans its
    assets name in a build of that language (banks: the game's, translated)."""
    view = bytes(BANK) + bytes(banks[5]) + bytes(banks[2]) + bytes(banks[TEXT_BANK])
    ru = lang == 'ru'
    out = []
    for key, a in _text_assets(view, lang, _ru_glyphs(True) if ru else None, _ru_glyphs() if ru else TEXT_GLYPHS).items():
        if key in IMPORTED:
            (s,) = a['spans']
            out.append((s['bank'], s['offset'], IMPORTED[key]))
    k = 'phrases-' + lang
    if k in IMPORTED:
        if len(IMPORTED[k]) != phrases_length(view):
            raise ValueError('%s: %d bytes, the phrase table holds %d' % (k, len(IMPORTED[k]), phrases_length(view)))
        out.append((TEXT_BANK, PHRASES - BX, IMPORTED[k]))
    return out


def hud_from_import(bank4, cols, painted, drawn):
    """hud_build's result from the panel as read back: cols, its colours (palette-panel); painted, Layer 2's lines
    160-191 as the start shows them (panel-painted); drawn, each drawn place's 8 pairs (clear, set) in HUD_DRAWN's
    order (panel-drawn). The clean panel (static) is the picture, with each drawn place as bank 4's panel gives it."""
    rows, recs = {}, {}
    for k, (y, xb) in enumerate(HUD_DRAWN):
        rec = drawn[16 * k:16 * k + 16]
        rows.setdefault(y, []).append(xb)
        recs[(y, xb)] = (bytes(rec[0::2]), bytes(rec[1::2]))
    static = bytearray(painted)
    for (y, xb), (c0, c1) in recs.items():
        for k in range(8):
            i = y * 256 + xb * 8 + k
            static[i] = c1[k] if bank4[i // 256 * 32 + i % 256 // 8] >> (7 - i % 8) & 1 else c0[k]
    return dict(cols=cols, static=bytes(static), rows=rows, recs=recs)


# Every 8K page a build adds above the game's banks, and what it holds (the recipe's 'derived' feature; the evidence's
# coverage check: every byte an option changes is in an asset, a hook's site, or one of these pages)
PAGE_MAP = (
    (16, 19, 'music', 'the songs\' register streams, 1,024-frame zx0 chunks (music_regs; also 22-23, 61-63): no codec'),
    (20, 21, 'setup', 'z80tonex\'s stub bank (10): its boot (0x0000), the set-up from 0x1000 (stub_extra: the window\'s '
                      'colours, the painted palette pal9: assets)'),
    (22, 23, 'music', 'songs, as 16-19'),
    (24, 24, 'code', 'the hooks\' code and state (CODE_PAGE; the options\' switches)'),
    (25, 25, 'code', 'the alternative ROM: the 48K ROM\'s copy, the hooks\' veneers, the Russian font at 0x3D00 (font-ru)'),
    (26, 27, 'work', 'the hooks\' data and the in-game menu\'s copy of the screen: empty in the file'),
    (28, 28, 'menus', 'the in-game menu\'s two pictures (run-length, drawn from MENU_TEXT in the menu font: no codec), '
                      'the redefine prompts and the menu font (assets)'),
    (29, 29, 'free', 'empty'),
    (30, 37, 'colours', 'four colours for each byte of bank 4\'s graphics (CT): from bank 4 and, with Enhanced colours, '
                        'the figure-colours assets'),
    (38, 39, 'work', 'the sprite buffers\' colours: empty in the file'),
    (40, 45, 'colours', 'the window on Layer 2 as the start shows it (from the start\'s screen); page 45\'s upper half '
                        'the painted panel (panel-painted)'),
    (46, 49, 'colours', 'the scenery tiles\' colours (TT): tiles-painted, or the original\'s two colours'),
    (50, 55, 'work', 'the start\'s Layer 2 (the loading picture held): empty in the file'),
    (56, 56, 'code', 'the front end\'s code and its layout'),
    (57, 57, 'loading', 'the tape\'s loading picture, held at the start: the loader copies it from the player\'s tape '
                        '(loading-screen)'),
    (58, 60, 'title', 'the title and the controls page, zx0 (assets), after their directory'),
    (61, 63, 'music', 'songs, as 16-19'),
    (64, 68, 'title', 'the scroll (asset)'),
    (69, 69, 'title', 'the palettes, the initial, the ornament (assets)'),
    (70, 73, 'title', 'the story\'s mask rows: its text in the parchment\'s hand, drawn by the build from STORY (no codec)'),
    (74, 74, 'code', 'the pack\'s reader (lib/nxb_reader.asm: game_id, fits, codec, CRC tables; the path area at 0x0400)'),
    (75, 75, 'free', 'empty'),
    (76, 76, 'title', 'the controls page\'s masks: the key names, drawn by the build'),
    (77, 77, 'free', 'empty'),
    (78, 79, 'work', 'a room\'s entry as read: empty in the file'),
    (80, 83, 'colours', 'the tiles\' opaque pixels, laid out as the tiles\' colours (TTM: from bank 4\'s tiles): what '
                        'stays in front of a room\'s picture'),
    (84, 88, 'work', 'a room\'s picture unpacked: empty in the file'),
    (89, 89, 'music', 'the music\'s player, its state and directory'),
    (90, 90, 'colours', 'the rooms\' palettes by day and at night (from palette-painted)'),
    (91, 91, 'hud', 'the painted panel\'s drawn places, row by row (from panel-drawn)'),
    (92, 95, 'rom', 'z80tonex\'s ROM sources (banks 46-47)'),
)


def recipe_features(patches, scenery, syms, pack_name, snap):
    """What the builds add, for the .nxcr: -> (declarations to add to features(), pending(patch) -> the pack's rooms as
    pending assets, coverage(sets, cov)). patches: {(enhanced, lang): Patch}; scenery: a Painted scenery build's Patch;
    syms: the hooks' symbols; pack_name: the .nxb's name beside the patch."""
    from . import abadia_del_crimen_ru as RU
    p0 = patches[(False, 'en')]
    npal, nhud = len(p0.pal), len(p0.hud_all['cols']) if p0.hud_all else 0
    pals = _palettes()(npal + nhud)
    l2pal = [dict(span=PIC_PAL_SPAN, first=0)]
    src = 'nexclash/abadia_del_crimen.py'
    out = {}
    hook = lambda label, effect, binding, text, mapped=None, **kw: dict(
        label=label, effect=effect, binding=binding, description=text, source=src,
        verification='Replayed against the original\'s recording at every hook (abadia_del_crimen.verify) and unit '
                     'cases on the paths the recording does not reach.', **({'mapped': mapped} if mapped else {}), **kw)
    # the palette: every painted colour, then the painted panel's, in the set-up (pal9: a count, then the pairs)
    out['palette'] = hook('The painted palette', 'display', 'base',
        '%d painted colours (sprite and Layer 2 palette numbers %d on) and the painted panel\'s %d after them, the same '
        'in every build: the figures, the tiles, the rooms and the panel are palette numbers of this layout (the pack\'s '
        'fits, %s, is its CRC-32). Derived from it: the count before it, and the rooms\' palettes by day and at night '
        '(bank %d 0x%04X, 1,024 bytes: the night ones darkened, night_colour).' % (
            npal, PAL_FIRST, nhud, p0.pack_fits, PIC_PAL_SPAN['bank'], PIC_PAL_SPAN['offset']), {
            'palette-painted': dict(label='Painted colours (%d)' % npal, kind='palettes', access='editable',
                                    file='palette-painted.png', codec='nxc.next-palette@1', params=dict(colours=npal),
                                    spans=[_setup_span(0xD196, 2 * npal)],  # not-address: the set-up's own data
                                    notes='Palette numbers %d to %d. Change a colour here and every figure, tile and room '
                                          'that uses it follows.' % (PAL_FIRST, PAL_FIRST + npal - 1)),
            'palette-panel': dict(label='The painted panel\'s colours (%d)' % nhud, kind='palettes', access='editable',
                                  file='palette-panel.png', codec='nxc.next-palette@1', params=dict(colours=nhud),
                                  spans=[_setup_span(0xD196 + 2 * npal, 2 * nhud)],  # not-address: the set-up's own data
                                  notes='Palette numbers %d on: the same by night.' % (PAL_FIRST + npal)),
            'window-colours': dict(label='The window\'s see-through, paper and ink', kind='palettes', access='editable',
                                   file='window-colours.png', codec='nxc.next-palette@1', params=dict(colours=3),
                                   spans=[_setup_span(0xD042, 6)],  # not-address: the set-up's own data
                                   notes='Palette numbers 0 to 2 for the play window as the original draws it: paper blue, '
                                         'ink yellow.')}, complete=['palettes'])
    out['window-enhanced'] = hook('Enhanced colours\' window background', 'display', 'Enhanced',
        'The play window\'s paper with Enhanced colours: dark grey, as the remake.', {
            'window-paper-enhanced': dict(label='The window\'s paper, Enhanced colours', kind='palettes',
                                          access='editable', file='window-paper-enhanced.png', codec='nxc.next-palette@1',
                                          params=dict(colours=1), spans=[_setup_span(0xD044, 2)])})  # not-address: the set-up's own data
    # the figures' painted colours: the colour table (CT_PAGE) gives each pixel of bank 4's graphics its colour
    figs = {}
    for bank, off, w, h, part in FIGURES:
        figs['figure-colours-%04x' % off] = _blocks(
            '%s at %04X, painted, %d x %d' % (FIGURE_PART[part], BX + off, 4 * w, h), 'sprites',
            'figure-colours-%04x.png' % off, 4 * w, h, _ct_spans(off, w * h), pals,
            'Each pixel\'s palette number (0 see-through, 1 paper, 2 ink, %d on the painted colours) for the figure '
            'graphic of the same name (figure-4-%04x); the colour table at banks %d-%d, 4 bytes for each byte of '
            'bank 4.' % (PAL_FIRST, off, CT_BANK, CT_BANK + 3), transparent=0)
    out['figure-colours'] = hook('Painted figures', 'display', 'Enhanced',
        'Every figure graphic painted: Jon Attree\'s paintings from the remake\'s sprites, a colour for each pixel. The '
        'colour table (banks %d-%d) gives each pixel of bank 4\'s graphics its palette number; outside the figures it is '
        'derived from the graphics themselves (paper, ink, see-through: colour_table), and so it is in the unpainted '
        'builds.' % (CT_BANK, CT_BANK + 3), figs, categories=['sprites'], complete=['sprites'])
    out['tiles-painted'] = hook('Painted scenery tiles', 'display', 'Enhanced',
        'The 256 tiles every room is built from, painted: each a 16 x 8 picture of palette numbers (banks %d-%d). '
        'Derived from them: where each is opaque (banks %d-%d, the paper under a room\'s picture). The unpainted builds '
        'derive their tiles from the game\'s own (tile_table).' % (TT_BANK, TT_BANK + 1, TTM_PAGE // 2, TTM_PAGE // 2 + 1),
        {'tiles-painted': _blocks('Scenery tiles, painted: 256 of 16 x 8', 'tiles', 'tiles-painted.png', 256, 128,
                                  [_span(TT_BANK, 0, BANK), _span(TT_BANK + 1, 0, BANK)], pals,
                                  'Tile n at column n % 16, row n // 16; 0 is see-through.',
                                  runs=[dict(w=16, h=8, rows=16, cols=16)], transparent=0)},
        categories=['tiles'], complete=['tiles'])
    # the painted panel (Painted scenery) and what it shows where the game draws (every build: HUD_PAGE)
    if scenery is not None and scenery.hud:
        spans, runs = [], []
        page = scenery.hud_page
        at = HUD_ROWS + 3 * HUD_LINES
        for y in range(HUD_LINES):
            cols = scenery.hud['rows'].get(y, [])
            if cols:
                runs.append(dict(w=16, h=1, rows=1, cols=len(cols), x=0, y=y))
            for _xb in cols:
                spans.append(_page_span(HUD_PAGE, at + 1, 16))
                at += 17
        out['panel'] = hook('Painted panel', 'display', PACK_TOGGLE,
            'The panel under the play window painted (Layer 2 lines 160-191, bank %d from 0x%04X), as the start shows it.'
            ' Where the game draws (the day, the hour, the messages, the objects, the bar), the colour of each pixel '
            'for a clear and a set bit (panel-drawn) are in the panel\'s page, in every build.' % (
                HUD_L2_SPAN['bank'], HUD_L2_SPAN['offset']),
            {'panel-painted': _blocks('Painted panel, 256 x 32', 'hud', 'panel-painted.png', 256, HUD_LINES,
                                      [HUD_L2_SPAN], l2pal, 'Layer 2 palette numbers.')}, categories=['hud'])
        out['panel-drawn'] = hook('Painted panel where the game draws', 'display', 'base',
            'For each byte of the panel the game draws: 8 pixels\' colours for a clear bit and for a set one, '
            'interleaved (the panel\'s page, bank %d from 0x%04X, a column byte before each).' % (
                HUD_PAGE // 2, (HUD_PAGE & 1) * 0x2000 + HUD_ROWS),
            {'panel-drawn': _blocks('The panel\'s drawn places: a row of the panel a line, 16 numbers a place (clear, '
                                    'set, clear, set ...)', 'hud', 'panel-drawn.png', 16 * max(r['cols'] for r in runs),
                                    HUD_LINES, spans, l2pal, 'Each place\'s 8 pixels: the colour for a clear bit, then '
                                    'for a set bit.', runs=runs)})
    # the rooms' pictures: pending (the nxc tools export no pack entry yet)
    rooms = scenery.pack_made if scenery is not None else []
    # the Russian letters, text and font
    views = {lang: lang_view(snap, lang) for lang in ('en', 'es', 'ru')}
    out['text-ru'] = hook('Russian text', 'display', 'Russian',
        'Our Russian, reviewed: the dialogue\'s dictionary and phrases in the release\'s own pool, the fixed strings at '
        'the release\'s lengths, the hours (two pairs of letters joined), the font. The letters are Sunsoft\'s (their '
        'Russian Spellbound Dizzy, 1994, in the font the two games share), on codes from 0x5B the release never used; '
        'the printer\'s font pointer moves to the Russian font (bank 12 0x%04X).' % (0x2000 + RU_FONT_AT - 0x2000),
        dict(_text_assets(views['ru'], 'ru', words=_ru_glyphs(True), glyphs=_ru_glyphs()), **{
            'font-ru': dict(label='Russian font: codes 0x2D on, 8 x 8', kind='fonts', access='editable',
                            file='font-ru.png', codec='nxcr.mono@1', params=dict(width=8, height=len(RU.FONT)),
                            spans=[_span(CODE_PAGE // 2, 0x2000 + RU_FONT_AT - 0x2000, len(RU.FONT))],
                            notes='The game\'s own glyphs from 0x2D, then the Russian letters from 0x5B (Sunsoft\'s), '
                                  'the hours\' joined letters and %.')}),
        categories=['text', 'fonts', 'hud'])
    for lang in ('en', 'es', 'ru'):
        tag = '-' + lang
        out['phrases' + tag] = hook('Dialogue phrases (%s)' % LANGUAGES.get(lang, 'English'), 'display',
            'base' if lang == 'en' else LANGUAGES[lang],
            'The 56 phrases as word numbers (the dictionary\'s order), 0xF9 joining the next word with no space, 0xFA-0xFE '
            'a mark, 0xFF the end: pending, no nxc codec reads them yet.', categories=['text'])
    # the in-game menu (G+H): its font and the redefine prompts, per language; its pictures are derived from them
    for lang in ('en', 'es', 'ru'):
        tag = '-' + lang
        glyphs = _ru_glyphs() if lang == 'ru' else TEXT_GLYPHS
        at = syms['REDEF_TEXT']
        slots = {}
        prompts, enter, space = REDEFINE[lang]
        for k, (t, n) in enumerate([(t, 20) for t in prompts] + [(enter, 7), (space, 7)]):
            slots['redefine%s-%d' % (tag, k + 1)] = dict(
                label='Redefine keys: %s' % ('prompt %d' % (k + 1) if k < 4 else ('the ENTER key\'s name', 'the SPACE key\'s name')[k - 4]),
                kind='text', access='editable', file='redefine%s-%d.txt' % (tag, k + 1), codec='nxcr.text-slot@1',
                params=dict(glyphs=glyphs, first=0x20, end='terminator', terminator=0),
                spans=[_span(ART_PAGE // 2, (ART_PAGE & 1) * 0x2000 + at, n + 1)],
                notes='%d characters, spaces after the text.' % n)
            at += n + 1
        if lang != 'es':
            slots['menu-font' + tag] = dict(
                label='In-game menu font: 96 glyphs from space, 8 x 8', kind='fonts', access='editable',
                file='menu-font%s.png' % tag, codec='nxcr.mono@1', params=dict(width=8, height=96 * 8),
                spans=[_span(ART_PAGE // 2, (ART_PAGE & 1) * 0x2000 + syms['REDEF_FONT'], 96 * 8)],
                notes='The shared menu font%s.' % (', the Russian letters from 0x2D (the game\'s font, font-ru)' if lang == 'ru' else ''))
        out['menu' + tag] = hook('In-game menu (%s)' % LANGUAGES.get(lang, 'English'), 'display',
            'base' if lang == 'en' else LANGUAGES[lang],
            'G and H together in play. Its Home and Options pictures (bank %d, 0x%04X and 0x%04X, packed) are drawn from '
            'its labels (MENU_TEXT) in its font at build time; the redefine prompts and the font are below.' % (
                ART_PAGE // 2, syms['HOME_ART'], syms['OPTIONS_ART']), slots, categories=['text', 'fonts'])
    # the front end: the title, the controls page, the parchment, per language where they differ
    for lang in ('en', 'es', 'ru'):
        pt = patches[(False, lang)]
        tag = '-' + lang
        lens = front_stream_lengths(pt)
        d = pt.extra_banks[SCREEN_PAGE // 2][(SCREEN_PAGE & 1) * 0x2000:]
        mapped = {}
        for n, (what, pal_at) in enumerate((('title', 0), ('controls', MISC_CTRL_PAL))):
            spans = []
            for i in range(6):
                pg, a = d[18 * n + 3 * i], d[18 * n + 3 * i + 1] | d[18 * n + 3 * i + 2] << 8
                spans.append(_page_span(pg, a - BX, lens[n][i]))
            pspan = _page_span(MISC_PAGE, pal_at, 512)
            mapped['%s%s' % (what, tag)] = _blocks(
                'The %s, 256 x 192' % ('title screen' if not n else 'controls page'), 'title' if not n else 'menus',
                '%s%s.png' % (what, tag), 256, 192, spans, [dict(span=pspan, first=0)],
                'Layer 2 palette numbers; the build packs its six pages again (zx0) and lays them out.',
                zx0_lengths=lens[n][:6])
            mapped['%s-palette%s' % (what, tag)] = dict(
                label='The %s\'s colours' % ('title screen' if not n else 'controls page'), kind='palettes',
                access='editable', file='%s-palette%s.png' % (what, tag), codec='nxc.next-palette@1',
                params=dict(colours=256), spans=[pspan])
        mapped['initial' + tag] = _blocks('The story\'s initial, 32 x 32', 'title', 'initial%s.png' % tag, 32, 32,
                                          [_page_span(MISC_PAGE, 0x400, 1024)], [dict(span=_page_span(MISC_PAGE, 0x200, 512), first=0)],
                                          'The first letter of the story in gold.')
        out['front' + tag] = hook('Title, controls and story (%s)' % LANGUAGES.get(lang, 'English'), 'display',
            'base' if lang == 'en' else LANGUAGES[lang],
            'The start: the title screen, the controls page and the story on the parchment, in this language. Derived '
            'at build time: the story\'s masks (pages %d-%d, its text in the parchment\'s hand), the controls page\'s key '
            'names (page %d), the front end\'s directory and layout (page %d).' % (
                ITEXT_PAGE, ITEXT_PAGE + ITEXT_PAGES - 1, CMASK_PAGE, 2 * FRONT_BANK), mapped,
            categories=['title', 'menus', 'palettes'])
    rows = [_span(ROWS_PAGE // 2, 0, BANK), _span(ROWS_PAGE // 2 + 1, 0, BANK), _span(ROWS_PAGE // 2 + 2, 0, 0x2000)]
    spal = [dict(span=_page_span(MISC_PAGE, 0x200, 512), first=0)]
    out['parchment'] = hook('The parchment', 'display', 'base',
        'The story\'s scroll: its top roller, its band and its bottom roller (160 lines of 256) and its colours; the '
        'ornament between the paragraphs.', {
            'scroll': _blocks('The scroll, 256 x 160', 'title', 'scroll.png', 256, 160, rows, spal,
                              'The top roller (lines 0-35), the band repeated under the story (36-99), the bottom roller.'),
            'scroll-palette': dict(label='The scroll\'s colours', kind='palettes', access='editable',
                                   file='scroll-palette.png', codec='nxc.next-palette@1', params=dict(colours=256),
                                   spans=[spal[0]['span']]),
            'ornament': _blocks('The ornament, 160 x 12', 'title', 'ornament.png', 160, 12,
                                [_page_span(MISC_PAGE, 0x800, 1920)], spal, 'Between the story\'s paragraphs.')},
        categories=['title'])
    out['cheats'] = hook('Cheats', 'logic', 'base',
        'The archive POKEs for the release, each checked against the game\'s code, off by default (trainer-table): '
        'Infinite obedience, POKE 38428,58 (bank 2 0x161C: the store of the obedience, LD (682F),A, becomes LD A,(682F)); '
        'Infinite days, POKE 38252,0 (bank 2 0x156C: the day\'s INC A becomes NOP).',
        {'trainer-table': dict(label='Cheats: each one\'s POKEs (bank, offset, value)', kind='trainers',
                               access='editable', file='trainer-table.csv', codec='nxc.trainers@1', params={},
                               spans=[])}, categories=['trainers'])
    # every hook, with what it replaced
    for a, (old, op, sym, kind, what) in SITES.items():
        out['hook-%04x' % a] = hook('Hook at 0x%04X (%s)' % (a, kind), 'logic' if kind in ('key', 'music') else 'display',
            'base', '0x%04X: %s (was %s, now %s %s): %s.' % (a, what.split(':')[0], old, 'JP' if op == 0xC3 else 'CALL',
                                                            sym, what.split(':', 1)[-1].strip()))
    out['options'] = hook('The options\' switches', 'other', 'base',
        'What each option sets in the hooks\' page (bank %d): Enhanced colours, v_ula (0x%04X) 0 and the window\'s '
        'paper; Painted scenery, v_pics and v_dark (0x%04X), v_hud (0x%04X) and the panel\'s clip line in the veneers; '
        'Music off, music.on (MUSIC_PAGE, 0x%04X) 0; a language, its text, fonts and front end above.' % (
            CODE_PAGE // 2, syms['v_ula'], syms['v_pics'], syms['v_hud'], syms['music.on']), complete=['options'])
    out['derived'] = hook('Made by the build: every page above the game\'s', 'other', 'base',
        'Not assets: what the build makes from the assets above and the game, and where. In the game\'s banks: the '
        'hooks\' sites (hook-*), the text (text-*, phrases-*; the dictionary\'s pointer follows the phrases), the '
        'English W (the font\'s M upside down). Pages (8K): ' + '; '.join(
            '%s: %s' % (str(a) if a == b else '%d-%d' % (a, b), t) for a, b, _k, t in PAGE_MAP) + '.')

    def pending(patch, pack_name=None):   # nxcout passes the .nxb's file name too
        from . import nxc
        stream = {e['name'].decode('ascii'): e['stream'] for e in nxc.sets(patch)}
        scen = stream[PACK_TOGGLE]
        got = {}
        for m in rooms:
            got['room-%03d' % m['number']] = dict(
                label='Room %d\'s picture, 256 x 160' % m['number'], kind='playfields', view='set-%d' % scen,
                access='editable', owner=scen, file='room-%03d.png' % m['number'], codec=ROOM_CODEC,
                requires=['nxcr.pack-entry@1'], spans=[],
                params=dict(pack=pack_name, key='0x%08X' % m['key'], offset=m['offset'], length=m['length'],
                            crc32=m['crc32'], sources=m['from'], fill=PAPER, palette=PIC_PAL_SPAN),
                notes='Palette numbers of the patch\'s palette (palette-painted): the picture\'s colours are changed '
                      'there.')
        for lang in ('en', 'es', 'ru'):
            b, o = TEXT_BANK, PHRASES - BX
            n = phrases_length(views[lang])
            got['phrases-' + lang] = dict(
                label='Dialogue phrases (%s): 56, as word numbers' % LANGUAGES.get(lang, 'English'), kind='text',
                view='base' if lang == 'en' else 'set-%d' % stream[LANGUAGES[lang]], access='editable',
                owner='base' if lang == 'en' else stream[LANGUAGES[lang]], file='phrases-%s.txt' % lang,
                codec='nxc.byte-lines@1', params=dict(terminator=0xFF, lines=NPHRASES), spans=[_span(b, o, n)],
                notes='A line a phrase, its bytes in hex: word numbers in the dictionary (words-%s), F9 joins the '
                      'next word with no space, FA-FE a mark, FF ends it.' % lang)
        return got

    def coverage(sets, cov):
        names = {s['name'] for s in sets}
        cov = dict(cov, trainers='complete', options='complete', palettes='complete', fonts='complete', hud='complete',
                   text='partial', title='partial', menus='partial', music='unmapped', sfx='unmapped')
        if 'Enhanced' in names:
            cov.update(sprites='complete', tiles='complete')
        if PACK_TOGGLE in names:
            cov.update(playfields='complete')
        return cov
    return out, pending, coverage


def front_stream_lengths(pt):
    """The title's and the controls page's six zx0 streams' lengths, as pack_screens packed them for pt's language."""
    lang = pt.lang
    tidx, _tp = title_screen(lang, pt.art)
    cidx, _cp, _k, _y = ctrl_screen(lang, pt.art)
    tidx, cidx = IMPORTED.get('title-' + lang, tidx), IMPORTED.get('controls-' + lang, cidx)
    return [[len(_zx0_cached(bytes(s[i * 0x2000:(i + 1) * 0x2000]))) for i in range(6)] for s in (tidx, cidx)]


def import_recipe(folder):
    """IMPORTED from a recipe's export in folder (its recipe beside it as recipe.nxcr) -> how many assets were read
    back. The loading screen is the tape's own (the loader shows it from the player's tape): not read back."""
    import json
    from . import recipe_codecs
    doc = json.load(open(os.path.join(folder, 'recipe.nxcr')))
    IMPORTED.clear()
    n = 0
    for key, a in dict(doc['assets'], **doc.get('pending_assets', {})).items():
        if a['codec'] == 'nxc.spectrum-loading-screen@1':
            continue
        IMPORTED[key] = recipe_codecs.import_file(a, os.path.join(folder, a['file']))
        n += 1
    return n


def imported_pok(path, snap):
    """The trainer table read back (IMPORTED) as a .pok at path, the game's own bytes beside each POKE."""
    base = {5: BANK, 2: B2, 0: BX}
    lines = []
    for name, pokes in IMPORTED['trainer-table']:
        lines.append('N' + name)
        for i, (bank, offset, value) in enumerate(pokes):
            orig = snap.banks[bank][offset]
            lines.append('%s  8 %5d %3d %3d' % ('Z' if i == len(pokes) - 1 else 'M', base[bank] + offset, value, orig))
    open(path, 'w').write('\n'.join(lines + ['Y']) + '\n')
