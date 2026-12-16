"""Nodes of Yesod (Odin, 1985, 128K release) engine 'nodes_of_yesod'. Additive module: reachable only through is_nodes_of_yesod(). Facts, design, results: games/nodes_of_yesod.md.

The game XORs each figure into a back buffer at 0xE400 and copies the changed rectangle to the screen (36684); it then paints the ink of the empty cells the figure covers (36889).
Everything in the buffer stays as it was; only the copy and the paint stop writing, so the only memory that differs from the original is the screen.
Every figure change passes one place, 36680, with IX at the object: the hook sets that object's sprites from its record (fixed colour from the graphic's own header).
Patterns are built here from the two pointer tables (0xB700, 0xC700), so a figure the recordings never reach has its patterns too.
"""
import collections
import hashlib
import json
import os

from . import enginekit
from .detectors import nodes_of_yesod_load_profile as load_profile

ROM_ORG = 0x386E
ALT_PAGE, ALT_BANK = 24, 12
PAT_PAGE0 = 26
TAIL_ADDR = 0xB440                  # 0xB3BB-0xB500 zero, never touched in the recordings
STATE_LO, STATE_HI = 0xB3BB, 0xB422  # backdrop and Enhanced HUD flags; v1.6 pace windows
V_WT0, V_PD, V_IRQ_SERIAL = 0xB419, 0xB41D, 0xB410
BACKDROP_FLAG = 0xB417 - STATE_LO
HUD_FLAG = 0xB418 - STATE_LO
HELD, SHOWN, V_DROP, V_CLIP = 0xB3C0 - STATE_LO, 0xB3E0 - STATE_LO, 0xB3F0 - STATE_LO, 0xB3F2 - STATE_LO
T_INDEX, T_FRAME = 0x0200, 0x1800
ROM_KEEP = 0x1F50
BUGGY_CLIP = 0x92C0                  # table entry 19 falls through into the mirrored entry: the game's own bug, a figure 4 bytes wide with one column left in the screen
G_LOW, G_SPAN = 0xB200, 0x2C00
BLIT, ROOM, NEW1, NEW2, OVER, TELE = 36680, 34268, 33766, 33946, 38127, 41596
OBJ0, NOBJ = 0xFC00, 16
SITES_ORIG = {36851: ('dd7e05', 'e_attr_enter'), 36898: ('15c2fb8f', 'e_attr_row'), 40048: ('dd21e0fd', 'e_player'), 39083: ('f5c5d5', 'e_irq_in'), 39125: ('e1d1c1', 'e_irq_out'), 31996: ('7ee60f', 'e_random'), 36889: ('77', 'e_attr'), BLIT: ('060008', 'e_blit'), ROOM: ('21135b', 'e_room'), NEW1: ('210040', 'e_new1'), NEW2: ('210040', 'e_new2'),
              OVER: ('210040', 'e_over'), TELE: ('210058', 'e_tele')}
STORES = {36889: (b'\x77', b'\x00'), 40371: (b'\x36\x47', b'\x18\x00'), 40374: (b'\x77', b'\x00'), 40379: (b'\x36\x47', b'\x18\x00'), 40382: (b'\x36\x47', b'\x18\x00')}
EXIT = {36851: 36854, 36898: 36902, 40048: 40052, 39083: 39086, 39125: 39128, 31996: 31999, 36889: 36890, BLIT: 36843, ROOM: 34271, NEW1: 33769, NEW2: 33949, OVER: 38130, TELE: 41599}
KIND = {36851: 'attribute_enter', 36898: 'attribute_row', 40048: 'player', 39083: 'irq_in', 39125: 'irq_out', 31996: 'random', 36889: 'attribute', BLIT: 'blit', ROOM: 'room', NEW1: 'new1', NEW2: 'new2', OVER: 'over', TELE: 'tele'}
INTERIORS = tuple(a + k for a, (old, _) in SITES_ORIG.items() for k in range(1, len(bytes.fromhex(old)))
                  if a + k not in (36682, 31997, 39084, 39085, 39126, 39127, 36899))
LDIR, LDIR_END = 36684, 36686
RNDREAD, RNDNEXT = 31996, 31997      # LD A,(HL) at a random address (H = L = R): can land on the screen
ROOMV = 23309
BOTTOM = 36486
PLAY_LINES = 168
INK, FILL, OUTLINE, WHITE = 1, 2, 3, 4
NORMAL = [0x00, 0x02, 0xC0, 0xC2, 0x18, 0x1A, 0xD8, 0xDA]
BRIGHT = [0x00, 0x03, 0xE0, 0xE3, 0x1C, 0x1F, 0xFC, 0xFF]
SPARE = [0x03, 0xE0, 0xE3, 0x1C, 0x1F, 0xFC, 0x18, 0x1A, 0xD8, 0x02, 0xC0]        # entries 5-15: colours for a painted sheet, each default ink among them
ALCHIEM = {0xB29D, 0xB2C0, 0xB2E3, 0xB306}     # white, but for the top right cell, as the game paints them (40371-40382)
MIN_OUTLINE = 24
MIN_DENSE = 0.22                    # ink pixels / box below this: a cloud of dots, not a body: no fill, no outline
FULL = (1 << 256) - 1

_HERE = os.path.dirname(os.path.abspath(__file__))
COLOURS = os.path.join(_HERE, '..', 'docs', 'profiles', 'nodes_of_yesod_colours.json')
# the tape's loading screen (the 6,914-byte block of the 128K .tap, flag and checksum dropped), beside the snapshot: game
# data, never in this repo. With it auto also writes the published .nxc's bare builds (1.6: default 71a5351b, Enhanced
# 59d95f3a, Backdrops 6a2597ef, Enhanced + Backdrops b9928a6e).
LOAD_SCREEN = 'nodes_of_yesod_loading.scr'
# 1.8: Painted scenery (was Backdrops) reads its two planes from the picture pack beside the patch (docs/formats/NXB.md)
PACK_BANK, PACK_PAGE, PACK_BUF = 24, 48, 50     # the reader (bank 24's lower page, every build lists bank 24), its buffer
PACK_SYSTEM, PACK_GAME_ID = 'spectrum-next', 'nodes-of-yesod-1985'      # nxc-common catalogue/zx-spectrum.json
PACK_FITS, PACK_CODEC = 'nodes-of-yesod.backdrops.1', 'nxc.nodes-of-yesod-backdrop-zx0@1'
PACK_TOGGLE = 'Painted scenery'
PLANES = ((1, 'aurora', 36, 'the surface sky (aurora), 256 x 192, 16 colours from Layer 2 palette index 0'),
          (2, 'cavern', 42, 'the cavern walls, 256 x 192, 16 colours from Layer 2 palette index 16'))
PLANE_BANKS = range(18, 24)                     # the planes' pages 36-47: in no build's list, the reader fills them
TEST_PATH = 'c:/nxc/Tests/Nodes of Yesod 1.8 test/Nodes of Yesod (1985)(Odin Computer Graphics)(128K).nxb'
# The recipe's spans (1.8): the pattern pages from their second pattern (the first 128 bytes hold the handler's 0xF3),
# the HUD portrait in bank 7 (its 12 tiles, three rows of 4 map cells of 2 bytes)
PAT_PAGES, PAT_SKIP, PAT_LEN = range(PAT_PAGE0, PAT_PAGE0 + 10), 128, 8192 - 128
HUD_TILES, HUD_MAP = 0x1B00, (0x1ED8, 0x1F28, 0x1F78)
HUD_ADDRS = list(range(HUD_TILES, HUD_TILES + 384)) + [a + k for a in HUD_MAP for k in range(8)]
LOAD_MD5 = '3afc516842c5c51bc082ac7eb1847221'


def load_colours(path=None):
    from .recolour import build_colours_path
    from . import coloursheet as cs
    return cs.load(path or build_colours_path(COLOURS))


# ---------------------------------------------------------------------------------------------
# Graphics
# ---------------------------------------------------------------------------------------------

def view_from_snapshot(path):
    """64K with banks 5, 2, 0 (the game's map in play): graphics come from here, and match the play state byte for byte."""
    from .z80tonex import Z80Snapshot
    s = Z80Snapshot(path)
    return bytes(16384) + bytes(s.banks[5]) + bytes(s.banks[2]) + bytes(s.banks[0])


def catalog(mem):
    """Every usable graphic the two pointer tables name -> {address of the rows: (w, h, colour, bytes wide)}. The rest of the tables' 256 words are not graphics."""
    out = {}
    for base in (0xB700, 0xC700):
        for i in range(128):
            p = mem[base + 2 * i] | mem[base + 2 * i + 1] << 8
            if p < G_LOW + 3 or p >= G_LOW + G_SPAN - 3:
                continue
            w, h, c = mem[p], mem[p + 1], mem[p + 2]
            if not (1 <= w <= 32 and 1 <= h <= 32) or not c & 7:
                continue
            bw = (w - 1) // 8 + 1
            out[p + 3] = (w, h, c, bw)
    return out


def shape(bw, h):
    return (bw * 8 + 2 + 15) // 16, (h + 2 + 15) // 16


def line_of_colour(c):
    return (c & 7) | (8 if c & 0x40 else 0)


def palette():
    out = bytearray(256)
    for line in range(16):
        ink = (BRIGHT if line & 8 else NORMAL)[line & 7]
        e = [0, ink, 0, 0x00 if line & 7 == 7 else 0xFF, 0xFF] + SPARE
        out[line * 16:line * 16 + 16] = bytes(e)
    return bytes(out)


def bits_of(mem, g, bw, h):
    return [int.from_bytes(bytes(mem[g + y * bw:g + (y + 1) * bw]), 'big') for y in range(h)]


def key_for(g, y, bx):
    return '%04X:%d' % (g + y * ((bx >> 8) or 1), bx & 255)


def patterns(mem, g, info, cmap=None, outline=False):
    """cols * rows patterns of 128 bytes. The graphic sits one pixel in from the left and the top, so the outline never covers it. Nibble 1 ink,
    2 black fill inside the silhouette, 3 outline. Clear pixels: 0. The map overrides per (graphic byte, bit)."""
    w, h, c, bw = info
    cols, rows = shape(bw, h)
    H, W = rows * 16, cols * 16
    can = [[0] * W for _ in range(H)]
    rows_bits = bits_of(mem, g, bw, h)
    n = 0
    for y, v in enumerate(rows_bits):
        for x in range(bw * 8):
            if v >> (bw * 8 - 1 - x) & 1:
                can[y + 1][x + 1] = INK
                n += 1
    box = bw * 8 * h
    body = n >= MIN_OUTLINE and n / box >= MIN_DENSE
    if g in ALCHIEM:
        for y in range(H):
            for x in range(W):
                if can[y][x] and not (x - 1 >= 8 and y - 1 < 8):
                    can[y][x] = WHITE
    if body:
        fills = []
        for y in range(H):
            row = can[y]
            xs = [x for x in range(W) if row[x]]
            if not xs:
                continue
            for x in range(xs[0] + 1, xs[-1]):
                if row[x]:
                    continue
                if any(can[yy][x] for yy in range(y)) and any(can[yy][x] for yy in range(y + 1, H)):
                    fills.append((y, x))
        for y, x in fills:
            can[y][x] = FILL
        edge = []
        for y in range(H):
            for x in range(W):
                if can[y][x]:
                    continue
                if any(0 <= y + dy < H and 0 <= x + dx < W and can[y + dy][x + dx] for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0))):
                    edge.append((y, x))
        if outline:
            for y, x in edge:
                can[y][x] = OUTLINE
    if cmap:
        for y in range(h):
            for bx in range(bw):
                e = cmap.get('%04X' % (g + y * bw + bx))
                if not e or (e[0] is not None and e[0] != mem[g + y * bw + bx]):   # stored maps: null check
                    continue
                for k in range(8):
                    if e[2][k]:
                        can[y + 1][bx * 8 + k + 1] = e[2][k]
                    elif len(e) > 3 and e[3] & (0x80 >> k):
                        can[y + 1][bx * 8 + k + 1] = 0
    out = bytearray()
    for ry in range(rows):
        for cx in range(cols):
            for y in range(16):
                row = can[ry * 16 + y][cx * 16:cx * 16 + 16]
                for k in range(0, 16, 2):
                    out.append(row[k] << 4 | row[k + 1])
    return bytes(out)


def build_tables(mem, cmap=None, outline=False):
    """-> (the alt ROM's low 8K: the ROM with the tables at 0x0200-0x1FFF, {page: 8K}, {graphic: frame number}). The layout does not depend on the map. Every page has 0xF3 at offset 0 (the handler's JR offset) and tiles from 128."""
    from .build import rom48
    state = bytearray(rom48()[:0x2000])
    state[T_INDEX:ROM_KEEP] = bytes(ROM_KEEP - T_INDEX)      # the game calls 0x1F54 (BREAK-KEY) and 0x22B0: both stay
    pages = {}
    page, idx = PAT_PAGE0, 0
    nums = {}
    cat = catalog(mem)
    for num, g in enumerate(sorted(cat), 1):
        info = cat[g]
        w, h, c, bw = info
        cols, rows = shape(bw, h)
        n = cols * rows
        if n > 6:
            raise ValueError('graphic %04X needs %d tiles' % (g, n))
        if idx + n > 63:
            page, idx = page + 1, 0
        d = patterns(mem, g, info, cmap, outline)
        pg = pages.setdefault(page, bytearray(8192))
        pg[0] = 0xF3
        pg[128 + idx * 128:128 + (idx + n) * 128] = d
        state[T_INDEX + ((g - G_LOW) >> 1)] = num
        state[T_FRAME + num * 8:T_FRAME + num * 8 + 6] = bytes([page, idx, cols, rows, line_of_colour(c), bw])
        nums[g] = num
        idx += n
    # RST 0x30 replaces the one-byte attribute store. The original branch to
    # INC L at 36890 stays intact; no jump spans that second entry point.
    attr = int(load_profile()['hooks']['syms']['e_attr'], 16)
    state[0x30:0x33] = bytes([0xC3, attr & 255, attr >> 8])
    helpers = bytes.fromhex(load_profile()['hooks'].get('helpers', ''))
    state[0x1E80:0x1E80 + len(helpers)] = helpers
    aux = bytes.fromhex(load_profile()['hooks'].get('aux', ''))
    state[0x1C50:0x1C50 + len(aux)] = aux
    for i in range(64):
        state[0x1E00 + i] = original_random_rom()[i * 257]
    for i in range(0x40, 0x58):
        a = i * 257
        y = ((a >> 8) & 7) | ((a >> 2) & 0x38) | ((a >> 5) & 0xC0)
        ptr = 0xE400 + y * 32 + (a & 31)
        at = 0x1E40 + 2 * (i - 0x40)
        state[at:at + 2] = ptr.to_bytes(2, 'little')
    return bytes(state), {k: bytes(v) for k, v in pages.items()}, nums


# ---------------------------------------------------------------------------------------------
# Painted scenery's two planes and the picture pack (1.8)
# ---------------------------------------------------------------------------------------------

IMPORTED = {}       # NEXCLASH_ASSETS_FROM=<a recipe's export>: the builds and the pack are made from these


def _md5(b):
    return hashlib.md5(b).hexdigest()


def read_planes():
    """-> {number: (49,152 palette numbers, 32 palette bytes)}: the owner's two planes (assets/nodes_of_yesod: aurora,
    cavern, each .bin and .pal from the .png beside them), or a recipe export's (IMPORTED)."""
    out = {}
    assets = os.path.join(_HERE, '..', 'assets', 'nodes_of_yesod')
    for num, name, page, _what in PLANES:
        if name in IMPORTED:
            pixels, pal = IMPORTED[name]
        else:
            pixels = open(os.path.join(assets, name + '.bin'), 'rb').read()
            pal = open(os.path.join(assets, name + '.pal'), 'rb').read()
        if len(pixels) != 49152 or len(pal) != 32:
            raise ValueError('%s needs a 256x192 indexed plane and 16 paired RGB333 palette entries' % name)
        lo = 16 * (num - 1)
        if any(not lo <= v < lo + 16 for v in pixels):
            raise ValueError('%s: palette numbers outside %d-%d' % (name, lo, lo + 15))
        out[num] = (bytes(pixels), bytes(pal))
    return out


def plane_sources():
    """-> {number: [{file, md5}]}: what each plane is made from."""
    assets = os.path.join(_HERE, '..', 'assets', 'nodes_of_yesod')
    out = {}
    for num, name, page, _what in PLANES:
        if name in IMPORTED:
            out[num] = [dict(file=IMPORTED[name + '.file'], md5=IMPORTED[name + '.md5'])]
        else:
            out[num] = [dict(file='assets/nodes_of_yesod/' + f, md5=_md5(open(os.path.join(assets, f), 'rb').read()))
                        for f in (name + '.png', name + '.bin', name + '.pal')]
    return out


def import_recipe(folder, original_screen=None):
    """IMPORTED from a recipe's export in folder (recipe.nxcr beside the files) -> how many assets were read back.
    original_screen: the loading screen the patch carries (a cell the file does not change keeps its bytes)."""
    from . import recipe_codecs
    doc = json.load(open(os.path.join(folder, 'recipe.nxcr')))
    every = dict(doc['assets'], **doc.get('pending_assets', {}))
    IMPORTED.clear()
    n = 0
    for key, a in every.items():
        path = os.path.join(folder, a['file'])
        if a['codec'] == 'nxc.spectrum-loading-screen@1':
            if original_screen is None:
                continue
            IMPORTED[key] = recipe_codecs.import_file(a, path, original_screen)
        elif a['codec'] == PACK_CODEC:
            pal, pixels = recipe_codecs.import_file(a, path)
            IMPORTED[key] = (pixels, pal)
            IMPORTED[key + '.file'] = a['file']
            IMPORTED[key + '.md5'] = _md5(open(path, 'rb').read())
        else:
            IMPORTED[key] = recipe_codecs.import_file(a, path)
        n += 1
    for key in ('figures', 'figures-painted', 'sprite-colours', 'sprite-colours-painted', 'hud-tiles', 'hud-map',
                'hud-colours', 'aurora', 'cavern'):
        if key not in IMPORTED:
            raise ValueError('the recipe\'s export has no %s' % key)
    return n


def recipe(patch, syms, screen_sha, pack_name, pack_made):
    """What the .nxcr says beyond what nxcr.create reads from the patch: -> dict(descriptions, declarations, pending,
    coverage) for nxcr.create. patch: the finished .nxc; syms: the hooks'; screen_sha: the loading screen's SHA-256;
    pack_name: the .nxb's file name beside the patch; pack_made: what its entries are made from (picture_pack)."""
    from . import nxc
    stream = {e['name'].decode('ascii'): e['stream'] for e in nxc.sets(patch)}
    enh, scen = stream['Enhanced'], stream[PACK_TOGGLE]
    span = lambda bank, offset, length: dict(bank=bank, offset=offset, length=length)
    at10 = lambda sym, n: [span(10, syms[sym] - 0xC000, n)]
    pat_spans = [span(pg // 2, (pg & 1) * 8192 + PAT_SKIP, PAT_LEN) for pg in PAT_PAGES]
    figures = lambda aid, what: {aid: dict(
        label='The figures\' sprite patterns, %s: pages %d-%d from their second pattern (the first holds the handler\'s '
              'byte), 16 x 16 at 4 bits, as the graphics table (T_FRAME, alternate ROM) places each graphic\'s tiles'
              % (what, PAT_PAGES[0], PAT_PAGES[-1]), kind='sprites', access='editable', file=aid + '.png',
        codec='nxc.next-patterns-4bpp@1', params=dict(patterns=len(PAT_PAGES) * PAT_LEN // 128), spans=pat_spans)}
    colours = lambda aid, what, view, owner: dict(
        label='The sprites\' 256 colours (16 lines of 16), %s: NEXTREG 0x41 bytes, uploaded by setup' % what,
        kind='palettes', view=view, access='editable', owner=owner, file=aid + '.png', codec='nxc.next-palette-8bit@1',
        params=dict(colours=256), spans=at10('pal', 256))
    descriptions = {
        'Enhanced': 'Jon Attree\'s painted sprites (figures-painted, sprite-colours-painted) and the pink, grey and '
                    'orange HUD portrait on the tilemap (hud-tiles, hud-map, hud-colours; in every build, shown only with '
                    'this option: setup\'s hud_enabled, 0x%04X, 0 to 1). Off by default.' % syms['hud_enabled'],
        PACK_TOGGLE: 'Jon Attree\'s surface sky (aurora) and cavern walls (cavern) on Layer 2 behind black paper, read '
                     'at start-up from the .nxb picture pack beside the patch through the reader in bank 24 (s_pack, '
                     'every build). Sets setup\'s backdrop_enabled (0x%04X) from 0 to 1. Without the pack, or with another, '
                     'the game plays as with the option off. Off by default.' % syms['backdrop_enabled'],
    }
    hook = lambda label, effect, binding, text, mapped=None: dict(
        label=label, effect=effect, binding=binding, description=text,
        verification='Replayed against the original game\'s recordings at every hook (nexclash nodes_of_yesod.verify: '
                     'registers, memory, every sprite against the original screen, Layer 2 at every player update and '
                     'redraw) and unit tests on the paths the recordings do not reach.', **({'mapped': mapped} if mapped else {}))
    declarations = {
        'hooks': hook('Figures as sprites', 'display', 'base',
                      'Hooks in the alternate ROM (bank 12) at the game\'s screen copy (36680, JP e_blit), its paints '
                      '(36889, RST 0x30; the item paint 40371-40382), the player update (40048), the room, new game, game '
                      'over and teleport redraws, the interrupt and the random read: every figure a hardware sprite from '
                      'its object record, the screen copy and paints no longer write; the game decides every move. The '
                      'patterns are made from the game\'s own graphics at build time.', figures('figures', 'the game\'s '
                      'own shapes in the default colours')),
        'painted-figures': hook('The painted figures', 'display', 'Enhanced', 'The sprites Enhanced draws.',
                                figures('figures-painted', 'painted')),
        'hud': hook('The HUD portrait', 'display', 'Enhanced', 'A clipped 32 x 24 tilemap over the ULA in the HUD: 12 '
                    'tiles (bank 7, 0x1B00) and three rows of four map cells (0x1ED8, 0x1F28, 0x1F78), its 16 colours '
                    'in setup (hud_pal, 0x%04X).' % syms['hud_pal'],
                    {'hud-colours': dict(label='The HUD portrait\'s 16 colours (tilemap palette)', kind='palettes',
                                         access='editable', file='hud-colours.png', codec='nxc.next-palette@1',
                                         params=dict(colours=16), spans=at10('hud_pal', 32))}),
        'setup': hook('Set-up (0xD000, the start-up stub)', 'other', 'base',
                      'Before the game starts: s_pack (with Painted scenery the two planes read from the pack), the '
                      'sprites\' colours (sprite-colours) and the HUD\'s uploaded, the sprite clip window, Layer 2 at '
                      'bank 18 behind the ULA with black paper (0xE2) see-through, its colours (backdrop_pal, 0x%04X, '
                      'zeros until s_pack fills them), the HUD and Painted scenery flags into the game\'s state.'
                      % syms['backdrop_pal']),
        'reader': hook('The picture pack\'s reader (bank 24)', 'other', PACK_TOGGLE,
                       'Bank 24\'s lower page in every build: the shared reader (lib/nxb_reader.asm) and its job: entry 1 '
                       '(the sky) into pages 36-41 and entry 2 (the cavern walls) into pages 42-47, their colours into '
                       'backdrop_pal; a damaged, refused or missing entry leaves backdrop_enabled 0. INF1 nxb names it '
                       '(BANK:1024, the path the loader writes). Banks 18-23 are no longer in the .nex.'),
        'backdrop': hook('Layer 2 in play (backdrop_update, hideall)', 'display', PACK_TOGGLE,
                         'At every player update: Layer 2 bank 18 (the sky) on the surface, 21 (the cavern walls) '
                         'underground, shown only in those two play modes; every room, new game, game over and teleport '
                         'redraw hides it first.'),
        'loading-screen': hook('Loading screen', 'display', 'base', 'The tape\'s own loading screen, shown while the '
                               'patch applies.', {'loading-screen': dict(
                                   label='Loading screen', kind='loading-screens', access='editable',
                                   file='loading-screen.png', codec='nxc.spectrum-loading-screen@1',
                                   params=dict(source='nex-ula', sha256={'target-0': screen_sha}), spans=[])}),
        'cheats': hook('Cheats', 'logic', 'base', 'From the archive\'s POKEs for this release, all off by default '
                       '(trainer-table): Infinite lives, Infinite time, Infinite energy, Drop from any height, Don\'t get '
                       'stunned, Don\'t get bounced, No alchiem stealing.',
                       {'trainer-table': dict(label='Cheats: each one\'s POKEs (bank, offset, value)', kind='trainers',
                                              access='editable', file='trainer-table.csv', codec='nxc.trainers@1',
                                              params={}, spans=[])}),
    }
    pending = {
        'sprite-colours': colours('sprite-colours', 'the default', 'base', 'base'),
        'sprite-colours-painted': colours('sprite-colours-painted', 'painted', 'set-%d' % enh, enh),
        'hud-tiles': dict(label='The HUD portrait\'s 12 tiles, 8 x 8 at 4 bits', kind='hud', view='set-%d' % enh,
                          access='editable', owner=enh, file='hud-tiles.png', codec='nxc.image-4bpp@1',
                          params=dict(width=8, height=8), spans=[span(7, HUD_TILES, 384)]),
        'hud-map': dict(label='The HUD portrait\'s map: three rows of four cells, tile and attribute each',
                        kind='hud', view='set-%d' % enh, access='editable', owner=enh, file='hud-map.csv',
                        codec='nxc.tilemap-8bit@1', params=dict(columns=8, rows=3),
                        spans=[span(7, a, 8) for a in HUD_MAP]),
    }
    for m in pack_made:
        name = PLANES[m['number'] - 1][1]
        pending[name] = dict(
            label=PLANES[m['number'] - 1][3][0].upper() + PLANES[m['number'] - 1][3][1:], kind='playfields',
            view='set-%d' % scen, access='editable', owner=scen, file=name + '.png', codec=PACK_CODEC,
            requires=['nxcr.pack-entry@1'], spans=[],
            params=dict(pack=pack_name, key='0x%08X' % m['key'], offset=m['offset'], length=m['length'],
                        crc32=m['crc32'], sources=m['from'], first=16 * (m['number'] - 1)))

    def coverage(sets, cov):
        names = {x['name'] for x in sets}
        cov = dict(cov, sprites='complete', palettes='complete', trainers='complete', options='complete',
                   **{'loading-screens': 'complete'})
        if 'Enhanced' in names:
            cov['hud'] = 'complete'
        if PACK_TOGGLE in names:
            cov['playfields'] = 'complete'
        return cov
    return dict(descriptions=descriptions, declarations=declarations, pending=pending, coverage=coverage)


def _pack(data):
    """ZX0, the format the reader's dzx0 reads (the compressor the .nxc packager uses)."""
    import subprocess
    import tempfile
    from . import nxcout
    exe = os.path.join(nxcout.zx0_dir(), 'zx0.exe' if os.name == 'nt' else 'zx0')
    with tempfile.TemporaryDirectory() as tmp:
        a, b = os.path.join(tmp, 'a'), os.path.join(tmp, 'b')
        open(a, 'wb').write(data)
        subprocess.run([exe, '-f', a, b], check=True, capture_output=True)
        return open(b, 'rb').read()


def plane_entry(pixels, pal, first):
    """A plane -> its pack entry (codec nxc.nodes-of-yesod-backdrop-zx0@1, asm/nodes_of_yesod_hooks.asm "The picture
    pack's reader"): the 32 palette bytes, n = 6, n x (page, offset, length), the six 8K pages' ZX0 streams."""
    at = 33 + 5 * 6
    head, body = bytearray(pal) + bytes([6]), bytearray()
    for k in range(6):
        z = _pack(pixels[k * 8192:(k + 1) * 8192])
        off = at + len(body)
        if (off & 0x1FFF) + len(z) > 0x4000:
            raise ValueError('page %d\'s stream ends past the page after its first' % (first + k))
        head += bytes([first + k]) + off.to_bytes(2, 'little') + len(z).to_bytes(2, 'little')
        body += z
    entry = bytes(head) + bytes(body)
    if len(entry) > 8 * 8192 - 1:
        raise ValueError('the entry is %d bytes: more than the reader\'s buffer holds' % len(entry))
    return entry


def entry_decode(entry):
    """An entry -> (its 32 palette bytes, {page: 8K}) as the reader leaves them (ZX0 unpacked here)."""
    from .nxc import unzx0
    if entry[32] != 6:
        raise ValueError('an entry fills 6 pages, not %d' % entry[32])
    pages = {}
    for k in range(6):
        d = 33 + 5 * k
        pg, off, ln = entry[d], int.from_bytes(entry[d + 1:d + 3], 'little'), int.from_bytes(entry[d + 3:d + 5], 'little')
        out = unzx0(entry[off:off + ln])
        if len(out) != 8192:
            raise ValueError('page %d: %d bytes unpacked' % (pg, len(out)))
        pages[pg] = bytes(out)
    return bytes(entry[:32]), pages


def picture_pack(planes=None):
    """-> (the .nxb's bytes, [what each entry is made from]): two entries, kind 0 numbers 1 and 2, in codec
    nxc.nodes-of-yesod-backdrop-zx0@1, checked at every stage of the check table (nexclash/nxb.py build)."""
    from . import nxb
    planes = planes or read_planes()
    src = plane_sources()
    entries, made = {}, []
    for num, name, first, what in PLANES:
        k = nxb.key(nxb.KIND_PLACE, num)
        entries[k] = plane_entry(planes[num][0], planes[num][1], first)
        made.append(dict(key=k, kind=nxb.KIND_PLACE, number=num, what=what, **{'from': src[num]}))
    return nxb.build(PACK_SYSTEM, PACK_GAME_ID, PACK_FITS, PACK_CODEC, entries, made)


# ---------------------------------------------------------------------------------------------
# Builds
# ---------------------------------------------------------------------------------------------

class PlainPatch:
    """The plain .nex: no hooks."""
    name = 'Nodes of Yesod plain conversion'
    stub_extra = b''
    setup_call = None
    hook_page_data = b''
    extra_banks = {}
    uses_printer_buffer = False
    tail_addr = TAIL_ADDR
    sites = []

    def apply(self, snap):
        snap.port1ffd = 4       # with 7FFD bit 4 set, as in the file, the ROM is the 48K ROM


class NodesPatch:
    name = 'Nodes of Yesod 128K: figures -> hardware sprites (altrom hooks, interrupts on, tables in Next pages at slot 0)'

    def __init__(self, z80=None, prof=None, rom_code=None, colours=None, stores=None, outline=False, mem=None, pal=None, backdrop=False, hud=None,
                 pack_path=None):
        self.prof = prof or load_profile()
        self.backdrop = bool(backdrop)
        self.read = True                # the verifier's model: the pack read at start-up (False: none, the flag cleared)
        self.pack_path = pack_path      # a test build's pack path, built in
        self.outline = outline
        self.colours = {} if colours is None else colours
        self.hud = bool(self.colours) if hud is None else bool(hud)
        h = self.prof['hooks']
        self.rom_code = rom_code or bytes.fromhex(h['rom'])
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        setup = bytearray(bytes.fromhex(h['setup']))
        off = self.syms['pal'] - 0xD000
        self.palette = bytes(pal) if pal is not None else palette()
        imp = 'sprite-colours-painted' if self.colours else 'sprite-colours'
        if imp in IMPORTED:             # a recipe's export: the colours as the file gives them
            self.palette = IMPORTED[imp]
        if len(self.palette) != 256:
            raise ValueError('sprite palette must have 256 RGB332 entries')
        setup[off:off + 256] = self.palette
        assets = os.path.join(_HERE, '..', 'assets', 'nodes_of_yesod')
        self.planes = read_planes()     # 1.8: in the pack, not in the build: s_pack reads them into pages 36-47
        setup[self.syms['backdrop_enabled'] - 0xD000] = int(self.backdrop)
        with open(os.path.join(assets, 'hud_map.json')) as f:
            self.hud_writes = {int(k): v for k, v in json.load(f).items()}
        with open(os.path.join(assets, 'hud.pal'), 'rb') as f:
            hud_palette = f.read()
        if 'hud-tiles' in IMPORTED:      # a recipe's export: the portrait's tiles, its map cells and colours
            for k, b in enumerate(IMPORTED['hud-tiles']):
                self.hud_writes[HUD_TILES + k] = b
            for k, b in enumerate(IMPORTED['hud-map']):
                self.hud_writes[HUD_MAP[k // 8] + k % 8] = b
            hud_palette = IMPORTED['hud-colours']
        if sorted(self.hud_writes) != HUD_ADDRS:
            raise ValueError('the HUD portrait is its tiles (0x1B00, 384 bytes) and three rows of map cells')
        if len(hud_palette) != 32 or any(not 0x1B00 <= a < 0x2000 for a in self.hud_writes):
            raise ValueError('invalid HUD palette or reserved-bank footprint')
        setup[self.syms['hud_enabled'] - 0xD000] = int(self.hud)
        off = self.syms['hud_pal'] - 0xD000
        setup[off:off + 32] = hud_palette
        self.stub_extra = bytes(setup)
        self.setup_call = 0xD000
        self.hook_page_data = b''
        self.uses_printer_buffer = False
        self.tail_addr = TAIL_ADDR
        self.max_tail = 90
        self.regblock = ROM_ORG + len(self.rom_code)
        if self.regblock + 20 > 0x3D00:
            raise ValueError('ROM hooks too long: %d' % len(self.rom_code))
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        from .build import rom48
        rom = rom48()
        if any(b != 0xFF for b in rom[ROM_ORG:self.regblock + 20]):
            raise ValueError('alt ROM hook range is not free ($FF) in the 48K ROM')
        page = bytearray(rom[0x2000:0x4000])
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        self.page = bytes(page)
        self.sites = []
        for a, (old, sym) in SITES_ORIG.items():
            self.sites.append((a, bytes.fromhex(old), b'\xF7' if a == 36889 else bytes([0xC3]) + self.syms[sym].to_bytes(2, 'little')))
        self.stores = STORES if stores is None else stores
        for a, (old, new) in self.stores.items():
            if a == 36889:
                continue
            self.sites.append((a, old, new))
        self.extra_banks = {}
        self.low = None
        self.altrom_low = (ALT_PAGE + 1, bytes(0x2000))    # (the page number decides the stub: the bytes come in apply)
        self.pages = None
        self.nums = None
        self.mem = mem
        if z80 is not None and mem is None:
            self.mem = view_from_snapshot(z80)
        self.start_pc = None                # a stub that holds the loading picture, when one is added
        self.hold = None

    def tables(self):
        self.low, self.pages, self.nums = build_tables(self.mem, self.colours, self.outline)
        imp = 'figures-painted' if self.colours else 'figures'
        if imp in IMPORTED:             # a recipe's export: the patterns as the file gives them
            data = IMPORTED[imp]
            if sorted(self.pages) != list(PAT_PAGES) or len(data) != len(PAT_PAGES) * PAT_LEN:
                raise ValueError('%s: %d bytes for pages %s' % (imp, len(data), sorted(self.pages)))
            for k, pg in enumerate(PAT_PAGES):
                self.pages[pg] = self.pages[pg][:PAT_SKIP] + data[k * PAT_LEN:(k + 1) * PAT_LEN]
        self.altrom_low = (ALT_PAGE + 1, self.low)
        # Recover original ink from source bits only when the uploaded tile exactly
        # matches approved art. Mutant runtime pages never define this oracle.
        self.paint_masks = {}
        self.approved_patterns = {}
        for g, info in catalog(self.mem).items():
            w, h, colour, bw = info
            cols, rows = shape(bw, h)
            art = patterns(self.mem, g, info, self.colours, self.outline)
            self.approved_patterns[g] = art
            for tile in range(cols * rows):
                mask = []
                for y in range(16):
                    sy = tile // cols * 16 + y - 1
                    row = 0
                    for x in range(16):
                        sx = tile % cols * 16 + x - 1
                        if 0 <= sy < h and 0 <= sx < bw * 8 and self.mem[g + sy * bw + sx // 8] & (128 >> (sx & 7)):
                            row |= 0x8000 >> x
                    mask.append(row)
                key = art[tile * 128:(tile + 1) * 128]
                if key in self.paint_masks and self.paint_masks[key] != mask:
                    raise ValueError('painted tile has ambiguous original ink')
                self.paint_masks[key] = mask

    def apply(self, snap):
        from . import z80tonex as zt
        if not snap.is128:
            raise ValueError('Nodes of Yesod patch expects the 128K release')
        if self.mem is None:
            self.mem = bytes(16384) + bytes(snap.banks[5]) + bytes(snap.banks[2]) + bytes(snap.banks[0])
        setup = bytearray(self.stub_extra)
        off = self.syms['printer_saved'] - 0xD000
        setup[off:off + 256] = snap.banks[5][0x1B00:0x1C00]
        self.stub_extra = bytes(setup)
        ram = bytearray(snap.banks[5] + snap.banks[2])
        for a, old, new in self.sites:
            cur = bytes(ram[a - 0x4000:a - 0x4000 + len(old)])
            if cur != old:
                raise ValueError('unexpected code at %d (%s, expected %s)' % (a, cur.hex(), old.hex()))
        if any(ram[STATE_LO - 0x4000:TAIL_ADDR + 90 - 0x4000]):
            raise ValueError('the state and tail bytes are not free in this snapshot')
        self.tables()
        for a, old, new in self.sites:
            ram[a - 0x4000:a - 0x4000 + len(new)] = new
        snap.banks[5] = bytes(ram[0:16384])
        snap.banks[2] = bytes(ram[16384:32768])
        snap.port1ffd = 4
        regs = zt.build_tail(snap, 0x8000, self.slot1, True)[3]
        pg = bytearray(self.page)
        pg[self.regblock - 0x2000:self.regblock - 0x2000 + len(regs)] = regs
        self.page = bytes(pg)
        self.altrom_low = (ALT_PAGE + 1, self.low)
        self.extra_banks = {ALT_BANK: self.page + self.low}
        bank7 = bytearray(snap.banks[7])
        if any(bank7[a] for a in self.hud_writes):
            raise ValueError('the HUD tile/map bytes are not free in original bank 7')
        for a, b in self.hud_writes.items():
            bank7[a] = b
        self.extra_banks[7] = bytes(bank7)
        for p, data in self.pages.items():
            bank = p // 2
            cur = self.extra_banks.get(bank, bytes(16384))
            o = (p & 1) * 8192
            self.extra_banks[bank] = cur[:o] + data + cur[o + 8192:]
        for bank in list(PLANE_BANKS) + [PACK_BANK]:
            if bank in self.extra_banks:
                raise ValueError('bank %d (the planes, the pack\'s reader) overlaps engine data' % bank)
        # 1.8: banks 18-23 are no longer listed (the planes are in the pack; s_pack fills pages 36-47 before the game
        # runs, and with no pack Layer 2 is never shown); bank 24's lower page is the pack's reader, in every build
        self.extra_banks[PACK_BANK] = self.reader_page() + bytes(8192)

    def reader_page(self):
        """Bank 24's lower page: the pack's reader (asm/nodes_of_yesod_hooks.asm, lib/nxb_reader.asm), the pack it
        reads (game_id, fits, codec) and, for a test build, the pack's path."""
        from . import nxb
        return bytes(nxb.reader_page(bytes.fromhex(self.prof['hooks']['pack']), self.syms, 0xE000,
                                     (PACK_GAME_ID, PACK_FITS, PACK_CODEC), self.pack_path))


# ---------------------------------------------------------------------------------------------
# Next-side state
# ---------------------------------------------------------------------------------------------

class NextState:
    def __init__(self, patch):
        self.patch = patch
        self.nr = {0x50: 0xFF, 0x07: 0, 0x34: 0, 0x19: 0, 0x1C: 0}
        self.sel = 0
        self.attr = [[0, 0, 0, 0, 0] for _ in range(128)]
        self.pat = bytearray(16384)
        self.patptr = 0
        self.state = bytearray(STATE_HI - STATE_LO)
        self.state[BACKDROP_FLAG] = int(patch.backdrop and getattr(patch, 'read', True))     # s_pack: 0 unless read
        self.state[HUD_FLAG] = int(patch.hud)
        self.l2_port = 0
        self.cache = {}
        self.ports = 0
        self.clip = [0, 255, 0, 167]
        self.clipi = 0
        self.scaled = False     # v1.6: the line clock counts T at the CPU's speed (slower: only the pace checks use it)
        self.wall = 0.0

    def copy(self):
        q = NextState.__new__(NextState)
        q.__dict__.update(self.__dict__)
        q.nr = dict(self.nr)
        q.attr = [list(a) for a in self.attr]
        q.pat = bytearray(self.pat)
        q.state = bytearray(self.state).ljust(STATE_HI - STATE_LO, b'\0')
        q.cache = {}
        q.clip = list(self.clip)
        return q

    def nextreg(self, reg, val):
        self.nr[reg] = val
        if 0x35 <= reg <= 0x39:
            self.attr[self.nr[0x34] & 0x7F][reg - 0x35] = val
        elif reg == 0x1C and val & 2:
            self.clipi = 0
        elif reg == 0x19:
            self.clip[self.clipi & 3] = val
            self.clipi += 1

    def out(self, port, val):
        p = port & 0xFF
        if port == 0x243B:
            self.sel = val
        elif port == 0x253B:
            self.nextreg(self.sel, val)
        elif port == 0x303B:
            self.patptr = (val & 0x3F) * 256 + (128 if val & 0x80 else 0)
        elif port == 0x123B:
            self.l2_port = val
        elif p == 0x5B:
            self.pat[self.patptr & 0x3FFF] = val
            self.patptr += 1
            if self.cache:
                self.cache.clear()
        else:
            self.ports += 1

    def page_byte(self, page, off):
        d = self.patch.pages.get(page)
        return d[off] if d else 0

    def tile(self, base, mirror):
        k = (base, mirror)
        t = self.cache.get(k)
        if t is None:
            known = getattr(self.patch, 'paint_masks', {}).get(bytes(self.pat[base:base + 128]))
            if known is not None:
                t = [int(f'{v:016b}'[::-1], 2) for v in known] if mirror else list(known)
                self.cache[k] = t
                return t
            t = []
            for j in range(16):
                o = 0
                for x in range(16):
                    b = self.pat[base + j * 8 + x // 2]
                    n = (b >> 4) if x % 2 == 0 else (b & 15)
                    if n and n not in (FILL, OUTLINE):
                        o |= (1 << x) if mirror else (0x8000 >> x)
                t.append(o)
            self.cache[k] = t
        return t

    def visible(self):
        return [s for s in range(128) if self.attr[s][3] & 0x80]

    def compose(self, lines=None):
        """XOR of every sprite's figure pixels (outline and fill are not figure), through the clip window. lines: ints, bit 255 = left."""
        if lines is None:
            lines = [0] * 192
        top, bot = self.clip[2], self.clip[3]
        for s in self.visible():
            a = self.attr[s]
            x = a[0] + (a[2] & 1) * 256
            y = a[1] + (a[4] & 1) * 256
            if x >= 400:
                x -= 512
            if y >= 400:
                y -= 512
            x -= 32
            y -= 32
            base = (a[3] & 0x3F) * 256 + (128 if a[4] & 0x40 else 0)
            for j, o in enumerate(self.tile(base, bool(a[2] & 8))):
                yy = y + j
                if not o or not top <= yy <= bot or yy >= 192:
                    continue
                sh = 240 - x
                om = (o << sh) if sh >= 0 else (o >> -sh)
                lines[yy] ^= om & FULL
        return lines

    def line_of_sprite(self, s):
        return self.attr[s][2] >> 4


class View:
    """The rzxplay simulator's paged memory, with slices."""

    def __init__(self, m):
        self.m = m
        self.slots = m.memory

    def __getitem__(self, a):
        if isinstance(a, slice):
            out = bytearray()
            p, stop = a.start, a.stop
            while p < stop:
                n = min(stop, (p | 0x3FFF) + 1)
                out += bytes(self.slots[p >> 14][p & 0x3FFF:(p & 0x3FFF) + n - p])
                p = n
            return bytes(out)
        return self.slots[a >> 14][a & 0x3FFF]

    def __setitem__(self, a, v):
        self.m[a] = v


def scr_addr(y):
    return 0x4000 | ((y & 0xC0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2)


# ---------------------------------------------------------------------------------------------
# One hook event
# ---------------------------------------------------------------------------------------------

CMP = list(range(0, 13)) + [14, 15] + list(range(16, 25)) + [26, 27]   # all but T, MEMPTR
_SIM = []


def _rw():
    if not _SIM:
        from .sk import _rw_simulator
        _SIM.append(_rw_simulator())
    return _SIM[0]


def _alt(patch):
    return bytearray(patch.low) + bytearray(patch.page)


class _O:
    def __init__(s, get):
        s.get, s.ov = get, {}

    def __getitem__(s, a):
        v = s.ov.get(a)
        return s.get(a) if v is None else v

    def __setitem__(s, a, v):
        if a >= 0x4000:
            s.ov[a] = v

    def __len__(s):
        return 65536


class _P(_O):
    """The patched build: sites, alt ROM, Next pages at slot 0."""

    def __init__(s, get, alt, psite, ns):
        _O.__init__(s, get)
        s.alt, s.psite, s.ns, s.romw, s.pagew, s.scrw = alt, psite, ns, 0, 0, 0

    def __getitem__(s, a):
        if a < 0x2000:
            p = s.ns.nr[0x50]
            return s.alt[a] if p == 0xFF else s.ns.page_byte(p, a)
        if a < 0x4000:
            return s.alt[a]
        if STATE_LO <= a < STATE_HI:
            return s.ns.state[a - STATE_LO]
        v = s.psite.get(a)
        if v is not None:
            return v
        v = s.ov.get(a)
        return s.get(a) if v is None else v

    def __setitem__(s, a, v):
        if a < 0x2000:
            if s.ns.nr[0x50] == 0xFF:
                s.romw += 1
            else:
                s.pagew += 1
            return
        if a < 0x4000:
            s.romw += 1
            return
        if STATE_LO <= a < STATE_HI:
            s.ns.state[a - STATE_LO] = v
            return
        if a < 0x5B00:
            s.scrw += 1
        s.ov[a] = v


def _machine(Sim, mem, regs, ns, slot):
    from .simpool import machine
    from . import z80n
    sim = machine(Sim, mem, regs, slot)
    sim.int_active = 0  # isolated event: IRQ delivery is exercised explicitly in injection tests

    class Tr:
        def read_port(self, regs_, port):
            if port == 0x253B:
                if ns.sel in (0x1E, 0x1F):
                    line = (int(ns.wall) // 224 if ns.scaled else sim.registers[25] // 224) % 312
                    return (line >> 8) if ns.sel == 0x1E else (line & 255)
                return ns.nr.get(ns.sel, 0)
            return 0xFF

        def write_port(self, regs_, port, value, *x):
            ns.out(port, value)
    sim.set_tracer(Tr())
    z80n.install(sim, ns.nextreg)
    return sim


def _run(sim, stop, limit=2000000):
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while R[24] != stop:
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return False
    return True


def _run_scaled(sim, stop, ns, limit=2000000):
    """As _run, the line clock counting each instruction's T at the speed it ran at."""
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while R[24] != stop:
        t, sh = R[25], ns.nr[0x07] & 3
        ops[mem[R[24]]]()
        ns.wall += (R[25] - t) / (1 << sh)
        n += 1
        if n > limit:
            return False
    return True


def _run_safe(sim, stop, ns, fails, limit=2000000):
    """As _run, and after each instruction: what the interrupt handler needs if it came now."""
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    ix, iy, i, iff, sp0 = R[8], R[9], R[14], R[26], R[12]
    ix2, iy2 = R[10], R[11]
    n = 0
    while R[24] != stop:
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return False
        if R[24] == stop:
            break
        player_ix_restore = stop == 40052 and R[24] == ns.patch.syms['e_blit'] - 3 and (R[8], R[9]) == (0xFD, 0xE0)
        if R[26] != iff or (not player_ix_restore and (R[8], R[9], R[10], R[11], R[14]) != (ix, iy, ix2, iy2, i)):
            fails.append('IX, IY, I or IFF changed inside the hook')
            return True
        if R[12] < sp0 - 36 or R[12] > sp0 + 8:
            fails.append('hook stack out of range')
            return True
        if mem[0] != 0xF3:
            fails.append('slot 0 does not hold the handler byte')
            return True
        p = ns.nr[0x50]
        if p != 0xFF and p not in ns.patch.pages:
            fails.append('slot 0 holds a page that is not ours')
            return True
    return True


def event(patch, pc, get, R, ns, alt, psite, Sim, st):
    """Original and hook from one state. -> (failure strings, original's overlay)."""
    fails = []
    stop = 36859 if pc == 36898 and R[4] != 1 else EXIT[pc]
    incoming_speed = ns.nr[0x07] & 3
    serial0 = ns.state[V_IRQ_SERIAL - STATE_LO]
    o = _O(get)
    so = _machine(Sim, o, list(R), _NULL, 'o')
    so.registers[24] = pc
    if not _run(so, stop, 400000):
        fails.append('original did not reach its exit')
    # v1.6 pace windows: what the original's displaced work must still cost, from this state's sizes and the carry
    hs = lambda a: ns.state[a - STATE_LO] | ns.state[a + 1 - STATE_LO] << 8
    t0 = R[25]
    want16 = None
    if pc == BLIT:
        rows, cols = R[0], R[3]
        want16 = rows * cols * 3 // 2 + rows * 10
    elif pc == 36851:
        ns.attr_t0 = t0
    elif pc == 36898 and R[4] == 1 and getattr(ns, 'attr_t0', None) is not None:
        want16 = hs(V_WT0)
        t0 = ns.attr_t0
        ns.attr_t0 = None
    pd0 = hs(V_PD)
    pd0 = pd0 - 65536 if pd0 >= 32768 else pd0
    p = _P(get, alt, psite, ns)
    sp = _machine(Sim, p, list(R), ns, 'p')
    sp.registers[24] = pc
    ns.wall = float(R[25])
    if ns.scaled:
        if not _run_scaled(sp, stop, ns, 400000):
            fails.append('hook did not reach its exit')
    elif not _run_safe(sp, stop, ns, fails, 400000):
        fails.append('hook did not reach its exit')
    if pc in (BLIT, 36898) and want16 is not None and incoming_speed == 0 and ns.state[V_IRQ_SERIAL - STATE_LO] == serial0:
        need = (want16 + pd0) * 14                      # T at 3.5 MHz, the model's line clock; the wait polls at whole lines
        took = (ns.wall if ns.scaled else sp.registers[25]) - t0
        if need > 672 and took < need - 672:
            fails.append(('pace window did not wait', pc, need, took))
    dt = sp.registers[25] - R[25]
    st['hook T'] += dt
    if dt > st['most hook T in one event']:
        st['most hook T in one event'] = dt
    bad = [k for k in CMP if k != 24 and so.registers[k] != sp.registers[k]]
    if bad:
        fails.append(('registers', bad[:6]))
    low = sp.registers[12]
    for a in set(o.ov) | set(p.ov):
        if low - 64 <= a < low or 0x4000 <= a < 0x5B00:
            continue
        if o[a] != p[a] and a not in psite:
            fails.append(('memory', a, o[a], p[a]))
            break
    if p.scrw:
        fails.append('hook wrote the screen')
    if ns.nr[0x50] != 0xFF:
        fails.append('slot 0 not restored')
    expected_speed = 3 if pc == 36851 else ns.state[0xB416 - STATE_LO] if pc == 36898 and R[4] == 1 else incoming_speed
    if ns.nr[0x07] & 3 != expected_speed:
        fails.append('speed not restored')
    if p.romw:
        fails.append('ROM write')
    if p.pagew:
        fails.append('page write')
    return fails, o


class _Null:
    nr = {}
    sel = 0

    def out(self, port, value):
        pass

    def nextreg(self, reg, val):
        pass


_NULL = _Null()


def digest(R, M, undo=None):
    """Registers and all RAM but the screen. undo: {address: original byte} for bytes patched in this replay."""
    h = hashlib.md5()
    h.update(bytes([R[k] & 255 for k in CMP if k != 24]))
    h.update(bytes([R[24] & 255, R[24] >> 8, R[12] & 255, R[12] >> 8]))
    sp = R[12]
    low = sp if 0x9A00 <= sp < 0x9B80 else 0x9A00
    d = bytearray(M[0x5B00:0x10000])
    if undo:
        for a, v in undo.items():
            d[a - 0x5B00] = v
    d[0x9A00 - 0x5B00:low - 0x5B00] = bytes(low - 0x9A00)       # below the stack: dead
    h.update(d)
    return h.digest()


def verify(patch, rzx_path, stop=None, collect=0, progress=None, shot=None, scaled=False):
    """Differential test. Replay 1, the original code: each hook against the original from one state; registers, memory but the screen, sprites against the screen.
    Replay 2, the sites patched in memory (the copy undone, the paints skipped): the game's whole state against replay 1, event by event, and the screen bare."""
    from . import rzx as RZ
    c = collections.Counter()
    ex = collections.defaultdict(list)
    if patch.low is None:
        patch.tables()
    alt = _alt(patch)
    Sim = _rw()
    states = []
    psite = {}
    box = {'ns': None, 'clean': None, 'pend': True}
    digests = []
    rnds = []
    frames_seen = collections.Counter()

    def fail(k, info=()):
        c[k + '!'] += 1
        if len(ex[k]) < 5:
            ex[k].append((c['blit'],) + tuple(info))

    def setup(M):
        if patch.low is None or not patch.pages:
            patch.mem = patch.mem or (bytes(16384) + M[0x4000:0x10000])
            patch.tables()
        for a, old, new in patch.sites:
            if a not in STORES or a in SITES_ORIG:
                for k, v in enumerate(new):
                    psite[a + k] = v
        box['ns'] = NextState(patch)
        box['ns'].scaled = scaled

    def rows_of(M):
        return [bytes(M[scr_addr(y):scr_addr(y) + 32]) for y in range(PLAY_LINES)]

    def check_screen(M, ns, o, whole):
        cl = box['clean']
        if cl is None:
            return
        figs = ns.compose()
        # the game's own wrong plot at BUGGY_CLIP: the first 8 pixels of those lines are not compared
        masks = {}
        for i in range(NOBJ):
            b = OBJ0 + i * 32
            # The clear-before-erase path clears bit 0 one plot before its sprite
            # is retired. The same original wrong-left-edge plot applies there.
            if (M[b] & 1 or ns.state[SHOWN + i]) and (M[b + 14] | M[b + 15] << 8) == BUGGY_CLIP:
                y0, hh = M[b + 2], M[b + 4]
                for yy in range(y0, min(y0 + hh, PLAY_LINES)):
                    masks[yy] = ((1 << 8) - 1) << 248
                c['plots at the game\'s wrong clip'] += 1
        ys = set()
        for a in o.ov:
            if 0x4000 <= a < 0x5800:
                y = ((a >> 8) & 7) | ((a >> 2) & 0x38) | ((a >> 5) & 0xC0)
                ys.add(y)
        if whole:
            ys = set(range(PLAY_LINES))
        bad = 0
        first = None
        for y in sorted(ys):
            if y >= PLAY_LINES:
                continue
            a = scr_addr(y)
            cur = bytearray(M[a:a + 32])
            for k in range(32):
                v = o.ov.get(a + k)
                if v is not None:
                    cur[k] = v
            if (int.from_bytes(cur, 'big') ^ int.from_bytes(cl[y], 'big') ^ figs[y]) & ~masks.get(y, 0):
                bad += 1
                if first is None:
                    first = y
        c['screen checks'] += 1
        if bad and os.environ.get('NY_DUMP') and c['dumps'] < int(os.environ['NY_DUMP']):
            c['dumps'] += 1
            print('DUMP blit', c['blit'], 'room', M[ROOMV], 'R', hex(M[0xFDE0]))
            for i in range(NOBJ):
                b = OBJ0 + i * 32
                print(i, ' '.join('%02X' % M[b + k] for k in range(32)), 'g %04X' % (M[b + 7] | M[b + 8] << 8), 'shown', ns.state[SHOWN + i])
            for y in sorted(ys):
                if y < PLAY_LINES:
                    a = scr_addr(y)
                    cur = bytearray(M[a:a + 32])
                    for k in range(32):
                        v = o.ov.get(a + k)
                        if v is not None:
                            cur[k] = v
                    d = int.from_bytes(cur, 'big') ^ int.from_bytes(cl[y], 'big')
                    print('%3d o %s\n    m %s' % (y, bin(d)[2:].zfill(256).replace('0', '.'), bin(figs[y])[2:].zfill(256).replace('0', '.')))
        if bad:
            fail('sprites over bare scenery differ from the original screen', (first, bad, M[ROOMV]))

    def check_record(M, R, ns):
        ix = R[8] << 8 | R[9]
        if ix & 31 or not OBJ0 <= ix < OBJ0 + 32 * NOBJ:
            fail('blit with IX outside the objects', (hex(ix),))
            return
        k = (ix - OBJ0) >> 5
        fl = M[ix]
        g = M[ix + 7] | M[ix + 8] << 8
        shown = ns.state[SHOWN + k]
        noplot = M[ix + 15] == 0x90 and M[ix + 14] in (0xC1, 0xC2)
        if noplot:
            c['updates at a clip where the original draws nothing'] += 1
            if shown:
                fail('sprites on where the original draws nothing', (k, shown))
        elif fl & 1:
            n = patch.nums.get(g)
            if n is None:
                c['updates with a graphic not in the table'] += 1
                fail('graphic not in the table', (hex(g),))
                return
            w, h, col, bw = catalog(patch.mem)[g] if False else _cat(patch)[g]
            frames_seen[g] += 1
            cols, rows = shape(bw, h)
            if shown != cols * rows:
                fail('wrong number of sprites', (hex(g), shown))
            line = line_of_colour(col)
            for s in range(k * 6, k * 6 + shown):
                if ns.attr[s][2] >> 4 != line:
                    fail('sprite colour is not the graphic\'s', (hex(g), s))
                    break
                a = ns.attr[s]
                base = (a[3] & 0x3F) * 256 + (128 if a[4] & 0x40 else 0)
                off = (s - k * 6) * 128
                if bytes(ns.pat[base:base + 128]) != patch.approved_patterns[g][off:off + 128]:
                    fail('sprite pattern differs from approved art', (hex(g), s))
                    break
            if M[ix + 5] & 0x47 != col & 0x47:
                c['record colour differs from the graphic\'s header'] += 1
        else:
            if shown:
                fail('hidden object still shows sprites', (k, shown))
        v = len(ns.visible())
        if v > c['most sprites']:
            c['most sprites'] = v

    def on_pc(pc, sim):
        R, M = sim.registers, View(sim.memory)
        if pc in (40048, ROOM, NEW1, NEW2, OVER, TELE) and any(sim.memory.banks[7][a] for a in patch.hud_writes):
            fail('original uses the HUD tile/map bytes in bank 7')
        if box['ns'] is None:
            setup(M)
        ns = box['ns']
        if pc == 0x30:
            fail('original executed the reserved RST 0x30')
            return
        if pc in INTERIORS:
            c['jump into a patched instruction (%d)!' % pc] += 1
            return
        if pc == RNDNEXT:
            rnds.append(R[0])
            return
        if pc == 34384 or pc == 34361:
            box['pend'] = True
            return
        if pc not in EXIT:
            return
        kind = KIND[pc]
        c[kind] += 1
        if kind == 'blit':
            digests.append(digest(R, M))
            if c['blit'] % 256 == 1 and any(M[STATE_LO:TAIL_ADDR + 90]):
                box['freecheck'] = True
            if box['pend']:
                box['clean'] = rows_of(M)
                box['pend'] = False
                c['rooms'] += 1
        if collect and c['collected ' + kind] < collect:
            c['collected ' + kind] += 1
            states.append((kind, list(R), bytes(M[0:65536]), ns.copy()))
        fl, o = event(patch, pc, M.__getitem__, list(R), ns, alt, psite, Sim, c)
        for k in fl:
            fail('%s: %s' % (kind, k[0] if isinstance(k, tuple) else k), k[1:] if isinstance(k, tuple) else ())
        if kind == 'player':            # 1.8: Painted scenery's Layer 2 at every player update (backdrop_update)
            bot = M[BOTTOM]
            want = 2 if ns.state[BACKDROP_FLAG] and bot in (112, 88) else 0
            c['Layer 2 at the player update: %s' % (('shown, the sky' if bot == 112 else 'shown, the cavern walls')
                                                    if want else 'hidden')] += 1
            if ns.l2_port != want or ns.nr.get(0x12) != (18 if bot == 112 else 21):
                fail('Layer 2 is not as the game\'s play mode and Painted scenery say', (ns.l2_port, want,
                                                                                        ns.nr.get(0x12), bot))
        if kind in ('attribute', 'attribute_enter', 'attribute_row', 'random', 'player', 'irq_in', 'irq_out'):
            pass
        elif kind != 'blit':
            c['Layer 2 hidden at %s' % kind] += 1
            if ns.l2_port != 0:
                fail('%s leaves Layer 2 on' % kind, (ns.l2_port,))
            if ns.visible():
                fail('%s leaves sprites on' % kind, (len(ns.visible()),))
            box['clean'] = None
            box['pend'] = True
        else:
            check_record(M, R, ns)
            want = {88: 167, 112: 143}.get(M[BOTTOM])       # the sprite clip window's bottom = the game's plot's
            if want is not None:                            # (2026-12-13: reaches 'clip window not updated' on
                c['clip checks at line %d' % want] += 1     # surface rooms; the screen compare sees it only when a
                if ns.clip[3] != want:                      # figure crosses line 143)
                    fail('sprite clip window is not the game\'s bottom line', (ns.clip[3], want, M[ROOMV]))
            check_screen(M, ns, o, c['blit'] % 32 == 0)
            d = ns.state[V_DROP] | ns.state[V_DROP + 1] << 8
            if d != box.get('drop', 0):
                box['drop'] = d
                fail('the hook dropped a graphic', (d,))
            if callable(shot):
                shot(c['blit'], M, ns, R)

    pcs = set(EXIT) | set(INTERIORS) | {34384, 34361, RNDNEXT, 0x30}
    fc, err = RZ.trace(rzx_path, pcs, on_pc, stop=stop)
    if err:
        c['replay stopped: %s!' % err] += 1
    c['frames'] = fc
    if box.get('freecheck'):
        c['the game touched the hook state bytes!'] += 1
    c['hooks never run'] = sum(1 for k in KIND.values() if not c[k])
    c['graphics seen'] = len(frames_seen)
    ex['graphics seen'] = sorted(frames_seen)
    ex['graphics seen counts'] = dict(frames_seen)

    # second replay: the game with the screen as the build leaves it
    idx = {'i': 0, 'first': True, 'pend': None, 'r': 0, 'shadow': {}}
    stores = dict(patch.stores)
    undo = {}
    for a, (old, new) in stores.items():
        for k, v in enumerate(old):
            undo[a + k] = v

    def on2(pc, sim):
        R, M = sim.registers, View(sim.memory)
        if idx['first']:
            idx['first'] = False
            # Include the display-storage changes in the patched replay as well.
            for a, v in patch.hud_writes.items():
                sim.memory.banks[7][a] = v
            for a, (old, new) in stores.items():
                for k, v in enumerate(new):
                    M[a + k] = v
        if pc in (BLIT, ROOM, NEW1, NEW2, OVER, TELE) and any(sim.memory.banks[7][a] != v for a, v in patch.hud_writes.items()):
            fail('patched game changes the HUD tile/map storage')
        if pc in (ROOM, NEW1, NEW2, OVER, TELE):
            idx['shadow'].clear()
            return
        if pc == 36889:
            a = R[6] * 256 + R[7]
            if a in (0x5858, 0x5959, 0x5A5A):
                idx['shadow'][a] = R[0]
            return
        if pc == LDIR:
            if idx['pend'] is None:
                de = R[4] << 8 | R[5]
                n = R[2] << 8 | R[3]
                idx['pend'] = (de, bytes(M[de:de + n]))
            return
        if pc == LDIR_END:
            if BLIT in {s[0] for s in patch.sites} and idx['pend'] is not None:
                de, saved = idx['pend']
                for k, v in enumerate(saved):
                    M[de + k] = v
            idx['pend'] = None
            return
        if pc == RNDNEXT:
            # The actual e_random hook resolves the original read view; no oracle substitution.
            i = idx['r']
            idx['r'] = i + 1
            a = R[6] * 256 + R[7]
            got = original_random_value(M, a, idx['shadow'])
            if i >= len(rnds) or got != rnds[i]:
                fail('random read differs', (a, got, rnds[i] if i < len(rnds) else None))
            R[0] = got
            return
        if pc != BLIT:
            return
        i = idx['i']
        idx['i'] = i + 1
        c['events replayed patched'] += 1
        if not (i < len(digests) and digest(R, M, undo) == digests[i]):
            c['the patched game state differs!'] += 1
            if len(ex['patched state']) < 5:
                ex['patched state'].append((i, R[24], M[ROOMV]))
        # the attributes of the play area: the room's clean copy, stars aside
        if i % 64 == 0:
            room = M[ROOMV]
            cur = M[0x5800:0x5800 + 672]
            cln = M[0xF900:0xF900 + 672]
            stars = {M[45018 + k] for k in range(16)} if room < 16 else set()
            badc = 0
            for k in range(672):
                if cur[k] != cln[k] & 0x7F and k not in stars:
                    badc += 1
            c['bare attribute checks'] += 1
            if badc:
                c['play area attributes are not the room\'s!'] += 1
                if len(ex['attrs']) < 5:
                    ex['attrs'].append((i, room, badc))
    fc2, err2 = RZ.trace(rzx_path, {BLIT, LDIR, LDIR_END, RNDNEXT, 36889, ROOM, NEW1, NEW2, OVER, TELE} | _starts(rzx_path), on2, stop=stop)
    if err2:
        c['patched replay stopped: %s!' % err2] += 1
    if fc2 != fc:
        c['patched replay ran %d frames against %d!' % (fc2, fc)] += 1
    if progress:
        progress(fc, c)
    return (c, dict(ex), states) if collect else (c, dict(ex))


_RANDOM_ROM = None


def original_random_rom():
    # This 128K release takes random bytes from ROM 1, including the keypad
    # extension at 0x386E. The Next's 48K ROM has different bytes there.
    global _RANDOM_ROM
    if _RANDOM_ROM is None:
        from skoolkit import ROM128, read_bin_file
        _RANDOM_ROM = bytes(read_bin_file(ROM128[1], 16384))
    return _RANDOM_ROM


def original_random_value(M, a, shadow):
    if a < 0x4000:
        return original_random_rom()[a]
    if a < 0x5800:
        y = ((a >> 8) & 7) | ((a >> 2) & 0x38) | ((a >> 5) & 0xC0)
        return M[0xE400 + y * 32 + (a & 31)]
    return shadow.get(a, M[a])


def _starts(rzx_path):
    """The first PC of a replay (so the sites can be patched at the first instruction)."""
    from . import rzx as RZ
    from skoolkit.rzxplay import parse_rzx
    from skoolkit.snapshot import Snapshot
    for b in parse_rzx(rzx_path):
        if isinstance(b.obj, Snapshot):
            return {b.obj.pc}
    return set()


_CATS = {}


def _cat(patch):
    k = id(patch.mem)
    if k not in _CATS:
        _CATS[k] = catalog(patch.mem)
    return _CATS[k]


# ---------------------------------------------------------------------------------------------
# Unit tests: every graphic at the edges
# ---------------------------------------------------------------------------------------------

def plot_model(mem, g, info, x, y, neg_x, mirror, bottom):
    """The figure's pixels as the game shows them -> lines. x, y as in the record; neg_x = bit 7 of +0."""
    w, h, c, bw = info
    X = x - 256 if neg_x else x
    Y = y - 256 if y + h > 255 else y
    lines = [0] * 192
    for j, v in enumerate(bits_of(mem, g, bw, h)):
        yy = Y + j
        if not 0 <= yy <= bottom:
            continue
        if mirror:
            v = int('{:0{}b}'.format(v, bw * 8)[::-1], 2)
        sh = 256 - bw * 8 - X
        o = (v << sh) if sh >= 0 else (v >> -sh)
        lines[yy] = o & FULL
    return lines


def unit_tests(patch, states, neg=None):
    c = collections.Counter()
    alt = _alt(patch)
    Sim = _rw()
    blits = [s for s in states if s[0] == 'blit']
    if not blits:
        c['no captured blit state!'] += 1
        return c, []
    _, R0, mem0, _ns = blits[0]
    cat = _cat(patch)
    psite = {}
    for a, old, new in patch.sites:
        if a not in STORES or a in SITES_ORIG:
            for k, v in enumerate(new):
                psite[a + k] = v
    fails = collections.Counter()
    ns = NextState(patch)
    ix = 0xFC20
    R = list(R0)
    R[8], R[9] = ix >> 8, ix & 255
    for g, info in sorted(cat.items()):
        w, h, col, bw = info
        cases = [(40, 40, 0, 0), (40, 40, 0, 1), (0, 0, 0, 0), (250, 100, 0, 0), (250, 100, 0, 1), (250, 100, 1, 0), (250, 100, 1, 1),
                 (100, 256 - max(1, h // 2), 0, 0), (100, 256 - max(1, h // 2), 0, 1), (100, 160, 0, 0), (225, 150, 0, 1)]
        for x, y, nx, mir in cases:
            for bot_v, bot in ((88, 167), (112, 143)):
                m = bytearray(mem0)
                for o in range(NOBJ):
                    m[OBJ0 + o * 32] = 0
                m[ix] = 1 | (0x80 if nx else 0)
                m[ix + 1] = x
                m[ix + 2] = y
                m[ix + 3] = w
                m[ix + 4] = h
                m[ix + 5] = col
                m[ix + 7] = g & 255
                m[ix + 8] = g >> 8
                m[ix + 30] = 0x80 if mir else 0
                m[ix + 14] = m[ix + 15] = 0
                m[BOTTOM] = bot_v
                ns.state[HELD:HELD + 32] = bytes(32)
                ns.state[SHOWN:SHOWN + 16] = bytes(16)
                for s in range(128):
                    ns.attr[s][3] = 0
                p = _P(m.__getitem__, alt, psite, ns)
                sim = _machine(Sim, p, list(R), ns, 'p')
                sim.registers[24] = BLIT
                if not _run(sim, EXIT[BLIT], 200000):
                    fails['hook ran away!'] += 1
                    continue
                got = ns.compose()
                want = plot_model(m, g, info, x, y, nx, mir, bot)
                c['positions'] += 1
                if got != want:
                    fails['pixels (%04X x=%d y=%d nx=%d m=%d b=%d)!' % (g, x, y, nx, mir, bot)] += 1
                if ns.nr[0x50] != 0xFF or ns.nr[0x07] != 0:
                    fails['slot or speed!'] += 1
                line = line_of_colour(col)
                for s in ns.visible():
                    if ns.attr[s][2] >> 4 != line:
                        fails['colour (%04X)!' % g] += 1
                        break
        c['graphics'] += 1
    # a pattern upload the handler interrupts: its 7FFD writes put the ROM back at slot 0 in the middle of a tile; the tile goes again
    g = sorted(cat)[20]
    info = cat[g]
    for hit in (1, 70, 127, 128, 200, 300, 500):
        m = bytearray(mem0)
        for o in range(NOBJ):
            m[OBJ0 + o * 32] = 0
        m[ix] = 1
        m[ix + 1], m[ix + 2] = 40, 40
        m[ix + 14] = m[ix + 15] = 0
        m[ix + 7], m[ix + 8] = g & 255, g >> 8
        m[ix + 30] = 0
        m[BOTTOM] = 88
        ns.state[HELD:HELD + 32] = bytes(32)
        ns.state[SHOWN:SHOWN + 16] = bytes(16)
        for s_ in range(128):
            ns.attr[s_][3] = 0
        ns.pat[:] = bytes(16384)
        out0 = ns.out
        count = {'n': 0}

        def out_hit(port, val, out0=out0, count=count, hit=hit):
            if port & 0xFF == 0x5B:
                count['n'] += 1
                if count['n'] == hit:
                    ns.nr[0x50] = 0xFF
            out0(port, val)
        ns.out = out_hit
        p = _P(m.__getitem__, alt, psite, ns)
        sim = _machine(Sim, p, list(R), ns, 'p')
        sim.registers[24] = BLIT
        ok = _run(sim, EXIT[BLIT], 200000)
        ns.out = out0
        c['interrupted uploads'] += 1
        if not ok or ns.compose() != plot_model(m, g, info, 40, 40, 0, 0, 167):
            fails['an interrupted upload left a wrong pattern (after byte %d)!' % hit] += 1
    # a graphic not in the table: hidden, counted, never a wrong picture
    m = bytearray(mem0)
    m[ix] = 1
    m[ix + 14] = m[ix + 15] = 0
    m[ix + 7] = 0x34
    m[ix + 8] = 0x12
    ns.state[V_DROP] = ns.state[V_DROP + 1] = 0
    p = _P(m.__getitem__, alt, psite, ns)
    sim = _machine(Sim, p, list(R), ns, 'p')
    sim.registers[24] = BLIT
    _run(sim, EXIT[BLIT], 200000)
    if ns.state[V_DROP] != 1 or ns.visible():
        fails['unknown graphic not dropped!'] += 1
    c['unknown graphic case'] += 1
    # the object index for all 16 objects: sprites k*6
    for k in range(NOBJ):
        i = OBJ0 + k * 32
        g = sorted(cat)[10]
        info = cat[g]
        m = bytearray(mem0)
        for o in range(NOBJ):
            m[OBJ0 + o * 32] = 0
        m[i] = 1
        m[i + 1] = 40
        m[i + 2] = 40
        m[i + 7] = g & 255
        m[i + 8] = g >> 8
        m[i + 30] = 0
        m[i + 14] = m[i + 15] = 0
        ns.state[SHOWN:SHOWN + 16] = bytes(16)
        ns.state[HELD:HELD + 32] = bytes(32)
        for s in range(128):
            ns.attr[s][3] = 0
        R2 = list(R0)
        R2[8], R2[9] = i >> 8, i & 255
        p = _P(m.__getitem__, alt, psite, ns)
        sim = _machine(Sim, p, list(R2), ns, 'p')
        sim.registers[24] = BLIT
        _run(sim, EXIT[BLIT], 200000)
        if not ns.visible() or min(ns.visible()) != k * 6:
            fails['object %d sprites!' % k] += 1
        c['objects'] += 1
    for k, v in fails.items():
        c[k] = v
    return c, sorted(fails)[:8]


# ---------------------------------------------------------------------------------------------
# Colour route (docs/COLOURS.md)
# ---------------------------------------------------------------------------------------------

def default_entry(c):
    """The palette entry (4-15) that shows a graphic's own ink on the sheet, where one line of entries serves every figure."""
    v = (BRIGHT if c & 0x40 else NORMAL)[c & 7]
    return 4 if v == 0xFF else 5 + SPARE.index(v) if v in SPARE else 4


def graphics_part(mem, g, info):
    w, h, c, bw = info
    px, ent = [], {}
    d = default_entry(c)
    for y in range(h):
        for bx in range(bw):
            a = g + y * bw + bx
            key = '%04X' % a
            data = mem[a]
            ent[key] = [data, 'g']
            for k in range(8):
                on = data >> (7 - k) & 1
                px.append((bx * 8 + k, y, key, k, 1 if on else 0, d if on else 0))
    return {'id': '%04X' % g, 'size': 1, 'w': bw * 8, 'h': h, 'x': 0, 'y': 0, 'mir': 0, 'pixels': px, 'entries': ent,
            'dx': 0, 'dy': 0, 'dmir': 0, 'vmir': 0, 'group': 0}


def colour_identity(peek):
    return {'schema': 1, 'game': 'nodes_of_yesod', 'engine': 'nodes_of_yesod', 'keys': 'nodes_of_yesod-gfx-1: %04X address of the graphics byte; bit = pixel',
            'inputs': hashlib.md5(bytes(peek(a) for a in range(G_LOW, G_LOW + G_SPAN))).hexdigest(), 'geometry': None}


def sheets(z80, out_dir, prefix='nodes_of_yesod', colours=None, say=print):
    """<prefix>_PAINTING_SPRITES.png + _REFERENCE_ALL_SPRITES.png, one figure per graphic, all of them whether or not a recording drew them. Painted nibbles are palette entries of the sprite's line."""
    from . import coloursheet as cs
    mem = view_from_snapshot(z80)
    cat = catalog(mem)
    comps = [{'count': 1, 'group': 0, 'parts': [graphics_part(mem, g, cat[g])]} for g in sorted(cat) if any(mem[g:g + cat[g][1] * cat[g][3]])]
    cmap = load_colours() if colours is None else colours
    pal = palette()
    rgb = cs.palette_rgb(list(pal[15 * 16:16 * 16]))
    pre = os.path.join(out_dir, prefix)
    ident = colour_identity(lambda a: mem[a])
    n1 = cs.write(cs.choose(comps, {}), pre + '_PAINTING_SPRITES.png', pre + '_PAINTING_SPRITES_layout.json', rgb, colours=cmap, paint_clear=True, identity=ident)
    n2 = cs.write(comps, pre + '_REFERENCE_ALL_SPRITES.png', pre + '_REFERENCE_ALL_SPRITES_layout.json', rgb, colours=cmap, paint_clear=True, identity=ident)
    say('Sheets    : %d graphics; painting sheet %d figures, reference %d' % (len(comps), n1, n2))
    return n1, n2


NOTE = 'Nodes of Yesod: pattern pages hold every graphic in the game\'s two tables; the sheet shows one figure per graphic. Painted entries 4-15 are fixed colours; 1 is the figure\'s own ink.'
RECOLOUR = {'game': 'nodes_of_yesod', 'output': 'enhanced', 'colours': 'docs/profiles/nodes_of_yesod_colours.json', 'clear': True, 'note': NOTE}


def recolour(nex, cmap, outline=False, pal=None):
    """Built sprite .nex bytes + colour map -> (new .nex bytes, info). Refuses a .nex that is not this engine's build. Only pattern pages and the setup palette change."""
    from .recolour import banks, splice
    have = banks(nex)
    if not {5, 2, 0, ALT_BANK} <= set(have):
        raise ValueError('not a Nodes of Yesod sprite build')
    mem = bytes(16384) + bytes(have[5]) + bytes(have[2]) + bytes(have[0])
    for a, (old, sym) in SITES_ORIG.items():
        if mem[a] != (0xF7 if a == 36889 else 0xC3):
            raise ValueError('patch site 0x%04X does not hold this build\'s hook' % a)
    state, pages, _ = build_tables(mem, cmap, outline)
    if have[ALT_BANK][8192:] != state:
        raise ValueError("graphics table differs from this version's (rebuild with nexclash.py auto)")
    new = {}
    for pg, data in pages.items():
        bank = pg // 2
        cur = new.get(bank, have[bank])
        o = (pg & 1) * 8192
        new[bank] = cur[:o] + data + cur[o + 8192:]
    if pal is None:
        pf = os.path.join(_HERE, '..', 'docs', 'profiles', 'nodes_of_yesod_palette.json')
        pal = json.load(open(pf)) if cmap else palette()
    if len(pal) != 256:
        raise ValueError('sprite palette must contain 256 entries')
    setup = bytearray(have[10])
    off = 0x1000 + int(load_profile()['hooks']['syms']['pal'], 16) - 0xD000
    setup[off:off + 256] = bytes(pal)
    setup[0x1000 + int(load_profile()['hooks']['syms']['hud_enabled'], 16) - 0xD000] = int(bool(cmap))   # as NodesPatch: HUD on with a map
    new[10] = bytes(setup)
    out, changed = splice(nex, new)
    return out, {'banks changed': changed, 'map entries': len(cmap)}


# ---------------------------------------------------------------------------------------------
# Negative controls
# ---------------------------------------------------------------------------------------------

def _rom_patch(patch, off, new):
    import copy
    q = copy.copy(patch)
    code = bytearray(patch.rom_code)
    code[off:off + len(new)] = new
    q.rom_code = bytes(code)
    page = bytearray(patch.page)
    page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(code)] = code
    q.page = bytes(page)
    return q


def negative_patches(patch):
    """Broken builds. Each must be detected on a real recording."""
    import copy
    out = {}
    if patch.low is None:
        patch.tables()
    code = patch.rom_code
    s = patch.syms

    def at(sym, needle, extra=0):
        return code.index(needle, s[sym] - ROM_ORG) + extra

    def pages(fn):
        q = copy.copy(patch)
        q.pages = {pg: fn(d) for pg, d in patch.pages.items()}
        return q

    def shifted(d):
        b = bytearray(d)
        for r in range(128 // 8, len(d) // 8):
            row = int.from_bytes(d[8 * r:8 * r + 8], 'big')
            b[8 * r:8 * r + 8] = (row >> 4).to_bytes(8, 'big')
        return bytes(b)
    out['patterns shifted one pixel'] = pages(shifted)

    def nib(d, m):
        b = bytearray(d)
        for i in range(128, len(b)):
            b[i] = m.get(b[i] >> 4, b[i] >> 4) << 4 | m.get(b[i] & 15, b[i] & 15)
        return bytes(b)
    out['ink pixels shown as fill'] = pages(lambda d: nib(d, {i: FILL for i in (INK, *range(4, 16))}))
    out['fill pixels shown as ink'] = pages(lambda d: nib(d, {FILL: INK}))
    out['outline covers the figure'] = pages(lambda d: nib(d, {i: OUTLINE for i in (INK, *range(4, 16))}))
    for addr, nm in ((36889, 'the figure paint still writes'), (40371, 'the item paint still writes')):
        q = copy.copy(patch)
        q.stores = {a: v for a, v in patch.stores.items() if a != addr}
        q.sites = [x for x in patch.sites if x[0] not in (addr, 36888 if addr == 36889 else addr)]
        out[nm] = q
    q = copy.copy(patch)
    q.sites = [x for x in patch.sites if x[0] != BLIT]
    out['the copy still writes, no sprites'] = q
    k = code.index(bytes([0xE1]), s['e_blit'] - ROM_ORG)
    out['e_blit loses HL'] = _rom_patch(patch, k, b'\x00')
    k = code.index(bytes([0xCD, s['update'] & 255, s['update'] >> 8]), s['e_blit'] - ROM_ORG)
    out['sprites never updated'] = _rom_patch(patch, k, bytes(3))
    k = at('e_room', bytes([0xCD, s['hideall'] & 255, s['hideall'] >> 8]))
    out['room redraw leaves sprites on'] = _rom_patch(patch, k, bytes(3))
    k = at('e_over', bytes([0xCD, s['hideall'] & 255, s['hideall'] >> 8]))
    out['game over leaves sprites on'] = _rom_patch(patch, k, bytes(3))
    k = at('e_tele', bytes([0xCD, s['hideall'] & 255, s['hideall'] >> 8]))
    out['teleport leaves sprites on'] = _rom_patch(patch, k, bytes(3))
    k = at('show', bytes([0x11, 31, 0, 0x19, 0x22]))            # LD DE,31 / ADD HL,DE / LD (V_X),HL
    out['x one column off'] = _rom_patch(patch, k, bytes([0x11, 33, 0]))
    k = at('show', bytes([0x11, 31, 0, 0x19, 0x22]), 0)
    k = code.index(bytes([0x11, 31, 0, 0x19, 0x22]), k + 1)
    out['y one line off'] = _rom_patch(patch, k, bytes([0x11, 33, 0]))
    k = at('show', bytes([0x3E, 8]))                             # mirror bit
    out['mirror flag not set'] = _rom_patch(patch, k, bytes([0x3E, 0]))
    k = code.index(bytes([0xED, 0xB3]))
    out['patterns never sent'] = _rom_patch(patch, k, bytes(2))
    k = at('upload', bytes([0xED, 0x91, 0x50, 0xFF]))
    out['slot 0 not restored'] = _rom_patch(patch, k, bytes(4))
    q = copy.copy(patch)
    low = bytearray(patch.low)
    k = s['ny_speed_out'] + 4
    assert low[k:k + 3] == bytes.fromhex('ed9207')
    low[k:k + 3] = bytes(3)
    q.low = bytes(low)
    out['speed not restored'] = q
    out['R not restored'] = _rom_patch(patch, s['ny_r_out_set'] - ROM_ORG, bytes(2))
    out['interrupts disabled'] = _rom_patch(patch, s['ny_r_run'] - ROM_ORG, b'\xF3')
    # v1.6 pace windows: the blit's call of win_wait gone, its target computed as zero (win_wait lives in the low 8K)
    k = at('e_blit', bytes([0x2A, 0x19, 0xB4]))                  # LD HL,(V_WT0)
    wait = code.index(bytes([0xCD, s['win_wait'] & 255, s['win_wait'] >> 8]), k)
    out['pace window never waits'] = _rom_patch(patch, wait, bytes(3))
    q = copy.copy(patch)
    low = bytearray(patch.low)
    k = s['blit_tgt'] + 3
    low[k:k + 2] = bytes.fromhex('1600')        # LD D,A -> LD D,0: rows x columns gone, the target too short
    q.low = bytes(low)
    out['pace target too short'] = q
    k = at('update', bytes([0xED, 0x92, 0x19]))
    out['clip window not updated'] = _rom_patch(patch, k, bytes(3))
    k = at('show', bytes([0xED, 0x92, 0x37]), 0)
    k2 = code.rindex(bytes([0xB2]), 0, k)                        # OR D: palette line + mirror + x high
    out['palette line dropped'] = _rom_patch(patch, k2 - 3, bytes([0x3E, 0, 0]))
    q = copy.copy(patch)
    q.low = patch.low[:T_INDEX] + bytes(T_FRAME - T_INDEX) + patch.low[T_FRAME:]
    out['graphics table empty'] = q

    def noh(d):
        b = bytearray(d)
        b[0] = 0
        return bytes(b)
    out['pattern page without the handler byte'] = pages(noh)
    return out


def _low_patch(patch, off, new):
    import copy
    q = copy.copy(patch)
    low = bytearray(patch.low)
    low[off:off + len(new)] = new
    q.low = bytes(low)
    return q


def painted_negatives(patch):
    """1.8: broken Painted scenery builds (patch: the Painted build, the pack read). Each must be caught by the Layer 2
    checks at the player update or at a redraw."""
    if patch.low is None:
        patch.tables()
    s, low = patch.syms, patch.low
    bu = s['backdrop_update']
    out = {}
    k = low.index(bytes([0xE6, 18]), bu)                    # AND 18: the surface plane's bank
    out['Painted: the sky and the cavern walls swapped (AND 18 -> AND 21)'] = _low_patch(patch, k, bytes([0xE6, 21]))
    k = low.index(bytes([0xED, 0x44, 0xA1]), bu)            # NEG / AND C: the flag
    out['Painted: never shown (NEG -> XOR A / NOP)'] = _low_patch(patch, k, bytes([0xAF, 0x00]))
    code = patch.rom_code
    h = code.index(bytes([0x01, 0x3B, 0x12, 0xAF, 0xED, 0x79]), s['hideall'] - ROM_ORG)
    out['Painted: left on at a redraw (hideall: its OUT -> NOP NOP)'] = _rom_patch(patch, h + 4, bytes(2))
    return out


def negative_painted(patch, rzx_paths, stop=2000):
    """painted_negatives against the recordings in turn, each until one catches it. -> [(name, caught, recording)]."""
    out = []
    for name, q in painted_negatives(patch).items():
        hit = None
        for r in rzx_paths:
            cc, _ = verify(q, r, stop=stop)[:2]
            if any(k.endswith('!') for k in cc):
                hit = os.path.basename(r)
                break
        out.append((name, hit is not None, hit))
    return out


def negative_real(patch, rzx_path, stop=1500, only=None):
    out = []
    for name, q in negative_patches(patch).items():
        if only and name not in only:
            continue
        cc, _ = verify(q, rzx_path, stop=stop, scaled=name.startswith('pace'))   # v1.6: a wait shows only on the speed-true clock
        out.append((name, {k: v for k, v in cc.items() if k.endswith('!')}))
    return out


LATE_TARGETS = {'game over leaves sprites on': OVER}    # controls whose event no recording reaches in 2,000 frames


def _first_event(rzx_path, pc):
    """The frame at which the original first reaches pc in the recording, or None (a plain trace, no checks)."""
    from . import rzx as RZ
    box = {'f': 0, 'hit': None}

    def on_pc(p, sim):
        if box['hit'] is None:
            box['hit'] = box['f']
            raise StopIteration

    def on_frame(sim):
        box['f'] += 1
    try:
        RZ.trace(rzx_path, {pc}, on_pc, on_frame_end=on_frame)
    except StopIteration:
        pass
    return box['hit']


def negative_any(patch, rzx_paths, stop=2000):
    """Every broken build against the recordings in turn, each until one catches it (as yolk128's loop): a control that
    reaches its target only in some recordings (game over, a teleport, an item paint) is shown by the first that does.
    A control no recording catches in `stop` frames stays undetected and fails the run. -> [(name, caught, recording)]."""
    out = []
    late = {}                                   # a control whose target first comes after `stop`: replayed to it
    for name, pc in LATE_TARGETS.items():
        for r in rzx_paths:
            f = _first_event(r, pc)
            if f is not None and stop is not None and f >= stop:
                late[name] = (r, f + 50)
                break
    for name, q in negative_patches(patch).items():
        hit = None
        for r in rzx_paths:
            cc, _ = verify(q, r, stop=stop, scaled=name.startswith('pace'))
            if any(k.endswith('!') for k in cc):
                hit = os.path.basename(r)
                break
        if hit is None and name in late:        # the first recording that reaches it, to its frame (+50)
            r, upto = late[name]
            cc, _ = verify(q, r, stop=upto, scaled=name.startswith('pace'))
            if any(k.endswith('!') for k in cc):
                hit = os.path.basename(r)
        out.append((name, hit is not None, hit))
    return out


# ---------------------------------------------------------------------------------------------
# The start-up read of the picture pack (1.8): setup on a simulated card
# ---------------------------------------------------------------------------------------------

STUB_PAGES = (20, 21)                   # slots 6 and 7 as the stub runs setup (the stub bank: its stack at 0xDFFE)
CARD_MS_PER_KB, CARD_OPEN_MS = 66 / 40, 11      # the card on Jon's Next (evidence/2026-12-15-nxb-loader)


class SetupMachine(object):
    """setup (0xD000) on SkoolKit's Simulator as the stub runs it: slots 4 to 7 paged (8K pages; bank 2 at slots 4 and
    5 as the game has it), NextReg, the ports, RST 8 with the DivMMC automap on as NextZXOS's esxDOS API on a card
    (nexclash/nxbreader.py's model). -> what it leaves."""

    SLOTS = {0x54: 0x8000, 0x55: 0xA000, 0x56: 0xC000, 0x57: 0xE000}
    JUNK = bytes((i * 7 + 0x5A) & 255 for i in range(8192))     # a page no build lists: not zeros on a Next

    def __init__(self, patch, card, path, bank2=None):
        from skoolkit.simulator import Simulator
        from . import z80n, nxb, nxbreader
        self.pages = {}
        for bank, data in patch.extra_banks.items():
            self.pages[2 * bank], self.pages[2 * bank + 1] = bytes(data[:8192]), bytes(data[8192:])
        b2 = bank2 if bank2 is not None else bytes(16384)
        self.pages[4], self.pages[5] = bytes(b2[:8192]), bytes(b2[8192:])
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
            m[base:base + 8192] = self.pages.setdefault(self.nr[reg], self.JUNK)
        self.sim = Simulator(m, {'SP': 0xDFF0})
        self.m, self.R = m, self.sim.registers
        self.sel, self.events, self.ports = 0, [], []
        self.card, self.files, self.calls, self.bad = dict(card), {}, [], []
        self.esx = nxbreader.Machine.esx.__get__(self)      # the shared card model
        z80n.install(self.sim, self.nextreg)
        self.sim.set_tracer(self)

    def nextreg(self, reg, val):
        if reg in self.SLOTS:
            self.sync()
            base = self.SLOTS[reg]
            self.m[base:base + 8192] = self.pages.setdefault(val, self.JUNK)
        self.nr[reg] = val
        self.events.append((reg, val))

    def sync(self):
        """Every mapped page's writes back to its page. A page mapped at two slots at once is one memory on the Next:
        the bytes either slot changed since the last sync are merged, and both slots given the result (a byte both
        changed differently is a fault of the model, reported)."""
        for p in set(self.nr[r] for r in self.SLOTS):
            bases = [b for r, b in self.SLOTS.items() if self.nr[r] == p]
            old = self.pages.setdefault(p, self.JUNK)
            changed = [c for c in (bytes(self.m[b:b + 8192]) for b in bases) if c != old]
            if not changed:
                continue
            new = bytearray(changed[0])
            for c in changed[1:]:
                for i in range(8192):
                    if c[i] != old[i]:
                        if new[i] != old[i] and new[i] != c[i]:
                            self.bad.append('page %d written at two slots differently' % p)
                        new[i] = c[i]
            self.pages[p] = bytes(new)
            for b in bases:
                self.m[b:b + 8192] = new

    def page(self, p):
        self.sync()
        return self.pages.setdefault(p, self.JUNK)

    def read_port(self, registers, port):
        return self.nr.get(self.sel, 0) if port == 0x253B else 0xFF

    def write_port(self, registers, port, value, *x):
        if port == 0x243B:
            self.sel = value
        elif port == 0x253B:
            self.nextreg(self.sel, value)
        else:
            self.ports.append((port, value))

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


def setup_cases(patch, default, pack):
    """-> Counter: the start-up read of the Painted scenery build (patch) on every path the pack can take, each case's
    name ending ' ok' or '!' (a failure); 'T read' and 'card bytes read' for the case with the pack. default: the
    default build's patch (the setup a failed read must leave); pack: the .nxb's bytes."""
    from . import nxb
    y = patch.syms
    path = patch.pack_path or TEST_PATH
    planes = {num: entry_decode(nxb.entry(pack, nxb.key(nxb.KIND_PLACE, num))) for num, _n, _f, _w in PLANES}
    want_pal = planes[1][0] + planes[2][0]
    want_pages = {**planes[1][1], **planes[2][1]}
    pal_at = y['backdrop_pal'] - 0xD000 + 0x1000
    c = __import__('collections').Counter()

    def check(ok, name):
        c[name + (' ok' if ok else '!')] += 1

    def outcome(mc):
        """What setup leaves that the game sees: the state bytes, the setup page's tables, NextReg and port writes
        but the reader's own paging and speed, and the planes' pages."""
        ev = [(r, v) for r, v in mc.events if r not in (0x54, 0x55, 0x56, 0x57, 0x07, 0x0A, 0x8C, 0x50, 0x51)]
        return (bytes(mc.m[0xB417:0xB419]), ev, list(mc.ports),
                bytes(mc.page(STUB_PAGES[0])[0x1000:0x1000 + len(patch.stub_extra)]))

    ref = SetupMachine(default, {path: pack}, path)
    ref.run(default.setup_call)
    base = outcome(ref)
    check(not ref.calls, 'the default build (Painted scenery off): no card call')

    def run(card, name, want_read, pt=path, p=patch):
        mc = SetupMachine(p, card, pt)
        t = mc.run(p.setup_call)
        back = all(mc.nr[r] == v for r, v in ((0x54, 4), (0x55, 5), (0x56, STUB_PAGES[0]), (0x57, STUB_PAGES[1]),
                                               (0x07, 0), (0x0A, 0x01), (0x8C, 0x80), (0x50, 0xFF), (0x51, 0xFF)))
        check(back and not mc.bad, '%s: slots 4 to 7, the speed, the automap and the ROMs given back; every card call '
                                   'as the card test made it' % name)
        got = outcome(mc)
        pages = {q: mc.page(q) for q in range(36, 48)}
        if want_read:
            check(got[0] == bytes([1, 0]), '%s: V_BACKDROP 1 (Painted scenery shows from the first player update)' % name)
            check(all(pages[q] == want_pages[q] for q in want_pages), '%s: the sky in pages 36-41, the cavern walls '
                  'in pages 42-47, as the planes' % name)
            st = mc.page(STUB_PAGES[0])
            check(bytes(st[pal_at:pal_at + 64]) == want_pal, '%s: backdrop_pal the two entries\' colours' % name)
            l2 = [v for r, v in got[1] if r == 0x44]
            check(l2[:64] == list(want_pal), '%s: Layer 2 palette 0 given those colours (NR 0x44)' % name)
            check([e for e in got[1] if e[0] != 0x44] == [e for e in base[1] if e[0] != 0x44] and got[2] == base[2],
                  '%s: every other NextReg and port write as the default build\'s' % name)
        else:
            # the sky may be in its pages when the cavern's entry fails after it: pages 36-47 are the planes' alone
            # and Layer 2 is never shown with V_BACKDROP 0 (every NextReg and port write as the default build's)
            check(got == base, '%s: as the default build (V_BACKDROP 0, backdrop_enabled cleared, no colours, '
                               'every NextReg and port write the same)' % name)
        return mc, t

    mc, t = run({path: pack}, 'pack beside the patch', True)
    c['T read'] = t
    c['card bytes read'] = len(pack)
    if not patch.pack_path:
        mc, _ = run({path: pack}, 'no path (an older loader, or the option off)', False, pt=None)
        check(mc.calls == [], 'no path: no card call')
    mc, _ = run({}, 'no pack on the card', False)
    check(mc.calls == [0x9A], 'no pack: one F_OPEN, nothing more')
    for num, label in ((1, 'the sky'), (2, 'the cavern walls')):
        off, length, _ = nxb.find(pack, nxb.key(nxb.KIND_PLACE, num))
        hurt = bytearray(pack)
        hurt[off + length // 2] ^= 0x01
        mc, _ = run({path: bytes(hurt)}, '%s\'s entry damaged (one bit)' % label, False)
        check(mc.page(PACK_PAGE)[y['nxb_bad'] - 0xE000] & (1 << (num - 1)), '%s\'s entry damaged: marked failed' % label)
    hurt = bytearray(pack)
    hurt[100] ^= 0x01
    run({path: bytes(hurt)}, 'the header damaged', False)
    entries = {nxb.key(nxb.KIND_PLACE, num): nxb.entry(pack, nxb.key(nxb.KIND_PLACE, num)) for num, _n, _f, _w in PLANES}
    other = lambda gid=PACK_GAME_ID, fits=PACK_FITS, codec=PACK_CODEC, e=entries: nxb.write(
        None, PACK_SYSTEM, gid, fits, codec, e)
    run({path: other(gid='another-game-1986')}, 'another game\'s pack', False)
    run({path: other(fits='nodes-of-yesod.backdrops.2')}, 'pictures made for another build (fits)', False)
    run({path: other(codec='nxc.layer2-320x256-zx0@1')}, 'another codec', False)
    run({path: other(e={k: v for k, v in entries.items() if k == 1})}, 'the cavern walls\' entry missing', False)
    for label, num, at, val in (('5 pages (n)', 2, 32, 5),
                                ('a page not the entry\'s (the sky\'s first page 37)', 1, 33, 37),
                                ('a stream inside the list (offset 1)', 2, 34, 1),
                                ('a stream past the entry\'s end', 1, 37, 0xF0),
                                ('a stream of length 0', 2, 36, 0)):
        bad = dict(entries)
        e = bytearray(entries[num])
        if at in (34, 36):
            e[at:at + 2] = bytes([val, 0])
        else:
            e[at] = val
        bad[num] = bytes(e)
        mc, _ = run({path: other(e=bad)}, 'an entry that breaks the codec, its CRC right: %s' % label, False)
        check(mc.page(PACK_PAGE)[y['nxb_bad'] - 0xE000] & (1 << (num - 1)), '%s: marked failed' % label)
    return c


SETUP_NEGATIVES = {
    'the codec\'s list never checked (pk_check: OR A / RET)': ('pk_check', b'\xB7\xC9'),
    'the CRC-32 never compared (nxb_crc_cmp: OR A / RET)': ('nxb_crc_cmp', b'\xB7\xC9'),
    'another game\'s pack accepted (nxb_idcmp: XOR A / RET)': ('nxb_idcmp', b'\xAF\xC9'),
    'the colours never copied (pk_show: its LDIR -> NOP NOP)': ('pk_show', 'ldir'),
    'Painted scenery kept on with no pack (s_pack: JR Z,.off -> NOP NOP)': ('s_pack', 'keep'),
    'the pack read with the option off (s_pack: RET Z -> NOP)': ('s_pack', 'always'),
}


def setup_negative(patch, label):
    """A copy of patch with one fault (SETUP_NEGATIVES[label]) in the reader's page or s_pack."""
    import copy
    sym, how = SETUP_NEGATIVES[label]
    q = copy.copy(patch)
    q.extra_banks = dict(patch.extra_banks)
    y = patch.syms
    if sym == 's_pack':
        stub = bytearray(q.stub_extra)
        at = y['s_pack'] - 0xD000
        if how == 'always':
            j = stub.index(b'\xB7\xC8', at)       # OR A / RET Z
            stub[j + 1] = 0x00
        else:
            j = stub.index(b'\xB7\x28', stub.index(bytes([0x3A]) + y['pk_ok'].to_bytes(2, 'little'), at))
            stub[j + 1:j + 3] = b'\x00\x00'      # OR A / JR Z,.off -> OR A / NOP NOP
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


def setup_tests(patch, default, pack):
    """-> (cases Counter, {negative label: caught}). Each negative control must make a case fail. The option-off
    negative runs on the default build (the one whose setup it breaks)."""
    c = setup_cases(patch, default, pack)
    negs = {}
    for label in SETUP_NEGATIVES:
        try:
            if SETUP_NEGATIVES[label][1] == 'always':
                nd = setup_negative(default, label)
                nc = setup_cases(patch, nd, pack)
            else:
                nc = setup_cases(setup_negative(patch, label), default, pack)
            negs[label] = any(k.endswith('!') for k in nc)
        except (RuntimeError, ValueError):
            negs[label] = True
    return c, negs


def read_time(c, pack_len):
    """-> (ms, frames at 50 Hz): the start-up read, CPU (28 MHz) plus the card at the speed measured on Jon's Next."""
    ms = c['T read'] / 28000.0 + CARD_OPEN_MS + CARD_MS_PER_KB * pack_len / 1024.0
    return ms, ms / 20.0


def loading_nex(nex, screen):
    """A built .nex -> the same with the loading screen in the NEX file (header byte 10 = 2), as the published .nxc."""
    if len(screen) != 6912 or nex[10] != 0:
        raise ValueError('Expected a .nex without a screen and a 6,912-byte loading screen')
    head = bytearray(nex[:512])
    head[10] = 2
    return bytes(head) + screen + nex[512:]


def find_screen(z80):
    """The tape's loading screen beside the snapshot, or None. A different file there is refused."""
    path = os.path.join(os.path.dirname(os.path.abspath(z80)), LOAD_SCREEN)
    if not os.path.isfile(path):
        return None
    data = open(path, 'rb').read()
    if hashlib.md5(data).hexdigest() != LOAD_MD5:
        raise ValueError('%s is not the original loading screen (MD5 %s)' % (LOAD_SCREEN, LOAD_MD5))
    return data


def _verify_look(z80, look, rzx, stop):
    """A pool worker: one look (auto's labels) built again here and replayed on one recording. -> (counts, examples)."""
    import tempfile
    from . import z80tonex as zt
    enh = look.startswith(('Enhanced', 'Enh'))
    cmap = load_colours() if enh else None
    pal = json.load(open(os.path.join(_HERE, '..', 'docs', 'profiles', 'nodes_of_yesod_palette.json'))) if cmap else None
    q = NodesPatch(z80, colours=cmap, pal=pal, backdrop='Pnt' in look or 'Painted' in look,
                   pack_path=os.environ.get('NEXCLASH_PACK_PATH') or None)
    with tempfile.TemporaryDirectory() as tmp:
        zt.convert(z80, os.path.join(tmp, 'x.nex'), TAIL_ADDR, True, quiet=True, patch=q)
    q.read = 'no pack' not in look
    cc, ex = verify(q, rzx, stop=stop)[:2]
    return dict(cc), {k: list(v) for k, v in ex.items()}


def _ranges(xs):
    out, xs = [], sorted(xs)
    for x in xs:
        if out and out[-1][1] == x - 1:
            out[-1][1] = x
        else:
            out.append([x, x])
    return ', '.join('%d' % a if a == b else '%d-%d' % (a, b) for a, b in out)


def auto(a, z80, name, out, say):
    from . import z80tonex as zt
    from . import nextboot
    say('Game      : %s' % name)
    say('Engine    : nodes_of_yesod (the screen copy and paints no longer write; object records -> sprites at the copy; scenery/text stay on the ULA; optional Enhanced HUD tilemap; Painted scenery from the picture pack)')
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    src = os.environ.get('NEXCLASH_ASSETS_FROM')
    if src:
        say('Assets    : %d read back from the recipe\'s export in %s' % (import_recipe(src, find_screen(z80)), src))
    else:
        IMPORTED.clear()
    pack_path = os.environ.get('NEXCLASH_PACK_PATH') or None    # a test build: the pack's path built in (every build)
    plain = os.path.join(out, name + '.nex')
    zt.convert(z80, plain, TAIL_ADDR, True, quiet=True, patch=PlainPatch())
    say('Plain     : %s  %s  (tail 0x%04X)' % (os.path.basename(plain), md5(plain), TAIL_ADDR))
    cmap = load_colours()           # Enhanced (the .nxc's colour set): the painted map, its palette and the HUD tilemap
    pal = json.load(open(os.path.join(_HERE, '..', 'docs', 'profiles', 'nodes_of_yesod_palette.json'))) if cmap else None
    ok = True
    looks = {}
    for label, suffix, enh, bd in (('Sprites', '_sprites', False, False), ('Enhanced', '_enhanced', True, False),
                                   ('Painted', '_backdrops', False, True), ('Enh + Pnt', '_enhanced_backdrops', True, True)):
        path = os.path.join(out, name + suffix + '.nex')
        q = NodesPatch(z80, colours=cmap if enh else None, pal=pal if enh else None, backdrop=bd, pack_path=pack_path)
        conv = zt.convert(z80, path, TAIL_ADDR, True, quiet=True, patch=q)
        bad = []
        for nl in (False, True):
            bad += nextboot.check(path, z80, NodesPatch(z80, colours=cmap if enh else None, pal=pal if enh else None,
                                                        backdrop=bd, pack_path=pack_path),
                                  (conv[1], conv[1] + len(conv[2])), nexload=nl)
        if enh:                     # setup sets V_HUD (0xB418) to 1 for the Enhanced HUD portrait; the snapshot has 0
            bad = [x for x in bad if not (x[0] == 'RAM differs' and list(x[2]) == [0xB418])]
        ok = ok and not bad
        looks[suffix] = q
        raw = open(path, 'rb').read()
        listed = [b for b in range(112) if raw[18 + b]]
        say('%-10s: %s  %s  boot %s; banks %s' % (label, os.path.basename(path), md5(path),
                                                 'OK' if not bad else 'differs %s' % str(bad[:3])[:200],
                                                 _ranges(listed)))
        ok = ok and max(listed) <= 47 and not set(listed) & set(PLANE_BANKS) and PACK_BANK in listed
    patch, painted = looks['_sprites'], looks['_backdrops']
    pack, made = picture_pack()
    open(os.path.join(out, name + '.nxb'), 'wb').write(pack)
    json.dump({'file': name + '.nxb', 'game_id': PACK_GAME_ID, 'fits': PACK_FITS, 'codec': PACK_CODEC,
               'entries': made}, open(os.path.join(out, name + '_nxb.json'), 'w'), indent=1)
    say('Pack      : %s.nxb  %d bytes, %d entries (%s bytes), SHA-256 %s, fits %s, codec %s%s' % (
        name, len(pack), len(made), ', '.join(str(m['length']) for m in made), hashlib.sha256(pack).hexdigest(),
        PACK_FITS, PACK_CODEC, '; test build: path %s' % pack_path if pack_path else ''))
    a_ = open(os.path.join(out, name + '_sprites.nex'), 'rb').read()
    b_ = open(os.path.join(out, name + '_backdrops.nex'), 'rb').read()
    diff = sum(1 for x, y in zip(a_, b_) if x != y) + abs(len(a_) - len(b_))
    ok = ok and diff == 1
    say('Option    : Painted scenery: %d byte differs from the default (backdrop_enabled)' % diff)
    screen = find_screen(z80)
    if 'loading-screen' in IMPORTED:
        screen = IMPORTED['loading-screen']
    if screen is None:
        say('Loading   : no %s beside the snapshot: no builds with the loading screen' % LOAD_SCREEN)
    else:
        for suffix in ('_sprites', '_enhanced', '_backdrops', '_enhanced_backdrops'):
            src_ = os.path.join(out, name + suffix + '.nex')
            dst = src_[:-4] + '_loading.nex'
            open(dst, 'wb').write(loading_nex(open(src_, 'rb').read(), screen))
            say('Loading   : %s  %s  (the release .nxc --bare)' % (os.path.basename(dst), md5(dst)))
    c, negs = setup_tests(painted, patch, pack)
    cf = [k for k in c if k.endswith('!')]
    ok = ok and not cf and all(negs.values())
    say('Pack read : start-up read on a simulated card, %d cases -> %s' % (
        sum(v for k, v in c.items() if k.endswith(' ok')) + len(cf), 'PASS' if not cf else 'FAILED %s' % cf))
    for label, caught in negs.items():
        say('Negative  : pack read: %s -> %s' % (label, 'DETECTED' if caught else 'NOT DETECTED'))
    ms, frames = read_time(c, len(pack))
    say('Pack time : once, at start-up, before the game runs: %d T at 28 MHz + %d bytes from the card = about %d ms '
        '(%.1f frames); never during play' % (c['T read'], c['card bytes read'], round(ms), frames))
    if getattr(a, 'decisions', None) or not a.rzx:
        say('Result    : %s%s' % ('PASSED' if ok else 'FAILED', '' if a.rzx else ' (no recordings: builds only)'))
        return ok
    # every look on every recording: the default here (its states feed the unit tests), the other five in a pool
    import concurrent.futures
    others = ('Enhanced', 'Painted', 'Enh + Pnt', 'Painted, no pack', 'Enh + Pnt, no pack')
    rz = list(a.rzx or [])
    stop = getattr(a, 'quick', None)
    jobs = [(lbl, r) for lbl in others for r in rz]
    pool = concurrent.futures.ProcessPoolExecutor(max(1, min(len(jobs), (os.cpu_count() or 2) - 4)))
    futs = [pool.submit(_verify_look, z80, lbl, r, stop) for lbl, r in jobs]
    states = []
    results = []
    for r in rz:
        cc, ex, st = verify(patch, r, stop=stop, collect=3)
        states += st
        results.append(('default', r, cc))
    for (lbl, r), fu in zip(jobs, futs):
        cc, ex = fu.result()
        results.append((lbl, r, collections.Counter(cc)))
    pool.shutdown()
    totals = collections.defaultdict(collections.Counter)
    for lbl, r, cc in results:
        fails = {k: v for k, v in cc.items() if k.endswith('!')}
        ok = ok and not fails
        sky, cav = cc['Layer 2 at the player update: shown, the sky'], cc['Layer 2 at the player update: shown, the cavern walls']
        hid = sum(v for k, v in cc.items() if k.startswith('Layer 2 hidden at '))
        say('Verify    : %-18s %s  %d frames, blit %d, room %d, new %d/%d, over %d, tele %d, %d screen checks, most sprites %d, %d graphics, Layer 2 shown at %d of %d player updates (cavern walls %d), hidden at %d redraws -> %s' % (
            lbl, os.path.basename(r), cc['frames'], cc['blit'], cc['room'], cc['new1'], cc['new2'], cc['over'], cc['tele'], cc['screen checks'], cc['most sprites'], cc['graphics seen'],
            sky + cav, cc['player'], cav, hid, 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        ok = ok and (sky + cav > 0 or not cc['player'] if lbl in ('Painted', 'Enh + Pnt') else sky + cav == 0)
        t = totals[lbl]
        for k in ('frames', 'blit', 'player', 'screen checks'):
            t[k] += cc[k]
        t['sky'] += sky
        t['cavern'] += cav
        t['hidden'] += hid
        t['recordings'] += 1
        t['failed'] += bool(fails)
    for lbl in ('default',) + others:
        t = totals[lbl]
        say('Verified  : %-18s %d recordings, %d frames, %d copies, %d screen checks, %d player updates: Layer 2 the sky at %d, the cavern walls at %d, hidden at %d redraws; %s' % (
            lbl, t['recordings'], t['frames'], t['blit'], t['screen checks'], t['player'], t['sky'], t['cavern'], t['hidden'],
            'IDENTICAL' if not t['failed'] else '%d FAILED' % t['failed']))
    if states:
        u, f = unit_tests(patch, states)
        uf = {k: v for k, v in u.items() if k.endswith('!')}
        ok = ok and not uf
        say('Unit      : %s -> %s' % (', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if not k.endswith('!')), 'PASS' if not uf else 'FAIL %s' % str(uf)[:400]))
    if a.rzx:
        nr = negative_any(patch, list(a.rzx), stop=getattr(a, 'quick', None) or 2000)
        miss = [n for n, k, _ in nr if not k]
        ok = ok and not miss
        say('Negative  : %d of %d detected %s' % (len(nr) - len(miss), len(nr), miss))
        for n, k, r in nr:
            if k and r != os.path.basename(list(a.rzx)[0]):
                say('Negative  : %s -> detected by %s' % (n, r))
        for n, k, r in negative_painted(painted, list(a.rzx), stop=getattr(a, 'quick', None) or 2000):
            ok = ok and k
            say('Negative  : %s -> %s' % (n, 'detected by %s' % r if k else 'NOT DETECTED'))
        pc_, _ = verify(patch, list(a.rzx)[0], stop=getattr(a, 'quick', None) or 2000, scaled=True)   # v1.6: the windows on a speed-true line clock
        pf = {k: v for k, v in pc_.items() if k.endswith('!')}
        ok = ok and not pf
        say('Pace      : %d frames with a speed-true line clock, %d copies -> %s' % (pc_['frames'], pc_['blit'], 'IDENTICAL' if not pf else 'FAILED %s' % pf))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
