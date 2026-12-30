"""Outcast (CRL 1987, 48K): the player, the enemies, their bursts and the shots as hardware sprites over the game's own screen.
Facts and design: games/outcast.md; hooks: asm/outcast_hooks.asm; the game's places: docs/sites/outcast.json (no game address stands
in this module). Verify: nexclash/outcast_check.py.

The game draws its figures from its interrupt, straight onto the screen. The three draws are replaced: each notes a sprite and the time it
saved, and the end of the pass shows the sprites and burns that time (the main program gets what the interrupt leaves it).
The pictures are made at start-up from the player's own copy (startpics.Recipe): 1 body, 2 the artist's lines inside a figure, 3 his lines
round it (both black), 4-15 free for painting. His black line IS the outline: none is added. The eight pictures of the player are turned
in place by the game; the sprite's mirror bit follows the game's own byte for each of them.
"""
import hashlib
import json
import os

from . import enginekit, hooklib, hwaddr, scenerypaint, sitetable, startpics, tailplace

GAME = 'outcast'
T = sitetable.load(GAME)
S = T.site
RAM = hwaddr.BANK_SIZE
PAGE = 0x2000                   # not-address: a Next memory page
PAT = 128                       # not-address: bytes of a 16 x 16 4-bit pattern
INDEX = 0x1000                  # not-address: the hook page's first half: picture address / 16 -> its number
LIFT_JP = b'\xCD'               # CALL
CMP = tuple(hooklib.CMP_R)

BODY, INSIDE, OUTLINE = 1, 2, 3
WHITE, YELLOW, CYAN, GREEN, BLACK = 0xFF, 0xFC, 0x1F, 0x1C, 0          # not-address: the Spectrum's bright papers as the Next's bytes
# the palettes: the player's draw, the five kinds of enemy (a burst and a bird take the kind they belong to), the shots
KINDS = ('player', 'kind1', 'kind2', 'kind3', 'kind4', 'kind5', 'shot')
COLOUR = dict(player=WHITE, kind1=WHITE, kind2=YELLOW, kind3=CYAN, kind4=YELLOW, kind5=GREEN, shot=WHITE)
FREE = (0x03, 0xE0, 0x1C, 0xFF, 0xA0, 0x14, 0xB6, 0xB4, 0xFC, 0x1F, 0xE3, 0x16)          # not-address: entries 4-15, for painting
# (name, site, how many, lines): the picture's number is its place in this order, as in the asm
SETS = (('player', 'player', 8, 32), ('bird', 'bird', 6, 24), ('burst', 'burst', 4, 24), ('kind2', 'kind2', 6, 24), ('kind3', 'kind3', 8, 24),
        ('kind4', 'kind4', 8, 24), ('kind5', 'kind5', 8, 24), ('shot', 'shot', 10, 8))
PICTURES = tuple(('%s:%d' % (n, i), n, S('local.pictures.' + s) + i * h * (2 if n == 'shot' else 6), h) for n, s, k, h in SETS for i in range(k))
WALL = len(PICTURES)
BODIES = next(i for i, p in enumerate(PICTURES) if p[1] == 'shot')
RINGED = ('kind5',)             # a row of paper stands outside the artist's black line: not shown

# site, entry, name
HOOKS = (('player.draw', 'st_player', 'player draws'), ('enemy.draw', 'st_enemy', 'enemy draws'), ('shot.draw', 'st_shot', 'shots'),
         ('frame.commit', 'st_commit', 'passes'), ('map.drawn', 'st_map', 'map walks')) + tuple(
             (n, 'st_gen', 'texts of the end' if n == 'over.text' else 'draws shown' if n in ('pause.drawn', 'ending.drawn', 'ending.shown', 'sinking.drawn') else 'clears')
             for n in ('pause.drawn', 'ending.drawn', 'ending.shown', 'sinking.drawn', 'over.text', 'ending.window', 'screen.clear', 'window.open',
                       'colours.clear', 'title.panel', 'change.right', 'change.left'))
SITE = {S('local.' + n): (n, name) for n, _e, name in HOOKS}


def load_profile():
    return enginekit.load_profile(GAME)


def is_outcast(snap):
    return T.accepts(snap)


# ---- the pictures ----------------------------------------------------------------------------------------------------------

def _np():
    import numpy
    return numpy


def planes(get, a, lines, wide=3):
    """A picture -> (its mask's set dots, its drawing's): what a mask leaves and no line covers is the scenery"""
    np = _np()
    raw = np.array([get(a + i) for i in range(2 * wide * lines)], np.uint8)
    return tuple(np.unpackbits(raw[k::2].reshape(lines, wide), axis=1).astype(bool) for k in (0, 1))


def _near(a):
    np = _np()
    p = np.pad(a, 1, constant_values=True)
    return p[:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, :-2] | p[1:-1, 2:]


def look(mask, ink, ringed=False):
    """The palette entries of a picture's dots"""
    np = _np()
    see = mask & ~ink
    if ringed:
        see = see | (~mask & ~ink & _near(see))
    return np.where(see, 0, np.where(ink, np.where(_near(see), OUTLINE, INSIDE), BODY)).astype(np.uint8)


class Art:
    """The patterns from the game's bytes. cmap: {(name, line, byte): 8 entries}: a painted map (line, byte: of the picture's box with a dot
    of room round it)"""

    def __init__(self, get, cmap=None):
        np = _np()
        self.cmap, self.at, self.boxes, self.patterns, self.steps = dict(cmap or {}), {}, {}, [], []
        for name, kind, a, h in PICTURES:
            wide = 1 if kind == 'shot' else 3
            pic = np.pad(look(*planes(get, a, h, wide), kind in RINGED), 1)
            for (nm, y, b), v in self.cmap.items():
                if nm == name:
                    for i in range(8):
                        if y < pic.shape[0] and 8 * b + i < pic.shape[1] and pic[y, 8 * b + i] and v[i]:
                            pic[y, 8 * b + i] = v[i]
            self.boxes[name] = pic
            d = 1 if kind == 'player' else 0            # 32 lines fill the patterns: no room above and below
            cuts = [(d, d)] if kind == 'shot' else [(d + 16 * i, d + 16 * j) for j in (0, 1) for i in (0, 1)]
            big, spots = np.pad(pic, ((0, 32), (0, 32))), []
            for x, y in cuts:
                q = big[y:y + 16, x:x + 16]
                spots.append((x - 1, y - 1, len(self.patterns)))
                self.patterns.append(bytes((q[:, ::2] << 4 | q[:, 1::2]).ravel()))
            self.at[name] = ('at', spots)
            self.steps.append((name, kind, a, h, wide, cuts))


def recipe(art, bank):
    """The same patterns as steps for the start-up (startpics.py)"""
    r = startpics.Recipe()
    r.dest(bank)
    SEE, PAPER, INK, RING, EDGE = 4, 1, 2, 8, 64        # not-address: bits of the canvas

    def dressed(q):
        q.near(SEE, SEE | PAPER, EDGE)
        q.map({SEE: 0, PAPER: BODY, INK: INSIDE, INK | EDGE: OUTLINE})
    for name, kind, a, h, wide, cuts in art.steps:
        r.mark()
        r.size(8 * wide + 2, h + 2)
        r.read(PAPER, a, wide, h, byte=2, line=2 * wide, x=1, y=1, invert=True)
        r.read(INK, a + 1, wide, h, byte=2, line=2 * wide, x=1, y=1)
        r.map({0: SEE, INK | PAPER: INK})
        if kind in RINGED:
            r.near(SEE, SEE | INK, RING)
            r.map({PAPER | RING: SEE})
        r.piece('dressed', dressed)
        rows = [(8 * b, y, v) for (nm, y, b), v in art.cmap.items() if nm == name and any(v)]
        if rows:
            r.paint(rows)
        r.cut(cuts)
    return r


def palette():
    out = bytearray()
    for k in KINDS:
        out += bytes((0, COLOUR[k], BLACK, BLACK)) + bytes(FREE)
    return bytes(out.ljust(256, b'\0'))


class Patch:
    name = 'Outcast figures -> hardware sprites over the game\'s own screen (pictures made at start-up)'
    uses_printer_buffer = False
    keep_printer_buffer = True          # the game keeps something there
    hook_page_data = b''
    tail_addr = S('local.scratch.tail')

    def __init__(self, prof=None, cmap=None, poke=None, unhook=()):
        """poke: {(part, offset) or 'palette': bytes} for a broken build, part 'code', 'stub'; unhook: sites left as the game's"""
        self.prof, self.cmap, self.poke = prof or load_profile(), cmap, dict(poke or {})
        h = self.prof['hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        self.setup_call = y['SETUP_ORG']
        self.code, self.stub, setup = (bytearray.fromhex(h[k]) for k in ('code', 'stub', 'setup'))
        self.code[:INDEX] = bytes([WALL]) * INDEX
        for i, p in enumerate(PICTURES):
            self.code[p[2] >> 4] = i
        pal = bytearray(palette())
        for k, v in self.poke.items():
            if k == 'palette':
                for i, c in v.items():
                    pal[i] = c
                continue
            part = {'code': self.code, 'stub': self.stub}[k[0]]
            part[k[1]:k[1] + len(v)] = v
        self.stub_extra = bytes(setup) + bytes(pal)
        self.work = S('local.scratch.stub')
        self.sites = [(S('local.' + n), T.expected('local.' + n)[:3], LIFT_JP + y[e].to_bytes(2, 'little')) for n, e, _n in HOOKS if n not in unhook]
        self.sites.append((self.work, bytes(len(self.stub)), bytes(self.stub)))
        self.extra_banks, self.pages, self.art = {}, {}, None

    def set_art(self, ram):
        y = self.syms
        self.art = art = Art(lambda a: ram[a - RAM], self.cmap)
        code = bytearray(self.code.ljust(PAGE, b'\0'))
        face = S('local.var.facing') - RAM
        if ('code', y['loadface']) not in self.poke:
            code[y['loadface']:y['loadface'] + 8] = ram[face:face + 8]
        pats = b''.join(art.patterns)
        self.pages = {y['CODEPG']: bytes(code)}
        for i in range(4):
            self.pages[y['PATPG'] + i] = pats[PAGE * i:PAGE * (i + 1)].ljust(PAGE, b'\0')
        self.start_pictures = recipe(art, y['PATPG'] // 2)
        self.extra_banks = {p // 2: self.pages.get(p, bytes(PAGE)) + self.pages.get(p + 1, bytes(PAGE)) for p in sorted(self.pages) if not p & 1}

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Outcast patch expects a 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        for s in T.check(_view(ram)):
            raise ValueError('not the Outcast program this was made from: site %s holds %s, expected %s' % (s[0], s[2], s[1]))
        for a, old, _new in self.sites:
            if bytes(ram[a - RAM:a - RAM + len(old)]) != bytes(old):
                raise ValueError('not the Outcast program this was made from: %04X' % a)
        self.set_art(ram)
        self.ram = bytes(ram)
        for a, _old, new in self.sites:
            ram[a - RAM:a - RAM + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:RAM]), bytes(ram[RAM:2 * RAM]), bytes(ram[2 * RAM:])


def _view(ram):
    class View:
        machine = '48K'
        memory = bytes(RAM) + bytes(ram)
    return View


# ---- painting (docs/COLOURS.md, docs/ENGINE_CONTRACT.md) ---------------------------------------------------------------------

COLOURS = 'docs/profiles/outcast_colours.json'     # a painted colour map; none yet
OWN = 'his black line is the picture itself and its 32 lines fill the patterns: no outline is worked out'

RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(banks=(14, 15), body=BODY, inside=INSIDE, outline=OUTLINE, bare={'player': OWN}),
            'note': 'key = SET:picture:line,byte of the figure\'s box (one dot of margin round it); eight values 1-15, 0 = the default'}
scenery_map = scenerypaint.ula_map


def map_key(k):
    kind, n, at = k.split(':')
    y, b = at.split(',')
    return kind + ':' + n, int(y), int(b)


def colour_map():
    from . import coloursheet, recolour as rc
    p = rc.build_colours_path(COLOURS)
    p = p if os.path.isabs(p) else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), p)
    return {map_key(k) if isinstance(k, str) else k: v for k, v in coloursheet.load(p).items()}


def colour_identity(peek):
    d = hashlib.md5()
    for name, kind, a, h in PICTURES:
        d.update(name.encode() + b''.join(p.tobytes() for p in planes(peek, a, h, 1 if kind == 'shot' else 3)))
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'outcast-1: SET:picture:line,byte', 'inputs': d.hexdigest(), 'geometry': None}


def figure_blocks(_nex):
    """The 16-colour block a set of pictures is shown with"""
    return {n: KINDS.index({'bird': 'kind1', 'burst': 'kind1'}.get(n, n)) for n, *_r in SETS}


def _build_of(nex, cmap=None):
    from .recolour import banks
    have, p = banks(nex), Patch(cmap=cmap)
    ram, hook = have[5] + have[2] + have[0], have.get(p.syms['CODEPG'] // 2, b'')
    if hook[:p.syms['credit']] != p.code[:p.syms['credit']]:
        raise ValueError('not an Outcast sprite build of this version')
    p.set_art(ram)
    return p


def recolour(nex, cmap):
    from .recolour import banks
    p = _build_of(nex, {map_key(k) if isinstance(k, str) else k: v for k, v in cmap.items()})
    have, first = banks(nex), p.syms['PATPG'] // 2
    new = {b: p.extra_banks[b] for b in range(first, max(p.extra_banks) + 1)}
    if any(len(have.get(b, b'')) != len(v) for b, v in new.items()):
        raise ValueError('not an Outcast sprite build of this version')
    out, changed = startpics.repaint(nex, p, new)
    return out, {'banks changed': changed, 'map entries': len(cmap)}


def paint_figures(nex):
    return _build_of(nex).art.at


def look_pictures(snapshot):
    """For the look check: [(name, ink, body, line, mask)] of every figure as sets of dots: the original's set dots, what the build
    fills, the artist's own lines round it, all the original's draw changes"""
    from skoolkit.snapshot import Snapshot
    np = _np()
    ram = bytes(Snapshot.get(snapshot).ram())
    art, out = Art(lambda a: ram[a - RAM]), []

    def dots(a):
        return {(int(x), int(y)) for y, x in zip(*np.nonzero(a))}
    for name, _kind, a, h, wide, _c in art.steps:
        mask, ink = (np.pad(v, 1, constant_values=c) for v, c in zip(planes(lambda q: ram[q - RAM], a, h, wide), (True, False)))
        pic = art.boxes[name]
        out.append((name, dots(ink), dots((pic > 0) & (pic != OUTLINE)), dots(pic == OUTLINE), dots(~mask | ink)))
    return out


# ---- build -------------------------------------------------------------------------------------------------------------------

def build(z80, out, name, say=print):
    import copy
    from . import z80tonex as zt
    from .nextboot import check
    good, built = True, None
    for label, tail, patch in (('Plain', '', tailplace.PlainAltrom(keep_printer_buffer=True)), ('Sprites', '_sprites', Patch(cmap=colour_map()))):
        patch.tail_addr = Patch.tail_addr
        path = os.path.join(out, name + tail + '.nex')
        conv = zt.convert(z80, path, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
        at = (conv[1], conv[1] + len(conv[2]))
        bad = check(path, z80, copy.deepcopy(patch), at) + check(path, z80, copy.deepcopy(patch), at, nexload=True)
        with open(path, 'rb') as f:
            md5 = hashlib.md5(f.read()).hexdigest()
        say('%-10s: %s  %s  tail %04X  boot %s' % (label, os.path.basename(path), md5, conv[1], 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
        good = good and not bad
        if label == 'Sprites':
            same, told = startpics.line(path)
            say(told)
            good, built = good and same, patch
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': {}}, f, indent=1)
    return good, built


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the original -> (Counter, examples[, states]); failures end in '!'."""
    from . import outcast_check
    return outcast_check.verify(patch, rzx_path, stop, collect, progress)


def unit_tests(patch, states=(), enough=None):
    from . import outcast_check
    return outcast_check.unit_tests(patch, states, enough)


def hook_times(checker):
    """The patched places' total 3.5 MHz T: (the original's, the build's)."""
    return checker.c['T original'], checker.c['T build']


def auto(a, z80, name, out, say):
    """Build and prove (nexclash.py)"""
    from . import lookcheck, runchecks, spritecheck, visiblecheck
    from . import outcast_check as ck
    say('Game      : %s' % name)
    say('Engine    : %s (the game\'s own screen; every figure a sprite, its pictures made at start-up)' % GAME)
    ok, patch = build(z80, out, name, say)
    say('Pictures  : %d in %d patterns' % (len(patch.art.at), len(patch.art.patterns)))
    quick = getattr(a, 'quick', None)
    quick = quick and max(quick, ck.SHORTEST)
    for i, r in enumerate(list(a.rzx or [])):
        c, ex, states = ck.verify(patch, r, stop=quick, collect=3)
        last = ck.verify.last
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['sprite layers compared'] or not c['figure draws']:
            fails['nothing checked'] = 1
        text = spritecheck.report(runchecks.RUN, last.seen, declared='')
        if last.seen.without or not last.seen.figures:
            fails['figures without a sprite'] = last.seen.without
        looks = lookcheck.own(runchecks.RUN, last.own, source='screen')
        if last.own.wrong or not last.own.figures:
            fails['a figure is not drawn as the original draws it'] = 1
        u = ck.unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('!')})
        say('Unit      : %d cases, %d sprite layers, every picture at every edge -> %s' % (
            u['unit cases'], u['layers'], 'PASS' if not any(k.endswith('!') for k in u) else 'FAIL %s' % dict(u)))
        say('Verify    : %s  %d frames; %s; %d sprite layers, %d dots; most figures %d, sprites %d, on a line %d, pictures loaded at once %d; %s -> %s' % (
            os.path.basename(str(r)), c['frames'], ', '.join('%d %s' % (c[k], k) for k in ck.NAMES),
            c['sprite layers compared'], c['sprite dots compared'], c['most figures'], c['most sprites'], c['most sprites on a line'],
            c['most pictures loaded at once'], text, 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        say('            %d draws of a picture the game was turning, shown turned; %s' % (c['pictures half turned'], last.pace_line()))
        say('            ' + looks)
        for k, v in list(ex.items()) + list(ck.UNIT_EX.items()):
            say('            %s: %s' % (k, str(v)[:300]))
        if not i:
            outcomes = {}
            for n, p in ck.negative_patches(z80):
                bad = sorted(k for k in ck.unit_tests(p, states, enough=3) if k.endswith('!'))
                outcomes[n] = bool(bad)
                say('Negative  : %s -> %s' % (n, 'caught (%s)' % bad[0][:-6] if bad else 'MISSED'))
            runchecks.negatives(runchecks.RUN, outcomes)
            say('Negative  : %d of %d caught' % (sum(outcomes.values()), len(outcomes)))
            ok = ok and all(outcomes.values())
            ok = visiblecheck.report(runchecks.RUN, ck.VIS_METHOD, c['figure draws'], c['a hook writes the screen!'],
                                     c['draws that would show']).get('status') != 'fail' and ok
        ok = ok and not fails
    if not a.rzx:
        say('Verify    : no recording: build only')
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
