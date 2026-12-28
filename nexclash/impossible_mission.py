"""Impossible Mission (Epyx / U.S. Gold 1985, 48K): the agent, the robots, the electricity and the pointer hand as hardware sprites
over the game's own screen. Facts: games/impossible_mission.md; game addresses: docs/sites/impossible_mission.json; hooks:
asm/impossible_mission_hooks.asm. The game XORs each figure straight onto the screen; that stays, and every dot an XOR changes lies
under a dot of the sprite's body. Pictures are ready-made sprite pieces cut from the game's own picture data."""
import collections
import copy
import hashlib
import json
import os

from . import enginekit, hooklib, hwaddr, lookcheck, runchecks, scenerypaint, sitetable, spritecheck, tailplace, visiblecheck

GAME = 'impossible_mission'
T = sitetable.load(GAME)
S = lambda name: T.site('local.' + name)        # every site of this game is its own

BANK = hwaddr.BANK_SIZE
PAGE = 0x2000                   # not-address: a Next memory page
ALT_PAGE, HOOK_PAGE, PAT_PAGE = 24, 26, 28      # not-address: Next pages of the alt ROM, the hooks, the pictures
ROM_END = 0x3D00                # not-address: end of the 48K ROM's free bytes
PAT = 128                       # not-address: bytes of a 16 x 16 pattern of 4 bits
PAT_BANKS = 5                   # not-address: banks of patterns (pages 28-37)
PATTERNS = 608                  # not-address: the agent's two sets of 35 x 8, then 48 others
BODY, INSIDE, OUTLINE = 1, 2, 3
HOLE = 12                       # not-address: dots of an enclosed place that is filled (eyes, small gaps); a larger one shows the room
# not-address: the computer's sixteen inks in the sprite palette's 3-3-2 form
INKS = (0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE3, 0x1C, 0x1F, 0xFC, 0xFF)
FREE = (0x02, 0x03, 0xA0, 0xE0, 0xA2, 0xE3, 0x14, 0x1C, 0x16, 0x1F, 0xFC, 0xFF)      # not-address: entries 4-15, for painting
CYAN = INKS[13]

AGENT_NAMES = ['walk_a%d' % i for i in range(8)] + ['walk_b%d' % i for i in range(8)] + ['jump_a%d' % i for i in range(8)] + \
    ['jump_b%d' % i for i in range(8)] + ['stand_a', 'stand_b', 'stand_front']
AGENT_AT = [0xCC60 + 0xC0 * i for i in range(32)] + [0xC140, 0xC200, 0xE460]       # not-address: the agent's source pictures
DROID_AT = [0x8520 + 0x60 * i for i in range(7)]            # not-address: the robots' source pictures
ZAP_AT = [0x8AF0 + 32 * i for i in range(4)]                # not-address: the electricity's
HAND_AT = 0xBB30                                            # not-address: the pointer's picture
HAND_BUFS = (0xBA50, 0xBAB0)                                # not-address: the pointer's two buffers

# (site, entry, name in the counts, bytes patched)
HOOKS = (('call.droid_draw', 't_droid', 'robot draws', 3), ('call.droid_off', 't_doff', 'robots taken off', 3),
         ('call.droid_on', 't_don', 'robots put on', 3), ('agent.jump', 't_agent', 'agent draws', 3), ('agent.pose', 't_pose', 'poses', 3),
         ('agent.bob1', 't_up1', 'bobs', 4), ('agent.up8', 't_up8', 'moves up 8', 3), ('agent.up12', 't_up12', 'moves up 12', 3),
         ('agent.down8', 't_dn8', 'moves down', 3), ('droid.compose', 't_dcomp', 'robot buffers', 3), ('droid.wipe', 't_dwipe', 'robot wipes', 3),
         ('screen.clear', 't_clear', 'screen wipes', 3), ('curtain.draw', 't_curtain', 'curtains', 3), ('reveal.end', 't_reveal', 'reveals', 3),
         ('game.over', 't_over', 'game-over wipes', 3), ('game.end', 't_end', 'end pictures', 3), ('room.paper', 't_paper', 'room paints', 3),
         ('lift.curtain', 't_lift', 'lift screens', 3), ('zap.place', 't_zap', 'electricity draws', 3), ('death.step', 't_die', 'death steps', 3),
         ('death.end', 't_dead', 'deaths', 3), ('hand.draw', 't_hand', 'hand draws', 3), ('hand.compose', 't_hcomp', 'hand buffers', 3), ('hand.end', 't_hend', 'hand ends', 3),
         ('lift.new', 't_newlift', 'new games', 3))
SITE = {n: S(n) for n, *_ in HOOKS}
NAMES = {SITE[n]: what for n, _e, what, _l in HOOKS}
JUMPS = {'call.droid_off': 'droid.off', 'call.droid_on': 'droid.on', 'death.step': 'agent.hide', 'lift.curtain': 'curtain_run',
         'lift.new': 'paint_marker'}          # where the original goes: the comparison stops there
# the other draws run the game's XOR inside the patched code: agent.jump to its return, robots to the CALL's end, the hand
# past the site after its XOR loop (hand.end)
PCS = tuple(SITE.values())
CMP = hooklib.CMP_R             # all but T, MEMPTR; R too
INTERIORS = ()                  # no patched instruction is entered in its middle (check_sites; the replay watches the known ones)
LOOPS = (0x8E1B, 0xAEE6, 0xAFCF, 0x7C33)    # not-address: the loops' tops beside the drawing routines: no patch may cover one
LINE_T, FRAME_T, INT_LINE = 224, 69888, 248   # not-address: the raster: T a line and a frame at 3.5 MHz, the interrupt's line
# (first sprite slot, slots, picture lines of its box) of each figure
GROUPS = tuple((3 * i, 3, 10) for i in range(3)) + tuple((9 + 4 * i, 4, 26) for i in range(3)) + ((21, 6, 34), (27, 4, 26))


def _np():
    import numpy as np
    return np


def load_profile():
    return enginekit.load_profile(GAME)


class _View:
    machine = '48K'

    def __init__(self, ram):
        self.memory = bytes(BANK) + bytes(ram)


def _ram(snap):
    return snap.banks[5] + snap.banks[2] + snap.banks[0]


def is_impossible_mission(snap):
    return not snap.is128 and not T.check(_View(_ram(snap)))


# ---- the pictures ----------------------------------------------------------------------------------------------------------------

def source_bits(get, kind, at, lines=24):
    """(ink, mask or None) as bools, lines x dots, from the game's picture data at `at` (mask True = see-through)"""
    np = _np()
    raw = lambda a, n: np.array([get(a + i) for i in range(n)], np.uint8)
    cols = lambda d, c, h: np.unpackbits(d.reshape(c, h).T, axis=1).astype(bool)
    if kind == 'agent':
        return cols(raw(at, 96), 3, 32), cols(raw(at + 96, 96), 3, 32)
    if kind == 'robot':
        return cols(raw(at, 48), 2, 24), cols(raw(at + 48, 48), 2, 24)
    if kind == 'zap':
        return np.unpackbits(raw(at, 32).reshape(8, 4), axis=1).astype(bool), None
    ink = cols(raw(at, 72), 3, 24)
    ink[lines:] = False
    return ink, None


def _grow(a):
    g = a.copy()
    g[1:] |= a[:-1]
    g[:-1] |= a[1:]
    g[:, 1:] |= a[:, :-1]
    g[:, :-1] |= a[:, 1:]
    return g


def look(ink, mask=None, outline=True, inside=True):
    """The sprite's picture, one dot of margin round the source: 0 nothing, 1 body (the game's ink), 2 inside (enclosed places
    that the game's own mask holds opaque, and small ones), 3 outline (up, down, left, right; the mask's rim lies there: no second)"""
    np = _np()
    ink = np.pad(ink, 1)
    opaque = ink.copy()
    free = ~opaque
    seen = np.zeros_like(opaque)
    seen[0], seen[-1], seen[:, 0], seen[:, -1] = free[0], free[-1], free[:, 0], free[:, -1]
    while True:
        g = _grow(seen) & free
        if (g == seen).all():
            break
        seen = g
    holes = free & ~seen
    if mask is not None:
        opaque |= holes & ~np.pad(mask, 1, constant_values=True)
        holes &= ~opaque
    while holes.any():
        y, x = [int(v[0]) for v in np.nonzero(holes)]
        one = np.zeros_like(holes)
        one[y, x] = True
        while True:
            g = _grow(one) & holes
            if (g == one).all():
                break
            one = g
        if one.sum() <= HOLE:
            opaque |= one
        holes &= ~one
    edge = _grow(opaque) & ~opaque
    pic = np.where(ink, BODY, 0).astype(np.uint8)
    if inside:
        pic[opaque & ~ink] = INSIDE
    if outline:
        pic[edge] = OUTLINE
    return pic


def pattern(pic):
    """16 x 16 of nibbles -> 128 bytes"""
    return bytes((pic[:, ::2] << 4 | pic[:, 1::2]).ravel())


def pieces_of(pic, cols, rows):
    """pic -> [(x, y, its 16 x 16)] row by row, cols x rows"""
    np = _np()
    big = np.zeros((16 * rows, 16 * cols), np.uint8)
    big[:pic.shape[0], :pic.shape[1]] = pic
    return [(16 * c, 16 * r, big[16 * r:16 * r + 16, 16 * c:16 * c + 16]) for r in range(rows) for c in range(cols)]


class Art:
    """Every picture's look and its patterns in the order the hooks look for them"""

    def __init__(self, get, cmap=None, outline=True):
        self.patterns, self.at, self.boxes = [], {}, {}
        figures = []
        for n, (kind, lift) in enumerate((('agent', False), ('agent_lift', True))):
            for name, at in zip(AGENT_NAMES, AGENT_AT):
                ink, mask = source_bits(get, 'agent', at)
                figures.append(('%s:%s' % (kind, name), look(ink, mask, outline and not lift, not lift), 2, 4, None))
        for i, at in enumerate(DROID_AT):
            ink, mask = source_bits(get, 'robot', at)
            figures.append(('robot:%d' % i, look(ink, mask, outline), 2, 2, None))
        for i, at in enumerate(ZAP_AT):
            figures.append(('zap:%d' % i, look(source_bits(get, 'zap', at)[0], None, outline), 3, 1, None))
        for lines in (24, 22):
            figures.append(('hand:%d' % lines, look(source_bits(get, 'hand', HAND_AT, lines)[0], None, outline), 2, 2, lines))
        for name, pic, cols, rows, _lines in figures:
            for (n, y, x), v in (cmap or {}).items():
                if n == name:
                    for i in range(8):
                        if pic[y, x + i] and v[i]:
                            pic[y, x + i] = v[i]
            self.boxes[name] = pic
            spots = []
            for x, y, part in pieces_of(pic, cols, rows):
                spots.append((x, y, len(self.patterns)))
                self.patterns.append(pattern(part))
            self.at[name] = ('at', spots)
        if len(self.patterns) != PATTERNS:
            raise ValueError('%d patterns, not %d' % (len(self.patterns), PATTERNS))


def colours_table():
    """the 64 sprite palette entries of the four blocks (agent, robots, electricity, hand)"""
    out = []
    for body, inside, edge in ((0x00, CYAN, CYAN),) * 3 + ((INKS[15], 0x00, 0x00),):
        out += [0, body, inside, edge] + list(FREE)
    return bytes(out)


class Patch:
    name = 'Impossible Mission figures -> hardware sprites over the game\'s own screen (ready-made pictures)'
    uses_printer_buffer = False
    keep_printer_buffer = True          # the game reads it: kept
    hook_page_data = b''
    tail_addr = None
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin

    def __init__(self, prof=None, cmap=None, poke=None, unhook=(), outline=True, moved=None):
        """poke: {label or (label, offset): bytes} for a broken build; unhook: sites left as the game's; moved: {site: address}
        puts a hook somewhere else (a broken build)."""
        from .build import rom48
        self.prof, self.cmap, self.poke, self.outline = prof or load_profile(), cmap, dict(poke or {}), outline
        h = self.prof['hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code, self.code, self.setup = (bytes.fromhex(h[k]) for k in ('rom', 'code', 'setup'))
        regs = y['ROM_ORG'] + len(self.rom_code)
        self.slot1, self.altrom, self.sinclair_rom = (ALT_PAGE, regs), (y['ROM_ORG'], regs + 20), True
        rom = rom48()
        if regs + 20 > ROM_END or any(b != 0xFF for b in rom[y['ROM_ORG']:regs + 20]):
            raise ValueError('the hooks\' range is not free (0xFF) in the 48K ROM')
        page = bytearray(rom[PAGE:BANK])
        page[y['ROM_ORG'] - PAGE:regs - PAGE] = self.rom_code
        self.page = bytes(page)
        self.sites = []
        for name, entry, _what, size in HOOKS:
            if name in unhook:
                continue
            a = (moved or {}).get(name, SITE[name])
            old = T.expected('local.' + name)[:size] if a == SITE[name] else bytes(size)
            op = b'\xc3' if name in ('reveal.end', 'agent.jump', 'lift.new') else b'\xcd'
            self.sites.append((a, old, op + y[entry].to_bytes(2, 'little') + bytes(size - 3)))
        self.stub_extra, self.extra_banks, self.pages, self.art = self.setup, {}, {}, None

    def set_art(self, ram):
        y = self.syms
        self.art = art = Art(lambda a: ram[a - BANK], self.cmap, self.outline)
        page = bytearray(self.code).ljust(PAGE, b'\0')
        page[y['t_players']:y['t_players'] + 2 * len(AGENT_AT)] = b''.join(a.to_bytes(2, 'little') for a in AGENT_AT)
        page[y['v_inks']:y['v_inks'] + 16] = bytes(INKS)
        for k, v in self.poke.items():
            at = y[k] if isinstance(k, str) else y[k[0]] + k[1]
            page[at:at + len(v)] = v
        self.pages = {HOOK_PAGE: bytes(page)}
        data = b''.join(art.patterns).ljust(PAT_BANKS * BANK, b'\0')
        for i in range(2 * PAT_BANKS):
            self.pages[PAT_PAGE + i] = data[PAGE * i:PAGE * (i + 1)]
        setup = bytearray(self.setup)
        at = y['s_colours'] - y['SETUP_ORG']
        setup[at:at + 64] = colours_table()
        self.stub_extra = bytes(setup)

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Impossible Mission patch expects the 48K snapshot')
        ram = bytearray(_ram(snap))
        bad = T.check(_View(ram))
        if bad:
            raise ValueError('not the Impossible Mission dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        self.ram = bytes(ram)               # the game as it starts: the unit cases' ground
        self.set_art(ram)
        for a, old, new in self.sites:
            if any(old) and bytes(ram[a - BANK:a - BANK + len(old)]) != old:
                raise ValueError('unexpected code at %04X' % a)
            ram[a - BANK:a - BANK + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:BANK]), bytes(ram[BANK:2 * BANK]), bytes(ram[2 * BANK:])
        self.extra_banks = {ALT_PAGE // 2: self.page + bytes(PAGE), HOOK_PAGE // 2: self.pages[HOOK_PAGE] + bytes(PAGE)}
        for p in range(PAT_PAGE, PAT_PAGE + 2 * PAT_BANKS, 2):
            self.extra_banks[p // 2] = self.pages[p] + self.pages[p + 1]


def check_sites(patch, ram):
    """[problems]: a patch over a jump target, or two patches over each other"""
    mem = bytes(BANK) + bytes(ram)
    targets = set(LOOPS)
    for a in range(0x5B00, 0x10000 - 2):                            # not-address: the game's code and data
        op = mem[a]
        if op in (0xC3, 0xCD, 0xC2, 0xCA, 0xD2, 0xDA, 0xC4, 0xCC, 0xD4, 0xDC):
            targets.add(mem[a + 1] | mem[a + 2] << 8)
    out, used = [], set()
    for a, _old, new in patch.sites:
        for i in range(a, a + len(new)):
            if i in used:
                out.append('two patches at %04X' % i)
            used.add(i)
            if i != a and i in targets:
                out.append('the patch at %04X covers the jump target %04X' % (a, i))
    return out


# ---- painting (docs/COLOURS.md, docs/ENGINE_CONTRACT.md) ---------------------------------------------------------------------

COLOURS = 'docs/profiles/impossible_mission_colours.json'       # a painted colour map; none yet: the colours above
_FIRST = PAT_PAGE // 2
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(banks=tuple(range(_FIRST, _FIRST + PAT_BANKS)), count=PATTERNS, body=BODY, inside=INSIDE, outline=OUTLINE),
            'note': 'key = KIND:name:line,dot of the picture\'s box (a line above, a dot to the left of it); eight values 1-15, 0 = the default'}
scenery_map = scenerypaint.ula_map


def map_key(k):
    kind, n, at = k.split(':')
    y, x = at.split(',')
    return kind + ':' + n, int(y), int(x)


def colour_map():
    from . import coloursheet, recolour as rc
    p = rc.build_colours_path(COLOURS)
    p = p if os.path.isabs(p) else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), p)
    return {map_key(k) if isinstance(k, str) else k: v for k, v in coloursheet.load(p).items()}


def colour_identity(peek):
    """The colour map's keys and the game bytes they follow: every picture's dots."""
    d = hashlib.md5()
    for at, n in [(a, 192) for a in AGENT_AT] + [(a, 96) for a in DROID_AT] + [(a, 32) for a in ZAP_AT] + [(HAND_AT, 72)]:
        d.update(bytes(peek(a) for a in range(at, at + n)))
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'impossible_mission-1: KIND:name:line,dot', 'inputs': d.hexdigest(), 'geometry': None}


def _build_of(nex, cmap=None):
    from .recolour import banks
    have = banks(nex)
    for outline in (True, False):
        p = Patch(cmap=cmap, outline=outline)
        if have.get(ALT_PAGE // 2, b'')[:PAGE] != p.page or HOOK_PAGE // 2 not in have:
            raise ValueError('not an Impossible Mission sprite build of this version')
        ram = bytearray(have[5] + have[2] + have[0])
        for a, old, _new in p.sites:
            ram[a - BANK:a - BANK + len(old)] = old
        p.set_art(ram)
        if not cmap:
            data = b''.join(have[b] for b in RECOLOUR['roles']['banks'])[:PATTERNS * PAT]
            if data != b''.join(p.art.patterns) and outline:
                continue
        return p
    return p


def recolour(nex, cmap):
    """This engine's sprite .nex + a colour map -> (new .nex, info): the patterns made again; anything else is refused."""
    from .recolour import splice
    p = _build_of(nex, {map_key(k) if isinstance(k, str) else k: v for k, v in cmap.items()})
    changed_banks = {b: p.pages[2 * b] + p.pages[2 * b + 1] for b in RECOLOUR['roles']['banks']}
    out, changed = splice(nex, changed_banks)
    return out, {'banks changed': changed, 'map entries': len(cmap)}


def paint_figures(nex):
    """The pictures of a build as their patterns (figpaint)."""
    return _build_of(nex).art.at


# ---- the builds ----------------------------------------------------------------------------------------------------------------

def build(z80, out, name, say=print):
    """The plain build (Sinclair's ROM as its alt ROM: the game calls a JP (HL) byte of it), the sprite build and the build
    without figure outlines, with their boot checks. -> (ok, patch applied)"""
    from . import z80tonex as zt
    from .nextboot import check
    good, cmap, main = True, colour_map(), None
    for label, tail, patch in (('Plain', '', tailplace.PlainAltrom(keep_printer_buffer=True)), ('Sprites', '_sprites', Patch(cmap=cmap)),
                               ('Nooutline', '_nooutline', Patch(cmap=cmap, outline=False))):
        path = os.path.join(out, name + tail + '.nex')
        conv = zt.convert(z80, path, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
        at = (conv[1], conv[1] + len(conv[2]))
        bad = check(path, z80, copy.deepcopy(patch), at) + check(path, z80, copy.deepcopy(patch), at, nexload=True)
        with open(path, 'rb') as f:
            md5 = hashlib.md5(f.read()).hexdigest()
        say('%-10s: %s  %s  tail %04X  boot %s' % (label, os.path.basename(path), md5, conv[1], 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
        good = good and not bad
        if label == 'Sprites':
            main = patch
    return good, main


# ---- the verifier ------------------------------------------------------------------------------------------------------------

FAST = 6.75                     # 28 MHz over 3.5 with the memory's waits, the slower core's
STACK_MAX = 64                  # not-address: bytes below the game's SP nothing lives in


def yx(a):
    d, e = a >> 8, a & 255
    y = (d & 0x18) << 3 | d & 7 | (e >> 2) & 0x38
    return (y - 256 if 0x38 <= d < 0x40 else y), (e & 31) * 8


def down(a):
    """the address one screen line below, the game's way"""
    d, e = a >> 8, a & 255
    d = d + 1 & 255
    if d & 7 == 0:
        c = e + 32 > 255
        e = e + 32 & 255
        if not c:
            d = d - 8 & 255
    return d << 8 | e


def stamp(area, buf, a, wbytes):
    """OR the XOR buffer (lines x wbytes) as the game's loop puts it at screen address a, into area (192 x 256)"""
    np = _np()
    for r in range(len(buf) // wbytes):
        row = np.unpackbits(np.frombuffer(bytes(buf[r * wbytes:(r + 1) * wbytes]), np.uint8))
        if hwaddr.SCREEN <= a < hwaddr.ATTR:
            y, x = yx(a)
            w = min(len(row), 256 - x)          # what wraps to the next line is left to the game's own dots
            area[y, x:x + w] |= row[:w].astype(bool)
        a = down(a)


class Next(hooklib.NextModel):
    """hooklib's Next with slots 0 and 1 and the sprites' palette."""

    def __init__(self, sim, patch, rom, **k):
        self.rom = rom
        self.lib = dict(patch.pages)
        self.hook = bytearray(patch.pages[HOOK_PAGE])
        self.slots, self.colour, self.at = {0: 0xFF, 1: 0xFF}, [0] * 256, 0
        self.moved = {}                 # figure's first slot -> the time a sprite of it on show was first changed
        hooklib.NextModel.__init__(self, sim, **k)

    def slot_to(self, s, v):
        old, at, mem = self.slots[s], s * PAGE, self.sim.memory
        if old == v:
            return
        now = bytes(mem[at:at + PAGE])
        if old == HOOK_PAGE:
            self.hook[:] = now
        elif now != (bytes(self.rom[at:at + PAGE]) if old == 0xFF else self.lib[old]):
            self.c['a page of the pictures or the ROM was written!'] += 1
        mem[at:at + PAGE] = self.rom[at:at + PAGE] if v == 0xFF else self.hook if v == HOOK_PAGE else self.lib[v]
        self.slots[s] = v

    def nextreg(self, reg, v):
        was = list(self.attrs[self.aidx]) if 0x35 <= reg <= 0x39 else None         # not-address: NextReg numbers
        hooklib.NextModel.nextreg(self, reg, v)
        if was is not None and was[3] & 0x80:
            a = self.attrs[self.aidx]
            if a[:3] != was[:3] or a[3] & 0x3F != was[3] & 0x3F or a[4] != was[4]:
                for first, n, _h in GROUPS:
                    if first <= self.aidx < first + n:
                        self.moved.setdefault(first, self.now())
        if reg in (0x50, 0x51):                 # not-address: slots 0 and 1
            self.slot_to(reg - 0x50, v)         # not-address: NextReg number
        elif reg == 0x40:                       # not-address: NextReg number
            self.at = v
        elif reg == 0x41:                       # not-address: NextReg number
            if self.nr.get(0x43, 0) & 0x70 == 0x20:         # not-address: the sprites' first palette
                self.colour[self.at] = v
            self.at = self.at + 1 & 255

    def sprites(self):
        """[(slot, x, y, pattern place, first colour)] of those on show, later in front"""
        out = []
        for i, a in enumerate(self.attrs):
            if a[3] & 0x80:
                if a[3] & 0x40 == 0 or a[4] & 0xBE != 0x80 or a[2] & 0x0E:
                    raise ValueError('a sprite of another kind: %s' % a)
                x, y = a[0] + 256 * (a[2] & 1), a[1] + 256 * (a[4] & 1)
                out.append((i, x - 32, (y - 512 if y >= 256 + 128 else y) - 32, (a[3] & 0x3F) * 2 + (a[4] >> 6 & 1), a[2] & 0xF0))
        return out

    def dots(self, place):
        np = _np()
        b = np.frombuffer(bytes(self.pattern[PAT * place:PAT * place + PAT]), np.uint8).reshape(16, 8)
        return np.stack((b >> 4, b & 15), 2).reshape(16, 16)


def lay(area, pic, x, y):
    """pic's dots that are not 0 into area (192 x 256) at x, y, cut at its edges"""
    h, w = pic.shape
    y0, y1, x0, x1 = max(0, y), min(192, y + h), max(0, x), min(256, x + w)
    if y0 < y1 and x0 < x1:
        p = pic[y0 - y:y1 - y, x0 - x:x1 - x]
        area[y0:y1, x0:x1][p != 0] = p[p != 0]


def kind_of(slot):
    return 'zap' if slot < 9 else 'robot%d' % ((slot - 9) // 4) if slot < 21 else 'agent' if slot < 27 else 'hand'


def screen_of(mem, sp, was):
    """Is the screen shown the lift shaft's? From the game's stack: the first return address of its main flow (CALL the lift's
    way in, loop and way out, or the room's); none there: as before."""
    lift = {S('flow.lift_in'), S('flow.lift_loop'), S('flow.lift_out')}
    room = {S('flow.room_in'), S('flow.room_loop'), S('flow.room_after'), S('flow.room_out')}
    for i in range(16):
        a = mem[sp + 2 * i & 0xFFFF] | mem[sp + 2 * i + 1 & 0xFFFF] << 8
        if a in lift or a in room:
            return a in lift
    return was


def quick_run(mem, R, start, stop):
    """Plain Z80 code on SkoolKit's compiled simulator -> (memory, registers)"""
    from skoolkit import CSimulator
    s = CSimulator(bytearray(mem))
    for i in range(len(R)):
        s.registers[i] = R[i]
    s.run(start, stop)
    return s.memory, list(s.registers)


def setup_model(patch, nx):
    """What the loader's set-up leaves: the palette, the static patterns, the game's Next registers"""
    y = patch.syms
    nx.colour[:64] = list(colours_table())
    nx.pattern[12 * PAT:60 * PAT] = b''.join(patch.art.patterns[560:608])


class Checker:
    """Original and build from one state at every patched place; the sprites against what the game's own XORs have on the screen."""

    def __init__(self, patch, collect=0, windows=None, shots=()):
        from .build import rom48
        from .sk import _rw_simulator
        if patch.art is None:
            raise ValueError('the patch has no pictures yet: apply() it to the snapshot first')
        np = _np()
        rom = bytes(rom48())
        self.patch, self.rom = patch, rom
        self.rom_p = rom[:PAGE] + patch.page
        self.sim = _rw_simulator()(bytearray(0x10000), {}, config={'int_active': 0})       # not-address: 64K
        self.sim.memory[:BANK] = self.rom_p
        self.nx = Next(self.sim, patch, self.rom_p, fast=FAST)
        setup_model(patch, self.nx)
        self.c, self.ex = collections.Counter(), collections.defaultdict(list)
        self.states, self.kept, self.collect, self.frame = [], collections.Counter(), collect, 0
        self.seen, self.own = spritecheck.Passes(), lookcheck.Own()
        self.windows, self.shots, self.shot = windows, sorted(shots), {}
        self.shown, self.curtain, self.dying, self.paper = {}, False, False, None
        self.drawn_lift = False      # the screen the agent's pictures on show were put there on (the game's own state)
        self.last_dots = None        # the time of the game's last XOR write in the patched code just run
        self.depth = 0
        self.cache = {}
        self.np = np

    def fail(self, k, info=()):
        self.c[k + '!'] += 1
        if len(self.ex[k]) < 5:
            self.ex[k].append((self.frame,) + tuple(info))

    def inside(self):
        return self.windows is None or any(a <= self.frame < b for a, b in self.windows)

    def on_pc(self, pc, sim):
        if pc in LOOPS:                             # a loop's top that no patch may cover
            return
        self.step(pc, list(sim.registers), bytes(sim.memory[0:0x10000]))                       # not-address: 64K

    def patched(self, pc, R, mem, stop):
        sim, nx = self.sim, self.nx
        m, r, ops = sim.memory, sim.registers, sim.opcodes
        m[BANK:] = mem[BANK:]
        for a, _old, new in self.patch.sites:
            m[a:a + len(new)] = new
        r[:] = R
        nx.t_last = R[25]
        r[24], low, n = pc, R[12], 0
        self.last_dots = None
        while n < 400000:                       # not-address: instruction budget
            p = r[24]
            if p == stop:
                self.depth = R[12] - low
                return None
            if p == self.patch.syms['pad_poll'] and nx.slots[1] in (0xFF, ALT_PAGE):
                past = (nx.line() - (r[4] << 8 | r[5])) % (FRAME_T // LINE_T)
                if past >= 156:                 # not-address: PACE_PAST; the wait's polls are skipped, not its time
                    nx.real += (FRAME_T // LINE_T - past - 1) * LINE_T
            if m[p] == 0x12 and nx.slots[0] == 0xFF and nx.slots[1] in (0xFF, ALT_PAGE):     # not-address: LD (DE),A of the game
                at = r[4] << 8 | r[5]
                if at < BANK:                   # into the ROM: lost, as on the machine
                    keep = m[at]
                    ops[0x12]()                 # not-address: the opcode
                    m[at] = keep
                else:
                    ops[0x12]()                 # not-address: the opcode
                    if hwaddr.SCREEN <= at < hwaddr.ATTR:
                        self.last_dots = nx.now()
            else:
                ops[m[p]]()
            n += 1
            if nx.slots[0] == 0xFF:
                low = min(low, r[12])
        return 'the patched code did not come back'

    # -- the model: what the game's own XORs have on the screen, from the original's memory --
    def model(self, pc, R, mem):
        de = R[4] << 8 | R[5]
        ix = R[8] << 8 | R[9]
        w = lambda a: mem[a] | mem[a + 1] << 8
        sh = self.shown
        if pc == SITE['agent.jump']:
            self.drawn_lift = screen_of(mem, R[12], self.drawn_lift)
            sh.pop('agent', None)
            if 0x38 <= de >> 8 < 0x58 and not self.dying:
                b = w(S('var.buf_new'))
                sh['agent'] = [(bytes(mem[b:b + 192]), de, 4)]
        elif pc in (SITE['call.droid_draw'], SITE['call.droid_on'], SITE['call.droid_off']):
            k = 'robot%d' % ((ix - S('droids')) // 24)
            sh.pop(k, None)
            a, b = w(ix), w(ix + 0x14)
            if pc != SITE['call.droid_off'] and 0x38 <= a >> 8 < 0x58:
                sh[k] = [(bytes(mem[b:b + 72]), a, 3)]
        elif pc == SITE['hand.draw']:
            sh.pop('hand', None)
            a, b = w(S('var.hand_new')), w(S('var.hand_buf'))
            if 0x38 <= a >> 8 < 0x58:
                sh['hand'] = [(bytes(mem[b:b + 4 * mem[S('var.hand_lines')]]), a, 4)]
        elif pc == SITE['zap.place']:
            at = S('pics.zap') + 32 * mem[ix + 0x12]
            item = (bytes(mem[at:at + 32]), de, 4)
            z = sh.setdefault('zap', [])
            if item in z:
                z.remove(item)
            elif len(z) < 3:
                z.append(item)
            else:
                self.fail('more than three arcs of electricity')
        elif pc == SITE['screen.clear'] or pc in (SITE['game.over'], SITE['game.end']):
            sh.clear()
        elif pc == SITE['curtain.draw']:
            self.curtain = True
        elif pc == SITE['reveal.end']:
            self.curtain = False
        elif pc == SITE['room.paper']:
            self.paper = R[0]
        elif pc == SITE['droid.wipe']:
            for k in ('robot0', 'robot1', 'robot2'):
                sh.pop(k, None)
        elif pc == SITE['death.step']:
            self.dying = True
            sh.pop('agent', None)
        elif pc == SITE['death.end']:
            self.dying = False
            sh.pop('agent', None)

    def wanted(self):
        """{kind: dots (192 x 256) of the figures the player sees}"""
        np, out = self.np, {}
        if self.curtain:
            return out
        for kind, items in self.shown.items():
            area = np.zeros((192, 256), bool)
            for buf, a, wb in items:
                key = (buf, a, wb)
                q = self.cache.get(key)
                if q is None:
                    q = np.zeros((192, 256), bool)
                    stamp(q, buf, a, wb)
                    if len(self.cache) > 5000:          # not-address: entries kept
                        self.cache.clear()
                    self.cache[key] = q
                area |= q
            if area.any():
                out[kind] = area
        return out

    def picture(self, mem):
        """The sprites against the game's own dots"""
        np, nx, c = self.np, self.nx, self.c
        want = self.wanted()
        have, parts = {}, {}
        for slot, x, y, place, first in nx.sprites():
            k = kind_of(slot)
            d = nx.dots(place)
            area = have.setdefault(k, np.zeros((192, 256), np.uint8))
            lay(area, d, x, y)
        c['pictures compared'] += 1
        c['most sprites'] = max(c['most sprites'], len(nx.sprites()))
        lines = np.zeros(192 + 64, np.int32)
        for _s, _x, y, _p, _f in nx.sprites():
            lines[max(0, y):max(0, y + 16)] += 1
        c['most sprites on a line'] = max(c['most sprites on a line'], int(lines.max()))
        body = {k: v == BODY for k, v in have.items() if (v == BODY).any()}
        c['most figures'] = max(c['most figures'], len(want))
        self.seen.add(self.frame, list(want), list(body))
        if self.curtain and have:
            self.fail('a sprite under the curtain', (sorted(have),))
        for k in sorted(set(want) | set(body)):
            w, b = want.get(k), body.get(k)
            if w is None or b is None or (w != b).any():
                n = int((w if b is None else b if w is None else w != b).sum())
                self.fail('the sprites are not the figures on the screen', (k, n, 'missing' if b is None else 'left over' if w is None else 'other dots'))
                continue
            c['sprite dots compared'] += int(b.sum())
            self.own.add(self.frame, k.rstrip('012'), zip(*(v.tolist() for v in np.nonzero(b))), zip(*(v.tolist() for v in np.nonzero(w))))
            edge = int((have[k] == OUTLINE).sum())
            if k == 'agent' and self.drawn_lift:
                if edge or (have[k] == INSIDE).any():
                    self.fail('an outline on the lift screen', (edge,))
            elif self.patch.outline and not edge:
                self.fail('a figure without its outline', (k,))
            elif not self.patch.outline and edge:
                self.fail('an outline in the build without', (k,))
        if self.paper is not None:
            ink = INKS[(self.paper >> 3 & 7) + (8 if self.paper & 0x40 else 0)]
            if any(nx.colour[16 * n + e] != ink for n in range(3) for e in (INSIDE, OUTLINE)):
                self.fail('the outline is not the room\'s paper', (hex(self.paper),))
        c['visible cells checked'] += hwaddr.ATTR_SIZE

    def shoot(self, mem):
        """the original's screen and the sprites now, for the moments picture"""
        self.shot[self.shots.pop(0)] = (bytes(mem[hwaddr.SCREEN:hwaddr.SCREEN + 6912]), [(x, y, self.nx.dots(p).copy(), f) for _s, x, y, p, f in self.nx.sprites()],
                                        list(self.nx.colour), self.frame)

    def beam(self, before):
        """A figure on show that was moved: the beam may not pass a line of its old or new place before the game's last XOR
        write (there the old dots would stand beside the moved sprite)."""
        nx, c = self.nx, self.c
        for first, _n, h in GROUPS:
            t = nx.moved.get(first)
            old, new = before[first], nx.attrs[first]
            if t is None or not (old[3] & 0x80 and new[3] & 0x80):
                continue
            tops = []
            for a in (old, new):
                y = a[1] + 256 * (a[4] & 1)
                tops.append((y - 512 if y >= 384 else y) - 32)          # not-address: sprite y, 9 bits
            c['shown figures moved'] += 1
            if self.last_dots is None:
                self.fail('a figure on show is moved before its dots are drawn', (first,))
                continue
            a, b = int(t // LINE_T), int(self.last_dots // LINE_T)
            c['lines from move to last dot, most, slot %d' % first] = max(c['lines from move to last dot, most, slot %d' % first], b - a)
            lo, hi = max(0, min(tops)), min(192, max(tops) + h)
            if any((y - a) % (FRAME_T // LINE_T) <= b - a for y in range(lo, hi)):
                self.fail('the beam passes a figure between its move and its dots',
                          (first, 'lines %d-%d' % (lo, hi - 1), 'beam %d-%d' % (a % 312, b % 312)))

    def step(self, pc, R, mem):
        nx, c = self.nx, self.c
        name = NAMES[pc]
        c[name] += 1
        c.setdefault('first frame of ' + name, self.frame)
        if self.kept[pc] < self.collect and c[name] % 97 == 1:     # not-address: a spread of states
            self.kept[pc] += 1
            self.states.append((pc, list(R), mem))
        site = next(s for s, *_ in HOOKS if SITE[s] == pc)
        size = next(h[3] for h in HOOKS if h[0] == site)
        if site in JUMPS:
            stop = S(JUMPS[site])
        elif site == 'reveal.end':
            stop = mem[R[12] + 2] | mem[R[12] + 3] << 8
        elif site == 'agent.jump':
            stop = mem[R[12]] | mem[R[12] + 1] << 8
        elif site == 'hand.draw':
            stop = S('hand.end') + 3
        else:
            stop = pc + size
        was = nx.nr[7] & 3
        # the raster where the original is at this place: its T since the frame's interrupt
        nx.real, nx.t_last = float((INT_LINE * LINE_T + R[25]) % FRAME_T), R[25]
        t0 = nx.real
        before = [list(a) for a in nx.attrs[:32]]
        nx.moved = {}
        err = self.patched(pc, R, mem, stop)
        if not err:
            self.beam(before)
        if not self.inside():                   # outside the windows: the hooks and the model go on, nothing is compared
            self.model(pc, R, mem)
            return self.fail(err, (name,)) if err else None
        mo, ro = quick_run(mem, R, pc, stop)
        if err:
            return self.fail(err, (name,))
        m, r = self.sim.memory, list(self.sim.registers)
        c['T original'] += ro[25] - R[25]
        c['T build'] += round(nx.now() - t0)
        c['T of ' + name] += round(nx.now() - t0)
        c['T most ' + name] = max(c['T most ' + name], round(nx.now() - t0))
        if nx.nr[7] & 3 != was:
            self.fail('speed not given back', (name, nx.nr[7]))
        if nx.slots != {0: 0xFF, 1: 0xFF}:
            self.fail('ROM not back', (name,))
        c['stack, most bytes'] = max(c['stack, most bytes'], self.depth)
        if self.depth > STACK_MAX:
            self.fail('too much stack', (name, self.depth))
        d = [(i, ro[i], r[i]) for i in CMP if ro[i] != r[i]]
        if d:
            if d[0][0] == 15:
                c['R off %s %d' % (name, (d[0][2] - d[0][1]) % 128)] += 1
            self.fail('registers differ', (name, d))
        for a, _old, new in self.patch.sites:           # the build's own bytes, the original's again
            m[a:a + len(new)] = mem[a:a + len(new)]
        a, b = bytearray(mo[BANK:]), bytearray(m[BANK:])
        lo, hi = R[12] - STACK_MAX - BANK, R[12] - BANK
        a[lo:hi] = b[lo:hi]
        if a != b:
            where = [i for i in range(len(a)) if a[i] != b[i]]
            self.fail('memory differs', (name, len(where), ['%04X' % (i + BANK) for i in where[:6]]))
        self.model(pc, R, mem)
        if self.inside():
            self.picture(mem)
            if self.shots and self.frame >= self.shots[0] and self.shown and not self.curtain:
                self.shoot(mem)
        for k, v in list(nx.c.items()):
            if v and k.endswith('!'):
                self.fail(k.rstrip('!'), (name, v))
                nx.c[k] = 0

    def result(self):
        self.c['frames'] = self.frame
        return self.c, dict(self.ex)


def verify(patch, rzx_path, stop=None, collect=0, progress=None, windows=None, shots=()):
    """Replay the original -> (Counter, examples[, states]); failures end in '!'."""
    from . import rzx as RZ
    chk = Checker(patch, collect, windows=windows, shots=shots)

    def frame_end(sim):
        chk.frame += 1
        if progress and not chk.frame % 2000:       # not-address: frames between progress lines
            progress(chk.frame, chk.c)
    n, err = RZ.trace(rzx_path, PCS + LOOPS, chk.on_pc, stop=stop, on_frame_end=frame_end)
    chk.frame = n
    if err:
        chk.fail('replay stopped', (err,))
    bad = check_sites(patch, patch.ram)
    for b in bad:
        chk.fail('a patch over a jump target', (b,))
    verify.last = chk
    c, ex = chk.result()
    return (c, ex, chk.states) if collect else (c, ex)


def hook_times(checker):
    """The patched places' total 3.5 MHz T: (the original's, the build's)."""
    return checker.c['T original'], checker.c['T build']


# ---- unit cases and broken builds ----------------------------------------------------------------------------------------

UNIT_EX = {}


class Scene:
    """Made-up states over the game's own memory: the game's own code fills the buffers, the hooks are run at their places."""

    def __init__(self, chk):
        self.chk = chk
        self.mem = bytearray(chk.rom) + bytearray(chk.patch.ram)
        self.mem[hwaddr.SCREEN:hwaddr.SCREEN + 6144] = bytes((i * 7 + (i >> 5)) & 0x11 for i in range(6144))          # not-address: made-up test bytes
        self.last = {}          # figure -> (place, buffer) the game's XOR put on the screen last
        self.flow = S('flow.room_loop')

    def regs(self, a=0, de=0, hl=0, ix=0x8920, iy=0x5C3A, t=0):     # not-address: registers that would show a change
        R = [0x55] * 13 + [0] + [0x55] * 12 + [1, 1, 0]
        R += [0] * (29 - len(R))
        R[0], R[4], R[5], R[6], R[7] = a, de >> 8, de & 255, hl >> 8, hl & 255
        R[8], R[9], R[10], R[11] = ix >> 8, ix & 255, iy >> 8, iy & 255
        R[12], R[25], R[26] = 0x6300, t, 0              # not-address: the case's own stack
        return R

    def poke2(self, a, v):
        self.mem[a], self.mem[a + 1] = v & 255, v >> 8

    def step(self, site, **k):
        R = self.regs(**k)
        if site == 'reveal.end':
            self.poke2(R[12] + 2, 0x6000)               # not-address: where the reveal returns to
        elif site == 'agent.jump':
            self.poke2(R[12], self.flow)                # where the draw returns to: the lift's loop or the room's
        self.chk.step(SITE[site], R, bytes(self.mem))

    def run(self, start, **k):
        """the game's own routine from `start` to its return"""
        R = self.regs(**k)
        self.poke2(R[12], 0)
        m = quick_run(self.mem, R, start, 0)[0]
        self.mem[BANK:] = m[BANK:]

    def pose(self, src, shift, buf=None):
        buf = buf or S('buf.agent')
        self.poke2(S('var.buf_new'), buf)
        self.mem[S('var.shift')] = shift
        self.mem[buf:buf + 192] = bytes(192)            # as the game's routine before this one leaves it: sixteen lines blank
        self.step('agent.pose', ix=src)
        self.run(S('agent.pose'), ix=src)

    def move(self, site):
        start = S(site)
        self.step(site)
        self.run(start)

    def agent(self, addr, t=0):
        buf = self.mem[S('var.buf_new')] | self.mem[S('var.buf_new') + 1] << 8
        place, old = self.last.get('agent', (0x2000, buf))
        self.poke2(S('var.place_old'), place)
        self.poke2(S('var.buf_old'), old)
        self.poke2(S('var.place_new'), addr)
        self.step('agent.jump', de=addr, t=t)
        self.last['agent'] = (addr, buf)

    def screen(self, lift):
        """the lift screen or a room: where the game's main flow stands, and its rewritten XOR (EI on the lift screen, DI)"""
        self.flow = S('flow.lift_loop' if lift else 'flow.room_loop')
        self.mem[S('var.lift_plot')] = 0xFB if lift else 0xF3         # not-address: EI / DI

    def droid(self, i, addr, pic=None, shift=0, call='call.droid_draw', t=0):
        rec = S('droids') + 24 * i
        buf = S('buf.droids') + 0x100 * i + 0x48 * (self.mem[rec + 0x14] == 0)          # not-address: the other buffer
        self.mem[rec + 0x0B] = shift
        if pic is not None:
            self.poke2(rec + 0x14, buf)
            self.step('droid.compose', de=buf, ix=rec, iy=pic)
            self.run(S('droid.compose'), de=buf, ix=rec, iy=pic)
        self.poke2(rec, addr)
        now = self.mem[rec + 0x14] | self.mem[rec + 0x15] << 8
        place, old = self.last.get(('droid', i), (0x2000, buf))
        self.poke2(rec + 2, place)
        self.poke2(rec + 0x16, old)
        self.step(call, ix=rec, t=t)
        self.last[('droid', i)] = (addr, now or buf)

    def zap(self, i, addr, phase):
        rec = S('droids') + 24 * i
        self.mem[rec + 0x12] = phase
        self.step('zap.place', de=addr, ix=rec)

    def hand(self, addr, shift, second=False, lines=24, t=0):
        buf = HAND_BUFS[second]
        self.poke2(S('var.hand_buf'), buf)
        self.mem[S('var.hand_shift')] = shift
        self.mem[S('var.hand_lines')] = lines
        self.step('hand.compose')
        self.run(0x7C93)                                        # not-address: the pointer's compose routine
        self.poke2(S('var.hand_buf'), buf)
        place, old = self.last.get('hand', (0x2000, buf))
        self.poke2(S('var.hand_old'), place)
        self.poke2(S('var.hand_buf_old'), old)
        self.poke2(S('var.hand_new'), addr)
        self.step('hand.draw', t=t)
        self.last['hand'] = (addr, buf)


def cell_addr(x, y):
    """the game's address of dot column x (a byte's), line y; y may be -63..-1 (above the screen)"""
    hi = 0x38 if y < 0 else 0x40 | (y & 0xC0) >> 3
    y &= 255
    return (hi | y & 7) << 8 | (y & 0x38) << 2 | x >> 3


def unit_tests(patch, states=(), enough=None):
    """Every picture at every shift and at the edges; moves; robots, electricity, hand; curtain, wipes, death, end, lift."""
    chk = Checker(patch)

    def full():
        return enough and sum(v for k, v in chk.c.items() if k.endswith('!')) >= enough
    try:
        s = Scene(chk)
        s.screen(True)                                  # the start state: the first screen a game shows is the lift's
        s.pose(AGENT_AT[34], 0)
        s.agent(cell_addr(104, 64))
        s.screen(False)
        s.step('room.paper', a=0x68)                    # not-address: a colour byte
        places = [(0, 0), (248, 0), (0, 150), (240, 176), (120, -20), (64, 61), (8, 127), (200, -40)]
        for n, src in enumerate(AGENT_AT):
            for k in range(4):
                x, y = places[(n + k) % len(places)]
                s.pose(src, 2 * k, S('buf.agent') + 0xC0 * (n & 1))
                s.agent(cell_addr(x, y))
            if full():
                break
        s.agent(0x2000)                                 # not shown
        s.pose(AGENT_AT[0], 0)
        for site in ('agent.bob1', 'agent.up8', 'agent.bob1'):
            s.move(site)
            s.agent(cell_addr(96, 80))
        s.pose(AGENT_AT[34], 2)
        s.move('agent.up12')
        s.agent(cell_addr(96, 90))
        for _ in range(6):
            s.move('agent.down8')
            s.agent(cell_addr(96, 100))
            if full():
                break
        s.pose(AGENT_AT[3], 4)
        s.step('lift.curtain')                          # the lift shaft: the body alone
        s.screen(True)
        s.step('screen.clear')
        s.step('reveal.end')
        s.agent(cell_addr(104, 64))
        s.step('curtain.draw')
        s.agent(cell_addr(112, 64))                     # drawn under the curtain: not shown
        s.step('reveal.end')
        s.agent(cell_addr(112, 64))
        s.screen(False)
        s.step('room.paper', a=0x60)                    # not-address: a colour byte
        s.agent(cell_addr(120, 64))
        for n, pic in enumerate(DROID_AT):
            for k in (0, 2, 4, 6):
                i = n % 3
                x, y = places[(n + k) % len(places)]
                s.droid(i, cell_addr(x, max(0, y)), pic, k)
            if full():
                break
        for i in range(3):
            s.droid(i, cell_addr(40 + 64 * i, 40), DROID_AT[i], 2)
        s.droid(1, cell_addr(104, 40), call='call.droid_off')
        s.droid(1, cell_addr(104, 40), DROID_AT[2], 0, call='call.droid_on')
        for i in range(3):
            s.zap(i, cell_addr(32 + 80 * i, 100), i)
        s.zap(1, cell_addr(112, 100), 1)                # off
        s.zap(1, cell_addr(112, 100), 3)
        s.zap(1, cell_addr(112, 100), 3)
        for k in (0, 2, 4, 6):
            s.hand(cell_addr(40 + 8 * k, 120), k, not k & 2, 24 if k < 4 else 22)
        s.hand(cell_addr(224, 168), 6)
        s.hand(0x2000, 0)
        s.hand(cell_addr(80, 100), 2)
        s.step('curtain.draw')                               # nothing is shown; what is drawn now stays unseen
        s.droid(0, cell_addr(64, 40))
        s.agent(cell_addr(88, 64))
        s.step('reveal.end')
        s.step('droid.wipe')
        rec = S('droids')
        s.poke2(rec + 0x14, S('buf.droids'))
        for k in range(3):                              # as the game's wipe leaves them
            s.mem[S('buf.droids') + 0x100 * k:S('buf.droids') + 0x100 * (k + 1)] = bytes(0x100)
        s.droid(0, cell_addr(64, 40))                   # a blank buffer: nothing
        s.zap(0, cell_addr(40, 8), 2)
        s.step('screen.clear')
        s.zap(0, cell_addr(40, 8), 2)                   # after the wipe the same draw puts it on
        s.step('game.over')
        s.agent(cell_addr(88, 64))
        s.step('game.end')                              # the end picture: nothing left
        s.step('screen.clear')                          # a new game after the game over: the lift again, no outline
        s.last.clear()
        s.step('lift.new')
        s.screen(True)
        s.pose(AGENT_AT[34], 0)
        s.agent(cell_addr(104, 64))
        s.step('screen.clear')
        s.last.clear()
        s.screen(False)
        s.step('room.paper', a=0x68)                    # not-address: a colour byte
        # a figure on show that moves, the beam at every place of the frame when the draw starts
        s.pose(AGENT_AT[2], 0)
        for n, line in enumerate(range(0, 312, 6)):     # not-address: raster lines
            t = (line - INT_LINE) % 312 * LINE_T
            y = (8, 80, 144)[n % 3]
            s.agent(cell_addr(96, y + 2 * (n // 3 % 2)), t=t)
            s.droid(0, cell_addr(32, y + 4 * (n // 3 % 2)), DROID_AT[0], 0, t=t)
            s.hand(cell_addr(160, y + 4 * (n // 3 % 2)), 2, n & 1, t=t)
            if full():
                break
        s.step('screen.clear')
        s.last.clear()
        s.pose(AGENT_AT[5], 0)
        s.agent(cell_addr(88, 64))
        s.step('death.step')
        s.agent(cell_addr(88, 64))                      # the dissolve: the game's own dots show it
        s.step('death.end')
        s.mem[0xBB80:0xBD00] = bytes(0x180)             # not-address: the two buffers blanked, as the game does
        s.agent(cell_addr(88, 64))
    except (IndexError, ValueError, KeyError) as e:
        chk.fail('the case could not run', (repr(e),))
    for b in check_sites(patch, patch.ram):
        chk.fail('a patch over a jump target', (b,))
    if not chk.c['sprite dots compared']:
        chk.fail('no picture was compared')
    UNIT_EX.clear()
    UNIT_EX.update(chk.ex)
    unit_tests.last = chk
    u = collections.Counter({k[:-1] + ' FAIL!': v for k, v in chk.c.items() if k.endswith('!')})
    u['unit cases'] = sum(chk.c[k] for k in set(NAMES.values()))
    u['most sprites'] = chk.c['most sprites']
    u['shown figures moved'] = chk.c['shown figures moved']
    return u


def _negatives():
    y = {k: int(v, 16) for k, v in load_profile()['hooks']['syms'].items()}
    nop3 = b'\0\0\0'
    return (('a hook writes game RAM (repair 1)', dict(poke={('blank', 2): b'\x32\xa0\xb1'})),
            ('a patch over a loop top (repair 2)', dict(moved={'call.droid_on': 0x8E19})),           # not-address: the broken build's place
            ('figures stay on under the curtain (repair 3)', dict(poke={'neg_cur': nop3})),
            ('the end picture keeps the sprites (repair 4)', dict(unhook=('game.end',))),
            ('the pose before death is shown again (repair 5)', dict(poke={'neg_dead': nop3})),
            ('the wiped robot buffers keep their pictures (repair 5)', dict(poke={'neg_wipe': nop3})),
            ('the electricity stays switched after a wipe (repair 5)', dict(poke={('gone', 1): bytes(9)})),
            ('the lift screen keeps the outline (repair 5)', dict(poke={'neg_lift': b'\xe6\x00'})),
            ('the first screen of the program is taken for a room', dict(poke={'v_lift': b'\0'})),
            ('a new game keeps the last room\'s outline', dict(unhook=('lift.new',))),
            ('a figure is moved while the beam is on it', dict(poke={'neg_beam': nop3})),
            ('a dissolving figure keeps its sprite', dict(poke={'neg_die': nop3})),
            ('moves in the buffer are not followed', dict(poke={'neg_move': b'\x7e\x00'})),
            ('a figure above the screen is put below', dict(poke={'neg_msb': b'\xdd\x36\x04\x80'})),
            ('robots have no sprite', dict(unhook=('call.droid_draw',))))


def applied(patch, z80):
    from . import z80tonex as zt
    patch.apply(zt.Z80Snapshot(z80))
    return patch


def negative_patches(z80):
    return [(n, applied(Patch(**dict(k)), z80)) for n, k in _negatives()]


# ---- auto ------------------------------------------------------------------------------------------------------------------

VIS_METHOD = 'the screen\'s colour cells after every patched place: the build writes none of them (RAM compare), so no cell takes a figure colour'
VIS_ZERO = 'the game colours no cell for a figure: its figures are XORed dots in the room\'s own cells'


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (the game\'s own screen; every figure as ready-made sprites over its dots)' % GAME)
    ok, patch = build(z80, out, name, say)
    say('Pictures  : %d in %d patterns' % (len(patch.art.at), len(patch.art.patterns)))
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex', 'nooutline': name + '_nooutline.nex'}, f, indent=1)
    quick = getattr(a, 'quick', None)
    for i, r in enumerate(list(a.rzx or [])):
        c, ex, states = verify(patch, r, stop=quick, collect=2)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['pictures compared'] or not c['agent draws']:
            fails['nothing checked'] = 1
        text = spritecheck.report(runchecks.RUN, verify.last.seen, declared='')
        if verify.last.seen.without or not verify.last.seen.figures:
            fails['figures without a sprite'] = verify.last.seen.without
        looks = lookcheck.own(runchecks.RUN, verify.last.own)
        if verify.last.own.wrong or not verify.last.own.figures:
            fails['a figure is not drawn as the original draws it'] = 1
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('!')})
        say('Unit      : %d cases, every picture -> %s' % (u['unit cases'], 'PASS' if not any(k.endswith('!') for k in u) else 'FAIL %s' % dict(u)))
        say('Verify    : %s  %d frames; %s; %d pictures compared, %d sprite dots; most figures %d, sprites %d, on a line %d; %s -> %s' % (
            os.path.basename(str(r)), c['frames'], ', '.join('%d %s' % (c[k], k) for k in dict.fromkeys(NAMES.values()) if c[k]), c['pictures compared'],
            c['sprite dots compared'], c['most figures'], c['most sprites'], c['most sprites on a line'], text, 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        say('            T of the hooks as 3.5 MHz T: %s; stack %d bytes' % (
            ', '.join('%s at most %d' % (k, c['T most ' + k]) for k in dict.fromkeys(NAMES.values()) if c[k]), c['stack, most bytes']))
        say('            ' + looks)
        for k, v in list(ex.items()) + list(UNIT_EX.items()):
            say('            %s: %s' % (k, str(v)[:220]))
        if not i:
            outcomes = {}
            for n, p in negative_patches(z80):
                bad = sorted(k for k in unit_tests(p, states, enough=3) if k.endswith('!'))
                outcomes[n] = bool(bad)
                say('Negative  : %s -> %s' % (n, 'caught (%s)' % bad[0][:-6] if bad else 'MISSED'))
            runchecks.negatives(runchecks.RUN, outcomes)
            say('Negative  : %d of %d caught' % (sum(outcomes.values()), len(outcomes)))
            ok = ok and all(outcomes.values())
            ok = visiblecheck.report(runchecks.RUN, VIS_METHOD, c['visible cells checked'], 0, 0, VIS_ZERO).get('status') != 'fail' and ok
            say('Visible   : colour cells %d, none written by the build' % c['visible cells checked'])
        ok = ok and not fails
    if not a.rzx:
        say('Verify    : no recording: build only (a rebuild; the verify recipe replays the recording)')
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
