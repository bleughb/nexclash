"""Frank N Stein Re-booted (Colin Stewart, 2011, 48K) - engine 'frank_n_stein_re_booted': every moving figure as hardware sprites.
Facts and design: games/frank_n_stein_re_booted.md; hooks: asm/frank_n_stein_re_booted_hooks.asm; the game's places:
docs/sites/frank_n_stein_re_booted.json ("register": true; no game address stands in this module).

One routine moves the player, the creatures and the barrels: it XORs a picture out and in and paints its colour box. It runs on, but
stores no pixels, and the colour boxes go to a shadow that only the game's floor and wall tests read; the figures are sprites, put on
show by the frame interrupt. So the platforms and objects keep their colours under the figures.

verify() replays a recording of the original; at every place the build changes, the build's code runs from the original's state on its
own screen, page and sprites. Registers and memory must be the original's, the two screens may differ only by the figures' own
pictures and by colour cells the mover painted, and the sprites on show must be exactly the pictures of the game's own records.
unit_tests() goes on where the recordings end: every level by its number, a death, both ways a level ends, the end of the game.
"""
import collections
import copy
import hashlib
import json
import os

from . import enginekit, figmask, figoutline, hooklib, hwaddr, runchecks, scenerypaint, seethrough, sitetable, visiblecheck

ENGINE = 'frank_n_stein_re_booted'
T = sitetable.load(ENGINE)
S = T.site
PAGE, RAM = 0x2000, hwaddr.BANK_SIZE    # not-address: an 8K page
SETUP_ORG = 0xD000                      # not-address: the loader stub's setup origin
TAIL = 0x5C80                           # not-address: the start-up tail: system variables the game never touches
REGBLOCK = 0x3F00                       # not-address: the stub's registers, in the hooks' page
ALT_PAGE, HOOK_BANK = 24, 12            # not-address: the hooks' page (slot 1) and its bank
PIC_BANK, PIC_PAGES = 13, 6             # the patterns from page 26 on, a set for each of SETS
SETS = ((True, True), (False, True), (True, False), (False, False))     # (outline, insides): the options add pages
INDEX, RECS, SLOTS, V_LINE, V_SEE, PALETTE, SHADOW = 0x2800, 0x2B00, 0x3000, 0x320A, 0x3212, 0x3300, 0x3800     # not-address: in that page
NSLOT, SLOTLEN, S_PEND, S_ATTR, S_ON = 16, 32, 0, 10, 30
PLAYER_SLOT, SMOKE_SLOT = 14, 15
RECLEN = 31                             # bytes of one of the game's records
BODY, INSIDE, LINE, FREE = 1, 2, 3, 4   # the entries of a palette row; 4-15 are free for paint
WHITE, BLACK = 0xB6, 0x00               # RRRGGGBB
BRIGHT = (0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF)
SMOKE_ROW = 8
PAINT = (0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF, 0xA0, 0x14, 0xA8, 0x6D)      # entries 4-15 as built
BOX_ROWS = (8, 13)                      # a message box's rows of cells

MOVER, MOVED = S('local.mover.call'), S('local.mover.call') + 3
WIPE, WIPE2 = S('local.wipe.pixels'), S('local.wipe.colours')
SMOKE_ON, SMOKE_OFF, PRINT = S('local.smoke.on'), S('local.smoke.off'), S('local.print')
NO_LIFE = S('local.no_life')           # the player at his start turned black
BOX, SOUND, IRQ = S('local.box.start'), S('local.sound.start'), S('local.irq.handler')
TILES, LOOP, LEVEL = S('local.tiles.read'), S('main.loop'), S('local.level.start')
TILE, RECT = S('local.piece.entry'), S('local.rectangle.entry')
GFX, CREATURES, BARREL, GFX_END = S('local.gfx.player'), S('local.gfx.creatures'), S('local.gfx.barrel'), S('local.gfx.end')
LOW, HIGH = S('local.figures.low'), S('local.figures.high')
CALLS = {MOVER: 'e_move', WIPE: 'e_wipe', WIPE2: 'e_wipe2', SMOKE_ON: 'e_smoke', SMOKE_OFF: 'e_smokeoff', NO_LIFE: 'e_hide'}
JUMPS = {S('local.tile.colour_at'): 'e_tile', S('local.rectangle.paint'): 'e_rect', S('local.plot.copied_at'): 'e_slow', BOX: 'e_box', SOUND: 'e_beep', IRQ: 'e_irq'}
STORES = (S('local.plot.store_left') + 2, S('local.plot.store_right') + 2)
SHADOWED = (S('local.figure.colour') + 2, S('local.read.colour') + 5)       # the high bytes of two LD DE,0x5800
NOISE = tuple(S('local.noise.%s' % k) + 1 for k in 'abcdefgh') + (S('local.noise.long') + 2,)     # sounds that read the ROM at 0x0000-0x00FF
ROMCOPY = 0x3400                        # not-address: those bytes of the 48K ROM, in the hooks' page: a Next's own ROM has others
INTERIORS = tuple(a + k for a in list(CALLS) + list(JUMPS) for k in (1, 2))
CMP = list(hooklib.CMP)                 # not R: the game never reads it

COLOURS = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'docs', 'profiles', ENGINE + '_colours.json')
RECOLOUR = {'game': ENGINE, 'output': 'sprites', 'colours': 'docs/profiles/%s_colours.json' % ENGINE, 'clear': False,
            'note': 'colour map: key = graphics byte (hex address, check = its value), bit = pixel: a palette entry 4-15; '
                    '"OUTLINE": RRRGGGBB for every figure\'s outline, or null for none; "PALETTE": {entry 4-15: RRRGGGBB}'}
scenery_map = scenerypaint.ula_map


def load_profile():
    return enginekit.load_profile(ENGINE)


def is_frank_n_stein_re_booted(snap):
    return T.accepts(snap)


# ---------------------------------------------------------------------------------------------
# the pictures
# ---------------------------------------------------------------------------------------------

# the figures' parts for a paint file's "figures" (nexclash/figpaint): every page of the four pattern sets. The two sets of the
# variant without outlines are kinds of their own ('player unlined'): painting an outline colour must not give that variant one.
UNLINED = ' unlined'
KINDS = ['player', 'barrel', 'smoke'] + ['creature %d' % n for n in range((BARREL - CREATURES) // 160)]
RECOLOUR['roles'] = dict(banks=tuple(range(PIC_BANK, PIC_BANK + len(SETS) * PIC_PAGES // 2)), body=BODY, inside=INSIDE, outline=LINE,
                         bare={k + UNLINED: 'the patterns of the variant without outlines' for k in KINDS})


def pictures(peek):
    """{picture: (kind, width in bytes, height, [graphics byte addresses, column by column])}: every picture a figure can have. A
    smoke picture's number is the place its 8 bytes would have behind the graphics."""
    out = {}
    for k in range(20):
        a = GFX + 32 * k
        out[a] = ('player', 2, 16, list(range(a, a + 32)))
    for n in range((BARREL - CREATURES) // 160):
        a = CREATURES + 160 * n
        for w in (2, 2, 3, 3) * 2:
            out[a] = ('creature %d' % n, w, 8, list(range(a, a + 8 * w)))
            a += 8 * w
    for k in range(4):
        a = BARREL + 8 * k
        out[a] = ('barrel', 1, 8, list(range(a, a + 8)))
    base = S('local.gfx.smoke') - 8 * (0x58 - 0x20)                 # not-address: its first piece's code
    for k in range(5):
        q = [peek(S('local.smoke.texts') + 6 * k + i) for i in (0, 3, 1, 4)]      # top left, bottom left, top right, bottom right
        out[GFX_END + 8 * k] = ('smoke', 2, 16, [base + 8 * (c - 0x20) + i for c in q for i in range(8)])
    return out


def ink_of(peek, pic):
    """{(x, y): (graphics byte address, bit from the left)}"""
    _, w, h, a = pic
    return {(8 * c + b, y): (a[c * h + y], b) for c in range(w) for y in range(h) for b in range(8) if peek(a[c * h + y]) >> (7 - b) & 1}


def picture(peek, pic, cmap=None, line=True, solid=True):
    """{(x, y): palette entry}: the drawing, what it shuts in, a 1-pixel outline round both."""
    ink = ink_of(peek, pic)
    out = {p: INSIDE for p in figmask.body_masks([(8 * pic[1], pic[2], set(ink))])[0].body} if solid else {}
    for p, (a, bit) in ink.items():
        e = (cmap or {}).get('%04X' % a)
        out[p] = (e[2][bit] if e and e[0] == peek(a) else 0) or BODY
    if line:
        out.update({p: LINE for p in figoutline.outline(out)})
    return out


def tiles(peek, pic, cmap=None, line=True, solid=True):
    """(dx, dy, columns, rows, patterns): the sprites' places are those with an outline, always."""
    full = picture(peek, pic)
    x0, y0 = min(p[0] for p in full), min(p[1] for p in full)
    cols, rows = (max(p[0] for p in full) - x0 + 16) // 16, (max(p[1] for p in full) - y0 + 16) // 16
    t = bytearray(128 * cols * rows)
    for (x, y), v in picture(peek, pic, cmap, line, solid).items():
        i, j = x - x0, y - y0
        t[128 * (j // 16 * cols + i // 16) + j % 16 * 8 + i % 16 // 2] |= v << (0 if i & 1 else 4)
    return x0, y0, cols, rows, bytes(t)


def tables(peek, cmap=None):
    """(index, records, the pattern pages of each of SETS)."""
    index, recs, sets = bytearray((GFX_END - GFX) // 8 + 5), bytearray(), [[bytearray()] for _ in SETS]
    wanted = (cmap or {}).get('OUTLINE', 0) is not None
    for n, (a, pic) in enumerate(sorted(pictures(peek).items()), 1):
        forms = [tiles(peek, pic, cmap, line and wanted, solid) for line, solid in SETS]
        dx, dy, c, r, pats = forms[0]
        if c * r > (4 if pic[0] in ('player', 'smoke') else 2):
            raise ValueError('picture %04X needs %d sprites' % (a, c * r))
        if len(sets[0][-1]) + len(pats) > PAGE:
            for q in sets:
                q.append(bytearray())
        recs += bytes([2 * PIC_BANK + len(sets[0]) - 1, len(sets[0][-1]) // 128, r << 4 | c, dx & 255, dy & 255])
        index[(a - GFX) // 8] = n
        for q, f in zip(sets, forms):
            q[-1] += f[4]
    if len(sets[0]) > PIC_PAGES or n > 255 or len(recs) > SLOTS - RECS:
        raise ValueError('%d pictures, %d pages do not fit' % (n, len(sets[0])))
    return bytes(index), bytes(recs), [[bytes(p.ljust(PAGE, b'\0')) for p in q] + [bytes(PAGE)] * (PIC_PAGES - len(q)) for q in sets]


def palette(cmap=None):
    """16 rows: 0 the player, 1-7 a creature or barrel by its level's ink, 8 the smoke. Entry 1 the figure's own colour, 2 its inside, 3 the
    outline, 4-15 free for paint."""
    cmap = cmap or {}
    paint = list(PAINT)
    for k, v in (cmap.get('PALETTE') or {}).items():
        if not FREE <= int(k) < 16:
            raise ValueError('palette entry %s is not free for paint' % k)
        paint[int(k) - FREE] = v
    out = bytearray()
    for row in range(16):
        body = BRIGHT[row] if 0 < row < 8 else WHITE
        out += bytes([0, body, BLACK, cmap.get('OUTLINE') or BLACK] + paint)
    return bytes(out)


def load_colours(path=None):
    from .recolour import build_colours_path
    p = path or build_colours_path(COLOURS)
    if not os.path.exists(p):
        return {}
    d = json.load(open(p))
    return d.get('map', d) if isinstance(d, dict) else {}


def colour_identity(peek):
    h = hashlib.md5(bytes(peek(a) for pic in sorted(pictures(peek).items()) for a in pic[1][3]))
    return {'schema': 1, 'game': ENGINE, 'engine': ENGINE, 'keys': 'frank-gfx-1: %04X graphics byte, bit = pixel',
            'inputs': h.hexdigest(), 'geometry': None}


# ---------------------------------------------------------------------------------------------
# the build
# ---------------------------------------------------------------------------------------------

class Patch:
    name = 'Frank N Stein figures -> hardware sprites (hooks in a page at slot 1; a colour shadow for the game\'s logic)'

    def __init__(self, prof=None, colours=None, outline=True, solid=True):
        self.prof = prof or load_profile()
        self.cmap = load_colours() if colours is None else colours
        self.outline, self.solid = outline, solid
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.code, self.stub_extra = bytes.fromhex(h['page']), bytes.fromhex(h['setup'])
        self.setup_call = SETUP_ORG
        self.uses_printer_buffer = False
        self.tail_addr = TAIL
        self.slot1 = (ALT_PAGE, REGBLOCK)
        # the game calls the 48K ROM's BEEPER and the Next's own ROM goes on from there into another ROM: bring Sinclair's
        self.sinclair_rom = True
        self.altrom = (PAGE, PAGE)             # alt image 1 is Sinclair's ROM whole; slot 1 stays the RAM page of the hooks
        self.ram_slot1_after_alt = True
        w = lambda s: self.syms[s].to_bytes(2, 'little')      # noqa: E731
        self.sites = [(a, None, b'\xCD' + w(s)) for a, s in CALLS.items()] + [(a, None, b'\xC3' + w(s)) for a, s in JUMPS.items()]
        self.sites += [(a, b'\x77', b'\xBE') for a in STORES] + [(a, b'\x58', bytes([SHADOW >> 8])) for a in SHADOWED]
        self.sites += [(a, b'\x00', bytes([ROMCOPY >> 8])) for a in NOISE]
        self.extra_banks, self.hook_page_data = {}, b''

    def prepare(self, peek):
        index, recs, sets = tables(peek, self.cmap)
        page = bytearray(PAGE)
        slots = bytearray(NSLOT * SLOTLEN)
        for k in range(NSLOT):              # its sprites, the first one, its first pattern
            slots[SLOTLEN * k + 6:SLOTLEN * k + 9] = bytes([2, 2 * k, 4 * k] if k < PLAYER_SLOT else [4, 28 + 4 * (k - 14), 56 + 8 * (k - 14)])
        from .build import rom48
        for a, b in ((ROMCOPY, rom48()[:256]), (PAGE, self.code), (INDEX, index), (RECS, recs), (SLOTS, slots), (PALETTE, palette(self.cmap))):
            page[a - PAGE:a - PAGE + len(b)] = b
        page[V_LINE - PAGE], page[V_SEE - PAGE] = 0 if self.outline else PIC_PAGES, 0 if self.solid else 2 * PIC_PAGES
        page[SHADOW - PAGE:SHADOW - PAGE + hwaddr.ATTR_SIZE] = bytes(peek(hwaddr.ATTR + i) for i in range(hwaddr.ATTR_SIZE))      # a start in the middle of a level
        self.page = bytes(page)
        self.extra_banks = {HOOK_BANK: self.page + bytes(PAGE)}
        pages = [p for q in sets for p in q]
        for k in range(0, len(pages), 2):
            self.extra_banks[PIC_BANK + k // 2] = pages[k] + pages[k + 1]
        return self

    def apply(self, snap):
        if snap.is128:
            raise ValueError('the patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])

        class View:             # the converter's snapshot has no machine field: the table reads this 48K view
            machine = '48K'
            memory = bytes(RAM) + bytes(ram)
        bad = T.check(View)
        if bad:
            raise ValueError('not this edition: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        self.prepare(View.memory.__getitem__)
        for a, old, new in self.sites:
            if old and ram[a - RAM:a - RAM + len(old)] != old:
                raise ValueError('site %04X does not hold the game\'s bytes' % a)
            ram[a - RAM:a - RAM + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = (bytes(ram[k * RAM:(k + 1) * RAM]) for k in range(3))


def paint_figures(nex):
    """{'kind:address[/set]': (columns, [pattern numbers, by rows])}: every picture in each of SETS, from the build's own tables."""
    from .recolour import banks, nex_peek
    page, pics = banks(nex)[HOOK_BANK], pictures(nex_peek(nex))
    out = {}
    for a, pic in sorted(pics.items()):
        n = page[INDEX - PAGE + (a - GFX) // 8]
        bank, first, size = page[RECS - PAGE + 5 * n - 5:RECS - PAGE + 5 * n - 2]
        cols, rows = size & 15, size >> 4
        for k, (line, solid) in enumerate(SETS):
            at = (bank - 2 * PIC_BANK + k * PIC_PAGES) * (PAGE // 128) + first
            name = '%s%s:%04X%s' % (pic[0], '' if line else UNLINED, a, '' if solid else '/see-through')
            out[name] = cols, list(range(at, at + cols * rows))
    return out


def recolour(nex, cmap):
    """A build's bytes with another colour map: patterns and palette only, no code. -> (nex, info)."""
    from .recolour import banks, nex_peek, splice
    have, peek, p = banks(nex), nex_peek(nex), Patch(colours=cmap)
    for a, old, new in p.sites:
        if bytes(peek(a + k) for k in range(len(new))) != new:
            raise ValueError('patch site 0x%04X does not hold this build\'s hook' % a)
    p.prepare(peek)
    mine, theirs = bytearray(p.extra_banks[HOOK_BANK]), bytearray(have.get(HOOK_BANK) or bytes(RAM))
    for v in (V_LINE, V_SEE):                           # the options' bytes
        mine[v - PAGE] = theirs[v - PAGE]
    p.extra_banks[HOOK_BANK] = bytes(mine)
    theirs[PALETTE - PAGE:PALETTE - PAGE + 256] = mine[PALETTE - PAGE:PALETTE - PAGE + 256]
    if theirs != mine:
        raise ValueError('hook code differs from this version\'s')
    out, changed = splice(nex, {b: d for b, d in p.extra_banks.items() if b >= HOOK_BANK})
    return out, {'banks changed': changed}


VARIANTS = (('sprites', 'Sprites   ', {}), ('nooutline', 'No outline', {'outline': False}),
            ('seethrough', 'See-through', {'solid': False}))


def _convert(z80, path, patch, say, label):
    from . import z80tonex as zt
    from .nextboot import check
    conv = zt.convert(z80, path, TAIL, False, quiet=True, patch=patch, keep_printer_buffer=True)
    span = (conv[1], conv[1] + len(conv[2]))
    bad = check(path, z80, patch, span) + check(path, z80, patch, span, nexload=True)
    say('%s: %s  %s  boot %s' % (label, os.path.basename(path), hashlib.md5(open(path, 'rb').read()).hexdigest(),
                                 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
    return not bad


def build(z80, out, name, say=print):
    ok = _convert(z80, os.path.join(out, name + '.nex'), None, say, 'Plain     ')
    for suffix, label, kw in VARIANTS:
        ok = _convert(z80, os.path.join(out, '%s_%s.nex' % (name, suffix)), Patch(**kw), say, label) and ok
    return ok, Patch()


# ---------------------------------------------------------------------------------------------
# the build beside the original
# ---------------------------------------------------------------------------------------------

SCREEN, ATTR, ATTR_END, CELLS = hwaddr.SCREEN, hwaddr.ATTR, hwaddr.ATTR_END + 1, hwaddr.ATTR_SIZE
STUB_SP = 0xFFF0                # not-address: the stack of the verifier's own machine for the setup run
STACK_KEPT = 64                 # not-address: bytes under the stack pointer a hook may use
REGNAMES = 'A F B C D E H L IXh IXl IYh IYl SP SP2 I R xA xF xB xC xD xE xH xL PC T IFF IM'.split()
NAMES = {S(n): n for n in T.sites}
CALLED = (MOVER, WIPE, WIPE2, SMOKE_ON, SMOKE_OFF, NO_LIFE)      # a CALL: it ends behind itself
ROUTINES = (TILES, TILE, RECT)                          # called: they end at their caller
ENDS = {BOX: S('local.box_on'), SOUND: S('local.sound_on'), IRQ: S('local.irq_on')}
SITES = frozenset(CALLED + ROUTINES) | frozenset(ENDS)


def _w(get, a):
    return get(a) | get(a + 1) << 8


def _run(sim, stop, sp=None, limit=600000):
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    for _ in range(limit):
        if R[24] == stop and (sp is None or R[12] == sp):
            return True
        ops[mem[R[24]]]()
    return False


class Next:
    """The build's machine: its screen, the hooks' page, sprites and patterns, kept from site to site."""

    def __init__(self, patch):
        from .build import rom48
        from .sk import _rw_simulator
        self.patch, self.start = patch, 0.0
        self.rom = bytes(rom48())
        self.pages = {2 * b + k: d[k * PAGE:(k + 1) * PAGE] for b, d in patch.extra_banks.items() for k in (0, 1)}
        self.own = bytearray(self.pages[ALT_PAGE])
        self.screen = None
        outer = self

        class Nm(hooklib.NextModel):
            def __init__(self, *a, **k):
                self.pal, self.at, self.wrote = [0] * 256, 0, []
                hooklib.NextModel.__init__(self, *a, **k)

            def nextreg(self, reg, v):
                if reg == 0x40:
                    self.at = v
                elif reg == 0x41:
                    self.pal[self.at] = v
                    self.at = (self.at + 1) & 255
                elif reg in (hwaddr.NR_MMU0, hwaddr.NR_MMU0 + 1):
                    outer.page(reg - hwaddr.NR_MMU0, v)
                if 0x75 <= reg <= 0x79:
                    self._attr(self.aidx, reg - 0x75, v)
                    self.wrote.append((self.aidx, self.line()))
                    self.aidx = (self.aidx + 1) & 127
                else:
                    hooklib.NextModel.nextreg(self, reg, v)
        self.mem = mem = bytearray(65536)
        self.sim = _rw_simulator()(mem, {'SP': STUB_SP, 'PC': SETUP_ORG})
        mem[SETUP_ORG:SETUP_ORG + len(patch.stub_extra)] = patch.stub_extra
        mem[STUB_SP], mem[STUB_SP + 1] = 0xFE, 0xFF
        self.nm = Nm(self.sim, speed=0)
        if not _run(self.sim, 0xFFFE):                  # not-address: the return word above
            raise ValueError('setup does not return')

    def page(self, slot, v):
        lo = slot * PAGE
        self.mem[lo:lo + PAGE] = self.rom[lo:lo + PAGE] if v == 0xFF else self.own if v == ALT_PAGE else self.pages[v]
        self.at0 = v if slot == 0 else getattr(self, 'at0', 0xFF)

    def run(self, ram, R, stop, sp, t0):
        """The patched code from the original's state (ram: its 48K) on the build's own screen. -> problems"""
        mem, nm = self.mem, self.nm
        mem[RAM:] = ram
        mem[:PAGE], mem[PAGE:RAM] = self.rom[:PAGE], self.own
        for a, _, new in self.patch.sites:
            mem[a:a + len(new)] = new
        mem[SCREEN:ATTR_END] = self.screen
        for i, v in enumerate(R):
            self.sim.registers[i] = v
        nm.real, nm.t_last, nm.wrote = float(t0), R[25], []
        fl = [] if _run(self.sim, stop, sp) else ['the hook did not come back']
        self.own[:], self.screen = mem[PAGE:RAM], bytes(mem[SCREEN:ATTR_END])
        if getattr(self, 'at0', 0xFF) != 0xFF:
            fl.append('the ROM not back at slot 0')
        return fl

    def sprites(self):
        """{(sprite, x, y, palette row, pattern)} on show, screen places."""
        nm, out = self.nm, set()
        for n, a in enumerate(nm.attrs):
            if a[3] & 0x80:
                p = (a[3] & 63) * 256 + (a[4] >> 6 & 1) * 128
                out.add((n, a[0] + (a[2] & 1) * 256 - 32, a[1] - 32, a[2] >> 4, bytes(nm.pattern[p:p + 128])))
        return out


def _ink_bytes(peek, q):
    """{screen address: XOR byte} of a figure as the mover draws it: q = (x, y, picture, height, width, type)."""
    x, y, a, h, w, kind = q
    out = collections.Counter()
    s = x & 7 if kind & 1 else 0
    for c in range(w):
        for r in range(h):
            v, yy = peek(a + c * h + r) << 8 >> s, y + r
            if yy > 191:
                continue
            at = SCREEN | (yy & 0xC0) << 5 | (yy & 7) << 8 | (yy & 0x38) << 2 | (x + 8 * c & 255) >> 3     # a column past 31 goes on at 0
            for k, b in ((at, v >> 8), (at & 0xFF00 | at + 1 & 255, v & 255)):      # not-address: the high byte's mask
                if b:
                    out[k] ^= b
    return out


class Pair:
    """The original's state at a site, run on by the original and by the build. `on` = {place: figure} is read from the original's own
    calls and records, never from the build."""

    def __init__(self, patch, peek):
        self.m, self.c, self.on, self.painted, self.age, self.black = Next(patch), collections.Counter(), {}, set(), {}, {}
        self.gfx = {a: peek(a) for a in range(GFX, GFX_END + 5 * 8)}
        self.pics, self.cache, self.patch, self.last = pictures(peek), {}, patch, None
        base = bytearray(65536)
        for _, _, _, at in self.pics.values():
            for a in at:
                base[a] = peek(a)
        self.peek = base.__getitem__

    def place(self, a):
        for k in range(15):
            if a == (LOW + RECLEN * k if k < 8 else HIGH + RECLEN * (k - 8)):
                return PLAYER_SLOT if k == 0 else k - 1
        return None

    def look(self, a):
        """The sprites of a picture: from the engine's tables, the patterns with this build's options."""
        if a not in self.cache:
            self.cache[a] = tiles(self.peek, self.pics[a], self.patch.cmap, self.patch.outline, self.patch.solid)
        return self.cache[a]

    def wanted(self):
        out = set()
        for k, (x, y, a, h, w, kind, colour) in self.on.items():
            dx, dy, c, r, pats = self.look(a)
            row = SMOKE_ROW if k == SMOKE_SLOT else colour & 7
            first = 2 * k if k < PLAYER_SLOT else 28 + 4 * (k - PLAYER_SLOT)
            left = x if kind & 1 else x & 0xF8 if x < 248 else -8
            for i in range(c * r):
                out.add((first + i, left + dx + i % c * 16, y + dy + i // c * 16, row, pats[128 * i:128 * i + 128]))
        return out

    def sync(self, ram):
        """What code without a hook wrote on the screen since: the build has it too. Never over a figure."""
        cur = ram[:ATTR_END - RAM]
        if self.m.screen is None:
            self.m.screen = bytes(cur)
        elif cur != self.last:
            s, ink = bytearray(self.m.screen), set()
            for k, q in self.on.items():
                if k != SMOKE_SLOT:
                    ink |= {a - SCREEN for a in _ink_bytes(self.peek, q[:6])}
            touched = False
            for i, (a, b) in enumerate(zip(cur, self.last)):
                if a != b:
                    s[i] = a
                    touched |= i in ink
            self.m.screen = bytes(s)
            self.c['screen writes without a hook, clear of the figures'] += 1
            if touched:
                return ['a part of the game without a hook writes over a figure']
        return []

    def under_box(self, get, sp):
        """The figures a message box will cover a part of, by its text's length. -> the places"""
        a = _w(get, sp + 2)
        n = next(i for i in range(33) if get(a + i) == 0)
        x0 = (26 - n) // 2
        out = []
        for k, (x, y, _, h, w, kind, _) in self.on.items():
            c0, c1 = x >> 3, (x >> 3) + w + (1 if kind & 1 and x & 7 else 0)
            if y < 8 * BOX_ROWS[1] and y + h > 8 * BOX_ROWS[0] and c0 < x0 + n + 6 and c1 > x0:
                out.append(k)
        return out

    def event(self, pc, ram, R, t=0):
        """-> (problems, the original's state behind the site: memory, registers)"""
        from skoolkit import CSimulator
        c, m = self.c, self.m
        name, sp, get = NAMES[pc], R[12], lambda a: ram[a - RAM]
        c['at ' + name] += 1
        fl = self.sync(ram)
        if pc in CALLED:
            stop = pc + 3
        elif pc in ROUTINES:
            stop = _w(get, sp)
        else:
            stop = ENDS[pc]
        # the figures, by the original
        self.move = None
        if pc == MOVER:
            a = R[6] << 8 | R[7]
            q = bytes(get(a + i) for i in range(9))
            k = self.place(a)
            if q[6] & 2:
                c['pieces of the scene left to the game'] += 1
            elif k is None:
                fl.append('a figure that is none of the 15 records: %04X' % a)
            else:
                pic = q[2] | q[3] << 8
                if q[4] and q[5]:
                    if pic not in self.pics or self.pics[pic][1:3] not in ((q[5], q[4]), (q[5] + 1, q[4])):
                        fl.append('a picture that is not in the table: %04X, %d x %d' % (pic, q[5], q[4]))
                        return fl, None
                    show = self.black if k == PLAYER_SLOT and self.dark else self.on
                    self.on.pop(k, None)
                    show[k] = (q[0], q[1], pic, q[4], q[5], q[6], q[8])
                    c['figures: ' + self.pics[pic][0].split()[0]] += 1
                else:
                    self.on.pop(k, None)
                    self.black.pop(k, None)
                    c['figures taken off'] += 1
                self.age.setdefault(k, 0)
                self.move = q
        elif pc == WIPE:
            c['screen clears with figures on'] += bool(self.on)
            self.on, self.age, self.black, self.dark = {}, {}, {}, False
        elif pc == SMOKE_ON:
            n = (_w(get, sp + 6) - S('local.smoke.texts')) // 6
            self.on[SMOKE_SLOT] = (get(sp + 10), get(sp + 8), GFX_END + 8 * n, 16, 2, 1, 0)
            c['smoke pictures'] += 1
        elif pc == NO_LIFE:
            self.dark = True
            c['the player turned black, no life left'] += 1
        elif pc == SMOKE_OFF:
            self.on.pop(SMOKE_SLOT, None)
        gone = self.under_box(get, sp) if pc == BOX else ()
        # both machines
        mo = bytearray(m.rom + ram)
        so = CSimulator(mo, None)
        for i, v in enumerate(R):
            so.registers[i] = v
        so.run(R[24], stop)
        fl += m.run(ram, R, stop, so.registers[12], t)
        a, b, mo, mb = so.registers, m.sim.registers, bytes(so.memory), m.mem
        skip = 0x28 if pc == TILES else 0           # bits 3 and 5 of F come from the address read (0x38xx, not 0x58xx); no code tests them
        fl += ['register %s: original %02X, build %02X' % (REGNAMES[i], a[i], b[i]) for i in CMP if (a[i] ^ b[i]) & ~(skip if i == 1 else 0)]
        want = bytearray(mo)
        for q, _, new in m.patch.sites:
            want[q:q + len(new)] = new
        lo = min(sp, a[12])
        for x, y in ((ATTR_END, lo - STACK_KEPT), (lo, 65536)):
            if want[x:y] != mb[x:y]:
                bad = [q for q in range(x, y) if want[q] != mb[q]]
                fl.append('memory: %d bytes, first %04X, original %02X, build %02X' % (len(bad), bad[0], want[bad[0]], mb[bad[0]]))
        # the colours: the shadow is the original's; the build's screen differs only where the mover painted
        now, was = mo[ATTR:ATTR_END], self.last[ATTR - RAM:] if self.last else None
        shadow = m.own[SHADOW - PAGE:SHADOW - PAGE + CELLS]
        if pc not in (WIPE, IRQ, SOUND) and self.fresh and shadow != now:
            i = next(i for i in range(CELLS) if shadow[i] != now[i])
            fl.append('shadow: row %d column %d: %02X, original %02X' % (i // 32, i % 32, shadow[i], now[i]))
        if pc == WIPE2:
            self.fresh = True
        before = ram[ATTR - RAM:ATTR_END - RAM]
        diff = {i for i in range(CELLS) if now[i] != before[i]}
        if pc == MOVER and not R_type(ram, R) & 2:
            self.painted |= diff
            c['colour cells painted by the mover, original'] += len(diff)
            c['colour cells painted by the mover, build'] += sum(p != q for p, q in zip(self.colours, m.screen[ATTR - SCREEN:])) if self.colours else 0
        elif pc != BOX:
            self.painted -= {i for i in range(CELLS) if m.screen[ATTR - SCREEN + i] == now[i]}
        self.colours = m.screen[ATTR - SCREEN:]
        off = [i for i in range(CELLS) if self.colours[i] != now[i] and i not in self.painted]
        if off:
            fl.append('colours: %d cells differ that no figure painted, first row %d column %d' % (len(off), off[0] // 32, off[0] % 32))
        # the pixels: the two screens differ by the figures and nothing else
        for k in gone:
            f = self.on.pop(k)
            self.age.setdefault(k, 0)
            c['figures handed back under a box'] += 1
            for r in range(f[1] >> 3, (f[1] + f[3] + 7) >> 3):
                for q in range(f[0] >> 3, min(32, (f[0] >> 3) + f[4])):
                    if self.colours[32 * r + q] != now[32 * r + q]:
                        fl.append('a figure under a box without the original\'s colours')
        x = int.from_bytes(mo[SCREEN:ATTR], 'big') ^ int.from_bytes(m.screen[:ATTR - SCREEN], 'big')
        figures = bytearray(ATTR - SCREEN)
        for k, f in list(self.on.items()) + list(self.black.items()):
            if k != SMOKE_SLOT:
                for q, v in _ink_bytes(self.peek, f[:6]).items():
                    if q < ATTR:
                        figures[q - SCREEN] ^= v
        if x != int.from_bytes(figures, 'big'):
            d = bytes(p ^ q for p, q in zip(x.to_bytes(ATTR - SCREEN, 'big'), figures))
            i = next(i for i, v in enumerate(d) if v)
            fl.append('pixels: %d bytes are neither the game\'s picture nor a figure, first %04X' % (sum(map(bool, d)), SCREEN + i))
        c['screens compared'] += 1
        if pc in (IRQ, SOUND):
            for k, f in self.on.items():        # a figure the original's own colours hide must not stand there as a sprite
                cells = {now[(q >> 11 & 3) * 256 + (q & 255)] for q in _ink_bytes(self.peek, f[:6]) if q < ATTR} if k != SMOKE_SLOT else ()
                if cells and all(v & 7 == v >> 3 & 7 for v in cells):
                    fl.append('a figure on show that the original hides in black')
        # speed and sprites
        if m.nm.nr[7] & 3 != self.speed:
            fl.append('speed not given back')
            m.nm.set_speed(self.speed)
        if m.nm.c['upload into a shown pattern!'] > self.ups:
            fl.append('patterns sent into a sprite on show')
            self.ups = m.nm.c['upload into a shown pattern!']
        if pc in (IRQ, SOUND, WIPE):
            self.age = {}
            got, want = m.sprites(), self.wanted()
            c['sprite sets compared'] += 1
            c['most figures'], c['most sprites'] = max(c['most figures'], len(self.on)), max(c['most sprites'], len(got))
            if got != want:
                fl.append('sprites: %d not wanted, %d missing: %s' % (
                    len(got - want), len(want - got), [q[:4] for q in sorted(want - got)[:2] + sorted(got - want)[:2]]))
        if pc == IRQ and any(16 <= n < 248 for _, n in m.nm.wrote):
            fl.append('a sprite changed while the picture is drawn')
        if pc == MOVER:
            late = int(m.nm.now() - t - (a[25] - R[25]))
            c['T of the mover\'s calls'] += late
        self.last = mo[RAM:ATTR_END]
        return fl, mo

    def frame(self):
        """A frame of the original has ended: a figure noted may wait for one interrupt, not for two."""
        fl = []
        for k in self.age:
            self.age[k] += 1
            if self.age[k] == 3:
                fl.append('a figure waits more than a frame to be shown')
        return fl

    fresh, speed, ups, colours, move, kept, dark = False, 0, 0, None, None, None, False


def R_type(ram, R):
    return ram[(R[6] << 8 | R[7]) + 6 - RAM]


class Follow:
    """Feeds a run of the original (a recording or a forced one) to a Pair, site by site."""

    def __init__(self, patch, collect=0):
        self.patch, self.pair, self.collect = patch, None, collect
        self.c, self.ex, self.states = collections.Counter(), collections.defaultdict(list), collections.defaultdict(list)
        self.until, self.frames, self.came, self.inside = None, 0, collections.Counter(), collections.Counter()

    def fail(self, where, fl):
        for q in fl:
            k = q.split(':')[0][:70] + '!'
            self.c[k] += 1
            if len(self.ex[k]) < 4:
                self.ex[k].append((self.frames, where, q[:200]))

    def on_pc(self, pc, sim):
        if pc in INTERIORS:
            self.inside[pc] += 1
        elif pc in CALLS or pc in JUMPS:
            self.came[pc] += 1
        R = sim.registers
        if self.until:
            if pc == self.until:
                self.until = None
            elif pc != IRQ:
                return
        if pc == LOOP and self.collect and len(self.states[pc]) < self.collect:
            self.states[pc].append((list(R), bytes(sim.memory[RAM:65536])))
        if pc not in SITES:
            return
        if self.until:                              # an interrupt inside a site already run to its end: it is met at the next one
            return
        ram, regs = bytes(sim.memory[RAM:65536]), list(R)
        if self.pair is None:
            get = lambda a: ram[a - RAM]            # noqa: E731
            if not self.patch.extra_banks:
                self.patch.prepare(get)
            self.pair = Pair(self.patch, get)
            self.pair.c = self.c
        fl, after = self.pair.event(pc, ram, regs, regs[25] % 69888)        # not-address: T a frame, 48K
        self.fail(NAMES[pc], fl)
        sp = regs[12]
        if pc in CALLED:
            self.until = pc + 3
        elif pc in ROUTINES:
            self.until = ram[sp - RAM] | ram[sp + 1 - RAM] << 8

    def on_frame(self, *a):
        self.frames += 1
        if self.pair and not self.until:
            self.fail('a frame\'s end', self.pair.frame())


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the RZX (the original); at every site the original and the patched code from the same state.
    -> (Counter, examples, states)."""
    from . import rzx
    f = Follow(patch, collect)
    backs = {a + 3 for a in CALLED}
    returns = _returns(rzx_path)

    def frame_end(sim):
        f.on_frame()
        if progress and f.frames % 1000 == 0:
            progress(f.frames, f.c)
    n, err = rzx.trace(rzx_path, SITES | backs | returns | {LOOP} | set(INTERIORS) | set(CALLS) | set(JUMPS), f.on_pc, stop=stop, on_frame_end=frame_end)
    f.c['frames'] = n
    _interiors(f)
    if err:
        f.c['replay desynchronised!'] += 1
        f.ex['replay'].append((err[:80],))
    return f.c, f.ex, f.states


def _interiors(f):
    """A site's own instructions behind its first byte run as often as the site: more is a jump into it."""
    for a, k in sorted(f.inside.items()):
        site = next(q for q in (a - 1, a - 2) if q in CALLS or q in JUMPS)
        if k > f.came[site]:
            f.c['jumps into a patched site!'] += k - f.came[site]
            f.ex['jumps'].append(('%04X' % a, k, NAMES[site], f.came[site]))


def _call_backs(peek):
    """The addresses behind every CALL of the called routines."""
    out = set()
    for a in range(RAM, 65533):      # not-address: the last three-byte run
        if peek(a) in (0xCD, 0xC4, 0xCC, 0xD4, 0xDC) and _w(peek, a + 1) in ROUTINES:
            out.add(a + 3)
    return out


def _returns(rzx_path):
    from . import rzx
    from skoolkit.snapshot import Snapshot
    snap = next(b.obj for b in rzx.parse_rzx(rzx_path) if isinstance(b.obj, Snapshot))
    return _call_backs(enginekit.peek(snap))


# ---------------------------------------------------------------------------------------------
# what no recording shows: levels, deaths and ends by force
# ---------------------------------------------------------------------------------------------

KEYS = {'S': (0xFD, 2), 'X': (0xFE, 4), 'Z': (0xFE, 2), 'M': (0x7F, 4), 'C': (0xFE, 8), 'Q': (0xFB, 1)}


def _at(x, y, **more):
    """The player put at x, y before he is drawn for the first time."""
    out = {LOW: x, LOW + 1: y}
    if 'parts' in more:
        out[S('local.parts')] = more['parts']
    if 'left' in more:
        out[S('local.lives')] = more['left']
    return out


def _keys(seed, frames):
    import random
    r, out, t = random.Random(seed), [], 40
    while t < frames:
        d = r.choice((10, 25, 60))
        out.append((t, t + d, r.choice('ZXX')))
        if r.random() < .5:
            out.append((t + d // 2, t + d // 2 + 4, 'M'))
        t += d + 1
    return out


# name: level, frames, bytes set at the level's first pass, keys (from, to, key)
FORCED = {
    'odd level ends at the lever': (1, 520, _at(176, 16, parts=7), [(30, 110, 'X'), (330, 340, 'S')]),
    'even level ends at the top': (2, 560, _at(224, 16), [(40, 90, 'X'), (400, 410, 'S')]),
    'a death': (1, 300, _at(150, 88), [(30, 34, 'X')]),
    'the last death under the box': (1, 460, _at(150, 88, left=1), [(30, 34, 'X'), (400, 410, 'S')]),
    'the last level and the end': (66, 900, _at(224, 16), [(40, 90, 'X'), (400, 410, 'S'), (700, 710, 'C')]),
    'barrels': (4, 420, {}, _keys(4, 420)),
}
FORCED.update({'level %d' % n: (n, 110, {}, _keys(n, 110)) for n in range(1, 67, 2)})


def forced(patch, state, name, collect=0):
    """The original from a state of the main loop, sent to a level's start; the build beside it at every site. -> the Follow."""
    from skoolkit.simulator import Simulator
    level, frames, pokes, keys = FORCED[name]
    f = Follow(patch, collect)
    R0, ram = state
    mem = bytearray(65536)
    from .build import rom48
    mem[:RAM], mem[RAM:] = rom48(), ram
    mem[S('local.level.number')] = level
    sim = Simulator(mem, config={'int_active': 0})
    R, ops, held = sim.registers, sim.opcodes, set()
    for i, v in enumerate(R0):
        R[i] = v
    R[24], R[25] = LEVEL, 0

    class Ports:
        def read_port(self, regs, port):
            v = 0xFF
            for k in held:
                row, bit = KEYS[k]
                if not (port >> 8) & (row ^ 0xFF) and not port & 1:
                    v &= ~bit
            return 0 if port & 0xFF == 0x1F else v

        def write_port(self, *a):
            pass
    sim.set_tracer(Ports())
    get = mem.__getitem__
    watch = SITES | {a + 3 for a in CALLED} | _call_backs(get) | {LOOP} | set(INTERIORS) | set(CALLS) | set(JUMPS)
    fresh = True
    for n in range(frames):
        held.clear()
        held.update(k for a, b, k in keys if a <= n < b)
        while R[25] < 69888:                                                # not-address: T a frame, 48K
            pc = R[24]
            if pc in watch:
                if pc == LOOP and fresh:
                    fresh = False
                    for a, v in pokes.items():
                        mem[a] = v
                f.on_pc(pc, sim)
            ops[mem[pc]]()
        R[25] -= 69888                                                      # not-address: the same
        f.on_frame()
        if R[26]:
            if mem[R[24]] == 0x76:
                R[24] = (R[24] + 1) & 0xFFFF
            sim.accept_interrupt(R, mem, 0)
    _interiors(f)
    f.c['frames'] = frames
    return f


def _single(pair, base, pc, regs, mem=None, stack=()):
    """One site entered from a state of the game with these registers and bytes. -> problems"""
    ram, R = bytearray(base[1] if pair.kept is None else pair.kept), list(base[0])
    if pair.last is not None:
        ram[:ATTR_END - RAM] = pair.last
    for a, v in (mem or {}).items():
        ram[a - RAM] = v
    sp = R[12] - 40
    for k, w in enumerate(stack):
        ram[sp + 2 * k - RAM:sp + 2 * k + 2 - RAM] = w.to_bytes(2, 'little')
    R[12], R[24], R[26] = sp, pc, 1
    for i, v in regs.items():
        R[i] = v
    fl, mo = pair.event(pc, bytes(ram), R)
    if mo is not None:
        pair.kept = mo[RAM:]
    return fl


def every_picture(patch, base, speed=0):
    """Every picture in the place it belongs to, at each x AND 7, on show at an interrupt, moved, taken off."""
    get = lambda a: base[1][a - RAM]        # noqa: E731
    if not patch.extra_banks:
        patch.prepare(get)
    pair, fl = Pair(patch, get), []
    pair.speed = speed
    pair.m.nm.set_speed(speed)
    fl += _single(pair, base, WIPE, {}, stack=(hwaddr.SCREEN_SIZE, 0, SCREEN))
    fl += _single(pair, base, WIPE2, {}, stack=(hwaddr.ATTR_SIZE, 7, ATTR))
    n = 0
    for a, (kind, w, h, _) in sorted(pair.pics.items()):
        if kind == 'smoke':
            continue
        k = 0 if kind == 'player' else 1 + n % 14
        rec = LOW + RECLEN * k if k < 8 else HIGH + RECLEN * (k - 8)
        for s in list(range(0, 8, 1 if kind == 'barrel' else 2)) + ([254] if kind != 'barrel' else []):       # 254: leaving on the left
            n += 1
            x, y = s if s > 7 else (n * 13 & 0xF8) % (256 - 8 * w - 8) + s, n * 29 % (184 - h)
            colour = 0 if kind == 'player' else 64 | 1 + n % 7
            put = bytes([x, y, a & 255, a >> 8, h, w, kind == 'barrel', h, colour])
            old = pair.on.get(PLAYER_SLOT if k == 0 else k - 1)
            was = bytes([old[0], old[1], old[2] & 255, old[2] >> 8, old[3], old[4], old[5], old[3]]) if old else bytes(8)
            fl += _single(pair, base, MOVER, {6: rec >> 8, 7: rec & 255}, dict(enumerate(put + was + b'\x07', rec)))
            fl += _single(pair, base, IRQ, {})
        fl += _single(pair, base, MOVER, {6: rec >> 8, 7: rec & 255}, dict(enumerate(bytes([0, 0, 0, 0, 0, 0, 0, 0, 0]) + put[:8] + b'\x07', rec)))
        fl += _single(pair, base, IRQ, {})
    return fl, pair


def logic_reads(patch, base):
    """The floor and wall tests with creatures' colour boxes on every cell round the player: they read the original's colours."""
    get = lambda a: base[1][a - RAM]        # noqa: E731
    if not patch.extra_banks:
        patch.prepare(get)
    pair, fl = Pair(patch, get), []
    fl += _single(pair, base, WIPE, {}, stack=(hwaddr.SCREEN_SIZE, 0, SCREEN))
    fl += _single(pair, base, WIPE2, {}, stack=(hwaddr.ATTR_SIZE, 7, ATTR))
    for k in range(5):
        rec = LOW + RECLEN * (k + 1)
        put = bytes([84, 72 + 8 * k, CREATURES + 32 & 255, CREATURES + 32 >> 8, 8, 3, 0, 8, 66 + k])
        fl += _single(pair, base, MOVER, {6: rec >> 8, 7: rec & 255}, dict(enumerate(put + bytes(8) + b'\x07', rec)))
    for y in (80, 88, 96):
        fl += _single(pair, base, TILES, {}, {LOW: 88, LOW + 1: y}, (LOOP,))
    return fl


def noises(patch, base):
    """The library's 16 sounds, the original on its ROM, the build on a ROM of other bytes: every OUT at the same time."""
    from skoolkit import CSimulator
    from .build import rom48

    class Outs:
        def __init__(self):
            self.log = []

        def read_port(self, regs, port, *more):
            return 0xFF

        def write_port(self, regs, port, value, *more):
            self.log.append((regs[25], port & 0xFF, value))
    fl = []
    for call in (S('local.sounds.low'), S('local.sounds.high')):
        for n in range(8):
            logs = []
            for build in (False, True):
                m = bytearray((bytes(b ^ 0x55 for b in rom48()) if build else rom48()) + base[1])
                if build:
                    m[ROMCOPY:ROMCOPY + 256] = patch.page[ROMCOPY - PAGE:ROMCOPY - PAGE + 256]
                    for a, _, new in patch.sites:
                        if a in NOISE:
                            m[a] = new[0]
                sim, outs = CSimulator(m, None), Outs()
                R, sp = sim.registers, base[0][12] - 40
                for i, v in enumerate(base[0]):
                    R[i] = v
                m2 = sim.memory
                m2[sp], m2[sp + 1], m2[sp + 2], m2[sp + 3] = LOOP & 255, LOOP >> 8, n, 0
                R[12], R[24], R[25] = sp, call, 0
                sim.set_tracer(outs)
                sim.run(call, LOOP)
                logs.append((outs.log, R[25]))
            if logs[0] != logs[1] or not logs[0][0]:
                fl.append('sound %04X %d: %d outputs, build %d' % (call, n, len(logs[0][0]), len(logs[1][0])))
    return fl


def unit_tests(patch, states, names=None, pictures_too=True):
    """What the recordings do not reach. -> Counter, failures end in '!'"""
    u = collections.Counter()
    base = next(iter(states.get(LOOP, [])), None)
    if base is None:
        u['no state of play: nothing tried!'] += 1
        return u
    if pictures_too:
        for speed in range(4):
            fl, pair = every_picture(patch, base, speed)
            u['every picture at speed %d %s' % (speed, 'ok' if not fl else 'FAIL!')] += 1
            if fl:
                u['why every picture: ' + fl[0][:160]] += 1
            u['figures drawn'] += pair.c['at local.mover.call']
    fl = noises(patch, base)
    u['16 sounds on a ROM of other bytes %s' % ('ok' if not fl else 'FAIL!')] += 1
    if fl:
        u['why sounds: ' + '; '.join(fl)[:160]] += 1
    fl = logic_reads(patch, base)
    u['colours read round the player %s' % ('ok' if not fl else 'FAIL!')] += 1
    if fl:
        u['why colours read: ' + fl[0][:160]] += 1
    for name in names or FORCED:
        f = forced(patch, base, name)
        bad = [k for k in f.c if k.endswith('!')]
        if name == 'a death' and f.c['smoke pictures'] != 5:
            bad.append('no death!')
        if ('ends' in name or 'box' in name or 'end' in name.split()) and not (f.c['at local.box.start'] and f.c['figures handed back under a box'] and f.c['at local.wipe.pixels'] > 1):
            bad.append('the end was not reached!')
        u['%s %s' % (name if not name.startswith('level') else 'levels 1-65 by force', 'ok' if not bad else 'FAIL!')] += 1
        for k in bad[:2]:
            u['why %s: %s %s' % (name, k, str(f.ex.get(k, ''))[:160])] += 1
        for k in ('screens compared', 'sprite sets compared', 'figures handed back under a box', 'smoke pictures'):
            u[k] += f.c[k]
        u['frames by force'] += f.c['frames']
    return u


def _code(sym, new, plus=0):
    def f(p):
        q = copy.deepcopy(p)
        b = bytearray(q.code)
        a = q.syms[sym] - PAGE + plus
        b[a:a + len(new)] = new
        q.code, q.extra_banks = bytes(b), {}
        return q
    return f


def _site(a):
    def f(p):
        q = copy.deepcopy(p)
        q.sites = [s for s in q.sites if s[0] != a]
        return q
    return f


END1, DEATH, OVER = 'odd level ends at the lever', 'a death', 'the last death under the box'
NEGATIVES = {
    'a store of the mover left in': (_site(STORES[0]), DEATH),
    'the logic reads the screen\'s colours': (_site(SHADOWED[1]), DEATH),
    'the colour boxes go on the screen': (_site(SHADOWED[0]), DEATH),
    'no frame interrupt shows the figures': (_code('commit', b'\xC9'), DEATH),
    'the sprites stay when the screen is cleared': (_site(WIPE), OVER),
    'the smoke without sprites': (_site(SMOKE_ON), DEATH),
    'no figure goes back under a box': (_code('under', b'\xC9'), OVER),
    'the player without a life stays on show': (_site(NO_LIFE), OVER),
    'a printed colour misses the shadow': (_site(S('local.tile.colour_at')), DEATH),
    'the monster in the tank without its colours': (_code('scenery', b'\xC9'), END1),
    'a sound reads the machine\'s own ROM': (_site(NOISE[0]), DEATH),
    'the speed not given back': (_code('e_slow', b'\x3E\x03\x00'), DEATH),
}


def negative_patches(patch):
    return [(n, f(patch), case) for n, (f, case) in NEGATIVES.items()]


# ---------------------------------------------------------------------------------------------
# auto
# ---------------------------------------------------------------------------------------------

def _verify_rec(patch, r, quick, say, first):
    c, ex, states = verify(patch, r, stop=quick, collect=1)
    fails = {k: v for k, v in c.items() if k.endswith('!')}
    if not c['at local.mover.call'] or not c['sprite sets compared']:
        fails['no figure reached: nothing verified'] = 1
    u = unit_tests(patch, states) if first else {}
    why = [k[4:] for k in u if k.startswith('why ')]
    u = {k: v for k, v in u.items() if not k.startswith('why ')}
    fails.update({k: v for k, v in u.items() if k.endswith('!')})
    if first:
        f = forced(patch, states[LOOP][0], END1)
        o, b = 'colour cells painted by the mover, original', 'colour cells painted by the mover, build'
        visiblecheck.report(runchecks.RUN, 'the screen\'s colour cells changed by each move of a figure, in the original and in the build',
                            c[o] + f.c[o], c[b] + f.c[b], c[o] + f.c[o])
        outcome = {}
        for n, q, case in negative_patches(patch):
            outcome[n] = any(k.endswith('!') for k in unit_tests(q, states, [case], False))
        clean = not fails
        runchecks.negatives(runchecks.RUN, outcome if clean else {k: None for k in outcome},
                            why='' if clean else 'the build itself fails its verify: the controls do not count')
        missed = [k for k, v in outcome.items() if not v]
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Negative  : %d of %d caught' % (len(outcome) - len(missed), len(outcome)))
        say('Unit      : %s' % ', '.join('%s %d' % (k, v) for k, v in sorted(u.items())))
    for w in why[:5]:
        say('            %s' % w)
    say('Verify    : %s  %d frames, %d moves of figures, %d screens and %d sprite sets compared, at most %d figures and %d sprites; colour cells '
        'painted by moves: original %d, build %d -> %s' % (
            os.path.basename(r), c['frames'], c['at local.mover.call'], c['screens compared'], c['sprite sets compared'], c['most figures'], c['most sprites'],
            c['colour cells painted by the mover, original'], c['colour cells painted by the mover, build'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
    if c['at local.mover.call']:
        say('            T a move takes against the original\'s without contention: mean %d' % (c['T of the mover\'s calls'] // c['at local.mover.call']))
    for k, v in ex.items():
        say('            %s: %s' % (k, str(v)[:220]))
    return not fails


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : frank_n_stein_re_booted (the one mover runs on without its pixels; its records shown as sprites, its colours in a shadow)')
    ok, patch = build(z80, out, name, say)
    outs = {'default': name + '_sprites.nex', 'plain': name + '.nex', 
            'toggles': dict(figoutline.toggle(name + '_nooutline.nex'), **seethrough.toggle(name + '_seethrough.nex'))}
    json.dump(outs, open(os.path.join(out, name + '_outputs.json'), 'w'), indent=1)
    for i, r in enumerate(list(a.rzx or [])):
        ok = _verify_rec(patch, r, getattr(a, 'quick', None), say, i == 0) and ok
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
