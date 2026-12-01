"""Rick Dangerous (Firebird / Core Design 1989), the 128K run: every figure becomes 4-bit hardware sprites.

Facts, design and results: games/rick_dangerous.md. Hooks: asm/rick_dangerous_hooks.asm (profile
docs/profiles/rick_dangerous.json, `python tools/asm2profile.py rick_dangerous`).

The game composes figures into private composite cells and a copier puts the dirty cells on the screen. The
build turns the seven stores of the masked draw into loads (same T-states), so the composites keep the
scenery, records each figure at the draw's entry (pattern set built from the game's graphics and mask, cells
the copier will not show cleared) and shows the recorded figures at the copier's entry.

Verification (verify): the original and the patched machine replay the RZX side by side, frame by frame.
The patched machine does not count the hooks' instruction fetches (a site's JP counts as the original
instructions it replaces), so interrupts land at the same game instruction in both. At every frame end the
registers (all but R, T) and all RAM but the screen bitmap and the composite cells must be equal; at every
copier return the original's screen bitmap must equal the patched ULA under the sprites (a sprite's body pixel
over an original ink pixel, its black line over an original paper pixel, elsewhere the ULA bit unchanged) and
each shown figure's palette bank must be its model colour; no draw store may write in the patched machine.
"""
import collections
import hashlib
import json
import os

from .hooklib import CMP as _CMP

RECORD = 'rick_dangerous'
_HERE = os.path.dirname(os.path.abspath(__file__))

ALT_PAGE = 24                   # the alt ROM image's copy source (0x2000-0x3FFF), bank 12's first page
HP = 26                         # the hook state page, MMU slot 6 while a hook runs (bank 13)
ROM_LO = 0x2000                 # tables 0x2000-0x27FF, code from ROM_ORG
ROM_ORG = 0x2800
TAIL_ADDR = 0x6040              # 0x6040-0x647E: never read or written in the whole recording (scan)
NOBJ = 12
OBJ_BASE = 0xEAA7               # twelve 30-byte object records

# the seven stores of the masked draw: LD (IY+d),A (FD 77 d) -> LD A,(IY+d) (FD 7E d)
STORES = (0xA478, 0xA480, 0xA488, 0xA6B3, 0xA6BC, 0xA6C4, 0xA6CC)
DRAW_STORE_PCS = (0xA477, 0xA47F, 0xA487, 0xA6B2, 0xA6BB, 0xA6C3, 0xA6CB)
SITES_ORIG = {0xA427: 'ed7390a4', 0xA5EA: 'ed73d6a6', 0xA267: '3eff32006f', 0xA83E: '3eff32006f',
              0xAE80: '3eff320070', 0xAEA4: '3eff32ff6a', 0xAB0D: '210040', 0xE385: 'cd97aa'}
SITE_SYM = {0xA427: 'e_al', 0xA5EA: 'e_sh', 0xA267: 'e_cp', 0xA83E: 'e_rd', 0xAE80: 'e_su', 0xAEA4: 'e_sd', 0xAB0D: 'e_cl',
            0xE385: 'e_go'}
SITE_OPCODE = {0xE385: 0xCD}                # a CALL site keeps its opcode (the rest: JP)
# the site's JP counts as the original instructions it replaces (RZX fetches): LD (nn),SP = 2; LD A,n + LD (nn),A = 2
SITE_FETCH = {0xA427: 2, 0xA5EA: 2, 0xA267: 2, 0xA83E: 2, 0xAE80: 2, 0xAEA4: 2, 0xAB0D: 1, 0xE385: 1}
SITE_BACK = {0xA427: 0xA42B, 0xA5EA: 0xA5EE, 0xA267: 0xA26C, 0xA83E: 0xA843, 0xAE80: 0xAE85, 0xAEA4: 0xAEA9, 0xAB0D: 0xAB10,
             0xE385: 0xAA97}
NO_PICTURE = ((0xA267, 0xA2F6), (0xA83E, 0xA919), (0xAB0D, 0xAB22))   # a frame ending inside a copy (with 0xA8C9, which both
                                                                    # call after the commit) or the clear: the ULA is half
                                                                    # written (no frame-end picture check)
PAIR_SITES = (0xA267, 0xA83E, 0xAE80, 0xAEA4)  # replace two 1-fetch instructions: a frame can end between them
INTERIORS = tuple(a + k for a, o in SITES_ORIG.items() for k in range(1, len(o) // 2))
FRAME_PICTURE = 2                   # every 2nd frame end with no copier return: the picture checked
COPY_RETURNS = {0xE43B, 0xE37D, 0xADF9, 0xAE2E, 0xA7D6}     # after CALL 0xA267 (4 callers) and CALL 0xA83E
# A frame can end inside the figure walk (its cell copies and the draw) or a copy of composite cells: A / F then hold a composite byte, which
# differs (no figure in the patched composites) and is dead after (the next load / the next byte's LDI)
AF_SPANS = ((0xA2F6, 0xA749), (0xA749, 0xA767), (0xA267, 0xA2F6), (0xA83E, 0xA8C9))
DRAW_SP = ((0xA42B, 0xA493, 0xA490), (0xA5EE, 0xA6DA, 0xA6D6))   # draw span, where it keeps the stack pointer
CMP = _CMP                      # R excluded: the game never reads R (no LD A,R in its code; games/rick_dangerous.md)
SCREEN_PIX = (0x4000, 0x5800)
COMPOSITE = (0x5CF8, 0x6500)    # composite cells 1-254 (0x5CF0 + 8 x index): figure pixels in the original only
# ---- figure colours: the owner's approved colours (2026-11-30), data in docs/profiles ----
# PALETTE_FILE: palette bank -> [name, RRRGGGBB]; KINDS_FILE: graphics address -> bank (each figure kind its colour);
# ENHANCED: the Enhanced set's map (the approved painting), each bank in its group's 16-colour palette
PALETTE_FILE = os.path.join(_HERE, '..', 'docs', 'profiles', RECORD + '_palette.json')
KINDS_FILE = os.path.join(_HERE, '..', 'docs', 'profiles', RECORD + '_kinds.json')
ENHANCED = os.path.join(_HERE, '..', 'docs', 'profiles', RECORD + '_enhanced.json')
OVPAGE, NOVP, OV_BANK = 28, 10, 14             # the painting's tables (asm OVPAGE, 2 pages) and images (asm IMGPAGE,
NTAB, NIMG = 2, 54                             # 8 pages: the 54 graphics slots' images, both mirrors): banks 14-18,
OV_BANKS = tuple(range(OV_BANK, OV_BANK + NOVP // 2))   # empty by default
OV_INDEX = 32                                  # 3 bytes a kind entry: list page, address (page 0xFF: nothing painted)
OV_LISTS = OV_INDEX + 3 * 56


def load_palette(path=PALETTE_FILE):
    """The default colours: 16 (name, RRRGGGBB) by palette bank."""
    with open(path) as f:
        rows = json.load(f)
    if len(rows) != 16 or any(type(v) is not int or not 0 <= v <= 255 for _, v in rows):
        raise ValueError('%s: sixteen [name, RRRGGGBB] rows wanted' % path)
    return tuple((n, v) for n, v in rows)


def load_kinds(path=KINDS_FILE):
    """[(graphics address, palette bank)] in the asm's kind-table order, and the fallback bank."""
    with open(path) as f:
        k = json.load(f)
    t = [(k['address_base'] + k['stride'] * i, b) for i, b in enumerate(k['slot_banks'])]
    t += [(int(a, 16), b) for a, b in sorted(k['ram_address_banks'].items())]
    if len(t) != 56:
        raise ValueError('%s: 56 figure kinds wanted' % path)
    return t, k['fallback_bank']


PALETTE = load_palette()
KIND_TABLE, FALLBACK_BANK = load_kinds()
KIND_BANK = dict(KIND_TABLE)


def kind_bank(gfx):
    """The palette bank of a figure drawn from graphics gfx (asm `kind`)."""
    return KIND_BANK.get(gfx, FALLBACK_BANK)


def kind_index(gfx):
    return next((i for i, (a, _) in enumerate(KIND_TABLE) if a == gfx), None)


def load_enhanced(path=ENHANCED):
    """The Enhanced set's map: {key: [check, bank, 8 colours]} + 'palette' (the shared group's 16 RRRGGGBB) +
    'bank_palettes' (each bank's 16), or None when there is no file ({} for an empty map: the default build).
    Keys: 'AAAA/GG': graphics byte GG of the figure at address AAAA."""
    from . import coloursheet as cs
    if not os.path.exists(path):
        return None
    m = cs.load(path)
    with open(path) as f:
        d = json.load(f)
    if m:
        m['palette'] = d.get('palette') or list(BANK_PALETTES[0])
        m['bank_palettes'] = d.get('bank_palettes') or [list(p) for p in BANK_PALETTES]
    return m


# the painting's palettes (the approved sheet's two groups): figures shared with Rick Dangerous 2, and the rest
_SHARED = (0, 0, 200, 104, 169, 204, 241, 249, 13, 52, 43, 51, 73, 109, 146, 219)
_OWN = (0, 0, 192, 173, 241, 10, 14, 40, 76, 68, 136, 204, 73, 109, 145, 182)
BANK_PALETTES = tuple(_OWN if b in (4, 5, 6, 7, 8, 9, 10, 11, 14) else _SHARED for b in range(16))


def pen_of(bank, pals):
    """The Enhanced palette index of a figure kind's default colour (a body pixel the painting left alone)."""
    v = PALETTE[bank][1]
    return next((i for i in range(2, 16) if pals[bank][i] == v), 2)


def paint_lists(cmap, peek):
    """{kind entry: [(row, column, 8 colours)]} of the map, checked against the game's graphics (peek)."""
    out = collections.defaultdict(list)
    for key, e in cmap.items():
        if key in ('palette', 'bank_palettes'):
            continue
        a, g = key.split('/')
        a, g = int(a, 16), int(g, 16)
        i = kind_index(a)
        k, off = divmod(g, 6)
        if i is None or off > 2 or k >= 21 or e[0][:2] != '%02x' % peek(a + g):
            raise ValueError('Enhanced map key %s does not fit the graphics' % key)
        out[i].append((k, 2 - off, list(e[2])))
    return out


def override_pages(cmap, peek):
    """The OVPAGE pages (NOVP): the tables (NTAB pages: byte 0 = 1 for the Enhanced set, 1-16 the pen of each bank, the
    index at OV_INDEX by kind entry, then each painted kind's list: a count, then per graphics byte row x 4 + column and
    its 8 pixels' colours as 4 bytes, high nibble first, for the graphics in RAM), then the images of the NIMG graphics
    slots (image_bytes of expected_image, both mirrors). No map: all empty (the default build)."""
    t = bytearray(NOVP * 8192)
    t[OV_INDEX:OV_LISTS] = b'\xFF' * (OV_LISTS - OV_INDEX)
    if not cmap:
        return bytes(t)
    lists = paint_lists(cmap, peek)
    for i, (a, _) in enumerate(KIND_TABLE[:NIMG]):         # IMGPAGE: entry 2 x kind + mirror, 512 bytes, 16 a page
        for m in (0, 1):
            o = NTAB * 8192 + (2 * i + m) * 512
            t[o:o + 512] = image_bytes(expected_image(peek, a, m, cmap, lists))
    pals = cmap['bank_palettes']
    t[0] = 1
    for b in range(16):
        t[1 + b] = pen_of(b, pals)
    pos = OV_LISTS
    for i, ents in sorted(lists.items()):
        data = bytes([len(ents)]) + b''.join(bytes([r << 2 | c]) + bytes(n[2 * j] << 4 | n[2 * j + 1] for j in range(4))
                                              for r, c, n in sorted(ents))
        if pos // 8192 != (pos + len(data) - 1) // 8192:
            pos = (pos // 8192 + 1) * 8192
        t[pos:pos + len(data)] = data
        t[OV_INDEX + 3 * i:OV_INDEX + 3 * i + 3] = bytes([pos // 8192, pos % 8192 & 255, pos % 8192 >> 8])
        pos += len(data)
    if pos > NTAB * 8192:
        raise ValueError('Enhanced map: the override tables need %d bytes' % pos)
    return bytes(t)


def image_bytes(img):
    """A 21 x 24 image as the hooks' BUF holds it (512 bytes): rows 0-15 in P0 (x 0-15, 8 bytes a row) and P1 (x 16-23,
    from 0x80), rows 16-20 in P2 (0x100) and P3 (0x180); two pixels a byte, the left one high."""
    b = bytearray(512)
    for y in range(21):
        for x in range(24):
            o = (0x100 if y >= 16 else 0) + (y & 15) * 8 + (x // 2 if x < 16 else 0x80 + (x - 16) // 2)
            b[o] |= img[y][x] << (0 if x & 1 else 4)
    return bytes(b)


def palette_table(cmap=None):
    """The set-up's 16 x 16 sprite palette: the default (transparent, the black line, the kind's colour twice), or the
    Enhanced set's: each bank its group's 16."""
    if cmap:
        return b''.join(bytes(p) for p in cmap['bank_palettes'])
    return b''.join(bytes([0, 0, c, c] + [0] * 12) for _, c in PALETTE)


def kindtab_bytes():
    return b''.join(bytes([a & 255, a >> 8, b]) for a, b in KIND_TABLE)


def expected_image(peek, gfx, mirror, cmap, lists):
    """The hook's whole image of a figure (21 rows x 24 pixels) in the Enhanced set: 0 transparent, 1 the black line,
    the painted colour, else the kind's pen."""
    paint = {}
    i = kind_index(gfx)
    for r, c, nib in lists.get(i, ()):
        for k in range(8):
            if nib[k]:
                paint[r, c * 8 + k] = nib[k]
    pen = pen_of(kind_bank(gfx), cmap['bank_palettes'])
    img = [[0] * 24 for _ in range(21)]
    for y in range(21):
        row = [peek(gfx + 6 * y + j) for j in range(6)]
        for x in range(24):
            c, b = divmod(x, 8)
            gb, mb = row[(2, 1, 0)[c]], row[(3, 5, 4)[c]]
            v = (2 if gb >> (7 - b) & 1 else 0) | (0 if mb >> (7 - b) & 1 else 1)
            if v >= 2:
                v = paint.get((y, x), pen)
            img[y][23 - x if mirror else x] = v
    return img


def _profile_path():
    return os.path.join(_HERE, '..', 'docs', 'profiles', RECORD + '.json')


def load_profile():
    with open(_profile_path()) as f:
        return json.load(f)


def is_rick_dangerous(snap):
    """True only for Rick Dangerous's 128K run: the copier, the figure walk and the aligned draw's entry."""
    try:
        sg = load_profile()['signature']
    except FileNotFoundError:
        return False
    if snap.machine == '48K':
        return False
    return all(bytes(snap.memory[int(a, 16):int(a, 16) + len(bytes.fromhex(v))]) == bytes.fromhex(v)
               for a, v in sg.items())


def tables():
    """0x2000-0x27FF: table j (0-3) at 0x2000 + 256 j: graphics byte -> pattern byte j (pixels 2j, 2j+1; nibble 2
    per set bit); at 0x2400 + 256 j: mask byte -> pattern byte j (nibble 1 per clear bit). Body = 2 or 3."""
    t = bytearray(0x800)
    for j in range(4):
        for v in range(256):
            hi, lo = v >> (7 - 2 * j) & 1, v >> (6 - 2 * j) & 1
            t[256 * j + v] = (2 * hi) << 4 | 2 * lo
            t[0x400 + 256 * j + v] = (0 if hi else 1) << 4 | (0 if lo else 1)
    return bytes(t)


class RickPatch:
    name = 'Rick Dangerous figures -> hardware sprites (alt ROM images 0 + 1, state page 26 at slot 6)'

    def __init__(self, prof=None, rom_code=None, neutralise=True, enhanced=None, peek=None):
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        code = bytearray(rom_code if rom_code is not None else bytes.fromhex(h['rom']))
        kt = self.syms['kindtab'] - ROM_ORG
        code[kt:kt + 3 * len(KIND_TABLE)] = kindtab_bytes()
        self.rom_code = bytes(code)
        setup = bytearray(bytes.fromhex(h['setup']))
        sp = self.syms['pal'] - self.syms['setup']
        setup[sp:sp + 256] = palette_table(enhanced)
        self.stub_extra = bytes(setup)
        self.enhanced = enhanced
        if enhanced and peek is None:
            raise ValueError('an Enhanced build needs the game\'s graphics (peek)')
        self.overrides = override_pages(enhanced, peek)
        self.setup_call = 0xD000
        self.hook_page_data = b''
        self.uses_printer_buffer = False
        self.keep_printer_buffer = True     # the game's mirror table and other data at 0x5B00 (NEXLOAD overwrites it)
        self.tail_addr = TAIL_ADDR
        self.regblock = ROM_ORG + len(self.rom_code)
        if self.regblock != self.syms['rom_end']:
            raise ValueError('hook code length differs from the profile symbols')
        if self.regblock + 20 > 0x3D00:
            raise ValueError('hooks reach 0x3D00')
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_LO, self.regblock + 20)
        self.altrom0 = self.altrom
        pg = bytearray(8192)
        pg[0:0x800] = tables()
        pg[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        self.page = pg
        self.sites = [(a, bytes.fromhex(o), bytes([SITE_OPCODE.get(a, 0xC3)]) + self.syms[SITE_SYM[a]].to_bytes(2, 'little')
                       + bytes.fromhex(o)[3:]) for a, o in SITES_ORIG.items()]
        if neutralise:
            self.sites += [(a, b'\x77', b'\x7e') for a in STORES]
        self._banks()

    def _banks(self):
        self.extra_banks = {12: bytes(self.page) + bytes(8192), 13: bytes(16384)}
        for k, b in enumerate(OV_BANKS):
            self.extra_banks[b] = self.overrides[16384 * k:16384 * (k + 1)]

    def apply(self, snap):
        from . import z80tonex as zt
        if not snap.is128 or snap.port7ffd & 7 != 0:
            raise ValueError('Rick Dangerous patch expects the 128K start (7FFD bank 0)')
        ram = {5: bytearray(snap.banks[5]), 2: bytearray(snap.banks[2]), 0: bytearray(snap.banks[0])}

        def where(a):
            return (5, a - 0x4000) if a < 0x8000 else ((2, a - 0x8000) if a < 0xC000 else (0, a - 0xC000))
        for a, old, new in self.sites:
            for k in range(len(old)):
                b, o = where(a + k)
                if ram[b][o] != old[k]:
                    raise ValueError('unexpected code at 0x%04X' % (a + k))
            for k, v in enumerate(new):
                b, o = where(a + k)
                ram[b][o] = v
        regs = zt.build_tail(snap, 0x8000, self.slot1, True)[3]
        self.page[self.regblock - 0x2000:self.regblock - 0x2000 + len(regs)] = regs
        self._banks()
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[5]), bytes(ram[2]), bytes(ram[0])

    def rom_image(self):
        """The alt ROM image 0 the game sees (ROM 0 selected): the 128K editor ROM + the build's bytes."""
        from . import z80tonex as zt
        img = bytearray(zt.rom128_0())
        lo, hi = self.altrom0
        img[lo:hi] = self.page[lo - 0x2000:hi - 0x2000]
        return bytes(img)


def static_check(code, org):
    """No hook instruction writes IX, IY, I, R or the interrupt mode, no code at 0x3D00-0x3DFF. DI / EI only in the
    copier and scroll hooks' IFF save and restore (HLIB_IFF_DI / _EI)."""
    from .simrun import disasm
    mem = [0] * 65536
    mem[org:org + len(code)] = list(code)
    bad, a, ei = [], org, 0
    while a < org + len(code):
        t, n = disasm(mem, a)
        u = t.upper()
        if u.startswith(('LD IX', 'LD IY', 'POP IX', 'POP IY', 'INC IX', 'INC IY', 'DEC IX', 'DEC IY', 'ADD IX',
                         'ADD IY', 'LD I,', 'LD R,', 'IM ', 'EX (SP),I', 'HALT')):
            bad.append((hex(a), t))
        if u == 'EI':
            ei += 1
        a += n
    if org + len(code) > 0x3D00:
        bad.append('code reaches 0x3D00')
    if ei != 6:
        bad.append(('EI count (the copier, scroll and clear hook exits)', ei))
    return bad


def boot_check(nex, z80, patch=None):
    """Boot the NEX in the Next model (nextboot.boot) to the snapshot PC: registers, the NEX banks = the (patched)
    snapshot's, RAM but the tail, MMU, paging (7FFD = 0: ROM 0), $8C, alt ROM image 0 hook bytes, sprites on."""
    import copy
    from . import nextboot, z80tonex as zt
    s = zt.Z80Snapshot(z80)
    if patch is not None:
        patch = copy.deepcopy(patch)
        patch.apply(s)
    bad = []
    for nexload in (True, False):           # NEXLOAD overwrites 0x5B00-0x5BFF: the stub puts the snapshot's back
        st = nextboot.boot(nex, s.pc, nexload=nexload)
        _boot_compare.nex = nex
        bad += _boot_compare(st, s, patch, nexload)
    return bad


def _boot_compare(st, s, patch, nexload):
    from . import nextboot
    R, mem = st['R'], st['mem']
    bad = [b + (('NEXLOAD',) if nexload else ()) for b in st['bad'] if not b[0] == 'read of ROM 0']
    w = lambda h, l: R[h] * 256 + R[l]
    got = [w(2, 3), w(4, 5), w(6, 7), w(0, 1), w(8, 9), w(10, 11), w(18, 19), w(20, 21), w(22, 23),
           w(16, 17), R[12], R[14], R[27], R[26]]
    exp = [s.bc, s.de, s.hl, s.a * 256 + s.f, s.ix, s.iy, s.bc_, s.de_, s.hl_, s.a_ * 256 + s.f_,
           s.sp, s.i, s.im, s.iff1]
    bad += [('register', i, g, e) for i, (g, e) in enumerate(zip(got, exp)) if g != e]
    banks, _, _ = nextboot.load_nex(st['nex'] if 'nex' in st else _boot_compare.nex)
    for b in range(8):
        if bytes(banks[b]) != bytes(s.banks[b]):
            bad.append(('NEX bank differs from the (patched) snapshot', b))
    ram = s.banks[5] + s.banks[2] + s.banks[0]
    t0, t1 = TAIL_ADDR, TAIL_ADDR + 96
    diffs = [a for a in range(0x4000, 0x10000) if mem[a] != ram[a - 0x4000] and not t0 <= a < t1]
    if diffs:
        bad.append(('RAM differs', len(diffs), [hex(a) for a in diffs[:6]], 'NEXLOAD' if nexload else ''))
    if st['p7ffd'] != s.port7ffd or st['p1ffd'] != 0:
        bad.append(('paging', hex(st['p7ffd']), hex(st['p1ffd'])))
    if st['mmu'] != [0xFF, 0xFF, 10, 11, 4, 5, 0, 1]:
        bad.append(('MMU', st['mmu']))
    if patch is not None:
        lo, hi = patch.altrom
        if bytes(st['alt'][0][lo:hi]) != bytes(patch.page[lo - 0x2000:hi - 0x2000]):
            bad.append(('alt image 0 hook bytes differ',))
        if bytes(st['alt'][1][lo:hi]) != bytes(patch.page[lo - 0x2000:hi - 0x2000]):
            bad.append(('alt image 1 hook bytes differ',))
        if st['nr'].get(0x8C) != 0x80:
            bad.append(('$8C', st['nr'].get(0x8C)))
        if (0x15, 0x01) not in st['nrlog']:
            bad.append(('sprites not enabled',))
    elif st['nr'].get(0x8C, 0) != 0:
        bad.append(('$8C', st['nr'].get(0x8C)))
    return bad


def snap_peek(z80):
    """The start snapshot's memory as the game sees it (the graphics the Enhanced map keys)."""
    from skoolkit.snapshot import Snapshot
    m = Snapshot.get(z80).memory
    return lambda a: m[a]


def build(z80, out, name, say=print):
    """Plain + sprite builds with boot checks, and the Enhanced set (NAME_enhanced.nex: the map ENHANCED) when there is
    one -> (plain, sprites, problems)."""
    from . import z80tonex as zt
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    zt.convert(z80, plain, tail_req=TAIL_ADDR, quiet=True, keep_printer_buffer=True)
    bad = boot_check(plain, z80)
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
    patch = RickPatch()
    sc = static_check(patch.rom_code, ROM_ORG)
    say('Static    : hook code %d bytes at 0x%04X-0x%04X: %s' % (len(patch.rom_code), ROM_ORG, patch.regblock + 20,
                                                              'PASS' if not sc else 'FAIL %s' % sc[:4]))
    spr = os.path.join(out, name + '_sprites.nex')
    zt.convert(z80, spr, quiet=True, patch=patch)
    bad2 = boot_check(spr, z80, RickPatch())
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:300]))
    from . import recolour as rc
    cm = load_enhanced(rc.build_colours_path(ENHANCED))
    if cm is not None:
        peek = snap_peek(z80)
        enh = os.path.join(out, name + '_enhanced.nex')
        zt.convert(z80, enh, quiet=True, patch=RickPatch(enhanced=cm or None, peek=peek))
        bad3 = boot_check(enh, z80, RickPatch(enhanced=cm or None, peek=peek))
        say('Enhanced  : %s  %s  boot %s (%d painted graphics bytes)' % (os.path.basename(enh), md5(enh), 'OK' if not bad3 else
                                                                        'MISMATCH %s' % str(bad3[:3])[:300], len(rc.entries(cm)) - (1 if cm else 0)))
        bad2 = bad2 + bad3
    return plain, spr, bad + bad2 + sc


# ---------------------------------------------------------------------------------------------
# Lockstep verification
# ---------------------------------------------------------------------------------------------

class NextState:
    """The Next as the hooks drive it: NextRegs (NR 7 read back as the hardware composes it), the pattern port
    (0x303B selects, 0x5B writes on) and the attribute port (0x57: attribute 4 only when attribute 3 bit 6 is set)."""

    def __init__(s):
        s.nr = {7: 0}
        s.sel = 0
        s.pat = bytearray(16384)
        s.patp = 0
        s.attr = bytearray(640)
        s.an = s.ab = 0
        s.events = []
        s.pat_writes = 0

    def copy(s):
        n = NextState()
        n.nr, n.sel, n.pat, n.patp, n.attr, n.an, n.ab = dict(s.nr), s.sel, bytearray(s.pat), s.patp, bytearray(s.attr), s.an, s.ab
        return n

    def read(s, port):
        if port == 0x243B:
            return s.sel
        v = s.nr.get(s.sel, 0)
        return (v & 3) << 4 | (v & 3) if s.sel == 0x07 else v

    def write(s, port, v):
        lo = port & 0xFF
        if port == 0x243B:
            s.sel = v
        elif port == 0x253B:
            s.nr[s.sel] = v
        elif port == 0x303B:
            s.patp = (v & 0x3F) << 8 | (0x80 if v & 0x80 else 0)
            s.an, s.ab = v & 0x7F, 0
        elif lo == 0x5B:
            s.pat[s.patp & 0x3FFF] = v
            s.patp += 1
            s.pat_writes += 1
        elif lo == 0x57:
            s.attr[5 * s.an + s.ab] = v
            if s.ab == 3 and not v & 0x40:
                s.attr[5 * s.an + 4] = 0
                s.an, s.ab = (s.an + 1) & 127, 0
            elif s.ab == 4:
                s.an, s.ab = (s.an + 1) & 127, 0
            else:
                s.ab += 1
        else:
            return False
        return True


def sprite_pixels(ns, cache=None):
    """The visible sprites -> ({(x, y) screen: (value, bank, sprite)}, problems); sprite 127 on top; the screen only."""
    px, bad = {}, []
    a, pat = ns.attr, ns.pat
    for n in range(128):
        b0, b1, b2, b3, b4 = a[5 * n:5 * n + 5]
        if not b3 & 0x80:
            continue
        if not (b3 & 0x40 and b4 & 0x80):
            bad.append(('sprite %d is not a 4-bit anchor' % n, b3, b4))
            continue
        if b2 & 0x0E:
            bad.append(('sprite %d mirrored or rotated' % n, b2))
        X, Y = (b0 | (b2 & 1) << 8) - 32, (b1 | (b4 & 1) << 8) - 32
        base, bank = (b3 & 0x3F) << 8 | (b4 >> 6 & 1) << 7, b2 >> 4
        key = bytes(pat[base:base + 128])
        opq = cache.get(key) if cache is not None else None
        if opq is None:
            opq = []
            for r in range(16):
                for c in range(16):
                    v = key[r * 8 + c // 2]
                    v = v >> 4 if c % 2 == 0 else v & 15
                    if v:
                        opq.append((c, r, v))
            if cache is not None:
                if len(cache) > 4096:
                    cache.clear()
                cache[key] = opq
        for c, r, v in opq:
            x, y = X + c, Y + r
            if 0 <= x < 256 and 0 <= y < 192:
                px[x, y] = (v, bank, n)
    return px, bad


def _bit(scr, x, y):
    return scr[(y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x >> 3] >> (7 - (x & 7)) & 1


def _hud(get):
    """Row 1 cells the copier's 0xA8C9 keeps (dirty entries zeroed): the score and one icon per bullet, dynamite, life."""
    hud = set(range(0x6C21, 0x6C27))
    for first, count in ((0x6C29, get(0xA980)), (0x6C31, get(0xA971)), (0x6C39, get(0xA962))):
        hud |= set(range(first, first + min(count, 6)))
    return hud


def _cell_states(f, get):
    """1 shown, 2 clipped (no composite, or a HUD cell the copier keeps), 3 a composite off the screen."""
    base = 0x6B00 + ((f['y'] & 0x1F8) << 2) + (f['x'] >> 3)
    hud, cells = _hud(get), {}
    for (k, r), alloc in f['alloc'].items():
        a = base + r * 32 + k
        cells[k, r] = 2 if not alloc else (3 if not 0x6C00 <= a < 0x6F00 else (2 if a in hud else 1))
    return base, cells


def figure_model(get, ix, cols, iy):
    """The hook's record, from the state at the draw's entry: object, place, cell states, colour, check cell."""
    x, y = get(ix + 1), get(ix + 2) | get(ix + 3) << 8
    rows = 4 if y & 4 else 3
    idx0 = ((iy - (y & 7) - 0x5CF0) & 0xFFFF) >> 3
    base = 0x6B00 + ((y & 0x1F8) << 2) + (x >> 3)
    alloc, n = {}, idx0
    for k in range(cols):
        for r in range(rows):
            alloc[k, r] = get(base + r * 32 + k) == (n & 0xFF)
            n += 1
    f = dict(obj=(ix - OBJ_BASE) // 30, x=x, y=y, cols=cols, rows=rows, idx0=idx0, alloc=alloc,
             gfx=get(ix + 4) | get(ix + 5) << 8, mirror=get(ix + 6) & 1)
    base, cells = _cell_states(f, get)
    f['cells'] = cells
    kc, rc = ((x & 7) + 12) >> 3, ((y & 7) + 10) >> 3
    pick = (kc, rc) if cells.get((kc, rc)) == 1 else next((c for c in sorted(cells) if cells[c] == 1), None)
    f['shown'] = pick is not None
    if pick is not None:
        k, r = pick
        a = base + r * 32 + k
        f.update(bank=kind_bank(f['gfx']), check=a, check_idx=(idx0 + k * rows + r) & 0xFF)
    return f


def shift_model(f, get, dy, dc):
    """A room scroll's dirty-map shift: the figure moves with its composites, its cells derived again."""
    f['y'] += dy
    base, cells = _cell_states(f, get)
    f['cells'] = cells
    if not any(v == 1 for v in cells.values()):
        f['shown'] = False
    elif f['shown']:
        f['check'] += dc
    else:
        kc, rc = ((f['x'] & 7) + 12) >> 3, ((f['y'] & 7) + 10) >> 3
        k, r = (kc, rc) if cells.get((kc, rc)) == 1 else next(c for c in sorted(cells) if cells[c] == 1)
        a = base + r * 32 + k
        f.update(shown=True, bank=kind_bank(f['gfx']), check=a, check_idx=(f['idx0'] + k * f['rows'] + r) & 0xFF)


class PMem:
    """The patched machine's memory: alt ROM image 0 below 0x4000 (writes go nowhere), banks 5 / 2 / the 7FFD bank,
    the hook state page at 0xC000-0xDFFF while MMU slot 6 holds it. Records the hooks' writes into game RAM."""

    def __init__(s, banks, o7ffd, rom, regs, ovl=b''):
        s.banks = [list(b) for b in banks]
        s.rom = list(rom)
        s.ovl = ovl                             # the override tables (OVPAGE): MMU slot 0 while the paint reads them
        s.slot0 = None
        s.state = [0] * 8192
        s.R = regs
        s.mmu6 = False
        s.hookw = {}                            # game RAM a hook wrote and the game has not since: the hook's entry SP
        s.err = collections.Counter()
        s.store_writes = 0
        s.out7ffd(o7ffd)

    def out7ffd(s, v):
        s.o7ffd = v
        s.top = s.banks[v & 7]
        s.mmu6 = False                          # an unlocked 7FFD write maps the bank's pages into slots 6 / 7

    def __len__(s):
        return 0x20000

    def map0(s, v):
        if v == 0xFF:
            s.slot0 = None
        elif OVPAGE <= v < OVPAGE + NOVP:
            o = (v - OVPAGE) * 8192
            s.slot0 = list(s.ovl[o:o + 8192]) + [0] * max(0, 8192 - len(s.ovl[o:o + 8192]))
        else:
            s.err['slot 0 page %d!' % v] += 1
            s.slot0 = [0] * 8192

    def __getitem__(s, a):
        if a < 0x2000 and s.slot0 is not None:
            return s.slot0[a]
        if a < 0x4000:
            return s.rom[a]
        if a < 0x8000:
            return s.banks[5][a - 0x4000]
        if a < 0xC000:
            return s.banks[2][a - 0x8000]
        if a < 0xE000 and s.mmu6:
            return s.state[a - 0xC000]
        return s.top[a - 0xC000]

    def __setitem__(s, a, v):
        pc = s.R[24]
        if a < 0x4000:
            return
        if a < 0xE000 and a >= 0xC000 and s.mmu6:
            if pc >= 0x4000:
                s.err['game code wrote the hook state page!'] += 1
            s.state[a - 0xC000] = v
            return
        if pc < 0x4000:
            s.hookw[a] = HOOK_SP[0]
        else:
            s.hookw.pop(a, None)
            if pc in DRAW_STORE_PCS:
                s.store_writes += 1
        if a < 0x8000:
            s.banks[5][a - 0x4000] = v
        elif a < 0xC000:
            s.banks[2][a - 0x8000] = v
        else:
            s.top[a - 0xC000] = v


class _Tracer:
    """Port reads from the RZX frame (game) or the Next model (hooks: 0x243B / 0x253B); writes: 7FFD paging, Next ports."""

    def __init__(s, mem, ns, regs):
        s.mem, s.ns, s.R = mem, ns, regs
        s.data, s.index, s.end = b'', 0, 0
        s.err = collections.Counter()

    def read_port(s, registers, port):
        if s.ns is not None and port in (0x243B, 0x253B):
            return s.ns.read(port)
        if s.index < s.end:
            s.index += 1
            return s.data[s.index - 1]
        s.err['port readings exhausted (desync)!'] += 1
        return 0xFF

    def write_port(s, registers, port, value, offset=0):
        if s.ns is not None and s.ns.write(port, value):
            if registers[24] >= 0x4000:
                s.err['game code wrote a Next port!'] += 1
            return
        if port & 0x8002 == 0:
            s.mem.out7ffd(value)


def _machine(snap, patch=None):
    """(simulator, memory, tracer, NextState or None) at the snapshot's state; patched: the build's sites + alt ROM."""
    from skoolkit.simulator import Simulator
    from skoolkit.simutils import from_snapshot
    from skoolkit.pagingtracer import Memory
    from . import z80n
    if patch is None:
        sim = from_snapshot(Simulator, snap, config={'int_active': 0})
        tr = _Tracer(sim.memory, None, sim.registers)
        sim.set_tracer(tr)
        return sim, sim.memory, tr, None
    base = from_snapshot(Simulator, snap, config={'int_active': 0})
    banks = [list(b) for b in base.memory.banks]
    for a, old, new in patch.sites:
        for k, v in enumerate(new):
            b, o = (5, a + k - 0x4000) if a + k < 0x8000 else ((2, a + k - 0x8000) if a + k < 0xC000 else (0, a + k - 0xC000))
            if banks[b][o] != old[k]:
                raise ValueError('unexpected code at 0x%04X' % (a + k))
            banks[b][o] = v
    regs = list(base.registers)
    mem = PMem(banks, base.memory.o7ffd, patch.rom_image(), None, patch.overrides)
    sim = Simulator(mem, None, None, {'int_active': 0})
    sim.registers[:] = regs
    mem.R = sim.registers
    ns = NextState()

    def nextreg(r, v):
        if r == 0x56:
            if v == HP:
                if sim.registers[26]:
                    mem.err['slot 6 mapped with interrupts on!'] += 1
                mem.mmu6 = True
            elif v == 0:
                mem.mmu6 = False
            else:
                mem.err['slot 6 page %d!' % v] += 1
        elif r == 0x50:
            if v != 0xFF and sim.registers[26]:
                mem.err['slot 0 mapped with interrupts on!'] += 1
            mem.map0(v)
        ns.nr[r] = v
    z80n.install(sim, nextreg)
    tr = _Tracer(mem, ns, sim.registers)
    sim.set_tracer(tr)
    return sim, mem, tr, ns


HOOK_T = collections.Counter()      # T-states (3.5 MHz units) each site's hook ran, its calls: the verify reports them
HOOK_SP = [0]                       # the game's SP at the last hook entry (the copier, scroll and clear hooks push below it)


def _run_frame(sim, tr, fc, patched, on_pc=None):
    """Execute one RZX frame of fc fetches (patched: hook code at 0x0000-0x3FFF uncounted, a site's JP counted as the
    instructions it replaces). on_pc(pc) before each game instruction (pc in the watch set). -> (leftover fc (<= 0), the
    PC of the last game instruction run: SkoolKit's frame end tests that one for a HALT)."""
    R, mem, ops = sim.registers, sim.memory, sim.opcodes
    pc = R[24]
    while fc > 0:
        pc = R[24]
        if patched and pc < 0x4000:
            ops[mem[pc]]()
            continue
        if on_pc is not None and pc in on_pc.watch:
            on_pc(pc)
        op = mem[pc]
        if patched and pc in SITE_FETCH:
            t0 = R[25]
            HOOK_SP[0] = R[12]
            ops[op]()
            while R[24] < 0x4000:           # the whole hook, back to the game
                ops[mem[R[24]]]()
            HOOK_T[pc] += R[25] - t0
            HOOK_T[pc, 'n'] += 1
            fc -= SITE_FETCH[pc]
            continue
        if op == 0xDD or op == 0xFD:
            r0 = R[15]
            ops[op]()
            fc -= 2 - ((R[15] ^ r0) % 2)
        else:
            ops[op]()
            fc -= 2 if op == 0xCB or op == 0xED else 1
    return fc, pc


def _end_frame(sim, last):
    """As skoolkit.rzxplay: when the last instruction run was a HALT, step past it, then accept the interrupt."""
    R, mem = sim.registers, sim.memory
    R[25] = 0
    if R[26]:
        if mem[last] == 0x76:
            R[24] = (R[24] + 1) % 65536
        sim.accept_interrupt(R, mem, 0)


def _ram_diffs(om, pm, limit=8):
    """Addresses where the two machines' RAM differ, outside the screen bitmap and the composite cells."""
    out = []
    for b in range(8):
        ob, pb = om.banks[b], pm.banks[b]
        if ob == pb:
            continue
        if b == 5:
            ranges = ((0x1800, COMPOSITE[0] - 0x4000), (COMPOSITE[1] - 0x4000, 0x4000))
        else:
            ranges = ((0, 0x4000),)
        for lo, hi in ranges:
            if ob[lo:hi] != pb[lo:hi]:
                for i in range(lo, hi):
                    if ob[i] != pb[i]:
                        out.append((b, i))
                        if len(out) >= limit * 8:
                            return out
    return out


def _bank_of(a):
    """(bank, offset) of a game address in play (bank 0 at 0xC000)."""
    return (5, a - 0x4000) if a < 0x8000 else ((2, a - 0x8000) if a < 0xC000 else (0, a - 0xC000))


def _bank_addr(b, i, o7ffd):
    if b == 5:
        return 0x4000 + i
    if b == 2:
        return 0x8000 + i
    if b == (o7ffd & 7):
        return 0xC000 + i
    return None


def verify(patch, rzx_path, stop=None, collect=0, progress=None, pixel_every=1):
    """Lockstep replay (module docstring) -> (Counter, examples, states). Failure keys end in '!'."""
    import skoolkit.rzxplay as rz
    from skoolkit.snapshot import Snapshot
    c, ex = collections.Counter(), collections.defaultdict(list)
    states = []

    def fail(k, v):
        c[k] += 1
        if len(ex[k]) < 5:
            ex[k].append(v)
    HOOK_T.clear()
    blocks = rz.parse_rzx(rzx_path)
    snap = next(b.obj for b in blocks if isinstance(b.obj, Snapshot))
    recs = [b.obj for b in blocks if isinstance(b.obj, rz.InputRecording)]
    osim, omem, otr, _ = _machine(snap)
    psim, pmem, ptr, ns = _machine(snap, patch)
    OR, PR = osim.registers, psim.registers
    pcache = {}
    colours = None
    if patch.enhanced:
        pget = pmem.__getitem__
        lists, imgs = paint_lists(patch.enhanced, pget), {}

        def colours(f):
            if kind_index(f['gfx']) is None:
                return None
            k = (f['gfx'], f['mirror'])
            if k not in imgs or f['gfx'] < 0x8000:      # graphics in RAM (0x6A80, 0x7080) can change: built again
                imgs[k] = expected_image(pget, f['gfx'], f['mirror'], patch.enhanced, lists)
            return imgs[k]
    figs = []                       # figures recorded (original model) since the last copier entry
    shown_model = {}                # object -> figure, as committed at the last copier entry
    events = []                     # original copier returns this frame: (screen bitmap, model)

    class OWatch:
        watch = {0xA427, 0xA5EA, 0xA267, 0xA83E, 0xAE80, 0xAEA4, 0xAB0D, 0xE385} | COPY_RETURNS

        def __call__(s, pc):
            get = omem.__getitem__
            if pc in (0xA427, 0xA5EA):
                ix, iy = OR[8] << 8 | OR[9], OR[10] << 8 | OR[11]
                f = figure_model(get, ix, 3 if pc == 0xA427 else 4, iy)
                if f['idx0'] == 2:
                    figs.clear()            # the first figure of an update
                figs[:] = [g for g in figs if g['obj'] != f['obj']]
                figs.append(f)
                c['draws'] += 1
                c['draws clipped'] += any(v == 2 for v in f['cells'].values())
            elif pc in (0xAB0D, 0xE385):
                c['screen clears' if pc == 0xAB0D else 'game over boxes'] += 1
                figs.clear()
                shown_model.clear()
            elif pc in (0xAE80, 0xAEA4):
                c['room scroll shifts'] += 1
                dy, dc = (-32, -128) if pc == 0xAE80 else (32, 128)
                for f in figs:
                    shift_model(f, get, dy, dc)
            elif pc in (0xA267, 0xA83E):
                c['copies' if pc == 0xA267 else 'room copies'] += 1
                shown_model.clear()
                for f in figs:
                    if f['shown']:
                        d = get(f['check'])
                        if d >= f['check_idx'] and d >= 2:
                            shown_model[f['obj']] = dict(f)
                        else:
                            c['figures not shown: dirty map reset'] += 1
                if pc == 0xA267:
                    figs.clear()
            else:
                if len(events) < 64:
                    events.append((pc, list(omem.banks[5][0:6144]), dict(shown_model)))

    pevents = []

    class PWatch:
        watch = COPY_RETURNS | set(SITE_FETCH)

        def __call__(s, pc):
            if pc in COPY_RETURNS:
                if len(pevents) < 64:
                    pevents.append((pc, list(pmem.banks[5][0:6144]), None, ns.copy()))
            else:
                c['site %04X' % pc] += 1
                if collect and sum(1 for st in states if st[0] == pc) < collect:
                    states.append((pc, list(PR), [list(b) for b in pmem.banks], pmem.o7ffd, list(pmem.state), ns.copy()))
    ow, pw = OWatch(), PWatch()
    site_bytes = {_bank_of(a + k) for a, old, new in patch.sites for k in range(len(new))}
    frame = 0
    carry = 0
    total = sum(len(r.frames) for r in recs)
    for rec in recs:
        for fr in rec.frames:
            if stop and frame >= stop:
                break
            frame += 1
            if fr.fetch_counter <= 0:
                continue
            otr.data = ptr.data = rec.data
            otr.index, otr.end = fr.start, fr.end
            ptr.index, ptr.end = fr.start, fr.end
            events.clear()
            pevents.clear()
            ofc, olast = _run_frame(osim, otr, fr.fetch_counter, False, ow)
            pfc, plast = _run_frame(psim, ptr, fr.fetch_counter + carry, True, pw)
            split = pfc < ofc            # a patched pair site ran past the frame's end
            carry = pfc - ofc if split else 0
            if split:
                c['two-instruction site split by the frame end (the replayed pair runs before the interrupt)'] += 1
                if len(ex['splits']) < 5:
                    ex['splits'].append((frame, hex(OR[24]), hex(PR[24]), ofc, pfc))
            if otr.index != otr.end or ptr.index != ptr.end:
                fail('port readings left over (desync)!', (frame, hex(OR[24]), hex(PR[24]), otr.end - otr.index, ptr.end - ptr.index))
            # copier returns: the original's picture against the patched ULA under the sprites
            if len(events) != len(pevents):
                fail('copier returns differ!', (frame, len(events), len(pevents)))
            for (opc, oscr, model), (ppc, pscr, pattr, pns) in zip(events, pevents):
                c['copier returns'] += 1
                if opc != ppc:
                    fail('copier return PC differs!', (frame, hex(opc), hex(ppc)))
                    continue
                if pixel_every > 1 and c['copier returns'] % pixel_every:
                    continue
                _picture(c, fail, frame, oscr, pscr, pns, model, pcache, colours)
            # a frame end with no copier return in it, outside a copy or the clear: the picture again (screens the copier
            # does not draw: the menu, a level's text, the game over)
            if not split and not events and not any(lo <= OR[24] < hi for lo, hi in NO_PICTURE) and frame % FRAME_PICTURE == 0:
                c['frame-end pictures'] += 1
                _picture(c, fail, frame, list(omem.banks[5][0:6144]), list(pmem.banks[5][0:6144]), ns, shown_model, pcache,
                         colours)
            # frame end: registers and RAM
            if not split:
                rd = [i for i in CMP if OR[i] != PR[i]]
                if rd and set(rd) <= {0, 1} and OR[24] == PR[24] and any(lo <= OR[24] < hi for lo, hi in AF_SPANS):
                    c['A / F inside a draw or a composite copy (a composite byte, dead after)'] += 1
                    rd = []
                if rd:
                    fail('registers differ at a frame end!', (frame, hex(OR[24]), hex(PR[24]), [(i, OR[i], PR[i]) for i in rd][:6]))
                diffs = _ram_diffs(omem, pmem)
                sp = PR[12]
                for lo, hi, at in DRAW_SP:           # the draw borrows SP to read graphics: its own SP is in its code
                    if lo <= PR[24] < hi:
                        sp = pmem[at] | pmem[at + 1] << 8
                bad = []
                for b, i in diffs:
                    if (b, i) in site_bytes:
                        continue
                    a = _bank_addr(b, i, pmem.o7ffd)
                    if a is not None and sp - 64 <= a < sp:
                        c['stack bytes below SP (dead)'] += 1
                        continue
                    if a is not None and a in pmem.hookw and pmem.hookw[a] - 8 <= a < pmem.hookw[a]:
                        c['hook pushes below the SP of its entry (dead; SP borrowed at the frame end)'] += 1
                        continue
                    bad.append((b, hex(i), omem.banks[b][i], pmem.banks[b][i]))
                if bad:
                    fail('RAM differs at a frame end!', (frame, bad[:6]))
                if pmem.mmu6:
                    fail('slot 6 left on the hook page!', frame)
                if ns.nr.get(7, 0) != 0:
                    fail('CPU speed left changed!', (frame, ns.nr.get(7)))
            _end_frame(osim, olast)
            _end_frame(psim, plast)
            c['frames'] += 1
            if progress and frame % 1000 == 0:
                progress(frame, total, c)
    c['patched draw store writes'] += pmem.store_writes
    c['pattern bytes uploaded'] += ns.pat_writes
    for site in SITE_FETCH:
        n = HOOK_T.pop((site, 'n'), 0)
        t = HOOK_T.pop(site, 0)
        if n:
            c['hook T %04X (3.5 MHz T, calls %d)' % (site, n)] = t
    if pmem.store_writes:
        fail('a draw store wrote in the patched build!', pmem.store_writes)
    for k, v in list(pmem.err.items()) + list(ptr.err.items()) + list(otr.err.items()):
        fail(k if k.endswith('!') else k + '!', v)
    if c['frames'] == 0 or c['copier returns'] == 0:
        fail('nothing measured!', dict(c))
    return c, dict(ex), states


def _picture(c, fail, frame, oscr, pscr, ns, model, pcache, colours=None):
    """One copier return: sprites against the original picture, the ULA elsewhere, and the colour of each figure."""
    px, bad = sprite_pixels(ns, pcache)
    for b in bad:
        fail('sprite set-up!', (frame, b))
    # every differing ULA pixel must be under an opaque sprite pixel
    for i in range(6144):
        if oscr[i] != pscr[i]:
            d = oscr[i] ^ pscr[i]
            y = (i >> 5 & 0xC0) | (i >> 8 & 7) | (i >> 2 & 0x38)
            x0 = (i & 31) * 8
            for k in range(8):
                if d >> (7 - k) & 1:
                    c['ULA pixels differing'] += 1
                    if (x0 + k, y) not in px:
                        fail('figure pixel missing (ULA differs, no sprite)!', (frame, x0 + k, y))
    banks = {}
    for (x, y), (v, bank, n) in px.items():
        o = _bit(oscr, x, y)
        c['sprite pixels compared'] += 1
        if v == 1:
            if o:
                fail('black line over an ink pixel of the original!', (frame, x, y, n))
        elif not o:
            fail('sprite body over a paper pixel of the original!', (frame, x, y, n))
        banks.setdefault(n // 4, set()).add(bank)
    # the Enhanced set: every sprite pixel in its painted colour (or the kind's pen), at its place in the figure
    if colours is not None:
        for (x, y), (v, bank, n) in px.items():
            f = model.get(n // 4)
            img = colours(f) if f is not None else None
            if img is None:
                continue
            r, k = y - (f['y'] - 64), x - f['x']
            c['Enhanced pixels compared'] += 1
            if not (0 <= r < 21 and 0 <= k < 24) or img[r][k] != v:
                fail('a sprite pixel not in its painted colour!', (frame, x, y, n, v, img[r][k] if 0 <= r < 21 and 0 <= k < 24 else None))
    # sprites shown = the model's figures; each in its model colour
    for i in range(NOBJ):
        vis = [ns.attr[5 * n + 3] & 0x80 for n in range(4 * i, 4 * i + 4)]
        f = model.get(i)
        if f is None:
            if any(vis):
                fail('a figure shown that the copier does not show!', (frame, i))
            continue
        if not all(vis):
            fail('a figure the copier shows is hidden!', (frame, i))
            continue
        got = {ns.attr[5 * n + 2] >> 4 for n in range(4 * i, 4 * i + 4)}
        if got != {f['bank']}:
            fail('figure colour differs from the model!', (frame, i, sorted(got), f['bank']))
        c['figures shown'] += 1


# ---------------------------------------------------------------------------------------------
# Negative controls and unit cases
# ---------------------------------------------------------------------------------------------

def _patched_rom(patch, edits):
    """A copy of the patch with byte edits [(find bytes, offset in it, new bytes)] in its hook code (each find unique)."""
    import copy
    code = bytearray(patch.rom_code)
    for find, off, new in edits:
        i = bytes(code).find(find)
        if i < 0 or bytes(code).find(find, i + 1) >= 0:
            raise ValueError('negative edit: %s not unique' % find.hex())
        code[i + off:i + off + len(new)] = new
    p = copy.deepcopy(patch)
    p.rom_code = bytes(code)
    p.page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(code)] = code
    return p


def _at_sym(patch, sym, new):
    p = _patched_rom(patch, [])
    a = patch.syms[sym] - ROM_ORG
    code = bytearray(p.rom_code)
    code[a:a + len(new)] = new
    p.rom_code = bytes(code)
    p.page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(code)] = code
    return p


def negative_patches(patch=None, patch_e=None):
    """(name, broken patch, the failure key it must give)."""
    patch = patch or RickPatch()
    sb = patch.syms
    v_mir, v_sb, v_spd = 0xC00A, 0xC02B, sb['V_SPD']
    return [
        ('the draw stores kept (figures stay on the ULA)', RickPatch(neutralise=False), 'a draw store wrote in the patched build!'),
        ('the commit does nothing', _at_sym(patch, 'commit', b'\xC9'), 'figure pixel missing (ULA differs, no sprite)!'),
        ('no clipping', _at_sym(patch, 'clip', b'\xC9'), None),
        ('the mirror ignored', _patched_rom(patch, [(b'\x3A' + v_mir.to_bytes(2, 'little') + b'\xB7\x20', 4, b'\x00\x00')]), None),
        ('one colour for every figure', _patched_rom(patch, [(b'\x3A' + v_sb.to_bytes(2, 'little'), 0, b'\xAF\x00\x00')]),
         'figure colour differs from the model!'),
        ('the image cache never misses', _patched_rom(patch, [(b'\x1A\xBE\x20', 2, b'\x00\x00')]), None),
        ('the caller\'s speed not given back', _patched_rom(patch, [(b'\xED\x92\x07\xF1\xED\x7B' + sb['V_SP'].to_bytes(2, 'little') + b'\xED\x91\x56\x00\xC3\x2B\xA4', 0, b'\x00\x00\x00')]),
         'CPU speed left changed!'),
        ('a room scroll does not move the figures', _at_sym(patch, 'shift', b'\xC9'), None),
        ('the HUD cells not clipped', _at_sym(patch, 'hudcell', b'\xB7\xC9'), None),
        ('the screen clear leaves the figures', _at_sym(patch, 'clsbody', b'\xC9'), 'unit:a figure shown after the screen clear!'),
        ('the game over box leaves the figures', _at_sym(patch, 'gobody', b'\xC9\x00\x00'), 'unit:a figure shown over the game over box!'),
        ('every figure the fallback kind', _at_sym(patch, 'kind', b'\x3E\x0F\xC9'), 'figure colour differs from the model!'),
    ] + ([('the painting ignored (Enhanced set)', _at_sym(patch_e, 'paint', b'\xC3' + patch_e.syms['build'].to_bytes(2, 'little')),
           'a sprite pixel not in its painted colour!')] if patch_e else [])


PIXEL_FAILS = ('figure pixel missing (ULA differs, no sprite)!', 'black line over an ink pixel of the original!',
               'sprite body over a paper pixel of the original!', 'a figure shown that the copier does not show!',
               'a figure the copier shows is hidden!')
NEG_FRAMES = 2400           # reaches the first room scroll (frame 325), a figure carried into the HUD row (frame 340) and the
                            # first life lost's screen clear


def negative_results(rzx, frames=NEG_FRAMES, say=print, patch_e=None):
    """Each broken build on the recording's first frames: detected = its own failure key (or a picture failure)."""
    out, states = [], None
    for name, p, key in negative_patches(patch_e=patch_e):
        if key and key.startswith('unit:'):         # the recording clears the screen only before the first figure: a unit case
            if states is None:
                states = verify(RickPatch(), rzx, stop=600, collect=3)[2]
            key = key[5:]
            fails = [k for k in unit_tests(p, states) if k.endswith('!')]
            hit = key in fails
            say('Negative  : %-45s %s %s (unit cases)' % (name, 'DETECTED' if hit else 'NOT DETECTED', sorted(fails)[:3]))
            out.append((name, hit))
            continue
        c, ex, _ = verify(p, rzx, stop=frames)
        fails = [k for k in c if k.endswith('!')]
        hit = (key in fails) if key else any(k in fails for k in PIXEL_FAILS)
        say('Negative  : %-45s %s %s' % (name, 'DETECTED' if hit else 'NOT DETECTED', sorted(fails)[:3]))
        out.append((name, hit))
    return out


def _restore(patch, st):
    """A patched machine at a captured state (site PC, registers, banks, 7FFD, state page, NextState)."""
    from skoolkit.simulator import Simulator
    from . import z80n
    pc, regs, banks, o7ffd, state, ns = st
    mem = PMem(banks, o7ffd, patch.rom_image(), None, patch.overrides)
    mem.state = list(state)
    sim = Simulator(mem, None, None, {'int_active': 0})
    sim.registers[:] = regs
    mem.R = sim.registers
    ns = ns.copy()

    def nextreg(r, v):
        if r == 0x56:
            mem.mmu6 = v == HP
        elif r == 0x50:
            mem.map0(v)
        ns.nr[r] = v
    z80n.install(sim, nextreg)
    tr = _Tracer(mem, ns, sim.registers)
    sim.set_tracer(tr)
    return sim, mem, ns                     # the captured banks hold the build's sites already


def _run_hook(sim, limit=2000000):
    """From a site's JP through the hook, back to the game: (registers, T) or None if it never returns."""
    R, mem, ops = sim.registers, sim.memory, sim.opcodes
    start = R[24]
    ops[mem[R[24]]]()
    n = 0
    while R[24] < 0x4000:
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return None
    return R[24] == SITE_BACK[start]


def unit_tests(patch, states):
    """Cases the recording cannot vary: every site at the four CPU speeds (the caller's NR 7 given back, the same
    registers and RAM), and a commit after a dirty-map reset (every figure hidden). -> Counter (failures end in '!')."""
    c = collections.Counter()
    by = collections.defaultdict(list)
    for st in states:
        by[st[0]].append(st)
    for pc, sts in sorted(by.items()):
        for st in sts[:3]:
            ref = None
            for speed in (0, 1, 2, 3):
                sim, mem, ns = _restore(patch, st)
                ns.nr[7] = speed
                ok = _run_hook(sim)
                c['speed cases'] += 1
                if not ok:
                    c['hook did not return to its site\'s next instruction!'] += 1
                    continue
                if ns.nr.get(7) != speed:
                    c['speed not given back!'] += 1
                got = ([sim.registers[i] for i in CMP], [list(b) for b in mem.banks], bytes(ns.attr), bytes(ns.pat))
                if ref is None:
                    ref = got
                elif got != ref:
                    c['result depends on the CPU speed!'] += 1
    for st in by.get(0xA267, [])[:3]:
        sim, mem, ns = _restore(patch, st)
        for a in range(0x6C00, 0x6F00):
            mem.banks[5][a - 0x4000] = 1            # what 0xA243 leaves: every cell restored from its tile
        if not _run_hook(sim):
            c['hook did not return to its site\'s next instruction!'] += 1
            continue
        c['dirty-reset cases'] += 1
        if any(ns.attr[5 * n + 3] & 0x80 for n in range(4 * NOBJ)):
            c['a figure shown after a dirty-map reset!'] += 1
    for st in by.get(0xA267, [])[:3]:                # the screen clear after a commit that shows figures
        sim, mem, ns = _restore(patch, st)
        if not _run_hook(sim):
            c['hook did not return to its site\'s next instruction!'] += 1
            continue
        shown = sum(1 for n in range(4 * NOBJ) if ns.attr[5 * n + 3] & 0x80)
        sim.registers[24] = 0xAB0D
        if not _run_hook(sim):
            c['hook did not return to its site\'s next instruction!'] += 1
            continue
        c['screen-clear cases'] += 1
        c['sprites shown before a clear'] += shown
        if sim.registers[6] << 8 | sim.registers[7] != 0x4000:
            c['the clear\'s LD HL,0x4000 not replayed!'] += 1
        if any(ns.attr[5 * n + 3] & 0x80 for n in range(4 * NOBJ)):
            c['a figure shown after the screen clear!'] += 1
    for st in by.get(0xA267, [])[:3]:                # the game over box after a commit that shows figures
        sim, mem, ns = _restore(patch, st)
        if not _run_hook(sim):
            c['hook did not return to its site\'s next instruction!'] += 1
            continue
        sp0 = sim.registers[12]
        sim.registers[24] = 0xE385
        if not _run_hook(sim):
            c['hook did not return to its site\'s next instruction!'] += 1
            continue
        c['game-over-box cases'] += 1
        if sim.registers[12] != (sp0 - 2) & 0xFFFF or mem[sim.registers[12]] | mem[sim.registers[12] + 1] << 8 != 0xE388:
            c['the game over CALL\'s return address lost!'] += 1
        if any(ns.attr[5 * n + 3] & 0x80 for n in range(4 * NOBJ)):
            c['a figure shown over the game over box!'] += 1
    return c


# ---------------------------------------------------------------------------------------------
# The whole run
# ---------------------------------------------------------------------------------------------

SCREEN_NAME = 'Rick Dangerous (1989)(Firebird Software).scr'   # the tape's loading screen beside the start snapshot


def loading_variant(spr, screen, out):
    """The sprite build with the tape's loading screen in the .nex header (byte 10 = 2): the .nxc shows it while it
    patches (SCR1, build_screen = nex)."""
    d = open(spr, 'rb').read()
    head = bytearray(d[:512])
    head[10], head[133] = 2, 50
    open(out, 'wb').write(bytes(head) + screen + d[512:])
    return out


# ---------------------------------------------------------------------------------------------
# Colour sheets and recolour (docs/COLOURS.md): the Enhanced set is the default build with the painting's map; recolour
# splices the override tables and images (banks 14-18) and the set-up's palette (bank 10) - banks the game never reads
# ---------------------------------------------------------------------------------------------

RECOLOUR = {'game': RECORD, 'output': 'enhanced', 'colours': 'docs/profiles/rick_dangerous_enhanced.json', 'clear': False,
            'palette': True, 'note': 'Rick Dangerous: every figure pixel painted (4-bit; each bank in its group\'s 16-colour '
            'palette); the default build keeps one colour a figure kind'}
COLOUR_KEYS = 'rick1-address-graphics-byte-msb-v1'


def set_palette(m):
    """The 16 sprite colours (RRRGGGBB) of the sheet's first group (the figures shared with Rick Dangerous 2)."""
    return list(m.get('palette') or BANK_PALETTES[0])


def colour_identity(peek):
    """The sheet identity: the 56 figure graphics (126 bytes each) the keys index."""
    return {'schema': 1, 'game': RECORD, 'engine': RECORD, 'keys': COLOUR_KEYS,
            'inputs': {'sprite_bytes': hashlib.md5(b''.join(bytes(peek(a + k) for k in range(126))
                                                            for a, _ in KIND_TABLE)).hexdigest()}, 'geometry': None}


def recolour(nex, cmap):
    """The build with map cmap ({}: the default build): the override tables and the set-up's palette replaced. Refuses a
    .nex that is not this version's build (hook code, set-up code, sites)."""
    from .recolour import nex_offsets, splice, entries, nex_peek
    d = bytes(nex)
    off = nex_offsets(d)
    need = set(OV_BANKS) | {10, 12}
    if not need <= set(off):
        raise ValueError('not a Rick Dangerous sprite build: banks %s missing' % sorted(need - set(off)))
    peek = nex_peek(nex)
    ent = entries(cmap)
    cm = None
    if ent:
        cm = dict(ent, palette=set_palette(cmap), bank_palettes=cmap.get('bank_palettes') or [list(x) for x in BANK_PALETTES])
    p = RickPatch(enhanced=cm, peek=peek)
    b12 = d[off[12]:off[12] + 8192]
    lo, hi = p.regblock - 0x2000, p.regblock - 0x2000 + 20
    if b12[:lo] != bytes(p.page[:lo]) or b12[hi:] != bytes(p.page[hi:8192]):
        raise ValueError('hook code differs from this version\'s (rebuild with nexclash.py auto)')
    for a, old, new in p.sites:
        if bytes(peek(a + k) for k in range(len(new))) != new:
            raise ValueError('patch site 0x%04X does not hold this build\'s hook' % a)
    b10 = bytearray(d[off[10]:off[10] + 16384])
    sp, pl = 0x1000 + p.syms['pal'] - p.syms['setup'], 0x1000 + len(p.stub_extra)
    if bytes(b10[0x1000:sp]) != p.stub_extra[:sp - 0x1000]:
        raise ValueError('set-up code differs from this version\'s (rebuild with nexclash.py auto)')
    b10[0x1000:pl] = p.stub_extra
    banks = {b: p.overrides[16384 * k:16384 * (k + 1)] for k, b in enumerate(OV_BANKS)}
    banks[10] = bytes(b10)
    out, changed = splice(nex, banks)
    return out, {'banks changed': changed, 'colour-map entries': len(ent)}


def _verify_job(job):
    patch, rzx, stop, collect = job
    return verify(patch, rzx, stop=stop, collect=collect)


def auto(a, z80, name, out, say):
    """Plain + sprite builds with boot checks (+ the loading-screen variant when the screen is beside the snapshot),
    the lockstep verify of each recording, unit cases and the negative controls (whole runs only)."""
    import time
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    say('Game      : %s' % name)
    say('Engine    : rick_dangerous (composite cells keep the scenery: draw stores turned into loads; figures as 4-bit '
        'sprites in their kind\'s colour (Enhanced: the painting\'s), recorded at the draw, shown at the copier)')
    plain, spr, bad = build(z80, out, name, say)
    ok = not bad
    scr = os.path.join(os.path.dirname(os.path.abspath(z80)), SCREEN_NAME)
    if os.path.exists(scr):
        screen = open(scr, 'rb').read()
        if len(screen) != 6912:
            ok = False
            say('Loading   : %s is %d bytes, not 6912: FAIL' % (SCREEN_NAME, len(screen)))
        else:
            ld = loading_variant(spr, screen, os.path.join(out, name + '_sprites_loading.nex'))
            say('Loading   : %s  %s (screen %s)' % (os.path.basename(ld), md5(ld), hashlib.md5(screen).hexdigest()))
            enh = os.path.join(out, name + '_enhanced.nex')
            if os.path.exists(enh):
                le = loading_variant(enh, screen, os.path.join(out, name + '_enhanced_loading.nex'))
                say('Loading   : %s  %s' % (os.path.basename(le), md5(le)))
    from . import recolour as rc
    import multiprocessing
    patch = RickPatch()
    cm = load_enhanced(rc.build_colours_path(ENHANCED))
    patch_e = RickPatch(enhanced=cm, peek=snap_peek(z80)) if cm else None
    modes = [('Verify    ', patch)] + ([('Enhanced  ', patch_e)] if patch_e else [])
    states, first = {}, None
    stop = getattr(a, 'quick', None)
    rzxs = list(getattr(a, 'rzx', None) or [])
    jobs = [(m, p, r) for r in rzxs for m, p in modes]
    t = time.time()
    with multiprocessing.get_context('fork').Pool(min(len(jobs), int(os.environ.get('NEXCLASH_WORKERS', '2'))) or 1) as pool:
        done = pool.map(_verify_job, [(p, r, stop, 3) for m, p, r in jobs]) if jobs else []
    for (m, p, r), (c, ex, st) in zip(jobs, done):
        first = first or r
        states.setdefault(m, []).extend(st)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        ok = ok and not fails
        say('%s: %s  %d frames, %d draws (%d clipped), %d copies + %d room copies, %d scroll shifts, %d figures shown, '
            '%d ULA pixels under sprites, %d sprite pixels against the original%s, %.0fs -> %s' % (
                m, os.path.basename(r), c['frames'], c['draws'], c['draws clipped'], c['copies'], c['room copies'],
                c['room scroll shifts'], c['figures shown'], c['ULA pixels differing'], c['sprite pixels compared'],
                ', %d in their painted colours' % c['Enhanced pixels compared'] if p.enhanced else '',
                time.time() - t, 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        say('Allowed   : %s' % ', '.join('%s %d' % (k, v) for k, v in sorted(c.items())
                                         if k.startswith(('stack bytes', 'A / F', 'two-instruction', 'figures not shown'))))
        for k, v in ex.items():
            if k.endswith('!'):
                say('            %s: %s' % (k, str(v)[:300]))
    for m, p in modes:
        if not states.get(m):
            continue
        u = unit_tests(p, states[m])
        uf = {k: v for k, v in u.items() if k.endswith('!')}
        ok = (ok and not uf and u['speed cases'] > 0 and u['dirty-reset cases'] > 0 and u['screen-clear cases'] > 0
              and u['game-over-box cases'] > 0)
        say('Unit      : %s%d speed cases (every site at the four CPU speeds), %d dirty-reset cases, %d screen-clear cases '
            '(%d sprites shown before), %d game-over-box cases -> %s' % (
                'Enhanced: ' if p.enhanced else '', u['speed cases'], u['dirty-reset cases'], u['screen-clear cases'],
                u['sprites shown before a clear'], u['game-over-box cases'], 'PASS' if not uf else 'FAIL %s' % uf))
    if not states and getattr(a, 'rzx', None):
        ok = False
        say('Unit      : no states from the recordings: FAIL')
    if first and not stop:
        res = negative_results(first, say=say, patch_e=patch_e)
        ok = ok and res and all(h for _, h in res)
        say('Negative  : %d/%d DETECTED' % (sum(1 for _, h in res if h), len(res)))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
