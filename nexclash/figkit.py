"""Figure kit, part K1: FigSpec (one per game, read by the kit) and the kit's contract tests T1-T9. No game uses it yet.

The tests run on a made-up game (hookdiff's, with a busy background band, two poses, a second figure and the paths the
sprite faults came from) and a model kit that writes the sprite layer the way the shared kit will: reset hides all 128
records and sets the clip window; add shows a figure (sprite numbers in call order, images to the back pattern half);
end hides what was shown last frame and not this one; R is set as the original would leave it. Each test passes on
the model kit and fails on its negative (one fault each, the fault rows the kit exists for):

  T1 hide on every path (a frame that draws no figure)      negative: no end-of-frame hide
  T2 depth: the later-drawn figure in front, NR 0x15 bit 6  negative: sprites numbered in reverse
  T3 solid inside the mask over busy ink                    negative: holes left transparent (OR / XOR look)
  T4 clip to the play area (cells with ink = paper)         negative: clip window not set
  T5 outline default and toggle, same layout; X past 255;   negatives: default off, layout moved, X bit 8 dropped,
     clip window units over the border                                 display units over the border
  T6 set-up over 128 junk records: none shown               negative: hides only its own range
  T7 never a pattern written while a shown sprite uses it   negative: upload to the front half
  T8 R and IFF at every game point as the original's        negatives: no R restore; DI left on
  T9 cost per figure within FigSpec.budget, pace >= 0.96    negative: a slow kit

The picture test compares what is visible: the original's ULA ink (hookdiff.ink: ink = paper is not visible) against
the build's ULA with the sprite layer over it. hookdiff's own check runs on T4 and T6 as a second opinion (on T1's
frames that draw no figure it loses the lockstep, so the picture test alone decides there).
"""

from dataclasses import dataclass

from . import figoutline, hooklib
from . import hookdiff as hd

FORMATS = ('1bpp',)                          # pattern source formats the kit reads (one byte a row; more with K2)
INK, PAPER, CLEAR = 0x00, 0xFF, 0xE3         # 8-bit pattern indexes: ink, paper (solid), transparent (NR 0x4B reset)
PACE_MIN = 0.96                               # the owner's minimum, 2026-12-22, flat, compared unrounded


@dataclass
class FigSpec:
    """What the kit reads for one game. Addresses are the game's own; nothing here names a game."""
    pattern: int = 0                 # address of the figure's pattern rows
    fmt: str = '1bpp'                # FORMATS
    rows: int = 8                    # rows a figure
    mask: object = 'shape'           # an address (the game's mask rows) or 'shape' (built from the figure)
    mirror: int = 0                  # attribute 2 bits: 8 X mirror, 4 Y mirror, 2 rotate
    row_dir: str = 'down'            # 'down' or 'up': the game's row table may be upside down
    boxes: tuple = ()                # (x0, y0, x1, y1) boxes the game draws over figures (messages, bubbles)
    depth: str = 'order'             # 'order': later drawn in front; 'sort': the game's own sort list
    see_through: bool = False        # a figure the original shows through (default off: solid inside the mask)
    outline: object = None           # figoutline.KINDS; on by default for single-colour sprites (owner 2026-12-22)
    sprites: tuple = (0, 8)          # first sprite number, count
    budget: int = 6500               # T-states a figure, the kit's own work
    play: tuple = (0, 0, 255, 191)   # the play-area box in display pixels: the clip window
    over_border: bool = False        # sprites over the border (NR 0x15 bits 1 and 5): clip X in units of two dots

    def problems(self):
        """-> [what is wrong with the spec]"""
        bad = []
        if self.fmt not in FORMATS:
            bad.append('format %r: one of %s' % (self.fmt, ', '.join(FORMATS)))
        if not (isinstance(self.mask, int) or self.mask == 'shape'):
            bad.append('mask: an address or \'shape\'')
        if self.mirror & ~0x0E:
            bad.append('mirror: attribute 2 bits 8, 4 and 2 only')
        if self.row_dir not in ('down', 'up'):
            bad.append('row_dir: down or up')
        if self.depth not in ('order', 'sort'):
            bad.append('depth: order or sort')
        if not isinstance(self.see_through, bool):
            bad.append('see_through: True or False')
        if self.outline not in figoutline.KINDS:
            bad.append('outline: one of %s (on by default for single-colour sprites; say which in the A1 notes)' % '|'.join(figoutline.KINDS))
        first, count = self.sprites
        if not (0 <= first < 128 and count >= 1 and first + count <= 128):
            bad.append('sprites: first 0-127 and a count that fits in 128 records')
        if self.budget <= 0:
            bad.append('budget: T-states a figure, above 0')
        for b in (self.play,) + tuple(self.boxes):
            if not (0 <= b[0] <= b[2] <= 255 and 0 <= b[1] <= b[3] <= 191):
                bad.append('box %s: x0 <= x1 in 0-255, y0 <= y1 in 0-191' % (b,))
        return bad

    def outline_on(self):
        """The default build's outline: on for mask and shape, off for none (the figures contrast)."""
        return self.outline in ('mask', 'shape')

    def toggle(self, other):
        """The NAME_outputs.json "toggles" entry for the other build (figoutline's menu line for this default)."""
        return figoutline.toggle(other) if self.outline_on() else figoutline.toggle_on(other)

    def clip(self):
        """NR 0x19's four bytes for the play box (in units of two dots across the wide area over the border)."""
        x0, y0, x1, y1 = self.play
        if self.over_border:
            return (x0 + 32) // 2, (x1 + 31) // 2, y0 + 32, y1 + 32
        return x0, x1, y0, y1


# ------------------------------------------------------------------ patterns

def image(rows, mask=None, outline=False, see_through=False, off=1, ring=PAPER):
    """A 16 x 16 8-bit pattern from 1bpp rows: ink, paper inside the mask (holes stay solid unless see_through), the
    1-pixel outline in ring (the game's one outline colour) round it; the figure at (off, off) whatever the outline, so the
    toggle keeps the layout. A game mask's own surround is no body: it is trimmed off (figoutline.trim())"""
    own = mask is not None
    mask = mask or [0xFF] * len(rows)
    px = [CLEAR] * 256
    bits = lambda bs: {(u, v) for v, r in enumerate(bs) for u in range(8) if r >> (7 - u) & 1}     # noqa: E731
    inside = bits(rows) | bits(mask[:len(rows)])
    if own:
        inside = figoutline.trim(bits(rows), inside)[0]
    for v, r in enumerate(rows):
        for u in range(8):
            if (u, v) in inside:
                px[(off + v) * 16 + off + u] = INK if r >> (7 - u) & 1 else (CLEAR if see_through else PAPER)
    if outline:
        for u, v in figoutline.outline(inside):
            if 0 <= off + u < 16 and 0 <= off + v < 16:
                px[(off + v) * 16 + off + u] = ring
    return bytes(px)


def solid_problems(spec, images, masks, off=1):
    """G1: no transparent pixel inside a figure's mask (unless the spec says see-through). -> [problem]"""
    if spec.see_through:
        return []
    bad = []
    for k, (img, mask) in enumerate(zip(images, masks)):
        n = sum(1 for v, m in enumerate(mask) for u in range(8)
                if m >> (7 - u) & 1 and img[(off + v) * 16 + off + u] == CLEAR)
        if n:
            bad.append('image %d: %d transparent pixel(s) inside the mask (see-through)' % (k, n))
    return bad


def layout_problems(default, toggle, spec, off=1):
    """T5: the outline toggle changes only the outline: same length, same bytes outside the images, and inside them only
    the ring round the mask (paper <-> transparent); the default carries the outline when the spec says it is on.
    default / toggle: (memory, [image addresses]). -> [problem]"""
    (dm, di), (tm, ti) = default, toggle
    bad = []
    if len(dm) != len(tm) or di != ti:
        return ['the toggle build has another length or image table']
    spans = [range(a, a + 256) for a in di]
    stray = [a for a in range(len(dm)) if dm[a] != tm[a] and not any(a in s for s in spans)]
    if stray:
        bad.append('the toggle build differs outside the images at %d byte(s), first 0x%04X' % (len(stray), stray[0]))
    for a in di:
        for i in range(256):
            x, y = dm[a + i], tm[a + i]
            if x != y and {x, y} != {PAPER, CLEAR}:
                bad.append('image at 0x%04X pixel (%d, %d): %02X / %02X, not the outline ring' % (a, i % 16, i // 16, x, y))
                break
    ring = sum(1 for a in di for i in range(256) if dm[a + i] == PAPER and tm[a + i] == CLEAR)
    gone = sum(1 for a in di for i in range(256) if dm[a + i] == CLEAR and tm[a + i] == PAPER)
    if spec.outline_on() and (gone or not ring):
        bad.append('outline %s: the default build has no outline (the toggle has it)' % spec.outline)
    if not spec.outline_on() and ring:
        bad.append('outline none: the default build has an outline')
    return bad


# ------------------------------------------------------------------ the made-up game

BG, POSES, BFIG = 0xAA, (0xC3, 0x99), 0x3C
BAND = range(96, 112)                       # the busy background band the figures move over
LOOP, PLOT, PLOTB, WIPE = 0x8007, 0x8800, 0x8880, 0x88C0


def fig_game(two=False, gap=False, inkpaper=False, wide=False):
    """hookdiff's made-up game (row table, mover) with a new main loop: HALT, then the figure plotter (it erases with the
    background and draws one of two poses with holes), a second figure drawn after it at column 12 (two), frames
    150-169 that wipe the figure and draw none (gap); cells with ink = paper right of column 19 (inkpaper); the mover
    going to column 30 (wide: X past 255). -> (memory, {name: game point})"""
    mem = hd.made_up_game()
    for y in BAND:
        a = 0x4000 | (y & 7) << 8 | (y & 0x38) << 2 | (y & 0xC0) << 5
        mem[a:a + 32] = [BG] * 32
    if inkpaper:
        for row in (12, 13):
            mem[hd.ATTR + 32 * row + 20:hd.ATTR + 32 * row + 32] = [0x3F] * 12
    if wide:
        mem[0x8900 + 14] = 31                                          # the mover's last column + 1
    w = lambda a: (a & 255, a >> 8)                                     # noqa: E731
    m = hd._Asm(mem)
    m.org(0x8000).emit(0xF3, 0x31, 0x00, 0xFF, 0xED, 0x56, 0xFB).label('loop').emit(0x76, 0x00, 0x00)
    if gap:
        m.emit(0x3A, *w(hd.CNT), 0xFE, 150, 0x38, ('rel', 'draw'), 0xFE, 170, 0x30, ('rel', 'draw'),
               0xCD, WIPE & 255, WIPE >> 8, 0x18, ('rel', 'after'))
    m.label('draw').emit(0xCD, PLOT & 255, PLOT >> 8).label('ret_a')
    m.label('after')
    if two:
        m.emit(0xCD, PLOTB & 255, PLOTB >> 8).label('ret_b')
    m.emit(0xCD, 0x00, 0x89, 0x18, ('rel', 'loop'))
    m.org(WIPE).emit(0x3A, *w(hd.OLDY), 0x4F, 0x3A, *w(hd.OLDX), 0x47, 0x3E, BG, 0xCD, 0x40, 0x88, 0xC9)
    m.org(PLOT).emit(0xCD, WIPE & 255, WIPE >> 8,
                     0x3A, *w(hd.POSY), 0x32, *w(hd.OLDY), 0x4F, 0x3A, *w(hd.POSX), 0x32, *w(hd.OLDX), 0x47,
                     0x3A, *w(hd.CNT), 0xE6, 0x04, 0x3E, POSES[0], 0x28, 0x02, 0x3E, POSES[1], 0xCD, 0x40, 0x88, 0xC9)
    m.org(PLOTB).emit(0x06, 12, 0x0E, 100, 0x3E, BFIG, 0xCD, 0x40, 0x88, 0xC9)
    mem = m.done()
    points = {'loop': LOOP + 3, 'ret_a': m.labels['ret_a']}
    if two:
        points['ret_b'] = m.labels['ret_b']
    return mem, points


def figures(two=False):
    """The made-up game's figures as the engine would hand them to the kit: hook site, X / Y sources, poses."""
    out = [{'site': PLOT, 'x': ('mem', hd.POSX), 'y': ('mem', hd.POSY), 'pose': ('mem', hd.CNT, 0x04), 'rows': POSES}]
    if two:
        out.append({'site': PLOTB, 'x': ('col', 12), 'y': ('row', 100), 'pose': None, 'rows': (BFIG,)})
    return out


# ------------------------------------------------------------------ the model kit

KIT, KV, IMG = 0xA000, 0xA700, 0xB000
KV_INIT, KV_R, KV_ADDED, KV_SHOWN, KV_POSE, KV_FRONT = KV, KV + 1, KV + 8, KV + 16, KV + 24, KV + 32
FAULTS = {'nohide', 'reverse', 'see', 'noclip', 'nooutline', 'shift', 'nowrap', 'clipunits', 'own', 'front', 'nor', 'di',
          'slow'}


def kit_build(mem, spec, figs, faults=(), deltas=None):
    """The game with the model kit: each figure's routine replaced by an add, the loop's HALT by end + HALT.
    -> (memory, [image addresses], {entry name: address})"""
    faults = set(faults)
    assert faults <= FAULTS, faults - FAULTS
    deltas = deltas or {}
    b = list(mem)
    w = lambda a: (a & 255, a >> 8)                                     # noqa: E731
    first, count = spec.sprites
    outline = spec.outline_on() != ('nooutline' in faults)
    imgs = []
    for i, f in enumerate(figs):
        for p in range(2):
            rows = [f['rows'][p % len(f['rows'])]] * spec.rows
            a = IMG + 256 * (2 * i + p)
            b[a:a + 256] = image(rows, outline=outline, see_through=spec.see_through or 'see' in faults,
                                 off=0 if 'shift' in faults else 1)
            imgs.append(a)
        b[KV_POSE + i], b[KV_FRONT + i] = 0xFF, 2 * i + 1
    b[KV_INIT] = 0
    m = hd._Asm(b)
    entries = {}

    def r_in():
        m.emit(0xF5, 0xED, 0x5F, 0x32, *w(KV_R), 0xF1)

    def r_set(name, pose=None):     # KV_R+1 = bit 7 of the entry R, entry R + delta (the original's M1s differ by pose)
        if 'nor' not in faults:
            d0, d1 = deltas.get(name, (0, 0))
            m.emit(0x3A, *w(KV_R), 0xE6, 0x80, 0x47)
            m.emit(*((0x3A, *w(pose), 0xB7) if pose else ()), 0x3E, d0, 0x28, 0x02, 0x3E, d1, 0x4F)
            m.emit(0x3A, *w(KV_R), 0x81, 0xE6, 0x7F, 0xB0, 0x32, *w(KV_R + 1))

    def r_out():
        if 'nor' not in faults:
            m.emit(0x3A, *w(KV_R + 1), 0xED, 0x4F)

    m.org(KIT).label('reset')
    lo, hi = (first, first + count) if 'own' in faults else (0, 128)
    m.emit(0x3E, lo).label('rl').emit(0xED, 0x92, 0x34, 0xED, 0x91, 0x38, 0x00, 0x3C, 0xFE, hi & 255, 0x20, ('rel', 'rl'))
    if 'noclip' not in faults:
        c = (spec.play[0], spec.play[2], spec.play[1], spec.play[3]) if 'clipunits' in faults else spec.clip()
        m.emit(0xED, 0x91, 0x1C, 0x02, *[x for v in c for x in (0xED, 0x91, 0x19, v)])
    m.emit(0xED, 0x91, 0x15, 0x01 | (0x22 if spec.over_border else 0), 0x3E, 0x01, 0x32, *w(KV_INIT), 0xC9)
    for i, f in enumerate(figs):
        n = first + (count - 1 - i if 'reverse' in faults else i)
        name = 'add%d' % i
        entries[name] = m.at
        r_in()
        if 'di' in faults:
            m.emit(0xF3)
        m.emit(0xC5, 0xD5, 0xE5, 0x3A, *w(KV_INIT), 0xB7, 0xCC, 'reset')
        if 'slow' in faults:
            m.emit(0x06, 0x00, 0x10, 0xFE, 0x06, 0x00, 0x10, 0xFE)
        if f['pose']:
            m.emit(0x3A, *w(f['pose'][1]), 0xE6, f['pose'][2], 0x28, 0x02, 0x3E, 0x01)
        else:
            m.emit(0xAF)
        m.emit(0x21, *w(KV_POSE + i), 0xBE, 0x28, ('rel', 'same%d' % i), 0x77, 0xC6, (IMG >> 8) + 2 * i, 0x57,
               0x3A, *w(KV_FRONT + i))
        if 'front' not in faults:
            m.emit(0xEE, 0x01)                                          # the back half: the one not shown
        m.emit(0x32, *w(KV_FRONT + i), 0x01, 0x3B, 0x30, 0xED, 0x79, 0x62, 0x2E, 0x00, 0x01, 0x5B, 0x00, 0xED, 0xB3)
        m.label('same%d' % i)
        if f['x'][0] == 'mem':
            m.emit(0x3A, *w(f['x'][1]), 0x6F, 0x26, 0x00, 0x29, 0x29, 0x29, 0x11, 31, 0x00, 0x19)
        else:
            m.emit(0x21, *w(f['x'][1] * 8 + 31))
        m.emit(0xED, 0x91, 0x34, n, 0x7D, 0xED, 0x92, 0x35)
        m.emit(*((0x3A, *w(f['y'][1]), 0xC6, 31) if f['y'][0] == 'mem' else (0x3E, f['y'][1] + 31)), 0xED, 0x92, 0x36)
        m.emit(*((0x3E, 0x00) if 'nowrap' in faults else (0x7C, 0xE6, 0x01)), 0xF6, spec.mirror, 0xED, 0x92, 0x37)
        m.emit(0x3A, *w(KV_FRONT + i), 0xF6, 0x80, 0xED, 0x92, 0x38, 0x3E, 0x01, 0x32, *w(KV_ADDED + i))
        r_set(name, KV_POSE + i)
        m.emit(0xE1, 0xD1, 0xC1)
        r_out()
        m.emit(0xC9)
    entries['end'] = m.at
    r_in()
    m.emit(0xF5, 0xC5, 0x3A, *w(KV_INIT), 0xB7, 0xCC, 'reset')
    if 'nohide' not in faults:
        for i in range(len(figs)):
            n = first + (count - 1 - i if 'reverse' in faults else i)
            m.emit(0x3A, *w(KV_ADDED + i), 0xB7, 0x20, ('rel', 'keep%d' % i), 0x3A, *w(KV_SHOWN + i), 0xB7,
                   0x28, ('rel', 'next%d' % i), 0xED, 0x91, 0x34, n, 0xED, 0x91, 0x38, 0x00, 0xAF, 0x32, *w(KV_SHOWN + i),
                   0x18, ('rel', 'next%d' % i)).label('keep%d' % i).emit(
                0xAF, 0x32, *w(KV_ADDED + i), 0x3C, 0x32, *w(KV_SHOWN + i)).label('next%d' % i)
    r_set('end')
    m.emit(0xC1)
    r_out()
    m.emit(0xF1, 0x76, 0xC3, *w(LOOP + 3))
    assert m.at < KV
    m.done()
    for i, f in enumerate(figs):
        b[f['site']:f['site'] + 3] = [0xC3, *w(entries['add%d' % i])]
    b[LOOP:LOOP + 3] = [0xC3, *w(entries['end'])]
    return b, imgs, entries


def _isolated_r(mem, site, until, build, pokes=()):
    """R after running one site alone (its own M1s from R = 0x10)."""
    side = hd.flat_build(mem) if build else hd.flat_original(mem)
    R, m = side.R, side.mem
    for a, v in pokes:
        m[a] = v
    m[0xFDFE], m[0xFDFF] = 0x00, 0x7F                                   # a return address no game point uses
    R[24], R[12], R[15] = site, 0xFDFE, 0x10
    for _ in range(200000):
        pc = R[24]
        if pc == until:
            return R[15]
        if m[pc] == 0x76:
            R[24] = pc + 1
            continue
        side.sim.opcodes[m[pc]]()
    raise RuntimeError('model kit calibration: 0x%04X never reached 0x%04X' % (site, until))


def calibrated(mem, spec, figs, faults=()):
    """kit_build with each entry's R delta measured: the site run alone on the game and on the build, each pose."""
    b, imgs, entries = kit_build(mem, spec, figs, faults)
    deltas = {}

    def fix(site, until, pokes=()):
        f = hooklib.r_check(_isolated_r(mem, site, until, False, pokes), _isolated_r(b, site, until, True, pokes))
        return 0 if f in (None, 'bit 7') else f
    for i, f in enumerate(figs):
        pk = [((f['pose'][1], v),) for v in (0, f['pose'][2])] if f['pose'] else [(), ()]
        deltas['add%d' % i] = (fix(f['site'], 0x7F00, pk[0]), fix(f['site'], 0x7F00, pk[1]))
    deltas['end'] = (fix(LOOP, LOOP + 3),) * 2
    return kit_build(mem, spec, figs, faults, deltas)


# ------------------------------------------------------------------ running and the checks

class WatchSprites(hd.Sprites):
    """The sprite layer, noting each pattern byte written into a pattern a shown sprite uses (two poses in a frame)."""

    def __init__(self):
        super().__init__()
        self.torn = []

    def port(self, port, v):
        if port & 0xFF == 0x5B:
            slot = self.pidx >> 8
            if any(a[3] & 0x80 and a[3] & 63 == slot for a in self.attrs):
                self.torn.append(slot)
        super().port(port, v)


def visible(side):
    """{(x, y)} of visible ink: the ULA's (ink = paper hidden), with the sprite layer over it on a build."""
    scr = side.screen()
    ula = hd.pixels(hd.ink(scr))
    if not side.build:
        return ula, set()
    side.sync_nr()
    spr, nr = side.sprites, side.st['nr']
    shown = spr.render(nr)
    if not shown:
        return ula, set()
    tr = nr.get(0x4B, CLEAR)
    inkonly = spr.copy()
    inkonly.pattern = bytearray(tr if v == PAPER else v for v in spr.pattern)
    ink = {p for p, n in inkonly.render(nr).items() if shown[p] == n}     # ink of the sprite on top there
    return (ula - set(shown)) | ink, set(shown)


def run(side, frames, points=(), steps=4_000_000):
    """Run one side `frames` HALTs. -> {pics: [(visible ink, sprite pixels)], nr15: [...], points: [(pc, R, IFF)],
    kit_t: [T in the kit a frame], adds: [figures added a frame], ints: interrupts taken}"""
    R, mem, ops = side.R, side.mem, side.sim.opcodes
    out = {'pics': [], 'nr15': [], 'points': [], 'kit_t': [0], 'adds': [0], 'ints': 0}
    pts = set(points)
    adds = set()
    if side.build:
        adds = {a for n, a in side.entries.items() if n.startswith('add')}
    n = 0
    while len(out['pics']) < frames:
        n += 1
        if n > steps:
            out['stopped'] = 'step limit at 0x%04X' % R[24]
            break
        pc = R[24]
        if pc in pts:
            out['points'].append((pc, R[15], R[26]))
        if pc in adds:
            out['adds'][-1] += 1
        if mem[pc] == 0x76:
            if not R[26]:
                out['stopped'] = 'HALT with interrupts off at 0x%04X' % pc
                break
            out['pics'].append(visible(side))
            out['nr15'].append(side.st['nr'].get(0x15, 0) if side.build else 0)
            out['kit_t'].append(0)
            out['adds'].append(0)
            side.cyc = side.next_int
            R[24] = pc + 1
        else:
            t0 = R[25]
            ops[mem[pc]]()
            if side.build and KIT <= pc < KV:
                out['kit_t'][-1] += R[25] - t0
            side.cyc += R[25] - t0
        if side.cyc >= side.next_int:
            side.next_int += hd.FRAME_T
            out['ints'] += 1
            if R[26]:
                hd.take_int(R, mem)
    return out


def picture_problems(o, b, outline=False):
    """The two-way picture test, frame by frame: ink the build shows that the original does not (stale, see-through,
    junk, wrong depth) and ink the original shows that the build hides (missing, wrong depth). With an outline, ink
    under the edge of a sprite's opaque area may be hidden. -> [problem]"""
    bad = []
    for f, ((oi, _), (bi, shown)) in enumerate(zip(o['pics'], b['pics'])):
        extra, hidden = bi - oi, oi - bi
        if outline and hidden:
            hidden = {p for p in hidden if not (p in shown and any(
                (p[0] + dx, p[1] + dy) not in shown for dx in (-1, 0, 1) for dy in (-1, 0, 1)))}
        if extra or hidden:
            bad.append('frame %d: %d pixel(s) of ink the original does not show, %d it shows hidden' % (f, len(extra), len(hidden)))
    for name, r in (('original', o), ('build', b)):
        if r.get('stopped'):
            bad.append('%s stopped: %s' % (name, r['stopped']))
    if len(o['pics']) != len(b['pics']):
        bad.append('frames: original %d, build %d' % (len(o['pics']), len(b['pics'])))
    return bad[:3] + (['... %d frame(s) in all' % len(bad)] if len(bad) > 3 else [])


def depth_problems(b):
    """G3: NR 0x15 bit 6 clear (sprite 0 at the back, a higher number in front) in every frame."""
    bad = [f for f, v in enumerate(b['nr15']) if v & 0x40]
    return ['NR 0x15 bit 6 set in %d frame(s), first %d' % (len(bad), bad[0])] if bad else []


def register_problems(o, b):
    """G6: R (bit 7 too) and IFF at each game point, in order, as the original's. -> [problem]"""
    bad = []
    for k, (x, y) in enumerate(zip(o['points'], b['points'])):
        if x[0] != y[0]:
            bad.append('game point %d: original at 0x%04X, build at 0x%04X' % (k, x[0], y[0]))
        elif x[1] != y[1] or x[2] != y[2]:
            bad.append('game point %d at 0x%04X: R %02X / %02X, IFF %d / %d' % (k, x[0], x[1], y[1], x[2], y[2]))
        if len(bad) >= 3:
            break
    if len(b['points']) < len(o['points']):
        bad.append('the build reached %d of %d game points' % (len(b['points']), len(o['points'])))
    return bad


def cost_problems(o, b, spec):
    """G7: the kit's own T-states a figure each frame (set-up frame apart) within spec.budget; pace (the original's
    interrupts over the build's for the same frames) at least PACE_MIN. -> ([problem], worst T a figure)"""
    per = [t / max(a, 1) for t, a in zip(b['kit_t'][2:], b['adds'][2:])]
    worst = max(per, default=0)
    bad = []
    if worst > spec.budget:
        bad.append('kit cost %d T a figure, budget %d' % (worst, spec.budget))
    pace = o['ints'] / max(b['ints'], 1)
    if pace < PACE_MIN:
        bad.append('pace %.2f below %.2f' % (pace, PACE_MIN))
    return bad, worst


# ------------------------------------------------------------------ the contract tests

def _sides(game, kit, junk=False):
    o = hd.flat_original(game)
    b = hd.flat_build(kit[0])
    b.R[24] = 0x8000
    b.entries = kit[2]
    b.st['sprites'] = WatchSprites()
    if junk:                                                        # what a loader or a menu left: 128 shown records
        spr = b.st['sprites']
        spr.pattern[63 * 256:64 * 256] = bytes([INK]) * 256
        for n in range(128):
            spr.attrs[n] = [32 + (n * 37) % 240, 32 + (n * 23) % 176, 0, 0x80 | 63, 0]
    return o, b


def contract(test, faults=(), frames=None):
    """One contract test on the made-up game and the model kit with `faults`. -> [problem] (empty: the contract holds)"""
    opts = {'T1': dict(gap=True), 'T2': dict(two=True), 'T4': dict(inkpaper=True), 'T5x': dict(wide=True),
            'T5c': dict(inkpaper=True)}.get(test, {})
    spec = FigSpec(outline='shape' if test.startswith('T5') else 'none',
                   play=(0, 0, 159, 191) if test in ('T4', 'T5c') else (0, 0, 255, 191), over_border=test == 'T5c')
    if spec.problems():
        return spec.problems()
    game, points = fig_game(**opts)
    figs = figures(two=opts.get('two', False))
    kit = calibrated(game, spec, figs, faults)
    if test == 'T5':                                                # the toggle build: the other outline, same layout
        dflt = set(faults) - {'shift'}
        dflt, other = calibrated(game, spec, figs, dflt), calibrated(game, spec, figs, (dflt ^ {'nooutline'}) | (set(faults) & {'shift'}))
        return layout_problems((dflt[0], dflt[1]), (other[0], other[1]), spec)
    frames = frames or {'T1': 190, 'T5x': 250, 'T9': 40}.get(test, 140)
    o, b = _sides(game, kit, junk=test == 'T6')
    ro, rb = run(o, frames, points.values()), run(b, frames, points.values())
    if test == 'T7':
        torn = b.st['sprites'].torn
        return ['%d pattern byte(s) written into a shown sprite\'s pattern (slot %d first)' % (len(torn), torn[0])] if torn else []
    if test == 'T8':
        return register_problems(ro, rb)
    if test == 'T9':
        return cost_problems(ro, rb, spec)[0]
    bad = picture_problems(ro, rb, outline=spec.outline_on())
    if test == 'T2':
        bad += depth_problems(rb)
    if test == 'T3':
        bad += solid_problems(spec, [bytes(kit[0][a:a + 256]) for a in kit[1]], [[0xFF] * 8] * len(kit[1]))
    return bad


NEGATIVES = {'T1': ['nohide'], 'T2': ['reverse'], 'T3': ['see'], 'T4': ['noclip'], 'T5': ['nooutline', 'shift'],
             'T5x': ['nowrap'], 'T5c': ['clipunits'], 'T6': ['own'], 'T7': ['front'], 'T8': ['nor', 'di'], 'T9': ['slow']}
HOOKDIFF_TOO = ('T4', 'T6')      # T1's frame path that draws no figure: hookdiff loses the lockstep there


def hookdiff_view(test, faults=()):
    """hookdiff's own check on the same game and kit: its verdict (a second opinion; blind spots said by the caller)."""
    spec = FigSpec(outline='none', play=(0, 0, 159, 191) if test == 'T4' else (0, 0, 255, 191))
    game, _ = fig_game(inkpaper=test == 'T4')
    kit = calibrated(game, spec, figures(), faults)
    o, b = _sides(game, kit, junk=test == 'T6')
    return hd.check(o, b, 140 if test == 'T4' else 40, samples=0, warm=20)['verdict']


def selfcheck():
    """Every contract test passes on the model kit and fails on each of its negatives; the spec checks itself; hookdiff
    agrees where it can see the fault. -> [problem]"""
    bad = []
    spec = FigSpec(outline='mask')
    if spec.problems():
        bad.append('a good spec: %s' % spec.problems())
    wrong = FigSpec(outline=None, sprites=(120, 9), mask=1.5, play=(10, 0, 5, 191))
    if len(wrong.problems()) != 4:
        bad.append('a wrong spec: %d problem(s) found, wanted 4 (%s)' % (len(wrong.problems()), wrong.problems()))
    if list(FigSpec(outline='none').toggle('x')) != [figoutline.MENU_ON] or list(spec.toggle('x')) != [figoutline.MENU]:
        bad.append('the toggle entry does not follow the outline default')
    if FigSpec(play=(0, 0, 159, 191), over_border=True).clip() != (16, 95, 32, 223):
        bad.append('clip window over the border not in units of two dots')
    # a game mask whose surround goes round the corners: the image has the 1-pixel outline, the toggle none
    rows, mask = [0, 0, 0x18, 0x24, 0x24, 0x18, 0, 0], [0, 0x3C, 0x7E, 0x7E, 0x7E, 0x7E, 0x3C, 0]
    on, off_ = image(rows, mask, outline=True, ring=0x55), image(rows, mask)
    ring = {(i % 16 - 1, i // 16 - 1) for i in range(256) if on[i] == 0x55}
    body = {(i % 16 - 1, i // 16 - 1) for i in range(256) if off_[i] != CLEAR}
    if ring != figoutline.outline(body) or body != {(3, 2), (4, 2), (3, 5), (4, 5)} | {(x, y) for x in range(2, 6) for y in (3, 4)}:
        bad.append('a mask surround is not trimmed to the 1-pixel outline: %s' % sorted(ring))
    for test, negs in NEGATIVES.items():
        got = contract(test)
        if got:
            bad.append('%s on the model kit: %s' % (test, '; '.join(got[:2])))
        for neg in negs:
            if not contract(test, [neg]):
                bad.append('%s negative %s: not caught' % (test, neg))
    for test in HOOKDIFF_TOO:
        good, fault = hookdiff_view(test), hookdiff_view(test, NEGATIVES[test])
        if good != 'PASS':
            bad.append('hookdiff on %s with the model kit: %s, wanted PASS' % (test, good))
        if fault != 'FAULT':
            bad.append('hookdiff on %s negative %s: %s, wanted FAULT' % (test, NEGATIVES[test][0], fault))
    return bad


if __name__ == '__main__':
    import sys
    problems = selfcheck()
    print('\n'.join(problems) or 'figkit selfcheck: OK')
    sys.exit(1 if problems else 0)
