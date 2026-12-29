"""Sir Fred (Made in Spain, 1986, 48K) - engine 'sir_fred': every figure a hardware sprite over the game's own XOR
pixels (patch.xor-overlay-keep-ula), in one fixed colour per figure (the hero bright yellow), its 1-pixel gaps black
(wider gaps see-through), inside a 1-pixel black outline (up, down, left, right; the shared NXC option `No figure outlines`
turns the outline off). Facts and decisions: games/sir_fred.md; hooks: asm/sir_fred_hooks.asm;
sites: docs/sites/sir_fred.json.

One routine moves every figure, the hero included (local.mover.entry, 22 callers, local.hero.draw falls into it): it
XORs the graphic DE on at HL (C rows of 2 bytes) and the graphic DE' off at HL' (C' rows). The hook keys each side by
(place, rows, image bytes): a side whose key is shown takes that figure out, any other side puts one in (the XOR
toggles the same way). A figure's pixels and sprites change in one go, all calls of one move together, with the beam off
its rows (the asm's bwait, HOLDC). The room clear (local.room.clear) hides every sprite: the room draw after it overwrites every
figure without the mover. Two more ends without it: a blast's wipe and the closing curtain (HK, Model). The ULA keeps the game's own pixels and colours.
"""
import collections
import contextlib
import functools
import os

from . import enginekit, figoutline, hooklib, hwaddr, recolour as rc, runchecks, scenerypaint, sitetable, tailplace, visiblecheck

GAME = 'sir_fred'
T = sitetable.load(GAME)
S = T.site
MOVER, BODY, CLEAR = S('local.mover.entry'), S('local.mover.body'), S('local.room.clear')
CLEAR_BODY = S('local.room.wipe')
BLAST, BLAST_BODY = S('local.blast.done'), S('local.blast.next')     # a blast has wiped its cells
CURTAIN, CURTAIN_BODY = S('local.curtain.line'), S('local.curtain.next')     # before each line of the closing curtain
WIPE, WIPE_BODY = S('local.screen.wipe'), S('local.screen.wiped')       # the whole screen, before the menu
ROM_ORG = 0x386E                # not-address: the alt ROM image's free span starts here
ALT_PAGE = 24                   # not-address: Next page of alt ROM image 1 (0x2000-0x3FFF)
SPAGE = 25                      # not-address: Next page of the hooks' state (the asm's SPAGE)
NR_SLOT6 = hwaddr.NR_MMU0 + 6   # not-address: the MMU slot a hook maps the state into
SLOT6 = 6 * 0x2000              # not-address: the first address of MMU slot 6 (8K slots)
PCODE2 = 0x1E00                 # not-address: ... and of the rest of it (the asm's PCODE2 - ST)
PCODE2_END = 0x1FF4             # not-address: ... its end (the asm's V_COV - ST)
PCODE = 0x0AD0                  # not-address: offset of the page's code in the state page (the asm's PCODE - ST)
NLIVE, MAXROWS = 8, 24          # not-address: figures with sprites, tallest side (the asm's)
PATBYTES = 128 * 128            # not-address: sprite pattern memory (128 4-bit patterns of 128 bytes)
T1, T2, T3 = 0x1400, 0x1800, 0x1C00  # not-address: the pattern tables' offsets in the state page, T3 their end (the asm's T1 - ST ...)
COLT = 0x09A0                   # not-address: fcol's table in the state page (the asm's COLT - ST)
NHELD = 4                       # not-address: the kept sides at most (the asm's)
COLT_END = 0x0A00               # not-address: its end (the asm's BUF_I - ST)
LIVE0, V_N, CACHE0 = 0x10, 0, 0x100  # not-address: list, count, cache (state page)
TOPBIT = 1 << 15                # not-address: the left pixel of a 2-byte row
RSP, RPC, RT = 12, 24, 25       # not-address: simulator register indexes
CMP = hooklib.CMP_R             # every register, R included (the game reads R: 8 LD A,R in the snapshot), not T, MEMPTR
PLACE = S('local.hero.place')
# Mover calls after which a move goes on in the next call (the asm's HOLDC): return address -> when (0 always, 1 when the
# call puts nothing in, 2 from the sword fight only). Until the move's last call neither pixels nor sprites change.
HOLD = {S('local.hero.swimret1'): 0, S('local.hero.fightret'): 0, S('local.person.ret'): 2, S('local.creature.offret'): 1,
        S('local.fish.ret'): 1, S('local.hero.diveret'): 1, S('local.hero.swimret2'): 1, S('local.arrow.aimret'): 1,
        S('local.blade.ret'): 1, S('local.hero.redrawret'): 3}
SPRITES_ONLY = 3                # not-address: the pixels go at once, only the sprites stay
LINES, INT_LINE = 312, 248      # not-address: video lines a frame; the line of the interrupt (0 = the first of the picture)
XOR_STORES = {S(k) for k in ('local.spark.store', 'local.rope.on', 'local.rope.off', 'local.item.store', 'local.item.store2',
                             'local.arrow.store', 'local.power.store')}     # they keep every figure's layer
KEEPING_STORES = {S('local.mask.write')}      # AND: what they leave set stays the figure's
MOVER_END = S('local.mover.last')
STAYS = 8                       # not-address: frames; two curtain lines take up to 6
# Game code that writes screen pixels without XOR, or reads them (pc -> the register pair with the address): none of it may
# meet a figure whose move is not finished yet.
OVERWRITERS = {S(k): 6 for k in ('local.tile.store', 'local.cell.wipe', 'local.mask.store', 'local.idle.read')}
GRAVE = S('local.grave')         # the one graphic drawn at the hero's place that is not the hero
DEAD = 96                       # not-address: stack bytes below SP the hooks use (calls and pushes)
# patched site: (hook symbol, length, kind)
HK = {MOVER: ('e_mv', 4, 'mover'), CLEAR: ('e_clr', 3, 'clear'), WIPE: ('e_wip', 3, 'wipe'),
      BLAST: ('e_bla', 4, 'blast'), CURTAIN: ('e_cur', 4, 'curtain')}
SITE_NAMES = {MOVER: 'local.mover.entry', CLEAR: 'local.room.clear', WIPE: 'local.screen.wipe', BLAST: 'local.blast.done',
              CURTAIN: 'local.curtain.line'}
INTER_SITE = {a + k: a for a, h in HK.items() for k in range(1, h[1])}
# Colours (one fixed colour a figure; the hero the original's bright yellow; games/sir_fred.md, Colours). Palette offsets:
# ink + 8 x BRIGHT. Every graphic of the hero bright yellow (14): on land (the frame and the last frame) and swimming (two
# halves of each); the second person, whom the game composes in the swimming buffer (24 rows, the swimmer's halves 16),
# the bright yellow the original shows; every other graphic the colour its cells showed most over the whole recording,
# fixed; a graphic not listed OTHER. Lines and outline colours: the asm's LINE_INK / OUTL_INK.
HERO_COLOUR = 14
OTHER_COLOUR = 14
PERSON_COLOUR = 14
GFX_COLOURS = {'local.gfx.f01': 14, 'local.gfx.f04': 10, 'local.gfx.f05': 14,
               'local.gfx.f06': 14, 'local.gfx.f07': 14, 'local.gfx.f08': 14, 'local.gfx.f09': 12, 'local.gfx.f10': 12,
               'local.gfx.f11': 14, 'local.gfx.f12': 14, 'local.gfx.f13': 14, 'local.gfx.f14': 14, 'local.gfx.f15': 12,
               'local.gfx.f16': 14, 'local.gfx.f17': 11, 'local.gfx.f18': 15, 'local.gfx.f19': 12, 'local.gfx.f20': 14,
               'local.gfx.f21': 11, 'local.gfx.f22': 15}
FIG_COLOURS = {S(k): v for k, v in GFX_COLOURS.items()}
SWIM = (S('local.hero.swim'), S('local.hero.swimright'), S('local.hero.swimold'), S('local.hero.swimoldright'))
HERO = (S('local.hero.frame'), S('local.hero.old')) + SWIM      # every graphic of the hero, in every state
PERSON = (SWIM[0] + 1, SWIM[2] + 1)     # the second person's keys in fcol's table (gkey)
FIG_COLOURS.update({a: HERO_COLOUR for a in HERO})
FIG_COLOURS.update({a: PERSON_COLOUR for a in PERSON})
_KEY = {S(k): k.rsplit('.', 1)[1] for k in GFX_COLOURS}
_KEY.update({a: 'hero' for a in HERO})
_KEY.update({a: 'person' for a in PERSON})
# Painting (docs/COLOURS.md): a colour map gives a figure type another fixed colour. Keys: 'hero' (every state), 'person'
# (the second person), 'other' and the graphics' site names less 'local.gfx.' (f01 ...); a map entry holds that one palette offset (1-15) for all eight pixels.
COLOURS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'profiles', GAME + '_colours.json')
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'note': 'one fixed colour a figure type: hero, person, other, or a graphic f01-f22 of docs/sites/sir_fred.json'}
PAINT_KEYS = ('hero', 'person', 'other') + tuple(sorted(k.rsplit('.', 1)[1] for k in GFX_COLOURS))
scenery_map = scenerypaint.ula_map      # the rooms' colours are the screen's cells; their tiles go straight to the screen
COLOUR_NOTE = ('fixed per figure, never read from the screen: the hero bright yellow (14) on land and swimming, every '
               'other graphic one colour (the table in nexclash/sir_fred.py, GFX_COLOURS); 1-pixel gaps (lines) and the 1-pixel outline (up, down, '
               'left, right) black (the asm\'s LINE_INK, OUTL_INK); wider gaps see-through')


def gkey(de, rows):
    """fcol's table key of a graphic: its address, + 1 for the second person (24 rows from the swimmer's buffer)."""
    return de + 1 if de >> 8 == SWIM[0] >> 8 and rows == MAXROWS else de


def colour(de, rows):
    """The palette offset of a figure drawn from graphic address de, rows high (fixed: never the screen's)."""
    cols, other = _drawn(rc.build_colours_path(COLOURS))
    if _CONTROL:
        m = {k: e[2][0] for k, e in _CONTROL[0].items()}
        cols = {a: m.get(_KEY[a], c) for a, c in cols.items()}
    return cols.get(gkey(de, rows), other)


def seam(get, de, rows):
    """{rows} of the swimmer's right half where the left half (32 bytes before) has its last pixel lit: no outline there."""
    if de not in (SWIM[1], SWIM[3]) or rows != 16:
        return frozenset()
    return frozenset(r for r in range(16) if get(de - 32 + 2 * r + 1) & 1)


@functools.lru_cache(4)
def _drawn(path):
    """({graphic address: palette offset}, the others' offset) of the build's colour map (the model's side)."""
    from . import coloursheet
    m = {k: e[2][0] for k, e in coloursheet.load(path).items() if e[2][0]}
    return ({a: m.get(_KEY[a], c) for a, c in FIG_COLOURS.items()}, m.get('other', OTHER_COLOUR))


def load_colours():
    """The build's colour map ({} = the defaults above)."""
    from . import coloursheet
    return coloursheet.load(rc.build_colours_path(COLOURS))


def colour_table(cmap=None):
    """A colour map -> fcol's table: (graphic address, palette offset) entries, the last (0, 0, every other graphic)."""
    paint = {}
    for k, e in (cmap or {}).items():
        if k not in PAINT_KEYS:
            raise ValueError('no figure type %r (figure types: %s)' % (k, ', '.join(PAINT_KEYS)))
        c = set(e[2])
        if len(c) != 1 or not 0 <= min(c) <= max(c) <= 15:
            raise ValueError('%s: one colour (0-15) for the whole figure, got %s' % (k, sorted(c)))
        if min(c):                      # 0: the default
            paint[k] = min(c)
    cols = dict(FIG_COLOURS)
    for k, c in paint.items():
        cols.update({a: c for a, n in _KEY.items() if n == k})
    out = b''.join(bytes((a & 0xFF, a >> 8, c)) for a, c in sorted(cols.items())) + bytes(
        (0, 0, paint.get('other', OTHER_COLOUR)))
    if COLT + len(out) > COLT_END:
        raise ValueError('colour table too long')
    return out


def colour_identity(peek):
    """What a paint file's keys mean: the graphics' addresses, in the game whose unpatched named code bytes these are."""
    import hashlib
    d = hashlib.md5()
    for k in sorted(GFX_COLOURS):
        d.update(S(k).to_bytes(2, 'little'))
    for k in sorted(T.sites):
        if S(k) not in HK:
            d.update(bytes(peek(S(k) + i) for i in range(len(T.expected(k)))))
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'figure type, one palette offset (1)',
            'inputs': d.hexdigest(), 'geometry': None}


def recolour(nex, cmap):
    """A build of this engine (outline on or off) with the figure types' colours of cmap ({}: the defaults)."""
    b = rc.banks(nex)
    bank = ALT_PAGE // 2
    if bank not in b:
        raise ValueError('not a Sir Fred sprite build (no bank %d)' % bank)
    patch = Patch(cmap={})
    want = bytearray(patch.page + patch.state0)
    new = bytearray(b[bank])
    at = 0x2000 + COLT                  # not-address: bank 12's upper half is the state page
    n = len(colour_table())
    want[at:at + n] = new[at:at + n]
    r0, r1 = patch.regblock - 0x2000, 0x3D00 - 0x2000   # not-address: the start registers and the tail's backup
    want[r0:r1] = new[r0:r1]
    o = patch.syms['v_outl'] - 0x2000   # not-address: the option byte's place in the alt ROM page
    if new[o] in (0, 0xFF):
        want[o] = new[o]
    if new != want:
        raise ValueError('not this version\'s Sir Fred sprite build (its hook bank differs)')
    new[at:at + n] = colour_table(cmap)
    out, changed = rc.splice(nex, {bank: bytes(new)})
    return out, {'banks changed': changed}


def body(e):
    """The figure pixels of a model entry [x, y, rows, image, ...]."""
    return [(e[0] + c, e[1] + r) for r in range(e[2]) for c in range(16)
            if (e[3][2 * r] << 8 | e[3][2 * r + 1]) & (TOPBIT >> c)]


def solid(fig):
    """{(x, y)} figure pixels -> the solid shape: the figure and its lines, the pixels with a figure pixel on both
    sides (left and right, or above and below). Wider gaps (between the legs) stay see-through (owner, 2026-12-22)."""
    fig = set(fig)
    near = {(x + dx, y + dy) for x, y in fig for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))} - fig
    return fig | {(x, y) for x, y in near if {(x - 1, y), (x + 1, y)} <= fig or {(x, y - 1), (x, y + 1)} <= fig}


def ring4(shape):
    """The 1-pixel outline of a shape: pixels not in it directly above, below, left or right of one of its pixels
    (never diagonal; owner 2026-12-22)."""
    return {(x + dx, y + dy) for x, y in shape for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))} - set(shape)


def load_profile():
    return enginekit.load_profile(GAME)


def is_sir_fred(snap):
    """The unpatched game's bytes at every named site (machine included), in a SkoolKit snapshot or a z80tonex one."""
    if getattr(snap, 'machine', None) is None and hasattr(snap, 'banks'):
        if getattr(snap, 'is128', False):
            return False
        from types import SimpleNamespace
        snap = SimpleNamespace(machine='48K', memory=bytes(hwaddr.BANK_SIZE) + bytes(snap.banks[5]) + bytes(snap.banks[2])
                               + bytes(snap.banks[0]))
    return T.accepts(snap)


class Patch:
    name = 'Sir Fred figures -> hardware sprites over the XOR figures (alt ROM, state page, outline option)'
    uses_printer_buffer = False
    keep_printer_buffer = True          # the game keeps code at 0x5B00-0x5BFF (CALL 0x5B1F); NEXLOAD overwrites it
    hook_page_data = b''
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin, outside game memory

    def __init__(self, prof=None, rom_code=None, page_code=None, outline=True, cmap=None, page2_code=None):
        from .build import rom48
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        code = bytearray(rom_code or bytes.fromhex(h['rom']))
        if not outline:
            code[self.syms['v_outl'] - ROM_ORG] = 0
        self.rom_code = bytes(code)
        self.page_code = page_code or bytes.fromhex(h['page'])
        self.page2_code = page2_code or bytes.fromhex(h.get('page2', ''))
        self.stub_extra = bytes.fromhex(h['setup'])
        self.tail_addr = None
        self.regblock = ROM_ORG + len(self.rom_code)
        if self.regblock + 20 > 0x3D00:
            raise ValueError('ROM hooks too long')
        if PCODE + len(self.page_code) > T1 or PCODE2 + len(self.page2_code) > PCODE2_END:
            raise ValueError('state page code too long')
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        rom = rom48()
        if any(b != 0xFF for b in rom[ROM_ORG:self.regblock + 20]):
            raise ValueError('alt ROM hook range is not free ($FF) in the 48K ROM')
        page = bytearray(rom[0x2000:hwaddr.BANK_SIZE])
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        self.page = bytes(page)
        st = bytearray(0x2000)
        st[PCODE:PCODE + len(self.page_code)] = self.page_code
        st[PCODE2:PCODE2 + len(self.page2_code)] = self.page2_code
        for j in range(4):              # the pattern build's tables: byte j of 8 pixels, nibbles 1 / 2 / 3
            for b in range(256):
                hi, lo = b >> (7 - 2 * j) & 1, b >> (6 - 2 * j) & 1
                for t, n in ((T1, 1), (T2, 2)):
                    st[t + 256 * j + b] = (hi << 4 | lo) * n
        colt = colour_table(load_colours() if cmap is None else cmap)
        st[COLT:COLT + len(colt)] = colt
        self.state0 = bytes(st)
        self.sites = []
        for a, (sym, n, _k) in HK.items():
            old = T.expected(SITE_NAMES[a])[:n]
            self.sites.append((a, old, (b'\xc3' + self.syms[sym].to_bytes(2, 'little')).ljust(n, b'\0')))
        self.extra_banks = {}

    def apply(self, snap):
        if not is_sir_fred(snap):
            raise ValueError('Not the supported Sir Fred snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        n = hwaddr.BANK_SIZE
        for a, old, new in self.sites:
            cur = bytes(ram[a - n:a - n + len(old)])
            if cur != old:
                raise ValueError('unexpected code at %04X (%s, expected %s)' % (a, cur.hex(), old.hex()))
        for a, old, new in self.sites:
            ram[a - n:a - n + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:n]), bytes(ram[n:2 * n]), bytes(ram[2 * n:])
        self.info = tailplace.place(self, snap, keep_printer_buffer=True)
        self.extra_banks = {ALT_PAGE // 2: self.page + self.state0}    # page 25: the state, its code, the rest empty


def build(z80, out, name, say=print):
    import hashlib
    import json
    from . import z80tonex as zt
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    pp = tailplace.PlainAltrom(keep_printer_buffer=True)
    zt.convert(z80, plain, None, True, quiet=True, patch=pp, keep_printer_buffer=True)
    boots = lambda nex, p: tailplace.boot_check(nex, z80, p) + tailplace.boot_check(nex, z80, p, nexload=True)
    bad = boots(plain, pp)
    say('Boots     : with and without NEXLOAD\'s printer buffer (the stub puts 0x5B00-0x5BFF back)')
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = Patch()
    spr = os.path.join(out, name + '_sprites.nex')
    zt.convert(z80, spr, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
    bad2 = boots(spr, patch)
    say(tailplace.line(patch.info))
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    offp = Patch(outline=False)
    offf = os.path.join(out, name + '_nooutline.nex')
    zt.convert(z80, offf, None, True, quiet=True, patch=offp, keep_printer_buffer=True)
    b0, b1 = open(spr, 'rb').read(), open(offf, 'rb').read()
    ndiff = sum(1 for x, y in zip(b0, b1) if x != y) if len(b0) == len(b1) else -1
    say('Toggle    : "%s" %s  %s  %s' % (figoutline.MENU, os.path.basename(offf), md5(offf),
                                         'the base with 1 byte changed (the option byte)' if ndiff == 1 else
                                         'NOT one byte from the base (%d)' % ndiff))
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump(dict(default=os.path.basename(spr), plain=os.path.basename(plain), colours={},
                       toggles=figoutline.toggle(os.path.basename(offf)), other=[]), f, indent=1)
    return not bad and not bad2 and ndiff == 1, patch


# ---------------------------------------------------------------------------------------------
# The build's Next side, as the verify models it
# ---------------------------------------------------------------------------------------------
class NextState:
    def __init__(self, patch, speed=0):
        self.nr = {hwaddr.NR_TURBO: speed, NR_SLOT6: 0}
        self.attr = [[0, 0, 0, 0, 0] for _ in range(128)]
        self.pat = bytearray(PATBYTES)
        self.patp = 0
        self.sel = 7                    # the setup leaves NextReg 7 selected; every hook leaves it so
        self.now = 0.0                  # T at 3.5 MHz since the hook's start (each T at 28 MHz is 1/8): the line
        self.spi = self.spb = 0         # the attribute port's sprite and byte
        self.ports = []
        self.page = bytearray(patch.state0)
        self.npat = self.natt = 0       # pattern and attribute bytes uploaded (the blitter evaluation's numbers)
        self.beam0 = 0                  # T of the frame at the hook's start (0 = the interrupt): the beam's place
        self.faults = collections.Counter()     # changes the beam would show half done
        self.inpic = 0                  # sprite writes with the beam in the picture (lines 0-191), figure or not

    def copy(self, patch):
        n = NextState(patch)
        n.nr, n.attr, n.pat, n.page = dict(self.nr), [list(a) for a in self.attr], bytearray(self.pat), bytearray(self.page)
        n.patp, n.spi, n.spb, n.sel, n.beam0 = self.patp, self.spi, self.spb, self.sel, self.beam0
        return n

    def read_nr(self):
        line = self.line()                      # NR 0x1E / 0x1F
        if self.sel == 0x1F:
            return line & 0xFF
        if self.sel == 0x1E:
            return line >> 8
        return self.nr.get(self.sel, 0)

    def line(self):
        """The video line from the hook's own time and the frame's T at its start."""
        return (int(self.beam0 + self.now) // 224 + INT_LINE) % LINES

    def row(self, y):
        """What the sprites show on picture line y: {x: (palette offset, index)}."""
        out = {}
        for a0, a1, a2, a3, a4 in self.attr:
            j = y - (a1 + (a4 & 1) * 256 - 32)
            if not a3 & 0x80 or not 0 <= j < 16:
                continue
            x, at = a0 + (a2 & 1) * 256 - 32, (a3 & 0x3F) * 256 + (128 if a4 & 0x40 else 0) + j * 8
            for k in range(8):
                b = self.pat[at + k]
                if b >> 4:
                    out[x + 2 * k] = (a2 >> 4, b >> 4)
                if b & 15:
                    out[x + 2 * k + 1] = (a2 >> 4, b & 15)
        return out

    def set_attr(self, i, k, val):
        """Byte k of sprite i. A fault when the picture changes on the line the beam draws or on the next (its sprites are
        read a line ahead)."""
        a = self.attr[i]
        if a[k] == val:
            return
        line = self.line()
        self.inpic += line < 192
        new = a[:k] + [val] + a[k + 1:]
        near = [y for y in (line, (line + 1) % LINES) if y < 192 and any(
            b[3] & 0x80 and 0 <= y - (b[1] + (b[4] & 1) * 256 - 32) < 16 for b in (a, new))]
        old = [self.row(y) for y in near]
        a[k] = val
        if near and old != [self.row(y) for y in near]:
            self.faults['a sprite changes on the beam\'s line'] += 1

    def nextreg(self, reg, val):
        self.nr[reg] = val
        if 0x35 <= reg <= 0x39:
            self.natt += 1
            self.set_attr(self.nr.get(0x34, 0) & 0x7F, reg - 0x35, val)

    def port(self, port, val):
        if port & 0xFF == 0x5B:
            if not self.patp % 128 and any(a[3] & 0x80 and (a[3] & 0x3F) * 2 + (a[4] >> 6 & 1) == self.patp % PATBYTES // 128
                                           for a in self.attr):
                self.faults['the pattern of a shown sprite changes'] += 1
            self.pat[self.patp % PATBYTES] = val
            self.patp += 1
            self.npat += 1
        elif port & 0xFF == 0x57:               # sprite attributes: 4 bytes, a 5th when attribute 3 bit 6 is set
            a = self.attr[self.spi & 0x7F]
            self.set_attr(self.spi & 0x7F, self.spb, val)
            self.natt += 1
            self.spb += 1
            if self.spb == 4 and not a[3] & 0x40:
                self.set_attr(self.spi & 0x7F, 4, 0)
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
        """The sprite layer: {(x, y): (palette offset, index)} in ULA coordinates (not clipped), a higher sprite in
        front; and the shown sprites from 32 up."""
        out = {}
        high = 0
        for i in range(128):
            a0, a1, a2, a3, a4 = self.attr[i]
            if not a3 & 0x80:
                continue
            if i >= 4 * NLIVE:
                high += 1
            if not (a3 & 0x40 and a4 & 0x80):
                out[('not 4-bit', i)] = 1
                continue
            x = a0 + (a2 & 1) * 256 - 32
            y = a1 + (a4 & 1) * 256 - 32
            base = (a3 & 0x3F) * 256 + (128 if a4 & 0x40 else 0)
            for j in range(16):
                for k in range(8):
                    b = self.pat[base + j * 8 + k]
                    if b >> 4:
                        out[(x + 2 * k, y + j)] = (a2 >> 4, b >> 4)
                    if b & 15:
                        out[(x + 2 * k + 1, y + j)] = (a2 >> 4, b & 15)
        return out, high


class Model:
    """The figures the build shows, as the XOR toggles them (independent of the hooks' cache and sprite order)."""

    def __init__(self):
        self.shown = []                 # the entries of live at the last switch: what the sprites show
        self.kept = 0                   # sides of a move that goes on (shown at its last call)
        self.pend = {}                  # screen address -> the XOR the build's screen still lacks for them
        self.sprites_only = False       # the last call that goes on changed the pixels already
        self.live = []                  # [x, y, rows, image, palette offset, graphic address, leaving, seam rows,
                                        # the colour cells the curtain has taken]
        self.overflow = self.big = 0

    def copy(self):
        m = Model()
        m.live = [list(e) for e in self.live]
        m.shown, m.kept, m.pend = [list(e) for e in self.shown], self.kept, dict(self.pend)
        return m

    def goes_on(self, ret, ret2, add, sides):
        """Does the move go on in the next call (HOLD)? ret, ret2: the call's return address and its caller's."""
        when = HOLD.get(ret)
        if when is None or self.kept >= NHELD - 1:
            return False
        self.sprites_only = when == SPRITES_ONLY
        return when == 0 or when in (1, SPRITES_ONLY) and not add or when == 2 and ret2 == S('local.person.fight')

    def blast(self, get):
        """The blast's cells are wiped: a figure with no pixel left on the screen is gone (its sprites with the next call)."""
        self.live = [e for e in self.live if any(_lit(get, x, y) for x, y in body(e))]

    def curtain(self, get):
        """Before a line of the curtain: a figure shows only in the colour cells the curtain has not taken."""
        have = get(hwaddr.ATTR_T)
        for e in self.live + self.shown:
            x, y = e[0] - 1, e[1] - 1
            e[8] = frozenset((cx, cy) for cy in range(y >> 3, (y + 31 >> 3) + 1) if 0 <= cy < 24
                             for cx in range(x >> 3, (x >> 3) + 4) if get(hwaddr.ATTR + 32 * cy + (cx & 31)) == have)

    def side(self, get, x, y, rows, de):
        if not rows:
            return None
        if rows > MAXROWS:
            self.big += 1
            return None
        return (x, y, rows, bytes(get((de + i) & 0xFFFF) for i in range(2 * rows)))

    def tog(self, get, s, de):
        if s is None or not any(s[3]):
            return
        for e in self.live:
            if not e[6] and tuple(e[:4]) == s:
                e[6] = True
                return
        if len(self.live) >= NLIVE:
            self.overflow += 1
            return
        self.live.append([s[0], s[1], s[2], s[3], colour(de, s[2]), de, False, seam(get, de, s[2]), frozenset()])

    def fronts(self, get, R):
        """At the mover's entry: True when the call draws a shown figure again where it is and it is not the last."""
        n = self.side(get, R[7], R[6], R[3], R[5] | R[4] << 8)
        if n is None or n != self.side(get, R[23], R[22], R[19], R[21] | R[20] << 8):
            return False
        return any(not e[6] and tuple(e[:4]) == n for e in self.live[:-1])

    def mover(self, get, R):
        """At the mover's entry (registers R): both sides toggle, and the sprites show it unless the move goes on.
        -> True when it goes on (nothing is shown yet)."""
        sp = R[RSP]
        before = [tuple(e[:4]) for e in self.live]
        same = self.toggle(get, R)
        add = any(tuple(e[:4]) not in before for e in self.live)
        word = lambda a: get(a & 0xFFFF) | get((a + 1) & 0xFFFF) << 8
        sides = (R[3] > 0) + (R[19] > 0)
        if not same and max(R[3], R[19]) <= MAXROWS and self.goes_on(word(sp), word(sp + 2), add, sides):
            self.kept += 0 if self.sprites_only else sides
            return True
        self.kept = 0
        self.shown = [list(e) for e in self.live]
        return False

    def toggle(self, get, R):
        """Both sides toggle; -> True when the call changes nothing."""
        n = self.side(get, R[7], R[6], R[3], R[5] | R[4] << 8)
        o = self.side(get, R[23], R[22], R[19], R[21] | R[20] << 8)
        if n is not None and n == o:            # drawn again where it is: the latest draw, so in front
            for i, e in enumerate(self.live):
                if not e[6] and tuple(e[:4]) == n:
                    self.live.append(self.live.pop(i))
                    break
            return True
        self.tog(get, n, R[5] | R[4] << 8)
        self.tog(get, o, R[21] | R[20] << 8)
        self.live = [e for e in self.live if not e[6]]
        return False

    def expected(self, outline=True):
        out = {}
        for x, y, rows, img, pal, _de, _l, cut, gone in self.shown:
            under, out = out, {}
            fig = set()
            for r in range(rows):
                w = img[2 * r] << 8 | img[2 * r + 1]
                for c in range(16):
                    if w & (TOPBIT >> c):
                        fig.add((x + c, y + r))
            sol = solid(fig)
            if outline:
                for p in ring4(sol) - {(x - 1, y + r) for r in cut}:    # the outline: index 3 (OUTL_INK), never
                                                # over the swimmer's other half
                    out[p] = (pal, 3)
            for p in sol - fig:                 # the figure's 1-pixel gaps (lines): index 2 (LINE_INK)
                out[p] = (pal, 2)
            for p in fig:                       # the figure's own pixels: index 1, its fixed colour
                out[p] = (pal, 1)
            for p, v in out.items():
                if (p[0] >> 3, p[1] >> 3) not in gone:
                    under[p] = v
            out = under
        return out


class _Ports:
    def __init__(self, ns=None, ports=None):
        self.ns, self.ports = ns, ports

    def read_port(self, regs, port):
        if self.ns is not None and port == hwaddr.PORT_NEXT_REG_DATA:
            return self.ns.read_nr()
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

    def __init__(self, get, alt, psite, ns, pend=None):
        _Ov.__init__(self, get if not pend else lambda a: get(a) ^ pend.get(a, 0))
        self.alt, self.psite, self.ns = alt, psite, ns
        self.watch = False              # figure pixels that change under the beam, no sprite over them, are faults
        self.romw = 0

    def _mapped(self, a):
        return SLOT6 <= a < SLOT6 + 0x2000 and self.ns.nr.get(NR_SLOT6) == SPAGE

    def __getitem__(self, a):
        if a < hwaddr.BANK_SIZE:
            return self.alt[a]
        if self._mapped(a):
            return self.ns.page[a - SLOT6]
        v = self.ov.get(a)
        if v is not None:
            return v
        v = self.psite.get(a)
        if v is not None:
            return v
        return self.get(a)

    def __setitem__(self, a, v):
        if a < hwaddr.BANK_SIZE:
            self.romw += 1
        elif self._mapped(a):
            self.ns.page[a - SLOT6] = v
        else:
            if self.watch and hwaddr.SCREEN <= a < hwaddr.ATTR and self[a] != v:
                y = (a >> 5 & 0xC0) | (a >> 2 & 0x38) | (a >> 8 & 7)
                x, seen = (a & 31) * 8, None
                if y in (self.ns.line(), self.ns.line() + 1):
                    seen = self.ns.row(y)           # a pixel under a sprite's own is not seen
                if seen is not None and any((self[a] ^ v) & 0x80 >> k and x + k not in seen for k in range(8)):
                    self.ns.faults['figure pixels change on the beam\'s line'] += 1
            self.ov[a] = v


def _alt(patch):
    from .build import rom48
    alt = bytearray(rom48())
    alt[0x2000:hwaddr.BANK_SIZE] = patch.page
    return alt


def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


def _run(sim, stop, limit=3000000):
    """Run to stop = (pc, sp or None)."""
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    pc, sp = stop
    n = 0
    while R[RPC] != pc or (sp is not None and R[RSP] != sp):
        ops[mem[R[RPC]]]()
        n += 1
        if n > limit:
            return False
    return True


def _run_timed(sim, stop, ns, limit=3000000):
    """_run with ns.now = the time since the start at 3.5 MHz (an instruction at 28 MHz counts 1/8 of its T): the
    pace window's line readings and its wait are real time."""
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    pc, sp = stop
    n = 0
    ns.now = 0.0
    div = (1, 2, 4, 8)
    while R[RPC] != pc or (sp is not None and R[RSP] != sp):
        t = R[RT]
        d = div[ns.nr.get(hwaddr.NR_TURBO, 0) & 3]
        ops[mem[R[RPC]]]()
        ns.now += (R[RT] - t) / d
        n += 1
        if n > limit:
            return False
    return True


def _lit(get, x, y):
    if not (0 <= x < 256 and 0 <= y < 192):
        return False
    a = hwaddr.SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x >> 3
    return bool(get(a) & (0x80 >> (x & 7)))


def event(patch, pc, get, R, ns, model, alt, psite, outline=True, written=None):
    """Both machines from the same state to the same resume point; the model toggled; the sprite layer compared.
    -> (failures, kind, added time (28 MHz T: the build's real time less the original's), (cells checked, cells with an uncovered figure pixel, original cells lit))."""
    from .simpool import machine
    from .z80n import install
    Sim = _rw()
    sym, n, kind = HK[pc]
    if kind == 'mover':
        stop = (get(R[RSP]) | get((R[RSP] + 1) & 0xFFFF) << 8, (R[RSP] + 2) & 0xFFFF)
    else:
        stop = ({'clear': CLEAR_BODY, 'wipe': WIPE_BODY, 'blast': BLAST_BODY, 'curtain': CURTAIN_BODY}[kind], None)
    fl = []
    ports = []
    o = _Ov(get)
    so = machine(Sim, o, list(R), 'o')
    so.set_tracer(_Ports(ports=ports))
    if not _run(so, stop):
        fl.append('original did not reach the resume point')
    ns.faults.clear()
    p = _OvP(get, alt, psite, ns, model.pend)
    p.watch = kind == 'mover'
    sp = machine(Sim, p, list(R), 'p')
    install(sp, ns.nextreg)
    sp.set_tracer(_Ports(ns=ns))
    speed = ns.nr.get(hwaddr.NR_TURBO, 0)
    try:
        reached = _run_timed(sp, stop, ns)
    except Exception as x:                     # a broken hook running away (a negative control)
        return fl + ['hook crashed: %s' % str(x)[:80]], kind, 0, (0, 0, 0)
    if not reached:
        return fl + ['hook did not reach the resume point'], kind, 0, (0, 0, 0)
    if written is not None:
        written.update(o.ov)
    for i in CMP:
        if so.registers[i] != sp.registers[i]:
            fl.append('register %d: original %02X, patched %02X' % (i, so.registers[i], sp.registers[i]))
    if p.romw:
        fl.append('hook wrote the ROM')
    if ns.nr.get(hwaddr.NR_TURBO, 0) != speed:
        fl.append('speed not restored: entered at %d, left at %d' % (speed, ns.nr.get(hwaddr.NR_TURBO, 0)))
    if ns.sel != 7:
        fl.append('NextReg selection left at %02X (not 7)' % ns.sel)
    if ns.nr.get(NR_SLOT6) != 0:
        fl.append('slot 6 left mapped to page %d' % ns.nr.get(NR_SLOT6))
    if ports != ns.ports:
        fl.append('port writes differ %s %s' % (ports[:3], ns.ports[:3]))
    del ns.ports[:]
    if kind == 'mover':
        held = model.mover(get, R)
        if held and not model.sprites_only:     # the original's screen has this call's change, the build's not yet
            for a, v in o.ov.items():
                if hwaddr.SCREEN <= a < hwaddr.ATTR:
                    model.pend[a] = model.pend.get(a, 0) ^ v ^ get(a)
        elif not held:
            model.pend = {}
    elif kind == 'blast':
        model.blast(get)
    elif kind == 'curtain':
        model.curtain(get)
    else:
        model.live, model.shown, model.kept, model.pend = [], [], 0, {}
    fl += ['%s (%d)' % (k, v) for k, v in ns.faults.items()]
    after = lambda a: o.ov.get(a, get(a)) ^ model.pend.get(a, 0)
    top = sp.registers[RSP]
    for a in set(o.ov) | set(p.ov):
        if top - 128 <= a < top:                # below SP at the resume point: dead stack (both machines' calls)
            if a not in o.ov and top - a > DEAD:
                fl.append('stack used %d bytes below SP' % (top - a))
            continue
        if after(a) != (p.ov[a] if a in p.ov else p.get(a)):
            fl.append('memory %04X: original %02X%s, patched %02X (SP %04X)' % (
                a, o.ov.get(a, get(a)), ' less the move that goes on' if a in model.pend else '', p.ov[a] if a in p.ov else p.get(a), top))
            break
    lay, high = ns.layer()
    exp = model.expected(outline)
    order = []
    for i in range(min(ns.page[V_N], NLIVE)):     # the hooks' list: place, rows and the cached image, in sprite order
        x, y, rows, k = ns.page[LIVE0 + 8 * i:LIVE0 + 8 * i + 4]
        if ns.page[LIVE0 + 8 * i + 5]:                # goes out at the switch
            continue
        order.append((x, y, rows, bytes(ns.page[CACHE0 + 64 * k + 2:CACHE0 + 64 * k + 2 + 2 * rows])))
    if order != [tuple(e[:4]) for e in model.live]:
        fl.append('figure order differs from the draw order (%s, model %s)' % (
            [o[:3] for o in order][:5], [tuple(e[:3]) for e in model.live][:5]))
    if high:
        fl.append('%d sprites from %d up shown' % (high, 4 * NLIVE))
    if lay != exp:
        extra = sum(1 for k in lay if k not in exp)
        miss = sum(1 for k in exp if k not in lay)
        fl.append('sprite layer differs from the figures (%d extra, %d missing, %d other colour)' % (
            extra, miss, sum(1 for k in exp if k in lay and lay[k] != exp[k])))
    cells, uncov, lit = set(), set(), set()
    for x, y, rows, img, _pal, _de, _l, _cut, gone in model.shown:
        for r in range(rows):
            w = img[2 * r] << 8 | img[2 * r + 1]
            for c in range(16):
                if w & (TOPBIT >> c):
                    q = (x + c, y + r)
                    if not (0 <= q[0] < 256 and 0 <= q[1] < 192):
                        continue
                    cl = (q[0] >> 3, q[1] >> 3)
                    if cl in gone:              # the curtain's: the original shows it, not the figure
                        continue
                    cells.add(cl)
                    if _lit(after, *q):
                        lit.add(cl)
                        if q not in lay:
                            uncov.add(cl)
    added = round(8 * (ns.now - (so.registers[RT] - R[RT])))   # real time added (28 MHz T), the wait included
    return fl, kind, added, (len(cells), len(uncov), len(lit))


def verify(patch, rzx_path, stop=None, progress=None, collect=0, outline=True):
    """Replay the RZX on the original; at every hook site run the original and the patched code to the same point
    and compare registers, memory, speed, slot 6 and ports; after each, the sprite layer against the figures the
    XOR shows (the model). -> (Counter, examples, states)."""
    from .simrun import play_rzx
    c = collections.Counter()
    ex = collections.defaultdict(list)
    states = []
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
            h.t0 = 0
            h.lost = {}                 # a shown figure -> [its pixels the original's screen has lost without the mover, since]
            h.cols = {}                 # graphic address -> the palette offsets the hooks gave its figures

        def get(h, a):
            m = h.sim.memory
            a &= 0xFFFF
            return m.m[a] if hasattr(m, 'm') else m[a]

        def on_sim(h, sim):
            h.sim = sim
            c['segments'] += 1
            h.ns = NextState(patch)
            h.model = Model()

        def on_desync(h, *a):
            h.fail('replay desynchronised', a[:2])

        def fail(h, k, info=()):
            c[k + '!'] += 1
            if len(ex[k]) < 5:
                ex[k].append((h.frame,) + tuple(info))

        # The original's own screen says when a figure is over: its pixels are overwritten (no XOR), or the ROM's plots and
        # prints set their colour cell. No sprite may show such a pixel for longer than a line of the curtain takes to draw.
        write_filter = range(hwaddr.SCREEN, hwaddr.ATTR_END + 1)

        def on_write(h, a, v, pc, mem):
            if pc in XOR_STORES or MOVER <= pc < MOVER_END or not h.model.shown:
                return
            if a < hwaddr.ATTR:
                bits, y = (h.get(a) & ~v if pc in KEEPING_STORES else 0xFF) & 0xFF, (a >> 5 & 0xC0) | (a >> 2 & 0x38) | (a >> 8 & 7)
                px = {((a & 31) * 8 + k, y) for k in range(8) if bits & 0x80 >> k}
            elif pc < hwaddr.SCREEN:
                cx, cy = a & 31, (a - hwaddr.ATTR) >> 5
                px = {(cx * 8 + k, cy * 8 + j) for k in range(8) for j in range(8)}
            else:
                return
            if not px:
                return
            for e in h.model.shown:
                if e[0] - 8 < min(px)[0] < e[0] + 16:
                    hit = px & set(body(e))
                    if hit:
                        h.lost.setdefault(tuple(e[:4]), [set(), h.frame])[0].update(hit)

        def stays(h):
            keys = {tuple(e[:4]) for e in h.model.shown}
            for k in [k for k in h.lost if k not in keys]:
                del h.lost[k]
            if h.lost:
                lay = h.ns.layer()[0]
                for k, q in h.lost.items():
                    on = {p for p in q[0] if lay.get(p, (0, 0))[1] == 1}
                    if not on:
                        q[1] = h.frame
                    elif h.frame - q[1] == STAYS:
                        h.fail('a figure stays after the original lost it', ('%d,%d' % k[:2], '%d pixels' % len(on)))

        def on_frame(h, n):
            h.frame = n
            if h.sim is not None:
                h.stays()
            h.t0 = h.sim.registers[RT] if h.sim is not None else 0
            c['frames'] += 1
            if h.ft > h.worst[0]:
                h.worst = (h.ft, n, h.fn)
            h.ft = h.fn = h.fpat = 0
            if progress and n % 1000 == 0:
                progress(n, c)

        def before(h, pc):
            prev, h.prev = getattr(h, 'prev', None), pc
            if pc in INTER_SITE and prev not in (pc - 1, pc - 2, pc - 3):
                h.fail('jump into a patched instruction', (pc,))
            R = h.sim.registers
            if pc in OVERWRITERS and h.model.pend:
                k = OVERWRITERS[pc]
                if R[k] << 8 | R[k + 1] in h.model.pend:
                    h.fail('a figure whose move goes on is read or overwritten', ('%04X' % pc,))
            if pc not in HK:
                return
            h.ns.beam0 = R[RT] - h.t0
            pic0 = h.ns.inpic
            kind = HK[pc][2]
            c[kind] += 1
            front = kind == 'mover' and h.model.fronts(h.get, R)
            if collect and (sum(1 for s in states if s[0] == kind) < collect and (kind != 'mover' or h.model.live)
                            or front and sum(1 for s in states if s[0] == 'front') < 2):
                states.append(('front' if front else kind, pc, list(R), bytearray(h.get(a) for a in range(65536)),
                               h.ns.copy(patch), h.model.copy()))
            c['figures drawn again to the front'] += front
            np0, na0 = h.ns.npat, h.ns.natt
            fl, kind, t, vc = event(patch, pc, h.get, R, h.ns, h.model, alt, psite, outline)
            c['pattern bytes uploaded'] += h.ns.npat - np0
            c['sprite attribute bytes'] += h.ns.natt - na0
            c['hook calls building patterns'] += h.ns.npat > np0
            h.fpat += h.ns.npat - np0
            h.wpat = max(h.wpat, h.fpat)
            c['hook T ' + kind] += t
            c['calls whose move goes on'] += bool(h.model.kept)
            c['sprite writes with the beam in the picture, off the figure'] += h.ns.inpic - pic0
            c['visible colour cells checked'] += vc[0]
            c['cells with a figure pixel not covered'] += vc[1]
            c['cells with the figure lit on the ULA (original)'] += vc[2]
            c['figures shown (sum over hooks)'] += len(h.model.shown)
            c['sprite pixels compared'] += len(h.model.expected(outline))
            pk = h.pace.setdefault(kind, dict(calls=0, t=0, worst=0))
            pk['calls'] += 1
            pk['t'] += t
            pk['worst'] = max(pk['worst'], t)
            h.ft += t
            h.fn += 1
            for k in fl:
                h.fail('%s: %s' % (kind, k))
            hero = colour(HERO[0], MAXROWS)
            at = (h.get(PLACE), h.get(PLACE + 1)) if kind == 'mover' and h.get(PLACE) == R[7] and (
                h.get(PLACE + 1) == R[6]) and R[5] | R[4] << 8 != GRAVE else None
            rows = R[3]
            pg = h.ns.page                      # one colour a figure, the hero bright yellow
            for i in range(min(pg[V_N], NLIVE)):
                e = LIVE0 + 8 * i
                de, pal = gkey(pg[e + 6] | pg[e + 7] << 8, pg[e + 2]), pg[e + 4]
                seen = h.cols.setdefault(de, set())
                if pal not in seen:
                    seen.add(pal)
                    if len(seen) > 1:
                        h.fail('figure colour changes between moments', ('%04X' % de, sorted(seen)))
                if pg[e + 5]:
                    continue
                if de in HERO and pal != hero:
                    h.fail('the hero not bright yellow', (pal,))
                if (pg[e], pg[e + 1]) == at and pg[e + 2] == rows and pal != hero:    # whatever graphic: a new state
                    h.fail('the figure at the hero\'s place in another colour', ('%04X' % de, pal))
            c['figure colours checked'] += min(pg[V_N], NLIVE)

    hk = H()
    play_rzx(rzx_path, hk, stop=stop)
    c['figures beyond the sprite set'] = getattr(getattr(hk, 'model', None), 'overflow', 0)
    c['sides taller than the sprite set'] = getattr(getattr(hk, 'model', None), 'big', 0)
    patch.pace = dict(frames=c['frames'], per=hk.pace, worst=hk.worst)
    c['most pattern bytes in a frame'] = hk.wpat
    if not c['sprite pixels compared']:
        hk.fail('no figure shown: nothing verified')
    return c, ex, states


STATES = ('hero on land', 'swimmer, left half', 'swimmer, right half', 'second person')


def swim_states(patch, states):
    """Made-up mover cases, one for each state the hero (and the second person, from the same buffer) is drawn in: a
    made-up image in the game's own buffers, so that a short window proves the colour in states it does not reach."""
    st = next((s for s in states if s[0] == 'mover'), None)
    if st is None:
        return []
    _k, pc, R0, mem0, _ns, _m = st
    out = []
    x, y = 100, 60                              # clear of the screen's edges and of slot 6
    for kind, de, rows, dx in zip(STATES, (HERO[0], SWIM[0], SWIM[1], SWIM[0]), (MAXROWS, 16, 16, MAXROWS), (0, 0, 16, 0)):
        mem, R = bytearray(mem0), list(R0)
        for r in range(rows):                   # a made-up image whose rows reach both edges, so the swimmer's halves meet
            mem[de + 2 * r], mem[de + 2 * r + 1] = 0xF0, 0x0F
        if kind == STATES[2]:
            for r in range(16):
                mem[SWIM[0] + 2 * r + 1] = 0x0F if r % 3 else 0
        mem[PLACE], mem[PLACE + 1] = (x, y) if kind != STATES[3] else (x + 60, y)
        R[7], R[6], R[3], R[5], R[4] = x + dx, y, rows, de & 0xFF, de >> 8
        R[19] = 0                               # nothing taken off
        out.append((kind, pc, R, mem, NextState(patch), Model()))
    return out


MOVES = (       # a move of several mover calls: (graphic taken off, its x, y), (graphic put on, x, y), rows, return addresses
    ('swimmer', ((SWIM[2], 100, 60, SWIM[0], 102, 62, 16, 'local.hero.swimret1', None),
                 (SWIM[3], 116, 60, SWIM[1], 118, 62, 16, 'local.hero.swimret2', None))),
    ('hero dives', ((HERO[1], 100, 50, 0, 0, 0, 24, 'local.hero.diveret', None),
                    (0, 0, 0, SWIM[0], 98, 56, 16, 'local.hero.swimret1', None),
                    (0, 0, 0, SWIM[1], 114, 56, 16, 'local.hero.swimret2', None))),
    ('hero leaves the water', ((SWIM[2], 100, 60, 0, 0, 0, 16, 'local.hero.swimret1', None),
                               (SWIM[3], 116, 60, 0, 0, 0, 16, 'local.hero.swimret2', None),
                               (0, 0, 0, HERO[0], 104, 48, 24, 'local.hero.landret', None))),
    ('creature', ((S('local.gfx.f15'), 40, 144, 0, 0, 0, 8, 'local.creature.offret', None),
                  (0, 0, 0, S('local.gfx.f19'), 42, 144, 8, 'local.creature.onret', None))),
    ('fish', ((S('local.gfx.f09'), 40, 80, 0, 0, 0, 16, 'local.fish.ret', None),
              (0, 0, 0, S('local.gfx.f10'), 42, 82, 16, 'local.fish.ret', None))),
    ('hero off and on again (lift, blast)', ((HERO[1], 100, 64, 0, 0, 0, 24, 'local.hero.redrawret', None),
                                             (0, 0, 0, HERO[0], 100, 66, 24, 'local.hero.redrawret', None))),
    ('hero in the fight', ((HERO[1], 100, 90, HERO[0], 104, 90, 24, 'local.hero.fightret', None),
                           (S('local.blade.one'), 116, 96, 0, 0, 0, 16, 'local.blade.ret', None),
                           (0, 0, 0, S('local.blade.two'), 120, 96, 16, 'local.blade.ret', None))),
    ('second person in the fight', ((SWIM[2], 160, 90, SWIM[0], 156, 90, 24, 'local.person.ret', 'local.person.fight'),
                                    (S('local.blade.one'), 146, 96, 0, 0, 0, 16, 'local.blade.ret', None),
                                    (0, 0, 0, S('local.blade.two'), 142, 96, 16, 'local.blade.ret', None))))


def caller(patch, st, outline):
    """call(mem, ns, model, off, on, rows, ret, ret2) and call.at(mem, ns, model, pc): made-up events one after the other from
    the captured mover state st, each checked as the replay's (event); the memory and the beam go on. -> failures"""
    _k, pc, R0, mem0, _ns, _m = st
    alt, psite = _alt(patch), {a + k: v for a, _o, new in patch.sites for k, v in enumerate(new)}

    def at(mem, ns, model, where, R=None):
        R = R or list(R0)
        R[RPC] = where
        sp, out = R[RSP], {}
        fl = event(patch, where, mem.__getitem__, R, ns, model, alt, psite, outline, out)[0]
        for a, v in out.items():
            if a >= hwaddr.SCREEN and not sp - 256 <= a < sp:
                mem[a] = v
        ns.beam0 = (ns.beam0 + ns.now + 300) % (LINES * 224)
        return fl

    def call(mem, ns, model, off, on, rows, ret, ret2):
        """One mover call: the graphic `on` put on, `off` taken off ((address, x, y), address 0: none)."""
        R = list(R0)
        R[RSP] = sp = R0[RSP] - 2
        for k, a in enumerate((ret, ret2 or 0)):
            mem[sp + 2 * k & 0xFFFF], mem[sp + 2 * k + 1 & 0xFFFF] = a & 0xFF, a >> 8
        for i, (de, x, y) in ((3, on), (19, off)):
            R[i], R[i + 1], R[i + 2], R[i + 3], R[i + 4] = rows if de else 0, de >> 8, de & 0xFF, y, x or 1
        return at(mem, ns, model, pc, R)
    call.at = at
    return call


def end_tests(patch, states, outline=True, phases=7):
    """The ends without a mover call, made up (no window has to reach them). A blast: bomb, sparks, hero and a creature
    shown, the hero taken off, the blast's 6 x 6 cells wiped, the hero put on: only he and the creature are left. The curtain:
    it takes the colour cells one by one, each figure shows in the cells it has not taken, and at the end nothing shows."""
    c = collections.Counter()
    st = next((s for s in states if s[0] == 'mover'), None)
    if st is None:
        return c
    call, mem0 = caller(patch, st, outline), st[3]
    bomb, spark, beast, walk = S('local.gfx.f13'), S('local.gfx.f01'), S('local.gfx.f15'), S('local.hero.walkret')
    redraw, nil = S('local.hero.redrawret'), (0, 0, 0)

    def put(figures):
        mem, ns, model, fl = bytearray(mem0), NextState(patch), Model(), []
        mem[hwaddr.SCREEN:hwaddr.ATTR] = bytes(hwaddr.SCREEN_SIZE)
        for de, x, y, rows in figures:
            for r in range(rows):
                mem[de + 2 * r], mem[de + 2 * r + 1] = 0x3F ^ (r & 1), 0xFC
            fl += call(mem, ns, model, nil, (de, x, y), rows, walk, 0)
        return mem, ns, model, fl

    for ph in range(phases):
        mem, ns, model, fl = put(((bomb, 113, 48, 16), (spark, 113, 40, 8), (beast, 150, 80, 8), (HERO[0], 60, 64, 24)))
        ns.beam0 = ph * LINES * 224 // phases
        fl += call(mem, ns, model, (HERO[0], 60, 64), nil, 24, redraw, 0)
        if not any(x < 80 and 60 < y < 90 for x, y in ns.layer()[0]):
            fl.append('the hero is not shown while the game redraws under him')
        for y in range(32, 80):
            for cx in range(12, 18):
                mem[hwaddr.SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | cx] = 0
        fl += call.at(mem, ns, model, BLAST)
        fl += call(mem, ns, model, nil, (HERO[0], 60, 64), 24, redraw, 0)
        lay = ns.layer()[0]
        if any(100 < x < 140 and y < 76 for x, y in lay):
            fl.append('the bomb or its sparks stay after the blast')
        if not (any(x < 80 for x, y in lay) and any(x > 140 for x, y in lay)):
            fl.append('the blast took the hero or the creature too')
        c['blast cases'] += 1
        for f in fl[:1]:
            c['blast: %s FAIL!' % f] += 1
        mem, ns, model, fl = put(((SWIM[0], 160, 32, 24), (HERO[0], 145, 32, 24)))
        have = mem[hwaddr.ATTR_T]
        for a in range(hwaddr.ATTR, hwaddr.ATTR + hwaddr.ATTR_SIZE):
            mem[a] = have ^ 0x44
        ns.beam0 = ph * LINES * 224 // phases
        cells = [(cx, cy) for cy in range(3, 8) for cx in range(16, 24)]
        for k in range(ph % 5, len(cells) + 5, 5):              # five more cells a line, in another order each time
            for cx, cy in (cells[i * 11 % len(cells)] for i in range(k, k + 5)):
                mem[hwaddr.ATTR + 32 * cy + cx] = have
            fl += call.at(mem, ns, model, CURTAIN)
            if any(mem[hwaddr.ATTR + 32 * (y >> 3) + (x >> 3)] == have for x, y in ns.layer()[0]):
                fl.append('a figure shows in front of the curtain')
        for cx, cy in cells:
            mem[hwaddr.ATTR + 32 * cy + cx] = have
        fl += call.at(mem, ns, model, CURTAIN)
        if ns.layer()[0]:
            fl.append('a figure shows on the closed curtain')
        c['curtain cases'] += 1
        for f in fl[:1]:
            c['curtain: %s FAIL!' % f] += 1
    return c


def move_tests(patch, states, outline=True, phases=13):
    """Moves made of several mover calls, one after the other, from `phases` places of the beam: every call as the replay's
    (event), the sprites change once a move, in its last call, never on the beam's line, and what they show then is whole."""
    c = collections.Counter()
    st = next((s for s in states if s[0] == 'mover'), None)
    if st is None:
        return c
    _k, pc, R0, mem0, _ns, _m = st
    alt, psite = _alt(patch), {a + k: v for a, _o, new in patch.sites for k, v in enumerate(new)}

    call = caller(patch, st, outline)

    for name, calls in MOVES:
        for ph in range(phases):
            mem = bytearray(mem0)
            for de in {k[i] for k in calls for i in (0, 3) if k[i]}:
                for r in range(calls[0][6] if de not in SWIM[1::2] else 16):    # a made-up solid image a graphic
                    mem[de + 2 * r], mem[de + 2 * r + 1] = 0x3F ^ (de >> 5 & 1), 0xFC ^ (r & 1)
            ns, model = NextState(patch), Model()
            fl = []
            for off_de, x0, y0, _d, _x, _y, rows, _r, _r2 in calls:         # the figure's old parts, one plain call each
                if off_de:
                    fl += call(mem, ns, model, (0, 0, 0), (off_de, x0, y0), rows, S('local.hero.walkret'), 0)
            ns.beam0 = ph * LINES * 224 // phases
            changed = []
            for off_de, x0, y0, on_de, x1, y1, rows, ret, ret2 in calls:
                was = ns.layer()[0]
                fl += call(mem, ns, model, (off_de, x0, y0), (on_de, x1, y1), rows, S(ret), S(ret2) if ret2 else 0)
                changed.append(ns.layer()[0] != was)
            if changed != [False] * (len(calls) - 1) + [True]:
                fl.append('the sprites change at calls %s of the move, not once at its last' % [
                    i + 1 for i, x in enumerate(changed) if x])
            c['move cases'] += 1
            for f in fl[:1]:
                c['%s: %s FAIL!' % (name, f)] += 1
    return c


def state_faults(kind, get, R, ns, outline):
    """The colour rule read off the sprites themselves (not the model): the hero in his one colour in every state, the
    second person in his own; no outline pixel over the swimmer's other half."""
    lay = ns.layer()[0]
    body = {pal for (x, y), (pal, i) in lay.items() if i == 1}
    want = colour(HERO[0], MAXROWS) if kind != STATES[3] else colour(SWIM[0], MAXROWS)
    fl = [] if body == {want} else ['body colour %s, not %d' % (sorted(body), want)]
    if kind == STATES[2] and outline:
        x, y = R[7] - 1, R[6]
        for r in range(16):
            over = (x, y + r) in lay
            if over == bool(get(SWIM[0] + 2 * r + 1) & 1):
                fl.append('outline %s the left half at row %d' % ('over' if over else 'missing beside', r))
                break
    return fl


def unit_tests(patch, states, outline=True):
    """Every captured hook state again at all four CPU speeds, from the replay's state (its sprites, patterns, cache
    and list) and from an empty one (nothing shown, empty cache: every figure built). -> Counter, failures end in FAIL!"""
    c = collections.Counter()
    alt = _alt(patch)
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    shown = next(((ns0, m0) for k, _p, _R, _m, ns0, m0 in states if k == 'mover' and m0.live), None)
    two = next((st for st in states if st[0] == 'mover' and len(st[5].live) >= 2), None)
    if two is not None:                         # made up: the first shown figure drawn again where it is (both sides)
        _k, pc, R, mem, ns0, m0 = two
        x, y, rows, img = m0.live[0][:4]
        mem, R = bytearray(mem), list(R)
        at = R[5] | R[4] << 8                   # the call's own graphic address (in the copy) holds the image
        mem[at:at + len(img)] = img
        R[7], R[6], R[3] = x, y, rows
        R[23], R[22], R[19], R[21], R[20] = x, y, rows, R[5], R[4]
        states = list(states) + [('front (made up)', pc, R, mem, ns0, m0)]
    c.update(move_tests(patch, states, outline))
    c.update(end_tests(patch, states, outline))
    cl = next((s for s in states if s[0] == 'clear'), None)
    if cl is not None:                          # the menu's clear, which a recording of one game never reaches
        R = list(cl[2])
        R[RPC] = WIPE
        states = list(states) + [('wipe', WIPE, R) + tuple(cl[3:])]
    states = list(states) + swim_states(patch, states)
    for kind, pc, R, mem, ns0, m0 in states:      # 'front': a mover call that brings a shown figure to the front
        if kind in ('clear', 'wipe') and shown:           # a clear with figures shown (the state of a mover case; the clear
            ns0, m0 = shown                     # reads no game memory)
        for speed in hooklib.CLOCKS:
            for fresh in (False, True):
                get = mem.__getitem__
                ns = NextState(patch, speed) if fresh else ns0.copy(patch)
                ns.page[PCODE:T3] = patch.state0[PCODE:T3]  # the replay's state, this build's code and tables
                ns.page[COLT:COLT_END] = patch.state0[COLT:COLT_END]
                ns.page[PCODE2:PCODE2_END] = patch.state0[PCODE2:PCODE2_END]
                ns.nr[hwaddr.NR_TURBO] = speed
                if kind not in ('clear', 'wipe'):       # the beam just above, at the top of, inside and just under the figure
                    line = R[6] + (-4, 0, 5, R[3])[speed]
                    ns.beam0 = (line - INT_LINE) % LINES * 224 + 100
                model = Model() if fresh else m0.copy()
                fl, _k, _t, _v = event(patch, pc, get, R, ns, model, alt, psite, outline)
                if kind in STATES and not fl:
                    fl = state_faults(kind, get, R, ns, outline)
                c['%s cases' % kind] += 1
                if fl:
                    c['%s: %s FAIL!' % (kind, fl[0])] += 1
    return c


NEGATIVES = (   # (name, hook label, replacement bytes): each must be caught by the verify or the unit cases
    ('a shown figure never matched (never taken out)', 'neg_find', b'\x18'),
    ('the outline missing', 'v_outl', b'\0'),
    ('the room clear leaves the list', 'neg_clr', b'\0\0\0'),
    ('the ink of each first pixel pair lost', 'neg_pix', b'\0'),
    ('a figure drawn again not brought to the front', 'neg_front', b'\0\0'),
    ('speed left at 28 MHz', 'neg_spd', b'\xf1\0\0\0'),
    ('R not put back (the game reads R)', 'neg_r', b'\0\0'),
    ('colour changes between moments (the palette offset from R, not the graphic)', 'neg_col', b'\xed\x5f\0'),
    ('the second person takes the swimming hero\'s colour (the rows not looked at)', 'neg_rows', b'\x18'),
    ('an outline pixel over the swimmer\'s other half', 'neg_seam', b'\0\0'),
    ('the calls of one move shown one by one (the swimmer\'s halves apart)', 'neg_hold', b'\x3e\0'),
    ('no wait for the beam', 'neg_beam', b'\xc9'),
    ('a bomb stays after its blast', 'neg_blast', b'\x18'),
    ('the figures stay in front of the curtain', 'neg_curt', b'\x18'),
    ('the cache ignores the image bytes', 'neg_cache', b'\0\0'),
    ('diagonal outline pixel (the row above spread sideways)', 'neg_diag', b'\xdd\xb6\xfe'),
    ('outline 2 px (the row two below)', 'neg_thick', b'\xdd\xb6\x07'),
    ('NextReg selection not put back to 7', 'neg_sel', b'\x3e\x56'),
)


# The hero and the second person share bright yellow, so the fault that gives the second person the swimming hero's entry
# changes no pixel by default: its control runs with the person painted another colour (build and model alike).
PERSON_APART = {'person': [0, 0, [9] * 8]}
_CONTROL = []                   # the colour map of the control running (the model's side), if it has its own


@contextlib.contextmanager
def _model_colours(paint):
    """The model reads the control's colour map while the control runs."""
    _CONTROL[:] = [paint] if paint else []
    try:
        yield
    finally:
        del _CONTROL[:]


def negative_patches(patch):
    out = []
    for name, sym, new in NEGATIVES:
        a = patch.syms[sym]
        rom, page, page2 = bytearray(patch.rom_code), bytearray(patch.page_code), bytearray(patch.page2_code)
        if a >= SLOT6 + PCODE2:
            off = a - SLOT6 - PCODE2
            page2[off:off + len(new)] = new
        elif a >= SLOT6:
            off = a - SLOT6 - PCODE
            page[off:off + len(new)] = new
        else:
            off = a - ROM_ORG
            rom[off:off + len(new)] = new
        paint = PERSON_APART if sym == 'neg_rows' else None
        q = Patch(patch.prof, bytes(rom), bytes(page), cmap=paint, page2_code=bytes(page2))
        q.paint = paint
        out.append((name, q))
    q = Patch(patch.prof)                       # the 1.1 build's table: the hero in another colour while he swims
    st, tab = bytearray(q.state0), colour_table()
    for i in range(0, len(tab), 3):
        if tab[i] | tab[i + 1] << 8 in SWIM:
            st[COLT + i + 2] = 9
    q.state0 = bytes(st)
    out.append(('the hero in another colour while he swims', q))
    return out


def pace_lines(patch):
    """The per-hook numbers of the last verify: the build's real time less the original's, in 28 MHz T (8 a 3.5 MHz
    T; the mover's window waits to the original's time for the call, so its mean is near 0)."""
    P = getattr(patch, 'pace', None)
    if not P:
        return []
    n = max(1, P['frames'])
    out = ['%s: %d calls, %.3f a frame, mean %.0f T added a call at 28 MHz (worst %d)' % (
        k, v['calls'], v['calls'] / n, v['t'] / max(1, v['calls']), v['worst']) for k, v in sorted(P['per'].items())]
    tot = sum(v['t'] for v in P['per'].values())
    out.append('mean: %.0f T at 28 MHz added a frame (about %.0f T at 3.5 MHz, pace %.3f)' % (
        tot / n, tot / n / 8, 69888 / (69888 + tot / n / 8)))
    w = P['worst']
    out.append('worst frame (%d): %d T at 28 MHz added by %d hook calls (about %d T at 3.5 MHz of 69888, pace %.3f)' % (
        w[1], w[0], w[2], w[0] // 8, 69888 / (69888 + w[0] / 8)))
    return out


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (mover hook: each XOR figure a sprite over the pixels, room clear hides all)' % GAME)
    ok, patch = build(z80, out, name, say)
    say('Colours   : %s' % COLOUR_NOTE)
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        c, ex, states = verify(patch, r, stop=quick, collect=6)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
        if not u:
            fails['no unit case captured'] = 1
        offp = Patch(outline=False)
        co = verify(offp, r, stop=min(quick or 1500, 1500), outline=False)[0]
        fails.update({'no outline: ' + k: v for k, v in co.items() if k.endswith('!')})
        outcomes = {}
        for nm, q in negative_patches(patch):
            with _model_colours(getattr(q, 'paint', None)):
                nc = verify(q, r, stop=min(quick or 1500, 1500))[0]
                nu = unit_tests(q, states)
            outcomes[nm] = any(k.endswith('!') for k in nc) or any(k.endswith('FAIL!') for k in nu)
        runchecks.negatives(runchecks.RUN, outcomes)
        missed = [k for k, v in outcomes.items() if not v]
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Units     : %s; negative controls: %d of %d caught' % (
            ', '.join('%s %d' % (k, v) for k, v in sorted(u.items())), len(outcomes) - len(missed), len(outcomes)))
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d segments, %d mover hooks, %d room clears, %d figures shown (sum), '
            '%d sprite pixels, no-outline build %d frames -> %s' % (
                os.path.basename(str(r)), c['frames'], c['segments'], c['mover'], c['clear'],
                c['figures shown (sum over hooks)'], c['sprite pixels compared'], co['frames'],
                'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for ln in pace_lines(patch):
            say('Pace      : ' + ln)
        say('Uploads   : %d pattern bytes (%d hook calls built patterns, worst frame %d bytes), %d sprite attribute bytes, '
            '%d figures drawn again to the front' % (c['pattern bytes uploaded'], c['hook calls building patterns'],
                                                     c['most pattern bytes in a frame'], c['sprite attribute bytes'],
                                                     c['figures drawn again to the front']))
        say('Switches  : a figure\'s pixels and sprites change in one go, every call of a move together, with the beam off its '
            'rows: %d changes on the beam\'s line, %d mover calls whose move goes on in the next' % (
                sum(v for k, v in c.items() if 'beam\'s line' in k), c['calls whose move goes on']))
        say('Figures   : beyond the sprite set %d, sides taller than it %d' % (
            c['figures beyond the sprite set'], c['sides taller than the sprite set']))
        method = ('at every hook exit, the colour cells under each shown figure\'s pixels: lit on the ULA in the '
                  'original, and lit with no opaque sprite pixel over them in the build')
        say('Colours   : method: %s; %d cells checked, %d with a figure pixel not covered, %d lit in the original' % (
            method, c['visible colour cells checked'], c['cells with a figure pixel not covered'],
            c['cells with the figure lit on the ULA (original)']))
        visiblecheck.report(runchecks.RUN, method, c['visible colour cells checked'],
                            c['cells with a figure pixel not covered'], c['cells with the figure lit on the ULA (original)'])
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:220]))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
