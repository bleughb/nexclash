"""Bubble Bobble (Firebird 1987, 128K): every moving figure becomes 4-bit hardware sprites in front of the ULA, which
keeps every write of the original: the figure engine's (paths A, A', D, in the interrupt handler) and the main loop's
objects, OR figures and 32 x 32 items (paths B, C, E, interrupts on). Two looks: one colour a kind (the plain build)
and the owner's painting (Enhanced colours, nexclash/bubble_bobble_art.py). Facts, design and results:
games/bubble_bobble.md; hooks: asm/bubble_bobble_hooks.asm (profile docs/profiles/bubble_bobble.json,
`python tools/asm2profile.py bubble_bobble`).

Verification (verify): the original and the patched machine replay the RZX side by side, one game instruction each;
hook code runs uncounted, a site's JP counts as the instructions it replaces. After every hook the registers (R
included) and the PC must equal the original's after the displaced instructions; at every frame end all RAM (the
patch sites aside) and the registers. Each path A draw is run again on a blank and on a filled screen (the original
code, from the draw's own state): its ink, black and transparent pixels are the truth the figure's sprites must show,
in its kind's palette bank. At frame ends the path A sprite layer must be the figures drawn and not erased since.
"""
import collections
import hashlib
import json
import os

from .hooklib import CMP_R
from . import bubble_bobble_art as ART

RECORD = 'bubble_bobble'
_HERE = os.path.dirname(os.path.abspath(__file__))
CMP = CMP_R

ALT_PAGE = 24                   # the alt ROM image's 0x2000-0x3FFF copy source (bank 12 low)
HP = 26                         # the hook page, MMU slot 0 while a hook runs (bank 13 low)
ROM_ORG = 0x2300                # 0x2000-0x22FF stay Sinclair's (the tape's loader prints colour codes through 0x2211-0x2272)
TAIL_ADDR = 0x9644              # the stack space below its low-water mark (scan: untouched or write-first in all three recordings)
NENT = 26
SPR_A = 64
NFIG = 22                       # structs 0xFD80 + 10k (k 0-8), 0xFED8 + 10j (j 0-11), 37456
FLAG = 0x7F
RPAGE, SPAGE, BPAGE = 28, 30, 37      # store pages: resident patterns (28-29), Enhanced images (30-36), box table (37-39)
STORE_BANKS = range(14, 20)
NML = 41                        # main-loop sprites: B 0-31, C 32-36, E 37-40
N_BT_ = 28                      # B table entries (the asm's N_BT)
CSPR = ((0x5B00, 32), (0x5B0A, 33), (49246, 34), (0xFDEE, 35), (0xFDF8, 36))     # C structs (IY) -> sprite
ESPR = 37

# hook page layout (asm)
V_CNT, V_UNK, V_MODE, V_UNP = 0x0012, 0x0014, 0x0016, 0x001B
BUCKET, RECS = 0x0B00, 0x0D00
PALMAG, PAL, FIDX, FIG = 0x0020, 0x0100, 0x0200, 0x0300
KHLO, KHHI, MUTT, CONV, KHB = 0x0500, 0x0600, 0x0700, 0x0800, 0x0A00
MAGIC = b'BBPAL1'

# Sites: address -> (original bytes, hook symbol, resume address)
SITES = {
    42496: ('fd7e05', 'e_draw', 42499),        # path A draw: LD A,(IY+5)
    42081: ('fd7e02', 'e_erase', 42084),       # path A erase: LD A,(IY+2)
    36210: ('f3f5c5', 'e_isr', 36213),         # the handler's entry: DI / PUSH AF / PUSH BC
    32539: ('210396', 'e_round', 32542),       # the round change: LD HL,38403
    38891: ('210040', 'e_cls', 38894),         # the screen clear: LD HL,16384
    47591: ('dd210000', 'e_wide', 47595),      # path A': the wide plotter (slots 34-45): LD IX,0
    41583: ('fd7e06', 'e_dvar', 41586),        # path D: the OR plot over an enemy struct: LD A,(IY+6)
    37235: ('fd215092', 'e_baron', 37239),     # the Baron removed (erase 41748, interrupts off): LD IY,37456
    41670: ('320ca3', 'e_bdraw', 41673),       # path B: an object stored (main loop): LD (41740),A
    41685: ('fd7e06', 'e_cdraw', 41688),       # path C: an OR figure (main loop): LD A,(IY+6)
    41748: ('fd7e05', 'e_xerase', 41751),      # a B object or C figure erased: LD A,(IY+5)
    43204: ('3a39a8', 'e_edraw', 43207),       # path E: the 32 x 32 blit (main loop): LD A,(43065)
    43482: ('3a39a8', 'e_eerase', 43485),      # path E removed (the item's or boss's 4-row restore): LD A,(43065)
    43474: ('3239a8', 'e_ecoll', 43477),       # path E collected (the giant item; interrupts off): LD (43065),A
}
MAIN = (32539, 38891, 41670, 41685, 41748, 43204, 43482, 43474)    # main-loop hooks: interrupts on, no page, no stack
MAPPED = {a for a in SITES if a not in MAIN}                  # hooks that map the page: interrupts must be off
# registers a main-loop hook may leave changed: the routine sets them before it reads them (the verify proves it
# per call: dead_probe; skoolkit indices A 0, F 1, B 2, C 3, D 4, E 5, H 6, L 7
DEADREGS = {41670: (2, 4, 5, 6, 7), 41685: (1, 2, 4, 5, 6, 7), 41748: (1, 2, 3, 4, 5, 6, 7), 43204: (1, 2, 3, 6, 7),
        43482: (1, 2, 3, 4, 5, 6, 7)}
INTERIORS = tuple(a + k for a, (old, _, _) in SITES.items() for k in range(1, len(old) // 2))

# Kinds (the one-colour look): palette bank, name, graphics (base addresses as the structs hold them), colour (8-bit
# RRRGGGBB): the most frequent colour other than black of the kind's figures in the owner's painting (the arcade's
# main colour, owner 2026-11-30); figure 1 (Bob) takes bank 2 for the players' graphics.
KINDS = [
    (1, 'Bub', (0xD7C0, 0xD920, 0xDA80, 0xDBE0, 0xDD40, 0xDEA0, 0xC6C0, 0xD300), 0x54),
    (2, 'Bob', (), 0x33),
    (3, 'Zen-chan', (0x5B80, 0xC100), 0xB7),
    (4, 'Mighta', (0xD040, 0xD1A0), 0xFF),
    (5, 'Monsta', (0xCD80, 0xCEE0), 0x86),
    (6, 'Pulpul', (0xC260,), 0xF2),
    (7, 'Banebou', (0xC3C0, 0xC520), 0xF0),
    (8, 'Hidegons', (0xD500, 0xD660), 0xB7),
    (9, 'Drunk', (0xCAC0, 0xCC20), 0xFF),
    (10, 'Invader', (0xC680,), 0xB7),
    (11, 'Baron von Blubba', (0xFF50, 0xC700), 0xDB),
    (12, 'Defeated enemy', (), 0x4E),          # path D (C700, D340, D360 through 41583): every OR plot
    (13, 'Bubble', (0xC780, 0xC900), 0xBD),
    (14, 'Letter bubble', (0xD380,), 0x54),
]
# The one-colour look of the main-loop figures (paths B, C, E), by the painting's group, the same rule; the pop
# lettering and burst ring are painted black lines only: white.
PLAIN = {'Yellow sweet': 0xFE, 'Pink sweet': 0xEE, 'Teapot': 0xE9, 'Rose cane': 0xF6, 'Copper cane': 0xF9,
         'Gold cane': 0xFE, 'Umbrella': 0xF9, 'Blue cross': 0xBF, 'Gold cross': 0xFE, 'Red cross': 0xF1, 'Heart': 0xEE,
         'Clock': 0xFA, 'Potion flask (pink)': 0xFA, 'Potion flask (blue)': 0xBF, 'Speed shoe': 0x37,
         'Jeweled ring': 0xF6, 'Banana': 0xF8, 'Peach': 0xF4, 'Ice lolly': 0x54, 'French fries': 0xE9,
         'Hamburger': 0xF5, 'Slice of cake': 0xFA, 'Bowl of noodles': 0xE9, 'Iced pastry': 0xFA, 'Round fruit': 0xF4,
         'Diamond': 0xBF, 'Crown': 0xF9, 'Trophy': 0xF9, 'Rolling rock': 0xF5, 'Fireball': 0xFE, 'Thrown bottle': 0xF9,
         'Invader beam': 0x66, 'Pop lettering': 0xFF, 'Burst ring': 0xFF, 'Lightning bolt': 0xFE, 'Giant diamond': 0x8B,
         'Giant orange': 0xF4, 'Super Drunk': 0x54}
COLOURS = 'docs/profiles/bubble_bobble_colours.json'      # the painting read back: the Enhanced look's default map
RECOLOUR = {'game': RECORD, 'output': 'enhanced', 'colours': COLOURS, 'clear': True,
            'note': 'Bubble Bobble Enhanced colours: the owner\'s painting (2026-11-30) read back; keys as '
                    'nexclash/bubble_bobble_art.py KEYS'}
DEAD = 12
UNKNOWN = 0xFF                  # bank 0, index 2: a graphic no kind lists (white; the verify counts them)
MUTABLE = ((0xD380, 0xD500), (0xFF50, 0xFFB0))    # copies the game rewrites (games/bubble_bobble.md "Patterns")


def _profile_path():
    return os.path.join(_HERE, '..', 'docs', 'profiles', RECORD + '.json')


def load_profile():
    return json.load(open(_profile_path()))


def is_bubble_bobble(snap):
    """128K and the profile's signature bytes (z80tonex.Z80Snapshot or SkoolKit's Snapshot)."""
    try:
        sig = load_profile()['signature']
    except (OSError, ValueError, KeyError):
        return False
    if not getattr(snap, 'is128', getattr(snap, 'machine', '') == '128K'):
        return False
    mem = _addr_reader(snap)
    for a, hx in sig.items():
        a = int(a, 16)
        want = bytes.fromhex(hx)
        if bytes(mem(a + k) for k in range(len(want))) != want:
            return False
    return True


def _addr_reader(snap):
    if hasattr(snap, 'banks') and isinstance(snap.banks, (list, dict)) and not hasattr(snap, 'ram'):
        o7 = getattr(snap, 'port7ffd', None)
        if o7 is None:
            o7 = getattr(snap, 'out7ffd', 0)
        banks = snap.banks
        top = o7 & 7

        def get(a):
            if a < 0x8000:
                return banks[5][a - 0x4000]
            if a < 0xC000:
                return banks[2][a - 0x8000]
            return banks[top][a - 0xC000]
        return get
    from .simrun import addr_view
    m = addr_view(snap)
    return lambda a: m[a]


def bank_of(graphic, figure=0, path='A'):
    """Palette bank of a draw (the asm's kind_of + the Bob rule; path D: DEAD), 0 when the graphic is in no kind."""
    if path == 'D':
        return DEAD
    for bank, _, graphics, _ in KINDS:
        if graphic in graphics:
            return 2 if bank == 1 and figure == 1 else bank
    return 0


def figure_of(iy):
    """Path A figure of a struct address (the asm's fig_of), None for any other."""
    if iy == 37456:
        return NFIG - 1
    d = iy - 0xFD80
    if 0 <= d <= 80 and d % 10 == 0:
        return d // 10                          # 0xFD80 + 10k: Bub, Bob, enemies 2-8
    if 344 <= d <= 454 and (d - 344) % 10 == 0:
        return 9 + (d - 344) // 10              # 0xFED8 + 10j: the wide plotter's twelve
    return None


def conv_table():
    """(mask nibble << 4 | data nibble) -> two pattern bytes (pixels 0-1, 2-3): data 1 = 2, mask 0 = 1, else 0."""
    out = bytearray(512)
    for i in range(256):
        m, d = i >> 4, i & 15
        px = []
        for b in (8, 4, 2, 1):
            px.append(2 if d & b else (0 if m & b else 1))
        out[i] = px[0] << 4 | px[1]
        out[256 + i] = px[2] << 4 | px[3]
    return bytes(out)


def plain_colours():
    """The one-colour look's colours for bubble_bobble_art.Look: the kinds' (by bank) and the main-loop groups'."""
    out = {'bank %d' % bank: c for bank, _, _, c in KINDS}
    out['bank 0'] = UNKNOWN
    out['bank %d' % ART.FALLBACK] = 0xFF
    out.update(PLAIN)
    return out


# ------------------------------------------------------------------------------------------- inputs: the painting

_TABLE = {}


def load_table(ref_dir):
    """The box table (bubble_bobble_art.box_table) from the painting layout in the reference folder; kept for every
    patch made after (BubblePatch's default)."""
    path = os.path.join(ref_dir, ART.LAYOUT)
    lay = ART.load_layout(path)
    boxes, groups = ART.boxes_from_layout(lay)
    ART.check_layout(lay, boxes)
    _TABLE['table'] = ART.box_table(boxes, groups, ART.palettes_of(lay))
    _TABLE['dir'] = ref_dir
    return _TABLE['table']


def default_table():
    if 'table' not in _TABLE:
        raise ValueError('Bubble Bobble: the painting layout is not loaded (load_table(REFERENCE_DIR))')
    return _TABLE['table']


def load_colours():
    """The Enhanced look's colour map (the build default, or $NEXCLASH_COLOURS)."""
    from . import coloursheet as cs
    from .recolour import build_colours_path
    p = build_colours_path(os.path.join(_HERE, '..', COLOURS))
    return cs.load(p) if os.path.exists(p) else {}


def directory(look):
    """The hook page's Enhanced directory: (bucket heads 512 bytes, records + check bytes from RECS, store pages)."""
    heads = [0] * 256
    recs = bytearray()
    checks = []
    store = bytearray()
    places = []
    for i, mode, var, data in look.records:
        size = len(data)
        at = len(store)
        if at // 8192 != (at + size - 1) // 8192:
            store += bytes(8192 - at % 8192)
            at = len(store)
        store += data
        places.append((SPAGE + at // 8192, (at % 8192) // 128))
    keyed = collections.Counter((look.boxes[i]['copy'], mode, var) for i, mode, var, _ in look.records)
    chk_at = RECS + 12 * len(look.records)
    for n, ((i, mode, var, data), (page, off)) in enumerate(zip(look.records, places)):
        b = look.boxes[i]
        clen, cptr = 0, 0
        if keyed[(b['copy'], mode, var)] > 1:          # one copy, several images (the Baron's poses): its bytes
            clen, cptr = len(b['raw']), chk_at
            checks.append(b['raw'])
            chk_at += len(b['raw'])
        addr = RECS + 12 * n
        h = (b['copy'] >> 4) & 255
        nxt = heads[h]
        heads[h] = addr
        recs += bytes([b['copy'] & 255, b['copy'] >> 8, mode, var, page, off, look.bank[b['group']] << 4, clen,
                       cptr & 255, cptr >> 8, nxt & 255, nxt >> 8])
    body = bytes(recs) + b''.join(checks)
    if RECS + len(body) > 0x1E00:
        raise ValueError('the Enhanced directory reaches the hook stack')
    if len(store) > (BPAGE - SPAGE) * 8192:
        raise ValueError('the Enhanced images need %d bytes: more than the store pages' % len(store))
    return b''.join(bytes([x & 255, x >> 8]) for x in heads), body, bytes(store)


def hook_page(look=None):
    """The hook page (8K at MMU slot 0 while a hook runs) as the build starts it; look = a bubble_bobble_art.Look
    (None: the one-colour look's palette from KINDS alone, no main-loop figures)."""
    pg = bytearray(8192)
    pg[PALMAG:PALMAG + len(MAGIC)] = MAGIC
    if look is not None:
        pg[PAL:PAL + 256] = look.palette
    fidx = bytearray([0xFF]) * 256
    for d in list(range(0, 81, 10)) + list(range(344, 455, 10)):
        fidx[d >> 1] = figure_of(0xFD80 + d)
    pg[FIDX:FIDX + 256] = fidx
    pg[FIG:FIG + NFIG] = bytes([0xFF]) * NFIG
    for bank, _, graphics, _ in KINDS:
        for g in graphics:
            i = (g >> 5) & 255
            if pg[KHHI + i]:
                raise ValueError('kind hash collision at %04X' % g)
            pg[KHLO + i], pg[KHHI + i], pg[KHB + i] = g & 255, g >> 8, bank << 4
    mt = bytearray()
    for lo, hi in MUTABLE:
        mt += bytes([lo & 255, lo >> 8, hi & 255, hi >> 8])
    mt += b'\0\0'
    pg[MUTT:MUTT + len(mt)] = mt
    pg[CONV:CONV + 512] = conv_table()
    if look is not None and look.enhanced:
        heads, body, _ = directory(look)
        pg[V_MODE] = 1
        pg[BUCKET:BUCKET + 512] = heads
        pg[RECS:RECS + len(body)] = body
    return bytes(pg)


def store_banks(look, table):
    """Banks 14-19 (pages 28-39): the resident patterns, the Enhanced images, the box table."""
    pages = bytearray(12 * 8192)
    pages[0:len(look.resident)] = look.resident
    if look.enhanced:
        _, _, store = directory(look)
        at = (SPAGE - RPAGE) * 8192
        pages[at:at + len(store)] = store
    at = (BPAGE - RPAGE) * 8192
    if len(table) > (40 - BPAGE) * 8192:
        raise ValueError('the box table does not fit its pages')
    pages[at:at + len(table)] = table
    return {14 + k: bytes(pages[k * 16384:(k + 1) * 16384]) for k in range(6)}


def rom_tables(look, syms):
    """{alt ROM address: bytes} of the main-loop tables (BTAB, CSPR, CGTAB, ETAB)."""
    bt = bytearray()
    for e in look.btab:
        g, p, k, _ = e
        bt += bytes([g & 255, g >> 8, p, k << 4])
    cs_ = b''.join(bytes([iy & 255, iy >> 8, n]) for iy, n in CSPR) + b'\0\0\0'
    cg = bytearray()
    for g in ART.C_GRAPHICS:
        p, k, _ = look.ctab[g]
        cg += bytes([g & 255, g >> 8, p, k << 4])
    cg += b'\0\0\0\0'
    et = bytearray()
    for src, sm, p, k, _ in look.etab:
        et += bytes([src & 255, src >> 8, sm, p, k << 4])
    et += b'\0' * 5
    out = {syms['BTAB']: bytes(bt), syms['CSPR']: cs_, syms['CGTAB']: bytes(cg), syms['ETAB']: bytes(et)}
    if len(bt) > 112 or len(cs_) > 18 or len(cg) > 64 or len(et) > 45:
        raise ValueError('a main-loop table outgrew its space')
    return out


class BubblePatch:
    name = 'Bubble Bobble figures -> hardware sprites over the original ULA (alt ROM hooks, page 26 at slot 0)'

    def __init__(self, prof=None, rom_code=None, look='plain', cmap=None, table=None, page=None):
        from . import z80tonex as zt
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.table = table if table is not None else default_table()
        if look == 'enhanced':
            self.look = ART.Look(self.table, cmap if cmap is not None else load_colours())
        else:
            self.look = ART.Look(self.table, plain=plain_colours())
        code = bytearray(rom_code if rom_code is not None else bytes.fromhex(h['rom']))
        if rom_code is None:
            for at, data in rom_tables(self.look, self.syms).items():
                code[at - ROM_ORG:at - ROM_ORG + len(data)] = data
        self.rom_code = bytes(code)
        self.stub_extra = bytes.fromhex(h['setup'])
        self.setup_call = 0xD000
        self.hook_page_data = b''
        self.uses_printer_buffer = False
        self.keep_printer_buffer = True     # the game's graphic at 0x5B80 (NEXLOAD writes 0x5B00-0x5BFF)
        self.tail_addr = TAIL_ADDR
        self.regblock = ROM_ORG + len(self.rom_code)
        if self.regblock != self.syms['rom_end']:
            raise ValueError('hook code length differs from the profile symbols')
        if self.regblock + 20 > 0x3D00:
            raise ValueError('hooks reach the font at 0x3D00')
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        pg = bytearray(zt.rom48()[0x2000:0x4000])
        pg[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        self.page = pg
        self.hpage = bytearray(page if page is not None else hook_page(self.look))
        self.store = store_banks(self.look, self.table)
        self.sites = [(a, bytes.fromhex(old), b'\xC3' + self.syms[sym].to_bytes(2, 'little'))
                      for a, (old, sym, _) in SITES.items()]
        self._banks()

    def pages(self):
        """{Next page: 8K} of the store (what MMU slot 2 maps in a copy)."""
        out = {}
        for b, data in self.store.items():
            out[2 * b], out[2 * b + 1] = data[:8192], data[8192:]
        return out

    def _banks(self):
        self.extra_banks = {12: bytes(self.page) + bytes(8192), 13: bytes(self.hpage) + bytes(8192)}
        self.extra_banks.update(self.store)

    def apply(self, snap):
        from . import z80tonex as zt
        if not snap.is128 or snap.port7ffd & 0x17 != 0x10:
            raise ValueError('Bubble Bobble patch expects the 128K game (7FFD: ROM 1, bank 0)')
        ram = {5: bytearray(snap.banks[5]), 2: bytearray(snap.banks[2]), 0: bytearray(snap.banks[0])}

        def where(a):
            return (5, a - 0x4000) if a < 0x8000 else ((2, a - 0x8000) if a < 0xC000 else (0, a - 0xC000))
        for a, old, new in self.sites:
            for k in range(len(old)):
                b, o = where(a + k)
                if ram[b][o] != old[k]:
                    raise ValueError('unexpected code at %d (0x%04X)' % (a + k, a + k))
            for k, v in enumerate(new):
                b, o = where(a + k)
                ram[b][o] = v
        regs = zt.build_tail(snap, 0x8000, self.slot1, True)[3]
        self.page[self.regblock - 0x2000:self.regblock - 0x2000 + len(regs)] = regs
        self._banks()
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[5]), bytes(ram[2]), bytes(ram[0])

    def rom_image(self):
        """Alt ROM image 1 as the game sees it (Sinclair's ROM + the build's bytes)."""
        from .nextboot import alt_image
        return bytes(alt_image(self))


def build(z80, out, look='plain', cmap=None):
    from . import z80tonex as zt
    patch = BubblePatch(look=look, cmap=cmap)
    res = zt.convert(str(z80), str(out), patch=patch, quiet=True, keep_printer_buffer=True)
    with open(out, 'rb') as f:
        data = f.read()
    with open(out, 'wb') as f:
        f.write(zt.automap_off(data))
    return patch, res


def build_plain(z80, out):
    from . import z80tonex as zt
    zt.convert(str(z80), str(out), quiet=True, keep_printer_buffer=True, tail_req=TAIL_ADDR)
    with open(out, 'rb') as f:
        data = f.read()
    with open(out, 'wb') as f:
        f.write(zt.automap_off(data))


# ------------------------------------------------------------------------------------------- recolour

def _store_of(nex):
    from .recolour import banks
    bk = banks(nex)
    if any(b not in bk for b in list(STORE_BANKS) + [12, 13]):
        raise ValueError('not a Bubble Bobble sprite build: no store banks')
    return bk


def nex_peek(nex):
    """The build's box table as the identity reads it: peek(i) = its byte i."""
    bk = _store_of(nex)
    raw = b''.join(bk[b] for b in STORE_BANKS)[(BPAGE - RPAGE) * 8192:]
    return lambda i: raw[i] if 0 <= i < len(raw) else 0


def _table_of(nex):
    bk = _store_of(nex)
    raw = b''.join(bk[b] for b in STORE_BANKS)[(BPAGE - RPAGE) * 8192:]
    boxes, groups, palettes = ART.parse_box_table(raw)
    return ART.box_table(boxes, groups, palettes), bk


def colour_identity(peek):
    raw = bytes(peek(i) for i in range(3 * 8192))
    boxes, groups, palettes = ART.parse_box_table(raw)
    return ART.identity(ART.box_table(boxes, groups, palettes))


def recolour(nex, cmap):
    """The Enhanced build with cmap's colours, from either look's build: the hook page (palette, directory, mode) and
    the store banks rewritten; the game's banks, the hook code and its tables untouched (checked)."""
    from .recolour import splice
    table, bk = _table_of(nex)
    prof = load_profile()
    rom = bytes.fromhex(prof['hooks']['rom'])
    syms = {k: int(v, 16) for k, v in prof['hooks']['syms'].items()}
    code = bk[12][ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(rom)]
    tabs = set()
    for name in ('BTAB', 'CSPR', 'CGTAB', 'ETAB'):
        tabs.update(range(syms[name] - ROM_ORG, syms[name] - ROM_ORG + 112))
    if any(code[i] != rom[i] for i in range(len(rom)) if i not in tabs):
        raise ValueError('not this Bubble Bobble build: its hook code differs from the profile')
    look = ART.Look(table, {k: v for k, v in cmap.items() if k != 'palette'})
    hp = bytearray(bk[13])
    old = bytes(hp[:8192])
    if old[PALMAG:PALMAG + len(MAGIC)] != MAGIC:
        raise ValueError('not a Bubble Bobble sprite build: no hook page')
    new = bytearray(hook_page(look))
    new[V_MODE] = 1
    hp[:8192] = new
    out = {13: bytes(hp)}
    out.update(store_banks(look, table))
    res, changed = splice(nex, out)
    return res, {'banks changed': changed}
def md5(path):
    with open(path, 'rb') as f:
        return hashlib.md5(f.read()).hexdigest()


# ------------------------------------------------------------------------------------------- the two machines

class NextState:
    """The Next as the hooks see it: NextRegs (0x243B / 0x253B, NEXTREG), sprite attributes and patterns."""

    def __init__(self):
        self.nr = {0x07: 0, 0x50: 0xFF, 0x52: 10, FLAG: 0}
        self.sel = 0
        self.attr = [[0, 0, 0, 0, 0] for _ in range(128)]
        self.pat = bytearray(16384)
        self.pidx = 0
        self.aidx = self.abyte = 0
        self.nidx = 0                   # NR 0x34's sprite index: its own (no lockstep with port 0x303B)
        self.c = collections.Counter()

    def nextreg(self, reg, v):
        if reg == 0x34:
            self.nidx = v & 127
        elif 0x35 <= reg <= 0x39 or 0x75 <= reg <= 0x79:
            n, k = self.nidx, (reg & 0x0F) - 5
            self.attr[n][k] = v
            if k == 3 and not v & 0x40:
                self.attr[n][4] = 0
            if reg >= 0x75:
                self.nidx = (n + 1) & 127
        self.nr[reg] = v

    def read(self, port):
        if port == 0x243B:
            return self.sel
        v = self.nr.get(self.sel, 0)
        if self.sel == 7:
            return (v & 3) << 4 | (v & 3)
        return v

    def write(self, port, v):
        """True when the port is the Next's (handled here)."""
        if port == 0x243B:
            self.sel = v
        elif port == 0x253B:
            self.nextreg(self.sel, v)
        elif port == 0x303B:
            self.pidx = (v & 63) << 8 | (128 if v & 128 else 0)
            self.aidx, self.abyte = v & 127, 0
        elif port & 255 == 0x5B:
            if (self.pidx >> 8) in self.shown_slots():
                self.c['upload into a shown pattern!'] += 1
            self.pat[self.pidx] = v
            self.pidx = (self.pidx + 1) & 0x3FFF
            self.c['pattern bytes'] += 1
        elif port & 255 == 0x57:
            n = self.aidx
            self.attr[n][self.abyte] = v
            self.abyte += 1
            if self.abyte == 4 and not self.attr[n][3] & 0x40:
                self.attr[n][4] = 0
                self.abyte = 5
            if self.abyte == 5:
                self.aidx, self.abyte = (n + 1) & 127, 0
        else:
            return False
        return True

    def shown_slots(self):
        return {a[3] & 63 for a in self.attr if a[3] & 0x80}

    def layer(self, ids, clip=(16, 192)):
        """{(x, y): (bank, value)} of the visible sprites in ids (later ids on top), inside the clip rows."""
        out = {}
        for i in ids:
            a0, a1, a2, a3, a4 = self.attr[i]
            if not a3 & 0x80:
                continue
            if not (a3 & 0x40 and a4 & 0x80) or a2 & 0x0E or a4 & 0x3E:
                out[('not a plain 4-bit sprite', i)] = (0, 0)
                continue
            x0 = a0 + (a2 & 1) * 256 - 32
            y0 = a1 + (a4 & 1) * 256 - 32
            base = (a3 & 63) * 256 + (128 if a4 & 0x40 else 0)
            bank = a2 >> 4
            for j in range(16):
                y = y0 + j
                if not clip[0] <= y < clip[1]:
                    continue
                for k in range(8):
                    b = self.pat[base + j * 8 + k]
                    for x, v in ((x0 + 2 * k, b >> 4), (x0 + 2 * k + 1, b & 15)):
                        if v and 0 <= x < 256:
                            out[(x, y)] = (bank, v)
        return out


class PMem:
    """The patched machine's memory: alt ROM image 1 below 0x4000 (writes go nowhere), the hook page at 0x0000-0x1FFF
    while NextReg 0x50 holds HP, a store page at 0x4000-0x5FFF while NextReg 0x52 is not 10, banks 5 / 2 / the 7FFD
    bank. Counts game writes into the patch sites and game reads of the start-up tail's bytes."""

    def __init__(self, banks, o7ffd, rom, hpage, ns, regs, sites, tail=None, pages=None):
        self.banks = [list(b) for b in banks]
        self.rom = list(rom)
        self.H = bytearray(hpage)
        self.pages = pages or {}
        self.ns, self.R = ns, regs
        self.site_bytes = sites
        self.tail = tail or (0, 0)
        self.err = collections.Counter()
        self.out7ffd(o7ffd)

    def out7ffd(self, v):
        self.o7ffd = v
        self.top = self.banks[v & 7]
        if not v & 16:
            self.err['ROM 0 selected (the hooks are in alt ROM image 1)!'] += 1

    def __len__(self):
        return 0x20000

    def __getitem__(self, a):
        if a < 0x4000:
            if a < 0x2000 and self.ns.nr[0x50] == HP:
                return self.H[a]
            if a < 0x2000 and self.ns.nr[0x50] in self.pages:
                return self.pages[self.ns.nr[0x50]][a]
            return self.rom[a]
        if a < 0x8000:
            if a < 0x6000 and self.ns.nr[0x52] != 10:
                if self.R[24] >= 0x4000:
                    self.err['game read slot 2 while a store page was mapped!'] += 1
                return self.pages[self.ns.nr[0x52]][a - 0x4000]
            if self.tail[0] <= a < self.tail[1] and self.R[24] >= 0x4000:
                self.err['game read the start-up tail\'s bytes!'] += 1
            return self.banks[5][a - 0x4000]
        if a < 0xC000:
            return self.banks[2][a - 0x8000]
        return self.top[a - 0xC000]

    def __setitem__(self, a, v):
        pc = self.R[24]
        if a < 0x4000:
            if a < 0x2000 and self.ns.nr[0x50] == HP:
                if pc >= 0x4000:
                    self.err['game code wrote the hook page!'] += 1
                self.H[a] = v
            return
        if pc < 0x4000 and self.ns.nr[0x50] == HP:      # the hook body (its displaced instructions run unmapped)
            self.err['hook wrote game RAM!'] += 1
        if a in self.site_bytes:
            self.err['game wrote a patch site!'] += 1
        if 0x4000 <= a < 0x6000 and self.ns.nr[0x52] != 10:
            self.err['write into slot 2 while a store page was mapped!'] += 1
            return
        if a < 0x8000:
            self.banks[5][a - 0x4000] = v
        elif a < 0xC000:
            self.banks[2][a - 0x8000] = v
        else:
            self.top[a - 0xC000] = v


class _Tracer:
    """Port reads from the RZX frame (game code) or the Next model (0x243B / 0x253B); writes: 7FFD, Next ports."""

    def __init__(self, mem, ns, regs):
        self.mem, self.ns, self.R = mem, ns, regs
        self.data, self.index, self.end = b'', 0, 0
        self.err = collections.Counter()

    def read_port(self, registers, port):
        if self.ns is not None and port in (0x243B, 0x253B):
            return self.ns.read(port)
        if self.index < self.end:
            self.index += 1
            return self.data[self.index - 1]
        self.err['port readings exhausted (desync)!'] += 1
        return 0xFF

    def write_port(self, registers, port, value, offset=0):
        if self.ns is not None and self.ns.write(port, value):
            if registers[24] >= 0x4000:
                self.err['game code wrote a Next port!'] += 1
            return
        if port & 0x8002 == 0:
            self.mem.out7ffd(value)


def _rom48():
    from .z80tonex import rom48
    return bytes(rom48())


def _machines(snap, patch, tail=None):
    """(original sim, its tracer, patched sim, its tracer, NextState) at the snapshot's state."""
    from skoolkit.simulator import Simulator
    from skoolkit.simutils import from_snapshot
    from . import z80n
    osim = from_snapshot(Simulator, snap, config={'int_active': 0})
    osim.memory.roms[1][:] = list(_rom48())
    otr = _Tracer(osim.memory, None, osim.registers)
    osim.set_tracer(otr)
    base = from_snapshot(Simulator, snap, config={'int_active': 0})
    banks = [list(b) for b in base.memory.banks]
    site_bytes = set()
    for a, old, new in patch.sites:
        for k, v in enumerate(new):
            ad = a + k
            b, o = (5, ad - 0x4000) if ad < 0x8000 else ((2, ad - 0x8000) if ad < 0xC000 else (0, ad - 0xC000))
            if banks[b][o] != old[k]:
                raise ValueError('unexpected code at %d' % ad)
            banks[b][o] = v
            site_bytes.add(ad)
    ns = NextState()
    ns.pat[ART.RES_SLOT * 256:] = patch.look.resident       # the set-up's upload (boot_check checks the stub runs it)
    regs = list(base.registers)
    pmem = PMem(banks, base.memory.o7ffd, patch.rom_image(), patch.hpage, ns, None, site_bytes, tail, patch.pages())
    from .dizzy6 import _rw_simulator          # writes below 0x4000 reach PMem (the hook page at slot 0)
    psim = _rw_simulator()(pmem, None, None, {'int_active': 0})
    psim.registers[:] = regs
    pmem.R = psim.registers
    z80n.install(psim, ns.nextreg)
    ptr = _Tracer(pmem, ns, psim.registers)
    psim.set_tracer(ptr)
    return osim, otr, psim, ptr, ns


def _end_frame(sim, last):
    """As skoolkit.rzxplay: a HALT as the last instruction is stepped past, then the interrupt accepted."""
    R, mem = sim.registers, sim.memory
    R[25] = 0
    if R[26]:
        if mem[last] == 0x76:
            R[24] = (R[24] + 1) % 65536
        sim.accept_interrupt(R, mem, 0)


def _step(ops, mem, R):
    """One instruction; -> the RZX fetches it counts (SkoolKit rzxplay's rule)."""
    op = mem[R[24]]
    if op == 0xDD or op == 0xFD:
        r0 = R[15]
        ops[op]()
        return 2 - ((R[15] ^ r0) % 2)
    ops[op]()
    return 2 if op == 0xCB or op == 0xED else 1


def scr_xy(a):
    """Screen bitmap address -> (x of its first pixel, y)."""
    a -= 0x4000
    return (a & 31) * 8, ((a >> 5) & 0xC0) | ((a >> 8) & 7) | ((a >> 2) & 0x38)


class _Canvas:
    """A 64K view of the original's memory for one draw: the screen bitmap reads `fill` until written; every write
    stays in `ov` (ROM writes dropped)."""

    def __init__(self, get, fill):
        self.get, self.fill, self.ov = get, fill, {}

    def __getitem__(self, a):
        v = self.ov.get(a)
        if v is not None:
            return v
        if 0x4000 <= a < 0x5800 or 0xE000 <= a < 0xF800:      # the screen and its clean copy (the wide plotter's source)
            return self.fill
        return self.get(a)

    def __setitem__(self, a, v):
        if a >= 0x4000:
            self.ov[a] = v

    def __len__(self):
        return 65536


def wide_base(get, iy):
    """The wide plotter's graphic (47614-47646)."""
    a = get(iy + 9)
    if a == 1:
        if get(iy + 4) < 230 or get(46637):
            return 0xC900
        a = 0
    return 0xC780 if a == 0 else 0xD380


DRAWS = {42496: 'A', 47591: "A'", 41583: 'D'}
ML_DRAWS = {41670: 'B', 41685: 'C', 43204: 'E'}
CSPR_OF = dict(CSPR)


def ids_of(f):
    """The sprites of a figure: path A figures are ints, the main-loop ones ('b', i) / ('c', sprite) / 'e'."""
    if isinstance(f, int):
        return (SPR_A + 2 * f, SPR_A + 2 * f + 1)
    if f == 'e':
        return tuple(range(ESPR, ESPR + 4))
    return (f[1],)


ML_FIGS = [('b', i) for i in range(32)] + [('c', n) for _, n in CSPR] + ['e']


def object_index(get, sp):
    """The object loop's entry index of a draw / erase with the struct at 35075, from its frame, or None."""
    ret = get(sp) | get(sp + 1) << 8
    at = {34478: 4, 34807: 6}.get(ret)
    if at is None:
        return None
    e = get(sp + at) | get(sp + at + 1) << 8
    if 38403 <= e < 38467 and not (e - 38403) % 2:
        return (e - 38403) // 2
    return None


class Boxes:
    """Which painting box a draw shows (by the hook's rule, then its bytes checked against the live copy)."""

    def __init__(self, look):
        self.look = look
        self.rec = collections.defaultdict(list)
        for i, mode, var, _ in look.records:
            self.rec[(look.boxes[i]['copy'], mode)].append((i, var))

    def same(self, i, get, copy=None):
        b = self.look.boxes[i]
        c = b['copy'] if copy is None else copy
        return all(get(c + k) == v for k, v in enumerate(b['raw']))

    def a(self, copy, mode, var, get):
        for i, rv in self.rec.get((copy, mode), ()):
            if (rv == 0xFF or rv == var) and self.same(i, get):
                return i
        return None

    def b(self, idx_type, get):
        e = self.look.btab[idx_type] if 0 <= idx_type < len(self.look.btab) else None
        if e is None:
            return None
        return e[3] if self.same(e[3], get) else None

    def c(self, graphic, get):
        e = self.look.ctab.get(graphic)
        return e[2] if e and self.same(e[2], get) else None

    def e(self, src, get):
        for s_, _, _, _, i in self.look.etab:
            if s_ == src and self.same(i, get):
                return i
        return None

    def place(self, i, x0, y0):
        return {(x0 + x, y0 + y): v for (x, y), v in self.look.expected(i).items()
                if 16 <= y0 + y < 192 and 0 <= x0 + x < 256}


def draw_truth(regs, get, limit=20000):
    """A draw (42496, 47591, 41583) run as the original from its entry on a blank (0x00) and a filled (0xFF) screen and
    clean copy, to its return -> {(x, y): 1 black / 2 ink} inside rows 16-191, or None when it did not return."""
    from skoolkit.simulator import Simulator
    from .simpool import machine
    sp0 = regs[12]
    ret = get(sp0) | get((sp0 + 1) & 0xFFFF) << 8
    runs = []
    for slot, fill in (('c0', 0x00), ('c1', 0xFF)):
        cv = _Canvas(get, fill)
        s = machine(Simulator, cv, list(regs), slot)
        R, ops = s.registers, s.opcodes
        n = 0
        while not (R[24] == ret and R[12] == (sp0 + 2) & 0xFFFF):
            ops[cv[R[24]]]()
            n += 1
            if n > limit:
                return None
        runs.append(cv.ov)
    out = {}
    for a, v0 in runs[0].items():
        if not 0x4000 <= a < 0x5800:
            continue
        v1 = runs[1].get(a, 0xFF)
        x, y = scr_xy(a)
        if not 16 <= y < 192:
            continue
        for k in range(8):
            bit = 0x80 >> k
            if v0 & bit:
                out[(x + k, y)] = 2
            elif not v1 & bit:
                out[(x + k, y)] = 1
    return out


class _Over:
    """A 64K view of the original's memory whose writes (0x4000 up) stay in `ov`."""

    def __init__(self, get):
        self.get, self.ov = get, {}

    def __getitem__(self, a):
        v = self.ov.get(a)
        return self.get(a) if v is None else v

    def __setitem__(self, a, v):
        if a >= 0x4000:
            self.ov[a] = v

    def __len__(self):
        return 65536


def dead_probe(regs_o, regs_p, dead, get, sp0, limit=40000):
    """A main-loop hook's changed registers are dead: the original's code from the resume point run twice, with the
    original's registers and with the hook's values in `dead`, to the routine's return (SP above sp0) -> True when both
    runs end with the same registers and the same memory writes."""
    from skoolkit.simulator import Simulator
    from .simpool import machine
    res = []
    for slot, regs in (('p0', regs_o), ('p1', [regs_p[i] if i in dead else v for i, v in enumerate(regs_o)])):
        mem = _Over(get)
        sim = machine(Simulator, mem, list(regs), slot)
        R, ops = sim.registers, sim.opcodes
        n = 0
        while R[12] <= sp0:
            ops[mem[R[24]]]()
            n += 1
            if n > limit:
                return False
        res.append(([R[i] for i in CMP], mem.ov))
    return res[0] == res[1]


def _ula_bit(banks, x, y):
    a = (((y & 0xC0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2)) + (x >> 3)
    return banks[5][a] >> (7 - (x & 7)) & 1


def _ram_diff(om, pm, sites):
    for b in range(8):
        ob, pb = om.banks[b], pm.banks[b]
        if bytes(ob) == bytes(pb):
            continue
        base = {5: 0x4000, 2: 0x8000, 0: 0xC000}.get(b)
        for i in range(16384):
            if ob[i] != pb[i]:
                if base is not None and base + i in sites:
                    continue
                return (b, i, ob[i], pb[i])
    return None


def verify(patch, rzx_path, stop=None, collect=0, progress=None, start=0, every=1):
    """Lockstep replay (module docstring) -> (Counter, examples[, states]). Failure keys end in '!'.
    start: begin at that frame (the state there from a C-simulator replay; sprites start hidden)."""
    import skoolkit.rzxplay as rz
    from skoolkit.snapshot import Snapshot
    c = collections.Counter()
    ex = collections.defaultdict(list)
    states = collections.defaultdict(list)
    st = {'frame': start}

    def fail(k, *info):
        c[k + '!'] += 1
        if len(ex[k]) < 5:
            ex[k].append((st['frame'],) + info)

    path = rzx_path
    tmp = None
    if start:
        import tempfile
        from . import rzx as RZ
        fd, tmp = tempfile.mkstemp(suffix='.rzx', dir=os.environ.get('TMPDIR'))
        os.close(fd)
        RZ.cut(rzx_path, start, stop or 10 ** 7, tmp)
        path = tmp
    try:
        blocks = rz.parse_rzx(path)
    finally:
        if tmp:
            os.remove(tmp)
    snap = next(b.obj for b in blocks if isinstance(b.obj, Snapshot))
    recs = [b.obj for b in blocks if isinstance(b.obj, rz.InputRecording)]
    osim, otr, psim, ptr, ns = _machines(snap, patch)
    OR, PR = osim.registers, psim.registers
    om, pm = osim.memory, psim.memory
    oops, pops = osim.opcodes, psim.opcodes
    site_bytes = pm.site_bytes
    SITE = {a: (len(bytes.fromhex(o)), r) for a, (o, _, r) in SITES.items()}
    inter = set(INTERIORS)
    look = patch.look
    BX = Boxes(look)
    enh = look.enhanced
    get = om.__getitem__
    model = {}                      # figure -> {(x, y): (bank, value)} shown, from its last draw
    mver = collections.Counter()    # figure -> model changes (the frame check skips unchanged figures)
    mlast = {}
    seen = {}
    gone = collections.Counter()    # figure -> frame-end checks in a row with none of its pixels on the ULA
    pending = [False]               # a hide-all asked for by the main loop (the next interrupt carries it out)
    landq = set()                   # figures whose last OR image was drawn (hidden at the next interrupt)
    hookt = collections.Counter()
    nframes = 0
    figs = list(range(NFIG)) + ML_FIGS

    def ink(truth):
        return {xy for xy, v in (truth or {}).items() if v == 2}

    def on_site(pc):
        """Before the patched machine runs the hook at pc (both machines at pc in the same state)."""
        iy = OR[10] << 8 | OR[11]
        if pc in DRAWS:
            path = DRAWS[pc]
            f = figure_of(iy)
            truth = draw_truth(list(OR), get)
            if truth is None:
                fail('draw truth did not return', pc)
            g = wide_base(get, iy) if path == "A'" else om[iy] | om[iy + 1] << 8
            if path == 'D' and not om[iy + 7] & 0x80 and f is not None:
                landq.add(f)                    # its last image: hidden at the next interrupt
                c['defeated enemies landed'] += 1
            c['draws, path ' + path] += 1
            if f is None:
                c['draws of an unknown struct'] += 1
                return ('draw', None, None, g, path, None)
            if collect and len(states[path]) < collect and c['draws, path ' + path] % 97 == 1:
                states[path].append((pc, list(OR), [list(b) for b in om.banks], om.o7ffd))
            x = om[iy + 5]
            if path == 'A':
                sh = x & 6
                copy, mode = g + {0: 0, 2: 64, 4: 160, 6: 256}[sh], (2 if not sh else 3)
                var = 1 if f == 1 else 0
            elif path == "A'":
                copy, mode, var = g + 48 * (x & 7), 4, om[32270]
            else:
                copy, mode, var = g, 5, 0
            box = BX.a(copy, mode, var, get) if enh else None
            return ('draw', f, truth, g, path, (box, x & 0xF8, om[iy + 6]))
        if pc in ML_DRAWS:
            path = ML_DRAWS[pc]
            if pc == 41685 and not om[41735]:
                return ('none',)                # the STORE of path B (its own hook)
            truth = draw_truth(list(OR), get)
            if truth is None:
                fail('draw truth did not return', pc)
            c['draws, path ' + path] += 1
            if collect and len(states[path]) < collect and c['draws, path ' + path] % 31 == 1:
                states[path].append((pc, list(OR), [list(b) for b in om.banks], om.o7ffd))
            if path == 'B':
                idx = object_index(get, OR[12])
                g = om[35075] | om[35076] << 8
                t = om[om[OR[12] + 4] | om[OR[12] + 5] << 8] & 15 if idx is not None else None
                k = t if g < 0x5E40 else 16 + (g - 0x5E40) // 32
                box = BX.b(k, get) if idx is not None and k is not None else None
                return ('mdraw', ('b', idx) if idx is not None else None, truth, box,
                        (om[35080] & 0xF8, om[35081] & 0xF8))
            if path == 'C':
                n = CSPR_OF.get(iy)
                box = BX.c(om[iy] | om[iy + 1] << 8, get)
                return ('mdraw', ('c', n) if n is not None else None, truth, box,
                        (om[iy + 5] & 0xF8, om[iy + 6] & 0xF8))
            src = OR[4] << 8 | OR[5]
            box = BX.e(src, get)
            return ('mdraw', 'e', truth, box, (om[43227] * 8, om[43065] * 8))
        if pc == 41748:
            if iy == 35075:
                idx = object_index(get, OR[12])
                c['erases, path B'] += 1
                return ('merase', ('b', idx) if idx is not None else None)
            if iy == 37456:
                c['erases of the Baron (his hook hides him)'] += 1
                return ('none',)
            n = CSPR_OF.get(iy)
            c['erases, path C'] += 1
            return ('merase', ('c', n) if n is not None else None)
        if pc in (43482, 43474):
            c['erases, path E' if pc == 43482 else 'giant items collected'] += 1
            return ('merase', 'e')
        if pc == 42081:
            c['erases'] += 1
            return ('erase', figure_of(iy))
        if pc == 37235:
            c['Baron removals'] += 1
            return ('erase', NFIG - 1)
        if pc == 36210:
            c['interrupts'] += 1
            return ('isr',)
        c['hide requests'] += 1
        pending[0] = True
        if collect and len(states['hide']) < collect:
            states['hide'].append((pc, list(OR), [list(b) for b in om.banks], om.o7ffd))
        return ('req',)

    def set_model(f, want, what):
        model[f] = want
        mlast[f] = (what, st['frame'])
        mver[f] += 1
        gone[f] = 0

    def after_site(pc, ev, n_attr0):
        kind = ev[0]
        if kind == 'draw' and ev[1] is not None:
            _, f, truth, g, path, (box, x0, y0) = ev
            got = ns.layer(ids_of(f))
            if enh:
                if box is None:
                    c['Enhanced draws with no painted image'] += 1
                    want = {xy: (ART.FALLBACK, v) for xy, v in (truth or {}).items()}
                else:
                    c['Enhanced draws of a painted image'] += 1
                    want = BX.place(box, x0, y0)
                    if truth is not None:
                        cover = set(truth) if path == 'A' else ink(truth)
                        if (set(want) != cover) if path == 'A' else not cover <= set(want):
                            fail('painted image does not match the original\'s pixels, path ' + path, f,
                                 '%04X' % g, len(cover ^ set(want)))
            else:
                bank = bank_of(g, f, path)
                if bank == 0:
                    c['draws of a graphic in no kind'] += 1
                want = {xy: (bank, v) for xy, v in (truth or {}).items()}
            if truth is not None and got != want:
                bad = set(got.items()) ^ set(want.items())
                fail('sprites differ from the original draw, path ' + path, f, '%04X' % g, len(bad), sorted(bad)[:4])
            c['draw pixels compared'] += len(want)
            set_model(f, want, (path, '%04X' % g))
        elif kind == 'mdraw':
            _, f, truth, box, (x0, y0) = ev
            if f is None:
                c['main-loop draws of an unknown object or struct'] += 1
                return
            if box is None:
                c['main-loop draws with no image (left on the ULA)'] += 1
                if f in model and any(ns.attr[i][3] & 0x80 for i in ids_of(f)):
                    set_model(f, model[f], mlast[f][0])
                return
            want = BX.place(box, x0, y0)
            got = ns.layer(ids_of(f))
            cover = ink(truth)
            if truth is not None and (not cover <= set(want) or (not enh and cover != set(want))):
                fail('image does not match the original\'s pixels, main loop', f, len(cover ^ set(want)))
            if got != want:
                bad = set(got.items()) ^ set(want.items())
                fail('sprites differ from the original draw, main loop', f, len(bad), sorted(bad)[:4])
            c['main-loop draw pixels compared'] += len(want)
            set_model(f, want, ('main', box))
        elif kind == 'merase':
            f = ev[1]
            if f is None:
                c['main-loop erases of an unknown object or struct'] += 1
                return
            if any(ns.attr[i][3] & 0x80 for i in ids_of(f)):
                fail('sprite still shown after its erase, main loop', f)
            model.pop(f, None)
            mver[f] += 1
        elif kind == 'erase' and ev[1] is not None:
            f = ev[1]
            if _shown(ns, f):
                fail('sprite still shown after its figure\'s erase', f)
            model.pop(f, None)
            mver[f] += 1
        elif kind == 'isr':
            landed_now = bool(landq)
            for lf in landq:
                if _shown(ns, lf):
                    fail('a landed figure still shown at the next interrupt', lf)
                model.pop(lf, None)
                mver[lf] += 1
            landq.clear()
            if pending[0]:
                pending[0] = False
                if any(ns.attr[i][3] & 0x80 for i in range(SPR_A, SPR_A + 2 * NFIG)):
                    fail('sprite shown after a hide-all')
                if ns.nr.get(FLAG):
                    fail('hide-all request left set')
                c['hide-alls'] += 1
                for f in range(NFIG):
                    model.pop(f, None)
                    mver[f] += 1
            elif ns.attr != n_attr0 and not landed_now:
                fail('sprites changed at an interrupt with no request')
        elif kind == 'req':
            if not ns.nr.get(FLAG):
                fail('hide request not left in NextReg 0x7F')
            if any(ns.attr[i][3] & 0x80 for i in range(NML)):
                fail('main-loop sprite shown after a hide request')
            for f in ML_FIGS:
                model.pop(f, None)
                mver[f] += 1

    def check_frame():
        c['frame checks'] += 1
        d = _ram_diff(om, pm, site_bytes)
        if d:
            fail('RAM differs at a frame end', d)
        for i in CMP:
            if OR[i] != PR[i]:
                fail('register differs at a frame end', i, OR[i], PR[i])
                break
        if om.o7ffd != pm.o7ffd:
            fail('paging differs', om.o7ffd, pm.o7ffd)
        for f in figs:                          # each figure's sprites against its model, when either changed
            ids = ids_of(f)
            key = (tuple(tuple(ns.attr[i]) for i in ids), mver[f])
            if seen.get(f) == key:
                continue
            seen[f] = key
            lay = ns.layer(ids)
            want = model.get(f, {})
            if lay != want:
                bad = set(lay.items()) ^ set(want.items())
                fail('figure sprites differ from the figure shown', f, len(bad), sorted(bad, key=str)[:4])
            c['layer pixels compared'] += len(want)
        if nframes % 10 == 0:
            if any(a[3] & 0x80 for i, a in enumerate(ns.attr) if not (SPR_A <= i < SPR_A + 2 * NFIG or i < NML)):
                fail('a sprite outside the figures\' range shown')
            for f, px in model.items():
                inkpx = [xy for xy, (b, v) in px.items()]
                if inkpx and not any(_ula_bit(om.banks, x, y) for x, y in inkpx):
                    gone[f] += 1
                    if gone[f] == 5:
                        fail('a sprite shows a figure the screen has not shown for 50 frames', f, mlast.get(f))
                else:
                    gone[f] = 0

    for rec in recs:
        for fr in rec.frames:
            if stop and nframes >= stop:
                break
            st['frame'] = start + nframes
            data = rec.data[fr.start:fr.end]
            otr.data, otr.index, otr.end = data, 0, len(data)
            ptr.data, ptr.index, ptr.end = data, 0, len(data)
            fc = fr.fetch_counter
            last = OR[24]
            while fc > 0:
                pc = OR[24]
                if PR[24] != pc:
                    fail('PC differs', pc, PR[24])
                    fc = 0
                    break
                if pc in SITE:
                    if pc in MAPPED and OR[26]:
                        fail('interrupts on at a hook that maps the page', pc)
                    ev = on_site(pc)
                    a0 = [list(a) for a in ns.attr]
                    spd = ns.nr[7]
                    nret, resume = SITE[pc]
                    sp0 = OR[12]
                    # original: the displaced instructions
                    while OR[24] != resume:
                        fc -= _step(oops, om, OR)
                    # patched: the JP and the whole hook, uncounted
                    t0 = PR[25]
                    pops[pm[PR[24]]]()
                    while PR[24] < 0x4000:
                        pops[pm[PR[24]]]()
                    hookt[pc] += PR[25] - t0
                    hookt[pc, 'n'] += 1
                    if PR[24] != resume:
                        fail('hook resumed elsewhere', pc, PR[24])
                    dead = set(DEADREGS.get(pc, ()))
                    for i in CMP:
                        if OR[i] != PR[i] and i not in dead:
                            fail('register differs after a hook', pc, i, OR[i], PR[i])
                            break
                    if dead and any(OR[i] != PR[i] for i in dead):
                        if not dead_probe(list(OR), list(PR), dead, get, sp0):
                            fail('a register a main-loop hook changed is read before the routine sets it', pc)
                        c['dead-register probes'] += 1
                        for i in dead:
                            PR[i] = OR[i]
                    if ns.nr[7] != spd:
                        fail('speed not restored', pc, spd, ns.nr[7])
                    if ns.nr[0x50] != 0xFF:
                        fail('hook page left mapped', pc)
                    if ns.nr[0x52] != 10:
                        fail('store page left mapped', pc)
                    if pc in MAIN and ns.nr[7] != 0:
                        fail('main-loop hook at another speed', pc)
                    after_site(pc, ev, a0)
                    last = pc
                    continue
                if pc in inter:
                    fail('jump into a patched instruction', pc)
                fc -= _step(oops, om, OR)
                pops[pm[pc]]()
                last = pc
            _end_frame(osim, last)
            _end_frame(psim, last)
            nframes += 1
            if nframes % every == 0:
                check_frame()
            if progress and nframes % 5000 == 0:
                progress(start + nframes, c)
        if stop and nframes >= stop:
            break
    c['frames'] = nframes
    for k, v in list(otr.err.items()) + list(ptr.err.items()) + list(pm.err.items()) + list(ns.c.items()):
        c[k] += v
    for pc in SITE:
        if hookt[pc, 'n']:
            c['hook T, %d (mean)' % pc] = hookt[pc] // hookt[pc, 'n']
    if collect:
        return c, dict(ex), dict(states)
    return c, dict(ex)


def _chunk(args):
    patch, rzx_path, start, frames, collect = args
    return verify(patch, rzx_path, stop=frames, start=start, collect=collect)


def verify_parallel(patch, rzx_path, stop=None, collect=0, workers=None, chunk=None):
    """verify() over the recording in chunks run side by side (NEXCLASH_WORKERS, at most 8); each chunk starts from the
    recording's state at its first frame with the sprites hidden. -> (Counter, examples[, states]) merged."""
    import multiprocessing as mp
    from . import rzx as RZ
    total = RZ.frame_count(rzx_path)
    if stop:
        total = min(total, stop)
    workers = workers or min(8, int(os.environ.get('NEXCLASH_WORKERS', '8')))
    workers = max(1, min(8, workers))
    chunk = chunk or max(500, -(-total // (workers * 2)))
    jobs = [(patch, rzx_path, s, min(chunk, total - s), collect) for s in range(0, total, chunk)]
    c, ex, states = collections.Counter(), collections.defaultdict(list), collections.defaultdict(list)
    with mp.get_context('fork').Pool(workers) as pool:
        for res in pool.imap(_chunk, jobs):
            c.update({k: v for k, v in res[0].items() if not k.startswith('hook T')})
            for k, v in res[0].items():
                if k.startswith('hook T'):
                    c[k] = max(c[k], v)
            for k, v in res[1].items():
                ex[k].extend(v[:5 - len(ex[k])] if len(ex[k]) < 5 else [])
            if collect:
                for k, v in res[2].items():
                    states[k].extend(v[:collect - len(states[k])] if len(states[k]) < collect else [])
    c['chunks'] = len(jobs)
    if collect:
        return c, dict(ex), dict(states)
    return c, dict(ex)


# ------------------------------------------------------------------------------------------- boot

def boot_check(nex, z80, patch=None):
    """Boot the NEX in the Next model (nextboot.boot) to the snapshot PC, with and without NEXLOAD's printer buffer:
    registers, the NEX banks = the (patched) snapshot's, RAM but the tail, paging (7FFD as the snapshot: ROM 1, bank 0),
    MMU, $8C and the alt image 1 hook bytes, sprites on -> [problems]."""
    import copy
    from . import nextboot, z80tonex as zt
    s = zt.Z80Snapshot(z80)
    if patch is not None:
        patch = copy.deepcopy(patch)
        patch.apply(s)
    bad = []
    for nexload in (True, False):
        st = nextboot.boot(nex, s.pc, nexload=nexload)
        R, mem = st['R'], st['mem']
        bad += [b + (('NEXLOAD',) if nexload else ()) for b in st['bad']]
        w = lambda h, l: R[h] * 256 + R[l]
        got = [w(2, 3), w(4, 5), w(6, 7), w(0, 1), w(8, 9), w(10, 11), w(18, 19), w(20, 21), w(22, 23),
               w(16, 17), R[12], R[14], R[27], R[26]]
        exp = [s.bc, s.de, s.hl, s.a * 256 + s.f, s.ix, s.iy, s.bc_, s.de_, s.hl_, s.a_ * 256 + s.f_,
               s.sp, s.i, s.im, s.iff1]
        bad += [('register', i, g, e) for i, (g, e) in enumerate(zip(got, exp)) if g != e]
        banks, _, _ = nextboot.load_nex(nex)
        for b in range(8):
            if bytes(banks[b]) != bytes(s.banks[b]):
                bad.append(('NEX bank differs from the (patched) snapshot', b))
        ram = s.banks[5] + s.banks[2] + s.banks[0]
        t0, t1 = TAIL_ADDR, TAIL_ADDR + 96
        diffs = [a for a in range(0x4000, 0x10000) if mem[a] != ram[a - 0x4000] and not t0 <= a < t1]
        if diffs:
            bad.append(('RAM differs', len(diffs), [hex(a) for a in diffs[:6]], 'NEXLOAD' if nexload else ''))
        if st['p7ffd'] != s.port7ffd or st['p1ffd'] != (4 if s.port7ffd & 0x10 else 0):     # ROM 3 = 48K BASIC (z80tonex)
            bad.append(('paging', hex(st['p7ffd']), hex(st['p1ffd'])))
        if st['mmu'] != [0xFF, 0xFF, 10, 11, 4, 5, 0, 1]:
            bad.append(('MMU', st['mmu']))
        if patch is not None:
            lo, hi = patch.altrom
            if bytes(st['alt'][1][lo:hi]) != bytes(patch.page[lo - 0x2000:hi - 0x2000]):
                bad.append(('alt image 1 hook bytes differ',))
            if st['nr'].get(0x8C) != 0x80:
                bad.append(('$8C', st['nr'].get(0x8C)))
            if (0x15, 0x01) not in st['nrlog']:
                bad.append(('sprites not enabled',))
        elif st['nr'].get(0x8C, 0) != 0:
            bad.append(('$8C', st['nr'].get(0x8C)))
    return bad


# ------------------------------------------------------------------------------------------- unit cases

def _hook_machine(patch, regs, banks, o7ffd, ns=None, hpage=None):
    """The patched machine from a captured state (the original's registers and banks): (sim, memory, NextState)."""
    from . import z80n
    from .dizzy6 import _rw_simulator
    if ns is None:
        ns = NextState()
        ns.pat[ART.RES_SLOT * 256:] = patch.look.resident
    site_bytes = set()
    bk = [list(b) for b in banks]
    for a, old, new in patch.sites:
        for k, v in enumerate(new):
            ad = a + k
            b, o = (5, ad - 0x4000) if ad < 0x8000 else ((2, ad - 0x8000) if ad < 0xC000 else (0, ad - 0xC000))
            bk[b][o] = v
            site_bytes.add(ad)
    mem = PMem(bk, o7ffd, patch.rom_image(), hpage if hpage is not None else patch.hpage, ns, None, site_bytes,
               pages=patch.pages())
    sim = _rw_simulator()(mem, None, None, {'int_active': 0})
    sim.registers[:] = list(regs)
    mem.R = sim.registers
    z80n.install(sim, ns.nextreg)
    sim.set_tracer(_Tracer(mem, ns, sim.registers))
    return sim, mem, ns


def _run_hook(sim, pc, limit=200000):
    """Run the patched machine from site pc to the site's resume address -> True when it got there."""
    R, mem, ops = sim.registers, sim.memory, sim.opcodes
    R[24] = pc
    resume = SITES[pc][2]
    n = 0
    while True:
        ops[mem[R[24]]]()
        n += 1
        if R[24] == resume and n > 1:
            return True
        if n > limit or (R[24] >= 0x4000 and n > 1):
            return False


def _run_original(regs, banks, o7ffd, pc):
    """The original from site pc over its displaced instructions -> registers."""
    from skoolkit.simulator import Simulator

    class M(list):
        pass
    flat = bytearray(_rom48()) + bytes(banks[5]) + bytes(banks[2]) + bytes(banks[o7ffd & 7])
    sim = Simulator(flat, {})
    sim.registers[:] = list(regs)
    sim.registers[24] = pc
    while sim.registers[24] != SITES[pc][2]:
        sim.opcodes[flat[sim.registers[24]]]()
    return list(sim.registers)


def _shown(ns, f):
    return any(ns.attr[i][3] & 0x80 for i in (SPR_A + 2 * f, SPR_A + 2 * f + 1))


def _draw_case(patch, st, iy, graphic, x, y, ns=None, hpage=None, banks=None):
    """Path A draw from a captured draw state with the struct at iy set to (graphic, x, y): (failures, ns, mem)."""
    pc, regs, bk, o7 = st
    bk = [list(b) for b in (banks or bk)]
    def put(a, v):
        b, o = (5, a - 0x4000) if a < 0x8000 else ((2, a - 0x8000) if a < 0xC000 else (o7 & 7, a - 0xC000))
        bk[b][o] = v
    put(iy, graphic & 255)
    put(iy + 1, graphic >> 8)
    put(iy + 5, x)
    put(iy + 6, y)
    regs = list(regs)
    regs[10], regs[11] = iy >> 8, iy & 255
    regs[24] = 42496
    flat = bytearray(_rom48()) + bytes(bk[5]) + bytes(bk[2]) + bytes(bk[o7 & 7])
    truth = draw_truth(regs, flat.__getitem__)
    sim, mem, ns = _hook_machine(patch, regs, bk, o7, ns, hpage)
    fl = []
    if not _run_hook(sim, 42496):
        return ['hook did not return'], ns, mem
    f = figure_of(iy)
    if f is None:
        return fl, ns, mem
    want = {xy: (bank_of(graphic, f), v) for xy, v in truth.items()}
    got = ns.layer((SPR_A + 2 * f, SPR_A + 2 * f + 1))
    if got != want:
        fl.append('sprites differ from the original draw')
    return fl, ns, mem


def unit_tests(patch, states):
    """Cases the recordings do not vary -> Counter (failures end in '!'): every hook at the four CPU speeds; Bob's
    bank; a struct no figure has; the cache past full (more images than entries, in turn on every figure); a
    rewritten copy in a mutable range; a hide-all with every figure shown; the main-loop requests (R, registers)."""
    c = collections.Counter()
    draws = states.get('A', [])
    if not draws:
        c['no captured draw state (no coverage)!'] += 1
        return c
    st = draws[0]
    # 1. every hook, four speeds: the speed given back, the registers the original's, the result not speed-dependent
    for pc in SITES:
        ref = None
        for speed in (0, 1, 2, 3):
            regs = list(st[1])
            ns = NextState()
            ns.nr[7] = speed
            if pc == 36210:
                regs[26] = 0
            if pc == 41670:
                regs[0], regs[1] = 0, 0x44          # as 41666's XOR A leaves them (the only way to 41670)
            sim, mem, ns = _hook_machine(patch, regs, st[2], st[3], ns)
            ok = _run_hook(sim, pc)
            c['speed cases'] += 1
            if not ok:
                c['hook did not return to its resume address!'] += 1
                continue
            if ns.nr[7] != speed:
                c['speed not given back!'] += 1
            want = _run_original(regs, st[2], st[3], pc)
            live = [i for i in CMP if i not in DEADREGS.get(pc, ())]
            if [sim.registers[i] for i in live] != [want[i] for i in live]:
                c['registers differ from the original\'s!'] += 1
            got = ([sim.registers[i] for i in CMP], [a[:] for a in ns.attr], bytes(ns.pat))
            if ref is None:
                ref = got
            elif got != ref:
                c['result depends on the CPU speed!'] += 1
    plain = not patch.look.enhanced         # 2, 4, 5: the one-colour look's (the Enhanced look: _painted_cases)
    # 2. Bob draws the players' graphics in bank 2
    if plain:
        fl, ns, _ = _draw_case(patch, st, 0xFD8A, 0xD7C0, 100, 80)
        c['Bob cases'] += 1
        if fl or ns.attr[SPR_A + 2][2] >> 4 != 2:
            c['Bob not in his own bank!'] += 1
    # 3. a struct no figure has: no sprite
    fl, ns, mem = _draw_case(patch, st, 0xFD85, 0xC100, 100, 80)
    c['unknown struct cases'] += 1
    if fl or any(a[3] & 0x80 for a in ns.attr) or not (mem.H[V_UNK] | mem.H[V_UNK + 1]):
        c['unknown struct drew or was not counted!'] += 1
    # 4. the cache past full: 120 distinct copies drawn in turn on figures 0, 2-8: every image right, never an
    # upload into a shown pattern
    ns, hp = None, None
    graphics = [g for _, _, gs, _ in KINDS for g in gs if not any(lo <= g < hi for lo, hi in MUTABLE)]
    n = 0
    for i in range(120 if plain else 0):
        g = graphics[i % len(graphics)]
        x = (i * 37) % 200 + 16
        iy = 0xFD80 + 10 * [0, 2, 3, 4, 5, 6, 7, 8][i % 8]
        fl, ns, mem = _draw_case(patch, st, iy, g, x, 40 + i % 100, ns, hp)
        hp = mem.H
        n += 1
        for k in fl:
            c['cache case: %s!' % k] += 1
    c['cache cases'] += n
    if ns is not None and ns.c['upload into a shown pattern!']:
        c['upload into a shown pattern!'] += ns.c['upload into a shown pattern!']
    if hp is not None:
        c['cache misses in the cache cases'] = hp[0x12] | hp[0x13] << 8
    # 5. a mutable copy rewritten between two draws: the second shows the new bytes
    if plain:
        bk = [list(b) for b in st[2]]
        fl1, ns, mem = _draw_case(patch, st, 0xFD94, 0xFF50, 80, 60, banks=bk)
        o7 = st[3]
        for a in range(0xFF50, 0xFF50 + 64):
            bk[o7 & 7][a - 0xC000] ^= 0x5A
        fl2, ns, mem = _draw_case(patch, st, 0xFD94, 0xFF50, 80, 60, ns, mem.H, banks=bk)
        c['mutable cases'] += 1
        if fl1 or fl2:
            c['a rewritten copy shown stale!'] += 1
    # 6. a hide-all with every figure shown
    ns, hp = None, None
    for f, iy in enumerate([0xFD80 + 10 * k for k in range(9)] + [0xFED8 + 10 * j for j in range(12)] + [37456]):
        _, ns, mem = _draw_case(patch, st, iy, 0xD7C0 if iy != 37456 else 0xFF50, 20 + 9 * f, 30 + 6 * f, ns, hp)
        hp = mem.H
    shown = sum(_shown(ns, f) for f in range(NFIG))
    ns.nr[FLAG] = 1
    regs = list(st[1])
    regs[26] = 0
    sim, mem, ns = _hook_machine(patch, regs, st[2], st[3], ns, hp)
    c['hide-all cases'] += 1
    c['figures shown before the hide-all'] += shown
    if shown != NFIG:
        c['hide-all case: not every figure shown first!'] += 1
    if not _run_hook(sim, 36210) or any(_shown(ns, f) for f in range(NFIG)) or ns.nr[FLAG]:
        c['figures left shown after a hide-all!'] += 1
    if any(mem.H[CKLO_ + i] or mem.H[CKHI_ + i] for i in range(NENT)):
        c['cache keys left after a hide-all!'] += 1
    # 7. the main-loop requests: registers and R as the original's, the request in NextReg 0x7F, no memory touched
    for pc in (32539, 38891):
        regs = list(st[1])
        regs[26] = 1
        sim, mem, ns = _hook_machine(patch, regs, st[2], st[3])
        h0 = bytes(mem.H)
        ok = _run_hook(sim, pc)
        want = _run_original(regs, st[2], st[3], pc)
        c['request cases'] += 1
        if not ok or [sim.registers[i] for i in CMP] != [want[i] for i in CMP]:
            c['request hook registers differ!'] += 1
        if ns.nr[FLAG] != 1 or bytes(mem.H) != h0 or ns.nr[0x50] != 0xFF:
            c['request hook did not just set NextReg 0x7F!'] += 1
    _ml_cases(patch, states, c)
    _painted_cases(patch, states, c)
    # 8. the dead-register probe refuses a register the routine reads: C at 41685 (the caller's, kept to the return)
    sc = (states.get('C') or [None])[0]
    if sc is not None:
        _, regs, bk, o7 = sc
        flat = bytearray(_rom48()) + bytes(bk[5]) + bytes(bk[2]) + bytes(bk[o7 & 7])
        r2 = list(regs)
        r2[24] = 41688
        r3 = list(r2)
        r3[3] ^= 0xFF
        c['probe cases'] += 2
        if not dead_probe(r2, r3, {2, 4, 5, 6, 7}, flat.__getitem__, regs[12]):
            c['probe refused dead registers!'] += 1
        if dead_probe(r2, r3, {3}, flat.__getitem__, regs[12]):
            c['probe passed a live register (C)!'] += 1
    return c


def _put(bk, o7):
    def put(a, v):
        b, o = (5, a - 0x4000) if a < 0x8000 else ((2, a - 0x8000) if a < 0xC000 else (o7 & 7, a - 0xC000))
        bk[b][o] = v
    return put


def _ml_cases(patch, states, c):
    """Every main-loop image through its hook (B: each table entry on object 5; C: each graphic on each C struct; E:
    each image at row 10, column 12), its sprites against the box; then a hide request with every main-loop sprite
    shown."""
    BX = Boxes(patch.look)
    look = patch.look
    sb, sc = (states.get('B') or [None])[0], (states.get('C') or [None])[0]
    if sb is None or sc is None:
        c['no captured main-loop state (no coverage)!'] += 1
        return
    ns_all = NextState()
    ns_all.pat[ART.RES_SLOT * 256:] = look.resident
    for k, e in enumerate(look.btab):
        g, _, _, i = e
        _, regs, bk0, o7 = sb
        bk = [list(b) for b in bk0]
        put, get = _put(bk, o7), (lambda a, bk=bk: bk[5][a - 0x4000] if a < 0x8000 else (bk[2][a - 0x8000] if a < 0xC000 else bk[o7 & 7][a - 0xC000]))
        sp = regs[12]
        ent = get(sp + 4) | get(sp + 5) << 8
        put(ent, (get(ent) & 0xF0) | (k if k < 16 else 0))
        put(35075, g & 255)
        put(35076, g >> 8)
        put(35080, 16 * (k % 14) + 16)
        put(35081, 8 * (k // 14) * 4 + 40)
        for a in range(32):
            put(g + a, look.boxes[i]['raw'][a])
        sim, mem, ns = _hook_machine(patch, regs, bk, o7)
        ok = _run_hook(sim, 41670)
        f = ('b', (ent - 38403) // 2)
        want = BX.place(i, get(35080) & 0xF8, get(35081) & 0xF8)
        c['main-loop image cases'] += 1
        if not ok or ns.layer(ids_of(f)) != want:
            c['main-loop image case: B entry %d wrong!' % k] += 1
    for iy, n in CSPR:
        for g in ART.C_GRAPHICS:
            p_, _, i = look.ctab[g]
            _, regs, bk0, o7 = sc
            bk = [list(b) for b in bk0]
            put = _put(bk, o7)
            put(iy, g & 255)
            put(iy + 1, g >> 8)
            put(iy + 5, 40 + 8 * (n - 32))
            put(iy + 6, 96)
            put(41735, 0xB6)
            for a in range(32):
                put(g + a, look.boxes[i]['raw'][a])
            regs = list(regs)
            regs[10], regs[11] = iy >> 8, iy & 255
            sim, mem, ns = _hook_machine(patch, regs, bk, o7)
            ok = _run_hook(sim, 41685)
            want = BX.place(i, (40 + 8 * (n - 32)) & 0xF8, 96)
            c['main-loop image cases'] += 1
            if not ok or ns.layer(ids_of(('c', n))) != want:
                c['main-loop image case: C %04X on IY %04X wrong!' % (g, iy)] += 1
    for src, _, _, _, i in look.etab:
        _, regs, bk0, o7 = sb
        bk = [list(b) for b in bk0]
        put = _put(bk, o7)
        for a, v in enumerate(look.boxes[i]['raw'][:128]):
            put(src + a, v)
        put(43065, 10)
        put(43227, 12)
        regs = list(regs)
        regs[4], regs[5] = src >> 8, src & 255
        sim, mem, ns = _hook_machine(patch, regs, bk, o7)
        ok = _run_hook(sim, 43204)
        want = BX.place(i, 96, 80)
        c['main-loop image cases'] += 1
        if not ok or ns.layer(ids_of('e')) != want or (sim.registers[4], sim.registers[5]) != (src >> 8, src & 255):
            c['main-loop image case: E %04X (box %d) wrong!' % (src, i)] += 1
    # a hide request with all 41 main-loop sprites shown
    ns = NextState()
    for n in range(NML):
        ns.attr[n] = [32 + n, 64, 0, 0xC0 | 26, 0x80]
    _, regs, bk0, o7 = sb
    for pc in (32539, 38891):
        sim, mem, ns = _hook_machine(patch, regs, bk0, o7, ns)
        ok = _run_hook(sim, pc)
        c['main-loop hide cases'] += 1
        if not ok or any(ns.attr[n][3] & 0x80 for n in range(NML)):
            c['main-loop sprites left shown after a hide request!'] += 1
        for n in range(NML):
            ns.attr[n] = [32 + n, 64, 0, 0xC0 | 26, 0x80]


def _painted_cases(patch, states, c):
    """Enhanced look: every painted image of paths A, A', D drawn through its hook from a captured draw state (the
    copy's bytes written for the images the game makes at run time); a Baron pose no box has falls back."""
    look = patch.look
    if not look.enhanced:
        return
    BX = Boxes(look)
    st = (states.get('A') or [None])[0]
    if st is None:
        c['no captured draw state (no coverage)!'] += 1
        return
    hp = None
    ns = None
    for i, mode, var, _ in look.records:
        b = look.boxes[i]
        _, regs, bk0, o7 = st
        bk = [list(x) for x in bk0]
        put = _put(bk, o7)
        for a, v in enumerate(b['raw']):
            put(b['copy'] + a, v)
        off = b['copy'] - b['graphic']
        if b['path'] == 'A':
            iy, pc = (0xFD8A if var == 1 else 0xFD80 if var == 0 else 0xFD94), 42496
            x = 64 + {0: 0, 64: 2, 160: 4, 256: 6}[off]
        elif b['path'] == "A'":
            iy, pc = 0xFED8, 47591
            x = 64 + off // 48
            put(iy + 9, {0xC780: 0, 0xC900: 1}.get(b['graphic'], 2))
            put(iy + 4, 0)
            if var != 0xFF:
                put(32270, var)
        else:
            iy, pc = 0xFD94, 41583
            x = 64
            put(iy + 7, 0x80)
        put(iy, b['graphic'] & 255)
        put(iy + 1, b['graphic'] >> 8)
        put(iy + 5, x)
        put(iy + 6, 80)
        regs = list(regs)
        regs[10], regs[11] = iy >> 8, iy & 255
        regs[26] = 0
        sim, mem, ns = _hook_machine(patch, regs, bk, o7, ns, hp)
        hp = mem.H
        ok = _run_hook(sim, pc)
        f = figure_of(iy)
        c['painted image cases'] += 1
        if not ok or ns.layer(ids_of(f)) != BX.place(i, x & 0xF8, 80):
            c['painted image case: %s %04X wrong!' % (b['path'], b['copy'])] += 1
    # a Baron pose no box has: the fallback bank, white ink
    _, regs, bk0, o7 = st
    bk = [list(x) for x in bk0]
    put = _put(bk, o7)
    for a in range(64):
        put(0xFF50 + a, (0x0F if a % 2 == 0 else 0x50) ^ (a & 1))
    fl, ns2, mem = _draw_case(patch, st, 0xFD94, 0xFF50, 80, 60, banks=bk)
    lay = ns2.layer(ids_of(figure_of(0xFD94)))
    c['painted image cases'] += 1
    if not lay or any(k != ART.FALLBACK for k, v in lay.values()):
        c['an unknown Baron pose did not fall back!'] += 1


CKLO_, CKHI_ = 0x0340, 0x0380


# ------------------------------------------------------------------------------------------- negative controls

def _rom_with(patch, sym, find, new):
    """The hook code with bytes `find` (the first after symbol sym) replaced by `new`."""
    code = bytearray(patch.rom_code)
    at = patch.syms[sym] - ROM_ORG
    i = bytes(code).index(bytes(find), at)
    code[i:i + len(new)] = new
    return bytes(code)


def negative_patches(patch=None):
    """Broken builds the checks must reject: name -> (patch, where it shows: 'verify' or 'unit')."""
    patch = patch or BubblePatch()
    out = {}
    call_hide = bytes([0xD4]) + patch.syms.get('hide_fig', 0).to_bytes(2, 'little')
    out['erase leaves the sprite'] = (BubblePatch(rom_code=_rom_with(patch, 'e_erase', call_hide, b'\0\0\0')), 'verify')
    out['draw R one short'] = (BubblePatch(rom_code=_rom_with(patch, 'e_draw', b'\x3E\x71', b'\x3E\x70')), 'verify')
    pg = bytearray(patch.hpage)
    for i in range(256):
        a, b = pg[CONV + i], pg[CONV + 256 + i]
        sw = {1: 0, 0: 1}
        pg[CONV + i] = sw.get(a >> 4, a >> 4) << 4 | sw.get(a & 15, a & 15)
        pg[CONV + 256 + i] = sw.get(b >> 4, b >> 4) << 4 | sw.get(b & 15, b & 15)
    out['black and transparent swapped'] = (BubblePatch(page=bytes(pg)), 'verify')
    pg = bytearray(patch.hpage)
    pg[MUTT:MUTT + 8] = bytes(8)
    out['no mutable ranges'] = (BubblePatch(page=bytes(pg)), 'unit')
    call_all = bytes([0xC4]) + patch.syms.get('hide_all', 0).to_bytes(2, 'little')
    out['hide-all ignored'] = (BubblePatch(rom_code=_rom_with(patch, 'e_isr', call_all, b'\0\0\0')), 'unit')
    spd = bytes([0x3A]) + 0x0002.to_bytes(2, 'little') + b'\xED\x92\x07'      # LD A,(V_SPD) / NEXTREG 7,A
    out['speed left at 28 MHz'] = (BubblePatch(rom_code=_rom_with(patch, 'e_draw', spd, b'\x3E\x03\xED\x92\x07\x00')), 'unit')
    # the main-loop paths
    out['B / C erase leaves the sprite'] = (BubblePatch(rom_code=_rom_with(patch, 'e_xerase', b'\xED\x92\x38', b'\0\0\0')), 'verify')
    out['main-loop R one short (B)'] = (BubblePatch(rom_code=_rom_with(patch, 'e_bdraw', b'\xC6\x7B', b'\xC6\x7A')), 'verify')
    code = bytearray(patch.rom_code)
    bt = patch.syms['BTAB'] - ROM_ORG
    for k in range(N_BT_):                      # every B entry shows the next entry's pattern
        code[bt + 4 * k + 2] = patch.look.btab[(k + 1) % N_BT_][1]
    out['B images one entry off'] = (BubblePatch(rom_code=bytes(code)), 'verify')
    code = bytearray(patch.rom_code)
    et = patch.syms['ETAB'] - ROM_ORG
    for k in range(len(patch.look.etab)):
        code[et + 5 * k + 2] ^= 0x55            # no checksum matches: the E images never shown
    out['E checksums wrong'] = (BubblePatch(rom_code=bytes(code)), 'verify80')
    enh = BubblePatch(look='enhanced')
    pg = bytearray(enh.hpage)
    r0, r1 = RECS, RECS + 12                    # the first two records swap their store places
    pg[r0 + 4:r0 + 6], pg[r1 + 4:r1 + 6] = bytes(pg[r1 + 4:r1 + 6]), bytes(pg[r0 + 4:r0 + 6])
    for k in range(len(enh.look.records)):      # and every record the next one's
        a, b = RECS + 12 * k, RECS + 12 * ((k + 1) % len(enh.look.records))
        pg[a + 4:a + 6] = bytes(enh.hpage[b + 4:b + 6])
    out['Enhanced: every record shows the next record\'s image'] = (BubblePatch(look='enhanced', page=bytes(pg)), 'verify')
    pg = bytearray(enh.hpage)
    for k in range(len(enh.look.records)):
        pg[RECS + 12 * k + 7] = 0               # no check bytes: the Baron's first pose for all three
    out['Enhanced: the Baron\'s poses not told apart'] = (BubblePatch(look='enhanced', page=bytes(pg)), 'unit')
    return out


def negative_results(states, rzx_path, frames=1200, say=print):
    """Each broken build must fail its check -> (all caught, lines). 'verify80' runs on the level 80 recording
    (beside rzx_path: the boss's 32 x 32 blits from its first frames)."""
    lines, ok = [], True
    for name, (bad, where) in negative_patches().items():
        if where == 'verify':
            c, _ = verify(bad, rzx_path, stop=frames)
        elif where == 'verify80':
            c, _ = verify(bad, os.path.join(os.path.dirname(rzx_path), 'bubblelevel80.rzx'), stop=frames)
        else:
            c = unit_tests(bad, states)
        fails = sum(v for k, v in c.items() if str(k).endswith('!'))
        caught = fails > 0
        ok &= caught
        lines.append('Negative  : %-30s %s (%d failures)' % (name, 'caught' if caught else 'NOT CAUGHT', fails))
        say(lines[-1])
    return ok, lines


# ------------------------------------------------------------------------------------------- the whole run

START = 'bubble_bobble.z80'                 # bubble.rzx's start state (right after the tape load), beside the recordings
LOADING = 'bubble_bobble_loading.scr'       # the tape's loading picture, unpacked (the TZX holds it packed: SCR1)
LOADING_MD5 = '1c0871df3bdcbd2bb013b29c3803b73e'


def loading_variant(spr, screen, out):
    """The sprite build with the loading picture in the .nex header (byte 10 = 2): the .nxc shows it while it patches."""
    d = open(spr, 'rb').read()
    head = bytearray(d[:512])
    head[10], head[133] = 2, 50
    open(out, 'wb').write(bytes(head) + screen + d[512:])
    return out


LOOKS = (('plain', '_sprites'), ('enhanced', '_enhanced'))


def builds(z80, out, name, say=print):
    """The plain .nex, the sprite build in each look, with boot checks -> (plain, {look: path}, problems)."""
    load_table(os.path.dirname(os.path.abspath(z80)))
    plain = os.path.join(out, name + '.nex')
    build_plain(z80, plain)
    bad = boot_check(plain, z80)
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
    spr = {}
    for look, suffix in LOOKS:
        path = os.path.join(out, name + suffix + '.nex')
        build(z80, path, look=look)
        b2 = boot_check(path, z80, BubblePatch(look=look))
        say('%-10s: %s  %s  boot %s' % ('Sprites' if look == 'plain' else 'Enhanced', os.path.basename(path), md5(path),
                                       'OK' if not b2 else 'MISMATCH %s' % str(b2[:3])[:300]))
        spr[look] = path
        bad += b2
    return plain, spr, bad


def sheets(nex_path, out_dir, layout=None, say=print):
    """The colour sheets of a build in the painting's own layout (converted: the engine's identity; drawn with the map
    that reproduces the build): Bubble_Bobble_PAINTING_SPRITES.png / _REFERENCE_ALL_SPRITES.png + layouts."""
    from . import coloursheet as cs, recolour as RC
    import sys
    nex = open(nex_path, 'rb').read()
    mod = sys.modules[__name__]
    cmap, where = RC.current_map(nex, mod, nex_path)
    if cmap is None:
        raise ValueError('no colour map reproduces %s' % nex_path)
    lay = json.load(open(layout or os.path.join(_TABLE.get('dir', ''), ART.LAYOUT)))
    lay['identity'] = colour_identity(nex_peek(nex))
    lay['colours'] = {}
    os.makedirs(out_dir, exist_ok=True)
    tmp = os.path.join(out_dir, '.converted_layout.json')
    json.dump(lay, open(tmp, 'w'))
    out = []
    for kind in ('PAINTING_SPRITES', 'REFERENCE_ALL_SPRITES'):
        stem = os.path.join(out_dir, 'Bubble_Bobble_' + kind)
        cs.redraw(tmp, RC.entries(cmap), stem + '.png', stem + '_layout.json')
        out.append(stem + '.png')
    os.remove(tmp)
    say('Sheets    : %s (map: %s)' % (', '.join(os.path.basename(x) for x in out), where))
    return out


def auto(a, z80, name, out, say):
    """The plain .nex and both looks' sprite builds with boot checks, the loading-picture variants, recolour both
    ways, the lockstep verify of each recording in each look (chunks side by side), the unit cases and the negative
    controls (whole runs only)."""
    import time
    say('Game      : %s' % name)
    say('Engine    : bubble_bobble (every moving figure as 4-bit sprites over the original ULA: the figure engine\'s in '
        'the handler, the objects, OR figures and 32 x 32 items in the main loop; one colour a kind, and Enhanced '
        'colours from the owner\'s painting)')
    plain, spr, bad = builds(z80, out, name, say)
    ok = not bad
    scr = os.path.join(os.path.dirname(os.path.abspath(z80)), LOADING)
    if os.path.exists(scr):
        screen = open(scr, 'rb').read()
        if hashlib.md5(screen).hexdigest() != LOADING_MD5:
            ok = False
            say('Loading   : %s is not the tape\'s picture (MD5): FAIL' % LOADING)
        else:
            for look, path in spr.items():
                ld = loading_variant(path, screen, path[:-4] + '_loading.nex')
                say('Loading   : %s  %s (screen %s)' % (os.path.basename(ld), md5(ld), LOADING_MD5))
    manifest = {'default': name + '_sprites.nex', 'loading': name + '_sprites_loading.nex', 'plain': name + '.nex',
                'colours': {'Enhanced': {'default': name + '_enhanced.nex', 'loading': name + '_enhanced_loading.nex'}}}
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump(manifest, f, indent=1)
    enh, pl = open(spr['enhanced'], 'rb').read(), open(spr['plain'], 'rb').read()
    cmap = load_colours()
    r1, r2 = recolour(enh, cmap)[0], recolour(pl, cmap)[0]
    rc_ok = r1 == enh and r2 == enh
    ok = ok and rc_ok
    say('Recolour  : the Enhanced build from its own map %s, from the one-colour build %s -> %s' % (
        'same' if r1 == enh else 'DIFFERS', 'same' if r2 == enh else 'DIFFERS', 'PASS' if rc_ok else 'FAIL'))
    stop = getattr(a, 'quick', None)
    states = {}
    for look, _ in LOOKS:
        patch = BubblePatch(look=look)
        for r in [x for x in (getattr(a, 'rzx', None) or []) if x.lower().endswith('.rzx')]:
            t = time.time()
            c, ex = verify_parallel(patch, r, stop=stop)
            fails = {k: v for k, v in c.items() if str(k).endswith('!')}
            ok = ok and not fails and c['frames'] > 0
            say('Verify    : %s, %s: %d frames in lockstep; draws A %d, A\' %d, D %d, B %d, C %d, E %d; erases %d + %d '
                'main loop; %d hide-alls; %d sprite pixels against the original draws (+ %d main loop), %d at frame '
                'ends; %d painted, %d not; %.0fs -> %s' % (
                    os.path.basename(r), look, c['frames'], c['draws, path A'], c["draws, path A'"], c['draws, path D'],
                    c['draws, path B'], c['draws, path C'], c['draws, path E'], c['erases'],
                    c['erases, path B'] + c['erases, path C'] + c['erases, path E'], c['hide-alls'],
                    c['draw pixels compared'], c['main-loop draw pixels compared'], c['layer pixels compared'],
                    c['Enhanced draws of a painted image'], c['Enhanced draws with no painted image'],
                    time.time() - t, 'IDENTICAL' if not fails else 'FAILED %s' % fails))
            for k, v in ex.items():
                say('            %s: %s' % (k, str(v)[:300]))
            if look == 'plain' and not states:
                _, _, states = verify(patch, r, stop=4000, collect=4)
    if states:
        for look, _ in LOOKS:
            u = unit_tests(BubblePatch(look=look), states)
            uf = {k: v for k, v in u.items() if str(k).endswith('!')}
            ok = ok and not uf and u['speed cases'] > 0 and u['hide-all cases'] > 0
            say('Unit      : %s: %d speed cases, %d cache cases (%d misses), Bob, unknown struct, rewritten copy, '
                'hide-all (%d figures shown), %d main-loop requests, %d main-loop images, %d painted images -> %s' % (
                    look, u['speed cases'], u['cache cases'], u['cache misses in the cache cases'],
                    u['figures shown before the hide-all'], u['request cases'], u['main-loop image cases'],
                    u['painted image cases'], 'PASS' if not uf else 'FAIL %s' % uf))
        if not stop:
            neg_ok, _ = negative_results(states, [x for x in a.rzx if x.lower().endswith('.rzx')][0], say=say)
            ok = ok and neg_ok
            from . import bubble_bobble_tape as TAPE           # the .nxc's tape route: loader, controls, installer
            ok = TAPE.checks(os.path.dirname(os.path.abspath(z80)), out, say) and ok
    elif any(x.lower().endswith('.rzx') for x in (getattr(a, 'rzx', None) or [])):
        ok = False
        say('Unit      : no states from the recordings: FAIL')
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok


def _main(argv=None):
    """python -m nexclash.bubble_bobble sheet BUILD.nex -o DIR [--layout PAINTING_LAYOUT]: the colour sheets of a build."""
    import argparse
    ap = argparse.ArgumentParser(prog='python -m nexclash.bubble_bobble')
    sub = ap.add_subparsers(dest='cmd', required=True)
    sh = sub.add_parser('sheet', help='the colour sheets of a build, in the painting\'s layout')
    sh.add_argument('nex')
    sh.add_argument('-o', '--out', required=True)
    sh.add_argument('--layout', help='the painting layout (default: the reference folder\'s, from $NEXCLASH_REFERENCE)')
    a = ap.parse_args(argv)
    layout = a.layout or os.path.join(os.environ.get('NEXCLASH_REFERENCE', ''), 'bubble_bobble', ART.LAYOUT)
    load_table(os.path.dirname(layout))
    sheets(a.nex, a.out, layout)


if __name__ == '__main__':
    _main()
