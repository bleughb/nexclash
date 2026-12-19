"""The New Zealand Story, "Painted scenery" (1.2 to 1.6: "Backdrops"): the five worlds' original backdrop tile sets
(assets/new_zealand_story/backdrops: Jon Attree's own art, not the game's), and the pixel model the replay proof compares
Layer 2 with. Engine: nexclash/new_zealand_story.py.

1.7: the tile sets are no longer in the .nex. They are the five entries (kind 0, number = the world) of the picture pack
beside the patch, read once at start-up (asm/new_zealand_story_pack.asm) into the pages they always had:
  page 81 offset 0x0100: palettes, 5 worlds x 4 stages x 16 x 2 bytes (9-bit: RRRGGGBB, 0000000B)
          offset 0x0380: level table, 21 x 4 (world 1-5, stage 0-3, base_y lo, hi); a world not read: zeros, no backdrop
          offset 0x1F00: run-time state (backdrop.asm)
  each world's tile set, at its PLACE (the 0x6000 window, MMU3), address H:
     H+0  type (0 texture, 1 horizon), cx, cy, ns, nb, ng, cx/2, ns*16 (lo; < 256)
     H+8  sx[4]  H+12 sy[4]  H+16 stagger[4]  H+20 tiles address (word)  H+22 unit map address (word)
     H+24 nb*16 (word)  H+26 (ns*16) (word)  H+28..31 run-time (current stage values)
     unit map cx*cy bytes (tile numbers), tiles n x 128 bytes, column-major 4bpp: byte col*8 + row/2,
     high nibble = even row.
An entry (codec nxc.nzs-backdrop-zx0@1): the world's 4 x 32 palette bytes; 5 x 4 bytes, its levels (number, stage, base_y
lo, hi; an unused one 255, 0, 0, 0); the tile set's length (word); the tile set, as above, one ZX0 stream.
Pixel model (backdrop_index): exactly what asm/new_zealand_story_backdrop.asm draws.
"""
from . import l2pal
import hashlib
import json
import os

ART = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'assets', 'new_zealand_story', 'backdrops')
NAMES = ['1-1', '1-2', '1-3', '1-4', '2-1', '2-2', '2-3', '2-4', '3-1', '3-2', '3-3', '3-4',
         '4-1', '4-2', '4-3', '4-4a', '4-4b', '5-1', '5-2', '5-3', '5-4']
LEVEL_WS = {i: (int(n[0]), (min(int(n[2]), 4) - 1)) for i, n in enumerate(NAMES)}   # 4-4a / 4-4b: stage 4
DIRPG = 81
PAGES = [45, 67, 81, 83]
STATE_OFF = 0x1F00      # every page keeps 0x1F00-0x1FFF free: the hooks' stack zone, scratch and state
PLACE = {1: (83, 0x0000, 0x1040), 2: (67, 0x0000, STATE_OFF), 3: (45, 0x0000, STATE_OFF),       # world -> its page, its
         4: (81, 0x0400, STATE_OFF - 0x400), 5: (83, 0x1040, STATE_OFF - 0x1040)}        # offset, the most bytes there
PAL_OFF, LEVEL_OFF = 0x100, 0x380
WORLDS = range(1, 6)

# the picture pack (docs/formats/NXB.md)
SYSTEM, GAME_ID = 'spectrum-next', 'the-new-zealand-story-1989'     # nxc-common catalogue/zx-spectrum.json
FITS, CODEC = 'new-zealand-story.backdrops.1', 'nxc.nzs-backdrop-zx0@1'
ROWS = 5                # levels an entry has room for (world 4 has five: 4-4 is two maps)
IMPORTED = {}           # {world: its entry, unpacked (recipe_codecs.nzs_backdrop_decode)}: a recipe's export, read back


def load(world):
    return json.load(open(os.path.join(ART, 'w%d.json' % world)))


def unit_of(meta):
    """The unit map (rows x cx) the stage maps are made of, and the per-stage parameters."""
    cx, cyu = meta['unit_cells']
    st = meta['stages']
    m1 = st[0]['map']
    if meta.get('layout') == 'horizon':
        unit = [row[:cx] for row in m1]
        sx = [s['map_shift_cells'] for s in st]
        for s, k in zip(st, sx):     # stage maps are the unit shifted by sx columns
            assert all(s['map'][r][c] == unit[r][(c + k) % cx] for r in range(len(unit)) for c in range(cx))
        return unit, dict(sx=sx, sy=[0] * 4, stg=[0] * 4)
    unit = [row[:cx] for row in m1[:cyu]]
    # make_backdrops.stage_maps: grid, staggered, shifted (cx//3, cy//2), staggered+shifted ((2cx)//3, cy//3)
    sx = [0, 0, cx // 3, (2 * cx) // 3]; sy = [0, 0, cyu // 2, cyu // 3]; stg = [0, 1, 0, 1]
    if cx < 2:
        sy[1] = cyu // 2; stg[1] = 0
    return unit, dict(sx=sx, sy=sy, stg=stg)


def tile_bytes(rows_hex):
    t = [[int(ch, 16) for ch in r] for r in rows_hex]   # [row][col]
    out = bytearray(128)
    for c in range(16):
        for r in range(0, 16, 2):
            out[c * 8 + r // 2] = (t[r][c] << 4) | t[r + 1][c]
    return bytes(out)


def tile_set(world):
    """A world's art -> (its palettes, 128 bytes; its levels [(number, stage, base_y)]; its tile set as its page holds
    it, header first)."""
    if world in IMPORTED:
        return IMPORTED[world]
    floors = json.load(open(os.path.join(ART, 'floors.json')))['base_y']
    meta = load(world)
    unit, prm = unit_of(meta)
    cy, cx = len(unit), len(unit[0])
    hz = meta.get('layout') == 'horizon'
    ns, nb, ng = (meta['rows']['sky'], meta['rows']['band'], meta['rows']['ground']) if hz else (0, 0, 0)
    H = 0x6000 + PLACE[world][1]
    hdr = bytearray(32)
    hdr[0:8] = bytes([1 if hz else 0, cx, cy, ns, nb, ng, cx // 2, (ns * 16) & 255])
    hdr[8:12] = bytes(prm['sx']); hdr[12:16] = bytes(prm['sy']); hdr[16:20] = bytes(prm['stg'])
    hdr[20:22] = (H + 32 + cx * cy).to_bytes(2, 'little'); hdr[22:24] = (H + 32).to_bytes(2, 'little')
    hdr[24:26] = (nb * 16).to_bytes(2, 'little'); hdr[26:28] = (ns * 16).to_bytes(2, 'little')
    body = bytes(int(v) for row in unit for v in row) + b''.join(tile_bytes(t) for t in meta['tiles'])
    pals = b''
    for stage in meta['stages']:
        raw = b''.join(bytes((v >> 1, v & 1)) for v in stage['palette_9bit']).ljust(32, b'\0')
        pals += l2pal.fix(raw, 'pairs', keep=(0,))       # opaque 0xE3 -> 0xE7 (entry 0: the sky)
    return pals, [(i, LEVEL_WS[i][1], floors[n]) for i, n in enumerate(NAMES) if LEVEL_WS[i][0] == world], bytes(hdr) + body


def layout(worlds=WORLDS):
    """-> ({page: 8K}, the pixel model's info): what the start-up read leaves in PAGES when those worlds' entries pass."""
    pages = {p: bytearray(8192) for p in PAGES}
    sets, levels = {}, {}
    d = pages[DIRPG]
    for w in worlds:
        pals, rows, blob = tile_set(w)
        pg, H, room = PLACE[w]
        if len(blob) > room:
            raise ValueError("world %d's tile set is %d bytes: its place holds %d" % (w, len(blob), room))
        pages[pg][H:H + len(blob)] = blob
        d[PAL_OFF + (w - 1) * 128:PAL_OFF + w * 128] = pals
        for lv, stage, base in rows:
            d[LEVEL_OFF + 4 * lv:LEVEL_OFF + 4 * lv + 4] = bytes((w, stage, base & 255, base >> 8))
            levels[lv] = (w, stage, base)
        hz, cx, cy, ns, nb, ng = blob[:6]
        tiles = blob[32 + cx * cy:]
        sets[w] = dict(page=pg, hdr=0x6000 + H, type=hz, cx=cx, cy=cy, ns=ns, nb=nb, ng=ng,
                       unit=[list(blob[32 + r * cx:32 + (r + 1) * cx]) for r in range(cy)],
                       prm=dict(sx=list(blob[8:12]), sy=list(blob[12:16]), stg=list(blob[16:20])), ntiles=len(tiles) // 128,
                       tiles=[tiles[k:k + 128] for k in range(0, len(tiles), 128)],
                       pals=[[pals[32 * s + 2 * i] << 1 | pals[32 * s + 2 * i + 1] & 1 for i in range(16)] for s in range(4)])
    return {p: bytes(b) for p, b in pages.items()}, dict(worlds=sets, levels=levels)


# ------------------------------------------------------------ the picture pack
def entry(world):
    """A world's pack entry."""
    from . import nxc, nxcout, recipe_codecs
    nxc.ZX0_DIR = nxcout.zx0_dir()
    return recipe_codecs.nzs_backdrop_encode(*tile_set(world), pack=nxc.zx0)


def sources(world):
    """[{file, md5}] a world's entry is made from."""
    if world in IMPORTED:
        return IMPORTED['sources'][world]
    return [dict(file='assets/new_zealand_story/backdrops/' + f, md5=hashlib.md5(open(os.path.join(ART, f), 'rb').read()).hexdigest())
            for f in ('w%d.json' % world, 'floors.json')]


def picture_pack():
    """-> (the .nxb's bytes, [what each entry is and is made from]), checked at every stage of the check table."""
    from . import nxb
    made = [dict(key=nxb.key(nxb.KIND_PLACE, w), kind=nxb.KIND_PLACE, number=w, **{'from': sources(w)},
                 what='world %d: its backdrop tiles, their unit map, its four stages\' colours and its levels\' floors' % w)
            for w in WORLDS]
    return nxb.build(SYSTEM, GAME_ID, FITS, CODEC, {m['key']: entry(m['number']) for m in made}, made)


# ------------------------------------------------------------ the model
def backdrop_index(info, level, wx, wy):
    """Palette index 0-15 of the backdrop at world pixel (wx, wy) of level (A402 value)."""
    w, s, base = info['levels'][level]
    W = info['worlds'][w]
    cx, cy = W['cx'], W['cy']
    C, tx = wx >> 4, wx & 15
    if W['type'] == 0:
        R, py = wy >> 4, wy & 15
        off = W['cx'] // 2 if (W['prm']['stg'][s] and (R // cy) & 1) else 0
        ur = (R + W['prm']['sy'][s]) % cy
        uc = (C + off + W['prm']['sx'][s]) % cx
    else:
        ns, nb, ng = W['ns'], W['nb'], W['ng']
        rel = wy - base
        if rel >= 0:
            ur = ns + nb + ((rel >> 4) % ng); py = rel & 15
        elif rel >= -nb * 16:
            k = rel + nb * 16; ur = ns + (k >> 4); py = k & 15
        else:
            k = (rel + nb * 16) % (ns * 16); ur = k >> 4; py = k & 15
        uc = (C + W['prm']['sx'][s]) % cx
    t = W['unit'][ur][uc]
    b = W['tiles'][t][tx * 8 + (py >> 1)]
    return (b >> 4) if (py & 1) == 0 else (b & 15)


def layout_inc(smooth_k):
    """bd_layout.inc for asm/new_zealand_story_backdrop.asm: per-world tile page and header address, the smooth-detect
    offset."""
    s = ['; written by nexclash/new_zealand_story_backdrops.py', 'BD_SMOOTH_K EQU %d' % smooth_k,
         'bd_wpage: db ' + ','.join(str(PLACE[w][0]) for w in WORLDS),
         'bd_whdr:  dw ' + ','.join('0x%04X' % (0x6000 + PLACE[w][1]) for w in WORLDS)]
    return '\n'.join(s) + '\n'


def pack_inc():
    """pk_layout.inc for asm/new_zealand_story_pack.asm: each world's page, offset in it and the most bytes there."""
    return '; written by nexclash/new_zealand_story_backdrops.py\npk_place:\n' + ''.join(
        '    db %d\n    dw 0x%04X, 0x%04X\n' % PLACE[w] for w in WORLDS)
