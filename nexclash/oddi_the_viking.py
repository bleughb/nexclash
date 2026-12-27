"""Oddi the Viking (Digital Brains 2010, 128K): the viking, the skeletons and the smoke as hardware sprites over the game's own
clean rooms. Design: games/oddi_the_viking.md. The hooks: asm/oddi_the_viking_hooks.asm (a second box, composed beside the game's)."""
import collections
import hashlib
import json
import os

from . import enginekit, hooklib, hwaddr, runchecks, scenerypaint, sitetable, tailplace, visiblecheck

GAME = 'oddi_the_viking'
T = sitetable.load(GAME)
S = T.site

ROM_ORG = 0x2100                # not-address: the stubs' place in alt ROM image 1 and in the hooks' page
ALT_PAGE = 24                   # not-address: Next page of alt ROM image 1
HOOK_PAGE, POOL_PAGE = 26, 27   # not-address: the hooks' page and the tiles' page (the asm's PG_HOOK, PG_POOL)
PAGE = 0x2000                   # not-address: a Next memory page
BASE_AT = 0x4000                # not-address: where the 48K of game memory begins
TAIL = 0x7D88                   # not-address: 88 bytes, free over the whole recording and in forced play (notes: Memory scan)
TAIL_ROOM = 88
KINDS = ('viking', 'skeleton', 'smoke')
ROLE_ENTRIES = {k: (1 + 3 * i, 2 + 3 * i, 3 + 3 * i) for i, k in enumerate(KINDS)}          # body, inside, outline
COLOURS_OF = {'viking': 0xB6, 'skeleton': 0xFC, 'smoke': 0xFF}      # not-address: RRRGGGBB: dark white, bright yellow, bright white
NTILE = 64
ROWS, WIDE = 48, 4              # the box: lines, bytes
BOX, BOX_LEN = S('local.var.box'), ROWS * WIDE
HOOKS = (('local.clean.fetch', 'e_fetch', 3, 0xCD), ('local.figure.blit', 'e_fig', 3, 0xC3), ('local.piece.blit', 'e_piece', 3, 0xC3),
         ('local.show', 'e_box', 3, 0xCD), ('local.room.copy', 'e_room', 3, 0xC3), ('local.dissolve.step', 'e_diss', 4, 0xC3),
         ('local.pause.keep', 'e_pause', 3, 0xCD), ('local.pause.back', 'e_back', 3, 0xCD))      # not-address: CALL and JP


def load_profile():
    return enginekit.load_profile(GAME)


def is_oddi_the_viking(snap):
    """The unpatched game's bytes at every named site, in a SkoolKit snapshot or a z80tonex one."""
    if getattr(snap, 'machine', None) is None and hasattr(snap, 'banks'):
        from types import SimpleNamespace
        if not getattr(snap, 'is128', False):
            return False
        snap = SimpleNamespace(machine='128K', memory=bytes(hwaddr.BANK_SIZE) + bytes(snap.banks[5])
                               + bytes(snap.banks[2]) + bytes(snap.banks[0]), banks=snap.banks)
    return T.accepts(snap)


def colour_tables(rows):
    """rows = 3 x (body, inside, outline) palette entries, 0 = not drawn. -> (256 bytes, 3 x 512 bytes): the asm's PAIRS and TAB."""
    entry = lambda k, p: 0 if not (k and p) else rows[k - 1][(1, 2, 3).index(p)]
    pairs = bytearray(256)
    for v in range(256):
        dot = lambda s: (v >> 7 - s & 1 | (v >> 5 - s & 1) << 1, v >> 3 - s & 1 | (v >> 1 - s & 1) << 1)      # part, kind
        a, b = dot(0), dot(1)
        pairs[v] = entry(a[1], a[0]) << 4 | entry(b[1], b[0])
    tab = bytearray(3 * 512)
    for k in (1, 2, 3):
        for v in range(256):
            e = [entry(k, v >> 7 - x & 1 | (v >> 3 - x & 1) << 1) for x in range(4)]
            tab[512 * (k - 1) + v] = e[0] << 4 | e[1]
            tab[512 * (k - 1) + 256 + v] = e[2] << 4 | e[3]
    return bytes(pairs), bytes(tab)


def palette():
    """16 RRRGGGBB bytes: a kind's body in its colour, inside and outline black; the six behind them are free for painting."""
    out = bytearray(16)
    for k, (body, _, _) in ROLE_ENTRIES.items():
        out[body] = COLOURS_OF[k]
    out[10:16] = bytes((0xE0, 0x1C, 0x03, 0x1F, 0xE3, 0x92))           # not-address: red, green, blue, cyan, magenta, grey
    return bytes(out)


class Patch:
    name = 'Oddi the Viking figures -> hardware sprites from a second box (alt ROM stubs, one RAM page)'
    uses_printer_buffer = False
    keep_printer_buffer = True
    hook_page_data = b''
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin, outside game memory
    tail_addr = TAIL

    def __init__(self, prof=None, outline=True, poke=None, rows=None):
        """poke: {label or (label, offset): bytes} for a broken build; rows: other palette entries a kind (the same)."""
        from .build import rom48
        self.prof = prof or load_profile()
        self.outline = outline
        h = self.prof['hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        code = bytearray.fromhex(h['code'])
        for k, v in (poke or {}).items():
            at = y[k] if isinstance(k, str) else y[k[0]] + k[1]
            code[at - ROM_ORG:at - ROM_ORG + len(v)] = v
        self.code = bytes(code)
        self.rom_code = self.code[:len(bytes.fromhex(h['stub']))]
        self.regblock = ROM_ORG + len(self.rom_code)
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        page = bytearray(rom48()[PAGE:hwaddr.BANK_SIZE])
        page[ROM_ORG - PAGE:ROM_ORG - PAGE + len(self.rom_code)] = self.rom_code
        self.page = bytes(page)
        setup = bytearray.fromhex(h['setup'])
        setup[y['pal'] - y['setup']:y['pal'] - y['setup'] + 16] = palette()
        self.stub_extra = bytes(setup)
        hook = bytearray(PAGE)
        hook[ROM_ORG - PAGE:ROM_ORG - PAGE + len(self.code)] = self.code
        self.rows = rows or [e if outline else e[:2] + (0,) for e in ROLE_ENTRIES.values()]
        pairs, tab = colour_tables(self.rows)
        for at, data in ((y['PAIRS'], pairs), (y['TAB'], tab), (y['MAP'], b'\xff' * 192), (y['FREE'], bytes(range(NTILE)))):
            hook[at - PAGE:at - PAGE + len(data)] = data
        self.hook0 = bytes(hook)
        self.sites = []
        for name, sym, n, op in HOOKS:
            self.sites.append((S(name), T.expected(name)[:n], (bytes((op,)) + y[sym].to_bytes(2, 'little')).ljust(n, b'\0')))
        self.extra_banks = {}

    def apply(self, snap):
        if not is_oddi_the_viking(snap):
            raise ValueError('Not the supported Oddi the Viking snapshot')
        n = hwaddr.BANK_SIZE
        ram = bytearray(snap.banks[5] + snap.banks[2])
        for a, old, new in self.sites:
            if bytes(ram[a - n:a - n + len(old)]) != old:
                raise ValueError('unexpected code at %04X' % a)
            ram[a - n:a - n + len(new)] = new
        snap.banks[5], snap.banks[2] = bytes(ram[:n]), bytes(ram[n:])
        half = bytes(PAGE)
        self.extra_banks = {ALT_PAGE // 2: self.page + half, HOOK_PAGE // 2: self.hook0 + half}


class PlainPatch(tailplace.PlainAltrom):
    """The conversion alone, its start-up tail at the same place as the sprite build's: the usual place lies in the clean room."""
    tail_addr = TAIL

    def __init__(self):
        tailplace.PlainAltrom.__init__(self, keep_printer_buffer=True)


def build(z80, out, name, say=print):
    """Plain, sprite and outline-off builds, each boot-checked. -> (ok, {key: path})."""
    from . import z80tonex as zt
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    ok, files = True, {}
    for key, suffix, p in (('plain', '', PlainPatch()), ('sprites', '_sprites', Patch()), ('nooutline', '_nooutline', Patch(outline=False))):
        files[key] = os.path.join(out, name + suffix + '.nex')
        zt.convert(z80, files[key], None, True, quiet=True, patch=p, keep_printer_buffer=True)
        bad = boot_check(files[key], z80, p)
        ok = ok and not bad
        say('%-10s: %s  %s  boot %s' % (key.capitalize(), os.path.basename(files[key]), md5(files[key]), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    return ok, files


def boot_check(nex, z80, patch):
    """Boot the .nex through its stub and tail, with and without NEXLOAD: paging as in the snapshot, every register and every RAM
    byte 0x4000-0xFFFF the snapshot's own (patched sites included) but for the tail's room."""
    import copy
    from . import nextboot, z80tonex as zt
    bad = []
    for nexload in (False, True):
        s = zt.Z80Snapshot(z80)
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
        ram = bytes(s.banks[5]) + bytes(s.banks[2]) + bytes(s.banks[0])
        diffs = [a for a in range(BASE_AT, 0x10000) if mem[a] != ram[a - BASE_AT] and not TAIL <= a < TAIL + TAIL_ROOM]      # not-address: 64K
        if diffs:
            bad.append((nexload, 'RAM at the game start differs', len(diffs), ['%04X' % a for a in diffs[:6]]))
    return bad


# ---- painting ------------------------------------------------------------------------------------------------------------

COLOURS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'profiles', GAME + '_colours.json')
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(made='sprites are put together from the figures at run time', kinds=KINDS, body=1, inside=2, outline=3),
            'note': 'figure parts only (the "figures" section): body, inside, outline of viking, skeleton, smoke'}
scenery_map = scenerypaint.ula_map      # the room's colours are the screen's cells


def _hook_bank(nex):
    """-> the bytes of the bank with this engine's hooks and colour tables; ValueError for another build."""
    from . import recolour as rc
    data, patch = rc.banks(nex).get(HOOK_PAGE // 2), Patch()
    at = ROM_ORG - PAGE
    if data is None or data[at:at + len(patch.code)] != patch.code:
        raise ValueError('not this version\'s Oddi the Viking sprite build')
    return data


def dress_figures(nex, rules):
    """A paint file's "figures" section as data: the tables that turn parts and kinds into palette entries."""
    from . import figpaint, recolour as rc
    new, y = bytearray(_hook_bank(nex)), Patch().syms
    at = y['PAIRS'] - PAGE
    rows = [[new[at + _pair(p, k)] & 15 for p in (1, 2, 3)] for k in (1, 2, 3)]
    for i, k in enumerate(KINDS):
        rule = figpaint.rule_for(rules, k)
        for j, part in enumerate(figpaint.PARTS):
            if part in rule:
                rows[i][j] = rule[part]
    pairs, tab = colour_tables(rows)
    new[at:at + 256] = pairs
    new[y['TAB'] - PAGE:y['TAB'] - PAGE + len(tab)] = tab
    return rc.splice(nex, {HOOK_PAGE // 2: bytes(new)})[0]


def _pair(part, kind):
    """Index in PAIRS of a right-hand dot of this part and kind beside an empty one."""
    return (part & 1) << 6 | (part >> 1) << 4 | (kind & 1) << 2 | kind >> 1


def recolour(nex, cmap):
    """The figures in the .nex are made at run time: the map holds only the "figures" section (dress_figures)."""
    _hook_bank(nex)
    if cmap:
        raise ValueError('Oddi the Viking: only the "figures" section can be painted')
    return nex, {'banks changed': []}


def colour_identity(peek):
    """What a paint file's keys mean: the three kinds, in the game whose unpatched named code bytes these are."""
    hooked = {S(h[0]) for h in HOOKS}
    d = hashlib.md5()
    for k in sorted(T.sites):
        if k.startswith('local.routine.') and S(k) not in hooked:
            d.update(bytes(peek(S(k) + i) for i in range(len(T.expected(k)))))
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'figure kind: body, inside, outline', 'inputs': d.hexdigest(),
            'geometry': None}


# ---- the verifier ------------------------------------------------------------------------------------------------------
# Differential: at every hooked place the original and the patched code run from one state to the same join; registers and memory
# must be the same but for the box (the build's is the clean one: kept beside, compared with the model's) and, at the copy, the
# box's place on the screen, which must be the model's clean box. Picture: a model made of the game's own rooms and of the
# figures known by their pictures (never by the hook's rule); the original's whole screen must be the model's, and the build's
# sprite layer must be the model's figures dot for dot.

KINDPC = {S(h[0]): k for h, k in zip(HOOKS, ('fetch', 'fig', 'piece', 'show', 'room', 'diss', 'pause', 'back'))}
JOINS = {'fetch': (3, 0), 'show': (3, 0), 'room': (11, 0), 'diss': (4, 0), 'pause': (3, 0), 'back': (3, 0), 'piece': (0x32, 2)}      # not-address: bytes on to the join, bytes the stack is higher
OBS = {0x9099: 'letters', 0x9086: 'letters', 0x907B: 'letters', 0x9081: 'letters', 0x805B: 'shown', 0x7ECC: 'dissolve', 0x7F13: 'step',     # not-address: places the model watches, nothing patched
       0x7F1A: 'gone', 0x8794: 'pausebox', 0x87BD: 'unpaused', 0x87C4: 'goon', 0x906C: 'newroom'}     # not-address: places the model watches, nothing patched
PCS = sorted(set(OBS) | set(KINDPC))
PICTURES = (('skeleton', 0xB796), ('skeleton', 0xB916), ('skeleton', 0xBA96), ('skeleton', 0xBC16), ('skeleton', 0xBD96), ('viking', 0xBF16),     # not-address: 192 bytes of ink, then 192 of mask
            ('viking', 0xC096), ('viking', 0xC216), ('viking', 0xC396), ('viking', 0xC516), ('viking', 0xC696))     # not-address: the same
STANDING = (0, 2, 5, 8)         # the pictures drawn mirrored from the list of cells
SMOKES, SMOKE_LINE = 7, 7
PAUSE = (slice(80, 136), slice(72, 184))
WALL_LEN = 96
STACK_MAX = 48                  # bytes of stack a hook may use below the game's SP
TOO_FAST = 0.92                 # least share of the original's time a box may take
CMP = hooklib.CMP                                # what every compare of the registers looks at


def _np():
    import numpy
    return numpy


def _flat(banks):
    return bytearray(banks[5]) + banks[2] + banks[0]


def _bits(ram, a, rows=ROWS, wide=WIDE):
    np = _np()
    return np.unpackbits(np.frombuffer(bytes(ram[a - BASE_AT:a - BASE_AT + rows * wide]), np.uint8).reshape(rows, wide), axis=1)


def screen_of(ram, at=hwaddr.SCREEN):
    np = _np()
    y = np.arange(192)
    row = (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2          # not-address: screen address bits
    d = np.frombuffer(bytes(ram[at - BASE_AT:at - BASE_AT + hwaddr.SCREEN_SIZE]), np.uint8)
    return np.unpackbits(d[row[:, None] + np.arange(32)[None, :]], axis=1)


def picture_table(ram):
    """{(ink bytes, mask bytes): kind} of every form the game makes: 11 pictures, two sides, shifts; seven clouds of smoke."""
    np = _np()
    out = {}
    for kind, a in PICTURES:
        i0, k0 = _bits(ram, a), _bits(ram, a + BOX_LEN)
        for i1, k1 in ((i0, k0), (i0[:, ::-1], k0[:, ::-1])):
            for dy in range(-8, 9, 2):
                for dx in (0, 4, -4):
                    i, k = np.zeros((ROWS, 32), np.uint8), np.ones((ROWS, 32), np.uint8)
                    to = slice(max(0, dy), min(ROWS, ROWS + dy)), slice(max(0, dx), min(32, 32 + dx))
                    fr = slice(max(0, -dy), min(ROWS, ROWS - dy)), slice(max(0, -dx), min(32, 32 - dx))
                    i[to], k[to] = i1[fr], k1[fr]
                    out.setdefault((i.tobytes(), k.tobytes()), kind)
    for s in range(SMOKES):
        a = S('local.var.smoke') + 256 * s
        i, k = np.zeros((ROWS, 32), np.uint8), np.ones((ROWS, 32), np.uint8)
        i[SMOKE_LINE:SMOKE_LINE + 32], k[SMOKE_LINE:SMOKE_LINE + 32] = _bits(ram, a, 32), _bits(ram, a + 128, 32)
        out[(i.tobytes(), k.tobytes())] = 'smoke'
    return out


def parts_of(ink, mask, row):
    """-> (solid, palette entry a dot): ink = body, solid without ink = inside, but outline where a neighbour is not solid."""
    np = _np()
    solid = (mask == 0) | (ink == 1)
    s = np.pad(solid, 1)
    inner = s[:-2, 1:-1] & s[2:, 1:-1] & s[1:-1, :-2] & s[1:-1, 2:]
    e = np.zeros(ink.shape, np.uint8)
    e[solid] = row[2]
    e[solid & inner] = row[1]
    e[ink == 1] = row[0]
    return solid, e


class Model:
    """What must be on the screen: the clean room, the figures' dots in the original (ink, owner) and in the build (entry)."""

    def __init__(self, rows):
        np = _np()
        z = lambda *s: np.zeros(s, np.uint8)
        self.rows, self.table = rows, None
        self.clean, self.ink, self.own, self.sx = (z(192, 256) for _ in range(4))
        self.bc, self.bi, self.bo, self.bx = (z(ROWS, 32) for _ in range(4))

    def layers(self):
        return self.clean, self.ink, self.own, self.sx

    def copy(self):
        return [a.copy() for a in self.layers()]

    def load(self, kept):
        for a, b in zip(self.layers(), kept):
            a[:] = b

    def original(self):
        return _np().where(self.own > 0, self.ink, self.clean)

    def who(self, ram, hl, ix, caller):
        """-> (kind number, 0 scenery, None unknown; ink, mask) of a whole picture, by its dots alone."""
        np = _np()
        if self.table is None:
            self.table = picture_table(ram)
        i, k = _bits(ram, hl), _bits(ram, ix)
        q = self.table.get((i.tobytes(), k.tobytes()))
        if q:
            return KINDS.index(q) + 1, i, k
        if caller == S('local.caller.gate'):                        # the gate's picture somewhere in the box, or nothing
            if not i.any() and k.all():
                return 0, i, k
            cut = lambda z: z[np.ix_(z.any(1), z.any(0))]
            for n in (2, 3):
                g = cut(_bits(ram, S('local.var.wallpics') + 2 * WALL_LEN * n, 24))
                if cut(i).shape == g.shape and (cut(i) == g).all():
                    return 0, i, k
        return None, i, k

    def put(self, kind, ink, mask, to=None, part=None):
        """A picture (or the part of it) into the box at `to`."""
        to = to or (slice(0, ROWS), slice(0, 32))
        if kind:
            solid, e = parts_of(ink, mask, self.rows[kind - 1])
        else:
            solid, e = (mask == 0) | (ink == 1), None
        if part:
            ink, mask, solid = ink[part], mask[part], solid[part]
            e = e[part] if e is not None else None
        c, i, o, x = (a[to] for a in (self.bc, self.bi, self.bo, self.bx))
        if kind:
            i[solid] = ink[solid]
            o[solid], x[solid] = kind, e[solid]
        else:
            c &= mask
            c |= ink
            i[solid], o[solid], x[solid] = 0, 0, 0

    def fetch(self, y, x):
        """The clean room of the box at line y, dot x."""
        self.bc[:] = self.room[y:y + ROWS, x:x + 32]
        self.bi[:], self.bo[:], self.bx[:] = 0, 0, 0

    def show(self, y, x):
        q = slice(y, y + ROWS), slice(x, x + 32)
        self.clean[q], self.ink[q], self.own[q], self.sx[q] = self.bc, self.bi, self.bo, self.bx

    def line(self, n):
        """The dissolve: line n of every row of cells, one dot to the right inside its cells."""
        for a in self.layers():
            q = a[n::8].reshape(24, 32, 8)
            q[:, :, 1:] = q[:, :, :-1].copy()
            q[:, :, 0] = 0
            a[n::8] = q.reshape(24, 256)


class Next(hooklib.NextModel):
    """hooklib's Next with the two slots the hooks page (1 and 5) and the sprites' clip window."""

    HOME = {1: 0xFF, 5: 5}                      # not-address: slot: page, as the game has them

    def __init__(self, sim, patch, **k):
        self.pages = {HOOK_PAGE: bytearray(patch.hook0), POOL_PAGE: bytearray(PAGE)}
        self.slots = dict(self.HOME)
        self.kept, self.cliprow = {}, []
        self.clipwin, self.clips = [0, 255, 0, 191], []
        hooklib.NextModel.__init__(self, sim, **k)

    def fresh(self, flat):
        """Another event: the machine's 64K are replaced; what the hooks keep stays."""
        self.sim.memory[:] = flat
        self.slots = dict(self.HOME)
        self.kept, self.clips = {}, []
        self.events.clear()

    def nextreg(self, reg, v):
        hooklib.NextModel.nextreg(self, reg, v)
        if reg == 0x1C and v & 2:               # not-address: the index of the sprites' clip register to 0
            self.cliprow = []
        elif reg == 0x19:                       # not-address: the sprites' clip register: x1, x2, y1, y2
            self.cliprow.append(v)
            if len(self.cliprow) == 4:
                self.clipwin, self.cliprow = self.cliprow, []
                self.clips.append((tuple(self.clipwin), self.R[4] << 8 | self.R[5], bool(self.shown())))
        if reg not in (0x51, 0x55):             # not-address: NextReg numbers
            return
        s = reg - 0x50                          # not-address: NextReg number
        at, old = s * PAGE, self.slots[s]
        if old == v:
            return
        now = self.sim.memory[at:at + PAGE]
        if old in self.pages:
            self.pages[old][:] = now
        else:
            self.kept[(s, old)] = now
        self.sim.memory[at:at + PAGE] = self.pages[v] if v in self.pages else self.kept.pop((s, v))
        self.slots[s] = v

    def load(self, other):
        for k, v in other['pages'].items():
            self.pages[k][:] = v
        self.attrs[:] = [list(a) for a in other['attrs']]
        self.pattern[:] = other['pattern']
        self.nr = dict(other['nr'])
        self.clipwin = [0, 255, 0, 191]
        self._shown = None

    def save(self):
        return dict(pages={k: bytes(v) for k, v in self.pages.items()}, attrs=[list(a) for a in self.attrs],
                    pattern=bytes(self.pattern), nr=dict(self.nr))


class Pair:
    """The two machines of the differential test."""

    def __init__(self, patch, speed=0):
        from .build import rom48
        from .sk import _rw_simulator
        Sim = _rw_simulator()
        rom = bytes(rom48())
        self.patch = patch
        self.rom_o = rom
        self.rom_p = rom[:PAGE] + patch.page
        self.so = Sim(bytearray(0x10000), {}, config={'int_active': 0})     # not-address: 64K; no interrupt falls into an event
        self.sp_ = Sim(bytearray(0x10000), {}, config={'int_active': 0})    # not-address: 64K
        self.nx = Next(self.sp_, patch, speed=speed)
        self.box = bytes(BOX_LEN)               # the build's own box
        self.depth = 0
        self.times = [0.0, 0.0]                 # of the box in hand: the original's and the build's, 3.5 MHz T
        self.lent = False                       # the dissolve's next pass runs at 7 MHz by the hook's doing, the game's own speed is 3.5

    def run(self, sim, exits, limit=3000000):     # not-address: instruction budget
        R, ops, mem = sim.registers, sim.opcodes, sim.memory
        sp = low = R[12]
        for _ in range(limit):
            ops[mem[R[24]]]()
            if BASE_AT <= R[12] < low:          # the hooks' own stack is not the game's
                low = R[12]
            if (R[24], R[12]) in exits:
                return sp - low
        return None

    def event(self, kind, R, ram, speed=None):
        """One hooked place from one state (ram: the original's 48K). -> (faults, the original's 48K after)."""
        np = _np()
        f = []
        pc, sp = R[24], R[12]
        flat = bytearray(self.rom_o) + ram
        pat = bytearray(self.rom_p) + ram
        pat[BOX:BOX + BOX_LEN] = self.box
        for a, old, new in self.patch.sites:
            pat[a:a + len(new)] = new
        nx = self.nx
        nx.fresh(pat)
        if speed is not None:
            nx.nr[7], self.lent = speed, False
        was = 0 if self.lent else nx.nr[7] & 3
        # the one hook that may leave another speed, and then must: figures on show, 3.5 MHz, a pass still to come in the step (D')
        lend = kind == 'diss' and not was and R[20] > 0 and any(a[3] & 0x80 for a in nx.attrs)
        self.lent = lend
        so, sm = self.so, self.sp_
        so.memory[:] = flat
        so.registers[:] = R
        sm.registers[:] = R
        nx.t_last = sm.registers[25]
        if kind == 'fetch':
            self.times = [0.0, 0.0]
        t0, n0 = R[25], nx.now()
        if kind == 'fig':
            join = (S('local.list.end'), sp)
        else:
            join = (pc + JOINS[kind][0], sp + JOINS[kind][1])
        try:
            depth = self.run(sm, {join})
        except Exception as e:                  # a model failure is a failure of the case
            return ['patched code raised %s %s' % (type(e).__name__, str(e)[:80])], None
        if depth is None:
            return ['patched code did not come back (PC %04X)' % sm.registers[24]], None
        if self.run(so, {join}) is None:
            return ['original did not reach the join %04X' % join[0]], None
        self.times[0] += so.registers[25] - t0
        self.times[1] += nx.now() - n0
        ro, rp = so.registers, sm.registers
        diff = [i for i in CMP if ro[i] != rp[i]]
        if diff:
            f.append(('registers differ', tuple(diff), [ro[i] for i in diff], [rp[i] for i in diff]))
        if nx.slots != nx.HOME:
            f.append(('memory slots not put back', dict(nx.slots)))
        if nx.nr[7] & 3 != (1 if lend else was):
            f.append(('speed not restored', nx.nr[7] & 3, was, 'passes to come %d' % R[20]))
        if depth > STACK_MAX:
            f.append(('stack deeper than allowed', depth))
        self.depth = max(self.depth, depth)
        om = np.frombuffer(bytes(so.memory), np.uint8)
        pm = np.frombuffer(bytes(sm.memory), np.uint8)
        self.box = pm[BOX:BOX + BOX_LEN].tobytes()
        d = om != pm
        if (pm[:BASE_AT] != np.frombuffer(self.rom_p, np.uint8)).any():
            f.append(('written into the ROM', int((pm[:BASE_AT] != np.frombuffer(self.rom_p, np.uint8)).sum())))
        d[:BASE_AT] = False
        for a, old, new in self.patch.sites:
            d[a:a + len(new)] = False
        d[BOX:BOX + BOX_LEN] = False
        d[join[1] - STACK_MAX:join[1]] = False      # below the game's SP at the join: nothing lives there
        self.shown = None
        if kind == 'show':                      # the box's place on the screen: looked at by the caller
            y, x = R[4], R[5]
            for r in range(8 * y, 8 * y + ROWS):
                a = hwaddr.SCREEN + ((r & 0xC0) << 5 | (r & 7) << 8 | (r & 0x38) << 2 | x)      # not-address: screen address bits
                d[a:a + WIDE] = False
            self.shown = screen_of(pm[BASE_AT:])[8 * y:8 * y + ROWS, 8 * x:8 * x + 32]
        if d.any():
            q = np.nonzero(d)[0]
            f.append(('memory differs', len(q), ['%04X' % a for a in q[:6]]))
        return f, bytearray(om[BASE_AT:].tobytes())


def layer(nx):
    """The sprites on show: palette index a dot of the 256 x 192 paper."""
    np = _np()
    out = np.zeros((192, 256), np.uint8)
    for a in nx.attrs:
        if not a[3] & 0x80:
            continue
        x, y, slot = (a[0] | (a[2] & 1) << 8) - 32, a[1] - 32, a[3] & 63
        if not (a[3] & 0x40 and a[4] & 0x80):
            raise ValueError('a sprite that is not 4-bit')
        at = slot * 256 + 128 * (a[4] >> 6 & 1)
        d = np.frombuffer(bytes(nx.pattern[at:at + 128]), np.uint8).reshape(16, 8)
        px = np.empty((16, 16), np.uint8)
        px[:, 0::2], px[:, 1::2] = d >> 4, d & 15
        x0, x1, y0, y1 = max(x, 0), min(x + 16, 256), max(y, 0), min(y + 16, 192)
        if x0 < x1 and y0 < y1:
            part = px[y0 - y:y1 - y, x0 - x:x1 - x]
            np.copyto(out[y0:y1, x0:x1], part, where=part != 0)
    return out


CLIPS = [((0, 255, 64, 191), 0x4800), ((0, 255, 128, 191), 0x5000)]      # not-address: window, and how far the copy has come
SPEEDY = 'a box faster than the original'
UPLOAD_SHOWN = 'upload into a shown pattern!'


def hook_faults(kind, pair, model, R):
    """After an event the model has followed: what is wrong with the build's box, sprites, order and time."""
    np = _np()
    nx, out = pair.nx, []
    if kind in ('fetch', 'fig', 'piece', 'show') and pair.box != np.packbits(model.bc, axis=1).tobytes():
        out.append(('the box of the build is not the clean one',))
    if kind == 'show':
        if (pair.shown != model.bc).any():
            out.append(('the build shows another box', int((pair.shown != model.bc).sum())))
        o, n = pair.times
        if n < TOO_FAST * o and not nx.nr[7] & 3:     # the original runs at 3.5 MHz
            out.append((SPEEDY, round(n), o))
    if kind == 'room':
        c = nx.clips
        if [x[:2] for x in c[:2]] != CLIPS or len(c) != 3 or c[2][0] != (0, 255, 0, 191) or c[2][2]:
            out.append(('the old figures do not go with their third', str(c)[:120]))
    if list(nx.clipwin) != [0, 255, 0, 191]:
        out.append(('the clip window is not put back', str(nx.clipwin)))
    if nx.c[UPLOAD_SHOWN]:
        if kind != 'diss':                      # there every line is one dot on: the pattern is written over in place
            out.append(('a pattern on show was written', nx.c[UPLOAD_SHOWN]))
        nx.c[UPLOAD_SHOWN] = 0
    if kind in ('show', 'room', 'diss', 'pause', 'back'):
        lay = layer(nx)
        if (lay != model.sx).any():
            ys, xs = np.nonzero(lay != model.sx)
            out.append(('sprites differ', len(ys), 'x %d-%d y %d-%d' % (xs.min(), xs.max(), ys.min(), ys.max()),
                        'want %s got %s' % (sorted(set(model.sx[ys, xs].tolist())), sorted(set(lay[ys, xs].tolist())))))
        page = nx.pages[HOOK_PAGE]
        used = [t for t in page[pair.patch.syms['MAP'] - PAGE:][:192] if t != 255]
        top = int.from_bytes(page[pair.patch.syms['v_freep'] - PAGE:][:2], 'little')
        free = list(page[pair.patch.syms['FREE'] - PAGE:top - PAGE])
        if sorted(used + free) != list(range(NTILE)):
            out.append(('tiles lost or used twice', len(used), len(free)))
    return out


def _rows(patch):
    """The entries the build must show, from the design (never from the build's own table)."""
    return [e if patch.outline else e[:2] + (0,) for e in (ROLE_ENTRIES[k] for k in KINDS)]


class Checker:
    """The verifier over any source of (pc, simulator) events: a recording or a forced free run."""

    def __init__(self, patch, collect=0, speed=0):
        self.pair = Pair(patch, speed)
        self.model = Model(_rows(patch))
        self.c = collections.Counter()
        self.ex = collections.defaultdict(list)
        self.states, self.collect = [], collect
        self.play, self.kept, self.frame = 0, None, 0
        self.total = [0.0, 0.0]

    def fail(self, k, info=()):
        self.c[k + '!'] += 1
        if len(self.ex[k]) < 6:
            self.ex[k].append((self.frame,) + tuple(info))

    def screen(self, ram, what):
        """The original's whole screen is the model's."""
        s, w = screen_of(ram), self.model.original()
        self.c['screens compared'] += 1
        if (s != w).any():
            np = _np()
            q = np.argwhere(s != w)
            self.fail('model: %s' % what, (len(q), q.min(0).tolist(), q.max(0).tolist()))
            self.model.clean[s != w] = s[s != w]
            self.model.own[s != w] = 0

    def on_pc(self, pc, sim):
        np = _np()
        m = self.model
        kind, what = KINDPC.get(pc), OBS.get(pc)
        R = list(sim.registers)
        ram = _flat(sim.memory.banks)
        if kind:
            if self.collect and (self.play or kind == 'diss') and self.c['states ' + kind] < self.collect and (kind not in ('room', 'pause') or m.sx.any()):
                self.c['states ' + kind] += 1
                self.states.append((kind, R, bytes(ram), self.pair.nx.save(), self.pair.box, m.copy(), [a.copy() for a in (m.bc, m.bi, m.bo, m.bx)]))
            quiet = kind == 'diss' and not self.play
            fl, after = self.pair.event(kind, R, ram)
            self.c['event ' + kind] += 1
            fl = fl + self.follow(kind, R, ram)
            if not quiet:
                fl = fl + hook_faults(kind, self.pair, m, R)
            for x in fl:
                self.fail('%s: %s' % (kind, x[0] if isinstance(x, tuple) else x), x[1:] if isinstance(x, tuple) else ())
            if kind == 'show':
                o, n = self.pair.times
                self.total[0] += o
                self.total[1] += n
                self.c['slowest box, thousandths of the original'] = max(self.c['slowest box, thousandths of the original'], round(1000 * n / o))
                self.c['boxes compared'] += 1
                self.c['figure dots compared'] += int((m.bx > 0).sum())
                self.c['visible cells checked'] += int(m.sx.reshape(24, 8, 32, 8).any(axis=(1, 3)).sum())     # not-address: cells
                self.c['most sprites'] = max(self.c['most sprites'], sum(1 for a in self.pair.nx.attrs if a[3] & 0x80))
        elif what == 'newroom':
            self.screen(ram, 'new room')
        elif what == 'letters':                 # rune and names, written by the letter printer: scenery
            s = screen_of(ram)
            m.clean[m.own == 0] = s[m.own == 0]
        elif what == 'shown' and self.play and self.c['boxes compared']:
            self.screen(ram, 'box')
        elif what == 'dissolve' and self.play:
            self.play = 2
            self.c['dissolves with figures'] += bool(m.sx.any())
        elif what == 'step' and self.play == 2:
            self.screen(ram, 'dissolve step')
        elif what == 'gone':
            if self.play and layer(self.pair.nx).any():
                self.fail('figures left after the dissolve')
            self.play = 0
        elif what == 'pausebox' and self.play in (3, 4):
            s = screen_of(ram)
            m.clean[PAUSE] = s[PAUSE]
            if self.play == 3:
                self.screen(ram, 'pause box')
            self.play = 4
        elif what == 'unpaused' and self.kept:
            self.screen(ram, 'pause box gone')
            self.play = 1
        elif what == 'goon' and self.play:
            self.play = 1

    def follow(self, kind, R, ram):
        """The model takes the event the original is about to do. -> faults."""
        m = self.model
        if kind == 'room':
            m.room = screen_of(ram, S('local.var.room'))
            m.clean[:] = m.room
            m.ink[:], m.own[:], m.sx[:] = 0, 0, 0
            self.play = 1
            self.c['rooms'] += 1
            return []
        if kind == 'fetch':
            m.room = screen_of(ram, S('local.var.room'))
        fl, k = follow_box(m, kind, R, ram)
        if k:
            self.c['figure ' + KINDS[k - 1]] += 1
        if kind == 'diss':
            m.line(R[6] & 7)
        elif kind == 'pause':
            self.kept, self.play = m.copy(), 3
            m.own[PAUSE], m.ink[PAUSE], m.sx[PAUSE] = 0, 0, 0
            self.c['pauses'] += 1
        elif kind == 'back' and self.kept:
            m.load(self.kept)
        return fl

    def on_frame(self, sim=None):
        self.frame += 1

    def result(self):
        c = self.c
        c['frames'] = self.frame
        c['deepest stack'] = self.pair.depth
        if self.total[0]:
            c['time of the boxes, thousandths of the original'] = round(1000 * self.total[1] / self.total[0])
        return c, dict(self.ex)


def follow_box(m, kind, R, ram):
    """The model takes one step of a box: the clean room, a picture, a piece, the copy. -> (faults, kind number)."""
    w = lambda h: R[h] << 8 | R[h + 1]
    if kind == 'fetch':
        col, row = ram[S('local.var.at') - BASE_AT:][:2]
        m.fetch(8 * row, 8 * col)
        return [], 0
    if kind == 'fig':
        sp = R[12] - BASE_AT
        k, i, a = m.who(ram, w(6), w(8), ram[sp + 2] | ram[sp + 3] << 8)
        if k is None:
            return [('unknown picture', '%04X' % w(6))], 0
        m.put(k, i, a)
        return [], k
    if kind == 'piece':
        hl, ix, off, wide, rows, at = w(6), w(8), R[5], R[3], R[0], R[2] - 1
        wall = hl - S('local.var.wallpics')
        if 0 <= wall < 8 * WALL_LEN and not wall % (2 * WALL_LEN):
            np = _np()
            i, a = np.zeros((2 * ROWS, 32), np.uint8), np.ones((2 * ROWS, 32), np.uint8)      # its picture is 24 lines, nothing follows
            i[:24], a[:24] = _bits(ram, hl, 24), _bits(ram, ix, 24)
            k = 0
        else:
            k, i, a = m.who(ram, hl, ix, None)
            if k is None:
                return [('unknown picture', '%04X' % hl)], 0
        y, x, r, c = at // 4, at % 4, off // 4, off % 4
        m.put(k, i, a, (slice(y, y + rows), slice(8 * x, 8 * (x + wide))), (slice(r, r + rows), slice(8 * c, 8 * (c + wide))))
        return [], k
    if kind == 'show':
        m.show(8 * R[4], 8 * R[5])
    return [], 0


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the original; see the head of this part. -> (Counter, examples[, states]); failures end in '!'."""
    from . import rzx as RZ
    chk = Checker(patch, collect)

    def frame_end(sim):
        chk.on_frame()
        if progress and not chk.frame % 2000:       # not-address: frames between progress lines
            progress(chk.frame, chk.c)
    n, err = RZ.trace(rzx_path, PCS, chk.on_pc, stop=stop, on_frame_end=frame_end)
    chk.frame = n
    if err:
        chk.fail('replay stopped', (err,))
    c, ex = chk.result()
    return (c, ex, chk.states) if collect else (c, ex)


# ---- unit cases and broken builds --------------------------------------------------------------------------------------

UNIT_PLACES = ((14, 6), (15, 7), (0, 0), (28, 18), (27, 17), (1, 18))        # column, row of a box in characters: both halves of a tile, all four edges


class Case:
    """One unit case: boxes made of the game's own events from a collected state, and the model beside the build."""

    def __init__(self, patch, states, speed=0, pair=None):
        self.of = {s[0]: s for s in reversed(states)}           # the first state of each kind
        self.pair = pair or Pair(patch)
        nx = self.pair.nx
        nx.load(dict(pages={HOOK_PAGE: patch.hook0, POOL_PAGE: bytes(PAGE)}, attrs=[[0] * 5 for _ in range(128)],
                     pattern=bytes(16384), nr={7: speed}))      # not-address: the size of the pattern memory
        self.model = Model(_rows(patch))
        self.ram = bytearray(self.of['fetch'][2])
        self.speed, self.faults = speed, []

    def poke(self, a, data):
        self.ram[a - BASE_AT:a - BASE_AT + len(data)] = bytes(data)

    def event(self, kind, what='', stack=(), **r):
        """One event of this kind: the registers of its collected state but for r (a = A, bc, de, hl, ix)."""
        R = list(self.of[kind][1])
        for k, v in r.items():
            if k == 'a':
                R[0] = v
            else:
                h = {'bc': 2, 'de': 4, 'hl': 6, 'ix': 8}[k]
                R[h], R[h + 1] = v >> 8, v & 255
        for n, w in enumerate(stack):
            if w is not None:
                self.poke(R[12] + 2 * n, w.to_bytes(2, 'little'))
        ram = bytearray(self.ram)
        fl, after = self.pair.event(kind, R, ram, speed=self.speed)
        fl = fl + self.follow(kind, R, ram) + hook_faults(kind, self.pair, self.model, R)
        for x in fl:
            self.faults.append('%s: %s%s' % (kind, x[0] if isinstance(x, tuple) else x, ' ' + what))
            EXAMPLES.setdefault(self.faults[-1][:60], str(x)[:200])
        if after is not None:
            self.ram = after

    def follow(self, kind, R, ram):
        m = self.model
        if kind in ('fetch', 'room'):
            m.room = screen_of(ram, S('local.var.room'))
        if kind == 'room':
            m.clean[:] = m.room
            m.ink[:], m.own[:], m.sx[:] = 0, 0, 0
        fl, _ = follow_box(m, kind, R, ram)
        if kind == 'diss':
            m.line(R[6] & 7)
        elif kind == 'pause':
            self.kept = m.copy()
            m.own[PAUSE], m.ink[PAUSE], m.sx[PAUSE] = 0, 0, 0
        elif kind == 'back':
            m.load(self.kept)
        return fl

    def start(self, col, row):
        self.at = row << 8 | col
        self.poke(S('local.var.at'), (col, row))
        self.poke(BOX - 2, (ROWS, WIDE))
        self.event('fetch')

    def picture(self, n, mirror=False, moved=False):
        """Picture n where the game keeps it for a blit: its own place, the mirrored copy, the work picture. -> ink, mask."""
        np = _np()
        kind, a = PICTURES[n]
        i, k = _bits(self.ram, a), _bits(self.ram, a + BOX_LEN)
        if mirror:
            i, k = i[:, ::-1], k[:, ::-1]
        if moved:
            i = np.vstack([i[4:], np.zeros((4, 32), np.uint8)])
            k = np.vstack([k[4:], np.ones((4, 32), np.uint8)])
        if not (mirror or moved):
            return a, a + BOX_LEN
        ink, mask = (S('local.var.work'), S('local.var.work') + 0xE0) if moved else (S('local.var.mirror'), S('local.var.mirror') + 0xC8)      # not-address: where the game's mask lies behind the ink
        self.poke(ink, np.packbits(i, axis=1).tobytes())
        self.poke(mask, np.packbits(k, axis=1).tobytes())
        if moved:
            self.poke(S('local.var.who'), (0xC5 if kind == 'viking' else 0x85,))     # not-address: who moves, and a facing
        return ink, mask

    def figure(self, n, mirror=False, moved=False):
        ink, mask = self.picture(n, mirror, moved)
        self.event('fig', 'picture %d' % n, stack=(None, 0x8000), hl=ink, ix=mask)      # not-address: any other caller

    def single(self, ink, mask, pic):
        self.poke(S('local.var.singlepic'), pic.to_bytes(2, 'little'))
        self.event('fig', 'single', stack=(None, S('local.caller.single')), hl=ink, ix=mask)

    def smoke(self, n):
        a = S('local.var.smoke') + 256 * n
        self.poke(S('local.var.work'), bytes(BOX_LEN))
        self.poke(S('local.var.work') + 0xE0, b'\xff' * BOX_LEN)        # not-address: the work mask
        self.poke(S('local.var.work') + 4 * SMOKE_LINE, self.ram[a - BASE_AT:a - BASE_AT + 128])
        self.poke(S('local.var.work') + 0xE0 + 4 * SMOKE_LINE, self.ram[a + 128 - BASE_AT:a - BASE_AT + 256])      # not-address: the work mask
        self.single(S('local.var.work'), S('local.var.work') + 0xE0, S('local.var.work'))      # not-address: the work mask

    def gate(self, there):
        w = S('local.var.work')
        g = S('local.var.wallpics') + 4 * WALL_LEN
        self.poke(w, bytes(BOX_LEN))
        self.poke(w + 0xE0, b'\xff' * BOX_LEN)      # not-address: the work mask
        if there:
            self.poke(w + 48, self.ram[g - BASE_AT:g - BASE_AT + WALL_LEN])
            self.poke(w + 0xE0 + 48, self.ram[g + WALL_LEN - BASE_AT:g + 2 * WALL_LEN - BASE_AT])      # not-address: the work mask
        self.event('fig', 'gate', stack=(None, S('local.caller.gate')), hl=w, ix=w + 0xE0)      # not-address: the work mask

    def piece(self, ink, mask, off, wide, rows, at, what='piece'):
        self.event('piece', what, a=rows, bc=(at + 1) << 8 | wide, de=off, hl=ink, ix=mask)

    def wall(self, n, at, rows=24):
        a = S('local.var.wallpics') + 2 * WALL_LEN * n
        self.piece(a, a + WALL_LEN, 0, 4, min(rows, (BOX_LEN - at) // 4), at, 'wall')

    def show(self):
        self.poke(S('local.var.page'), (hwaddr.SCREEN >> 8,))
        self.event('show', 'at %d,%d' % (self.at & 255, self.at >> 8), de=self.at)


STEP_AT, STEP_END, STEP_HOOK, STEP_JOIN = 0x7ED6, 0x7F13, 0x7EF9, 0x7EFD      # not-address: the dissolve's step, its HALT, the hook, its way back
FRAME_128, LINE_128, LINES_128 = 70908, 228, 311        # not-address: the 128K's frame, line (T) and lines
STEP_STARTS = 4                 # places of the frame a step is timed from, with the game's interrupts
STEP_SLACK = 2000               # not-address: T a step of the build may be off the original, in the mean of the places
STEP_FIGURES = {0: (), 1: (((14, 6), None),), 21: (((15, 7), 7), ((21, 7), 7), ((9, 6), 5))}     # tiles on show: boxes with their picture (None: one small piece)


def step_original(ram, R, passes, start=0, ints=False):
    """One step of the original's dissolve with the 128K's memory waits. -> (the 48K after it, registers, [T of each pass, the last with
    the way to the HALT])."""
    from skoolkit import CCMIOSimulator
    from skoolkit.pagingtracer import Memory
    banks = [bytearray(hwaddr.BANK_SIZE) for _ in range(8)]
    for i, b in enumerate((5, 2, 0)):
        banks[b][:] = ram[i * hwaddr.BANK_SIZE:(i + 1) * hwaddr.BANK_SIZE]
    mem = Memory(banks, 0x10)
    mem.convert()
    sim = CCMIOSimulator(mem, config={'frame_duration': FRAME_128, 'int_active': 36})      # not-address: T the 128K's interrupt line is low
    sr = sim.registers
    for i, v in enumerate(R):
        sr[i] = v
    sr[25] = last = start
    sr[26] = int(ints)
    out = []
    for _ in range(passes):
        sim.run(sr[24], STEP_HOOK, ints)
        out.append(sr[25] - last)
        last = sr[25]
        sim.run(STEP_HOOK, STEP_JOIN, ints)
    sim.run(sr[24], STEP_END, ints)
    out[-1] += sr[25] - last
    return bytes(_flat(mem.banks)), list(sr), out


def step_build(pair, ram, R, speed, first, start=0, ints=False):
    """The same step in the build. `first`: T of each pass of the original at 3.5 MHz with waits (they hold for a pass of the build at that
    speed; faster, the Next waits for no memory). -> (faults, the build's 48K after it, registers, T of the step)."""
    nx, sim, f = pair.nx, pair.sp_, []
    pat = bytearray(pair.rom_p) + ram
    for a, old, new in pair.patch.sites:
        pat[a:a + len(new)] = new
    nx.fresh(pat)
    nx.nr[7], pair.lent = speed, False
    was = nx.t_line, nx.lines
    nx.t_line, nx.lines = LINE_128, LINES_128
    sr = sim.registers
    sr[:] = R
    sr[26] = int(ints)
    nx.t_last, nx.real, k, ops, mem = sr[25], float(start), 0, sim.opcodes, sim.memory

    def interrupts(t):
        """The interrupts of the last pass at the original's time run without a clock: the music goes on."""
        for _ in range(int(nx.now() // FRAME_128) - int(t // FRAME_128)) if ints else ():
            t, back = nx.now(), (sr[24], sr[12])
            sim.accept_interrupt(sr, mem, STEP_JOIN)
            while (sr[24], sr[12]) != back:
                ops[mem[sr[24]]]()
            nx.real, nx.t_last = t, sr[25]

    def run(to, late):
        """To one of these addresses; the frame's interrupt at its line."""
        for _ in range(200000):                 # not-address: instruction budget
            pc = sr[24]
            ops[mem[pc]]()
            if late and nx.now() >= late and sr[26]:
                late += FRAME_128
                sim.accept_interrupt(sr, mem, pc)
            if sr[24] in to:
                return
        raise RuntimeError('the step does not end (PC %04X)' % sr[24])
    frame = lambda: (nx.now() // FRAME_128 + 1) * FRAME_128 if ints else 0
    try:
        while True:                             # from the end of a hook to the next one, then the hook
            t0, s0 = nx.now(), nx.nr[7] & 3
            run((STEP_HOOK, STEP_END), frame() if s0 else 0)
            if not s0:                          # the way to the HALT is in the last pass's time already
                nx.real, nx.t_last = t0 + (first[k] if k < len(first) else 0), sr[25]
                interrupts(t0)
            if sr[24] == STEP_END:
                if s0 != speed:
                    f.append('speed not restored at the HALT: %d for %d' % (s0, speed))
                break
            k += 1
            run((STEP_JOIN,), frame())
        total = nx.now() - start
    finally:
        nx.t_line, nx.lines = was
    return f, bytearray(mem[BASE_AT:]), list(sr), total


def step_cases(patch, states, new, done, note=None):
    """Whole steps of the dissolve, 1 to 8 passes, with 0, 1 and 21 tiles on show, at four speeds: registers, memory and sprites at the HALT;
    at 3.5 MHz also the time of the step, with the 128K's memory waits and the game's interrupts, from several places of the frame."""
    np = _np()
    base = next(s for s in states if s[0] == 'diss')
    kept = {}
    for tiles, boxes in STEP_FIGURES.items():
        for speed in range(4):
            for passes in range(1, 9):
                k = new(speed)
                for (col, row), p in boxes:
                    k.start(col, row)
                    if p is None:
                        k.piece(*k.picture(0), 18, 1, 9, 77)
                    else:
                        k.figure(p)
                    k.show()
                nx = k.pair.nx
                shown = sum(1 for a in nx.attrs if a[3] & 0x80)
                if shown != tiles:
                    k.faults.append('step: %d tiles on show, not %d' % (shown, tiles))
                saved = nx.save()
                R = list(base[1])
                R[24], R[25], R[20], R[21], R[26] = STEP_AT, 0, passes - 1, passes - 1, 0
                if (tiles, passes) not in kept:     # the speed plays no part in the original
                    kept[tiles, passes] = step_original(k.ram, R, passes)
                ram, ro, first = kept[tiles, passes]
                f, got, rp, _ = step_build(k.pair, k.ram, R, speed, first)
                k.faults += ['step: ' + x for x in f]
                nx.c[UPLOAD_SHOWN] = 0          # as after every pass of the dissolve: in place, meant so
                if any(ro[i] != rp[i] for i in CMP):
                    k.faults.append('step: registers differ %s' % [i for i in CMP if ro[i] != rp[i]])
                d = np.frombuffer(bytes(ram), np.uint8) != np.frombuffer(bytes(got), np.uint8)
                for a, old, new_ in patch.sites:
                    d[a - BASE_AT:a - BASE_AT + len(new_)] = False
                d[R[12] - STACK_MAX - BASE_AT:R[12] - BASE_AT] = False      # below the game's SP
                if d.any():
                    k.faults.append('step: memory differs at %d places' % d.sum())
                for n in range(passes):
                    k.model.line(7 - n)
                if (layer(nx) != k.model.sx).any():
                    k.faults.append('step: sprites differ at the HALT')
                if not speed:
                    o, b = [], []
                    for start in range(0, FRAME_128, FRAME_128 // STEP_STARTS):
                        t = step_original(k.ram, R, passes, start, True)[2]
                        nx.load(saved)
                        f, _, _, n = step_build(k.pair, k.ram, R, speed, t, start, True)
                        k.faults += ['step with interrupts: ' + x for x in f]
                        o.append(sum(t))
                        b.append(n)
                    nx.c[UPLOAD_SHOWN] = 0
                    want, has = sum(o) / len(o), sum(b) / len(b)
                    if note:
                        note(tiles, passes, o, b)
                    if abs(has - want) > (STEP_SLACK if passes > 1 else 2500 + 430 * tiles):       # not-address: a single pass is not paid for: the hook's own time
                        k.faults.append('step time: off the original')
                        EXAMPLES.setdefault('step time', '%d passes, %d tiles: %d T for %d' % (passes, tiles, has, want))
                done('dissolve steps', k)


class Enough(Exception):
    """A broken build has shown itself."""


def unit_tests(patch, states, enough=None):
    """Every picture in every place the game keeps it, all pictures cut in pieces, over one another, under walls and gates; boxes
    side by side; a new room, the dissolve, the pause box over them; four speeds; and each collected state again.
    -> Counter, failures end in '!'."""
    c = collections.Counter()
    try:
        _unit_cases(patch, states, enough, c)
    except Enough:
        c['cut short: enough failures'] += 1
    return c


def _unit_cases(patch, states, enough, c):
    pair = Pair(patch)

    def done(name, case):
        c['cases'] += 1
        c['cases ' + name] += 1
        for f in case.faults:
            c['%s: %s!' % (name, f.split(':')[0])] += 1
        if enough and sum(v for k, v in c.items() if k.endswith('!')) >= enough:
            raise Enough
    new = lambda speed=0: Case(patch, states, speed, pair)
    have = {s[0] for s in states}
    n = 0
    for p in range(len(PICTURES)):
        for mirror, moved in ((False, False), (True, False), (False, True), (True, True)):
            col, row = UNIT_PLACES[n % len(UNIT_PLACES)]
            n += 1
            k = new(n % 4)
            k.start(col, row)
            if mirror and not moved and p not in STANDING:
                k.single(*k.picture(p, True), PICTURES[p][1])       # only this caller draws a walking picture mirrored
            else:
                k.figure(p, mirror, moved)
            k.show()
            k.start(col, row)                   # and gone again
            k.show()
            done('pictures', k)
    for s in range(SMOKES):
        k = new()
        k.start(*UNIT_PLACES[s % len(UNIT_PLACES)])
        k.smoke(s)
        k.show()
        done('smoke', k)
    for p in (0, 5):                            # the single caller with a picture of its own place
        k = new()
        k.start(14, 6)
        a = PICTURES[p][1]
        k.single(a, a + BOX_LEN, a)
        k.show()
        done('single', k)
    # pieces as the list of cells gives them: offset in the picture, bytes wide, rows, first byte in the box
    for off, wide, rows, at in ((0, 4, 48, 0), (0, 4, 40, 32), (32, 4, 40, 0), (2, 2, 48, 0), (0, 2, 48, 2), (34, 2, 40, 0), (32, 2, 40, 2), (2, 2, 32, 64), (0, 2, 32, 66), (18, 1, 9, 77)):
        for p, mirror in ((2, False), (8, True)):
            k = new(2)
            k.start(15, 6)
            k.figure(0 if p == 8 else 5)
            k.piece(*k.picture(p, mirror), off, wide, rows, at)
            k.show()
            done('pieces', k)
    # low walls and gates over figures, and figures over them
    for w, at in ((0, 96), (1, 98 - 2), (2, 48), (3, 100), (0, 160)):
        k = new(1)
        k.start(14, 7)
        k.wall(1, 40)
        k.figure(6)
        k.wall(w, at)
        k.piece(*k.picture(1), 0, 2, 30, 74)
        k.show()
        done('walls', k)
    for there in (True, False):
        k = new(3)
        k.start(14, 6)
        k.figure(5)
        k.gate(there)
        k.show()
        done('gates', k)

    def scene(speed=0):
        k = new(speed)
        for (col, row), p in (((14, 6), 5), ((16, 8), 0), ((10, 9), 3), ((15, 10), 8)):
            k.start(col, row)
            k.figure(p)
            k.show()
        return k
    for speed in range(4):
        k = scene(speed)
        k.start(13, 7)                          # an empty box over parts of all of them
        k.show()
        done('side by side', k)
        if 'room' in have:
            k = scene(speed)
            k.event('room')
            k.start(14, 6)
            k.figure(1)
            k.show()
            done('new room', k)
        for cut in (False, True):
            k = scene(speed)
            if cut and 'pause' in have:
                k.event('pause')
            for step in range(8 if speed else 24):
                k.event('diss', 'line %d' % (step & 7), hl=hwaddr.SCREEN + 256 * (7 - (step & 7)))
            done('dissolve', k)
        if 'back' in have:
            k = scene(speed)
            k.event('pause')
            k.event('back')
            k.start(14, 6)
            k.show()
            done('pause', k)
    if 'diss' in have:
        step_cases(patch, states, new, done)
    # each collected state again, at every speed
    for kind, R, ram, saved, box, layers, boxes in states:
        for speed in range(4):
            pair.nx.load(saved)
            pair.nx.pages[HOOK_PAGE][patch.syms['v_lent'] - PAGE] = 0       # each speed as a step's first pass finds it
            pair.box = box
            m = Model(_rows(patch))
            m.load(layers)
            for a, b in zip((m.bc, m.bi, m.bo, m.bx), boxes):
                a[:] = b
            k = Case.__new__(Case)
            k.pair, k.model, k.speed, k.faults, k.kept = pair, m, speed, [], m.copy()
            fl, _ = pair.event(kind, R, bytearray(ram), speed=speed)
            fl = fl + k.follow(kind, R, bytearray(ram))
            fl = fl + [x for x in hook_faults(kind, pair, m, R) if x[0] != SPEEDY]      # its earlier events are not in this case's time
            c['cases'] += 1
            c['cases collected'] += 1
            for x in fl:
                c['collected %s at speed %d: %s!' % (kind, speed, x[0] if isinstance(x, tuple) else x)] += 1
    c['deepest stack'] = pair.depth


EXAMPLES = {}

NEGATIVES = (       # rule -> {label or (label, offset): bytes} written over the hooks
    ('the second box not emptied', {'neg_clear': b'\0\0'}),
    ('the clean room\'s time not waited out', {'neg_owe': b'\x21\0\0'}),
    ('no wait at all', {'neg_wait': b'\0\0'}),
    ('every moving picture taken for the viking', {('neg_who', 1): b'\0'}),
    ('every mirrored picture taken for a skeleton', {('neg_tell', 1): b'\0'}),
    ('B not left as the loop leaves it', {('neg_b', 1): b'\1'}),
    ('a gate does not cover a figure', {'neg_gate': b'\0\0\0'}),
    ('a low wall does not cover a figure', {'neg_wall': b'\0\0\0'}),
    ('figures of the list left out', {'neg_piece': b'\0\0\0'}),
    ('no outline at the lower rim', {('neg_rim', 2): b'\0'}),
    ('a figure over another without its mask', {'neg_mask': b'\0'}),
    ('old tiles left on show', {'neg_off': b'\0\0\0\0'}),
    ('dots beside the box forgotten', {'neg_keep': b'\xaf\0\0'}),
    ('tiles without their line', {'neg_y': b'\0\0\0'}),
    ('old figures over the new room\'s first third', {('neg_third', 15): b'\0'}),
    ('old figures left in a new room', {('neg_hide', 3): b'\0\0\0\0'}),
    ('the pause box\'s cut a row off', {('neg_cut', 1): b'\x09'}),
    ('figures over the pause box', {'neg_pause': b'\0\0\0'}),
    ('figures cut after the pause', {'neg_back': b'\0\0\0'}),
    ('the dissolve pulls dots across cells', {'neg_drop': b'\0'}),
    ('the dissolve\'s last pass leaves 7 MHz behind', {('neg_slow', 1): b'\1'}),
    ('the dissolve\'s fast passes not waited out', {'neg_pad': b'\0\0'}),
    ('the memory slot not put back', {('x_ret', 3): bytes((HOOK_PAGE,))}),
)


def negative_patches(patch=None):
    return [(name, Patch(poke=rule)) for name, rule in NEGATIVES]


# ---- auto ----------------------------------------------------------------------------------------------------------------

VIS_METHOD = ('at every box shown, the box of the build on the screen against the clean room with its low walls, byte for byte, and the '
              'sprites against the figures; cells checked = the colour cells under the sprite figures')
VIS_ZERO = 'the game colours no cell for a figure: a figure\'s dots are ink of the room\'s colour'
NEG_WINDOW = 3500               # frames: the replay a broken build must fail in when no unit case catches it


def applied(patch, z80):
    from . import z80tonex as zt
    patch.apply(zt.Z80Snapshot(z80))
    return patch


def pause_states(states):
    """The pause (no recording has it early): its two hooks from a state between two boxes, as the game stands in 0x8776."""
    have = {s[0] for s in states}
    base = next((s for s in states if s[0] == 'show'), None)
    out = list(states)
    for kind, site in (('pause', 'local.pause.keep'), ('back', 'local.pause.back')):
        if base and kind not in have:
            R = list(base[1])
            R[24] = S(site)
            out.append((kind, R) + tuple(base[2:]))
    return out


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (viking, skeletons, smoke -> sprites over the game\'s own clean rooms)' % GAME)
    ok, files = build(z80, out, name, say)
    say('Colours   : viking dark white, skeletons bright yellow, smoke bright white; insides and outlines black')
    with open(files['sprites'], 'rb') as f, open(files['nooutline'], 'rb') as g:
        same = dress_figures(f.read(), {'*': {'outline': 0}}) == g.read()
    ok = ok and same
    say('Outline   : taken off the finished build as paint, no assembling: %s' % ('the same file' if same else 'ANOTHER FILE'))
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump({'default': os.path.basename(files['sprites']), 'plain': os.path.basename(files['plain'])}, f, indent=1)
    patch, plainer = applied(Patch(), z80), applied(Patch(outline=False), z80)
    outcomes = {}
    quick = getattr(a, 'quick', None)
    for r in list(a.rzx or []):
        EXAMPLES.clear()
        c, ex, states = verify(patch, r, stop=quick, collect=3)
        short = quick is not None and quick < NEG_WINDOW
        if short:                               # play begins at frame 2,272: the unit cases need states of it
            states = verify(patch, r, stop=NEG_WINDOW, collect=3)[2]
        states = pause_states(states)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        ok = ok and not fails and (c['boxes compared'] > 0 or short)
        say('Verify    : %s  %d frames; %d boxes, %d rooms, %d dissolves compared (registers, memory, screen, sprite layer); %d figure '
            'dots; most sprites %d -> %s' % (os.path.basename(str(r)), c['frames'], c['boxes compared'], c['rooms'], c['dissolves with figures'],
                                             c['figure dots compared'], c['most sprites'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:200]))
        say('            figures viking %d, skeleton %d, smoke %d; pauses %d; time of the boxes %.3f of the original' % (
            c['figure viking'], c['figure skeleton'], c['figure smoke'], c['pauses'], c['time of the boxes, thousandths of the original'] / 1000))
        vc = visiblecheck.report(runchecks.RUN, VIS_METHOD, c['visible cells checked'], 0, 0, VIS_ZERO)
        ok = ok and vc.get('status') != 'fail'
        say('Visible   : cells checked %d; still a figure colour 0; original 0 (%s)' % (c['visible cells checked'], VIS_ZERO))
        for label, p in (('outlines', patch), ('no outlines', plainer)):
            u = unit_tests(p, states)
            uf = {k: v for k, v in u.items() if k.endswith('!')}
            ok = ok and not uf and u['cases'] > 0
            say('Unit      : %s: %d cases (every picture, place and piece; collected states x 4 speeds) -> %s' % (
                label, u['cases'], 'PASS' if not uf else 'FAIL %s' % uf))
            for k, v in list(EXAMPLES.items())[:6] if uf else ():
                say('            %s: %s' % (k, v))
        for n, p in negative_patches():
            applied(p, z80)
            u = unit_tests(p, states, enough=3)
            k, got = sum(v for kk, v in u.items() if kk.endswith('!')), 'unit cases'
            if not k:
                nc = verify(p, r, stop=NEG_WINDOW)[0]
                k, got = sum(v for kk, v in nc.items() if kk.endswith('!')), 'replay'
            outcomes[n] = outcomes.get(n) or bool(k)
            say('Negative  : %s: %d failures (%s) -> %s' % (n, k, got, 'caught' if k else 'MISSED'))
    if a.rzx:
        runchecks.negatives(runchecks.RUN, outcomes)
    else:
        say('Verify    : no recording: build only (a rebuild; the verify recipe replays the recording)')
    ok = ok and all(outcomes.values())
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
