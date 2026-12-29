"""Harrier Attack! (Durell 1983, 16K): everything that moves as hardware sprites behind the screen's ink.
Facts and design: games/harrier_attack.md; hooks: asm/harrier_attack_hooks.asm; the game's places:
docs/sites/harrier_attack.json (no game address stands in this module).

Every picture is one 8x8 cell of one printer, and every figure stands on the sky's paper. The game reads the attributes back as its
collision map: they stay the original's, only the figures' pixels are left 0. The sky's colour is see-through and the sprites lie
between the screen and the sky: clouds, ground and panel hide them dot by dot. The pictures are made here from the game's character
set, all in sprite memory from the start: 1 body, 2 the gaps inside, 3 the outline, 4-15 free for painting.

Verify: the original and the patched code from the same recorded state at every patched place: registers (R too), memory, the screen,
the time; the sprites against a list kept from the original's prints and variables, and that list against the original's screen.
"""
import collections
import hashlib
import json
import os

from . import enginekit, hooklib, hwaddr, runchecks, scenerypaint, sitetable, spritecheck, startpics, tailplace, visiblecheck

GAME = 'harrier_attack'
T = sitetable.load(GAME)
S = T.site
RAM, PAGE = hwaddr.BANK_SIZE, 0x2000                    # not-address: a Next memory page
LIB_PAGE, LIB_AT = 26, 7 * PAGE                         # not-address: the patterns' Next page; slot 7
SCRATCH, SCRATCH_END = S('scratch.area'), S('scratch.area') + 0xF00     # not-address: the hook area's size
ROM_PAGE, ROM_REGS = 24, 0x386E     # not-address: the Next page and the empty ROM place of the start-up's register block (tailplace.PlainAltrom)
IM_POINTS, IM_ENDS = 24, 40         # not-address: places spread over each hook where a unit case takes the interrupt; every one of the first and last
TAIL_ADDR = 0xB000                                      # not-address: the start-up tail, in free RAM above the 16K game
SETUP = 0xD000                                          # not-address: the loader stub's own setup origin
PRINT, BUMP, SHIFT, TAIL = S('local.print.body'), S('local.scrollstart'), S('local.scrolldone'), S('local.frame.tail')
CRASH, LAND, HIDE, DOT = S('local.crash.done'), S('local.land.drawn'), S('local.play.exit'), S('local.wreck.dot')
PILOTS = (S('local.land.pilot'), S('local.land.again_pilot'), S('local.land.after_pilot'))
# place: (site, hook, opcode, bytes replaced, name)
HOOKS = {PRINT: ('local.print.body', 'h_print', 0xC3, 3, 'prints'), BUMP: ('local.scrollstart', 'h_bump', 0xCD, 3, 'scrolls'),
         SHIFT: ('local.scrolldone', 'h_shift', 0xCD, 3, 'scrolled frames'), TAIL: ('local.frame.tail', 'h_tail', 0xCD, 3, 'finished passes'),
         CRASH: ('local.crash.done', 'h_crash', 0xCD, 3, 'crash steps'), LAND: ('local.land.drawn', 'h_land', 0xC3, 3, 'landing steps'),
         HIDE: ('local.play.exit', 'h_hide', 0xCD, 3, 'play ends')}
HOOKS.update({a: (n, 'h_pilot', 0xCD, 3, 'landing waits') for a, n in zip(PILOTS, ('local.land.pilot', 'local.land.again_pilot', 'local.land.after_pilot'))})
NAMES = tuple(dict.fromkeys(h[4] for h in HOOKS.values()))
DOT_STORE = 2                                           # not-address: LD (HL),A in the pieces' XOR loop
INTERIORS = {a + k: a for a, h in HOOKS.items() for k in range(1, h[3])}
CMP = hooklib.CMP_R                                     # R included: the game draws its chances from it
DEAD = 32                                               # not-address: bytes below the game's stack pointer a hook may use
FAST = 6.5                                              # 28 MHz over 3.5 with the memory's waits, the slower core's
RA, RB, RC, RDE, RH, RL, RSP, RPC, RT = 0, 2, 3, 4, 6, 7, 12, 24, 25      # not-address: simulator register indexes
LIMIT = 200000                                          # not-address: instruction budget of one patched place
SKY, CLOUD, XORED = 45, 47, 5                           # not-address: attributes; what a crash piece turns
ROWS, MAXG = 16, 110                                    # not-address: rows of the play area; the asm's MAXG

# ---- the pictures ----------------------------------------------------------------------------------------------------------
WRECK_AS_PIECE = {104: 77, 105: 78}                     # not-address: the asm's own codes: the enemy's wreck as a crash piece
# kind: (attribute in the map or None, groups of codes: side by side, or one over the other)
KINDS = {'harrier': (40, ((102, 103), (47, 48))), 'enemy': (42, ((88, 89),)), 'piece': (None, ((72,), (73,), (74,), (75,), (76,), (104,), (105,))),
         'wreck': (43, ((77, 78),)), 'pilot': (40, ((79,), (80,), (81,), (82,))), 'missile': (41, ((90,), (91,), (92,))), 'rocket': (None, ((93,),)),
         'bomb': (41, ((94,), (95,))), 'flak': (43, ((96,), (97,))), 'explosion': (43, ((98, 100),))}       # not-address: character codes
STACKED = ('explosion',)
PLANE, ROCKET = (102, 103), 93                          # not-address: codes shown from the game's variables
KIND_OF = {c: k for k, (_a, gs) in KINDS.items() for g in gs for c in g}
ATTR_OF = {c: KINDS[k][0] for c, k in KIND_OF.items() if KINDS[k][0] is not None and c not in PLANE}
OWN, NEVER = 0xFF, 1                                    # not-address: the asm's OWN; an attribute no picture has
BODY, INSIDE, OUTLINE = 1, 2, 3
BLACK, BLUE, RED, MAGENTA, WHITE, BRIGHT = 0x00, 0x02, 0xA0, 0xA2, 0xB6, 0xFF           # colours, RRRGGGBB
COLOUR_OF = {'harrier': BLACK, 'enemy': RED, 'piece': BLACK, 'wreck': MAGENTA, 'pilot': BLACK, 'missile': BLUE, 'rocket': BLUE,
             'bomb': BLUE, 'flak': MAGENTA, 'explosion': MAGENTA}
FREE = (0x03, 0xE0, 0xE3, 0x14, 0x1C, 0x16, 0x1F, 0xB4, 0xFC, 0x92, 0xD0, 0x88)         # not-address: entries 4-15, to paint with
OUTLINED = ()                                           # the kinds with an outline in the default build
SMALL_GAP = 24                                          # not-address: dots: a closed gap up to this size belongs to the figure


def _np():
    import numpy
    return numpy


def load_profile():
    return enginekit.load_profile(GAME)


def is_harrier_attack(snap):
    """The unpatched game's bytes at every named site (machine included), in a SkoolKit snapshot or a z80tonex one."""
    if getattr(snap, 'machine', None) is None and hasattr(snap, 'banks'):
        if getattr(snap, 'is128', False):
            return False
        from types import SimpleNamespace
        snap = SimpleNamespace(machine='48K', memory=bytes(RAM) + bytes(snap.banks[5]) + bytes(snap.banks[2]) + bytes(snap.banks[0]))
    return T.accepts(snap)


def character(get, code):
    """A code's eight lines of the game's character set -> dots."""
    np, at = _np(), S('local.charbase') + 8 * WRECK_AS_PIECE.get(code, code)
    return np.unpackbits(np.array([[get(at + i)] for i in range(8)], np.uint8), axis=1).astype(bool)


def beside(d):
    """Dots up, down, left or right of a dot."""
    p = _np().pad(d, 1)
    return p[:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, :-2] | p[1:-1, 2:]


def look(ink, outlined):
    """Ink with a margin of one dot -> the picture: body, closed small gaps, outline."""
    np = _np()
    d = np.pad(ink, 1)
    out = np.zeros(d.shape, bool)
    out[0], out[-1], out[:, 0], out[:, -1] = True, True, True, True
    out &= ~d
    while True:
        more = (out | beside(out)) & ~d
        if (more == out).all():
            break
        out = more
    gap = ~d & ~out
    if gap.sum() > SMALL_GAP:
        gap[:] = False
    img = d * BODY + gap * INSIDE
    if outlined:
        img[beside(d) & (img == 0)] = OUTLINE
    return img.astype(np.uint8)


class Art:
    """Every picture cut into patterns, one a cell with its margin, and the hooks' tables. cmap: a painted map (recolour)."""

    def __init__(self, get, cmap=None, outlined=OUTLINED):
        np = _np()
        self.tiles, self.at, self.of, used = [], {}, {}, set()
        self.tables = [bytearray([v]) * 256 for v in (NEVER, 0, 0, 0)]                  # not-address: one byte a code
        for row, (kind, (_attr, groups)) in enumerate(KINDS.items()):
            for group in groups:
                img = look(np.concatenate([character(get, c) for c in group], 0 if kind in STACKED else 1), kind in outlined)
                for (y, x), v in ((k[2:], v) for k, v in (cmap or {}).items() if k[:2] == (kind, group[0])):
                    if y < img.shape[0] and 8 * x < img.shape[1]:
                        part = img[y, 8 * x:8 * x + 8]
                        new = np.array(v[:len(part)], np.uint8)
                        part[:] = np.where((new > 0) & (part > 0), new, part)
                        used.add((kind, group[0], y, x))
                pieces = []
                for i, c in enumerate(group):           # the margin between two cells belongs to neither: they join
                    first, last = 8 * i + (i > 0), 8 * i + (9 if i + 1 < len(group) else 10)
                    cell, box = np.zeros((16, 16), np.uint8), img[first:last] if kind in STACKED else img[:, first:last]
                    dy, dx = (int(i > 0), 0) if kind in STACKED else (0, int(i > 0))
                    cell[dy:dy + box.shape[0], dx:dx + box.shape[1]] = box
                    n = len(self.tiles)
                    self.tiles.append((cell[:, 0::2] << 4 | cell[:, 1::2]).tobytes())
                    pieces.append((0, 8 * i, n) if kind in STACKED else (8 * i, 0, n))
                    self.of[c] = n
                    own = c in PLANE or c == ROCKET
                    for t, value in zip(self.tables, (OWN if own else ATTR_OF.get(c, NEVER), 16 * row, 0xC0 | n >> 1, 0x80 | (n & 1) << 6)):
                        t[c] = value
                self.at['%s:%d' % (kind, group[0])] = ('at', pieces)
        left = set(cmap or {}) - used
        if left:
            raise ValueError('no such place in a picture: %s' % (sorted(left)[:3],))


def recipe(cmap=None, outlined=OUTLINED):
    """The same patterns as steps for the start-up (startpics.py): look()'s rule on the game's own characters, a pattern a cell"""
    ink, out, gap, line = 1, 2, 4, 8

    def rule(edge):
        def steps(q):
            q.flood(ink | out, 0, out)
            q.map({0: gap})
            q.limit(gap, SMALL_GAP)
            if edge:
                q.near(ink, ink | gap, line)
            q.map({ink: BODY, gap: INSIDE, line: OUTLINE, line | out: OUTLINE}, 0)
        return steps
    r = startpics.Recipe()
    r.dest(LIB_PAGE // 2)
    for kind, (_attr, groups) in KINDS.items():
        for group in groups:
            down, n = kind in STACKED, len(group)
            w, h = (10, 8 * n + 2) if down else (8 * n + 2, 10)
            for i in range(n):                          # a cell at a time: the margin between two belongs to neither
                r.size(w, h)
                for k, c in enumerate(group):
                    r.read(ink, S('local.charbase') + 8 * WRECK_AS_PIECE.get(c, c), 1, 8, x=1 + 8 * k * (not down), y=1 + 8 * k * down)
                r.piece('outlined' if kind in outlined else 'plain', rule(kind in outlined))
                rows = [(8 * k[3], k[2], v) for k, v in (cmap or {}).items() if k[:2] == (kind, group[0]) and any(v)]
                if rows:
                    r.paint(rows)
                if i:                                   # the row or column of the cell before
                    r.keep(*((0, 8 * i, w, 1) if down else (8 * i, 0, 1, h)))
                if i + 1 < n:                           # what lies behind this cell
                    r.keep(*((0, 8 * i + 9, w, 9) if down else (8 * i + 9, 0, 9, h)))
                r.cut([(0, 8 * i) if down else (8 * i, 0)])
    return r


def palette():
    return b''.join(bytes((c, 1 if c & 3 else 0)) for k in KINDS for c in (0, COLOUR_OF[k], WHITE if k == 'pilot' else COLOUR_OF[k],
                                                                           BRIGHT if COLOUR_OF[k] == BLACK else BLACK, *FREE))


# the colour the original shows for BRIGHT * 8 + colour, as the Next's 8-bit value (bright magenta: E7, as the Next gives it)
ZX = (0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF)      # not-address: colours


def wrong_colours(writes):
    """Every attribute byte through the screen palette the start-up leaves: -> [(attribute, 'ink' or 'paper', entry, value)] where
    the Next would not show the original's colour. An entry not written counts as wrong (the machine's own value is unknown, and
    may be the see-through one). See-through shows the colour behind everything (NextReg 0x4A)."""
    ula, control, index, see, behind = {}, 0, 0, None, None
    for r, v in writes:
        if r == 0x43:                                   # not-address: NextRegs
            control = v
        elif r == 0x40:                                 # not-address: the same
            index = v
        elif r == 0x41:                                 # not-address: the same
            if not control & 0x70:                      # not-address: the screen's first palette
                ula[index] = v
            index += 1
        elif r == 0x14:                                 # not-address: the same
            see = v
        elif r == 0x4A:                                 # not-address: the same
            behind = v
    out = []
    for a in range(256):
        bright = a >> 3 & 8
        for side, entry, colour in (('ink', bright + (a & 7), bright + (a & 7)), ('paper', 16 + bright + (a >> 3 & 7), bright + (a >> 3 & 7))):   # not-address: entries
            value = ula.get(entry)
            if value is None or (behind if value == see else value) != ZX[colour]:
                out.append((a, side, entry, value))
    return out


# ---- the patch ---------------------------------------------------------------------------------------------------------------
class Patch:
    name = 'Harrier Attack: figures -> hardware sprites behind the screen\'s ink (RAM hooks above the 16K game)'
    uses_printer_buffer = True          # the game's variables live at 0x5B00; NEXLOAD clears it, the stub puts them back
    keep_printer_buffer = True
    hook_page_data = b''
    setup_call = SETUP
    tail_addr = TAIL_ADDR

    altrom = None

    def __init__(self, prof=None, cmap=None, poke=None, unhook=(), own_rom=True, late_im=False):
        """poke: {label: bytes} for a broken build; unhook: places left as the game's; own_rom False: the Next's own ROM left in; late_im: I given back before IM 1."""
        self.prof, self.cmap = prof or load_profile(), cmap
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.code, self.setup = bytearray.fromhex(h['ram']), bytearray.fromhex(h['setup'])
        if SCRATCH + len(self.code) > SCRATCH_END:
            raise ValueError('hook code outside scratch.area')
        for k, v in (poke or {}).items():
            to, at = (self.setup, self.syms[k] - SETUP) if self.syms[k] >= SETUP else (self.code, self.syms[k] - SCRATCH)
            to[at:at + len(v)] = v
        if late_im:
            self.code = bytearray(bytes(self.code).replace(b'\xed\x56\xed\x47', b'\xed\x47\xed\x56'))       # not-address: IM 1 / LD I,A
        at = self.syms['colours'] - SETUP
        self.setup[at:at + 32 * len(KINDS)] = palette()
        self.stub_extra, self.unhook, self.extra_banks, self.art, self.sites = bytes(self.setup), unhook, {}, None, []
        self.roms = {}
        if own_rom:                     # the clouds come from ROM bytes: Sinclair's 48K ROM as the alternate ROM
            from . import z80tonex as zt
            self.page = zt.rom48()[0x2000:0x4000]      # not-address: the upper 8K of the ROM file
            self.slot1, self.altrom, self.sinclair_rom = (ROM_PAGE, ROM_REGS), (ROM_REGS, ROM_REGS + 20), True
            self.roms = {ROM_PAGE // 2: self.page + bytes(8192)}

    def set_art(self, get):
        self.art = Art(get, self.cmap)
        for name, t in zip(('FATTR', 'FROW', 'FAT3', 'FAT4'), self.art.tables):
            at = self.syms[name] - SCRATCH
            self.code[at:at + 256] = t                  # not-address: one byte a code
        self.sites = [(a, T.expected(site)[:n], bytes([op]) + self.syms[sym].to_bytes(2, 'little'))
                      for a, (site, sym, op, n, _name) in HOOKS.items() if a not in self.unhook]
        if DOT not in self.unhook:
            self.sites.append((DOT + DOT_STORE, T.expected('local.wreck.dot')[DOT_STORE:DOT_STORE + 1], b'\0'))
        self.sites.append((SCRATCH, bytes(len(self.code)), bytes(self.code)))
        self.lib = b''.join(self.art.tiles).ljust(RAM, b'\0')
        self.start_pictures = recipe(self.cmap)

    def apply(self, snap):
        if not is_harrier_attack(snap):
            raise ValueError('Not the supported Harrier Attack snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        self.set_art(lambda a: ram[a - RAM])
        for a, old, new in self.sites:
            if bytes(ram[a - RAM:a - RAM + len(old)]) != old:
                raise ValueError('unexpected bytes at %04X' % a)
            ram[a - RAM:a - RAM + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:RAM]), bytes(ram[RAM:2 * RAM]), bytes(ram[2 * RAM:])
        self.info = tailplace.place(self, snap, keep_printer_buffer=True)
        self.extra_banks = {**self.roms, LIB_PAGE // 2: self.lib}


# ---- painting (docs/COLOURS.md, docs/ENGINE_CONTRACT.md) ---------------------------------------------------------------------
COLOURS = 'docs/profiles/harrier_attack_colours.json'   # a painted colour map; none yet: the colours above
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(banks=(LIB_PAGE // 2,), body=BODY, inside=INSIDE, outline=OUTLINE,
                          bare={k: 'loose single dots: an outline would make blocks of them' for k in ('flak', 'explosion')}),
            'note': 'key = KIND:code:line,byte of the picture (its margin included); eight values 1-15, 0 = the default'}
scenery_map = scenerypaint.ula_map


def map_key(k):
    kind, n, at = k.split(':')
    y, b = at.split(',')
    return kind, int(n), int(y), int(b)


def colour_map():
    from . import coloursheet, recolour as rc
    p = rc.build_colours_path(COLOURS)
    p = p if os.path.isabs(p) else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), p)
    return {map_key(k) if isinstance(k, str) else k: v for k, v in coloursheet.load(p).items()}


def colour_identity(peek):
    """The colour map's keys and the game bytes they follow: the figures' characters."""
    d = hashlib.md5()
    for c in sorted(KIND_OF):
        d.update(b'%d' % c + character(peek, c).tobytes())
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': GAME + '-1: KIND:code:line,byte', 'inputs': d.hexdigest(), 'geometry': None}


def _build_of(nex, cmap=None):
    from .recolour import banks
    have = banks(nex)
    ram, p = have[5] + have[2] + have[0], Patch(cmap=cmap)
    p.set_art(lambda a: ram[a - RAM])
    at = SCRATCH - RAM
    if ram[at:at + len(p.code)] != bytes(p.code) or LIB_PAGE // 2 not in have:
        raise ValueError('not a Harrier Attack sprite build of this version')
    return p


def recolour(nex, cmap):
    """This engine's sprite .nex + a colour map -> (new .nex, info): the patterns made again; anything else is refused."""
    p = _build_of(nex, {map_key(k) if isinstance(k, str) else k: v for k, v in cmap.items()})
    out, changed = startpics.repaint(nex, p, {LIB_PAGE // 2: p.lib})
    return out, {'banks changed': changed, 'map entries': len(cmap)}


def paint_figures(nex):
    """The pictures of a build as their patterns (figpaint): KIND:first code."""
    return _build_of(nex).art.at


def build(z80, out, name, say=print):
    """The plain and the sprite build with their boot checks. -> (ok, patch applied)"""
    from . import z80tonex as zt
    good, patch = True, Patch(cmap=colour_map())
    plain = tailplace.PlainAltrom(keep_printer_buffer=True)
    plain.uses_printer_buffer = True
    for label, tail, p in (('Plain', '', plain), ('Sprites', '_sprites', patch)):
        path = os.path.join(out, name + tail + '.nex')
        zt.convert(z80, path, None, True, quiet=True, patch=p)
        bad = tailplace.boot_check(path, z80, p) + tailplace.boot_check(path, z80, p, nexload=True)
        with open(path, 'rb') as f:
            md5 = hashlib.md5(f.read()).hexdigest()
        if label == 'Sprites':
            say(tailplace.line(p.info))
        say('%-10s: %s  %s  boot %s' % (label, os.path.basename(path), md5, 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
        good = good and not bad
        if label == 'Sprites':
            same, told = startpics.line(path)
            say(told)
            good = good and same
    return good, patch


# ---- the verifier ----------------------------------------------------------------------------------------------------------
class Over:
    """64K of memory: writes stay in an overlay over what `get` reads; writes to the ROM are dropped and counted."""

    def __init__(self, get, own=None):
        self.get, self.ov, self.romw = get, dict(own or {}), 0

    def __getitem__(self, a):
        if isinstance(a, slice):
            return [self[i] for i in range(*a.indices(65536))]          # not-address: 64K of memory
        v = self.ov.get(a)
        return self.get(a) if v is None else v

    def __setitem__(self, a, v):
        if a < RAM:
            self.romw += 1
        else:
            self.ov[a] = v

    def __len__(self):
        return 65536                                    # not-address: 64K of memory


class Next(hooklib.NextModel):
    """The Next as the hooks see it, with the patterns' page behind slot 7 and the palettes."""
    lib_ = None

    def nextreg(self, reg, v):
        hooklib.NextModel.nextreg(self, reg, v)
        self.__dict__.setdefault('wrote_', []).append((reg, v))
        if reg == 0x57 and v == LIB_PAGE and self.lib_:
            for i, b in enumerate(self.lib_[:PAGE]):
                self.sim.memory[LIB_AT + i] = b


def _rw():
    from .sk import rw_simulator
    return rw_simulator()


class Figures:
    """What must be seen, from the original alone: codes by cell as it prints them, its variables, its attributes."""

    def __init__(self):
        self.on, self.plane, self.live = {}, False, False

    def copy(self):
        f = Figures()
        f.on, f.plane, f.live = dict(self.on), self.plane, self.live
        return f

    def printed(self, R):
        code, attr, at = R[RB], R[RC], (R[RH], R[RL] & 31)
        if at[0] < ROWS and code not in PLANE and code != ROCKET:
            self.on.pop(at, None)
            if ATTR_OF.get(code) == attr:
                self.on[at] = code

    def scroll(self):
        self.on = {(y, x - 1): c for (y, x), c in self.on.items() if x}

    def tidy(self, get):
        """A cell the game has taken back or printed over holds its figure no more."""
        for (y, x), c in list(self.on.items()):
            a, own = get(hwaddr.ATTR + 32 * y + x), ATTR_OF[c]
            hit = a == SKY and KIND_OF[c] == 'enemy' and get(S('local.state.enemy')) == 3
            if a not in (CLOUD, own, own ^ XORED) and not hit:
                del self.on[y, x]

    def shown(self, get):
        """[(row, column, code, kind)] behind the screen's ink."""
        out = [(y, x, c, KIND_OF[c]) for (y, x), c in sorted(self.on.items())]
        dead, plane = get(S('local.state.dead')), S('local.state.plane')
        if self.live and dead == 2:
            for i in range(3):
                x, y, c, _dy, _dx, falls, _n = (get(S('local.pieces') + 7 * i + k) for k in range(7))
                if falls & 1:
                    c = c if c < 79 else 76 + (c - 76) % 3                              # not-address: codes past the pieces' own
                    out.append((y, x, {77: 104, 78: 105}.get(c, c), 'piece'))
        r = S('local.state.rocket')
        if self.live and get(r) and get(r + 3) >= 3:
            out.append((get(r + 2), get(r + 1), ROCKET, 'rocket'))
        if self.plane and dead < 2:
            out += [(get(plane + 1), get(plane) + i, c, 'harrier') for i, c in enumerate(PLANE)]
        return out


class Checker:
    """Original and build from one state at every patched place, over any source of states: a recording or made-up ones."""

    def __init__(self, patch, collect=0, real=True):
        """real: the states' screens are the original's own; a made-up one holds no Harrier."""
        self.real = real
        if patch.art is None:
            raise ValueError('the patch has no pictures yet: apply() it to the snapshot first')
        self.patch, self.collect, self.states, self.frame = patch, collect, [], 0
        self.c, self.ex, self.fig = collections.Counter(), collections.defaultdict(list), Figures()
        self.psite = {a + k: b for a, _old, new in patch.sites for k, b in enumerate(new)}
        self.own, self.nx = {}, None
        self.rows = {k: i for i, k in enumerate(KINDS)}
        self.setup()
        self.tagged = {}                                # cells whose ink the build leaves out: for the pictures
        self.gone = 0
        self.seen = spritecheck.Passes()

    def setup(self):
        """The start-up code itself fills the sprite memory; registers and patterns against the pictures."""
        mem = Over(lambda a: 0)
        for i, b in enumerate(self.patch.stub_extra):
            mem.ov[SETUP + i] = b
        R = [0] * 30                                    # not-address: more than the simulator's registers
        sim = _rw()(mem, {}, config={'int_active': 0})
        R = sim.registers
        R[RSP], R[RPC] = SCRATCH_END, SETUP
        self.nx = nx = Next(sim)
        nx.lib_ = self.patch.lib
        while R[RSP] <= SCRATCH_END:
            sim.opcodes[mem[R[RPC]]]()
        last = dict(nx.wrote_)
        want = {0x14: 0xE3, 0x4A: 0x16, 0x15: 0x11, 0x4B: 0, 0x43: 0}                   # not-address: colours, layers
        if any(last.get(k) != v for k, v in want.items()) or bytes(nx.pattern[:PAGE]) != self.patch.lib[:PAGE] or nx.sel != 7:
            self.fail('the start-up does not set the sprites')
        colours = [v for r, v in nx.wrote_ if r == 0x44]
        if bytes(colours) != palette():
            self.fail('the start-up does not set the colours')
        wrong = wrong_colours(nx.wrote_)
        if wrong:
            self.fail('a screen colour differs from the original\'s', wrong[:3])
        nx.wrote_ = []

    def fail(self, k, info=()):
        self.c[k + '!'] += 1
        if len(self.ex[k]) < 5:
            self.ex[k].append((self.frame,) + tuple(info))

    def frame_end(self, _sim=None):
        self.frame += 1

    def on_pc(self, pc, sim):
        if pc in HOOKS or pc == DOT:
            self.step(pc, list(sim.registers), sim.memory.__getitem__)

    irq, ran, at = None, 0, 0

    def run(self, mem, R, stops, nx=None, fig=None, irq=None):
        sim = _rw()(mem, {}, config={'int_active': 0})
        r, ops = sim.registers, sim.opcodes
        r[:] = R
        if nx:
            nx.sim, nx.R, nx.real, nx.t_last = sim, r, 0.0, r[RT]
            from . import z80n
            z80n.install(sim, nx.nextreg)
            sim.set_tracer(nx)
        low, prev = R[RSP], 0
        for n in range(LIMIT):
            if irq is not None:
                r[26], was = 1, r[RPC]
                if n >= irq and sim.accept_interrupt(r, mem, prev):
                    irq, self.at = None, was
                    low = min(low, r[RSP])
                    continue
            prev = r[RPC]
            if (r[RPC], r[RSP]) in stops:
                self.ran = n
                self.depth = R[RSP] - low
                return r
            if fig and r[RPC] == PRINT:
                fig.printed(r)
            ops[mem[r[RPC]]]()
            low = min(low, r[RSP])
        return None

    def step(self, pc, R, get, speed=None):
        c, nx, fig = self.c, self.nx, self.fig
        if pc == DOT:
            if R[RB] != 8:                              # not-address: only a piece's first line
                return
            name, stops = 'piece dots', {(DOT + 7, R[RSP])}     # not-address: behind the loop
        else:
            name, sp = HOOKS[pc][4], R[RSP]
            ret = get(sp) | get(sp + 1) << 8
            stops = {PRINT: (ret, sp + 2), LAND: (LAND + 4, sp + 2), BUMP: (BUMP + 3, sp), CRASH: (CRASH + 3, sp),
                     SHIFT: (S('local.bomb.step'), sp - 2), TAIL: (S('keys.read'), sp - 2), HIDE: (S('local.play.end'), sp - 2)}
            stops = {stops.get(pc, (pc + 3, sp))}
        c[name] += 1
        if self.collect and sum(s[0] == pc for s in self.states) < self.collect * (6 if pc in (PRINT, TAIL) else 1) and (
                pc not in (PRINT, TAIL) or c[name] % 97 == 1 or pc == PRINT and R[RB] in KIND_OF and c['kept %d' % R[RB]] < 1):
            if pc == PRINT:
                c['kept %d' % R[RB]] += 1
            self.states.append((pc, list(R), bytes(get(a) for a in range(65536)), dict(self.own),               # not-address: 64K of memory
                                ([list(a) for a in nx.attrs], dict(nx.nr)), fig.copy()))
        if speed is not None:
            nx.nr[7] = speed
        a = Over(get)
        r0 = self.run(a, R, stops, fig=fig if pc in PILOTS else None, irq=None if self.irq is None else 0)
        b = Over(lambda q: get(q) if self.psite.get(q) is None else self.psite[q], self.own)
        clock = nx.nr.get(7, 0) & 3
        try:
            r1 = self.run(b, R, stops, nx, irq=self.irq)
        except Exception as e:                          # a broken hook running away (a negative control)
            r1 = None
            self.fail('%s: crashed' % name, (str(e)[:80],))
        if r0 is None or r1 is None:
            self.fail('%s: did not return' % name)
            return
        took = nx.now()
        c['T original'] += r0[RT] - R[RT]
        c['T build'] += took
        c['T added by ' + name] += took - (r0[RT] - R[RT])
        c['T most added by ' + name] = max(c['T most added by ' + name], int(took - (r0[RT] - R[RT])))
        if self.depth > DEAD + (0 if self.irq is None else DEAD):
            self.fail('%s: stack' % name, (self.depth,))
        diff = [(i, r0[i], r1[i]) for i in CMP if r0[i] != r1[i] and not (pc == DOT and i == RA)]       # A is loaded anew behind every piece
        if diff:
            self.fail('%s: registers' % name, diff[:4])
        if nx.nr.get(7, 0) & 3 != clock:
            self.fail('%s: speed not put back' % name)
        if a.romw != b.romw:
            self.fail('%s: ROM writes' % name)
        self.own = {q: v for q, v in b.ov.items() if SCRATCH <= q < SCRATCH_END}
        figure = pc == PRINT and (R[RB] in PLANE + (ROCKET,) or ATTR_OF.get(R[RB]) == R[RC])
        for q in set(a.ov) | set(b.ov):
            if SCRATCH <= q < SCRATCH_END or r0[RSP] - (DEAD if self.irq is None else 2 * DEAD) - 8 <= q < r0[RSP]:       # under the stack as it ends: an interrupt writes there
                continue
            want = a[q]
            if RAM <= q < hwaddr.ATTR and (figure or pc == DOT or pc in PILOTS and b[q] == 0):
                want = 0 if pc != DOT else get(q)       # a figure: its pixels are not on the screen
            if b[q] != want:
                self.fail('%s: %s' % (name, 'the screen' if q < hwaddr.ATTR + 768 else 'memory'), ('%04X' % q, want, b[q]))       # not-address: the screen's 768 cells
                break
        self.model(pc, name, R, a, figure)

    def model(self, pc, name, R, now, figure):
        fig = self.fig
        if pc == PRINT:
            fig.printed(R)
            self.tag(R, figure, now)
            return
        if pc == DOT:                                   # drawn or taken off by the same XOR
            at = (R[RH] & 24) | R[RL] >> 5, R[RL] & 31  # not-address: a screen address's row
            if not self.tagged.pop(at, None) and now[hwaddr.ATTR + 32 * at[0] + at[1]] not in (CLOUD, CLOUD ^ XORED):
                self.tagged[at] = True
            return
        if pc == BUMP:
            fig.scroll()
            return
        if pc in (SHIFT, TAIL) and pc == SHIFT:
            fig.live = fig.plane = True
            self.tagged = {(y, x - 1): v for (y, x), v in self.tagged.items() if x}
        elif pc == LAND:
            fig.plane = False
        elif pc == HIDE:
            fig.on, fig.live, fig.plane = {}, False, False
            self.tagged = {}
        elif pc == CRASH and not now[S('local.state.dead')]:
            return
        fig.tidy(now.__getitem__)
        self.compare(pc, name, now)

    def tag(self, R, figure, now):
        """The cell's ink in the build's screen: none for a figure."""
        at = R[RH], R[RL] & 31
        if now[hwaddr.ATTR + 32 * at[0] + at[1]] == CLOUD and at[0] < ROWS and R[RC] != CLOUD:
            return
        self.tagged.pop(at, None)
        if figure:
            self.tagged[at] = True

    def compare(self, pc, name, now):
        c, nx, art = self.c, self.nx, self.patch.art
        want = collections.Counter()
        shown = self.fig.shown(now.__getitem__)
        for y, x, code, kind in shown:
            want[31 + 8 * x, 31 + 8 * y, self.rows[kind], art.tiles[art.of[code]]] += 1  # not-address: the screen's corner less the margin
            c['figure cells: ' + kind] += 1
        have = collections.Counter()
        for a in nx.attrs:
            if a[3] & 0x80:
                n = (a[3] & 63) << 1 | a[4] >> 6 & 1
                have[a[0] | (a[2] & 1) << 8, a[1], a[2] >> 4, bytes(nx.pattern[128 * n:128 * n + 128])] += 1           # not-address: a pattern
        self.figures_seen(shown, have)
        c['sprites compared'] += sum(want.values())
        c['most sprites'] = max(c['most sprites'], sum(have.values()))
        if len(self.fig.on) > MAXG:                     # more than the sprites: the first ones, no fault else
            if sum(have.values()) != MAXG + sum(want.values()) - len(self.fig.on):
                self.fail('too many figures')
        elif have != want:
            less, more = want - have, have - want
            self.fail('a figure for a pass without its sprite' if less else 'a sprite without its figure', (name, [k[:3] for k in less][:3], [k[:3] for k in more][:3]))
        if self.real and pc in (TAIL, LAND):
            self.screen(name, shown, now)

    def figures_seen(self, shown, have):
        """The figures the original shows and those for which a visible sprite stands at their place with their picture."""
        left, got, art = collections.Counter(have), [], self.patch.art
        for y, x, code, kind in shown:
            key = 31 + 8 * x, 31 + 8 * y, self.rows[kind], art.tiles[art.of[code]]     # not-address: the screen's corner less the margin
            if left[key]:
                left[key] -= 1
                got.append((y, x, code, kind))
        self.seen.add(self.frame, shown, got)

    def screen(self, name, shown, now):
        """The list against the original's own screen: every figure cell it shows, and no figure where it shows none."""
        c = self.c
        chars = getattr(self, 'chars', None)
        if chars is None:
            chars = self.chars = {k: bytes(now[S('local.charbase') + 8 * k + i] for i in range(8)) for k in KIND_OF if k not in WRECK_AS_PIECE}
        pixels = lambda y, x: bytes(now[hwaddr.SCREEN + ((y & 24) << 8) + ((y & 7) << 5) + x + (i << 8)] for i in range(8))     # not-address: the screen's lines
        at = {(y, x): code for y, x, code, _k in shown}
        dead = now[S('local.state.dead')]
        for y in range(ROWS):
            for x in range(32):
                a = now[hwaddr.ATTR + 32 * y + x]
                if a & 0x38 != 0x28 or a in (SKY, CLOUD, 44, 46):                       # not-address: paper 5 only; surf and tanks
                    continue
                px = pixels(y, x)
                code = next((k for k, v in chars.items() if v == px and (ATTR_OF.get(k) == a or k in PLANE and a == 40 or k == ROCKET and a == 41)), None)
                if code is None or not any(px):
                    continue
                c['cells with a figure, original'] += 1
                if at.get((y, x)) == code:
                    c['cells with their sprite'] += 1
                elif dead and code in PLANE:
                    c['Harrier cells of the original after the hit'] += 1
                elif code == ROCKET and not (now[S('local.state.rocket')] and now[S('local.state.rocket') + 3] >= 3):
                    c['rockets the original leaves for a pass after the hit'] += 1
                else:
                    self.gone += 1
                    self.fail('the original shows a figure and the build none', (name, y, x, code, at.get((y, x))))
        for (y, x), code in at.items():
            if code == ROCKET or code in WRECK_AS_PIECE or KIND_OF[code] == 'piece' or not 0 <= x < 32 or y >= ROWS:
                continue
            a = now[hwaddr.ATTR + 32 * y + x]
            if a != CLOUD and pixels(y, x) != chars[code]:
                if dead or KIND_OF[code] == 'enemy':
                    c['figures the hit has taken from the original for a pass'] += 1
                else:
                    self.fail('an old copy: the original shows no such figure', (name, y, x, code, a))

    def result(self):
        self.c['frames'] = self.frame
        return self.c, dict(self.ex)


def verify(patch, rzx_path, stop=None, collect=0, progress=None, seen=None):
    """Replay the original -> (Counter, examples[, states]); failures end in '!'."""
    from . import rzx as RZ
    chk = Checker(patch, collect)
    chk.seen = chk.seen if seen is None else seen

    def frame_end(sim):
        chk.frame_end(sim)
        if progress and not chk.frame % 2000:           # not-address: frames between progress lines
            progress(chk.frame, chk.c)
    n, err = RZ.trace(rzx_path, tuple(HOOKS) + (DOT,), chk.on_pc, stop=stop, on_frame_end=frame_end)
    chk.frame = n
    if err:
        chk.fail('replay stopped', (err,))
    if not chk.c['sprites compared']:
        chk.fail('no figure shown: nothing verified')
    c, ex = chk.result()
    return (c, ex, chk.states) if collect else (c, ex)


def hook_times(checker):
    """The patched places' total 3.5 MHz T: (the original's, the build's), waits included."""
    return checker.c['T original'], checker.c['T build']


# ---- unit cases and broken builds ----------------------------------------------------------------------------------------
UNIT_EX = {}


def _put(m, y, x, attr, lines=None):
    m[hwaddr.ATTR + 32 * y + x] = attr
    for i in range(8):                                  # not-address: a cell's lines
        m[hwaddr.SCREEN + ((y & 24) << 8) + ((y & 7) << 5) + x + (i << 8)] = lines[i] if lines else 0           # not-address: the screen's lines


def _sky(mem):
    """A state in flight with an empty sky: no rocket, no enemy, nobody hit."""
    m = bytearray(mem)
    for y in range(ROWS):
        for x in range(32):
            _put(m, y, x, SKY)
    for n in ('dead', 'rocket', 'enemy'):
        m[S('local.state.' + n)] = 0
    return m


def rom_given(patch):
    """Does the build give Sinclair's ROM, whatever the machine's own holds (here: every byte other)? But the register block's place."""
    from .nextboot import _roms, rom_view
    rom = _roms()[0]
    seen = bytes(rom_view(patch, bytes(v ^ 0x55 for v in rom)))
    return seen[:ROM_REGS] == bytes(rom[:ROM_REGS]) and seen[ROM_REGS + 20:16384] == bytes(rom[ROM_REGS + 20:16384])      # not-address: the 16K ROM


def interrupted(patch, state):
    """One kept state with the game's interrupt inside the hook, at IM_POINTS places: -> [Checker]. Left out: a place between LD A,R
    and its store, and between the hook's working out of R and its LD R,A (a few instructions: the fetches are lost there)."""
    pc, R, mem, own, (attrs, nr), fig = state
    R = list(R)
    R[26], R[27] = 1, 1
    out, total = [], None
    points = [None]
    for k in points:                    # the first run has none: it gives the hook's length, then the places
        chk = Checker(patch)
        chk.own, chk.fig = dict(own), fig.copy()
        chk.nx.attrs[:] = [list(a) for a in attrs]
        chk.nx.nr.update(nr)
        chk.irq = k
        chk.step(pc, list(R), mem.__getitem__)
        if k is None:
            total = chk.ran
            points += sorted({n * total // IM_POINTS for n in range(IM_POINTS)} | set(range(min(IM_ENDS, total)))
                             | set(range(max(0, total - IM_ENDS), total)))
            continue
        y, at = patch.syms, chk.at - SCRATCH
        if y['hlib_r_set'] <= chk.at < y['hlib_r_add'] + 24 or 0 <= at < len(patch.code) and patch.code[at:at + 2] == b'\xed\x4f' \
                or 2 <= at < len(patch.code) and patch.code[at - 2:at] == b'\xed\x5f':   # not-address: LD R,A; behind LD A,R
            continue
        out.append(chk)
    return out


def unit_tests(patch, states, enough=None):
    """Every kept state again at four speeds, and made-up flights: every figure at the edges, over clouds, scrolled through a whole turn
    of the map and out at the left; cells the game takes back; the hit enemy; every code and place of the crash pieces; the rocket's
    steps; more figures than sprites; the end of play. -> Counter, failures end in '!'."""
    UNIT_EX.clear()
    total = collections.Counter()
    full = lambda: enough and sum(v for k, v in total.items() if k.endswith('!')) >= enough

    def run(steps, st=None, speed=None):
        chk = Checker(patch, real=bool(st))
        if st:
            own, (attrs, nr), fig = st
            chk.own, chk.fig = dict(own), fig.copy()
            chk.nx.attrs[:] = [list(a) for a in attrs]
            chk.nx.nr.update(nr)
        for pc, R, mem in steps:
            chk.step(pc, list(R), mem.__getitem__, speed)
        total['unit cases'] += 1
        for k, v in chk.c.items():
            if k.endswith('!'):
                total[k] += v
                UNIT_EX.setdefault(k, chk.ex[k[:-1]][:1])
    for pc, R, mem, own, nx, fig in states:
        for speed in (0, 1, 2, 3):                      # not-address: CPU speeds
            if full():
                return total
            run([(pc, R, mem)], (own, nx, fig), speed)
    total['unit cases'] += 1
    if not rom_given(patch):
        total['the machine\'s own ROM is read!'] += 1
        UNIT_EX['the machine\'s own ROM is read!'] = [()]
    seen = set()
    for s in states:                                    # the interrupt inside each hook
        if s[0] in seen or full():
            continue
        seen.add(s[0])
        for chk in interrupted(patch, s):
            total['unit cases'] += 1
            for k, v in chk.c.items():
                if k.endswith('!'):
                    total[k] += v
                    UNIT_EX.setdefault(k, chk.ex[k[:-1]][:1])
    base = next((s for s in states if s[0] == TAIL), None)
    if not base:
        return total
    chars = [[base[2][S('local.charbase') + 8 * c + i] for i in range(8)] for c in range(128)]                 # not-address: character codes

    class Flight:
        """Steps of a made-up flight: the memory as the original's code leaves it."""

        def __init__(self, plane=(5, 9)):
            self.m, self.steps = _sky(base[2]), []
            self.set('plane', plane[1], plane[0])
            self.at(SHIFT)

        def set(self, name, *values):
            a = S('local.state.' + name) if name != 'pieces' else S('local.pieces')
            self.m[a:a + len(values)] = bytes(values)

        def at(self, pc, **regs):
            R = list(base[1])
            R[RPC] = pc
            for k, v in regs.items():
                R[{'B': RB, 'C': RC, 'D': RDE, 'E': RDE + 1, 'H': RH, 'L': RL}[k]] = v
            self.steps.append((pc, R, bytes(self.m)))

        def print(self, y, x, code, attr):
            a = hwaddr.ATTR + 32 * y + x
            self.at(PRINT, B=code, C=attr, H=y, L=x, D=a >> 8, E=a & 255)
            if self.m[a] != CLOUD:
                _put(self.m, y, x, attr, chars[code])

        def scroll(self, new=SKY):
            self.at(BUMP)
            for y in range(ROWS):
                for q in [hwaddr.ATTR + 32 * y] + [hwaddr.SCREEN + ((y & 24) << 8) + ((y & 7) << 5) + (i << 8) for i in range(8)]:      # not-address: a row
                    self.m[q:q + 32] = self.m[q + 1:q + 32] + bytes([new if q >= hwaddr.ATTR else 0])
            self.at(SHIFT)
            self.at(TAIL)
    flights = []
    corners = ((0, 0), (0, 31), (7, 31), (8, 0), (15, 31), (15, 0), (3, 28))            # not-address: cells
    for code, attr in ATTR_OF.items():
        f = Flight()
        for y, x in corners:
            f.print(y, x, code, attr)
        f.at(TAIL)
        f.print(8, 0, 0, SKY)
        f.print(15, 31, 0, SKY)
        f.at(TAIL)
        flights.append(f)
    f = Flight()                                        # a whole turn of the map
    for i in range(70):
        f.print(i % 15, 31, 96 + i % 2, 43)             # not-address: codes, an attribute
        f.scroll(CLOUD if i > 30 else SKY)              # not-address: a cloud where a figure went out: nothing behind it
    flights.append(f)
    f = Flight()                                        # behind a cloud, and out again
    _put(f.m, 6, 10, CLOUD, [255] * 8)
    for x in range(14, 7, -1):
        f.print(6, x, 91, 41)                           # not-address: the missile
        f.at(TAIL)
        f.print(6, x, 0, SKY)
    f.set('plane', 9, 6)
    f.at(TAIL)
    flights.append(f)
    f = Flight()                                        # taken back by its attribute; printed over; turned by a piece
    for x in range(12, 22):
        f.print(4, x, 98, 43)                           # not-address: an explosion
    for x, a in ((12, SKY), (14, 40), (16, 43 ^ XORED), (18, 36)):                      # not-address: attribute values
        f.m[hwaddr.ATTR + 32 * 4 + x] = a
    f.at(TAIL)
    f.m[hwaddr.ATTR + 32 * 4 + 16] = 43                 # not-address: turned back
    f.at(TAIL)
    flights.append(f)
    for state in (1, 2, 3, 0):                          # the hit enemy
        f = Flight()
        f.print(3, 20, 88, 42)                          # not-address: his codes
        f.print(3, 21, 89, 42)                          # not-address: the same
        f.set('enemy', state)
        f.m[hwaddr.ATTR + 32 * 3 + 20] = SKY
        f.at(TAIL)
        flights.append(f)
    for code in range(72, 97):                          # not-address: the codes the pieces run through
        for dead in (1, 2, 3):
            f = Flight()
            f.set('dead', dead)
            f.set('pieces', code - 70, code % 17, code, 0, 1, 1, 5, 31, 16, code, 1, 1, code & 1, 5, 0, 0, 73, 0, 1, 1, 5)
            f.at(CRASH)
            flights.append(f)
    for step in range(12):                              # the rocket
        f = Flight()
        f.set('rocket', 2, 9 + step, 5, step)
        f.at(TAIL)
        f.set('rocket', 0)
        f.at(TAIL)
        flights.append(f)
    f = Flight()                                        # more figures than sprites, then none
    for i in range(130):
        f.print(i % 16, i // 16 + 3, 97, 43)            # not-address: character codes
    f.at(TAIL)
    f.at(HIDE)
    f.at(PILOTS[2])
    flights.append(f)
    f = Flight()                                        # the landing: he is in the map now, the figures of the flight go
    f.at(TAIL)
    for y in (9, 10):
        for x, c in ((9, 47), (10, 48)):                # not-address: his codes
            f.print(y, x, c, 40)
        f.at(LAND)
        for x in (9, 10):
            f.print(y, x, 0, SKY)
    f.at(DOT, B=8, H=0x48, L=5, D=S('local.charbase') + 600 >> 8, E=0)                # not-address: a cell, a character
    f.at(HIDE)
    f.at(SHIFT)
    flights.append(f)
    for f in flights:
        if full():
            break
        run(f.steps)
    return total


NEGATIVES = (('R not put back', dict(poke={'h_print.neg_r': bytes(3)})),
             ('28 MHz left on', dict(poke={'place.neg_spd': bytes(8)})),
             ('figures still drawn on the screen', dict(poke={'h_print.neg_bare': b'\xaf'})),
             ('the crash pieces still drawn on the screen', dict(unhook=(DOT,))),
             ('figures never come into the map', dict(poke={'h_print.neg_map': b'\0'})),
             ('the map does not scroll', dict(poke={'h_bump.neg_off': b'\0'})),
             ('the new column holds the old one', dict(poke={'h_bump.neg_col': b'\0'})),
             ('a taken figure stays', dict(poke={'cell.neg_drop': b'\x18\x02'})),
             ('left over sprites never hidden', dict(poke={'scan.neg_left': bytes(3)})),
             ('bright black paper left see-through', dict(poke={'ula.neg_bright': b'\xe3'})),
             ('a piece shows a wrong picture', dict(poke={'scan.neg_code': b'\xd6\x04'})),
             ('one line too low', dict(poke={'spr.neg_y': b'\xc6\x20'})),
             ('sprites never switched on', dict(poke={'spr.neg_show': b'\xaf'})),
             ('the Harrier flies on among his pieces', dict(poke={'scan.neg_hit': bytes(2)})),
             ('the rocket shows before it is fired', dict(poke={'scan.neg_early': bytes(2)})),
             ('the map keeps its figures after play', dict(poke={'h_hide.neg_clr': b'\0'})),
             ('the fetches of an interrupt in a hook lost', dict(poke={'irq.neg_vr': bytes(3)})),
             ('Sinclair\'s ROM not brought', dict(own_rom=False)),
             ('I given back while IM 2 still stands', dict(late_im=True)))


def applied(patch, z80):
    from . import z80tonex as zt
    patch.apply(zt.Z80Snapshot(z80))
    return patch


def negative_patches(z80):
    return [(n, applied(Patch(**k), z80)) for n, k in NEGATIVES]


# ---- auto ------------------------------------------------------------------------------------------------------------------
VIS_METHOD = 'every finished frame: the cells in which the original\'s screen shows a figure\'s character, and those without that figure\'s sprite'
PACE = (960, 1040)              # per mille of the original's time over all patched places


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (figures behind the screen\'s ink as ready-made sprites; attributes unchanged)' % GAME)
    ok, _p = build(z80, out, name, say)
    patch = applied(Patch(cmap=colour_map()), z80)
    say('Pictures  : %d, %d patterns, all in sprite memory from the start' % (len(patch.art.at), len(patch.art.tiles)))
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex'}, f, indent=1)
    quick, figures = getattr(a, 'quick', None), spritecheck.Passes()
    for i, r in enumerate(list(a.rzx or [])):
        c, ex, states = verify(patch, r, stop=quick, collect=3, seen=figures)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        frames = max(1, c['frames']) * 69888            # not-address: T a frame
        pace = 1000 * frames / (frames + c['T build'] - c['T original'])
        if not PACE[0] <= pace <= PACE[1]:
            fails['not the original\'s time (%d per mille)' % pace] = 1
        u = unit_tests(patch, states)
        if u['unit cases'] < 100:                       # not-address: fewer: the kept states were missing
            fails['unit cases not run'] = 1
        fails.update({k: v for k, v in u.items() if k.endswith('!')})
        say('Unit      : %d cases -> %s' % (u['unit cases'], 'PASS' if not any(k.endswith('!') for k in u) else 'FAIL %s' % dict(u)))
        say('Verify    : %s  %d frames; %s; %d sprites compared, most at once %d; figures for a pass without their sprite: %d -> %s' % (
            os.path.basename(str(r)), c['frames'], ', '.join('%d %s' % (c[n], n) for n in NAMES), c['sprites compared'], c['most sprites'],
            c['a figure for a pass without its sprite!'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        say('            pace %.4f of the original; added T a call: %s' % (pace / 1000, ', '.join(
            '%s %d (most %d)' % (n, c['T added by ' + n] / max(1, c[n]), c['T most added by ' + n]) for n in NAMES)))
        for k, v in list(ex.items()) + list(UNIT_EX.items()):
            say('            %s: %s' % (k, str(v)[:220]))
        if not i:
            outcomes = {}
            for n, p in negative_patches(z80):
                bad = sorted(k for k in unit_tests(p, states, enough=3) if k.endswith('!'))
                outcomes[n] = bool(bad)
                say('Negative  : %s -> %s' % (n, 'caught (%s)' % bad[0][:-1] if bad else 'MISSED'))
            runchecks.negatives(runchecks.RUN, outcomes)
            say('Negative  : %d of %d caught' % (sum(outcomes.values()), len(outcomes)))
            ok = ok and all(outcomes.values())
            seen = c['cells with a figure, original']
            over = c['Harrier cells of the original after the hit'] + c['rockets the original leaves for a pass after the hit']
            vis = [seen, seen - c['cells with their sprite'] - over, seen]
            ok = visiblecheck.report(runchecks.RUN, VIS_METHOD, *vis).get('status') != 'fail' and ok
            say('Visible   : cells with a figure %d; without its sprite %d' % (vis[0], vis[1]))
        ok = ok and not fails
    if a.rzx:
        say('Sprites   : %s' % spritecheck.report(runchecks.RUN, figures))
        ok = ok and runchecks.RUN[-1]['status'] != 'fail'
    if not a.rzx:
        say('Verify    : no recording: build only (a rebuild; the verify recipe replays the recording)')
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
