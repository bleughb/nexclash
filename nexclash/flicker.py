"""`python -m nexclash.flicker BUILD.nex [--original ORIG] [--profile P.json] [--probe ADDR] --from F --frames N`
- flicker check: every video frame captured.

Plays the build (and the original, the control) in headless JNext with the profile's input and saves, for
each video frame F..F+N, the picture (PNG) and the machine (.jns: sprite attributes and patterns, palettes,
the ULA screen; nexclash/jnext.py renders the sprite layer from them exactly). Flags:
- OUT OF STEP: the sprite layer and the ULA under the figures change on different frames (sprites switched
  a frame before the game's ULA drawing under them caught up, or the reverse): the picture between shows
  new sprites over the old screen (Nightshade's blink, 2026-11-04: the commit switched every sprite before
  the game's own blits had drawn).
- VANISHED: a figure of the sprite layer missing for one frame and back the next.
- picture changes per game update (needs a probe: the address run once per update; from the profile or
  --probe): more than one change a game update means the screen showed in-between pictures. The original
  is the baseline (a game can tear on its own).
- attribute cells that change for one frame and change back (Atic Atac's red doors), and one-frame picture
  transients (pixels that change for one frame and back), build against original.
- the same for figures on LAYER 2, read as tools/bulkmode.py reads it; there a figure gone for up to 10 frames and back counts. What the
  original does at the same moment is left out: its run is aligned by game updates and screens, not by the frame number.
No figure in either layer: "0 figures seen: this check proves nothing", never "no flicker found".
Keeps the pictures and snapshots of the flagged frames (flicker/build/flag_*) and a strip of them
(flicker/strip.png: before, the frame, after); the result block (flicker/RESULT.txt) is what a proof
record quotes. Warns, never refuses. Origin: pilot nightshade blinkstats / leonis_triage attrblink, blink.
docs/CHECKS.md.
"""
import argparse
import glob
import json
import os
import shutil
import sys
from . import jnext as J


def script(prog, prof, start, frames, seed, orig, d, probe):
    s = J.Script(J.start_frame(prog))
    s.start_line(prog)
    s.start_keys(prof, orig)
    s.frame_input(J.schedule(prof, start + frames + 2, seed, orig))
    if probe is not None:
        s.rule('on execute %d do\n  log "U F=${FRAME}"\nend\n' % probe)
    for f in range(start - 1, start + frames + 2):
        s.at(f, '  screenshot "%s/f%06d.png"\n  save_snapshot "%s/f%06d.jns"\n' % (d, f, d, f))
    s.exit_at(start + frames + 3)
    return s.text()


def cell_of(addr):
    """ULA screen offset (0-6911) -> attribute cell 0-767."""
    if addr >= 6144:
        return addr - 6144
    y = (addr >> 8 & 7) | (addr >> 2 & 0x38) | (addr >> 5 & 0xC0)
    return (y >> 3) * 32 + (addr & 31)


def changed_cells(a, b):
    return {cell_of(i) for i in range(6912) if a[i] != b[i]}


def attr_changes(a, b):
    return {i for i in range(768) if a[6144 + i] != b[6144 + i]}


def cells_of(mask, grow=1):
    out = set()
    for x, y in mask:
        cx, cy = x >> 3, y >> 3
        for dy in range(-grow, grow + 1):
            for dx in range(-grow, grow + 1):
                if 0 <= cx + dx < 32 and 0 <= cy + dy < 24:
                    out.add((cy + dy) * 32 + cx + dx)
    return out


def analyse(states):
    """states: [(frame, sprite layer {(x, y): rgb}, ULA bytes, [figure pixel sets])] in frame order ->
    out-of-step frames, vanished figures, attribute one-frame transients."""
    step, vanish, attr = [], [], []
    sig = [hash(frozenset(L.items())) for _, L, _, _ in states]
    for i in range(1, len(states) - 1):
        f, L, U, figs = states[i]
        _, Lp, Up, figp = states[i - 1]
        _, Ln, Un, _ = states[i + 1]
        area = cells_of(set(Lp) | set(L))
        s_now, s_next = sig[i] != sig[i - 1], sig[i + 1] != sig[i]
        u_now = bool(changed_cells(Up, U) & area)
        u_next = bool(changed_cells(U, Un) & cells_of(set(L) | set(Ln)))
        pts = set(Lp) | set(L) | set(Ln)
        box = (min(x for x, _ in pts) - 8, min(y for _, y in pts) - 8, max(x for x, _ in pts) + 9,
               max(y for _, y in pts) + 9) if pts else (0, 0, 256, 192)
        if s_now and not u_now and u_next and not s_next:
            step.append((f, 'sprites first', box))
        elif u_now and not s_now and s_next and not u_next:
            step.append((f, 'ULA first', box))
        for fig in figp:                              # a figure at i-1 missing at i and back at i+1
            if len(fig) < 8:
                continue
            xs, ys = [p[0] for p in fig], [p[1] for p in fig]
            box = (min(xs) - 4, min(ys) - 4, max(xs) + 4, max(ys) + 4)
            inb = lambda m: sum(1 for x, y in m if box[0] <= x <= box[2] and box[1] <= y <= box[3])
            if inb(L) < 0.3 * len(fig) and inb(Ln) >= 0.7 * len(fig):
                vanish.append((f, box))
        ev = [c for c in attr_changes(Up, U) if Up[6144 + c] == Un[6144 + c]]
        if ev:
            attr.append((f, [(c, Up[6144 + c], U[6144 + c]) for c in ev]))
    return step, vanish, attr


def pictures(d, a, b):
    return {f: J.png_paper(os.path.join(d, 'f%06d.png' % f)) for f in range(a - 1, b + 3)
            if os.path.exists(os.path.join(d, 'f%06d.png' % f))}


def picture_stats(ims, a, b):
    """(frames whose picture changed, frames with one-frame transient pixels) over frames a..b."""
    from PIL import ImageChops
    ch, tr = [], []
    for f in range(a, b + 1):
        if f - 1 not in ims or f not in ims:
            continue
        if ImageChops.difference(ims[f], ims[f - 1]).getbbox():
            ch.append(f)
            if f + 1 in ims and not ImageChops.difference(ims[f - 1], ims[f + 1]).getbbox():
                tr.append(f)
    return ch, tr


def seen(ims, f, box):
    """A state-level out-of-step frame is SEEN when the picture inside the figures' box changes on two
    frames running among f, f+1, f+2 (an in-between picture was on screen). The snapshot is taken at the
    frame edge, the picture while the beam draws: a switch finished just after the edge but before the
    figures' lines is not seen (Nightshade's fixed build ends its burst on lines 0-7)."""
    from PIL import ImageChops
    c = []
    for g in (f, f + 1, f + 2):
        if g - 1 not in ims or g not in ims:
            return True
        c.append(bool(ImageChops.difference(ims[g].crop(box), ims[g - 1].crop(box)).getbbox()))
    return (c[0] and c[1]) or (c[1] and c[2])


GAP = 10                     # frames a Layer 2 figure may be gone and still be the same figure back
SCENE = 256 * 192 // 4       # more pixels than this on Layer 2: it carries scenery, and what differs from its usual picture is the figures
BIGGEST = 96                 # a figure's box; anything larger is scenery
NEAR = 20                    # frames either side searched for the original's moment


def _count(m, box):
    return sum(1 for x, y in m if box[0] <= x <= box[2] and box[1] <= y <= box[3])


def _box(px, grow=0):
    xs, ys = [p[0] for p in px], [p[1] for p in px]
    return min(xs) - grow, min(ys) - grow, max(xs) + grow, max(ys) + grow


MOST = 400          # pieces of one Layer 2 frame that are joined to figures; of more, the largest


def layer2_figures(layers):
    """Layer 2 of the frames in order [{(x, y): rgb}] -> [(the figures' pixels {(x, y): rgb}, [figure pixel sets])]. Pieces
    (tools/bulkmode.py _parts) up to 3 pixels apart are one figure. Under SCENE pixels every pixel counts; over it, those that differ
    from the pixel's commonest colour over the frames."""
    from collections import Counter
    on = [L for L in layers if L]
    usual = {}
    if on and sorted(map(len, on))[len(on) // 2] > SCENE:
        some = on[::max(1, len(on) // 40)]
        for p in set().union(*some):
            usual[p] = Counter(L.get(p) for L in some).most_common(1)[0][0]
    out = []
    for L in layers:
        L = {p: c for p, c in L.items() if usual.get(p) != c} if usual else dict(L)
        parts = J.bulk()._parts(L)
        figs = []
        for q in parts if len(parts) < MOST else sorted(parts, key=len, reverse=True)[:MOST]:     # a sky of dots: its figures are still judged
            px, b = set(q), _box(q)
            for g in [g for g in figs if b[0] <= g[1][2] + 4 and g[1][0] <= b[2] + 4 and b[1] <= g[1][3] + 4 and g[1][1] <= b[3] + 4]:
                figs.remove(g)
                px |= g[0]
                b = _box(px)
            figs.append((px, b))
        figs = [px for px, b in figs if len(px) >= 8 and b[2] - b[0] < BIGGEST and b[3] - b[1] < BIGGEST]
        out.append(({p: L[p] for px in figs for p in px}, figs))
    return out


def lost(states):
    """states: [(frame, layer, ULA, figures)] -> [(first frame without it, frames, box, the figure's colours)]: a figure of one frame
    gone in the next and back within GAP frames."""
    out = []
    for i, (f, L, _, figs) in enumerate(states[:-2]):
        for fig in figs:
            for n in range(1, min(GAP, len(states) - i - 2) + 1):
                box = _box(fig, 4 + 2 * n)
                if _count(states[i + n][1], box) >= 0.3 * len(fig):
                    break
                if _count(states[i + n + 1][1], box) >= 0.7 * len(fig):
                    out.append((f + 1, n, box, {L[p] for p in fig}))
                    break
    return out


def _dips(ims, frames, before, after, box, count):
    """Does the picture on any of `frames` have fewer than 0.7 of what count(cropped picture) finds in the box before and after?
    None: a picture is missing."""
    at = max(0, box[0]), max(0, box[1]), min(256, box[2] + 1), min(192, box[3] + 1)
    if any(f not in ims for f in (before, after, *frames)):
        return None
    n = [count(ims[f].crop(at)) for f in (before, after, *frames)]
    return min(n[2:]) < 0.7 * min(n[:2])


def _of_colours(colours):
    return lambda im: sum(k for k, c in im.getcolors(65536) if any(all(abs(a - b) < 5 for a, b in zip(c, d)) for d in colours))


def _drawn(im):
    got = [k for k, _ in im.getcolors(65536)]
    return sum(got) - max(got)


def aligned(build, orig, bup=(), oup=()):
    """build, orig: [(frame, ULA screen)]; bup, oup: the frames of their game updates -> ({build frame: the original's frame at the
    same game progress}, the median share of screen cells equal). The original's frame with as many updates is the middle of the
    search; there the screens decide (jnext.attr_score, tools/bulkmode.py scenery_share, bytes): one shift for the run, then followed
    a frame at a time."""
    from bisect import bisect_right
    from operator import eq
    if not build or not orig:
        return {}, 0.0
    share, o, memo, mid = J.bulk().scenery_share, dict(orig), {}, {}
    for f, _ in build:
        n = bisect_right(bup, f)
        mid[f] = oup[n - 1] if 0 < n <= len(oup) else f

    def score(f, u, d):
        g = mid[f] + d
        if g not in o:
            return None
        if (f, g) not in memo:
            memo[f, g] = J.attr_score(o[g], u) + share(o[g], u, {}) + sum(map(eq, o[g], u)) / len(u)     # bytes: the figures' own steps
        return memo[f, g]
    some, best = build[::max(1, len(build) // 8)], None
    for d in sorted(range(-NEAR, NEAR + 1), key=abs):
        got = [s for s in (score(f, u, d) for f, u in some) if s is not None]
        if len(got) * 2 >= len(some) and (best is None or sum(got) / len(got) > best[0] + 1e-9):
            best = sum(got) / len(got), d
    if best is None:
        return {}, 0.0
    out, d, got = {}, best[1], []
    for f, u in build:
        s = [(score(f, u, e), -abs(e - d), e) for e in (d - 1, d, d + 1) if score(f, u, e) is not None]
        if score(f, u, d) is not None:              # (past the original's captured frames: no partner)
            d = max(s)[2]
            out[f] = mid[f] + d
            got.append(share(o[out[f]], u, {}))
    return out, sorted(got)[len(got) // 2] if got else 0.0


def judge_layer2(states, ims, original=None):
    """states: the build's Layer 2 [(frame, {(x, y): rgb}, ULA)]; ims: its pictures; original: (its pictures, aligned()'s frames) ->
    dict(figures: most in one frame, 0 when nothing on Layer 2 ever changed; step [(frame, kind)], lost [(frame, frames)]: on screen;
    unseen: those the picture does not show; own: figures the original loses at the same moment too)."""
    figs = layer2_figures([L for _, L, _ in states])
    st = [(f, L, U, g) for (f, _, U), (L, g) in zip(states, figs)]
    moved = len({frozenset(L.items()) for _, L, _ in states}) > 1
    res = dict(figures=max([len(g) for _, g in figs] or [0]) if moved else 0, step=[], lost=[], unseen=0, own=0)
    if not res['figures']:
        return res
    for f, kind, box in analyse(st)[0]:
        if seen(ims, f, box):
            res['step'].append((f, kind))
        else:
            res['unseen'] += 1
    took, (oims, at) = {}, original or ({}, {})
    for f, n, box, colours in lost(st):
        if _dips(ims, range(f, f + n), f - 1, f + n, box, _of_colours(colours)) is False:
            res['unseen'] += 1
            continue
        there = [at.get(g) for g in range(f - 1, f + n + 1)]
        if None not in there and _dips(oims, there[1:-1], there[0], there[-1], box, _drawn):
            res['own'] += 1
            continue
        took[f] = max(n, took.get(f, 0))
    res['lost'] = sorted(took.items())
    return res


def updates(d, off, a, b):
    return [r['F'] - off for t, r in J.records(os.path.join(d, 'run.log'), ('U',)) if a <= r['F'] - off <= b]


def load_states(d, a, b):
    out = []
    for f in range(a - 1, b + 2):
        p = os.path.join(d, 'f%06d.jns' % f)
        if os.path.exists(p):
            fr = J.Frame(p)
            sp = fr.sprites()
            figs = [{(x - J.PAPER[0], y - J.PAPER[1]) for x, y in g} for g in fr.figures()]
            out.append((f, fr.layer(sp), fr.ula, figs))
    return out


def load_layer2(d, states):
    """[(frame, Layer 2 on show, ULA)] of the frames in `states` (load_states)."""
    return [(f, J.Frame(os.path.join(d, 'f%06d.jns' % f)).layer2(), u) for f, _, u, _ in states]


def captures(d, a, b):
    """-> (pictures, machine states) present among video frames a..b: a frame is observed only with both."""
    ex = lambda f, x: os.path.exists(os.path.join(d, 'f%06d.%s' % (f, x)))
    return sum(1 for f in range(a, b + 1) if ex(f, 'png')), sum(1 for f in range(a, b + 1) if ex(f, 'jns'))


def strip(d, frames, out):
    from PIL import Image, ImageDraw
    rows = []
    for f in frames[:12]:
        row = Image.new('RGB', (3 * 256 + 4, 192), (40, 40, 40))
        for k, g in enumerate((f - 1, f, f + 1)):
            p = os.path.join(d, 'f%06d.png' % g)
            if os.path.exists(p):
                row.paste(J.png_paper(p), (k * 258, 0))
        ImageDraw.Draw(row).text((262, 2), 'frame %d (middle)' % f, fill=(255, 255, 0))
        rows.append(row)
    if not rows:
        return None
    im = Image.new('RGB', (rows[0].width, 194 * len(rows)), (0, 0, 0))
    for i, r in enumerate(rows):
        im.paste(r, (0, 194 * i))
    im.save(out)
    return out


def keep_flagged(d, frames):
    for f in set(frames):
        k = os.path.join(d, 'flag_%06d' % f)
        os.makedirs(k, exist_ok=True)
        for g in (f - 1, f, f + 1):
            for ext in ('png', 'jns'):
                p = os.path.join(d, 'f%06d.%s' % (g, ext))
                if os.path.exists(p):
                    shutil.copy(p, k)


def short(fr, n=10):
    return ', '.join(str(x) for x in fr[:n]) + (' ...' if len(fr) > n else '')


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('build', help='the build (.nex)')
    ap.add_argument('--original', help='the control: the original .z80 or the plain .nex')
    ap.add_argument('--profile', help='input profile JSON (nexclash/jnext.py; default generic)')
    ap.add_argument('--probe', help='address run once per game update (default: the profile\'s)')
    ap.add_argument('--from', dest='start', type=int, required=True, help='first frame to check (from the program start)')
    ap.add_argument('--frames', type=int, default=300, help='video frames to check (default 300)')
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--card', help='NextZXOS SD card image (default $NEXCLASH_JNEXT_CARD)')
    ap.add_argument('--jnext-home', help='HOME for JNext (default OUT/.jnext_home)')
    ap.add_argument('-o', '--out', default='flicker', help='output folder (default ./flicker)')
    ap.add_argument('--keep', action='store_true', help='keep every frame (default: flagged frames only)')
    ap.add_argument('--reuse', action='store_true', help='analyse the frames a --keep run left, without running JNext')
    a = ap.parse_args(argv)
    prof = J.load_profile(a.profile)
    probe = a.probe or prof.get('probe')
    probe = J.num(probe) if probe else None
    card = J.card(a.card)
    out = os.path.abspath(a.out)
    runs = [('build', a.build, False)] + ([('original', a.original, True)] if a.original else [])
    jobs = []
    for tag, prog, orig in runs:
        d = os.path.join(out, tag)
        os.makedirs(d, exist_ok=True)
        if a.reuse:
            continue
        for x in glob.glob(os.path.join(d, 'f*.*')):
            os.remove(x)
        jobs.append((prog, script(prog, prof, a.start, a.frames, a.seed, orig, d, probe), d, a.start + a.frames + 5,
                     card, a.jnext_home))
    rcs = dict(zip([tag for tag, _, _ in runs], J.run_all(jobs))) if jobs else {}
    b0, b1 = a.start, a.start + a.frames - 1
    lines = ['FLICKER  %s (%s)%s, video frames %d-%d, probe %s, profile %s' % (
        os.path.basename(a.build), J.md5(a.build)[:8],
        ' vs %s (%s)' % (os.path.basename(a.original), J.md5(a.original)[:8]) if a.original else '',
        b0, b1, '0x%04X' % probe if probe is not None else 'none', prof.get('name'))]
    res, flagged, kept = {}, [], {}
    for tag, prog, orig in runs:
        d = os.path.join(out, tag)
        lg = os.path.join(d, 'run.log')
        errs = J.errors(lg) if os.path.exists(lg) else ['no run.log']
        if errs:
            lines.append('%-9s: JNext errors: %s' % (tag, '; '.join(errs[:2])))
        npic, nst = captures(d, b0, b1)
        want, rc = b1 - b0 + 1, rcs.get(tag)
        cap = dict(pictures=npic, states=nst, requested=want, exit=rc,
                   complete=npic == want and nst == want and rc in (None, 0) and not errs)
        if not cap['complete']:
            lines.append('%-9s: INCOMPLETE captures: %d of %d pictures, %d of %d machine states%s%s' % (
                tag, npic, want, nst, want, '; JNext exit %s' % rc if rc not in (None, 0) else '',
                '; JNext errors' if errs else ''))
        ims = pictures(d, b0, b1)
        ch, tr = picture_stats(ims, b0, b1)
        up = updates(d, J.start_frame(prog), b0, b1) if probe is not None else []
        st = load_states(d, b0, b1)
        cand, van, attr = analyse(st)
        step = [(f, k) for f, k, box in cand if seen(ims, f, box)]
        van = [(f, box) for f, box in van if seen(ims, f, tuple(max(0, v) for v in box))]
        kept[tag] = ims, st, updates(d, J.start_frame(prog), 0, b1) if probe is not None else []
        res[tag] = dict(changes=len(ch), updates=len(up), transients=tr, step=step, vanish=van, captures=cap,
                        attr=[(f, len(c)) for f, c in attr], step_state_only=len(cand) - len(step))
        per = ' = %.2f a game update' % (len(ch) / len(up)) if up else ''
        lines.append('%-9s: picture changes %d in %d frames%s, game updates %d%s' % (
            tag, len(ch), want, '' if cap['complete'] else ' (%d observed)' % min(npic, nst), len(up), per))
        if tag == 'build' or step or van:
            lines.append('  out of step (sprites and the ULA under them on different frames, seen): %d frames%s%s' % (
                len(step), ' [%s]' % short(['%d %s' % x for x in step], 6) if step else '',
                '; %d more at the frame edge only, not on screen' % res[tag]['step_state_only'] if res[tag]['step_state_only'] else ''))
            lines.append('  figure vanished for one frame: %d%s' % (len(van), ' [%s]' % short([str(f) for f, _ in van]) if van else ''))
        lines.append('  attribute cells changed for one frame and back: %d frames, %d cells%s' % (
            len(attr), sum(len(c) for _, c in attr),
            ' (commonest %s)' % ', '.join('%02X->%02X x%d' % (k[0], k[1], n) for k, n in _pairs(attr)) if attr else ''))
        lines.append('  one-frame picture transients: %d frames%s' % (len(tr), ' [%s]' % short([str(x) for x in tr]) if tr else ''))
        if tag == 'build':
            flagged = sorted({f for f, _ in step} | {f for f, _ in van})
            keep_flagged(d, flagged + [f for f, _ in attr][:20])
            strip(d, flagged or [f for f, _ in attr], os.path.join(out, 'strip.png'))
    rb, ro = res['build'], res.get('original')
    warn = []
    if rb['step']:
        warn.append('%d out-of-step frames' % len(rb['step']))
    if rb['vanish']:
        warn.append('%d vanished figures' % len(rb['vanish']))
    if ro and rb['updates'] and ro['updates'] and rb['changes'] / rb['updates'] > ro['changes'] / ro['updates'] + 0.1:
        warn.append('more picture changes a game update than the original (%.2f against %.2f)' % (
            rb['changes'] / rb['updates'], ro['changes'] / ro['updates']))
    if ro and len(rb['attr']) > len(ro['attr']):
        warn.append('more one-frame attribute changes than the original (%d against %d frames)' % (len(rb['attr']), len(ro['attr'])))
    ims, st, up = kept['build']
    n_sprite, l2 = max([len(g) for _, L, _, g in st if L] or [0]), dict(figures=0)
    l2st = load_layer2(os.path.join(out, 'build'), st)
    if any(L for _, L, _ in l2st):
        l2 = judge_layer2(l2st, ims)
        said = 'no original: what the game itself does is counted'
        if ro and l2['figures']:
            oims, ost, oup = kept['original']
            at, share = aligned([(f, u) for f, _, u in l2st], [(f, u) for f, _, u, _ in ost], up, oup)
            said = 'NOT ALIGNED with the original (%.0f%% of the screen equal): what the game itself does is counted' % (100 * share)
            if share >= 0.9:
                l2 = judge_layer2(l2st, ims, (oims, at))
                off = [g - f for f, g in at.items()]
                said = 'against the original mostly %+d frames away, %.0f%% of the screen equal' % (max(set(off), key=off.count), 100 * share)
        if l2['figures']:
            lines.append('Layer 2  : at most %d figures in a frame (%s)' % (l2['figures'], said))
            lines.append('  out of step with the ULA under them, seen: %d frames%s' % (
                len(l2['step']), ' [%s]' % short(['%d %s' % x for x in l2['step']], 6) if l2['step'] else ''))
            lines.append('  gone and back: %d times%s; %d more not on screen, %d the original does too' % (
                len(l2['lost']), ' [%s]' % short(['%d for %d' % x for x in l2['lost']]) if l2['lost'] else '', l2['unseen'], l2['own']))
            if l2['step']:
                warn.append('%d out-of-step frames on Layer 2' % len(l2['step']))
            if l2['lost']:
                warn.append('figures on Layer 2 gone and back %d times' % len(l2['lost']))
            more = sorted({f for k in ('step', 'lost') for f, _ in l2[k]})
            if more:
                keep_flagged(os.path.join(out, 'build'), more[:20])
                flagged = sorted(set(flagged) | set(more))
                strip(os.path.join(out, 'build'), flagged, os.path.join(out, 'strip.png'))
        rb['layer2'] = l2
    lines.append('figures seen: at most %d in a frame on the sprite layer, %d on Layer 2' % (n_sprite, l2['figures']))
    inc = [t for t in res if not res[t]['captures']['complete']]
    seen_any = any(min(res[t]['captures']['pictures'], res[t]['captures']['states']) for t in res)
    head = ('NOT MEASURED (no frame captured: %s)' % ', '.join(inc) if not seen_any else
            'INCOMPLETE (%s: frames missing or JNext failed): ' % ', '.join(inc) if inc else '')
    if head.startswith('NOT MEASURED'):
        verdict = head
    else:
        none = '0 figures seen: this check proves nothing' if not n_sprite and not l2['figures'] else ''
        verdict = head + '; '.join(x for x in (none, 'WARNING: ' + '; '.join(warn) if warn else '') if x)
        if not none and not warn:
            verdict += 'no flicker found' + (' in the frames captured' if inc else '')
    lines.append('RESULT: %s (warns only)%s' % (verdict,
                                                 '; strip %s' % os.path.join(a.out, 'strip.png') if flagged or rb['attr'] else ''))
    J.result_block(lines, os.path.join(a.out, 'RESULT.txt'))
    json.dump(res, open(os.path.join(a.out, 'flicker.json'), 'w'), indent=1, default=list)
    if not a.keep and not a.reuse:
        for tag, _, _ in runs:
            for x in glob.glob(os.path.join(out, tag, 'f*.*')):
                os.remove(x)
    return 0


def _pairs(attr, n=4):
    from collections import Counter
    c = Counter((a, b) for _, ev in attr for _, a, b in ev)
    return c.most_common(n)


def selfcheck():
    """Synthetic frames: a figure that switches a frame before the ULA under it (out of step), one that
    switches with it (clean), a figure missing for one frame (vanished), an attribute cell blinking."""
    bad = []
    blank = bytes(6912)

    def ula(at=None, val=0xFF, attr=None):
        u = bytearray(blank)
        if at is not None:
            u[at] = val
        if attr is not None:
            u[6144 + attr[0]] = attr[1]
        return bytes(u)

    def spr(x):
        return {(x + i, 8 + j): (255, 255, 255) for i in range(8) for j in range(8)}

    fig = lambda L: [set(L)] if L else []
    # frames 0-3: sprite moves at 1, ULA under it (cell row 1, byte at y=8 x=0..7) changes at 2 -> out of step at 1
    u1 = ula(0x0100 >> 8 << 8 | 0)                       # offset 0x0100 = y 1 in row 0 (cell 0)
    st = [(0, spr(0), blank, fig(spr(0))), (1, spr(2), blank, fig(spr(2))), (2, spr(2), u1, fig(spr(2))),
          (3, spr(2), u1, fig(spr(2)))]
    step, van, attr = analyse(st)
    if [f for f, _, _ in step] != [1]:
        bad.append(('out of step', step))
    st = [(0, spr(0), blank, fig(spr(0))), (1, spr(2), u1, fig(spr(2))), (2, spr(2), u1, fig(spr(2)))]
    if analyse(st)[0]:
        bad.append('clean switch flagged')
    dots = {(x, y): (0, 255, 0) for x in range(0, 200, 5) for y in range(30, 190, 5)}       # 1,280 single pixels, no figure
    got = layer2_figures([{**dots, **spr(40)}])[0][1]
    if [set(spr(40))] != [f for f in got if len(f) >= 64][:1]:
        bad.append(('a figure among many dots', [len(f) for f in got]))
    st = [(0, spr(40), blank, fig(spr(40))), (1, {}, blank, []), (2, spr(40), blank, fig(spr(40)))]
    if [f for f, _ in analyse(st)[1]] != [1]:
        bad.append(('vanish', analyse(st)[1]))
    st = [(0, {}, ula(attr=(5, 0x43)), []), (1, {}, ula(attr=(5, 0x42)), []), (2, {}, ula(attr=(5, 0x43)), [])]
    if analyse(st)[2] != [(1, [(5, 0x43, 0x42)])]:
        bad.append(('attr', analyse(st)[2]))
    if cell_of(0x0100) != 0 or cell_of(0x0020) != 32 or cell_of(6144 + 33) != 33:
        bad.append('cell_of')
    bad += _capture_check() + _layer2_check()
    return bad


def _layer2_check():
    """Runs made up as JNext would leave them (--reuse), the whole command. The figure is white on Layer 2 over the game's own green one on the
    ULA, so losing it is a change of colour only, and the original runs 4 frames behind. Clean: passes and counts the figure. The overlay
    off for one frame, and for ten alternate frames: each named. The same with scenery on Layer 2. The figure gone from the game's
    own screen too, build and original alike: not counted; the build alone: counted. No overlay, or one that never changes: 0
    figures, nothing proved. A sprite's result says nothing about Layer 2. -> failures"""
    import contextlib
    import io
    import tempfile
    from unittest import mock
    from PIL import Image
    bad, white, green, black, red = [], (255, 255, 255), (0, 219, 0), (0, 0, 0), (219, 0, 0)
    alternate = set(range(20, 40, 2))

    def state(path, f, over, own, scenery, machine, still, sprite):
        x0 = 8 if still else 8 + (f // 2) * 2                                      # a step every second frame
        body = [(x0 + i, 80 + j) for j in range(12) for i in range(10)]
        scr, l2 = bytearray(6912), bytearray(b'\xe3' * 49152)
        scr[6144:] = b'\x04' * 768
        pic, im = {}, Image.new('RGB', (320, 256), black)
        if own:
            for x, y in body:
                scr[(y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x >> 3] |= 0x80 >> (x & 7)
                pic[x, y] = green
        if over:
            if scenery:
                l2[100 * 256:] = b'\xc0' * (92 * 256)
                im.paste(red, (32, 132, 288, 224))
            for x, y in body:
                l2[y * 256 + x] = 0xFF
                pic[x, y] = white
        ram = bytearray(0x40000 + 38 * 8192)
        ram[0x14000:0x14000 + 6912] = scr
        ram[0x40000 + 32 * 8192:0x40000 + 38 * 8192] = l2
        nxt = machine == 'next'
        ramp = b''.join((i << 1 | (1 if i & 3 else 0)).to_bytes(2, 'little') for i in range(256)) * 2
        attrs = bytes([40, 40, 0, 0x80]) + bytes(636) if sprite else bytes(640)
        parts = {'manifest.json': json.dumps({'model': {'machine': machine}}), 'state/mmu.json': '{"port_7ffd": 0}',
                 'state/sprites.json': json.dumps({'attributes': attrs.hex()}), 'state/renderer.json': '{}',
                 'state/palette.json': json.dumps({k + '_rgb333': ramp.hex() for k in ('sprite', 'ula', 'layer2')}),
                 'state/layer2.json': json.dumps(dict(active_bank=16, clip_x1=0, clip_x2=255, clip_y1=0, clip_y2=191, enabled=over,
                                                      palette_offset=0, resolution=0, scroll_x=0, scroll_y=0)),
                 'mem/sprite-patterns.bin': b'\xff' * 16384, 'mem/bank5-vram.bin': bytes(scr).ljust(16384, b'\0') if nxt else bytes(16384),
                 'mem/ram.bin': bytes(ram)}
        with J.zipfile.ZipFile(path + '.jns', 'w') as z:
            for k, v in parts.items():
                z.writestr(k, v)
        for (x, y), c in pic.items():
            im.putpixel((32 + x, 32 + y), c)
        im.save(path + '.png')

    def run(name, off=(), scenery=False, gone=(), orig_gone=(), overlay=True, still=False, sprite=False):
        with tempfile.TemporaryDirectory() as d:
            a, b = 14, 43
            for tag, machine in (('build', 'next'), ('original', '48k')):
                os.makedirs(os.path.join(d, tag))
                open(os.path.join(d, tag, 'run.log'), 'w').close()
                for f in range(a - 1, b + 3):
                    g = f if tag == 'build' else f - 4
                    lose = g in (gone if tag == 'build' else orig_gone)
                    state(os.path.join(d, tag, 'f%06d' % f), g, tag == 'build' and overlay and f not in off and not lose, not lose,
                          scenery, machine, still, sprite and tag == 'build')
            prog = os.path.join(d, 'made.nex')
            open(prog, 'wb').write(b'Next' + bytes(508))
            with mock.patch.object(J, 'card', return_value='unused'), contextlib.redirect_stdout(io.StringIO()):
                main([prog, '--original', prog, '--from', str(a), '--frames', str(b - a + 1), '-o', d, '--reuse'])
            text = open(os.path.join(d, 'RESULT.txt')).read()
            return text, [ln for ln in text.splitlines() if ln.startswith('RESULT')][0], json.load(open(os.path.join(d, 'flicker.json')))['build']
    clean, zero = 'no flicker found', '0 figures seen: this check proves nothing'
    for name, kw, want, times in (
            ('clean', {}, clean, []), ('overlay off one frame', dict(off={21}), '1 times', [21]),
            ('overlay off ten alternate frames', dict(off=alternate), '10 times', sorted(alternate)),
            ('scenery on Layer 2, clean', dict(scenery=True), clean, []),
            ('scenery on Layer 2, off one frame', dict(scenery=True, off={21}), '1 times', [21]),
            ('the original loses it too', dict(gone={21}, orig_gone={21}), clean, []), ('only the build loses it', dict(gone={21}), '1 times', [21]),
            ('no overlay', dict(overlay=False), zero, None), ('an overlay that never changes', dict(still=True), zero, None),
            ('a sprite', dict(overlay=False, sprite=True), clean, None)):
        text, r, got = run(name, **kw)
        seen_ = [x[0] for x in got.get('layer2', {}).get('lost', [])]
        if want not in r or (want != clean) is (clean in r) or (want != zero) is (zero in r) or (times is not None and seen_ != times):
            bad.append((name, r, seen_))
        if times is not None and 'mostly +4 frames away' not in text:
            bad.append((name, 'not aligned with the original', text[-400:]))
    return bad


def _capture_check():
    """Missing captures are never a clean run: a middle frame missing (counted), no captures at all (--reuse of an
    empty run: NOT MEASURED), JNext failing (exit 1, nothing written: NOT MEASURED), most frames captured but one
    missing (INCOMPLETE; with no figure in them, 0 figures seen). The command still exits 0 (warns only)."""
    import contextlib
    import io
    import tempfile
    from unittest import mock
    bad = []
    with tempfile.TemporaryDirectory() as d:
        for f in range(10, 20):
            if f != 15:
                for x in ('png', 'jns'):
                    open(os.path.join(d, 'f%06d.%s' % (f, x)), 'w').close()
        if captures(d, 10, 19) != (9, 9):
            bad.append(('missing middle frame counted', captures(d, 10, 19)))
        prog = os.path.join(d, 'synthetic.nex')
        open(prog, 'wb').write(b'Next' + bytes(508))

        def run(argv, **patches):
            with contextlib.ExitStack() as es:
                es.enter_context(mock.patch.object(J, 'card', return_value='unused'))
                for k, v in patches.items():
                    es.enter_context(mock.patch.object(*v) if isinstance(v, tuple) else mock.patch.object(J, k, v))
                out = es.enter_context(contextlib.redirect_stdout(io.StringIO()))
                rc = main([prog, '--from', '10', '--frames', '10', '-o', os.path.join(d, 'o%d' % len(bad))] + argv)
            res = [ln for ln in open(os.path.join(d, 'o%d' % len(bad), 'RESULT.txt')).read().splitlines()
                   if ln.startswith('RESULT')] if os.path.exists(os.path.join(d, 'o%d' % len(bad), 'RESULT.txt')) else []
            return rc, (res or [ln for ln in out.getvalue().splitlines() if ln.startswith('RESULT')] or [''])[-1]
        rc, r = run(['--reuse'])
        if rc != 0 or 'NOT MEASURED' not in r:
            bad.append(('empty --reuse', rc, r))
        rc, r = run([], run_all=mock.Mock(return_value=[1]), launch=mock.Mock())
        if rc != 0 or 'NOT MEASURED' not in r:
            bad.append(('JNext exit 1', rc, r))
        one = lambda dd, a, b: (b - a, b - a)
        rc, r = run(['--reuse'], c=(sys.modules[__name__], 'captures', one),
                    p=(sys.modules[__name__], 'pictures', lambda dd, a, b: {}),
                    s=(sys.modules[__name__], 'load_states', lambda dd, a, b: []))
        if rc != 0 or 'INCOMPLETE' not in r or '0 figures seen' not in r or 'no flicker found' in r:
            bad.append(('one frame missing', rc, r))
    return bad


if __name__ == '__main__':
    raise SystemExit(main())
