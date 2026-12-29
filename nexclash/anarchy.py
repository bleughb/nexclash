"""Anarchy (Hewson / Rack It 1987, on a 128K): tank, machines, boxes and shots as hardware sprites in their own colours.
Facts and decisions: games/anarchy.md; hooks: asm/anarchy_hooks.asm; places: docs/sites/anarchy.json ("register": true).

The game draws its figures into spare cells in one frame and puts those cells on the screen in the next. The build leaves them out:
the floor stays bare, and ten figures of four 4-bit sprites stand over it, cut where the original has them behind something."""
import collections
import hashlib
import json
import os

from . import enginekit, figoutline, hooklib, hwaddr, runchecks, scenerypaint, sitetable, spritecheck, startauto, startpics, tailplace, visiblecheck

GAME = 'anarchy'
T = sitetable.load(GAME)
S = T.site
PAGE, CELLS = hwaddr.BANK_SIZE // 2, hwaddr.ATTR_SIZE
ORG = 0x2000                                    # not-address: slot 1, where the hooks' page stands
BASE_AT, TOP_AT = 0x4000, 0xC000                # not-address: where the game's memory and its top bank begin
ALL = 0x10000                                   # not-address: 64K
PG_HOOK, PG_ART = 24, 26                        # not-address: Next pages
TAIL, TAIL_ROOM = S('local.spare.bytes'), 128   # not-address: a length
JP, CALL = 0xC3, 0xCD                           # not-address: instructions
HOOKS = (('local.compose.begin', 'h_begin', JP), ('local.figure.latch', 'h_latch', JP), ('local.sprite.upload', 'h_show', CALL),
         ('local.curtain.first', 'h_first', CALL), ('local.settlecall', 'h_settle', CALL),
         ('local.wipe.start', 'h_wipe', CALL), ('local.wipe.column', 'h_column', CALL),
         ('local.wipe.colour', 'h_colour', CALL), ('local.curtain.open', 'h_open', CALL), ('local.curtain.close', 'h_close', CALL),
         ('local.level.end', 'h_end', CALL), ('local.level.flash', 'h_flash', CALL), ('local.page.clear', 'h_clear', JP))

# ---- the pictures ----------------------------------------------------------------------------------------------------------
# Every kind has upright and lying pictures; bytes in pairs (ink, mask), a column of 24 or 16 lines after the other, 16 x 16 dots drawn.
KINDS = ('player', 'spinner', 'hunter', 'box', 'shot')
_AT = S('local.pictures')                       # the first picture; the others by their distance from it
PICTURES = (('player', (0x000, 0x060), (0x4C0, 0x7C0)), ('spinner', (0x0C0, 0x120, 0x180, 0x1E0), (0x10C0, 0x13C0, 0x16C0, 0x19C0)),
            ('hunter', (0x240, 0x2A0), (0xAC0, 0xDC0)), ('box', (0x2A0 + 0x60, 0x360, 0x3C0, 0x420), (0x1CC0, 0x1FC0, 0x22C0, 0x25C0)),
            ('shot', (), (0x480, 0x28C0)))      # not-address: distances
PICS = [(_AT + d, kind, 24 if i == 0 else 16) for kind, *two in PICTURES for i, q in enumerate(two) for d in q]
UPRIGHT = {_AT + d for _k, up, _l in PICTURES for d in up} | {_AT + 0x480}               # not-address: a distance
NUMBER = {a: i for i, (a, _k, _h) in enumerate(PICS)}
SIDE, ROOM, BOX, ROW = 16, 18, 32, 1 << 8     # a picture, with a dot of room round it, its four sprites; bytes a picture takes
# one fixed colour a kind (the computer's 0-15): the original draws everybody in the floor's ink, so none has a colour of his own
COLOURS_OF = {'player': 7, 'spinner': 13, 'hunter': 4, 'box': 12, 'shot': 14}
COLOUR_NAMES = {7: 'dark white', 13: 'bright cyan', 4: 'dark green', 12: 'bright green', 14: 'bright yellow'}
ROLES = (1, 2, 3)                               # body, inside, outline: entries of a kind's palette row; 4-15 are free for painting


def _np():
    import numpy
    return numpy


def load_profile():
    return enginekit.load_profile(GAME)


def is_anarchy(snap):
    """The unpatched game's bytes at every named site, in a SkoolKit snapshot or a z80tonex one."""
    if getattr(snap, 'machine', None) is None and hasattr(snap, 'banks'):
        from types import SimpleNamespace
        if not getattr(snap, 'is128', False):
            return False
        snap = SimpleNamespace(machine='128K', memory=bytes(hwaddr.BANK_SIZE) + bytes(snap.banks[5])
                               + bytes(snap.banks[2]) + bytes(snap.banks[0]), banks=snap.banks)
    return T.accepts(snap)


def dots_of(v, n):
    """-> (lit dots, dots the original makes black or lit) of picture n, 16 x 16, from the game's memory"""
    np = _np()
    a, _k, h = PICS[n]
    q = v[a:a + 4 * h].reshape(2, h, 2)[:, :SIDE]
    ink, mask = (np.unpackbits(q[:, :, k].T.copy(), axis=1) for k in (0, 1))
    return ink, (mask == 0) | (ink == 1)


def _near(b):
    """The dots up, down, left and right of b's (b itself left out)"""
    np = _np()
    n = np.pad(b, 1)
    return (n[:-2, 1:-1] | n[2:, 1:-1] | n[1:-1, :-2] | n[1:-1, 2:]) & ~b


def look(ink, solid):
    """A picture -> its parts on 32 x 32, one dot of room above and to the left: 0 clear, 1 body (the lit dots), 2 the black inside,
    3 the outline: black up, down, left or right of a lit dot, on the outside. A corner of black that only touches the outside goes."""
    np = _np()
    lit, black = (np.pad(a.astype(bool), ((1, BOX - SIDE - 1),) * 2) for a in (ink, solid))
    ring = _near(lit)
    black = black & ~lit & ~ring
    out = np.zeros_like(lit)                    # what the floor reaches from outside, past black that belongs to nobody
    full = lit | ring | black
    out[-1, -1] = True
    while True:
        more = out | (_near(out) & ~full)
        if (more == out).all():
            break
        out = more
    n = np.pad(out, 1)
    sides = n[:-2, 1:-1].astype(int) + n[2:, 1:-1] + n[1:-1, :-2] + n[1:-1, 2:]
    black &= sides < 2
    open_ = ~(lit | ring | black)               # every dot of the floor, also in the middle of a machine
    n = np.pad(open_, 1, constant_values=True)
    beside = sum(np.roll(np.roll(n, u, 0), w, 1).astype(int) for u in (-1, 0, 1) for w in (-1, 0, 1))[1:-1, 1:-1] > 0
    return np.where(lit, 1, np.where(ring & beside, 3, np.where(ring | black, 2, 0))).astype(np.uint8)


def lines_of(parts, outline=True):
    """32 x 32 parts -> 18 lines of nine bytes, two dots a byte, in 256"""
    np = _np()
    p = parts if outline else np.where(parts == ROLES[2], 0, parts)
    if p[ROOM:].any() or p[:, ROOM:].any():
        raise ValueError('a picture over its room')
    return (p[:ROOM, 0:ROOM:2] << 4 | p[:ROOM, 1:ROOM:2]).astype(np.uint8).tobytes().ljust(ROW, b'\0')


def view(peek):
    np = _np()
    a, z = _AT, max(a for a, _k, _h in PICS) + 4 * 24
    v = np.zeros(ALL, np.uint8)
    v[a:z] = np.array([peek(i) for i in range(a, z)], np.uint8)
    return v


def art(peek, outline=True):
    v = view(peek)
    return b''.join(lines_of(look(*dots_of(v, n)), outline) for n in range(len(PICS)))


LEVEL = (0, 5, 7)               # a colour gun of the Next's palette: off, on, bright


def rgb9(c):
    """The computer's colour 0-15 as the Next's two palette bytes."""
    v = [LEVEL[(2 if c & 8 else 1) if c >> s & 1 else 0] for s in (1, 2, 0)]        # red, green, blue
    return bytes((v[0] << 5 | v[1] << 2 | v[2] >> 1, v[2] & 1))


def palette():
    """16 rows of 16 colours: a row a kind: nothing, body, inside, outline, then 12 free for painting."""
    free = (0, 7, 15, 2, 10, 4, 12, 6, 14, 5, 13, 1)
    return b''.join(b''.join(rgb9(c) for c in (0, COLOURS_OF[KINDS[row]] if row < len(KINDS) else 0, 0, 0, *free)) for row in range(16))


# ---- the patch --------------------------------------------------------------------------------------------------------------
class Patch:
    name = 'Anarchy figures -> hardware sprites cut at blocks and hidden cells (hooks in a slot-1 RAM page)'
    uses_printer_buffer = False
    keep_printer_buffer = True
    hook_page_data = b''
    tail_addr, max_tail = TAIL, TAIL_ROOM
    altrom = (ORG, ORG)                 # Sinclair's ROM in slot 0; slot 1 is the RAM page
    ram_slot1_after_alt = True

    def __init__(self, prof=None, outline=True, poke=None, change=None):
        """poke: {label or (label, offset): bytes}, change: parts -> parts, for a broken build."""
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        self.outline, self.change = outline, change
        code = bytearray.fromhex(h['code'])
        put = lambda name, data: code.__setitem__(slice(y[name] - ORG, y[name] - ORG + len(data)), data)
        put('picks', b''.join(a.to_bytes(2, 'little') for a, _k, _h in PICS))
        put('kinds', bytes(KINDS.index(k) << 4 for _a, k, _h in PICS))
        put('colours', palette())
        for k, v in (poke or {}).items():
            at = (y[k] if isinstance(k, str) else y[k[0]] + k[1]) - ORG
            code[at:at + len(v)] = v
        self.page = bytes(code).ljust(PAGE, b'\0')
        self.stub_extra = bytes.fromhex(h['setup'])
        self.setup_call = y['setup']
        self.slot1 = (PG_HOOK, y['regs'])
        self.sites = [(S(name), T.expected(name)[:3], bytes((op,)) + y[sym].to_bytes(2, 'little')) for name, sym, op in HOOKS]
        self.extra_banks = {}

    def make(self, peek):
        a = art(peek, self.outline)
        if self.change:
            a = self.change(a)
        self.art = a.ljust(2 * PAGE, b'\0')          # the second page: empty
        return self

    def apply(self, snap):
        if not is_anarchy(snap):
            raise ValueError('Not the supported Anarchy snapshot')
        n = hwaddr.BANK_SIZE
        ram = bytearray(bytes(n) + snap.banks[5] + snap.banks[2] + snap.banks[0])
        self.make(bytes(ram).__getitem__)
        for a, old, new in self.sites:
            if bytes(ram[a:a + 3]) != old:
                raise ValueError('unexpected code at %04X' % a)
            ram[a:a + 3] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = (bytes(ram[k * n:k * n + n]) for k in (1, 2, 3))
        self.extra_banks = {PG_HOOK // 2: self.page + bytes(PAGE), PG_ART // 2: self.art}
        # not-address: lines of nine bytes, two dots a byte
        self.start_pictures = None if self.change else startauto.auto(keep=GAME, rects={
            '%s:%d' % (k, i): [(0, 0, ROOM, ROOM, PG_ART // 2, ROW * i, 4, ROOM // 2)] for i, (_a, k, _h) in enumerate(PICS)})


class PlainPatch(tailplace.PlainAltrom):
    """The conversion alone, its start-up tail at the same place as the sprite build's."""
    tail_addr = TAIL

    def __init__(self):
        tailplace.PlainAltrom.__init__(self, keep_printer_buffer=True)

    def apply(self, snap):
        pass


def build(z80, out, name, say=print):
    """Plain, sprite and outline-off builds, each boot-checked. -> (ok, {key: path})."""
    from . import z80tonex as zt
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    ok, files = True, {}
    for key, suffix, p in (('plain', '', PlainPatch()), ('sprites', '_sprites', Patch()), ('no outline', '_sprites_nooutline', Patch(outline=False))):
        files[key] = os.path.join(str(out), name + suffix + '.nex')
        zt.convert(str(z80), files[key], None, True, quiet=True, patch=p, keep_printer_buffer=True)
        bad = boot_check(files[key], z80, p)
        ok = ok and not bad
        say('%-10s: %s  %s  boot %s' % (key.capitalize(), os.path.basename(files[key]), md5(files[key]), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
        ok = (key == 'plain' or startpics.told(files[key], p, say)) and ok
    toggles = dict(figoutline.toggle(os.path.basename(files['no outline'])))
    toggles['Original look'] = {'logic': False, 'what': 'everybody in the floor\'s colours, as the original shows it', 'default': name + '.nex',
                                'loading': None, 'colours': {}}
    with open(os.path.join(str(out), name + '_outputs.json'), 'w') as f:
        json.dump({'default': os.path.basename(files['sprites']), 'plain': name + '.nex', 'toggles': toggles}, f, indent=1)
    return ok, files


def boot_check(nex, z80, patch):
    """Boot the .nex through its stub and tail, with and without NEXLOAD: paging as in the snapshot, every register and every RAM
    byte 0x4000-0xFFFF the snapshot's own (patched places included) but for the tail's room."""
    import copy
    from . import nextboot, z80tonex as zt
    bad = []
    for nexload in (False, True):
        s = zt.Z80Snapshot(str(z80))
        copy.deepcopy(patch).apply(s)
        try:
            st = nextboot.boot(nex, s.pc, nexload=nexload, sysrom=nextboot.system_rom3()[0])
        except (ValueError, RuntimeError) as e:
            bad.append((nexload, 'boot never reached the game start', str(e)[:120]))
            continue
        R, mem = st['R'], st['mem']
        w = lambda h, l: R[h] * 256 + R[l]
        got = {'BC': w(2, 3), 'DE': w(4, 5), 'HL': w(6, 7), 'AF': w(0, 1), 'IX': w(8, 9), 'IY': w(10, 11), "BC'": w(18, 19),
               "DE'": w(20, 21), "HL'": w(22, 23), "AF'": w(16, 17), 'SP': R[12], 'I': R[14], 'IM': R[27], 'IFF': R[26],
               '7FFD': st['p7ffd'] & 0x3F}                         # not-address: port value
        exp = {'BC': s.bc, 'DE': s.de, 'HL': s.hl, 'AF': s.a * 256 + s.f, 'IX': s.ix, 'IY': s.iy, "BC'": s.bc_, "DE'": s.de_,
               "HL'": s.hl_, "AF'": s.a_ * 256 + s.f_, 'SP': s.sp, 'I': s.i, 'IM': s.im, 'IFF': s.iff1,
               '7FFD': s.port7ffd & 0x3F}                         # not-address: port value
        bad += [(nexload, 'register at the game start', k, got[k], exp[k]) for k in exp if got[k] != exp[k]]
        ram = bytes(hwaddr.BANK_SIZE) + bytes(s.banks[5]) + bytes(s.banks[2]) + bytes(s.banks[0])
        diffs = [a for a in range(BASE_AT, ALL) if mem[a] != ram[a] and not TAIL <= a < TAIL + TAIL_ROOM]
        if diffs:
            bad.append((nexload, 'RAM at the game start differs', len(diffs), ['%04X' % a for a in diffs[:6]]))
    return bad


# ---- painting ----------------------------------------------------------------------------------------------------------------
COLOURS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'profiles', GAME + '_colours.json')
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(made='a picture is cut cell by cell, and its four patterns made, while the game runs', kinds=KINDS, body=1,
                          inside=2, outline=3, bare={'shot': 'a ball with no black of its own: no inside to paint'}),
            'note': 'figure parts only (the "figures" section): body, inside, outline of the five kinds, a palette row of 16 each'}
scenery_map = scenerypaint.ula_map              # the scenery's colours are the screen's cells


def _build_of(nex):
    """-> (the .nex's banks, the pictures' patterns as part codes); ValueError for another build."""
    from . import recolour as rc
    b, p = rc.banks(nex), Patch()
    if (b.get(PG_HOOK // 2) or b'')[:PAGE] != p.page:
        raise ValueError('not this version\'s Anarchy sprite build')
    return b, art(rc.nex_peek(nex))


def dress_figures(nex, rules):
    """A paint file's "figures" section as data: the patterns with other palette entries for a kind's body, inside or outline."""
    from . import figpaint, recolour as rc
    np = _np()
    b, codes = _build_of(nex)
    code = np.frombuffer(codes, np.uint8)
    one, bank = len(codes) // len(PICS), b[PG_ART // 2]
    out = np.frombuffer(bank[:len(codes)], np.uint8).copy()
    for n, (_a, kind, _h) in enumerate(PICS):
        rule, z = figpaint.rule_for(rules, kind), slice(n * one, n * one + one)
        for role, part in zip(ROLES, figpaint.PARTS):
            if part in rule:
                o = np.where(code[z] >> 4 == role, out[z] & 0x0F | rule[part] << 4, out[z])
                out[z] = np.where(code[z] & 15 == role, o & 0xF0 | rule[part], o)
    return rc.splice(nex, {PG_ART // 2: out.tobytes() + bank[len(codes):]})[0]


def recolour(nex, cmap):
    """The map holds only the "figures" section (dress_figures)."""
    _build_of(nex)
    if cmap:
        raise ValueError('Anarchy: only the "figures" section can be painted')
    return nex, {'banks changed': []}


def colour_identity(peek):
    """What a paint file's keys mean: the five kinds, in the game whose pictures these are."""
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'figure kind: body, inside, outline',
            'inputs': hashlib.md5(art(peek)).hexdigest(), 'geometry': None}


# ---- the machines of the differential test --------------------------------------------------------------------------------------
# At every hooked place the original and the patched code run from one state to the same join. The patched machine keeps its own
# hook page, sprites, made cells and floor from place to place, as the build does; all else comes from the recording's state.
RA, RB, RC, RD, RE, RH, RL, RSP, RI, RR, RPC, RT, RIFF = 0, 2, 3, 4, 5, 6, 7, 12, 14, 15, 24, 25, 26
MAIN, KEPT = tuple(range(8)) + tuple(range(16, 24)), (8, 9, 10, 11, RSP, RI)
T_LINE, LINES, TOP = 228, 311, 63       # not-address: a 128K frame
INT_LINE = 248                          # not-address: the video line of the interrupt
FAST = 7.0                              # 28 MHz over 3.5 with the memory's waits
P = {k: S('local.' + k) for k in ('compose.begin', 'figure.latch', 'figure.draw', 'figure.done', 'figure.sp', 'sprite.upload', 'wipe.start', 'wipe.column', 'wipe.colour',
                                  'curtain.first', 'curtain.open', 'curtain.close', 'level.end', 'level.flash', 'page.clear', 'column',
                                  'open', 'new.map', 'bursts', 'handler', 'made.count', 'scroll', 'records', 'map')}
SCR, ATT = BASE_AT, S('local.page.clear') and 0x5800                 # not-address: the screen and its colour cells
COUNT, HEAD = P['made.count'], P['made.count'] + 1
CMP = MAIN + KEPT                       # EVENTS names what the game's own code leaves free behind a place; R is compared at every pass
CLOBBER = tuple(range(8)) + tuple(range(16, 24))
# place -> (kind, the join: a distance behind it, an address, or None = the caller, registers free by the game's own code there)
EVENTS = {P['compose.begin']: ('pass', None, (0, 1, 6, 7) + tuple(range(16, 24))),
          P['sprite.upload']: ('show', 6, CLOBBER),
          P['curtain.first']: ('first', P['open'], ()),
          P['wipe.start']: ('wipe', 3, CLOBBER), P['wipe.column']: ('column', 3, ()), P['wipe.colour']: ('colour', 3, ()),
          P['curtain.open']: ('open', 3, ()), P['curtain.close']: ('close', 3, ()), P['level.end']: ('end', 3, ()),
          P['level.flash']: ('flash', 3, ()), P['page.clear']: ('clear', 3, ()),
          P['new.map']: ('new map', None, ()), P['bursts']: ('bursts', None, (0, 1) + tuple(range(16, 24))), P['column']: ('plain column', None, ())}
HANDLER, COPIED = P['handler'], P['wipe.column'] + 3
NODES = (0xE700, 0xF700)                        # not-address: the made cells' 255 rows of 16 bytes, code by code (0x8D17 writes them)
SHAPES = 0xAA00                                 # not-address: eight bytes a code: page + (code & 7), offset code & 0xF8


def _tables():
    np = _np()
    k = np.arange(256)
    shape = SHAPES + ((k & 7) << 8) + (k & 0xF8)
    rows = np.array([[SCR + ((r & 24) << 8) + ((r & 7) << 5) + c + (y << 8) for y in range(8)] for r in range(24) for c in range(32)])
    return shape, rows


SHAPE, CELL = None, None


def _own_places():
    """Bytes only the made cells use: their list, rows and shapes, and operands of the routine that is left out"""
    global SHAPE, CELL
    if CELL is None:
        SHAPE, CELL = _tables()
    # (code 0x2A, the panel: the original draws into its shape, which is never shown)
    a = set(range(*NODES)) | {int(SHAPE[k]) + i for k in range(0x2A, 256) for i in range(8)} | set(range(COUNT, COUNT + 5))
    d = P['figure.draw']
    for off in (0x109, 0x14C, 0xB3):            # not-address: operands at 0x8EE9, 0x8F2C, 0x8E93
        a |= {d + off, d + off + 1}
    s, w = S('local.settle'), S('local.blit')   # operands at 0x8D9A, and the stack pointers at 0x8DAF and 0x8DDD: not kept when no cell is made
    a |= {s + 0x37, s + 0x38, s + 0x4C, s + 0x4D, w + 0x2B, w + 0x2C}
    return sorted(a)


def nodes(m):
    """The made cells of memory m: [(cell 0-767, its code in the room)]"""
    out, n = [], m[HEAD] | m[HEAD + 1] << 8
    for _ in range(m[COUNT]):
        at = m[n - 4] | m[n - 3] << 8
        out.append((at - P['map'], m[n - 5]))
        n = m[n] | m[n + 1] << 8
    return out


class Next(hooklib.NextModel):
    """hooklib's Next with slot 0, the sprites' palette and clip window."""

    def __init__(self, sim, patch, rom, **k):
        self.lib = {PG_ART: patch.art[:PAGE], PG_ART + 1: patch.art[PAGE:]}
        self.rom, self.slot0, self.pal, self.palat, self.clipwin = rom, 0xFF, {}, 0, []     # not-address: 0xFF: the ROM
        self.recut = True
        hooklib.NextModel.__init__(self, sim, **k)

    def nextreg(self, reg, v):
        hooklib.NextModel.nextreg(self, reg, v)
        if reg == 0x40:                         # not-address: palette index
            self.palat = 2 * v
        elif reg == 0x44:                       # not-address: palette bytes
            if self.nr.get(0x43) == 0x20:       # not-address: palette register: the sprites' first palette
                self.pal[self.palat] = v
            self.palat += 1
        elif reg == 0x19:                       # not-address: the sprites' clip window
            self.clipwin.append(v)
        elif reg == 0x50 and v != self.slot0:   # not-address: slot 0
            m = self.sim.memory
            if self.slot0 != 0xFF and bytes(m[:PAGE]) != self.lib[self.slot0]:          # not-address: the ROM
                self.c['a page of pictures was written!'] += 1
            m[:PAGE] = list(self.rom if v == 0xFF else self.lib.get(v, bytes(PAGE)))    # not-address: the ROM
            if v != 0xFF and v not in self.lib:                                         # not-address: the ROM
                self.c['an unknown page in slot 0!'] += 1
            self.slot0 = v

    def write_port(self, regs, port, value, *x):
        if port & 255 == 0x5B and self.recut:   # not-address: a cut picture is written over the one on show: a dot is as before or as wanted
            self.pattern[self.pidx] = value
            self.pidx = (self.pidx + 1) & 0x3FFF        # not-address: the size of the pattern memory
            self.c['pattern bytes'] += 1
        else:
            hooklib.NextModel.write_port(self, regs, port, value, *x)


def layer(nx):
    """What the sprites show: 192 x 256: 0 nothing, else 1 + the 9-bit colour."""
    np = _np()
    out = np.zeros((BOX + 512 + 16, 512 + 16), np.uint16)
    if nx.nr.get(0x15, 0) & 1:                  # not-address: sprites on
        pal = np.array([1 + (nx.pal.get(2 * i, 0) << 1 | nx.pal.get(2 * i + 1, 0) & 1) for i in range(256)], np.uint16)
        pat = np.frombuffer(bytes(nx.pattern), np.uint8)
        for a in nx.attrs:
            if not a[3] & 0x80:
                continue
            n = (a[3] & 63) << 1 | a[4] >> 6 & 1
            q = pat[128 * n:128 * n + 128].reshape(16, 8)
            t = np.empty((16, 16), np.uint8)
            t[:, 0::2], t[:, 1::2] = q >> 4, q & 15
            x, y = a[0] | (a[2] & 1) << 8, a[1] | (a[4] & 1) << 8
            z = out[y:y + 16, x:x + 16]
            z[t != 0] = pal[(a[2] & 0xF0) + t[t != 0]]
            if x > 496:                         # not-address: nine bits: the rest comes in again at the left
                out[:, :16] = np.where(out[:, 512:528] != 0, out[:, 512:528], out[:, :16])
                out[:, 512:528] = 0
    out = out[32:224, 32:288]
    x0, x1, y0, y1 = nx.clipwin
    out[:y0] = out[y1 + 1:] = 0
    out[:, :x0] = out[:, x1 + 1:] = 0
    return out


def seen(m):
    """The cells (24 x 32) a figure can be seen in: no block or panel, ink other than paper"""
    np = _np()
    code = np.array(m[P['map']:P['map'] + CELLS], np.uint8).reshape(24, 32)
    at = np.array(m[ATT:ATT + CELLS], np.uint8).reshape(24, 32)
    return ~((code >= 0x0C) & (code <= 0x2A)) & ((at >> 3 & 7) != (at & 7))


def figure_at(m, iy):
    """(x, y, picture, is it the player: record 0) of a record, as the game's own arithmetic has it"""
    s8 = lambda v: ((v + 128) & 255) - 128
    w = lambda a: m[a] | m[a + 1] << 8
    d = w(w(iy) + (m[iy + 9] & 14))
    return (8 * s8(m[iy + 4] - 2 * m[P['scroll']]) + (m[iy + 3] >> 5), 8 * s8(m[iy + 6]) + (m[iy + 5] >> 5), w(d) + w(d + 2) * m[iy + 2],
            iy == P['records'])


def speed_ok(speed):
    return speed < 3                            # at 28 MHz the hooks have no time to wait out


def left_over(a, b, floor, made, stand):
    """768 cells: the original's screen still shows what the room no longer holds, and no made cell will ever copy over it: a column of
    a new part of the room was copied while the interrupt that frees its made cell came in between. No figure stands there, and the build
    shows exactly the room's floor. a, b: the screens (768 x 8), floor: the room's shapes, made: cells in the list, stand: figure cells."""
    return (a != floor).any(1) & (b == floor).all(1) & ~made & ~stand


class Pair:
    """The two machines."""

    def __init__(self, patch, speed=0):
        from .build import rom48
        from .sk import _rw_simulator
        Sim, rom = _rw_simulator(), bytes(rom48())
        self.patch, self.rom = patch, rom
        self.o = Sim(bytearray(ALL), {}, config={'int_active': 0})
        self.b = Sim(bytearray(ALL), {}, config={'int_active': 0})
        self.o.memory[:] = list(rom) + [0] * (3 * hwaddr.BANK_SIZE)
        self.b.memory[:] = list(rom[:PAGE] + patch.page) + [0] * (3 * hwaddr.BANK_SIZE)
        self.nx = Next(self.b, patch, rom[:PAGE], speed=speed, t_line=T_LINE, lines=LINES, fast=FAST)
        code = patch.stub_extra                 # the start-up's registers: clip window, clear colour, sprites on
        i = 0
        while i < len(code):
            if code[i:i + 2] == b'\xED\x91' and code[i + 2] in (0x15, 0x19, 0x1C, 0x4B):          # not-address: NEXTREG n,v
                self.nx.nextreg(code[i + 2], code[i + 3])
                i += 4
            else:
                i += 1
        at = patch.syms['colours'] - ORG
        self.nx.pal = {k: v for k, v in enumerate(patch.page[at:at + 512])}
        self.own = _own_places()
        self.pending, self.shown, self.composed = [], [], False
        self.kept, self.bare, self.last = None, {}, None
        self.depth, self.left = 0, 0
        self.synced, self.valid = False, None
        self.passes, self.burst = 0, _np().zeros(CELLS, int) - 99

    # -- states
    def load(self, R, ram):
        np = _np()
        o, b = self.o, self.b
        flat = list(ram)
        o.memory[BASE_AT:] = flat
        keep = [b.memory[a] for a in self.own]
        mine = nodes(b.memory)
        mine_codes = {c: b.memory[P['map'] + c] for c, _ in mine}
        old = {c: [b.memory[int(a)] for a in CELL[c]] for c in self.bare}
        b.memory[BASE_AT:] = flat
        for a, _old, new in self.patch.sites:
            b.memory[a:a + 3] = list(new)
        for a, v in zip(self.own, keep):
            b.memory[a] = v
        for c, code in nodes(o.memory):
            b.memory[P['map'] + c] = code
        for c, code in mine_codes.items():
            b.memory[P['map'] + c] = code
        for c, bits in old.items():             # a cell the original has a figure in, untouched by other code: the build's own floor
            if [o.memory[int(a)] for a in CELL[c]] == self.bare[c]:
                for a, v in zip(CELL[c], bits):
                    b.memory[int(a)] = v
        o.registers[:], b.registers[:] = R, R

    def sync(self):
        """At a new map: nobody is made, the build's list is the original's"""
        for a in self.own:
            self.b.memory[a] = self.o.memory[a]
        self.b.memory[P['map']:P['map'] + CELLS] = self.o.memory[P['map']:P['map'] + CELLS]
        self.synced = True

    def copied(self, ram, column):
        """A column of a new part of the room has been copied in the recording. An interrupt may have come in between and seen half of it:
        the build's own column is then the copy of its own cells."""
        m = self.b.memory
        for c in range(column, CELLS, 32) if column < 32 else ():
            k = m[P['map'] + c]
            if k != 0x2A:
                self.bare[c] = [ram[int(a) - BASE_AT] for a in CELL[c]]
                for y, a in enumerate(CELL[c]):
                    m[int(a)] = m[int(SHAPE[k]) + y]

    def run(self, sim, stop, sp=None, watch=None, limit=3000000, clock=False):         # not-address: instruction budget
        R, ops, mem = sim.registers, sim.opcodes, sim.memory
        sp0 = low = R[RSP]
        frame = T_LINE * LINES
        lost = (self.nx.now() - INT_LINE * T_LINE) // frame if clock else None
        for _n in range(limit):
            pc = R[RPC]
            if pc == stop and (sp is None or R[RSP] == sp):
                self.depth = max(self.depth, sp0 - low)
                return True
            if watch and pc in watch:
                watch[pc]()
            ops[mem[pc]]()
            if lost is not None and not R[RIFF] and (self.nx.now() - INT_LINE * T_LINE) // frame != lost:
                raise RuntimeError('interrupts are off when one comes')
            if lost is not None:
                lost = (self.nx.now() - INT_LINE * T_LINE) // frame
            if sp0 - 400 < R[RSP] < low:        # not-address: not the tables the game pops from
                low = R[RSP]
        return False

    def unseen(self, pc, R, ram):
        """A wipe or a cleared page where nothing is compared: the build still passes it, and forgets its figures and made cells there.
        Without this the next room is judged with what the build held rooms ago, which no build ever does: every new room of the game is
        behind one of the two."""
        self.load(R, ram)
        if not self.run(self.b, pc + EVENTS[pc][1]):
            raise RuntimeError('patched code did not come back')
        self.nx.c.clear()
        self.shown, self.pending, self.composed = [], [], False

    def whole(self, R, ram, line=INT_LINE):
        """The interrupt handler from its first instruction to its end: a pass of the game with everything that reads the made cells. The
        machines go back to where they were. -> (faults, (T of the original, T of the build) or None: another part of the room comes in)"""
        nx, b = self.nx, self.b
        keep = (b.memory[:], b.registers[:], [list(a) for a in nx.attrs], bytes(nx.pattern), dict(nx.nr), self.shown, self.pending,
                self.composed, self.bare, self.valid)
        try:
            f = self.event(HANDLER, R, ram, line)
            t = self.t
        except EOFError:
            f, t = [], None
        b.memory[:], b.registers[:], nx.attrs[:] = keep[0], keep[1], keep[2]
        nx.pattern[:], nx.slot0, nx._shown = keep[3], 0xFF, None                    # not-address: the ROM
        nx.nr, self.shown, self.pending, self.composed, self.bare, self.valid = keep[4:]
        return f, t

    def event(self, pc, R, ram, line=INT_LINE, clock=False):
        """One place from one state. -> faults"""
        np = _np()
        kind, join, free = EVENTS[pc] if pc in EVENTS else ('handler', None, ())
        f, o, b, nx = [], self.o, self.b, self.nx
        self.load(R, ram)
        sp = None
        if join is None:
            sp = R[RSP] + 2
            stop = o.memory[R[RSP]] | o.memory[R[RSP] + 1] << 8
        else:
            stop = pc + join if join < 100 else join
        nx.real, nx.t_last = float((line + (0 if clock else LINES)) * T_LINE), R[RT]
        nx.recut = kind != 'pass'
        was = nx.nr[7] & 3
        figs = []
        watch = {P['figure.latch']: lambda: figs.append(figure_at(o.memory, o.registers[10] << 8 | o.registers[11]))}
        if kind == 'handler':
            def scroll():
                raise EOFError
            watch[P['wipe.start']] = scroll
        at = self.patch.syms['v_debt']
        owed = b.memory[at] | b.memory[at + 1] << 8
        owed = 0 if owed & 0x8000 else owed     # not-address: a sign bit; what hooks before this one took too much
        t0, n0 = R[RT], nx.now()
        if not self.run(o, stop, sp, watch):
            return [('the original did not come back', kind)]
        try:
            if not self.run(b, stop, sp, clock=clock):
                return [('patched code did not come back', kind, '%04X' % b.registers[RPC])]
        except Exception as e:                  # a model failure is a failure of the case
            return [('patched code raised', kind, type(e).__name__, str(e)[:80], '%04X' % b.registers[RPC])]
        self.t = (o.registers[RT] - t0, nx.now() - n0)
        if nx.slot0 != 0xFF or nx.nr[7] & 3 != was:                                         # not-address: the ROM
            f.append(('slot 0 or the speed not given back', kind, nx.slot0, nx.nr[7] & 3))
        ro, rb = o.registers, b.registers
        d = [i for i in MAIN + KEPT + (RIFF,) if i not in free and ro[i] != rb[i]]
        if d:
            f.append(('registers differ', kind, d, [ro[i] for i in d], [rb[i] for i in d]))
        if kind == 'pass':
            if speed_ok(was) and self.t[1] < 0.85 * self.t[0] / (1 << was) - owed:
                f.append(('the original\'s time is not waited out', [round(q) for q in self.t]))
            if (ro[RR] - rb[RR]) & 127:
                f.append(('R is not the original\'s', (rb[RR] - ro[RR]) & 127, len(figs)))
            self.pending, self.composed = figs, True
        elif kind in ('show', 'first'):
            if self.composed:
                self.shown = self.pending
            self.composed, self.pending = False, []
        elif kind in ('wipe', 'clear'):
            self.shown, self.pending, self.composed = [], [], False
        if kind == 'pass':
            self.passes += 1
            code = np.array(b.memory[P['map']:P['map'] + CELLS])
            self.burst[code > 0x2A] = self.passes            # the build's own made cells: a block bursts there
        if kind in ('wipe', 'new map'):
            self.valid = np.zeros(32, bool)     # the old room still stands in these columns: no picture to compare there
        elif kind in ('column', 'plain column'):
            if R[RA] < 32:                      # 32 and over: the game's routine copies nothing
                self.valid[R[RA]] = True
        if kind == 'new map':
            self.sync()
        f += self.compare(kind, ro[RSP])
        for k in [k for k in nx.c if k.endswith('!')]:
            f.append((k[:-1], kind, nx.c.pop(k)))
        return f

    def compare(self, kind, sp):
        np = _np()
        f = []
        om, bm = (np.array(m[:], np.int32) for m in (self.o.memory, self.b.memory))
        d = om != bm
        d[:BASE_AT] = False
        d[self.own] = False
        d[sp - 100:sp] = False                  # not-address: below the game's stack nothing lives
        for a, _old, new in self.patch.sites:
            d[a:a + 3] = False
        # the map: every cell's code in the room
        for m, v in ((self.o.memory, om), (self.b.memory, bm)):
            for c, code in nodes(m):
                v[P['map'] + c] = code
        d[P['map']:P['map'] + CELLS] = om[P['map']:P['map'] + CELLS] != bm[P['map']:P['map'] + CELLS]
        d[SCR:SCR + 6144] = False               # not-address: the screen's dots: below
        if d.any():
            q = np.nonzero(d)[0]
            f.append(('memory differs', kind, len(q), ['%04X' % a for a in q[:8]]))
        a, b = om[CELL], bm[CELL]
        other = np.nonzero((a != b).any(1))[0]
        self.bare = {int(c): [int(v) for v in a[c]] for c in other}
        can = seen(self.o.memory)
        self.cells = 0
        if kind not in ('pass', 'bursts', 'plain column', 'new map', 'handler'):
            f += self.pictures(kind, a, b, can)
        return f

    def pictures(self, kind, a, b, can):
        """The sprite layer against the original's own ink and masks; the floor with those on it against the original's screen."""
        np = _np()
        f, v = [], self.v
        want = np.zeros((192, 256), np.uint16)
        shot, mix = (np.unpackbits(q.astype(np.uint8).reshape(24, 32, 8).transpose(0, 2, 1).reshape(192, 32), axis=1) for q in (a, b))
        mix, stand = mix.copy(), np.zeros((192, 256), bool)
        cut = can.repeat(8, 0).repeat(8, 1)
        owner = np.zeros((192, 256), np.uint8)     # which figure (the list's place, from 1) each dot of `want` belongs to
        for i, (x, y, p, me) in enumerate(self.shown, 1):
            n = NUMBER.get(p)
            if n is None:
                f.append(('a picture the build does not know', hex(p)))
                continue
            row = 0 if me else KINDS.index(PICS[n][1])        # record 0 is the player, whatever picture he gets
            ink, solid = dots_of(v, n)
            parts = look(ink, solid)
            if not self.patch.outline:
                parts = np.where(parts == 3, 0, parts)
            for at, box, q in (('want', want, parts), ('mix', mix, None)):
                dx, dy, s = (x - 1, y - 1, BOX) if q is not None else (x, y, SIDE)
                r0, r1, c0, c1 = max(0, -dy), min(s, 192 - dy), max(0, -dx), min(s, 256 - dx)
                if r0 >= r1 or c0 >= c1:
                    continue
                z, y_ = (slice(dy + r0, dy + r1), slice(dx + c0, dx + c1)), (slice(r0, r1), slice(c0, c1))
                if q is not None:
                    col = np.array([0] + [1 + (g[0] << 1 | g[1]) for g in (rgb9(COLOURS_OF[KINDS[row]]), rgb9(0), rgb9(0))], np.uint16)
                    box[z] = np.where((q[y_] != 0) & cut[z], col[q[y_]], box[z])
                    owner[z] = np.where((q[y_] != 0) & cut[z], i, owner[z])
                else:
                    box[z] = np.where(solid[y_] & cut[z], ink[y_], box[z])
                    stand[z] |= solid[y_] & cut[z]
        have = layer(self.nx)
        # the figures the original shows, and those whose every dot in front is on the build's sprite layer
        on = [i for i, (_x, _y, p, _me) in enumerate(self.shown, 1) if p not in NUMBER or (owner == i).any()]
        self.figures = on, [i for i in on if (owner == i).any() and (have[owner == i] == want[owner == i]).all()]
        if (have != want).any():
            y, x = (int(q[0]) for q in np.nonzero(have != want))
            f.append(('the sprite layer is not the game\'s figures', kind, int((have != want).sum()), 'first', x, y, int(have[y, x]), int(want[y, x])))
        cells = lambda q: q.reshape(24, 8, 32, 8).any((1, 3))
        self.cells = int(cells(stand).sum())
        self.dots = int((want != 0).sum())
        lit = cells((shot != mix) & (cut | (shot != mix)))
        # where a block has just burst, the last picture of the burst stands for a moment, in the original too when nobody passes
        lit &= (self.passes - self.burst > 4).reshape(24, 32)
        m = self.o.memory
        code = np.array(m[P['map']:P['map'] + CELLS])
        made = np.zeros(CELLS, bool)
        made[[c for c, _k in nodes(m)]] = True
        room = np.array([m[int(SHAPE[k]) + y] for k in code for y in range(8)]).reshape(CELLS, 8)
        old = left_over(a, b, room, made, cells(stand).ravel()).reshape(24, 32) & lit & can & self.valid
        self.left = int(old.sum()) if kind in ('show', 'first') else 0
        lit &= ~old
        if kind in ('show', 'first') and (lit & can & self.valid).any():
            f.append(('floor and figures do not make the original\'s picture', kind, int((lit & can & self.valid).sum()), [int(q[0]) for q in np.nonzero(lit & can & self.valid)]))
        self.original = int(cells(stand & (shot != np.unpackbits(b.astype(np.uint8).reshape(24, 32, 8).transpose(0, 2, 1).reshape(192, 32), axis=1))).sum())
        return f


FULL, SHORT = 6000, 150                         # frames compared from the start, and behind each new part of a room after that
EVERY = 16                                      # every so many interrupts the whole handler runs twice


class Checker:
    """The verifier over a recording."""

    def __init__(self, patch, collect=0):
        self.patch, self.collect, self.pair = patch, collect, None
        self.c, self.ex, self.states = collections.Counter(), collections.defaultdict(list), []
        self.frame, self.since, self.records, self.dead, self.column = 0, 0, {}, False, 0
        self.seen = spritecheck.Passes()

    def fail(self, k, info=()):
        self.c[k + '!'] += 1
        if len(self.ex[k]) < 4:
            self.ex[k].append((self.frame,) + tuple(info))

    def on_pc(self, pc, sim):
        np = _np()
        if self.dead:
            return
        if pc == COPIED:
            if self.pair and self.pair.synced:
                b = sim.memory.banks
                self.pair.copied(bytes(b[5]) + bytes(b[2]) + bytes(b[0]), self.column)
            return
        kind = EVENTS[pc][0] if pc in EVENTS else 'handler'
        if kind == 'new map':
            self.since = self.frame
        elif self.pair is None or not self.pair.synced or self.frame > max(FULL, self.since + SHORT):
            if self.pair:
                self.pair.synced = False
                if kind in ('wipe', 'clear'):
                    b = sim.memory.banks
                    self.pair.unseen(pc, list(sim.registers), bytes(b[5]) + bytes(b[2]) + bytes(b[0]))
            return
        c, R, b = self.c, list(sim.registers), sim.memory.banks
        ram = bytes(b[5]) + bytes(b[2]) + bytes(b[0])
        if self.pair is None:
            flat = bytes(BASE_AT) + ram
            self.patch.make(flat.__getitem__)
            self.pair = Pair(self.patch)
            self.pair.v = np.frombuffer(flat, np.uint8).copy()
        q = self.pair
        line = (int(R[RT] // T_LINE) - TOP) % LINES
        if kind == 'handler':
            c['handlers seen'] += 1
            if c['handlers seen'] % EVERY < 2:
                f, t = q.whole(R, ram, line)
                for w in f:
                    self.fail('handler: ' + w[0], w[1:])
                if t:
                    c['whole handlers'] += 1
                    c['T of the handlers'] += int(t[0])
                    c['T of the handlers, build'] += int(t[1])
            return
        if kind == 'plain column':
            at = R[RSP] - BASE_AT
            if ram[at] | ram[at + 1] << 8 == P['wipe.column'] + 3:
                return                          # part of the event before
        if kind == 'column':
            self.column = R[RA]
        c['%s events' % kind] += 1
        for w in q.event(pc, R, ram, line):
            self.fail(w[0], w[1:])
            if 'come back' in w[0] or 'raised' in w[0]:
                self.dead = True
        if self.dead:
            return
        c['T of the hooked places'] += int(q.t[0])
        c['T of the hooked places, build'] += int(q.t[1])
        if kind == 'pass':
            for k in ('T of the passes', 'T of the passes, build'):
                c[k] += int(q.t['build' in k])
            c['figures'] += len(q.pending)
            c['most figures'] = max(c['most figures'], len(q.pending))
            for _x, _y, p, me in q.pending:
                if p in NUMBER:
                    c['kind ' + ('player' if me else PICS[NUMBER[p]][1])] += 1
                    c['the player in another kind\'s picture'] += me and PICS[NUMBER[p]][1] != 'player'
        elif kind not in ('bursts', 'plain column', 'new map'):
            c['pictures compared'] += 1
            c['figure dots compared'] += q.dots
            c['visible cells checked'] += q.cells
            c['visible cells with a figure, original'] += q.original
            c['cells the original leaves stale'] += q.left
        if kind in ('show', 'first'):
            self.seen.add(self.frame, *q.figures)
        if kind == 'show':
            c['longest h_show and copy, T'] = max(c['longest h_show and copy, T'], int(q.t[1]))
        if self.collect and kind == 'pass':
            for i in range(10):                 # records that show each picture once
                iy = P['records'] + 15 * i
                rec = ram[iy - BASE_AT:iy - BASE_AT + 15]
                if rec[8] & 128:                # not-address: a flag bit
                    p = figure_at(q.o.memory, iy)[2]
                    if p in NUMBER:
                        self.records.setdefault(p, rec)
            if len(self.states) < self.collect and c['pass events'] % 31 == 1:          # a stride
                self.states.append((R, ram))


def verify(patch, rzx_path, stop=None, collect=0, progress=None, seen=None):
    """Replay the original; every hooked place runs on both machines. -> (Counter, examples, Checker); failures end in '!'."""
    from . import rzx as RZ
    chk = Checker(patch, collect)
    chk.seen = chk.seen if seen is None else seen

    def frame_end(_sim):
        chk.frame += 1
        if progress and not chk.frame % 2000:   # frames between progress lines
            progress(chk.frame, chk.c)
    n, err = RZ.trace(rzx_path, list(EVENTS) + [HANDLER, COPIED], chk.on_pc, stop=stop, on_frame_end=frame_end)
    chk.c['frames'] = n
    if err:
        chk.fail('replay stopped', (err,))
    return chk.c, dict(chk.ex), chk


def hook_times(chk):
    """T of every hooked place compared so far (original, build), for the pace of the game's loops"""
    return chk.c['T of the hooked places'], chk.c['T of the hooked places, build']


# ---- unit cases and broken builds --------------------------------------------------------------------------------------------
class Enough(Exception):
    """A broken build has been caught."""


class Bench:
    """A room of our own: a floor, blocks, and records where a case wants them."""

    def __init__(self, patch, state, records, speed=0):
        np = _np()
        self.R, ram = list(state[0]), bytearray(BASE_AT) + bytearray(state[1])
        patch.make(ram.__getitem__)
        self.patch, self.records, self.q, self.why = patch, records, Pair(patch, speed), []
        self.q.v = np.frombuffer(bytes(ram), np.uint8).copy()
        for c, code in nodes(ram):
            ram[P['map'] + c] = code
        ram[P['records']:P['records'] + 150] = bytes(150)
        for c in range(CELLS):                    # the floor as the map has it
            k = ram[P['map'] + c]
            if k != 0x2A:
                for y, a in enumerate(CELL[c]):
                    ram[int(a)] = ram[int(SHAPE[k]) + y]
        self.ram = ram[BASE_AT:]
        self.poke(ATT, bytes((0x47,)) * CELLS)    # not-address: bright white on black
        self.go('new.map')
        self.q.valid = np.ones(32, bool)

    def floor(self, codes):
        """Another room: a cell code each, the panel stays"""
        old = _room(self)
        code = bytes(k if q != 0x2A else q for k, q in zip(codes, old))
        self.poke(P['map'], code)
        for q in range(CELLS):
            if code[q] != 0x2A:
                for y, a in enumerate(CELL[q]):
                    self.ram[int(a) - BASE_AT] = self.ram[int(SHAPE[code[q]]) + y - BASE_AT]
        self.q.bare = {}
        self.go('page.clear')
        self.go('new.map')
        self.q.valid = _np().ones(32, bool)

    def poke(self, a, data):
        self.ram[a - BASE_AT:a - BASE_AT + len(data)] = bytes(data)

    def go(self, place, regs=(), line=INT_LINE, clock=False):
        R = list(self.R)
        for r, v in regs:
            R[r] = v
        R[RPC] = P[place]
        self.why += self.q.event(P[place], R, self.ram, line, clock)
        if self.why and ('come back' in self.why[-1][0] or 'raised' in self.why[-1][0]):
            raise Enough
        self.ram = bytearray(self.q.o.memory[BASE_AT:])

    def put(self, i, picture, x, y):
        """The upright pictures move up and down only, the lying ones sideways by two dots: the game has no others."""
        x, y = (x & ~7, y) if picture in UPRIGHT else (x & ~1, y & ~7)
        rec = bytearray(self.records[picture])
        cell = (x >> 3) + 2 * self.ram[P['scroll'] - BASE_AT] & 255
        rec[3], rec[4], rec[5], rec[6], rec[8] = (x & 7) << 5, cell, (y & 7) << 5, y >> 3, rec[8] | 128         # not-address: a flag bit
        self.poke(P['records'] + 15 * i, rec)

    def clear(self):
        self.poke(P['records'], bytes(150))


def unit_tests(patch, states, records, few=False):
    """-> Counter: cases, and failures by name (they end in '!'). few: stop at the first failure (a broken build)."""
    import random
    np = _np()
    c, rnd = collections.Counter(), random.Random(1987)             # not-address: a seed

    def done(name, b):
        c['cases'] += 1
        for w in b.why:
            c['%s: %s!' % (name, str(w)[:160])] += 1
        if b.why and few:
            raise Enough
        b.why = []
    pics = sorted(records)
    b = None
    try:
        b = Bench(patch, states[0], records)
        spots = [(x, y) for x in (-14, -9, -2, 0, 3, 100, 121, 239, 240, 243, 250, 254) for y in (0, 5, 60, 167)]       # not-address: dots
        n = 0
        for k, p in enumerate(pics * (1 if few else 4)):        # every picture, at every edge
            b.clear()
            for i in range(10):
                x, y = spots[(n * 7 + i * 5) % len(spots)]
                b.put(i, pics[(k + 3 * i) % len(pics)], x, y)
                n += 1
            b.go('compose.begin')
            b.go('sprite.upload')
            done('pictures and edges', b)
        b.clear()                                               # nobody left
        b.go('compose.begin')
        b.go('sprite.upload')
        done('nobody', b)
        for k in range(12 if few else 60):                      # blocks and hidden cells, colours that change under standing figures
            b.floor([rnd.choice((0, 1, 5, 11, 12, 13, 0x29)) for _ in range(CELLS)])                       # not-address: cell codes
            inks = (0x47, 0x47, 0x47, 0x0E, 0x00, 0x09, 0x12, 0x1B, 0x49, 0x52, 0x5B)               # not-address: colours of a cell
            b.poke(ATT, bytes(rnd.choice(inks) for _ in range(CELLS)))
            b.clear()
            for i in range(rnd.randrange(1, 11)):
                b.put(i, rnd.choice(pics), rnd.randrange(0, 240), rnd.randrange(0, 168))            # not-address: dots
            b.go('compose.begin')
            if k & 1:                                           # between the drawing and the copy
                b.poke(ATT, bytes(rnd.choice(inks) for _ in range(CELLS)))
            if k % 5 == 0:
                b.q.valid = np.zeros(32, bool)                  # nobody has copied the made cells to the screen here
            b.go('curtain.first' if k % 5 == 0 else 'sprite.upload')
            done('blocks and hidden cells', b)
            for place in ('level.flash', 'level.end', 'wipe.column', 'wipe.colour', 'curtain.open', 'curtain.close'):
                b.poke(ATT, bytes(rnd.choice(inks) if rnd.random() < 0.4 else v for v in b.ram[ATT - BASE_AT:ATT - BASE_AT + CELLS]))
                b.go(place, ((RA, rnd.randrange(24)), (RC, 127), (RIFF, 0)))                        # not-address: a mask of bits
                done('colours change: ' + place, b)
            if k % 4 == 3:
                b.go('page.clear' if k & 4 else 'wipe.start')
                done('no figures', b)
                b.q.valid = np.ones(32, bool)
        b.floor([0] * CELLS)
        b.poke(ATT, bytes((0x47,)) * CELLS)                       # not-address: a colour
        b.clear()
        for i in range(8):
            b.put(i, pics[(3 * i) % len(pics)], 20 + 48 * (i % 4), 32 + 64 * (i // 4))              # not-address: dots
        for k in range(8):                                      # nobody moves: no patterns to make, the time is waited out
            b.go('compose.begin')
            b.go('sprite.upload')
            done('standing figures', b)
        # interrupts on: none may fall into the short parts that shut them out
        for line in range(200, 256, 3):                         # not-address: video lines
            b.poke(ATT, bytes(rnd.choice((0x47, 0x00)) for _ in range(CELLS)))                        # not-address: colours of a cell
            b.go('wipe.colour', ((RIFF, 1), (RC, 127)), line, True)                                 # not-address: a mask of bits
            done('interrupts on, line %d' % line, b)
        lying = [p for p in pics if p not in UPRIGHT]
        b.poke(ATT, bytes((0x47,)) * CELLS)                       # not-address: a colour: the lines above left cells hidden
        for p in lying[:2 if few else len(lying)]:              # a new room behind a cleared page or a wipe: nothing is made any more
            for place in ('page.clear', 'wipe.start'):
                b.floor([0] * CELLS)
                for k in range(2):
                    b.clear()
                    b.put(0, p, 120, 80)                                                                    # not-address: dots
                    b.go('compose.begin')
                    b.go('sprite.upload')
                    b.go(place)
                    b.go('new.map')
                    b.q.valid = _np().ones(32, bool)
                done('made cells forgotten at ' + place, b)
        edge = [p for p in lying if look(*dots_of(b.q.v, NUMBER[p]))[:, 0].any()]                  # an outline left of the figure's own cells
        if not edge:
            c['no picture has an outline left of its cells!'] += 1
        for p in edge[:2 if few else len(edge)]:                # a made cell nobody stands in any more turns out to be a block
            b.floor([0] * CELLS)
            for x in (118, 120):                                                                            # not-address: dots
                b.clear()
                b.put(0, p, x, 80)                                                                          # not-address: dots
                b.go('compose.begin')
                if x == 120:                                                                                # not-address: dots
                    _made_over(b, [r * 32 + 14 for r in (10, 11, 12)], BLOCK_CODE)
                    _made_in_the_build_too(b)
                b.go('sprite.upload')
            done('a block comes back beside a figure', b)
        for p in lying[:2]:                                     # a burst's cell under a figure stays made as long as the figure stands there
            b.floor([0] * CELLS)
            b.clear()
            b.put(0, p, 120, 80)                                                                            # not-address: dots
            for k in range(3):
                b.go('compose.begin')
                if not k:
                    _made_over(b, range(CELLS), BLOCK_CODE)
                    _made_in_the_build_too(b)
                b.go('sprite.upload')
            done('a made cell under a figure', b)
        for name, got in _left_over_cases():
            c['cases'] += 1
            if not got:
                c['left-over cell judged wrongly: %s!' % name] += 1
        if few:
            return c
        for speed in (1, 2, 3):                                 # the caller's own speed comes back
            b = Bench(patch, states[0], records, speed)
            for k in range(6):
                b.clear()
                for i in range(4):
                    b.put(i, pics[(k + 5 * i) % len(pics)], 20 + 50 * i, 30 + 9 * k)
                b.go('compose.begin')
                b.go('sprite.upload')
                done('speed %d' % speed, b)
    except Enough:
        if b is not None and b.why:
            c['stopped: %s!' % str(b.why[-1])[:160]] += 1
    return c


BLOCK_CODE = 0x0C                                # not-address: a cell code that stands in front


def _made_over(b, cells, code):
    """The made cells among `cells` get this code of the room beneath."""
    m = bytearray(BASE_AT) + b.ram
    n = m[HEAD] | m[HEAD + 1] << 8
    for _ in range(m[COUNT]):
        if (m[n - 4] | m[n - 3] << 8) - P['map'] in cells:
            b.poke(n - 5, bytes((code,)))
        n = m[n] | m[n + 1] << 8


def _made_in_the_build_too(b):
    """The made cells of this state stand in the build as well, as a burst's do."""
    m = b.q.b.memory
    for a in b.q.own:
        m[a] = b.ram[a - BASE_AT]
    m[P['map']:P['map'] + CELLS] = list(b.ram[P['map'] - BASE_AT:P['map'] - BASE_AT + CELLS])


def _left_over_cases():
    """left_over judges only what it says: each of its four conditions, broken alone, leaves the cell to the floor check."""
    np = _np()
    floor, old = np.zeros((1, 8), int), np.ones((1, 8), int)
    no, yes = np.zeros(1, bool), np.ones(1, bool)
    return [('stale', bool(left_over(old, floor, floor, no, no)[0])),
            ('the build shows something else', not left_over(old, old, floor, no, no)[0]),
            ('the original is clean', not left_over(floor, floor, floor, no, no)[0]),
            ('a made cell', not left_over(old, floor, floor, yes, no)[0]),
            ('a figure stands there', not left_over(old, floor, floor, no, yes)[0])]


def _room(b):
    m = bytearray(BASE_AT) + b.ram
    code = bytearray(m[P['map']:P['map'] + CELLS])
    for q, k in nodes(m):
        code[q] = k
    return code


def negative_patches():
    """Broken builds the checks must catch."""
    y = lambda k, v: Patch(poke={k: v})

    def swap(x, z):
        np = _np()

        def f(a):
            q = np.frombuffer(a, np.uint8)
            t = np.arange(16, dtype=np.uint8)
            t[x] = z
            return (t[q >> 4] << 4 | t[q & 15]).astype(np.uint8).tobytes()
        return f
    return [('patterns go into the half on show', y('neg_half', bytes(2))),
            ('the original\'s time is not waited out', y('neg_time', b'\x21\x00\x00')),                 # not-address: LD HL,0
            ('R of a figure is not made good', y('neg_r', bytes(1))),
            ('R of the pass is not made good', y(('neg_b', 1), bytes(1))),
            ('cells made by another figure are not known', y('neg_stamp', bytes(1))),
            ('a dot to the side', y('neg_x', bytes(1))),
            ('a line too high', y(('neg_y', 1), b'\x1F')),
            ('figures in front of blocks', y('neg_block', bytes(2))),
            ('figures seen in hidden cells', y('neg_ink', b'\x18')),                                      # not-address: JR
            ('a figure that is gone stays', y('neg_hide', bytes(4))),
            ('the colours change and nobody is cut', y('neg_recut', b'\x3E\x00\x00')),                   # not-address: LD A,0
            ('the interrupt is not waited for', y('neg_guard', b'\xD6\x00\xFE\x00')),                    # not-address: SUB 0, CP 0
            ('no outlines', Patch(change=swap(3, 0))),
            ('see-through insides', Patch(change=swap(2, 0))),
            ('a block come back is not cut for', y('neg_settle', b'\xC9')),                              # not-address: RET
            ('made cells are not forgotten with the page', y('neg_off', bytes(6))),
            ('a figure does not hold a made cell', y('neg_mark', bytes(2))),
            ('the player in another colour', y(('colours', 2), rgb9(6))),
            ('the player takes the colour of another kind\'s picture', y('neg_me', bytes(2)))]                    # not-address: NOP NOP


# ---- auto ----------------------------------------------------------------------------------------------------------------------
STATE_FRAMES = 6000                             # not-address: frames: by then every picture has been on show
VIS_METHOD = 'figure cells: sprite layer against the game\'s own pictures, floor against the clean room'


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (tank, machines, boxes and shots -> sprites over the bare floor)' % GAME)
    ok, files = build(z80, out, name, say)
    say('Colours   : %s; black inside and outline' % ', '.join('%s %s' % (k, COLOUR_NAMES[v]) for k, v in COLOURS_OF.items()))
    with open(files['sprites'], 'rb') as f, open(files['no outline'], 'rb') as g:
        lined, bare = f.read(), g.read()
        same = startpics.alike(dress_figures(lined, {'*': {'outline': 0}}), bare) and not startpics.alike(lined, bare)
    ok = ok and same
    say('Outline   : taken off the finished build as paint, no assembling: %s' % ('the same pictures' if same else 'OTHER PICTURES'))
    outcomes, quick, figures = {}, getattr(a, 'quick', None), spritecheck.Passes()
    for r in list(a.rzx or []):
        c, ex, chk = verify(Patch(), r, stop=quick, collect=4, seen=figures)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        states, records = chk.states, chk.records
        if len(records) < len(PICS):
            more = verify(Patch(), r, stop=STATE_FRAMES, collect=4)[2]
            states, records = states or more.states, {**more.records, **records}
        ok = ok and not fails and c['pictures compared'] > 0
        say('Verify    : %s  %d frames; %d passes, %d pictures, %d whole handlers compared (registers, memory, R, sprite layer, floor); %d figures, '
            'most %d; %d figure dots -> %s' % (os.path.basename(str(r)), c['frames'], c['pass events'], c['pictures compared'], c['whole handlers'],
                                              c['figures'], c['most figures'], c['figure dots compared'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:300]))
        say('            drawing pass: %.4f of the original\'s time; whole handler: %.4f; longest change of the picture %d T after its hook; figures %s' % (
            c['T of the passes, build'] / max(1, c['T of the passes']), c['T of the handlers, build'] / max(1, c['T of the handlers']),
            c['longest h_show and copy, T'], ', '.join('%s %d' % (k, c['kind ' + k]) for k in KINDS)))
        vis = c['visible cells checked'], 0, c['visible cells with a figure, original']
        vc = visiblecheck.report(runchecks.RUN, VIS_METHOD, *vis)
        ok = ok and vc.get('status') != 'fail'
        say('            cells the original leaves stale (a column copied over a made cell), where the build shows the room: %d' % c['cells the original leaves stale'])
        say('Visible   : cells a figure stands in %d; with the figure in the cell\'s colour %d; original %d' % vis)
        if len(records) < len(PICS):
            say('            %d of %d pictures seen in the recording' % (len(records), len(PICS)))
        for label, p in (('outlines', Patch()), ('no outlines', Patch(outline=False))):
            u = unit_tests(p, states, records)
            uf = {k: v for k, v in u.items() if k.endswith('!')}
            ok = ok and not uf and u['cases'] > 0
            say('Unit      : %s: %d cases (pictures at every edge, blocks and hidden cells, colours that change, the interrupt\'s line, 4 speeds) -> %s' % (
                label, u['cases'], 'PASS' if not uf else 'FAIL %s' % dict(list(uf.items())[:4])))
        for n, p in negative_patches():
            k = sum(v for kk, v in unit_tests(p, states, records, few=True).items() if kk.endswith('!'))
            outcomes[n] = outcomes.get(n) or bool(k)
            say('Negative  : %s -> %s' % (n, 'caught' if k else 'MISSED'))
    if a.rzx:
        say('Sprites   : %s' % spritecheck.report(runchecks.RUN, figures))
        ok = ok and runchecks.RUN[-1]['status'] != 'fail'
        runchecks.negatives(runchecks.RUN, outcomes)
    else:
        say('Verify    : no recording: build only (a rebuild; the verify recipe replays the recording)')
    ok = ok and all(outcomes.values())
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
