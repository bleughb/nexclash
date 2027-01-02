"""Operation Wolf (Ocean 1988, 128K) - engine 'operation_wolf': the figures in their own colours on Layer 2.
Facts and decisions: games/operation_wolf.md; hooks: asm/operation_wolf_hooks.asm; places: docs/sites/operation_wolf.json
("register": true; no game address stands in this module).

Every pass the game copies a buffer to the view, draws the landscape into the buffer again and then its figures from far to near
and the sight. The build leaves the landscape in the buffer and draws the rest, in the same order, on a hidden Layer 2 picture;
the pictures change places at the end of the next copy. Every picture of the game's six scenes stands ready coloured in Next pages,
one byte a dot, with a black line round it; the build makes them when it starts, from the game's own bytes (Patch.recipe).

verify() replays the recording on the original. The figures, the sight, the copy, the fading, the clearing and the change of the
memory bank run twice from the replay's state: the original's code, and the build's real code on a model of the Next (its slots, its
Layer 2 pictures, speeds). Registers (R too: the game's random numbers) and memory must be the original's, the buffer and the
screen must hold the bare landscape, and Layer 2 what the game's own data and order give, worked out here a second way. The replay
goes on with the registers the build leaves.
"""
import collections
import hashlib
import json
import os

from . import enginekit, figoutline, hooklib, hwaddr, runchecks, scenerypaint, sitetable, startpics, visiblecheck

GAME = 'operation_wolf'
T = sitetable.load(GAME)
S = T.site
PAGE = hwaddr.BANK_SIZE // 2
ORG = 0x2000                                    # not-address: slot 1, where the hooks' page stands
WINDOW = 0x4000                                 # not-address: slot 2, where Layer 2 lies in a hook
PG_HOOK, PG_L2, PG_ART = 24, 32, 50             # not-address: Next pages
TRANS, BLACK = 0xE3, 0x00                       # not-address: Layer 2 colours RRRGGGBB
BUF, BUF_END = S('local.buffer'), S('local.objects')
SCRATCH = S('local.start.routine')
TAIL, TAIL_ROOM = BUF + 0x1000, 128             # not-address: the buffer's last third: see give_back
COLUMN, LINE, WIDE, LINES = 6, 32, 23, 160      # the view in the buffer: first column and line, columns and lines
SCENE_BANK = (0, 1, 3, 4, 6, 7)                 # the 128K bank with a scene's data
KINDS = ('enemy', 'vehicle', 'friend', 'item', 'weapon', 'blast', 'bubble', 'sight')
COLOUR = dict(zip(KINDS, (0xE0, 0xFF, 0x1C, 0xE7, 0x1F, 0xFC, 0xFF, 0xFF)))      # not-address: Layer 2 colours
COLOUR_NAMES = dict(zip(KINDS, ('bright red', 'bright white', 'bright green', 'bright magenta', 'bright cyan', 'bright yellow',
                                'bright white', 'bright white')))
# what a scene's picture number shows: a number is an object's picture + (x & 3), copies moved by 2, 4 and 6 dots stand side by side.
# e enemy, v vehicle, f friend, i item, w weapon, b blast, u bubble, a the waiting aeroplane (landscape), . none
LETTER = dict(zip('evfiwbua', KINDS[:7] + ('aeroplane',)))
NUMBERS = ('v.v.vbviv.vfiiiiffffeeeeeeeeeeeeeeeeeebbbuiiiiiiiiiiiiiiiiiiiiv.v.vv..ewwwweeeeeeeeeeeeeeeeeewwwwwwwbb',
           'vevevbviviviiiiieeeeiiiieeeeeeeeeeeeeebbbuiiiiiiiiiiiiiiiiiiii......iieevvvvv.v....eeeeeeeeee.......bb',
           'v.v.vbviv.v.iiiiffffiiiieeeeeeeeeeeeeebbbuiiiiiiiiiiiiiiiiiiiiv.v.vviifwwwweeeeeeeeeeeeeeeeeewwwwwwwbb',
           'v.v.vbvivevfiiiiffff....eeeeeeeeeeeeeebbbuiiiiiiiiiiiiiiiiiiiiv.v.vvee.wwwweeeeeeeeeeeeeeeeeewwwwwwwbb',
           'vfvfvbvivevuiiii......ffeeeeeeeeeeeeeebbbuiiiiiiiiiiiiiiiiiiiiv.v.vvee.wwwweeeeeeeeeeeeeeeeeewwwwwwwbb',
           'vfvfvbvivuveiiii....eeeeeeeeeeeeeeeeeebbbuiiiiiiiiiiiiiiiiiiiivavavvffewwwweeeeeeeeeeeeeeeeeewwwwwwwbb')
PARTS = ('body', 'inside', 'line')              # lit dots; the black the game's mask gives the body; the line round it
# Every kind has three palette entries of its own; they lie on colours one step beside a colour that stays, so that a painter has
# nearly all 256. Entry 0 is transparent, HOLE too (the aeroplane's shape: it hides what flies behind it), BLACK_AT a black for painting.
_FREE = [i for i in range(256) if i & 0x21 == 0x21]     # not-address: the lowest bits of green and blue
ENTRY = {(k, p): _FREE[3 * i + j] for i, k in enumerate(KINDS) for j, p in enumerate(PARTS)}
HOLE, BLACK_AT = _FREE[3 * len(KINDS)], _FREE[3 * len(KINDS) + 1]
JP = 0xC3                                       # not-address: an instruction
HOOKS = (('local.pass.begin', 'h_pass'), ('local.plot.object', 'h_fig'), ('local.sight.draw', 'h_sight'), ('local.copy.end.row', 'h_row'),
         ('local.fade.step', 'h_fade'), ('local.view.clear', 'h_clear'), ('local.dissolve.line', 'h_dis'), ('local.bank.switch', 'h_bank'))
# the boss man's gun flash: the kind it turns into when it is shot. The file has 0, no kind of its scene: the game crashes; none now
FLASH = ((6, 0x2479), (4, 0x2573))              # not-address: bank, offset
FALLEN = 0x23                                   # not-address: a picture's number
FLASH_KIND, FLASH_SCENE = 30, 4                 # not-address: a kind's number, a scene
COLOURS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'profiles', GAME + '_colours.json')
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(made='every kind has its own palette entries', kinds=KINDS, body=1, inside=2, outline=3,
                          entries={k: tuple(ENTRY[k, p] for p in PARTS) for k in KINDS}),
            'note': 'Key scene:number:line:byte (scene 0-5 and 6 for the sight; the picture\'s number in decimal; line and byte from the '
                    'top left): [its mask and ink bytes, its 8 colours RRRGGGBB; 0 = the figure\'s own colour, 256 = black]'}
scenery_map = scenerypaint.ula_map              # the landscape's colours are the screen's cells


def load_profile():
    return enginekit.load_profile(GAME)


def flat(banks, scene=0):
    """The game's 64K with a scene's bank, from its eight banks."""
    return bytes(hwaddr.BANK_SIZE) + bytes(banks[5]) + bytes(banks[2]) + bytes(banks[SCENE_BANK[scene]])


def is_operation_wolf(snap):
    """The unpatched game's bytes at every named site, in a SkoolKit snapshot or a z80tonex one."""
    if getattr(snap, 'machine', None) is None and hasattr(snap, 'banks'):
        from types import SimpleNamespace
        if not getattr(snap, 'is128', False):
            return False
        snap = SimpleNamespace(machine='128K', memory=flat(snap.banks), banks=snap.banks)
    return T.accepts(snap)


# ---- pictures ---------------------------------------------------------------------------------------------------------
def kind_of(scene, n):
    row = NUMBERS[scene]
    return LETTER.get(row[n]) if n < len(row) else None


def picture_at(m, a, w, h):
    """(mask, ink) byte pairs, one row left to right, the next right to left -> (rows of ink dots, rows of mask dots: 1 = the figure's)"""
    ink, body = [], []
    for y in range(h):
        row = [(m[a + 2 * (w * y + x)], m[a + 2 * (w * y + x) + 1]) for x in range(w)]
        if y & 1:
            row.reverse()
        ink.append([i >> 7 - b & 1 for _k, i in row for b in range(8)])
        body.append([(k ^ 255) >> 7 - b & 1 for k, _i in row for b in range(8)])
    return ink, body


def entry_of(m, n):
    """Picture number n in this 64K -> (address, bytes a row, rows)"""
    a = m[S('local.table.pictures') + 1] * 256 + 4 * n
    w, b = m[a + 3] // 4, m[a + 2]
    return m[a] | m[a + 1] << 8, w, b if w == 1 else 2 * b


def parts(ink, body):
    """Rows of 0/1 -> the figure with a margin of one dot: 0 nothing, 1 body, 2 inside, 3 line (index into PARTS + 1). The surround the
    game's mask clears is taken off and a line of one dot, above, below, left and right only, takes its place (figoutline)."""
    h, w = len(ink), len(ink[0])
    at = lambda rows: {(x, y) for y in range(h) for x in range(w) if rows[y][x]}
    lit = at(ink)
    solid, line = figoutline.trim(lit, at(body) | lit)
    out = [[0] * (w + 2) for _ in range(h + 2)]
    for dots, v in ((solid, 2), (lit, 1), (line, 3)):
        for x, y in dots:
            out[y + 1][x + 1] = v
    return out


def layers(ink, body):
    """How many layers of the mask's surround parts() takes off (figoutline.trim): the start-up routine is told the number."""
    h, w = len(ink), len(ink[0])
    at = lambda rows: {(x, y) for y in range(h) for x in range(w) if rows[y][x]}
    near = lambda x, y, dots: sum((x + dx, y + dy) in dots for dx, dy in figoutline.NEAR4)
    lit = at(ink)
    body, n = at(body) | lit, 0
    while body:
        edge = {p for p in body if near(*p, body) < 4}                                          # not-address: neighbours of a dot
        off = edge - lit
        if 2 * len(off) < len(edge):
            break
        body, n = body - off - {p for p in body - lit - off if near(*p, off) >= 2}, n + 1
    return n


def paint_entry(colour):
    """A painter's colour -> a palette entry that shows it, or the nearest one."""
    if colour > 255:                                    # not-address: black, as 0 is the figure's own colour
        return BLACK_AT
    c = colour - 2 if colour == TRANS else colour
    return c & ~0x01 if c & 0x21 == 0x21 else c         # not-address: the lowest bit of blue


def pictures(banks, cmap=None, sources=None):
    """-> {(scene, number): (kind, bytes a row, rows, dots as palette entries)}; the sight's three are scene 6.
    sources: a dict that gets where each comes from: {the same key: ((bank, offset), its bytes, its painted dots [(x, y, eight entries)])}"""
    out, seen = {}, {}

    def add(key, m, kind, a, w, h):
        data = bytes(m[a:a + 2 * w * h])
        form = seen.get((data, w))
        if form is None:
            form = seen[data, w] = picture_at(data, 0, w, h), parts(*picture_at(data, 0, w, h))
        (ink, body), figure = form
        painted = []
        if kind == 'aeroplane':
            rows = [[0] * (8 * w + 2)] + [[0] + [HOLE if i or b else 0 for i, b in zip(*r)] + [0] for r in zip(ink, body)] + [[0] * (8 * w + 2)]
        else:
            rows = [[ENTRY[kind, PARTS[v - 1]] if v else 0 for v in r] for r in figure]
            for y in range(h) if cmap else ():
                for i in range(w):
                    paint = cmap.get('%d:%d:%d:%d' % (key + (y, i)))
                    eight = [paint_entry(c) if c and figure[y + 1][8 * i + x + 1] else 0 for x, c in enumerate(paint[2] if paint else ())]
                    for x, c in enumerate(eight):
                        rows[y + 1][8 * i + x + 1] = c or rows[y + 1][8 * i + x + 1]
                    painted += [(8 * i + 1, y + 1, eight)] if any(eight) else []
        out[key] = kind, w, h, bytes(v for r in rows for v in r)
        if sources is not None:
            bank = {1: 5, 2: 2}.get(a // hwaddr.BANK_SIZE, SCENE_BANK[key[0]] if key[0] < 6 else None)          # not-address: slots
            sources[key] = (bank, a % hwaddr.BANK_SIZE), data, painted
    for scene in range(len(NUMBERS)):
        m = flat(banks, scene)
        for n in range(len(NUMBERS[scene])):
            kind = kind_of(scene, n)
            if kind:
                add((scene, n), m, kind, *entry_of(m, n))
    for i in range(3):
        add((6, i), m, 'sight', S('local.sight.pictures') + 64 * i, 2, 16)              # not-address: bytes of a picture
    return out


def load_colours():
    from . import coloursheet, recolour as rc
    return coloursheet.load(rc.build_colours_path(COLOURS))


# ---- the patch --------------------------------------------------------------------------------------------------------
class Patch:
    name = 'Operation Wolf figures -> two Layer 2 pictures in the game\'s own drawing order (hooks in a slot-1 RAM page)'
    uses_printer_buffer = False
    keep_printer_buffer = True          # the game keeps data there
    hook_page_data = b''
    tail_addr, max_tail = TAIL, TAIL_ROOM
    altrom = (ORG, ORG)                 # Sinclair's ROM in slot 0; slot 1 is the RAM page
    ram_slot1_after_alt = True

    cure = True                         # the boss man's gun flash may be shot

    def __init__(self, prof=None, outline=True, stray=False, cmap=None, poke=None):
        """outline False: no line round the figures; stray: figures over the buffer's edge leave the dots the original leaves; poke:
        {label or (label, offset): bytes} for a broken build."""
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        self.outline, self.stray = outline, stray
        self.cmap = load_colours() if cmap is None else cmap
        code = bytearray.fromhex(h['code'])
        for k, v in (poke or {}).items():
            at = (y[k] if isinstance(k, str) else y[k[0]] + k[1]) - ORG
            code[at:at + len(v)] = v
        self.code = bytes(code)
        self.stub_extra = bytes.fromhex(h['setup'])
        self.setup_call = y['setup']
        self.slot1 = (PG_HOOK, y['regs'])
        self.sites = [(S(name), T.expected(name)[:3], bytes((JP,)) + y[sym].to_bytes(2, 'little')) for name, sym in HOOKS]
        self.extra_banks = {}

    def palette(self):
        pal = bytearray(range(256))
        for (k, p), i in ENTRY.items():
            pal[i] = COLOUR[k] if p == 'body' else BLACK if p == 'inside' or self.outline else TRANS
        pal[0], pal[HOLE], pal[BLACK_AT] = TRANS, TRANS, BLACK
        return bytes(pal)

    def make(self, banks):
        """The hooks' page and the pictures' pages from the unpatched game's banks."""
        y, page = self.syms, bytearray(PAGE)
        page[:len(self.code)] = self.code
        put = lambda sym, data, off=0: page.__setitem__(slice(y[sym] - ORG + off, y[sym] - ORG + off + len(data)), data)
        self.game = [bytes(banks[i]) for i in range(8)]
        self.sources = {}
        self.pics = pictures(self.game, self.cmap, self.sources)
        art, at, made = [bytearray()], {}, []
        for key, (kind, _w, _h, dots) in sorted(self.pics.items(), key=lambda e: (-len(e[1][3]), e[0])):
            if dots not in at:
                i = next((i for i, p in enumerate(art) if len(p) + len(dots) <= PAGE), None)
                if i is None:
                    i = len(art)
                    art.append(bytearray())
                at[dots] = (PG_ART + i, len(art[i]))
                made.append((i, len(art[i]), key))
                art[i] += dots
            p, a = at[dots]
            row = bytes((p | (128 if kind == 'aeroplane' else 0), a & 255, a >> 8))             # not-address: a flag bit
            put('sights' if key[0] == 6 else 'dirs', row, 3 * (key[1] + (128 * key[0] if key[0] < 6 else 0)))       # not-address: rows a scene
        self.art = [bytes(p).ljust(PAGE, b'\0') for p in art]
        self.start_pictures = self.recipe(made, [len(p) for p in art])
        put('pal', self.palette())
        put('v_stray', bytes((int(self.stray),)))
        put('v_bank', bytes((2 * SCENE_BANK[0],)))
        self.page = bytes(page)
        return self

    def recipe(self, made, sizes):
        """The pictures' pages in steps for the Next (startpics.py): the asm's `pics` makes them before the game starts, from the game's own bytes,
        three pages at a time in work pages, a call for each of the game's banks. made: [(page, place in it, key)]; sizes: bytes in each page."""
        r, routine = startpics.Recipe(), bytes.fromhex(self.prof['hooks']['pics'])
        code, windows, source, n = self.syms['pics'], (0x6000, 0x8000, 0xA000), 0xC000, hwaddr.BANK_SIZE        # not-address: work pages
        table, w16 = code + 0x400, startpics.w16                                                # not-address: behind the routine
        if len(routine) > table - code:
            raise ValueError('the start-up routine is too long')
        for first in range(0, len(sizes), len(windows)):
            lists = {}
            for page, off, key in made:
                if first <= page < first + len(windows):
                    kind, w, h, _dots = self.pics[key]
                    (bank, at), data, _painted = self.sources[key]
                    if h & 1 or h > 64 or w > 12 or at + len(data) > n:                                 # not-address: what the routine has room for
                        raise ValueError('picture %s: %d x %d' % (key, w, h))
                    form = [0, HOLE, HOLE, 0] if kind == 'aeroplane' else [layers(*picture_at(data, 0, w, h)), *(ENTRY[kind, p] for p in PARTS)]
                    lists.setdefault(bank, bytearray()).extend(w16(source + at) + w16(windows[page - first] + off) + bytes([w, h, *form]))
            for bank, rows in sorted(lists.items()):
                mem = r.run(code, keep=(code, *windows), view={source: bank}, put={table: bytes(rows) + bytes(5),
                                                                                   **({} if r.out else {code: routine})}, ix=table)
            for i, size in enumerate(sizes[first:first + len(windows)]):
                page = PG_ART + first + i
                r.copy((mem, windows[i]), size, page // 2, page % 2 * PAGE)
            r.mark()
        for page, off, key in made:
            wide = 8 * self.pics[key][1] + 2
            rows = [(off + (PG_ART + page) % 2 * PAGE + y * wide + x, v) for x, y, v in self.sources[key][2]]
            if rows:
                r.spots((PG_ART + page) // 2, rows, bits=8)
        return r

    def apply(self, snap):
        if not is_operation_wolf(snap):
            raise ValueError('Not the supported Operation Wolf snapshot')
        n = hwaddr.BANK_SIZE
        self.make(snap.banks)
        ram = bytearray(flat(snap.banks))
        for a, old, new in self.sites:
            if bytes(ram[a:a + 3]) != old:
                raise ValueError('unexpected code at %04X' % a)
            ram[a:a + 3] = new
        snap.banks[5], snap.banks[2] = bytes(ram[n:2 * n]), bytes(ram[2 * n:3 * n])
        for b, a in FLASH if self.cure else ():
            if snap.banks[b][a]:
                raise ValueError('unexpected data in bank %d' % b)
            snap.banks[b] = bytes(snap.banks[b][:a]) + b'\xFF' + bytes(snap.banks[b][a + 1:])
        if hasattr(snap, 'pc'):                             # a snapshot to build from, not only its banks
            give_back(snap)
        self.extra_banks = {PG_HOOK // 2: self.page + bytes(PAGE)}
        self.extra_banks.update(self.artbanks())

    def artbanks(self):
        a = b''.join(self.art)
        n = hwaddr.BANK_SIZE
        a += bytes(-len(a) % n)
        return {PG_ART // 2 + k // n: a[k:k + n] for k in range(0, len(a), n)}


def give_back(snap):
    """The start-up tail stands in the view's buffer, whose outer columns the game reads before it writes them. The build starts in a
    few bytes no code of the game touches (bank 0, at slot 3 when the game starts), which put the game's own bytes back."""
    w, at, keep, n = (lambda v: v.to_bytes(2, 'little')), SCRATCH, SCRATCH + 64, hwaddr.BANK_SIZE     # not-address: room for the code and its stack
    bank, first = bytearray(snap.banks[0]), at - 3 * n      # not-address: slot 3
    if snap.port7ffd & 7 or any(bank[first:first + 64 + TAIL_ROOM]):                            # not-address: bank bits, the same room
        raise ValueError('the place of the start routine is not empty')
    code = (b'\xED\x73' + w(keep - 2) + b'\x31' + w(keep - 2) + b'\xF5\xC5\xD5\xE5'                # LD (n),SP; LD SP; PUSH AF BC DE HL
            + b'\x21' + w(keep) + b'\x11' + w(TAIL) + b'\x01' + w(TAIL_ROOM) + b'\xED\xB0'            # LD HL; LD DE; LD BC; LDIR
            + b'\xE1\xD1\xC1\xF1\xED\x7B' + w(keep - 2) + b'\xC3' + w(snap.pc))                      # POP HL DE BC AF; LD SP,(n); JP pc
    bank[first:first + len(code)] = code
    bank[first + 64:first + 64 + TAIL_ROOM] = snap.banks[2][TAIL - 2 * n:TAIL - 2 * n + TAIL_ROOM]                       # not-address: the same room
    snap.pc, snap.banks[0] = at, bytes(bank)


class PlainPatch:
    """The conversion alone, but for the start routine of give_back."""
    name, stub_extra, setup_call, hook_page_data, sites = 'plain conversion', b'', None, b'', []
    uses_printer_buffer, tail_addr = False, TAIL

    def __init__(self):
        self.extra_banks = {}

    def apply(self, snap):
        if not is_operation_wolf(snap):
            raise ValueError('Not the supported Operation Wolf snapshot')
        give_back(snap)


def build(z80, out, name, say=print):
    from . import z80tonex as zt
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(str(out), name + '.nex')
    zt.convert(str(z80), plain, None, True, quiet=True, patch=PlainPatch(), keep_printer_buffer=True)
    bad = boot_check(plain, z80, None)
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
    ok, first, files = not bad, None, {}
    for suffix, what, kw in (('', 'Sprites   ', {}), ('_nooutline', 'No outline', dict(outline=False)), ('_stray', 'Stray dots', dict(stray=True))):
        p = Patch(**kw)
        f = os.path.join(str(out), name + '_sprites%s.nex' % suffix)
        zt.convert(str(z80), f, None, True, quiet=True, patch=p)
        bad = boot_check(f, z80, p)
        made, told = startpics.line(f)
        say(told)
        ok = ok and not bad and made
        files[suffix] = os.path.basename(f)
        first = first or p
        say('%s: %s  %s  boot %s' % (what, os.path.basename(f), md5(f), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
    toggles = dict(figoutline.toggle(files['_nooutline']))
    for menu, what, f in (('Stray dots at the edge', 'figures at the right side leave a few dots elsewhere, as in the original', files['_stray']),
                          ('Original look', 'the view in one colour, figures and landscape alike, as the original shows it', name + '.nex')):
        toggles[menu] = {'logic': False, 'what': what, 'default': f, 'loading': None, 'colours': {}}
    with open(os.path.join(str(out), name + '_outputs.json'), 'w') as f:
        json.dump({'default': files[''], 'plain': name + '.nex', 'toggles': toggles}, f, indent=1)
    return ok, first


def boot_check(nex, z80, patch):
    """Boot the .nex through its stub and tail, with and without NEXLOAD: paging as in the snapshot, every register and every RAM
    byte 0x4000-0xFFFF the snapshot's own (patched places included), but for the start routine's own; the bytes under the tail are back."""
    import copy
    from . import nextboot, z80tonex as zt
    bad = []
    for nexload in (False, True):
        s = zt.Z80Snapshot(str(z80))
        start = s.pc
        if patch is not None:
            copy.deepcopy(patch).apply(s)
        try:
            st = nextboot.boot(nex, start, nexload=nexload, sysrom=nextboot.system_rom3()[0])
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
        ram = flat(s.banks)
        diffs = [a for a in range(hwaddr.SCREEN, len(ram)) if mem[a] != ram[a] and not SCRATCH <= a < SCRATCH + 64 + TAIL_ROOM]           # not-address: room for the code
        if diffs:
            bad.append((nexload, 'RAM at the game start differs', len(diffs), ['%04X' % a for a in diffs[:6]]))
    return bad


# ---- painting -----------------------------------------------------------------------------------------------------------
def colour_identity(peek):
    """peek: the build's own banks (recolour gives them) or a function of an address and a bank."""
    b = hashlib.md5()
    for k, v in sorted(pictures(peek, cmap={}).items()):
        b.update(repr((k, v)).encode())
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'operation-wolf-bytes-1: scene:number:line:byte', 'inputs': b.hexdigest(),
            'geometry': None}


def _built(nex):
    """A built sprite .nex -> (its banks, the game's eight banks with the pictures' data in them)."""
    from . import recolour as rc
    have = rc.banks(nex)
    if not set(SCENE_BANK) | {5, 2, PG_HOOK // 2, PG_ART // 2} <= set(have):
        raise ValueError('not an Operation Wolf sprite build')
    for a, _old, new in Patch(cmap={}).sites:
        b, at = (5, a - hwaddr.SCREEN) if a < 2 * hwaddr.BANK_SIZE else (2, a - 2 * hwaddr.BANK_SIZE)
        if bytes(have[b][at:at + 3]) != new:
            raise ValueError("patch site 0x%04X does not hold this build's hook" % a)
    return have, [have.get(i) for i in range(8)]


# the colours a "figures" section names, 1-15: 1 = the figure's own, 2 and 3 black (inside, outline), then white, dark white, dark red, red,
# orange, yellow, green, dark green, cyan, blue, dark magenta, magenta
PAINTS = (None, BLACK, BLACK, 0xFF, 0xB6, 0xA0, 0xE0, 0xF0, 0xFC, 0x1C, 0x14, 0x1F, 0x03, 0xA2, 0xE7)                # not-address: RRRGGGBB


def dress_figures(nex, rules):
    """A paint file's "figures" section on a built sprite .nex: every kind's body, inside and outline are palette entries of its own."""
    from . import figpaint, recolour as rc
    bank = bytearray(rc.banks(nex).get(PG_HOOK // 2) or b'')
    at = Patch(cmap={}).syms['pal'] - ORG
    if not bank or bank[at] != TRANS or bank[at + HOLE] != TRANS or bank[at + BLACK_AT] != BLACK:
        raise ValueError('not an Operation Wolf sprite build')
    if any(':' in k for k in rules):
        raise ValueError('figures: a whole kind takes a colour here; one picture is painted byte by byte ("entries")')
    for k in KINDS:
        rule = figpaint.rule_for(rules, k)
        for part, p in (('body', 'body'), ('inside', 'inside'), ('outline', 'line')):
            if part in rule:
                n = rule[part]
                bank[at + ENTRY[k, p]] = (TRANS if p == 'line' else BLACK) if not n else COLOUR[k] if n == 1 else PAINTS[n - 1]
    art = {b: d for b, d in rc.banks(nex).items() if b >= PG_ART // 2 and b < PG_ART // 2 + 7}        # not-address: the pictures' banks, painted or not: they stay
    return rc.splice(nex, {**art, PG_HOOK // 2: bytes(bank)})[0]


def recolour(nex, cmap):
    """Built sprite .nex bytes + colour map -> (new .nex bytes, info). Only the pictures change."""
    from .recolour import splice
    have, game = _built(nex)
    q = Patch(cmap={}).make(game).artbanks()
    if q[PG_ART // 2] != bytes(have[PG_ART // 2]):
        raise ValueError("the pictures differ from this version's (rebuild with nexclash.py auto)")
    p = Patch(cmap=cmap).make(game)
    banks = p.artbanks()
    page = bytearray(have[PG_HOOK // 2])
    a, b = p.syms['dirs'] - ORG, p.syms['rects'] - ORG
    page[a:b] = p.page[a:b]
    if set(banks) != set(q):
        raise ValueError('the map makes more different pictures than the build has room for')
    hooks = {PG_HOOK // 2: bytes(page)}
    if startpics.maker_banks(have):                                     # the pictures are made at start-up: the painted ones too
        out, changed = splice(nex, hooks)
        out, more = startpics.repaint(out, p, banks)
        changed = sorted({*changed, *more})
    else:
        out, changed = splice(nex, {**banks, **hooks})
    used = sum(1 for k in cmap if k.count(':') == 3)
    return out, {'banks changed': changed, 'map entries used': used, 'map entries ignored': len(cmap) - used}


# ---- the machines -------------------------------------------------------------------------------------------------------
RA, RF, RB, RC, RD, RE, RH, RL, RSP, RR, RPC, RT = 0, 1, 2, 3, 4, 5, 6, 7, 12, 15, 24, 25      # not-address: SkoolKit's register numbers
MAIN = tuple(range(8)) + tuple(range(16, 24))           # AF, BC, DE, HL and the second set
KEPT = (8, 9, 10, 11, 14, RR)                           # IX, IY, I, R
PAIRS = (2, 3, 4, 5, 6, 7)
ALL = 0x10000                                           # not-address: 64K
ROM = 0xFF                                              # not-address: the ROM's page number
HOME = (ROM, None, 10, 11, 4, 5)                        # not-address: the pages of slots 0 and 2-5 outside a hook
STOPAT = 0x5BFC                                         # not-address: a return address of a unit case, never run
FAST28 = 6.4                                            # 28 MHz with memory that waits: what the hooks count with
P = {n: S('local.' + n) for n in (
    'pass.begin', 'plot.object', 'plot.done', 'sight.draw', 'sight.done', 'copy.begin', 'copy.done', 'copy.end.row', 'fade.loop', 'fade.step',
    'fade.done', 'view.clear', 'dissolve.line', 'dissolve.next', 'bank.switch', 'object.turn', 'object.make', 'object.kind', 'done.objects', 'var.scene',
    'sight.pictures', 'main.halt', 'objects', 'table.page', 'table.pictures', 'table.kinds', 'make.table', 'kind.parameter')}


class Next(hooklib.NextModel):
    """Its slots hold copies of the pages: a page leaves its slot with what was written there."""

    def __init__(self, sim, pages, **k):
        self.pages, self.slot, self.shows = pages, [], False
        self.palette, self.pal_at, self.clip, self.clip_at = [0] * 256, 0, [0] * 4, 0
        hooklib.NextModel.__init__(self, sim, fast=FAST28, **k)

    def nextreg(self, reg, v):
        s = reg - hwaddr.NR_MMU0
        if 0 <= s < 8:                                      # not-address: slots
            if self.slot[s] != v:
                m, a = self.sim.memory, s * PAGE
                self.pages[self.slot[s]] = m[a:a + PAGE]
                if v in self.pages:
                    m[a:a + PAGE] = self.pages[v]
                else:
                    self.c['an unknown page in a slot!'] += 1
                if v in self.slot and v != ROM:
                    self.c['a page in two slots!'] += 1
                self.slot[s] = v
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
        if port == hwaddr.PORT_PAGING_7FFD:
            self.c['the port that takes the hooks\' page away!'] += 1
        hooklib.NextModel.write_port(self, regs, port, value, *x)


class Machine:
    """The original (patch None) or the build from the same memory and registers."""

    def __init__(self, patch, mem, bank, speed=0):
        from .build import rom48
        from .sk import rw_simulator
        from skoolkit.simulator import Simulator
        rom = rom48()
        self.patch = patch
        m = list(rom[:hwaddr.BANK_SIZE]) + list(mem[hwaddr.SCREEN:ALL])
        self.sim = (Simulator if patch is None else rw_simulator())(m, dict())
        self.sim.low_writes = patch is not None
        self.mem, self.R, self.nx, self.bad = self.sim.memory, self.sim.registers, None, []
        if patch is not None:
            pages = {PG_L2 + i: [0] * PAGE for i in range(18)}                              # not-address: three pictures
            pages.update({PG_ART + i: list(p) for i, p in enumerate(patch.art)})
            pages[ROM] = list(rom[:PAGE])
            m[ORG:ORG + PAGE] = list(patch.page)
            self.nx, self.caller = Next(self.sim, pages, speed=speed), speed
            self.nx.slot = [ROM, PG_HOOK] + list(HOME[2:]) + [2 * bank, 2 * bank + 1]
            self.mem[patch.syms['v_bank']] = 2 * bank
            self.first = [i for i in self.nx.slot]
            self.keep = None

    def load(self, mem, regs, bank, buffer=None):
        """The original's memory and registers. buffer: what the build itself has there."""
        m = self.mem
        m[hwaddr.SCREEN:ALL] = mem[hwaddr.SCREEN:ALL]
        t = self.R[RT]
        self.R[:] = list(regs)[:len(self.R)]
        self.R[RT] = t
        if self.patch is not None:
            for a, _o, new in self.patch.sites:
                m[a:a + 3] = list(new)
            self.nx.slot[6:] = [2 * bank, 2 * bank + 1]
            m[self.patch.syms['v_bank']] = 2 * bank
            if buffer is not None:
                m[BUF:BUF_END] = buffer

    def run(self, stop, sp=None, limit=4000000, watch=None, see=None):
        """On to stop with this stack pointer -> T at 3.5 MHz, or None."""
        R, ops, m, nx = self.R, self.sim.opcodes, self.mem, self.nx
        t0 = nx.now() if nx else R[RT]
        for _n in range(limit):                             # not-address: an instruction budget
            pc = R[RPC]
            if pc == stop and (sp is None or R[RSP] == sp):
                return (nx.now() if nx else R[RT]) - t0
            if pc == watch:
                see(R, m)
            ops[m[pc]]()
        return None

    def view(self):
        """Layer 2 as the registers show it: 160 x 256 palette entries (0 = nothing)."""
        nx, np = self.nx, _np()
        a = np.zeros((LINES, 256), np.uint8)
        if nx.shows and not nx.nr.get(0x15, 0) & 0x1C:      # not-address: NextReg 0x15: Layer 2 on top
            first = 2 * nx.nr[0x12]                         # not-address: NextReg 0x12: the shown picture's 16K bank
            for y in range(0, LINES, 32):                   # not-address: lines a page
                p = np.array(nx.pages[first + y // 32], np.uint8)
                a[y:y + 32] = p.reshape(32, 256)
        lo, hi, top, end = nx.clip
        a[:, :lo] = 0
        a[:, hi + 1:] = 0
        a[:top] = 0
        a[end + 1:] = 0
        return a


def _np():
    import numpy
    return numpy


# ---- what the original shows, from its own data, places and order ----------------------------------------------------------
class Truth:
    def __init__(self, patch):
        np = _np()
        self.np, self.stray = np, patch.stray
        self.next = np.zeros((LINES, 360), np.uint8)        # not-address: the view with room at both sides
        self.shown = np.zeros((LINES, 256), np.uint8)
        self.pics, self.c, self.bad = {}, collections.Counter(), []
        self.whole = self.bare = None

    def form(self, data, w, rows, kind):
        """A picture's dots with a margin of one: palette entries."""
        key = data, w, kind
        if key not in self.pics:
            np = self.np
            a = np.frombuffer(data, np.uint8).reshape(rows, w, 2).copy()
            a[1::2] = a[1::2, ::-1]
            lit, body = (np.pad(np.unpackbits(x, axis=1).astype(bool), 1) for x in (a[:, :, 1], ~a[:, :, 0]))
            lit = np.pad(np.unpackbits(a[:, :, 1], axis=1).astype(bool), 1)
            body |= lit
            n = lambda q: [np.pad(q, 1)[s] for s in ((slice(0, -2), slice(1, -1)), (slice(2, None), slice(1, -1)),
                                                     (slice(1, -1), slice(0, -2)), (slice(1, -1), slice(2, None)))]
            if kind == 'aeroplane':
                out = np.where(body, HOLE, 0).astype(np.uint8)
            else:
                while body.any():                           # layers of the mask that are more surround than picture come off
                    edge = body & ~np.logical_and.reduce(n(body))
                    off = edge & ~lit
                    if 2 * off.sum() < edge.sum():
                        break
                    off |= body & ~lit & (sum(q.astype(int) for q in n(off)) >= 2)
                    body = body & ~off
                rim = np.logical_or.reduce(n(body)) & ~body
                out = np.zeros(lit.shape, np.uint8)
                for part, where in (('line', rim), ('inside', body), ('body', lit)):
                    out[where] = ENTRY[kind, part]
            self.pics[key] = out
        return self.pics[key]

    def walk(self, at, w, rows):
        """The buffer's places the original's plotter goes over, row by row in the order of its data."""
        d, e, out = at >> 8, at & 255, []
        for r in range(rows):
            step = -1 if r & 1 and w > 1 else 1
            row = []
            for i in range(w):
                row.append(d << 8 | e)
                if i < w - 1:
                    e = e + step & 255
            out.append(row)
            d += 1
            if d & 7 == 0 and (w != 8 or r & 1):
                e += 32
                if e < 256:                                 # not-address: a byte
                    d -= 8
                e &= 255
        return out

    def see(self, R, m):
        """The original's plotter is called."""
        w, b = R[RL] // 4, R[RB]
        rows = b if w == 1 else 2 * b
        at, src, scene = R[RD] << 8 | R[RE], R[RSP], m[P['var.scene']]
        n = m[R[10] << 8 | R[11]] + (m[(R[10] << 8 | R[11]) + 1] & 3) & 127                     # not-address: IY, masks
        kind = kind_of(scene, n)
        data = bytes(m[src:src + 2 * w * rows])
        path = self.walk(at, w, rows)
        k = 0
        for row in path:
            for a in row:
                if BUF <= a < BUF_END:
                    self.whole[a - BUF] = self.whole[a - BUF] & data[k] | data[k + 1]
                    if kind == 'aeroplane':
                        self.bare[a - BUF] = self.bare[a - BUF] & data[k] | data[k + 1]
                k += 2
        if kind is None:
            self.c['drawn by the original\'s plotter'] += 1
            self.bad.append('scene %d: a picture of no kind: %02X' % (scene, n))
            return
        self.c['figures'] += 1
        self.c['a ' + kind] += 1
        self.draw(self.form(data, w, rows, kind), at, w, rows, path if (at & 31) + w > 32 else None)

    def draw(self, a, at, w, rows, path):
        if path:
            self.c['over the buffer\'s edge'] += 1
        if path and self.stray:
            for r, row in enumerate(path):
                for i, q in enumerate(row):
                    i = w - 1 - i if r & 1 and w > 1 else i
                    y, x = (q - BUF >> 5 & 0xC0 | q >> 2 & 0x38 | q >> 8 & 7) - LINE, (q & 31) - COLUMN         # not-address: masks
                    if q < BUF_END and 0 <= y < LINES and 0 <= x < WIDE:
                        self.put(a[r + 1:r + 2, 1 + 8 * i:9 + 8 * i], y, 8 * x)
            return
        if (at & 31) >= COLUMN + WIDE:
            return                                          # right of the view: its line's last column is not shown alone
        q = at - BUF
        self.put(a, (q >> 5 & 0xC0 | q >> 2 & 0x38 | q >> 8 & 7) - LINE - 1, 8 * ((q & 31) - COLUMN) - 1)       # not-address: masks

    def put(self, a, y, x):
        for i, r in enumerate(a):
            if 0 <= y + i < LINES:
                to = self.next[y + i, 64 + x:64 + x + len(r)]                                   # not-address: the room at the left
                to[r > 0] = r[r > 0]

    def sight(self, R, m):
        src = R[RSP]
        self.c['sights'] += 1
        at = R[RH] << 8 | R[RL]
        data, path, k = bytes(m[src:src + 64]), self.walk(at, 2, 16), 0
        for a in (a for row in path for a in row):
            if self.whole and BUF <= a < BUF_END:
                self.whole[a - BUF] = self.whole[a - BUF] & data[k] | data[k + 1]
            k += 2
        self.draw(self.form(data, 2, 16, 'sight'), at, 2, 16, path if (at & 31) > 30 else None)

    def begin(self, mem):
        self.next[:] = 0
        self.whole, self.bare = list(mem[BUF:BUF_END]), list(mem[BUF:BUF_END])

    def show(self):
        self.shown = self.shown * 0
        self.shown[:, :8 * WIDE] = self.next[:, 64:64 + 8 * WIDE]
        self.shown[self.shown == HOLE] = 0                  # the landscape is seen there


# place: (kind, last instruction, registers that must be the original's)
CMP = MAIN + KEPT                                       # EVENTS names what each place leaves alive: all, or KEPT where the game loads the rest anew
EVENTS = {P['pass.begin']: ('figures', P['done.objects'], KEPT + PAIRS + (RF,)),
          P['sight.draw']: ('sight', P['sight.done'], KEPT),
          P['copy.begin']: ('copy', P['copy.done'], KEPT),
          P['fade.step']: ('fade', None, KEPT + MAIN + (RSP,)),
          P['view.clear']: ('clear', P['view.clear'] + 3, KEPT + MAIN + (RSP,)),
          P['dissolve.line']: ('dissolve', P['dissolve.next'], KEPT + PAIRS + tuple(range(16, 24)) + (RSP,)),
          P['bank.switch']: ('bank', P['bank.switch'] + 5, KEPT + MAIN + (RSP,))}
def signed(b, at):
    v = b.mem[at] | b.mem[at + 1] << 8
    return v - (v >> 15 << 16)


FAST, SPARE = 0.985, 2000                               # a pass against the original's: how much faster it may be, and T
LATEST = 10000                                          # not-address: T: no pass may take that much longer than the original's
AVERAGE = 1.03                                          # nor all of them together, in the parts the hooks replace
LOST = 1000                                             # not-address: one pass in so many may come a frame later than the original's
FRAME_T = 70908                                         # not-address: a frame of the 128K




class Pair:
    """The original and the build side by side, and what must be seen."""

    def __init__(self, patch, mem, bank=0, speed=0):
        self.patch = patch
        self.o, self.b = Machine(None, mem, bank), Machine(patch, mem, bank, speed)
        self.truth, self.speed, self.bank = Truth(patch), speed, bank
        self.t, self.worst, self.buffer, self.passed = collections.defaultdict(lambda: [0, 0, 0]), (9, 0), None, None
        self.log, self.timed, self.extra = [], True, 0                     # timed: a pass must take the original's time
        self.setup()

    def setup(self):
        """The start-up maps pages at slot 5: only its registers are looked at here, its clearing is the zeros above."""
        nx, code, i = self.b.nx, self.patch.stub_extra, 0
        hold = nx.nr[7]
        while i < len(code) - 3:
            if code[i] == 0xED and code[i + 1] == 0x91:     # not-address: NEXTREG n,n
                if code[i + 2] not in (0x07, 0x55, 0x40):   # not-address: speed, slot 5, palette index
                    nx.nextreg(code[i + 2], code[i + 3])
                i += 4
            else:
                i += 1
        nx.palette = list(self.patch.palette())
        nx.shows = True
        nx.set_speed(hold)

    def event(self, pc, R, mem, bank, banks=None):
        """One of EVENTS from the replay's state -> a list of faults."""
        kind, stop, regs = EVENTS[pc]
        o, b, tr = self.o, self.b, self.truth
        own = self.buffer if kind in ('sight', 'copy') else None
        o.load(mem, R, bank)
        b.load(mem, R, bank, own)
        for q in (o, b):
            q.R[RPC] = pc
        sp, watch, see = R[RSP], None, None
        if kind == 'figures':
            tr.begin(mem)
            watch, see = P['plot.object'], tr.see
            b.nx.c.clear()
        elif kind == 'sight':
            sp, watch, see = None, pc, tr.sight
        elif kind == 'copy':
            sp = None
            if self.passed is not None and tr.whole != list(mem[BUF:BUF_END]):
                return ['copy: the original\'s buffer is not the landscape and the figures']
        elif kind == 'fade':
            stop = P['fade.loop'] if 0 < R[RA] <= 128 else P['fade.done']        # not-address: a sign
        elif kind == 'bank':
            for k in range(8):
                b.nx.pages[2 * k], b.nx.pages[2 * k + 1] = list(banks[k][:PAGE]), list(banks[k][PAGE:])
        if kind == 'figures':
            sp = None
        to, tb = o.run(stop, sp, watch=watch, see=see), b.run(stop, sp)
        if to is None or tb is None:
            return ['%s: does not come to its end: %s (at %04X)' % (kind, 'the original' if to is None else 'the build', b.R[RPC])]
        if kind == 'copy':
            tr.show()
        elif kind == 'clear' or kind == 'fade' and R[RA] == 1:
            tr.shown = tr.shown * 0
        elif kind == 'dissolve':
            self.dissolve(mem, R)
        why = self.compare(kind, regs, bank, banks, R)
        if kind == 'figures':
            self.buffer, self.passed = b.mem[BUF:BUF_END], (to, tb)
            if tr.whole != o.mem[BUF:BUF_END]:
                why.append('figures: the original\'s buffer is not what its data give')
        s = self.t[kind]
        s[0] += to
        s[1] += tb
        s[2] += 1
        if kind == 'copy':
            self.copied = tb - to
        if kind == 'sight' and isinstance(self.passed, tuple):
            to, tb = to + self.passed[0], tb + self.passed[1] + getattr(self, 'copied', 0)
            self.log.append((to, tb, tr.c['figures'], b.mem[self.patch.syms['v_debt'] + 1] > 127, signed(b, self.patch.syms['v_debt'])))
            self.passed, self.extra = True, tb - to
            q = tb / to
            self.worst = min(self.worst[0], q), max(self.worst[1], q)
            s = self.t['pass']
            s[0] += to
            s[1] += tb
            s[2] += 1
            if self.timed and not self.speed and tb > to + LATEST:
                why.append('pass: too slow (%d T for %d)' % (tb, to))
            if self.timed and not self.speed and tb < to * FAST - SPARE:
                why.append('pass: too fast (%d T for %d)' % (tb, to))
        return why

    def dissolve(self, mem, R):
        """The figures of this line keep the dots the screen's bytes keep."""
        y = 192 - R[RC]                                     # not-address: lines of the screen
        if y >= LINES:
            return
        r, np = R[RR] + 1 & 127 | R[RR] & 128, self.truth.np                                    # not-address: R after LD B,n
        r = r + 1 & 127 | r & 128                           # not-address: LD E,L
        for x in range(WIDE):
            v = r + 9 & 127 | r & 128                       # not-address: fetches up to and with LD A,R
            keep = v >= 8 * R[18]                           # not-address: the round in the other B
            r = v + (8 if keep else 6) & 127 | r & 128      # not-address: fetches to the end of the byte
            if keep:
                self.truth.shown[y, 8 * x:8 * x + 8] *= np.unpackbits(np.array([v], np.uint8))

    def compare(self, kind, regs, bank, banks, R0):
        o, b, tr, np = self.o, self.b, self.truth, self.truth.np
        why = ['%s: a register (%d: %02X, original %02X)' % (kind, r, b.R[r], o.R[r]) for r in regs if b.R[r] != o.R[r]]
        x, y = (np.frombuffer(bytes(q.mem[hwaddr.SCREEN:ALL]), np.uint8) for q in (o, b))
        d, base = x != y, hwaddr.SCREEN
        for a, _o, _new in self.patch.sites:
            d[a - base:a + 3 - base] = False
        d[BUF - base:BUF_END - base] = False
        d[max(R0[RSP] - 80, 0) - base:R0[RSP] - base] = False                                   # not-address: bytes below the stack
        rows = _view_rows() - base
        if kind == 'copy':
            d[rows] = False
            want = np.frombuffer(bytes(tr.bare if tr.bare else b.mem[BUF:BUF_END]), np.uint8)[_buffer_rows()]
            if (y[rows] != want).any():
                why.append('copy: the screen does not hold the bare landscape')
        if kind in ('figures', 'sight') and b.mem[BUF:BUF_END] != tr.bare and not (kind == 'sight' and tr.bare is None):
            why.append('%s: the buffer holds more or less than the landscape' % kind)
        if kind == 'bank':
            k = R0[RA] & 7
            d[hwaddr.BANK_SIZE * 2:] = False                # the bank is looked at itself
            if bytes(b.mem[hwaddr.BANK_SIZE * 3:]) != bytes(banks[k]) or b.nx.slot[6:] != [2 * k, 2 * k + 1]:
                why.append('bank: not the game\'s bank %d' % k)
            if b.mem[self.patch.syms['v_bank']] != 2 * k:
                why.append('bank: the hooks do not know it')
        if d.any():
            a = int(np.nonzero(d)[0][0])
            why.append('%s: memory differs (%d places, first %04X: %02X, original %02X)' % (kind, int(d.sum()), a + base, y[a], x[a]))
        if kind != 'figures':
            v = b.view()
            v[v == HOLE] = 0
            at = np.argwhere(v != tr.shown)
            if len(at):
                y, x = at[0]
                why.append('%s: Layer 2 differs (%d dots, first line %d x %d: entry %02X for %02X)' % (
                    kind, len(at), y, x, v[y, x], tr.shown[y, x]))
        if tr.bad:
            why += tr.bad
            tr.bad = []
        if b.nx.nr[hwaddr.NR_TURBO] & 3 != self.speed:
            why.append('%s: speed not restored' % kind)
            b.nx.set_speed(self.speed)
        if b.nx.slot[:6] != b.first[:6] or kind != 'bank' and b.nx.slot[6:] != [2 * bank, 2 * bank + 1]:
            why.append('%s: a slot not given back' % kind)
            for s in range(8):
                b.nx.slot[s] = b.first[s] if s < 6 else 2 * bank + s - 6
            b.mem[ORG:ORG + PAGE] = b.nx.pages.get(PG_HOOK, b.mem[ORG:ORG + PAGE])
        for k in [k for k in b.nx.c if k.endswith('!')]:
            why.append('%s: %s' % (kind, k))
            del b.nx.c[k]
        return why


_ROWS = {}


def _place(y):
    """The offset of a line in a screen."""
    return (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2                                     # not-address: masks


def _view_rows():
    """The screen addresses of the view, line by line."""
    if 0 not in _ROWS:
        _ROWS[0] = _np().array([hwaddr.SCREEN + _place(y) + x for y in range(LINES) for x in range(WIDE)])
    return _ROWS[0]


def _buffer_rows():
    if 1 not in _ROWS:
        _ROWS[1] = _np().array([_place(y + LINE) + COLUMN + x for y in range(LINES) for x in range(WIDE)])
    return _ROWS[1]


# ---- the recording ---------------------------------------------------------------------------------------------------------
def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """-> (Counter, examples, states of passes for the unit cases, the Pair)"""
    from .simrun import play_rzx
    c, ex, states = collections.Counter(), collections.defaultdict(list), []
    inter = {a + k for a, _o, _n in patch.sites for k in (1, 2)}

    class H:
        frame, pair, last, then, scenes = 0, None, 0, None, collections.Counter()

        def on_sim(h, sim):
            h.R, h.mem, h.sim = sim.registers, sim.memory, sim

        def banks(h):
            return h.mem.banks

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
            if h.then and pc == h.then[0]:
                for r, v in zip(MAIN, h.then[1]):           # the replay goes on with the build's registers
                    h.R[r] = v
                h.then = None
            last, h.last = h.last, pc
            if pc in inter and not 0 < pc - last < 3 and last not in inter \
                    and not P['sight.draw'] < last < P['sight.done']:            # one piece with its loop
                h.fail('jump into a patched instruction', (hex(last), hex(pc)))
            if pc == P['main.halt'] and last != pc and h.pair:          # the game waits here: its free time
                extra, h.pair.extra = h.pair.extra, 0
                c['passes that lose a frame'] += extra > FRAME_T - h.R[25]                              # not-address: the clock
            if pc not in EVENTS:
                return
            mem = [b for k in h.mem.memory[:4] for b in k]
            bank = next(i for i, k in enumerate(h.banks()) if k is h.mem.memory[3])
            if h.pair is None:
                patch.make([bytes(k) for k in h.banks()])
                h.pair = Pair(patch, mem, bank)
            kind = EVENTS[pc][0]
            c['%s events' % kind] += 1
            scene = mem[P['var.scene']]
            if kind == 'figures':
                h.scenes[scene] += 1
                if collect and (h.scenes[scene] == 40 or len(states) < collect and c['figures events'] % 97 == 41):       # not-address: a stride
                    states.append((list(h.R), bytes(mem[hwaddr.SCREEN:]), bank))
            for w in h.pair.event(pc, h.R, mem, bank, h.banks() if kind == 'bank' else None):
                h.fail(w.split(' (')[0][:70], (w,))
            if kind in ('figures', 'sight', 'copy'):
                h.then = (EVENTS[pc][1], [h.pair.b.R[r] for r in MAIN])
            if kind == 'copy':
                k = h.pair.truth.shown > 0
                c['figure dots compared'] += int(k.sum())
                c['visible colour cells checked'] += int(k.reshape(LINES // 8, 8, 32, 8).any(axis=(1, 3)).sum())

    h = H()
    h.scenes = collections.Counter()
    c['frames'] = play_rzx(rzx_path, h, stop=stop)
    if h.pair:
        c.update(h.pair.truth.c)
        to, tb, n = h.pair.t['pass']
        if h.pair.timed and n > LOST and tb > to * AVERAGE:
            h.fail('the passes are too slow together', (tb / to,))
        if c['passes that lose a frame'] > 1 + n // LOST:
            h.fail('too many passes lose a frame', (c['passes that lose a frame'], n))
        c['picture forms seen'] = len(h.pair.truth.pics)
        for k, v in h.scenes.items():
            c['passes in scene %d' % k] = v
    return c, dict(ex), states, h.pair


# ---- unit cases --------------------------------------------------------------------------------------------------------------
class Bench:
    """Made-up passes from a state of the recording, in any scene."""

    def __init__(self, patch, state, speed=0, scene=None):
        regs, ram, bank = state
        self.regs = list(regs)
        mem = [0] * hwaddr.SCREEN + list(ram)
        if not getattr(patch, 'game', None):
            raise ValueError('the patch is not made yet')
        self.scene = mem[P['var.scene']] if scene is None else scene
        self.bank = bank if scene is None else SCENE_BANK[scene]
        if scene is not None:
            mem[hwaddr.BANK_SIZE * 3:] = list(patch.game[self.bank])
            mem[P['var.scene']] = scene
            self.tables(mem)
        self.mem = mem
        self.bare = mem[BUF:BUF_END]
        self.patch, self.pair, self.why = patch, Pair(patch, mem, self.bank, speed), []
        self.pair.timed = scene is None                     # made-up passes may be as heavy as no pass of the game

    @staticmethod
    def tables(mem):
        """What the game writes into its code when a scene begins."""
        mem[P['table.page']] = mem[P['table.pictures'] + 1]
        for a in (P['make.table'], P['object.kind'] + 1):
            mem[a:a + 2] = mem[P['table.kinds']:P['table.kinds'] + 2]

    def event(self, name, regs=(), banks=None):
        for r, v in regs:
            self.regs[r] = v
        self.why += self.pair.event(P[name], self.regs, self.mem, self.bank, banks)
        self.mem = list(self.pair.o.mem)

    def figures(self, objects):
        """objects: (picture number, x in steps of 2 dots, y), far to near. 8 bytes a row: at even lines only, as in the game; at an odd
        line the original's plotter leaves the buffer."""
        objects = [(n, x, y & 254 if entry_of(self.mem, n)[1] == 8 else y) for n, x, y in objects]
        m = self.mem
        m[BUF:BUF_END] = self.bare
        a = P['objects']
        m[a:a + 256] = [0xFF] * 256                         # not-address: 16 objects of 16 bytes
        for i, (n, x, y) in enumerate(objects):
            m[a + 16 * i:a + 16 * i + 3] = [n, x, y]
            m[a + 16 * i + 11] = 6                          # not-address: the depth drawn first
        self.event('pass.begin')

    def sight(self, col=16, row=10, line=0, pic=0):
        at = BUF + _place(8 * row + line) + col
        self.event('sight.draw', [(RB, 8), (RH, at >> 8), (RL, at & 255), (RSP, P['sight.pictures'] + 64 * pic)])        # not-address: bytes of a picture

    def copy(self):
        self.event('copy.begin', [(RSP, 0xB3AE)])                                               # not-address: any stack

    def show(self, objects, **k):
        self.figures(objects)
        self.sight(**k)
        self.copy()


class Enough(Exception):
    """A broken build has been caught."""


def unit_tests(patch, states, few=False):
    """-> Counter: cases by name, and '... FAIL!' with '  why' lines. few: stop at the first failure (a negative control)."""
    c = collections.Counter()

    def done(name, bench):
        for k, v in bench.pair.truth.c.items():
            c['  ' + k] += v
        bench.pair.truth.c.clear()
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


def _sizes(patch):
    """One picture of each kind and form in a scene: {(scene, bytes a row): number}"""
    out = {}
    for (scene, n), (_k, w, _h, _d) in sorted(patch.pics.items()):
        if scene < 6:
            out.setdefault((scene, w), n)
    return out


def _cases(patch, states, few, done):
    import random
    rnd = random.Random(1988)                               # not-address: a seed
    st = states[0]
    sizes = _sizes(patch)
    b = Bench(patch, st)
    if [b.pair.b.nx.palette[ENTRY[k, 'body']] for k in KINDS] != [COLOUR[k] for k in KINDS]:
        b.why.append('a kind has another colour')
    lines = BLACK if patch.outline else TRANS
    if [b.pair.b.nx.palette[ENTRY[k, p]] for k in KINDS for p in PARTS[1:]] != [BLACK, lines] * len(KINDS):
        b.why.append('inside or line is not black')
    done('colours', b)
    # the game's own passes
    for s in states:
        b = Bench(patch, s)
        b.event('pass.begin')
        b.pair.copied = 918                                 # T: the hook at the rows of the copy before
        done('pass of the recording', b)
        b.sight()
        b.copy()
        done('pass of the recording', b)
    # every picture of every scene, four a pass, at any line
    todo = sorted((s, n) for s, n in patch.pics if s < 6)
    if few:
        todo = todo[::9]                                    # not-address: a stride
    b = None
    for i in range(0, len(todo), 4):
        four = [q for q in todo[i:i + 4] if q[0] == todo[i][0]]
        for scene in sorted({s for s, _n in todo[i:i + 4]}):
            four = [n for s, n in todo[i:i + 4] if s == scene]
            if b is None or b.scene != scene:
                b = Bench(patch, st, scene=scene)
            b.show([(n, 4 * rnd.randrange(COLUMN - 1, 26), rnd.randrange(24, 193 - patch.pics[scene, n][2]))       # not-address: places
                    for n in four], col=rnd.randrange(COLUMN, 28), row=rnd.randrange(4, 22), line=rnd.randrange(8), pic=i // 4 % 3)
            done('pictures', b)
    # the edges: every width at every column the plotter can be given, at lines over the view's top and end
    b = Bench(patch, st, scene=5)
    wide = sorted((w, n) for (s, w), n in sizes.items() if s == 5)
    for col in range(1, 32, 5 if few else 1):
        for w, n in wide:
            h = patch.pics[5, n][2]
            b.show([(n, 4 * col, y) for y in (LINE - h - 1, LINE - h + 1, LINE - 3, 100 + col % 8, 192 - h) if y >= 0],     # not-address: lines
                   col=max(COLUMN, min(27, col)), row=(4, 21, 12)[col % 3], line=col % 8)
            done('edges', b)
    # the waiting aeroplane is landscape: it hides what is behind it, and what is before it is seen
    planes = [k for (s, k), v in sorted(patch.pics.items()) if s == 5 and v[0] == 'aeroplane']
    for k in planes:
        for objects in ([(k, 60, 80)], [(sizes[5, 7], 48, 90), (k, 60, 80)], [(k, 60, 80), (sizes[5, 7], 48, 90)],
                        [(sizes[5, 3], 60, 90), (k, 60, 81), (sizes[5, 3], 70, 95)], [(k, 108, 60)]):
            b.show(objects)
            if not b.pair.truth.c['a aeroplane']:
                b.why.append('no aeroplane was drawn')
            done('aeroplane', b)
    # nothing, then something, then nothing: the pictures are emptied; a pass without a copy; sixteen figures
    n = sizes[5, 4]
    for objects in ([], [(n, 60, 80)] * 3, [], [], [(n, 4 * i, 20 + 7 * i) for i in range(6, 22)], [(n, 60, 80)]):
        b.show(objects)
        done('emptied', b)
    b.figures([(n, 40, 60)])
    b.sight()
    b.show([(n, 80, 90)])
    done('a pass that is not shown', b)
    # the view goes black, dissolves, comes back
    for a in (7, 6, 1, 0, 0x81):                            # not-address: colours of the fading; one no fading has
        b.show([(n, 60, 80)])
        b.event('fade.step', [(RA, a), (RSP, 0xB3A0), (RR, rnd.randrange(256))])                # not-address: any stack
        done('fading', b)
    b.show([(n, 60, 80)])
    b.event('view.clear', [(RA, 7), (RSP, 0xB3A0)])                                             # not-address: any stack
    done('cleared', b)
    b.show([(n, 60, 80)])
    done('cleared', b)
    for turn in range(7, 0, -3 if few else -1):
        b.show([(n, 60, 40), (n, 24, 80), (n, 100, 150)])
        for line in list(range(0, 192, 40 if few else 3)) + [7, 8, 63, 64, 159, 160, 191]:      # not-address: lines
            b.event('dissolve.line', [(RH, (hwaddr.SCREEN + _place(line)) >> 8), (RL, _place(line) & 255), (RC, 192 - line), (18, turn),
                                      (RSP, 0xB3A0), (RR, rnd.randrange(256))])                 # not-address: any stack
        done('dissolving', b)
    b.show([(n, 60, 80)])
    done('dissolving', b)
    for k in SCENE_BANK:
        b.event('bank.switch', [(RA, k | 16), (RSP, 0xB3A0)], [list(x) for x in patch.game])    # not-address: a bit of the port, a stack
        done('bank', b)
    # the boss man's gun flash shot: the original turns it into a kind that is none; the build's data say: into nothing
    snap = collections.namedtuple('snap', 'machine memory banks')
    s = snap('128K', flat(patch.game), [bytes(x) for x in patch.game])
    patch.apply(s)
    for scene in (3, FLASH_SCENE):
        for banks, want in ((patch.game, True), (s.banks, False)):
            b = Bench(patch, st, scene=scene)
            m = b.pair.o
            mem = b.mem[:hwaddr.BANK_SIZE * 3] + list(banks[SCENE_BANK[scene]])
            free, sp = P['objects'], 0xB3A0                 # not-address: any stack
            mem[free:free + 256] = [0xFF] * 256             # not-address: 16 objects of 16 bytes
            hit = []
            for name, regs in (('object.make', [(RH, 0x5B), (RL, 0)]), ('object.turn', [(8, free >> 8), (9, free & 255)])):    # not-address: IX
                mem[0x5B01] = FLASH_KIND                    # not-address: a free byte of the unit case
                mem[sp:sp + 2] = [STOPAT & 255, STOPAT >> 8]
                m.load(mem, b.regs, SCENE_BANK[scene])
                for r, v in regs + [(RSP, sp), (RPC, P[name])]:
                    m.R[r] = v
                if m.run(STOPAT, limit=9000, watch=P['object.kind'], see=lambda R, _m: hit.append(R[RA])) is None:              # not-address: instructions
                    b.why.append('scene %d: %s does not end' % (scene, name))
                mem = list(m.mem)
            if (hit == [0]) != want:
                b.why.append('scene %d: the shot flash turns into %s' % (scene, hit))
            done('gun flash', b)
    # a soldier falling past the lower edge: the original's plotter writes over the object table, and may crash; the build does not
    for scene in range(6):
        b = Bench(patch, st, scene=scene)
        m = b.mem
        m[P['objects']:P['objects'] + 256] = [0xFF] * 256   # not-address: 16 objects of 16 bytes
        m[P['objects']:P['objects'] + 3] = [FALLEN, 60, 0xB0]                                   # not-address: x, the line
        m[P['objects'] + 11] = 6                            # not-address: the depth drawn first
        table = list(m[P['objects']:P['objects'] + 256])    # not-address: the table's size
        orig, build, why = b.pair.o, b.pair.b, []
        b.pair.event(P['pass.begin'], b.regs, m, b.bank, None)
        if orig.mem[P['objects']:P['objects'] + 256] == table:                                     # not-address: the table's size
            why.append('scene %d: the original leaves its table whole: nothing shown' % scene)
        if build.mem[P['objects']:P['objects'] + 256] != table:                                     # not-address: the table's size
            why.append('scene %d: the build writes into the table' % scene)
        b.why = why
        done('fallen soldier', b)
    if few:
        return
    # speeds: the caller's own is given back
    for speed in (1, 2, 3):
        for s in states:
            b = Bench(patch, s, speed)
            b.event('pass.begin')
            b.sight()
            b.copy()
            done('speed %d' % speed, b)
    # a picture the build does not know: the original's plotter draws it into the buffer
    b = Bench(patch, st, scene=5)
    a = patch.syms['dirs'] + 3 * (5 * 128 + n)              # not-address: rows a scene
    b.pair.b.mem[a] = 0
    b.figures([(n, 60, 80)])
    if bytes(b.pair.b.mem[BUF:BUF_END]) != bytes(b.pair.o.mem[BUF:BUF_END]):
        b.why.append('the buffer differs from the original\'s')
    else:
        b.why = [w for w in b.why if 'the buffer holds' not in w]
    done('unknown picture', b)
    # options
    q = Patch(outline=False, cmap={}).make(patch.game)
    b = Bench(q, st, scene=5)
    b.show([(n, 60, 80)])
    seen = {b.pair.b.nx.palette[v] for v in b.pair.b.view().ravel() if v}
    if BLACK not in seen or [q.palette()[ENTRY[k, 'line']] for k in KINDS] != [TRANS] * len(KINDS):
        b.why.append('no outline: the line is still there')
    done('no outline', b)
    if not patch.stray:
        q = Patch(stray=True, cmap={}).make(patch.game)
        b = Bench(q, st, scene=5)
        for col in range(20, 32):
            for w, n in wide:
                h = q.pics[5, n][2]
                b.show([(sizes[5, 3], 60, 90), (n, 4 * col, 184 - h - col % 8), (n, 4 * col, 40 + col % 8), (sizes[5, 4], 100, 60)],            # not-address: places; lower, the original leaves the buffer
                       col=max(COLUMN, col), row=3 + col % 5, line=w % 8)
                b.show([(sizes[5, 3], 60, 90)])
                done('stray dots', b)


def negative_patches():
    """Broken builds the checks must catch."""
    nop = lambda n: bytes(n)
    y = lambda k, v: Patch(cmap={}, poke={k: v})

    class Wrong(Patch):
        """Another art than the figures' own."""

        def __init__(self, change):
            Patch.__init__(self, cmap={})
            self.change = change

        def make(self, banks):
            Patch.make(self, banks)
            self.art = [bytes(self.change.get(v, v) for v in p) for p in self.art]
            return self

    class Corner(Patch):
        """One black dot of the game's mask left that touches the figure only corner to corner."""

        def make(self, banks):
            Patch.make(self, banks)
            kind, w, h, dots = self.pics[0, 0x1E]                               # not-address: a picture's number
            line, across = 8 * w + 2, ENTRY['enemy', 'line']
            on = lambda i: 0 <= i < len(dots) and dots[i] not in (0, across)
            at = next(i for i, v in enumerate(dots) if not v and 0 < i % line < line - 1
                      and any(on(i + j) for j in (-line - 1, 1 - line, line - 1, line + 1)))
            d = self.syms['dirs'] - ORG + 3 * 0x1E                              # not-address: its row of the table
            page, a = self.page[d] - PG_ART, self.page[d + 1] + 256 * self.page[d + 2] + at
            self.art[page] = self.art[page][:a] + bytes((across,)) + self.art[page][a + 1:]
            return self

    class Uncured(Patch):
        cure = False

    class Solid(Patch):
        """The waiting aeroplane does not hide what flies behind it."""

        def make(self, banks):
            Patch.make(self, banks)
            page = bytearray(self.page)
            for (s, n), v in self.pics.items():
                if v[0] == 'aeroplane':
                    page[self.syms['dirs'] - ORG + 3 * (128 * s + n)] = 0       # not-address: rows a scene
            self.page = bytes(page)
            return self
    red, green = ENTRY['enemy', 'body'], ENTRY['friend', 'body']
    return [('the hidden picture is not emptied', y(('h_pass.neg_wipe', 2), b'\xAF\x00')),        # not-address: XOR A; NOP
            ('the pictures never change places', y(('h_row.neg_flip', 2), b'\x13')),
            ('figures stay on a black view', y('hide.neg_hide', nop(4))),
            ('the game\'s bank is not put in', y('unmap.neg_bank', nop(3))),
            ('the figures do not dissolve', y('dots.neg_dis', b'\xE1\x0E\x08\xC9')),              # not-address: POP HL; LD C,8; RET
            ('the original\'s time is not waited out', y('h_sight.neg_wait', b'\xB7')),          # not-address: OR A
            ('random numbers see the hooks', y(('addr.neg_r', 1), b'\x03')),
            ('the speed is not given back', y(('h_fig.neg_speed', 12), nop(3))),
            ('figures one dot to the right', y('draw.neg_x', nop(1))),
            ('stray dots without the option', Patch(cmap={}, poke={('draw.neg_stray'): b'\x00'})),
            ('no line round the figures', Wrong({ENTRY[k, 'line']: 0 for k in KINDS})),
            ('one corner dot of the mask left', Corner(cmap={})),
            ('soldiers and friends in each other\'s colours', Wrong({red: green, green: red})),
            ('nothing is hidden by the aeroplane', Solid(cmap={})),
            ('the aeroplane is missing', y('hole.neg_hole', nop(1))),
            ('the shot gun flash still stops the game', Uncured(cmap={}))]


# ---- auto ---------------------------------------------------------------------------------------------------------------
NEG_FRAMES = 1400                               # not-address: frames of a negative control's replay: the first passes
STATE_FRAMES = 1400                             # not-address: a short run takes its states from here
VIS_METHOD = 'the original\'s order, ink and masks'
VIS_ZERO = 'every dot of every shown picture is compared with its figure\'s own colour'


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (figures on two Layer 2 pictures, in the game\'s own drawing order)' % GAME)
    ok, patch = build(z80, out, name, say)
    say('Colours   : %s; black inside and line' % ', '.join('%s %s' % (k, COLOUR_NAMES[k]) for k in KINDS))
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        patch = Patch(cmap={})                              # the figures' own colours: what the original's pictures give
        c, ex, states, pair = verify(patch, r, stop=quick, collect=8)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if len(states) < 4 or pair is None:                 # not-address: a short run: its unit cases need passes of the game
            patch = Patch(cmap={})
            states = verify(patch, r, stop=STATE_FRAMES, collect=8)[2]
        if not quick and not c['figure dots compared']:
            fails['no figure compared: nothing verified'] = 1
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
        caught = {}
        for nm, q in negative_patches():
            q.make(patch.game)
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
        cells = c['visible colour cells checked'] or (quick and u['pictures'])
        vc = visiblecheck.report(runchecks.RUN, VIS_METHOD, cells, 0, 0, VIS_ZERO)
        if vc.get('status') == 'fail':
            fails['visible colour cells: %s' % vc.get('why')] = 1
        say('Visible   : method %s; cells checked %d; still a figure colour 0; original 0 (%s)' % (VIS_METHOD, cells, VIS_ZERO))
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d passes, %d copies, %d figures, %d sights, %d figure dots -> %s' % (
            os.path.basename(str(r)), c['frames'], c['figures events'], c['copy events'], c['figures'], c['sights'],
            c['figure dots compared'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        if pair:
            for k, (o, b, n) in sorted(pair.t.items()):
                say('            time of a %s: %.4f of the original (%d of them%s)' % (
                    k, o / b if b else 0, n, '; single ones %.4f to %.4f' % (1 / pair.worst[1], 1 / pair.worst[0]) if k == 'pass' else ''))
        for k in sorted(c):
            if not k.endswith('!') and k not in ('frames', 'figures events', 'copy events', 'figures', 'sights', 'figure dots compared'):
                say('            %s: %d' % (k, c[k]))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:300]))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
