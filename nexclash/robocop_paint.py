"""RoboCop: the owner's approved painting -> the engine's colour data (games/robocop.md "Painting").

The owner's sheet has its own layout: each picture is a whole pose (one to four figure parts, or a shot) labelled
with the graphics' source addresses and object types; its layout lists every placement the game drew it with
(variants: [drawing, x, y, mirrored, object type, caller, record, level, graphic, SHA-1 prefix of the graphic's
pairs]). This module places every picture onto the game's own graphics, read from the player's game file (no
game bytes are kept here or in the colours file), and writes the colours file the build reads:

    python -m nexclash.robocop_paint import PAINTED.png --z80 GAME.z80 [--layout L.json] [--base UNTOUCHED.png]
        [--not-sprites F604,F605,F606,F607] -o docs/profiles/robocop_colours.json [--report REPORT.txt]

Rules: a picture whose placements do not reproduce its silhouette stops the import (named); paint outside a
figure's silhouette stops it; a picture the engine has no sprite for (the scenery's pickup tiles) stops it unless
named in --not-sprites (then reported). A graphics pixel shown in several pictures takes the colour that differs
from the untouched sheet (--base), else the most common one (both reported).

Colours: every (graphic, kind) image gets one 4-bit palette slice (15 colours, index 1 always black); images are
packed into the 16 slices by their colour sets. Kinds: 0-255 the game's object type (IY+10), 0xF0 RoboCop, 0xF1
level objects, 0xF2 shots. Image bytes are a colour field over the graphic's whole box (pixels the game leaves
clear take a neighbour's colour), so the shape comes from the game's own mask at run time.
"""
import collections
import hashlib
import json

import numpy as np

KPLAYER, KLEVEL, KSHOT = 0xF0, 0xF1, 0xF2
ANY = 0xFD                            # an entry for any kind not listed (the graphic's most used painting)
CALLERS = {0x891E: KPLAYER, 0x8928: KPLAYER, 0x8513: KPLAYER}
ENEMY_CALLERS = (0x876A, 0x8784)
TRANSP_RGB = (100, 100, 100)
BG_RGB = (150, 150, 175)
NSLICES = 16
CROSS_SLICE = 1


def kind_of(label):
    if label == 'RoboCop':
        return KPLAYER
    if label == 'level objects':
        return KLEVEL
    if label == 'shot':
        return KSHOT
    if label.startswith('type '):
        return int(label[5:])
    raise ValueError('unknown object type %r' % label)


def kind_name(k):
    return {KPLAYER: 'RoboCop', KLEVEL: 'level objects', KSHOT: 'shots', ANY: 'any kind'}.get(k, 'type %d' % k)


def engine_kind(ret, ty):
    """The kind the engine logs for a part drawn from caller ret with object type ty (asm log)."""
    if ret in CALLERS:
        return KPLAYER
    if ret in ENEMY_CALLERS:
        return ty
    return KLEVEL


def rgb333(c):
    return tuple(int(round(v * 7 / 255)) for v in c)


def rgb_of(c333):
    return tuple(v * 255 // 7 for v in c333)


def next9(c333):
    """RGB333 -> the Next's 9-bit palette value (R2 R1 R0 G2 G1 G0 B2 B1 B0)."""
    r, g, b = c333
    return r << 6 | g << 3 | b


def z80_image(z80):
    """The 128K snapshot's eight banks in order (bank 0 first), and its MD5."""
    from .z80tonex import Z80Snapshot
    s = Z80Snapshot(z80)
    if not s.is128:
        raise ValueError('%s is not a 128K snapshot' % z80)
    return b''.join(bytes(s.banks[b]) for b in range(8)), hashlib.md5(open(z80, 'rb').read()).hexdigest()


class Graphics(object):
    """Graphic bytes by (address, SHA-1 prefix of the pairs) from the game file: found by content anywhere in the
    eight banks (the level banks hold every level's graphics; one grille spans banks 6 and 7)."""

    def __init__(self, image):
        self.img = image
        self.cache = {}

    def get(self, g, sha, rows, width):
        k = (g, sha)
        if k in self.cache:
            return self.cache[k]
        n = 2 * rows * width
        home = (5 if g < 0x8000 else 2 if g < 0xC000 else 0) * 16384 + (g & 0x3FFF)
        cands = [home] + [i for i in self._starts(rows) if i != home]
        for p in cands:
            pairs = self.img[p + 2:p + 2 + n]
            if len(pairs) == n and hashlib.sha1(pairs).hexdigest().startswith(sha):
                self.cache[k] = (rows, width, bytes(pairs), p)
                return self.cache[k]
        self.cache[k] = None
        return None

    def _starts(self, rows):
        i = self.img.find(bytes([rows]))
        while i >= 0:
            yield i
            i = self.img.find(bytes([rows]), i + 1)


def render(rows, width, pairs):
    """Graphic pairs -> opaque, ink [rows, 8 width] as drawn unmirrored (serpentine rows), pair index per pixel."""
    opq = np.zeros((rows, width * 8), bool)
    ink = np.zeros((rows, width * 8), bool)
    pix = np.zeros((rows, width * 8), int)
    for r in range(rows):
        for k in range(width):
            i = r * width + (k if r % 2 == 0 else width - 1 - k)
            m, d = pairs[2 * i], pairs[2 * i + 1]
            for b in range(8):
                bit = 0x80 >> b
                opq[r, 8 * k + b] = bool(d & bit) or not (m & bit)
                ink[r, 8 * k + b] = bool(d & bit)
                pix[r, 8 * k + b] = 8 * i + b
    return opq, ink, pix


class Stop(Exception):
    pass


def _source(dsrc, dr, g, sha):
    for s in dsrc[dr]['sources']:
        if s['address'] == g and s['sha1_prefix'] == sha:
            return s
    for s in dsrc[dr]['sources']:
        if s['sha1_prefix'] == sha:
            return s
    raise Stop('drawing %d has no source for graphic %04X (%s)' % (dr, g, sha))


def read_sheet(png, layout, z80, base=None, not_sprites=()):
    """-> dict: images {(g, sha, kind): {pixel: RGB333}}, geometry {(g, sha): (rows, width, pairs, offset)},
    levels {(g, sha): set}, cross {...}, report. Raises Stop naming what cannot be placed."""
    from PIL import Image
    from .coloursheet import load_layout
    lay = load_layout(layout)
    img = np.array(Image.open(png).convert('RGB')).astype(int)
    if [img.shape[1], img.shape[0]] != lay['size']:
        raise Stop('sheet is %dx%d, the layout %dx%d' % (img.shape[1], img.shape[0], lay['size'][0], lay['size'][1]))
    bimg = np.array(Image.open(base).convert('RGB')).astype(int) if base else None
    swatch = {rgb333(c) for c in lay['palette'][1:]}
    gimg, z80md5 = z80_image(z80)
    gr = Graphics(gimg)
    dsrc = {d['drawing']: d for d in lay['drawing_sources']}
    rep = collections.OrderedDict()
    votes = collections.defaultdict(lambda: collections.defaultdict(list))   # (g, sha, kind) -> pixel -> [(c, changed, fig)]
    geom, levels, kinds_seen, figs_of = {}, collections.defaultdict(set), collections.defaultdict(set), collections.defaultdict(set)
    problems, skipped, cross = [], [], {}
    outside = collections.Counter()
    for c in lay['composites']:
        fig, grp = c['figure'], c['group']
        x0, y0, w, h = c['x'], c['y'], c['w'], c['h']
        code = np.zeros((h, w), int)
        px = c['parts'][0]['pixels']
        for j in range(0, len(px), 6):
            code[px[j + 1], px[j]] = px[j + 4]
        sheet = img[y0:y0 + h, x0:x0 + w]
        sil = code > 0
        # paint outside the silhouette (anything but the transparent grey or the background)
        for yy, xx in zip(*np.nonzero(~sil)):
            v = tuple(sheet[yy, xx])
            if v not in (TRANSP_RGB, BG_RGB):
                outside[fig] += 1
        if grp == 'Crosshair':
            cross[fig] = [[rgb333(sheet[yy, xx]) if sil[yy, xx] else None for xx in range(w)] for yy in range(h)]
            continue
        if c.get('tile_code') is not None:
            if fig not in not_sprites:
                problems.append('%s (%s, %s): drawn by the scenery composer, no sprite to place it on' %
                                (fig, grp, ', '.join(c['sources'])))
            else:
                skipped.append(fig)
            continue
        cols = {}
        for yy, xx in zip(*np.nonzero(sil)):
            v = tuple(sheet[yy, xx])
            c3 = rgb333(v)
            if v == TRANSP_RGB:
                cols[(yy, xx)] = None                      # painted transparent
            elif rgb_of(c3) != v and c3 not in swatch:
                problems.append('%s: pixel %d,%d colour %s is not a swatch colour' % (fig, xx, yy, v))
                continue
            else:
                ch = bimg is not None and tuple(bimg[y0 + yy, x0 + xx]) != v
                cols[(yy, xx)] = (c3, ch)
        placed = 0
        for vi, v in enumerate(c['variants']):
            canvas = np.full((h, w), -1, int)
            parts = []
            ok = True
            for pi, p in enumerate(v):
                dr, x, y, mir, ot, ret, rec, lv, g, sha = p
                s = _source(dsrc, dr, g, sha)
                ge = gr.get(g, sha, s['rows'], s['byte_width'])
                if ge is None:
                    problems.append('%s placement %d: graphic %04X (level %d, %s) not in the game file' % (fig, vi, g, lv, sha))
                    ok = False
                    break
                rows, width, pairs, off = ge
                if ot == 'shot':
                    rows &= 0xFE
                opq, ink, pix = render(rows, width, pairs)
                if mir:
                    opq, pix = opq[:, ::-1], pix[:, ::-1]
                ys, xs = np.nonzero(opq)
                ox, oy = x - int(xs.min()), y - int(ys.min())
                for r, q in zip(ys, xs):
                    yy, xx = oy + r, ox + q
                    if not (0 <= yy < h and 0 <= xx < w):
                        ok = False
                        break
                    canvas[yy, xx] = pi                     # later parts on top (plot order)
                if not ok:
                    problems.append('%s placement %d: graphic %04X falls outside the picture' % (fig, vi, g))
                    break
                parts.append((g, sha, kind_of(ot), lv, ox, oy, pix, opq, ret, ot))
            if not ok:
                continue
            if not ((canvas >= 0) == sil).all():
                problems.append('%s placement %d: the graphics do not reproduce the picture (%d pixels differ)' %
                                (fig, vi, int(((canvas >= 0) != sil).sum())))
                continue
            placed += 1
            for pi, (g, sha, k, lv, ox, oy, pix, opq, ret, ot) in enumerate(parts):
                geom[(g, sha)] = gr.get(g, sha, *_rw(dsrc, v[pi]))
                levels[(g, sha)].add(lv)
                kinds_seen[(g, sha)].add(k)
                figs_of[(g, sha, k)].add(fig)
                for r, q in zip(*np.nonzero(opq)):
                    yy, xx = oy + r, ox + q
                    if canvas[yy, xx] != pi or (yy, xx) not in cols:
                        continue
                    cv = cols[(yy, xx)]
                    votes[(g, sha, k)][int(pix[r, q])].append((None if cv is None else cv[0],
                                                               bool(cv and cv[1]), fig))
        if not placed and c['variants']:
            problems.append('%s (%s): no placement fits' % (fig, grp))
    for fig, n in outside.items():
        problems.append('%s: %d pixels painted outside the figure\'s silhouette' % (fig, n))
    if problems:
        raise Stop('the painting cannot be placed:\n  ' + '\n  '.join(problems[:60]) +
                   ('\n  ... %d more' % (len(problems) - 60) if len(problems) > 60 else ''))
    # resolve every graphics pixel's colour
    images, conflicts = {}, collections.Counter()
    owner_wins = collections.Counter()
    for key, pv in votes.items():
        out = {}
        for pxi, vs in pv.items():
            cs = collections.Counter(v[0] for v in vs)
            chg = collections.Counter(v[0] for v in vs if v[1])
            if len(cs) > 1:
                if len(chg) == 1:
                    owner_wins[key] += 1
                    out[pxi] = next(iter(chg))
                    continue
                if len(chg) > 1:
                    conflicts[('changed two ways',) + key] += 1
                    out[pxi] = chg.most_common(1)[0][0]
                    continue
                conflicts[('differs between pictures',) + key] += 1
            out[pxi] = cs.most_common(1)[0][0]
        images[key] = out
    rep['z80'] = z80md5
    return {'images': images, 'geom': geom, 'levels': levels, 'kinds': kinds_seen, 'figs': figs_of,
            'cross': cross, 'skipped': skipped, 'conflicts': conflicts, 'owner_wins': owner_wins, 'report': rep,
            'layout': lay}


def _rw(dsrc, p):
    s = _source(dsrc, p[0], p[8], p[9])
    return s['rows'], s['byte_width']


def _fill(rows, cols, known):
    """Every pixel of a rows x cols grid the colour of the nearest known one (breadth first, 4 neighbours)."""
    grid = [[None] * cols for _ in range(rows)]
    q = collections.deque()
    for (r, c), v in known.items():
        grid[r][c] = v
        q.append((r, c))
    while q:
        r, c = q.popleft()
        for rr, cc in ((r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1)):
            if 0 <= rr < rows and 0 <= cc < cols and grid[rr][cc] is None:
                grid[rr][cc] = grid[r][c]
                q.append((rr, cc))
    return grid


def _dist(a, b):
    return sum((x - y) ** 2 for x, y in zip(a, b))


BLACK = (0, 0, 0)


def compile_colours(r, max_colours=15):
    """read_sheet's result -> (colours file dict, report lines)."""
    rep = []
    geom, images = r['geom'], r['images']
    fields, merged = {}, []
    for key in sorted(images, key=lambda k: (k[0], k[1], k[2])):
        g, sha, k = key
        rows, w, pairs, off = geom[(g, sha)]
        if k == KSHOT:
            rows &= 0xFE
        opq, ink, pix = render(rows, w, pairs)
        px = dict(images[key])
        cnt = collections.Counter(v for v in px.values() if v is not None)
        while len(cnt) > max_colours:                     # over the slice: the least used colour -> its nearest
            rare = min(cnt, key=lambda c: (cnt[c], c))
            near = min((c for c in cnt if c != rare), key=lambda c: (_dist(c, rare), c))
            merged.append((g, k, rare, near, cnt[rare], sorted(r['figs'].get(key, ()))))
            for p, v in px.items():
                if v == rare:
                    px[p] = near
            cnt[near] += cnt.pop(rare)
        # the colour field over the whole box: painted pixels as painted, the rest from the nearest painted one
        known, clear = {}, set()
        pos = {}
        for rr in range(rows):
            for cc in range(w * 8):
                pos[int(pix[rr, cc])] = (rr, cc)
        for p, v in px.items():
            if v is None:
                clear.add(p)                              # painted transparent: stays clear
            else:
                known[pos[p]] = v
        grid = _fill(rows, w * 8, known)
        fields[key] = ([grid[pos[i][0]][pos[i][1]] for i in range(8 * rows * w)], clear, cnt)
    # palette slices: black at 1 in each, colour sets packed greedily (largest first)
    sets = collections.Counter()
    for key, (f, clear, cnt) in fields.items():
        sets[frozenset(set(cnt) | {BLACK})] += 1
    free = [0] + list(range(2, NSLICES))
    slices = []                                          # [set, slice number]
    assign = {}
    for s in sorted(sets, key=lambda s: (-len(s), sorted(s))):
        best = None
        for i, (sl, n) in enumerate(slices):
            u = sl | s
            if len(u) <= max_colours and (best is None or (len(u) - len(sl), i) < best):
                best = (len(u) - len(sl), i)
        if best is None:
            if len(slices) == len(free):
                raise Stop('the painting needs more than %d palette slices' % len(free))
            slices.append([set(s), free[len(slices)]])
            assign[s] = len(slices) - 1
        else:
            slices[best[1]][0] |= s
            assign[s] = best[1]
    freq = collections.Counter()
    for key, (f, clear, cnt) in fields.items():
        for c, n in cnt.items():
            freq[c] += n
    pal = [[0] * 16 for _ in range(NSLICES)]
    index = {}
    for sl, num in slices:
        order = [BLACK] + sorted(sl - {BLACK}, key=lambda c: (-freq[c], c))
        for i, c in enumerate(order):
            pal[num][1 + i] = next9(c)
            index[(num, c)] = 1 + i
    cx = r['cross']
    ink_c = collections.Counter(c for row in cx['F602'] for c in row[1:2] if c).most_common(1)[0][0]
    pap_c = collections.Counter(c for row in cx['F602'] for c in row[0:1] + row[2:3] if c).most_common(1)[0][0]
    for f in ('F602', 'F603'):                            # the crosshair: ink line between two paper lines
        g2 = cx[f]
        for yy, row in enumerate(g2):
            for xx, c in enumerate(row):
                want = (ink_c if (xx == 1 if f == 'F602' else yy == 1) else pap_c)
                if c != want:
                    raise Stop('%s pixel %d,%d: %s, the crosshair takes one ink and one paper colour' % (f, xx, yy, c))
    pal[CROSS_SLICE][1], pal[CROSS_SLICE][2] = next9(ink_c), next9(pap_c)
    # image data: 4 bytes a pair (2 pixels a byte, first pixel high), deduplicated
    datas, data_of = [], {}
    img_of = {}
    for key, (f, clear, cnt) in fields.items():
        num = slices[assign[frozenset(set(cnt) | {BLACK})]][1]
        nib = [0 if i in clear else index[(num, c)] for i, c in enumerate(f)]
        b = bytes(nib[2 * j] << 4 | nib[2 * j + 1] for j in range(len(nib) // 2)).hex()
        if b not in data_of:                              # the same bytes in two slices: one image, two entries
            data_of[b] = len(datas)
            datas.append(b)
        img_of[key] = (data_of[b], num)
    # directory entries: per graphic a wildcard (its most used painting), exact entries where a kind differs;
    # level 0xFF where the graphic's bytes are the same in every level that draws it
    shas = collections.defaultdict(set)
    for (g, sha) in geom:
        shas[g].add(sha)
    entries = []
    by_g = collections.defaultdict(dict)
    for (g, sha, k), i in img_of.items():
        by_g[(g, sha)][k] = i
    for (g, sha), ks in sorted(by_g.items()):
        use = collections.Counter()
        for k, i in ks.items():
            use[i] += 1 + len(r['figs'].get((g, sha, k), ()))
        wild = max(use, key=lambda i: (use[i], (-i[0], -i[1])))
        lvls = [0xFF] if len(shas[g]) == 1 else sorted(r['levels'][(g, sha)])
        for lv in lvls:
            entries.append([g, ANY, lv, wild[0], wild[1]])
            for k, i in sorted(ks.items()):
                if i != wild:
                    entries.append([g, k, lv, i[0], i[1]])
    # each kind's fallback slice (a graphic with no painting at all, never seen): its most used image's slice
    kuse = collections.defaultdict(collections.Counter)
    for (g, sha, k), i in img_of.items():
        kuse[k][i[1]] += sum(fields[(g, sha, k)][2].values())
    fallback = {str(k): c.most_common(1)[0][0] for k, c in sorted(kuse.items())}
    rep.append('pictures placed: %d of %d (not sprites: %s)' % (
        len([c for c in r['layout']['composites']]) - len(r['skipped']), len(r['layout']['composites']),
        ', '.join(r['skipped']) or 'none'))
    rep.append('graphics painted: %d (%d graphic and kind images, %d distinct after sharing), %d palette slices, '
               '%d directory entries' % (len({g for g, s in geom}), len(img_of), len(datas), len(slices), len(entries)))
    for g, k, rare, near, n, figs in merged:
        rep.append('over 15 colours: graphic %04X as %s (%s): %d pixel(s) of %s drawn in %s' % (
            g, kind_name(k), ', '.join(figs), n, rgb_of(rare), rgb_of(near)))
    out = {'note': 'RoboCop: the owner\'s approved painting. slices: 16 x 16 nine-bit palette entries (slice 1 the '
                   'crosshair); images: 4 bytes a graphics pair, 2 pixels a byte, a colour field over the whole box '
                   '(the game\'s own mask decides what is drawn); entries: [graphic, kind (object type, 240 RoboCop, '
                   '241 level objects, 242 shots, 253 any), level (255 any), image, palette slice]; fallback: kind -> '
                   'slice for a graphic with no painting (the conversion tables: 1 black, 2, 3)',
           'slices': pal, 'images': datas, 'entries': entries, 'fallback': fallback}
    return out, rep


def import_sheet(png, z80, out, layout=None, base=None, not_sprites=(), report=None, say=print):
    """The whole import: read, place, compile, write the colours file (and a plain report). -> colours dict."""
    layout = layout or png.replace('.png', '_layout.json')
    r = read_sheet(png, layout, z80, base=base, not_sprites=tuple(not_sprites))
    col, rep = compile_colours(r)
    md5 = lambda f: hashlib.md5(open(f, 'rb').read()).hexdigest()
    col['identity'] = {'sheet': md5(png), 'layout': md5(layout), 'game file': r['report']['z80'],
                       'untouched sheet': md5(base) if base else None}
    lines = coverage_lines(r) + rep
    with open(out, 'w') as f:
        json.dump(col, f, separators=(',', ':'))
    if report:
        with open(report, 'w') as f:
            f.write('\n'.join(lines) + '\n')
    for ln in lines[:40]:
        say(ln)
    return col


def coverage_lines(r):
    """Plain-words coverage: what each picture paints, conflicts, pixels no picture shows."""
    out = []
    lay = r['layout']
    gfx = collections.defaultdict(set)
    for (g, sha, k) in r['images']:
        gfx[g].add(kind_name(k))
    out.append('painted graphics (address: kinds): ' + '; '.join(
        '%04X: %s' % (g, ', '.join(sorted(ks))) for g, ks in sorted(gfx.items())))
    cc = collections.Counter()
    for key, n in r['conflicts'].items():
        cc[key[0]] += n
    out.append('a graphics pixel shown in several pictures in different colours: %d pixels took the most used '
               'colour; %d took the owner\'s change over the untouched copies; %d were changed two ways (the most '
               'used change)' % (cc['differs between pictures'], sum(r['owner_wins'].values()),
                                cc['changed two ways']))
    hidden = 0
    for (g, sha, k), px in r['images'].items():
        rows, w, pairs, off = r['geom'][(g, sha)]
        if k == KSHOT:
            rows &= 0xFE
        opq, ink, pix = render(rows, w, pairs)
        hidden += sum(1 for v in pix[opq] if int(v) not in px)
    out.append('graphics pixels no picture shows (always under another part): %d, coloured from their painted '
               'neighbours' % hidden)
    if r['skipped']:
        names = {c['figure']: c for c in lay['composites']}
        out.append('not placed (not sprites in this engine, drawn by the scenery composer): ' + '; '.join(
            '%s (%s %s)' % (f, names[f]['group'], ', '.join(names[f]['sources'])) for f in r['skipped']))
    return out


def _main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description='RoboCop: import the owner\'s painted sheet')
    sub = ap.add_subparsers(dest='cmd', required=True)
    im = sub.add_parser('import')
    im.add_argument('png')
    im.add_argument('--z80', required=True, help='the game file (RoboCop 128K .z80) the graphics are read from')
    im.add_argument('--layout')
    im.add_argument('--base', help='the sheet as delivered, before painting (a changed pixel wins a conflict)')
    im.add_argument('--not-sprites', default='', help='pictures the engine draws no sprite for, comma separated')
    im.add_argument('-o', '--out', required=True)
    im.add_argument('--report')
    a = ap.parse_args(argv)
    try:
        import_sheet(a.png, a.z80, a.out, a.layout, a.base, [s for s in a.not_sprites.split(',') if s], a.report)
    except Stop as e:
        raise SystemExit('STOPPED: %s' % e)


if __name__ == '__main__':
    _main()
