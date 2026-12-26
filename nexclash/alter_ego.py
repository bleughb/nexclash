"""Alter Ego (RetroSouls, 2011, 128K) - engine 'alter_ego': the walker, his alter ego, the skulls and the items as hardware
sprites. Facts and design: games/alter_ego.md; hooks: asm/alter_ego_hooks.asm; the game's places: docs/sites/alter_ego.json
(no address stands here).

The game ORs its figures into a back buffer and copies the buffer to the screen once every two frames. The build empties the
figures' graphics (the plotters keep their time and draw nothing; the panel draws its two icons from copies) and takes the
figures' places from the game's own variables at the end of the draw list. The next copy shows them half way from their
places before, the second frame of the pass at their places: 2 pixels a pass become 1 pixel a frame. The 33 pictures are made
here from the game's graphics: the ink in one fixed colour a figure type, black inside its body, a black outline of one pixel.

verify() replays the recording twice: the original, then the game with its graphics emptied (no instruction is added, so
the recording's input fits both). At every pass the two games' memory is the same but for the buffer, the view and the
patches; at every hook site the patched code runs beside the original's from the same state; and at every pass the build's
picture (its own screen with the sprite layer over it) is compared with the original's screen, pixel by pixel.
"""
import collections
import copy
import hashlib
import json
import os
import zlib

from . import enginekit, figmask, figoutline, hooklib, hwaddr, joystick, runchecks, scenerypaint, seethrough, sitetable

ENGINE = RECORD_NAME = 'alter_ego'
T = sitetable.load(ENGINE)
S = T.site
RAM = hwaddr.BANK_SIZE
SCREEN, ATTR = hwaddr.SCREEN, hwaddr.ATTR
AREA, TAIL = S('local.hook.area'), S('start.tail')
AREA_END = AREA + 0x330         # not-address: the free area's length (to the first room's data)
BUF, BUF_LEN = S('buffer.base'), 0xC41          # not-address: what the game's own clear empties
COPY, STARS, LAST = S('local.pass.copy'), S('local.pass.stars'), S('local.pass.last')
CLEAR, BUILD = S('local.clear.copy'), S('local.room.build')
FULLY = STARS + 3               # the instruction after the second half's hook: the pass's picture is complete
ICONS = (S('local.panel.walker') + 1, S('local.panel.ego') + 1)
SITES = {COPY: ('e_show', 'show', S('copier.entry')), STARS: ('e_full', 'full', S('local.stars.erase')),
         LAST: ('e_take', 'take', S('local.stars.draw')), CLEAR: ('hide_sprites', 'hide', S('copier.entry')),
         BUILD: ('e_clear', 'clear', S('local.buffer.clear'))}
# where a hook's CALL and the original's are compared: past the code that loads the registers a hook leaves changed (B, C, D, E, H, L)
MEET = {COPY: STARS - 1, STARS: LAST, LAST: LAST + 3, CLEAR: CLEAR + 6, BUILD: BUILD + 3}
INTERIORS = tuple(a + k for a in SITES for k in (1, 2))
CMP = [i for i in hooklib.CMP if i not in (hooklib.A, hooklib.F)]   # A and F are loaded by each hooked routine's first lines
BIG, SMALL, ITEMS = S('local.big.table'), S('local.small.table'), S('local.item.table')
PX, STATE, MOVING, LASTDIR = (S('local.player.' + n) for n in ('x', 'state', 'moving', 'last'))
MIRROR, BLINK, PICTURE = S('local.ego.mirror'), S('local.ego.blink'), S('local.picture')
SHIFTS = S('local.gfx.shifts')
ROOM, STARTAB = S('local.room.picture'), S('local.star.table')
SETUP_ORG = 0xD000              # not-address: the loader stub's setup origin
STUB = 10                       # not-address: z80tonex.STUB_BANK, which the game never reads
PATS, RAW = 0x2000, 0x3200      # not-address: offsets in that bank: the patterns, the figures' own bytes
VIEW = (16, 64, 239, 175)       # not-address: the game's view, the clip window
XV, YV = VIEW[:2]
NITEM, SPRITES = 16, 28
ITEMDY = 8                      # not-address: an item is drawn 8 lines below its record's y (the builder counts rows from 1)
INK, INSIDE, RING = 1, 2, 3     # the pattern values

# The figures: name -> (site, rows, pictures). FIGURES: the palette of a figure type, one fixed colour each.
FIGURES = ['WALKER', 'EGO', 'BIG', 'SMALL', 'ITEM0', 'ITEM1']
ART = collections.OrderedDict([('LEFT', (S('local.gfx.left'), 16, 4)), ('LADDER', (S('local.gfx.ladder'), 16, 4)),
                               ('RIGHT', (S('local.gfx.right'), 16, 4)), ('BIG1', (S('local.gfx.big1'), 16, 4)),
                               ('BIG2', (S('local.gfx.big2'), 16, 4)), ('SMALL', (S('local.gfx.small'), 8, 4)),
                               ('ITEM0', (S('local.gfx.item0'), 8, 4)), ('ITEM1', (S('local.gfx.item1'), 8, 4)),
                               ('EGO', (S('local.gfx.ego'), 16, 1))])
TYPE = {'LEFT': 'WALKER', 'LADDER': 'WALKER', 'RIGHT': 'WALKER', 'BIG1': 'BIG', 'BIG2': 'BIG'}
BIGBYTES = 0x400                # not-address: 8 shifts x 4 pictures x 32 bytes
SPANS = [(a, a + (BIGBYTES if n.startswith('BIG') else rows * pics)) for n, (a, rows, pics) in ART.items()]   # emptied in the build

# The sprite colours (RRRGGGBB), one fixed colour a figure type: change them here. Bright white for the player and the alter
# ego, as the original shows both (they differ by shape); the items keep the two colours the game writes for their kinds; the
# others are colours the game's rooms show.
WHITE, BLACK, BRIGHT, CYAN, GREEN, MAGENTA = 0xB6, 0x00, 0xFF, 0x1F, 0x1C, 0xE7
INKS = dict(zip(FIGURES, [BRIGHT, BRIGHT, BRIGHT, GREEN, MAGENTA, WHITE]))
OUTLINE = BLACK                 # one colour for every figure's outline
PAINTS = [0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0xE0, 0x1C, 0x1F, 0xFC, 0xFF]   # entries 4-15 of every figure, for paint
VISIBLE_METHOD = ('at every pass of the replay, the colour cells of the view under every figure\'s ink: a cell holds a figure '
                  'colour when the build\'s own screen has figure ink in it (ink its room picture has not); the composed picture '
                  '(screen and sprites) is compared with the original\'s screen')


def load_profile():
    return enginekit.load_profile(ENGINE)


def flat_of(snap):
    return bytes(snap.banks[5]) + bytes(snap.banks[2]) + bytes(snap.banks[0])


class _View:
    """A 64K view the sites table reads (the converter's snapshot carries no machine field)."""
    machine = '128K'

    def __init__(self, flat):
        self.memory = bytes(SCREEN) + bytes(flat)
        self.banks = [None] * 8
        for i, b in enumerate((5, 2, 0)):
            self.banks[b] = bytes(flat[i * RAM:(i + 1) * RAM])


def is_alter_ego(snap):
    try:
        if getattr(snap, 'machine', None) is None and hasattr(snap, 'banks'):
            snap = _View(flat_of(snap))
        return T.accepts(snap)
    except Exception:           # noqa: BLE001 - any other snapshot kind is not this game
        return False


def _w(get, a):
    return get(a) | get(a + 1) << 8


# ---- the pictures ---------------------------------------------------------------------------------------------------

def ink_of(get, name, pic, shift=0):
    """{(x, y)}: the ink of a picture in the figure's own box (the game's place is (0, 0))."""
    a, rows, _ = ART[name]
    if name.startswith('BIG'):
        a = _w(get, SHIFTS + 16 * (name == 'BIG2') + 2 * shift) + 32 * pic         # not-address: 32 bytes a picture
        return {(8 * c + b, y) for c in (0, 1) for y in range(16) for b in range(8) if get(a + 16 * c + y) >> (7 - b) & 1}
    return {(b, y) for y in range(rows) for b in range(8) if get(a + rows * pic + y) >> (7 - b) & 1}


def origin(name):
    """Where the figure's (0, 0) is in its 16 x 16 pattern: one pixel in for the outline, tall figures 3 rows up."""
    return (1, 1) if ART[name][1] == 8 else (1, -3)


class Art:
    """Every picture's pattern values {(x, y): INK | INSIDE | RING} in its 16 x 16 pattern, keyed (name, picture)."""

    def __init__(self, get, outline=True, solid=True):
        self.val, self.ink, self.doubts = {}, {}, []
        for name, (a, rows, pics) in ART.items():
            inks = [ink_of(get, name, p) for p in range(pics)]
            if name.startswith('BIG'):
                for s in range(8):
                    for p in range(pics):
                        if ink_of(get, name, p, s) != {(x + s, y) for x, y in inks[p]}:
                            raise ValueError('%s picture %d: its shift by %d is another drawing' % (name, p, s))
            masks = figmask.body_masks([(16, 16, i) for i in inks], overrides=BODIES.get(name, ()))
            self.doubts += ['%s %d: %s' % (name, p, t) for p, m in enumerate(masks) for _, t in m.doubts]
            ox, oy = origin(name)
            for p, m in enumerate(masks):
                v = {q: INSIDE for q in m.body} if solid else {}
                v.update({q: INK for q in inks[p]})
                if outline:
                    v.update({q: RING for q in figoutline.outline(m.body | inks[p]) if q not in v})
                v = {(x + ox, y + oy): n for (x, y), n in v.items()}
                if any(not (0 <= x < 16 and 0 <= y < 16) for x, y in v):
                    raise ValueError('%s picture %d does not fit its pattern' % (name, p))
                self.val[name, p], self.ink[name, p] = v, inks[p]


# The alter ego is a line round an empty shape: its inside is body (games/alter_ego.md, Body and holes).
BODIES = {'EGO': [(None, (2, 6, 5, 12), 'body')]}
ORDER = [(n, p) for n, (_, _, pics) in ART.items() for p in range(pics)]       # pattern numbers


def key(name, pic, row, byte):
    return '%s:%d:%d,%d' % (name, pic, row, byte)


def check(vals):
    """The check byte of a colour map entry: the made values of its 8 pixels, folded."""
    n = 0
    for v in vals:
        n = (n * 5 + v) & 255
    return n


def pattern(name, pic, v, cmap=None):
    """Pattern values -> 128 bytes, 4-bit. cmap: a colour map (docs/COLOURS.md): key NAME:picture:line,byte of the 16 x 16
    pattern, 8 values (0: as made), 4th item: a mask of pixels painted see-through."""
    f = [[v.get((x, y), 0) for x in range(16)] for y in range(16)]
    for y in range(16) if cmap else ():
        for b in (0, 1):
            e = cmap.get(key(name, pic, y, b))
            if not e or e[0] != check(f[y][8 * b:8 * b + 8]):
                continue
            for k in range(8):
                n = int(e[2][k], 16) if isinstance(e[2], str) else e[2][k]
                if len(e) > 3 and e[3] >> (7 - k) & 1:
                    f[y][8 * b + k] = 0
                elif n:
                    f[y][8 * b + k] = n
    return bytes(r[i] << 4 | r[i + 1] for r in f for i in range(0, 16, 2))


def palette(inks=None):
    """The 6 x 16 sprite palette entries: a figure type's ink, the black inside it, the outline, the paint colours."""
    out = bytearray()
    for name in FIGURES:
        out += bytes([0, (inks or INKS)[name], BLACK, OUTLINE]) + bytes(PAINTS)
    return bytes(out)


# ---- the build ------------------------------------------------------------------------------------------------------

class Patch:
    name = 'Alter Ego: walkers, skulls and items -> hardware sprites (hooks and tables in the loader\'s old place)'

    def __init__(self, prof=None, outline=True, cmap=None, inks=None, steps=False):
        """steps: the original's steps (no half way places)."""
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.area = bytearray(bytes.fromhex(h['area']))
        self.steps = steps
        if steps:
            self.area[self.at('neg_half') + 1:self.at('neg_half') + 3] = self.area[self.at('neg_full') + 1:self.at('neg_full') + 3]
        setup = bytearray(bytes.fromhex(h['setup']))
        o = self.syms['colours'] - SETUP_ORG
        self.palette = palette(inks)
        setup[o:o + len(self.palette)] = self.palette
        self.stub_extra, self.setup_call = bytes(setup), SETUP_ORG
        self.hook_page_data = b''
        self.uses_printer_buffer = False
        self.keep_printer_buffer = True         # the game reads three bytes there
        self.tail_addr, self.max_tail = TAIL, AREA_END - TAIL
        self.outline, self.cmap = outline, cmap
        self.sites, self.extra_banks = [], {}

    def at(self, sym):
        return self.syms[sym] - AREA

    def set_art(self, get):
        self.art = Art(get, self.outline)
        self.pats = b''.join(pattern(n, p, self.art.val[n, p], self.cmap) for n, p in ORDER)
        raw = b''.join(bytes(get(a) for a in range(*s)) for s in SPANS)
        page = bytearray(RAW - PATS + len(raw))
        page[:len(self.pats)], page[RAW - PATS:] = self.pats, raw
        self.hook_page_data = bytes(page)
        i = self.at('icons')
        for k, n in enumerate(('LEFT', 'EGO')):
            self.area[i + 16 * k:i + 16 * k + 16] = bytes(get(ART[n][0] + y) for y in range(16))

    def new_sites(self):
        w = lambda a: a.to_bytes(2, 'little')
        out = [(AREA, bytes(self.area))] + [(a, b'\xCD' + w(self.syms[sym])) for a, (sym, kind, to) in SITES.items()]
        out += [(a, w(self.syms['icons'] + 16 * k)) for k, a in enumerate(ICONS)]
        return out + [(a, bytes(b - a)) for a, b in SPANS]

    def apply(self, snap):
        if not snap.is128 or snap.port7ffd & 7:
            raise ValueError('Alter Ego patch expects the 128K snapshot with bank 0 at C000')
        ram = bytearray(flat_of(snap))
        bad = T.check(_View(ram))
        if bad:
            raise ValueError('not the Alter Ego dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        mem = bytes(RAM) + bytes(ram)
        self.set_art(mem.__getitem__)
        self.sites = [(a, mem[a:a + len(new)], new) for a, new in self.new_sites()]
        for a, old, new in self.sites:
            ram[a - RAM:a - RAM + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = (bytes(ram[k * RAM:(k + 1) * RAM]) for k in range(3))


def boot_check(nex, z80, patch=None):
    """Boot the .nex through the stub and tail, with and without NEXLOAD: every register and every RAM byte is the snapshot's
    own (the patches included) except the start-up tail's place."""
    from . import z80tonex as zt, nextboot
    bad = []
    for nexload in (False, True):
        s = zt.Z80Snapshot(z80)
        if patch is not None:
            copy.deepcopy(patch).apply(s)
        try:
            st = nextboot.boot(nex, s.pc, nexload=nexload, sysrom=nextboot.system_rom3()[0])
        except (ValueError, RuntimeError) as e:
            bad.append((nexload, 'boot never reached the game start', str(e)[:120]))
            continue
        R, mem = st['R'], st['mem']
        w = lambda h: R[h] * 256 + R[h + 1]
        got = {'BC': w(2), 'DE': w(4), 'HL': w(6), 'AF': w(0), 'IX': w(8), 'IY': w(10), "BC'": w(18), "DE'": w(20), "HL'": w(22),
               "AF'": w(16), 'SP': R[12], 'I': R[14], 'IM': R[27], 'IFF': R[26]}
        exp = {'BC': s.bc, 'DE': s.de, 'HL': s.hl, 'AF': s.a * 256 + s.f, 'IX': s.ix, 'IY': s.iy, "BC'": s.bc_, "DE'": s.de_,
               "HL'": s.hl_, "AF'": s.a_ * 256 + s.f_, 'SP': s.sp, 'I': s.i, 'IM': s.im, 'IFF': s.iff1}
        bad += [(nexload, 'register at the game start', k, got[k], exp[k]) for k in exp if got[k] != exp[k]]
        ram = flat_of(s)
        diffs = [a for a in range(SCREEN, 0x10000) if mem[a] != ram[a - SCREEN] and not TAIL <= a < AREA_END]
        if diffs:
            bad.append((nexload, 'RAM at the game start differs', len(diffs), ['%04X' % a for a in diffs[:6]]))
    return bad


def _convert(z80, path, say, label, patch=None):
    from . import z80tonex as zt
    zt.convert(z80, path, TAIL, True, quiet=True, patch=patch, keep_printer_buffer=True)
    bad = boot_check(path, z80, patch)
    say('%-10s: %s  %s  boot %s' % (label, os.path.basename(path), hashlib.md5(open(path, 'rb').read()).hexdigest(),
                                   'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    return not bad


def colour_map():
    from . import coloursheet, recolour as rc
    p = rc.build_colours_path(COLOURS)
    p = p if os.path.isabs(p) else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), p)
    return coloursheet.load(p) if os.path.exists(p) else {}


STEPS = 'Original steps'        # the NXC menu line (a patch holds 4 options at most)
JOY = 'sinclair1'               # rows 0xEFFE: 6 left, 7 right, 8 down, 9 up, 0 swaps


def build(z80, out, name, say=print):
    """The plain, the sprite and the options' builds with their boot checks. -> (ok, patch, toggles)"""
    cmap = colour_map()
    f = lambda tail: os.path.join(out, name + tail + '.nex')
    ok = _convert(z80, f(''), say, 'Plain')
    patch = Patch(cmap=cmap)
    ok = _convert(z80, f('_sprites'), say, 'Sprites', patch) and ok
    toggles = {}
    toggles.update(figoutline.toggle(name + '_no_outline.nex'))
    ok = _convert(z80, f('_no_outline'), say, 'No outline', Patch(outline=False, cmap=cmap)) and ok
    toggles.update(seethrough.toggle(name + '.nex'))            # the original's own drawing: the plain build
    ok = _convert(z80, f('_steps'), say, 'Steps', Patch(cmap=cmap, steps=True)) and ok
    toggles[STEPS] = {'logic': False, 'what': 'the figures move 2 pixels every second frame, as in the original',
                      'default': name + '_steps.nex', 'loading': None, 'colours': {}}
    opt = joystick.parse(JOY)
    with joystick.building(opt):
        ok = _convert(z80, f('_joystick'), say, 'Joystick', Patch(cmap=cmap)) and ok
    bad = joystick.nex_check(f('_joystick'), _pc(z80), opt)
    if bad:
        say('Joystick  : %s' % bad)
    toggles.update(joystick.toggle(name + '_joystick.nex', opt))
    return ok and not bad, patch, toggles


def _pc(z80):
    from . import z80tonex as zt
    return zt.Z80Snapshot(z80).pc


# ---- paint (docs/COLOURS.md, docs/ENGINE_CONTRACT.md) -----------------------------------------------------------------

COLOURS = 'docs/profiles/alter_ego_colours.json'      # a painted colour map; none yet: the colours above
RECOLOUR = {'game': RECORD_NAME, 'output': 'sprites', 'colours': COLOURS, 'clear': True, 'figures': FIGURES,
            'note': 'key = PICTURE NAME:picture:line,byte of its 16 x 16 pattern; value 1 ink, 2 black inside, 3 outline, 4-15 the '
                    'paint colours; check = the made values of the 8 pixels'}
scenery_map = scenerypaint.ula_map


def nex_peek(nex):
    """The game's memory in a .nex of this game; in a sprite build the figures' emptied graphics come from the copy beside
    the patterns."""
    from .recolour import banks
    have = banks(nex)
    ram = bytearray(have[5] + have[2] + have[0])
    if not any(ram[a - RAM] for s in SPANS for a in range(*s)):
        n = RAW
        for a, b in SPANS:
            ram[a - RAM:b - RAM] = have[STUB][n:n + b - a]
            n += b - a
    return lambda a: ram[a - RAM] if RAM <= a < 0x10000 else 0


def colour_identity(peek):
    """The colour map's keys and the game bytes they follow: the figures' graphics."""
    data = b''.join(bytes(peek(a) for a in range(*s)) for s in SPANS)
    return {'schema': 1, 'game': RECORD_NAME, 'engine': ENGINE, 'keys': 'ego-1: NAME:picture:line,byte',
            'inputs': hashlib.md5(data).hexdigest(), 'geometry': None}


def recolour(nex, cmap):
    """This engine's sprite .nex + a colour map -> (new .nex, info): the patterns made again; anything else is refused."""
    from .recolour import banks, splice
    have, peek = banks(nex), nex_peek(nex)
    p = Patch()
    n = p.at('neg_half')
    if STUB not in have or bytes(peek(AREA + i) for i in range(n)) != bytes(p.area[:n]):
        raise ValueError('not an Alter Ego sprite build of this version')
    bank = bytearray(have[STUB])
    now = bank[PATS:PATS + 128 * len(ORDER)]
    p.outline = any(b >> 4 == RING or b & 15 == RING for b in now)
    p.cmap = cmap
    p.set_art(peek)
    bank[PATS:PATS + len(p.pats)] = p.pats
    out, changed = splice(nex, {STUB: bytes(bank)})
    return out, {'banks changed': changed, 'map entries': len(cmap)}


# ---- the model: what must be on the screen ------------------------------------------------------------------------------

def figures(get):
    """The game's variables -> 28 figures in the original's drawing order: (picture name, picture, x, y, shown); x, y: the
    game's own place in the view."""
    pic, out = get(PICTURE), []
    for i in range(NITEM):
        r = ITEMS + 8 * i
        out.append(('ITEM%d' % (get(r + 7) & 1), pic, get(r + 1), get(r) + ITEMDY, get(r + 6) != 255))
    x, y = get(PX), get(PX + 1)
    m = get(MIRROR)
    out.append(('EGO', 0, (224 - x) & 255 if m == 0 else x, (96 - y) & 255 if m == 1 else y, get(BLINK) != 1))
    st = get(STATE)
    if st not in (1, 2, 3, 4):
        st = 1 if get(LASTDIR) == 1 else 2
    out.append((('RIGHT', 'LEFT', 'LADDER', 'LADDER')[st - 1], pic if get(MOVING) else 0, x, y, True))
    for base in (BIG, SMALL):
        for i in range(5):
            r = base + 6 * i
            out.append(('SMALL' if base == SMALL else 'BIG%d' % (1 + (get(r + 4) == 2)), pic, get(r + 1), get(r), get(r + 5) != 255))
    return out


def half(now, before):
    """The places of the first frame of a pass: half way for a figure that moved 8 pixels or fewer."""
    out = []
    for i, f in enumerate(now):
        n, p, x, y, s = f
        if i >= NITEM and before:
            dx, dy = x - before[i][2], y - before[i][3]
            if abs(dx) <= 8 and abs(dy) <= 8:
                x, y = x - (dx >> 1), y - (dy >> 1)
        out.append((n, p, x, y, s))
    return out


def layer(patch, figs):
    """The sprite layer of a figure list: {(x, y): palette entry} inside the view, later figures in front."""
    out = {}
    for n, p, x, y, shown in figs or ():
        if shown:
            ox, oy = origin(n)
            pal = 16 * FIGURES.index(TYPE.get(n, n))
            for (u, v), k in patch.art.val[n, p].items():
                q = (XV + x + u - ox, YV + y + v - oy)
                if VIEW[0] <= q[0] <= VIEW[2] and VIEW[1] <= q[1] <= VIEW[3]:
                    out[q] = pal + k
    return out


# ---- machines for one hook event --------------------------------------------------------------------------------------

LIMIT = 400000                  # not-address: instructions of one hooked call


class _O:
    """An overlay over a memory; writes below 0x4000 are dropped, as the ROM does."""

    def __init__(s, get):
        s.get, s.ov = get, {}

    def __getitem__(s, a):
        v = s.ov.get(a)
        return s.get(a) if v is None else v

    def __setitem__(s, a, v):
        if a >= SCREEN:
            s.ov[a] = v

    def __len__(s):
        return 65536


class _P(_O):
    """The patched build: its sites over the memory, its own area (kept from event to event)."""

    def __init__(s, get, rig):
        _O.__init__(s, get)
        s.rig = rig

    def __getitem__(s, a):
        if AREA <= a < AREA_END:
            return s.rig.area[a - AREA]
        v = s.ov.get(a)
        if v is None:
            v = s.rig.psite.get(a)
        return s.get(a) if v is None else v

    def __setitem__(s, a, v):
        if AREA <= a < AREA_END:
            s.rig.area[a - AREA] = v
        else:
            _O.__setitem__(s, a, v)


class _NoPorts:
    def read_port(self, regs, port):
        return 0xFF

    def write_port(self, regs, port, value, *x):
        pass


class _Next(hooklib.NextModel):
    """hooklib.NextModel with the first sprite palette and the clip window's four values."""

    def __init__(self, *a, **k):
        self.pal, self.pal_i, self.clip = {}, 0, []
        hooklib.NextModel.__init__(self, *a, **k)

    def nextreg(self, reg, v):
        if reg == 0x40:
            self.pal_i = v
        elif reg == 0x41 and self.nr.get(0x43, 0) & 0x70 == 0x20:
            self.pal[self.pal_i] = v
            self.pal_i = (self.pal_i + 1) & 255
        elif reg == 0x1C and v & 2:
            self.clip = []
        elif reg == 0x19:
            self.clip.append(v)
        hooklib.NextModel.nextreg(self, reg, v)


def _bind(nm, sim):
    from .z80n import install
    nm.real = nm.now()
    nm.sim, nm.R, nm.t_last = sim, sim.registers, sim.registers[25]
    install(sim, nm.nextreg)
    sim.set_tracer(nm)


def _run(sim, stop, sp, at=None):
    """Run to PC = stop with the stack at sp; at = (nth instruction, callback) for the interrupt tests. -> (returned, lowest SP)"""
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n, low = 0, R[12]
    while R[24] != stop or R[12] != sp:
        if at and n == at[0]:
            at[1](sim)
            at = None
        ops[mem[R[24]]]()
        low = min(low, R[12])
        n += 1
        if n > LIMIT:
            return False, low
    return True, low


class Rig:
    """The patched side of a verify run: the hook area and the Next persist from event to event."""

    def __init__(self, patch):
        from skoolkit.simulator import Simulator
        from .sk import rw_simulator
        self.patch, self.RW = patch, rw_simulator()
        self.area = bytearray(patch.area) + bytearray(AREA_END - AREA - len(patch.area))
        self.area[TAIL - AREA:] = b'\xA5' * (AREA_END - TAIL)        # what the start-up tail left
        self.psite = {a + k: b for a, old, new in patch.sites if a != AREA for k, b in enumerate(new)}
        self.nm = _Next(Simulator(bytearray(65536), {}), speed=0)
        m = bytearray(65536)
        m[SETUP_ORG:SETUP_ORG + len(patch.stub_extra)] = patch.stub_extra
        top = SETUP_ORG + 0x1000                                        # not-address: the hook page at start-up
        m[top:top + len(patch.hook_page_data)] = patch.hook_page_data
        self.ok = self.run(m.__getitem__, [0] * 12 + [0xFFF0] + [0] * 17, SETUP_ORG, 0, 0xFFF2)[0]     # not-address: its own stack
        self.pix, self.items = {}, set()
        self.forget()

    def forget(self):
        """The model's side: what the hooks' tables hold (None: nothing)."""
        self.taken = self.halfway = None

    def run(self, get, regs, pc, stop, sp, speed=None, at=None):
        from . import simpool
        p = _P(get, self)
        sim = simpool.machine(self.RW, p, list(regs), slot='p')
        if speed is not None:
            self.nm.nr[7] = speed
        _bind(self.nm, sim)
        sim.registers[24] = pc
        t0 = self.nm.now()
        ok, low = _run(sim, stop, sp, at)
        self.last_t = self.nm.now() - t0
        return ok, p, sim, low

    def shown(self):
        """The sprite layer the Next shows: {(x, y): palette entry}, the clip window applied, entry 0 see-through."""
        nm, out = self.nm, {}
        if not nm.nr.get(0x15, 0) & 1:
            return out
        x0, x1, y0, y1 = nm.clip if len(nm.clip) == 4 else (0, 255, 0, 191)
        tr = nm.nr.get(0x4B, 0xE3) & 15
        for a in nm.attrs if not nm.nr.get(0x15, 0) & 0x40 else reversed(nm.attrs):
            if not a[3] & 0x80:
                continue
            five = a[3] & 0x40
            x, y = (a[0] | (a[2] & 1) << 8) - 32, (a[1] | (a[4] & 1 if five else 0) << 8) - 32
            n = ((a[3] & 63) << 1 | (a[4] >> 6 & 1 if five else 0)) * 128
            px = self.pix.get(n)
            if px is None:
                px = self.pix[n] = [(c, r, v) for r in range(16) for c in range(16)
                                    for v in [nm.pattern[n + 8 * r + c // 2] >> (0 if c & 1 else 4) & 15] if v != tr]
            for c, r, v in px:
                if x0 <= x + c <= x1 and y0 <= y + r <= y1:
                    out[x + c, y + r] = (a[2] & 0xF0) + v
        return out


def _orig(get, regs, pc, stop, sp, at=None):
    from skoolkit.simulator import Simulator
    from . import simpool
    o = _O(get)
    sim = simpool.machine(Simulator, o, list(regs), slot='o')
    sim.set_tracer(_NoPorts())
    sim.registers[24] = pc
    ok, low = _run(sim, stop, sp, at)
    return ok, o, sim, low


def event(rig, pc, get, R, c, speed=None, at=None, through=False):
    """The original's CALL and the patched one from the same state, to the called routine's entry (through: on to MEET),
    compared: registers, memory, the sprite layer. -> [faults]"""
    sym, kind, to = SITES[pc]
    sp = R[12]
    stop, spe = (MEET[pc], sp) if through else (to, (sp - 2) & 0xFFFF)
    ok1, o, so, low1 = _orig(get, R, pc, stop, spe, at and (0, at[1]))
    ok2, p, spm, low = rig.run(get, R, pc, stop, spe, speed, at)
    if at and spm.registers[25] - R[25] < 100:                             # not-address
        return ['%s: the interrupt never came' % kind]
    if not ok1 or not ok2:
        return ['%s: no return (%s %s)' % (kind, ok1, ok2)]
    fl = []
    if through:
        fl += ['%s: register %d %02X/%02X' % (kind, i, so.registers[i], spm.registers[i]) for i in CMP
               if so.registers[i] != spm.registers[i]]
    else:
        fl += ['%s: register %d changed' % (kind, i) for i in LIVE if so.registers[i] != spm.registers[i]]
        c['deepest stack of %s' % kind] = max(c['deepest stack of %s' % kind], sp - low)
        c['T ' + kind] += int(rig.last_t - 17)                          # not-address: the CALL itself
        c['worst T ' + kind] = max(c['worst T ' + kind], int(rig.last_t - 17))
        c[kind + 's'] += 1
    if speed is not None and rig.nm.nr[7] & 3 != speed:
        fl.append('%s: the speed is not given back' % kind)
    if rig.nm.nr[7] & 3 and speed is None:
        fl.append('%s: the speed is left up' % kind)
    for a in sorted(set(o.ov) | set(p.ov)):
        if p[a] != o[a] and not 0 < (sp - a) & 0xFFFF <= 64 and a not in rig.psite:   # not-address: the dead stack
            fl.append('%s: memory %04X %02X/%02X' % (kind, a, o[a], p[a]))
            break
    if kind == 'take':
        now = figures(get)
        rig.halfway, rig.taken = half(now, rig.taken), now
        if rig.patch.steps:
            rig.halfway = rig.taken
    elif kind == 'clear':
        rig.forget()
    if kind in ('show', 'full', 'hide'):
        want = layer(rig.patch, {'show': rig.halfway, 'full': rig.taken, 'hide': None}[kind])
        have = rig.shown()
        c['sprite pixels compared'] += len(want)
        if have != want:
            d = sorted(q for q in set(have) | set(want) if have.get(q) != want.get(q))
            fl.append('%s: %d sprite pixels differ from the model (first %s: %s, model %s)' % (
                kind, len(d), d[0], have.get(d[0]), want.get(d[0])))
        pal = palette()
        if any(rig.nm.pal.get(i) != pal[i] for i in set(have.values())):
            fl.append('%s: a shown colour is not the figure\'s' % kind)
        c['most figures'] = max(c['most figures'], sum(1 for a in rig.nm.attrs if a[3] & 0x80))
    return fl


LIVE = (10, 11, 12, 14, 16, 17, 18, 19, 20, 21, 22, 23, 26, 27)    # not-address: IY, SP, I, the alternates, IFF, IM

# ---- the two replays -------------------------------------------------------------------------------------------------------

ROWS = [SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | XV // 8 for y in range(YV, VIEW[3] + 1)]
WIDE = 28                       # not-address: bytes a line of the view


def flat64(M):
    return bytearray(b''.join(bytes(M.memory[i]) for i in range(4)))


def view_of(mem):
    return b''.join(bytes(mem[a:a + WIDE]) for a in ROWS)


def rest_of(mem, hidden):
    """A check of the memory outside the hidden ranges."""
    m = bytearray(mem)
    for a, b in hidden:
        m[a:b] = bytes(b - a)
    return zlib.crc32(bytes(m[SCREEN:]))


def pixels(view):
    """{(x, y)} of a view's ink, screen coordinates."""
    n = int.from_bytes(view, 'big')
    s = format(n, '0%db' % (8 * len(view)))
    out, i, w = set(), s.find('1'), 8 * WIDE
    while i >= 0:
        out.add((XV + i % w, YV + i // w))
        i = s.find('1', i + 1)
    return out


def hidden(patch):
    return ([(a, a + len(new)) for a, old, new in patch.sites] + [(AREA, AREA_END), (BUF, BUF + BUF_LEN - 1)] +
            [(a, a + WIDE) for a in ROWS])


def original_run(rzx_path, patch, stop=None):
    """The original's replay: per finished pass (memory check, its view packed, the figures its last draw used)."""
    from . import rzx
    hid, out, last = hidden(patch), [], [None]

    def on_pc(pc, sim):
        if pc == LAST:
            m = sim.memory
            last[0] = figures(m.__getitem__)
        elif pc == BUILD:
            last[0] = None
        else:
            mem = flat64(sim.memory)
            out.append((rest_of(mem, hid), zlib.compress(view_of(mem), 1), last[0]))
    n, err = rzx.trace(rzx_path, {FULLY, LAST, BUILD}, on_pc, stop=stop)
    return out, n, err


def verify(patch, rzx_path, stop=None, collect=0, progress=None, original=None, abort=False):
    """The original's replay, then the build's (graphics emptied, icons from the copies) with every hook compared.
    -> (Counter, examples, states)"""
    from . import rzx
    c, ex, states = collections.Counter(), collections.defaultdict(list), collections.defaultdict(list)
    orig, n0, err0 = original or original_run(rzx_path, patch, stop)
    rig, st, hid = Rig(patch), {'frame': 0, 'pass': 0, 'patched': False}, hidden(patch)
    seen = collections.Counter()

    class Stop(Exception):
        pass

    def fail(k, what):
        c[k + '!'] += 1
        if len(ex[k + '!']) < 5:
            ex[k + '!'].append((st['frame'],) + tuple(what))
        if abort:
            raise Stop

    def on_frame_end(sim):
        st['frame'] += 1
        if progress and st['frame'] % 500 == 0:
            progress(st['frame'])

    def on_pc(pc, sim):
        if not st['patched']:
            st['patched'] = True
            for a, old, new in patch.sites:
                if a not in SITES:
                    for k, v in enumerate(new):
                        sim.memory[a + k] = v
        mem = flat64(sim.memory)
        if pc == FULLY:
            i = st['pass']
            st['pass'] += 1
            if i >= len(orig):
                return
            crc, view, figs = orig[i]
            if rest_of(mem, hid) != crc:
                fail('memory of the two games differs', (i,))
            for f in look(rig, zlib.decompress(view), mem, figs, c):
                fail('picture', (i, f))
            return
        R = list(sim.registers)
        kind = SITES[pc][1]
        seen[pc] += 1
        if collect and len(states[kind]) < collect and (len(states[kind]) < collect // 2 or st['frame'] % 7 == 0):
            states[kind].append((pc, R, bytes(mem), bytes(rig.area), rig.taken, rig.halfway, copy.deepcopy(rig.nm.attrs)))
        for f in event(rig, pc, mem.__getitem__, R, c):
            fail(kind, (f,))
    try:
        n, err = rzx.trace(rzx_path, set(SITES) | {FULLY}, on_pc, stop=stop, on_frame_end=on_frame_end)
        for e in (err0, err):
            if e:
                fail('replay desynchronised', (str(e)[:80],))
        if len(orig) != st['pass']:
            fail('passes', (len(orig), st['pass']))
    except Stop:
        n = st['frame']
    c['frames'], c['passes'] = n, st['pass']
    c['hooks never run'] = sum(1 for a in SITES if not seen[a])
    return c, ex, states


def look(rig, oview, mem, figs, c):
    """A finished pass: the original's view against the build's view (mem: the build's memory) with the sprite layer over it.
    -> [faults]"""
    o, b, spr, get = pixels(oview), pixels(view_of(mem)), rig.shown(), mem.__getitem__
    inside = lambda q: VIEW[0] <= q[0] <= VIEW[2] and VIEW[1] <= q[1] <= VIEW[3]
    drawn, ego_o, ego_b, wrapped = set(), set(), set(), set()
    for f in figs or ():
        if f[4]:
            at = lambda x: {q for q in ((XV + x + u, YV + f[3] + v) for u, v in rig.patch.art.ink[f[0], f[1]]) if inside(q)}
            q = at(f[2] & ~7 if f[0] == 'EGO' else f[2])        # the original cuts the alter ego's place to a column of 8 pixels
            drawn |= q
            # the buffer has no edge: what the original draws past the view's right side comes out at its left, one line down
            wrapped |= {(XV + f[2] + u - 8 * WIDE, YV + f[3] + v + 1) for u, v in rig.patch.art.ink[f[0], f[1]]
                        if f[0].startswith('BIG') and f[2] + u >= 8 * WIDE}
            if f[0] == 'EGO':
                ego_o, ego_b = q, at(f[2])
    ink = {q for q, v in spr.items() if v & 15 == INK}
    shown = {q for q in b if q not in spr} | ink
    fl = []

    def bad(q, text):
        if q:
            fl.append('%d %s (first %s)' % (len(q), text, min(q)))
    bad(drawn - o, 'figure pixels of the model are not on the original\'s screen')
    bad(b - o, 'pixels of the build\'s own screen are not on the original\'s')
    bad(shown - o - ego_b, 'ink pixels the original does not show')
    # a taken item's picture stays in the original's buffer until the walker's erase goes over it; the sprite goes at once
    gone = set()
    for i, f in enumerate(figs or ()):
        if i < NITEM:
            if f[4]:
                rig.items.add((f[2], f[3]))
            elif (f[2], f[3]) in rig.items:
                gone |= {(XV + f[2] + u, YV + f[3] + v) for u in range(8) for v in range(8)}
    if not figs:
        rig.items.clear()
    lost = {q for q in o - shown - ego_o if q not in spr}
    c['ink pixels of taken items the original still shows'] += len(lost & gone)
    c['ink pixels of a skull at the right edge the original shows at the left edge'] += len(lost & wrapped)
    bad(lost - gone - wrapped, 'ink pixels of the original are missing')
    bad({q for q in ego_b if q not in spr}, 'pixels of the alter ego are not shown')
    # figure ink on the build's own screen: ink under a figure that is neither the room's picture nor a star
    stars = set()
    for i in range(30):                         # not-address: the stars
        a = (get(STARTAB + 5 * i + 3) << 8 | get(STARTAB + 5 * i + 4)) - BUF
        if 0 <= a < WIDE * len(ROWS):
            stars.add((XV + 8 * (a % WIDE) + 1, YV + a // WIDE))
    left = (b & drawn) - pixels(bytes(mem[ROOM:ROOM + WIDE * len(ROWS)])) - stars
    bad(left, 'figure pixels are left on the build\'s own screen')
    cell = lambda q: {(x >> 3, y >> 3) for x, y in q}
    c['visible cells checked'] += len(cell(drawn))
    c['visible cells original'] += len(cell(drawn & o))
    c['visible cells figure'] += len(cell(left))
    c['picture pixels compared'] += len(o | shown)
    c['original ink under the body or outline of a figure'] += len({q for q in o if q in spr} - ink)
    c['passes with figures'] += bool(drawn)
    return fl


# ---- unit cases ------------------------------------------------------------------------------------------------------------

def _varied(mem):
    """Memories made from a captured one: what the recording may not hold together. -> (label, memory)"""
    def m(**k):
        d = bytearray(mem)
        for a, v in k.pop('put', {}).items():
            d[a] = v
        return bytes(d)
    for st in range(6):
        for last in (0, 1, 2):
            yield 'state %d last %d' % (st, last), m(put={STATE: st, LASTDIR: last, MOVING: st & 1, PICTURE: st & 3})
    for x, y in ((0, 0), (216, 96), (207, 40), (209, 96), (223, 0)):
        for mirror in (0, 1):
            yield 'place %d,%d mirror %d' % (x, y, mirror), m(put={PX: x, PX + 1: y, MIRROR: mirror, BLINK: 0})
    yield 'all taken, no skulls', m(put={**{ITEMS + 8 * i + 6: 255 for i in range(NITEM)}, **{b + 6 * i + 5: 255 for b in (BIG, SMALL) for i in range(5)}})
    yield 'all there', m(put={**{ITEMS + 8 * i + k: v for i in range(NITEM) for k, v in ((0, 8 * i & 96), (1, 13 * i), (6, 0), (7, i & 1))},
                             **{b + 6 * i + k: v for b in (BIG, SMALL) for i in range(5) for k, v in ((0, 8 * i), (1, 40 * i + 57), (4, 1 + i % 2 if b == BIG else 3), (5, 0))}})


def _interrupt(sim):
    """The interrupt the game's own mode takes, accepted now, its handler run to the end (skoolkit registers: 14 I, 26 IFF, 27 IM)."""
    R, mem, ops = sim.registers, sim.memory, sim.opcodes
    if not R[26]:
        return
    sp, back = (R[12] - 2) & 0xFFFF, R[24]
    mem[sp], mem[(sp + 1) & 0xFFFF] = back & 255, back >> 8
    v = R[14] << 8 | 255
    R[12], R[24], R[26] = sp, (mem[v] | mem[v + 1] << 8) if R[27] == 2 else 0x38, 0     # not-address: the IM 1 vector
    n = 0
    while R[24] != back or R[12] != (sp + 2) & 0xFFFF:
        ops[mem[R[24]]]()
        n += 1
        if n > LIMIT:
            raise ValueError('the interrupt handler does not return')


def _junk(rig):
    """Every one of the hooks' sprites shown somewhere, as an earlier room left them."""
    for n in range(SPRITES):
        rig.nm.attrs[n] = [60 + 4 * n, 120, 0x10, 0xC0, 0x80]
    rig.nm._shown = None


def unit_tests(patch, states, neg=None):
    """Captured events at every speed over shown sprites; made-up tables; the game's code run on to MEET; an
    interrupt inside the hooks."""
    u = collections.Counter()

    def go(label, st, mem=None, junk=False, twice=False, **k):
        pc, R, m0, area, taken, halfway, attrs = st
        rig = Rig(patch)
        rig.area[:], rig.taken, rig.halfway = area, taken, halfway
        n = len(patch.area)
        rig.area[:n] = patch.area
        rig.nm.attrs[:] = copy.deepcopy(attrs)
        if junk:
            _junk(rig)
        get = (mem or m0).__getitem__
        fl = event(rig, pc, get, R, collections.Counter(), **k)
        if twice and not fl:                    # what the tables hold is shown by the two events after it
            for site in (COPY, STARS):
                fl = fl or event(rig, site, get, R, collections.Counter())
        u['%s %s' % (label, 'ok' if not fl else 'FAIL!')] += 1
        for f in fl[:1]:
            u['detail: %s: %s' % (label, f)] += 1
    for kind, lst in sorted(states.items()):
        for st in lst[:4]:
            for speed in hooklib.CLOCKS:
                go('%s, speed %d' % (kind, speed), st, speed=speed, twice=False)
            go('%s, sprites of another room shown' % kind, st, junk=kind != 'full')
            go('%s, run on' % kind, st, through=True)
        for nth in dict(show=(1, 5, 20, 60, 90), full=(1, 5, 20, 50), take=(1, 5, 20, 60, 200, 700, 1200), hide=(1, 5, 60),
                        clear=(1, 5, 60)).get(kind, ()):
            go('interrupt in %s' % kind, lst[0], at=(nth, _interrupt))
    for st in states.get('take', [])[-1:]:
        for label, mem in _varied(st[2]):
            go('take, %s' % label, st, mem, twice=True)
    return u


NEGATIVES = ('sprites never shown', 'sprites left over a room change', 'old places in a new room', 'half way places wrong',
             'full places wrong', 'no clip window', 'outline missing', 'depth reversed', 'wrong figure colour',
             'graphics left in the game', 'panel icons not copied', 'speed left up', 'blinking lost')


def _broken(patch, what):
    q = copy.copy(patch)
    area, setup, y = bytearray(patch.area), bytearray(patch.stub_extra), patch.syms
    at = patch.at
    skip = None
    if what == 'sprites never shown':
        area[at('neg_show'):at('neg_show') + 2] = bytes(2)
    elif what == 'sprites left over a room change':
        area[at('neg_hide'):at('neg_hide') + 2] = bytes(2)
    elif what == 'old places in a new room':
        area[at('neg_clear'):at('neg_clear') + 2] = bytes(2)
    elif what == 'half way places wrong':
        area[at('neg_half') + 1:at('neg_half') + 3] = area[at('neg_full') + 1:at('neg_full') + 3]
    elif what == 'full places wrong':
        area[at('neg_full') + 1:at('neg_full') + 3] = area[at('neg_half') + 1:at('neg_half') + 3]
    elif what == 'blinking lost':
        area[at('neg_blink') + 1] = 0xFF
    elif what == 'speed left up':               # LD A,(v_spd) / NEXTREG 7,A of the send
        i = bytes(area).index(b'\xED\x92\x07')
        area[i:i + 3] = bytes(3)
    elif what == 'no clip window':
        i = y['neg_clip'] - SETUP_ORG
        setup[i + 3], setup[i + 7], setup[i + 11], setup[i + 15] = 0, 255, 0, 191
    elif what == 'depth reversed':
        setup[bytes(setup).index(b'\xED\x91\x15\x01') + 3] = 0x41      # sprite 0 on top
    elif what == 'wrong figure colour':
        setup[y['colours'] - SETUP_ORG + 1] ^= 0x02
    elif what == 'graphics left in the game':
        skip = {a for a, b in SPANS}
    elif what == 'panel icons not copied':
        skip = set(ICONS)
    elif what == 'outline missing':
        q.hook_page_data = bytes(patch.bare) + patch.hook_page_data[len(patch.bare):]
    q.area, q.stub_extra = area, bytes(setup)
    q.sites = [(a, old, bytes(area) if a == AREA else new) for a, old, new in patch.sites if a not in (skip or ())]
    return q


def negative_patches(patch):
    patch.bare = b''.join(pattern(n, p, {k: 0 if v == RING else v for k, v in patch.art.val[n, p].items()}) for n, p in ORDER)
    return [(n, _broken(patch, n)) for n in NEGATIVES]


# ---- auto --------------------------------------------------------------------------------------------------------------------

def _verify_rec(patch, r, quick, say, first):
    orig = original_run(r, patch, quick)
    c, ex, states = verify(patch, r, stop=quick, collect=6, original=orig)
    fails = {k: v for k, v in c.items() if k.endswith('!')}
    for k in ('shows', 'fulls', 'takes', 'hides', 'clears'):
        if not c[k]:
            fails['no %s event in the window' % k[:-1]] = 1
    u = unit_tests(patch, states)
    fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
    if first:
        from . import visiblecheck
        vc = visiblecheck.report(runchecks.RUN, VISIBLE_METHOD, c['visible cells checked'], c['visible cells figure'], c['visible cells original'])
        if vc.get('status') == 'fail':
            fails['visible colour cells'] = 1
        clean, outcome = not fails, {}
        for name, q in negative_patches(patch):
            caught = any(k.endswith('FAIL!') for k in unit_tests(q, states))
            if not caught:
                caught = any(k.endswith('!') for k in verify(q, r, stop=min(quick or 3000, 3000), original=original_run(
                    r, patch, min(quick or 3000, 3000)), abort=True)[0])            # not-address: frames of a control's run
            outcome[name] = caught
        runchecks.negatives(runchecks.RUN, outcome if clean else {k: None for k in outcome},
                            why='' if clean else 'the build itself fails its verify: the controls do not count')
        missed = [k for k, v in outcome.items() if not v]
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Negative  : %d of %d caught%s' % (len(outcome) - len(missed), len(outcome), '' if clean else ' (not counted: the build fails its own verify)'))
    say('Unit      : %d cases ok, %d fail (%d with an interrupt inside the hooks)' % (
        sum(v for k, v in u.items() if k.endswith(' ok')), sum(v for k, v in u.items() if k.endswith('FAIL!')),
        sum(v for k, v in u.items() if k.startswith('interrupt') and k.endswith(' ok'))))
    for k in sorted(u):
        if k.startswith('detail'):
            say('            %s' % k)
    say('Verify    : %s  %d frames, %d passes: %s -> %s' % (os.path.basename(r), c['frames'], c['passes'], ', '.join(
        '%d %s' % (c[k], k) for k in ('shows', 'fulls', 'takes', 'hides', 'clears')), 'IDENTICAL' if not fails else 'FAILED %s' % fails))
    say('Visible   : %d cells checked, %d hold a figure colour in the build, %d in the original' % (
        c['visible cells checked'], c['visible cells figure'], c['visible cells original']))
    for k in ('passes with figures', 'picture pixels compared', 'sprite pixels compared', 'most figures',
              'ink pixels of taken items the original still shows',
              'ink pixels of a skull at the right edge the original shows at the left edge', 'original ink under the body or outline of a figure'):
        say('            %s: %d' % (k, c[k]))
    for k in ('show', 'full', 'take', 'hide', 'clear'):
        if c[k + 's']:
            say('Pace      : %s: %.3f calls a frame, %d T more a call (mean), %d (worst), %d bytes of stack' % (
                k, c[k + 's'] / max(1, c['frames']), c['T ' + k] / c[k + 's'], c['worst T ' + k], c['deepest stack of ' + k]))
    for k, v in ex.items():
        say('            %s %s' % (k, str(v)[:500]))
    return not fails


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (walkers, skulls and items as sprites from the game\'s own variables; room, stars and panel stay on the ULA)' % ENGINE)
    ok, patch, toggles = build(z80, out, name, say)
    outs = {'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': toggles}
    json.dump(outs, open(os.path.join(out, name + '_outputs.json'), 'w'), indent=1)
    for d in patch.art.doubts:
        say('Figure    : %s' % d)
    for i, r in enumerate(list(a.rzx or [])):
        ok = _verify_rec(patch, r, getattr(a, 'quick', None), say, i == 0) and ok
    if not a.rzx:
        say('Verify    : no recording: build only (a rebuild; the verify recipe replays the recording)')
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
