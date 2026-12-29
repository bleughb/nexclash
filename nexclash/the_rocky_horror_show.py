"""The Rocky Horror Show (CRL, 1985, 128K) - engine 'the_rocky_horror_show': the people of the castle as hardware sprites, one
fixed colour each. Facts, design and results: games/the_rocky_horror_show.md, docs/sites/the_rocky_horror_show.json.

Every figure goes through one plotter into a buffer that is copied to the screen once a pass. The hook leaves the figures out
and makes them 4-bit sprites from the picture in memory; pieces of the room plotted later cut them; the plot's time and R
count are given back at the plot. The hook bytes come from the profile (asm/the_rocky_horror_show_hooks.asm,
tools/asm2profile.py); no game data is stored here.
"""
import collections
import hashlib
import json
import os
from collections import Counter, defaultdict

from . import enginekit, figoutline, hooklib, hwaddr, recolour as rc, scenerypaint, simpool, sitetable, z80tonex as zt

ENGINE = 'the_rocky_horror_show'
T = sitetable.load(ENGINE)
S = T.site
BANK = hwaddr.BANK_SIZE
CODE_PAGE = 24                          # Next page with the hooks' code, state and planes
TAIL_ADDR = S('start.tail')
CMP = hooklib.CMP_R                     # every register, R included

# site: (veneer symbol, instruction, bytes changed); the original bytes come from the sites table and the snapshot
SITES = {
    'local.pass.entry': ('v_pass', 0xC3, 3),
    'plotter.entry': ('v_plot', 0xC3, 3),
    'copier.entry': ('v_copy', 0xC3, 3),
    'local.box.copy': ('v_box', 0xC3, 3),
    'local.room.copy': ('v_room', 0xC3, 3),
    'local.death': ('v_dead', 0xC3, 3),
    'local.pages': ('v_page', 0xC3, 3),
    'local.end.line': ('v_end', 0xC3, 3),
    'local.lift.call4': ('v_lift', 0xCD, 3),
    'local.lift.call7': ('v_lift', 0xCD, 3),
    'local.lift.man': ('v_man', 0xCD, 3),
}
PASS, PLOT, COPY, BOX, ROOM, DEATH, PAGES, END, LIFT4, LIFT7, MAN = (S(k) for k in SITES)
LIFT_OR, IRQ = S('local.lift.or'), S('irq.handler')
BUFFER, CLEAN = S('buffer.base'), S('local.room.buffer')

# the figures: name, paint key, colour RRRGGGBB Agent-chosen but the hero's, provisional.
FIGURES = (('the hero', 'player', 0xB6), ('the partner', 'partner', 0xF2), ('high hair', 'high_hair', 0xF0), ('short hair', 'short_hair', 0x5B),
           ('the strong man', 'strong_man', 0xF4), ('the long dress', 'long_dress', 0xCF), ('the hunched man', 'hunched_man', 0x79),
           ('the motorbike', 'motorbike', 0xE8), ('the bolt', 'bolt', 0xE4), ('the syringe', 'syringe', 0x7B), ('the disc', 'disc', 0xFF),
           ('the mushrooms', 'mushroom', 0xE8))
DARK = 5                                # roles from here on are black figures in the original: their lines get the colour, their inside is black
LINES_, INSIDE, OUTLINE, FREE = 1, 2, 3, 4      # palette entries of every figure: 4 to 15 are free for painting
OUTLINED = 0b111111111111               # not-address: roles that show their outline: all; the dark ones a black one, the light ones one in their own
                                        # colour round the drawing's black lines (they would be lost in the four dark rooms)
COLOURS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'profiles', ENGINE + '_colours.json')
RECOLOUR = {'game': ENGINE, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'note': 'by figure: NAME (its colour), NAME.line, NAME.inside, NAME.outline, NAME.4 to NAME.15 (free entries), RRRGGGBB for all eight; a '
                    'clear mask on NAME.outline takes the outline away, a colour puts it there; by picture: picture.CHECK.WxH.ROW.BYTE, eight '
                    'palette entries. Names: %s' % ', '.join(f[1] for f in FIGURES)}
NAMES = [f[1] for f in FIGURES]
RECOLOUR['roles'] = dict(made='the hook makes them from the game\'s picture', kinds=tuple(NAMES), body=LINES_, inside=INSIDE, outline=OUTLINE)
STUB_BANK, SETUP_AT = 10, 0x1000        # not-address: the loader stub's bank, the setup code's place in it
PAINT_BANKS = (13, 14)                  # not-address: whole banks for painted pictures, after the second half of the hook page's bank
OUTL, PDIR, MAPS = 0x300, 0x310, 0x700  # not-address: places in the paint pages (the hook source has the same)
scenery_map = scenerypaint.ula_map      # rooms, lift, doors, objects and the panel stay on the screen as the game draws them


# the NXC options, made by the paint file's way: no outlines; the dark figures black, as in the light rooms of the original, white inside and round them
BLACK_MENU = 'Dark figures black'
BLACK_WHAT = 'the bike, the long dress, the hunched man, the bolt and the things of the last room in black lines, dark white inside and round them'


def black_map():
    m = {}
    for f in FIGURES[DARK:]:
        m[f[1] + '.line'], m[f[1] + '.inside'], m[f[1] + '.outline'] = [0, 0, [0] * 8], [0, 0, [0xB6] * 8], [0, 0, [0xB6] * 8]
    return m


def plain_map():
    return {f[1] + '.outline': [0, 0, [0] * 8, 255] for f in FIGURES}


def default_palette():
    pal = bytearray(256)
    for i, (_, _, c) in enumerate(FIGURES):
        pal[16 * i + 1:16 * i + 4] = bytes((c, 0, 0) if i >= DARK else (0, c, c))      # not-address: 0 is black
    return pal


def check_of(ink, w):
    """The hook's check of a picture's ink bytes: the sum, and the sum of the sums. The 8 x 8 picture as it lies in its bigger box."""
    e = d = 0
    ink = bytes(ink)
    if w == 1:
        ink = bytes(2) + b''.join(bytes((x >> 1, x << 7 & 255)) for x in ink)
    for x in ink + (bytes(14) if w == 1 else b''):
        e = e + x & 255
        d = d + e & 255
    return d << 8 | e


def tables():
    """What every paint page begins with: two dots a byte from A and B, and which dots are not clear."""
    b = lambda i, n: i >> n & 1
    out = bytearray(0x300)              # not-address: three tables of 256 bytes
    for i in range(256):
        v = [b(i, 7 - k) * 2 + b(i, 3 - k) for k in range(4)]
        out[i], out[0x100 + i] = v[0] << 4 | v[1], v[2] << 4 | v[3]     # not-address
        out[0x200 + i] = (i > 15) * 0xF0 | (i & 15 > 0) * 15            # not-address
    return bytes(out)


def split(cmap):
    """A colour map -> (palette, outline flags by role, {(check, w, h): {(row, byte): eight entries}})."""
    pal, outl, pics = default_palette(), OUTLINED, {}
    for k, e in (cmap or {}).items():
        part = k.split('.')
        v = list(e[2])
        clear = e[3] if len(e) > 3 else 0
        if part[0] == 'picture' and len(part) == 5:
            w, h = (int(x) for x in part[2].split('x'))
            r, c = int(part[3]), int(part[4])
            if (w, h) not in SIZES or not (r < h and c < w) or len(v) != 8 or not 0 <= min(v) <= max(v) <= 15 or clear:
                raise ValueError('%s: a place in the picture and eight palette entries (0 to 15) are needed' % k)
            pics.setdefault((int(part[1], 16), w, h), {})[r, c] = v
            continue
        what = part[1] if len(part) == 2 else 'colour'
        role = NAMES.index(part[0]) if part[0] in NAMES else -1
        entry = {'colour': LINES_ if role >= DARK else INSIDE, 'line': LINES_, 'inside': INSIDE, 'outline': OUTLINE}.get(what)
        if entry is None and what.isdigit() and FREE <= int(what) <= 15:
            entry = int(what)
        if role < 0 or entry is None or len(part) > 2:
            raise ValueError('no part of a figure %r (figures: %s)' % (k, ', '.join(NAMES)))
        if len(set(v)) != 1 or not 0 <= v[0] <= 255 or clear not in (0, 255) or clear and entry != OUTLINE:
            raise ValueError('%s: one colour (0-255) for all eight dots, got %s' % (k, v))
        if clear:
            outl &= ~(1 << role)
        else:                           # 0 is black
            pal[16 * role + entry] = v[0]
            if entry == OUTLINE:
                outl |= 1 << role
    return bytes(pal), outl, pics


def tiles(rows, w, h):
    """A picture's map in the order the hook sends it: 16 x 16 tiles column by column, two dots a byte. The 8 x 8 one lies one dot in."""
    import numpy as np
    n = 1 if w == 1 else 0
    g = np.zeros(((h + 2 * n + 15) // 16 * 16, (w + 1) // 2 * 16), np.uint8)
    for (r, c), v in rows.items():
        g[r + n, 8 * c + n:8 * c + n + 8] = v
    out = bytearray()
    for x in range(0, g.shape[1], 16):
        for y in range(0, g.shape[0], 16):
            t = g[y:y + 16, x:x + 16]
            out += (t[:, ::2] << 4 | t[:, 1::2]).astype(np.uint8).tobytes()
    return bytes(out)


def paint_pages(cmap=None):
    """The five paint pages of a colour map."""
    _, outl, pics = split(cmap)
    pages = [bytearray(tables() + bytes(0x2000 - 0x300)) for _ in range(5)]        # not-address: a page less its three tables
    for i in range(16):
        pages[0][OUTL + i] = 255 * (outl >> i & 1)
    room, n, at = [MAPS] + [0x300] * 4, 0, 0        # not-address: a page's room begins after its three tables
    for (check, w, h), rows in sorted(pics.items()):
        data = tiles(rows, w, h)
        while at < 5 and room[at] + len(data) > 0x2000:                             # not-address
            at += 1
        if at == 5 or PDIR + 5 * n + 5 > MAPS:
            raise ValueError('more painted pictures than there is room for')
        pages[at][room[at]:room[at] + len(data)] = data
        pages[0][PDIR + 5 * n:PDIR + 5 * n + 5] = bytes((check & 255, check >> 8, CODE_PAGE + 1 + at)) + zt.w16(room[at])
        room[at], n = room[at] + len(data), n + 1
    return [bytes(x) for x in pages]


def painted(cmap=None):
    """{(check, w): the picture's map as an array in the figure's box} for the model."""
    import numpy as np
    out = {}
    for (check, w, h), rows in split(cmap)[2].items():
        g = np.zeros((h, 8 * w), np.uint8)
        for (r, c), v in rows.items():
            g[r, 8 * c:8 * c + 8] = v
        out[check, w] = g
    return out


def load_colours():
    """The build's colour map ({}: the defaults)."""
    from . import coloursheet
    return coloursheet.load(rc.build_colours_path(COLOURS))


def colour_identity(peek):
    """What a paint file's keys mean: the figures of the game whose unpatched code these bytes are."""
    d = hashlib.md5()
    for k in sorted(T.sites):
        if k.startswith(('local.who.', 'local.call.')):
            d.update(bytes(peek(S(k) + i) for i in range(4)))
    return {'schema': 1, 'game': ENGINE, 'engine': ENGINE, 'keys': 'figure.part, one RRRGGGBB colour (3); picture.check.size.row.byte, eight entries', 'inputs': d.hexdigest(), 'geometry': None}


def recolour(nex, cmap):
    """A sprite build with the paint of cmap ({}: the defaults): the sprite palette and the paint pages, nothing else."""
    b = rc.banks(nex)
    prof = load_profile()['hooks']
    k = int(prof['syms']['figpal'], 16) - int(prof['syms']['setup'], 16)
    setup = bytearray.fromhex(prof['setup'])
    if not {STUB_BANK, CODE_PAGE // 2, *PAINT_BANKS} <= set(b):
        raise ValueError('not a sprite build of this game')
    stub, code = bytearray(b[STUB_BANK]), b[CODE_PAGE // 2]
    have = stub[SETUP_AT:SETUP_AT + len(setup)]
    if have[:k] != setup[:k] or have[k + 256:] != setup[k + 256:] or code[:0x2000][:len(prof['page']) // 2] != bytes.fromhex(prof['page']):      # not-address
        raise ValueError('not this version\'s sprite build (its code differs)')
    stub[SETUP_AT + k:SETUP_AT + k + 256] = split(cmap)[0]
    pages = paint_pages(cmap)
    new = {STUB_BANK: bytes(stub), CODE_PAGE // 2: code[:0x2000] + pages[0]}       # not-address
    new.update({x: pages[1 + 2 * i] + pages[2 + 2 * i] for i, x in enumerate(PAINT_BANKS)})
    out, changed = rc.splice(nex, new)
    return out, {'banks changed': changed}


def dress_figures(nex, rules):
    """A paint file's "figures" section (nexclash/figpaint): a figure's own palette entries and its outline flag, nothing else."""
    from . import figpaint
    b, syms = rc.banks(nex), load_profile()['hooks']['syms']
    at = SETUP_AT + int(syms['figpal'], 16) - int(syms['setup'], 16)
    stub, code = bytearray(b[STUB_BANK]), bytearray(b[CODE_PAGE // 2])
    old = default_palette()
    for i, name in enumerate(NAMES):
        for p, n in figpaint.rule_for(rules, name).items():
            entry = RECOLOUR['roles'][p]
            if p == 'outline':
                code[0x2000 + OUTL + i] = 255 * (n > 0)         # not-address: the outline flags in the first paint page
            if n:                           # the part's entry takes the colour that entry n has, or its own again
                stub[at + 16 * i + entry] = old[16 * i + entry] if n == entry else stub[at + 16 * i + n]
    return rc.splice(nex, {STUB_BANK: bytes(stub), CODE_PAGE // 2: bytes(code)})[0]


def load_profile():
    return enginekit.load_profile(ENGINE)


def is_the_rocky_horror_show(snap):
    return bool(getattr(snap, 'is128', False) or getattr(snap, 'machine', '') == '128K') and T.accepts(snap)


def _bank_of(a):
    """(bank, offset) of a game address; the game keeps bank 0 at 0xC000."""
    if not BANK <= a < 0x10000:         # not-address: the size of the address space
        raise ValueError('site %04X is not in RAM' % a)
    return {1: 5, 2: 2, 3: 0}[a >> 14], a & (BANK - 1)


class Patch:
    name = 'The Rocky Horror Show: the figures as hardware sprites'
    uses_printer_buffer = True
    keep_printer_buffer = True          # 0x5B00-0x5BFF is read by the game: the snapshot's bytes stay
    hook_page_data = b''
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin, outside game memory
    tail_addr = TAIL_ADDR
    hooks = True

    def __init__(self, cmap=None):
        self.sites, self.extra_banks, self.stub_extra = [], {}, b''
        self.prof = load_profile()['hooks']
        self.syms = {k: int(v, 16) for k, v in self.prof['syms'].items()}
        if not self.hooks:
            self.setup_call = None
            return
        setup = bytearray.fromhex(self.prof['setup'])
        k = self.syms['figpal'] - self.syms['setup']
        cmap = load_colours() if cmap is None else cmap
        self.palette, self.outlined, _ = split(cmap)
        self.painted = painted(cmap)
        setup[k:k + 256] = self.palette
        self.stub_extra = bytes(setup)
        self.ram = bytearray(8192)
        page = bytes.fromhex(self.prof['page'])
        self.ram[:len(page)] = page
        self.paint = paint_pages(cmap)
        self.extra_banks = {CODE_PAGE // 2: bytes(self.ram) + self.paint[0]}
        self.extra_banks.update({x: self.paint[1 + 2 * i] + self.paint[2 + 2 * i] for i, x in enumerate(PAINT_BANKS)})
        for name, (sym, op, n) in SITES.items():
            self.sites.append((S(name), T.expected(name)[:n], bytes((op,)) + zt.w16(self.syms[sym])))
        self.sites.append((LIFT_OR + 1, T.expected('local.lift.or')[1:2], b'\0'))               # OR (HL) -> NOP: the hero stays out of the strip
        table = T.expected('local.irq.table')
        self.sites.append((S('local.irq.table'), table, bytes((S('local.vector.new') & 255,)) * len(table)))
        for name, key in (('local.free.a', 'vena'), ('local.free.b', 'venb')):
            new = bytes.fromhex(self.prof[key])
            self.sites.append((S(name), bytes(len(new)), new))

    def apply(self, snap):
        if not snap.is128 or [x for x in T.check(snap) if x[0] != 'machine']:
            raise ValueError('Not the supported snapshot of The Rocky Horror Show: %s' % ([x for x in T.check(snap) if x[0] != 'machine'][:3],))
        banks = {i: bytearray(snap.banks[i]) for i in snap.banks}
        for a, old, new in self.sites:
            b, at = _bank_of(a)
            if bytes(banks[b][at:at + len(old)]) != old:
                raise ValueError('Original bytes differ at %04X' % a)
            banks[b][at:at + len(new)] = new
        snap.banks = type(snap.banks)((i, bytes(banks[i])) for i in banks)


class PlainPatch(Patch):
    name = 'The Rocky Horror Show, plain conversion'
    hooks = False


def build(source, destination, patch=None):
    p = patch or Patch()
    zt.convert(str(source), str(destination), TAIL_ADDR, True, quiet=True, patch=p)
    return p


# ----------------------------------------------------------------------------------------------------------- the model
# What the figures must look like, made here from the caller's address, the routine word and the picture bytes in the
# ORIGINAL's memory (numpy; nothing of it comes from the hooks).
FRAME_T, T_LINE = 70908, 228            # 128K timing
PACE = 0.96, 1.02                       # the build's pace in the simulator's clock, against the original's
FAST = 6.5                              # 28 MHz's real factor with the read wait states (hooklib.NextModel)
LINES = 128                             # lines of the picture
DEAD = 64                               # stack bytes below SP a hook may leave different
SCRATCH = (0xB6AB, 0xB82B)              # not-address: the plotter's own shift buffer, filled before it is read
ROUTINE, HERO, LIFT_PLACE, LIFT_HERO = (S(k) for k in ('local.figure.routine', 'local.hero.record', 'local.lift.place', 'local.lift.hero'))
LIFT_PICTURE = S('local.lift.picture') + 1
WHO = {S('local.call.' + k) + 3: r for k, r in (('people', None), ('bolt', 8), ('syringe', 9), ('disc', 10), ('mushroom', 11), ('second.mushroom', 11))}
ROLES = {S('local.who.' + k): r for k, r in (('hero', 0), ('bare_hero', 0), ('partner', 1), ('still_partner', 1), ('high_hair', 2), ('short_hair', 3),
                                             ('strong', 4), ('long_dress', 5), ('hunched', 6), ('bike', 7))}
SIZES = ((1, 8), (2, 32), (3, 32), (3, 24), (4, 32), (5, 32))
MAX_FIG, POOL_LEN = 12, 0x6C0            # not-address: what a pass's list and its planes hold


def bits(b, w):
    import numpy as np
    return np.unpackbits(np.frombuffer(bytes(b), np.uint8).reshape(-1, w), axis=1).astype(bool)


def look(ink, mask, outlined=True):
    """The palette entries of a figure's dots: 0 nothing, 1 a line, 2 inside, 3 the outline; and the dots left out on purpose (the
    paper rim)."""
    import numpy as np
    out = np.pad(mask & ~ink, 1, constant_values=True)
    near = np.zeros_like(out)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            near |= np.roll(np.roll(out, dy, 0), dx, 1)
    body = ink | (~mask & ~near[1:-1, 1:-1])
    v = np.where(body, np.where(ink, LINES_, INSIDE), 0).astype(np.uint8)
    if outlined:
        p = np.pad(body, 1)
        ring = (np.roll(p, 1, 0) | np.roll(p, -1, 0) | np.roll(p, 1, 1) | np.roll(p, -1, 1))[1:-1, 1:-1] & ~body
        v[ring] = OUTLINE
    return v, ~mask & ~ink & ~body


class Pass:
    """One pass of the original as the build must show it: figures and pieces in the game's order."""
    def __init__(self, outlined=OUTLINED, painted=None):
        self.outlined, self.painted = outlined, painted or {}
        self.pool, self.text = 0, False
        self.behind = {}                # the hero in the lift: the room's own bytes behind him
        self.items = []                 # ('f', role, x, y, values, rim, ink, mask) or ('p', x, y, ink, mask)

    def figure(self, role, x, y, ink, mask):
        import numpy as np
        w = ink.shape[1] // 8
        paint = self.painted.get((check_of(np.packbits(ink, axis=1).tobytes(), w), w))
        if w == 1:                      # the 8 x 8 picture fills its box: one dot in and down in a 16 x 16 one
            big, x, y = [np.full((16, 16), k) for k in (False, True)], x - 1, y - 1
            big[0][1:9, 1:9], big[1][1:9, 1:9] = ink, mask
            ink, mask = big
            if paint is not None:
                paint = np.pad(paint, ((1, 7), (1, 7)))
        v, rim = look(ink, mask, self.outlined >> role & 1)
        if paint is not None:
            v = np.where((v > 0) & (paint > 0), paint, v)
        self.items.append(['f', role, x, y, v.copy(), rim, ink, mask])

    def piece(self, x, y, ink, mask):
        cover = ink | ~mask
        for it in self.items:
            if it[0] == 'f':
                _, _, fx, fy, v = it[:5]
                for r, c in zip(*cover.nonzero()):
                    yy, xx = y + r - fy, x + c - fx
                    if 0 <= yy < v.shape[0] and 0 <= xx < v.shape[1]:
                        v[yy, xx] = 0
        self.items.append(['p', x, y, ink, mask])

    def figures(self):
        return [it for it in self.items if it[0] == 'f']

    def layer(self):
        """{(x, y): role * 16 + value} inside the clip window, the figure plotted last in front."""
        out = {}
        for _, role, x, y, v, *_ in self.figures():
            for r, c in zip(*v.nonzero()):
                if 8 <= x + c < 248 and 0 <= y + r < LINES:
                    out[(int(x + c), int(y + r))] = role * 16 + int(v[r, c])
        return out


def screen_at(y):
    """Offset of a line in the screen layout."""
    return (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2


def picture(mem, a, w, h):
    return bits(mem[a:a + w * h], w), bits(mem[a + w * h:a + 2 * w * h], w)


# ----------------------------------------------------------------------------------------------------------- verify
class View:
    """64K as the patched game sees it: game RAM with the sites changed, the hook page over the ROM while it is mapped."""
    def __init__(self, mem, code, paint):
        self.mem, self.code, self.paint, self.model, self.romw = bytearray(mem), code, paint, None, 0

    def __len__(self):
        return 0x10000                  # not-address: the size of the address space

    def __getitem__(self, a):
        if isinstance(a, slice):
            return bytes(self[i] for i in range(*a.indices(0x10000)))      # not-address
        if a >= BANK:
            return self.mem[a]
        page = self.model.nr.get(0x51 if a >= 0x2000 else 0x50, 255)
        if a >= 0x2000 and page == CODE_PAGE:
            return self.code[a - 0x2000]
        if a < 0x2000 and CODE_PAGE < page <= CODE_PAGE + len(self.paint):
            return self.paint[page - CODE_PAGE - 1][a]
        return 0xFF

    def __setitem__(self, a, v):
        if a >= BANK:
            self.mem[a] = v
        elif a >= 0x2000 and self.model.nr.get(0x51, 255) == CODE_PAGE:
            self.code[a - 0x2000] = v
        else:
            self.romw += 1


class Model(hooklib.NextModel):
    """hooklib's Next with the sprite state kept between hooks."""
    def __init__(self, sim, st, speed=0):
        super().__init__(sim, speed, t_line=T_LINE, lines=311, fast=FAST)
        self.real = st.real
        self.nr[0x50] = self.nr[0x51] = 255
        self.pattern, self.attrs, self.io = st.pattern, st.attrs, []

    def write_port(self, regs, port, v, *args):
        if port in (hwaddr.PORT_NEXT_REG_SELECT, hwaddr.PORT_NEXT_REG_DATA, hwaddr.PORT_SPRITE_SLOT) or port & 255 in (0x5B, 0x57):
            super().write_port(regs, port, v, *args)
        else:
            self.io.append((port, v))


class State:
    """What persists between hooks: the hook page, the veneers' RAM, the sprites, the clock."""
    def __init__(self, patch):
        self.code = bytearray(patch.ram)
        self.free = {a: bytearray(new) for a, old, new in patch.sites if a in (S('local.free.a'), S('local.free.b'))}
        self.pattern = bytearray(BANK)
        self.attrs = [[0] * 5 for _ in range(128)]
        self.real = 0.0


def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


def flat(sim):
    m = sim.memory
    banks = getattr(m, 'banks', None)
    if banks is not None:
        return bytes(BANK) + bytes(banks[5]) + bytes(banks[2]) + bytes(banks[m.o7ffd & 7])
    return bytes(m[a] for a in range(0x10000))              # not-address


def patched(mem, patch, st):
    p = bytearray(mem)
    for a, old, new in patch.sites:
        p[a:a + len(new)] = st.free[a] if a in st.free else new
    return p


def stub_handler(R, v, m):
    """The game's interrupt handler for the build's side: its paging (the write to 0x7FFD puts the ROM back), 20 lines, EI, RET."""
    m.nr[0x50] = m.nr[0x51] = 255
    m.real += 20 * T_LINE
    R[24], R[12], R[26] = v[R[12]] | v[R[12] + 1] << 8, R[12] + 2, 1


def run_hook(patch, st, mem, regs, stop_pc, stop_sp, speed=0, limit=400000, interrupts=()):
    """The patched code from regs to stop_pc with SP stop_sp. interrupts: instruction counts after which one comes.
    -> (registers, view, model, real T at 3.5 MHz, handler speeds seen)."""
    v = View(patched(mem, patch, st), st.code, patch.paint)
    s = simpool.machine(_rw(), v, list(regs), 'rhs-hook')
    m = v.model = Model(s, st, speed)
    R, ops, t0, n, seen = s.registers, s.opcodes, m.now(), 0, []
    interrupts = set(interrupts)
    while n == 0 or R[24] != stop_pc or R[12] != stop_sp:
        if n in interrupts and R[26]:
            R[12] = R[12] - 2 & 0xFFFF
            v[R[12]], v[R[12] + 1] = R[24] & 255, R[24] >> 8
            R[24], R[26] = v[S('local.irq.table')] * 257, 0
        if R[24] == IRQ:
            seen.append((m.nr[7] if m.nr[0x50] == 255 and m.nr[0x51] == 255 else 'with a page of ours', list(R)))
            stub_handler(R, v, m)
        else:
            ops[v[R[24]]]()
        n += 1
        if n > limit:
            raise AssertionError('the hook did not reach %04X (at %04X)' % (stop_pc, R[24]))
    st.real = m.now()
    for a in st.free:
        st.free[a][:] = v.mem[a:a + len(st.free[a])]
    return list(R), v, m, m.now() - t0, seen


def run_original(mem, regs, stop_pc, stop_sp, limit=400000):
    from skoolkit.simulator import Simulator
    s = simpool.machine(Simulator, bytearray(mem), list(regs), 'rhs-ref', copy=True)
    R, ops, m, n = s.registers, s.opcodes, s.memory, 0
    while n == 0 or R[24] != stop_pc or R[12] != stop_sp:
        ops[m[R[24]]]()
        n += 1
        if n > limit:
            raise AssertionError('the original did not reach %04X (at %04X)' % (stop_pc, R[24]))
    return list(R), bytes(m), R[25] - regs[25]


def sprites(attrs, pattern, problems):
    """{(x, y): palette offset * 16 + value} of the shown sprites inside the clip window, the highest number in front."""
    out = {}
    for n in range(128):
        a = attrs[n]
        if not a[3] & 0x80:
            continue
        if not (a[3] & 0x40 and a[4] & 0x80) or a[4] & 0x3F or a[2] & 0x0E:
            problems.append('sprite %d: not a plain 4-bit one' % n)
        x0, y0 = (a[0] | (a[2] & 1) << 8) - 32, a[1] - 32
        at = (a[3] & 63) << 8 | (a[4] & 0x40) << 1
        for py in range(16):
            for px in range(16):
                v = pattern[at + py * 8 + px // 2] >> (0 if px & 1 else 4) & 15
                if v and 8 <= x0 + px < 248 and 0 <= y0 + py < LINES:
                    out[(x0 + px, y0 + py)] = (a[2] >> 4) * 16 + v
    return out


class Checker:
    """Follows the original event by event; every hook runs from the original's own state at its site."""
    def __init__(self, patch, st=None):
        self.p, self.st = patch, st or State(patch)
        self.c, self.ex = Counter(), defaultdict(list)
        self.now, self.pass_, self.strip = None, None, None
        self.wait, self.want, self.shown = 0, {}, {}            # interrupts until the made set is shown, it, the set on show
        self.off, self.clean = 0, None
        self.last = None                                        # the layer of the pass before
        self.tag = ''

    def new_pass(self):
        return Pass(self.p.outlined, self.p.painted)

    def fail(self, key, detail=''):
        self.c[key + '!'] += 1
        if len(self.ex[key]) < 5:
            self.ex[key].append('%s %s' % (self.tag, detail))

    def v(self, name, n=1):
        a = self.p.syms[name] - 0x2000
        return int.from_bytes(self.st.code[a:a + n], 'little')

    def both(self, kind, mem, regs, to, sp, skip=(), same_ram=False, bmem=None, orig=True, **kw):
        """The original and the build from one state to `to`. same_ram: the build must leave all game RAM as it was."""
        t0 = self.st.real
        want, omem, t_orig = run_original(mem, regs, to, sp) if orig else (None, None, 0)
        got, v, m, t, seen = run_hook(self.p, self.st, bmem or mem, regs, to, sp, **kw)
        self.c['hooks run: ' + kind] += 1
        if want:
            if kw.get('interrupts'):
                skip = tuple(skip) + (15,)                      # an interrupt behind the hook's LD R,A counts on, as in the original
            bad = [i for i in CMP if i not in skip and (bool(want[i]) != bool(got[i]) if i == 26 else want[i] != got[i])]
            if bad:
                self.fail('registers differ, ' + kind, [(i, want[i], got[i]) for i in bad[:6]])
        exp = patched(bmem or mem if same_ram or not orig else omem, self.p, self.st)
        sp_ = got[12]
        exp[sp_ - DEAD:sp_] = v.mem[sp_ - DEAD:sp_]
        if v.mem[BANK:] != exp[BANK:]:
            d = [a for a in range(BANK, 0x10000) if v.mem[a] != exp[a]]     # not-address
            self.fail('RAM differs, ' + kind, (len(d), ['%04X' % a for a in d[:6]]))
        if m.nr[0x51] != 255 or m.nr[0x50] != 255:
            self.fail('the page is left in the ROM\'s place', kind)
        if m.nr[7] != kw.get('speed', 0):
            self.fail('the speed is not back', kind)
        if m.io or v.romw:
            self.fail('a stray write', (kind, m.io[:3], v.romw))
        if v.code[self.p.syms['v_busy'] - 0x2000] or v.code[self.p.syms['v_win'] - 0x2000]:
            self.fail('the hook is left open', kind)
        for k, n in m.c.items():
            if k.endswith('!'):
                self.fail(k[:-1], (kind, n))
        for sp_seen, _ in seen:
            if sp_seen != kw.get('speed', 0):
                self.fail('the game\'s interrupt handler runs at another speed', kind)
        self.st.real, self.omem = t0 + t, omem
        return want, got, omem, v, m, t_orig, t

    def cells(self, before, orig, built):
        """The 8 x 8 cells of the picture a figure's plot changes: in the original, and in the build (none)."""
        import numpy as np
        at = lambda m: np.frombuffer(bytes(m[BUFFER:BUFFER + 0x1000]), np.uint8).reshape(2, 8, 256)       # not-address
        b = at(before)
        self.c['visible cells checked'] += 512                  # not-address: cells
        self.c['visible cells original'] += int((at(orig) != b).any(axis=1).sum())
        self.c['visible cells figure'] += int((at(built) != b).any(axis=1).sum())

    # ---- the events
    def pass_begins(self, mem, regs, **kw):
        self.last, self.pass_, self.clean = self.pass_ or self.new_pass(), self.new_pass(), None
        return self.both('a pass begins', mem, regs, PASS + 3, regs[12], **kw)[5:]

    def plot(self, mem, regs, **kw):
        sp = regs[12]
        ret = mem[sp] | mem[sp + 1] << 8
        x, y, w, h, a = regs[3], regs[2], regs[5], regs[4], regs[6] << 8 | regs[7]
        role = WHO.get(ret, -1)
        if role is None:
            role = ROLES.get(mem[ROUTINE] | mem[ROUTINE + 1] << 8, -1)
        ps = self.pass_ = self.pass_ or self.new_pass()
        self.room_clean(mem)
        need = 2 * ((w + 1) // 2 * 2) * ((h + 15) // 16 * 16)
        fits = len(ps.figures()) < MAX_FIG and ps.pool + need <= POOL_LEN
        if role >= 0 and (w, h) in SIZES and fits:
            ps.pool += need
            ps.figure(role, x, y, *picture(mem, a, w, h))
            self.c['figures'] += 1
            self.c['figures: ' + FIGURES[role][1]] += 1
            r = self.both('a figure', mem, regs, ret, sp + 2, skip=(0, 1, 16, 17, 22, 23), same_ram=True, **kw)
            t_orig, t = r[5:]
            self.cells(mem, r[2], r[3].mem)
            if y + h > LINES:
                self.c['figures past the last line'] += 1
            self.c['figure windows'] += 1
            return t_orig, t
        if ps.figures():
            ps.piece(x, y, *picture(mem, a, w, h))
        else:                           # before the first figure: a part of the room, also when the game builds the room anew
            self.clean = None
        self.c['pieces of the room'] += 1
        if role >= 0 and fits:
            self.fail('a figure drawn as a piece of the room', (role, w, h))
        return self.both('a piece of the room', mem, regs, PLOT + 4, sp, skip=(1,), **kw)[5:]

    def made(self, m, layer, late):
        """The set the hook has just made (its attribute table and the patterns) against the model's."""
        c, problems = self.c, []
        k, at = self.v('v_k'), self.p.syms['a_tab'] - 0x2000
        table = [list(self.st.code[at + 5 * i:at + 5 * i + 5]) for i in range(k)] + [[0] * 5] * (128 - k)
        got = sprites(table, self.st.pattern, problems)
        if got != layer or problems:
            d = set(got.items()) ^ set(layer.items())
            self.fail('the sprites differ from the figures', (len(d), sorted(d)[:3], problems[:2]))
        c['sprite dots compared'] += len(layer)
        c['most sprites'] = max(c['most sprites'], k)
        self.wait, self.want, self.table = self.v('v_pend'), layer, table
        if not self.wait:
            self.shown = layer
        if self.wait != late:
            self.fail('the sprites change at the wrong interrupt', (self.wait, late))

    def late(self, m):
        """1 when the beam is above line 103 of the picture or behind the interrupt's line at the end of the hook, else 2."""
        line = int(self.st.real // T_LINE) % 311
        return (line - 103) % 311 >= 145, line                  # not-address: lines

    def copy(self, mem, regs, at, **kw):
        ps = self.pass_ = self.pass_ or self.new_pass()
        r = self.both('the copy to the screen', mem, regs, at + 3, regs[12], **kw)
        first, line = self.late(r[4])
        p = self.v('v_pend')
        if kw.get('interrupts'):                                # one may have come after the set was made
            first = None
        self.made(r[4], ps.layer(), p if first is None or min((line - 103) % 311, (line - 248) % 311) < 8 else 1 if first else 2)
        if at == BOX:
            ps.text = True              # the speech box's words are printed into the buffer: not in the model
        if at == COPY and not ps.text:
            self.room_clean(mem)
            self.compose(mem, ps)
        self.c['copies'] += 1
        return r[5:]

    def compose(self, mem, ps):
        """The original's buffer against the room without figures and the sprites: every dot, one bit each. A dot may differ only
        where the figure's paper rim was left out or its outline added."""
        import numpy as np
        if self.clean is None:
            return
        rows = np.array([screen_at(y) for y in range(LINES)])[:, None] + np.arange(32)
        orig = np.unpackbits(np.frombuffer(bytes(mem[BUFFER:BUFFER + 0x1000]), np.uint8)[rows], axis=1).astype(bool)
        new = np.unpackbits(np.frombuffer(bytes(self.clean), np.uint8)[rows], axis=1).astype(bool)
        free = np.zeros_like(new)
        fig = np.zeros_like(new)
        for it in ps.items:
            if it[0] == 'p':
                _, x, y, ink, mask = it
                for r in range(ink.shape[0]):
                    n = min(ink.shape[1], 256 - x)
                    if y + r < LINES:
                        new[y + r, x:x + n] = new[y + r, x:x + n] & mask[r, :n] | ink[r, :n]
                        free[y + r, x:x + n] &= mask[r, :n] & ~ink[r, :n]
                continue
        for _, role, x, y, v, rim, ink, mask in ps.figures():
            for r in range(v.shape[0]):
                if y + r >= LINES or y + r < 0:
                    continue
                for q in range(v.shape[1]):
                    X = x + q
                    if X > 255:
                        continue
                    if v[r, q]:
                        new[y + r, X] = ink[r, q]
                        fig[y + r, X] = True
                        free[y + r, X] = bool(mask[r, q] and not ink[r, q])                # the added outline
                    elif rim[r, q]:
                        free[y + r, X] = True
        d = (orig != new) & ~free
        d[:, :8] = d[:, 248:] = False
        if d.any():
            y, x = d.nonzero()
            self.fail('the picture differs from the original\'s', (int(d.sum()), int(x[0]), int(y[0])))
        self.c['picture dots compared'] += int(d.size)
        self.c['figure dots on the picture'] += int(fig.sum())

    def lift(self, mem, regs, at, **kw):
        """The lift drawn: the build's strip holds no hero (self.strip)."""
        bmem = bytearray(mem)
        inside = mem[LIFT_HERO]
        if inside and self.strip:
            a, clean = self.strip
            bmem[a:a + len(clean)] = clean
        self.c['lift drawn' + (' with the hero' if inside else '')] += 1
        want, omem, t_orig = run_original(mem, regs, at + 3, regs[12])
        _, clean_mem, _ = run_original(bmem, regs, at + 3, regs[12])
        r = self.both('the lift', bmem, regs, at + 3, regs[12], **kw)
        if inside:
            room, place = mem[HERO], mem[LIFT_PLACE]
            if room == 7:
                x, y, lo, hi = 168, place + 56, 0, 32 - place
            else:
                x, y, lo, hi = 176, place - 40, max(0, 48 - place), 32
            self.man_in(mem, clean_mem, x, y, lo, hi)
        return t_orig, r[6]

    def man_in(self, mem, clean, x, y, lo, hi):
        import numpy as np
        a = mem[LIFT_PICTURE] | mem[LIFT_PICTURE + 1] << 8
        ink, mask = picture(mem, a, 2, 32)
        ps = self.pass_ = self.new_pass()
        ps.figure(0, x, y, ink, mask)
        v, rim = ps.items[0][4], ps.items[0][5]
        for r in range(32):
            if not lo <= r < hi:
                v[r] = 0
                rim[r] = False
                continue
            o = BUFFER + screen_at(y + r) + x // 8
            line = bits(clean[o:o + 2], 2)[0]
            v[r][line] = 0
            rim[r] |= ~line & ~ink[r]
            ps.behind[o - BUFFER] = clean[o:o + 2]
        self.c['the hero in the lift'] += 1

    def man(self, mem, regs, **kw):
        want, omem, t_orig = run_original(mem, regs, MAN + 3, regs[12])
        bmem = mem
        r = self.both('the hero over the lift\'s door', bmem, regs, MAN + 3, regs[12], skip=(0, 1), same_ram=True, **kw)
        self.man_in(mem, mem, 8 * regs[3], 8 * regs[2], 0, 32)
        return t_orig, r[6]

    def simple(self, kind, mem, regs, to, **kw):
        return self.both(kind, mem, regs, to, regs[12], **kw)[5:]

    def interrupt(self, mem, regs, **kw):
        """v_int in place of the vector's JP: SP holds where the game goes on."""
        sp = regs[12]
        ret = mem[sp] | mem[sp + 1] << 8
        regs = list(regs)
        regs[24], regs[26] = self.p.sites[-3][2][0] * 257, 0
        before = [list(a) for a in self.st.attrs]
        r = self.both('an interrupt', mem, regs, ret, sp + 2, orig=False, **kw)
        got = r[1]
        if [i for i in CMP if i not in (12, 15, 24, 26) and got[i] != regs[i]] or not got[26]:
            self.fail('an interrupt changes registers', [(i, regs[i], got[i]) for i in CMP if got[i] != regs[i]][:4])
        if self.off:
            self.off -= 1
            if not self.off:
                self.shown = {}
        if self.wait:
            self.wait -= 1
            if not self.wait:
                self.shown = self.want
                if self.st.attrs[:len(self.table)] != [t if t[3] else a for t, a in zip(self.table, self.st.attrs)]:
                    self.fail('the attributes are not the table\'s')
                self.c['sprite changes'] += 1
        bad = []
        if sprites(self.st.attrs, self.st.pattern, bad) != self.shown or bad:
            self.fail('the sprites on show are not the ones expected', bad[:2])
        return r[6]

    def room_clean(self, mem):
        """The buffer before the pass's first plot: the room without figures."""
        if self.clean is None:
            self.clean = bytearray(mem[BUFFER:CLEAN])
            for o, b in self.pass_.behind.items():
                self.clean[o:o + 2] = b

    def lift_or(self, mem, regs, **kw):
        """The hero enters the lift: the original ORs him into the strip, the build leaves the strip as it is."""
        a = mem[LIFT_PICTURE + 3] | mem[LIFT_PICTURE + 4] << 8
        self.strip = (a, bytes(mem[a:a + 96]))                  # not-address: 32 rows of 3 bytes
        sp = regs[12]
        r = self.both('the hero enters the lift', mem, regs, mem[sp] | mem[sp + 1] << 8, sp + 2, same_ram=True, **kw)
        return r[5:]

    def room(self, mem, regs, **kw):
        r = self.simple('a new room\'s picture', mem, regs, ROOM + 3, **kw)
        self.pass_, self.clean, self.wait, self.off = self.new_pass(), None, 0, self.off or 2
        return r

    def gone(self, mem, regs, at, **kw):
        r = self.simple('the picture ends', mem, regs, at + 4, **kw)
        self.wait, self.off, self.shown = 0, 0, {}
        if any(a[3] & 0x80 for a in self.st.attrs):
            self.fail('a sprite left on show at the end of the picture')
        return r

    def end(self, mem, regs, **kw):
        r = self.both('the last line of text', mem, regs, END + 3, regs[12], **kw)
        self.pass_ = self.last or self.new_pass()
        for it in self.pass_.figures():
            for row in range(48, 56):                           # not-address: lines
                if 0 <= row - it[3] < it[4].shape[0]:
                    it[4][row - it[3]] = 0
        if self.pass_.items:
            self.made(r[4], self.pass_.layer(), 1 if self.late(r[4])[0] else 2)
        return r[5:]


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the recording; at every hooked site the original's own state goes to the original's instructions and to the build's.
    -> (Counter, examples[, states]); failure keys end in '!'."""
    from .rzx import trace
    ck = Checker(patch)
    c, st, frame, last = ck.c, ck.st, [0], [None]
    states, pace = defaultdict(list), dict(orig=0.0, build=0.0, n=0, at=None, worst=0.0)
    OR = LIFT_PICTURE - 1
    TO = {PASS: ck.pass_begins, PLOT: ck.plot, COPY: lambda m, r: ck.copy(m, r, COPY), BOX: lambda m, r: ck.copy(m, r, BOX), ROOM: ck.room,
          DEATH: lambda m, r: ck.gone(m, r, DEATH), PAGES: lambda m, r: ck.gone(m, r, PAGES), END: ck.end, LIFT4: lambda m, r: ck.lift(m, r, LIFT4),
          LIFT7: lambda m, r: ck.lift(m, r, LIFT7), MAN: ck.man, OR: ck.lift_or}

    def on_frame_end(sim):
        frame[0] += 1

    def on_pc(pc, sim):
        regs = list(sim.registers)
        now = frame[0] * FRAME_T + regs[25]
        ck.tag = 'frame %d, %04X:' % (frame[0], pc)
        mem = flat(sim)
        if last[0] is not None and now > last[0]:
            st.real += now - last[0]
            last[0] = now
        if pc == IRQ:
            st.real -= 20 * T_LINE                              # the stand-in for the handler: its own time is in the original's
            ck.interrupt(mem, regs)
            return
        if pc == PASS:
            if pace['at'] and now - pace['at'][0] < 900000:     # not-address: T: a pass that only plays
                o, b = now - pace['at'][0], st.real - pace['at'][1]
                pace['orig'], pace['build'], pace['n'] = pace['orig'] + o, pace['build'] + b, pace['n'] + 1
            pace['at'] = (now, st.real)
        if collect:
            key = pc
            if pc == PLOT:
                sp = regs[12]
                key = (pc, mem[sp] | mem[sp + 1] << 8, mem[ROUTINE] | mem[ROUTINE + 1] << 8)
            if len(states[key]) < collect:
                states[key].append((pc, regs, mem, bytes(st.code), bytes(st.pattern), [list(a) for a in st.attrs]))
        t_orig, t = TO[pc](mem, regs)
        last[0] = now + t_orig
        if progress and pc == PASS and pace['n'] % 200 == 0:
            progress(frame[0], pace['n'])

    frames, err = trace(str(rzx_path), set(TO) | {IRQ}, on_pc, stop, on_frame_end=on_frame_end)
    c['frames'] = frames
    if err:
        ck.fail('the recording lost sync', str(err)[:200])
    if pace['n']:
        c['passes timed'] = pace['n']
        ck.ex['pace'].append(round(pace['orig'] / pace['build'], 4))
        if not PACE[0] <= ck.ex['pace'][0] <= PACE[1]:
            ck.fail('the pace is off', ck.ex['pace'][0])
    return (c, dict(ck.ex), dict(states)) if collect else (c, dict(ck.ex))


# ----------------------------------------------------------------------------------------------------- unit cases
# states verify collected: (pc, registers, 64K, code page, patterns, attributes)
NEG_STOP = 1200
UNIT_PLACES = ((40, 16), (81, 40), (122, 57), (163, 90), (204, 100), (13, 63), (6, 5), (231, 110))    # x, line: every dot place, both thirds, the edges


def _room(patch, states):
    """A checker and the original's memory and registers at a pass's first plot."""
    got = [x for k, v in states.items() if isinstance(k, tuple) and k[0] == PLOT for x in v]
    if not got:
        raise AssertionError('no plot was collected')
    return got[0][1], got[0][2]


def _begin(patch, regs, mem, k=0):
    ck = Checker(patch)
    r = list(regs)
    r[24] = PASS
    ck.pass_begins(mem, r, speed=k)
    return ck


def _plot(ck, mem, regs, ret, routine, x, y, w, h, a, **kw):
    """One plot as the game calls it. -> the memory the original leaves"""
    m = bytearray(mem)
    m[ROUTINE], m[ROUTINE + 1] = routine & 255, routine >> 8
    r = list(regs)
    sp = r[12]
    m[sp], m[sp + 1] = ret & 255, ret >> 8
    r[24], r[2], r[3], r[4], r[5], r[6], r[7] = PLOT, y, x, h, w, a >> 8, a & 255
    n = len(ck.pass_.figures())
    ck.plot(bytes(m), r, **kw)
    return bytearray(ck.omem) if len(ck.pass_.figures()) > n else _piece_plotted(m, r)


def _piece_plotted(m, r):
    return bytearray(run_original(m, r, m[r[12]] | m[r[12] + 1] << 8, r[12] + 2)[1])


def _pictures(mem):
    """A test picture of every size, made here (no game data): a ring with lines in it, one dot from the edges."""
    import numpy as np
    out, a = {}, S('local.room.buffer') + 0x1000                # not-address: put into memory the cases do not use otherwise
    for w, h in SIZES:
        y, x = np.mgrid[0:h, 0:8 * w]
        e = 0 if w == 1 else 2
        body = (y >= e) & (y < h - e) & (x >= e) & (x < 8 * w - e) & ~((y > h // 2) & (abs(x - 4 * w) < w - 1))
        ink = body & ((x + 2 * y) % 5 == 0)
        mask = ~body
        out[w, h] = np.packbits(ink, axis=1).tobytes() + np.packbits(mask, axis=1).tobytes()
    return out


def unit_tests(patch, states, neg=True):
    """Cases the recording does not reach, or not often. -> Counter, failures end in '!'
    1. every figure size at eight places (all dot places, the edges, across the screen's thirds), each with a piece of the room over it and
       the copy, every role, at the four CPU speeds, the beam at 48 places of the frame; interrupts inside the hooks;
    2. more figures than a pass's list holds: the rest is drawn by the game as before;
    3. the hooks at the end of a picture and at a new room; the last line of text over the figures;
    4. an interrupt in the game's own code and with the hook page mapped."""
    regs, mem0 = _room(patch, states)
    c = Counter()
    pics = _pictures(mem0)
    rets = {r: k for k, r in WHO.items() if r is not None}
    who = {r: k for k, r in reversed(list(ROLES.items()))}
    people = next(k for k, r in WHO.items() if r is None)

    def take(ck, name):
        for k, v in ck.c.items():
            if k.endswith('!'):
                c['%s: %s' % (name, k)] += v
        for k, v in ck.ex.items():
            c['  %s: %s: %s' % (name, k, str(v[0])[:160])] += 1
        c[name + ': cases'] += 1
        return ck

    # 1
    n = 0
    for (w, h), data in pics.items():
        for i, (x, y) in enumerate(UNIT_PLACES):
            role = {(1, 8): 8, (3, 24): 9 + i % 3}.get((w, h), i % 8)
            while x + 8 * w + 8 > 256:                          # not-address: dots; the plotter would go round the edge
                x -= 8
            mem = bytearray(mem0)
            a = 0x7218                                          # not-address: the picture of the lift, not drawn in these cases
            mem[a:a + len(data)] = data
            ck = _begin(patch, regs, mem, i % 4)
            ck.st.real = FRAME_T * (5 + n / 48)                 # not-address: 48 places of the beam
            cuts = range(40 + 7 * i, 4000, 611) if i % 2 else ()        # not-address: instruction counts of the interrupts
            mem = _plot(ck, mem, regs, rets.get(role, people), who.get(role, 0), x, y, w, h, a, speed=i % 4, interrupts=cuts)
            b = a + 512
            ink, mask = bytes(0x3C if q & 1 else 0x81 for q in range(48)), bytes(0x81 if q % 3 else 0xFF for q in range(48))
            mem[b:b + 96] = ink + mask
            for dx, dy in ((8, 6), (-8, -4)):                   # one over its right part, one over its left and top
                mem = _plot(ck, mem, regs, S('local.call.people') + 0x100, 0, max(0, x // 8 * 8 + dx), max(0, y + dy), 3, 16, b, speed=i % 4, interrupts=cuts)
            r = list(regs)
            r[24] = COPY
            ck.copy(bytes(mem), r, COPY, speed=i % 4, interrupts=range(300, 9000, 977) if i % 2 else ())        # not-address
            for _ in range(2):
                ck.interrupt(bytes(mem), [PASS if q == 24 else v for q, v in enumerate(r)])
            take(ck, 'a figure of each size, cut by two pieces, shown')
            n += 1
    # 2
    mem = bytearray(mem0)
    a = 0x7218                                                  # not-address: a place of the test's own for a picture
    mem[a:a + 128] = pics[2, 32]
    ck = _begin(patch, regs, mem)
    for i in range(15):
        mem = _plot(ck, mem, regs, people, who[i % 8], 10 + 15 * i, 20 + 5 * i, 2, 32, a)
    r = list(regs)
    r[24] = COPY
    ck.copy(bytes(mem), r, COPY)
    if len(ck.pass_.figures()) != MAX_FIG:
        c['a full list: not %d figures!' % MAX_FIG] += 1
    take(ck, 'a full list')
    # 3
    for at, to in ((DEATH, 'gone'), (PAGES, 'gone'), (ROOM, 'room'), (END, 'end')):
        for k in range(4):
            mem = bytearray(mem0)
            mem[a:a + 128] = pics[2, 32]
            ck = _begin(patch, regs, mem, k)
            for i in range(3):
                mem = _plot(ck, mem, regs, people, who[i * 3], 30 + 60 * i, 26 + 11 * i, 2, 32, a)
            r = list(regs)
            r[24] = COPY
            ck.copy(bytes(mem), r, COPY)
            for _ in range(2):
                ck.interrupt(bytes(mem), [PASS if q == 24 else v for q, v in enumerate(r)])
            r[24] = PASS
            ck.pass_begins(bytes(mem), r, speed=k)
            r[24] = at
            getattr(ck, to)(*((bytes(mem), r) + ((at,) if to == 'gone' else ())), speed=k)
            for _ in range(3):
                ck.interrupt(bytes(mem), [PASS if q == 24 else v for q, v in enumerate(r)])
            if to != 'end' and any(q[3] & 0x80 for q in ck.st.attrs):
                c['the picture ends: sprites still on show!'] += 1
            take(ck, 'the picture ends at %04X' % at)
    # 4
    for k in range(4):
        ck = _begin(patch, regs, mem0)
        r = list(regs)
        r[24] = PASS
        ck.interrupt(mem0, r, speed=k)
        take(ck, 'an interrupt in the game\'s code')
    # the states of the recording at the other three speeds
    for key, v in states.items():
        pc = key[0] if isinstance(key, tuple) else key
        if pc not in (PLOT, PASS, ROOM, DEATH, PAGES, LIFT4, LIFT7, MAN):
            continue
        for k in (1, 2, 3):
            ck = Checker(patch)
            _, rg, mm, *_ = v[0]
            to = {PASS: ck.pass_begins, PLOT: ck.plot, ROOM: ck.room, MAN: ck.man}.get(pc)
            if to:
                to(mm, rg, speed=k)
            elif pc in (DEATH, PAGES):
                ck.gone(mm, rg, pc, speed=k)
            elif not mm[LIFT_HERO]:
                ck.lift(mm, rg, pc, speed=k)
            take(ck, 'the recording\'s states at the other speeds')
    return c


# the broken builds: a routine made inert (symbol, new first bytes), or a change of its own
INERT = (
    ('a piece of the room does not cut the figures', 'cut', b'\xC9'),
    ('the figure window never waits', 'win_wait', b'\xC9'),
    ('the old sprites stay', 'hide', b'\xC9'),
    ('the new sprites are never shown', 'commit', b'\xC9'),
    ('the interrupt leaves the paint page out', 'int_out', b'\x3E\xFF\0'),
    ('the hero in the strong man\'s colour', 'role_tab', None),
)
NEGATIVE_NAMES = [n for n, _, _ in INERT] + ['no outline', 'R not moved on', 'the caller\'s speed not restored', 'the plotter left unhooked',
                                             'a painted picture wrong by one dot']


def negative_patches(patch):
    """-> {name: a Patch with that one fault}"""
    import copy
    out = {}

    def fresh(name):
        out[name] = p = copy.deepcopy(patch)
        p.ram, p.paint = bytearray(patch.ram), list(patch.paint)
        return p

    def swap(p, old, new):
        at = bytes(p.ram).index(old, p.syms['leave'] - 0x2000)
        p.ram[at:at + len(old)] = new

    for name, sym, new in INERT:
        p = fresh(name)
        a = p.syms[sym] - 0x2000
        if new is None:
            p.ram[a + 2] = 4                                    # not-address: the first entry's role
        else:
            p.ram[a:a + len(new)] = new
    p = fresh('no outline')
    p.paint[0] = p.paint[0][:OUTL] + bytes(16) + p.paint[0][OUTL + 16:]
    p = fresh('R not moved on')
    swap(p, b'\xED\x4F', b'\0\0')                             # LD R,A
    p = fresh('the caller\'s speed not restored')
    swap(p, b'\x3A' + zt.w16(p.syms['v_speed']) + b'\xED\x92\x07', bytes(6))
    p = fresh('the plotter left unhooked')
    p.sites = [x for x in p.sites if x[0] != PLOT]
    p = fresh('a painted picture wrong by one dot')
    b = bytearray(p.paint[0])
    b[0x10] ^= 0x10                                             # the table's place for one dot of B: a line
    p.paint[0] = bytes(b)
    for p in out.values():
        p.extra_banks = dict(p.extra_banks)
        p.extra_banks[CODE_PAGE // 2] = bytes(p.ram) + p.paint[0]
    return out


def run_negative(z80, name, rzx, stop, states):
    """A broken build through the replay and the unit cases: -> (name, the failure keys that caught it)."""
    broken = negative_patches(Patch())[name]
    try:
        c, _ = verify(broken, rzx, stop=stop)
        keys = [k for k, v in c.items() if k.endswith('!') and v]
        if not keys:
            keys = [k for k, v in unit_tests(broken, states).items() if k.endswith('!') and v]
    except AssertionError as e:
        keys = [str(e)[:80]]
    return name, keys


def paint_test(states):
    """A made-up paint file: one figure in several colours, its outline in green, another's taken away, a picture painted dot by dot; no
    assembling. The figures' cases must still hold. -> (the map, Counter)"""
    import numpy as np
    m = {'player': [0, 0, [0xE3] * 8], 'player.line': [0, 0, [0x03] * 8], 'player.outline': [0, 0, [0x1C] * 8],
         'player.4': [0, 0, [0xFC] * 8], 'long_dress.outline': [0, 0, [0] * 8, 255], 'motorbike.inside': [0, 0, [0xF0] * 8]}
    for (w, h), data in _pictures(None).items():
        ch = check_of(data[:w * h], w)
        for r in range(h):
            for b in range(w):
                m['picture.%04X.%dx%d.%d.%d' % (ch, w, h, r, b)] = [0, 0, [(r + b + i) % 13 + 3 if i % 4 else 0 for i in range(8)]]
    return m, unit_tests(Patch(m), states)


def boot_check(nex, source, patch):
    """The .nex booted in the Next model, with and without NEXLOAD's leftovers. -> problems"""
    from . import nextboot
    return [(nl,) + tuple(b) for nl in (False, True) for b in nextboot.check(str(nex), str(source), patch, tail=(TAIL_ADDR, TAIL_ADDR + 128), nexload=nl)]


def auto(a, z80, name, out, say):
    """nexclash.py auto: the plain conversion and the sprite build, each boot-checked; with --rzx the replay proof, the unit cases,
    a paint file's cases and the broken builds."""
    import concurrent.futures
    from pathlib import Path
    from . import runchecks, visiblecheck
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    md5 = lambda f: hashlib.md5(Path(f).read_bytes()).hexdigest()
    say('Game      : The Rocky Horror Show (CRL, 1985, 128K)')
    say('Engine    : %s; every figure left out of the game\'s plotter and shown as 4-bit hardware sprites made from its picture in memory, one '
        'fixed colour each; the plot\'s time waited out' % ENGINE)
    ok, files = True, {}
    for key, label, p in (('plain', 'Plain', PlainPatch()), ('sprites', 'Sprites', Patch())):
        files[key] = f = out / (name + ('.nex' if key == 'plain' else '_sprites.nex'))
        build(z80, f, p)
        bad = boot_check(f, z80, type(p)())
        ok = ok and not bad
        say('%-10s: %s  %s  boot %s' % (label, f.name, md5(f), 'OK (registers, RAM; converter loader and NEXLOAD)' if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
    patch = Patch()
    toggles = {}
    for end, menu, what, paint in (('_nooutline', figoutline.MENU, figoutline.WHAT, plain_map()), ('_black', BLACK_MENU, BLACK_WHAT, black_map())):
        f = out / (name + end + '.nex')                         # the paint file's way: no assembling, the same code
        f.write_bytes(recolour(files['sprites'].read_bytes(), {**load_colours(), **paint})[0])
        bad = boot_check(f, z80, Patch())
        ok = ok and not bad
        say('Option    : %s  %s  %s; boot %s' % (f.name, md5(f), menu, 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
        toggles[menu] = {'logic': False, 'what': what, 'default': f.name, 'loading': None, 'colours': {}}
    (out / (name + '_outputs.json')).write_text(json.dumps(dict(default=files['sprites'].name, plain=files['plain'].name, colours={}, toggles=toggles), indent=1))
    rzxs = list(getattr(a, 'rzx', None) or [])
    if not rzxs:
        say('Verify    : not requested; boot evidence only')
        say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
        return bool(ok)
    quick, states, c = getattr(a, 'quick', None), {}, Counter()
    for path in rzxs:
        k, ex, got = verify(patch, path, stop=quick, collect=1)
        states.update(got)
        c.update(k)
        fail = {x: v for x, v in k.items() if x.endswith('!')}
        ok = ok and not fail and k['copies'] > 0 and k['figures'] > 0
        say('Verify    : %s %d frames%s: %d hooks run, %d figures, %d pieces of the room, %d copies; %d sprite dots and %d picture dots compared: %s' % (
            Path(path).name, k['frames'], ' (stop %d)' % quick if quick else '', sum(v for x, v in k.items() if x.startswith('hooks run')), k['figures'],
            k['pieces of the room'], k['copies'], k['sprite dots compared'], k['picture dots compared'], 'IDENTICAL' if not fail else 'FAILED %s' % fail))
        say('            pace in the simulator %s over %d passes; most sprites %d; %s' % (
            ex.get('pace'), k['passes timed'], k['most sprites'], ', '.join('%s %d' % (x[9:], v) for x, v in sorted(k.items()) if x.startswith('figures: '))))
        for x, v in ex.items():
            if x != 'pace':
                say('            %s: %s' % (x, str(v)[:300]))
    vc = visiblecheck.report(runchecks.RUN, 'the 512 cells of the buffer that becomes the picture, before and after every figure\'s plot', c['visible cells checked'],
                             c['visible cells figure'], c['visible cells original'])
    ok = ok and vc['status'] == 'pass'
    say('Visible   : %d cells checked, %d hold a figure in the build, %d in the original: %s' % (
        c['visible cells checked'], c['visible cells figure'], c['visible cells original'], vc['status']))
    for label, counts in (('Unit      ', unit_tests(patch, states)), ('Paint file', paint_test(states)[1])):
        fail = {x: v for x, v in counts.items() if x.endswith('!') or x.startswith('  ')}
        ok = ok and not fail and counts['a full list: cases'] > 0
        say('%s: %s: %s' % (label, 'PASSED' if not fail else 'FAILED', str(dict(fail or counts))[:1500]))
    stop = min(x for x in (quick, NEG_STOP) if x)
    with concurrent.futures.ProcessPoolExecutor(2) as pool:
        neg = list(pool.map(run_negative, *zip(*[(z80, n, rzxs[0], stop, states) for n in NEGATIVE_NAMES])))
    missed = [n for n, keys in neg if not keys]
    ok = ok and not missed
    runchecks.negatives(runchecks.RUN, {n: bool(keys) for n, keys in neg})
    say('Negatives : %d of %d broken builds caught (%s, %d frames, then the unit cases)%s' % (
        len(neg) - len(missed), len(neg), Path(rzxs[0]).name, stop, '; MISSED %s' % missed if missed else ''))
    for n, keys in neg:
        say('            %s: %s' % (n, ', '.join(keys)[:150] or 'NOT CAUGHT'))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return bool(ok)
