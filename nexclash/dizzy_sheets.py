"""Dizzy series painting sheets and recolour (Jon Attree, 2026-11-30). GPL-3.0-or-later.

The owner (2026-11-30): "we should extract the sprite sheets for them all". Every Dizzy game's Enhanced set gets a
painting sheet pre-filled with the colours its build shows (Treasure Island Dizzy's Enhanced Dizzy, carried by
nexclash/dizzy_series.py), and `python nexclash.py recolour ENHANCED_BUILD.nex PAINTED.png` reads a painting back
(nexclash/recolour.py, docs/COLOURS.md RECOLOUR). The colours derive from Treasure Island Dizzy's colour source, a
private input, so no map is committed: each engine reads its build's map back from the build (default_map_for_nex).

  python -m nexclash.dizzy_sheets sheet ENHANCED_BUILD.nex -o PREFIX [--game RECORD]
                                        [--source X.256 --palette X.pal] [--capture CK.json]
  python -m nexclash.dizzy_sheets capture RZX... -o CK.json      (Crystal Kingdom: the other figures the walks reach)

Keys (colour map entries {key: [check, 1, 8 palette indices]}; 0 = the default, white ink or black detail):
- TID-format frames (Treasure Island, Fantasy World, Magicland, Prince of the Yolkfolk, Spellbound): F<frame>R<row>B<byte>,
  bit = pixel (0 = left), check = mask << 8 | graphics. The first four hold the same 39 frames in the same order: their
  sheets and maps are one (identity game 'dizzy_series'), so one painting recolours all four.
- Crystal Kingdom: Dizzy is composed at run time from 21 source frames: S<source>R<row>B<byte> of the source's unshifted,
  unmirrored buffer (32 x 20); its colours go to every shift and mirror the game makes of it (as dizzy_colours). The other
  figures: O<address> (graphics byte, check = the byte): on the sheet and kept in the map, not shown by this build (its
  colour lookup is Dizzy's buffer only).
- Dizzy 1: the engine's D<address> keys (nexclash/dizzy1.py), in the Enhanced sprite palette.
"""
import hashlib
import json
import os
import re

from . import enginekit, dizzy_series as DS
from . import dizzy_patch as DP

IDX = {i: i for i in range(16)}         # colours carried as palette indices: build_patterns' index is the identity
PAL_CODE = re.compile(rb'\xCD..\xED\x91\x43\x20\xED\x91\x40(.)\x21..\x06\x20\x7E\x23\xED\x92\x44\x10\xF9'
                      rb'\xED\x91\x43\x00\xC9', re.S)     # dizzy_series.palette_code
TID_KEYS = ('dizzy-tid-1: F<frame>R<row>B<byte 0-2> = a 24-pixel Dizzy frame row\'s mask / graphics pair, bit = pixel '
            '(0 = left), check = mask << 8 | graphics; value = sprite palette index, 0 = default (white ink, black detail)')
CK_KEYS = ('dizzy-ck-1: S<source>R<row>B<byte 0-3> = a Dizzy source frame\'s unshifted buffer pair; O<address> = another '
           'figure\'s graphics byte; bit = pixel (0 = left); value = sprite palette index, 0 = default')
NOTE = ('Dizzy series colour map (nexclash/dizzy_sheets.py): keys as its docstring; 8 sprite palette indices a key, 0 = '
        'the default (white ink, black detail). Derived from Treasure Island Dizzy\'s Enhanced colours: keep it private.')
HINT = ('(the build default stays the carried colours: this map derives from Treasure Island Dizzy\'s colour source, so '
        'it stays private, and the builders do not read a map yet: making a painting the build default is a separate task)')
CARRIED, SOURCE, LEFT, OTHER = ('Dizzy: carried from Treasure Island', 'Dizzy: Treasure Island\'s Enhanced colours',
                                'Dizzy: left to paint', 'Other figures: left to paint (shown white by this build)')
OBJ_SOURCE, OBJ_CARRIED, OBJ_LEFT = ('Objects: Treasure Island\'s Enhanced colours', 'Objects: carried from Treasure Island',
                                     'Objects: left to paint')


def md5(b):
    return hashlib.md5(bytes(b)).hexdigest()


def rgb333(b0, b1):
    return b0 >> 5, (b0 >> 2) & 7, ((b0 & 3) << 1) | b1


def rgb8(pal):
    return [tuple(v * 255 // 7 for v in c) for c in pal]


def defaults(pal):
    """(white index, black index): the first of each among 1-15."""
    try:
        return next(i for i in range(1, 16) if pal[i] == DS.WHITE), next(i for i in range(1, 16) if pal[i] == DS.BLACK)
    except StopIteration:
        raise ValueError('the build\'s sprite palette lacks white or black: not a Dizzy series Enhanced build') from None


def stub_palette(stub):
    """The carried palette the build's set-up loads (dizzy_series.palette_code in the stub bank): (offset of the 32
    palette bytes, first index, 16 RGB333). ValueError unless exactly one."""
    hits = list(PAL_CODE.finditer(stub))
    if len(hits) != 1:
        raise ValueError('no Enhanced palette loader in the set-up (%d found): the default build? Paint the Enhanced one'
                         % len(hits))
    at = hits[0].start() + 28
    return at, hits[0].group(1)[0], [rgb333(stub[at + 2 * i], stub[at + 2 * i + 1]) for i in range(16)]


def fingerprint(banks, holes):
    """MD5 of the banks a build's hooks live in, with the colour bytes (holes {bank: [(start, end)]}) zeroed."""
    h = hashlib.md5()
    for b in sorted(holes):
        d = bytearray(banks[b])
        for s, e in holes[b]:
            d[s:e] = bytes(e - s)
        h.update(bytes([b]) + bytes(d))
    return h.hexdigest()


def peek_of(banks):
    ram = banks[5] + banks[2] + banks[0]
    return lambda a: ram[a - 0x4000] if 0x4000 <= a < 0x10000 else 0


# ---------------------------------------------------------------------------------------------
# TID-format Dizzy frames (24 pixels, rows of 3 mask / graphics pairs, bottom-aligned in 4 sprites)
# ---------------------------------------------------------------------------------------------

def tid_frames(peek, fmt, table, base, n):
    """-> (frames [(h, {(x, y): 'W' | 'K' | 'T'})] as sprites.read_frames / dizzy5.read_frames, rows [[(mask, graphics)
    x 3] per row] per frame, raws [frame bytes])."""
    frames, rows, raws = [], [], []
    for f in range(n):
        if fmt == 'tid':
            a = base + (peek(table + 2 * f) | peek(table + 2 * f + 1) << 8)
            h, at = peek(a), a + 2
            raw = bytes(peek(a + k) for k in range(2 + 6 * h))
        else:                                       # 'd5': (height, pointer) entries, rows from the pointer
            h, at = peek(table + 3 * f), peek(table + 3 * f + 1) | peek(table + 3 * f + 2) << 8
            raw = bytes([h]) + bytes(peek(at + k) for k in range(6 * h))
        if not 1 <= h <= 32:
            raise ValueError('frame %d has height %d: not the expected game data' % (f, h))
        px, rr = {}, []
        for r in range(h):
            pairs = [(peek(at + 6 * r + 2 * bx), peek(at + 6 * r + 2 * bx + 1)) for bx in range(3)]
            rr.append(pairs)
            for bx, (mk, g) in enumerate(pairs):
                for b in range(8):
                    if fmt == 'tid' and mk & g & (128 >> b):
                        raise ValueError('frame %d uses inverted pixels' % f)
                    px[bx * 8 + b, r] = 'W' if g & (128 >> b) else ('T' if mk & (128 >> b) else 'K')
        frames.append((h, px))
        rows.append(rr)
        raws.append(raw)
    return frames, rows, raws


def tkey(f, r, bx):
    return 'F%02dR%02dB%d' % (f, r, bx)


def tid_identity(raws, game, objects=False):
    """game: 'dizzy_series' for the four games with Treasure Island's 39 frames (one map for all), else the record.
    objects: the build colours its object images too (tid_layer2 / Treasure Island's Layer 2): their keys as well."""
    from .tid_layer2 import OBJ_KEYS
    return {'schema': 1, 'game': game, 'engine': 'dizzy_sheets', 'keys': TID_KEYS + ('; ' + OBJ_KEYS if objects else ''),
            'inputs': md5(b''.join(raws)), 'geometry': None}


def decode4(table, pats, f, h, quads=DP.QUADS, stride=8, head=0, top=None):
    """Frame f's 4 sprites from a pattern table (per frame [head bytes] + 4 x (attr 3, attr 4)), quads in table order,
    bottom-aligned in 32 rows unless top is given -> {(x, y): index}."""
    got = {}
    top = 32 - h if top is None else top
    for q, (qx, qy) in enumerate(quads):
        a3, a4 = table[stride * f + head + 2 * q], table[stride * f + head + 2 * q + 1]
        if not a3 & 0x80:
            continue
        p = ((a3 & 0x3F) << 1) | ((a4 >> 6) & 1)
        for y in range(16):
            for x in range(16):
                v = pats[128 * p + 8 * y + x // 2] >> (0 if x & 1 else 4) & 15
                if v:
                    got[qx + x, qy + y - top] = v
    return got


def tid_map(frames, rows, pix, pal):
    """Each frame's pixel indices -> the colour map (entries only where a pixel is not its default)."""
    W, K = defaults(pal)
    cmap = {}
    for f, ((h, px), p) in enumerate(zip(frames, pix)):
        for (x, y), k in px.items():
            if k == 'T':
                continue
            v = p[x, y]
            if v != (W if k == 'W' else K):
                mk, g = rows[f][y][x // 8]
                cmap.setdefault(tkey(f, y, x // 8), [mk << 8 | g, 1, [0] * 8])[2][x % 8] = v
    return cmap


def tid_pixels(frames, rows, cmap, pal):
    """The colour map -> each frame's {(x, y): palette index} for every opaque pixel. Refuses a key this build lacks, a
    check that differs (a map of other frames), paint on a see-through pixel, an index outside 1-15."""
    W, K = defaults(pal)
    m = re.compile(r'F(\d\d)R(\d\d)B(\d)$')
    for k, e in cmap.items():
        g = m.match(k)
        f, r, bx = (int(x) for x in g.groups()) if g else (99, 0, 0)
        if f >= len(frames) or r >= frames[f][0] or bx > 2:
            raise ValueError('colour map key %s is not a pixel of this game\'s Dizzy frames' % k)
        mk, gb = rows[f][r][bx]
        if e[0] != mk << 8 | gb:
            raise ValueError('colour map key %s: check %s, the build holds %04X (a map of other frames)' % (k, e[0], mk << 8 | gb))
        if len(e) > 3 and e[3]:
            raise ValueError('colour map key %s paints pixels see-through: this engine draws every opaque pixel' % k)
        for b, v in enumerate(e[2]):
            if v and frames[f][1][bx * 8 + b, r] == 'T':
                raise ValueError('colour map key %s bit %d paints a see-through pixel' % (k, b))
            if not 0 <= v <= 15:
                raise ValueError('colour map key %s: index %d' % (k, v))
    out = []
    for f, (h, px) in enumerate(frames):
        p = {}
        for (x, y), k in px.items():
            if k == 'T':
                continue
            e = cmap.get(tkey(f, y, x // 8))
            p[x, y] = (e[2][x % 8] if e else 0) or (W if k == 'W' else K)
        out.append(p)
    return out


def enc_series(frames, pix):
    """dizzy_series.build_patterns (a pattern shared by quads alike in colour and pixel kind)."""
    pats, table, n, _ = DS.build_patterns(frames, [{'rgb': p} for p in pix], IDX)
    return pats, table, n


def enc_tid128(frames, pix):
    """tid128_colour.sprite_patterns (a pattern shared by quads alike in colour)."""
    patterns, lookup, table = [], {}, bytearray()
    for (h, px), p in zip(frames, pix):
        for qx, qy in DP.QUADS:
            q = [p.get((qx + x, qy + y - (32 - h)), 0) for y in range(16) for x in range(16)]
            if not any(q):
                table += b'\0\0'
                continue
            key = bytes(q)
            if key not in lookup:
                lookup[key] = len(patterns)
                patterns.append(bytes((q[i] << 4) | q[i + 1] for i in range(0, 256, 2)))
            n = lookup[key]
            table += bytes([0xC0 | (n >> 1), 0x80 | ((n & 1) << 6)])
    if len(patterns) > 128:
        raise ValueError('%d patterns needed, only 128 fit' % len(patterns))
    return b''.join(patterns), bytes(table), len(patterns)


class Tid:
    """A TID-format Enhanced build (spec: an engine's TID_SPEC) read from its .nex."""

    def __init__(self, nex, spec):
        from .recolour import banks
        self.spec, self.nex = spec, nex
        self.banks = b = banks(nex)
        need = {5, 2, 0, 10, spec['pats'], spec['table'][0]} | set(spec['fixed'][1])
        if not need <= set(b):
            raise ValueError('not a %s Enhanced build (banks %s missing): the default build? Paint the Enhanced one'
                             % (spec['title'], sorted(need - set(b))))
        self.peek = peek_of(b)
        self.frames, self.rows, self.raws = tid_frames(self.peek, *spec['frames'])
        if md5(b''.join(self.raws)) != spec['inputs']:
            raise ValueError('Dizzy\'s frames differ from %s\'s (another game or version)' % spec['title'])
        tb, to = spec['table']
        self.tlen = 8 * len(self.frames)
        holes = {k: list(v) for k, v in spec['fixed'][1].items()}
        holes.setdefault(tb, []).append((to, to + self.tlen))
        if fingerprint(b, holes) != spec['fixed'][0]:
            raise ValueError('hook code differs from %s\'s Enhanced build (another version: rebuild, or the default build: '
                             'paint the Enhanced one)' % spec['title'])
        if spec['palette']:
            pb, po = spec['palette']
            self.pal = [rgb333(b[pb][po + 2 * i], b[pb][po + 2 * i + 1]) for i in range(16)]
        else:
            self.pal = stub_palette(b[10][0x1000:0x2000])[2]
        defaults(self.pal)

    def pixels(self):
        """The build's own colours: each frame's {(x, y): index}; refuses a build that does not draw every opaque pixel."""
        tb, to = self.spec['table']
        table, pats = self.banks[tb][to:to + self.tlen], self.banks[self.spec['pats']]
        out = []
        for f, (h, px) in enumerate(self.frames):
            got = decode4(table, pats, f, h)
            want = {q for q, k in px.items() if k != 'T'}
            if set(got) != want:
                raise ValueError('frame %d: the build\'s sprites are not the frame\'s opaque pixels' % f)
            out.append(got)
        return out

    def build_map(self):
        return tid_map(self.frames, self.rows, self.pixels(), self.pal)

    def recolour(self, cmap):
        from .recolour import splice
        pix = tid_pixels(self.frames, self.rows, cmap, self.pal)
        pats, table, n = (enc_tid128 if self.spec['encoder'] == 'tid128' else enc_series)(self.frames, pix)
        most = self.spec.get('most', 128)
        if n > most:
            raise ValueError('%d patterns needed, only %d fit (the build\'s own hook keeps the rest)' % (n, most))
        tb, to = self.spec['table']
        cb, co = self.spec['count']
        new = {self.spec['pats']: pats + bytes(16384 - len(pats))}
        t = bytearray(new.get(tb, self.banks[tb]))
        t[to:to + len(table)] = table
        new[tb] = bytes(t)
        c = bytearray(new.get(cb, self.banks[cb]))
        c[co] = max(0, len(pats) - 8192 + 255) // 256          # the set-up's second upload, 256-byte blocks
        new[cb] = bytes(c)
        out, changed = splice(self.nex, new)
        return out, {'banks changed': changed, 'patterns': n, 'map entries': len(cmap)}

    def identity(self):
        return tid_identity(self.raws, self.spec['identity'])

    def check_sheet(self, layout):
        check_palette(layout, self.pal)


def check_palette(layout, pal):
    if [tuple(c) for c in layout.get('palette', [])] != rgb8(pal):
        raise ValueError('this sheet was drawn with another sprite palette than the build\'s: paint the sheet made '
                         'from this build')


# ---------------------------------------------------------------------------------------------
# Sheets
# ---------------------------------------------------------------------------------------------

def part(pid, w, h, pixels, entries, group, mir=0):
    return dict(id=pid, size=h, w=w, h=h, x=0, y=0, mir=mir, group=group, pixels=pixels, entries=entries,
                dx=0, dy=0, dmir=mir, vmir=0)


def tid_comps(frames, rows, pal, groups, mirror):
    """One figure per frame (and its mirror image for an engine that mirrors at run time: reference sheet only)."""
    W, K = defaults(pal)
    comps = []
    for f, (h, px) in enumerate(frames):
        pixels, entries = [], {}
        for (x, y), k in sorted(px.items(), key=lambda kv: (kv[0][1], kv[0][0])):
            if k == 'T':
                continue
            key = tkey(f, y, x // 8)
            mk, g = rows[f][y][x // 8]
            entries[key] = [mk << 8 | g, 1]
            pixels.append((x, y, key, x % 8, 1 if k == 'W' else 2, W if k == 'W' else K))
        if not pixels:
            continue
        comps.append(dict(group=groups[f], count=1, parts=[part('F%02d' % f, 24, h, pixels, entries, groups[f])]))
        if mirror:
            comps.append(dict(group=groups[f], count=1, parts=[part('F%02d' % f, 24, h, pixels, entries, groups[f], 1)]))
    return comps


def write_sheets(comps, prefix, pal, cmap, identity, labels, notes, paint_clear=False, group_palettes=None):
    """PREFIX_PAINTING_SPRITES.png (each pixel once) and PREFIX_REFERENCE_ALL_SPRITES.png (every figure whole, mirrored
    too where the game mirrors), their layouts with a label per figure ('label') and the groups' meaning ('notes').
    group_palettes: {group: RGB list}, each group with its own swatches (the object images' Layer 2 palette)."""
    from . import coloursheet as cs
    out = []
    for suffix, unique in (('_PAINTING_SPRITES', True), ('_REFERENCE_ALL_SPRITES', False)):
        png = prefix + suffix + '.png'
        lay = prefix + suffix + '_layout.json'
        n = cs.write(comps, png, lay, rgb8(pal), cmap, unique=unique, paint_clear=paint_clear, identity=identity,
                     group_palettes=group_palettes, all_swatches=bool(group_palettes))
        d = json.load(open(lay))
        for c in d['composites']:
            c['label'] = labels.get(c['parts'][0]['id'], '') + (' (mirrored, as the game draws it facing the other way)'
                                                                 if c['parts'][0]['dmir'] else '')
        d['notes'] = notes
        json.dump(d, open(lay, 'w'))
        out.append((png, n))
    return out


def tid_labels(frames, pix, pal, carried=None, source=False):
    """Per frame: its group and a label. carried: dizzy_series.carry() of these frames (the colour source at hand) for
    how each was carried; else from the build's colours (a frame all at the default is left to paint)."""
    W, K = defaults(pal)
    groups, labels = [], {}
    for f, ((h, px), p) in enumerate(zip(frames, pix)):
        painted = any(v != (W if px[q] == 'W' else K) for q, v in p.items())
        c = carried[f] if carried else None
        if not p:
            groups.append(LEFT)
            continue
        if source:
            g, t = SOURCE, 'frame %d: Treasure Island Dizzy\'s Enhanced colours (Jao Paulo, Spec256)' % f
        elif c and c['how'] == 'exact':
            g, t = CARRIED, 'frame %d: carried exactly (Treasure Island frame %d, byte for byte)' % (f, c['from'][0])
        elif c and c['how'] == 'differences':
            j, mir, dx, dy = c['from']
            g, t = CARRIED, ('frame %d: carried from Treasure Island frame %d%s; %d pixels Treasure Island lacks keep '
                             'white or black' % (f, j, ' (mirrored)' if mir else '', c['kept']))
        elif c:
            g, t = LEFT, 'frame %d: left to paint (a pose Treasure Island lacks)' % f
        else:
            g, t = (CARRIED, 'frame %d: carried from Treasure Island' % f) if painted else \
                   (LEFT, 'frame %d: left to paint' % f)
        groups.append(g)
        labels['F%02d' % f] = t
    return groups, labels


NOTES = {
    OBJ_SOURCE: 'Treasure Island Dizzy\'s object images in its own Enhanced colours (Jao Paulo\'s Spec256 conversion): the '
                'source the other games carry. White = the game\'s own colour (the build shows the Spectrum screen there).',
    OBJ_CARRIED: 'Object images whose colours are carried by bitmap from Treasure Island\'s (nexclash/tid_layer2.py). White '
                 'ink and black paper = the game\'s own colours there (see-through to the Spectrum screen).',
    OBJ_LEFT: 'Object images nobody has painted: the build shows them in the game\'s own colours (shown here as white '
              'ink on black). Paint them to colour them.',
    SOURCE: 'Treasure Island Dizzy\'s own Enhanced Dizzy (Jao Paulo\'s Spec256 colours): the source the other games carry.',
    CARRIED: 'Treasure Island Dizzy\'s Enhanced colours, carried by bitmap (nexclash/dizzy_series.py).',
    LEFT: 'Nobody has painted these: the build shows them white with black detail.',
    OTHER: 'Crystal Kingdom draws these as white sprites; this build colours Dizzy only. Paint is kept in the colours file '
           'for the engine change that shows it.',
}


def source_frames(source=None, palette=None):
    """Treasure Island's Enhanced Dizzy from its colour source (the build's private input), or None."""
    src = (source, palette or os.path.splitext(source)[0] + '.pal') if source else DS.source()
    return DS.tid_frames(*src) if src else None


def tid_sheet(nex, spec, prefix, tid=None, objects=None, source=None):
    """objects: the build's tid_layer2.Objects (its object images on the sheet too); source: (.256, .pal) to label how
    each object image was carried."""
    t = Tid(nex, spec)
    pix = t.pixels()
    carried = DS.carry(DS.tid_kind(t.frames, t.raws if spec['frames'][0] == 'tid' else None), tid) if tid else None
    groups, labels = tid_labels(t.frames, pix, t.pal, carried, source=spec.get('source', False))
    comps = tid_comps(t.frames, t.rows, t.pal, groups, spec.get('mirror', False))
    order = [SOURCE, CARRIED, LEFT, OBJ_SOURCE, OBJ_CARRIED, OBJ_LEFT]
    cmap, gp = t.build_map(), None
    if objects is not None:
        oc, ol, opal = obj_comps(objects, source, spec.get('source', False))
        comps += oc
        labels.update(ol)
        cmap.update(objects.build_map())
        gp = {g: rgb8(t.pal) for g in (SOURCE, CARRIED, LEFT)}
        gp.update({g: rgb8(opal) for g in (OBJ_SOURCE, OBJ_CARRIED, OBJ_LEFT)})
    comps.sort(key=lambda c: order.index(c['group']))           # stable: frame order within a group
    notes = {c['group']: NOTES[c['group']] for c in comps}
    ident = t.identity()
    if objects is not None:
        ident = tid_identity(t.raws, spec['identity'], objects=True)
    return write_sheets(comps, prefix, t.pal, cmap, ident, labels, notes, group_palettes=gp)


def obj_comps(objects, source=None, own=False):
    """The object images as sheet figures: (composites, labels, the common Layer 2 palette as RGB333). Groups: own =
    Treasure Island's source; else carried (any colour in the build) or left to paint, Yolkfolk first."""
    from . import tid_layer2 as TL
    opal = TL.common_palette(objects)
    white = next(i for i in range(1, 255) if opal[i] == DS.WHITE)
    how = {}
    if source and not own:
        how = TL.carry(objects.imgs, TL.tid_images(*source))
    have = objects.build_map()
    folk = set(TL.GAMES.get(objects.game, {}).get('yolkfolk', ()))
    comps, labels = [], {}
    for n, iid, pixels, entries, w, h in TL.sheet_parts(objects, white):
        painted = any(k in have for k in entries)
        what = 'image %d%s' % (n, ' (Yolkfolk)' if n in folk else '')
        if own:
            g, t = OBJ_SOURCE, what + ': Treasure Island\'s Enhanced colours'
        elif painted:
            c = how.get(n)
            t = what + (': carried from Treasure Island image %d (%s)' % (c['from'][0], {'exact': 'byte for byte', 'shift':
                        'the same picture, shifted', 'mirror': 'the same picture, mirrored', 'near': 'a few pixels '
                        'apart'}[c['how']]) if c and c.get('from') else ': carried from Treasure Island')
            g = OBJ_CARRIED
        else:
            g, t = OBJ_LEFT, what + ': left to paint'
        pid = 'O%03d' % n
        comps.append(dict(group=g, count=1, parts=[part(pid, w, h, pixels, entries, g)], folk=n in folk))
        labels[pid] = t
    comps.sort(key=lambda c: not c.pop('folk'))
    return comps, labels, opal


OBJ_GAMES = {'treasure_island_dizzy': 'tid', 'fantasy_world_dizzy': 'fwd', 'magicland_dizzy': 'ml', 'dizzy6': 'yolk'}
GAME_TITLES = {'tid': 'Treasure Island', 'fwd': 'Fantasy World', 'ml': 'Magicland', 'yolk': 'Prince of the Yolkfolk'}


def series_sheet(builds, prefix):
    """The series sheet: Dizzy's 39 frames (Treasure Island's build, one picture for the four games) and every object
    image two or more of the four games hold byte for byte (one key for all of them: painted once, read into each).
    builds: {'tid': nex, 'fwd': nex, 'ml': nex, 'yolk': nex} (the Enhanced builds with object colours)."""
    from . import tid_layer2 as TL
    from .tid128_colour import TID_SPEC
    t = Tid(builds['tid'], TID_SPEC)
    pix = t.pixels()
    groups, labels = tid_labels(t.frames, pix, t.pal, None, source=True)
    comps = tid_comps(t.frames, t.rows, t.pal, groups, False)
    cmap = t.build_map()
    objs = {g: TL.Objects(builds[g], g) for g in ('tid', 'fwd', 'ml', 'yolk')}
    where = {}
    for g, o in objs.items():
        for n, iid in TL.idents(o.imgs).items():
            where.setdefault(iid, []).append((g, n))
    opal = TL.common_palette(objs['tid'])
    white = next(i for i in range(1, 255) if opal[i] == DS.WHITE)
    maps = {g: o.build_map() for g, o in objs.items()}
    done = set()
    for g, o in objs.items():
        for n, iid, pixels, entries, w, h in TL.sheet_parts(o, white):
            if len(where[iid]) < 2 or iid in done:
                continue
            done.add(iid)
            painted = any(k in maps[g] for k in entries)
            cmap.update({k: maps[g][k] for k in entries if k in maps[g]})
            grp = OBJ_CARRIED if painted else OBJ_LEFT
            pid = 'O%s' % iid
            comps.append(dict(group=grp, count=1, parts=[part(pid, w, h, pixels, entries, grp)]))
            labels[pid] = '%s: %s' % (', '.join('%s image %d' % (GAME_TITLES[x], m) for x, m in where[iid]),
                                      'coloured' if painted else 'left to paint')
    order = [SOURCE, CARRIED, LEFT, OBJ_SOURCE, OBJ_CARRIED, OBJ_LEFT]
    comps.sort(key=lambda c: order.index(c['group']))
    notes = {c['group']: NOTES[c['group']] for c in comps}
    notes[OBJ_CARRIED] = ('Object images two or more of the four games hold byte for byte, coloured (Treasure Island\'s own, '
                          'or carried from it): one key for all of them. White ink and black paper = the game\'s own colour.')
    notes[OBJ_LEFT] = ('Object images two or more of the four games hold byte for byte, not painted yet: paint once here, '
                       'read into each game. Images only one game has are on that game\'s own sheet.')
    gp = {g: rgb8(t.pal) for g in (SOURCE, CARRIED, LEFT)}
    gp.update({g: rgb8(opal) for g in (OBJ_SOURCE, OBJ_CARRIED, OBJ_LEFT)})
    return write_sheets(comps, prefix, t.pal, cmap, tid_identity(t.raws, 'dizzy_series', objects=True), labels, notes,
                        group_palettes=gp)


def l2_spec_map(nex, spec, game):
    """A build with object colours: Dizzy's map and the objects' map, one dict."""
    from . import tid_layer2 as TL
    m = Tid(nex, spec).build_map()
    m.update(TL.Objects(nex, game).build_map())
    return m


def l2_recolour(nex, spec, game, cmap):
    """Dizzy's keys through Tid, the object keys into the object colour banks."""
    from . import tid_layer2 as TL
    from .recolour import splice
    dizzy = {k: v for k, v in cmap.items() if not TL.OBJ_KEY.match(k)}
    out, info = Tid(nex, spec).recolour(dizzy)
    new = TL.Objects(out, game).recolour({k: v for k, v in cmap.items() if TL.OBJ_KEY.match(k)})
    out, changed = splice(out, new)
    info['banks changed'] = sorted(set(info['banks changed']) | set(changed))
    info['object map entries'] = sum(1 for k in cmap if TL.OBJ_KEY.match(k))
    return out, info


# ---------------------------------------------------------------------------------------------
# Crystal Kingdom: Dizzy's composed buffers (CTAB + blocks) and the other figures
# ---------------------------------------------------------------------------------------------

def ck_identity(mem):
    """Crystal Kingdom's Dizzy keys follow his source frames, his tables and the game's composer: their MD5."""
    from . import crystal_kingdom_dizzy_sprites as CK
    data = b''.join(mem[s:s + 60] for s in CK.dizzy_sources(mem)) + b''.join(mem[t:t + 16] for t in CK.DIZZY_TABLES) + \
        bytes(mem[CK.COMPOSE:0xF40B])
    return {'schema': 1, 'game': 'crystal_kingdom_dizzy', 'engine': 'dizzy_sheets', 'keys': CK_KEYS, 'inputs': md5(data),
            'geometry': None}


CK_CTAB = 0x1400                        # the cache page's colour table (crystal_kingdom_dizzy_sprites.CTAB)


class Ck:
    def __init__(self, nex, spec):
        from .recolour import banks
        from . import crystal_kingdom_dizzy_sprites as CK
        self.CK, self.spec, self.nex = CK, spec, nex
        self.banks = b = banks(nex)
        if not {5, 2, 0, 10, 12, 13} <= set(b):
            raise ValueError('not a Crystal Kingdom Dizzy sprite build: banks missing')
        self.peek = peek_of(b)
        self.mem = bytes(16384) + b[5] + b[2] + b[0]
        if self.identity()['inputs'] != spec['inputs']:
            raise ValueError('Dizzy\'s source frames or composer differ from Crystal Kingdom Dizzy\'s')
        if fingerprint(b, {12: [], 13: [(CK_CTAB, 0x2000)]}) != spec['fixed']:
            raise ValueError('hook code differs from Crystal Kingdom Dizzy\'s Enhanced build (another version, or the '
                             'default build: paint the Enhanced one)')
        at, first, self.pal = stub_palette(b[10][0x1000:0x2000])
        if first != CK.COLOFS:
            raise ValueError('the carried palette is not at Dizzy\'s offset 14')
        defaults(self.pal)
        self.sources = [s for s in CK.dizzy_sources(self.mem) if s not in spec['not_figures']]
        self.base = {s: CK.compose(self.mem, s, 0, False) for s in self.sources}

    def identity(self):
        return ck_identity(self.mem)

    def kind(self, s):
        return self.CK.dizzy_kind(self.base[s], False)

    def blocks(self):
        """{(mirror, sum, xor): block index} from the build's CTAB."""
        ct = self.banks[13][self.CK.CTAB:0x2000]
        out = {}
        for i in range(0, len(ct) - 3, 4):
            if ct[i] == 0xFF:
                break
            out[ct[i], ct[i + 1], ct[i + 2]] = ct[i + 3] - 1
        return out

    def block(self, n):
        pg = self.CK.COLPG + n // 16
        bank = self.banks.get(pg // 2)
        if bank is None:
            raise ValueError('colour block %d is beyond the build\'s banks' % n)
        data = bank[(pg & 1) * 8192:(pg & 1) * 8192 + 8192][(n % 16) * 512:(n % 16) * 512 + 512]
        got = {}
        for t, (tx, ty) in enumerate(((0, 0), (1, 0), (0, 1), (1, 1))):
            for y in range(16):
                for x in range(16):
                    v = data[t * 128 + 8 * y + x // 2] >> (0 if x & 1 else 4) & 15
                    if v:
                        got[16 * tx + x, 16 * ty + y] = v
        return got

    def pixels(self):
        """Each source's colours as the build shows its unshifted buffer: {source: {(x, y): index}} (None: not in the
        table, white)."""
        bl = self.blocks()
        out = {}
        for s in self.sources:
            d, e = self.CK.dsum(self.base[s])
            n = bl.get((0, d, e))
            if n is None:
                out[s] = None
                continue
            got, want = self.block(n), set(self.kind(s))
            if set(got) != want:
                raise ValueError('source %04X: the build\'s block is not the buffer\'s opaque pixels' % s)
            out[s] = got
        return out

    def build_map(self):
        W, K = defaults(self.pal)
        cmap = {}
        for s, p in self.pixels().items():
            if p is None:
                continue
            buf, kind = self.base[s], self.kind(s)
            for (x, y), k in kind.items():
                if p[x, y] != (W if k == 'W' else K):
                    c = x // 8
                    cmap.setdefault('S%04XR%02dB%d' % (s, y, c), [buf[y * 8 + 2 * c] << 8 | buf[y * 8 + 2 * c + 1], 1,
                                                               [0] * 8])[2][x % 8] = p[x, y]
        return cmap

    def source_pixels(self, cmap):
        """The colour map -> ({source: {(x, y): index} for every source painted or carried}, other-figure keys)."""
        W, K = defaults(self.pal)
        m = re.compile(r'S([0-9A-F]{4})R(\d\d)B(\d)$')
        other = 0
        for k, e in cmap.items():
            if k[0] == 'O' and re.match(r'O[0-9A-F]{4}$', k):
                if e[0] != self.peek(int(k[1:], 16)):
                    raise ValueError('colour map key %s: check %s, the build holds %02X' % (k, e[0], self.peek(int(k[1:], 16))))
                other += sum(1 for v in e[2] if v)
                continue
            g = m.match(k)
            s = int(g.group(1), 16) if g else None
            if s not in self.base or int(g.group(2)) >= 20 or int(g.group(3)) > 3:
                raise ValueError('colour map key %s is not a pixel of Crystal Kingdom\'s Dizzy' % k)
            r, c = int(g.group(2)), int(g.group(3))
            buf = self.base[s]
            if e[0] != buf[r * 8 + 2 * c] << 8 | buf[r * 8 + 2 * c + 1]:
                raise ValueError('colour map key %s: check %s differs from the build\'s buffer' % (k, e[0]))
            if len(e) > 3 and e[3]:
                raise ValueError('colour map key %s paints pixels see-through: not in this engine' % k)
            kind = self.kind(s)
            for b, v in enumerate(e[2]):
                if v and (c * 8 + b, r) not in kind:
                    raise ValueError('colour map key %s bit %d paints a see-through pixel' % (k, b))
        out = {}
        for s in self.sources:
            p = {}
            for (x, y), k in self.kind(s).items():
                e = cmap.get('S%04XR%02dB%d' % (s, y, x // 8))
                p[x, y] = (e[2][x % 8] if e else 0) or (W if k == 'W' else K)
            if any(v != (W if self.kind(s)[q] == 'W' else K) for q, v in p.items()):
                out[s] = p
        return out, other

    def recolour(self, cmap):
        """As dizzy_colours / colour_tables: every buffer of each coloured source (4 shifts, both ways), its pixels the
        source's where the kinds agree, else the default; a source all at the default stays out (white)."""
        from .recolour import splice
        CK = self.CK
        W, K = defaults(self.pal)
        src, other = self.source_pixels(cmap)
        configs = {}
        for s in self.sources:
            if s not in src:
                continue
            base = self.kind(s)
            for shift in (0, 2, 4, 6):
                for mir in (False, True):
                    buf = CK.compose(self.mem, s, shift, mir)
                    rgb = {}
                    for (x, y), v in CK.dizzy_kind(buf, mir).items():
                        q = ((31 - x) if mir else x) - shift, y
                        rgb[x, y] = src[s][q] if base.get(q) == v else (W if v == 'W' else K)
                    configs[(buf, mir)] = rgb
        ctab, pages, _ = CK.colour_tables({'configs': configs, 'index': IDX})
        cp = bytearray(self.banks[13])
        cp[CK.CTAB:0x2000] = (ctab + bytes(0x2000 - CK.CTAB))[:0x2000 - CK.CTAB]
        new = {13: bytes(cp)}
        for bk in sorted(set(self.spec['block_banks']) | {pg // 2 for pg in pages}):   # unused pages zero
            new[bk] = pages.get(2 * bk, bytes(8192)) + pages.get(2 * bk + 1, bytes(8192))
        nex, added = add_banks(self.nex, {b: d for b, d in new.items() if b not in self.banks})
        out, changed = splice(nex, {b: d for b, d in new.items() if b in self.banks})
        info = {'banks changed': changed, 'buffers coloured': len(configs), 'sources coloured': len(src),
                'map entries': len(cmap)}
        if added:
            info['banks added'] = added
        if other:
            info['other figures\' pixels kept in the map, not shown (this build colours Dizzy only)'] = other
        return out, info

    def check_sheet(self, layout):
        check_palette(layout, self.pal)


def add_banks(nex, new):
    """A .nex with 16K banks added (header flags, count, file order of z80tonex.write_nex). -> (bytes, sorted banks)."""
    if not new:
        return nex, []
    from . import z80tonex as zt
    from .recolour import banks, nex_offsets
    nex_offsets(nex)
    have = banks(nex)
    head = bytearray(nex[:512])
    for b in new:
        head[18 + b] = 1
    head[9] = sum(1 for b in range(112) if head[18 + b])
    from .nextboot import nex_screen_size
    body = b''.join(have[b] if b in have else new[b] for b in zt.BANK_FILE_ORDER if head[18 + b])
    return bytes(head) + bytes(nex[512:512 + nex_screen_size(nex[10])]) + body, sorted(new)


def ck_comps(c, figures=()):
    W, K = defaults(c.pal)
    px_build = c.pixels()
    comps, labels, groups = [], {}, set()
    for n, s in enumerate(c.sources):
        kind, buf = c.kind(s), c.base[s]
        if not kind:
            continue
        g = CARRIED if px_build[s] is not None else LEFT
        groups.add(g)
        pixels, entries = [], {}
        for (x, y), k in sorted(kind.items(), key=lambda kv: (kv[0][1], kv[0][0])):
            key = 'S%04XR%02dB%d' % (s, y, x // 8)
            entries[key] = [buf[y * 8 + 2 * (x // 8)] << 8 | buf[y * 8 + 2 * (x // 8) + 1], 1]
            pixels.append((x, y, key, x % 8, 1 if k == 'W' else 2, W if k == 'W' else K))
        pid = 'S%04X' % s
        labels[pid] = 'source frame %d (%04X): %s' % (n, s, 'carried from Treasure Island' if g == CARRIED else
                                                      'left to paint (a pose Treasure Island lacks)')
        for mir in (0, 1):
            comps.append(dict(group=g, count=1, parts=[part(pid, 32, 20, pixels, entries, g, mir)]))
    for fig in figures:
        pixels, entries = [], {}
        w, rows, zig, hl = fig['w'], fig['rows'], fig['zig'], fig['hl']
        for r in range(rows):
            for col in range(w):
                k = 2 * (r * w + col)
                g = c.peek(hl + k + 1)
                cx = w - 1 - col if zig and r & 1 else col
                key = 'O%04X' % (hl + k + 1)
                for b in range(8):
                    if g & (128 >> b):
                        entries[key] = [g, 1]
                        pixels.append((cx * 8 + b, r, key, b, 1, W))
        if not pixels:
            continue
        groups.add(OTHER)
        pid = 'O%04X' % hl
        labels[pid] = 'figure at %04X, %d x %d, drawn %d times in the walks%s' % (
            hl, 8 * w, rows, fig['n'], ' (also mirrored)' if True in fig['mir'] else '')
        for mir in sorted({int(m) for m in fig['mir']}):
            comps.append(dict(group=OTHER, count=1, parts=[part(pid, 8 * w, rows, pixels, entries, OTHER, mir)]))
    order = [CARRIED, LEFT, OTHER]
    comps.sort(key=lambda x: order.index(x['group']))
    return comps, labels, {g: NOTES[g] for g in groups}


def ck_sheet(nex, spec, prefix, figures=()):
    c = Ck(nex, spec)
    cmap = c.build_map()
    figs = []
    for f in figures:                                   # the capture's bytes must be the build's
        if all(c.peek(f['hl'] + k) == v for k, v in enumerate(bytes.fromhex(f['data']))):
            figs.append(f)
    comps, labels, notes = ck_comps(c, figs)
    return write_sheets(comps, prefix, c.pal, cmap, c.identity(), labels, notes)


def ck_capture(rzxs):
    """Every masked object draw in the recordings except Dizzy's buffer: [{'hl', 'w', 'rows', 'zig', 'mir', 'n',
    'data'}] by data address (the walks reach only some figures: the sheet covers what they reach)."""
    from . import crystal_kingdom_dizzy_sprites as CK
    from .simrun import play_rzx
    seen = {}

    class H:
        R = mem = None

        def on_sim(h, sim):
            h.R, h.mem = sim.registers, sim.memory

        def before(h, pc):
            if pc != 0xF508:
                return
            R, m = h.R, h.mem
            rt = m[CK.RTPTR] | m[CK.RTPTR + 1] << 8
            hl = R[6] << 8 | R[7]
            if rt not in CK.ROUTINES or hl == CK.DIZZY_BUF:
                return
            w, mir, zig = CK.ROUTINES[rt]
            rows = 2 * R[11]
            data = bytes(m[(hl + k) & 0xFFFF] for k in range(2 * w * rows))
            e = seen.setdefault((hl, w, rows, data), {'hl': hl, 'w': w, 'rows': rows, 'zig': zig, 'mir': [], 'n': 0,
                                                       'data': data.hex()})
            e['n'] += 1
            if mir not in e['mir']:
                e['mir'].append(mir)
    for r in rzxs:
        play_rzx(r, H())
    return sorted(seen.values(), key=lambda e: e['hl'])


# ---------------------------------------------------------------------------------------------
# Dizzy 1: the Enhanced build's Dizzy (hardware sprites 0-3; nexclash/dizzy1.py dz_sprites, D keys)
# ---------------------------------------------------------------------------------------------

def d1_profile():
    return enginekit.load_profile('dizzy1_enhanced')


def d1_is_enhanced(nex):
    """True for a Dizzy 1 Enhanced build (the Enhanced hook code in bank 12)."""
    from .recolour import banks
    from . import dizzy1 as G
    b = banks(nex)
    if 12 not in b:
        return False
    h = d1_profile()['hooks']
    code = bytes.fromhex(h['rom'])
    t = int(h['syms']['dztab'], 16) - G.ROM_ORG
    at = G.ROM_ORG - 0x2000
    return b[12][at:at + t] == code[:t] and b[12][at + t + 39 * 9:at + len(code)] == code[t + 39 * 9:]


class D1:
    def __init__(self, nex):
        from .recolour import banks
        from . import dizzy1 as G
        self.G, self.nex = G, nex
        self.banks = b = banks(nex)
        if not d1_is_enhanced(nex) or not {5, 2, 0, 10, 12, G.SPB} <= set(b):
            raise ValueError('not a Dizzy 1 Enhanced build')
        self.peek = peek_of(b)
        prof = G.load_profile()
        got = G.colour_inputs_md5(self.peek)
        if [prof['colour_inputs'].get('md5'), prof['colour_inputs'].get('bytes')] != list(got):
            raise ValueError('game graphics differ from the expected snapshot')
        h = d1_profile()['hooks']
        self.tab = int(h['syms']['dztab'], 16) - 0x2000
        at = 0x1000 + len(bytes.fromhex(h['setup'])) + 512
        sp = [b[10][at + 2 * i] << 1 | b[10][at + 2 * i + 1] for i in range(16)]
        self.sprite_palette = sp
        self.pal = [(v >> 6, (v >> 3) & 7, v & 7) for v in sp]
        if sp[8] != 0 or sp[15] != 511:
            raise ValueError('Dizzy 1 Enhanced: sprite palette black / white not at 8 / 15')

    def frames(self):
        G = self.G
        G.INTERIOR.clear()
        G.DZ_KEYS.clear()
        return [G.frame_info(self.peek, f, True) for f in range(39)]

    def build_map(self):
        """D entries from the build's sprites: ink not white, enclosed paper not black, paper drawn (an outline) in their
        colour; an ink or enclosed pixel not drawn painted see-through."""
        G, peek = self.G, self.peek
        table, pats = self.banks[12][self.tab:self.tab + 39 * 9], self.banks[G.SPB]
        cmap = {}
        inter = G.interior_masks(peek)
        for f, (ds, wb, h) in enumerate(self.frames()):
            got = decode4(table, pats, f, h, G.QUADS, stride=9, head=1, top=0)
            for r in range(h):
                for c in range(wb * 8):
                    a, b = ds + r * wb + c // 8, c % 8
                    m = 0x80 >> b
                    ink, enc = peek(a) & m, inter.get(a, 0) & m
                    v = got.get((c, r), 0)
                    k = 'D%04X' % a
                    if (ink or enc) and not v:
                        e = cmap.setdefault(k, [peek(a), 1, [0] * 8, 0])
                        e[3] |= m
                    elif v and v != (G.WHITE if ink else 8 if enc else 0):
                        cmap.setdefault(k, [peek(a), 1, [0] * 8, 0])[2][b] = v
        out = {k: e if e[3] else e[:3] for k, e in cmap.items()}
        if self.recolour(out)[0] != self.nex:
            raise ValueError('Dizzy 1 Enhanced: the map read from the build does not reproduce it')
        return out

    def recolour(self, cmap):
        from .recolour import splice
        G = self.G
        self.frames()
        d = {k: e for k, e in cmap.items() if k[0] == 'D'}
        table, patterns, n = G.dz_sprites(self.peek, d)
        b12 = bytearray(self.banks[12])
        b12[self.tab:self.tab + len(table)] = table
        out, changed = splice(self.nex, {12: bytes(b12), G.SPB: patterns})
        G.INTERIOR.clear()
        G.DZ_KEYS.clear()
        return out, {'banks changed': changed, 'patterns': n, 'map entries': len(d)}

    def check_sheet(self, layout):
        check_palette(layout, self.pal)


def d1_sheet(nex, prefix, tid=None):
    from . import coloursheet as cs
    d = D1(nex)
    G = d.G
    cmap = d.build_map()
    d.frames()
    carried = DS.carry(DS.dizzy1_frames(d.peek), tid) if tid else None
    comps, labels = [], {}
    for f in range(39):
        p = G.static_part(d.peek, True, f, CARRIED)
        if not p:
            continue
        p.update(dx=0, dy=0, dmir=0)
        c = carried[f] if carried else None
        labels[str(p['id'])] = 'frame %d: %s' % (f, 'carried from Treasure Island frame %d%s; %d pixels keep white or '
                                                  'black (Dizzy 1 draws no outer outline)' % (
                                                      c['from'][0], ' (mirrored)' if c['from'][1] else '', c['kept'])
                                                  if c and c['from'] else 'carried from Treasure Island')
        comps.append(dict(group=CARRIED, count=1, parts=[p]))
    out = []
    for suffix, unique in (('_PAINTING_SPRITES', True), ('_REFERENCE_ALL_SPRITES', False)):
        png, lay = prefix + suffix + '.png', prefix + suffix + '_layout.json'
        n = cs.write(comps, png, lay, rgb8(d.pal), cmap, unique=unique, paint_clear=True,
                     identity=G.colour_identity(d.peek))
        j = json.load(open(lay))
        for comp in j['composites']:
            comp['label'] = labels.get(comp['parts'][0]['id'], '')
        j['notes'] = {CARRIED: NOTES[CARRIED] + ' Grey inside a figure is see-through; painting a grey pixel a colour '
                      'draws it (an outline), painting a pixel grey makes it see-through.'}
        json.dump(j, open(lay, 'w'))
        out.append((png, n))
    G.INTERIOR.clear()
    G.DZ_KEYS.clear()
    return out


# ---------------------------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------------------------

def _main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(prog='python -m nexclash.dizzy_sheets', description=__doc__.split('\n\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('sheet', help='an Enhanced build -> PREFIX_PAINTING_SPRITES.png + _REFERENCE_ALL_SPRITES.png')
    p.add_argument('nex')
    p.add_argument('-o', '--output', required=True, help='prefix')
    p.add_argument('--game', help='record name (default: the engine that recognises the build)')
    p.add_argument('--source', help='Treasure Island Dizzy\'s colour-source.256 (labels how each frame was carried)')
    p.add_argument('--palette', help='its source-palette.pal')
    p.add_argument('--capture', help='Crystal Kingdom: the other figures (capture output)')
    p = sub.add_parser('series', help='the four TID-engine Enhanced builds -> the series sheet (Dizzy + shared objects)')
    p.add_argument('tid')
    p.add_argument('fwd')
    p.add_argument('ml')
    p.add_argument('yolk')
    p.add_argument('-o', '--output', required=True, help='prefix')
    p = sub.add_parser('capture', help='Crystal Kingdom recordings -> the other figures they reach (json)')
    p.add_argument('rzx', nargs='+')
    p.add_argument('-o', '--output', required=True)
    a = ap.parse_args(argv)
    if a.cmd == 'capture':
        figs = ck_capture(a.rzx)
        json.dump(figs, open(a.output, 'w'), indent=0)
        print('%d figures -> %s' % (len(figs), a.output))
        return
    if a.cmd == 'series':
        res = series_sheet({g: open(getattr(a, g), 'rb').read() for g in ('tid', 'fwd', 'ml', 'yolk')}, a.output)
        for png, n in res:
            print('%d figures -> %s' % (n, png))
        return
    from . import recolour as rc
    from . import tid_layer2 as TL
    nex = open(a.nex, 'rb').read()
    name, mod = rc.pick(nex, a.game)
    tid = source_frames(a.source, a.palette) if a.source else None
    if name == 'dizzy1':
        res = d1_sheet(nex, a.output, tid)
    elif name == 'crystal_kingdom_dizzy':
        res = ck_sheet(nex, mod.CK_SPEC, a.output, json.load(open(a.capture)) if a.capture else ())
    else:
        g, objs, spec = OBJ_GAMES.get(name), None, mod.TID_SPEC
        if g == 'tid' or (g and TL.is_l2(nex, g)):              # object images coloured too (Layer 2)
            objs = TL.Objects(nex, g)
            spec = getattr(mod, 'TID_SPEC_L2', mod.TID_SPEC)
        res = tid_sheet(nex, spec, a.output, tid, objects=objs, source=(a.source, a.palette or
                        os.path.splitext(a.source)[0] + '.pal') if a.source else None)
    for png, n in res:
        print('%d figures -> %s' % (n, png))


if __name__ == '__main__':
    _main()
