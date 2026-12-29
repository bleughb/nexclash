"""The Legend of Avalon (Hewson, 1984, 48K) - engine 'avalon': every figure and every coloured thing of a room a hardware
sprite over the game's own pixels (the game's stores keep running, so the ULA screen is the original's). The pictures are ready
made in pages of the .nex (Art): line, inside (the gaps the drawing encloses) and a 1-pixel outline, a palette entry each.
Facts and decisions: games/avalon.md; hooks: asm/avalon_hooks.asm; sites: docs/sites/avalon.json.
"""
import collections
import hashlib
import importlib
import os

from . import enginekit, figoutline, hooklib, hwaddr, runchecks, scenerypaint, sitetable, spritecheck, startauto, startpics, tailplace, visiblecheck

GAME = 'avalon'
T = sitetable.load(GAME)
S = T.site
PLOT, CLEAR = S('plotter.entry'), S('screen.clear')
CLEAR_BODY = S('local.clear.body')
MODE, PY, PX = S('local.plot.mode'), S('local.plot.y'), S('local.plot.x')
ATTR0 = hwaddr.ATTR
ROM_ORG = 0x386E                # not-address: the alt ROM image's free span starts here
ALT_PAGE = 24                   # not-address: Next page of alt ROM image 1 (0x2000-0x3FFF)
SPAGE = 25                      # not-address: Next page of the hooks' state (the asm's SPAGE)
NR_SLOT2, HOME2, PICS = hwaddr.NR_MMU0 + 2, 10, 2 * 0x2000   # not-address: a picture page during an upload; the game's own page
NR_SLOT6 = hwaddr.NR_MMU0 + 6   # not-address: the MMU slot a hook maps the state into
SLOT6 = 6 * 0x2000              # not-address: the first address of MMU slot 6 (8K slots)
PCODE = 0x0E00                  # not-address: offset of the page's code in the state page (the asm's PCODE - ST)
V_N, V_PEND, ORDER, LIVE = 0, 1, 0x30, 0x40  # not-address: offsets in the state page
NLIVE = 8                       # not-address: figures at most (16 patterns each)
OBJECT, ROOM = S('local.object.colour'), S('local.room.colour')
PATBYTES = 128 * 128            # not-address: sprite pattern memory (128 4-bit patterns of 128 bytes)
CLIP = (16, 239, 16, 127)       # not-address: the sprite clip window the setup sets (the plotters' play area)
RSP, RPC, RT = 12, 24, 25       # not-address: simulator register indexes
CMP = hooklib.CMP_R             # every register, R included (card patch.preserve-r: the owner's "keep R"), not T, MEMPTR
DEAD = 96                       # not-address: stack bytes below SP the hooks use (calls and pushes)
# patched site: (hook symbol, length, kind)
RSTASH = (CLEAR + 3, CLEAR + 4)  # where the fast body's exit keeps the caller's return (hooks: RSTASH)
HK = {PLOT: ('e_db', 3, 'plot'), CLEAR: ('e_clr', 5, 'clear')}
SITE_NAMES = {PLOT: 'plotter.entry', CLEAR: 'screen.clear'}
INTER_SITE = {a + k: a for a, h in HK.items() for k in range(1, h[1])}
HERO = ('hero.draw', 'title.draw', 'rise.draw')
REST = ('hero.erase', 'title.erase', 'rise.erase', 'extra.draw', 'extra.erase', 'extra.erase2', 'room.draw', 'room.erase', 'end.draw')
CALLERS = dict([(S('local.call.' + n) + 3, 1) for n in HERO] + [(S('local.call.' + n) + 3, 2) for n in REST])
CODE_LO, CODE_HI = 0xC000, 0xE000   # not-address: slot 6: graphics hidden by the state page are not followed
MADE, MADE_END = S('local.made.first'), S('local.made.stop')
ART_PAGE = 32                   # not-address: the first Next page of the pictures
LINE, INSIDE, OUTLINE = 1, 2, 3  # not-address: palette entries of a picture's parts
TABLE, RECS, BUCK = 0x0400, 0x1800, 0x0200   # not-address: offsets in the state page (the asm's BUCK)
OWN = 0xFF                      # not-address: a record's colour: the object's own ink
HERO_PAL, EXTRA_PAL, DEMON_PAL = 8, 9, 10
HERO_LO, HERO_HI = S('local.hero.first'), S('local.hero.stop')
EXTRA = tuple(S('local.extra.picture%d' % k) for k in range(4))
DEMON = tuple(S('local.demon.picture%d' % k) for k in range(3))
INKS = (0x00, 0x03, 0xE0, 0xE3, 0x1C, 0x1F, 0xFC, 0xFF)
DARK_GREEN, DARK_CYAN = 0x14, 0x16      # not-address: RRRGGGBB, the Spectrum's colours with BRIGHT off
COLOURS = 'docs/profiles/avalon_colours.json'          # a painted colour map; none yet: the colours of palette()
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(banks=tuple(range(ART_PAGE // 2, ART_PAGE // 2 + 6)), body=LINE, inside=INSIDE, outline=OUTLINE),
            'note': 'key = KIND:graphic:line,byte of the picture\'s box (its 1-pixel margin included); eight values 1-15, 0 = the '
                    'default; the turned picture follows, mirrored'}
COLOUR_NOTE = ('Maroc bright white, his ink in the original; a room figure its own ink from the game\'s object record (never read from '
               'the screen), one without a colour of its own the room\'s ink; the summoned thing dark cyan, the demon dark green; '
               'inside and outline black')
scenery_map = scenerypaint.ula_map


def map_key(k):
    """'object:9950:3,1' -> (kind, graphic, line, byte)."""
    kind, g, at = k.split(':')
    y, b = at.split(',')
    return kind, int(g, 16), int(y), int(b)


def kind_of(g):
    return 'maroc' if HERO_LO <= g < HERO_HI else 'summoned' if g in EXTRA else 'demon' if g in DEMON else 'object'


def colour_map():
    from . import coloursheet, recolour as rc
    p = rc.build_colours_path(COLOURS)
    p = p if os.path.isabs(p) else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), p)
    return coloursheet.load(p)


def eight(e):
    """The eight colours of a map entry: a coloursheet row [.., .., colours], or the list itself."""
    v = e[2] if len(e) in (3, 4) else e
    if len(v) != 8 or any(type(n) is not int or not 0 <= n <= 15 for n in v):
        raise ValueError('a map entry holds eight colours 0-15: %r' % (e,))
    return v


def load_profile():
    return enginekit.load_profile(GAME)


def signed(v):
    return v - 256 if v > 127 else v


def graphic(get, g):
    """The bytes of the graphic at g: parts, then each part's x and y offset, rows and row bytes."""
    p = g + 1
    for _ in range(get(g)):
        p += 3 + get((p + 2) & 0xFFFF)
    return bytes(get(a & 0xFFFF) for a in range(g, p))


def parts(gb):
    p, out = 1, []
    for _ in range(gb[0]):
        out.append((signed(gb[p]), signed(gb[p + 1]), gb[p + 3:p + 3 + gb[p + 2]]))
        p += 3 + gb[p + 2]
    return out


def turned(gb):
    """The graphic as the game turns it round into its buffer at 0x8000-0x83FF."""
    out = bytearray(gb[:1])
    for dx, dy, rows in parts(gb):
        out += bytes([-dx & 255, dy & 255, len(rows)]) + bytes(int('{:08b}'.format(v)[::-1], 2) for v in rows)
    return bytes(out)


def key_of(g, gb):
    """The hooks' key: the address, or the sum of a made picture's first part (the asm's lookup)."""
    if g >= MADE_END:
        return g
    e, d = gb[1], gb[3]
    for v in gb[4:4 + gb[3]]:
        e = ((e << 1 | e >> 7) & 255) ^ v
        d = (d + e) & 255
    return (d & 0x7F) << 8 | e


def drawn(gb):
    """{(x, y)}: the lit pixels, from the plotter's x + 8 and y + 16."""
    return {(dx + k, dy + j) for dx, dy, rows in parts(gb) for j, v in enumerate(rows) for k in range(8) if v >> (7 - k) & 1}


def look(gb):
    """{(x, y): LINE, INSIDE or OUTLINE}: the gaps the drawing encloses are inside, open gaps stay see-through."""
    line = drawn(gb)
    xs, ys = [x for x, _ in line], [y for _, y in line]
    x0, x1, y0, y1 = min(xs) - 1, max(xs) + 1, min(ys) - 1, max(ys) + 1
    near = lambda q: ((q[0] - 1, q[1]), (q[0] + 1, q[1]), (q[0], q[1] - 1), (q[0], q[1] + 1))
    out, todo = {(x0, y0)}, [(x0, y0)]
    while todo:
        for q in near(todo.pop()):
            if x0 <= q[0] <= x1 and y0 <= q[1] <= y1 and q not in line and q not in out:
                out.add(q)
                todo.append(q)
    pic = {(x, y): INSIDE for x in range(x0, x1 + 1) for y in range(y0, y1 + 1) if (x, y) not in out}
    pic.update({q: LINE for q in line})
    pic.update({n: OUTLINE for q in list(pic) for n in near(q) if n in out})
    return pic


class Art:
    """Every picture of the hooks' table: its key, record and 4-bit patterns."""

    def __init__(self, get, graphics, outline=True, cmap=None):
        self.pages, self.recs, self.keys, self.at, self.pics = [bytearray()], [], {}, {}, {}
        self.paint = {}                 # record -> {(x, y): the painted colour}
        by, used = collections.defaultdict(list), set()
        for k, e in (cmap or {}).items():
            k = map_key(k) if isinstance(k, str) else k
            by[k[:2]].append((k, eight(e)))
        for g in graphics:
            gb = graphic(get, g)
            box = look(gb)
            x0, y0 = min(x for x, _ in box), min(y for _, y in box)
            paint = {}
            for key, v in by.get((kind_of(g), g), ()):
                spots = [((x0 + 8 * key[3] + i, y0 + key[2]), n) for i, n in enumerate(v) if n]
                if any(q in box for q, _n in spots):
                    used.add(key)
                paint.update((q, n) for q, n in spots if box.get(q, 0) and (outline or box[q] != OUTLINE))
            name = '%s:%04X' % (kind_of(g), g)
            for name, k, b in ((name, g, gb), (name + '-turned', None, turned(gb))):
                if k is None and not HERO_HI <= g:
                    continue
                k = key_of(MADE, b) if k is None else k
                if k in self.keys:
                    if self.pics[self.keys[k]] != look(b):
                        raise ValueError('two pictures with the key %04X (%s)' % (k, name))
                    continue
                self.keys[k] = len(self.recs)
                mine = paint if b is gb else {(7 - x, y): n for (x, y), n in paint.items()}     # turned() mirrors about x = 3.5
                if mine:
                    self.paint[len(self.recs)] = mine
                self.add(name, g, look(b), outline, mine)
        left = {k for ks in by.values() for k, _v in ks} - used
        if left:
            raise ValueError('no such place in a picture: %s' % (sorted(left)[:3],))

    def add(self, name, g, pic, outline, paint):
        x0, y0 = min(x for x, _ in pic), min(y for _, y in pic)
        w, h = (max(x for x, _ in pic) - x0) // 16 + 1, (max(y for _, y in pic) - y0) // 16 + 1
        if w * h > 16:
            raise ValueError('%s needs %d patterns' % (name, w * h))
        if len(self.pages[-1]) + w * h * 128 > 0x2000:
            self.pages.append(bytearray())
        pg = self.pages[-1]
        pal = HERO_PAL if HERO_LO <= g < HERO_HI else EXTRA_PAL if g in EXTRA else DEMON_PAL if g in DEMON else OWN
        self.recs.append(bytes([pal, x0 & 255, y0 & 255, w, h, ART_PAGE + len(self.pages) - 1, len(pg) // 128, w * h]))
        self.pics[len(self.recs) - 1] = pic
        val = lambda x, y: 0 if pic.get((x, y)) == OUTLINE and not outline else paint.get((x, y), pic.get((x, y), 0))
        first = 0x40 * (len(self.pages) - 1) + len(pg) // 128
        for t in range(w * h):
            tx, ty = x0 + t % w * 16, y0 + t // w * 16
            pg += bytes(val(tx + 2 * c, ty + r) << 4 | val(tx + 2 * c + 1, ty + r) for r in range(16) for c in range(8))
        self.at[name] = (w, list(range(first, first + w * h)))

    def tables(self, st):
        """The hooks' buckets, keys and records into the state page."""
        if RECS + 8 * len(self.recs) > 0x2000:
            raise ValueError('too many pictures for the state page')
        by = collections.defaultdict(list)
        for k, r in sorted(self.keys.items()):
            by[k & 255].append((k >> 8, r))
        at = TABLE
        for lo, ks in by.items():
            st[BUCK + 2 * lo:BUCK + 2 * lo + 2] = (SLOT6 + at).to_bytes(2, 'little')
            for i, (hi, r) in enumerate(ks):
                st[at:at + 4] = bytes([hi]) + (SLOT6 + RECS + 8 * r).to_bytes(2, 'little') + bytes([0x80 * (i == len(ks) - 1)])
                at += 4
        if at > PCODE:
            raise ValueError('key table over the page code')
        for r, b in enumerate(self.recs):
            st[RECS + 8 * r:RECS + 8 * r + 8] = b


def palette():
    """16 palettes of 16: line, inside, outline, then 12 entries free for painting (0xE3 is never shown)."""
    out = bytearray()
    for p in range(16):
        line = {HERO_PAL: 0xFF, EXTRA_PAL: DARK_CYAN, DEMON_PAL: DARK_GREEN}.get(p, INKS[p & 7])
        rest = 0x92 if line == 0 else 0
        out += bytes([0, line, rest, rest] + [INKS[i & 7] for i in range(12)])
    return bytes(out)


def is_avalon(snap):
    """The unpatched game's bytes at every named site (machine included), in a SkoolKit snapshot or a z80tonex one."""
    if getattr(snap, 'machine', None) is None and hasattr(snap, 'banks'):
        if getattr(snap, 'is128', False):
            return False
        from types import SimpleNamespace
        snap = SimpleNamespace(machine='48K', memory=bytes(hwaddr.BANK_SIZE) + bytes(snap.banks[5]) + bytes(snap.banks[2])
                               + bytes(snap.banks[0]))
    return T.accepts(snap)


class Patch:
    name = 'Legend of Avalon figures -> hardware sprites over the game\'s own pixels (alt ROM, state page, outline option)'
    uses_printer_buffer = False
    keep_printer_buffer = True          # NEXLOAD's printer buffer: the stub puts 0x5B00-0x5BFF back (lesson 2)
    hook_page_data = b''
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin, outside game memory

    def __init__(self, prof=None, rom_code=None, page_code=None, outline=True, memory=None, cmap=None):
        from .build import rom48
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code = bytes(rom_code or bytes.fromhex(h['rom']))
        code = bytearray(page_code or bytes.fromhex(h['page']))
        self.page_code = bytes(code)
        self.stub_extra = bytes.fromhex(h['setup']) + palette()
        self.outline, self.art, self.cmap = outline, None, cmap
        self.graphics = [int(g, 16) for g in self.prof['figures']['graphics']]
        self.tail_addr = None
        self.regblock = ROM_ORG + len(self.rom_code)
        if self.regblock + 20 > 0x3D00:
            raise ValueError('ROM hooks too long')
        if PCODE + len(self.page_code) > RECS:
            raise ValueError('state page code too long')
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        rom = rom48()
        if any(b != 0xFF for b in rom[ROM_ORG:self.regblock + 20]):
            raise ValueError('alt ROM hook range is not free ($FF) in the 48K ROM')
        page = bytearray(rom[0x2000:hwaddr.BANK_SIZE])
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        self.page = bytes(page)
        self.state0 = None
        self.sites = []
        for a, (sym, n, _k) in HK.items():
            old = T.expected(SITE_NAMES[a])[:n]
            self.sites.append((a, old, (b'\xc3' + self.syms[sym].to_bytes(2, 'little')).ljust(n, b'\0')))
        for n, new in (('local.hero.ink', b'\x79'), ('local.figure.ink', b'\x3a' + ROOM.to_bytes(2, 'little'))):
            self.sites.append((S(n), T.expected(n)[:len(new)], new))
        self.extra_banks = {}
        if memory is not None:
            self.make(memory)

    def make(self, get):
        """The pictures and the state page, from the game's own graphics."""
        self.art = Art(get, self.graphics, self.outline, self.cmap)
        st = bytearray(0x2000)
        st[PCODE:PCODE + len(self.page_code)] = self.page_code
        self.art.tables(st)
        st[V_PEND] = 0xFF
        self.state0 = bytes(st)
        self.pictures = b''.join(bytes(p).ljust(0x2000, b'\0') for p in self.art.pages)

    def apply(self, snap):
        if not is_avalon(snap):
            raise ValueError('Not the supported Legend of Avalon snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        n = hwaddr.BANK_SIZE
        self.make(lambda a: ram[a - n] if a >= n else 0)
        for a, old, new in self.sites:
            cur = bytes(ram[a - n:a - n + len(old)])
            if cur != old:
                raise ValueError('unexpected code at %04X (%s, expected %s)' % (a, cur.hex(), old.hex()))
        for a, old, new in self.sites:
            ram[a - n:a - n + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:n]), bytes(ram[n:2 * n]), bytes(ram[2 * n:])
        self.info = tailplace.place(self, snap, keep_printer_buffer=True)
        self.extra_banks = {ALT_PAGE // 2: self.page + self.state0}    # page 25: the state, its code and tables
        for i in range(0, len(self.pictures), n):
            self.extra_banks[ART_PAGE // 2 + i // n] = self.pictures[i:i + n].ljust(n, b'\0')
        game = bytes(n) + bytes(ram)
        self.start_pictures = startauto.auto(self.art.at, RECOLOUR['roles'], keep=GAME, plain=self.cmap and (lambda: self.unpainted(game)))

    def unpainted(self, game):
        """{bank: bytes} of the pictures without the colour map (startauto.py)"""
        n = hwaddr.BANK_SIZE
        data = b''.join(bytes(p).ljust(0x2000, b'\0') for p in Art(game.__getitem__, self.graphics, self.outline).pages)
        return {ART_PAGE // 2 + i // n: data[i:i + n].ljust(n, b'\0') for i in range(0, len(data), n)}


def build(z80, out, name, say=print):
    import hashlib
    import json
    from . import z80tonex as zt
    from .recolour import banks as recolour_banks
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    pp = tailplace.PlainAltrom(keep_printer_buffer=True)
    pp.uses_printer_buffer = True       # the tail restore: the stub keeps 0x5B00-0x5BFF as the snapshot has it
    zt.convert(z80, plain, None, True, quiet=True, patch=pp, keep_printer_buffer=True)
    boots = lambda nex, p: tailplace.boot_check(nex, z80, p) + tailplace.boot_check(nex, z80, p, nexload=True)
    bad = boots(plain, pp)
    say('Boots     : with and without NEXLOAD\'s printer buffer (the stub puts 0x5B00-0x5BFF back)')
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    cmap = colour_map()
    patch = Patch(cmap=cmap)
    spr = os.path.join(out, name + '_sprites.nex')
    zt.convert(z80, spr, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
    bad2 = boots(spr, patch)
    say(tailplace.line(patch.info))
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    same = startpics.told(spr, patch, say)
    offp = Patch(outline=False, cmap=cmap)
    offf = os.path.join(out, name + '_nooutline.nex')
    zt.convert(z80, offf, None, True, quiet=True, patch=offp, keep_printer_buffer=True)
    bad3 = boots(offf, offp)
    same = startpics.told(offf, offp, say) and same
    b0, b1 = open(spr, 'rb').read(), open(offf, 'rb').read()
    b0, b1 = (b''.join(d for _b, d in sorted(recolour_banks(q).items())) for q in (b0, b1))
    ndiff = sum(1 for x, y in zip(b0, b1) if x != y)
    say('Toggle    : "%s" %s  %s  %s, boot %s' % (figoutline.MENU, os.path.basename(offf), md5(offf),
                                                'the base with %d bytes of the pictures changed' % ndiff, 'OK' if not bad3 else 'MISMATCH'))
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump(dict(default=os.path.basename(spr), plain=os.path.basename(plain), colours={},
                       toggles=figoutline.toggle(os.path.basename(offf)), other=[]), f, indent=1)
    return not bad and not bad2 and not bad3 and same and ndiff > 0, patch


def colour_identity(peek):
    """The colour map's keys and the game bytes they follow: the figures' graphics."""
    d = hashlib.md5()
    for g in load_profile()['figures']['graphics']:
        d.update(graphic(peek, int(g, 16)))
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'avalon-1: KIND:graphic:line,byte', 'inputs': d.hexdigest(),
            'geometry': None}


def _build_of(nex, cmap=None):
    """This version's sprite .nex -> its patch made again from the game memory it holds, outlined or not as it is."""
    from . import figpaint
    from .recolour import banks
    have = banks(nex)
    if ALT_PAGE // 2 not in have or any(b not in have for b in RECOLOUR['roles']['banks']):
        raise ValueError('not an Avalon sprite build of this version')
    ram, n = have[5] + have[2] + have[0], hwaddr.BANK_SIZE
    get = lambda a: ram[a - n] if a >= n else 0
    p = Patch(memory=get)
    at, end = ROM_ORG - 0x2000, p.regblock - 0x2000            # the alt ROM page holds the start-up tail too: the hooks only
    if have[ALT_PAGE // 2][at:end] != p.page[at:end] or have[ALT_PAGE // 2][len(p.page):] != p.state0:
        raise ValueError('not an Avalon sprite build of this version')
    data = b''.join(have[b] for b in RECOLOUR['roles']['banks'])
    fig = sorted(p.art.at.items())[0][1]
    px = figpaint.pixels(data, fig)
    pic = next(p.art.pics[i] for i, r in enumerate(p.art.recs) if 0x40 * (r[5] - ART_PAGE) + r[6] == fig[1][0])
    x0, y0 = min(x for x, _ in pic), min(y for _, y in pic)
    outline = any((x - x0, y - y0) in px for (x, y), v in pic.items() if v == OUTLINE)
    p = Patch(outline=outline, cmap=cmap)
    p.make(get)
    return p


def recolour(nex, cmap):
    """This engine's sprite .nex + a colour map -> (new .nex, info): the pictures made again; anything else is refused."""
    from .recolour import splice
    p = _build_of(nex, cmap)
    data = p.pictures.ljust(len(RECOLOUR['roles']['banks']) * hwaddr.BANK_SIZE, b'\0')
    out, changed = splice(nex, {b: data[i * hwaddr.BANK_SIZE:(i + 1) * hwaddr.BANK_SIZE] for i, b in enumerate(RECOLOUR['roles']['banks'])})
    return out, {'banks changed': changed, 'map entries': len(cmap)}


def paint_figures(nex):
    """{KIND:graphic (and -turned): (columns, its patterns' places in the picture banks)} (figpaint)."""
    return _build_of(nex).art.at


# ---------------------------------------------------------------------------------------------
# The build's Next side, as the verify models it
# ---------------------------------------------------------------------------------------------
class NextState:
    def __init__(self, patch, speed=0):
        self.nr = {hwaddr.NR_TURBO: speed, NR_SLOT6: 0}
        self.attr = [[0, 0, 0, 0, 0] for _ in range(128)]
        self.pat = bytearray(PATBYTES)
        self.patp = 0
        self.sel = 0
        self.spi = self.spb = 0
        self.ports = []
        self.page = bytearray(patch.state0)
        self.npat = self.natt = 0

    def copy(self, patch):
        n = NextState(patch)
        n.nr, n.attr, n.pat, n.page = dict(self.nr), [list(a) for a in self.attr], bytearray(self.pat), bytearray(self.page)
        n.patp, n.spi, n.spb = self.patp, self.spi, self.spb
        return n

    def nextreg(self, reg, val):
        self.nr[reg] = val
        if 0x35 <= reg <= 0x39:
            self.attr[self.nr.get(0x34, 0) & 0x7F][reg - 0x35] = val

    def port(self, port, val):
        if port & 0xFF == 0x5B:
            self.pat[self.patp % PATBYTES] = val
            self.patp += 1
            self.npat += 1
        elif port & 0xFF == 0x57:               # sprite attributes: 4 bytes, a 5th when attribute 3 bit 6 is set
            a = self.attr[self.spi & 0x7F]
            a[self.spb] = val
            self.natt += 1
            self.spb += 1
            if self.spb == 4 and not a[3] & 0x40:
                a[4] = 0
                self.spb = 5
            if self.spb == 5:
                self.spi, self.spb = (self.spi + 1) & 0x7F, 0
        elif port == hwaddr.PORT_SPRITE_SLOT:
            self.patp = (val & 0x3F) * 256 + (128 if val & 0x80 else 0)
            self.spi, self.spb = val & 0x7F, 0
        elif port == hwaddr.PORT_NEXT_REG_SELECT:
            self.sel = val
        else:
            self.ports.append((port & 0xFF, val))

    def layer(self):
        """The sprite layer inside the clip window: {(x, y): (palette offset, index)} in ULA coordinates, a higher
        sprite in front."""
        out = {}
        for i in range(128):
            a0, a1, a2, a3, a4 = self.attr[i]
            if not a3 & 0x80:
                continue
            if not (a3 & 0x40 and a4 & 0x80):
                out[('not 4-bit', i)] = 1
                continue
            x = a0 + (a2 & 1) * 256 - 32
            y = a1 + (a4 & 1) * 256 - 32
            base = (a3 & 0x3F) * 256 + (128 if a4 & 0x40 else 0)
            for j in range(16):
                if not CLIP[2] <= y + j <= CLIP[3]:
                    continue
                for k in range(8):
                    b = self.pat[base + j * 8 + k]
                    for px, v in ((x + 2 * k, b >> 4), (x + 2 * k + 1, b & 15)):
                        if v and CLIP[0] <= px <= CLIP[1]:
                            out[(px, y + j)] = (a2 >> 4, v)
        return out


def shows(gb, x, y):
    """The plotter's own tests: a part inside the play area (its x + 8 below 0xE8, its rows below 0x70 or over the top)."""
    return any((x + dx) & 0xFFFF < 0xE8 and ((y + dy) & 255 < 0x70 or ((y + dy) & 255) + len(rows) > 256) for dx, dy, rows in parts(gb))


class Model:
    """The figures the build shows, from the plotter's calls and the game's memory (independent of the hooks' tables)."""

    def __init__(self, patch):
        self.patch = patch
        self.known = {}
        self.live = []                  # [key, hero, picture, colour, lit pixels]
        self.pend = None
        self.overflow = 0

    def copy(self):
        m = Model(self.patch)
        m.live, m.overflow = [list(e) for e in self.live], self.overflow
        m.pend = next((n for n, e in zip(m.live, self.live) if e is self.pend), None)
        return m

    def flush(self):
        if self.pend is not None:
            self.live = [e for e in self.live if e is not self.pend]
            self.pend = None

    def call(self, get, pc, R):
        ret = get(R[RSP]) | get((R[RSP] + 1) & 0xFFFF) << 8
        hl = R[6] << 8 | R[7]
        g = get(hl) | get((hl + 1) & 0xFFFF) << 8
        cls = CALLERS.get(ret, 0)
        art = self.patch.art
        gb = graphic(get, g) if cls and not CODE_LO <= g < CODE_HI else None
        n = art.keys.get(key_of(g, gb)) if gb and g >= MADE else None
        if n is None:
            self.flush()
            return 'scenery'
        key = (g, get(PX) | get(PX + 1) << 8, get(PY))
        at = next((e for e in self.live if e[0] == key), None)
        if get(MODE) != 1:
            if at is not self.pend or at is None:
                self.flush()
                at = next((e for e in self.live if e[0] == key), None)
            else:
                self.flush()
                at = None
            self.pend = at
            return 'erase'
        pal = art.recs[n][0]
        pal = pal if pal != OWN else (get(OBJECT) or get(ROOM)) & 7
        if at is not None:
            if at is self.pend:
                self.pend = None
            self.flush()
            at[3] = pal
            return 'again'
        if not shows(gb, *key[1:]):
            self.flush()
            return 'off'
        new = [key, cls == 1, {**look(gb), **art.paint.get(n, {})}, pal, drawn(gb)]
        if self.pend is not None:
            new[1] = self.pend[1]
            self.pend[:] = new
            self.pend = None
            return 'moved'
        if len(self.live) >= NLIVE:
            self.overflow += 1
            return 'overflow'
        at = len(self.live)
        if self.live and not new[1] and self.live[-1][1]:
            at -= 1
        self.live.insert(at, new)
        return 'new'

    @staticmethod
    def place(key):
        x, y = key[1] + 8, key[2] + 16
        return x - 65536 if x >> 15 else x, y

    def spots(self, e, which):
        x, y = self.place(e[0])
        for (a, b), v in which:
            q = (x + a, (y + b + 48) % 256 - 48)
            if CLIP[0] <= q[0] <= CLIP[1] and CLIP[2] <= q[1] <= CLIP[3]:
                yield q, v

    def expected(self, outline=True):
        out = {}
        for e in self.live:
            out.update((q, (e[3], v)) for q, v in self.spots(e, e[2].items()) if outline or v != OUTLINE)
        return out


class _Ports:
    def __init__(self, ns=None, ports=None):
        self.ns, self.ports = ns, ports

    def read_port(self, regs, port):
        if self.ns is not None and port == hwaddr.PORT_NEXT_REG_DATA:
            return self.ns.nr.get(self.ns.sel, 0)
        return 0xFF

    def write_port(self, regs, port, value, *x):
        if self.ns is not None:
            self.ns.port(port, value)
        else:
            self.ports.append((port & 0xFF, value))


class _Ov:
    """64K view of the live memory; writes stay in ov."""

    def __init__(self, get):
        self.get, self.ov = get, {}

    def __getitem__(self, a):
        v = self.ov.get(a)
        return self.get(a) if v is None else v

    def __setitem__(self, a, v):
        if a >= hwaddr.BANK_SIZE:
            self.ov[a] = v

    def __len__(self):
        return 65536


class _OvP(_Ov):
    """The build: alt ROM below 0x4000, sites patched, slot 6 = the state page while mapped."""

    def __init__(self, get, alt, psite, ns):
        _Ov.__init__(self, get)
        self.alt, self.psite, self.ns = alt, psite, ns
        self.romw = 0

    def _mapped(self, a):
        return SLOT6 <= a < SLOT6 + 0x2000 and self.ns.nr.get(NR_SLOT6) == SPAGE

    def __getitem__(self, a):
        if a < hwaddr.BANK_SIZE:
            return self.alt[a]
        if self._mapped(a):
            return self.ns.page[a - SLOT6]
        if PICS <= a < PICS + 0x2000 and self.ns.nr.get(NR_SLOT2, HOME2) != HOME2:
            return self.pictures[(self.ns.nr[NR_SLOT2] - ART_PAGE) * 0x2000 + a - PICS]
        v = self.ov.get(a)
        if v is not None:
            return v
        v = self.psite.get(a)
        if v is not None:
            return v
        return self.get(a)

    def __setitem__(self, a, v):
        if a < hwaddr.BANK_SIZE or PICS <= a < PICS + 0x2000 and self.ns.nr.get(NR_SLOT2, HOME2) != HOME2:
            self.romw += 1
        elif self._mapped(a):
            self.ns.page[a - SLOT6] = v
        else:
            self.ov[a] = v


def _alt(patch):
    from .build import rom48
    alt = bytearray(rom48())
    alt[0x2000:hwaddr.BANK_SIZE] = patch.page
    return alt


def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


MULT = (8, 4, 2, 1)             # not-address: 28 MHz cycles a T at NR 7 speed 0-3 (nexclash.pacerun's model)


def _run(sim, stop, limit=3000000, ns=None):
    """Run to stop (pc, sp). With ns (the build's Next side): -> 28 MHz cycles spent at the NR 7 speed in force at each
    instruction (8 a T at 3.5 MHz, 1 at 28 MHz), else True; False when the limit is reached first."""
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    pc, sp = stop
    n = cyc = 0
    nr = ns.nr if ns is not None else None
    while R[RPC] != pc or (sp is not None and R[RSP] != sp):
        if nr is not None:
            t0, m = R[RT], MULT[nr.get(hwaddr.NR_TURBO, 0) & 3]
            ops[mem[R[RPC]]]()
            cyc += (R[RT] - t0) * m
        else:
            ops[mem[R[RPC]]]()
        n += 1
        if n > limit:
            return False
    return cyc if nr is not None else True


def _lit(get, x, y):
    if not (0 <= x < 256 and 0 <= y < 192):
        return False
    a = hwaddr.SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x >> 3
    return bool(get(a) & (0x80 >> (x & 7)))


def event(patch, pc, get, R, ns, model, alt, psite, outline=True):
    """Both machines from the same state to the same resume point; the model updated; the sprite layer compared.
    -> (failures, kind, added T, (cells checked, cells with an uncovered figure pixel, original cells lit), what)."""
    from .simpool import machine
    from .z80n import install
    Sim = _rw()
    sym, n, kind = HK[pc]
    if kind == 'clear':
        stop = (CLEAR_BODY, None)
    else:
        stop = (get(R[RSP]) | get((R[RSP] + 1) & 0xFFFF) << 8, (R[RSP] + 2) & 0xFFFF)
    fl = []
    ports = []
    o = _Ov(get)
    so = machine(Sim, o, list(R), 'o')
    so.set_tracer(_Ports(ports=ports))
    t_o = R[RT]
    if not _run(so, stop):
        fl.append('original did not reach the resume point')
    p = _OvP(get, alt, psite, ns)
    p.pictures = patch.pictures
    sp = machine(Sim, p, list(R), 'p')
    install(sp, ns.nextreg)
    sp.set_tracer(_Ports(ns=ns))
    speed = ns.nr.get(hwaddr.NR_TURBO, 0)
    try:
        reached = _run(sp, stop, ns=ns)
    except Exception as x:                     # a broken hook running away (a negative control)
        return fl + ['hook crashed: %s' % str(x)[:80]], kind, 0, (0, 0, 0), None
    if reached is False:
        return fl + ['hook did not reach the resume point'], kind, 0, (0, 0, 0), None
    for i in CMP:
        if so.registers[i] != sp.registers[i]:
            fl.append('register %d: original %02X, patched %02X' % (i, so.registers[i], sp.registers[i]))
    if p.romw:
        fl.append('hook wrote the ROM')
    if ns.nr.get(hwaddr.NR_TURBO, 0) != speed:
        fl.append('speed not restored: entered at %d, left at %d' % (speed, ns.nr.get(hwaddr.NR_TURBO, 0)))
    if ns.nr.get(NR_SLOT2, HOME2) != HOME2:
        fl.append('slot 2 left mapped to page %d' % ns.nr[NR_SLOT2])
    if ns.nr.get(NR_SLOT6) != 0:
        fl.append('slot 6 left mapped to page %d' % ns.nr.get(NR_SLOT6))
    if ports != ns.ports:
        fl.append('port writes differ %s %s' % (ports[:3], ns.ports[:3]))
    del ns.ports[:]
    top = sp.registers[RSP]
    for a in set(o.ov) | set(p.ov):
        if top - 128 <= a < top:                # below SP at the resume point: dead stack (both machines' calls)
            if a not in o.ov and top - a > DEAD:
                fl.append('stack used %d bytes below SP' % (top - a))
            continue
        if a in RSTASH:                         # the build's own bytes: the clear site's never-run NOPs
            continue
        if o.ov.get(a, get(a)) != p.ov.get(a, get(a)):
            fl.append('memory %04X: original %02X, patched %02X (SP %04X)' % (a, o.ov.get(a, get(a)), p.ov.get(a, get(a)), top))
            break
    what = model.call(get, pc, R) if kind != 'clear' else (model.__init__(patch) or 'clear')
    order = [tuple(ns.page[LIVE + 16 * e + 3:LIVE + 16 * e + 8]) for e in ns.page[ORDER:ORDER + min(ns.page[V_N], NLIVE)]]
    mk = [(k[0] & 255, k[0] >> 8, k[1] & 255, k[1] >> 8, k[2]) for k, *_r in model.live]
    if order != mk:
        fl.append('figure order differs from the draw order (%s, model %s)' % (order[:4], mk[:4]))
    lay, exp = ns.layer(), model.expected(outline)
    if lay != exp:
        fl.append('sprite layer differs from the figures (%d extra, %d missing, %d other colour)' % (
            sum(k not in exp for k in lay), sum(k not in lay for k in exp), sum(k in lay and lay[k] != exp[k] for k in exp)))
    cells, uncov, lit, shown, have = set(), set(), set(), set(), set()
    after = lambda a: o.ov.get(a, get(a))
    for e in model.live:
        px = [q for q, _v in model.spots(e, ((q, 1) for q in e[4]))]
        if px and e is not model.pend:
            shown.add(e[0])
            if all(q in lay for q in px):
                have.add(e[0])
        for q in px:
            cl = (q[0] >> 3, q[1] >> 3)
            cells.add(cl)
            if _lit(after, *q):
                lit.add(cl)
                if q not in lay:
                    uncov.add(cl)
    model.seen = (shown, have)
    ns.t_o, ns.t_b = so.registers[RT] - t_o, reached / 8.0
    # the call's time in the build less the original's, in 3.5 MHz T (the original ran at the replay's 3.5 MHz)
    return fl, kind, reached / 8.0 - (so.registers[RT] - t_o), (len(cells), len(uncov), len(lit)), what


def lookchecks():
    """nexclash.lookcheck: not a plain import, as its picture writer is development-only and this module builds."""
    return importlib.import_module('nexclash.lookcheck')


def own_dots(get, R):
    """The dots the game's own plotter lights for this call on an empty screen (the original code, not the pictures)."""
    from .simpool import machine
    blank = _Ov(get)
    blank.ov = {hwaddr.SCREEN + i: 0 for i in range(0x1800)}        # not-address: the bitmap's bytes
    sim = machine(_rw(), blank, list(R), 'o')
    sim.set_tracer(_Ports(ports=[]))
    if not _run(sim, (get(R[RSP]) | get((R[RSP] + 1) & 0xFFFF) << 8, (R[RSP] + 2) & 0xFFFF)):
        return None
    screen = bytes(blank[hwaddr.SCREEN + i] for i in range(0x1800))     # not-address: the bitmap's bytes
    return lookchecks().lit(screen, CLIP[0], CLIP[2], CLIP[1] + 1, CLIP[3] + 1)


def own_look(patch, get, R, frame):
    """Each picture, the first time it is drawn: the body dots the .nex holds against the game's own drawing."""
    from . import figpaint
    hl = R[6] << 8 | R[7]
    g = get(hl) | get((hl + 1) & 0xFFFF) << 8
    art = patch.art
    n = art.keys[key_of(g, graphic(get, g))]
    if n in patch.compared:
        return
    name, fig = list(art.at.items())[n]
    x, y = Model.place((g, get(PX) | get(PX + 1) << 8, get(PY)))
    x0, y0 = min(a for a, _ in art.pics[n]), min(b for _, b in art.pics[n])
    body = {(x + x0 + a, y + y0 + b) for (a, b), v in figpaint.pixels(patch.pictures, fig).items() if v not in (INSIDE, OUTLINE)}
    body = {q for q in body if CLIP[0] <= q[0] <= CLIP[1] and CLIP[2] <= q[1] <= CLIP[3]}
    ink = own_dots(get, R)
    if ink:                                             # nothing lit: all of it outside the play area, compared later
        patch.compared.add(n)
        patch.own.add(frame, name.split(':')[0], body, ink)


def first_memory(rzx_path):
    """The game's memory in the recording's own snapshot (its graphics never change)."""
    from .simrun import play_rzx
    box = []

    class First:
        def on_sim(self, sim):
            m = getattr(sim.memory, 'm', sim.memory)
            box[:] = [bytes(m[a] for a in range(65536))]

        def on_frame(self, n):
            pass

        def before(self, pc):
            pass
    play_rzx(rzx_path, First(), stop=1)
    return box[0].__getitem__


def verify(patch, rzx_path, stop=None, progress=None, collect=0, outline=True):
    """Replay the RZX on the original; at every hook site run the original and the patched code to the same point
    and compare registers, memory, speed, slot 6 and ports; after each, the sprite layer against the figures the
    calls show (the model). -> (Counter, examples, states)."""
    from .simrun import play_rzx
    c = collections.Counter()
    ex = collections.defaultdict(list)
    states = []
    patch.seen = spritecheck.Passes()
    patch.own, patch.compared = lookchecks().Own(), set()
    if patch.art is None:
        patch.make(first_memory(rzx_path))
    alt = _alt(patch)
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}

    class H:
        def __init__(h):
            h.sim = None
            h.frame = 0
            h.pace = {}
            h.ft = h.fn = 0
            h.worst = (0, 0, 0)
            h.fpat = h.wpat = 0
            h.prev = None

        def get(h, a):
            m = h.sim.memory
            a &= 0xFFFF
            return m.m[a] if hasattr(m, 'm') else m[a]

        def on_sim(h, sim):
            h.sim = sim
            c['segments'] += 1
            h.ns = NextState(patch)
            h.model = Model(patch)

        def on_desync(h, *a):
            h.fail('replay desynchronised', a[:2])

        def fail(h, k, info=()):
            c[k + '!'] += 1
            if len(ex[k]) < 5:
                ex[k].append((h.frame,) + tuple(info))

        def on_frame(h, n):
            h.frame = n
            c['frames'] += 1
            if h.ft > h.worst[0]:
                h.worst = (h.ft, n, h.fn)
            h.ft = h.fn = h.fpat = 0
            if progress and n % 1000 == 0:
                progress(n, c)

        def before(h, pc):
            prev, h.prev = h.prev, pc
            if pc in INTER_SITE and prev not in (pc - 1, pc - 2, pc - 3, pc - 4):
                h.fail('jump into a patched instruction', (pc,))
            if pc not in HK:
                return
            R = h.sim.registers
            kind = HK[pc][2]
            c[kind] += 1
            want = collect and (kind == 'clear' and h.model.live or kind != 'clear')
            snap = (list(R), bytearray(h.get(a) for a in range(65536)), h.ns.copy(patch), h.model.copy()) if want else None
            np0, na0 = h.ns.npat, h.ns.natt
            fl, kind, t, vc, what = event(patch, pc, h.get, R, h.ns, h.model, alt, psite, outline)
            if snap and what and sum(1 for s in states if s[0] == what) < collect:
                states.append((what, pc) + snap)
            c['calls: ' + str(what)] += 1
            if what in ('new', 'moved', 'again'):
                own_look(patch, h.get, R, h.frame)
            if what == 'overflow':
                h.fail('a figure beyond the sprite set')
            if pc == PLOT:
                patch.seen.add(h.frame, *h.model.seen)
            c['T original'] += h.ns.t_o
            c['T build'] += h.ns.t_b
            c['pattern bytes uploaded'] += h.ns.npat - np0
            c['sprite attribute bytes'] += h.ns.natt - na0
            c['hook calls building patterns'] += h.ns.npat > np0
            h.fpat += h.ns.npat - np0
            h.wpat = max(h.wpat, h.fpat)
            c['hook T ' + kind] += t
            c['visible colour cells checked'] += vc[0]
            c['cells with a figure pixel not covered'] += vc[1]
            c['cells with the figure lit on the ULA (original)'] += vc[2]
            c['figures shown (sum over hooks)'] += len(h.model.live)
            c['figure layers compared'] += len(h.model.live)
            pk = h.pace.setdefault(kind, dict(calls=0, t=0, worst=0))
            pk['calls'] += 1
            pk['t'] += t
            pk['worst'] = max(pk['worst'], t)
            h.ft += t
            h.fn += 1
            for k in fl:
                h.fail('%s: %s' % (kind, k))

    hk = H()
    hk.counts = c                                        # hook_times reads the times here
    play_rzx(rzx_path, hk, stop=stop)
    m = getattr(hk, 'model', None)
    c['figures beyond the sprite set'] = getattr(m, 'overflow', 0)
    patch.counts = c
    patch.pace = dict(frames=c['frames'], per=hk.pace, worst=hk.worst)
    c['most pattern bytes in a frame'] = hk.wpat
    if not c['figure layers compared']:
        hk.fail('no figure shown: nothing verified')
    return c, ex, states


def unit_tests(patch, states, outline=True):
    """Every captured hook state again at all four CPU speeds, from the replay's state (its sprites, patterns and
    entries, with this build's page code and tables) and from an empty one (nothing shown). A clear case runs with
    the figures of a shown state. -> Counter, failures end in FAIL!"""
    c = collections.Counter()
    alt = _alt(patch)
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    for what, pc, R, mem, ns0, m0 in states:
        for speed in hooklib.CLOCKS:
            for fresh in (False, True):
                if fresh and what in ('moved', 'again', 'erase', 'clear'):
                    continue                    # these need the replay's shown figures
                get = mem.__getitem__
                ns = NextState(patch, speed) if fresh else ns0.copy(patch)
                ns.page[BUCK:] = patch.state0[BUCK:]    # this build's page code and tables
                ns.nr[hwaddr.NR_TURBO] = speed
                model = Model(patch) if fresh else m0.copy()
                fl, _k, _t, _v, _w = event(patch, pc, get, R, ns, model, alt, psite, outline)
                c['%s cases' % what] += 1
                if fl:
                    c['%s: %s FAIL!' % (what, fl[0])] += 1
    return c


NEGATIVES = (   # (name, hook label, replacement bytes): each must be caught by the verify or the unit cases
    ('an erased figure never taken out', 'neg_find', b'\xc9'),
    ('the room clear leaves the figures', 'neg_clr', b'\xc9'),
    ('a new figure in front of the hero', 'neg_front', b'\x3e\x01\x00'),
    ('every figure one colour', 'neg_col', b'\xaf\0'),
    ('a figure drawn without its picture', 'neg_up', b'\xc9'),
    ('speed left at 28 MHz', 'neg_spd', b'\0\0\0'),
    ('the fast body\'s exit leaves 28 MHz', 'neg_xit', b'\0\0\0'),
    ('R not set on the way out', 'neg_r', b'\0\0'),
    ('the fast body\'s exit leaves R', 'neg_rx', b'\0\0'),
)


def negative_patches(patch):
    out = []
    for name, sym, new in NEGATIVES:
        a = patch.syms[sym]
        rom, page = bytearray(patch.rom_code), bytearray(patch.page_code)
        if a >= SLOT6:
            off = a - SLOT6 - PCODE
            page[off:off + len(new)] = new
        else:
            off = a - ROM_ORG
            rom[off:off + len(new)] = new
        out.append((name, Patch(patch.prof, bytes(rom), bytes(page), patch.outline, cmap=patch.cmap)))
    return out


def hook_times(checker):
    """The hooked calls' T at 3.5 MHz: (the original's, the build's)."""
    c = checker.counts                                   # empty at the start: not to be tested with `or`
    return c['T original'], c['T build']


def pace_lines(patch):
    """The per-hook numbers of the last verify: each call's time in the build (every instruction at the NR 7 speed in
    force: the hooks at 28 MHz, a fast body too) less the original's, in 3.5 MHz T; below 0 a call paid back debt."""
    P = getattr(patch, 'pace', None)
    if not P:
        return []
    n = max(1, P['frames'])
    out = ['%s: %d calls, %.3f a frame, mean %+.0f T at 3.5 MHz a call (worst %+d)' % (
        k, v['calls'], v['calls'] / n, v['t'] / max(1, v['calls']), v['worst']) for k, v in sorted(P['per'].items())]
    tot = sum(v['t'] for v in P['per'].values())
    out.append('mean: %+.0f T at 3.5 MHz a frame over the original (pace %.3f, frames of 69888 T)' % (
        tot / n, 69888 / (69888 + tot / n)))
    w = P['worst']
    out.append('worst frame (%d): %+d T at 3.5 MHz by %d hook calls (pace %.3f; the debt carries it to later calls)' % (
        w[1], w[0], w[2], 69888 / (69888 + w[0])))
    return out


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (plotter hooks: each figure a sprite over the pixels, the play-area clear hides all)' % GAME)
    ok, patch = build(z80, out, name, say)
    say('Colours   : %s' % COLOUR_NOTE)
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        c, ex, states = verify(patch, r, stop=quick, collect=4)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
        if not u:
            fails['no unit case captured'] = 1
        offp = Patch(outline=False, cmap=patch.cmap)
        nq = min(quick or 3000, 3000)
        co = verify(offp, r, stop=nq, outline=False)[0]
        fails.update({'no outline: ' + k: v for k, v in co.items() if k.endswith('!')})
        outcomes = {}
        for nm, q in negative_patches(patch):
            nc = verify(q, r, stop=nq)[0]
            nu = unit_tests(q, states)
            outcomes[nm] = any(k.endswith('!') for k in nc) or any(k.endswith('FAIL!') for k in nu)
        runchecks.negatives(runchecks.RUN, outcomes)
        missed = [k for k, v in outcomes.items() if not v]
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Units     : %s; negative controls: %d of %d caught' % (
            ', '.join('%s %d' % (k, v) for k, v in sorted(u.items())), len(outcomes) - len(missed), len(outcomes)))
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d segments, %d plotter hooks, %d block hooks, %d play-area clears, '
            '%d figures shown (sum), %d figure layers, no-outline build %d frames -> %s' % (
                os.path.basename(str(r)), c['frames'], c['segments'], c['plot'], c['block'], c['clear'],
                c['figures shown (sum over hooks)'], c['figure layers compared'], co['frames'],
                'IDENTICAL' if not fails else 'FAILED %s' % fails))
        say('Calls     : %s' % ', '.join('%s %d' % (k[7:], v) for k, v in sorted(c.items()) if k.startswith('calls: ')))
        for ln in pace_lines(patch):
            say('Pace      : ' + ln)
        say('Uploads   : %d pattern bytes (%d hook calls built patterns, worst frame %d bytes), %d sprite attribute bytes' % (
            c['pattern bytes uploaded'], c['hook calls building patterns'], c['most pattern bytes in a frame'],
            c['sprite attribute bytes']))
        say('Figures   : ' + spritecheck.report(runchecks.RUN, patch.seen))
        lookcheck = lookchecks()
        say('Look      : ' + lookcheck.own(runchecks.RUN, patch.own))
        ok = ok and not patch.own.wrong
        ok = ok and not patch.seen.without
        method = ('at every hook exit, the colour cells under each shown figure\'s pixels in the play area: lit on the '
                  'ULA in the original, and lit with no opaque sprite pixel over them in the build')
        say('Colours   : method: %s; %d cells checked, %d with a figure pixel not covered, %d lit in the original' % (
            method, c['visible colour cells checked'], c['cells with a figure pixel not covered'],
            c['cells with the figure lit on the ULA (original)']))
        visiblecheck.report(runchecks.RUN, method, c['visible colour cells checked'],
                            c['cells with a figure pixel not covered'], c['cells with the figure lit on the ULA (original)'])
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:220]))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
