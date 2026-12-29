"""`python -m nexclash.looksbs ...` - a before / after picture pair for a person to look at (stage B2), and a small GIF
writer in plain Python (no dependency: zlib for the PNG, its own LZW for the GIF).

BEFORE = one frame of the recording, the original's ULA screen as the Spectrum showed it.
AFTER  = the build in an emulator: the ULA screen and the sprite layer, drawn together (nexclash/jnext.py Frame).
Both are drawn with the same code and the same scale, so the only difference the eye sees is the conversion.
Written: NAME_before.png, NAME_after.png, NAME_flip.gif (the two, one second each, looping) and NAME_look.json.

The pair is matched, not assumed: the recording is sampled at several frames and the build at several frames, and the
pair whose ULA attribute cells agree most is kept (the score is printed). Frames where the build shows no sprite are never chosen.
With `--moments N` the N best pairs of different frames are written (NAME_m1_..., NAME_m2_...).

    python -m nexclash.looksbs GAME.z80 --rzx R.rzx --build GAME_sprites.nex -o OUTDIR [--moments N] [--name NAME]
    python -m nexclash.looksbs GAME.z80 --rzx R.rzx --jns F1.jns F2.jns -o OUTDIR     (snapshots already taken)

The emulator is optional (nexclash/jnext.py: $NEXCLASH_JNEXT, the SD card image). Without one only NAME_before.png is
written and the result says so. Never refuses; docs/CHECKS.md.
"""
import argparse
import json
import os
import struct
import sys
import zlib

from .pngpic import H, STD, W, png_bytes, ula_picture



# The ULA's colours on a Next as it starts (levels 0, 5 and 7 of 7): the 'before' of a pair is drawn with these, as the 'after'
# side is; STD (205) is a picture of the original machine.
NEXT16 = [tuple(182 if v == 205 else v for v in c) for c in STD]


def next_levels(pic):
    """A picture with the ULA's 205 brought to the 182 a Next shows, sprites' own values as they are."""
    return bytearray(bytes(pic).translate(bytes.maketrans(bytes([205]), bytes([182]))))


def draw_layer(pic, layer):
    """Sprites over a picture: layer = {(x, y): (r, g, b)} in paper coordinates (jnext.Frame.layer())."""
    for (x, y), c in layer.items():
        if 0 <= x < W and 0 <= y < H:
            o = (y * W + x) * 3
            pic[o:o + 3] = bytes(c)
    return pic


def next_colour(i):
    """The Next's power-on palette entry for an 8-bit index (RRRGGGBB, each channel stretched to 0-255)."""
    r, g, b = i >> 5, (i >> 2) & 7, i & 3
    return (r * 255 // 7, g * 255 // 7, b * 255 // 3)


# Attribute 2 bits 8 (X mirror), 4 (Y mirror), 2 (rotate): where the pattern's dots TURN_DOTS (column, row) are shown in the
# sprite's 16 x 16, written out by hand. Rotate alone is 90 degrees clockwise; with it the X mirror counts inverted.
TURN_DOTS = ((0, 0), (1, 0), (0, 2))
TURNED = {0: ((0, 0), (1, 0), (0, 2)), 4: ((0, 15), (1, 15), (0, 13)), 8: ((15, 0), (14, 0), (15, 2)),
          12: ((15, 15), (14, 15), (15, 13)), 2: ((15, 0), (15, 1), (13, 0)), 6: ((15, 15), (15, 14), (13, 15)),
          10: ((0, 0), (0, 1), (2, 0)), 14: ((0, 15), (0, 14), (2, 15))}


def model_layer(pattern, attrs):
    """{(x, y): rgb} of the sprite layer from a simulated Next's pattern RAM (16384 bytes) and 128 attribute lists [a0..a4]
    (hooklib.NextModel.pattern / .attrs, nextmodel.NextState.pat / .attr), over the 256 x 192 paper, later sprites on top.
    Drawn: anchor sprites, 8-bit (0xE3 transparent) and 4-bit (index 0 transparent), x / y mirror, rotate. Not drawn: relative sprites,
    scaling, a changed sprite palette (the power-on colours are used). Good enough to look at; the emulator is the truth."""
    out = {}
    for a in attrs:
        if not a[3] & 0x80:
            continue
        x = a[0] | (a[2] & 1) << 8
        four = bool(a[3] & 0x40 and a[4] & 0x80)
        y = a[1] | ((a[4] & 1) << 8 if a[3] & 0x40 else 0)
        if a[3] & 0x40 and a[4] & 0x40 and not four:
            continue                                    # a relative sprite
        pat = ((a[3] & 63) << 8) | (128 if four and a[4] & 0x40 else 0)
        for j in range(16):
            for i in range(16):
                jj, ii = (15 - j if a[2] & 4 else j), (15 - i if bool(a[2] & 8) != bool(a[2] & 2) else i)    # x mirror xor rotate
                if a[2] & 2:
                    jj, ii = ii, jj
                if four:
                    b = pattern[pat + jj * 8 + ii // 2]
                    v = b >> 4 if ii % 2 == 0 else b & 15
                    if not v:
                        continue
                    c = next_colour(((a[2] >> 4) << 4 | v) & 255)
                else:
                    v = pattern[pat + jj * 16 + ii]
                    if v == 0xE3:
                        continue
                    c = next_colour(v)
                px, py = x + i - 32, y + j - 32
                if 0 <= px < W and 0 <= py < H:
                    out[(px, py)] = c
    return out


def scaled(pic, k):
    """Nearest-neighbour k times bigger: (bytearray, width, height)."""
    if k == 1:
        return pic, W, H
    rows = []
    for y in range(H):
        r = bytearray()
        for x in range(W):
            r += pic[(y * W + x) * 3:(y * W + x) * 3 + 3] * k
        rows += [bytes(r)] * k
    return bytearray(b''.join(rows)), W * k, H * k


# ---- GIF (89a, looping, one global palette of at most 256 colours) ----
def _palette(pixs):
    """-> ({rgb: index}, [rgb]) over all pictures; above 256 colours the low bits of each channel are dropped until it fits."""
    colours = set()
    for p in pixs:
        colours.update(zip(p[0::3], p[1::3], p[2::3]))
    drop = 0
    while len(colours) > 256:
        drop += 1
        colours = {(r >> drop << drop, g >> drop << drop, b >> drop << drop) for r, g, b in colours}
    pal = sorted(colours)
    return {c: i for i, c in enumerate(pal)}, pal, drop


def _lzw(idx, bits):
    """GIF LZW of a list of palette indexes, minimum code size `bits`; returns the bytes (not yet in sub-blocks)."""
    clear, end = 1 << bits, (1 << bits) + 1
    out, cur, nb = bytearray(), 0, 0

    def put(code, size):
        nonlocal cur, nb
        cur |= code << nb
        nb += size
        while nb >= 8:
            out.append(cur & 255)
            cur >>= 8
            nb -= 8
    size = bits + 1
    table = {}
    nxt = end + 1
    put(clear, size)
    s = idx[0]
    for k in idx[1:]:
        key = (s, k)
        if key in table:
            s = table[key]
            continue
        put(s, size)
        if nxt < 4096:
            table[key] = nxt
            nxt += 1
            if nxt > (1 << size) and size < 12:
                size += 1
        else:
            put(clear, size)
            table.clear()
            nxt = end + 1
            size = bits + 1
        s = k
    put(s, size)
    put(end, size)
    if nb:
        out.append(cur & 255)
    return bytes(out)


def gif_bytes(pics, w, h, delay_cs=100, loop=0):
    """pics: RGB bytearrays of w x h -> an animated GIF, each picture shown delay_cs hundredths of a second (loop 0 = forever)."""
    cmap, pal, drop = _palette(pics)
    bits = max(2, (len(pal) - 1).bit_length())
    table = b''.join(bytes(c) for c in pal) + bytes(3 * ((1 << bits) - len(pal)))
    out = bytearray(b'GIF89a' + struct.pack('<HHBBB', w, h, 0x80 | 0x70 | (bits - 1), 0, 0) + table)
    out += b'\x21\xFF\x0BNETSCAPE2.0\x03\x01' + struct.pack('<H', loop) + b'\x00'
    for p in pics:
        idx = [cmap[(r >> drop << drop, g >> drop << drop, b >> drop << drop)] for r, g, b in zip(p[0::3], p[1::3], p[2::3])]
        out += b'\x21\xF9\x04\x00' + struct.pack('<H', delay_cs) + b'\x00\x00'
        out += b'\x2C' + struct.pack('<HHHHB', 0, 0, w, h, 0) + bytes([bits])
        data = _lzw(idx, bits)
        for i in range(0, len(data), 255):
            blk = data[i:i + 255]
            out += bytes([len(blk)]) + blk
        out += b'\x00'
    return bytes(out + b'\x3B')


def gif_decode(data):
    """A reader for the GIFs written here (selfcheck only): -> (w, h, [list of palette-indexed RGB bytes per picture], delays)."""
    assert data[:6] == b'GIF89a'
    w, h, fl = struct.unpack('<HHB', data[6:11])
    n = 1 << ((fl & 7) + 1)
    pal = [tuple(data[13 + 3 * i:16 + 3 * i]) for i in range(n)]
    p = 13 + 3 * n
    frames, delays = [], []
    while data[p] != 0x3B:
        if data[p] == 0x21:
            if data[p + 1] == 0xF9:
                delays.append(struct.unpack('<H', data[p + 4:p + 6])[0])
            p += 2
            while data[p]:
                p += data[p] + 1
            p += 1
        else:
            bits = data[p + 10]
            p += 11
            blob = bytearray()
            while data[p]:
                blob += data[p + 1:p + 1 + data[p]]
                p += data[p] + 1
            p += 1
            frames.append(_unlzw(bytes(blob), bits, w * h, pal))
    return w, h, frames, delays


def _unlzw(blob, bits, count, pal):
    clear, end = 1 << bits, (1 << bits) + 1
    table = [[i] for i in range(clear)] + [None, None]
    size, cur, nb, pos, prev, out = bits + 1, 0, 0, 0, None, []
    while len(out) < count:
        while nb < size:
            cur |= blob[pos] << nb
            pos += 1
            nb += 8
        code, cur, nb = cur & ((1 << size) - 1), cur >> size, nb - size
        if code == clear:
            table = [[i] for i in range(clear)] + [None, None]
            size, prev = bits + 1, None
            continue
        if code == end:
            break
        ent = table[code] if code < len(table) else prev + [prev[0]]
        out += ent
        if prev is not None:
            table.append(prev + [ent[0]])
            if len(table) == (1 << size) and size < 12:
                size += 1
        prev = ent
    return b''.join(bytes(pal[i]) for i in out[:count])


# ---- matching ----
def _frame_view(path):
    from . import jnext as J
    f = J.Frame(path)
    return f.ula, f.upal[0:16], f.upal[16:32], f.layer()


def pick(before, after, moments=1):
    """before: [(frame, scr)]; after: [(name, scr, layer)] -> the best `moments` pairs (i, j, score), different frames each side;
    a build frame with no sprite pixel is not chosen."""
    from .jnext import attr_score
    cand = sorted(((attr_score(b[1], a[1]), i, j) for i, b in enumerate(before) for j, a in enumerate(after) if a[2]),
                  key=lambda t: -t[0])
    got, ui, uj = [], set(), set()
    for s, i, j in cand:
        if i in ui or j in uj:
            continue
        got.append((i, j, s))
        ui.add(i)
        uj.add(j)
        if len(got) >= moments:
            break
    return got


def write_pair(out, name, before_pic, after_pic, scale=3, delay_cs=100):
    """-> {before, after, gif: path, sizes}. before_pic / after_pic: W*H*3 bytearrays."""
    b, w, h = scaled(before_pic, scale)
    a, _, _ = scaled(next_levels(after_pic), scale)        # the build is seen on a Next: a sprite in the ground's colour is not darker
    paths = {'before': os.path.join(out, name + '_before.png'), 'after': os.path.join(out, name + '_after.png'),
             'gif': os.path.join(out, name + '_flip.gif')}
    open(paths['before'], 'wb').write(png_bytes(b, w, h))
    open(paths['after'], 'wb').write(png_bytes(a, w, h))
    open(paths['gif'], 'wb').write(gif_bytes([b, a], w, h, delay_cs))
    return dict(paths, sizes={k: os.path.getsize(v) for k, v in paths.items()})


def recording_frames(z80, rzx, n=8, stop=None):
    """[(frame, ULA screen)] sampled evenly over the recording (the original, in the simulator; nothing of an emulator)."""
    from .preview import Preview
    from .simrun import run, rzx_frames
    total = stop or (sum(rzx_frames(r)[0] for r in rzx))
    step = max(1, total // (n + 1))
    want = [step * (k + 1) for k in range(n)]
    pv = Preview(want, None, None)
    run(z80, list(rzx), pv, frames=max(want) + 1, stop=max(want) + 1)
    return [(s[0], bytes(s[1])) for s in pv.shots]


def make(z80, rzx, out, build=None, jns=None, name=None, moments=1, scale=3, samples=8, say=print):
    """Write the pair(s). -> result dict: files, sizes, matched frames, score, emulator ('used' | reason it was not)."""
    os.makedirs(out, exist_ok=True)
    name = name or os.path.splitext(os.path.basename(z80))[0]
    res = {'name': name, 'emulator': None, 'pairs': []}
    before = recording_frames(z80, rzx, samples)
    paths = list(jns or [])
    if build and not paths:
        try:
            from . import jnext as J
            J.binary()
            from . import looksheet as L
            at = [J.start_frame(build) + 60 * (k + 1) for k in range(samples)]
            paths = L.capture(build, J.load_profile(None), at, 1, os.path.join(out, 'emu'), J.card(None), None)
        except SystemExit:      # jnext.binary() / card() exit when the emulator or its card image is not set up
            res['emulator'] = 'not used: no emulator set up (docs/CHECKS.md)'
        except Exception as e:      # noqa: BLE001 - warn, never refuse
            res['emulator'] = 'not used: %s' % (str(e).splitlines() or ['no emulator'])[0][:120]
    if not paths:
        res['emulator'] = res['emulator'] or 'not used: no build or snapshot given'
        f, scr = before[len(before) // 2]
        p = os.path.join(out, name + '_before.png')
        pic, w, h = scaled(ula_picture(scr), scale)
        open(p, 'wb').write(png_bytes(pic, w, h))
        res['pairs'].append({'before_frame': f, 'before': p, 'sizes': {'before': os.path.getsize(p)}})
        return res
    after = []
    for p in paths:
        scr, i16, p16, layer = _frame_view(p)
        after.append((p, scr, layer, i16, p16))
    res['emulator'] = 'used'
    for k, (i, j, s) in enumerate(pick(before, [(a[0], a[1], a[2]) for a in after], moments)):
        f, bscr = before[i]
        p, ascr, layer, i16, p16 = after[j]
        tag = name if moments == 1 else '%s_m%d' % (name, k + 1)
        r = write_pair(out, tag, *pair_pictures(bscr, ascr, i16, p16, layer), scale)
        r.update(before_frame=f, after_snapshot=os.path.basename(p), match=round(s, 3), sprite_pixels=len(layer))
        res['pairs'].append(r)
    if not res['pairs']:
        res['emulator'] = 'used, but no snapshot showed a sprite'
    json.dump(res, open(os.path.join(out, name + '_look.json'), 'w'), indent=1)
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('z80')
    ap.add_argument('--rzx', required=True)
    ap.add_argument('--build')
    ap.add_argument('--jns', nargs='*')
    ap.add_argument('-o', '--out', required=True)
    ap.add_argument('--name')
    ap.add_argument('--moments', type=int, default=1)
    ap.add_argument('--scale', type=int, default=3)
    ap.add_argument('--samples', type=int, default=8)
    a = ap.parse_args(argv)
    r = make(a.z80, [a.rzx], a.out, a.build, a.jns, a.name, a.moments, a.scale, a.samples)
    print(json.dumps(r, indent=1))
    return 0


def pair_pictures(bscr, ascr, i16, p16, layer):
    """-> (before, after): the original's screen and the build's, both in the colours a Next shows."""
    return ula_picture(bscr, NEXT16, NEXT16), draw_layer(ula_picture(ascr, i16, p16), layer)


def selfcheck():
    ok = True

    def want(c, msg):
        nonlocal ok
        if not c:
            print('FAIL looksbs: ' + msg)
            ok = False
    import tempfile
    ground = ula_picture(bytes(6144) + bytes([6 << 3]) * 768)               # yellow paper, and a sprite in the Next's yellow on it
    with tempfile.TemporaryDirectory() as d:
        write_pair(d, 'g', ground, draw_layer(bytearray(ground), {(0, 0): (182, 182, 0)}), 1)
        write_pair(d, 'h', ground, ula_picture(bytes(6144) + bytes([6 << 3]) * 768, NEXT16, NEXT16), 1)
        png = lambda n: open(os.path.join(d, n), 'rb').read()
        want(png('g_after.png') == png('h_after.png') and png('g_before.png') != png('g_after.png'),
             'a sprite in the ground\'s colour differs from the ground in the after picture, or the before picture lost the original\'s')
    # GIF: round trip through the reader, two pictures, 1 s each, loops; many colours force the reduction
    import random
    rnd = random.Random(5)
    a = bytearray(rnd.randrange(256) for _ in range(40 * 30 * 3))
    b = bytearray(40 * 30 * 3)
    b[0:3] = b'\x01\x02\x03'
    g = gif_bytes([b, a], 40, 30)
    w, h, fr, dl = gif_decode(g)
    want((w, h, dl) == (40, 30, [100, 100]) and len(fr) == 2, 'GIF header, size or delays')
    want(b'NETSCAPE2.0' in g and g.endswith(b'\x3B'), 'GIF loop block or trailer')
    two = bytearray(b'\xff\x00\x00' * 6 + b'\x00\x00\xff' * 6)
    w, h, fr, _ = gif_decode(gif_bytes([two, two[::-1]], 4, 3))
    want(fr[0] == bytes(two), 'GIF exact colours changed when 2 colours were used')
    # a long flat picture crosses the 4096-code table limit (clear code)
    flat = bytearray()
    for i in range(256 * 192):
        flat += bytes([(i * 31 + (i >> 7)) & 255, (i >> 3) & 255, (i * 5) & 255])
    w, h, fr, _ = gif_decode(gif_bytes([flat], 256, 192))
    want(len(fr[0]) == 256 * 192 * 3, 'GIF big picture did not decode to full size')
    # PNG: signature, size, decodes with zlib
    p = png_bytes(bytes(range(12)), 2, 2)
    want(p[:8] == b'\x89PNG\r\n\x1a\n' and struct.unpack('>II', p[16:24]) == (2, 2), 'PNG header')
    # ULA picture: ink and bright, then sprites over it
    scr = bytearray(6912)
    scr[0] = 0x80
    scr[6144] = 0x47                      # white ink on black, bright
    pic = ula_picture(scr)
    want(bytes(pic[0:3]) == b'\xff\xff\xff' and bytes(pic[3:6]) == b'\x00\x00\x00', 'ULA ink / paper / bright')
    draw_layer(pic, {(1, 0): (9, 8, 7), (999, 0): (1, 1, 1)})
    want(bytes(pic[3:6]) == b'\x09\x08\x07', 'sprite layer not drawn over the screen')
    # a simulated Next's sprites: an 8-bit anchor drawn at its place, 0xE3 left clear, x mirror reverses it
    pat = bytearray(b'\xE3' * 16384)
    pat[0:16] = bytes(range(16))
    at = [[0] * 5 for _ in range(128)]
    at[3] = [40, 50, 0, 0x80, 0]
    lay = model_layer(pat, at)
    want(len(lay) == 16 and lay[(9, 18)] == next_colour(1) and (9, 19) not in lay, 'model_layer: 8-bit sprite')
    at[3][2] = 8
    want(model_layer(pat, at)[(8 + 14, 18)] == next_colour(1), 'model_layer: x mirror')
    # all 8 of mirror and rotate, this module's layer and hookdiff's, against TURNED (hand-written)
    from .hookdiff import Sprites
    turn, hd = bytearray(16384), Sprites()
    for (col, row), v in zip(TURN_DOTS, (1, 2, 3)):
        turn[row * 8 + col // 2] |= v << (0 if col & 1 else 4)
    hd.pattern[:] = turn
    for a2, spots in sorted(TURNED.items()):
        at[3] = [40, 50, a2, 0xC0, 0x80]
        seen = [(8 + x, 18 + y) for x, y in spots]
        got = model_layer(turn, at)
        want([got.get(s) for s in seen] == [next_colour(v) for v in (1, 2, 3)] and len(got) == 3,
             'model_layer: attribute 2 = 0x%02X drawn at %r' % (a2, sorted(got)))
        hd.attrs[3] = list(at[3])
        dots = set(hd.render({0x15: 1, 0x4B: 0}))
        want(dots == set(seen), 'hookdiff.Sprites: attribute 2 = 0x%02X drawn at %r' % (a2, sorted(dots)))
    at[3] = [40, 50, 0, 0x80, 0]
    at[3][3] = 0x80 | 0x40
    at[3][4] = 0x80
    p4 = bytearray(16384)
    p4[0] = 0x1F
    at[3] = [40, 50, 0, 0xC0, 0x80]
    want(model_layer(p4, at) == {(8, 18): next_colour(1), (9, 18): next_colour(15)}, 'model_layer: 4-bit sprite, index 0 clear')
    at[3] = [0, 0, 0, 0x00, 0]
    want(model_layer(pat, at) == {}, 'model_layer: hidden sprite drawn')
    # matching: a build frame with no sprite is never chosen; the best agreeing pair wins
    s1, s2 = bytearray(6912), bytearray(6912)
    s2[6144:6144 + 100] = b'\x38' * 100
    got = pick([(10, bytes(s1))], [('x', bytes(s1), {}), ('y', bytes(s2), {(0, 0): (1, 1, 1)})], 2)
    want(got and got[0][1] == 1, 'pick chose a frame with no sprite')
    # a full write: sizes reported, files exist
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        r = write_pair(d, 't', ula_picture(s1), draw_layer(ula_picture(s2), {(3, 3): (255, 0, 0)}), 2)
        want(all(os.path.isfile(r[k]) for k in ('before', 'after', 'gif')) and r['sizes']['gif'] > 100, 'write_pair files')
        w, h, fr, dl = gif_decode(open(r['gif'], 'rb').read())
        want((w, h) == (512, 384) and dl == [100, 100] and fr[0] != fr[1], 'GIF of the pair does not alternate')
    # an unchanged screen in the Next's own colours looks the same before and after
    s3 = bytearray(6912)
    s3[0:6144] = bytes([0x0F]) * 6144
    s3[6144:] = bytes([0x0A]) * 768                      # red ink on blue paper, not bright
    nxt = [tuple((c >> b & 1) * v for b in (1, 2, 0)) for v in (182, 255) for c in range(8)]      # RGB333 levels 5 and 7
    b3, a3 = pair_pictures(bytes(s3), bytes(s3), nxt, nxt, {})
    want(b3 == a3, 'an unchanged screen differs between before and after (%r / %r)' % (tuple(b3[0:3]), tuple(a3[0:3])))
    print('looksbs selfcheck: %s' % ('OK' if ok else 'FAILED'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(selfcheck() if len(sys.argv) > 1 and sys.argv[1] == '--selfcheck' else main())
