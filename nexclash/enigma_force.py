"""Enigma Force (Beyond 1985, 128K) - engine 'enigma_force': people, blasts and beams in their own colours on Layer 2.
Facts and decisions: games/enigma_force.md; hooks: asm/enigma_force_hooks.asm; places: docs/sites/enigma_force.json
("register": true; no game address stands in this module).

The game makes its view in a buffer (the room, then people and shots from far to near) and copies it to the screen. The build
leaves the room in the buffer and draws the rest, in the same order, on a hidden Layer 2 picture that is shown right after the
copy. Every picture of the game's tables stands ready coloured in Next pages, one byte a dot, with a black line round it.

verify() replays the recording on the original. Every pass, copy, change of ink, clearing and random number runs twice from the
replay's state: the original's code, and the build's real code on a model of the Next (slots 0 and 1, Layer 2, its write
mapping, speeds). Registers and memory must be the original's, the buffer and the screen must hold the bare room, and Layer 2
what the game's own ink, masks and order give, worked out here without the build's tables. The replay then goes on with the
registers the build leaves, so a register the game still needs would throw it off its track.
"""
import collections
import hashlib
import json
import os

from . import enginekit, figoutline, hooklib, hwaddr, runchecks, scenerypaint, sitetable, visiblecheck

GAME = 'enigma_force'
T = sitetable.load(GAME)
S = T.site
PAGE = hwaddr.BANK_SIZE // 2
ORG = 0x2000                                    # not-address: slot 1, where the hooks' page stands
PG_HOOK, PG_L2, PG_ART = 24, 32, 38             # not-address: Next pages
TRANS, BLACK, DARK_WHITE = 0xE3, 0x00, 0xB6     # not-address: Layer 2 colours RRRGGGBB
TAIL, TAIL_ROOM = S('start.tail'), 128          # not-address: a length
BUF, LINES, WIDE, SHOWN = S('local.buffer'), 64, 32, 28
SCRATCH = BUF + 0x600                           # not-address: the buffer's last quarter: first written at the start of a room
PLOT, PEOPLE_BACK = S('local.plot.entry'), S('local.plot.list.back')
LEFT, TOP = 16, 8                               # the view's place on the screen
RECORD = 25                                     # not-address: bytes of a person's record
KINDS = ('hero_red', 'hero_cyan', 'hero_green', 'hero_yellow', 'zoff', 'enemy_white', 'enemy_yellow', 'enemy_magenta',
         'enemy_green', 'shot')
# the heroes: the game's own four colours of the view (S('local.view.inks')), brightness included; its other people have none of their own
COLOUR = dict(zip(KINDS, (0xE0, 0x16, 0x14, 0xB4, 0xE7, 0xFF, 0xFC, 0xA2, 0x1C, 0xFF)))      # not-address: Layer 2 colours
COLOUR_NAMES = dict(zip(KINDS, ('bright red', 'cyan', 'green', 'yellow', 'bright magenta', 'bright white', 'bright yellow',
                                'dark magenta', 'bright green', 'bright white')))
ENEMIES = KINDS[5:9]
TABLES = {S('local.figures.red'): (KINDS[0], 20), S('local.figures.cyan'): (KINDS[1], 20), S('local.figures.green'): (KINDS[2], 4),
          S('local.figures.yellow'): (KINDS[3], 20), S('local.figures.zoff'): (KINDS[4], 20), S('local.figures.enemies'): (None, 20),
          S('local.figures.blasts'): (KINDS[9], 11)}
SIZE = {S('local.size.wide'): (3, 32), S('local.size.slim'): (2, 32), S('local.size.small'): (2, 16)}
SIZES = list(SIZE.values())
PARTS = ('body', 'inside', 'rim', 'line')       # lit dots; the mask's black; the mask's black in the outline; the line added round it
# Every kind has four palette entries of its own; they lie on colours one step beside a colour that stays, so that a painter has
# nearly all 256. Entry 0 is transparent, BLACK_AT a black for painting.
_FREE = [i for i in range(256) if i & 0x21 == 0x21]     # not-address: the lowest bits of green and blue
ENTRY = {(k, p): _FREE[4 * i + j] for i, k in enumerate(KINDS) for j, p in enumerate(PARTS)}
BLACK_AT = _FREE[4 * len(KINDS)]
JP = 0xC3                                       # not-address: an instruction
HOOKS = (('local.interrupt.entry', 'h_first'), ('local.copy.end', 'h_show'), ('local.view.ink.begin', 'h_ink'),
         ('local.view.clear.begin', 'h_clr'), ('local.random.read', 'h_rnd'), ('local.pass.begin', 'h_pass'),
         ('local.ending.begin', 'h_end'), ('local.plot.entry', 'h_fig'), ('local.beam.down.loop', 'h_down'),
         ('local.beam.up.loop', 'h_level'))
RANDOM = range(hwaddr.BANK_SIZE * 2, hwaddr.BANK_SIZE * 3)      # the bytes the random numbers are read from
COLOURS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'profiles', GAME + '_colours.json')
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(made='every kind has its own palette entries', kinds=KINDS, body=1, inside=2, outline=3,
                          entries={k: tuple(ENTRY[k, p] for p in PARTS) for k in KINDS}),
            'note': 'Key kind:picture:line:byte (kind as in "figures"; picture 0-19 of its table; line 0-31; byte 0-2 from the left): '
                    '[its ink and mask bytes, its 8 colours RRRGGGBB; 0 = the figure\'s own colour, 256 = black]'}
scenery_map = scenerypaint.ula_map              # the room's colours are the screen's cells


def load_profile():
    return enginekit.load_profile(GAME)


def is_enigma_force(snap):
    """The unpatched game's bytes at every named site, in a SkoolKit snapshot or a z80tonex one."""
    if getattr(snap, 'machine', None) is None and hasattr(snap, 'banks'):
        from types import SimpleNamespace
        if not getattr(snap, 'is128', False):
            return False
        snap = SimpleNamespace(machine='128K', memory=bytes(hwaddr.BANK_SIZE) + bytes(snap.banks[5])
                               + bytes(snap.banks[2]) + bytes(snap.banks[0]), banks=snap.banks)
    return T.accepts(snap)


# ---- pictures ---------------------------------------------------------------------------------------------------------
def entry_of(peek, table, n):
    """A picture's (ink, mask, width in bytes, lines), or None: the table's routine draws nothing."""
    w = lambda a: peek(a) | peek(a + 1) << 8
    e = table + 6 * n
    return (w(e), w(e + 2)) + SIZE[w(e + 4)] if w(e + 4) in SIZE else None


def boxed(ink, mask):
    """The picture is its own mask: everything beside its dots goes black in a whole box."""
    return ink == mask


def parts(ink, mask, box=False):
    """Rows of 0/1 -> the figure with a margin of one dot: 0 nothing, 1 body, 2 inside, 3 rim, 4 line (index into PARTS + 1).
    The original gives (screen OR ink) AND mask: ink under the mask is lit, a mask dot 0 is black. Of that black only what the figure
    closes in and the dots right above, below, left and right of a lit one stay: an outline is one dot wide and has no corners.
    box False: a picture that is its own mask keeps only the black its dots enclose."""
    h, w = len(ink), len(ink[0])
    solid = [[1 if x and y else 2 if not y else 0 for x, y in zip(*r)] for r in zip(ink, mask)]
    if ink == mask and not box:
        todo = [(y, x) for y in range(h) for x in range(w) if solid[y][x] == 2 and (y in (0, h - 1) or x in (0, w - 1))]
        while todo:
            y, x = todo.pop()
            if 0 <= y < h and 0 <= x < w and solid[y][x] == 2:
                solid[y][x] = 0
                todo += [(y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)]
    out = [[0] * (w + 2)] + [[0] + r + [0] for r in solid] + [[0] * (w + 2)]
    near = lambda y, x: [out[b][a] for b, a in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)) if 0 <= b < h + 2 and 0 <= a < w + 2]
    if ink != mask:                                     # what the outside reaches between the outline's dots is no part of the figure
        stop = {(y, x) for y in range(h + 2) for x in range(w + 2) if out[y][x] == 1 or 1 in near(y, x)}
        todo = [(y, x) for y in range(h + 2) for x in range(w + 2) if y in (0, h + 1) or x in (0, w + 1)]
        while todo:
            y, x = todo.pop()
            if 0 <= y < h + 2 and 0 <= x < w + 2 and (y, x) not in stop:
                stop.add((y, x))
                out[y][x] = 0
                todo += [(y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)]
    line = [(y, x) for y in range(h + 2) for x in range(w + 2) if not out[y][x] and 1 in near(y, x)]
    rim = [(y, x) for y in range(h + 2) for x in range(w + 2) if out[y][x] == 2 and 0 in near(y, x)]
    for places, v in ((rim, 3), (line, 4)):
        for y, x in places:
            out[y][x] = v
    return out


def bits(peek, a, w, h):
    return [[peek(a + w * y + x) >> 7 - b & 1 for x in range(w) for b in range(8)] for y in range(h)]


def paint_entry(colour):
    """A painter's colour -> a palette entry that shows it, or the nearest one."""
    if colour > 255:                                    # not-address: black, as 0 is the figure's own colour
        return BLACK_AT
    c = colour - 2 if colour == TRANS else colour
    return c & ~0x01 if c & 0x21 == 0x21 else c         # not-address: the lowest bit of blue


def pictures(peek, box=False, cmap=None):
    """-> {(kind number, picture): (width, lines, dots as palette entries)}"""
    out, seen = {}, {}
    for table, (kind, count) in TABLES.items():
        for n in range(count):
            e = entry_of(peek, table, n)
            if e is None:
                continue
            ink, mask, w, h = e
            if e not in seen:
                seen[e] = parts(bits(peek, ink, w, h), bits(peek, mask, w, h), box)
            for k in ENEMIES if kind is None else (kind,):
                rows = [[ENTRY[k, PARTS[v - 1]] if v else 0 for v in r] for r in seen[e]]
                for y in range(h):
                    for i in range(w):
                        paint = (cmap or {}).get('%s:%d:%d:%d' % (k, n, y, i))
                        for x, c in enumerate(paint[2] if paint else ()):
                            if c and seen[e][y + 1][8 * i + x + 1]:
                                rows[y + 1][8 * i + x + 1] = paint_entry(c)
                out[KINDS.index(k), n] = (w, h, bytes(v for r in rows for v in r))
    return out


def load_colours():
    from . import coloursheet, recolour as rc
    return coloursheet.load(rc.build_colours_path(COLOURS))


# ---- the patch --------------------------------------------------------------------------------------------------------
class Patch:
    name = 'Enigma Force figures -> two Layer 2 pictures in the game\'s own drawing order (hooks in a slot-1 RAM page)'
    uses_printer_buffer = False
    keep_printer_buffer = True          # the game keeps data there
    hook_page_data = b''
    tail_addr, max_tail = TAIL, TAIL_ROOM
    altrom = (ORG, ORG)                 # Sinclair's ROM in slot 0; slot 1 is the RAM page
    ram_slot1_after_alt = True

    def __init__(self, prof=None, outline=True, box=False, white=False, cmap=None, poke=None):
        """outline False: no line added round the figures; box: the two pictures without a mask of their own keep their black box;
        white: the hero you steer is dark white; poke: {label or (label, offset): bytes} for a broken build."""
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        self.outline, self.box, self.white = outline, box, white
        self.cmap = load_colours() if cmap is None else cmap
        code = bytearray.fromhex(h['code'])
        self.clean_code = bytes(code)
        for k, v in (poke or {}).items():
            at = (y[k] if isinstance(k, str) else y[k[0]] + k[1]) - ORG
            code[at:at + len(v)] = v
        self.code = bytes(code)
        self.stub_extra = bytes.fromhex(h['setup'])
        self.setup_call = y['setup']
        self.slot1 = (PG_HOOK, y['regs'])
        self.sites = []
        for name, sym in HOOKS:
            old = T.expected(name)[:3]
            self.sites.append((S(name), old, bytes((JP,)) + y[sym].to_bytes(2, 'little')))
        self.extra_banks = {}

    def palette(self):
        pal = bytearray(range(256))
        for (k, p), i in ENTRY.items():
            pal[i] = COLOUR[k] if p == 'body' else BLACK
            if p == 'line' and not self.outline:
                pal[i] = TRANS
        pal[0], pal[BLACK_AT] = TRANS, BLACK
        return bytes(pal)

    def make(self, peek):
        """The hooks' page and the pictures' pages from the unpatched game."""
        y, page = self.syms, bytearray(PAGE)
        page[:len(self.code)] = self.code
        put = lambda sym, data, off=0: page.__setitem__(slice(y[sym] - ORG + off, y[sym] - ORG + off + len(data)), data)
        self.pics = pictures(peek, self.box, self.cmap)
        art, at, dirs = [bytearray()], {}, bytearray(80 * len(KINDS))           # not-address: 20 pictures of 4 bytes a kind
        for (k, n), (w, h, dots) in sorted(self.pics.items(), key=lambda e: (-len(e[1][2]), e[0])):
            if dots not in at:
                i = next((i for i, p in enumerate(art) if len(p) + len(dots) <= PAGE), None)
                if i is None:
                    i = len(art)
                    art.append(bytearray())
                at[dots] = (PG_ART + i, len(art[i]))
                art[i] += dots
            p, a = at[dots]
            dirs[80 * k + 4 * n:80 * k + 4 * n + 4] = bytes((p, a & 255, a >> 8, SIZES.index((w, h))))   # not-address: a table row
        self.art = [bytes(p).ljust(PAGE, b'\0') for p in art]
        put('dirs', dirs)
        put('pal', self.palette())
        put('heroes', bytes(ENTRY[k, 'body'] for k in KINDS[:4]))
        put('white', bytes((DARK_WHITE,)))
        put('v_white', bytes((int(self.white),)))
        put('beamcol', bytes((ENTRY['shot', 'body'],)), 1)
        rt = b''.join(a.to_bytes(2, 'little') + old for a, old, _n in self.sites if a in RANDOM)
        put('rtab', rt)
        if len(rt) != 8 * 5:                    # not-address: NSITE rows of 5 bytes
            raise ValueError('patched places in the random numbers\' bytes: %d, the hook knows 8' % (len(rt) // 5))
        put('tailkeep', bytes(peek(TAIL + i) for i in range(TAIL_ROOM)))
        self.page = bytes(page)
        return self

    def apply(self, snap):
        if not is_enigma_force(snap):
            raise ValueError('Not the supported Enigma Force snapshot')
        n = hwaddr.BANK_SIZE
        ram = bytearray(bytes(n) + snap.banks[5] + snap.banks[2] + snap.banks[0])
        for a, old, new in self.sites:
            if bytes(ram[a:a + 3]) != old:
                raise ValueError('unexpected code at %04X' % a)
        self.make(bytes(ram).__getitem__)
        for a, _old, new in self.sites:
            ram[a:a + 3] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = (bytes(ram[k * n:k * n + n]) for k in (1, 2, 3))
        self.extra_banks = {PG_HOOK // 2: self.page + bytes(PAGE)}
        self.extra_banks.update(self.artbanks())

    def artbanks(self):
        a = b''.join(self.art)
        n = hwaddr.BANK_SIZE
        a += bytes(-len(a) % n)
        return {PG_ART // 2 + k // n: a[k:k + n] for k in range(0, len(a), n)}


class PlainPatch:
    """The conversion alone. No 128 bytes of this game's memory below 0xC000 are proved dead, so the ones under the start-up tail wait
    in the view's buffer, which the game writes before it reads it; the first instruction leads to the code that puts them back."""
    name, stub_extra, setup_call, hook_page_data, sites = 'plain conversion', b'', None, b'', []
    uses_printer_buffer, tail_addr = False, TAIL

    def __init__(self):
        self.extra_banks = {}

    def apply(self, snap):
        if not is_enigma_force(snap):
            raise ValueError('Not the supported Enigma Force snapshot')
        w, at, pc, n = (lambda v: v.to_bytes(2, 'little')), SCRATCH, snap.pc, hwaddr.BANK_SIZE
        ram = bytearray(bytes(n) + snap.banks[5] + snap.banks[2] + snap.banks[0])
        keep = at + 64                                      # not-address: room for the code and its stack
        code = (b'\xED\x73' + w(keep - 2) + b'\x31' + w(keep - 2) + b'\xF5\xC5\xD5\xE5'                # LD (n),SP; LD SP; PUSH AF BC DE HL
                + b'\x21' + w(keep) + b'\x11' + w(TAIL) + b'\x01' + w(TAIL_ROOM) + b'\xED\xB0'            # LD HL; LD DE; LD BC; LDIR
                + b'\x21' + bytes(ram[pc:pc + 2]) + b'\x22' + w(pc)                                      # LD HL; LD (pc),HL
                + b'\x3E' + bytes(ram[pc + 2:pc + 3]) + b'\x32' + w(pc + 2)                              # LD A; LD (pc+2),A
                + b'\xE1\xD1\xC1\xF1\xED\x7B' + w(keep - 2) + b'\xC3' + w(pc))                           # POP HL DE BC AF; LD SP,(n); JP pc
        ram[at:at + len(code)] = code
        ram[keep:keep + TAIL_ROOM] = ram[TAIL:TAIL + TAIL_ROOM]
        ram[pc:pc + 3] = b'\xC3' + w(at)
        snap.banks[0] = bytes(ram[3 * n:])                  # not-address: slot 3


def build(z80, out, name, say=print):
    from . import z80tonex as zt
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(str(out), name + '.nex')
    zt.convert(str(z80), plain, None, True, quiet=True, patch=PlainPatch(), keep_printer_buffer=True)
    bad = boot_check(plain, z80, None)
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
    ok, first, files = not bad, None, {}
    for suffix, what, kw in (('', 'Sprites   ', {}), ('_nooutline', 'No outline', dict(outline=False)),
                             ('_box', 'Black box ', dict(box=True)), ('_white', 'White hero', dict(white=True))):
        p = Patch(**kw)
        f = os.path.join(str(out), name + '_sprites%s.nex' % suffix)
        zt.convert(str(z80), f, None, True, quiet=True, patch=p)
        bad = boot_check(f, z80, p)
        ok = ok and not bad
        files[suffix] = os.path.basename(f)
        first = first or p
        say('%s: %s  %s  boot %s' % (what, os.path.basename(f), md5(f), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
    toggles = dict(figoutline.toggle(files['_nooutline']))
    for menu, what, f in (('Steered hero white', 'the hero you steer is dark white instead of his own colour', files['_white']),
                          ('Black box figures', 'two pictures that have no mask of their own keep the black box the original gives them', files['_box']),
                          ('Original look', 'the view in one colour, people and room alike, as the original shows it', name + '.nex')):
        toggles[menu] = {'logic': False, 'what': what, 'default': f, 'loading': None, 'colours': {}}
    with open(os.path.join(str(out), name + '_outputs.json'), 'w') as f:
        json.dump({'default': files[''], 'plain': name + '.nex', 'toggles': toggles}, f, indent=1)
    return ok, first


def boot_check(nex, z80, patch):
    """Boot the .nex through its stub and tail, with and without NEXLOAD: paging as in the snapshot, every register and every RAM
    byte 0x4000-0xFFFF the snapshot's own (patched places included). The plain build (patch None) runs on until the game's own first
    instruction: its tail's bytes are then back, and only the buffer it borrowed differs. A sprite build keeps them in its hook page."""
    import copy
    from . import nextboot, z80tonex as zt
    bad = []
    for nexload in (False, True):
        s = zt.Z80Snapshot(str(z80))
        if patch is not None:
            copy.deepcopy(patch).apply(s)
        try:
            st = nextboot.boot(nex, s.pc, nexload=nexload, sysrom=nextboot.system_rom3()[0])
        except (ValueError, RuntimeError) as e:
            bad.append((nexload, 'boot never reached the game start', str(e)[:120]))
            continue
        R, mem = st['R'], st['mem']
        if patch is None:
            from skoolkit.simulator import Simulator
            q = Simulator([mem[a] for a in range(0x10000)], dict())             # not-address: 64K
            q.registers[:len(R)] = list(R)
            for _n in range(1000):                          # not-address: an instruction budget
                q.opcodes[q.memory[q.registers[24]]]()      # not-address: the program counter
                if q.registers[24] == s.pc:                 # not-address: the program counter
                    break
            R, mem = q.registers, q.memory
        w = lambda h, l: R[h] * 256 + R[l]
        got = {'BC': w(2, 3), 'DE': w(4, 5), 'HL': w(6, 7), 'AF': w(0, 1), 'IX': w(8, 9), 'IY': w(10, 11), "BC'": w(18, 19),
               "DE'": w(20, 21), "HL'": w(22, 23), "AF'": w(16, 17), 'SP': R[12], 'I': R[14], 'IM': R[27], 'IFF': R[26],
               '7FFD': st['p7ffd'] & 0x3F}                         # not-address: port value
        exp = {'BC': s.bc, 'DE': s.de, 'HL': s.hl, 'AF': s.a * 256 + s.f, 'IX': s.ix, 'IY': s.iy, "BC'": s.bc_, "DE'": s.de_,
               "HL'": s.hl_, "AF'": s.a_ * 256 + s.f_, 'SP': s.sp, 'I': s.i, 'IM': s.im, 'IFF': s.iff1,
               '7FFD': s.port7ffd & 0x3F}                         # not-address: port value
        bad += [(nexload, 'register at the game start', k, got[k], exp[k]) for k in exp if got[k] != exp[k]]
        ram = bytes(hwaddr.BANK_SIZE) + bytes(s.banks[5]) + bytes(s.banks[2]) + bytes(s.banks[0])
        own, room = (SCRATCH, 64 + TAIL_ROOM) if patch is None else (TAIL, TAIL_ROOM)         # not-address: the code's room
        diffs = [a for a in range(hwaddr.SCREEN, len(ram)) if mem[a] != ram[a] and not own <= a < own + room]
        if diffs:
            bad.append((nexload, 'RAM at the game start differs', len(diffs), ['%04X' % a for a in diffs[:6]]))
        if patch is not None:
            y = patch.syms
            keep = bytes(mem[y['tailkeep'] + i] for i in range(TAIL_ROOM))
            if keep != ram[TAIL:TAIL + TAIL_ROOM]:
                bad.append((nexload, 'the bytes kept for the tail are not the game\'s'))
    return bad


# ---- painting -----------------------------------------------------------------------------------------------------------
def colour_identity(peek):
    b = hashlib.md5()
    for k, v in sorted(pictures(peek, cmap={}).items()):
        b.update(repr((k, v)).encode())
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'enigma-force-bytes-1: kind:picture:line:byte', 'inputs': b.hexdigest(),
            'geometry': None}


def _built(nex):
    """A built sprite .nex -> (its banks, a Patch of the same options made again, the page's palette)."""
    from . import recolour as rc
    have = rc.banks(nex)
    if not {5, 2, 0, PG_HOOK // 2, PG_ART // 2} <= set(have):
        raise ValueError('not an Enigma Force sprite build')
    built = rc.nex_peek(nex)
    p = Patch(cmap={})
    fix = {}
    for a, old, new in p.sites:
        if bytes(built(a + k) for k in range(3)) != new:
            raise ValueError("patch site 0x%04X does not hold this build's hook" % a)
        fix.update({a + k: b for k, b in enumerate(old)})
    page, at = have[PG_HOOK // 2], p.syms['tailkeep'] - ORG
    fix.update({TAIL + k: b for k, b in enumerate(page[at:at + TAIL_ROOM])})
    return have, lambda a: fix.get(a, built(a))


# the colours a "figures" section names, 1-15: 1 = the figure's own, 2 and 3 black (inside, outline), then white, dark white, dark red, red,
# orange, yellow, green, dark green, cyan, blue, dark magenta, magenta
PAINTS = (None, BLACK, BLACK, 0xFF, DARK_WHITE, 0xA0, 0xE0, 0xF0, 0xFC, 0x1C, 0x14, 0x1F, 0x03, 0xA2, 0xE7)                # not-address: RRRGGGBB


def dress_figures(nex, rules):
    """A paint file's "figures" section on a built sprite .nex: every kind's body, inside and outline are palette entries of its own."""
    from . import figpaint, recolour as rc
    bank = bytearray(rc.banks(nex).get(PG_HOOK // 2) or b'')
    at = Patch(cmap={}).syms['pal'] - ORG
    if not bank or bank[at] != TRANS or bank[at + BLACK_AT] != BLACK:
        raise ValueError('not an Enigma Force sprite build')
    if any(':' in k for k in rules):
        raise ValueError('figures: a whole kind takes a colour here; one picture is painted byte by byte ("entries")')
    for k in KINDS:
        rule = figpaint.rule_for(rules, k)
        put = lambda part, c, k=k: bank.__setitem__(at + ENTRY[k, part], c)
        for part, places in (('body', ('body',)), ('inside', ('inside',)), ('outline', ('rim', 'line'))):
            if part in rule:
                n = rule[part]
                for q in places:
                    put(q, TRANS if not n and q == 'line' else BLACK if not n else COLOUR[k] if n == 1 else PAINTS[n - 1])
    return rc.splice(nex, {PG_HOOK // 2: bytes(bank)})[0]


def recolour(nex, cmap):
    """Built sprite .nex bytes + colour map -> (new .nex bytes, info). Only the pictures change."""
    from .recolour import splice
    have, peek = _built(nex)
    old = bytes(have[PG_ART // 2])
    for box in (False, True):
        q = Patch(cmap={}, box=box).make(peek)
        if q.artbanks()[PG_ART // 2] == old:
            break
    else:
        raise ValueError("the pictures differ from this version's (rebuild with nexclash.py auto)")
    p = Patch(cmap=cmap, box=box).make(peek)
    banks = p.artbanks()
    if set(banks) != set(q.artbanks()):
        raise ValueError('the map makes more different pictures than the build has room for')
    at = p.syms['dirs'] - ORG
    page = bytearray(have[PG_HOOK // 2])
    page[at:at + 80 * len(KINDS)] = p.page[at:at + 80 * len(KINDS)]
    banks[PG_HOOK // 2] = bytes(page)
    out, changed = splice(nex, banks)
    used = sum(1 for k in cmap if k.count(':') == 3)
    return out, {'banks changed': changed, 'map entries used': used, 'map entries ignored': len(cmap) - used}


# ---- the machines -------------------------------------------------------------------------------------------------------
RA, RF, RB, RC, RD, RE, RH, RL, RSP, RPC, RT = 0, 1, 2, 3, 4, 5, 6, 7, 12, 24, 25      # not-address: SkoolKit's register numbers
MAIN = tuple(range(8)) + tuple(range(16, 24))           # AF, BC, DE, HL and the second set
KEPT = (8, 9, 10, 11, RSP, 14)                          # IX, IY, SP, I
CMP = MAIN + KEPT                                       # EVENTS names what each place leaves alive: all, or KEPT where the game loads the rest anew
STOPAT = 0x5BFC                                         # not-address: a return address of a unit case, never run
ALL = 0x10000                                           # not-address: 64K
P = {n: S('local.' + n) for n in ('pass.begin', 'pass.loop', 'main.drawn', 'ending.begin', 'ending.drawn', 'copy.start', 'copy.flags',
                                  'view.ink.begin', 'view.ink.done', 'view.clear.begin', 'view.clear.done', 'random.read',
                                  'beam.down.loop', 'beam.up.loop', 'beam.down.end', 'beam.up.end', 'interrupt.entry',
                                  'interrupt.rest', 'var.table', 'var.picture', 'var.shift', 'var.place', 'var.steered', 'people')}


class Mem(list):
    """64K; a write below 0x4000 goes to Layer 2 while its write mapping is on."""
    nx = None

    def __setitem__(self, a, v):
        if a.__class__ is int and a < hwaddr.SCREEN and self.nx is not None and self.nx.map is not None:
            self.nx.pages[PG_L2 + 2 * self.nx.map + (a >> 13)][a & PAGE - 1] = v     # not-address: 8K pages
            return
        list.__setitem__(self, a, v)


FAST28 = 6.4                                            # 28 MHz with memory that waits: what the hooks count with (8 without: a pass is then shorter)


class Next(hooklib.NextModel):
    def __init__(self, sim, pages, **k):
        self.pages, self.slot0, self.map, self.shows = pages, 0xFF, None, False         # not-address: 0xFF: the ROM
        self.palette, self.pal_at, self.clip, self.clip_at = [0] * 256, 0, [0] * 4, 0
        hooklib.NextModel.__init__(self, sim, fast=FAST28, **k)
        sim.memory.nx = self

    def nextreg(self, reg, v):
        if reg == hwaddr.NR_MMU0 and v != self.slot0:
            m = self.sim.memory
            if self.slot0 != 0xFF:                          # not-address: a RAM page: what was written stays
                self.pages[self.slot0] = list.__getitem__(m, slice(0, PAGE))
            if v == 0xFF or v in self.pages:                # not-address: the ROM
                list.__setitem__(m, slice(0, PAGE), self.pages[v])
            else:
                self.c['an unknown page in slot 0!'] += 1
            self.slot0 = v
        elif reg == 0x40:                                   # not-address: NextReg numbers here and below
            self.pal_at = v
        elif reg == 0x41:
            self.palette[self.pal_at] = v
            self.pal_at = self.pal_at + 1 & 255
        elif reg == 0x1C:
            self.clip_at = 0
        elif reg == 0x18:
            self.clip[self.clip_at] = v
            self.clip_at = self.clip_at + 1 & 3
        hooklib.NextModel.nextreg(self, reg, v)

    def write_port(self, regs, port, value, *x):
        if port == hwaddr.PORT_LAYER2:
            self.map = value >> 6 if value & 1 else None
            self.shows = bool(value & 2)
            if value & 0x3C or value >> 6 > 1:              # not-address: bits the build never sets
                self.c['a Layer 2 mapping of another kind!'] += 1
        else:
            hooklib.NextModel.write_port(self, regs, port, value, *x)


class Machine:
    """The original (patch None) or the build from the same memory and registers."""

    def __init__(self, patch, mem, speed=0):
        from .build import rom48
        from .sk import rw_simulator
        from skoolkit.simulator import Simulator
        rom = rom48()
        self.patch = patch
        m = Mem(list(rom[:hwaddr.BANK_SIZE]) + list(mem[hwaddr.SCREEN:ALL]))
        self.sim = (Simulator if patch is None else rw_simulator())(m, dict())
        self.sim.low_writes = patch is not None
        self.mem, self.R, self.nx = self.sim.memory, self.sim.registers, None
        if patch is not None:
            pages = {PG_L2 + i: [0] * PAGE for i in range(6)}
            pages.update({PG_ART + i: list(p) for i, p in enumerate(patch.art)})
            pages[0xFF] = list(rom[:PAGE])                  # not-address: the ROM's page number
            m[ORG:ORG + PAGE] = list(patch.page)
            self.nx, self.caller = Next(self.sim, pages, speed=speed), speed
            y = patch.syms
            self.y = {k: y[k] for k in ('v_shown', 'v_gone', 'v_debt', 'v_spd', 'v_ready')}
            self.first = y['h_first']
            self.sites = [(a, new if a != P['interrupt.entry'] else bytes((JP,)) + y['h_int'].to_bytes(2, 'little'))
                          for a, _o, new in patch.sites]
            self.put_sites()
            self.buf = self.was = None
        self.bad = []

    def put_sites(self):
        for a, new in self.sites:
            self.mem[a:a + 3] = list(new)

    def load(self, mem, regs, fresh=False):
        """The original's memory and registers; the build keeps its own buffer but for what the game wrote there since."""
        m = self.mem
        m[hwaddr.SCREEN:ALL] = mem[hwaddr.SCREEN:ALL]
        t = self.R[RT]
        self.R[:] = list(regs)[:len(self.R)]
        self.R[RT] = t
        if self.patch is not None:
            self.put_sites()
            end = BUF + LINES * WIDE
            now = mem[BUF:end]
            if fresh or self.buf is None:
                self.buf = list(now)
            else:
                for i, (a, b) in enumerate(zip(self.was, now)):
                    if a != b:
                        self.buf[i] = b
            m[BUF:end] = self.buf

    def interrupt(self):
        """The game's IM 2 handler from here, to its RETI. The build must run it at the caller's speed and with the ROM in slot 0."""
        R, ops, m, nx = self.R, self.sim.opcodes, self.mem, self.nx
        sp, back = R[RSP], R[RPC]
        fast = nx is not None and nx.nr[hwaddr.NR_TURBO] & 3 == 3
        R[RSP] = sp - 2 & 0xFFFF                            # not-address: 16 bits
        m[R[RSP]], m[R[RSP] + 1] = back & 255, back >> 8
        R[RPC] = P['interrupt.entry']
        for _n in range(400000):                            # not-address: an instruction budget
            if R[RPC] == back and R[RSP] == sp:
                break
            if nx is not None and R[RPC] == P['interrupt.rest'] and (nx.nr[hwaddr.NR_TURBO] & 3 != self.caller or nx.slot0 != 0xFF):
                self.bad.append('interrupt: the handler runs at speed %d with page %d' % (nx.nr[hwaddr.NR_TURBO] & 3, nx.slot0))
            ops[m[R[RPC]]]()
        else:
            self.bad.append('interrupt: the handler does not come back')
        if nx is not None and fast != (nx.nr[hwaddr.NR_TURBO] & 3 == 3):
            self.bad.append('interrupt: the hook goes on at another speed')

    def run(self, stop, sp=None, limit=4000000, watch=None, see=None, inject=None):
        """On to stop with this stack pointer -> T at 3.5 MHz, or None. inject: an interrupt before that instruction."""
        R, ops, m, nx = self.R, self.sim.opcodes, self.mem, self.nx
        t0 = nx.now() if nx else R[RT]
        for _n in range(limit):                             # not-address: an instruction budget
            pc = R[RPC]
            if pc == stop and (sp is None or R[RSP] == sp):
                if inject and inject >= _n:                 # over before its place came: now
                    self.interrupt()
                return (nx.now() if nx else R[RT]) - t0
            if watch and pc in watch:
                see(pc, R, m)
            if _n == inject:
                self.interrupt()
            ops[m[pc]]()
        return None

    def view(self):
        """Layer 2 as the registers show it: 64 x 256 palette entries (0 = nothing), the view's columns only."""
        nx, np = self.nx, _np()
        a = np.zeros((LINES, 256), np.uint8)
        if nx.shows and not nx.nr.get(0x15, 0) & 0x1C:      # not-address: NextReg 0x15: Layer 2 on top
            pg = {}
            for y in range(nx.clip[2], nx.clip[3] + 1):
                r = (y + nx.nr[0x17]) % 192                 # not-address: the scroll register
                p = nx.pages[PG_L2 + (r >> 5)]
                a[y - TOP] = p[(r & 31) << 8:(r & 31) + 1 << 8]
        a[:, :nx.clip[0]] = 0
        a[:, nx.clip[1] + 1:] = 0
        return a


def _np():
    import numpy
    return numpy


# ---- what the original shows, from its own ink, masks and order ------------------------------------------------------------
class Truth:
    def __init__(self, patch):
        np = _np()
        self.np, self.box = np, patch.box
        self.next = np.zeros((LINES, 288), np.uint8)
        self.shown = np.zeros((LINES, 256), np.uint8)
        self.gone, self.pics, self.last, self.c = None, {}, {}, collections.Counter()
        self.bad = []

    def pic(self, m, e, kind):
        ink, mask, w, h = e
        key = e + (kind, bytes(m[ink:ink + w * h]), bytes(m[mask:mask + w * h]))
        if key not in self.pics:
            np = self.np
            f = lambda b: np.pad(np.unpackbits(np.frombuffer(b, np.uint8).reshape(h, w), axis=1).astype(bool), 1)
            i, k = f(key[5]), ~f(key[6])                        # lit under the mask; black where the mask is 0
            k[[0, -1]] = k[:, [0, -1]] = False
            near = lambda a: np.pad(a, 1)[:-2, 1:-1] | np.pad(a, 1)[2:, 1:-1] | np.pad(a, 1)[1:-1, :-2] | np.pad(a, 1)[1:-1, 2:]
            i &= ~k
            if ink == mask and not self.box:                    # black only where the dots shut it in
                out = np.zeros_like(k)
                out[[0, -1]] = out[:, [0, -1]] = True
                while True:
                    more = out | near(out) & ~i
                    if (more == out).all():
                        break
                    out = more
                k &= ~out
            elif ink != mask:                                   # black beside a lit dot, or where no way leads in from outside
                way = ~i & ~near(i)
                seen = np.zeros_like(k)
                seen[[0, -1]] = seen[:, [0, -1]] = True
                seen &= way
                for _n in range(k.size):
                    more = seen | near(seen) & way
                    if (more == seen).all():
                        break
                    seen = more
                k &= ~seen
            empty = ~(i | k)
            a = np.zeros(i.shape, np.uint8)
            for part, where in (('body', i), ('inside', k), ('rim', k & near(empty)), ('line', empty & near(i))):
                a[where] = ENTRY[kind, part]
            self.pics[key] = a
        return self.pics[key]

    def see(self, pc, R, m):
        """One step of the original, as it runs: a picture or a step of a beam."""
        if pc == PLOT:
            w = lambda a: m[a] | m[a + 1] << 8
            n, back = m[P['var.picture']], w(R[RSP])
            row = TABLES.get(w(P['var.table']))
            e = entry_of(m.__getitem__, w(P['var.table']), n & 127) if row and n & 127 < row[1] else None      # not-address: a mask
            if e is None:
                k = w(P['var.table']) + 6 * (n & 127) + 4           # not-address: the entry's routine
                self.c['pictures that draw nothing' if m[w(k)] == 0xC9 else 'drawn by the original\'s plotter'] += 1      # not-address: RET
                return
            kind = row[0]
            if kind is None:
                rec = (R[RH] << 8 | R[RL]) - RECORD
                who = m[rec] & 63 if back == PEOPLE_BACK else 7
                if who == 63:
                    kind = self.last.get(rec, 'enemy_yellow')
                elif who < 5:
                    self.bad.append('an enemy\'s picture for number %d' % who)
                    kind = 'enemy_white'
                else:
                    kind = 'enemy_white' if who < 7 else 'enemy_yellow' if who < 15 else 'enemy_green' if who & 1 else 'enemy_magenta'
                self.last[rec] = kind
            a = self.pic(m, e, kind)
            if n & 128:                                                         # not-address: a flag bit
                a = a[:, ::-1]
            o = w(P['var.place']) - BUF
            if (o & 31) + e[2] > 31:                         # not-address: the last column
                self.bad.append('a picture over the buffer\'s right edge')
            y, x = (o >> 5) - 1, (o & 31) * 8 + (m[P['var.shift']] & 7) - 1
            for i, r in enumerate(a):
                if 0 <= y + i < LINES:
                    to = self.next[y + i, LEFT + x:LEFT + x + len(r)]
                    r = r[:len(to)]
                    to[r > 0] = r[r > 0]
            self.c['shots' if kind == 'shot' else 'figures'] += 1
            self.c['a ' + kind] += 1
            self.c['a picture without a mask of its own'] += e[0] == e[1]
        else:
            o = (R[RH] << 8 | R[RL] if pc == P['beam.down.loop'] else R[RD] << 8 | R[RE]) - BUF
            self.c['steps of a beam'] += 1
            if 0 <= o < LINES * WIDE:
                for k in range(8):
                    if R[RC] >> 7 - k & 1:
                        self.next[o >> 5, LEFT + (o & 31) * 8 + k] = ENTRY['shot', 'body']

    def begin(self):
        self.next[:] = 0

    def show(self):
        self.gone = None
        self.shown = self.cut(self.next)

    def cut(self, a):
        a = a[:, :256].copy()
        a[:, :LEFT] = 0
        a[:, LEFT + 8 * SHOWN:] = 0
        return a

    def now(self):
        return self.shown * 0 if self.gone else self.shown


WATCH = {PLOT, P['beam.down.loop'], P['beam.up.loop']}
# kind: (last instruction, registers that must be the original's)
EVENTS = {P['pass.begin']: ('pass', P['main.drawn'], KEPT), P['ending.begin']: ('ending', P['ending.drawn'], KEPT),
          P['copy.start']: ('copy', P['copy.flags'], KEPT + (2, 3, 4, 5, 6, 7) + tuple(range(16, 24))),
          P['view.ink.begin']: ('ink', P['view.ink.done'], KEPT + (0, 2, 3, 4, 5, 6, 7) + tuple(range(16, 24))),
          P['view.clear.begin']: ('clear', P['view.clear.done'], KEPT + (0, 2, 3, 4, 5, 6, 7) + tuple(range(16, 24))),
          P['random.read']: ('random number', None, KEPT + MAIN)}
SLOW, FAST = 1.012, 0.985                               # a pass against the original's: bounds of its time
PAID = 806                                              # T a pass gives back for the copy and the interrupts (SLOW_PASS)
SPARE = 1000                                            # T more or less that count for nothing in a short pass

SHORT = 6000                                            # the same for a pass too short to hide a figure's work in: the next pass makes it good


class Pair:
    """The original and the build side by side, and what must be seen."""

    def __init__(self, patch, mem, speed=0):
        self.patch = patch
        self.o, self.b = Machine(None, mem), Machine(patch, mem, speed)
        self.truth, self.speed = Truth(patch), speed
        self.t = collections.defaultdict(lambda: [0, 0, 0])
        self.worst, self.lag = {}, 0
        self.setup()

    def setup(self):
        b = self.b
        b.mem[self.patch.syms['setup']:self.patch.syms['setup'] + len(self.patch.stub_extra)] = list(self.patch.stub_extra)
        keep = b.R[RSP]
        b.R[RSP] = 0xBF00                                   # not-address: any free stack of the start-up
        hold = b.nx.speed_at = b.nx.nr[7]
        b.nx.pages[PG_HOOK] = list(self.patch.page)
        self.faults = []
        # the start-up maps pages at slot 5: only its registers are looked at here, its clearing is the zeros above
        code = self.patch.stub_extra
        i = 0
        while i < len(code) - 3:
            if code[i] == 0xED and code[i + 1] == 0x91:     # not-address: NEXTREG n,n
                if code[i + 2] not in (0x07, 0x55, 0x40):   # not-address: speed, slot 5, palette index
                    b.nx.nextreg(code[i + 2], code[i + 3])
                i += 4
            else:
                i += 1
        b.nx.palette = list(self.patch.palette())
        b.nx.shows = True
        b.R[RSP] = keep
        b.nx.set_speed(hold)

    def event(self, pc, R, mem, inject=None):
        """One of EVENTS from the replay's state -> a list of faults."""
        kind, stop, regs = EVENTS[pc]
        self.o.load(mem, R)
        self.b.load(mem, R, fresh=kind in ('pass', 'ending'))
        return self.step(kind, pc, stop, regs, inject)

    def step(self, kind, pc, stop, regs=KEPT, inject=None, set_=(), poke=()):
        """The same from the state the two machines are in. set_: registers, poke: (address, value)."""
        o, b, tr = self.o, self.b, self.truth
        for q in (o, b):
            for r, v in set_:
                q.R[r] = v
            for a, v in poke:
                q.mem[a] = v
            q.R[RPC] = pc
        why, sp = [], o.R[RSP]
        if kind in ('pass', 'ending', 'begin'):
            tr.begin()
        if stop is None:
            stop = o.mem[sp + 2] | o.mem[sp + 3] << 8       # not-address: POP HL; RET
            sp += 4
        elif kind in ('plot', 'pass'):                      # their last instruction is behind a RET
            sp += 2
        ink = o.R[RE]
        to = o.run(stop, sp, watch=WATCH, see=tr.see, inject=inject and 1)
        tb = b.run(stop, sp, inject=inject)
        if to is None or tb is None:
            return ['%s: does not come to its end: %s (at %04X)' % (kind, 'the original' if to is None else 'the build', b.R[RPC])]
        if kind == 'copy':
            tr.show()
        elif kind == 'clear':
            tr.gone = 'clear'
        elif kind == 'ink':
            tr.gone = ('ink' if ink & 7 == ink >> 3 & 7 else None) if tr.gone != 'clear' else tr.gone
        why += b.bad
        b.bad = []
        why += self.compare(kind, sp, regs)
        s = self.t[kind]
        s[0] += to
        s[1] += tb
        s[2] += 1
        if kind in ('pass', 'ending') and not self.speed and not inject:
            tb += PAID if kind == 'pass' else 0
            q = tb / to
            lo, hi = self.worst.get(kind, (9, 0))
            self.worst[kind] = min(lo, q), max(hi, q)
            if tb > to * SLOW + (SHORT if to < 20000 else SPARE):                 # not-address: a short pass, T
                why.append('%s: too slow (%d T for %d)' % (kind, tb, to))
            if tb < to * FAST - SPARE - self.lag:           # a pass may make good what the ones before it lost
                why.append('%s: too fast (%d T for %d)' % (kind, tb, to))
            self.lag = max(0, self.lag + tb - to)
        elif kind == 'random number' and not self.speed:        # its hook's time: the next pass makes it good
            self.lag += tb - to
        return why

    def compare(self, kind, sp, regs):
        o, b, tr, np = self.o, self.b, self.truth, self.truth.np
        why = ['%s: a register (%d: %02X, original %02X)' % (kind, r, b.R[r], o.R[r]) for r in regs if b.R[r] != o.R[r]]
        x, y = (np.frombuffer(bytes(q.mem[hwaddr.SCREEN:ALL]), np.uint8) for q in (o, b))
        d = x != y
        base = hwaddr.SCREEN
        d[BUF - base:BUF + LINES * WIDE - base] = False
        for a, _new in b.sites:
            if kind != 'raw':
                d[a - base:a + 3 - base] = False
        d[max(sp - 80, 0) - base:sp - base] = False             # not-address: bytes below the stack
        rows = _view_rows() - base
        d[rows] = False
        if d.any():
            a = int(np.nonzero(d)[0][0])
            why.append('%s: memory differs (%d places, first %04X: %02X, original %02X)' % (kind, int(d.sum()), a + base, y[a], x[a]))
        end = BUF + LINES * WIDE
        if b.mem[BUF:end] != b.buf and not self.truth.c['drawn by the original\'s plotter']:
            why.append('%s: the buffer holds more than the room' % kind)
            b.buf = list(b.mem[BUF:end])
        b.was = list(o.mem[BUF:end])
        if kind == 'copy':
            room = np.frombuffer(bytes(b.buf), np.uint8).reshape(LINES, WIDE)[:, :SHOWN]
            if (y[rows].reshape(LINES, SHOWN) != room).any():
                why.append('copy: the screen does not hold the bare room')
            if (x[rows].reshape(LINES, SHOWN) != np.frombuffer(bytes(b.was), np.uint8).reshape(LINES, WIDE)[:, :SHOWN]).any():
                why.append('copy: the original\'s screen is not its buffer')
        if kind != 'random number':
            v = b.view()
            at = np.argwhere(v != tr.now())
            if len(at):
                y, x = at[0]
                why.append('%s: Layer 2 differs (%d dots, first line %d x %d: entry %02X for %02X)' % (
                    kind, len(at), y, x, v[y, x], tr.now()[y, x]))
        if tr.bad:
            why += tr.bad
            tr.bad = []
        if b.nx.nr[hwaddr.NR_TURBO] & 3 != self.speed:
            why.append('%s: speed not restored' % kind)
            b.nx.set_speed(self.speed)
        if b.nx.slot0 != 0xFF or b.nx.map is not None:          # not-address: the ROM
            why.append('%s: slot 0 or the Layer 2 mapping not given back' % kind)
        for k in [k for k in b.nx.c if k.endswith('!')]:
            why.append('%s: %s' % (kind, k))
            del b.nx.c[k]
        return why


_ROWS = []


def _view_rows():
    """The screen addresses of the view, line by line."""
    if not _ROWS:
        np = _np()
        _ROWS.append(np.array([hwaddr.SCREEN + ((y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2) + LEFT // 8 + x      # not-address
                               for y in range(TOP, TOP + LINES) for x in range(SHOWN)]))
    return _ROWS[0]


# ---- the recording ---------------------------------------------------------------------------------------------------------
def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """-> (Counter, examples, states of passes for the unit cases, the Pair)"""
    from .simrun import play_rzx
    c, ex, states = collections.Counter(), collections.defaultdict(list), []
    inter = {a + k for a, _o, _n in patch.sites for k in (1, 2)}

    class H:
        frame, pair, last, then = 0, None, 0, None

        def on_sim(h, sim):
            h.R, h.mem = sim.registers, sim.memory

        def flat(h):
            m = getattr(h.mem, 'memory', None)              # a 128K's memory: the four banks in place
            return [b for k in m[:4] for b in k] if m else h.mem

        def fail(h, k, info=()):
            c[k + '!'] += 1
            if len(ex[k]) < 4:
                ex[k].append((h.frame,) + tuple(info))

        def on_desync(h, *a):
            h.fail('the replay lost its track', a[:2])

        def on_frame(h, n):
            h.frame = n
            if progress and n % 1000 == 0:
                progress(n, c)

        def before(h, pc):
            if h.then and pc == h.then[0] and h.R[RSP] == h.then[1]:
                for r, v in zip(MAIN, h.then[2]):               # the replay goes on with the build's registers
                    h.R[r] = v
                h.then = None
            last, h.last = h.last, pc
            if pc in inter and not 0 < pc - last < 3 and last not in inter and h.mem[last] != 0xED:         # not-address: RETI
                h.fail('jump into a patched instruction', (hex(last), hex(pc)))
            if pc not in EVENTS:
                return
            mem = h.flat()
            if h.pair is None:
                patch.make(mem.__getitem__)
                h.pair = Pair(patch, mem)
            kind = EVENTS[pc][0]
            c['%s events' % kind] += 1
            if kind == 'pass' and collect and len(states) < collect and c['pass events'] % 97 == 1:       # not-address: a stride
                states.append((list(h.R), bytes(mem[hwaddr.SCREEN:])))
            for w in h.pair.event(pc, h.R, mem):
                h.fail(w.split(' (')[0].split(':')[0] + ':' + w.split(':')[1][:40], (w,))
            if kind in ('pass', 'ending'):
                h.then = (EVENTS[pc][1], h.R[RSP] + 2 * (kind == 'pass'), [h.pair.b.R[r] for r in MAIN])
            if kind == 'copy':
                k = h.pair.truth.now() > 0
                c['figure dots compared'] += int(k.sum())
                c['visible colour cells checked'] += int(k.reshape(LINES // 8, 8, 32, 8).any(axis=(1, 3)).sum())

    h = H()
    c['frames'] = play_rzx(rzx_path, h, stop=stop)
    if h.pair:
        c.update(h.pair.truth.c)
        c['picture forms seen'] = len(h.pair.truth.pics)
    return c, dict(ex), states, h.pair


# ---- unit cases --------------------------------------------------------------------------------------------------------------
class Bench:
    """Cases from a state of the recording, piece by piece."""

    def __init__(self, patch, state, speed=0):
        self.regs, ram = state
        self.mem = [0] * hwaddr.SCREEN + list(ram)
        patch.make(self.mem.__getitem__)
        self.patch, self.pair = patch, Pair(patch, self.mem, speed)
        self.why = []
        self.pair.o.load(self.mem, self.regs)
        self.pair.b.load(self.mem, self.regs, fresh=True)

    def step(self, *a, **k):
        for q in (self.pair.o, self.pair.b):                # every piece from the state's own registers
            t = q.R[RT]
            q.R[:] = list(self.regs)[:len(q.R)]
            q.R[RT] = t
        self.why += self.pair.step(*a, **k)

    def begin(self):
        self.step('begin', P['pass.begin'], P['pass.loop'])

    def plot(self, table, n, place, shift, who=9, record=0, inject=None):
        """The plotter as the list of people calls it."""
        rec, sp = P['people'] + RECORD * record, self.regs[RSP] - 2
        hl = rec + RECORD
        w = lambda a, v: [(a, v & 255), (a + 1, v >> 8)]
        self.step('plot', PLOT, PEOPLE_BACK, set_=[(RSP, sp), (RH, hl >> 8), (RL, hl & 255)],
                  inject=inject, poke=w(sp, PEOPLE_BACK) + w(P['var.table'], table) + w(P['var.place'], BUF + place)
                  + [(P['var.picture'], n), (P['var.shift'], shift), (rec, who)])
        for q in (self.pair.o, self.pair.b):
            q.R[RSP] = self.regs[RSP]

    def beam(self, down, place, dots, count, inject=None):
        a = BUF + place
        if down:
            self.step('beam', P['beam.down.loop'], P['beam.down.end'], KEPT + (2, 3, 4, 5, 6, 7),
                      inject, [(RH, a >> 8), (RL, a & 255), (RB, count), (RC, dots), (RD, 0), (RE, WIDE)])
        else:
            self.step('beam', P['beam.up.loop'], P['beam.up.end'], KEPT + (2, 3, 4, 5),
                      inject, [(RD, a >> 8), (RE, a & 255), (RB, count), (RC, dots)])

    def copy(self):
        self.step('copy', *(lambda e: (P['copy.start'], e[1], e[2]))(EVENTS[P['copy.start']]))

    def ink(self, colour):
        e = EVENTS[P['view.ink.begin']]
        self.step('ink', P['view.ink.begin'], e[1], e[2], set_=[(RE, colour), (RC, 8)])

    def clear(self):
        e = EVENTS[P['view.clear.begin']]
        self.step('clear', P['view.clear.begin'], e[1], e[2])

    def random(self, at):
        sp = self.regs[RSP] - 8                             # not-address: room for what the instructions take off the stack
        for q in (self.pair.o, self.pair.b):
            q.mem[sp:sp + 8] = [1, 2, STOPAT & 255, STOPAT >> 8, 0, 0, 0, 0]                # not-address: the same for both
        self.step('random number', P['random.read'], None, KEPT + MAIN, set_=[(RSP, sp), (RH, at >> 8), (RL, at & 255)])


def attribute_colour(a):
    """A screen attribute's ink as a Layer 2 colour: level 7 of 7 when bright, else 5 (blue: 3 or 2 of 3)."""
    r, g, b = a >> 1 & 1, a >> 2 & 1, a & 1
    return r * 0xE0 + g * 0x1C + b * 3 if a & 0x40 else r * 0xA0 + g * 0x14 + b * 2     # not-address: colours


class Enough(Exception):
    """A broken build has been caught."""


def unit_tests(patch, states, few=False):
    """-> Counter: cases by name, and '... FAIL!' with '  why' lines. few: stop at the first failure (a negative control)."""
    c = collections.Counter()

    def done(name, bench):
        for k, v in bench.pair.truth.c.items():
            c['  ' + k] += v
        if bench.why:
            c[name + ' FAIL!'] += 1
            c['  %s: %s' % (name, bench.why[0])] += 1
            bench.why = []
            if few:
                raise Enough
        else:
            c[name] += 1
    try:
        _cases(patch, states, few, done)
    except Enough:
        pass
    return c


def _cases(patch, states, few, done):
    import random
    rnd = random.Random(1985)                               # not-address: a seed
    # whole passes with an interrupt at any place of the hooks; the handler's own work must come out the same
    for st in states[:2 if few else 6]:
        b = Bench(patch, st)
        for _k in range(6 if few else 30):
            b.why += b.pair.event(P['pass.begin'], st[0], b.mem, inject=rnd.randrange(2, 9000))      # not-address: an instruction
            done('pass with an interrupt', b)
    st = states[len(states) // 2]
    b = Bench(patch, st)
    b.begin()
    b.plot(S('local.figures.red'), 12, 6 * WIDE + 8, 3)
    b.copy()
    inks = S('local.view.inks')                             # the colour the game gives the view for each hero
    if [b.pair.b.nx.palette[ENTRY[k, 'body']] for k in KINDS[:4]] != [attribute_colour(b.pair.o.mem[inks + i]) for i in range(4)]:
        b.why.append('a hero has another colour than the game gives him')
    done('colours of the heroes', b)
    for colour in (0x47, 0x09, 0x47, 0x09):                 # not-address: attributes
        b.ink(colour)
        done('ink of the view', b)
    b.clear()
    b.ink(0x47)                                             # not-address: an attribute
    done('view cleared', b)
    b.copy()
    done('back with the next copy', b)
    b.begin()
    b.copy()
    done('an empty picture', b)
    for a, _old, _new in patch.sites:
        if a in RANDOM:
            for k in range(-2, 5):
                b.random(a + k)
                done('random number', b)
    # a dying enemy keeps the colour he had
    for who in (5, 8, 16, 17):
        b.begin()
        for r in range(6):
            b.plot(S('local.figures.enemies'), 4, 4 * r + 8 * WIDE, 0, who + 2 * r if who > 14 else who, r)     # not-address: numbers
        for r in range(6):
            b.plot(S('local.figures.enemies'), 5, 4 * r + 8 * WIDE, 1, 63, r)
        b.copy()
        done('dying enemies', b)
    # the first interrupt puts the bytes under the start-up tail back
    m = b.pair.b
    keep = m.mem[TAIL:TAIL + TAIL_ROOM]
    m.mem[TAIL:TAIL + TAIL_ROOM] = [0] * TAIL_ROOM
    m.R[RPC], m.R[RSP] = m.first, st[0][RSP] - 2
    m.mem[m.R[RSP]:m.R[RSP] + 2] = [STOPAT & 255, STOPAT >> 8]
    if m.run(STOPAT) is None or m.mem[TAIL:TAIL + TAIL_ROOM] != keep:
        b.why.append('first interrupt: the bytes under the tail are not back')
    if m.mem[P['interrupt.entry']:P['interrupt.entry'] + 3] != [JP, patch.syms['h_int'] & 255, patch.syms['h_int'] >> 8]:
        b.why.append('first interrupt: its hook does not take itself out')
    done('first interrupt', b)
    # beams: every start column and dot pair, over the edges, lengths up to the game's limits
    b = Bench(patch, st)
    for k in range(4 if few else 28):
        b.begin()
        both = (0xC0, 0x30, 0x0C, 0x03)                     # not-address: pairs of dots; else the game's single ones
        for i in range(4):
            b.beam(True, k + WIDE * (3 + 9 * i), both[i] & (0xFF if k & 1 else 0x55), (31, 1, 17, 28)[(i + k) % 4])          # not-address
            b.beam(False, k + WIDE * (2 + 9 * i + k % 8), both[i] & (0xFF if k & 1 else 0xAA), (126, 2, 40, 77)[(i + k) % 4])       # not-address
        b.copy()
        done('beams', b)
    for k in range(6 if few else 80):
        b.begin()
        b.beam(True, 9 + WIDE * 20, 0x0C, 28, rnd.randrange(2, 900))              # not-address: instructions
        b.beam(False, 3 + WIDE * 30, 0x0C, 90, rnd.randrange(2, 1200))            # not-address: instructions
        b.plot(S('local.figures.red'), k % 19, 11 + 15 * WIDE, k & 7, inject=rnd.randrange(2, 9000))            # not-address: instructions
        b.copy()
        done('beam and figure with an interrupt', b)
    if few:
        return
    # every picture both ways, at every shift
    n = 0
    for (kind, pic) in sorted(patch.pics):
        table = next(t for t, v in TABLES.items() if v[0] == (None if KINDS[kind] in ENEMIES else KINDS[kind]))
        who = {5: 5, 6: 9, 7: 16, 8: 17}.get(kind, kind)                          # not-address: numbers of people
        for flip in (0, 128):                               # not-address: a flag bit
            b.begin()
            for i in range(4):
                b.plot(table, pic | flip, 7 * i + WIDE * (i * 7 + n % 8), (n + 2 * i) % 8, who)       # not-address: places
            b.copy()
            n += 1
            done('picture', b)
    # the edges of the view
    for col in (0, 23, 24, 25, 26, 27, 28):
        for shift in range(8):
            b.begin()
            for i, (t, pic, h) in enumerate(((S('local.figures.red'), 12, 32), (S('local.figures.red'), 13 | 128, 32),        # not-address
                                             (S('local.figures.blasts'), 1, 16))):
                b.plot(t, pic, col + WIDE * (0, LINES - h, (1 + 5 * shift) % (LINES - h))[(i + shift) % 3], shift)
            b.copy()
            done('edge of the view', b)
    # speeds: the caller's own is given back, and a pass takes the original's time at it
    for speed in (1, 2, 3):
        b = Bench(patch, st, speed)
        for s in states:
            b.why += b.pair.event(P['pass.begin'], s[0], [0] * hwaddr.SCREEN + list(s[1]))
            done('speed %d' % speed, b)
        to, tb, _n = b.pair.t['pass']
        # at 14 MHz the hooks are only 1.6 times as fast as the game: there some passes take longer
        if speed < 3 and not 0.93 < tb / to * (1 << speed) < (1.25, 1.25, 1.5)[speed]:                 # not-address: bounds
            b.why.append('speed %d: %.3f of the original\'s time' % (speed, to / tb / (1 << speed)))
            done('speed %d' % speed, b)
    # a table the build does not know: the original's plotter draws into the buffer
    b = Bench(patch, st)
    t = S('local.figures.red')
    b.pair.truth.c['drawn by the original\'s plotter'] += 1
    b.begin()
    b.plot(t + 6, 3, 5 + 9 * WIDE, 2)
    x, y = (bytes(q.mem[BUF:BUF + LINES * WIDE]) for q in (b.pair.o, b.pair.b))
    if x != y:
        b.why.append('unknown table: the buffer differs from the original\'s')
    done('unknown table', b)
    b.begin()
    b.beam(True, 5 + 9 * WIDE, 0x18, 20)                    # not-address: dots of no beam
    b.beam(True, 5 + 9 * WIDE, 0x80, 20)                    # not-address: as above
    b.beam(False, 5 + 9 * WIDE, 0x04, 20)                   # not-address: as above
    b.beam(False, 5 + 9 * WIDE, 0x81, 50)                   # not-address: dots of no beam
    x, y = (bytes(q.mem[BUF:BUF + LINES * WIDE]) for q in (b.pair.o, b.pair.b))
    if x != y:
        b.why.append('unknown beam: the buffer differs from the original\'s')
    done('unknown beam', b)
    # the option: the steered hero dark white, by the palette alone
    q = Patch(white=True, cmap={})
    for hero in (0, 1, 2, 3, 255):                          # not-address: 255: nobody
        b = Bench(q, st)
        b.begin()
        for x in (b.pair.o, b.pair.b):
            x.mem[P['var.steered']] = hero
        b.copy()
        got = [b.pair.b.nx.palette[ENTRY[k, 'body']] for k in KINDS]
        want = [DARK_WHITE if i == hero else COLOUR[k] for i, k in enumerate(KINDS)]
        if got != want:
            b.why.append('steered hero: colours %s, wanted %s' % (got, want))
        done('steered hero white', b)
    q = Patch(box=True, cmap={})
    b = Bench(q, st)
    b.begin()
    for i, t in enumerate((S('local.figures.zoff'), S('local.figures.enemies'))):
        b.plot(t, 19, 3 + 10 * i + 5 * WIDE, 3)             # not-address: the picture that is its own mask
    b.copy()
    done('black box', b)


def negative_patches():
    """Broken builds the checks must catch."""
    nop = lambda n: bytes(n)
    y = lambda k, v: Patch(cmap={}, poke={k: v})

    class Wrong(Patch):
        """Another art than the figures' own."""

        def __init__(self, change):
            Patch.__init__(self, cmap={})
            self.change = change

        def make(self, peek):
            Patch.make(self, peek)
            self.art = [bytes(self.change.get(v, v) for v in p) for p in self.art]
            return self

    class Corner(Patch):
        """One black dot of the game's mask left that touches the figure only corner to corner."""

        def make(self, peek):
            Patch.make(self, peek)
            ink, mask, w, h = entry_of(peek, S('local.figures.red'), 12)        # not-address: a picture's number
            lit, black = bits(peek, ink, w, h), bits(peek, mask, w, h)
            on = lambda y, x: 0 <= y < h and 0 <= x < 8 * w and lit[y][x] and black[y][x]
            dots = self.pics[0, 12][2]
            at = next((y + 1) * (8 * w + 2) + x + 1 for y in range(h) for x in range(8 * w)
                      if not black[y][x] and not dots[(y + 1) * (8 * w + 2) + x + 1]
                      and any(on(y + j, x + i) for j in (-1, 1) for i in (-1, 1)))
            d = self.syms['dirs'] - ORG + 4 * 12                                # not-address: its row of the table
            page, a = self.page[d] - PG_ART, self.page[d + 1] + 256 * self.page[d + 2] + at
            self.art[page] = self.art[page][:a] + bytes((ENTRY['hero_red', 'rim'],)) + self.art[page][a + 1:]
            return self
    red, cyan = ENTRY['hero_red', 'body'], ENTRY['hero_cyan', 'body']

    class Bright(Patch):
        def palette(self):
            pal = bytearray(Patch.palette(self))
            pal[cyan] = 0x1F                                # not-address: bright cyan
            return bytes(pal)
    return [('an interrupt in a hook runs the game at 28 MHz', y('h_int.neg_int', nop(3))),
            ('the figures do not come back with a copy', y('h_show.neg_gone', nop(2))),
            ('the pictures never change places', y('change.neg_flip', nop(3))),
            ('figures stay where ink = paper', y('h_ink.neg_ink', b'\x3E\x00')),                        # not-address: LD A,0
            ('random numbers see the hooks', y('h_rnd.neg_rnd', nop(1))),
            ('the original\'s time is not waited out', y('wait.neg_wait', b'\xC9')),                     # not-address: RET
            ('the plotter\'s place does not move on', y('f_fig.neg_place', b'\x7C')),                    # not-address: LD A,H
            ('the hidden picture is not emptied', y('f_fig.neg_span', nop(1))),
            ('a dying enemy changes colour', y('enemy.neg_die', b'\xAF')),                               # not-address: XOR A
            ('half the dots of a beam', y('beampos.neg_beam', b'\x3E\x00')),
            ('the speed is not given back', y('b_out.neg_speed', nop(3))),
            ('the bytes under the tail are lost', _no_tail()),
            ('no line round the figures', Wrong({ENTRY[k, 'line']: 0 for k in KINDS})),
            ('one corner dot of the mask left', Corner(cmap={})),
            ('a hero brighter than the game has him', Bright(cmap={})),
            ('two heroes in each other\'s colours', Wrong({red: cyan, cyan: red}))]


def _no_tail():
    p = Patch(cmap={})
    make = p.make

    def without(peek):
        make(peek)
        a = p.syms['tailkeep'] - ORG
        p.page = p.page[:a] + bytes(TAIL_ROOM) + p.page[a + TAIL_ROOM:]
        return p
    p.make = without
    return p


# ---- auto ---------------------------------------------------------------------------------------------------------------
NEG_FRAMES = 2300                               # not-address: frames of a negative control's replay: the first passes
STATE_FRAMES = 12000                            # not-address: a short run takes its states from here
VIS_METHOD = 'the original\'s order, ink and masks'
VIS_ZERO = 'every dot of every shown picture is compared with its figure\'s own colour'


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (figures on two Layer 2 pictures, in the game\'s own drawing order)' % GAME)
    ok, patch = build(z80, out, name, say)
    say('Colours   : %s; black inside and line' % ', '.join('%s %s' % (k.replace('_', ' '), COLOUR_NAMES[k]) for k in KINDS))
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        patch = Patch(cmap={})                              # the figures' own colours: what the original's pictures give
        c, ex, states, pair = verify(patch, r, stop=quick, collect=8)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if len(states) < 8:                                 # not-address: a short run: its unit cases need passes of the game
            states = verify(Patch(cmap={}), r, stop=STATE_FRAMES, collect=8)[2]
        if not quick and not c['figure dots compared']:
            fails['no figure compared: nothing verified'] = 1
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
        caught = {}
        for nm, q in negative_patches():
            caught[nm] = any(k.endswith('FAIL!') for k in unit_tests(q, states, few=True))
            if not caught[nm]:
                caught[nm] = any(k.endswith('!') for k in verify(q, r, stop=NEG_FRAMES)[0])
        runchecks.negatives(runchecks.RUN, caught)
        missed = [nm for nm, hit in caught.items() if not hit]
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Unit      : %s; negative controls: %d of %d caught' % (
            ', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if not k.startswith('  ')), len(caught) - len(missed), len(caught)))
        for k in sorted(u):
            if k.startswith('  ') and ':' in k:
                say('           %s' % k[:240])
        cells = c['visible colour cells checked'] or (quick and u['picture'])
        vc = visiblecheck.report(runchecks.RUN, VIS_METHOD, cells, 0, 0, VIS_ZERO)
        if vc.get('status') == 'fail':
            fails['visible colour cells: %s' % vc.get('why')] = 1
        say('Visible   : method %s; cells checked %d; still a figure colour 0; original 0 (%s)' % (VIS_METHOD, cells, VIS_ZERO))
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d passes, %d copies, %d figures, %d shots, %d figure dots -> %s' % (
            os.path.basename(str(r)), c['frames'], c['pass events'], c['copy events'], c['figures'], c['shots'],
            c['figure dots compared'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        if pair:
            for k, (o, b, n) in sorted(pair.t.items()):
                w = pair.worst.get(k)
                say('            time of a %s: %.4f of the original (%d of them%s)' % (
                    k, o / b if b else 0, n, '; single ones %.4f to %.4f' % (1 / w[1], 1 / w[0]) if w else ''))
        for k in sorted(c):
            if not k.endswith('!') and k not in ('frames', 'pass events', 'copy events', 'figures', 'shots', 'figure dots compared'):
                say('            %s: %d' % (k, c[k]))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:300]))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
