"""Rick Dangerous 2 (Micro Style / Core Design 1990), the 128K run: every figure becomes 4-bit hardware sprites in a
colour of its own, and the five level blocks come from memory with no tape messages.

Facts, design and results: games/rick_dangerous_2.md. Hooks: asm/rick_dangerous_2_hooks.asm (profile
docs/profiles/rick_dangerous_2.json, `python tools/asm2profile.py rick_dangerous_2`).

The renderer is Rick Dangerous's at other addresses (the game composes figures into private composite cells and a
copier puts the dirty cells on the screen), so the method is that engine's: the seven stores of the masked draw become
loads (same T-states), the composites keep the scenery, each figure is queued at the draw's entry (with its block's
dirty values) and recorded and derived after the walk (pattern set built from the game's graphics and mask, cells the
copier will not show cleared), and the figures are shown in the main loop's wait for its interrupts, in the bottom
border before the copier (the copier's other callers commit first): the time the hooks add before the walk's
interrupts-off draws stays small, so the same frame interrupts are lost as in the original (the AY music). New here: a figure's colour is its kind's (a table by level and graphics slot, COLOURS), the room
change's three scroll passes (0x77B1) show the figures moved with their composites, and the level loader's CALL serves
the level from the build's pages.

Verification (verify): the original and the patched machine replay the RZX side by side, frame by frame, up to the
level loader's CALL (0x7CD8; the rest of the recording is the tape load, which notape_check covers). The patched
machine does not count the hooks' instruction fetches (a site's JP counts as the original instructions it replaces),
so interrupts land at the same game instruction in both. At every frame end the registers (all but R, T) and all RAM
but the screen bitmap and the composite cells must be equal; at every copier return the original's screen bitmap must
equal the patched ULA under the sprites (a sprite's body pixel over an original ink pixel, its black line over an
original paper pixel, elsewhere the ULA bit unchanged) and each shown figure's palette bank must be its model colour
(not at a frame end in the main loop's wait: the build has committed there, the original's copier has not run yet);
no draw store may write in the patched machine. The wait's loop is armed at run time (WAIT_LD): its JP counts as the
LD it replaces, and its three bytes are the build's while armed.
"""
import collections
import hashlib
import json
import os

from .hooklib import CMP as _CMP
from .dizzy6 import _rw_simulator

RECORD = 'rick_dangerous_2'
_HERE = os.path.dirname(os.path.abspath(__file__))

ALT_PAGE = 24                   # the alt ROM image's copy source (0x2000-0x3FFF), bank 12's first page
HP = 26                         # the hook state page, MMU slot 2 while a hook runs (bank 13): the handler never touches slot 2
GP2 = 10                        # the game's page at slot 2 (bank 5 low)
LVPAGE = 32                     # the level blocks, packed: level k at (k - 1) x 21,760 from page 32 (banks 16-22)
LEVEL_BYTES = 21760             # a level block: 0xA800-0xFCFF
LEVEL_BANKS = tuple(range(16, 23))
ROM_LO = 0x2000                 # tables 0x2000-0x27FF, code from ROM_ORG
ROM_ORG = 0x2800
TAIL_ADDR = 0x5D20              # 0x5B00-0x5DFF: never read or written in any recording (scan); after the loader's BASIC
NOBJ = 13
OBJ_ADDRS = (0x9BB4, 0x9BAB, 0x9BBD) + tuple(0x7C20 + 23 * k for k in range(4)) + tuple(0x7B8F + 24 * k for k in range(6))
OBJ_INDEX = {a: i for i, a in enumerate(OBJ_ADDRS)}    # the walk's order (0x85FA): later objects on top
NSLOT = 68                      # graphics slots 0xC26D + 128 n
GFX0 = 0xC26D
DEFBANK = 15
LEVEL_NO = 0xC20C               # the level block's own number
LEVEL_WANTED = 0x7EF1           # the level the game plays

# the seven stores of the masked draw: LD (IY+d),A (FD 77 d) -> LD A,(IY+d) (FD 7E d)
STORES = (0x749B, 0x74A3, 0x74AB, 0x76AD, 0x76B6, 0x76BE, 0x76C6)
DRAW_STORE_PCS = tuple(a - 1 for a in STORES)
COPIER_CALLS = (0x7901, 0x7961, 0x7968, 0x7D8E, 0x8153, 0x82E7, 0x8319, 0x8AE0, 0x8B30, 0x8B37)   # CALL 0x76D4
MAIN_COPY = 0x7D8E              # the main loop's copier call: unhooked (its commit runs in the wait before it, e_wl)
WAIT_CALL = 0x7D8B              # the main loop's CALL 0x7A53 (C = 2): CALL e_wt
WAIT_LD = 0x7A54                # the wait loop's LD A,(0x7A60): e_wt makes it JP e_wl, e_wl puts it back after the commit
SITES_ORIG = {0x7443: 'ed73b374', 0x75DD: 'ed73d076', 0x77B1: 'd9112040', 0x7A61: '210040',
              0x7CD8: 'cd0c84', 0x7E2C: 'cd8589', 0x7D82: '3a767a', WAIT_CALL: 'cd537a'}
SITE_SYM = {0x7443: 'e_al', 0x75DD: 'e_sh', 0x77B1: 'e_rd', 0x7A61: 'e_cl', 0x7CD8: 'e_lv', 0x7E2C: 'e_go',
            0x7D82: 'e_pr', WAIT_CALL: 'e_wt'}
SITE_OPCODE = {0x7CD8: 0xCD, 0x7E2C: 0xCD, WAIT_CALL: 0xCD}  # a CALL site keeps its opcode (the rest: JP)
# the site's JP counts as the original instructions it replaces (RZX fetches): LD (nn),SP = 2; EXX + LD DE,nn = 2
SITE_FETCH = {0x7443: 2, 0x75DD: 2, 0x77B1: 2, 0x7A61: 1, 0x7CD8: 1, 0x7E2C: 1, 0x7D82: 1, WAIT_CALL: 1}
SITE_BACK = {0x7443: 0x7447, 0x75DD: 0x75E1, 0x77B1: 0x77B5, 0x7A61: 0x7A64, 0x7CD8: 0x7CDB,
             0x7E2C: 0x8985, 0x7D82: 0x7D85, WAIT_CALL: 0x7A53}
for _a in COPIER_CALLS:         # the copier's other callers: CALL e_cq (commit, then on to the copier)
    if _a != MAIN_COPY:
        SITES_ORIG[_a], SITE_SYM[_a], SITE_OPCODE[_a], SITE_FETCH[_a], SITE_BACK[_a] = 'cdd476', 'e_cq', 0xCD, 1, 0x76D4
COMMIT_SITES = (WAIT_CALL, 0x77B1) + tuple(a for a in COPIER_CALLS if a != MAIN_COPY)   # sites whose hooks commit
LEVEL_CALL = 0x7CD8             # the lockstep replay ends here: the rest is the tape load (notape_check)
PASS_CALLS = (0x78C3, 0x78D5, 0x78E7, 0x7923, 0x7935, 0x7947)                                  # CALL 0x77B1
COPY_RETURNS = {a + 3 for a in COPIER_CALLS + PASS_CALLS}
NO_PICTURE = ((0x76D4, 0x7755), (0x77B1, 0x783F), (0x7A61, 0x7A76))   # a frame ending inside a copy or the clear: the
                                                                     # ULA is half written (no frame-end picture check)
PAIR_SITES = (0x77B1,)         # replaces two 1-fetch instructions: a frame can end between them
INTERIORS = tuple(a + k for a, o in SITES_ORIG.items() for k in range(1, len(o) // 2))
FRAME_PICTURE = 2                   # every 2nd frame end with no copier return: the picture checked
# A frame can end inside the figure walk (its cell copies and the draw) or a copy of composite cells: A / F then hold a
# composite byte, which differs (no figure in the patched composites) and is dead after
AF_SPANS = ((0x7329, 0x76D4), (0x7755, 0x77B1), (0x76D4, 0x7755), (0x77B1, 0x783F), (0x85FA, 0x865D))
DRAW_SP = ((0x7447, 0x74B5, 0x74B3), (0x75E1, 0x76D2, 0x76D0))   # draw span, where it keeps the stack pointer
CMP = _CMP                      # R excluded: the game never reads R (no LD A,R in its code or bank 6; games/rick_dangerous_2.md)
SCREEN_PIX = (0x4000, 0x5800)
COMPOSITE = (0x5E00, 0x6500)    # composite cells 2-225 (0x5DF0 + 8 x index): figure pixels in the original only

# ---- figure colours: the owner's approved colours (2026-11-30), data in docs/profiles ----
# PALETTE_FILE: palette bank -> [name, RRRGGGBB], the default (one colour a figure kind, games/rick_dangerous_2.md
# "Figure colours"). ENHANCED: the Enhanced set's map (the approved painting: a colour per pixel, one 16-colour palette)
PALETTE_FILE = os.path.join(_HERE, '..', 'docs', 'profiles', RECORD + '_palette.json')
ENHANCED = os.path.join(_HERE, '..', 'docs', 'profiles', RECORD + '_enhanced.json')


def load_palette(path=PALETTE_FILE):
    """The default colours: 16 (name, RRRGGGBB) by palette bank."""
    with open(path) as f:
        rows = json.load(f)
    if len(rows) != 16 or any(type(v) is not int or not 0 <= v <= 255 for _, v in rows):
        raise ValueError('%s: sixteen [name, RRRGGGBB] rows wanted' % path)
    return tuple((n, v) for n, v in rows)


PALETTE = load_palette()
# the painting's palette (the Enhanced set; RRRGGGBB, index 0 transparent, 1 the black line): the approved sheet's
SHEET_PALETTE = (0, 0, 200, 104, 169, 204, 241, 249, 13, 52, 43, 51, 73, 109, 146, 219)
# the walkers (the 0x7C20 list's figures) of each level, by graphics slot; every other level slot is an object
WALKERS = {1: range(28, 40), 2: range(28, 38), 3: range(28, 40), 4: range(28, 38), 5: tuple(range(28, 34)) + (37, 62)}


def colour_table():
    """{(level, slot): palette bank} for levels 1-5, slots 0-67."""
    t = {}
    for lev in range(1, 6):
        for s in range(NSLOT):
            if s <= 16:
                b = 0
            elif s == 17:
                b = 1
            elif s <= 19:
                b = 2
            elif s <= 24:
                b = 3
            elif s <= 27:
                b = 4
            elif s in WALKERS[lev]:
                b = 3 + 2 * lev
            else:
                b = 4 + 2 * lev
            t[lev, s] = b
    return t


COLTAB = colour_table()


def bank_of(level, gfx):
    """The palette bank of a figure (asm `bank`)."""
    s = (gfx - GFX0) // 128 if gfx >= GFX0 else NSLOT
    return COLTAB.get((level, s), DEFBANK)


def _profile_path():
    return os.path.join(_HERE, '..', 'docs', 'profiles', RECORD + '.json')


def load_profile():
    with open(_profile_path()) as f:
        return json.load(f)


def is_rick_dangerous_2(snap):
    """True only for Rick Dangerous 2's 128K run: the copier, the figure walk and the aligned draw's entry."""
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


def coltab_bytes():
    return bytes(COLTAB[lev, s] for lev in range(1, 6) for s in range(NSLOT))


def level_blocks(tzx_b):
    """The five level blocks (21,760 bytes each, as they land at 0xA800) from the original Side B TZX: its loader reads
    each byte's bits in the other order, so the TZX's bytes are bit-reversed."""
    from skoolkit.tape import parse_tzx
    rev = bytes(int('{:08b}'.format(i)[::-1], 2) for i in range(256))
    blocks = [bytes(b.data) for b in parse_tzx(tzx_b).blocks if b.data]
    out = [bytes(rev[c] for c in b[1:-1]) for b in blocks]
    if len(out) != 5 or any(len(b) != LEVEL_BYTES for b in out) or [b[LEVEL_NO - 0xA800] for b in out] != [1, 2, 3, 4, 5]:
        raise ValueError('%s: not the five level blocks of Rick Dangerous 2 (Side B)' % tzx_b)
    return out


def level_banks(levels):
    """{bank: 16384 bytes}: the level blocks packed from bank LEVEL_BANKS[0] (page LVPAGE)."""
    data = b''.join(levels)
    data += bytes(16384 * len(LEVEL_BANKS) - len(data))
    return {b: data[16384 * i:16384 * (i + 1)] for i, b in enumerate(LEVEL_BANKS)}


OVPAGE, NOVP, OV_BANKS = 46, 6, (23, 24, 25)   # the painting's override tables (asm OVPAGE): empty by default
CPAGE, NCPAGE = 52, 9                          # the image cache (asm CPAGE): run-time only, not in the build
OV_INDEX = 32                                  # 3 bytes a (level, slot): list page, address (page 0xFF: nothing painted)
OV_LISTS = OV_INDEX + 3 * 5 * 68


def load_enhanced(path=ENHANCED):
    """The Enhanced set's map: {key: [check, bank, 8 colours]} + 'palette' (16 RRRGGGBB), or None when there is no
    file ({} for an empty map: the default build). Keys: 'shared/SS/GG' (slots 0-26, the same in every level) or
    'Ln/SS/GG': graphics byte GG of slot SS."""
    from . import coloursheet as cs
    if not os.path.exists(path):
        return None
    m = cs.load(path)
    with open(path) as f:
        pal = json.load(f).get('palette')
    if m:
        m['palette'] = pal or list(SHEET_PALETTE)
    return m


def pen_of(bank, pal):
    """The Enhanced palette index of a figure kind's default colour (a body pixel the painting left alone)."""
    v = PALETTE[bank][1]
    return next((i for i in range(2, 16) if pal[i] == v), 2)


def paint_lists(cmap, levels):
    """{(sid, slot): [(row, column, 8 colours)]} of the map, checked against the level graphics."""
    out = collections.defaultdict(list)
    for key, e in cmap.items():
        if key == 'palette':
            continue
        sid, slot, g = key.split('/')
        slot, g = int(slot), int(g, 16)
        lev = 1 if sid == 'shared' else int(sid[1:])
        src = levels[lev - 1][GFX0 - 0xA800 + 128 * slot:GFX0 - 0xA800 + 128 * (slot + 1)]
        k, off = divmod(g - 2, 6)
        if g < 2 or off > 2 or k >= src[1] or e[0][:2] != '%02x' % src[g]:
            raise ValueError('Enhanced map key %s does not fit the level graphics' % key)
        out[sid, slot].append((src[0] + k, 2 - off, list(e[2])))
    return out


def override_pages(cmap, levels):
    """The OVPAGE tables (NOVP pages): byte 0 = 1 for the Enhanced set, 1-16 the pen of each bank, the index at OV_INDEX,
    then each painted slot's list: a count, then per graphics byte row x 4 + column and its 8 pixels' colours as 4 bytes
    (high nibble first). No map: all empty (the default build)."""
    t = bytearray(NOVP * 8192)
    t[OV_INDEX:OV_LISTS] = b'\xFF' * (OV_LISTS - OV_INDEX)
    if not cmap:
        return bytes(t)
    pal = cmap['palette']
    t[0] = 1
    for b in range(16):
        t[1 + b] = pen_of(b, pal)
    pos, placed = OV_LISTS, {}
    for sk, ents in sorted(paint_lists(cmap, levels).items()):
        if len(ents) > 255:
            raise ValueError('Enhanced map: slot %s has %d painted bytes' % (sk, len(ents)))
        data = bytes([len(ents)]) + b''.join(bytes([r << 2 | c]) + bytes(n[2 * j] << 4 | n[2 * j + 1] for j in range(4))
                                              for r, c, n in sorted(ents))
        if pos // 8192 != (pos + len(data) - 1) // 8192:
            pos = (pos // 8192 + 1) * 8192
        t[pos:pos + len(data)] = data
        placed[sk] = pos
        pos += len(data)
    if pos > len(t):
        raise ValueError('Enhanced map: the override tables need %d bytes' % pos)
    for lev in range(1, 6):
        for slot in range(NSLOT):
            sk = ('shared' if slot < 27 else 'L%d' % lev, slot)
            if sk in placed:
                i = OV_INDEX + 3 * ((lev - 1) * NSLOT + slot)
                t[i:i + 3] = bytes([placed[sk] // 8192, placed[sk] % 8192 & 255, placed[sk] % 8192 >> 8])
    return bytes(t)


def palette_table(cmap=None):
    """The set-up's 16 x 16 sprite palette: the default (transparent, the black line, the bank's colour twice), or the
    Enhanced set's 16 colours in every bank."""
    if cmap:
        return bytes(cmap['palette']) * 16
    return b''.join(bytes([0, 0, c, c] + [0] * 12) for _, c in PALETTE)


def expected_image(levels, level, slot, mirror, cmap=None, lists=None):
    """The hook's whole image of a level's slot (21 rows x 24 pixels): 0 transparent, 1 the black line, 2 / 3 the body
    (the default build) or, with the Enhanced map, the painted colour, else the kind's pen. lists: paint_lists(cmap)."""
    src = levels[level - 1][GFX0 - 0xA800 + 128 * slot:GFX0 - 0xA800 + 128 * (slot + 1)]
    start, n = src[0], src[1]
    img = [[0] * 24 for _ in range(21)]
    paint, pen = {}, 0
    if cmap:
        if lists is None:
            lists = paint_lists(cmap, levels)
        for r, c, nib in lists.get(('shared' if slot < 27 else 'L%d' % level, slot), ()):
            for i in range(8):
                if nib[i]:
                    paint[r, c * 8 + i] = nib[i]
        pen = pen_of(COLTAB.get((level, slot), DEFBANK), cmap['palette'])
    for k in range(n):
        row = src[2 + 6 * k:8 + 6 * k]
        for x in range(24):
            c, b = divmod(x, 8)
            gb, mb = row[(2, 1, 0)[c]], row[(3, 5, 4)[c]]
            v = (2 if gb >> (7 - b) & 1 else 0) | (0 if mb >> (7 - b) & 1 else 1)
            if cmap and v >= 2:
                v = paint.get((start + k, x), pen)
            img[start + k][23 - x if mirror else x] = v
    return img


class Rick2Patch:
    name = 'Rick Dangerous 2 figures -> hardware sprites (alt ROM images 0 + 1, state page 26 at slot 0), levels from memory'

    def __init__(self, levels, prof=None, rom_code=None, neutralise=True, enhanced=None):
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        code = bytearray(rom_code if rom_code is not None else bytes.fromhex(h['rom']))
        ct = self.syms['coltab'] - ROM_ORG
        code[ct:ct + 5 * NSLOT] = coltab_bytes()
        self.rom_code = bytes(code)
        setup = bytearray(bytes.fromhex(h['setup']))
        sp = self.syms['pal'] - self.syms['setup']
        setup[sp:sp + 256] = palette_table(enhanced)
        self.stub_extra = bytes(setup)
        self.enhanced = enhanced
        self.overrides = override_pages(enhanced, levels)
        self.levels = levels
        self.setup_call = 0xD000
        self.hook_page_data = b''
        self.uses_printer_buffer = False
        self.keep_printer_buffer = True     # NEXLOAD overwrites 0x5B00-0x5BFF: the stub puts the snapshot's back (boot check)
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
        self.extra_banks.update(level_banks(self.levels))
        for k, b in enumerate(OV_BANKS):
            self.extra_banks[b] = self.overrides[16384 * k:16384 * (k + 1)]

    def apply(self, snap):
        from . import z80tonex as zt
        if not snap.is128 or snap.port7ffd & 7 != 0:
            raise ValueError('Rick Dangerous 2 patch expects the 128K start (7FFD bank 0)')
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
        """The alt ROM image 1 the game sees (ROM 1 selected): Sinclair's 48K ROM + the build's bytes."""
        from . import z80tonex as zt
        img = bytearray(zt.rom48())
        lo, hi = self.altrom
        img[lo:hi] = self.page[lo - 0x2000:hi - 0x2000]
        return bytes(img)


def static_check(code, org):
    """No hook instruction writes IX, IY, I, R or the interrupt mode, no code at 0x3D00-0x3DFF. EI only in the five
    IFF restores (HLIB_IFF_EI: the copier, room pass, clear, level and game over hooks), iffon and the two draw records
    (inside the game's draw, which ends with EI)."""
    from .simrun import disasm
    mem = [0] * 65536
    mem[org:org + len(code)] = list(code)
    bad, a, ei = [], org, 0
    end = org + len(code) - 5 * NSLOT             # the colour table is data
    while a < end:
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
    if ei != 9:
        bad.append(('EI count (the copier, prepare, room pass, clear, level and game over hook exits; iffon; the two draw '
                    'records)', ei))
    return bad


def boot_check(nex, z80, patch=None):
    """Boot the NEX in the Next model (nextboot.boot) to the snapshot PC: registers, the NEX banks = the (patched)
    snapshot's, RAM but the tail, MMU, paging, $8C, alt ROM image hook bytes, sprites on, the level pages."""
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
    if st['p7ffd'] != s.port7ffd or st['p1ffd'] != (4 if s.port7ffd & 0x10 else 0):   # ROM 1 selected: the 48K ROM, 1FFD bit 2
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
        for b, data in level_banks(patch.levels).items():
            if bytes(banks[b]) != data:
                bad.append(('level bank differs', b))
    elif st['nr'].get(0x8C, 0) != 0:
        bad.append(('$8C', st['nr'].get(0x8C)))
    return bad


def build(z80, levels, out, name, say=print):
    """Plain + sprite builds with boot checks, and the Enhanced set (NAME_enhanced.nex: the map ENHANCED) when there
    is one -> (plain, sprites, problems)."""
    from . import z80tonex as zt
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    zt.convert(z80, plain, tail_req=TAIL_ADDR, quiet=True, keep_printer_buffer=True)
    bad = boot_check(plain, z80)
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
    patch = Rick2Patch(levels)
    sc = static_check(patch.rom_code, ROM_ORG)
    say('Static    : hook code %d bytes at 0x%04X-0x%04X: %s' % (len(patch.rom_code), ROM_ORG, patch.regblock + 20,
                                                              'PASS' if not sc else 'FAIL %s' % sc[:4]))
    spr = os.path.join(out, name + '_sprites.nex')
    zt.convert(z80, spr, quiet=True, patch=patch)
    bad2 = boot_check(spr, z80, Rick2Patch(levels))
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:300]))
    from . import recolour as rc
    cm = load_enhanced(rc.build_colours_path(ENHANCED))
    if cm is not None:
        enh = os.path.join(out, name + '_enhanced.nex')
        zt.convert(z80, enh, quiet=True, patch=Rick2Patch(levels, enhanced=cm))
        bad3 = boot_check(enh, z80, Rick2Patch(levels, enhanced=cm))
        say('Enhanced  : %s  %s  boot %s (%d painted graphics bytes)' % (os.path.basename(enh), md5(enh), 'OK' if not bad3 else
                                                                        'MISMATCH %s' % str(bad3[:3])[:300], len(rc.entries(cm))))
        bad2 = bad2 + bad3
    return plain, spr, bad + bad2 + sc


# ---------------------------------------------------------------------------------------------
# Lockstep verification
# ---------------------------------------------------------------------------------------------

LINE_SIM = 200                  # the raster line NR 0x1E / 0x1F read as in the simulators (192-246: e_wl's window)


class NextState:
    """The Next as the hooks drive it: NextRegs (NR 7 read back as the hardware composes it), the pattern port
    (0x303B selects, 0x5B writes on) and the attribute port (0x57: attribute 4 only when attribute 3 bit 6 is set)."""

    def __init__(s):
        s.nr = {7: 0}
        s.sel = 7                   # the set-up leaves 0x243B on NR 7
        s.pat = bytearray(16384)
        s.patp = 0
        s.attr = bytearray(640)
        s.an = s.ab = 0
        s.pat_writes = 0
        s.dma = None                # the DMA model (port 0x6B), wired to the machine's memory by _dma

    def copy(s):
        n = NextState()
        n.nr, n.sel, n.pat, n.patp, n.attr, n.an, n.ab = dict(s.nr), s.sel, bytearray(s.pat), s.patp, bytearray(s.attr), s.an, s.ab
        return n

    def read(s, port):
        if port == 0x243B:
            return s.sel
        if s.sel in (0x1E, 0x1F):   # the raster line: the bottom border (no raster here: e_wl commits at once)
            return 0 if s.sel == 0x1E else LINE_SIM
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
        elif lo == 0x6B and s.dma is not None:
            s.dma.feed(v)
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


def _window(rsh):
    w0 = 0x6700 + 32 * rsh
    return w0, w0 + 32, w0 + 0x300


def _cell_states(f, rsh):
    """1 shown, 2 clipped (no composite, or row 0, which the copiers never show), 3 off the screen."""
    w0, w1, w24 = _window(rsh)
    base = 0x6600 + ((f['y'] & 0x1F8) << 2) + (f['x'] >> 3)
    cells = {}
    for (k, r), alloc in f['alloc'].items():
        a = base + r * 32 + k
        cells[k, r] = 2 if not alloc else (3 if not w0 <= a < w24 else (2 if a < w1 else 1))
    return base, cells


def figure_model(get, ix, cols, iy):
    """The hook's record, from the state at the draw's entry: object, place, cells that got a composite, colour."""
    x, y = get(ix + 1), get(ix + 2) | get(ix + 3) << 8
    rows = 4 if y & 4 else 3
    idx0 = ((iy - (y & 7) - 0x5DF0) & 0xFFFF) >> 3
    base = 0x6600 + ((y & 0x1F8) << 2) + (x >> 3)
    alloc, n = {}, idx0
    for k in range(cols):
        for r in range(rows):
            alloc[k, r] = get(base + r * 32 + k) == (n & 0xFF)
            n += 1
    gfx = get(ix + 4) | get(ix + 5) << 8
    level = get(LEVEL_NO)
    return dict(obj=OBJ_INDEX.get(ix), x=x, y=y, cols=cols, rows=rows, idx0=idx0, alloc=alloc, gfx=gfx,
                mirror=get(ix + 6) >> 7, level=level, bank=bank_of(level, gfx))


def placed(f, rsh):
    """The figure in a picture that shows the dirty map moved by rsh rows: its cells, the check cell (the shown cell at
    its centre, else the first shown cell) and its index, or None when no cell is shown."""
    base, cells = _cell_states(f, rsh)
    kc, rc = ((f['x'] & 7) + 12) >> 3, ((f['y'] & 7) + 10) >> 3
    pick = (kc, rc) if cells.get((kc, rc)) == 1 else next((c for c in sorted(cells) if cells[c] == 1), None)
    if pick is None:
        return None
    k, r = pick
    # a column past the right edge (x / 8 + k >= 32): the copier puts that cell on the next row's left edge (the game's
    # cell arithmetic wraps); the sprite there is off the screen. Its screen cells, as (column, row):
    w0 = _window(rsh)[0]
    wrapped = tuple(((a - w0) % 32, (a - w0) // 32) for (kk, rr), st in cells.items() if st == 1 and (f['x'] >> 3) + kk >= 32
                    for a in (base + rr * 32 + kk,))
    return dict(f, cells=cells, check=base + r * 32 + k, check_idx=(f['idx0'] + k * f['rows'] + r) & 0xFF, rsh=rsh,
                wrapped=wrapped)


class PMem:
    """The patched machine's memory: alt ROM image 1 below 0x4000 (writes go nowhere) unless MMU slot 0 holds a level
    page, the hook state page at 0x4000-0x5FFF while MMU slot 2 holds it, banks 5 / 2 / the 7FFD bank. Records the hooks'
    writes into game RAM."""

    def __init__(s, banks, o7ffd, rom, regs, levels=b'', ovl=b''):
        s.banks = [list(b) for b in banks]
        s.rom = list(rom)
        s.state = [0] * 8192
        s.levels = levels
        s.ovl = ovl                             # the override tables (OVPAGE)
        s.cache = {}                            # the image cache pages (CPAGE): RAM the hooks write
        s.slot0_ram = False
        s.R = regs
        s.slot0 = None                          # None: the ROM; else the level page's list
        s.slot0_page = 0xFF
        s.slot2 = False                         # True: the hook state page at 0x4000-0x5FFF
        s.hookw = {}                            # game RAM a hook wrote and the game has not since: the hook's entry SP
        s.err = collections.Counter()
        s.store_writes = 0
        s.out7ffd(o7ffd)

    def map2(s, v):
        if v not in (HP, GP2):
            s.err['slot 2 page %d!' % v] += 1
        s.slot2 = v == HP

    def map0(s, v):
        s.slot0_page = v
        s.slot0_ram = False
        if v == 0xFF:
            s.slot0 = None
        elif LVPAGE <= v < LVPAGE + 2 * len(LEVEL_BANKS):
            o = (v - LVPAGE) * 8192
            s.slot0 = list(s.levels[o:o + 8192]) + [0] * max(0, 8192 - len(s.levels[o:o + 8192]))
        elif OVPAGE <= v < OVPAGE + NOVP:
            o = (v - OVPAGE) * 8192
            s.slot0 = list(s.ovl[o:o + 8192]) + [0] * max(0, 8192 - len(s.ovl[o:o + 8192]))
        elif CPAGE <= v < CPAGE + NCPAGE:
            s.slot0 = s.cache.setdefault(v, [0] * 8192)
            s.slot0_ram = True
        else:
            s.err['slot 0 page %d!' % v] += 1
            s.slot0 = [0] * 8192

    def out7ffd(s, v):
        s.o7ffd = v
        s.top = s.banks[v & 7]

    def __len__(s):
        return 0x20000

    def __getitem__(s, a):
        if a < 0x2000:
            return s.slot0[a] if s.slot0 is not None else s.rom[a]
        if a < 0x4000:
            return s.rom[a]
        if a < 0x6000 and s.slot2:
            return s.state[a - 0x4000]
        if a < 0x8000:
            return s.banks[5][a - 0x4000]
        if a < 0xC000:
            return s.banks[2][a - 0x8000]
        return s.top[a - 0xC000]

    def __setitem__(s, a, v):
        pc = s.R[24]
        if a < 0x2000 and s.slot0 is not None:
            if s.slot0_ram:
                if pc >= 0x4000:
                    s.err['game code wrote the image cache!'] += 1
                s.slot0[a] = v
                return
            s.err['a write to a level or table page!'] += 1
            return
        if a < 0x4000:
            return
        if a < 0x6000 and s.slot2:
            if pc >= 0x4000:
                s.err['game code wrote the hook state page!'] += 1
            s.state[a - 0x4000] = v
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
            _rom_back(s.mem, s.ns)


def _rom_back(mem, ns):
    """An unlocked 7FFD write on the Next: the ROM back in MMU slots 0 and 1 (the game's paging is never locked). The
    original's memory has no slot 0 to map."""
    if hasattr(mem, 'map0'):
        mem.map0(0xFF)
    if ns is not None:
        ns.nr[0x50] = ns.nr[0x51] = 0xFF


def _setup_state(mem, patch, dma=1):
    """What the set-up leaves in the state page: V_DMA (1: a core 3.0 or later with legacy interrupts) and the DMA
    program's template."""
    pk = patch.stub_extra[patch.syms['dmapk'] - patch.syms['setup']:patch.syms['dmapk_end'] - patch.syms['setup']]
    base = patch.syms['DMAPK'] - 0x4000
    mem.state[base:base + len(pk)] = list(pk)
    mem.state[patch.syms['V_DMA'] - 0x4000] = dma


def _dma(ns, mem):
    from .dma import DMA
    ns.dma = DMA(lambda a: mem[a], lambda a, v: mem.__setitem__(a, v), lambda port, v: ns.write(port, v))


def _machine(snap, patch=None):
    """(simulator, memory, tracer, NextState or None) at the snapshot's state; patched: the build's sites + alt ROM."""
    from skoolkit.simulator import Simulator
    from skoolkit.simutils import from_snapshot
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
    mem = PMem(banks, base.memory.o7ffd, patch.rom_image(), None, b''.join(patch.levels), patch.overrides)
    sim = _rw_simulator()(mem, None, None, {'int_active': 0})   # writes below 0x4000 kept (the state page at slot 0)
    sim.low_writes = True
    sim.registers[:] = regs
    mem.R = sim.registers
    ns = NextState()

    def nextreg(r, v):
        if r == 0x50:
            if v != 0xFF and not OVPAGE <= v < CPAGE + NCPAGE and sim.registers[26]:
                mem.err['slot 0 mapped with interrupts on!'] += 1   # the tables and the cache may: the game never reads 0-0x1FFF
            mem.map0(v)
        elif r == 0x52:
            mem.map2(v)
        ns.nr[r] = v
    z80n.install(sim, nextreg)
    tr = _Tracer(mem, ns, sim.registers)
    sim.set_tracer(tr)
    _setup_state(mem, patch)
    _dma(ns, mem)
    return sim, mem, tr, ns


HOOK_T = collections.Counter()      # T-states (3.5 MHz units) each site's hook ran, its calls: the verify reports them
HOOK_SP = [0]                       # the game's SP at the last hook entry (hooks push below it)
HOOK_LIMIT = 2000000                # instructions a hook may run before the verify calls it a hang


def _run_frame(sim, tr, fc, patched, on_pc=None, stop_pc=None):
    """Execute one RZX frame of fc fetches (patched: hook code at 0x0000-0x3FFF uncounted, a site's JP counted as the
    instructions it replaces). on_pc(pc) before each game instruction (pc in the watch set). stop_pc: stop before that
    game instruction. -> (leftover fc (<= 0, or > 0 when stopped), the PC of the last game instruction run)."""
    R, mem, ops = sim.registers, sim.memory, sim.opcodes
    pc = R[24]
    last = pc
    while fc > 0:
        pc = R[24]
        if patched and pc < 0x4000:
            ops[mem[pc]]()
            continue
        if pc == stop_pc:
            return fc, last
        if on_pc is not None and pc in on_pc.watch:
            on_pc(pc)
        op = mem[pc]
        last = pc
        if patched and (pc in SITE_FETCH or (pc == WAIT_LD and op == 0xC3)):    # WAIT_LD: armed by e_wt
            t0 = R[25]
            HOOK_SP[0] = R[12]
            ops[op]()
            n = 0
            while R[24] < 0x4000:           # the whole hook, back to the game
                ops[mem[R[24]]]()
                n += 1
                if n > HOOK_LIMIT:
                    raise RuntimeError('hook at site 0x%04X did not return (PC 0x%04X)' % (pc, R[24]))
            HOOK_T[pc] += R[25] - t0
            HOOK_T[pc, 'n'] += 1
            fc -= SITE_FETCH.get(pc, 1)
            continue
        if op == 0xDD or op == 0xFD:
            r0 = R[15]
            ops[op]()
            fc -= 2 - ((R[15] ^ r0) % 2)
        else:
            ops[op]()
            fc -= 2 if op == 0xCB or op == 0xED else 1
    return fc, last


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
    # every original write to the screen bitmap is stamped with the copy (copier or room pass) that made it: a figure
    # the current picture shows is always written by its copy; a byte no copy since has written keeps an earlier
    # picture's pixels (the room passes redraw a cell only when its tile changes or it holds a composite)
    wstamp, kc = [0] * 6144, [0]
    mbase = type(omem)

    class StampMem(mbase):
        def __setitem__(m, a, v):
            if 0x4000 <= a < 0x5800:
                wstamp[a - 0x4000] = kc[0]
            mbase.__setitem__(m, a, v)
    omem.__class__ = StampMem
    pcache = {}
    colours = None
    if patch.enhanced:
        lists, imgs = paint_lists(patch.enhanced, patch.levels), {}

        def colours(f):
            g = f['gfx'] - GFX0
            if not 1 <= f['level'] <= 5 or g < 0 or g % 128 or g // 128 >= NSLOT:
                return None
            k = (f['level'], g // 128, f['mirror'])
            if k not in imgs:
                imgs[k] = expected_image(patch.levels, k[0], k[1], k[2], patch.enhanced, lists)
            return imgs[k]
    figs = []                       # figures recorded (original model) since the last copier entry
    shown_model = {}                # object -> figure, as committed at the last copier entry
    events = []                     # original copier returns this frame: (screen bitmap, model)
    frozen = [()]                   # GAME OVER box up: the boxes (x, top) of the figures the original leaves frozen

    class OWatch:
        watch = {0x7443, 0x75DD, 0x76D4, 0x77B1, 0x7A61, 0x7E2C} | COPY_RETURNS

        def __call__(s, pc):
            get = omem.__getitem__
            if pc in (0x7443, 0x75DD):
                ix, iy = OR[8] << 8 | OR[9], OR[10] << 8 | OR[11]
                f = figure_model(get, ix, 3 if pc == 0x7443 else 4, iy)
                if f['obj'] is None:
                    fail('a draw of an unknown object!', hex(ix))
                    return
                if f['idx0'] == 2:
                    figs.clear()            # the first figure of an update
                figs[:] = [g for g in figs if g['obj'] != f['obj']]
                figs.append(f)
                c['draws'] += 1
                p = placed(f, 0)
                c['draws clipped'] += p is None or any(v == 2 for v in p['cells'].values())
            elif pc in (0x7A61, 0x7E2C):
                c['screen clears' if pc == 0x7A61 else 'GAME OVER boxes'] += 1
                # the original leaves the last figures frozen around the box until a clear: their 24 x 21 boxes
                frozen[0] = tuple((f['x'], f['y'] - 64) for f in shown_model.values()) if pc == 0x7E2C else ()
                figs.clear()
                shown_model.clear()
            elif pc in (0x76D4, 0x77B1):
                kc[0] += 1
                rsh = 0 if pc == 0x76D4 else ((((OR[4] << 8 | OR[5]) - 0x6720) & 0xFFFF) ^ 0x8000) - 0x8000 >> 5
                c['copies' if pc == 0x76D4 else 'room passes'] += 1
                shown_model.clear()
                for f in figs:
                    p = placed(f, rsh)
                    if p is not None:
                        d = get(p['check'])
                        if d >= p['check_idx'] and d >= 2:
                            shown_model[f['obj']] = p
                        else:
                            c['figures not shown: dirty map reset'] += 1
                if pc == 0x76D4:
                    figs.clear()
            else:
                if len(events) < 64:
                    events.append((pc, list(omem.banks[5][0:6144]), dict(shown_model), (list(wstamp), kc[0])))

    pevents = []

    class PWatch:
        watch = COPY_RETURNS | set(SITE_FETCH)

        def __call__(s, pc):
            if pc in COPY_RETURNS:
                if len(pevents) < 64:
                    pevents.append((pc, list(pmem.banks[5][0:6144]), None, ns.copy()))
            else:
                c['site %04X' % pc] += 1
                shows = any(pmem.state[0x100 + 16 * i] & 1 for i in range(NOBJ))    # a commit with figures recorded
                queued = pmem.state[0x16] > 0                                             # V_QN: draws queued
                if collect and (shows or pc not in COMMIT_SITES) and (queued or pc != 0x7D82) \
                        and sum(1 for st in states if st[0] == pc) < collect:
                    states.append((pc, list(PR), [list(b) for b in pmem.banks], pmem.o7ffd, list(pmem.state), ns.copy()))
    ow, pw = OWatch(), PWatch()
    site_bytes = {_bank_of(a + k) for a, old, new in patch.sites for k in range(len(new))}
    site_bytes |= {_bank_of(WAIT_LD + k) for k in range(3)}     # the wait loop's LD while e_wt has it armed
    frame = 0
    carry = 0
    total = sum(len(r.frames) for r in recs)
    ended = False
    for rec in recs:
        for fr in rec.frames:
            if (stop and frame >= stop) or ended:
                break
            frame += 1
            if fr.fetch_counter <= 0:
                continue
            otr.data = ptr.data = rec.data
            otr.index, otr.end = fr.start, fr.end
            ptr.index, ptr.end = fr.start, fr.end
            events.clear()
            pevents.clear()
            ofc, olast = _run_frame(osim, otr, fr.fetch_counter, False, ow, LEVEL_CALL)
            if ofc > 0:                         # the original reached the level loader's CALL: the end of the lockstep
                pfc, plast = _run_frame(psim, ptr, fr.fetch_counter + carry - ofc, True, pw, LEVEL_CALL)
                ended = True
                c['level load reached (frame)'] = frame
                if PR[24] != LEVEL_CALL or pfc != 0:
                    fail('the patched machine did not reach the level loader with the original!', (frame, hex(PR[24])))
                states.append(('level', list(OR), [list(b) for b in omem.banks], omem.o7ffd))
            else:
                pfc, plast = _run_frame(psim, ptr, fr.fetch_counter + carry, True, pw)
            split = pfc < ofc and not ended     # a patched pair site ran past the frame's end
            carry = pfc - ofc if split else 0
            if split:
                c['two-instruction site split by the frame end (the replayed pair runs before the interrupt)'] += 1
                if len(ex['splits']) < 5:
                    ex['splits'].append((frame, hex(OR[24]), hex(PR[24]), ofc, pfc))
            if not ended and (otr.index != otr.end or ptr.index != ptr.end):
                fail('port readings left over (desync)!', (frame, hex(OR[24]), hex(PR[24]), otr.end - otr.index, ptr.end - ptr.index))
            # copier returns: the original's picture against the patched ULA under the sprites
            if len(events) != len(pevents):
                fail('copier returns differ!', (frame, len(events), len(pevents)))
            for (opc, oscr, model, stamp), (ppc, pscr, pattr, pns) in zip(events, pevents):
                c['copier returns'] += 1
                if opc != ppc:
                    fail('copier return PC differs!', (frame, hex(opc), hex(ppc)))
                    continue
                if pixel_every > 1 and c['copier returns'] % pixel_every:
                    continue
                _picture(c, fail, frame, oscr, pscr, pns, model, pcache, frozen[0], stamp, colours)
            # a frame end with no copier return in it, outside a copy or the clear: the picture again (screens the copier
            # does not draw: the menus, the level text, the ending)
            # (not in the main loop's wait: the build commits there, before the original's copier draws the picture)
            in_wait = 0x7A53 <= OR[24] < 0x7A60 and omem[OR[12]] | omem[(OR[12] + 1) & 0xFFFF] << 8 == MAIN_COPY
            c['frame ends in the main loop\'s wait (the build commits there: no picture)'] += in_wait and not events
            if not split and not ended and not events and not in_wait \
                    and not any(lo <= OR[24] < hi for lo, hi in NO_PICTURE) and frame % FRAME_PICTURE == 0:
                c['frame-end pictures'] += 1
                _picture(c, fail, frame, list(omem.banks[5][0:6144]), list(pmem.banks[5][0:6144]), ns, shown_model, pcache,
                         frozen[0], (wstamp, kc[0]), colours)
            # frame end (or the level loader's CALL): registers and RAM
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
                if pmem.slot0 is not None or pmem.slot2:
                    fail('slot 0 or 2 left on a hook page!', frame)
                if ns.nr.get(7, 0) != 0:
                    fail('CPU speed left changed!', (frame, ns.nr.get(7)))
            if not ended:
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


def _picture(c, fail, frame, oscr, pscr, ns, model, pcache, frozen=(), stamp=None, colours=None):
    """One copier return: sprites against the original picture, the ULA elsewhere, and the colour of each figure.
    frozen: the GAME OVER box is up; the boxes (x, top) of the original's last figures, frozen in the ULA, which the
    build hides by design (default 5): a difference inside one is allowed. stamp: (the copy that last wrote each screen
    byte in the original, the current copy): a figure pixel in a byte the current copy did not write is an earlier
    picture's, left by the original (allowed, counted)."""
    px, bad = sprite_pixels(ns, pcache)
    for b in bad:
        fail('sprite set-up!', (frame, b))
    wrapped = {cell for f in model.values() for cell in f.get('wrapped', ())}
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
                        if any(fx <= x0 + k < fx + 24 and fy <= y < fy + 21 for fx, fy in frozen):
                            c['frozen figure pixels hidden under the GAME OVER box (default 5)'] += 1
                        elif ((x0 + k) >> 3, y >> 3) in wrapped:
                            c['wrapped columns the original puts on the left edge (the build: off the right edge)'] += 1
                        elif stamp is not None and stamp[0][i] != stamp[1]:
                            c['earlier pictures\' figure pixels the original leaves (no copy since rewrote them)'] += 1
                        else:
                            fail('figure pixel missing (ULA differs, no sprite)!', (frame, x0 + k, y))
    for (x, y), (v, bank, n) in px.items():
        o = _bit(oscr, x, y)
        c['sprite pixels compared'] += 1
        if v == 1:
            if o:
                fail('black line over an ink pixel of the original!', (frame, x, y, n))
        elif not o:
            fail('sprite body over a paper pixel of the original!', (frame, x, y, n))
    # the Enhanced set: every sprite pixel in its painted colour (or the kind's pen), at its place in the figure
    if colours is not None:
        for (x, y), (v, bank, n) in px.items():
            f = model.get(n // 4)
            img = colours(f) if f is not None else None
            if img is None:
                continue
            r, k = y - (f['y'] - 64 - 8 * f['rsh']), x - f['x']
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


def _pool(fn, jobs):
    """fn over jobs in a process pool of NEXCLASH_WORKERS processes (1: serial), results in order."""
    import concurrent.futures
    workers = min(int(os.environ.get('NEXCLASH_WORKERS', 0)) or (os.cpu_count() or 1), len(jobs))
    if workers <= 1:
        return [fn(j) for j in jobs]
    import multiprocessing
    with concurrent.futures.ProcessPoolExecutor(workers, mp_context=multiprocessing.get_context('fork')) as pool:
        return list(pool.map(fn, jobs))


def _verify_job(job):
    """(patch, rzx, stop, collect) -> (rzx, Counter, examples, states): one recording's lockstep verify in a worker."""
    patch, rzx, stop, collect = job
    c, ex, st = verify(patch, rzx, stop=stop, collect=collect)
    return rzx, c, ex, st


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


def _cache_never_builds(patch):
    """image's flag test (LD A,(HL); OR A; JR NZ,hit) made to hit always: entries used before they are built."""
    a = patch.syms['image'] - ROM_ORG
    i = patch.rom_code.find(b'\x7E\xB7\x20', a)
    if i < 0 or i > a + 64:
        raise ValueError('negative edit: image\'s cache test not found')
    p = _at_sym(patch, 'image', b'')
    code = bytearray(p.rom_code)
    code[i + 2] = 0x18
    p.rom_code = bytes(code)
    p.page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(code)] = code
    return p


def _dma_short(patch):
    """The set-up's DMA program with a 256-byte length (P2 and P3 never sent)."""
    import copy
    p = copy.deepcopy(patch)
    e = bytearray(p.stub_extra)
    at = p.syms['dmapk'] - p.syms['setup'] + 5
    if e[at:at + 2] != (424).to_bytes(2, 'little'):
        raise ValueError('negative edit: the DMA program\'s length not found')
    e[at:at + 2] = (256).to_bytes(2, 'little')
    p.stub_extra = bytes(e)
    return p


def _no_redo(patch):
    """The frame-counter checks of image and paint (LD A,(V_IC); LD B,A; LD A,(0x7A60); CP B; JR NZ) never jump: the
    slot 0 work kept after an interrupt put the ROM back."""
    code = bytearray(patch.rom_code)
    find = b'\x3A' + patch.syms['V_IC'].to_bytes(2, 'little') + b'\x47\x3A\x60\x7A\xB8\x20'
    n, i = 0, code.find(find)
    while i >= 0:
        code[i + 8:i + 10] = b'\x00\x00'
        n += 1
        i = code.find(find, i + 1)
    if n != 4:
        raise ValueError('negative edit: %d frame-counter checks, not 4' % n)
    p = _patched_rom(patch, [])
    p.rom_code = bytes(code)
    p.page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(code)] = code
    return p


def _keycmp_never_misses(patch):
    """derive's key compare (LD A,(DE); CP (HL); JR NZ,miss; INC E; INC L; DJNZ; POP HL; RET) made to hit always."""
    code = patch.rom_code
    at = [i for i in range(len(code) - 10) if code[i:i + 3] == b'\x1A\xBE\x20' and code[i + 4:i + 7] == b'\x1C\x2C\x10'
          and code[i + 8:i + 10] == b'\xE1\xC9']
    if len(at) != 1:
        raise ValueError('negative edit: derive\'s key compare found %d times' % len(at))
    return _patched_rom(patch, [(code[at[0]:at[0] + 10], 2, b'\x00\x00')])


def negative_patches(patch):
    """(name, broken patch, the failure key it must give; None = any picture failure)."""
    sb = patch.syms
    lv = patch.levels
    return [
        ('the draw stores kept (figures stay on the ULA)', Rick2Patch(lv, neutralise=False), 'a draw store wrote in the patched build!'),
        ('the commit does nothing', _at_sym(patch, 'commit', b'\xC9'), 'figure pixel missing (ULA differs, no sprite)!'),
        ('no clipping', _at_sym(_at_sym(patch, 'build', b'\xAF\x00\x00'), 'clipbuf', b'\xC9'), None),
        ('the image cache never builds', _cache_never_builds(patch), None),
        ('the DMA upload stops at 256 bytes', _dma_short(patch), None),
        ('the mirror ignored', _patched_rom(patch, [(b'\x3A' + sb['V_MIR'].to_bytes(2, 'little') + b'\xB7\x20', 4, b'\x00\x00')]), None),
        ('one colour for every figure', _at_sym(patch, 'bank', b'\x3E\x00\xC9'), 'figure colour differs from the model!'),
        ('the image cache never misses', _keycmp_never_misses(patch), None),
        ('the cache work not redone after an interrupt', _no_redo(patch), 'unit:an interrupt in the cache work left a wrong image!'),
        ('the caller\'s speed not given back', _patched_rom(patch, [(b'\xED\x92\x07\xF1\xC3\x47\x74', 0, b'\x00\x00\x00')]),
         'CPU speed left changed!'),
        ('a room pass does not move the figures', _patched_rom(patch, [(b'\x10\xFA\x7D\xCD', 2, b'\xAF')]), None),
        ('row 0 not clipped', _patched_rom(patch, [(b'\xD1\x3E\x02\xD8', 3, b'\x00')]), None),
        ('the screen clear leaves the figures', _at_sym(patch, 'clsbody', b'\xC9'), 'unit:a figure shown after the screen clear!'),
        ('the level server copies the next level', _patched_rom(patch, [(b'\x3A\xF1\x7E\x3D', 3, b'\x00')]), 'unit:the served level differs from the tape\'s!'),
    ] + ([('the painting ignored (Enhanced set)', _at_sym(Rick2Patch(lv, enhanced=load_enhanced()), 'paint', b'\xC9'),
           'a sprite pixel not in its painted colour!')] if load_enhanced() else [])


PIXEL_FAILS = ('figure pixel missing (ULA differs, no sprite)!', 'black line over an ink pixel of the original!',
               'sprite body over a paper pixel of the original!', 'a figure shown that the copier does not show!',
               'a figure the copier shows is hidden!')
NEG_FRAMES = 3000           # rick2-2: room changes both ways, figures under the HUD row and behind foreground tiles


def negative_results(patch, rzx, frames=NEG_FRAMES, say=print):
    """Each broken build on the recording's first frames: detected = its own failure key (or a picture failure)."""
    negs = negative_patches(patch)
    runs = _pool(_verify_job, [(p, rzx, frames, 0) for name, p, key in negs if not (key and key.startswith('unit:'))])
    out, states = [], None
    for name, p, key in negs:
        if key and key.startswith('unit:'):
            if states is None:
                states = verify(patch, rzx, stop=600, collect=3)[2]
            key = key[5:]
            fails = [k for k in unit_tests(p, states) if k.endswith('!')]
            hit = key in fails
            say('Negative  : %-45s %s %s (unit cases)' % (name, 'DETECTED' if hit else 'NOT DETECTED', sorted(fails)[:3]))
            out.append((name, hit))
            continue
        c = runs.pop(0)[1]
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
    mem = PMem(banks, o7ffd, patch.rom_image(), None, b''.join(patch.levels), patch.overrides)
    mem.state = list(state)
    mem.state[patch.syms['V_CLEV'] - 0x4000] = 0         # the captured cache pages are not kept: it starts cold
    sim = _rw_simulator()(mem, None, None, {'int_active': 0})   # writes below 0x4000 kept (the state page at slot 0)
    sim.low_writes = True
    sim.registers[:] = regs
    mem.R = sim.registers
    ns = ns.copy()

    def nextreg(r, v):
        if r == 0x50:
            mem.map0(v)
        elif r == 0x52:
            mem.map2(v)
        ns.nr[r] = v
    z80n.install(sim, nextreg)
    tr = _Tracer(mem, ns, sim.registers)
    sim.set_tracer(tr)
    _dma(ns, mem)
    # the captured banks hold the build's sites already; a hook copied in from another patch: its code bytes
    return sim, mem, ns


def _run_hook(sim, limit=4000000):
    """From a site's JP (or CALL) through the hook, back to the game: True when it lands on the site's next
    instruction, None if it never returns."""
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


def _run_commit(sim, limit=4000000):
    """_run_hook, but from the main loop's wait (CALL e_wt): e_wt, the loop's EI, then one armed turn with one interrupt
    still to come (e_wl commits: the simulators read the raster as the bottom border) -> True when it lands on the
    loop's CP C with the loop's own LD back."""
    R, mem, ops = sim.registers, sim.memory, sim.opcodes
    if R[24] != WAIT_CALL:
        return _run_hook(sim, limit)
    if not _run_hook(sim, limit):
        return False
    mem[0x7A60] = (R[3] - 1) & 0xFF
    ops[mem[R[24]]]()                       # EI
    if R[24] != WAIT_LD or mem[WAIT_LD] != 0xC3:
        return False
    ops[mem[R[24]]]()                       # JP e_wl
    n = 0
    while R[24] < 0x4000:
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return None
    return R[24] == 0x7A57 and mem[WAIT_LD] == 0x3A


def _shown(ns):
    return sum(1 for n in range(4 * NOBJ) if ns.attr[5 * n + 3] & 0x80)


IRQ_POINTS = 8          # interrupt cases a state: points spread over the hook's slot 0 work


def _run_hook_irq(sim, mem, ns, at=(), limit=4000000):
    """_run_hook with the frame interrupt's effect on the hooks before the slot 0 instructions numbered in at (those run
    while MMU slot 0 holds a hook page and interrupts are on): the handler's frame counter (0x7A60) stepped and its 7FFD
    write (the ROM back in MMU slots 0 and 1) -> (True when back at the site's next instruction, the instructions counted)."""
    R, ops = sim.registers, sim.opcodes
    start = R[24]
    ops[mem[R[24]]]()
    n = k = 0
    while R[24] < 0x4000:
        if R[26] and mem.slot0_page != 0xFF:
            if k in at:
                b5 = mem.banks[5]
                b5[0x7A60 - 0x4000] = (b5[0x7A60 - 0x4000] + 1) & 0xFF
                _rom_back(mem, ns)
            k += 1
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return None, k
    return R[24] == SITE_BACK[start], k


def _cache_view(patch, mem):
    """The image cache's built entries: {entry: its 424 bytes}."""
    cf = patch.syms['CFLAG'] - 0x4000
    out = {}
    for e in range(136):
        if mem.state[cf + e]:
            pg = mem.cache.get(CPAGE + e // 16, [0] * 8192)
            out[e] = bytes(pg[(e & 15) * 512:(e & 15) * 512 + 424])
    return out


def _after_commit(patch, st):
    """The NextState after a captured copier state's commit."""
    sim, mem, ns = _restore(patch, st)
    _run_commit(sim)
    return ns


def unit_tests(patch, states):
    """Cases the recording cannot vary: every site at the four CPU speeds (the caller's NR 7 given back, the same
    registers and RAM), a commit after a dirty-map reset (every figure hidden), the screen clear after shown figures,
    and the level server for each level (the tape's block at 0xA800, the screen cleared as 0x7A61 does, every figure
    hidden, back at 0x7CDB). -> Counter (failures end in '!')."""
    c = collections.Counter()
    by = collections.defaultdict(list)
    for st in states:
        if st[0] != 'level':
            by[st[0]].append(st)
    for pc, sts in sorted(by.items()):
        for st in sts[:3]:
            ref = None
            for speed in (0, 1, 2, 3):
                sim, mem, ns = _restore(patch, st)
                ns.nr[7] = speed
                ok = _run_commit(sim)
                c['speed cases'] += 1
                if not ok:
                    c['hook did not return to its site\'s next instruction!'] += 1
                    continue
                if ns.nr.get(7) != speed:
                    c['speed not given back!'] += 1
                if mem.slot0 is not None or mem.slot2:
                    c['slot 0 or 2 left on a hook page!'] += 1
                got = ([sim.registers[i] for i in CMP], [list(b) for b in mem.banks], bytes(ns.attr), bytes(ns.pat))
                if ref is None:
                    ref = got
                elif got != ref:
                    c['result depends on the CPU speed!'] += 1
    vd, vc, cf = patch.syms['V_DMA'] - 0x4000, patch.syms['V_CLEV'] - 0x4000, patch.syms['CFLAG'] - 0x4000
    for st in [x for x in by.get(0x7D82, []) if x[4][patch.syms['V_QN'] - 0x4000]][:3]:   # draws queued
        got = []
        for dma in (1, 0):                              # the upload by DMA and by OTIR: the same patterns
            sim, mem, ns = _restore(patch, st)
            mem.state[vd] = dma
            if not _run_hook(sim):
                c['hook did not return to its site\'s next instruction!'] += 1
                break
            got.append((bytes(ns.pat), bytes(ns.attr)))
            if dma:
                warm = ({p: list(v) for p, v in mem.cache.items()}, mem.state[vc], mem.state[cf:cf + 136])
        if len(got) < 2:
            continue
        c['DMA cases'] += 1
        if got[0] != got[1]:
            c['the DMA upload differs from the OTIR one!'] += 1
        sim, mem, ns = _restore(patch, st)              # the cache warm (each entry built): the same patterns again
        mem.cache = {p: list(v) for p, v in warm[0].items()}
        mem.state[vc] = warm[1]
        mem.state[cf:cf + 136] = warm[2]
        if not _run_hook(sim):
            c['hook did not return to its site\'s next instruction!'] += 1
            continue
        c['warm-cache cases'] += 1
        c['cache entries built'] += sum(warm[2])
        if (bytes(ns.pat), bytes(ns.attr)) != got[0]:
            c['a cached image differs from a fresh one!'] += 1
        # a frame interrupt inside the slot 0 work (the cache cold, then warm): the same patterns and cache entries
        for cold in (True, False):
            sim, mem, ns = _restore(patch, st)
            if not cold:
                mem.cache = {p: list(v) for p, v in warm[0].items()}
                mem.state[vc] = warm[1]
                mem.state[cf:cf + 136] = warm[2]
            ok, k = _run_hook_irq(sim, mem, ns)
            if not ok or not k:
                continue
            ref = (bytes(ns.pat), bytes(ns.attr), _cache_view(patch, mem))
            for j in range(IRQ_POINTS):
                sim, mem, ns = _restore(patch, st)
                if not cold:
                    mem.cache = {p: list(v) for p, v in warm[0].items()}
                    mem.state[vc] = warm[1]
                    mem.state[cf:cf + 136] = warm[2]
                ok = _run_hook_irq(sim, mem, ns, {k * j // IRQ_POINTS + j % 3})[0]
                c['interrupt cases'] += 1
                if not ok:
                    c['hook did not return to its site\'s next instruction!'] += 1
                elif (bytes(ns.pat), bytes(ns.attr), _cache_view(patch, mem)) != ref:
                    c['an interrupt in the cache work left a wrong image!'] += 1
    cps = by.get(WAIT_CALL, [])[:3]
    for st in cps:
        sim, mem, ns = _restore(patch, st)
        for a in range(0x6600, 0x6B00):
            mem.banks[5][a - 0x4000] = 1            # what 0x8969 leaves: every cell restored from its tile
        if not _run_commit(sim):
            c['hook did not return to its site\'s next instruction!'] += 1
            continue
        c['dirty-reset cases'] += 1
        if _shown(ns):
            c['a figure shown after a dirty-map reset!'] += 1
    for st in cps:                                    # the screen clear after a commit that shows figures
        sim, mem, ns = _restore(patch, st)
        if not _run_commit(sim):
            c['hook did not return to its site\'s next instruction!'] += 1
            continue
        shown = _shown(ns)
        sim.registers[24] = 0x7A61
        if not _run_hook(sim):
            c['hook did not return to its site\'s next instruction!'] += 1
            continue
        c['screen-clear cases'] += 1
        c['sprites shown before a clear'] += shown
        if sim.registers[6] << 8 | sim.registers[7] != 0x4000:
            c['the clear\'s LD HL,0x4000 not replayed!'] += 1
        if _shown(ns):
            c['a figure shown after the screen clear!'] += 1
    shows = [st for st in cps if _shown(_after_commit(patch, st))]
    for st in (shows or cps)[:1]:                     # the level server, each level, after a commit that shows figures
        for lev in range(1, 6):
            for speed in (0, 3):
                sim, mem, ns = _restore(patch, st)
                if not _run_commit(sim):
                    c['hook did not return to its site\'s next instruction!'] += 1
                    continue
                shown = _shown(ns)
                R = sim.registers
                mem[LEVEL_WANTED] = lev
                regs0 = [R[i] for i in (2, 3, 4, 5, 6, 7)]
                sp0 = R[12]
                ns.nr[7] = speed
                R[12] = (sp0 - 2) & 0xFFFF                 # the CALL's return address
                mem[R[12]], mem[R[12] + 1] = 0xDB, 0x7C
                R[24] = 0x7CD8
                # the site holds CALL e_lv: run it as the game would (the CALL pushes 0x7CDB again)
                R[12] = sp0
                ok = _run_hook(sim)
                c['level-server cases'] += 1
                c['sprites shown before a level'] += shown
                if not ok:
                    c['the level server did not return to 0x7CDB!'] += 1
                    continue
                if R[12] != sp0:
                    c['the level server left the stack unbalanced!'] += 1
                got = bytes(mem[a] for a in range(0xA800, 0xA800 + LEVEL_BYTES))
                if got != patch.levels[lev - 1]:
                    c['the served level differs from the tape\'s!'] += 1
                scr = mem.banks[5]
                if any(scr[0:6144]) or any(v != 0x47 for v in scr[6144:6912]):
                    c['the screen not cleared as 0x7A61 does!'] += 1
                if _shown(ns):
                    c['a figure shown after the level server!'] += 1
                if [R[i] for i in (2, 3, 4, 5, 6, 7)] != regs0:
                    c['the level server lost BC / DE / HL!'] += 1
                if ns.nr.get(7) != speed:
                    c['speed not given back!'] += 1
                if mem.slot0 is not None or mem.slot2:
                    c['slot 0 or 2 left on a hook page!'] += 1
    return c


# ---------------------------------------------------------------------------------------------
# The level load without the tape: notape_check
# ---------------------------------------------------------------------------------------------

LOADER_SPAN = (0x846A, 0x8511)  # the recordings' own level loader and its buffers (not the original's code: Intake)


def _replay_to(rzx, pc, limit=None):
    """The original replays rzx until it is about to run pc -> (machine, memory, frame) or None."""
    import skoolkit.rzxplay as rz
    from skoolkit.snapshot import Snapshot
    blocks = rz.parse_rzx(rzx)
    snap = next(b.obj for b in blocks if isinstance(b.obj, Snapshot))
    recs = [b.obj for b in blocks if isinstance(b.obj, rz.InputRecording)]
    sim, mem, tr, _ = _machine(snap)
    frame = 0
    for rec in recs:
        for fr in rec.frames:
            frame += 1
            if limit and frame > limit:
                return None
            if fr.fetch_counter <= 0:
                continue
            tr.data, tr.index, tr.end = rec.data, fr.start, fr.end
            fc, last = _run_frame(sim, tr, fr.fetch_counter, False, None, pc)
            if fc > 0:
                return sim, mem, frame
            _end_frame(sim, last)
    return None


def notape_check(patch, rzx_a, rzx_b):
    """Level n's recording ends in the tape load of level n + 1, and level n + 1's starts after it at STOP TAPE AND
    PRESS FIRE (the same session). The build replaces the load and both messages: from rzx_a's state at the level
    loader's CALL (0x7CD8) the patched machine runs CALL e_lv back to 0x7CDB; the original replays rzx_b to 0x7CDB (the
    player's fire). Their RAM is compared: -> Counter of differing bytes by part (failures end in '!')."""
    c = collections.Counter()
    a = _replay_to(rzx_a, LEVEL_CALL)
    b = _replay_to(rzx_b, 0x7CDB)
    if a is None or b is None:
        c['the level loader or its return not reached!'] += 1
        return c
    osim, omem, fa = a
    bsim, bmem, fb = b
    c['frames to the CALL (level n)'] = fa
    c['frames to the return (level n + 1)'] = fb
    from skoolkit.simulator import Simulator
    from . import z80n
    banks = [list(x) for x in omem.banks]
    for addr, old, new in patch.sites:
        for k, v in enumerate(new):
            bk, o = _bank_of(addr + k)
            banks[bk][o] = v
    mem = PMem(banks, omem.o7ffd, patch.rom_image(), None, b''.join(patch.levels), patch.overrides)
    sim = _rw_simulator()(mem, None, None, {'int_active': 0})   # writes below 0x4000 kept (the state page at slot 0)
    sim.low_writes = True
    sim.registers[:] = list(osim.registers)
    mem.R = sim.registers
    ns = NextState()

    def nextreg(r, v):
        if r == 0x50:
            mem.map0(v)
        elif r == 0x52:
            mem.map2(v)
        ns.nr[r] = v
    z80n.install(sim, nextreg)
    sim.set_tracer(_Tracer(mem, ns, sim.registers))
    if not _run_hook(sim):
        c['the level server did not return to 0x7CDB!'] += 1
        return c
    if sim.registers[12] != bsim.registers[12]:
        c['SP differs after the level load!'] += 1
    site = {_bank_of(x + k) for x, o, n in patch.sites for k in range(len(n))}
    for bk in range(8):
        for i in range(16384):
            v1, v2 = mem.banks[bk][i], bmem.banks[bk][i]
            if v1 == v2 or (bk, i) in site:
                continue
            addr = _bank_addr(bk, i, 0x10)
            if bk == 5 and i < 6912:
                c['screen (the tape messages)'] += 1
            elif addr is not None and 0xA800 <= addr < 0xFD00:
                c['level block differs!'] += 1
            elif addr is not None and LOADER_SPAN[0] <= addr < LOADER_SPAN[1]:
                c['the recordings\' loader workspace'] += 1
            elif addr == 0x7253:
                c['last input (the fire press)'] += 1
            elif addr == 0x7A60:
                c['interrupt counter'] += 1
            elif addr is not None and bsim.registers[12] - 64 <= addr < bsim.registers[12]:
                c['stack below SP (dead)'] += 1
            elif bk == 6 or (addr is not None and 0x7A60 <= addr < 0x7B00):
                c['music player (bank 6 and its variables)'] += 1
            else:
                c['other differs!'] += 1
                if c['other differs!'] <= 8:
                    c['other: bank %d 0x%04X %d %d!' % (bk, i, v1, v2)] += 1
    return c


# ---------------------------------------------------------------------------------------------
# The whole run
# ---------------------------------------------------------------------------------------------

def _notape_job(job):
    return notape_check(*job)


SIDE_B = 'Rick Dangerous 2 (1990)(Micro Style)(Side B).tzx'   # the original level blocks beside the start snapshot


# ---------------------------------------------------------------------------------------------
# Colour sheets and recolour (docs/COLOURS.md): the Enhanced set is the default build with the painting's map; recolour
# splices the override tables (banks 23-25) and the set-up's palette (bank 10) - banks the game never reads
# ---------------------------------------------------------------------------------------------

RECOLOUR = {'game': RECORD, 'output': 'enhanced', 'colours': 'docs/profiles/rick_dangerous_2_enhanced.json', 'clear': False,
            'palette': True, 'note': 'Rick Dangerous 2: every figure pixel painted (4-bit, one 16-colour palette); '
            'the default build keeps one colour a figure kind'}
COLOUR_KEYS = 'rick2-level-slot-graphics-byte-msb-v1'


def set_palette(m):
    """The 16 sprite colours (RRRGGGBB) a build with map m shows in its Enhanced banks."""
    return list(m.get('palette') or SHEET_PALETTE)


def nex_levels(nex):
    """The five level blocks a build holds (banks 16-22)."""
    from .recolour import nex_offsets
    d = bytes(nex)
    off = nex_offsets(d)
    data = b''.join(d[off[b]:off[b] + 16384] for b in LEVEL_BANKS)
    return [data[LEVEL_BYTES * k:LEVEL_BYTES * (k + 1)] for k in range(5)]


def nex_peek(nex):
    """The game memory of a build (banks 5, 2, 0) with its level blocks as peek.levels (the colour inputs)."""
    from .recolour import nex_offsets
    d = bytes(nex)
    off = nex_offsets(d)
    ram = {b: d[off[b]:off[b] + 16384] for b in (5, 2, 0)}

    def peek(a):
        return ram[5][a - 0x4000] if a < 0x8000 else (ram[2][a - 0x8000] if a < 0xC000 else ram[0][a - 0xC000])
    peek.levels = nex_levels(nex)
    return peek


def colour_identity(peek):
    """The sheet identity: the five level blocks the keys index (MD5 each)."""
    levels = getattr(peek, 'levels', None)
    if levels is None:
        raise ValueError('colour identity: no level blocks')
    return {'schema': 1, 'game': RECORD, 'engine': RECORD, 'keys': COLOUR_KEYS,
            'inputs': {'level_%d' % (k + 1): hashlib.md5(b).hexdigest() for k, b in enumerate(levels)}, 'geometry': None}


def recolour(nex, cmap):
    """The build with map cmap ({}: the default build): the override tables and the set-up's palette replaced. Refuses a
    .nex that is not this version's build (hook code, set-up code, sites)."""
    from .recolour import nex_offsets, splice, entries
    d = bytes(nex)
    off = nex_offsets(d)
    need = set(OV_BANKS) | {10, 12} | set(LEVEL_BANKS)
    if not need <= set(off):
        raise ValueError('not a Rick Dangerous 2 sprite build: banks %s missing' % sorted(need - set(off)))
    levels = nex_levels(nex)
    if [b[LEVEL_NO - 0xA800] for b in levels] != [1, 2, 3, 4, 5]:
        raise ValueError('not a Rick Dangerous 2 sprite build: no level blocks in banks 16-22')
    ent = entries(cmap)
    cm = dict(ent, palette=set_palette(cmap)) if ent else None
    p = Rick2Patch(levels, enhanced=cm)
    b12 = d[off[12]:off[12] + 8192]
    lo, hi = p.regblock - 0x2000, p.regblock - 0x2000 + 20
    if b12[:lo] != bytes(p.page[:lo]) or b12[hi:] != bytes(p.page[hi:8192]):
        raise ValueError('hook code differs from this version\'s (rebuild with nexclash.py auto)')
    peek = nex_peek(nex)
    for a, old, new in p.sites:
        if bytes(peek(a + k) for k in range(len(new))) != new:
            raise ValueError('patch site 0x%04X does not hold this build\'s hook' % a)
    b10 = bytearray(d[off[10]:off[10] + 16384])
    sp, pl = 0x1000 + p.syms['pal'] - p.syms['setup'], 0x1000 + len(p.stub_extra)
    if bytes(b10[0x1000:sp]) != p.stub_extra[:sp - 0x1000]:
        raise ValueError('set-up code differs from this version\'s (rebuild with nexclash.py auto)')
    b10[0x1000:pl] = p.stub_extra
    nb = {b: p.extra_banks[b] for b in OV_BANKS}
    nb[10] = bytes(b10)
    out, changed = splice(nex, nb)
    return out, {'banks changed': changed, 'colour-map entries': len(ent)}


def sheet_figures(levels):
    """The (level, slot) figures of a colour sheet: slots 0-26 once (level 1's: the same in every level), then each
    level's slots 27-67 that hold a drawing (a first row and 1-21 rows)."""
    out = [(1, s) for s in range(27)]
    for lev in range(1, 6):
        for s in range(27, NSLOT):
            src = levels[lev - 1][GFX0 - 0xA800 + 128 * s:GFX0 - 0xA800 + 128 * (s + 1)]
            if 0 < src[1] <= 21 and src[0] + src[1] <= 21:
                out.append((lev, s))
    return out


def sheets(levels, prefix, cmap=None):
    """<prefix>_PAINTING_SPRITES.png + _layout.json and <prefix>_REFERENCE_ALL_SPRITES.png: every figure whole, at 1:1,
    in the colours a build with cmap shows (the default single colours with no map). Keys COLOUR_KEYS."""
    from . import coloursheet as cs
    from .master_palette import MASTER_RGB888 as MASTER
    pal = set_palette(cmap or {})
    pen = lambda b: pen_of(b, pal)
    comps, ent_all = [], {}
    for lev, s in sheet_figures(levels):
        src = levels[lev - 1][GFX0 - 0xA800 + 128 * s:GFX0 - 0xA800 + 128 * (s + 1)]
        start, n = src[0], src[1]
        sid = '%s/%02d' % ('shared' if s < 27 else 'L%d' % lev, s)
        bank = COLTAB[lev, s]
        ent, pix = {}, []
        for y in range(start, start + n):
            row = 2 + 6 * (y - start)
            for x in range(24):
                col, bit = divmod(x, 8)
                g, mk = row + (2, 1, 0)[col], row + (3, 5, 4)[col]
                key = '%s/%02X' % (sid, g)
                meta = [bytes((src[g], src[mk])).hex(), bank]
                ent[key] = meta
                gb, mb = src[g] >> (7 - bit) & 1, src[mk] >> (7 - bit) & 1
                code = 2 if gb else (1 if not mb else 0)
                pix.append((x, y, key, bit, (0, 2, 1)[code], (0, 1, pen(bank))[code]))
        ent_all.update(ent)
        comps.append(dict(parts=[dict(id=sid, w=24, h=21, dx=0, dy=0, dmir=0, entries=ent, pixels=pix)], count=1,
                          group='Shared' if s < 27 else 'Level %d' % lev))
    ident = colour_identity(type('P', (), {'levels': levels})())
    rgb = [MASTER[v] for v in pal]
    cmap_e = {k: v for k, v in (cmap or {}).items() if k != 'palette'}
    cs.write(comps, prefix + '_PAINTING_SPRITES.png', prefix + '_PAINTING_SPRITES_layout.json', rgb, cmap_e, width=512,
             identity=ident, all_swatches=True)
    cs.write(comps, prefix + '_REFERENCE_ALL_SPRITES.png', prefix + '_REFERENCE_ALL_SPRITES_layout.json', rgb, cmap_e,
             width=512, identity=ident, all_swatches=True)
    return [prefix + '_PAINTING_SPRITES.png', prefix + '_REFERENCE_ALL_SPRITES.png']


def auto(a, z80, name, out, say):
    """Plain, sprite and Enhanced builds with boot checks, the lockstep verify of each recording up to its level load in
    both colour modes, unit cases, the level loads without the tape (each recording's end against the next one's
    start) and the negative controls (whole runs only)."""
    import time
    from . import recolour as rc
    say('Game      : %s' % name)
    say('Engine    : rick_dangerous_2 (Rick Dangerous\'s renderer: draw stores turned into loads; figures as 4-bit '
        'sprites in their kind\'s colour (Enhanced: the painting\'s), images built once a level, queued at the draw, '
        'derived after the walk, shown in the wait before the copier; levels from memory, no tape messages)')
    levels = level_blocks(os.path.join(os.path.dirname(os.path.abspath(z80)), SIDE_B))
    plain, spr, bad = build(z80, levels, out, name, say)
    ok = not bad
    patch = Rick2Patch(levels)
    cm = load_enhanced(rc.build_colours_path(ENHANCED))
    modes = [('Verify    ', patch)] + ([('Enhanced  ', Rick2Patch(levels, enhanced=cm))] if cm else [])
    stop = getattr(a, 'quick', None)
    rzxs = list(getattr(a, 'rzx', None) or [])
    first = rzxs[0] if rzxs else None
    t = time.time()
    jobs = [(m, p, r) for m, p in modes for r in rzxs]
    done = _pool(_verify_job, [(p, r, stop, 3) for m, p, r in jobs])
    states = collections.defaultdict(list)
    for (m, p, r), (_, c, ex, st) in zip(jobs, done):
        states[m] += st
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        ok = ok and not fails
        say('%s: %s  %d frames%s, %d draws (%d clipped), %d copies + %d room passes, %d figures shown, '
            '%d ULA pixels under sprites, %d sprite pixels against the original%s, %.0fs -> %s' % (
                m, os.path.basename(r), c['frames'], (' (to the level load at %d)' % c['level load reached (frame)'])
                if c['level load reached (frame)'] else '', c['draws'], c['draws clipped'], c['copies'], c['room passes'],
                c['figures shown'], c['ULA pixels differing'], c['sprite pixels compared'],
                ', %d in their painted colours' % c['Enhanced pixels compared'] if p.enhanced else '',
                time.time() - t, 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        say('Allowed   : %s' % ', '.join('%s %d' % (k, v) for k, v in sorted(c.items())
                                         if k.startswith(('stack bytes', 'A / F', 'two-instruction', 'figures not shown', 'hook pushes'))))
        for k, v in ex.items():
            if k.endswith('!'):
                say('            %s: %s' % (k, str(v)[:300]))
    for m, p in modes:
        if not states[m]:
            if rzxs:
                ok = False
                say('Unit      : no states from the recordings: FAIL')
            continue
        u = unit_tests(p, states[m])
        uf = {k: v for k, v in u.items() if k.endswith('!')}
        ok = (ok and not uf and u['speed cases'] > 0 and u['dirty-reset cases'] > 0 and u['screen-clear cases'] > 0
              and u['level-server cases'] > 0 and u['sprites shown before a clear'] > 0 and u['sprites shown before a level'] > 0
              and u['DMA cases'] > 0 and u['warm-cache cases'] > 0 and u['interrupt cases'] > 0)
        say('Unit      : %s%d speed cases (every site at the four CPU speeds), %d DMA cases (= OTIR), %d warm-cache cases '
            '(%d entries built; = cold), %d interrupt cases (one inside the slot 0 work; = none), %d dirty-reset cases, '
            '%d screen-clear cases (%d sprites shown before), %d level-server cases (%d sprites shown before) -> %s' % (
                'Enhanced: ' if p.enhanced else '', u['speed cases'], u['DMA cases'], u['warm-cache cases'],
                u['cache entries built'], u['interrupt cases'], u['dirty-reset cases'], u['screen-clear cases'], u['sprites shown before a clear'],
                u['level-server cases'], u['sprites shown before a level'], 'PASS' if not uf else 'FAIL %s' % uf))
    if not stop:
        names = sorted(r for r in rzxs if os.path.basename(r)[6:7].isdigit())   # rick2-1 .. rick2-5: one session
        for (ra, rb), c in zip(zip(names, names[1:]), _pool(_notape_job, [(patch, ra, rb) for ra, rb in zip(names, names[1:])])):
            fails = {k: v for k, v in c.items() if k.endswith('!')}
            ok = ok and not fails
            say('No tape   : %s -> %s: %s -> %s' % (os.path.basename(ra), os.path.basename(rb),
                                                   ', '.join('%s %d' % kv for kv in sorted(c.items()) if not kv[0].endswith('!')),
                                                   'PASS' if not fails else 'FAIL %s' % fails))
    if first and not stop:
        res = negative_results(patch, first, say=say)
        ok = ok and res and all(h for _, h in res)
        say('Negative  : %d/%d DETECTED' % (sum(1 for _, h in res if h), len(res)))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
