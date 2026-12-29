"""Super Tank Simulator (Code Masters, 1989, 48K) - engine 'super_tank_simulator': every figure the game draws into
its back buffer (the masked plotter 0xCA77 and the shot plotter 0xD956) as hardware sprites. Facts and decisions:
games/super_tank_simulator.md; hooks: asm/super_tank_simulator_hooks.asm.

The patch target is the TOSEC tape. The build starts at the tape's 62-byte loader (super_tank_simulator-start.z80 =
`tap2sna.py --tape-stop 5 --start 24576 TAP`): its two ROM LD-BYTES calls go to the alt ROM feeder (0x0556), which
copies the SCREEN$ and the main block from the tape's raw blocks (Next pages 32-37, supplied by the .nxc from the
player's tape) and, after the main block, checks and writes the game sites (table in the hook page). The figures'
pictures come from an atlas built ahead from the game's own descriptors (mask and picture bytes, as the plotter reads
them) and the owner's two painted sheets (Default: one colour per figure kind; Enhanced: per pixel, a menu option).
Option 'painted' (Painted scenery, 1.1): its own hooks (painted_hooks in the profile) mirror the game's back buffer at 8
bits a pixel from the owner's painted tiles and show it, the painted panel and score strip on Layer 2 (PaintModel is
the verifier's model of it). 1.3: the art is not in the build: it is the one entry of the picture pack (.nxb) beside the
patch, read at start-up by the shared reader (asm/lib/nxb_reader.asm) in bank 36's lower page; without it (no pack, a
damaged entry, another game's pack) P_ON stays 0, the installer stops before the painted sites and every painted part
of the hooks is skipped: the game runs as the default build.

    python nexclash.py auto super_tank_simulator-start.z80 --rzx super_tank_simulator-bot.rzx
        (the TAP, super_tank_simulator-loaded.z80 and the loading picture beside it)
    python -m nexclash.super_tank_simulator colours SHEET_DIR      (the painted sheets -> the colour map)
"""
import collections
import copy
import hashlib
import json
import os

from . import enginekit
from .detectors import (
    super_tank_simulator_START_PC as START_PC,
    super_tank_simulator_load_profile as load_profile)

RECORD = 'super_tank_simulator'
_HERE = os.path.dirname(os.path.abspath(__file__))
ROM_ORG = 0x386E
ALT_PAGE = 24                   # bank 12: page 24 = alt ROM image of 0x2000-0x3FFF, page 25 = of 0x0000-0x1FFF
HP = 26                         # bank 13: page 26 = the hook page (slot 2 while a hook runs)
HP_BASE = 0x4000
TAPE_P0 = 32                    # the SCREEN$ at page 32, the main block from page 33 (banks 16-18)
TAPE_BANKS = (16, 17, 18)
ATLAS_P0 = 40                   # atlas patterns from page 40 (bank 20) on, 16 entries a page
ENTRY = 0x9045                  # the game entry (the loader's JP)
LDBYTES = 0x0556
TAIL_ADDR = 0x8840              # in the main block (the load writes it first); no recording reads or writes 0x883F-0x8912
TAP = 'Super Tank Simulator (1989)(Codemasters).tap'
TAP_MD5 = '3ae7b167f53fc2e0e2bd45bb48cbd5d0'
START = 'super_tank_simulator-start.z80'
START_MD5 = '4043b03c0cd83a6efc95f597393f4873'
LOADED = 'super_tank_simulator-loaded.z80'
LOADED_MD5 = '99470652edf60d1fa4afcec9cd02bd82'
SCREEN = 'super_tank_simulator_loading.scr'
SCREEN_MD5 = '6148a66b5d9c16a4087d4ee69ad1a279'
BLOCKS = (6912, 35764)          # SCREEN$ to 0x4000, the main block to 0x6F40 (the 1,972-byte block is 128K only)
MAIN = 0x6F40
BUF0, BUF1 = 0x5E00, 0x6F44     # the back buffer and what a figure at its bottom edge can reach (0x6F40-0x6F43!)
SHOT = 0xD956
SHOT_E = 85
NFIG = 89
MAXFIG = 40
CLIP = (8, 167, 16, 159)
COLOURS = os.path.join('docs', 'profiles', RECORD + '_colours.json')
HP_OFF = dict(V_N=0x00, V_SPR=0x01, V_NOW=0x02, INSTALLED=0x03, HKEY=0x08, OPT=0xF0, LIST=0x100, HASH=0x200,
              ATLAS=0x600, ESLOT=0x800, SLOTE=0x880, SLOTT=0x8A0, SITES=0x900, ATTR=0xB00, SHOTPAT=0xD00,
              PAL_DEF=0xF00, PAL_ENH=0x1000, ULAP=0x1100, CODE=0x1800)
OPTIONS = ('enhanced', 'scenery', 'lives', 'immunity', 'level2', 'painted')     # hook-page bytes 0xF0.. (one each)
# cheats: [(addr, original, new)], name, what the code does; the installer writes each over its checked original
CHEATS = {'lives': ([(0xA24C, 0x01, 0x00)], 'Infinite lives', 'the operand of SUB 1 on the lives (0xA24B) -> 0'),
          'immunity': ([(0xCE07, 0xC2, 0xC3)], 'Immunity', 'JP NZ,0xCE3F in the hit test 0xCDEA -> JP: the shell and '
                                                           'contact tests skipped'),
          'level2': ([(0xABF7, 0x01, 0x02)], 'Start at level 2', 'new (not in the archive .pok): the first level in '
                                                                 'the start values 0xAB6D copies (0xABF7) 1 -> 2, the '
                                                                 'front view')}
# found and left out (the .nxc menu holds 4 toggles): rapid fire, 0x93C7 C0 -> 00 and 0x93D2 04 -> 01 (held fire repeats)
# the game sites the installer writes: (addr, original hex, new opcode or None (bytes), hook symbol)
STORES = (0xCAA7, 0xCB10, 0xCB13, 0xCB3D)           # the masked plotter's LD (HL),A: toggled per plot by t_plot
SHOT_STORES = (0xD972, 0xD97A, 0xD994, 0xD99C)      # the shot plotter's LD (HL),A: CP (HL) / LD B,(HL) for good
GAME_SITES = ([(0xCA77, 'ebd55e', 0xC3, 't_plot'), (0xD96E, '477ea1', 0xC3, 't_shot'),
               (0x951D, 'ed7ba4', 0xC3, 't_bend'), (0x944A, 'dd2123', 0xC3, 't_b2'),
               (0xABAF, '21005e', 0xC3, 't_clr'), (0xA745, '21a3a9', 0xC3, 't_wipe'),
               (0xAA56, 'edb0dd', 0xC3, 't_attr')]
              + [(a, '77', None, 'be') for a in STORES + SHOT_STORES[:3]]
              + [(SHOT_STORES[3], '77', None, '46')])     # LD B,(HL): its flags live on to the caller; B is POPped
KINDS = {0xCA77: 'plot', 0xD96E: 'shot', 0x951D: 'bend', 0x944A: 'b2', 0xABAF: 'clr', 0xA745: 'wipe',
         0xAA56: 'attr'}
INTERIORS = tuple(a + k for a, o, op, s in GAME_SITES if op is not None for k in range(1, 3))
CMP = list(range(0, 15)) + list(range(16, 25)) + [26, 27]   # every register but R (the game never reads it), T
SPECTRUM8 = (0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE3, 0x1C, 0x1F, 0xFC, 0xFF)
# the scenery option (ULA+): palettes 0 / 1 (FLASH off: text, the front view's flashes) the Spectrum's, 2 / 3 (FLASH
# on: the scenery's tile colours and the panel) the military set. 16 entries a palette: inks 0-7, papers 0-7; Next
# 8-bit values RRRGGGBB, the proposal of 2026-11-29 (games/super_tank_simulator.md "Scenery recolour").
SCENERY = {
    'ink':          (0x00, 0x49, 0x84, 0x85, 0x70, 0x52, 0xB1, 0x96),        # FLASH, not BRIGHT
    'paper':        (0x00, 0x49, 0x84, 0x85, 0x4C, 0x52, 0xB1, 0x96),
    'bright ink':   (0x00, 0x6D, 0xA8, 0xA9, 0xD9, 0xFE, 0xF9, 0xDA),        # FLASH and BRIGHT
    'bright paper': (0x00, 0x72, 0xA8, 0xA9, 0x70, 0x97, 0xD5, 0xDA),
}
DECISIONS = {'engine': RECORD, 'start': START + ' (the tape loader entry 0x6000)',
             'figures': 'every plot of 0xCA77 and 0xD956 a sprite; Default one colour per kind from the owner\'s '
                        'sheet, black lines and holes kept, no white outline; Enhanced (menu, off) the painted sheet',
             'scenery': 'ULA as the original; option: ULA+ military palettes 2 / 3 on the tile colours and the panel',
             'packaging': 'tape blocks as Next pages 32-37; ROM LD-BYTES (0x0556) fed from them; sites at the main '
                          'block\'s load'}


def _md5(b):
    return hashlib.md5(b).hexdigest()


# ---------------------------------------------------------------------------------------------
# Inputs: the tape's blocks; the game memory as the main block leaves it
# ---------------------------------------------------------------------------------------------

def tape_blocks(tap_bytes):
    """The SCREEN$ and the main block (flag 0xFF, data only)."""
    from . import tapeset
    bl = [b for b in tapeset.data_blocks(tap_bytes, 'tap') if b and b[0] == 0xFF]
    got = [b for b in bl if len(b) - 2 in BLOCKS]
    if [len(b) - 2 for b in got] != list(BLOCKS):
        raise ValueError('unexpected tape blocks %s' % [len(b) - 2 for b in bl])
    return [bytes(b[1:-1]) for b in got]


def tape_banks(blocks):
    """{bank: 16K}: the SCREEN$ at page 32, the main block from page 33."""
    pages = {TAPE_P0: blocks[0]}
    for i in range(0, len(blocks[1]), 8192):
        pages[TAPE_P0 + 1 + i // 8192] = blocks[1][i:i + 8192]
    return {b: bytes(pages.get(2 * b, b'').ljust(8192, b'\0') + pages.get(2 * b + 1, b'').ljust(8192, b'\0'))
            for b in TAPE_BANKS}


def game_memory(blocks):
    """64K with the main block at 0x6F40 (the descriptors and the plotters as the tape has them)."""
    m = bytearray(65536)
    m[MAIN:MAIN + len(blocks[1])] = blocks[1]
    return m


def inputs(z80):
    d = os.path.dirname(os.path.abspath(z80))
    tap = open(os.path.join(d, TAP), 'rb').read()
    if _md5(tap) != TAP_MD5:
        raise ValueError('%s: not the TOSEC file (MD5 %s)' % (TAP, _md5(tap)))
    return d, tape_blocks(tap)


# ---------------------------------------------------------------------------------------------
# Figures: the plotter's pixels (0 hole, 1 black, 2 ink) and the painted colours
# ---------------------------------------------------------------------------------------------

def shape(mem, desc, sel):
    """Rows of pixel codes as the plotter draws the descriptor: ink where the picture bit is set, black where picture
    and mask are clear, a hole where the mask keeps the buffer. Flag 1: picture and mask pointers, rows backwards.
    The shot plotter (desc = SHOT): its AND / OR immediates, selector 1 = the 4-pixel alignment."""
    w = lambda a: mem[a] | mem[a + 1] << 8
    if desc == SHOT:
        if sel:
            cap, capm, mid, midm = [mem[p] for p in (0xD96B, 0xD96D, 0xD98F, 0xD98D)]
        else:
            cap, capm, mid, midm = [mem[p] for p in (0xD965, 0xD967, 0xD989, 0xD987)]
        lines = [([cap], [capm]), ([mid], [midm]), ([mid], [midm]), ([cap], [capm])]
    else:
        rev = mem[desc + 2]
        if rev not in (0, 1):
            raise ValueError('descriptor 0x%04X: flag %d' % (desc, rev))
        step = -3 if rev else 3
        pic = (w(desc + 3) if rev else desc + 3) + 72 * (1 if sel else 0)
        mask = w(desc)
        lines = [([mem[pic + y * step + x] for x in range(3)], [mem[mask + y * step + x] for x in range(3)])
                 for y in range(24)]
    out = []
    for pens, masks in lines:
        row = []
        for p, k in zip(pens, masks):
            for bit in (128, 64, 32, 16, 8, 4, 2, 1):
                row.append(2 if p & bit else 0 if k & bit else 1)
        out.append(row)
    return out


def _master(i):
    """The sheets' RGB for a Next 8-bit colour (the review sheet's own conversion)."""
    blue = (0, 3, 5, 7)[i & 3]
    return tuple(n * 255 // 7 for n in (i >> 5, i >> 2 & 7, blue))


def read_sheets(sheet_dir, mem):
    """The owner's two painted sheets (and the layout beside them) -> the colour map: per entry its kind and, for each
    ink pixel in row order, the Default and the Enhanced Next colour (two hex digits a pixel)."""
    from PIL import Image
    lay = json.load(open(os.path.join(sheet_dir, 'Super_Tank_Simulator_PAINTING_SPRITES_layout.json')))
    inv = {_master(i): i for i in range(256)}
    sheets = {m: Image.open(os.path.join(sheet_dir, lay[m])).convert('RGBA') for m in ('default', 'enhanced')}
    entries = {}
    for e in lay['entries']:
        d, s, k = e['descriptor'], e['selector'], e['kind']
        sh = shape(mem, d, s)
        x0, y0, w, h = e['views']['source']
        if (w, h) != (len(sh[0]), len(sh)):
            raise ValueError('%04X/%d: box %dx%d, shape %dx%d' % (d, s, w, h, len(sh[0]), len(sh)))
        out = {'kind': k}
        for m, im in sheets.items():
            cols = []
            for y, row in enumerate(sh):
                for x, c in enumerate(row):
                    px = im.getpixel((x0 + x, y0 + y))
                    if c == 2:
                        if px[3] != 255 or px[:3] not in inv:
                            raise ValueError('%s sheet %04X/%d (%d, %d): %s is no Next colour' % (m, d, s, x, y, px))
                        cols.append(inv[px[:3]])
                    elif c == 1 and px != (0, 0, 0, 255):
                        raise ValueError('%s sheet %04X/%d (%d, %d): a black line repainted' % (m, d, s, x, y))
                    elif c == 0 and px[3] != 0:
                        raise ValueError('%s sheet %04X/%d (%d, %d): a hole filled' % (m, d, s, x, y))
            out[m] = bytes(cols).hex()
        entries['%04X:%d' % (d, s) + (':' + k if d == SHOT else '')] = out
    return {'schema': 1, 'game': RECORD,
            'note': 'per entry (descriptor:selector; the shot plotter D956:0 / 1:kind = 0 / 4 pixels): the kind and, for '
                    'each ink pixel of the game\'s own picture in row order, two hex digits of a Next 8-bit colour '
                    '(RRRGGGBB) for Default and for Enhanced; black lines and holes come from the game',
            'sheets': {m: _md5(open(os.path.join(sheet_dir, lay[m]), 'rb').read()) for m in ('default', 'enhanced')},
            'entries': entries}


def load_colours():
    from .recolour import build_colours_path
    p = build_colours_path(os.path.join(_HERE, '..', COLOURS))
    return json.load(open(p))


def entry_list(cmap):
    """Atlas entries: figures by (descriptor, selector), then the shots (player 0 / 4 px, enemy 0 / 4 px)."""
    figs = sorted((int(k[:4], 16), int(k[5:6])) for k in cmap['entries'] if int(k[:4], 16) != SHOT)
    if len(figs) != SHOT_E:
        raise ValueError('expected %d figure entries, the map has %d' % (SHOT_E, len(figs)))
    shots = [(SHOT, 0, 'pshot'), (SHOT, 1, 'pshot'), (SHOT, 0, 'eshot'), (SHOT, 1, 'eshot')]
    out = [(d, s, cmap['entries']['%04X:%d' % (d, s)]['kind']) for d, s in figs]
    return out + shots


def _shot_colours(cmap, kind, sel):
    """A shot entry: keyed 'D956:selector:kind' (player and enemy shots share the plotter)."""
    return cmap['entries']['D956:%d:%s' % (sel, kind)]


def build_atlas(mem, cmap):
    """-> dict(patterns {entry: 512 bytes}, groups {kind: row}, pal_def, pal_enh (256 each), shotpat (512), ents)."""
    ents = entry_list(cmap)
    pix = []
    pairs = collections.OrderedDict()
    for n, (d, s, k) in enumerate(ents):
        c = _shot_colours(cmap, k, s) if d == SHOT else cmap['entries']['%04X:%d' % (d, s)]
        sh = shape(mem, d, s)
        dd, ee = bytes.fromhex(c['default']), bytes.fromhex(c['enhanced'])
        if len(dd) != sum(r.count(2) for r in sh) or len(ee) != len(dd):
            raise ValueError('%04X/%d: the colour map does not match the game\'s picture' % (d, s))
        it = iter(zip(dd, ee))
        rows = [[(next(it) if v == 2 else v) for v in r] for r in sh]
        pix.append(rows)
        ks = pairs.setdefault(k, collections.OrderedDict())
        for r in rows:
            for v in r:
                if isinstance(v, tuple):
                    ks[v] = 1
    # palette rows: kinds joined (in the sheet's order) while their colour pairs fit 14 (0 clear, 1 black)
    groups, rows_pairs = {}, []
    for k, ps in pairs.items():
        for g, gp in enumerate(rows_pairs):
            if len(set(gp) | set(ps)) <= 14:
                for p in ps:
                    if p not in gp:
                        gp.append(p)
                groups[k] = g
                break
        else:
            if len(ps) > 14:
                raise ValueError('%s: %d colour pairs, at most 14 fit a 4-bit row' % (k, len(ps)))
            rows_pairs.append(list(ps))
            groups[k] = len(rows_pairs) - 1
    if len(rows_pairs) > 16:
        raise ValueError('%d palette rows needed' % len(rows_pairs))
    pal_def, pal_enh = bytearray(256), bytearray(256)
    for g, gp in enumerate(rows_pairs):
        for i, (dv, ev) in enumerate(gp):
            pal_def[g * 16 + 2 + i], pal_enh[g * 16 + 2 + i] = dv, ev
    patterns = {}
    shotpat = bytearray(512)
    for n, (d, s, k) in enumerate(ents):
        gp = rows_pairs[groups[k]]
        rows = pix[n]
        val = lambda v: 0 if v == 0 else 1 if v == 1 else 2 + gp.index(v)
        img = [[val(v) for v in r] for r in rows]
        if d == SHOT:
            p = bytearray(128)
            for y, r in enumerate(img):
                for x, v in enumerate(r):
                    p[y * 8 + x // 2] |= v << (4 if x % 2 == 0 else 0)
            shotpat[(n - SHOT_E) * 128:(n - SHOT_E + 1) * 128] = p
            continue
        out = bytearray(512)
        for q, (qx, qy) in enumerate(((0, 0), (16, 0), (0, 16), (16, 16))):
            for y in range(16):
                for x in range(16):
                    sx, sy = qx + x, qy + y
                    v = img[sy][sx] if sy < 24 and sx < 24 else 0
                    out[q * 128 + y * 8 + x // 2] |= v << (4 if x % 2 == 0 else 0)
        patterns[n] = bytes(out)
    return dict(ents=ents, patterns=patterns, groups=groups, rows=rows_pairs, pal_def=bytes(pal_def),
                pal_enh=bytes(pal_enh), shotpat=bytes(shotpat), pix=pix)


def hash_table(ents):
    """-> (K, 1024 bytes): open addressing from slot (lo + hi * K) & 255 (the next slot on a clash), each slot lo, hi,
    entry (selector 0), entry (selector 1); an empty slot is 0, 0 (no descriptor lives at 0x0000). K: the
    multiplier with the shortest longest probe."""
    descs = sorted({d for d, s, k in ents if d != SHOT})
    best = None
    for K in range(1, 256):
        used, longest = set(), 0
        for d in descs:
            h, n = (d & 255) + (d >> 8) * K & 255, 1
            while h in used:
                h, n = (h + 1) & 255, n + 1
            used.add(h)
            longest = max(longest, n)
        if best is None or longest < best[0]:
            best = (longest, K)
    K = best[1]
    t = bytearray(b'\0\0\xff\xff' * 256)
    slot = {}
    for d in descs:
        h = (d & 255) + (d >> 8) * K & 255
        while t[h * 4] or t[h * 4 + 1]:
            h = (h + 1) & 255
        t[h * 4], t[h * 4 + 1] = d & 255, d >> 8
        slot[d] = h
    for n, (d, s, k) in enumerate(ents):
        if d != SHOT:
            t[slot[d] * 4 + 2 + (1 if s else 0)] = n
    for h in range(256):                  # a descriptor with no second picture: selector 1 shows the first
        if t[h * 4 + 3] == 255 and t[h * 4 + 2] != 255:
            t[h * 4 + 3] = t[h * 4 + 2]
    return K, bytes(t)


def ula_plus():
    """64 ULA+ entries (GGGRRRBB): palettes 0 / 1 the Spectrum's colours, 2 / 3 the scenery set."""
    def grb(v):
        return (v >> 2 & 7) << 5 | (v >> 5) << 2 | v & 3
    out = bytearray(64)
    for clut in range(4):
        for i in range(8):
            if clut < 2:
                ink = paper = SPECTRUM8[8 * clut + i]
            else:
                b = 'bright ' if clut == 3 else ''
                ink, paper = SCENERY[b + 'ink'][i], SCENERY[b + 'paper'][i]
            out[clut * 16 + i], out[clut * 16 + 8 + i] = grb(ink), grb(paper)
    return bytes(out)


# ---------------------------------------------------------------------------------------------
# Painted scenery (option 'painted'): the owner's painted tiles, panel and font on Layer 2
# ---------------------------------------------------------------------------------------------

PAINT = {'tiles': ('Super_Tank_Simulator_SCENERY_TILES_PAINTED.png', '790b00833aaa08585b5ddb09354a417d'),
         'panel': ('Super_Tank_Simulator_HUD_PAINTED.png', '4e597b0393394469fec0fbb1043afe38'),
         'font': ('Super_Tank_Simulator_HUD_FONT_PAINTED.png', 'b11758175b69a493c0bb3483544d47be'),
         'tiles_layout': ('Super_Tank_Simulator_SCENERY_TILES_layout.json', 'cc27a4fc3633dab156346379a3896b14'),
         'hud_layout': ('Super_Tank_Simulator_HUD_layout.json', '21f3fae0746b0de3c08f118e8b37df6b')}
L2A, L2B, SHPG, TPG0, FONTPG = 24, 27, 60, 64, 71     # Layer 2 banks, the shadow's and the art's pages
PACK_BANK, PACK_PAGE, PACK_BUF = 36, 72, 74     # the reader (bank 36's lower page, every build lists bank 36), its buffer
PACK_SYSTEM, PACK_GAME_ID = 'spectrum-next', 'super-tank-simulator-1989'       # nxc-common catalogue/zx-spectrum.json
PACK_FITS, PACK_CODEC = 'super-tank-simulator.scenery.1', 'nxc.super-tank-simulator-scenery-zx0@1'
PACK_TOGGLE, PACK_KEY = 'Painted scenery', 1    # the entry: kind 0 (a place), number 1
PK_TABLES, PK_TABLEN = 0x7200, 0x7990 - 0x7200  # page 27's painting tables (TIDX, LVSEC, L2PAL), in the entry
PK_PAGES = tuple(range(48, 60)) + tuple(range(TPG0, FONTPG + 1))    # the pages an entry may fill
# the hooks the painted build adds: (addr, original hex, opcode, hook symbol)
PAINT_SITES = [(0x9AB0, 'eda0eb', 0xC3, 't_tile'), (0xCCFF, '21bb6c', 0xC3, 't_vsh'),
               (0xCC8D, '211a6d', 0xC3, 't_shr'), (0xCBEF, '21705f', 0xC3, 't_shl'),
               (0xCBFA, '545d1b', 0xC3, 't_rld'), (0xA419, '4f3a4b', 0xC3, 't_txt'),
               (0xA3B5, 'd5e522', 0xC3, 't_chr'), (0x946E, 'f3ed73', 0xC3, 't_bst'),
               (0xA8D9, 'dde5dd', 0xC3, 't_wcopy')]
PAINT_KINDS = {0x9AB0: 'tile', 0xCCFF: 'vsh', 0xCC8D: 'shr', 0xCBEF: 'shl', 0xCBFA: 'rld', 0xA3B5: 'chr',
               0x946E: 'bst'}           # 0xA419 (txt) runs only inside 0xA3B5, 0xA8D9 (a wipe's rows) inside 0xA745


def _rgb333(p):
    steps = tuple(i * 255 // 7 for i in range(8))
    if p[3] != 255 or any(v not in steps for v in p[:3]):
        raise ValueError('painting: %s is no RGB333 colour' % (p,))
    return tuple(steps.index(v) for v in p[:3])


def read_painting(ref_dir):
    """The owner's three painted masters (and the export's two layouts) -> dict(palette [RGB333, index 1 on; 0 is
    see-through], sections [{levels, tiles {tile: 64 indexes}}], panel (256 x 192 indexes, 0 in the play window),
    font {code: 64 indexes})."""
    from PIL import Image
    path = {k: os.path.join(ref_dir, f) for k, (f, m) in PAINT.items()}
    for k, (f, m) in PAINT.items():
        if _md5(open(path[k], 'rb').read()) != m:
            raise ValueError('%s: not the approved painting (MD5 %s)' % (f, m))
    lay, hud = json.load(open(path['tiles_layout'])), json.load(open(path['hud_layout']))
    im = {k: Image.open(path[k]).convert('RGBA') for k in ('tiles', 'panel', 'font')}
    raw = {'sections': [], 'font': {}}
    colours = set()
    for s in lay['sections']:
        tiles = {}
        for t in s['tiles']:
            x0, y0 = t['box'][:2]
            tiles[t['tile']] = [_rgb333(im['tiles'].getpixel((x0 + x, y0 + y))) for y in range(8) for x in range(8)]
            colours.update(tiles[t['tile']])
        raw['sections'].append({'levels': s['levels'], 'tiles': tiles})
    panel = []
    for y in range(192):
        for x in range(256):
            p = im['panel'].getpixel((x, y))
            inside = 8 <= x < 168 and 16 <= y < 160
            if p[3] == 0 and inside:
                panel.append(None)
            elif p[3] == 0 or inside:
                raise ValueError('painting: the panel\'s see-through window is not the play area (%d, %d)' % (x, y))
            else:
                panel.append(_rgb333(p))
    colours.update(c for c in panel if c)
    for g in hud['font']['glyphs']:
        x0, y0 = g['box'][:2]
        raw['font'][g['code']] = [_rgb333(im['font'].getpixel((x0 + x, y0 + y))) for y in range(8) for x in range(8)]
        colours.update(raw['font'][g['code']])
    palette = [None] + sorted(colours)
    if len(palette) > 64:
        raise ValueError('painting: %d colours, the Layer 2 palette here holds 63' % (len(palette) - 1))
    if any(r == 7 and g == 0 and b >= 6 for r, g, b in colours):
        raise ValueError('painting: a colour is the see-through 0xE3')
    ix = {c: i for i, c in enumerate(palette) if c}
    return {'palette': palette,
            'sections': [{'levels': s['levels'], 'tiles': {t: bytes(ix[c] for c in p) for t, p in s['tiles'].items()}}
                         for s in raw['sections']],
            'panel': bytes(ix[c] if c else 0 for c in panel),
            'font': {k: bytes(ix[c] for c in p) for k, p in raw['font'].items()}}


def _pack(data):
    """ZX0, the format the hooks' decoder reads (the compressor the .nxc packager uses)."""
    import subprocess
    import tempfile
    from . import nxcout
    exe = os.path.join(nxcout.zx0_dir(), 'zx0.exe' if os.name == 'nt' else 'zx0')
    with tempfile.TemporaryDirectory() as tmp:
        a, b = os.path.join(tmp, 'a'), os.path.join(tmp, 'b')
        open(a, 'wb').write(data)
        subprocess.run([exe, '-f', a, b], check=True, capture_output=True)
        return open(b, 'rb').read()


def paint_pages(paint):
    """The pages the hooks unpack: {page: 8K}: the sections' tiles (slot k = the k-th tile in number order, 64 bytes
    each), the panel in both Layer 2 buffers, the font ((code - 0x20) * 64)."""
    out = {}
    for s, sec in enumerate(paint['sections']):
        pg = bytearray(8192)
        for k, t in enumerate(sorted(sec['tiles'])):
            pg[k * 64:k * 64 + 64] = sec['tiles'][t]
        out[TPG0 + s] = bytes(pg)
    for b in (L2A, L2B):
        for i in range(6):
            out[2 * b + i] = paint['panel'][i * 8192:(i + 1) * 8192]
    font = bytearray(8192)
    for code, g in paint['font'].items():
        if not 0x20 <= code < 0x80:
            raise ValueError('painting: glyph %d outside the font page' % code)
        font[(code - 0x20) * 64:(code - 0x20) * 64 + 64] = g
    out[FONTPG] = bytes(font)
    return out


def paint_tables(paint):
    """-> (page 27's tables {address: bytes}, the pack's entry): TIDX (a section's tile -> slot + 1), LVSEC (level ->
    section), L2PAL (64 x 2: RRRGGGBB, then the blue's low bit); the entry (codec nxc.super-tank-simulator-scenery-zx0@1,
    asm/super_tank_simulator_hooks.asm "The picture pack's reader"): n, page 27's 0x7200-0x798F, n x (page, offset,
    length) and the ZX0 streams of paint_pages (one stream for a page like another: the two Layer 2 buffers)."""
    tidx, lvsec = bytearray(7 * 256), bytearray(b'\xff' * 16)
    for s, sec in enumerate(paint['sections']):
        for k, t in enumerate(sorted(sec['tiles'])):
            tidx[s * 256 + t] = k + 1
        for lv in sec['levels']:
            lvsec[lv] = s
    pal = bytearray(128)
    pal[0], pal[1] = 0xE3, 0x01
    for i, c in enumerate(paint['palette'][1:], 1):
        r, g, b = c
        pal[2 * i], pal[2 * i + 1] = r << 5 | g << 2 | b >> 1, b & 1
    tables = {'TIDX': bytes(tidx), 'LVSEC': bytes(lvsec), 'L2PAL': bytes(pal)}
    return tables, paint_entry(paint_pages(paint), tables)


def paint_entry(pages, tables):
    """{page: 8K} and page 27's tables -> the pack's entry (paint_tables)."""
    order = sorted(pages.items())
    if not 1 <= len(order) <= 32 or any(pg not in PK_PAGES for pg, _ in order):
        raise ValueError('the painting fills pages %s: 1 to 32 of %s' % ([pg for pg, _ in order], PK_PAGES))
    area = bytearray(PK_TABLEN)
    for k, a in (('TIDX', 0x7200), ('LVSEC', 0x7900), ('L2PAL', 0x7910)):
        area[a - PK_TABLES:a - PK_TABLES + len(tables[k])] = tables[k]
    at = 1 + PK_TABLEN + 5 * len(order)
    place, body = {}, bytearray()
    for pg, data in order:              # a page like another (the two Layer 2 buffers) shares its stream
        if data not in place:
            z = _pack(data)
            place[data] = (at + len(body), len(z))
            body += z
    head = bytearray([len(order)]) + area
    for pg, data in order:
        off, n = place[data]
        if (off & 0x1FFF) + n > 0x4000:
            raise ValueError('page %d\'s stream ends past the page after its first' % pg)
        head += bytes([pg]) + off.to_bytes(2, 'little') + n.to_bytes(2, 'little')
    entry = bytes(head) + bytes(body)
    if len(entry) >= 65536:
        raise ValueError('the entry is %d bytes: the reader loads below 64K' % len(entry))
    return entry


def entry_decode(entry):
    """The pack's entry -> (page 27's 0x7200-0x798F, {page: 8K}) as the reader leaves them (ZX0 unpacked here)."""
    from .nxc import unzx0
    n = entry[0]
    area = entry[1:1 + PK_TABLEN]
    pages = {}
    for k in range(n):
        d = 1 + PK_TABLEN + 5 * k
        pg, off, ln = entry[d], int.from_bytes(entry[d + 1:d + 3], 'little'), int.from_bytes(entry[d + 3:d + 5], 'little')
        out = unzx0(entry[off:off + ln])
        if len(out) != 8192:
            raise ValueError('page %d: %d bytes unpacked' % (pg, len(out)))
        pages[pg] = bytes(out)
    return bytes(area), pages


def picture_pack(paint):
    """-> (the .nxb's bytes, [what its entry is made from]): one entry, kind 0 number 1, in codec
    nxc.super-tank-simulator-scenery-zx0@1, checked at every stage of the check table (nexclash/nxb.py build)."""
    from . import nxb
    entry = paint_tables(paint)[1]
    made = [dict(key=nxb.key(nxb.KIND_PLACE, PACK_KEY), kind=nxb.KIND_PLACE, number=PACK_KEY,
                 what='the painted scenery tiles (7 sections), the panel and score strip, the font, with their colours',
                 **{'from': paint.get('sources') or [dict(file=f, md5=m) for k, (f, m) in sorted(PAINT.items())]})]
    if len(entry) > 8 * 8192 - 1:
        raise ValueError('the painting is more than the reader\'s buffer holds')
    return nxb.build(PACK_SYSTEM, PACK_GAME_ID, PACK_FITS, PACK_CODEC, {made[0]['key']: entry}, made)


# ---------------------------------------------------------------------------------------------
# The recipe both ways: what a recipe's export gives back (IMPORTED), the recipe itself
# ---------------------------------------------------------------------------------------------

IMPORTED = {}       # NEXCLASH_ASSETS_FROM=<a recipe's export>: the builds are made from these, not the sheets
ASSET_LEN = {'figures': SHOT_E * 512, 'shot-patterns': 512, 'palette-default': 256, 'palette-enhanced': 256,
             'scenery-palette': 64}
SCENERY_ASSET = 'painted-scenery'


def paint_from_entry(area, pages):
    """The pack's entry, decoded (page 27's tables, {page: 8K}) -> the painting as read_painting gives it: what the
    builds, the pack and the verifier's model are made from. Every font slot is kept (an unpainted one is zeros, as
    the model draws a glyph it lacks)."""
    tidx, lvsec, pal = area[:1792], area[1792:1808], area[1808:1936]
    secs = sorted(p - TPG0 for p in pages if TPG0 <= p < FONTPG)
    if secs != list(range(len(secs))) or any(pages[2 * L2A + i] != pages[2 * L2B + i] for i in range(6)):
        raise ValueError('the entry\'s pages are not the painting\'s')
    sections = []
    for sct in secs:
        tiles = {t: pages[TPG0 + sct][(tidx[sct * 256 + t] - 1) * 64:tidx[sct * 256 + t] * 64]
                 for t in range(256) if tidx[sct * 256 + t]}
        sections.append({'levels': [lv for lv in range(16) if lvsec[lv] == sct], 'tiles': tiles})
    palette = [None] + [(pal[2 * i] >> 5, (pal[2 * i] >> 2) & 7, (pal[2 * i] & 3) << 1 | (pal[2 * i + 1] & 1))
                        for i in range(1, 64)]
    font = {c: pages[FONTPG][(c - 0x20) * 64:(c - 0x1F) * 64] for c in range(0x20, 0x80)}
    return {'palette': palette, 'sections': sections, 'font': font,
            'panel': b''.join(pages[2 * L2A + i] for i in range(6))}


def art(ref_dir, blocks):
    """-> (atlas, paint): from the owner's sheets and painting, or each asset a recipe's export gave back (IMPORTED)."""
    atlas = build_atlas(game_memory(blocks), load_colours())
    if 'figures' in IMPORTED:
        if sorted(atlas['patterns']) != list(range(SHOT_E)):
            raise ValueError('the atlas\'s figures are not entries 0-%d' % (SHOT_E - 1))
        f = IMPORTED['figures']
        atlas['patterns'] = {n: f[n * 512:(n + 1) * 512] for n in range(SHOT_E)}
    for key, k in (('shot-patterns', 'shotpat'), ('palette-default', 'pal_def'), ('palette-enhanced', 'pal_enh')):
        if key in IMPORTED:
            atlas[k] = IMPORTED[key]
    if SCENERY_ASSET in IMPORTED:
        paint = paint_from_entry(*IMPORTED[SCENERY_ASSET])
        paint['sources'] = IMPORTED.get('sources', [])
    else:
        paint = read_painting(ref_dir)
    return atlas, paint


def import_recipe(folder):
    """IMPORTED from a recipe's export in folder (recipe.nxcr beside the files) -> how many assets were read back."""
    from . import recipe_codecs
    doc = json.load(open(os.path.join(folder, 'recipe.nxcr')))
    every = dict(doc['assets'], **doc.get('pending_assets', {}))
    IMPORTED.clear()
    n = 0
    for key, a in every.items():
        if a['codec'] == 'nxc.spectrum-loading-screen@1':
            continue                            # the player's own tape's SCREEN$: not in the patch
        path = os.path.join(folder, a['file'])
        IMPORTED[key] = recipe_codecs.import_file(a, path)
        if key == SCENERY_ASSET:
            IMPORTED['sources'] = [dict(file=a['file'], sha256=hashlib.sha256(open(path, 'rb').read()).hexdigest())]
        n += 1
    for key, length in ASSET_LEN.items():
        if len(IMPORTED.get(key, b'')) != length:
            raise ValueError('the recipe\'s export has no %s of %d bytes' % (key, length))
    if SCENERY_ASSET not in IMPORTED:
        raise ValueError('the recipe\'s export has no picture pack entry')
    return n


def recipe(patch, atlas, pack_name, pack_made, game):
    """What the .nxcr says beyond what nxcr.create reads from the patch: -> dict(descriptions, declarations, pending,
    coverage). patch: the finished .nxc; pack_name: the .nxb beside it; pack_made: what its entry is made from; game:
    the player's .tap (its SCREEN$ block's digest for the loading screen's preview)."""
    from . import nxc
    y = {k: int(v, 16) for k, v in load_profile()['painted_hooks']['syms'].items()}
    stream = {e['name'].decode('ascii'): e['stream'] for e in nxc.sets(patch)}
    span = lambda bank, offset, length: dict(bank=bank, offset=offset, length=length)
    pages = sorted({ATLAS_P0 + n // 16 for n in atlas['patterns']})
    fig_spans = [span(p // 2, (p & 1) * 8192, 512 * sum(1 for n in atlas['patterns'] if ATLAS_P0 + n // 16 == p))
                 for p in pages]
    hp = lambda key, n: [span(HP // 2, HP_OFF[key], n)]
    verification = ('Replayed against the original game\'s recordings at every hook (nexclash super_tank_simulator.'
                    'verify: registers, memory, every figure\'s pixels, every shown sprite; with Painted scenery the '
                    'shadow and both Layer 2 buffers against an independent model) and unit tests on the paths the '
                    'recordings do not reach.')
    hook = lambda label, effect, binding, text, mapped=None: dict(
        label=label, effect=effect, binding=binding, description=text, verification=verification,
        **({'mapped': mapped} if mapped else {}))
    figures = {
        'figures': dict(label='Every figure the game draws (85 atlas entries): four 16 x 16 sprite patterns each, at 4 '
                              'bits, a palette row per figure kind (0 see-through, 1 black)', kind='sprites',
                        access='editable', file='figures.png', codec='nxc.next-patterns-4bpp@1',
                        params=dict(entries=SHOT_E, layout='entry n at page %d + n / 16, (n %% 16) * 512' % ATLAS_P0),
                        spans=fig_spans),
        'shot-patterns': dict(label='The four shots (player and enemy, two alignments): sprite patterns at 4 bits',
                              kind='sprites', access='editable', file='shot-patterns.png',
                              codec='nxc.next-patterns-4bpp@1', params=dict(entries=4), spans=hp('SHOTPAT', 512)),
    }
    pal8 = lambda key, label, at: {key: dict(label=label, kind='palettes', access='editable', file=key + '.png',
                                             codec='nxc.next-palette-8bit@1', params=dict(colours=256),
                                             spans=hp(at, 256))}
    descriptions = {
        'Enhanced': 'The owner\'s painted figures: olive tanks, camouflaged aircraft, soldiers and guns in military '
                    'colours, shaded explosions (palette-enhanced, the sprite palette the hook page loads when the '
                    'option byte OPT_ENH is 1). Off by default.',
        PACK_TOGGLE: 'The owner\'s painting on Layer 2 behind the play, scrolling with the game, with the panel and '
                     'the score strip painted too (painted-scenery, read at start-up from the .nxb picture pack beside '
                     'the patch). Its own hooks (the painted build of asm/super_tank_simulator_hooks.asm) mirror the '
                     'game\'s back buffer; without the pack, or with another, the game plays as the default build. '
                     'Off by default.',
    }
    for o, (bs, label, text) in CHEATS.items():
        descriptions[label] = '%s; checked in play on the original. Written by the installer over its original byte ' \
                              '(the option byte at the hook page\'s 0x%02X).' % (text, HP_OFF['OPT'] + OPTIONS.index(o))
    declarations = {
        'hooks': hook('The figures as sprites', 'display', 'base',
                      'The alt ROM feeder at 0x0556 copies the tape\'s blocks from the player\'s file and installs the '
                      'game sites (the masked plotter 0xCA77, the shot plotter 0xD96E, the blit\'s end 0x951D, the '
                      'menu copier 0x944A, the buffer clear 0xABAF, the wipe 0xA745, the tile colours 0xAA56): every '
                      'figure is a hardware sprite from the atlas, in the default colours (palette-default).',
                      dict(figures, **pal8('palette-default', 'The figures\' default colours: sprite palette 0, a row '
                                                              'of 16 for each figure kind', 'PAL_DEF'))),
        'enhanced-colours': hook('The painted figures', 'display', 'Enhanced',
                                 'The sprite palette the installer loads with Enhanced colours.',
                                 pal8('palette-enhanced', 'The figures\' Enhanced colours (the owner\'s painted sheet): '
                                                          'sprite palette 0, a row of 16 for each figure kind',
                                      'PAL_ENH')),
        'military-scenery': hook('Military scenery (not on the menu)', 'display', 'base',
                                 'The approved recolour of the scenery, the panel and the score strip as ULA+ palettes '
                                 '(option byte 0x%02X; 1.0\'s menu line, which Painted scenery took the place of: the '
                                 'menu holds four).' % (HP_OFF['OPT'] + 1),
                                 {'scenery-palette': dict(label='Scenery and panel ULA+ ink and paper palettes',
                                                          kind='palettes', access='editable',
                                                          file='scenery-palette.png', codec='nxc.ula-plus-palette@1',
                                                          params={}, spans=hp('ULAP', 64))}),
        'painted-hooks': hook('Painted scenery\'s hooks', 'display', PACK_TOGGLE,
                              'The painted build: t_tile, t_vsh, t_shr, t_shl, t_rld, t_txt, t_chr, t_bst and t_wcopy '
                              'queue every tile draw, scroll, text byte and wipe for the shadow (pages 60-63), replayed '
                              'into the hidden Layer 2 buffer at the blit; installed only when the painting was read '
                              '(P_ON).'),
        'setup': hook('Set-up (s_pack, the stub at 0x%04X)' % y['s_pack'], 'other', PACK_TOGGLE,
                      'The painting read from the pack through the shared reader (bank 36, 0xE000 at slot 7; INF1 nxb): '
                      'the tiles into pages 64-70, the panel into both Layer 2 buffers, the font into page 71, page '
                      '27\'s tables; then P_ON 1, or P_ON 0 and the site table cut before the painted sites.'),
        'loading-screen': hook('Loading screen', 'display', 'base', 'The tape\'s own SCREEN$ from the player\'s file, '
                               'shown while the patch applies (build_screen 191): not carried in the patch.',
                               {'loading-screen': dict(label='Loading screen shown during patching',
                                                       kind='loading-screens', access='preview',
                                                       file='loading-screen.png',
                                                       codec='nxc.spectrum-loading-screen@1',
                                                       params=dict(source='first-original', offset=SCREEN_OFFSET,
                                                                   sha256={'target-0': hashlib.sha256(
                                                                       game[SCREEN_OFFSET:SCREEN_OFFSET + 6912])
                                                                       .hexdigest()}), spans=[])}),
    }
    pending = {}
    for m in pack_made:
        pending[SCENERY_ASSET] = dict(
            label='The painted scenery: the panel and score strip (both Layer 2 buffers), the seven tile sections, the '
                  'font, their colours and the tile and level tables', kind='playfields',
            view='set-%d' % stream[PACK_TOGGLE], access='editable', owner=stream[PACK_TOGGLE],
            file='painted-scenery.png', codec=PACK_CODEC, requires=['nxcr.pack-entry@1'], spans=[],
            params=dict(pack=pack_name, key='0x%08X' % m['key'], offset=m['offset'], length=m['length'],
                        crc32=m['crc32'], sources=m['from']))
    enh = stream[COLOUR_SET[0]]
    for key, view, owner in (('palette-default', 'base', 'base'),      # one-byte palettes: no nxc tools codec yet
                             ('palette-enhanced', 'set-%d' % enh, enh)):
        for f in declarations.values():
            a = (f.get('mapped') or {}).pop(key, None)
            if a:
                pending[key] = dict(a, view=view, owner=owner)

    def coverage(sets, cov):
        names = {x['name'] for x in sets}
        cov = dict(cov, sprites='complete', options='complete', palettes='complete')
        if PACK_TOGGLE in names:
            cov['playfields'] = 'complete'
        return cov
    return dict(descriptions=descriptions, declarations=declarations, pending=pending, coverage=coverage)


def site_table(syms, sites=GAME_SITES):
    """The installer's table: DW addr / DB n / n original / n new ... DW 0."""
    t = bytearray()
    for a, old, op, sym in sites:
        o = bytes.fromhex(old)
        new = bytes.fromhex(sym) if op is None else bytes([op]) + syms[sym].to_bytes(2, 'little')
        t += a.to_bytes(2, 'little') + bytes([len(o)]) + o + new[:len(o)]
    return bytes(t) + b'\0\0'


# ---------------------------------------------------------------------------------------------
# The patch and the build
# ---------------------------------------------------------------------------------------------

class STSPatch:
    """plain=True: the same start and feeder, an empty site table (the game as it is, no sprites)."""

    def __init__(self, blocks, atlas, plain=False, prof=None, rom_code=None, hp_code=None, sites=None,
                 options=(), paint=None, pack_path=None):
        from .build import rom48
        self.prof = prof or load_profile()
        self.painted = 'painted' in options and not plain
        h = self.prof['painted_hooks' if self.painted else 'hooks']
        if sites is None:
            sites = GAME_SITES + PAINT_SITES if self.painted else GAME_SITES
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code = rom_code or bytes.fromhex(h['rom'])
        self.hp_code = hp_code or bytes.fromhex(h['hp'])
        self.stub_extra = bytes.fromhex(h['setup'])
        self.setup_call = 0xD000
        self.hook_page_data = b''
        self.plain = plain
        self.options = tuple(options)
        self.name = ('Super Tank Simulator: %s (tape start, ROM LD-BYTES fed, sites at the main block)%s'
                     % ('the original renderer' if plain else 'the figures as hardware sprites',
                        ''.join(' +' + o for o in self.options)))
        self.regblock = ROM_ORG + len(self.rom_code)
        if self.regblock + 20 > 0x3D00:
            raise ValueError('ROM hooks too long')
        rom = rom48()
        if any(b != 0xFF for b in rom[ROM_ORG:self.regblock + 20]):
            raise ValueError('alt ROM hook range is not free in the 48K ROM')
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (0x2000, 0x4000)
        page = bytearray(rom[0x2000:0x4000])
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        self.page = bytes(page)
        low = bytearray(rom[:0x2000])
        low[LDBYTES:LDBYTES + 3] = bytes([0xC3]) + self.syms['t_feed'].to_bytes(2, 'little')
        self.altrom_low = (ALT_PAGE + 1, bytes(low))
        self.game_sites = [] if plain else [(a, bytes.fromhex(o), bytes.fromhex(s) if op is None else
                                             bytes([op]) + self.syms[s].to_bytes(2, 'little'))
                                            for a, o, op, s in sites]
        self.hp = bytes(self._hook_page(atlas, [] if plain else sites))
        self.p27, self.paint, self.pack_path = bytes(8192), paint, pack_path
        self.pack = self.pack_made = None
        if self.painted:                # page 27: the code; its painting tables come from the pack (p27_read)
            if paint is None:
                raise ValueError('the painted build needs the painting (read_painting)')
            p27 = bytearray(8192)
            code = bytes.fromhex(h['p27'])
            if len(code) > PK_TABLES - 0x6000 or any(self.syms[k] - 0x6000 < len(code) for k in ('TIDX', 'LVSEC', 'L2PAL')):
                raise ValueError('page 27\'s code runs into its painting tables')
            p27[:len(code)] = code
            self.p27 = bytes(p27)
            self.pack, self.pack_made = picture_pack(paint)
        self.extra_banks = {12: self.page + bytes(low), 13: self.hp + self.p27}
        if not plain:                   # every build lists bank 36 (a toggle may change only banks all builds list)
            self.extra_banks[PACK_BANK] = (self.pack_page() if self.painted else bytes(8192)) + bytes(8192)
        self.extra_banks.update(tape_banks(blocks))
        self.atlas_pages = {}
        for n, data in atlas['patterns'].items():
            p, off = ATLAS_P0 + n // 16, (n % 16) * 512
            pg = self.atlas_pages.setdefault(p, bytearray(8192))
            pg[off:off + 512] = data
        for p, data in self.atlas_pages.items():
            b = p // 2
            cur = bytearray(self.extra_banks.get(b, bytes(16384)))
            cur[(p & 1) * 8192:(p & 1) * 8192 + 8192] = data
            self.extra_banks[b] = bytes(cur)
        self.main = blocks[1]
        self.atlas = atlas
        self.sites = []
        self.uses_printer_buffer = True         # NEXLOAD's printer buffer put back by the stub (the start state's)
        self.keep_printer_buffer = True
        self.tail_addr = TAIL_ADDR
        self.max_tail = 256

    def _hook_page(self, atlas, sites):
        o = HP_OFF
        hp = bytearray(8192)
        K, table = hash_table(atlas['ents'])
        hp[o['HKEY']] = K
        hp[o['HASH']:o['HASH'] + 1024] = table
        for n, (d, s, k) in enumerate(atlas['ents']):
            a = o['ATLAS'] + n * 4
            hp[a], hp[a + 1], hp[a + 2] = ATLAS_P0 + n // 16, (n % 16) * 2, atlas['groups'][k] << 4
        hp[o['SLOTE']:o['SLOTE'] + 32] = b'\xfe' + b'\xff' * 31
        tbl = site_table(self.syms, sites)
        if len(tbl) > 0x200:
            raise ValueError('site table too long')
        hp[o['SITES']:o['SITES'] + len(tbl)] = tbl
        hp[o['SHOTPAT']:o['SHOTPAT'] + 512] = atlas['shotpat']
        hp[o['PAL_DEF']:o['PAL_DEF'] + 256] = atlas['pal_def']
        hp[o['PAL_ENH']:o['PAL_ENH'] + 256] = atlas['pal_enh']
        hp[o['ULAP']:o['ULAP'] + 64] = IMPORTED.get('scenery-palette') or ula_plus()
        code0 = self.syms['hp_code'] - HP_BASE
        if code0 != o['CODE']:
            raise ValueError('hook page code at 0x%04X' % self.syms['hp_code'])
        hp[code0:code0 + len(self.hp_code)] = self.hp_code
        for opt in self.options:
            hp[o['OPT'] + OPTIONS.index(opt)] = 1
        if self.painted:                # where s_pack cuts the table when there is no painting (P_ON 0)
            game = [x for x in sites if x not in PAINT_SITES]
            if [x for x in sites if x in PAINT_SITES] and sites[:len(game)] == game:
                at = HP_BASE + o['SITES'] + len(site_table(self.syms, game)) - 2
                hp[self.syms['P_SPLIT'] - HP_BASE:self.syms['P_SPLIT'] - HP_BASE + 2] = at.to_bytes(2, 'little')
        return hp

    def pack_page(self):
        """Bank 36's lower page with Painted scenery: the reader (asm/lib/nxb_reader.asm), its CRC-32 tables, the IDs
        of the pack it reads (game_id, fits, codec) and, in a test build only, the pack's path."""
        from . import nxb
        return bytes(nxb.reader_page(bytes.fromhex(self.prof['painted_hooks']['pack']), self.syms, 0xE000,
                                     (PACK_GAME_ID, PACK_FITS, PACK_CODEC), self.pack_path))

    def apply(self, snap):
        if snap.pc != START_PC or bytes(snap.read(a) for a in range(0x6034, 0x6037)) != b'\xcd\x56\x05':
            raise ValueError('expected the start state at the tape loader 0x%04X' % START_PC)

    def alt_image(self):
        """The alt ROM image 1 as the stub writes it: Sinclair's ROM with the feeder's jump + the hooks."""
        return self.altrom_low[1] + self.page


def p27_read(patch):
    """Page 27 as the reader leaves it with the painting: the build's code, the entry's tables (TIDX, LVSEC, L2PAL)."""
    pg = bytearray(patch.p27)
    area = entry_decode(paint_tables(patch.paint)[1])[0]
    pg[PK_TABLES - 0x6000:PK_TABLES - 0x6000 + PK_TABLEN] = area
    return pg


def hp_read(patch, on):
    """The hook page after s_pack: P_ON (on) and, with no painting, DW 0 over the first painted site."""
    hp = bytearray(patch.hp)
    y = patch.syms
    hp[y['P_ON'] - HP_BASE] = int(on)
    cut = int.from_bytes(hp[y['P_SPLIT'] - HP_BASE:y['P_SPLIT'] - HP_BASE + 2], 'little')
    if not on and cut:
        hp[cut - HP_BASE:cut - HP_BASE + 2] = b'\0\0'
    return hp


def missing_view(patch):
    """The painted build as it runs with no painting (no pack, a damaged entry, another game's pack): its own alt ROM
    and hook page, P_ON 0, the site table cut before the painted sites. Verified as the default build is (painted
    False: no Layer 2 model, no page 27, the default build's checks at every hook event)."""
    p = copy.copy(patch)
    p.painted, p.missing = False, True
    p.hp = bytes(hp_read(patch, False))
    p.game_sites = [x for x in patch.game_sites if any(x[0] == a for a, _, _, _ in GAME_SITES)]
    return p


def build(start_z80, out, blocks, atlas, plain=False, options=(), paint=None, pack_path=None):
    from . import z80tonex as zt
    patch = STSPatch(blocks, atlas, plain=plain, options=options, paint=paint, pack_path=pack_path)
    conv = zt.convert(start_z80, out, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
    data = open(out, 'rb').read()
    open(out, 'wb').write(zt.automap_off(data))
    return patch, conv


def loading_nex(nex, screen):
    head = bytearray(nex[:512])
    if head[10] != 0 or len(screen) != 6912:
        raise ValueError('expected a NEX without a screen and a 6,912-byte picture')
    head[10] = 2
    return bytes(head) + screen + nex[512:]


# ---------------------------------------------------------------------------------------------
# Boot checks: the stub to the loader entry (nextboot.check); the loader, fed, to the game entry with the sites
# ---------------------------------------------------------------------------------------------

LOADER_DEAD = ((0x5C78, 0x5C79), (0x5F00, 0x5FE8), (0xFF00, 0x10000))   # FRAMES; dead stack below the start SP
                                                                        # and below SP 0 (the loads' interrupts)


def loader_reference(ref_dir):
    """The tape loaded by SkoolKit's tap2sna (fast loading through the ROM) to the game entry 0x9045 -> RAM, regs."""
    import subprocess
    import sys
    import tempfile
    from skoolkit.snapshot import get_snapshot
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, 'ref.z80')
        cmd = [sys.executable, '-c', 'import sys; from skoolkit.tap2sna import main; main(sys.argv[1:])']
        subprocess.run(cmd + ['--start', str(ENTRY), TAP, out], check=True, capture_output=True,
                       cwd=ref_dir)     # the bare name: tap2sna reads 'C:\...' as a URL (scheme c)
        from . import z80tonex as zt
        s = zt.Z80Snapshot(out)
        return bytearray(get_snapshot(out)[0:65536]), s


def loader_check(nex, patch, ref_dir, nexload=False):
    """Boot -> the 62-byte loader -> the fed SCREEN$ and main block -> the installer -> 0x9045: all RAM as tap2sna's
    own load with the game sites written (FRAMES and the dead stack apart), registers but F and HL (the ROM's CP 1 and
    parity byte; tap2sna's fast loader leaves its own) and R. -> problems."""
    from . import nextboot
    ram, s = loader_reference(ref_dir)
    for a, old, new in patch.game_sites:
        if bytes(ram[a:a + len(old)]) != old:
            return [('reference site differs', hex(a))]
        ram[a:a + len(new)] = new
    for o in patch.options:
        if o in CHEATS:
            for a, old, new in CHEATS[o][0]:
                ram[a] = new
    st = nextboot.boot(nex, ENTRY, limit=80_000_000, nexload=nexload)
    mem, R = st['mem'], st['R']
    dead = lambda a: any(lo <= a < hi for lo, hi in LOADER_DEAD)
    bad = list(st['bad'])
    d = [a for a in range(0x4000, 0x10000) if mem[a] != ram[a] and not dead(a)]
    if d:
        bad.append(('RAM differs', len(d), [hex(a) for a in d[:6]]))
    w = lambda h, l: R[h] * 256 + R[l]
    got = [R[0], w(2, 3), w(4, 5), w(8, 9), w(10, 11), w(18, 19), w(20, 21), w(22, 23), w(16, 17), R[12], R[14],
           R[27], R[26], R[6]]
    exp = [s.a, s.bc, s.de, s.ix, s.iy, s.bc_, s.de_, s.hl_, s.a_ * 256 + s.f_, s.sp, s.i, s.im, s.iff1, 0]
    bad += [('register', i, g, e) for i, (g, e) in enumerate(zip(got, exp)) if g != e]
    if st['mmu'] != [0xFF, 0xFF, 10, 11, 4, 5, 0, 1]:
        bad.append(('MMU', st['mmu']))
    if R[1] != 0x93:
        bad.append(('F after LD-BYTES', R[1]))
    return bad


# ---------------------------------------------------------------------------------------------
# The tape start: the delivery in the start state (docs/NXC_PATCHES.md 2, three layers)
# ---------------------------------------------------------------------------------------------

FEED = 0x5E00                   # the tape start's feeder: the back buffer, which the game clears first (0xABAF)
FEED_SITE = (0x6034, 'cd5605')  # the loader's one CALL 0x0556 (from 0x6021 the SCREEN$, from 0x602E the main block)
CLEARED = 0xABBC                # after the buffer clear's LDIR (0x9045 ... CALL 0x9AFD ... CALL 0xABAF): 0x5E00-0x6F3F
TAIL = (0x5B00, 88)             # where jattree/nxc's plain .nex builds its start-up tail (0x5B00: zero in the start)
FEED_CODE = (                   # feed_code: t_feed without the speed macros and the installer, at FEED
    'f3e5c5f57a0e20fe1b28060e21fe8b2057d5dde5d1e1e579ed92507cfe203816e5c5210000010020edb0c1e17cd620670cb520e3180b'
    '7cb52807444d210000edb0ed9150ffd1dd19110000c10e01c5f108c1e126003a485ce6380f0f0fd3fec5019300c5f1c1fbc9f1c1e1b7'
    'fbc9')


def feed_code():
    """The start's own feeder (at FEED): t_feed in RAM, so TAP1 alone (the fix off: no alt ROM) loads the game. The
    loader's CALL at 0x6034 comes here (LD-BYTES's entry: IX destination, DE length, A 0xFF, carry = LOAD); the block
    by its length (D 0x1B the SCREEN$ from page TAPE_P0, D 0x8B the main block from TAPE_P0+1, else carry clear as
    t_feed's .no); each 8K page at 0x0000 through MMU slot 0, LDIR; slot 0 back to the ROM; then what LD-BYTES leaves
    (IX past the data, DE 0, H 0, AF 0x0093, AF' = A and carry, border from BORDCR, EI), as t_feed:
        di / push hl / push bc / push af / ld a,d / ld c,32 / cp 0x1B / jr z,k / ld c,33 / cp 0x8B / jr nz,no
     k: push de / push ix / pop de / pop hl / push hl
    pg: ld a,c / nextreg 0x50,a / ld a,h / cp 0x20 / jr c,last / push hl / push bc / ld hl,0 / ld bc,0x2000 / ldir /
        pop bc / pop hl / ld a,h / sub 0x20 / ld h,a / inc c / or l / jr nz,pg / jr done
  last: ld a,h / or l / jr z,done / ld b,h / ld c,l / ld hl,0 / ldir
  done: nextreg 0x50,0xFF / pop de / add ix,de / ld de,0 / pop bc / ld c,1 / push bc / pop af / ex af,af' / pop bc /
        pop hl / ld h,0 / ld a,(23624) / and 0x38 / rrca / rrca / rrca / out (0xFE),a / push bc / ld bc,0x0093 /
        push bc / pop af / pop bc / ei / ret
    no: pop af / pop bc / pop hl / or a / ei / ret
    asm/super_tank_simulator_hooks.asm t_feed is the same code with HLIB_SPEED, CALL Z,install and, in the painted
    build, CALL Z,unpack (the installer and the painted art are enhancement: SIT1). Relative jumps only."""
    code = bytes.fromhex(FEED_CODE)
    assert len(code) == 110 and code[6] == TAPE_P0 and code[12] == TAPE_P0 + 1 and code[-1] == 0xC9
    return code


def _edit_start(raw, edits, check=None):
    """A start (.z80 bytes; banks 5, 2 and 0) with [(address, bytes)] written, as nxc writes a start (start_header + whole pages)."""
    from . import nxc
    banks = {b: bytearray(v) for b, v in nxc.snapshot_of(bytes(raw), nxc.KIND_Z80).banks.items()}

    def at(a):
        bank, base = (5, 0x4000) if a < 0x8000 else (2, 0x8000) if a < 0xC000 else (0, 0xC000)
        return banks[bank], a - base
    if check:
        b, o = at(check[0])
        if bytes(b[o:o + len(check[1])]) != check[1]:
            raise ValueError('Super Tank Simulator start: unexpected code at 0x%04X' % check[0])
    for a, new in edits:
        b, o = at(a)
        b[o:o + len(new)] = new
    return nxc.start_snapshot(nxc.start_header(bytes(raw)), {b: bytes(v) for b, v in banks.items()})


def tape_start(start_z80, path=None):
    """The tape route's start (owner's three layers, 2026-12-01: TAP1 is applied with the fix on and off, SIT1 only
    with it on): super_tank_simulator-start.z80 with the delivery, feed_code at FEED and the loader's CALL 0x0556 at
    0x6034 -> CALL FEED, as nxc writes a start. The installer (t_feed's CALL Z,install) stays the build's (SIT1: the
    alt ROM). The builds keep the original start, their bytes unchanged: SIT1 puts CALL 0x0556 and FEED's original
    bytes back. A 128K state, 7FFD = 0x30 (the 48K ROM, paging locked, so the game's 48K test still finds a 48K): with the
    fix off nxc writes the banks above 7, where the feeder reads the two blocks, only for a 128K start. -> bytes."""
    raw = open(start_z80, 'rb').read()
    if _md5(raw) != START_MD5:
        raise ValueError('start state: expected %s (MD5 %s)' % (START, START_MD5))
    out = _edit_start(raw, [(FEED, feed_code()), (FEED_SITE[0], b'\xCD' + FEED.to_bytes(2, 'little'))],
                      check=(FEED_SITE[0], bytes.fromhex(FEED_SITE[1])))
    from . import nxc
    banks = {b: bytes(16384) for b in range(8)}
    banks.update({b: bytes(v) for b, v in nxc.snapshot_of(out, nxc.KIND_Z80).banks.items()})
    head = bytearray(nxc.start_header(out))
    head[34], head[35] = 3, 0x30                                        # version 2: 128K; 7FFD
    out = nxc.start_snapshot(bytes(head), banks)
    if path:
        open(path, 'wb').write(out)
    return out


def _fix_off(f, game, tstart):
    """What the .nxc writes with the fix off -> the start in it, as a .z80. ValueError unless it is the plain .nex with the
    tape start and the two blocks: a .z80 has no place for the banks the feeder reads, and the game stops at a black
    screen (1.3 as first packed, 2026-12-16). delivery_tests cannot see that: it takes the blocks from the tape."""
    from . import nxc
    got = nxc.original_with_pokes(f, game, [])
    if got[:8] != b'NextV1.2':
        raise ValueError('the .nxc with the fix off writes a .z80, without banks %s: the start is not a 128K one' % (list(TAPE_BANKS),))
    banks = nxc.nex_banks(got)
    off = nxc.start_snapshot(bytes(banks[got[139]][nxc.PLAIN_STUB_HEAD:][:nxc.START_SIZE]), banks)
    if off != tstart or any(bytes(banks.get(b, b'')) != v for b, v in tape_banks(tape_blocks(game)).items()):
        raise ValueError('the .nxc with the fix off is not the tape start and the two blocks')
    return off


class _TapeWait(Exception):
    pass


def _snap(raw):
    """A .z80 (bytes) -> z80tonex.Z80Snapshot."""
    import tempfile
    from . import z80tonex as zt
    fd, path = tempfile.mkstemp(suffix='.z80')
    with os.fdopen(fd, 'wb') as f:
        f.write(bytes(raw))
    try:
        return zt.Z80Snapshot(path)
    finally:
        os.remove(path)


def _regs_of(s):
    """A Z80Snapshot's registers in the Simulator's order."""
    from skoolkit.simulator import Simulator
    r = list(Simulator(bytearray(65536), {}).registers)
    for i, v in enumerate((s.a, s.f, s.bc >> 8, s.bc & 255, s.de >> 8, s.de & 255, s.hl >> 8, s.hl & 255,
                           s.ix >> 8, s.ix & 255, s.iy >> 8, s.iy & 255, s.sp)):
        r[i] = v
    r[14], r[15] = s.i, s.r
    for i, v in enumerate((s.a_, s.f_, s.bc_ >> 8, s.bc_ & 255, s.de_ >> 8, s.de_ & 255, s.hl_ >> 8, s.hl_ & 255), 16):
        r[i] = v
    r[24], r[26], r[27] = s.pc, s.iff1, s.im
    return r


def fed_run(ram, regs, extra, stop=ENTRY, limit=20_000_000, guard=True, fill=None):
    """48K RAM (0x4000-0xFFFF) and registers on the Next model (NextMem) with Sinclair's 48K ROM in 0000-3FFF and no
    alt ROM, extra = {page: 8K} (TAPE_P0.., as TAP1 places the blocks), from the registers' PC to PC stop. guard: a
    tape wait raises _TapeWait (PC in the ROM's LD-BYTES 0x0556-0x05E2). fill: (address, n) written 0xAA first (the
    plain .nex's tail, which stays in the game's memory). No interrupts (the expected state's FRAMES and the stack
    below SP 0 are LOADER_DEAD). -> (48K RAM, registers)."""
    from .build import rom48
    mem = NextMem(ram, rom48(), extra)
    if fill:
        for a in range(fill[0], fill[0] + fill[1]):
            mem[a] = 0xAA
    sim, _ = _machine(mem, regs, slot='feed')
    R, ops = sim.registers, sim.opcodes
    n = 0
    while R[24] != stop:
        pc = R[24]
        if guard and 0x0556 <= pc <= 0x05E2:
            raise _TapeWait('tape wait at 0x%04X' % pc)
        ops[mem[pc]]()
        n += 1
        if n > limit:
            raise _TapeWait('no 0x%04X in %d instructions (PC 0x%04X)' % (stop, limit, R[24]))
    if mem.mmu != [0xFF, 0xFF, 10, 11, 4, 5, 0, 1]:
        raise _TapeWait('MMU %s at 0x%04X' % (mem.mmu, stop))
    return mem.ram(), list(R)


def delivery_tests(start, tapes, neg=True):
    """docs/ENGINE_CONTRACT.md delivery_tests: start + TAP1 alone (no SIT1: the fix off) loads the game without a tape.
    start: the tape start (.z80 path or bytes); tapes: [the TOSEC .tap]. The start with the two blocks as pages
    TAPE_P0.. (as TAP1 places them), Sinclair's ROM and no alt ROM, from 0x6000 to ENTRY, never waiting for the tape;
    there all RAM as tap2sna's own load of the .tap to ENTRY (loader_reference: the start with both blocks written as
    the ROM leaves them) but LOADER_DEAD (FRAMES, dead stack), our own bytes (feed_code at FEED, the CALL's operand at
    0x6035) and the plain .nex's tail (0xAA here, TAIL), and every register but F, HL and R (tap2sna's fast loader
    leaves its own; the feeder the ROM's, as t_feed: loader_check). Then both run on, on the same machine, to CLEARED
    (the game's first act after its 48K test clears the buffer 0x5E00-0x6F3F): every RAM byte equal but FRAMES, dead
    stack and the tail, so the feeder and the CALL are gone before the game could read them. The tail: no recording or
    free run from ENTRY touches 0x5B00-0x5B57 (games/super_tank_simulator.md "Tape start"). Negative controls: the
    start with CALL 0x0556 back at 0x6034 (no feed) must wait for the tape; with the feeder's main-block page one off
    it must differ. -> Counter, ! = failure"""
    import collections
    tap = tapes[0]
    pages = {}
    for b, data in tape_banks(tape_blocks(open(tap, 'rb').read())).items():
        pages[2 * b], pages[2 * b + 1] = data[:8192], data[8192:]
    ram, s = loader_reference(os.path.dirname(os.path.abspath(tap)))
    exp = bytes(ram[0x4000:])
    dead = lambda a: any(lo <= a < hi for lo, hi in LOADER_DEAD)
    tail = lambda a: TAIL[0] <= a < TAIL[0] + TAIL[1]
    ours = set(range(FEED, FEED + len(feed_code()))) | {FEED_SITE[0] + 1, FEED_SITE[0] + 2}
    w = lambda R, h, l: R[h] * 256 + R[l]
    raw = start if isinstance(start, (bytes, bytearray)) else open(start, 'rb').read()

    def differs(raw_start, cleared=False):          # -> None (a tape wait) or the count of differences
        sn = _snap(raw_start)
        try:
            got, R = fed_run(b''.join(bytes(sn.banks[b]) for b in (5, 2, 0)), _regs_of(sn), pages, fill=TAIL)
        except _TapeWait:
            return None
        d = sum(1 for a in range(0x4000, 0x10000) if got[a - 0x4000] != exp[a - 0x4000]
                and not (dead(a) or tail(a) or a in ours))
        g = [R[0], w(R, 2, 3), w(R, 4, 5), w(R, 8, 9), w(R, 10, 11), w(R, 18, 19), w(R, 20, 21), w(R, 22, 23),
             w(R, 16, 17), R[12], R[14], R[27], R[26], R[24]]
        e = [s.a, s.bc, s.de, s.ix, s.iy, s.bc_, s.de_, s.hl_, s.a_ * 256 + s.f_, s.sp, s.i, s.im, s.iff1, ENTRY]
        d += sum(1 for x, y in zip(g, e) if x != y)
        if cleared:
            a1, _ = fed_run(got, R, pages, stop=CLEARED)
            a2, _ = fed_run(exp, _regs_of(s), pages, stop=CLEARED)
            d += sum(1 for a in range(0x4000, 0x10000) if a1[a - 0x4000] != a2[a - 0x4000]
                     and not (dead(a) or tail(a)))
        return d
    c = collections.Counter()
    d = differs(raw, cleared=True)
    c['delivery: the start alone to 0x%04X as the real tape (2 blocks; RAM, registers), equal after the buffer clear'
      % ENTRY if d == 0 else
      'delivery: the start alone %s!' % ('waits for the tape' if d is None else 'differs in %d places' % d)] += 1
    if neg:
        c['negative: start without the 0x6034 CALL waits for the tape'
          if differs(_edit_start(raw, [(FEED_SITE[0], bytes.fromhex(FEED_SITE[1]))])) is None
          else 'negative: start without the 0x6034 CALL loaded the game!'] += 1
        code = bytearray(feed_code())
        code[12] += 1
        d = differs(_edit_start(raw, [(FEED, bytes(code))]))
        c['negative: feeder with the main block a page off differs or fails' if d != 0
          else 'negative: feeder with the main block a page off matched!'] += 1
    return c


# ---------------------------------------------------------------------------------------------
# The verifier: every hook event of the recording, the original and the patched code from the same real state
# ---------------------------------------------------------------------------------------------

class NextMem:
    """mem[a] for a SkoolKit Simulator on a 48K Next: slot = a >> 13 into self.view; RAM page n = self.pages[n];
    slots 0 / 1 = self.rom (16K) unless a page is mapped there; the ROM is never written (self.romw counts tries)."""

    def __init__(self, ram, rom, extra=None):
        self.pages = {10: bytearray(ram[0:8192]), 11: bytearray(ram[8192:16384]), 4: bytearray(ram[16384:24576]),
                      5: bytearray(ram[24576:32768]), 0: bytearray(ram[32768:40960]),
                      1: bytearray(ram[40960:49152])}
        for p, data in (extra or {}).items():
            self.pages[p] = data if isinstance(data, bytearray) else bytearray(data)
        self.rom = [bytearray(rom[:8192]), bytearray(rom[8192:16384])]
        self.mmu = [0xFF, 0xFF, 10, 11, 4, 5, 0, 1]
        self.view = [self.rom[0], self.rom[1]] + [self.pages[p] for p in (10, 11, 4, 5, 0, 1)]
        self.romw = 0

    def map(self, slot, page):
        self.mmu[slot] = page
        if page == 0xFF and slot < 2:
            self.view[slot] = self.rom[slot]
        else:
            if page not in self.pages:
                self.pages[page] = bytearray(8192)
            self.view[slot] = self.pages[page]

    def __getitem__(self, a):
        return self.view[a >> 13][a & 0x1FFF]

    def __setitem__(self, a, v):
        s = a >> 13
        if s < 2 and self.mmu[s] == 0xFF:
            self.romw += 1
            return
        self.view[s][a & 0x1FFF] = v

    def __len__(self):
        return 65536

    def ram(self):
        return b''.join(bytes(self.pages[p]) for p in (10, 11, 4, 5, 0, 1))


def _machine(mem, regs, speed=0, slot='o', line=0, rw=False):
    """A Python simulator on mem with the Next model (hooklib.NextModel + MMU; 7FFD locked) -> (sim, model);
    reused per slot (simpool). rw: writes below 0x4000 kept (the painted build maps RAM pages at slot 0; NextMem
    still counts a write to the ROM)."""
    from skoolkit.simulator import Simulator
    from .hooklib import NextModel
    from . import simpool
    if rw:
        from .sk import _rw_simulator
        Simulator, slot = _rw_simulator(), slot + 'w'
    sim = simpool.machine(Simulator, mem, list(regs), slot)
    sim.int_active = 0      # an event runs without interrupts: no NMOS LD A,I window either (SkoolKit reads IFF as off
                            # in a frame's first 32 T; the hook's second read assumes the interrupt was taken between)

    class Model(NextModel):
        def nextreg(self, reg, v):
            super().nextreg(reg, v)
            if 0x50 <= reg <= 0x57:
                mem.map(reg - 0x50, v)

        def write_port(self, regs_, port, value, *x):
            if port & 1 == 0 or port & 0x8002 == 0:
                return
            super().write_port(regs_, port, value, *x)

        def read_port(self, regs_, port):
            if port & 1 == 0:
                return 0xFF
            return super().read_port(regs_, port)
    return sim, Model(sim, speed, line=line)


def run_pc(sim, pc, limit=8_000_000):
    R, m, ops = sim.registers, sim.memory, sim.opcodes
    n = 0
    while R[24] != pc:
        ops[m[R[24]]]()
        n += 1
        if n > limit:
            raise RuntimeError('no PC %04X (at %04X)' % (pc, R[24]))
    return n


def run_to(sim, ret_pc, ret_sp, limit=8_000_000, watch=None):
    """watch: {pc: list}, each list given the registers and 0x9C51 whenever PC is there (the calls an event covers)."""
    R, m, ops = sim.registers, sim.memory, sim.opcodes
    n = 0
    while not (R[24] == ret_pc and R[12] == ret_sp):
        if watch and R[24] in watch:
            watch[R[24]].append((list(R), m[0x9C51]))
        ops[m[R[24]]]()
        n += 1
        if n > limit:
            raise RuntimeError('no return to %04X (PC %04X)' % (ret_pc, R[24]))
    return n


def _scr(x, y):
    return 0x4000 | ((y & 0xC0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2) | (x >> 3)


class Next:
    """The build's Next-side state between events: hook page, sprite attributes, pattern RAM; the painted build's
    pages (page 27, both Layer 2 buffers, the shadow, the art) as its installer leaves them, and their model."""

    def __init__(self, patch):
        self.hp = bytearray(patch.hp)
        self.attrs = [[0, 0, 0, 0, 0] for _ in range(128)]
        self.pattern = bytearray(16384)
        self.pattern[0:512] = patch.atlas['shotpat']        # the installer's shot patterns
        self.pages, self.model, self.nr12, self.undo, self.skip_explain = {}, None, None, {}, False
        if getattr(patch, 'painted', False):         # as s_pack leaves it with the painting read (P_ON 1)
            self.hp = hp_read(patch, True)
            self.pages = {27: p27_read(patch)}
            self.pages.update({pg: bytearray(d) for pg, d in paint_pages(patch.paint).items()})
            self.pages.update({SHPG + i: bytearray(8192) for i in range(4)})
            y = patch.syms
            self.hp[y['P_FRONT'] - HP_BASE] = L2A
            self.pages[27][y['P_STRIP'] - 0x6000:y['P_STRIP'] - 0x6000 + 64] = b'\xff' * 64
            self.hp[HP_OFF['INSTALLED']] = 1
            self.nr12 = L2A
            self.model = PaintModel(patch)


def _patched_machine(patch, ram, regs, nx, speed=0, sites=None, line=0):
    mem = NextMem(ram, patch.alt_image(), dict(patch.atlas_pages))
    mem.pages[HP] = nx.hp
    mem.pages.update(nx.pages)
    for a, old, new in (patch.game_sites if sites is None else sites):
        for k, v in enumerate(new):
            mem[a + k] = v
    sim, model = _machine(mem, regs, speed, 'p', line, rw=patch.painted)
    model.attrs = nx.attrs
    model.pattern = nx.pattern
    return sim, model, mem


def _original_machine(ram, regs, slot='o'):
    from .build import rom48
    mem = NextMem(ram, rom48())
    sim, _ = _machine(mem, regs, 0, slot)
    return sim, mem


def sprite_layer(nx):
    """{(x, y): value} of the shown sprites, topmost (highest number) last; screen pixels, the clip applied."""
    out = {}
    for n in range(128):
        a = nx.attrs[n]
        if not a[3] & 0x80:
            continue
        x = a[0] | (a[2] & 1) << 8
        y = a[1] | (a[4] & 1) << 8
        p = (a[3] & 63) << 1 | (a[4] >> 6 & 1)
        for yy in range(16):
            for xx in range(16):
                b = nx.pattern[p * 128 + yy * 8 + xx // 2]
                v = b >> 4 if xx % 2 == 0 else b & 15
                sx, sy = x + xx - 32, y + yy - 32
                if v and CLIP[0] <= sx <= CLIP[1] and CLIP[2] <= sy <= CLIP[3]:
                    out[(sx, sy)] = v
    return out


def _listed(hp):
    o = HP_OFF
    n = hp[o['V_N']]
    return [tuple(hp[o['LIST'] + 4 * i:o['LIST'] + 4 * i + 3]) for i in range(n)]


def _truth(ram, regs, ret, region):
    """The original's routine on its region filled 0x00 and 0xFF: {address: (ink bits, black bits)}."""
    out = {}
    runs = []
    for fill in (0x00, 0xFF):
        r = bytearray(ram)
        for a in region:
            r[a - 0x4000] = fill
        sim, mem = _original_machine(r, regs, 't%d' % fill)
        run_to(sim, *ret)
        runs.append(mem)
    for a in region:
        out[a] = (runs[0][a], ~runs[1][a] & 255)
    return out


def _codes_at(truth, place):
    """Truth -> {(x, y) screen pixel: 1 black | 2 ink}; place = {address: (x of its first pixel, y)}."""
    out = {}
    for a, (ink, black) in truth.items():
        x0, y = place[a]
        for b in range(8):
            m = 0x80 >> b
            if ink & m:
                out[(x0 + b, y)] = 2
            elif black & m:
                out[(x0 + b, y)] = 1
    return out


def _sprite_codes(patch, e, sx, sy):
    """The atlas entry at sprite position (sx, sy) -> {(x, y): 1 black | 2 ink}."""
    rows = patch.atlas['pix'][e]
    out = {}
    x0, y0 = sx - 32, sy - 32
    for y, r in enumerate(rows):
        for x, v in enumerate(r):
            if v:
                out[(x0 + x, y0 + y)] = 1 if v == 1 else 2
    return out


def verify(patch, rzx_path, stop=None, collect=0, progress=None, carry=None, frames_out=None):
    """Differential test at every hook site in the recording (each episode from its own snapshot): the original and
    the patched routine from the same state to the same return: registers (all but R, T), all RAM but the sites, the
    figure's own buffer bytes (the patched plot writes none) and the dead stack below the return SP; each listed
    figure against the pixels the original plot drew (its routine rerun on its bytes filled 0x00 and 0xFF: ink, black
    and holes exactly); at each show the sprites as listed (position, palette, patterns = the atlas) and the shown
    picture's opaque pixels against the original's screen after its blit; every sprite hidden at a buffer clear or a
    wipe; the alt ROM never written. -> (Counter, examples[, states])."""
    from . import rzx as RZ
    stats, ex, states = collections.Counter(), [], []
    excl = set()
    for a, old, new in patch.game_sites:
        excl.update(range(a, a + len(new)))
    excl.update(INTERIORS)
    st = {'sim': None, 'nx': Next(patch), 'n': 0, 'frame': 0, 'ram': None}
    pristine = game_memory([None, patch.main])
    kinds = dict(KINDS)
    if patch.painted:
        kinds.update(PAINT_KINDS)
    carry = [] if carry is None else carry

    def bad(key, info):
        stats[key] += 1
        if len(ex) < 8:
            ex.append((key, info))

    starts = [bytes(sn.ram(-1)) for sn, _, _ in RZ.read_segments(rzx_path)] if patch.painted else []
    st['seg'] = -1

    def segment(s, now):
        """A new segment (its own snapshot): the Next-side state starts afresh or, painted, carried from the segment
        end it continues: its buffer within 64 bytes (figures), the rest within 256 (POKEs, score, save areas)
        outside the screen and the stack."""
        if st['sim'] is not None and st['ram'] is not None:
            carry.append((st['ram'], st['nx']))
        st['sim'], st['nx'] = s, Next(patch)
        st['seg'] += 1
        if st['seg'] < len(starts):
            now = starts[st['seg']]                       # the segment's own snapshot
        if patch.painted:
            best = None
            for r, n in carry:
                buf = sum(1 for a in range(BUF0, BUF1) if r[a - 0x4000] != now[a - 0x4000])
                rest = sum(1 for a in range(0x5B00, 0x10000) if r[a - 0x4000] != now[a - 0x4000]
                           and not BUF0 <= a < BUF1 and not 0x8800 <= a < 0x8940)
                if buf <= 64 and rest <= 256 and (best is None or rest < best[0]):
                    best = (rest, n)
            if best:
                st['nx'] = copy.deepcopy(best[1])
                st['nx'].skip_explain = True              # its first blit's buffer may hold figures drawn before
                stats['segments carried from an earlier end'] += 1

    def on_frame(s):
        st['frame'] += 1
        if patch.painted:
            now = bytes(s.memory[0x4000:0x10000])
            if s is not st['sim']:
                segment(s, now)
            st['ram'] = now
            if st['frame'] in shots:
                nx = st['nx']
                front = nx.hp[patch.syms['P_FRONT'] - HP_BASE]
                shots[st['frame']] = _l2(nx, front)

    def on_pc(pc, s):
        if s is not st['sim']:
            segment(s, bytes(s.memory[0x4000:0x10000]))
        kind = kinds[pc]
        if kind == 'attr' and (s.registers[2] << 8 | s.registers[3]) != 0xFF:
            return                                  # the LDIR's later repeats (the trace stops at each)
        mem0 = s.memory
        ram = bytes(mem0[0x4000:0x10000])
        regs = list(s.registers)
        st['n'] += 1
        stats['seen ' + kind] += 1
        nx = st['nx']
        if collect and (stats['collected ' + kind] < collect or
                        stats['seen ' + kind] % 97 == 0 and stats['collected ' + kind] < 4 * collect):
            stats['collected ' + kind] += 1
            states.append((kind, ram, regs, (bytes(nx.hp), [list(a) for a in nx.attrs], bytes(nx.pattern))))
        event(patch, kind, ram, regs, nx, stats, bad, excl=excl, pristine=pristine)
        if progress and st['n'] % 2000 == 0:
            progress(st['n'], stats)
    shots = dict.fromkeys(frames_out or ())
    frames, err = RZ.trace(rzx_path, set(kinds), on_pc, stop=stop, on_frame_end=on_frame)
    if st['ram'] is not None:
        carry.append((st['ram'], st['nx']))
    stats['frames'] = frames
    if err:
        bad('desync!', err)
    if frames_out is not None:
        frames_out.update({k: v for k, v in shots.items() if v is not None})
    return (stats, ex, states) if collect else (stats, ex)


def _differ(x, y):
    """Addresses (0x4000 on) where two 48K images differ, compared 256 bytes at a time first."""
    out = []
    for c in range(0, 49152, 256):
        if x[c:c + 256] != y[c:c + 256]:
            out += [0x4000 + c + i for i in range(256) if x[c + i] != y[c + i]]
    return out


def _ret(kind, ram, regs):
    rd = lambda a: ram[a - 0x4000]
    sp, pc = regs[12], regs[24]
    if kind == 'bend':
        osp = rd(0x8FA4) | rd(0x8FA5) << 8
        return rd(osp) | rd(osp + 1) << 8, osp + 2
    if kind == 'attr':
        return 0xAA5A, sp
    if kind == 'shot':                      # after the caller's POP BC (0xD94E): B and the flags of the last store
        return 0xD94F, sp + 4               # are dead there
    return rd(sp) | rd(sp + 1) << 8, sp + 2


def event(patch, kind, ram, regs, nx, stats, bad, speed=0, sites=None, excl=None, pristine=None):
    """One hook event: original vs patched from (ram, regs); nx updated to the patched result."""
    if excl is None:
        excl = set(INTERIORS)
        for a, old, new in patch.game_sites:
            excl.update(range(a, a + len(new)))
    ret = _ret(kind, ram, regs)
    o_sim, o_mem = _original_machine(ram, regs)
    before = _listed(nx.hp)
    line, watch = 0, ({0xA419: [], 0xA8D9: []} if patch.painted and kind in ('chr', 'wipe') else None)
    if kind == 'bend' and patch.painted:      # the blit's window: the model's clock starts past its target (the wait
        v = patch.syms['HLIB_V_PACE'] - HP_BASE  # is timing only: card patch.pace-limiter, unit cases)
        line = ((nx.hp[v] | nx.hp[v + 1] << 8) + patch.syms['BLIT16'] // 16 + 2) % 312
    p_sim, model, p_mem = _patched_machine(patch, ram, regs, nx, speed, sites, line)
    if kind == 'bst':                       # to the blit's end (0x951D, the next event), SP the table pointer there
        run_pc(o_sim, 0x951D)
        run_pc(p_sim, 0x951D)
        ret = (0x951D, regs[12])
    else:
        run_to(o_sim, *ret, watch=watch)
        run_to(p_sim, *ret)
    if 0x12 in model.nr:
        nx.nr12 = model.nr[0x12]
    oR, pR = o_sim.registers, p_sim.registers
    rd = [i for i in CMP if oR[i] != pR[i]]
    if rd:
        bad(kind + ' registers MISMATCH!', ([(i, oR[i], pR[i]) for i in rd][:6], 'entry PC %04X SP %04X IFF %d DE %04X HL %04X'
                                            % (regs[24], regs[12], regs[26], regs[4] << 8 | regs[5], regs[6] << 8 | regs[7]),
                                            'ret %04X/%04X' % ret))
    o_ram, p_ram = o_mem.ram(), p_mem.ram()
    sp = ret[1]
    region = set()
    if kind in ('plot', 'shot'):
        region = {a for a in _differ(o_ram, ram) if BUF0 <= a < BUF1}
        for a in region:                    # the painted check reads the buffer as the build has it (no figures)
            nx.undo.setdefault(a, ram[a - 0x4000])
    diffs = [a for a in _differ(o_ram, p_ram) if a not in excl and not sp - 64 <= a < sp and a not in region]
    if diffs:
        bad(kind + ' memory MISMATCH!', [(hex(a), o_ram[a - 0x4000], p_ram[a - 0x4000]) for a in diffs[:6]])
    if kind in ('plot', 'shot'):
        if len(_listed(nx.hp)) > len(before):        # shown as a sprite: the buffer untouched
            left = [a for a in region if p_ram[a - 0x4000] != ram[a - 0x4000]]
            if left:
                bad(kind + ' wrote the buffer!', [hex(a) for a in left[:4]])
        else:                                       # not listed: drawn in the buffer exactly as the original
            left = [a for a in region if p_ram[a - 0x4000] != o_ram[a - 0x4000]]
            if left:
                bad(kind + ' drawn unlike the original!', [hex(a) for a in left[:4]])
    if p_mem.romw:
        bad('alt ROM written!', p_mem.romw)
    if model.c.get('upload into a shown pattern!'):
        bad('upload into a shown pattern!', kind)
    after = _listed(nx.hp)
    if kind in ('plot', 'shot'):
        _check_plot(patch, kind, ram, regs, ret, before, after, stats, bad, pristine)
    elif kind in ('bend', 'b2'):
        _check_show(patch, nx, before, o_ram, stats, bad)
    elif kind in ('clr', 'wipe'):
        if after or any(nx.attrs[n][3] & 0x80 for n in range(128)):
            bad(kind + ' left a sprite!', len(after))
        else:
            stats[kind + ' hid every sprite'] += 1
    if patch.painted and nx.model is not None:
        _check_paint(patch, kind, nx, ram, regs, nx.model, stats, bad,
                     drawn=kind == 'plot' and len(after) <= len(before), inner=watch)
    if not rd and not diffs:
        stats[kind + ' ok'] += 1


def _check_plot(patch, kind, ram, regs, ret, before, after, stats, bad, pristine):
    rd = lambda a: ram[a - 0x4000]
    if kind == 'plot':
        d = regs[4] << 8 | regs[5]
        hl = regs[6] << 8 | regs[7]
        sel = 1 if rd(0xC86F) else 0
        ents = patch.atlas['ents']
        e = next((n for n, (dd, s, k) in enumerate(ents) if dd == d and s == sel), None)
        if e is None and sel:
            e = next((n for n, (dd, s, k) in enumerate(ents) if dd == d and s == 0), None)
        rows, width = regs[0], regs[2] + (1 if regs[3] & 1 else 0)
    else:
        sp = regs[12]
        rec = rd(sp + 6) | rd(sp + 7) << 8
        hl = regs[6] << 8 | regs[7]
        e = SHOT_E + (2 if rec >= 0xD8F6 else 0) + (1 if regs[0] == 0x06 else 0)
        rows, width = 4, 1
    if e is None:
        if after != before:
            bad('unknown figure listed!', hex(d))
        stats['figure not in the atlas (drawn on the ULA)'] += 1
        return
    if after[:-1] != before or not after or after[-1][0] != e:
        bad(kind + ' not listed!', (e, before[-2:], after[-2:]))
        return
    _, sx, sy = after[-1]
    col = rd(0xC7BB) >> 2
    off = hl - BUF0 - col
    y0 = 2 * (off // 46) - 8
    place = {}
    for r in range(rows):
        for c in range(width):
            place[hl + 23 * r + c] = ((col + c) * 8 - 16, y0 + r)
    region = [a for a in place if a < MAIN]     # a figure at the bottom edge reaches 0x6F40-0x6F43 (rows 192 on,
    if len(region) < len(place):                # never shown): those bytes are the descriptors' own, not filled
        stats[kind + ' at the bottom edge (bytes from 0x6F40 not compared, never shown)'] += 1
        place = {a: v for a, v in place.items() if a < MAIN}
    if kind == 'plot' and pristine is not None:
        if any(rd(a) != pristine[a] for a in range(d, d + 5)):
            stats['plot of a descriptor the original overran (truth skipped)'] += 1
            return
    tr = _truth(ram, regs, ret, region)
    want = _codes_at(tr, place)
    got = _sprite_codes(patch, e, sx, sy)
    rows_kept = {y for x0, y in place.values()}
    got = {p: v for p, v in got.items() if p[1] in rows_kept}
    if want != got:
        miss = sorted(set(want.items()) ^ set(got.items()))[:6]
        bad(kind + ' picture MISMATCH!', (hex(hl), e, sx, sy, miss))
    else:
        stats[kind + ' pictures exact'] += 1


def _check_show(patch, nx, listed, o_ram, stats, bad):
    """The sprites as the list says, then their opaque pixels against the original's screen (after its blit)."""
    n = 0
    probs = 0
    slots = nx.hp[HP_OFF['ESLOT']:HP_OFF['ESLOT'] + 128]
    for e, sx, sy in listed:
        pal = patch.hp[HP_OFF['ATLAS'] + e * 4 + 2]
        if e >= SHOT_E:
            want = [(sx, sy, e - SHOT_E)]
        else:
            s = slots[e]
            if not s:
                probs += 1
                continue
            want = [(sx, sy, 4 * s), (sx + 16, sy, 4 * s + 1), (sx, sy + 16, 4 * s + 2), (sx + 16, sy + 16, 4 * s + 3)]
            if bytes(nx.pattern[s * 512:s * 512 + 512]) != patch.atlas['patterns'][e]:
                probs += 1
        for x, y, p in want:
            a = nx.attrs[n]
            if a[:4] != [x, y, pal, 0xC0 | p >> 1] or a[4] != 0x80 | (p & 1) << 6:
                probs += 1
            n += 1
    if any(nx.attrs[k][3] & 0x80 for k in range(n, 128)):
        probs += 1
    if probs:
        bad('show sprites MISMATCH!', probs)
        return
    lay = sprite_layer(nx)
    wrong = 0
    for (x, y), v in lay.items():
        a = _scr(x, y) - 0x4000
        bit = o_ram[a] >> (7 - (x & 7)) & 1
        if (v == 1 and bit) or (v >= 2 and not bit):
            wrong += 1
    if wrong:
        bad('shown picture MISMATCH!', wrong)
    else:
        stats['shown pictures exact'] += 1
        stats['figures shown'] += len(listed)


# ---------------------------------------------------------------------------------------------
# The painted build: an independent model of the shadow and both Layer 2 buffers
# ---------------------------------------------------------------------------------------------

SH0 = BUF0
MOVES = {'vsh': (0x5F70, 3404, 92), 'shr': (0x5F73, 3496, 1), 'shl': (0x5F70, 3496, -1)}   # from, bytes, by
BANDS = (0x6252, 128)           # the front view's band shift: 128 runs of 23 bytes from 0x6252


class PaintModel:
    """The painted build as the toolkit expects it, written from the game's routines, not from the hooks: the shadow
    (8 bits a pixel, 184 a buffer row) with, beside each pixel, the bit of the original's buffer it stands for (2:
    none, see-through), the operations waiting for the next blit, both Layer 2 buffers, which one is shown."""

    def __init__(self, patch):
        p = patch.paint
        self.sec = {lv: k for k, sec in enumerate(p['sections']) for lv in sec['levels']}
        self.art = [sec['tiles'] for sec in p['sections']]
        self.font = p['font']
        self.sh, self.bit = bytearray(32768), bytearray(b'\x02' * 32768)
        self.q, self.holes, self.strip = [], [], [255] * 64
        pages = paint_pages(p)
        self.l2 = {b: bytearray(b''.join(pages[2 * b + i] for i in range(6))) for b in (L2A, L2B)}
        self.front, self.flip = L2A, 0

    def queue(self, kind, ram, regs):
        rd = lambda a: ram[a - 0x4000]
        hl, de = regs[6] << 8 | regs[7], regs[4] << 8 | regs[5]
        if kind == 'tile':                  # 9AB0 copies (HL)..(HL+7) to DE, DE + 23, ...
            t = hl - (rd(0x894C) | rd(0x894D) << 8)
            k = self.sec.get(rd(0x8FB5) & 15)
            art = self.art[k].get(t >> 3) if k is not None and 0 <= t < 2048 and t % 8 == 0 else None
            op = ('tile', (de - SH0) & 0xFFFF, art, bytes(rd(hl + r) for r in range(8)))
        elif kind == 'txt':
            if not (rd(0x9C51) == 1 and 0 <= hl - SH0 < 0x1000):
                return
            op = ('txt', hl - SH0)
        else:
            op = (kind,)
        self.add(op)

    def add(self, op):
        if len(self.q) == 256:              # the queue holds 256: the next one replays it first
            self.apply()
        self.q.append(op)

    def apply(self):
        sh, bit = self.sh, self.bit
        for op in self.q:
            k = op[0]
            if k == 'tile':
                o, art, pix = op[1:]
                if o >= 0x1000:
                    continue
                for r in range(8):
                    a = o * 8 + r * 184
                    if a + 8 > 32768:
                        raise ValueError('a tile past the shadow (offset 0x%04X)' % o)
                    sh[a:a + 8] = art[r * 8:r * 8 + 8] if art else bytes(8)
                    bit[a:a + 8] = bytes((pix[r] >> (7 - b)) & 1 for b in range(8)) if art else b'\x02' * 8
            elif k in MOVES:
                frm, n, by = MOVES[k]
                a = (frm - SH0) * 8
                sh[a + 8 * by:a + 8 * by + 8 * n] = sh[a:a + 8 * n]
                bit[a + 8 * by:a + 8 * by + 8 * n] = bit[a:a + 8 * n]
            elif k == 'rld':                # groups of 4 pixels 1-44 left one, group 0 to 44, group 45 kept
                for i in range(BANDS[1]):
                    a = (BANDS[0] - SH0 + 23 * i) * 8
                    for m in (sh, bit):
                        g = m[a:a + 184]
                        m[a:a + 184] = g[4:180] + g[:4] + g[180:]
            elif k == 'txt':
                sh[op[1] * 8:op[1] * 8 + 8] = bytes(8)
                bit[op[1] * 8:op[1] * 8 + 8] = b'\x02' * 8
            elif k == 'clr':
                sh[:] = bytes(32768)
                bit[:] = b'\x02' * 32768
        self.q = []

    def window(self, flash):
        """The window (buffer rows 24-167, columns 3-22) into the hidden buffer; see-through in a hit flash and on the
        holes (figures drawn in the buffer)."""
        back = L2A + L2B - self.front
        b = self.l2[back]
        for y in range(16, 160):
            a = (y + 8) * 184 + 24
            b[y * 256 + 8:y * 256 + 168] = bytes(160) if flash else self.sh[a:a + 160]
        for hl, rows, n in self.holes:
            row, col = divmod(hl - SH0, 23)
            x0, x1 = max(8, (col - 2) * 8), min(168, (col - 2 + n) * 8)
            for r in range(rows):
                y = row - 8 + r
                if 16 <= y < 160 and x0 < x1:
                    b[y * 256 + x0:y * 256 + x1] = bytes(x1 - x0)
        self.holes = []
        self.flip = back

    def show(self):
        if self.flip:
            self.front, self.flip = self.flip, 0

    def chr(self, ram, regs):
        rd = lambda a: ram[a - 0x4000]
        if rd(0x9C51):
            return
        hl, code = regs[6] << 8 | regs[7], regs[0]
        row, col = (hl >> 8 & 0x18) | (hl & 255) >> 5, hl & 31
        scale = rd(0x9C4A)
        if scale == 1 and not rd(0x9C4B) and not rd(0x9C50) and not hl >> 8 & 7 and row in (21, 22) and 1 <= col <= 20:
            k = (row - 21) * 32 + col
            if self.strip[k] == code:
                return
            self.strip[k] = code
            if 0x20 <= code < 0x80:
                g = self.font.get(code, bytes(64))
                for b in self.l2.values():
                    for r in range(8):
                        b[(row * 8 + r) * 256 + col * 8:(row * 8 + r) * 256 + col * 8 + 8] = g[r * 8:r * 8 + 8]
                return
        for k in range(scale + 1):
            if row + k >= 24:
                break
            for b in self.l2.values():
                for r in range(8):
                    a = ((row + k) * 8 + r) * 256 + col * 8
                    b[a:a + 8] = bytes(8)
            if row + k in (21, 22):
                self.strip[(row + k - 21) * 32 + col] = 255

    def wcopy(self, regs):
        hl, de, n = regs[6] << 8 | regs[7], regs[4] << 8 | regs[5], (regs[2] << 8 | regs[3]) * 8
        y = (de >> 5 & 0xC0) | (de >> 2 & 0x38) | (de >> 8 & 7)
        a, f = (hl - SH0) * 8, self.l2[self.front]
        for k in range(8):
            d = (y + k) * 256 + (de & 31) * 8
            f[d:d + n] = self.sh[a + 184 * k:a + 184 * k + n]

    def explains(self, ram):
        """The window's pixels with a known bit against the original's buffer: (mismatches, pixels with a bit, all)."""
        bad = known = 0
        for row in range(24, 168):
            for col in range(3, 23):
                v = ram[SH0 + row * 23 + col - 0x4000]
                a = (row * 23 + col) * 8
                for b in range(8):
                    m = self.bit[a + b]
                    if m != 2:
                        known += 1
                        if m != (v >> (7 - b)) & 1:
                            bad += 1
        return bad, known, 144 * 160


def _l2(nx, b):
    return b''.join(bytes(nx.pages[2 * b + i]) for i in range(6))


def _check_paint(patch, kind, nx, ram, regs, model, stats, bad, drawn=False, inner=None):
    """After an event of the painted build: its queue, shadow and both Layer 2 buffers against the model. drawn: a
    plot the build left to the buffer (a hole); inner: the text bytes (0xA419) and wipe rows (0xA8D9) the original's
    routine called, with their registers."""
    y = patch.syms
    rd = lambda a: ram[a - 0x4000]
    hp = lambda a: nx.hp[y[a] - HP_BASE]
    if kind == 'plot' and drawn and len(model.holes) < 8:
        model.holes.append((regs[6] << 8 | regs[7], regs[0], regs[2] + (regs[3] & 1)))
    if kind in ('tile', 'vsh', 'shr', 'shl', 'rld', 'txt', 'clr'):
        model.queue(kind, ram, regs)
    elif kind == 'wipe':
        model.apply()
        for r, _ in inner[0xA8D9]:
            model.wcopy(r)
        stats['painted wipe rows'] += len(inner[0xA8D9])
    elif kind in ('bst', 'b2'):
        model.apply()
        buf = bytearray(ram)                # the original's buffer with this update's figures taken out
        for a, v in nx.undo.items():
            buf[a - 0x4000] = v
        nx.undo.clear()
        if nx.skip_explain:                 # a carried segment's first blit: figures from before its snapshot
            nx.skip_explain = False
            stats['carried segments\' first windows not compared with the buffer'] += 1
        else:
            e = model.explains(buf)
            stats['window pixels standing for the original\'s'] += e[1]
            if e[0]:
                bad('painted window unlike the original\'s buffer!', e[0])
        model.window(kind == 'bst' and rd(0xD617) != 0)
        if kind == 'bst' and rd(0xD617):
            stats['hit flash windows (see-through)'] += 1
        if kind == 'b2':
            model.show()
    elif kind == 'bend':
        model.show()
    elif kind == 'chr':
        model.chr(ram, regs)
        for r, mode in inner[0xA419]:
            hl = r[6] << 8 | r[7]
            if mode == 1 and 0 <= hl - SH0 < 0x1000:
                model.add(('txt', hl - SH0))
    q27 = y['P_QN'] - 0x6000
    qn = nx.pages[27][q27] | nx.pages[27][q27 + 1] << 8
    if qn != len(model.q):
        bad('queue unlike the model!', (kind, qn, len(model.q)))
        return
    if hp('P_HN') != len(model.holes):
        bad('holes unlike the model!', (kind, hp('P_HN'), len(model.holes)))
    if kind in ('tile', 'vsh', 'shr', 'shl', 'rld', 'txt', 'clr') and model.q:
        return                              # queued: nothing else changes
    shadow = b''.join(bytes(nx.pages[SHPG + i]) for i in range(4))
    if shadow != model.sh:
        d = [i for i in range(32768) if shadow[i] != model.sh[i]]
        bad('shadow unlike the model!', (kind, len(d), d[:4]))
        return
    for b in (L2A, L2B):
        got = _l2(nx, b)
        if got != model.l2[b]:
            d = [i for i in range(49152) if got[i] != model.l2[b][i]]
            bad('Layer 2 unlike the model!', (kind, b, len(d), [(i >> 8, i & 255) for i in d[:4]]))
            return
    if kind in ('bst', 'b2', 'bend'):
        want_front = model.front
        if hp('P_FRONT') != want_front or hp('P_FLIP') != model.flip or nx.nr12 != want_front:
            bad('Layer 2 shown unlike the model!', (kind, hp('P_FRONT'), hp('P_FLIP'), nx.nr12, want_front, model.flip))
            return
    stats['painted ' + kind + ' exact'] += 1


# ---------------------------------------------------------------------------------------------
# Unit cases: the paths the recording does not reach; negative controls
# ---------------------------------------------------------------------------------------------

def _nx_from(patch, saved):
    nx = Next(patch)
    hp, attrs, pattern = saved
    nx.hp[:] = hp
    c0 = HP_OFF['CODE']                     # the state's run-time bytes, this patch's code (a negative control's own)
    nx.hp[c0:] = patch.hp[c0:]
    nx.attrs[:] = [list(a) for a in attrs]
    nx.pattern[:] = pattern
    if patch.painted:                       # a collected state's painted pages are not kept: start them as installed
        y = patch.syms
        for k in ('P_HN', 'P_FLIP'):
            nx.hp[y[k] - HP_BASE] = 0
        nx.hp[y['P_FRONT'] - HP_BASE] = L2A
        nx.pages[27][y['P_STRIP'] - 0x6000:y['P_STRIP'] - 0x6000 + 64] = b'\xff' * 64
    return nx


def _run_case(patch, kind, ram, regs, saved, speed=0, iff=None, hp_edit=None, ram_edit=None, sites=None):
    """The patched event from a collected state with a speed, IFF and hook-page / RAM changes -> (counters, nx,
    exit speed, exit IFF)."""
    regs = list(regs)
    if iff is not None:
        regs[26] = iff
    ram = bytearray(ram)
    for a, v in (ram_edit or {}).items():
        ram[a - 0x4000] = v
    nx = _nx_from(patch, saved)
    for o, v in (hp_edit or {}).items():
        nx.hp[o] = v
    c, ex = collections.Counter(), []

    def bad(k, info):
        c[k] += 1
        ex.append((k, info))
    event(patch, kind, bytes(ram), regs, nx, c, bad, speed=speed, sites=sites)
    return c, ex, nx


def _exit_state(patch, kind, ram, regs, saved, speed, iff, to951d=False):
    """Speed (NR 7) and IFF after the patched hook from this state (to951d: the blit's start, run to its end)."""
    regs = list(regs)
    regs[26] = iff
    nx = _nx_from(patch, saved)
    ret = _ret(kind, ram, regs)
    line = 0
    if kind == 'bend' and patch.painted:
        v = patch.syms['HLIB_V_PACE'] - HP_BASE
        line = ((nx.hp[v] | nx.hp[v + 1] << 8) + patch.syms['BLIT16'] // 16 + 2) % 312
    sim, model, mem = _patched_machine(patch, ram, regs, nx, speed, line=line)
    if to951d:
        run_pc(sim, 0x951D)
    else:
        run_to(sim, *ret)
    return model.nr[7] & 3, sim.registers[26]


def unit_tests(patch, states, installer=True):
    """-> Counter; failures end in 'FAIL!'."""
    c = collections.Counter()
    by = collections.defaultdict(list)
    for s in states:
        by[s[0]].append(s)
    for kind, lst in sorted(by.items()):
        for k, (kd, ram, regs, saved) in enumerate(lst[:4]):
            for speed in range(4):
                for iff in (0, 1):
                    sp, f = _exit_state(patch, kind, ram, regs, saved, speed, iff)
                    want_iff = 1 if kind == 'bend' else iff
                    c['speed and IFF kept %s' % ('ok' if (sp, f) == (speed, want_iff) else 'FAIL!')] += 1
    # a descriptor the atlas lacks (a copy of the player's at a free address): drawn in the buffer as the original
    for kind, ram, regs, saved in by.get('plot', [])[:3]:
        d = regs[4] << 8 | regs[5]
        fake = 0xA620
        edit = {fake + i: ram[d + i - 0x4000] for i in range(75)}
        r = list(regs)
        r[4], r[5] = fake >> 8, fake & 255
        if ram[d + 2 - 0x4000] == 0:                     # the inline picture: its mask pointer stays the original's
            cc, ex, nx = _run_case(patch, 'plot', ram, r, saved, ram_edit=edit)
            ok = not any(k.endswith('!') for k in cc) and cc['figure not in the atlas (drawn on the ULA)'] == 1
            c['unknown descriptor drawn on the ULA %s' % ('ok' if ok else 'FAIL!')] += 1
    # the list full: the plot draws on the ULA, nothing listed
    for kind, ram, regs, saved in by.get('plot', [])[:2]:
        cc, ex, nx = _run_case(patch, 'plot', ram, regs, saved, hp_edit={HP_OFF['V_N']: MAXFIG})
        ok = nx.hp[HP_OFF['V_N']] == MAXFIG and any('not listed' in k for k in cc)
        c['list full: drawn as the original %s' % ('ok' if ok else 'FAIL!')] += 1
    # every sprite shown, then a buffer clear and a wipe
    for kind in ('clr', 'wipe'):
        for _, ram, regs, saved in by.get(kind, [])[:1]:
            hp, attrs, pattern = saved
            attrs = [[40, 40, 0, 0xC0, 0x80] for _ in range(128)]
            hp = bytearray(hp)
            hp[HP_OFF['V_SPR']] = 128
            cc, ex, nx = _run_case(patch, kind, ram, regs, (bytes(hp), attrs, pattern))
            ok = not any(k.endswith('!') for k in cc) and not any(a[3] & 0x80 for a in nx.attrs)
            c['%s with 128 sprites shown hides them all %s' % (kind, 'ok' if ok else 'FAIL!')] += 1
    # the scenery option: the level's tile colours get FLASH; without it unchanged
    for _, ram, regs, saved in by.get('attr', [])[:1]:
        hp = bytearray(saved[0])
        hp[HP_OFF['OPT'] + OPTIONS.index('scenery')] = 1
        hp[HP_OFF['INSTALLED']] = 1
        nx = _nx_from(patch, (bytes(hp), saved[1], saved[2]))
        ret = _ret('attr', ram, regs)
        sim, model, mem = _patched_machine(patch, ram, regs, nx)
        run_to(sim, *ret)
        o, m2 = _original_machine(ram, regs)
        run_to(o, *ret)
        ok = all(mem[a] == m2[a] | 0x80 for a in range(0xF600, 0xF6FF)) and mem[0xF6FF] == m2[0xF6FF]
        c['scenery option: FLASH on 255 tile colours %s' % ('ok' if ok else 'FAIL!')] += 1
    # the shape cache: every slot shown now or last time -> the figure waits (no upload into a shown pattern)
    for kind, ram, regs, saved in by.get('bend', [])[:2]:
        hp = bytearray(saved[0])
        if not hp[HP_OFF['V_N']]:
            continue
        now = hp[HP_OFF['V_NOW']]
        for sl in range(1, 32):
            hp[HP_OFF['SLOTT'] + sl] = now
            hp[HP_OFF['SLOTE'] + sl] = 100
        hp[HP_OFF['ESLOT']:HP_OFF['ESLOT'] + 128] = bytes(128)
        nx = _nx_from(patch, (bytes(hp), saved[1], saved[2]))
        ret = _ret('bend', ram, regs)
        sim, model, mem = _patched_machine(patch, ram, regs, nx)
        run_to(sim, *ret)
        ok = not model.c.get('upload into a shown pattern!') and model.c['pattern bytes'] == 0
        c['cache full: no upload into a shown pattern %s' % ('ok' if ok else 'FAIL!')] += 1
    if installer:
        c.update(installer_cases(patch, states))
    return c


def painted_banks(a, b):
    """The 16K banks two builds differ in (the header must not)."""
    from .nxc import nex_banks
    x, y = open(a, 'rb').read(), open(b, 'rb').read()
    if x[:512] != y[:512]:
        return ['header']
    bx, by = nex_banks(x), nex_banks(y)
    return sorted(k for k in set(bx) | set(by) if bx.get(k) != by.get(k))


def painted_boot_check(path, patch):
    """Boot the painted build to the game entry with no pack (a release build has no path until the loader writes one):
    P_ON 0, the site table cut before the painted sites, only the game's sites written, Layer 2 never on, no painted
    page written. -> problems."""
    from . import nextboot
    st = nextboot.boot(path, ENTRY, limit=80_000_000)
    mem, bad = st['mem'], []
    st['mmu'][2] = HP
    hp = bytes(mem[0x4000 + a] for a in range(8192))
    if hp != bytes(hp_read(patch, False))[:8192] and \
            (hp[patch.syms['P_ON'] - HP_BASE] != 0 or hp[HP_OFF['INSTALLED']] != 1):
        bad.append(('hook page: P_ON / the cut / INSTALLED', hp[patch.syms['P_ON'] - HP_BASE], hp[HP_OFF['INSTALLED']]))
    cut = int.from_bytes(hp[patch.syms['P_SPLIT'] - HP_BASE:patch.syms['P_SPLIT'] - HP_BASE + 2], 'little')
    if not cut or hp[cut - HP_BASE:cut - HP_BASE + 2] != b'\0\0':
        bad.append(('site table not cut', hex(cut)))
    st['mmu'][2] = 10
    for a, old, op, sym in PAINT_SITES:
        if bytes(mem[a + k] for k in range(len(bytes.fromhex(old)))) != bytes.fromhex(old):
            bad.append(('painted site written', hex(a)))
    for a, old, new in missing_view(patch).game_sites:
        if bytes(mem[a + k] for k in range(len(new))) != new:
            bad.append(('game site not written', hex(a)))
    nr = st['nr']
    if nr.get(0x69, 0) & 0x80 or any(r in (0x12, 0x70, 0x44) for r, v in st['nrlog']):
        bad.append(('Layer 2 touched', nr.get(0x69), nr.get(0x12)))
    return bad


# ---------------------------------------------------------------------------------------------
# The start-up read (s_pack in the stub's setup): simulated on a card, every path the pack can take
# ---------------------------------------------------------------------------------------------

TEST_PATH = 'c:/nxc/Tests/Super Tank Simulator 1.3 test/Super Tank Simulator (1989)(Codemasters).nxb'
STUB_PAGES = (20, 21)                   # slots 6 and 7 as the stub runs setup (the stub bank: its stack at 0xDFFE)
CARD_MS_PER_KB, CARD_OPEN_MS = 66 / 40, 11      # the card on Jon's Next (evidence/2026-12-15-nxb-loader)


class SetupMachine(object):
    """setup (0xD000) on SkoolKit's Simulator as the stub runs it: slots 4 to 7 paged (8K pages), NextReg, RST 8 with
    the DivMMC automap on as NextZXOS's esxDOS API on a card (nexclash/nxbreader.py's model). -> what it leaves."""

    SLOTS = {0x54: 0x8000, 0x55: 0xA000, 0x56: 0xC000, 0x57: 0xE000}

    def __init__(self, patch, card, path):
        from skoolkit.simulator import Simulator
        from . import z80n, nxb, nxbreader
        self.pages = {}
        for bank, data in patch.extra_banks.items():
            self.pages[2 * bank], self.pages[2 * bank + 1] = bytes(data[:8192]), bytes(data[8192:])
        stub = bytearray(8192)
        stub[0x1000:0x1000 + len(patch.stub_extra)] = patch.stub_extra
        self.pages[STUB_PAGES[0]], self.pages[STUB_PAGES[1]] = bytes(stub), bytes(8192)
        if path and not patch.pack_path:           # the loader writes the path, as INF1 nxb says
            pg = bytearray(self.pages[PACK_PAGE])
            pg[nxb.READER_PATH:nxb.READER_PATH + len(path) + 1] = path.encode() + b'\0'
            self.pages[PACK_PAGE] = bytes(pg)
        self.nr = {0x07: 0, 0x0A: 0x01, 0x8C: 0x80, 0x50: 0xFF, 0x51: 0xFF, 0x54: 4, 0x55: 5,
                   0x56: STUB_PAGES[0], 0x57: STUB_PAGES[1]}
        m = [0] * 65536
        for reg, base in self.SLOTS.items():
            m[base:base + 8192] = self.pages.get(self.nr[reg], bytes(8192))
        self.sim = Simulator(m, {'SP': 0xDFF0})
        self.m, self.R = m, self.sim.registers
        self.sel, self.events = 0, []
        self.card, self.files, self.calls, self.bad = dict(card), {}, [], []
        self.esx = nxbreader.Machine.esx.__get__(self)      # the shared card model
        z80n.install(self.sim, self.nextreg)
        self.sim.set_tracer(self)

    def nextreg(self, reg, val):
        if reg in self.SLOTS:
            base, old = self.SLOTS[reg], self.nr[reg]
            self.pages[old] = bytes(self.m[base:base + 8192])
            self.m[base:base + 8192] = self.pages.get(val, bytes(8192))
        self.nr[reg] = val
        self.events.append((reg, val))

    def page(self, p):
        for reg, base in self.SLOTS.items():
            if self.nr[reg] == p:
                return bytes(self.m[base:base + 8192])
        return self.pages.get(p)

    def read_port(self, registers, port):
        return self.nr.get(self.sel, 0) if port == 0x253B else 0xFF

    def write_port(self, registers, port, value, *x):
        if port == 0x243B:
            self.sel = value
        elif port == 0x253B:
            self.nextreg(self.sel, value)

    def run(self, setup, limit=200000000):
        """setup from its first byte to its RET. -> T-states."""
        R, m = self.R, self.m
        sp = 0xDFF0
        m[sp], m[sp + 1] = 0xF0, 0xFF
        R[12], R[24], R[26] = sp, setup, 0
        t0, n, ops = R[25], 0, self.sim.opcodes
        while R[24] != 0xFFF0:
            if R[24] == 0x0008 and self.nr[0x0A] & 0x10:
                self.esx()
                continue
            ops[m[R[24]]]()
            n += 1
            if n > limit:
                raise RuntimeError('setup: no return (PC %04X)' % R[24])
        if R[12] != sp + 2:
            self.bad.append('setup did not give back its stack')
        return R[25] - t0


def setup_cases(patch):
    """-> Counter: the start-up read of the painted build (patch) on every path the pack can take, each case's name
    ending ' ok' or '!' (a failure); 'T read' and 'card bytes read' for the case with the pack."""
    from . import nxb
    y = patch.syms
    good = patch.pack
    path = patch.pack_path or TEST_PATH
    tables, entry = paint_tables(patch.paint)
    area, art = entry_decode(entry)
    full_hp, cut_hp = bytes(hp_read(patch, True)), bytes(hp_read(patch, False))
    c = collections.Counter()

    def check(ok, name):
        c[name + (' ok' if ok else '!')] += 1

    key = nxb.key(nxb.KIND_PLACE, PACK_KEY)
    other = lambda gid=PACK_GAME_ID, fits=PACK_FITS, codec=PACK_CODEC, e=entry: nxb.write(
        None, PACK_SYSTEM, gid, fits, codec, {key: e})

    def run(card, name, want_read, pt=path, p=patch):
        mc = SetupMachine(p, card, pt)
        t = mc.run(p.setup_call)
        hp = mc.page(HP)
        p27 = mc.page(27)
        pages = {q: mc.page(q) for q in PK_PAGES}
        back = all(mc.nr[r] == v for r, v in ((0x54, 4), (0x55, 5), (0x56, STUB_PAGES[0]), (0x57, STUB_PAGES[1]),
                                               (0x07, 0), (0x0A, 0x01), (0x8C, 0x80), (0x50, 0xFF), (0x51, 0xFF)))
        check(back and not mc.bad, '%s: slots 4 to 7, the speed, the automap and the ROMs given back; every card call '
                                   'as the card test made it' % name)
        check(mc.nr.get(0x15) == 0x01 and mc.nr.get(0x4B) == 0, '%s: the sprites set up as the default build' % name)
        if want_read:
            check(hp == full_hp, '%s: P_ON 1, the site table whole' % name)
            check(all(pages[q] == art[q] for q in art) and set(q for q in pages if pages[q] and any(pages[q]))
                  <= set(art), '%s: the tiles, the panel in both Layer 2 buffers and the font in their pages' % name)
            check(p27[PK_TABLES - 0x6000:PK_TABLES - 0x6000 + PK_TABLEN] == area and
                  p27[:PK_TABLES - 0x6000] == patch.p27[:PK_TABLES - 0x6000] and
                  p27[PK_TABLES - 0x6000 + PK_TABLEN:] == patch.p27[PK_TABLES - 0x6000 + PK_TABLEN:],
                  '%s: page 27\'s tables (TIDX, LVSEC, L2PAL) the entry\'s, its code untouched' % name)
            check(not any(r in (0x12, 0x69, 0x70, 0x44) for r, _ in mc.events), '%s: Layer 2 left to the installer'
                  % name)
        else:
            check(hp == cut_hp, '%s: P_ON 0, the table cut before the painted sites' % name)
            check(not any(pg and any(pg) for pg in pages.values()) and p27 == patch.p27 and
                  not any(r in (0x12, 0x69, 0x70, 0x44) for r, _ in mc.events),
                  '%s: nothing painted, page 27 and Layer 2 untouched' % name)
        return mc, t

    mc, t = run({path: good}, 'pack beside the patch', True)
    c['T read'] = t
    c['card bytes read'] = len(entry) + 512 + 16          # the header, the one-entry table, the entry
    if not patch.pack_path:
        mc, _ = run({path: good}, 'no path (an older loader, or the option off)', False, pt=None)
        check(mc.calls == [], 'no path: no card call')
    mc, _ = run({}, 'no pack on the card', False)
    check(mc.calls == [0x9A], 'no pack: one F_OPEN, nothing more')
    off, length, _ = nxb.find(good, key)
    hurt = bytearray(good)
    hurt[off + length // 2] ^= 0x01
    mc, _ = run({path: bytes(hurt)}, 'the entry damaged (one bit)', False)
    check(mc.page(PACK_PAGE)[y['nxb_bad'] - 0xE000] & 1, 'the entry damaged: marked failed')
    hurt = bytearray(good)
    hurt[100] ^= 0x01
    run({path: bytes(hurt)}, 'the header damaged', False)
    run({path: other(gid='another-game-1986')}, 'another game\'s pack', False)
    run({path: other(fits='super-tank-simulator.scenery.2')}, 'pictures made for another build (fits)', False)
    run({path: other(codec='nxc.layer2-320x256-zx0@1')}, 'another codec', False)
    d0 = 1 + PK_TABLEN
    for label, at, val in (('a page outside the painting\'s (page 47)', d0, 47),
                           ('a stream inside the list (offset 1)', d0 + 1, 1),
                           ('a stream past the entry\'s end', d0 + 4, 0xF0),
                           ('no pages (n = 0)', 0, 0),
                           ('33 pages (n past 32)', 0, 33)):
        bad = bytearray(entry)
        if label.startswith('a stream inside'):
            bad[at:at + 2] = b'\x01\x00'
        else:
            bad[at] = val
        mc, _ = run({path: other(e=bytes(bad))}, 'an entry that breaks the codec, its CRC right: %s' % label, False)
        if entry[0] and bad[0] and bad[0] <= 32:
            check(mc.page(PACK_PAGE)[y['nxb_bad'] - 0xE000] & 1, '%s: marked failed' % label)
    return c


SETUP_NEGATIVES = {
    'the codec\'s list never checked (pk_check: OR A / RET)': ('pk_check', b'\xB7\xC9'),
    'the CRC-32 never compared (nxb_crc_cmp: OR A / RET)': ('nxb_crc_cmp', b'\xB7\xC9'),
    'another game\'s pack accepted (nxb_idcmp: XOR A / RET)': ('nxb_idcmp', b'\xAF\xC9'),
    'the tables never copied (pk_show: its LDIR -> NOP NOP)': ('pk_show', 'ldir'),
    'P_ON 1 with no painting (s_pack: LD A,(pk_ok) -> LD A,1)': ('s_pack', 'one'),
    'the site table not cut (s_pack: JR Z past the cut)': ('s_pack', 'nocut'),
}


def setup_negative(patch, label):
    """A copy of patch with one fault (SETUP_NEGATIVES[label]) in the reader's page or s_pack."""
    sym, how = SETUP_NEGATIVES[label]
    q = copy.copy(patch)
    q.extra_banks = dict(patch.extra_banks)
    y = patch.syms
    if sym == 's_pack':
        stub = bytearray(q.stub_extra)
        at = y['s_pack'] - 0xD000
        if how == 'one':
            j = stub.index(bytes([0x3A]) + y['pk_ok'].to_bytes(2, 'little'), at)     # LD A,(pk_ok) -> LD A,1 / NOP
            stub[j:j + 3] = b'\x3E\x01\x00'
            q.stub_extra = bytes(stub)
            return q
        j = stub.index(b'\x28', stub.index(b'\x7C\xB5', at))  # JR Z after LD A,H / OR L
        stub[j] = 0x18                  # JR: never cut
        q.stub_extra = bytes(stub)
        return q
    pg = bytearray(q.extra_banks[PACK_BANK][:8192])
    at = y[sym] - 0xE000
    if how == 'ldir':
        k = pg.index(b'\xED\xB0', at)
        pg[k:k + 2] = b'\x00\x00'
    else:
        pg[at:at + len(how)] = how
    q.extra_banks[PACK_BANK] = bytes(pg) + q.extra_banks[PACK_BANK][8192:]
    return q


def setup_tests(patch):
    """-> (cases Counter, {negative label: caught}). Each negative control must make a case fail."""
    c = setup_cases(patch)
    negs = {}
    for label in SETUP_NEGATIVES:
        try:
            nc = setup_cases(setup_negative(patch, label))
            negs[label] = any(k.endswith('!') for k in nc)
        except (RuntimeError, ValueError):
            negs[label] = True
    return c, negs


def read_time(c, entry_len):
    """-> (ms, frames at 50 Hz): the start-up read, CPU (28 MHz) plus the card at the speed measured on Jon's Next."""
    ms = c['T read'] / 28000.0 + CARD_OPEN_MS + CARD_MS_PER_KB * entry_len / 1024.0
    return ms, ms / 20.0


def _p27_find(patch, code, start=0):
    """Offset in page 27 of a byte string of the painted code (for the negative controls)."""
    i = patch.p27.find(bytes(code), start)
    if i < 0:
        raise ValueError('page 27: %s not found' % bytes(code).hex())
    return i


def _neg27(patch, at, new):
    p = copy.copy(patch)
    pg = bytearray(patch.p27)
    pg[at:at + len(new)] = new
    p.p27 = bytes(pg)
    return p


def painted_negatives(patch, states, rzx_path, stop=1500):
    """(name, what caught it) for each broken painted build: a short replay (level 1's start, its scrolls, the score
    strip) and the painted unit cases."""
    y = patch.syms
    win = (0x8000 + 24 * 184 + 24).to_bytes(2, 'little')
    rows = _p27_find(patch, b'\x21' + win)
    shr = _p27_find(patch, bytes([0x83, 0xC3, 0x7D]) + (0x8000 + (0x6D1A - 0x5E00) * 8 + 7).to_bytes(2, 'little'))
    rs = _p27_find(patch, b'\x11' + (0x8000 + (0x6252 - 0x5E00) * 8 + 176).to_bytes(2, 'little') + b'\x3e\x80')
    flash = _p27_find(patch, bytes([0x3A]) + y['P_TMP'].to_bytes(2, 'little'))     # e_win's LD A,(P_TMP)
    hp = bytearray(patch.hp)
    flip = bytes(hp[y['p_show'] - HP_BASE:]).find(b'\xed\x92\x12') + y['p_show'] - HP_BASE
    nf = copy.copy(patch)
    hp[flip:flip + 3] = b'\x00\x00\x00'
    nf.hp = bytes(hp)
    put = _p27_find(patch, b'\xd6\x04', y['e_chr'] - 0x6000)
    broken = [('the window copied a row low', _neg27(patch, rows + 1, (0x8000 + 25 * 184 + 24).to_bytes(2, 'little'))),
              ('the right scroll mirrored upwards (overlap)', _neg27(patch, shr + 7, b'\x14\x10')),
              ('tile draws not queued', _neg27(patch, y['q_tile'] - 0x6000, b'\xb7\xc9')),
              ('the band shift\'s end groups left out', _neg27(patch, rs + 4, b'\x01')),
              ('the hit flash shows the painting', _neg27(patch, flash + 4, b'\x00\x00')),
              ('Layer 2 not flipped with the sprites', nf),
              ('score strip a row low', _neg27(patch, put, b'\xd6\x03')),
              ('no hole for a figure left in the buffer', _hole_neg(patch))]
    res = []
    for name, p in broken:
        try:
            c, ex = verify(p, rzx_path, stop=stop)
            by = sorted(k for k in c if k.endswith('!'))
        except RuntimeError as e:           # the broken build runs away: caught as well
            by = ['ran away (%s)!' % str(e)[:40]]
        try:
            by += sorted('unit: ' + k for k in painted_unit_tests(p, states, installer=False) if k.endswith('FAIL!'))
        except RuntimeError as e:
            by += ['unit: ran away (%s)!' % str(e)[:40]]
        res.append((name, by))
    return res


def _hole_neg(patch):
    p = copy.copy(patch)
    hp = bytearray(patch.hp)
    a = patch.syms['p_hole'] - HP_BASE
    hp[a] = 0xC9                            # RET
    p.hp = bytes(hp)
    return p


def painted_unit_tests(patch, states, installer=True):
    """The painted build's paths the recordings do not reach, and its hooks' speed and IFF: -> Counter, failures
    end in 'FAIL!'."""
    c = collections.Counter()
    y = patch.syms
    by = collections.defaultdict(list)
    for st in states:
        by[st[0]].append(st)

    def case(kind, ram, regs, saved, setup=None, speed=0, iff=None):
        nx = _nx_from(patch, saved)
        regs = list(regs)
        if iff is not None:
            regs[26] = iff
        ram = bytearray(ram)
        if setup:
            setup(nx, ram, regs)
        cc, ex = collections.Counter(), []

        def bad(k, info):
            cc[k] += 1
            ex.append((k, info))
        event(patch, kind, bytes(ram), regs, nx, cc, bad, speed=speed)
        return cc, nx, ex

    def ok_of(cc):
        return not any(k.endswith('!') for k in cc)
    # speed and IFF: every painted hook at 4 speeds, IFF on and off (the blit's start leaves 28 MHz and DI for the
    # blit; its end gives back the speed the blit was entered at)
    for kind in ('tile', 'vsh', 'shr', 'shl', 'rld', 'chr', 'bst', 'bend', 'clr', 'wipe', 'b2'):
        for kd, ram, regs, saved in by.get(kind, [])[:2]:
            if kind == 'wipe':
                continue                    # 20 frames of wipe a case: the recordings' 17 wipes stand for it
            for speed in range(4):
                for iff in (0, 1):
                    if kind == 'bend':
                        hp = bytearray(saved[0])
                        hp[y['P_SPD'] - HP_BASE] = speed ^ 1
                        sv = (bytes(hp), saved[1], saved[2])
                        want = (speed ^ 1, 1)
                        sp, f = _exit_state(patch, kind, ram, regs, sv, 3, iff)
                    else:
                        want = (3, 0) if kind == 'bst' else (speed, iff)
                        sp, f = _exit_state(patch, kind, ram, regs, saved, speed, iff, to951d=kind == 'bst')
                    c['painted %s: speed and IFF %s' % (kind, 'ok' if (sp, f) == want else 'FAIL!')] += 1
    tiles = by.get('tile', [])
    if tiles:
        kd, ram, regs, saved = tiles[0]

        def full(nx, ram, regs):            # 256 queued clears: the tile replays them first, then is queued
            q = y['QUEUE'] - 0x6000
            for i in range(256):
                nx.pages[27][q + 4 * i:q + 4 * i + 4] = bytes((6, 0, 0, 0))
            nx.pages[27][y['P_QN'] - 0x6000:y['P_QN'] - 0x6000 + 2] = bytes((0, 1))
            nx.model.q = [('clr',)] * 256
        cc, nx, ex = case('tile', ram, regs, saved, full)
        ok = ok_of(cc) and nx.pages[27][y['P_QN'] - 0x6000] == 1 and not any(_l2(nx, L2A)[0:0]) and \
            not any(nx.pages[SHPG + i][j] for i in range(4) for j in range(0, 8192, 97))
        c['painted queue full: replayed before the 257th %s' % ('ok' if ok else 'FAIL!')] += 1

        def nopaint(nx, ram, regs):         # a level with no painted section: the tile see-through when replayed
            ram[0x8FB5 - 0x4000] = 9
            for i in range(4):
                nx.pages[SHPG + i][:] = b'\x33' * 8192
            nx.model.sh[:] = b'\x33' * 32768
        cc, nx, ex = case('tile', ram, regs, saved, nopaint)
        r2 = bytearray(ram)
        r2[0x8FB5 - 0x4000] = 9
        sim, model, mem = _patched_machine(patch, bytes(r2), regs, nx)
        mem.map(2, HP)
        mem.map(3, 27)
        from .hooklib import call
        call(sim, y['flush'])
        nx.model.apply()
        sh = b''.join(bytes(nx.pages[SHPG + i]) for i in range(4))
        ok = ok_of(cc) and sh == nx.model.sh and sh.count(0) >= 64
        c['painted tile with no painting: see-through %s' % ('ok' if ok else 'FAIL!')] += 1
    # each move, the band shift and the clear replayed on a painted shadow (random bytes) as the model replays it
    import random
    from .hooklib import call
    rnd = random.Random(11)
    for kind in ('vsh', 'shr', 'shl', 'rld', 'clr'):
        for kd, ram, regs, saved in by.get(kind, [])[:1]:
            fill = bytes(rnd.randrange(1, 256) for _ in range(32768))

            def painted(nx, ram, regs, fill=fill):
                for i in range(4):
                    nx.pages[SHPG + i][:] = fill[i * 8192:(i + 1) * 8192]
                nx.model.sh[:] = fill
            cc, nx, ex = case(kind, ram, regs, saved, painted)
            sim, model, mem = _patched_machine(patch, ram, regs, nx)
            mem.map(2, HP)
            mem.map(3, 27)
            call(sim, y['flush'])
            nx.model.apply()
            sh = b''.join(bytes(nx.pages[SHPG + i]) for i in range(4))
            ok = ok_of(cc) and sh == nx.model.sh and sh != fill
            c['painted %s replayed on a painted shadow as the model %s' % (kind, 'ok' if ok else 'FAIL!')] += 1
    for kd, ram, regs, saved in by.get('bst', [])[:2]:
        def flash(nx, ram, regs):
            ram[0xD617 - 0x4000] = 0x16
            for i in range(4):              # a painted shadow: the window would show it but for the flash
                nx.pages[SHPG + i][:] = b'\x33' * 8192
            nx.model.sh[:] = b'\x33' * 32768
        cc, nx, ex = case('bst', ram, regs, saved, flash)
        back = _l2(nx, L2A + L2B - L2A)
        ok = ok_of(cc) and all(not any(back[r * 256 + 8:r * 256 + 168]) for r in range(16, 160))
        c['painted hit flash: the window see-through %s' % ('ok' if ok else 'FAIL!')] += 1
    plots = by.get('plot', [])
    bsts = by.get('bst', [])
    if plots and bsts:
        kd, ram, regs, saved = plots[0]
        for n_holes in (0, 7, 8):
            def fullist(nx, ram, regs, n=n_holes):     # the list full: drawn in the buffer, a hole listed (8 at most)
                nx.hp[HP_OFF['V_N']] = MAXFIG
                for i in range(n):
                    nx.hp[y['P_HOLES'] - HP_BASE + 4 * i:y['P_HOLES'] - HP_BASE + 4 * i + 4] = bytes((0x73, 0x5F, 4, 2))
                    nx.model.holes.append((0x5F73, 4, 2))
                nx.hp[y['P_HN'] - HP_BASE] = n
            cc, nx, ex = case('plot', ram, regs, saved, fullist)
            want = min(n_holes + 1, 8)              # the plot is not listed by design (the 1.0 case 'list full')
            ok = not any(k.endswith('!') and 'not listed' not in k for k in cc) and nx.hp[y['P_HN'] - HP_BASE] == want
            c['painted figure left in the buffer, %d holes before: listed %s' % (n_holes, 'ok' if ok else 'FAIL!')] += 1
        # a hole at each edge of the window, then the blit: see-through there only (the model's own geometry)
        kd, ram, regs, saved = bsts[0]
        for hl, rows, n in ((0x5E00 + 24 * 23 + 1, 24, 4), (0x5E00 + 150 * 23 + 21, 24, 4),
                            (0x5E00 + 10 * 23 + 9, 24, 3)):
            def holed(nx, ram, regs, hl=hl, rows=rows, n=n):
                nx.hp[y['P_HOLES'] - HP_BASE:y['P_HOLES'] - HP_BASE + 4] = bytes((hl & 255, hl >> 8, rows, n))
                nx.hp[y['P_HN'] - HP_BASE] = 1
                nx.model.holes = [(hl, rows, n)]
            cc, nx, ex = case('bst', ram, regs, saved, holed)
            c['painted hole at 0x%04X: see-through as the model %s' % (hl, 'ok' if ok_of(cc) else 'FAIL!')] += 1
    chrs = [st for st in by.get('chr', []) if not st[1][0x9C51 - 0x4000]]
    if chrs:
        kd, ram, regs, saved = chrs[0]
        for name, edit in (('the same character twice: drawn once', None),
                           ('a character outside the strip: see-through', {0x9C51: 0, 'hl': 0x4842}),
                           ('double height: see-through', {0x9C4A: 2}),
                           ('a code with no glyph (0x10): see-through', {'a': 0x10})):
            def setup(nx, ram, regs, edit=edit):
                for k, v in (edit or {}).items():
                    if k == 'hl':
                        regs[6], regs[7] = v >> 8, v & 255
                    elif k == 'a':
                        regs[0] = v
                    else:
                        ram[k - 0x4000] = v
            cc, nx, ex = case('chr', ram, regs, saved, setup)
            ok = ok_of(cc)
            if edit is None:                # again: the strip already shows it, no page mapped
                sim, model, mem = _patched_machine(patch, ram, regs, nx)
                run_to(sim, *_ret('chr', ram, regs))
                ok = ok and 0x50 not in model.nr
            c['painted strip: %s %s' % (name, 'ok' if ok else 'FAIL!')] += 1
    # the scroll moves and the band shift of the model against the game's own routines on random buffers
    import random
    rnd = random.Random(1)
    mem = game_memory([None, patch.main])
    for kind, entry in (('vsh', 0xCCFF), ('shr', 0xCC8D), ('shl', 0xCBEF), ('rld', 0xCBFA)):
        for trial in range(2):
            buf = bytes(rnd.randrange(256) for _ in range(BUF1 - BUF0))
            ram = bytearray(mem[0x4000:0x10000])
            ram[BUF0 - 0x4000:BUF1 - 0x4000] = buf
            regs = [0] * 28
            regs[12], regs[24] = 0x8900, entry
            ram[0x8900 - 0x4000], ram[0x8901 - 0x4000] = 0x34, 0x12
            if kind == 'rld':
                regs[6], regs[7], regs[0] = 0x62, 0x53, 0x80
            ram[0x8947 - 0x4000] = 0                     # no class-map step after the move (0xCD6C)
            sim, m2 = _original_machine(bytes(ram), regs)
            run_to(sim, 0x1234, 0x8902)
            pm = PaintModel(patch)
            pm.bit[:] = bytes((buf[i // 8] >> (7 - i % 8)) & 1 for i in range(32768))
            pm.q = [(kind,)]
            pm.apply()
            got = bytes(m2[BUF0 + i] for i in range(4096))
            want = bytes(sum(pm.bit[i * 8 + b] << (7 - b) for b in range(8)) for i in range(4096))
            c['painted model of %s against the game\'s routine %s' % (kind, 'ok' if got == want else 'FAIL!')] += 1
    if installer:
        bad = unpack_check_cases(patch)
        c['painted installer: Layer 2 set up with each option %s' % ('ok' if not bad else 'FAIL!')] += 1
    return c


def unpack_check_cases(patch):
    """The installer (x_l2on) with every option combination: Layer 2's registers and palette, the shadow cleared, the
    hook page's painted state. -> problems."""
    import itertools
    bad = []
    y = patch.syms
    ram = bytearray(49152)
    ram[MAIN - 0x4000:MAIN - 0x4000 + len(patch.main)] = patch.main
    for combo in itertools.chain.from_iterable(itertools.combinations(('enhanced', 'lives', 'immunity', 'level2'), n)
                                               for n in range(5)):
        hp = hp_read(patch, True)
        for o in combo + ('painted',):
            hp[HP_OFF['OPT'] + OPTIONS.index(o)] = 1
        pages = {27: p27_read(patch)}
        pages.update({SHPG + i: bytearray(b'\x55' * 8192) for i in range(4)})
        mem = NextMem(bytes(ram), patch.alt_image(), pages)
        mem.pages[HP] = hp
        regs = [0] * 28
        regs[12], regs[24] = 0xFF00, y['install']
        mem[0xFF00], mem[0xFF01] = 0x34, 0x12
        sim, model = _machine(mem, regs, 3, rw=True)
        nrs = []
        onr = model.nextreg

        def nr(reg, v):
            nrs.append((reg, v))
            return onr(reg, v)
        model.nextreg = nr
        from . import z80n
        z80n.install(sim, model.nextreg)
        sim.set_tracer(model)
        run_to(sim, 0x1234, 0xFF02)
        pal = bytes(v for r, v in nrs if r == 0x44)
        d = dict(nrs)
        if pal != paint_tables(patch.paint)[0]['L2PAL'] or d.get(0x12) != L2A or not d.get(0x69, 0) & 0x80 \
                or any(any(mem.pages[SHPG + i]) for i in range(4)) or hp[y['P_FRONT'] - HP_BASE] != L2A \
                or bytes(mem.pages[27][y['P_STRIP'] - 0x6000:y['P_STRIP'] - 0x6000 + 64]) != b'\xff' * 64:
            bad.append(combo)
    return bad


def installer_cases(patch, states):
    """The installer from the main block's load: sites as expected (written), one changed (none written), each
    option set (cheats over their originals, the palette, ULA+ and the panel)."""
    from .build import rom48  # noqa: F401
    import itertools
    c = collections.Counter()
    ram = bytearray(49152)
    ram[MAIN - 0x4000:MAIN - 0x4000 + len(patch.main)] = patch.main
    for a in range(0x5800, 0x5B00):
        ram[a - 0x4000] = 0x38
    syms = patch.syms

    def run(opts, change=None):
        hp = bytearray(patch.hp)
        for o in opts:
            hp[HP_OFF['OPT'] + OPTIONS.index(o)] = 1
        r = bytearray(ram)
        if change:
            r[change - 0x4000] ^= 0xFF
        mem = NextMem(r, patch.alt_image(), dict(patch.atlas_pages))
        mem.pages[HP] = hp
        regs = [0] * 28
        regs[12], regs[24] = 0xFF00, syms['install']
        mem[0xFF00], mem[0xFF01] = 0x34, 0x12
        sim, model = _machine(mem, regs, 3)
        ulap, pal = [], []
        orig, onr = model.write_port, model.nextreg

        def wp(regs_, port, value, *x):
            if port in (0xBF3B, 0xFF3B):
                ulap.append((port, value))
            return orig(regs_, port, value, *x)

        def nr(reg, v):
            if reg == 0x41:
                pal.append(v)
            return onr(reg, v)
        model.write_port = wp
        model.nextreg = nr
        from . import z80n
        z80n.install(sim, model.nextreg)
        sim.set_tracer(model)                   # the simulator binds the tracer's methods when it is set
        run_to(sim, 0x1234, 0xFF02)
        return mem, model, (ulap, bytes(pal)), hp
    for combo in itertools.chain.from_iterable(itertools.combinations(OPTIONS, n) for n in range(len(OPTIONS) + 1)):
        mem, model, ulap, hp = run(combo)
        ok = hp[HP_OFF['INSTALLED']] == 1
        for a, old, new in patch.game_sites:
            ok = ok and bytes(mem[a + k] for k in range(len(new))) == new
        for o, (bs, *_x) in CHEATS.items():
            for a, old, new in bs:
                ok = ok and mem[a] == (new if o in combo else old)
        ulap, pal = ulap
        ok = ok and pal == patch.atlas['pal_enh' if 'enhanced' in combo else 'pal_def']
        sc = 'scenery' in combo
        want = [(0xBF3B, i) if k == 0 else (0xFF3B, ula_plus()[i]) for i in range(64) for k in (0, 1)]
        ok = ok and ulap == (want + [(0xBF3B, 0x40), (0xFF3B, 1)] if sc else [])
        panel = all(((mem[a] & 0x80) != 0) == (sc and not (2 <= (a - 0x5800) // 32 < 20 and 1 <= (a & 31) <= 20))
                    for a in range(0x5800, 0x5B00))
        ok = ok and panel
        c['installer %s %s' % ('+'.join(combo) or 'default', 'ok' if ok else 'FAIL!')] += 1
    mem, model, ulap, hp = run((), change=0xCA78)
    ok = hp[HP_OFF['INSTALLED']] == 0 and all(mem[a] == patch.main[a - MAIN] for a, o, n in patch.game_sites
                                               if a != 0xCA78 and a >= MAIN)
    c['installer with a site changed writes none %s' % ('ok' if ok else 'FAIL!')] += 1
    return c


def _neg(patch, sym, new):
    """A copy of the patch with bytes at a hook symbol changed (HP code or ROM)."""
    p = copy.copy(patch)
    a = patch.syms[sym]
    if a >= HP_BASE:
        hp = bytearray(patch.hp)
        hp[a - HP_BASE:a - HP_BASE + len(new)] = new
        p.hp = bytes(hp)
    else:
        page = bytearray(patch.page)
        page[a - 0x2000:a - 0x2000 + len(new)] = new
        p.page = bytes(page)
    return p


def negative_patches(patch):
    """(name, broken patch): each must be caught."""
    out = [('the plotter\'s stores left on', _neg(patch, 'p_plot.neg', b'\x06\x77')),
           ('Y two lines low', _neg(patch, 'addfig.neg', b'\xc6\x1a')),
           ('old sprites not hidden', _neg(patch, 'p_show.neg', b'\xaf\x00\x00')),
           ('the buffer clear keeps the sprites', _neg(patch, 't_clr.neg', b'\x00\x00\x00'))]
    p = copy.copy(patch)
    at = copy.copy(patch.atlas)
    at['patterns'] = dict(at['patterns'])
    e = max(at['patterns'], key=lambda n: sum(1 for d, s, k in at['ents'] if k == 'player') and n)
    pl = [n for n, (d, s, k) in enumerate(at['ents']) if k in ('player', 'enemy') and n in at['patterns']]
    pages = {k: bytearray(v) for k, v in patch.atlas_pages.items()}
    for n in pl:
        data = bytearray(at['patterns'][n])
        data[0:128], data[128:256] = data[128:256], data[0:128]           # top left and top right swapped
        at['patterns'][n] = bytes(data)
        pg, off = ATLAS_P0 + n // 16, (n % 16) * 512
        pages[pg][off:off + 512] = data
    p.atlas, p.atlas_pages = at, pages
    out.append(('the tanks\' pictures with their halves swapped', p))
    return out


MISSING_NEGATIVES = (('t_bend', 'the blit\'s end ran the painted window with no painting (t_bend: its P_ON test removed)'),
                     ('h_dplot', 'a plot\'s time went to the debt with no painting (h_dplot: its P_ON test removed)'),
                     ('t_clr', 'a buffer clear queued for the shadow with no painting (t_clr: its P_ON test removed)'))


def missing_negatives(patch, rzx_path, stop=None):
    """The painted build with no painting, each P_ON test in turn removed (JR Z -> NOP NOP): the default build's checks
    must catch the painted code running. -> [(name, what caught it)]."""
    test = bytes([0x3A]) + patch.syms['P_ON'].to_bytes(2, 'little') + b'\xB7\x28'     # LD A,(P_ON) / OR A / JR Z
    res = []
    for sym, name in MISSING_NEGATIVES:
        q = copy.copy(patch)
        a = patch.syms[sym]
        if a >= HP_BASE:
            hp = bytearray(patch.hp)
            k = hp.index(test, a - HP_BASE)
            hp[k + 4:k + 6] = b'\0\0'
            q.hp = bytes(hp)
        else:
            pg = bytearray(patch.page)
            k = pg.index(test, a - 0x2000)
            pg[k + 4:k + 6] = b'\0\0'
            q.page = bytes(pg)
        try:
            c, ex = verify(missing_view(q), rzx_path, stop=stop or 1500)[:2]
            by = sorted(k for k in c if k.endswith('!'))
        except Exception as e:                  # the painted code run with no page 27: the run itself breaks
            by = ['run: %s' % str(e)[:80]]
        res.append((name, by))
    return res


def negatives(patch, states, rzx_path, stop=1500):
    """Each broken patch through a short replay (the recording with game over: sprites shown at a buffer clear) and the
    unit cases. -> [(name, what caught it)]."""
    res = []
    for name, p in negative_patches(patch):
        c, ex = verify(p, rzx_path, stop=stop)
        by = sorted(k for k in c if k.endswith('!'))
        by += sorted('unit: ' + k for k in unit_tests(p, states, installer=False) if k.endswith('FAIL!'))
        res.append((name, by))
    return res


# ---------------------------------------------------------------------------------------------
# auto
# ---------------------------------------------------------------------------------------------

def auto(a, z80, name, out, say):
    from . import runchecks
    say('Game      : %s' % name)
    say('Engine    : super_tank_simulator (tape start: ROM LD-BYTES fed, sites at the main block; figures as sprites)')
    if _md5(open(z80, 'rb').read()) != START_MD5:
        raise ValueError('start state: expected %s (MD5 %s)' % (START, START_MD5))
    d, blocks = inputs(z80)
    src = os.environ.get('NEXCLASH_ASSETS_FROM')
    if src:
        say('Assets    : %d read back from the recipe\'s export in %s' % (import_recipe(src), src))
    else:
        IMPORTED.clear()
    atlas, paint = art(d, blocks)
    say('Atlas     : %d entries (figures %d, shots 4), %d palette rows, %d pages; colour map %s' % (
        len(atlas['ents']), len(atlas['patterns']), len(atlas['rows']), (len(atlas['patterns']) + 15) // 16,
        'the recipe\'s export' if src else os.path.basename(COLOURS)))
    ok = True
    built = {}
    for label, plain, fn in (('Plain', True, name + '.nex'), ('Sprites', False, name + '_sprites.nex')):
        path = os.path.join(out, fn)
        patch, conv = build(z80, path, blocks, atlas, plain=plain)
        from . import nextboot
        bad = []
        for nl in (False, True):
            bad += nextboot.check(path, z80, patch, (conv[1], conv[1] + len(conv[2])), nexload=nl)
        ok = ok and not bad
        built[label] = (patch, path)
        say('%-10s: %s  %s  boot %s (tail 0x%04X, %d bytes)' % (label, fn, _md5(open(path, 'rb').read()),
                                                               'OK' if not bad else 'differs %s' % str(bad[:3])[:200],
                                                               conv[1], len(conv[2])))
    patch, spr = built['Sprites']
    pack_path = os.environ.get('NEXCLASH_PACK_PATH') or None    # a test build: the pack's path built in
    for o in OPTIONS:                            # the .nxc's options: one hook-page byte each; Painted scenery its own
        vp = os.path.join(out, '%s_sprites_%s.nex' % (name, o))    # code and its option byte; the art in the pack
        p, conv = build(z80, vp, blocks, atlas, options=(o,), paint=paint, pack_path=pack_path)
        diff = sum(1 for x, y in zip(open(vp, 'rb').read(), open(spr, 'rb').read()) if x != y)
        if o != 'painted':
            say('Option    : %s  %s (%s; %d byte differs from the default)' % (
                os.path.basename(vp), _md5(open(vp, 'rb').read()), o, diff))
            ok = ok and diff == 1
            continue
        from . import nextboot
        bad = []
        for nl in (False, True):
            bad += nextboot.check(vp, z80, p, (conv[1], conv[1] + len(conv[2])), nexload=nl)
        banks = painted_banks(vp, spr)
        ok = ok and not bad and set(banks) <= {10, 12, 13, PACK_BANK}   # 10: setup and the stub's register block
        built['Painted'] = (p, vp)
        say('Option    : %s  %s (painted: banks %s differ from the default: the hooks, s_pack, the reader; boot %s)' % (
            os.path.basename(vp), _md5(open(vp, 'rb').read()), banks, 'OK' if not bad else 'differs %s' % str(bad[:3])[:200]))
        from . import nxb
        open(os.path.join(out, name + '.nxb'), 'wb').write(p.pack)
        json.dump({'file': name + '.nxb', 'game_id': PACK_GAME_ID, 'fits': PACK_FITS, 'codec': PACK_CODEC,
                   'entries': p.pack_made}, open(os.path.join(out, name + '_nxb.json'), 'w'), indent=1)
        say('Pack      : %s.nxb  %d bytes, 1 entry (%d bytes), SHA-256 %s, fits %s, codec %s%s' % (
            name, len(p.pack), p.pack_made[0]['length'], hashlib.sha256(p.pack).hexdigest(), PACK_FITS, PACK_CODEC,
            '; test build: path %s' % pack_path if pack_path else ''))
    json.dump(DECISIONS, open(os.path.join(out, name + '_decisions.json'), 'w'))
    ts = os.path.join(out, name + '_tape_start.z80')     # the .nxc's start: the delivery in it (three layers)
    tape_start(z80, ts)
    say('Tape start: %s  %s  (%s + the feeder at 0x%04X, CALL 0x%04X at 0x%04X)' % (
        os.path.basename(ts), _md5(open(ts, 'rb').read()), START, FEED, FEED, FEED_SITE[0]))
    dl = delivery_tests(ts, [os.path.join(d, TAP)])
    ok = ok and not any(k.endswith('!') for k in dl)
    say('Delivery  : %s' % ', '.join('%s %d' % kv for kv in sorted(dl.items())))
    json.dump({'tape': {'start': os.path.basename(ts), 'tape_banks': list(TAPE_BANKS)}},
              open(os.path.join(out, name + '_tape_outputs.json'), 'w'), indent=1)
    a.no_nxc = True                             # the .nxc is a tape target: make_nxc (games/super_tank_simulator.md)
    if getattr(a, 'decisions', None):
        say('Result    : %s (rebuild, no verification)' % ('PASSED' if ok else 'FAILED'))
        return ok
    for label in ('Plain', 'Sprites', 'Painted'):
        p, path = built[label]
        if label == 'Painted':          # the simulated boot has no card (a test build's path fails): the game's sites
            p = missing_view(p)
        bad = loader_check(path, p, d) + loader_check(path, p, d, nexload=True)
        ok = ok and not bad
        say('Loader    : %s: boot -> tape loader -> fed SCREEN$ and main block -> sites -> 0x%04X: %s %s' % (
            label, ENTRY, 'RAM as tap2sna\'s load (FRAMES, dead stack apart), registers but F, HL, R'
            if not bad else 'DIFFERS', bad[:3] if bad else ''))
    p, path = built['Painted']
    bad = painted_boot_check(path, p)
    ok = ok and not bad
    say('Boot      : Painted with no pack%s: P_ON 0, the site table cut, the game\'s sites only, Layer 2 never on: %s'
        % (' (the simulated boot has no card)' if pack_path else '', 'AS BUILT' if not bad else bad))
    c, negs = setup_tests(p)
    cf = [k for k in c if k.endswith('!')]
    ok = ok and not cf and all(negs.values())
    say('Pack read : start-up read on a simulated card, %d cases -> %s' % (
        sum(v for k, v in c.items() if k.endswith(' ok')) + len(cf), 'PASS' if not cf else 'FAILED %s' % cf))
    for label, caught in negs.items():
        say('Negative  : pack read: %s -> %s' % (label, 'DETECTED' if caught else 'NOT DETECTED'))
    ms, frames = read_time(c, p.pack_made[0]['length'])
    say('Pack time : once, at start-up, before the game runs: %d T at 28 MHz + %d bytes from the card = about %d ms '
        '(%.1f frames); never during play' % (c['T read'], c['card bytes read'], round(ms), frames))
    states = []
    for r in a.rzx or []:
        c, ex, st = verify(patch, r, stop=getattr(a, 'quick', None), collect=4)
        states += st
        c = collections.Counter({k: v for k, v in c.items() if not k.startswith(('collected ', 'seen '))})
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        ok = ok and not fails
        runchecks.measured(runchecks.RUN, 'events_' + os.path.basename(r), sum(v for k, v in c.items()
                                                                             if k.endswith(' ok')), len(fails))
        say('Verify    : %s  %s -> %s' % (os.path.basename(r), ', '.join('%s %d' % kv for kv in sorted(c.items())),
                                         'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for e in ex[:6]:
            say('            %s' % str(e)[:200])
    pstates = []
    for opts in (('painted',), ('painted', 'enhanced')):
        pp = STSPatch(blocks, atlas, options=opts, paint=paint)
        carry, shots = [], {}
        for r in a.rzx or []:
            fo = dict.fromkeys(MOCKUP_FRAMES) if 'bot' in os.path.basename(r) else {}
            res = verify(pp, r, stop=getattr(a, 'quick', None), collect=4 if len(opts) == 1 else 0, carry=carry,
                         frames_out=fo)
            c, ex, st = res if len(res) == 3 else res + ([],)
            pstates += st
            shots.update(fo)
            c = collections.Counter({k: v for k, v in c.items() if not k.startswith(('collected ', 'seen '))})
            fails = {k: v for k, v in c.items() if k.endswith('!')}
            ok = ok and not fails
            say('Verify    : %s  %s  %s -> %s' % ('+'.join(opts), os.path.basename(r),
                                                 ', '.join('%s %d' % kv for kv in sorted(c.items())),
                                                 'IDENTICAL' if not fails else 'FAILED %s' % fails))
            for e in ex[:6]:
                say('            %s' % str(e)[:200])
        mp = missing_view(pp)               # the same build with no painting: the default build's checks
        for r in a.rzx or []:
            res = verify(mp, r, stop=getattr(a, 'quick', None))
            c, ex = res[0], res[1]
            c = collections.Counter({k: v for k, v in c.items() if not k.startswith(('collected ', 'seen '))})
            fails = {k: v for k, v in c.items() if k.endswith('!')}
            ok = ok and not fails
            say('Verify    : %s (no pack)  %s  %s -> %s' % ('+'.join(opts), os.path.basename(r),
                                                           ', '.join('%s %d' % kv for kv in sorted(c.items())),
                                                           'IDENTICAL' if not fails else 'FAILED %s' % fails))
            for e in ex[:6]:
                say('            %s' % str(e)[:200])
        if len(opts) == 1:
            for f, data in sorted(shots.items()):
                if data is not None:
                    open(os.path.join(out, '%s_painted_frame%d.l2' % (name, f)), 'wb').write(data)
                    say('Frame     : %d: Layer 2 shown kept (%s_painted_frame%d.l2; the mock-up check, games/'
                        'super_tank_simulator.md)' % (f, name, f))
    if a.rzx:
        miss = [k for k in KINDS.values() if not any(s[0] == k for s in states)]
        miss += [k for k in PAINT_KINDS.values() if not any(s[0] == k for s in pstates)]
        if miss:
            say('Coverage  : no state collected for %s' % ', '.join(miss))
    if a.rzx and states:
        u = unit_tests(patch, states)
        uf = [k for k in u if 'FAIL!' in k]
        ok = ok and not uf
        say('Unit      : %s -> %s' % (', '.join('%s %d' % kv for kv in sorted(u.items())), 'PASS' if not uf
                                     else 'FAILED %s' % uf))
        neg = negatives(patch, states, a.rzx[-1])
        pp = STSPatch(blocks, atlas, options=('painted',), paint=paint)
        u = painted_unit_tests(pp, pstates)
        uf = [k for k in u if 'FAIL!' in k]
        ok = ok and not uf
        say('Unit      : painted: %s -> %s' % (', '.join('%s %d' % kv for kv in sorted(u.items())), 'PASS' if not uf
                                              else 'FAILED %s' % uf))
        neg += painted_negatives(pp, pstates, a.rzx[0])
        neg += missing_negatives(pp, a.rzx[0], getattr(a, 'quick', None))
        caught = sum(1 for n, by in neg if by)
        ok = ok and caught == len(neg)
        for n, by in neg:
            by = [k.replace('MISMATCH', 'difference').replace('!', ' (caught)') for k in by]
            say('Negative  : %s -> %s' % (n, 'DETECTED (%s)' % ', '.join(by) if by else 'NOT DETECTED'))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok


# ---------------------------------------------------------------------------------------------
# The .nxc (a tape target: docs/NXC_PATCHES.md 2)
# ---------------------------------------------------------------------------------------------

COLOUR_SET = ('Enhanced', 'enhanced')      # the menu's colours line (KIND_COLOURS: not one of the 4 toggles)
# Painted scenery took Military scenery's place (the menu holds 4 toggles; the owner chose the painting 2026-11-30)
TOGGLES = (('Painted scenery', 'painted', False), ('Infinite lives', 'lives', True), ('Immunity', 'immunity', True),
           ('Start at level 2', 'level2', True))
SCREEN_OFFSET = 191                         # the SCREEN$ data in the .tap (build_screen: shown while patching)
PATCH_VERSION = '1.3'                       # 1.2: 1.1 (Painted scenery) + the tape start; 1.3: the painting in the .nxb
MOCKUP_FRAMES = (4581, 5504, 10005)         # the owner's painted mock-ups' frames of the bot recording


def make_nxc(ref_dir, build_dir, name, out, proof=None, patch_by=None, pack_path=None):
    """GAME.nxc from the auto outputs and the player's TAP: TAP1 from the tape start (tape_start: the loader entry with
    the feeder; the fix off runs from it alone, delivery_tests on what the .nxc writes with the fix off) with the
    tape's blocks as banks 16-18, the loading picture from the player's own file while patching, Enhanced as the
    colours line, the other options as toggles; every combination rebuilt and compared (pack_path: a test build's,
    as auto had it). INF1's nxb key is not written here (nxb.set_inf1, after every other field). -> (path, lines,
    combinations)."""
    import itertools
    from . import nxc, nxcout
    nxc.ZX0_DIR = nxcout.zx0_dir()
    tap = os.path.join(ref_dir, TAP)
    start = os.path.join(ref_dir, START)
    base = os.path.join(build_dir, name + '_sprites.nex')
    game = open(tap, 'rb').read()
    tstart = os.path.join(build_dir, name + '_tape_start.z80')   # the delivery in TAP1 (with the fix on and off)
    tape_start(start, tstart)
    argv = ['make', base, tap, '--start', tstart, '-o', out, '--file', TAP, '--title', 'Super Tank Simulator',
            '--publisher', 'Code Masters, 1989', '--patch-version', PATCH_VERSION, '--no-cap', '--zxdb', '9434',
            '--colours', '%s=%s' % (COLOUR_SET[0], os.path.join(build_dir, '%s_sprites_%s.nex' % (name, COLOUR_SET[1])))]
    for b in TAPE_BANKS:
        argv += ['--tape-bank', str(b)]
    if patch_by:
        argv += ['--patch-by', patch_by]
    n = 0
    for label, o, logic in TOGGLES:
        argv += ['--toggle-logic' if logic else '--toggle',
                 '%s=%s' % (label, os.path.join(build_dir, '%s_sprites_%s.nex' % (name, o)))]
        if logic:
            n += 1
            argv += ['--proof', 'toggle_%d=%s' % (n, CHEATS[o][2] + '; checked in play on the original')]
    for k, v in (proof or {}).items():
        argv += ['--proof', '%s=%s' % (k, v)]
    lines = nxcout.run_make(nxc, argv)
    f = nxc.set_field(open(out, 'rb').read(), game, 'build_screen', str(SCREEN_OFFSET))
    open(out, 'wb').write(f)
    if nxc.apply(f, game=game) != open(base, 'rb').read():
        raise ValueError('the .nxc does not rebuild the default build')
    checked = []
    off = _fix_off(f, game, open(tstart, 'rb').read())            # the clash fix off: TAP1 alone
    dl = delivery_tests(off, [tap])
    if any(k.endswith('!') for k in dl):
        raise ValueError('the .nxc with the fix off: %s' % dict(dl))
    checked.append('fix off: %s' % ', '.join('%s %d' % kv for kv in sorted(dl.items())))
    blocks = tape_blocks(game)
    atlas, paint = art(ref_dir, blocks)
    for enh in (False, True):
        for r in range(0, len(TOGGLES) + 1):
            for combo in itertools.combinations(TOGGLES, r):
                opts = (('enhanced',) if enh else ()) + tuple(o for _, o, _ in combo)
                if not opts:
                    continue
                tmp = out + '.tmp.nex'
                build(start, tmp, blocks, atlas, options=opts, paint=paint, pack_path=pack_path)
                want = open(tmp, 'rb').read()
                os.remove(tmp)
                got = nxc.apply(f, game=game, colours=COLOUR_SET[0] if enh else None,
                                toggles=[label for label, _, _ in combo])
                if got != want:
                    raise ValueError('options %s: the .nxc does not rebuild their build' % (opts,))
                checked.append('+'.join(opts))
    return out, lines, checked


if __name__ == '__main__':
    import sys
    if len(sys.argv) >= 5 and sys.argv[1] == 'nxc':
        path, lines, checked = make_nxc(sys.argv[2], sys.argv[3], RECORD, sys.argv[4],
                                        patch_by=sys.argv[5] if len(sys.argv) > 5 else None)
        print('\n'.join(l for l in lines if l.strip())[-2000:])
        print('combinations rebuilt exactly: %s' % ', '.join(checked))
    elif len(sys.argv) == 3 and sys.argv[1] == 'colours':
        from . import common
        ref = common.reference_dir()
        tapb = open(os.path.join(ref, RECORD, TAP), 'rb').read()
        cm = read_sheets(sys.argv[2], game_memory(tape_blocks(tapb)))
        build_atlas(game_memory(tape_blocks(tapb)), cm)
        json.dump(cm, open(os.path.join(_HERE, '..', COLOURS), 'w'), indent=0)
        print('colour map: %d entries -> %s' % (len(cm['entries']), COLOURS))
    else:
        print('python -m nexclash.super_tank_simulator nxc REFERENCE_DIR BUILD_DIR OUT.nxc [PATCH_BY]\n'
              'python -m nexclash.super_tank_simulator colours SHEET_DIR')
