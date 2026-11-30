"""Dizzy series colours (Jon Attree, 2026-11-30): one Dizzy across the Dizzy games. GPL-3.0-or-later.

The owner's wish after playing every Dizzy patch on his Next (2026-11-27): "make Dizzy better coloured, more uniform
across the series". Two opt-ins, read by the Dizzy engines (dizzy5, fwd128, magicland128, yolk128, tid128_v11, dizzy1,
crystal_kingdom_dizzy_sprites); without them every build keeps its published bytes.

  NEXCLASH_DIZZY_WHITE=1      the default set: Dizzy's sprite white is bright white (0xFF), as the originals draw him.
                              The TID builders' set-up wrote 0xB6 (5/7 grey) there.
  NEXCLASH_DIZZY_COLOURS=F    the Enhanced set: Treasure Island Dizzy's Enhanced Dizzy (Jao Paulo's Spec256 colours,
  NEXCLASH_DIZZY_PALETTE=P    that game's colour-source.256 and source-palette.pal: private inputs, never committed)
                              carried by bitmap to this game's Dizzy frames (carry()).

Carrying: a frame equal to a Treasure Island frame byte for byte takes its colours whole ("exact"); a frame of the same
pose (best alignment by a shift and a mirror, at least AGREE of its pixels of the same kind) takes them where the pixel
kinds agree and keeps the default elsewhere ("differences": white ink, black detail); any other frame keeps the
default colours ("left to paint"). No executable byte of the colour source is used; every frame byte it colours is
checked against the game's own (the .256's bitmap plane must hold Treasure Island's frames).
"""
import hashlib
import os

from . import dizzy_patch as DP

ENV_WHITE, ENV_COLOURS, ENV_PALETTE = 'NEXCLASH_DIZZY_WHITE', 'NEXCLASH_DIZZY_COLOURS', 'NEXCLASH_DIZZY_PALETTE'
GREY_WRITE, WHITE_WRITE = bytes.fromhex('ED9141B6'), bytes.fromhex('ED9141FF')   # NEXTREG 0x41: palette index 2
BLACK, WHITE = (0, 0, 0), (7, 7, 7)
AGREE = 0.80            # a near frame: this share of its opaque pixels the same kind as the Treasure Island frame's
SHIFT = 4               # alignment search, pixels each way


def white():
    return os.environ.get(ENV_WHITE) == '1' or bool(os.environ.get(ENV_COLOURS))


def source(base=None):
    """(.256 path, .pal path) from the environment, or None. Relative names: against base (the snapshot's folder), else
    selftest's staged input folder (NEXCLASH_INPUT_ROOT), else the working folder."""
    p = os.environ.get(ENV_COLOURS)
    if not p:
        return None
    q = os.environ.get(ENV_PALETTE) or os.path.splitext(p)[0] + '.pal'
    base = base or os.environ.get('NEXCLASH_INPUT_ROOT')
    if base:
        p, q = (x if os.path.isabs(x) else os.path.join(base, x) for x in (p, q))
    return p, q


def resolve(z80):
    """The colour source's names made absolute against the snapshot's folder (as selftest stages a rework's inputs)."""
    for key in (ENV_COLOURS, ENV_PALETTE):
        v = os.environ.get(key)
        if v and not os.path.isabs(v):
            os.environ[key] = os.path.join(os.path.dirname(os.path.abspath(z80)), v)


def report(say, frames, colours, pats, table, quads=DP.QUADS):
    """The auto report's lines for the series' choices; -> False when the read-back finds a wrong pixel."""
    if not white():
        return True
    say('Colours   : default Dizzy bright white (palette index 2 = 0xFF, %s)' % ENV_WHITE if colours is None else
        'Colours   : Enhanced: Treasure Island Dizzy\'s Enhanced Dizzy carried (source %s): %s' % (
            colours['source_md5'][:8], colours['line']))
    if colours is None:
        return True
    n, px, bad = check(frames, colours, pats, table, quads)
    say('Read-back : %d frames, %d pixels: every opaque pixel the game\'s own, its colour the carried one: %d wrong'
        % (n, px, bad))
    return not bad


def white_setup(data):
    """Dean's TID set-up (or code holding it) with palette index 2 written bright white; exactly one such write."""
    if data.count(GREY_WRITE) != 1:
        raise ValueError('set-up: expected one NEXTREG 0x41,0xB6 (palette index 2), found %d' % data.count(GREY_WRITE))
    return data.replace(GREY_WRITE, WHITE_WRITE)


# ---------------------------------------------------------------------------------------------
# Treasure Island Dizzy's Enhanced Dizzy, from its colour source
# ---------------------------------------------------------------------------------------------

def tid_frames(planes_path, palette_path):
    """The 39 Treasure Island frames as the colour source holds them: [{'h', 'raw', 'kind': {(x, y): 'W'|'K'},
    'rgb': {(x, y): (r, g, b) RGB333}}] for every opaque (mask clear) pixel, as tid128_colour.sprite_patterns."""
    from .tid128_colour import planes
    master, expanded, rgb = planes(planes_path, palette_path)
    out = []
    for f in range(DP.NUM_FRAMES):
        a = DP.FRAME_BASE + master[DP.FRAME_TABLE + 2 * f] + 256 * master[DP.FRAME_TABLE + 2 * f + 1]
        h = master[a]
        if not 1 <= h <= 32:
            raise ValueError('colour source: frame %d has height %d (not Treasure Island Dizzy\'s .256)' % (f, h))
        kind, col = {}, {}
        for y in range(h):
            for bx in range(3):
                ad = a + 3 + y * 6 + bx * 2
                for b in range(8):
                    if not master[ad - 1] & (128 >> b):
                        kind[bx * 8 + b, y] = 'W' if master[ad] & (128 >> b) else 'K'
                        col[bx * 8 + b, y] = rgb[expanded[(ad - 16384) * 8 + b]]
        out.append({'h': h, 'raw': bytes(master[a:a + 2 + h * 6]), 'kind': kind, 'rgb': col})
    return out


def palette(tid):
    """Sprite palette of the carried Dizzy: index 0 transparent, 1-15 the colours of Treasure Island's Enhanced Dizzy
    (sorted, as tid128_colour). -> (list of 16 RGB333, {colour: index})."""
    colours = sorted({c for f in tid for c in f['rgb'].values()} | {BLACK, WHITE})
    if len(colours) > 15:
        raise ValueError('carried Dizzy needs %d colours; 15 fit a 4-bit sprite palette' % len(colours))
    pal = [BLACK] + colours + [BLACK] * (15 - len(colours))
    return pal, {c: n + 1 for n, c in enumerate(colours)}


def _align(a, b):
    """Best shift of a onto b (dicts {(x, y): kind}), searched around the shift that puts a's bounding box on b's (its
    left and bottom edges): (score, same, a only, b only, kind differs, dx, dy)."""
    best = None
    ox = min(x for x, y in b) - min(x for x, y in a)
    oy = max(y for x, y in b) - max(y for x, y in a)
    for dx in range(ox - SHIFT, ox + SHIFT + 1):
        for dy in range(oy - SHIFT, oy + SHIFT + 1):
            s = {(x + dx, y + dy): v for (x, y), v in a.items()}
            same = sum(1 for k, v in s.items() if b.get(k) == v)
            ka = sum(1 for k in s if k not in b)
            kb = sum(1 for k in b if k not in s)
            cls = sum(1 for k, v in s.items() if k in b and b[k] != v)
            r = (same - ka - kb - cls, same, ka, kb, cls, dx, dy)
            if best is None or r[0] > best[0]:
                best = r
    return best


def carry(frames, tid):
    """frames: this game's Dizzy frames [{'kind': {(x, y): 'W'|'K'} (opaque pixels only), 'raw': bytes or None}].
    -> [{'rgb': {(x, y): RGB333} for every opaque pixel, 'how': 'exact' | 'differences' | 'left', 'from': (frame,
    mirrored, dx, dy) or None, 'carried': pixels with Treasure Island's colour, 'kept': pixels at the default}]."""
    raws = [t['raw'] for t in tid]
    out = []
    for f in frames:
        kind = f['kind']
        default = {k: WHITE if v == 'W' else BLACK for k, v in kind.items()}
        if f.get('raw') is not None and f['raw'] in raws:
            j = raws.index(f['raw'])
            if tid[j]['kind'] != kind:
                raise ValueError('a frame equal to Treasure Island frame %d reads differently' % j)
            out.append({'rgb': dict(tid[j]['rgb']), 'how': 'exact', 'from': (j, False, 0, 0), 'carried': len(kind),
                        'kept': 0})
            continue
        if not kind:
            out.append({'rgb': {}, 'how': 'empty', 'from': None, 'carried': 0, 'kept': 0})
            continue
        best = None
        mx = max(x for x, y in kind)
        for j, t in enumerate(tid):
            for mir in (False, True):
                k = {(mx - x, y): v for (x, y), v in kind.items()} if mir else kind
                r = _align(k, t['kind'])
                if best is None or r[0] > best[0][0]:
                    best = (r, j, mir)
        if best is None or best[0][1] < AGREE * len(kind):
            out.append({'rgb': default, 'how': 'left', 'from': None, 'carried': 0, 'kept': len(kind)})
            continue
        (sc, same, ka, kb, cls, dx, dy), j, mir = best
        t = tid[j]
        rgb, n = dict(default), 0
        for (x, y), v in kind.items():
            q = ((mx - x) if mir else x) + dx, y + dy
            if t['kind'].get(q) == v:
                rgb[x, y] = t['rgb'][q]
                n += 1
        out.append({'rgb': rgb, 'how': 'differences', 'from': (j, mir, dx, dy), 'carried': n, 'kept': len(kind) - n})
    return out


def summary(carried):
    """One line: frames exact / with differences / left, pixels carried / kept at the default."""
    c = {h: sum(1 for x in carried if x['how'] == h) for h in ('exact', 'differences', 'left', 'empty')}
    return '%d frames: %d exact, %d with differences, %d left to paint%s; %d pixels carried, %d at the default' % (
        len(carried), c['exact'], c['differences'], c['left'], ', %d empty' % c['empty'] if c['empty'] else '',
        sum(x['carried'] for x in carried),
        sum(x['kept'] for x in carried))


# ---------------------------------------------------------------------------------------------
# The TID-format builds (Dean's 4-bit patterns, 4 sprites a frame, bottom-aligned in 32 x 32)
# ---------------------------------------------------------------------------------------------

def tid_kind(frames, raws=None):
    """sprites.read_frames / dizzy_patch.read_frames output (+ each frame's bytes) -> carry()'s input."""
    return [{'kind': {k: v for k, v in px.items() if v != 'T'}, 'raw': raws[n] if raws else None}
            for n, (h, px) in enumerate(frames)]


def tid_raws(peek, table, base, n=DP.NUM_FRAMES):
    """Each TID-format frame's bytes (height, spare, rows of 3 mask / graphics pairs), as the game holds them."""
    out = []
    for f in range(n):
        a = base + (peek(table + 2 * f) | peek(table + 2 * f + 1) << 8)
        out.append(bytes(peek(a + k) for k in range(2 + 6 * peek(a))))
    return out


KIND = {'W': 2, 'K': 1}       # the default build's values: what the TID verifiers read ink from (2) and black (1)


def build_patterns(frames, carried, index, quads=DP.QUADS):
    """As dizzy_patch.build_patterns, each opaque pixel its carried colour's palette index; a pattern is shared only by
    quads alike in colour and in pixel kind. -> (patterns, table, n, kinds: the same patterns in the default's values)."""
    patterns, kinds, seen, table = [], [], {}, bytearray()
    for (h, px), c in zip(frames, carried):
        top = 32 - h
        for qx, qy in quads:
            qs = [(qx + x, qy + y - top) for y in range(16) for x in range(16)]
            pix = [index[c['rgb'][q]] if q in c['rgb'] else 0 for q in qs]
            kin = [KIND.get(px.get(q), 0) if q in c['rgb'] else 0 for q in qs]
            if not any(pix):
                table += b'\x00\x00'
                continue
            key = bytes(pix) + bytes(kin)
            if key not in seen:
                seen[key] = len(patterns)
                patterns.append(bytes((pix[i] << 4) | pix[i + 1] for i in range(0, 256, 2)))
                kinds.append(bytes((kin[i] << 4) | kin[i + 1] for i in range(0, 256, 2)))
            p = seen[key]
            table += bytes([0xC0 | (p >> 1), 0x80 | ((p & 1) << 6)])
    if len(patterns) > 128:
        raise ValueError('%d patterns needed, only 128 fit' % len(patterns))
    return b''.join(patterns), bytes(table), len(patterns), b''.join(kinds)


def kinds(patch, pats):
    """The pattern bank a TID-format verifier reads ink (2) and black (1) from: the build's own for the default; for
    Enhanced, each opaque pixel's kind in its frame, and 9 (never right) where the build shows a pixel the frame does
    not have, so a broken bank still fails the replay."""
    c = getattr(patch, 'colours', None)
    if not c:
        return pats
    kb = c['kind_pats']
    out = bytearray(len(pats))
    for i, b in enumerate(pats):
        k = kb[i] if i < len(kb) else 0
        out[i] = (((k >> 4) or 9) << 4 if b >> 4 else 0) | (((k & 15) or 9) if b & 15 else 0)
    return bytes(out)


def palette_code(org, call, pal, first=0):
    """Stub code at org: CALL the build's own set-up, then 16 sprite palette entries from index first (9-bit, NEXTREG
    0x44 pairs, first sprite palette), NEXTREG 0x43 back to 0, RET; the 32 palette bytes follow."""
    tbl = org + 28
    c = (bytes([0xCD, call & 0xFF, call >> 8]) + bytes.fromhex('ED914320ED9140') + bytes([first])
         + bytes([0x21, tbl & 0xFF, tbl >> 8])
         + bytes.fromhex('06207E23ED924410F9ED914300C9'))
    assert len(c) == 28
    return c + b''.join(bytes([(r << 5) | (g << 2) | (b >> 1), b & 1]) for r, g, b in pal)


def tid_build(frames, raws=None, base=None, quads=DP.QUADS):
    """For a TID-format build whose patterns come from frames (sprites.read_frames output): None without the colour
    source, else {'pats', 'table', 'n', 'carried', 'palette', 'index', 'line'} (Enhanced patterns and palette)."""
    src = source(base)
    if src is None:
        return None
    tid = tid_frames(*src)
    pal, index = palette(tid)
    carried = carry(tid_kind(frames, raws), tid)
    pats, table, n, kind_pats = build_patterns(frames, carried, index, quads)
    return {'pats': pats, 'table': table, 'n': n, 'kind_pats': kind_pats, 'carried': carried, 'palette': pal, 'index': index,
            'line': summary(carried), 'source_md5': hashlib.md5(open(src[0], 'rb').read()).hexdigest()}


def finish_setup(stub_extra, setup_call, colours, org=0xD000):
    """The build's set-up with the series' choices: index 2 bright white (white() or Enhanced) and, for Enhanced, the
    carried palette loaded after the build's own set-up. -> (stub_extra, setup_call)."""
    if white():
        stub_extra = white_setup(stub_extra)
    if colours is None:
        return stub_extra, setup_call
    at = org + len(stub_extra)
    return stub_extra + palette_code(at, setup_call, colours['palette']), at


def check(frames, colours, pats, table, quads=DP.QUADS):
    """Independent read-back: every frame's 4 sprites from the built table and pattern bytes, every pixel's palette
    colour against the carried colour, and the opaque pixels against the game's own frame. -> (frames, pixels, wrong)."""
    pal = colours['palette']
    pixels = wrong = 0
    for f, ((h, px), c) in enumerate(zip(frames, colours['carried'])):
        top = 32 - h
        got = {}
        for q, (qx, qy) in enumerate(quads):
            a3, a4 = table[8 * f + 2 * q], table[8 * f + 2 * q + 1]
            if not a3 & 0x80:
                continue
            p = ((a3 & 0x3F) << 1) | ((a4 >> 6) & 1)
            pat = pats[128 * p:128 * (p + 1)]
            for y in range(16):
                for x in range(16):
                    v = pat[8 * y + x // 2] >> (0 if x & 1 else 4) & 15
                    if v:
                        got[qx + x, qy + y - top] = pal[v]
        want = {k: v for k, v in c['rgb'].items()}
        opaque = {k for k, v in px.items() if v != 'T'}
        pixels += len(want)
        wrong += sum(1 for k in set(got) | set(want) if got.get(k) != want.get(k)) + len(set(want) ^ opaque)
    return len(frames), pixels, wrong


# ---------------------------------------------------------------------------------------------
# Dizzy 1 (engine dizzy1): its Enhanced map's Dizzy entries and sprite palette carried from Treasure Island
# ---------------------------------------------------------------------------------------------

def rgb9(c):
    return (c[0] << 6) | (c[1] << 3) | c[2]


def dizzy1_frames(peek):
    """Dizzy 1's 39 player frames: [{'kind': {(x, y): 'W' ink | 'K' enclosed paper}, 'at': {(x, y): (address, bit)}}]
    (the shifted copies 39-77 share these bytes)."""
    from . import dizzy1 as G
    out = []
    for f in range(39):
        a, wb, h = G.frame_info(peek, f, True)
        kind, at = {}, {}
        for r in range(h):
            for c in range(wb * 8):
                ga, b = a + r * wb + c // 8, c % 8
                if peek(ga) & (128 >> b):
                    kind[c, r] = 'W'
                elif G.fill_mask({}, peek, True, ga) & (128 >> b):
                    kind[c, r] = 'K'
                else:
                    continue
                at[c, r] = (ga, b)
        out.append({'kind': kind, 'at': at, 'raw': None})
    return out


def dizzy1_art(art, peek, tid):
    """The Enhanced map with Dizzy's entries and sprite palette from Treasure Island's Enhanced Dizzy; the scenery's
    entries and Layer 2 palette as they were. Black and white keep the engine's indices 8 and 15. -> (map, carried)."""
    import json
    frames = dizzy1_frames(peek)
    carried = carry(frames, tid)
    colours = sorted({rgb9(c) for f in tid for c in f['rgb'].values()} - {0, 511})
    slots = [i for i in range(1, 15) if i != 8]
    if len(colours) > len(slots):
        raise ValueError('Dizzy 1 Enhanced: %d carried colours, %d free sprite palette slots' % (len(colours), len(slots)))
    sp = [art['sprite_palette'][0]] + [0] * 15
    index = {0: 8, 511: 15}
    sp[8], sp[15] = 0, 511
    for i, v in zip(slots, colours):
        sp[i] = v
        index[v] = i
    out = json.loads(json.dumps(art))
    entries = {k: e for k, e in out['entries'].items() if k[0] != 'D'}
    for f, c in zip(frames, carried):
        for q, (ga, b) in f['at'].items():
            k = 'D%04X' % ga
            e = entries.setdefault(k, [peek(ga), 1, [0] * 8])
            v = index[rgb9(c['rgb'][q])]
            # ink: white (15) is the engine's default; enclosed paper: black (8) is
            e[2][b] = 0 if (f['kind'][q] == 'W' and v == 15) or (f['kind'][q] == 'K' and v == 8) else v
    for k, e in out['entries'].items():                # every Dizzy byte keeps an entry (scenery keys unchanged)
        if k[0] == 'D' and k not in entries:
            entries[k] = [e[0], 1, [0] * 8]
    out.update(entries=entries, sprite_palette=sp,
               credit=art['credit'] + '; Dizzy: Treasure Island Dizzy\'s Enhanced colours (Jao Paulo, Spec256)')
    return out, carried


def dizzy1_check(peek, art, carried, table, patterns):
    """Read-back of Dizzy 1's built sprites (dizzy1.dz_sprites: per frame rows + 4 x (attr 3, attr 4), quads TL, TR,
    BL, BR, top-aligned): every pixel's colour through the sprite palette against the carried colour, the opaque
    pixels against the game's ink and enclosed paper. -> (frames, pixels, wrong)."""
    from . import dizzy1 as G
    frames = dizzy1_frames(peek)
    sp = art['sprite_palette']
    pixels = wrong = 0
    for f, (fr, c) in enumerate(zip(frames, carried)):
        got = {}
        for q, (qx, qy) in enumerate(G.QUADS):
            a3, a4 = table[9 * f + 1 + 2 * q], table[9 * f + 2 + 2 * q]
            if not a3 & 0x80:
                continue
            p = ((a3 & 0x3F) << 1) | ((a4 >> 6) & 1)
            for y in range(16):
                for x in range(16):
                    v = patterns[128 * p + 8 * y + x // 2] >> (0 if x & 1 else 4) & 15
                    if v:
                        got[qx + x, qy + y] = sp[v]
        want = {k: rgb9(v) for k, v in c['rgb'].items()}
        pixels += len(want)
        wrong += sum(1 for k in set(got) | set(want) if got.get(k) != want.get(k))
    return len(frames), pixels, wrong
