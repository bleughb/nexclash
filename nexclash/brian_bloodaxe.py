"""Brian Bloodaxe (The Edge, 1985, 48K) - engine 'brian_bloodaxe': every figure and item the game draws with its XOR
plotter is a solid hardware sprite over the game's own pixels (patch.xor-overlay-keep-ula). Facts and decisions:
games/brian_bloodaxe.md; hooks: asm/brian_bloodaxe_hooks.asm; sites: docs/sites/brian_bloodaxe.json.

A plot of a key (column, line, graphic, mirrored) that is lit is an erase, any other a draw. The hook at the two JPs into
the plotter keeps the list of lit keys: a draw shows its sprites, an erase leaves them until the figure's next draw takes
them over or the next pass ends them. The game keeps every write of its own: pixels, and the colour cells it uses as its
room map. The patterns of the 202 graphics, plain and mirrored, are made here: code 1 the body, 2 a 1-pixel outline, 3 a
closed gap (figmask), 4-15 paint. A graphic whose records have ink 0 on a coloured paper is drawn inside out (the ink is
the black ground), so its figure is the paper.
"""
import collections
import hashlib
import json
import os

from . import enginekit, figmask, figoutline, hooklib, hwaddr, runchecks, scenerypaint, seethrough
from . import sitetable, tailplace, visiblecheck

GAME = 'brian_bloodaxe'
T = sitetable.load(GAME)
S = T.site
PLOT, PLOTM, NUMBER = S('local.plot.jump'), S('local.mirror.jump'), S('local.plot.number')
PLAYER, OBJECT, CLEAR = S('local.player.plot'), S('local.object.plot'), S('local.clear.call')
MAIN, FIRST, ROOM, TEXT = S('main.loop'), S('local.pass.first'), S('screen.clear'), S('local.text.clear')
HAT, HATPLOT, DEATHRET = S('local.death.hat'), S('local.death.hat_plot'), S('local.death.clear_ret')
HAT0 = 240                      # not-address: DIR[HAT0 + n]: the helmet of graphic n (the asm's)
PLSL = 31                       # not-address: the slot of Brian and of his helmet (the highest sprite numbers)
HATROWS = 7                     # not-address: the rows of the helmet, set by the death at 0x6CF3
IRQ, MUSIC, IRQEND = S('local.irq.body'), S('local.irq.music'), S('local.irq.end')
MODE, PX, PLINE, PGFX = S('local.plotter.mode'), S('local.plot.x'), S('local.plot.line'), S('local.plot.graphic')
PROWS, PWIDTH, PID, RCOL = S('local.plot.rows'), S('local.plot.width'), S('local.plot.id'), S('local.rec.colour')
GFX, COUNT = S('gfx.table'), S('local.gfx.count')
VARS = 0x2A90                   # not-address: the hooks' variables in page PG (the asm's V_WIN)
V_WIN, V_LIT, V_HELD, V_CONT, V_RI = VARS, VARS + 1, VARS + 5, VARS + 9, VARS + 15
SPIKES = (S('local.spike.a'), S('local.spike.b'))
RECSIZE = S('figure.size')
RECORDS = (S('figure.table'), S('figure.count')), (S('local.table.more'), S('local.table.more_count'))
XOR = 0xAE                      # not-address: the opcode XOR (HL)
ROM_ORG = 0x386E                # not-address: the alt ROM image's free span starts here
ALT_PAGE = 24                   # not-address: Next page of alt ROM image 1 (0x2000-0x3FFF)
PG, PATPG = 26, 28              # not-address: Next pages of the tables and of the patterns (the asm's)
SLOT1, SLOT6 = 0x2000, 0xC000   # not-address: MMU slots 1 and 6, where the hooks map their pages
NR1, NR6 = hwaddr.NR_MMU0 + 1, hwaddr.NR_MMU0 + 6   # not-address: their registers
G1, G6 = 0xFF, 0                # not-address: the ROM, and the game's own page
SLOTS, SPRPAT, MASKS, CONF, DIR = 0x2700, 0x2980, 0x2A00, 0x2A80, 0x2B00   # not-address: page PG (the asm's)
RECS = (0x2F00, 0x386E), (0x3D00, 0x4000)    # not-address: the records' two places there, round the copy of the ROM hooks
CAPS = [4] * 16 + [8] * 4 + [12] * 2 + [0] * 9 + [6]   # sprites of slots 0-31; the player's is the last
# Graphics drawn inside out: every record of theirs has ink 0 on a coloured paper (374 records read); 172 is the other
# picture of 110. The ink is the ground, so the figure is the graphic's clear bits.
INVERSE = {32, 34, 54, 55, 56, 57, 75, 97, 98, 99, 100, 101, 102, 105, 106, 109, 110, 138, 139, 140, 143, 156, 157, 158,
           165, 172, 197}
CUT_MENU = 'Original cut killer'    # the NXC option: the killer stays cut by the death's clear, as in the original
DARK_WHITE, BRIGHT_WHITE = 7, 15        # not-address: colours are ink + 8 when bright
NEXT = [0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE3, 0x1C, 0x1F, 0xFC, 0xFF]
PAINT = [1, 2, 3, 4, 5, 6, 7, 10, 12, 13, 14, 15]      # colours of pattern codes 4-15, the same for every figure
T_ROW, T_BYTE = 246, 46         # not-address: T states of the plotter a row and a byte
HK = {PLOT: ('e_plot', 3, 0xC3, 'plot', None), PLOTM: ('e_plotm', 3, 0xC3, 'plot', None),
      CLEAR: ('e_clear', 3, 0xCD, 'clear', CLEAR + 3), MAIN: ('e_pass', 3, 0xCD, 'pass', FIRST),
      ROOM: ('e_room', 3, 0xC3, 'room', ROOM + 3), TEXT: ('e_text', 4, 0xC3, 'text', TEXT + 4),
      IRQ: ('e_isr', 3, 0xC3, 'irq', None), HAT: ('e_hat', 3, 0xCD, 'hat', HATPLOT)}
# The text screen before the game: any key or joystick fire ends it (an addition, the original has none). {site: (label, opcode,
# bytes)}; checked by text_cases(), which runs the whole screen, and not by event(): HALTs need their interrupts.
TX = {'local.text.line_wait': ('e_txw', 0xCD, 3), 'local.text.end_wait': ('e_txw', 0xCD, 3), 'local.text.letter': ('e_txt', 0xCD, 5),
      'local.text.last': ('e_txend', 0xC3, 3)}
TEXT_LETTERS, TEXT_LAST = 151, 1265     # not-address: frames into the text screen: its first letter, its last (it takes 1,298)
IRQ_SAVED = 10                  # not-address: bytes the handler has pushed over its return address at IRQ
SITE_NAMES = {PLOT: 'local.plot.jump', PLOTM: 'local.mirror.jump',
              CLEAR: 'local.clear.call', MAIN: 'main.loop', ROOM: 'screen.clear',
              TEXT: 'local.text.clear', IRQ: 'local.irq.body', HAT: 'local.death.hat'}
INTERIORS = tuple(a + k for a, h in HK.items() for k in range(1, h[1]))
CMP = hooklib.CMP_R             # every register, R included, but T and MEMPTR
DEAD = 40                       # not-address: stack bytes below SP the hooks may use
RSP, RPC, RT = 12, 24, 25       # not-address: simulator register indexes
NOTE = 'Brian Bloodaxe figure paint: one nibble per pixel of a graphics byte, 4-15 the paint colours'
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': 'docs/profiles/%s_colours.json' % GAME, 'clear': False, 'note': NOTE}
COLOURS = RECOLOUR['colours']
FIGURE_COLOURS = {'Brian': 'bright white, as in the original', 'every object': "the colour byte of its own record (ink, or the paper where the "
                  'graphic is drawn inside out)', 'thrown things': 'bright white', 'spikes': 'white', 'outline': 'black',
                  'closed gaps': 'black'}


def load_profile():
    return enginekit.load_profile(GAME)


def is_brian_bloodaxe(snap):
    """The unpatched game's bytes at every named site (machine included), in a SkoolKit snapshot or a z80tonex one."""
    if getattr(snap, 'machine', None) is None and hasattr(snap, 'banks'):
        if getattr(snap, 'is128', False):
            return False
        from types import SimpleNamespace
        snap = SimpleNamespace(machine='48K', memory=bytes(hwaddr.BANK_SIZE) + bytes(snap.banks[5]) + bytes(snap.banks[2])
                               + bytes(snap.banks[0]))
    return T.accepts(snap)


# ---- the graphics and their patterns ------------------------------------------------------------------------------
def graphic(peek, n):
    """Graphic number n -> (address, bytes a row, rows)."""
    a = GFX + 4 * n
    return peek(a) | peek(a + 1) << 8, peek(a + 2), peek(a + 3)


def mirror_sources(peek):
    """{number: the graphic its mirrored picture is made from}, from the object records. The game (0x7483) mirrors the 2 or 4
    pictures of a figure that turns round in the opposite order: number b + i holds graphic b + count - 1 - i, as the pictures
    are drawn already shifted and a mirrored one shifts the other way."""
    out = {}
    for table, count in RECORDS:
        for i in range(count):
            r = [peek(table + RECSIZE * i + k) for k in range(RECSIZE)]
            if r[0] and r[5] & 3:                   # a place, and flags that move it left or right
                n = 4 if r[6] & 1 else 2
                out.update({r[4] + k: r[4] + n - 1 - k for k in range(n)})
    return out


_PICS = {}


def picture(peek, n, cmap=None, rows=0):
    """Graphic n, or its top rows, as the sprites show it (figure())."""
    g, w, h = graphic(peek, n)
    h = rows or h
    paint = {}
    for a in range(g, g + w * h):
        e = (cmap or {}).get('%04X' % a)
        if e and e[0] == peek(a):                   # else another graphic than the painted one: its defaults
            paint[a - g] = [int(e[1][k], 16) if isinstance(e[1], str) else e[1][k] for k in range(8)]
    return figure(bytes(peek(a) for a in range(g, g + w * h)), w, n in INVERSE, paint)


def figure(data, w, inverse, paint=None):
    """The bytes of a graphic, w a row -> {(x, y): code}, x and y from -1 (the outline): 1 body, 2 outline, 3 closed gap, 4-15
    the paint ({byte: 8 codes}). Kept: every build and check asks for the same ones."""
    key = data, w, inverse, json.dumps(paint or {}, sort_keys=True)
    if key in _PICS:
        return _PICS[key]
    ink, over = set(), {}
    for i, v in enumerate(data):
        for k in range(8):
            if (v ^ (0xFF if inverse else 0)) >> (7 - k) & 1:
                p = i % w * 8 + k, i // w
                ink.add(p)
                if paint and i in paint and paint[i][k]:
                    over[p] = paint[i][k]
    body = figmask.body_masks([(8 * w, len(data) // w, ink)])[0].body | ink if ink else set()
    pic = {p: 2 for p in figoutline.outline(body)}
    pic.update({p: 3 for p in body - ink})
    pic.update({p: 1 for p in ink})
    pic.update(over)
    _PICS[key] = pic
    return pic


def tiles(pic):
    """-> [(column, row, 128 bytes)] of the 16 x 16 tiles that hold a pixel; tile (0, 0) starts at (-1, -1)."""
    t = {}
    for (x, y), c in pic.items():
        k = (x + 1) // 16, (y + 1) // 16
        if k not in t:
            t[k] = bytearray(128)
        i = (y + 1) % 16 * 8 + (x + 1) % 16 // 2
        t[k][i] |= c if (x + 1) & 1 else c << 4
    return [(c, r, bytes(d)) for (c, r), d in sorted(t.items(), key=lambda e: (e[0][1], e[0][0]))]


def mirror(pic, w):
    return {(8 * w - 1 - x, y): c for (x, y), c in pic.items()}


def work_lines(w, h):
    """The plotter's own time for w bytes by h rows in lines of 224 T, no contention."""
    return max(1, min(255, int(round(h * (T_ROW + T_BYTE * w) / 224.0))))


def fetches(w, h):
    """The plotter's instruction fetches (what it adds to R) for w bytes by h rows, mod 128."""
    return (4 + h * (37 + 6 * w)) % 128


def tables(peek, cmap=None, player=BRIGHT_WHITE, turned=None, cut=0):
    """-> (the data of page PG from SLOTS on, pattern bytes): the slots, the masks, the graphics' records."""
    page = bytearray(0x2000)
    off = lambda a: a - SLOT1
    base = 0
    for i, cap in enumerate(CAPS):
        page[off(SLOTS) + 16 * i + 8] = base if cap else 0
        page[off(SLOTS) + 16 * i + 9] = cap
        base += cap
    page[off(SPRPAT):off(SPRPAT) + 128] = b'\xff' * 128
    for f in range(8):                          # flags of a pattern line's cells: left (1 pixel), middle (8), right (7)
        for k in range(16):
            cell = 0 if k == 0 else 1 if k < 9 else 2
            if not f >> (2 - cell) & 1:
                page[off(MASKS) + 8 * f + k // 2] |= 0x0F if k & 1 else 0xF0
    page[off(CONF):off(CONF) + 3] = bytes([player, BRIGHT_WHITE, cut])
    (at, end), pats, seen, turned = RECS[0], bytearray(), {}, turned if turned is not None else mirror_sources(peek)
    wanted = [(n, n, 0, 0) for n in range(1, COUNT + 1)] + [(256 + n, turned[n], 1, 0) for n in sorted(turned)]
    for index, src, mir, rows in wanted + [(HAT0 + n, n, 0, HATROWS) for n in range(1, 9)]:
            _g, w, h = graphic(peek, src)
            h = rows or h
            pic = picture(peek, src, cmap, rows)
            t = tiles(mirror(pic, w) if mir else pic)
            n = index - 256 * mir
            if len(t) > max(CAPS):
                raise ValueError('graphic %d needs %d sprites' % (n, len(t)))
            data = b''.join(d for _c, _r, d in t)
            if data not in seen:
                seen[data] = len(pats) // 128
                pats += data
            rec = bytes([work_lines(w, h), len(t)]) + seen[data].to_bytes(2, 'little') + bytes([fetches(w, h)]) + bytes(r << 4 | c for c, r, _d in t)
            if at + len(rec) > end and end == RECS[0][1]:
                at, end = RECS[1]
            if at + len(rec) > end:
                raise ValueError('page %d is full' % PG)
            page[off(DIR) + 2 * index:off(DIR) + 2 * index + 2] = at.to_bytes(2, 'little')
            page[off(at):off(at) + len(rec)] = rec
            at += len(rec)
    pats += bytes(-len(pats) % 0x2000)
    return bytes(page), bytes(pats)


def palette():
    """256 sprite palette bytes: offset c = Spectrum colour c (ink, + 8 bright): 0 transparent, 1 the colour, 2 and 3 black,
    4-15 the paint colours."""
    out = bytearray()
    for c in range(16):
        out += bytes([0xE3, NEXT[c], 0, 0] + [NEXT[p] for p in PAINT])
    return bytes(out)


# ---- the patch -------------------------------------------------------------------------------------------------------
class Patch:
    name = 'Brian Bloodaxe figures and items -> hardware sprites over the XOR figures (alt ROM, tables in a page)'
    uses_printer_buffer = False
    hook_page_data = b''
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin, outside game memory
    plain_order = False                 # a negative control only: the mirrored pictures in the wrong order

    def __init__(self, prof=None, rom_code=None, page_code=None, cmap=None, player=BRIGHT_WHITE, outline=2, see=0, cut=0):
        """player: the colour of Brian; outline: 2, or 0 = none; see: 1 = no outline and no filled gap (the original's look)."""
        from .build import rom48
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code = rom_code or bytes.fromhex(h['rom'])
        self.page_code = page_code or bytes.fromhex(h['page'])
        self.cmap = load_colours() if cmap is None else cmap
        self.player, self.outline, self.see, self.cut = player, outline, see, cut
        self.setup = bytes.fromhex(h['setup'])
        self.stub_extra = self.setup + palette()
        self.tail_addr = S('start.tail')
        self.regblock = ROM_ORG + len(self.rom_code)
        if self.regblock + 20 > 0x3D00:         # not-address: the ROM's font
            raise ValueError('ROM hooks too long')
        if len(self.page_code) > SLOTS - SLOT1:
            raise ValueError('page code too long')
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        rom = rom48()
        if any(b != 0xFF for b in rom[ROM_ORG:self.regblock + 20]):
            raise ValueError('alt ROM hook range is not free ($FF) in the 48K ROM')
        page = bytearray(rom[0x2000:hwaddr.BANK_SIZE])
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        self.page = bytes(page)
        self.sites = []
        for a, (sym, n, op, _k, _r) in HK.items():
            old = T.expected(SITE_NAMES[a])[:n]
            self.sites.append((a, old, (bytes([op]) + self.syms[sym].to_bytes(2, 'little')).ljust(n, b'\0')))
        for name, (sym, op, n) in TX.items():
            self.sites.append((S(name), T.expected(name)[:n], (bytes([op]) + self.syms[sym].to_bytes(2, 'little')).ljust(n, b'\0')))
        self.sites.append((IRQEND, T.expected('local.irq.end')[:1], b'\xc9'))      # RET into e_isr
        self.extra_banks = {}

    def make_tables(self, peek):
        turned = {n: n for n in mirror_sources(peek)} if self.plain_order else None
        data, self.pats = tables(peek, self.cmap, self.player, turned, self.cut)
        page = bytearray(self.page_code + data[len(self.page_code):])
        page[ROM_ORG - SLOT1:ROM_ORG - SLOT1 + len(self.rom_code)] = self.rom_code     # the interrupt finds e_isr here too
        self.hookpage = bytes(page)
        npages = len(self.pats) // 0x2000
        o = self.syms['opts'] - self.setup_call
        self.stub_extra = self.setup[:o] + bytes([self.outline, 3, npages, self.see]) + self.setup[o + 4:] + palette()
        b = {ALT_PAGE // 2: self.page + bytes(0x2000), PG // 2: self.hookpage + bytes(0x2000)}
        pats = self.pats + bytes(-len(self.pats) % hwaddr.BANK_SIZE)
        for k in range(0, len(pats), hwaddr.BANK_SIZE):
            b[PATPG // 2 + k // hwaddr.BANK_SIZE] = pats[k:k + hwaddr.BANK_SIZE]
        return b

    def apply(self, snap):
        if not is_brian_bloodaxe(snap):
            raise ValueError('Not the supported Brian Bloodaxe snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        n = hwaddr.BANK_SIZE
        for a, old, new in self.sites:
            cur = bytes(ram[a - n:a - n + len(old)])
            if cur != old:
                raise ValueError('unexpected code at %04X (%s, expected %s)' % (a, cur.hex(), old.hex()))
        banks = self.make_tables(lambda a: ram[a - n])
        for a, old, new in self.sites:
            ram[a - n:a - n + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:n]), bytes(ram[n:2 * n]), bytes(ram[2 * n:])
        self.info = tailplace.place(self, snap)
        banks[ALT_PAGE // 2] = self.page + bytes(0x2000)
        self.extra_banks = banks


def build(z80, out, name, say=print):
    from . import z80tonex as zt
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    pp = tailplace.PlainAltrom()
    pp.tail_addr = S('start.tail')
    zt.convert(z80, plain, None, True, quiet=True, patch=pp)
    bad = tailplace.boot_check(plain, z80, pp)
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    ok, first, files = not bad, None, {}
    for suffix, what, kw in (
            ('', 'Sprites   ', {}),
            ('_nooutline', figoutline.MENU, dict(outline=0)),
            ('_seethrough', seethrough.MENU, dict(see=1)),
            ('_cutkiller', CUT_MENU, dict(cut=1))):
        p = Patch(**kw)
        f = os.path.join(out, name + '_sprites%s.nex' % suffix)
        zt.convert(z80, f, None, True, quiet=True, patch=p)
        bad = tailplace.boot_check(f, z80, p)
        ok = ok and not bad
        files[suffix] = os.path.basename(f)
        if first is None:
            first = p
            say(tailplace.line(p.info))
        say('%s: %s  %s  boot %s' % (what, os.path.basename(f), md5(f), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    toggles = dict(figoutline.toggle(files['_nooutline']))
    toggles.update(seethrough.toggle(files['_seethrough']))
    toggles[CUT_MENU] = {'default': files['_cutkiller']}
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump({'default': files[''], 'plain': name + '.nex', 'toggles': toggles}, f, indent=1)
    return ok, first


# ---- painting (docs/COLOURS.md) -----------------------------------------------------------------------------------------
def load_colours():
    from . import recolour as rc
    p = rc.build_colours_path(os.path.join(rc.HERE, COLOURS))
    if not p or not os.path.exists(p):
        return {}
    d = json.load(open(p))
    return d.get('map', d)


def colour_identity(peek):
    b = bytes(peek(a) for n in range(1, COUNT + 1) for g, w, h in [graphic(peek, n)] for a in range(g, g + w * h))
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'brian-bloodaxe-gfx-1: %04X graphics byte, bit = pixel',
            'inputs': hashlib.md5(b).hexdigest(), 'geometry': None}


def recolour(nex, cmap):
    """Built sprite .nex bytes + colour map -> (new .nex bytes, info). Refuses a .nex that is not this engine's build."""
    from .recolour import banks, nex_peek, splice
    have = banks(nex)
    if not {5, 2, 0, ALT_PAGE // 2, PG // 2, PATPG // 2} <= set(have):
        raise ValueError('not a Brian Bloodaxe sprite build')
    peek = nex_peek(nex)
    p = Patch(cmap=cmap)
    for a, _old, new in p.sites:
        if bytes(peek(a + k) for k in range(len(new))) != new:
            raise ValueError("patch site 0x%04X does not hold this build's hook" % a)
    new = p.make_tables(peek)
    new.pop(ALT_PAGE // 2)
    if have[PG // 2][:len(p.page_code)] != p.page_code:
        raise ValueError("hook code differs from this version's (rebuild with nexclash.py auto)")
    if not set(new) <= set(have):
        raise ValueError('the painted patterns need more banks than the build has')
    p.player = have[PG // 2][CONF - SLOT1]
    p.cut = have[PG // 2][CONF - SLOT1 + 2]     # the built option stays
    new = p.make_tables(peek)
    new.pop(ALT_PAGE // 2)
    out, changed = splice(nex, new)
    used = [k for k in cmap if cmap[k][0] == peek(int(k, 16))]
    return out, {'banks changed': changed, 'map entries used': len(used), 'map entries ignored': len(cmap) - len(used)}


scenery_map = scenerypaint.ula_map


# ---- the build's Next side, as the verify models it ---------------------------------------------------------------------
class NextState:
    def __init__(self, patch, speed=0):
        self.nr = {hwaddr.NR_TURBO: speed, NR1: G1, NR6: G6}
        self.attr = [[0, 0, 0, 0, 0] for _ in range(128)]
        self.pat = bytearray(hwaddr.BANK_SIZE)
        self.patp = self.sel = 0
        self.pages = {PG: bytearray(patch.hookpage)}
        self.rom_pats = patch.pats
        self.ports, self.line, self.step, self.moved = [], 100, 4, 0
        self.dirty, self.img, self.polls = set(range(128)), [None] * 128, 0

    def nextreg(self, reg, val):
        self.nr[reg] = val
        if 0x35 <= reg <= 0x39:
            i = self.nr.get(0x34, 0) & 0x7F
            self.attr[i][reg - 0x35] = val
            self.dirty.add(i)

    def port(self, port, val):
        if port & 0xFF == 0x5B:
            self.pat[self.patp % hwaddr.BANK_SIZE] = val
            self.patp += 1
            self.moved += 1
        elif port == hwaddr.PORT_SPRITE_SLOT:
            self.patp = (val & 0x3F) * 256 + (128 if val & 0x80 else 0)
            p = self.patp // 128
            self.dirty |= {i for i in range(128) if (self.attr[i][3] & 0x3F) * 2 + (self.attr[i][4] >> 6 & 1) == p}
        elif port == hwaddr.PORT_NEXT_REG_SELECT:
            self.sel = val
        else:
            self.ports.append((port & 0xFF, val))

    def read(self):
        if self.sel == 0x1F:                    # the video line goes on by itself
            self.line = (self.line + self.step) % 312
            self.polls += 1
            return self.line & 255
        if self.sel == 0x1E:
            return self.line >> 8
        return self.nr.get(self.sel, 0)

    def var(self, a, v=None):
        """The hooks' variable at a (set to v)."""
        if v is not None:
            self.pages[PG][a - SLOT1] = v
        return self.pages[PG][a - SLOT1]

    def visible(self, i):
        return bool(self.attr[i][3] & 0x80)

    def pixels(self, i):
        """Sprite i on the picture: frozenset of (x, y, code, colour); None = not shown."""
        if i in self.dirty:
            self.dirty.discard(i)
            a0, a1, a2, a3, a4 = self.attr[i]
            if not a3 & 0x80:
                self.img[i] = None
            elif not (a3 & 0x40 and a4 & 0x80) or a2 & 0x0E:
                self.img[i] = frozenset([(-99, i, 0, 0)])      # not a plain 4-bit sprite: matches nothing
            else:
                x, y, pal = a0 + (a2 & 1) * 256 - 32, a1 - 32, a2 >> 4
                base = (a3 & 0x3F) * 256 + (128 if a4 & 0x40 else 0)
                out = set()
                for j in range(16):
                    if 0 <= y + j < 192:
                        for k in range(16):
                            b = self.pat[base + j * 8 + k // 2]
                            b = b & 15 if k & 1 else b >> 4
                            if b and 0 <= x + k < 256:
                                out.add((x + k, y + j, b, pal))
                self.img[i] = frozenset(out)
        return self.img[i]

    def figures(self):
        """The slots' pictures: {slot: set of (x, y, code, colour)} of the slots that show a sprite."""
        out, i = {}, 0
        for s, cap in enumerate(CAPS):
            on = [self.pixels(k) for k in range(i, i + cap) if self.visible(k)]
            if on:
                out[s] = frozenset().union(*on)
            i += cap
        if any(self.visible(k) for k in range(i, 128)):
            out[-1] = frozenset()
        return out


class _Ports:
    def __init__(self, ns=None, ports=None):
        self.ns, self.ports = ns, ports

    def read_port(self, regs, port):
        return self.ns.read() if self.ns is not None and port == hwaddr.PORT_NEXT_REG_DATA else 0xFF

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
    """The build: alt ROM below 0x4000, sites patched, the hook page at slot 1 and a pattern page at slot 6 while mapped."""

    def __init__(self, get, alt, psite, ns):
        _Ov.__init__(self, get)
        self.alt, self.psite, self.ns, self.romw = alt, psite, ns, 0

    def __getitem__(self, a):
        if SLOT1 <= a < SLOT1 + 0x2000 and self.ns.nr[NR1] != G1:
            return self.ns.pages[self.ns.nr[NR1]][a - SLOT1]
        if a < hwaddr.BANK_SIZE:
            return self.alt[a]
        if SLOT6 <= a < SLOT6 + 0x2000 and self.ns.nr[NR6] != G6:
            return self.ns.rom_pats[(self.ns.nr[NR6] - PATPG) * 0x2000 + a - SLOT6]
        v = self.ov.get(a)
        if v is None:
            v = self.psite.get(a)
        return self.get(a) if v is None else v

    def __setitem__(self, a, v):
        if SLOT1 <= a < SLOT1 + 0x2000 and self.ns.nr[NR1] != G1:
            self.ns.pages[self.ns.nr[NR1]][a - SLOT1] = v
        elif a < hwaddr.BANK_SIZE:
            self.romw += 1
        elif SLOT6 <= a < SLOT6 + 0x2000 and self.ns.nr[NR6] != G6:
            self.romw += 1
        else:
            self.ov[a] = v


def _alt(patch):
    from .build import rom48
    alt = bytearray(rom48())
    alt[0x2000:hwaddr.BANK_SIZE] = patch.page
    return alt


def _run(sim, stop, limit=3000000, sp=None):
    """Run to stop (sp: with the stack there: an interrupted ROM address can be one the handler runs too)."""
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while R[RPC] != stop or sp is not None and R[RSP] != sp:
        ops[mem[R[RPC]]]()
        n += 1
        if n > limit:
            return False
    return True


def plotted(get):
    """The plot at hand -> (address of its graphic, bytes a row, rows)."""
    return get(PGFX) | get(PGFX + 1) << 8, get(PWIDTH), get(PROWS)


class Model:
    """What the sprites must show, worked out from the game's plots alone (no hook code): the lit keys, the figures erased
    since the last pass, their pictures in their colours with the sea's cells left out."""

    def __init__(self, player=BRIGHT_WHITE, keep=True):
        """keep: the death's clear takes only Brian away, and his helmet falls as sprites in front."""
        self.player, self.lit, self.last, self.wait, self.who = player, {}, None, [], 3
        self.keep = keep

    def colour(self, get, n):
        """-> the figure's colour, or None: the original shows nothing (ink and paper alike)."""
        if self.who == 1:
            return self.player
        if self.who == 2:
            c = get(RCOL)
            ink, paper = c & 7, c >> 3 & 7
            return None if ink == paper else (ink or paper) | (c >> 3 & 8)
        return DARK_WHITE if n in SPIKES else BRIGHT_WHITE

    def picture(self, get, n):
        g, w, h = plotted(get)                  # the very bytes the plotter is about to draw, mirrored ones too
        return figure(bytes(get(a) for a in range(g, g + w * h)), w, n in INVERSE)

    def plot(self, get, mir):
        """-> (kind of event, key, figure entry)."""
        x, y, n = get(PX) >> 3 & 31, get(PLINE), get(PID)
        w, h = get(PWIDTH), get(PROWS)
        who, col = self.who, self.colour(get, n)
        self.who = 3
        key = x, y, n, mir
        if key in self.lit:
            self.last = self.lit.pop(key)
            self.wait.append(self.last)
            return 'erase', key, self.last
        pic = {}
        if col is not None:
            for (px, py), c in self.picture(get, n).items():
                X, Y = 8 * x + px, y + py
                if 0 <= X < 256 and 0 <= Y < 192:
                    a = get(hwaddr.ATTR + Y // 8 * 32 + X // 8)
                    if (a & 7) != (a >> 3 & 7) or not a & 7:
                        pic[X, Y] = c
        e = dict(px=frozenset((X, Y, c, col) for (X, Y), c in pic.items()), who=who, box=(x, y, w, h), key=key, col=col)
        if self.last is not None and self.last['who'] == who and any(e2 is self.last for e2 in self.wait):
            self.wait = [e2 for e2 in self.wait if e2 is not self.last]      # taken over
        self.last = None
        self.lit[key] = e
        return 'draw', key, e

    def hat(self, get):
        """One step of the helmet's fall: the top rows of Brian's graphic (the plotter's rows say how many), over all."""
        if not self.keep or get(PID) > 8:
            return
        x, y, n = get(PX) >> 3 & 31, get(PLINE), get(PID)
        pic = {}
        for (px, py), c in self.picture(get, n).items():
            X, Y = 8 * x + px, y + py
            if 0 <= X < 256 and 0 <= Y < 192:
                a = get(hwaddr.ATTR + Y // 8 * 32 + X // 8)
                if (a & 7) != (a >> 3 & 7) or not a & 7:
                    pic[X, Y] = c
        self.lit = {k: v for k, v in self.lit.items() if not v.get('hat')}
        self.lit[x, y, n, 0] = dict(px=frozenset((X, Y, c, self.player) for (X, Y), c in pic.items()), who=1,
                                    box=(x, y, get(PWIDTH), get(PROWS)), key=(x, y, n, 0), col=self.player, hat=True)

    def tile(self, get, death=False):
        """death: the clear is the one of the death."""
        x, y, w, h = get(PX) >> 3 & 31, get(PLINE), get(PWIDTH), get(PROWS)
        n = 0
        for e in list(self.lit.values()) + self.wait:
            ex, ey, ew, eh = e['box']
            if death and self.keep and e['who'] != 1:
                continue                                        # the killer and what is with it stay whole
            if (ex, ey) == (x, y) and get(MODE - 1) == 0x3E:    # not-address: the clear of its own box
                self.lit = {k: v for k, v in self.lit.items() if v is not e}
                self.wait = [v for v in self.wait if v is not e]
                n += 1
            elif x < ex + ew and ex < x + w and y < ey + eh and ey < y + h:
                e['px'] = frozenset()
                n += 1
        return n

    def flush(self):
        self.wait, self.last = [], None

    def clear(self):
        self.lit, self.who = {}, 3
        self.flush()

    def shown(self):
        return [e['px'] for e in list(self.lit.values()) + self.wait if e['px']]


def compare(ns, model):
    """The sprites on the screen against the model -> failures."""
    got, want = collections.Counter(f for f in ns.figures().values() if f), collections.Counter(model.shown())
    if got == want:
        return []
    more, less = got - want, want - got
    fl = ['%d figure(s) shown that should not be, %d missing or different' % (sum(more.values()), sum(less.values()))]
    return fl


WATCH = {PLAYER: 1, OBJECT: 2}          # not patched: where the game says who plots next
OBJ_RET, NOT_OBJ_RET = S('local.object.ret_b'), FIRST       # unit cases: a return address of an object's plot, and any other


def event(patch, pc, get, R, ns, alt, psite, model):
    """Both machines from the same state to the same resume point. -> (failures, kind, hook T at 28 MHz, plotter T)."""
    from .simpool import machine
    from .sk import _rw_simulator
    from .z80n import install
    Sim = _rw_simulator()
    _sym, _n, _op, kind, stop = HK[pc]
    sp0 = R[RSP]
    if stop is None:
        at = sp0 + (IRQ_SAVED if kind == 'irq' else 0)
        stop = get(at) | get((at + 1) & 0xFFFF) << 8
    fl, ports = [], []
    back = at + 2 if kind == 'irq' else None
    figure = kind == 'plot' and get(MODE) == XOR
    ev = None
    if figure:
        ev = model.plot(get, pc == PLOTM)
    elif kind == 'plot':
        model.tile(get)
    elif kind == 'clear':
        model.tile(get, get(sp0) | get((sp0 + 1) & 0xFFFF) << 8 == DEATHRET)
    elif kind == 'hat':
        model.hat(get)
    elif kind == 'pass':
        model.flush()
    elif kind in ('room', 'text'):
        model.clear()
    o = _Ov(get)
    so = machine(Sim, o, list(R), 'o')
    so.set_tracer(_Ports(ports=ports))
    if not _run(so, stop, sp=back):
        fl.append('original did not reach the resume point')
    p = _OvP(get, alt, psite, ns)
    sp = machine(Sim, p, list(R), 'p')
    sp.int_active = 0                           # no interrupt is taken here, so none can upset a hook's LD A,I either
    install(sp, ns.nextreg)
    sp.set_tracer(_Ports(ns=ns))
    speed, ns.moved, ns.polls = ns.nr[hwaddr.NR_TURBO], 0, 0
    try:
        reached = _run(sp, stop, sp=back)
    except Exception as x:                      # a broken hook running away (a negative control)
        return fl + ['hook crashed: %s' % str(x)[:80]], kind, 0, 0, ev
    if not reached:
        return fl + ['hook did not reach the resume point'], kind, 0, 0, ev
    for i in CMP:
        if so.registers[i] != sp.registers[i]:
            fl.append('register %d: original %02X, patched %02X' % (i, so.registers[i], sp.registers[i]))
    if p.romw:
        fl.append('hook wrote the ROM or a pattern page')
    if ns.nr[hwaddr.NR_TURBO] != speed:
        fl.append('speed not restored: entered at %d, left at %d' % (speed, ns.nr[hwaddr.NR_TURBO]))
    if ns.nr[NR1] != G1 or ns.nr[NR6] != G6:
        fl.append('slot 1 or 6 left mapped')
    if ns.var(V_WIN):
        fl.append('a window left open')
    if ports != ns.ports:
        fl.append('port writes differ %s %s' % (ports[:3], ns.ports[:3]))
    del ns.ports[:]
    if figure and not ns.polls:
        fl.append('no wait for the plot\'s time')
    top = sp.registers[RSP]
    for a in set(o.ov) | set(p.ov):
        if top - 64 <= a < top:                 # below SP at the resume point: dead stack
            if a not in o.ov and top - a > DEAD:
                fl.append('stack used %d bytes below SP' % (top - a))
            continue
        if o.ov.get(a, get(a)) != p.ov.get(a, get(a)):
            fl.append('memory %04X: original %02X, patched %02X (SP %04X)' % (a, o.ov.get(a, get(a)), p.ov.get(a, get(a)), top))
            break
    if kind != 'irq':
        fl += compare(ns, model)
    return fl, kind, sp.registers[RT] - so.registers[RT], so.registers[RT] - R[RT], ev


VIS_METHOD = ('at each draw, the cells where the figure\'s ink is drawn: a cell still holds the clash when a pixel of that ink is not under '
              "the figure's own sprite pixels (sea cells left out: the original shows nothing there); original: the cells whose colour is not the figure's own")


def visible_cells(get, e, n):
    """-> (cells checked, cells with figure ink no sprite covers, cells the original shows in another colour)."""
    g, w, h = plotted(get)
    x, y = e['box'][:2]
    if not e['px']:
        return 0, 0, 0
    over = {(X, Y) for X, Y, _c, _p in e['px']}
    cells, open_, other = set(), set(), set()
    flip = 0xFF if n in INVERSE else 0
    for r in range(h):
        for b in range(w):
            v = get(g + r * w + b) ^ flip
            c = x + b
            if not v or c > 31 or y + r > 191:
                continue
            a = get(hwaddr.ATTR + (y + r) // 8 * 32 + c)
            ink, paper = a & 7, a >> 3 & 7
            if ink == paper:
                continue
            k = (y + r) // 8, c
            cells.add(k)
            if ((paper if flip else ink) | a >> 3 & 8) != e['col']:
                other.add(k)
            for i in range(8):
                if v >> (7 - i) & 1 and (8 * c + i, y + r) not in over:
                    open_.add(k)
    return len(cells), len(open_), len(other)


def verify(patch, rzx_path, stop=None, progress=None, collect=0):
    """Replay the RZX on the original; at every hook site run the original and the patched code to the same point and compare
    registers, memory, ports and every sprite on the screen with Model. -> (Counter, examples, states)."""
    from .simrun import play_rzx
    c = collections.Counter()
    ex = collections.defaultdict(list)
    states = []
    alt = _alt(patch)
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    old = {a: bytes(o) for a, o, _n in patch.sites}

    class H:
        def __init__(h):
            h.sim, h.frame, h.pace, h.ft, h.fn, h.worst, h.n = None, 0, {}, 0, 0, (0, 0, 0), collections.Counter()

        def get(h, a):
            return h.sim.memory[a]

        def fail(h, k, info=()):
            c[k + '!'] += 1
            if len(ex[k]) < 5:
                ex[k].append((h.frame,) + tuple(info))

        def on_desync(h, *a):
            h.fail('replay desynchronised', a[:2])

        def on_sim(h, sim):
            h.sim = sim
            c['segments'] += 1
            m = sim.memory
            patch.make_tables(lambda a: m[a])
            h.ns, h.model = NextState(patch), Model(patch.player, not patch.cut)
            want = collections.defaultdict(dict)    # opcode -> {pc: call}: the sites and the bytes inside them
            for a in HK:
                want[m[a]][a] = lambda a=a: h.site(a)
            for a in WATCH:
                want[m[a]][a] = lambda a=a: setattr(h.model, 'who', WATCH[a])
            for a, hk in HK.items():
                for k in range(1, hk[1]):
                    want[m[a + k]][a + k] = lambda a=a, k=k: h.inside(a, k)
            R = sim.registers
            for op, d in want.items():
                def wrap(f, d):
                    def g():
                        q = d.get(R[RPC])
                        if q:
                            q()
                        f()
                    return g
                sim.opcodes[op] = wrap(sim.opcodes[op], d)

        def on_frame(h, n):
            h.frame = n
            c['frames'] += 1
            if h.ft > h.worst[0]:
                h.worst = (h.ft, n, h.fn)
            h.ft = h.fn = 0
            if h.sim is not None:
                m = h.sim.memory
                if any(bytes(m[a:a + len(o)]) != o for a, o in old.items()):
                    h.fail('the game wrote a patched site')
            if progress and n % 1000 == 0:
                progress(n, c)

        def inside(h, a, k):                    # the site's own next instruction, or a jump into it
            h.n[a, k] += 1
            if h.n[a, k] > h.n[a, 0]:
                h.fail('jump into a patched instruction', ('%04X' % (a + k),))

        def site(h, pc):
            h.n[pc, 0] += 1
            R = h.sim.registers
            fl, kind, t, t0, ev = event(patch, pc, h.get, R, h.ns, alt, psite, h.model)
            if kind == 'plot':
                kind = ev[0] if ev else 'tile'
            c[kind] += 1
            pk = h.pace.setdefault(kind, dict(calls=0, t=0, worst=0, bytes=0, orig=0))
            pk['calls'] += 1
            pk['t'] += t
            pk['orig'] += t0
            pk['worst'] = max(pk['worst'], t)
            pk['bytes'] += h.ns.moved
            h.ft += t
            h.fn += 1
            if ev:
                e = ev[2]
                c['sprite pixels compared'] += len(e['px'])
                c['most figures lit'] = max(c['most figures lit'], len(h.model.lit))
                if ev[0] == 'draw':
                    c['figures shown'] += bool(e['px'])
                    c['figures with nothing to show'] += not e['px']
                    v = visible_cells(h.get, e, ev[1][2])
                    for k, q in zip(('checked', 'still a figure colour', 'original'), v):
                        c['visible colour cells: ' + k] += q
                w = h.get(PWIDTH), h.get(PROWS)
                if t0 > (T_ROW + T_BYTE * w[0]) * w[1] + 60:
                    c['plots longer than the model'] += 1
            for k in fl:
                h.fail('%s: %s' % (kind, k), ('%04X' % pc,))
            if collect and sum(1 for s in states if s[:2] == (kind, pc)) < collect:
                states.append((kind, pc, list(R), bytearray(h.sim.memory[a] for a in range(65536))))
            if fl:                              # one fault, not a chain of them: the sprites start again from the model
                h.ns = NextState(patch)
                h.model = Model(patch.player, not patch.cut)

    hk = H()
    play_rzx(rzx_path, hk, stop=stop)
    patch.pace = dict(frames=c['frames'], per=hk.pace, worst=hk.worst)
    if not c['draw']:
        hk.fail('no figure drawn: nothing verified')
    return c, ex, states


def sea_state(mem):
    """The state with every other cell a sea cell (ink = paper): a figure's sprites are cut there."""
    m = bytearray(mem)
    for i in range(0, hwaddr.ATTR_SIZE, 2):
        m[hwaddr.ATTR + i] = 0x2D               # not-address: cyan on cyan, the game's sea
    return m


def plot_state(mem, n, mir=False):
    """The state with a plot of graphic n at hand, or of its mirrored picture as the game makes it (made here in its store)."""
    m = bytearray(mem)
    get = mem.__getitem__
    g, w, h = graphic(get, mirror_sources(get)[n] if mir else n)
    if mir:
        at = S('local.mirror.store')
        for y in range(h):
            row = [int('{:08b}'.format(mem[g + y * w + b])[::-1], 2) for b in range(w)][::-1]
            m[at + y * w:at + (y + 1) * w] = bytes(row)
        g = at
    m[PGFX], m[PGFX + 1], m[PWIDTH], m[PROWS], m[PID] = g & 255, g >> 8, w, h, n
    m[PX], m[PLINE], m[MODE], m[RCOL] = 80, 40, XOR, 0x46      # not-address: the middle of the picture, bright yellow
    return m


def unit_tests(patch, states, neg=False):
    """Every captured hook state again at all four CPU speeds, a draw also over sea cells and in every kind; the clear, the
    tile and the hides with that figure lit; the interrupt hooks with a window open. -> Counter, failures end in FAIL!"""
    c = collections.Counter()
    alt = _alt(patch)
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}

    def run(what, steps, speed, R, bare=False):
        ns, model = NextState(patch, speed), Model(patch.player, not patch.cut)
        ns.var(V_CONT, 1 + (speed & 1))
        ns.line = speed * 97    # the wait with and without contention, from other lines
        fl = []
        who = 3
        for pc, mem in steps:
            if pc in WATCH:
                who = WATCH[pc]
                continue
            r = list(R)
            r[RPC] = pc
            if HK[pc][3] == 'plot' and who < 3:     # the return address and the graphics that go with that kind
                mem = bytearray(mem)
                sp = r[RSP]
                back = OBJ_RET if who == 2 else NOT_OBJ_RET
                mem[sp], mem[sp + 1] = back & 255, back >> 8
                if who == 1 and mem[PID] > 8:
                    g, w, h = graphic(mem.__getitem__, 1)
                    mem[PID], mem[PGFX], mem[PGFX + 1], mem[PWIDTH], mem[PROWS] = 1, g & 255, g >> 8, w, h
                    pc = PLOT
                    r[RPC] = pc
            model.who = who
            fl += event(patch, pc, mem.__getitem__, r, ns, alt, psite, model)[0]
            if bare and pc == CLEAR and ns.figures():   # said without the model: from here the picture is the game's own pixels
                fl.append('a sprite still shown over the cleared box')
        c['%s cases' % what] += 1
        if fl:
            c['%s: %s FAIL!' % (what, fl[0])] += 1

    for kind, pc, R, mem in states:
        for speed in hooklib.CLOCKS:
            if kind not in ('draw', 'erase'):
                run(kind, [(pc, mem)], speed, R)
                continue
            clr = bytearray(mem)
            clr[MODE - 1:MODE + 1] = b'\x3e\x00'    # not-address: LD A,0: the clearing store
            til = bytearray(mem)
            til[MODE] = 0
            for who in (PLAYER, OBJECT):
                run('draw, erase, draw', [(who, mem), (pc, mem), (who, mem), (pc, mem), (who, mem), (pc, mem)], speed, R)
                run('erase, pass', [(who, mem), (pc, mem), (pc, mem), (MAIN, mem)], speed, R)
                run('clear', [(who, mem), (pc, mem), (CLEAR, clr)], speed, R)
                run('tile', [(who, mem), (pc, mem), (PLOT, til), (pc, mem)], speed, R)
                run('room', [(who, mem), (pc, mem), (ROOM, mem)], speed, R)
                run('sea', [(who, sea_state(mem)), (pc, sea_state(mem)), (pc, sea_state(mem)), (who, mem), (pc, mem)], speed, R)
    first = next(((R, mem) for kind, _pc, R, mem in states if kind == 'draw'), None)
    if first:                                   # every graphic, and every mirrored one, whatever the recording reached
        R, mem = first
        for n in range(1, COUNT + 1):
            run('every graphic', [(PLAYER if n <= 8 else OBJECT, mem), (PLOT, plot_state(mem, n))], 0, R)
        for n in sorted(mirror_sources(mem.__getitem__)):
            run('every mirrored graphic', [(OBJECT, mem), (PLOTM, plot_state(mem, n, True))], 0, R)
    for kind, pc, R, mem in [s for s in states if s[0] == 'draw'][:6]:
        for speed in hooklib.CLOCKS:
            for k, v in death_case(patch, pc, R, mem, speed).items():
                c[k] += v
    c.update(isr_cases(patch, first))
    return c


def death_case(patch, pc, R, mem, speed):
    """A death (0x6CEB) over a figure: Brian drawn beside it and erased, his box cleared from 0x6C15 as the death calls it,
    two steps of the helmet, the next room. Run with the default and with the option's build (the same hook code), and said
    without the model: the default keeps the killer as it was and shows the helmet in front; the option shows neither; the new
    room leaves nothing. -> Counter."""
    c = collections.Counter()
    alt = _alt(patch)
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    brian = bytearray(mem)              # his picture over the killer's, a little right and up
    g, w, h = graphic(mem.__getitem__, 1)
    brian[PID], brian[PGFX], brian[PGFX + 1], brian[PWIDTH], brian[PROWS], brian[MODE] = 1, g & 255, g >> 8, w, h, XOR
    brian[PX], brian[PLINE] = (mem[PX] + 8) & 255, max(0, mem[PLINE] - 3)
    hole = bytearray(brian)
    hole[MODE - 1:MODE + 1] = b'\x3e\x00'        # not-address: LD A,0: the clearing store
    sp = R[RSP]
    hole[sp], hole[sp + 1] = DEATHRET & 255, DEATHRET >> 8
    for cut in (0, 1):
        q = patch
        if cut != patch.cut:
            q = Patch(patch.prof, patch.rom_code, patch.page_code, patch.cmap, patch.player, patch.outline, patch.see, cut)
            q.make_tables(mem.__getitem__)
        ns, model = NextState(q, speed), Model(q.player, not cut)
        ns.var(V_CONT, 1 + (speed & 1))
        fl = []

        def go(at, m, who=3):
            r = list(R)
            r[RPC] = at
            model.who = who
            if HK[at][3] == 'plot' and who < 3:
                m = bytearray(m)
                back = OBJ_RET if who == 2 else NOT_OBJ_RET
                m[r[RSP]], m[r[RSP] + 1] = back & 255, back >> 8
            fl.extend(event(q, at, m.__getitem__, r, ns, alt, psite, model)[0])

        yellow = bytearray(mem)
        yellow[RCOL] = 0x46                 # not-address: a record's bright yellow
        go(pc, yellow, 2)
        killer = ns.figures()
        go(PLOT, brian, 1)
        go(PLOT, brian, 1)
        go(CLEAR, hole)
        left = ns.figures()
        if not killer:
            fl.append('death: no killer drawn')
        if not cut and left != killer:
            fl.append('death: the killer is cut or Brian is left')
        if cut and left:
            fl.append('death, original look: a sprite still shown')
        for step in range(2):
            hat = bytearray(brian)
            hat[PROWS], hat[PLINE] = HATROWS, brian[PLINE] + step
            go(HAT, hat)
            now = ns.figures()
            helm = now.get(PLSL)
            if not cut and (not helm or {s: f for s, f in now.items() if s != PLSL} != killer):
                fl.append('death: the helmet is hidden or the killer changed')
            elif not cut and min(y for _x, y, _c, _p in helm) > hat[PLINE]:
                fl.append('death: the helmet did not fall with the game\'s own')
            if cut and now:
                fl.append('death, original look: a helmet sprite shown')
        go(ROOM, mem)
        if ns.figures():
            fl.append('death: a sprite left after the room was redrawn')
        c['death cases'] += 1
        if fl:
            c['death (%s): %s FAIL!' % ('original look' if cut else 'whole killer', fl[0])] += 1
    return c


def isr_cases(patch, state=None):
    """The interrupt handler run whole, from its first instruction to its return, in the original and in the build, outside a
    window and in one: registers (R too), the CPU speed the music ran at and after it, its lines and its share of R counted."""
    from .simpool import machine
    from .sk import _rw_simulator
    from .z80n import install
    c = collections.Counter()
    alt = _alt(patch)
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    if state is None:
        return c
    R0, mem = state
    back = 0x9000                               # not-address: any free place: the return address and the stack
    for win in (0, 0x80, 0x81):
        for line in (100, 300):
            m = bytearray(mem)
            m[back], m[back + 1] = MAIN & 255, MAIN >> 8
            R = list(R0)
            R[RSP], R[RPC] = back, S('local.irq.entry')
            ns = NextState(patch, 3 if win else win & 3)
            ns.var(V_WIN, win)
            ns.line = line
            ns.nr[NR1] = PG if win else G1
            so = machine(_rw_simulator(), _Ov(m.__getitem__), list(R), 'i')
            so.set_tracer(_Ports(ports=[]))
            p = _OvP(m.__getitem__, alt, psite, ns)
            sp = machine(_rw_simulator(), p, list(R), 'j')
            so.int_active = sp.int_active = 0
            install(sp, ns.nextreg)
            sp.set_tracer(_Ports(ns=ns))
            ok = _run(so, MAIN) and _run(sp, MUSIC) and ns.nr[hwaddr.NR_TURBO] == win & 3
            ns.line = (ns.line + 40) % 312
            ok = ok and _run(sp, MAIN) and ns.nr[hwaddr.NR_TURBO] == (3 if win else 0) and ns.nr[NR1] == (PG if win else G1)
            ok = ok and all(so.registers[i] == sp.registers[i] for i in CMP)
            held = ns.var(V_HELD) | ns.var(V_HELD + 1) << 8
            add = (so.registers[15] - R[15] + 1) % 128      # the interrupt's own fetch counts too
            ok = ok and (40 <= held <= 50 and ns.var(V_RI) % 128 == add if win else held == ns.var(V_RI) == 0)
            c['interrupt cases'] += 1
            if not ok:
                c['interrupt: window %02X line %d FAIL!' % (win, line)] += 1
                c['  R %d, share of R %d, held %d' % (hooklib.r_span(sp.registers[15], so.registers[15]), hooklib.r_span(ns.var(V_RI), add), held)] += 1
    return c


class _Keys:
    """The ports of the text screen: keys = [(first frame, last frame, what)], what a (half row, bit) or a joystick byte."""

    def __init__(self, keys, stick=0, ns=None):
        self.keys, self.stick, self.ns, self.frame = keys, stick, ns, 0

    def read_port(self, regs, port):
        down = [w for a, b, w in self.keys if a <= self.frame <= b]
        if port & 0xFF == 0xFE:                     # not-address: the keyboard
            v = 0xFF
            for w in down:
                if isinstance(w, tuple) and not port >> (8 + w[0]) & 1:
                    v &= ~(1 << w[1])
            return v
        if port & 0xFF == 0x1F:                     # not-address: a Kempston joystick
            return self.stick | sum(w for w in down if not isinstance(w, tuple))
        return self.ns.read() if self.ns is not None and port == hwaddr.PORT_NEXT_REG_DATA else 0xFF

    def write_port(self, regs, port, value, *x):
        if self.ns is not None:
            self.ns.port(port, value)


FRAME_T = 69888                 # not-address: T states a frame


def run_text(patch, state, keys=(), stick=0, build=True, limit=1700):
    """The whole text screen (0x8CE6 to its return) with its interrupts. -> (frames it took, HALTs waited out, registers, memory above
    the ROM, Next state) or None: it did not return in `limit` frames."""
    from .simpool import machine
    from .sk import _rw_simulator
    from .z80n import install
    R0, mem = state
    ns = NextState(patch) if build else None
    ports = _Keys(list(keys), stick, ns)
    if build:
        psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
        m = _OvP(mem.__getitem__, _alt(patch), psite, ns)
    else:
        m = _Ov(mem.__getitem__)
    R = list(R0)
    R[RPC], R[RT] = TEXT, 1000
    sp0 = R[RSP]
    back = mem[sp0] | mem[sp0 + 1] << 8
    sim = machine(_rw_simulator(), m, R, 'x' if build else 'y')
    sim.int_active = 32                             # not-address: T states the interrupt line is down
    if build:
        install(sim, ns.nextreg)
    sim.set_tracer(ports)
    r, ops, mm = sim.registers, sim.opcodes, sim.memory
    edge, halts = FRAME_T, 0
    while r[RPC] != back or r[RSP] != sp0 + 2:
        pc = r[RPC]
        op = mm[pc]
        if op == 0x76 and r[26]:                    # not-address: HALT: on to the frame's end
            r[RT] = edge - 4
            halts += 1
        ops[op]()
        if r[RT] >= edge:
            edge += FRAME_T
            ports.frame += 1
            if r[26]:
                sim.accept_interrupt(r, mm, pc)
            if ports.frame > limit:
                return None
    out = [m[a] for a in range(hwaddr.BANK_SIZE, 65536)]
    return ports.frame, halts, list(r), out, ns


# What the ROM's interrupt keeps of keys and time: it depends on what was pressed and for how long, skipped or not
ROM_CLOCK = set(range(0x5C00, 0x5C09)) | {0x5C3B, 0x5C78, 0x5C79, 0x5C7A}     # not-address: KSTATE, LAST K, FLAGS, FRAMES


def text_cases(patch, state):
    """The text screen in the original and in the build: untouched the same length; a key or fire ends it at once with the memory of
    its normal end; one held since the title, a joystick's directions or a port without one do not. -> Counter, FAIL! as above."""
    c = collections.Counter()
    if state is None:
        c['text: the recording shows no text screen FAIL!'] += 1
        return c
    sp0 = state[0][RSP] + 2
    skip = set(ROM_CLOCK) | {a for a in range(sp0 - 80, sp0)}
    for a, _old, new in patch.sites:
        skip |= set(range(a, a + len(new)))
    want = run_text(patch, state, build=False)

    def case(what, keys, stick=0, by=None, not_before=0):
        c['text cases'] += 1
        got = run_text(patch, state, keys, stick)
        fl = []
        if got is None:
            fl = ['it never ends']
        else:
            bad = [a for a in range(hwaddr.BANK_SIZE, 65536) if got[3][a - hwaddr.BANK_SIZE] != want[3][a - hwaddr.BANK_SIZE] and a not in skip]
            if bad:
                fl.append('memory %04X is not that of the normal end (%d bytes)' % (bad[0], len(bad)))
            if [got[2][i] for i in CMP if i != 15] != [want[2][i] for i in CMP if i != 15]:
                fl.append('registers')
            ns = got[4]
            if ns.nr[hwaddr.NR_TURBO] or ns.nr[NR1] != G1:
                fl.append('speed or slot 1 not put back')
            if by is None and got[:2] != want[:2]:
                fl.append('%d frames, the original %d' % (got[0], want[0]))
            if by is not None and got[0] > by:
                fl.append('not ended by frame %d but %d' % (by, got[0]))
            if got[0] < not_before:
                fl.append('gone on at frame %d with the key still down' % got[0])
        if fl:
            c['text, %s: %s FAIL!' % (what, fl[0])] += 1

    case('no key', [])
    case('no joystick there', [], stick=0xFF)
    case('a joystick direction', [(300, 320, 1)])
    for i, at in enumerate((110, TEXT_LETTERS + 2, 400, 700, 1000, TEXT_LAST, TEXT_LAST + 12, 500)):
        case('a key', [(at, at + 6, (i, i % 5))], by=at + 14)
    case('fire', [(600, 606, 0x10)], by=614)
    case('a key held since the title', [(0, 5000, (6, 0))])
    case('a key held since the title, then a new one', [(0, 300, (6, 0)), (500, 506, (7, 0))], by=514, not_before=500)
    case('a key held on after the skip', [(600, 700, (6, 0))], by=708, not_before=701)
    return c


NEGATIVES = (   # (name, code block, hook label, replacement bytes): each must be caught by the verify or the unit cases
    ('erased figures never leave', 'rom', 'neg_flush', b'\0\0\0'),
    ('a tile over a figure leaves its sprites', 'rom', 'neg_taint', b'\0\0\0'),
    ('a new room leaves the sprites', 'rom', 'neg_room', b'\0\0\0'),
    ('the speed is not put back', 'rom', 'neg_speed', b'\0\0\0'),
    ('the sea does not hide a figure', 'page', 'neg_cut', None),
    ('the death still cuts the killer', 'page', 'neg_keep', b'\xaf\0'),
    ('the helmet is not shown', 'page', 'neg_hat', b'\xc9'),
    ('the patterns are upside down', 'pats', None, None),
    ('mirrored pictures in the plain order', 'order', None, None),
    ('text: a key held since the title ends it', 'rom', 'neg_txheld', b'\xfe\x00'),
    ('text: a skip loses letters', 'rom', 'neg_txstate', b'\xe1\x23\xf1\x00\xc9'),
    ('text: a skip leaves the fast speed on', 'rom', 'neg_txspeed', b'\0\0\0'),
    ('text: the next screen gets the key still held', 'rom', 'neg_txrel', b'\0\0'),
)


def negative_patches(patch):
    out = []
    for name, block, sym, new in NEGATIVES:
        rom, page = bytearray(patch.rom_code), bytearray(patch.page_code)
        if block == 'rom':
            o = patch.syms[sym] - ROM_ORG
            rom[o:o + len(new)] = new
        elif block == 'page' and new:
            o = patch.syms[sym] - SLOT1
            page[o:o + len(new)] = new
        elif block == 'page':
            o = patch.syms[sym] - SLOT1 - 1
            page[o] = 0                         # AND (HL) before the store: gone
        q = Patch(patch.prof, bytes(rom), bytes(page), patch.cmap, patch.player)
        q.plain_order = block == 'order'
        if block == 'pats':
            real = q.make_tables

            def broken(peek, q=q, real=real):
                b = real(peek)
                q.pats = b''.join(q.pats[i:i + 128][::-1] for i in range(0, len(q.pats), 128))
                return b
            q.make_tables = broken
        out.append((name, q))
    return out


def pace_lines(patch):
    P = getattr(patch, 'pace', None)
    if not P:
        return []
    n = max(1, P['frames'])
    out = ['%s: %d calls, %.3f a frame, mean %d T a call at 28 MHz over the original (worst %d; the original %d T at 3.5 MHz), %d pattern bytes a call' % (
        k, v['calls'], v['calls'] / n, v['t'] / max(1, v['calls']), v['worst'], v['orig'] / max(1, v['calls']),
        v['bytes'] / max(1, v['calls'])) for k, v in sorted(P['per'].items())]
    w = P['worst']
    out.append('worst frame (%d): %d T at 28 MHz added by %d hook calls; a frame is 559104 T at 28 MHz' % (w[1], w[0], w[2]))
    return out


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (XOR figures and items as sprites over the game\'s own pixels)' % GAME)
    ok, patch = build(z80, out, name, say)
    say('Colours   : %s' % '; '.join('%s: %s' % kv for kv in FIGURE_COLOURS.items()))
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        c, ex, states = verify(patch, r, stop=quick, collect=3)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
        if not any(s[0] == 'draw' for s in states):
            fails['no unit case captured'] = 1
        outcomes = {}
        text = next(((R, mem) for kind, _pc, R, mem in states if kind == 'text'), None)
        t = text_cases(patch, text)
        u.update(t)
        fails.update({k: v for k, v in t.items() if k.endswith('FAIL!')})
        for nm, q in negative_patches(patch):
            if nm.startswith('text: '):             # that screen's own cases see them; no figure is on it
                q.make_tables(text[1].__getitem__)
                outcomes[nm] = any(k.endswith('FAIL!') for k in text_cases(q, text))
                continue
            nc = verify(q, r, stop=min(quick or 2700, 2700))[0]
            nu = unit_tests(q, [s for s in states if s[0] == 'draw'][:6])
            outcomes[nm] = any(k.endswith('!') for k in nc) or any(k.endswith('FAIL!') for k in nu)
        runchecks.negatives(runchecks.RUN, outcomes)
        missed = [k for k, v in outcomes.items() if not v]
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Units     : %s; negative controls: %d of %d caught' % (
            ', '.join('%s %d' % (k, v) for k, v in sorted(u.items())), len(outcomes) - len(missed), len(outcomes)))
        vis = tuple(c['visible colour cells: ' + k] for k in ('checked', 'still a figure colour', 'original'))
        vc = visiblecheck.report(runchecks.RUN, VIS_METHOD, *vis)
        if vc.get('status') == 'fail':
            fails['visible colour cells: %s' % vc.get('why')] = 1
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d segments, %d draws, %d erases, %d tiles, %d clears, %d passes, %d rooms, %d texts, '
            '%d interrupts, %d figures shown (%d with nothing to show), most lit %d, %d sprite pixels -> %s' % (
                os.path.basename(str(r)), c['frames'], c['segments'], c['draw'], c['erase'], c['tile'], c['clear'], c['pass'],
                c['room'], c['text'], c['irq'], c['figures shown'], c['figures with nothing to show'], c['most figures lit'],
                c['sprite pixels compared'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        say('Visible   : method %s; cells checked %d; still a figure colour %d; original %d' % ((VIS_METHOD,) + vis))
        for ln in pace_lines(patch):
            say('Pace      : ' + ln)
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:220]))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
