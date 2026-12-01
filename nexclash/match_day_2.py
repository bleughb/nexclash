"""Match Day II (Ocean, 1987, 48K) - engine 'match_day_2': every figure as hardware sprites in its team's live colours.
Facts and decisions: games/match_day_2.md; hooks: asm/match_day_2_hooks.asm.

The interrupt handler runs the draw pass (0xA72A CALL C,0xADF6) when the main loop asked for one. It XORs every
object (20 records of 27 bytes at 0xA24A: the ball's shadow, four kickometer markers, the ball, 14 players with the
two keepers) off and on again through 0xB33E and paints team 2's ink into their cells. The build runs that pass
unchanged with MMU slot 2 on a trash page (its screen writes land there, every register and game byte stays the
original's), at 28 MHz inside a pace window that waits for the original's time (K = PACE_K), and h_commit shows each
drawn object from its record (IX+1 bit 0, IX+21/22 graphic, IX+23/24 screen address, IX+2 bit 4 drawn twice) as 4-bit
sprites from an atlas of the unshifted images, uploaded once by setup; the keepers' graphics, mirrored in place when
play turns to the other goal (0xAA3A, flag 0xB0AF), have a second hash table. The screen clear (0xA762) and the
attribute fill (0xA7A8) hide them.
"""
import collections
import hashlib
import json
import os

RECORD = 'match_day_2'
ROM_ORG = 0x3A08                # after the IM 2 vector bytes 0x39FF-0x3A00 (I = 0x39, kept FF FF)
ALT_PAGE = 24                   # the alt ROM image's source page (bank 12)
STATE = 21                      # z80tonex.STUB_PAGE_HI: hook_page_data, at slot 3 (0x6000) inside h_commit
TRASH = 26                      # bank 13: the draw pass's slot 2 page
PAT0 = 28                       # bank 14: the atlas, uploaded by setup
TAIL_ADDR = None                # the start-up tail: the converter's choice below SP in the loader state (0x74xx,
                                # the player graphics the game builds after the joystick menu: written before read)
ATLAS_SRC = 'matchdy2-start.z80'    # a state with the graphics built (the loader state has them still packed):
                                    # the atlas, the keeper-facing flag's start value, the trash page's 0x5B00-0x5FFF
OBJ0, NOBJ, OSIZE = 0xA24A, 20, 27
COL1, COL2 = 0xA76B, 0xA76C
SITES = {   # addr: (original, new opcode, hook symbol, kind)
    0xA72A: ('dcf6ad', 0xDC, 'h_draw', 'draw'),
    0xA762: ('210040', 0xC3, 'h_cls', 'clear'),
    0xA7A8: ('f5cdf5', 0xC3, 'h_col', 'colours'),
}
INTERIORS = (0xA72B, 0xA72C, 0xA763, 0xA764, 0xA7A9, 0xA7AA, 0xA7AB)   # 0xA7A9 also follows 0xA7A8 in the original
HIDES = {0xA762: 'clear', 0xA7A8: 'colours'}
RESUME = {0xA72A: 0xA72D, 0xA762: 0xA765}                        # 0xA7A8: the routine's return (0xA7AC path)
# page layout (offsets in the state page; the asm's EQUs at 0x6000 + offset)
P_SPD, P_VCOL, P_LASTN, P_MISS = 0x0803, 0x0804, 0x0806, 0x0808
P_YB, P_RECADDR, P_KEY, P_LIST = 0x0820, 0x0900, 0x0A00, 0x0B00
P_IMGPTR, P_DOUBLE, P_RECS, P_RGB = 0x1400, 0x1600, 0x1700, 0x1F00
HASH = 27                       # bank 13's upper page: graphic address -> image (at slot 2 inside the commit)
HASH_M = 30                     # bank 15's lower page: the same with the keepers' graphics mirrored
KFLAG = 0xB0AF                  # the game's keeper-facing flag: CPL'd at 0xB0B0, then 0xAA3A mirrors their graphics
P_KF0 = 0x0811
ULA_RGB = [0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF]
CMP = list(range(0, 24)) + [26, 27]             # hooklib.CMP_R: every register with R (15); not T, MEMPTR
_HERE = os.path.dirname(os.path.abspath(__file__))


def _profile_path():
    return os.path.join(_HERE, '..', 'docs', 'profiles', RECORD + '.json')


def load_profile():
    return json.load(open(_profile_path()))


def is_match_day_2(snap):
    try:
        sg = load_profile()['signature']
    except FileNotFoundError:
        return False
    if snap.machine != '48K' or not sg.get('bytes'):
        return False
    sig = bytes.fromhex(sg['bytes'])
    a = int(sg['addr'])
    return bytes(snap.memory[a:a + len(sig)]) == sig


# ---------------------------------------------------------------------------------------------
# The atlas: every image the plotter can draw, from the game's own selector 0xA808 run per input
# ---------------------------------------------------------------------------------------------

TYPES = [0, 1, 2, 3] + list(range(4, 46)) + list(range(128, 142)) + [254, 255]
PLAYER = lambda t: 4 <= t < 128 or 128 <= t < 254       # players and keepers: solid (solid_mask's paper filled)
MARKER = (254, 255)                                      # kickometer markers: also a drawn-twice variant


def _select(mem, typ, shift, phase, v9):
    """Run 0xA808 (B = shift, IX+19 = type, (0xA491) = ball phase, IX+9 = kickometer) -> (DE, columns, rows)."""
    from skoolkit.simulator import Simulator
    m = bytearray(mem)
    ix = 0x5B00
    m[ix + 19], m[ix + 9], m[0xA491] = typ, v9, phase
    m[0x5BF0], m[0x5BF1] = 0x00, 0x5C
    s = Simulator(m, {'A': shift, 'B': shift, 'IX': ix, 'SP': 0x5BF0, 'PC': 0xA808, 'HL': 0x4000 | shift})
    for _ in range(3000):
        if s.registers[24] == 0x5C00:
            r = s.registers
            return (r[4] << 8 | r[5], r[2], m[0xB33C])
        s.run()
    raise ValueError('0xA808 did not return for type %d' % typ)


def bitmap(mem, de, w, rows):
    """The plotter's bytes (column-major, each column bottom row first) -> rows top..bottom, w*8-bit ints."""
    out = [0] * rows
    for c in range(w):
        for r in range(rows):
            out[rows - 1 - r] |= mem[(de + c * rows + r) & 0xFFFF] << (8 * (w - 1 - c))
    return out


def images(mem):
    """-> (bases, keys): bases = [(name, rows top..bottom (ints, width bits), width bits, solid)], keys = {DE drawn
    (after k columns clipped at the left): (base index, x offset of the unshifted image = shift - 8k)}. Every shifted
    image must be the unshifted one moved right by the shift (checked)."""
    seen = {}
    bases, keys = [], {}

    def base(name, b0, wbits, t):
        key = (tuple(b0), wbits)
        if key not in seen:
            seen[key] = len(bases)
            bases.append((name, b0, wbits, PLAYER(t), t))
        return seen[key]

    def put(de, w, rows, bi, sh):
        for k in range(w):
            d = (de + k * rows) & 0xFFFF
            v = (bi, sh - 8 * k)
            if keys.get(d, v) != v:
                raise ValueError('graphic address %04X names two images' % d)
            keys[d] = v
    for t in TYPES:
        for phase in (range(4) if t < 4 else (0,)):
            for v9 in (range(0, 8, 2) if t == 255 else (0,)):
                name = 'type %d%s%s' % (t, ' phase %d' % phase if t < 4 else '', ' level %d' % v9 if t == 255 else '')
                de0, w0, rows = _select(mem, t, 0, phase, v9)
                b0 = bitmap(mem, de0, w0, rows)
                drawn = [(sh,) + _select(mem, t, sh, phase, v9) for sh in (0, 2, 4, 6)]
                exact = True
                for sh, de, w, r in drawn:
                    want = [(x << (8 * w - 8 * w0)) >> sh if w >= w0 else x >> sh for x in b0]
                    if r != rows or bitmap(mem, de, w, r) != want:
                        exact = False
                if exact:
                    bi = base(name, b0, w0 * 8, t)
                    for sh, de, w, r in drawn:
                        put(de, w, r, bi, sh)
                else:                   # each shift its own image (the kickometer's out-of-range levels)
                    for sh, de, w, r in drawn:
                        bi = base(name + ' shift %d' % sh, bitmap(mem, de, w, r), w * 8, t)
                        put(de, w, r, bi, 0)
    return bases, keys


def keeper_mirror(rows, wbits):
    """A keeper image after 0xAA3A (the graphics facing the other way): M(x) = B(W - 7 - x)."""
    out = []
    for x in rows:
        b = '{:0{}b}'.format(x, wbits)
        out.append(int(''.join(b[wbits - 7 - i] if 0 <= wbits - 7 - i < wbits else '0' for i in range(wbits)), 2))
    return out


def mirror_keepers(mem):
    """mem with the keepers' graphics facing the other way, as 0xAA3A leaves them (each shift M >> s, M the mirror)."""
    m = bytearray(mem)
    for t in range(128, 142):
        de0, w0, rows = _select(mem, t, 0, 0, 0)
        M = keeper_mirror(bitmap(mem, de0, w0, rows), w0 * 8)
        for sh in (0, 2, 4, 6):
            de, w, r = _select(mem, t, sh, 0, 0)
            for c in range(w):
                for y in range(r):
                    m[(de + c * r + y) & 0xFFFF] = ((M[r - 1 - y] >> sh) >> (8 * (w - 1 - c))) & 255
    return bytes(m)


def double(rows, wbits):
    """The image drawn twice, one row apart, by XOR (IX+2 bit 4): rows + 1."""
    h = len(rows)
    return [(rows[r] if r < h else 0) ^ (rows[r - 1] if r >= 1 else 0) for r in range(h + 1)]


def solid_mask(rows, w):
    """Solid players: per row the paper with ink on both sides in its row and above and below in its column. Body and
    head are filled; a gap open along a whole row or column (between the legs) stays open."""
    h = len(rows)
    col = [0] * h
    for x in range(w):
        b = 1 << (w - 1 - x)
        ys = [y for y in range(h) if rows[y] & b]
        for y in (range(ys[0] + 1, ys[-1]) if ys else ()):
            col[y] |= b
    out = []
    for v, c in zip(rows, col):
        span = ((1 << v.bit_length()) - (v & -v)) if v else 0     # first ink to last ink
        out.append(span & c & ~v)
    return out


def _tiles(rows, wbits, solid, rule=None):
    """-> (pixel grid {(x, y): 1 ink / 2 fill}, lead, width): the image trimmed to its used columns."""
    fill = (rule or solid_mask)(list(rows), wbits) if solid else [0] * len(rows)
    orr = 0
    for x in rows:
        orr |= x
    if not orr:
        return {}, 0, 0
    lead = 0
    while not (orr >> (wbits - 1 - lead)) & 1:
        lead += 1
    trail = 0
    while not (orr >> trail) & 1:
        trail += 1
    if wbits <= 16:                     # one tile wide: untrimmed, so mirrored frames share their patterns
        lead, trail = 0, 0
    grid = {}
    for y, (x, f) in enumerate(zip(rows, fill)):
        for i in range(wbits):
            bit = 1 << (wbits - 1 - i)
            if x & bit:
                grid[(i, y)] = 1
            elif f & bit:
                grid[(i, y)] = 2
    return grid, lead, wbits - lead - trail


def atlas(mem, rule=None):
    """-> dict: patterns (16K), page tables, per image the tiles, keys. 4-bit 16 x 16 patterns: 0 transparent,
    1 ink, 2 a player's paper filled (solid_mask, or rule); a tile and its mirror share one pattern."""
    bases, keys = images(mem)
    imgs = []           # [(name, rows, wbits, solid, type)] base images then the drawn-twice variants
    for b in bases:
        imgs.append(b)
    dbl = {}
    for i, (name, rows, wb, solid, t) in enumerate(bases):
        if t in MARKER:
            dbl[i] = len(imgs)
            imgs.append((name + ' drawn twice', double(rows, wb), wb, False, t))
    mirror = {}                     # keeper bases: their image with the graphics facing the other way (0xAA3A)
    for i, (name, rows, wb, solid, t) in enumerate(bases):
        if 128 <= t < 254:
            mirror[i] = len(imgs)
            imgs.append((name + ' facing the other way', None, wb, solid, t))
    pats, pidx = [], {}
    recs = []
    mirror_of = {v: k for k, v in mirror.items()}
    for n, (name, rows, wb, solid, t) in enumerate(imgs):
        if rows is None:            # the mirror of a keeper: M(x) = B(W - 7 - x); B's tile at dx -> W - 22 - dx, X mirror
            b = mirror_of[n]
            recs.append((recs[b][0], [(wb - 22 - dx, dy, p, fl ^ 0x08) for dx, dy, p, fl in recs[b][1]]))
            continue
        grid, lead, width = _tiles(rows, wb, solid, rule)
        tl = []
        for ty in range((len(rows) + 15) // 16):
            for tx in range((width + 15) // 16 if width else 0):
                tile = tuple(tuple(grid.get((lead + 16 * tx + i, 16 * ty + j), 0) for i in range(16)) for j in range(16))
                if not any(any(r) for r in tile):
                    continue
                mir = tuple(tuple(reversed(r)) for r in tile)
                if tile in pidx:
                    p, fl = pidx[tile], 0
                elif mir in pidx:
                    p, fl = pidx[mir], 0x08
                else:
                    p, fl = len(pats), 0
                    pidx[tile] = p
                    pats.append(tile)
                tl.append((lead + 16 * tx, 16 * ty, p, fl))
        # the drawn-twice image's second copy is one row below: its bottom is the record's row + 1
        recs.append((len(rows) - (1 if name.endswith('drawn twice') else 0), tl))
    if len(pats) > 128:
        raise ValueError('the atlas needs %d patterns (128 4-bit patterns fit)' % len(pats))
    pat = bytearray(16384)
    for p, tile in enumerate(pats):
        for j in range(16):
            for i in range(0, 16, 2):
                pat[128 * p + 8 * j + i // 2] = tile[j][i] << 4 | tile[j][i + 1]
    return {'bases': bases, 'imgs': imgs, 'keys': keys, 'double': dbl, 'mirror': mirror, 'recs': recs,
            'patterns': bytes(pat), 'npat': len(pats), 'pats': pats}


HMUL = 23                       # hash multiplier: at most 2 extra probes over the atlas's 742 addresses


def hslot(de):
    """The hash table's home slot for a graphic address (the asm's MUL D,E: (hi * HMUL + lo) & 0x7FF)."""
    return ((de >> 8) * HMUL + (de & 255)) & 0x7FF


def hash_page(at, mirrored=False):
    """8K: 2048 slots of (lo, hi, image id, x offset + 32), linear probing; empty slots are (0, 0). mirrored: the
    keepers' graphic addresses name their mirrored images."""
    pg = bytearray(8192)
    worst = 0
    for de, (bi, xo) in sorted(at['keys'].items()):
        if mirrored and bi in at['mirror']:
            bi = at['mirror'][bi]
        h, n = hslot(de), 0
        while pg[4 * h] or pg[4 * h + 1]:
            h, n = (h + 1) & 0x7FF, n + 1
        worst = max(worst, n)
        pg[4 * h:4 * h + 4] = bytes((de & 255, de >> 8, bi + 1, xo + 32))
        if not 0 <= xo + 32 <= 255:
            raise ValueError('x offset %d out of range' % xo)
    at['probe'] = worst
    return bytes(pg)


def state_page(code, at, kf0=0xFF):
    """The state page (8K): the commit code at 0, variables, the record addresses, the persistent depth order,
    image records (per tile dx, dy + 33 - rows, X mirror, attribute 3, attribute 4)."""
    pg = bytearray(8192)
    pg[0:len(code)] = code
    pg[P_VCOL:P_VCOL + 2] = b'\xFF\xFF'
    pg[P_KF0] = kf0
    for k in range(NOBJ):
        pg[P_RECADDR + 2 * k:P_RECADDR + 2 * k + 2] = (OBJ0 + OSIZE * k).to_bytes(2, 'little')
        pg[P_LIST + k] = k
    q = P_RECS
    for i, (rows, tl) in enumerate(at['recs']):
        img = i + 1
        pg[P_IMGPTR + 2 * img:P_IMGPTR + 2 * img + 2] = (0x6000 + q).to_bytes(2, 'little')
        pg[q] = len(tl)
        q += 1
        for dx, dy, pt, fl in tl:
            dyt = dy + 33 - rows
            if not 0 <= dyt <= 33 or not -16 <= dx <= 127:
                raise ValueError('tile row offset %d out of range' % dyt)
            pg[q:q + 5] = bytes((dx & 255, dyt, fl, 0xC0 | pt >> 1, 0x80 | (pt & 1) << 6))
            q += 5
    if q > P_RGB:
        raise ValueError('image records overrun the colour table (%04X)' % q)
    if 2 * len(at['recs']) + 2 > P_DOUBLE - P_IMGPTR:
        raise ValueError('too many images for the pointer table')
    for bi, di in at['double'].items():
        pg[P_DOUBLE + bi + 1] = di + 1
    pg[P_RGB:P_RGB + 16] = bytes(ULA_RGB)
    return bytes(pg)


# ---------------------------------------------------------------------------------------------
# Patches and builds
# ---------------------------------------------------------------------------------------------

def _rom_page(code):
    from .build import rom48
    rom = rom48()
    if any(b != 0xFF for b in rom[ROM_ORG:ROM_ORG + len(code) + 20]):
        raise ValueError('alt ROM hook range is not free ($FF) in the 48K ROM')
    if ROM_ORG <= 0x3A00:
        raise ValueError('the hooks would cover the IM 2 vector bytes 0x39FF-0x3A00')
    page = bytearray(rom[0x2000:0x4000])
    page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(code)] = code
    return bytes(page)


def _mem48(snap_path):
    from skoolkit.snapshot import Snapshot
    s = Snapshot.get(snap_path)
    return bytes(s.memory[0:65536])


class PlainPatch:
    """The plain .nex: no hooks; Sinclair's ROM as the whole alt ROM image (the game reads 0x0000 and its IM 2
    vector 0x39FF-0x3A00), the printer buffer put back after NEXLOAD, the tail at TAIL_ADDR."""
    name = "Match Day II plain conversion, Sinclair's ROM as the alt ROM"
    stub_extra = b''
    setup_call = None
    hook_page_data = b''
    uses_printer_buffer = True
    keep_printer_buffer = True
    tail_addr = TAIL_ADDR
    sites = []

    def __init__(self):
        self.regblock = ROM_ORG
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        self.page = _rom_page(b'')
        self.extra_banks = {12: self.page + bytes(8192)}

    def apply(self, snap):
        pass


class SpritePatch:
    name = 'Match Day II: every figure -> hardware sprites (draw pass into a trash page, commit from the records)'
    uses_printer_buffer = True
    keep_printer_buffer = True          # the game's data at 0x5B00-0x5C01 (NEXLOAD overwrites the printer buffer)
    tail_addr = TAIL_ADDR

    def __init__(self, mem, prof=None, rom_code=None):
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.stub = {self.syms['hlib_pace_waitk']}      # the pace wait: JNext measures it (games/match_day_2.md)
        self.rom_code = rom_code or bytes.fromhex(h['rom'])
        self.page_code = bytes.fromhex(h['page'])
        self.stub_extra = bytes.fromhex(h['setup'])
        self.setup_call = 0xD000
        self.at = atlas(mem)
        self.src = bytes(mem)
        self.kf0 = mem[KFLAG]
        self.hook_page_data = state_page(self.page_code, self.at, self.kf0)
        self.hash = hash_page(self.at)
        self.hash_m = hash_page(self.at, True)
        # the trash page: the draw pass reads the keepers' graphics at 0x5F24-0x5FFF through slot 2, so it holds the
        # game's 0x5B00-0x5FFF (never written in play: the verifier checks) under a blank screen
        self.trash = bytes(0x1B00) + bytes(mem[0x5B00:0x6000])
        self.regblock = ROM_ORG + len(self.rom_code)
        if self.regblock + 20 > 0x3D00:
            raise ValueError('ROM hooks too long')
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        self.page = _rom_page(self.rom_code)
        self.sites = []
        for a, (orig, op, sym, kind) in SITES.items():
            self.sites.append((a, bytes.fromhex(orig), bytes((op,)) + self.syms[sym].to_bytes(2, 'little')))
        self.extra_banks = {}
        self._banks()

    def _banks(self):
        self.extra_banks = {12: self.page + bytes(8192), 13: self.trash + self.hash, 14: self.at['patterns'],
                            15: self.hash_m + bytes(8192)}

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Match Day II patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        for a, old, new in self.sites:
            cur = bytes(ram[a - 0x4000:a - 0x4000 + len(old)])
            if cur != old:
                raise ValueError('unexpected code at %04X (%s, expected %s)' % (a, cur.hex(), old.hex()))
        for a, old, new in self.sites:
            ram[a - 0x4000:a - 0x4000 + len(new)] = new
        snap.banks[5] = bytes(ram[0:16384])
        snap.banks[2] = bytes(ram[16384:32768])
        snap.banks[0] = bytes(ram[32768:49152])
        self._banks()


def atlas_source(z80):
    """The atlas source beside the record's snapshot (the recordings' start state)."""
    return os.path.join(os.path.dirname(os.path.abspath(z80)), ATLAS_SRC)


def build(z80, out, name, say=print, atlas_src=None):
    from . import z80tonex as zt
    from .nextboot import check
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    res = []
    sprite_patch = None
    for label, fn, patch in (('Plain', name + '.nex', PlainPatch()), ('Sprites', name + '_sprites.nex',
                                                                      SpritePatch(_mem48(atlas_src or atlas_source(z80))))):
        path = os.path.join(out, fn)
        conv = zt.convert(z80, path, None, True, quiet=True, patch=patch)
        tail = (conv[1], conv[1] + len(conv[2]))
        bad = check(path, z80, patch, tail)
        bad2 = check(path, z80, patch, tail, nexload=True)
        say('%-10s: %s  %s  boot %s, with NEXLOAD %s; tail 0x%04X-0x%04X' % (
            label, fn, md5(path), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200],
            'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200], tail[0], tail[1] - 1))
        res.append(not bad and not bad2)
        if label == 'Sprites':
            sprite_patch = patch
            say('Atlas     : %d images (%d drawn twice), %d graphic addresses (hash probes at most %d), %d of 128 '
                'patterns' % (len(patch.at['imgs']), len(patch.at['double']), len(patch.at['keys']),
                              patch.at['probe'], patch.at['npat']))
    return all(res), sprite_patch


# ---------------------------------------------------------------------------------------------
# Next-side state: NextRegs (speed, MMU slots 2 / 3, sprites, palette), ports, the trash and state pages, real time
# ---------------------------------------------------------------------------------------------

class NextState:
    def __init__(self, patch, fast=8.0):
        self.nr = {7: 0, 0x52: 10, 0x53: 11, 0x15: 0, 0x43: 0}
        self.hash = patch.hash
        self.hash_m = patch.hash_m
        self.attr = [[0, 0, 0, 0, 0] for _ in range(128)]
        self.pat = bytearray(patch.at['patterns'])          # setup's upload
        self.pal = [0] * 256                                 # sprite palette 0
        self.palidx = 0
        self.patp = 0
        self.aidx = self.abyte = 0
        self.sel = 0
        self.ports = []
        self.page = bytearray(patch.hook_page_data)
        self.trash = bytearray(patch.trash)
        self.fast = fast
        self.R = None
        self.real = 0.0
        self.t_last = 0
        self.pal_writes = 0

    def _mult(self):
        s = self.nr[7] & 3
        return self.fast if s == 3 else (1.0, 2.0, 4.0)[s]

    def start(self, regs):
        self.R, self.real, self.t_last = regs, 0.0, regs[25]

    def now(self):
        return self.real + (self.R[25] - self.t_last) / self._mult()

    def nextreg(self, reg, v):
        if reg == 7 and self.R is not None:
            self.real, self.t_last = self.now(), self.R[25]
        elif reg == 0x40:
            self.palidx = v
        elif reg == 0x41:
            self.pal[self.palidx] = v
            self.pal_writes += 1
            if not self.nr.get(0x43, 0) & 0x80:
                self.palidx = (self.palidx + 1) & 255
        elif reg == 0x34:
            self.aidx = v & 127
        elif 0x35 <= reg <= 0x39:
            self.attr[self.aidx][reg - 0x35] = v
            if reg == 0x38 and not v & 0x40:
                self.attr[self.aidx][4] = 0
        self.nr[reg] = v

    def read_port(self, regs, port):
        if port == 0x253B:
            if self.sel == 7:
                s = self.nr[7] & 3
                return s << 4 | s
            if self.sel in (0x1E, 0x1F):        # the video line, from real time (48K: 224 T a line, 312 lines)
                line = int(self.now() / 224) % 312 if self.R is not None else 0
                return line >> 8 if self.sel == 0x1E else line & 255
            return self.nr.get(self.sel, 0)
        return 0xFF

    def write_port(self, regs, port, v, *x):
        if port == 0x243B:
            self.sel = v
        elif port == 0x253B:
            self.nextreg(self.sel, v)
        elif port == 0x303B:
            self.patp = (v & 63) << 8 | (128 if v & 128 else 0)
            self.aidx, self.abyte = v & 127, 0
        elif port & 255 == 0x5B:
            self.pat[self.patp] = v
            self.patp = (self.patp + 1) & 0x3FFF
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
            self.ports.append((port, v))

    def visible(self, i):
        return bool(self.attr[i][3] & 0x80)

    def sprite_pixels(self, i, clip=True):
        """-> {(x, y): pixel value 1-15} of sprite i in ULA coordinates, inside the 256 x 192 window (clip)."""
        a0, a1, a2, a3, a4 = self.attr[i]
        out = {}
        if not a3 & 0x80:
            return out
        x = a0 + (a2 & 1) * 256 - 32
        y = a1 + (a4 & 1) * 256 - 32
        p = (a3 & 63) * 2 + (1 if a4 & 0x40 else 0)
        base = 128 * p
        mx = a2 & 0x08
        for j in range(16):
            for k in range(16):
                b = self.pat[base + j * 8 + k // 2]
                v = (b >> 4) if not k & 1 else b & 15
                if v:
                    px = x + (15 - k if mx else k)
                    if not clip or 0 <= px < 256 and 0 <= y + j < 192:
                        out[(px, y + j)] = v
        return out


# ---------------------------------------------------------------------------------------------
# One event: original and patched code from the same state to the common resume point
# ---------------------------------------------------------------------------------------------

class _Ov:
    """64K view of a captured memory; writes stay in ov (ROM writes dropped)."""

    def __init__(self, get, zero=()):
        self.get, self.zero, self.ov = get, zero, {}

    def __getitem__(self, a):
        v = self.ov.get(a)
        if v is not None:
            return v
        for lo, hi in self.zero:
            if lo <= a < hi:
                return 0
        return self.get(a)

    def __setitem__(self, a, v):
        if a >= 0x4000:
            self.ov[a] = v

    def __len__(self):
        return 65536


class _OvP(_Ov):
    """The patched machine: alt ROM image 1, the trash page at slot 2 while NR 0x52 = TRASH, the state page at slot 3
    while NR 0x53 = STATE, site bytes patched."""

    def __init__(self, get, alt, psite, ns):
        _Ov.__init__(self, get)
        self.alt, self.psite, self.ns, self.romw, self.ulaw = alt, psite, ns, 0, 0
        self.trashw = set()

    def __getitem__(self, a):
        if a < 0x4000:
            return self.alt[a]
        if a < 0x6000 and self.ns.nr[0x52] == TRASH:
            return self.ns.trash[a - 0x4000]
        if a < 0x6000 and self.ns.nr[0x52] == HASH:
            return self.ns.hash[a - 0x4000]
        if a < 0x6000 and self.ns.nr[0x52] == HASH_M:
            return self.ns.hash_m[a - 0x4000]
        if 0x6000 <= a < 0x8000 and self.ns.nr[0x53] == STATE:
            return self.ns.page[a - 0x6000]
        v = self.psite.get(a)
        if v is not None:
            return v
        return _Ov.__getitem__(self, a)

    def __setitem__(self, a, v):
        if a < 0x4000:
            self.romw += 1
        elif a < 0x6000 and self.ns.nr[0x52] == TRASH:
            self.ns.trash[a - 0x4000] = v
            self.trashw.add(a)
        elif a < 0x6000 and self.ns.nr[0x52] in (HASH, HASH_M):
            self.romw += 1                      # the hash tables are read only
        elif 0x6000 <= a < 0x8000 and self.ns.nr[0x53] == STATE:
            self.ns.page[a - 0x6000] = v
        else:
            if a < 0x5B00:
                self.ulaw += 1
            self.ov[a] = v


class _Ports:
    def __init__(self, ports):
        self.ports = ports

    def read_port(self, regs, port):
        return 0xFF

    def write_port(self, regs, port, v, *x):
        self.ports.append((port, v))


def _run(sim, stop, limit=3000000, stub=()):
    """Run to stop(R). stub: addresses run as a RET (the pace wait: real time, measured in JNext, not here)."""
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while not stop(R):
        if R[24] in stub:
            R[24] = mem[R[12]] | mem[(R[12] + 1) & 0xFFFF] << 8
            R[12] = (R[12] + 2) & 0xFFFF
            continue
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return False
    return True


def _alt(patch):
    from .nextboot import alt_image
    return alt_image(patch)


def _rw():
    from .dizzy6 import _rw_simulator
    return _rw_simulator()


def _stop(pc, get, R):
    """Where the original and the patched code meet again: the instruction after the site's CALL or routine."""
    sp0 = R[12]
    if pc == 0xA7A8:                    # PUSH AF / CALL 0xA7F5: on at 0xA7AC with AF pushed
        return lambda r: r[24] == 0xA7AC and r[12] == (sp0 - 2) & 0xFFFF
    if pc == 0xA72A:
        return lambda r: r[24] == 0xA72D and r[12] == sp0
    return lambda r: r[24] == RESUME[pc]


def event(patch, pc, get, R, ns, alt, psite, skip_a=False):
    """-> (failures, original overlay, patched overlay, trash before, original T, patched real T in 3.5 MHz T)."""
    from .simpool import machine
    from .z80n import install
    Sim = _rw()
    stop = _stop(pc, get, R)
    fl = []
    ports = []
    o = _Ov(get)
    so = machine(Sim, o, list(R), 'o')
    so.set_tracer(_Ports(ports))
    if not _run(so, stop):
        return ['original did not reach the resume point'], o, None, None, 0, 0
    trash0 = bytes(ns.trash)
    p = _OvP(get, alt, psite, ns)
    sp = machine(Sim, p, list(R), 'p')
    install(sp, ns.nextreg)
    sp.set_tracer(ns)
    ns.start(sp.registers)
    speed = ns.nr[7]
    n0 = len(ns.ports)
    try:
        reached = _run(sp, stop, stub=patch.stub)
    except Exception as x:                     # a broken hook running away (a negative control)
        return ['hook crashed: %s' % str(x)[:80]], o, p, trash0, 0, 0
    if not reached:
        return ['hook did not reach the resume point'], o, p, trash0, 0, 0
    for i in CMP:
        if i == 0 and skip_a:
            continue
        if so.registers[i] != sp.registers[i]:
            fl.append('register %d: original %02X, patched %02X' % (i, so.registers[i], sp.registers[i]))
    if p.romw:
        fl.append('hook wrote the ROM')
    if ns.nr[7] != speed:
        fl.append('speed not restored: entered at %d, left at %d' % (speed, ns.nr[7]))
    if ns.nr[0x52] != 10 or ns.nr[0x53] != 11:
        fl.append('MMU slot 2 / 3 left on page %d / %d' % (ns.nr[0x52], ns.nr[0x53]))
    if ports != ns.ports[n0:]:
        fl.append('port writes differ %s %s' % (ports[:3], ns.ports[n0:][:3]))
    del ns.ports[n0:]
    top = sp.registers[12]
    for a in set(o.ov) | set(p.ov):
        if top - 64 <= a < top:                 # dead stack below the live SP (the hooks' own pushes)
            continue
        if 0x4000 <= a < 0x5B00 and pc == 0xA72A:
            continue                            # the screen: checked by the caller (figure writes went to the trash)
        vo, vp = o[a], p[a]
        if vo != vp:
            fl.append('memory %04X: original %02X, patched %02X' % (a, vo, vp))
            break
    return fl, o, p, trash0, so.registers[25] - R[25], ns.now()


# ---------------------------------------------------------------------------------------------
# What the sprites must show: the original plotter per drawn object on a blank screen, the commit's model
# ---------------------------------------------------------------------------------------------

_TRUTH = {}


def truth(get, ix):
    """The pixels the ORIGINAL draw routine 0xB3F3 puts on a blank screen for the record at ix (its DE, HL, B, C,
    IX+2 bit 4) -> frozenset {(x, y)}."""
    rec = bytes(get(ix + i) for i in range(OSIZE))
    de = rec[21] | rec[22] << 8
    key = (rec[21], rec[22], rec[23], rec[24], rec[25], rec[26], rec[2] & 0x10,
           bytes(get((de + i) & 0xFFFF) for i in range(rec[25] * rec[26])))   # the graphics too (keepers turn)
    if key in _TRUTH:
        return _TRUTH[key]
    from .simpool import machine
    o = _Ov(get, ((0x4000, 0x5800),))
    o[ix] = rec[0] & 0x7F           # no cell paint: its attribute bytes are not the figure (team 2 in the top two cell
                                    # rows paints into the bottom pixel rows 0x57C0-0x57FF: an original glitch, not shown)
    sp = 0x5BF0
    o[sp], o[sp + 1] = 0x00, 0x5C
    R = [0] * 30
    R[2], R[3] = rec[25], rec[26]
    R[4], R[5] = rec[22], rec[21]
    R[6], R[7] = rec[24], rec[23]
    R[8], R[9] = ix >> 8, ix & 255
    R[12], R[24] = sp, 0xB3F3
    s = machine(_rw(), o, R, 'c')
    s.set_tracer(_Ports([]))
    if not _run(s, lambda r: r[24] == 0x5C00, 200000):
        raise ValueError('0xB3F3 did not return for the record at %04X' % ix)
    out = set()
    for a, v in o.ov.items():
        if 0x4000 <= a < 0x5800 and v:
            x, y = (a & 31) * 8, ((a >> 5) & 0xC0) | ((a >> 8) & 7) | ((a >> 2) & 0x38)
            for k in range(8):
                if v & (0x80 >> k):
                    out.add((x + k, y))
    if len(_TRUTH) > 20000:
        _TRUTH.clear()
    _TRUTH[key] = frozenset(out)
    return _TRUTH[key]


def ybottom(lo, hi):
    return ((hi & 0x18) << 3) | ((lo & 0xE0) >> 2) | (hi & 7)


def expected(patch, get, order, owners=None):
    """The commit's sprites in order, from the records (the hook's rules) and the last commit's depth order (a
    stable insertion sort of it) -> ([attribute lists], misses, the new order); owners (a list) gets per sprite
    (object, every tile of its image shown)."""
    at = patch.at
    yb, key = [None] * NOBJ, [0xFE] * NOBJ
    for k in range(NOBJ):
        a = OBJ0 + OSIZE * k
        if get(a + 1) & 1:
            yb[k] = ybottom(get(a + 23), get(a + 24))
            key[k] = 0 if k == 0 else 255 if k < 5 else (yb[0] if k == 5 and yb[0] is not None else yb[k])
    order = sorted(order, key=lambda k: key[k])         # stable, from the persistent order
    out, miss = [], 0
    for k in order:
        if key[k] == 0xFE:
            continue
        a = OBJ0 + OSIZE * k
        pal = 0x20 if k < 6 else (0x10 if get(a) & 0x80 else 0)
        de = get(a + 21) | get(a + 22) << 8
        hit = at['keys'].get(de)
        if hit is None:
            miss += 1
            continue
        img = hit[0]
        if get(KFLAG) != patch.kf0 and img in at['mirror']:
            img = at['mirror'][img]
        if get(a + 2) & 0x10 and img in at['double']:
            img = at['double'][img]
        rows, tl = at['recs'][img]
        xb = 8 * (get(a + 23) & 31) + hit[1] + 32
        n0 = len(out)
        for dx, dy, p, fl in tl:
            X, Y = xb + dx, yb[k] + dy + 33 - rows
            if X < 0 or X >= 288 or Y >= 224:
                continue
            out.append([X & 255, Y, pal | fl | X >> 8, 0xC0 | p >> 1, 0x80 | (p & 1) << 6])
        if owners is not None:
            owners += [(k, len(out) - n0 == len(tl))] * (len(out) - n0)
    return out, miss, order


def solid_pixels(ink):
    """The verifier's model of a solid player (independent of solid_mask's bit rows): the pixels not in ink with ink
    left and right in their row and above and below in their column."""
    rx, cy = {}, {}
    for x, y in ink:
        lo, hi = rx.get(y, (x, x))
        rx[y] = (min(lo, x), max(hi, x))
        lo, hi = cy.get(x, (y, y))
        cy[x] = (min(lo, y), max(hi, y))
    return {(x, y) for y, (x0, x1) in rx.items() for x in range(x0 + 1, x1)
            if (x, y) not in ink and x in cy and cy[x][0] < y < cy[x][1]}


def palette_expected(get):
    c1, c2 = get(COL1), get(COL2)
    br = 8 if c1 & 0x40 else 0
    paper = ULA_RGB[((c1 >> 3) & 7) | br]
    return {0x01: ULA_RGB[(c1 & 7) | br], 0x02: paper, 0x11: ULA_RGB[(c2 & 7) | br], 0x12: paper,
            0x21: ULA_RGB[(c1 & 7) | br], 0x22: paper}


def commit_check(patch, ns, get, lastn, order):
    """After a commit (get = the game memory after the pass): the sprites against the original plotter's pixels per
    palette block, the commit's model (order, positions, patterns, palette offsets, mirror), hidden sprites past
    them, the palette, the sprite layer on, each whole player's paper against solid_pixels. -> (failures, sprites, pixels
    compared, players' paper compared)."""
    fl = []
    own = []
    exp, miss, order[:] = expected(patch, get, order, own)
    if miss:
        fl.append('graphic address not in the atlas')
    n = len(exp)
    for i in range(n):
        if ns.attr[i] != exp[i]:
            fl.append('sprite %d: %s, model %s' % (i, ns.attr[i], exp[i]))
            break
    for i in range(n, 128):
        if ns.visible(i):
            fl.append('sprite %d shown past the commit\'s %d' % (i, n))
            break
    if ns.nr.get(0x15) != 1:
        fl.append('sprite layer not on after a commit')
    for idx, v in palette_expected(get).items():
        if ns.pal[idx] != v:
            fl.append('palette %02X: %02X, expected %02X' % (idx, ns.pal[idx], v))
            break
    ink = collections.defaultdict(set)
    for i in range(n):
        blk = ns.attr[i][2] >> 4
        for xy, v in ns.sprite_pixels(i).items():
            if v == 1:
                ink[blk].add(xy)
    want = collections.defaultdict(set)
    for k in range(NOBJ):
        a = OBJ0 + OSIZE * k
        if get(a + 1) & 1:
            blk = 2 if k < 6 else (1 if get(a) & 0x80 else 0)
            want[blk] |= truth(get, a)
    npx = 0
    for blk in (0, 1, 2):
        if ink[blk] != want[blk]:
            fl.append('block %d: sprite ink differs from the original plotter (%d extra, %d missing)' % (
                blk, len(ink[blk] - want[blk]), len(want[blk] - ink[blk])))
        npx += len(want[blk])
    # solid players: per object whose tiles are all on the sprite area, its paper (pixel 2) = solid_pixels(its ink),
    # unclipped (its ink in the window is the original plotter's, above); the ball, shadow and markers have none
    objs, nsol = collections.defaultdict(list), 0
    for i, (k, whole) in enumerate(own[:n]):
        objs[k].append((i, whole))
    for k, sp in sorted(objs.items()):
        if not sp[0][1]:
            continue
        ik, pk = set(), set()
        for i, _ in sp:
            for xy, v in ns.sprite_pixels(i, clip=False).items():
                (ik if v == 1 else pk).add(xy)
        wk = solid_pixels(ik) if k >= 6 else set()
        nsol += k >= 6
        if pk != wk:
            fl.append('object %d: paper differs from the solid model (%d extra, %d missing)' % (
                k, len(pk - wk), len(wk - pk)))
            break
    return fl, n, npx, nsol


def layer_of(get):
    """XOR of the drawn objects' images (what the original screen holds over the scenery) -> {address: byte}."""
    out = collections.Counter()
    for k in range(NOBJ):
        a = OBJ0 + OSIZE * k
        if get(a + 1) & 1:
            for x, y in truth(get, a):
                ad = 0x4000 | ((y & 0xC0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2) | (x >> 3)
                out[ad] ^= 0x80 >> (x & 7)
    return {a: v for a, v in out.items() if v}


def verify(patch, rzx_path, stop=None, progress=None, collect=0, speed=0, fast=8.0):
    """Replay the RZX (the original, C simulator); at every site an event (original vs patched from the same state).
    Draw passes: every register (A excepted: dead at 0xA72D, 0xAB8A loads it) with R, all memory, the original's
    screen writes = the trash page's (pixels by XOR delta, attributes ink only), the ULA untouched; then the commit
    against the original plotter and the figure layer (the original's screen deltas since the last clear) = XOR of
    the drawn objects. Hides: all registers and memory, the sprite layer off. -> (Counter, examples[, states])."""
    from . import rzx
    c = collections.Counter()
    ex = collections.defaultdict(list)
    alt = _alt(patch)
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    states = collections.defaultdict(list)
    st = {'frame': 0, 'layer': {}, 'ns': NextState(patch, fast), 'order': list(range(NOBJ))}
    st['ns'].nr[7] = speed

    def fail(k, info=()):
        c[k + '!'] += 1
        if len(ex[k]) < 5:
            ex[k].append((st['frame'],) + tuple(info))

    def on_pc(pc, sim):
        R = list(sim.registers)
        mem = sim.memory
        get = mem.__getitem__
        ns = st['ns']
        for a, old, new in patch.sites:
            if bytes(mem[a:a + len(old)]) != old:
                fail('game changed a patch site', (a,))
        after, st['after'] = st.get('after'), pc
        if pc in INTERIORS:
            if not (pc == 0xA7A9 and after == 0xA7A8):
                fail('jump into a patched instruction', (pc,))
            return
        if pc == 0xA72A and not R[1] & 1:
            c['no draw requested'] += 1
            return
        kind = SITES[pc][3]
        c[kind] += 1
        if collect and len(states[kind]) < collect and c[kind] % 97 == 1:
            states[kind].append((R, bytes(mem[0:65536])))
        lastn = ns.page[P_LASTN]
        fl, o, p, trash0, t_o, t_p = event(patch, pc, get, R, ns, alt, psite, skip_a=(pc == 0xA72A))
        for k in fl:
            fail('%s: %s' % (kind, k))
        c['T original, %s' % kind] += t_o
        c['T patched (real, 3.5 MHz T at x%.1f), %s' % (ns.fast, kind)] += int(t_p)
        if p is None:
            return
        if pc == 0xA72A:
            if p.ulaw:
                fail('draw: the pass wrote the ULA screen', (p.ulaw,))
            lay = st['layer']
            for a in range(0x4000, 0x5B00):
                vo = o.ov.get(a)
                if vo is None:
                    continue
                old = get(a)
                if a < 0x5800:
                    d = vo ^ old
                    if d:
                        nv = lay.get(a, 0) ^ d
                        if nv:
                            lay[a] = nv
                        else:
                            lay.pop(a, None)
                elif (vo ^ old) & 0xF8:
                    fail('draw: the original changed more than the ink of an attribute', (a,))
            if any(a < 0x4000 or a >= 0x5B00 for a in p.trashw):
                fail('draw: the pass wrote the trash page outside its screen')
            pg = lambda a: o[a]
            cf, n, npx, nsol = commit_check(patch, ns, pg, lastn, st['order'])
            if list(ns.page[P_LIST:P_LIST + NOBJ]) != st['order']:
                fail('commit: depth order differs from the model')
            for k in cf:
                fail('commit: %s' % k)
            c['sprites shown'] += n
            c['sprite pixels compared'] += npx
            c['solid players compared'] += nsol
            if ns.page[P_MISS]:
                fail('commit: V_MISS counted a graphic address not in the atlas')
                ns.page[P_MISS] = 0
            if lay != layer_of(pg):
                fail('figure layer (the original\'s screen deltas) differs from the drawn objects\' images',
                     (len(set(lay) ^ set(layer_of(pg))),))
        else:
            if ns.nr.get(0x15) != 0:
                fail('%s: sprite layer left on' % kind)
            if pc == 0xA762:
                st['layer'] = {}

    def on_frame_end(sim):
        st['frame'] += 1
        if progress and st['frame'] % 5000 == 0:
            progress(st['frame'], c)

    pcs = set(SITES) | set(INTERIORS)
    frames, err = rzx.trace(rzx_path, pcs, on_pc, stop=stop, on_frame_end=on_frame_end)
    if err:
        fail('replay desynchronised', (err[:80],))
    c['frames'] = frames
    if collect:
        return c, dict(ex), dict(states)
    return c, dict(ex)


# ---------------------------------------------------------------------------------------------
# Unit cases (images, positions, facings the recordings do not reach) and the negative controls
# ---------------------------------------------------------------------------------------------

def _addr(x8col, y):
    """Screen address of column c (0-31), pixel row y."""
    return 0x4000 | ((y & 0xC0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2) | x8col


def _commit_case(patch, R, mem, alt, psite, recs, kflag, speed=0, lastn=0, order=None):
    """Run h_commit (as the pass returns to it) from a captured state at 0xA72D with synthetic records
    {object: bytes(27)} (the rest not drawn) -> failures (the commit check against the original plotter)."""
    m = bytearray(mem)
    for k in range(NOBJ):
        a = OBJ0 + OSIZE * k
        if k in recs:
            m[a:a + OSIZE] = recs[k]
        else:
            m[a + 1] &= 0xFE
    m[KFLAG] = kflag
    ns = NextState(patch)
    ns.nr[7] = 3                            # as h_draw leaves it: the pass ran at 28 MHz, the caller's speed latched
    ns.page[P_SPD] = speed
    ns.page[P_LASTN] = lastn
    if order is not None:
        ns.page[P_LIST:P_LIST + NOBJ] = bytes(order)
    for i in range(lastn):
        ns.attr[i] = [40, 40, 0, 0xC0, 0x80]
    R2 = list(R)
    R2[24] = patch.syms['h_commit']           # as the pass's RET lands there: SP as at 0xA72D
    from .simpool import machine
    from .z80n import install
    p = _OvP(m.__getitem__, alt, psite, ns)
    sp = machine(_rw(), p, R2, 'p')
    install(sp, ns.nextreg)
    sp.set_tracer(ns)
    ns.start(sp.registers)
    if not _run(sp, lambda r: r[24] == 0xA72D, 400000, stub=patch.stub):
        return ['commit did not return']
    fl = []
    if ns.nr[7] != speed:
        fl.append('speed not restored')
    if ns.nr[0x52] != 10 or ns.nr[0x53] != 11:
        fl.append('MMU left changed')
    g = m.__getitem__
    cf, n, npx, nsol = commit_check(patch, ns, g, lastn, list(order if order is not None else range(NOBJ)))
    if ns.page[P_MISS]:
        fl.append('V_MISS counted a miss')
    return fl + cf


def unit_tests(patch, states, quick=False):
    """Every graphic address in the atlas (each image, shift and left-clipped column) at a free position, at the
    left and right edges and near the top and bottom rows, both keeper facings, drawn twice for the markers; all 20
    objects at once with the widest images; fewer objects after more (the hidden tail); every colour scheme; the two
    hides from recorded states with every sprite shown at four speeds (hooklib.hide_cases); the every-site clock
    matrix (hooklib.every_site)."""
    import random
    from . import hooklib
    c = collections.Counter()
    alt = _alt(patch)
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    after = states.get('after', [])
    if not after:
        c['no state after a pass: unit cases not run FAIL!'] += 1
        return c
    R, mem = after[0]
    at = patch.at
    rnd = random.Random(3)
    allkeys = keys = sorted(at['keys'].items())
    if quick:
        keys = keys[::7]

    def rec(k, de, w, rows, col, y, team=0, ix2=0):
        r = bytearray(OSIZE)
        r[0] = 0x80 if team else 0
        r[1] = 1
        r[2] = ix2
        r[21], r[22] = de & 255, de >> 8
        a = _addr(col, y)
        r[23], r[24] = a & 255, a >> 8
        r[25], r[26] = w, rows
        return bytes(r)

    m0 = bytearray(mem)                     # the keepers' graphics as the atlas source has them (the captured state's
    m0[0x5B00:0x7180] = patch.src[0x5B00:0x7180]    # may face the other way, or be inside 0xAA3A's swap)
    m0[KFLAG] = patch.kf0
    mem = bytes(m0)
    memm = mirror_keepers(mem)

    def case(label, recs, kflag, **kw):
        bad = _commit_case(patch, R, mem if kflag == patch.kf0 else memm, alt, psite, recs, kflag, **kw)
        c[label + (' FAIL!' if bad else ' ok')] += 1
        if bad and c['  example'] < 4:
            c['  example'] += 1
            c['  %s %s: %s' % (label, ' '.join('%d:%s' % (k, r.hex()) for k, r in recs.items())[:120] if len(recs) < 3
                                else '', bad[:2])] += 1
    # width of each drawn image from the selector's own output
    width = {}
    for t in TYPES:
        for phase in (range(4) if t < 4 else (0,)):
            for v9 in (range(0, 8, 2) if t == 255 else (0,)):
                for sh in (0, 2, 4, 6):
                    de, w, rows = _select(mem, t, sh, phase, v9)
                    for k in range(w):
                        width[(de + k * rows) & 0xFFFF] = (w - k, rows, t)
    for de, (bi, xo) in keys:
        w, rows, t = width[de]
        slot = 6 + rnd.randrange(14) if 4 <= t < 254 else (0 if t < 3 else 5 if t == 3 else 3)
        clipped = xo < 0 or (xo & 7) != xo
        for kf in (patch.kf0, patch.kf0 ^ 0xFF):
            if kf != patch.kf0 and bi not in at['mirror']:
                continue
            y = rnd.randrange(rows + 2, 186)
            if clipped:                         # a left-clipped address: drawn from column 0
                case('image at the left edge', {slot: rec(slot, de, w, rows, 0, y, rnd.randrange(2))}, kf)
            else:
                case('image', {slot: rec(slot, de, w, rows, rnd.randrange(1, 32 - w), y, rnd.randrange(2))}, kf)
                if not quick:
                    case('image at the right edge', {slot: rec(slot, de, 1, rows, 31, y)}, kf)
                    case('image at the top' + (' facing' if kf != patch.kf0 else ''), {slot: rec(slot, de, w, rows, 10, min(191, rows // 2))}, kf)
                    case('image at the bottom row' + (' facing' if kf != patch.kf0 else ''), {slot: rec(slot, de, w, rows, 12, 191)}, kf)
            if t in MARKER:
                case('marker drawn twice', {4: rec(4, de, w, rows, 14 if not clipped else 0, y, 0, 0x10)}, kf)
    # everything at once, the widest keeper frames, then fewer after more
    wide = [de for de, (bi, xo) in allkeys if xo == 0 and width[de][2] in (137, 138)]
    pl = [de for de, (bi, xo) in allkeys if xo == 0 and 4 <= width[de][2] < 128]
    allr = {}
    for k in range(NOBJ):
        de = wide[k % len(wide)] if k >= 6 else pl[k]
        if k < 6:
            de = [d for d, (bi, xo) in allkeys if xo == 0 and width[d][2] == {0: 0, 1: 254, 2: 254, 3: 255, 4: 255, 5: 3}[k]][0]
        w, rows, t = width[de]
        allr[k] = rec(k, de, w, rows, (k * 3) % (32 - w), 30 + 8 * k, k & 1, 0x10 if k == 4 else 0)
    case('all 20 objects', allr, patch.kf0)
    case('one object after 40 sprites', {6: allr[6]}, patch.kf0, lastn=40)
    case('reversed depth order kept', allr, patch.kf0, order=list(range(NOBJ))[::-1])
    # every colour scheme: the pitch attribute and team 2's ink from the game's table
    for sch in range(2, 8):
        m = bytearray(mem)
        e = 0xA76D + 4 * sch
        m[COL1], m[COL2] = m[e], m[e + 3]
        bad = _commit_case(patch, R, m, alt, psite, {6: allr[6], 7: allr[7]}, patch.kf0)
        c['colour scheme' + (' FAIL!' if bad else ' ok')] += 1
    for speed in range(4):
        bad = _commit_case(patch, R, mem, alt, psite, {6: allr[6]}, patch.kf0, speed=speed)
        c['commit at four speeds' + (' FAIL!' if bad else ' ok')] += 1
    hstates = [st for k in ('clear', 'colours') for st in states.get(k, [])[:2]]

    def run_hide(pc, st, speed):
        R0, m0 = st
        ns = NextState(patch)
        ns.nr[7] = speed
        ns.nr[0x15] = 1
        for k in range(8):
            ns.attr[k] = [40, 40, 0, 0xC0, 0x80]
        R2 = list(R0)
        R2[24] = pc
        fl, o, p, t0, _, _ = event(patch, pc, bytes(m0).__getitem__, R2, ns, alt, psite)
        return fl, ([0] if ns.nr.get(0x15) else [])
    c.update(hooklib.hide_cases(hstates, HIDES, run_hide, speeds=4, per_site=2 if quick else 4))

    def run_site(site, clock):
        kind = SITES[site][3]
        R0, m0 = (states.get(kind) or hstates)[0]
        R2 = list(R0)
        R2[24] = site
        if site == 0xA72A:
            R2[1] |= 1
        ns = NextState(patch)
        ns.nr[7] = clock
        fl, o, p, t0, _, _ = event(patch, site, bytes(m0).__getitem__, R2, ns, alt, psite, skip_a=(site == 0xA72A))
        return ns.nr[7], (tuple(fl), tuple(map(tuple, ns.attr[:40])), ns.nr.get(0x15))
    m, rows = hooklib.every_site(sorted(SITES), run_site)
    c.update({'every-site ' + k: v for k, v in m.items()})
    return c


def _broken(patch, sym, new, at=0):
    import copy
    q = copy.copy(patch)
    a = patch.syms[sym]
    if a < 0x4000:
        code = bytearray(patch.rom_code)
        code[a - ROM_ORG + at:a - ROM_ORG + at + len(new)] = new
        q.rom_code = bytes(code)
        q.page = _rom_page(q.rom_code)
    else:
        code = bytearray(patch.page_code)
        code[a - 0x6000 + at:a - 0x6000 + at + len(new)] = new
        q.page_code = bytes(code)
        q.hook_page_data = state_page(q.page_code, patch.at, patch.kf0)
    q.extra_banks = dict(patch.extra_banks)
    q._banks()
    return q


def negative_patches(patch):
    import copy
    rset = patch.rom_code.index(b'\x3E' + bytes((0x7F & -11,)) + b'\xCD', patch.syms['neg_commit'] - ROM_ORG)
    r_off = copy.copy(patch)
    code = bytearray(patch.rom_code)
    code[rset + 1] = (code[rset + 1] + 1) & 0x7F
    r_off.rom_code = bytes(code)
    r_off.page = _rom_page(r_off.rom_code)
    r_off.extra_banks = dict(patch.extra_banks)
    r_off._banks()
    one_way = copy.copy(patch)
    one_way.hash_m = patch.hash
    one_way.extra_banks = dict(patch.extra_banks)
    one_way._banks()
    no_double = copy.copy(patch)
    pg = bytearray(patch.hook_page_data)
    pg[P_DOUBLE:P_DOUBLE + 256] = bytes(256)
    no_double.hook_page_data = bytes(pg)
    no_site = copy.copy(patch)
    no_site.sites = [s for s in patch.sites if s[0] != 0xA762]
    see_through = copy.copy(patch)          # the players' paper transparent (pixel 2 -> 0)
    see_through.at = dict(patch.at, patterns=bytes((0 if b >> 4 == 2 else b & 0xF0) | (0 if b & 15 == 2 else b & 15)
                                                   for b in patch.at['patterns']))
    see_through._banks()
    from .matchday import enclosed_mask
    old = atlas(patch.src, enclosed_mask)   # 1.0's fill: only the paper a player encloses
    if old['recs'] != patch.at['recs']:
        raise ValueError('the 1.0 fill numbers the patterns differently: no like-for-like control')
    enclosed = copy.copy(patch)
    enclosed.at = dict(patch.at, patterns=old['patterns'])
    enclosed._banks()
    return [('the pass not on the trash page', _broken(patch, 'neg_trash', b'\0\0\0\0')),
            ('no commit', _broken(patch, 'neg_commit', b'\0\0\0')),
            ('screen clear leaves the sprites', _broken(patch, 'neg_cls', b'\0\0\0\0')),
            ('colour fill leaves the sprites', _broken(patch, 'neg_col', b'\0\0\0\0')),
            ('sprite layer never on', _broken(patch, 'neg_show', b'\0\0\0\0')),
            ('R one off after the pass', r_off),
            ('keepers always face one way', one_way),
            ('markers never drawn twice', no_double),
            ('screen clear site not applied', no_site),
            ('players see-through (no paper)', see_through),
            ('the 1.0 fill (enclosed paper only)', enclosed)]


# ---------------------------------------------------------------------------------------------
# The whole run
# ---------------------------------------------------------------------------------------------

BOOT_RZX = RECORD + '_boot.rzx'         # the recording made from the record's snapshot (the loader state)


def _collect_after(patch, rzx_path, n=3, stop=6000):
    """States at 0xA72D after a pass (the commit's entry point) from the replay."""
    from . import rzx
    out = []
    flag = [False]

    def on(pc, sim):
        if pc == 0xA72A:
            flag[0] = bool(sim.registers[1] & 1)
        elif pc == 0xA72D and flag[0] and len(out) < n:
            flag[0] = False
            out.append((list(sim.registers), bytes(sim.memory[0:65536])))
    rzx.trace(rzx_path, {0xA72A, 0xA72D}, on, stop=stop)
    return out


def auto(a, z80, name, out, say):
    from . import nextboot, runchecks
    say('Game      : %s' % name)
    say('Engine    : match_day_2 (the draw pass on a trash page; every figure from its record as sprites)')
    ok, patch = build(z80, out, name, say)
    quick = getattr(a, 'quick', None)
    if not a.rzx:                           # a rebuild (the record's rebuild recipe): the builds and boots only
        say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
        return ok
    states_all = collections.defaultdict(list)
    for r in list(a.rzx or []):
        c, ex, states = verify(patch, r, stop=quick, collect=4)
        for k, v in states.items():
            states_all[k] += v
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        say('Verify    : %s  %d frames, %d draw passes (%d sprites, %d pixels against the original plotter, %d '
            'players\' paper against the solid model), %d screen clears, %d colour fills -> %s' % (
                os.path.basename(r), c['frames'], c['draw'], c['sprites shown'], c['sprite pixels compared'],
                c['solid players compared'], c['clear'], c['colours'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        t_o = c['T original, draw']
        t_p = c['T patched (real, 3.5 MHz T at x%.1f), draw' % 8.0]
        if c['draw']:
            say('Hook time : the passes %d T in the original, %d T real in the build at 28 MHz (x8) before the pace '
                'wait, which is real time (JNext: games/match_day_2.md Play checks)' % (t_o, t_p))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:220]))
        ok = ok and not fails
    if not states_all.get('draw'):
        say('Verify    : no draw pass reached: nothing verified')
        ok = False
    rz = [r for r in (a.rzx or []) if os.path.basename(r) == BOOT_RZX] or list(a.rzx or [])[:1]
    states_all['after'] = _collect_after(patch, rz[0], stop=min(quick or 6000, 6000) + 2000) if rz else []
    u = unit_tests(patch, states_all, quick=bool(quick))
    ufail = {k: v for k, v in u.items() if k.endswith('FAIL!') or k.endswith('!')}
    missed = []
    negs = negative_patches(patch)
    for nm, q in negs:
        caught = False
        for r in list(a.rzx or [])[:1]:
            vc = verify(q, r, stop=min(quick or 3000, 3000))[0]
            caught = any(k.endswith('!') for k in vc)
        if not caught:
            uc = unit_tests(q, states_all, quick=True)
            caught = any(k.endswith('!') for k in uc)
        if not caught:
            missed.append(nm)
    say('Unit      : %s; negative controls: %d of %d caught%s' % (
        ', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if not k.startswith('  ')),
        len(negs) - len(missed), len(negs), (' (missed: %s)' % ', '.join(missed)) if missed else ''))
    for k in sorted(u):
        if k.startswith('  ') and k.strip() != 'example':
            say('            %s' % k.strip())
    ok = ok and not ufail and not missed
    # ROM paths and the start-up tail on the recording made from the record's own snapshot (the loader state); the
    # other recordings start from the in-game state matchdy2-start.z80, where the tail's bytes are player graphics
    # this build never boots into: the check for every recording would read them as the tail's
    if rz and os.path.basename(rz[0]) == BOOT_RZX:
        nexes = [os.path.join(out, name + '.nex'), os.path.join(out, name + '_sprites.nex')]
        report = nextboot.rom_paths(nexes, rz, stop=quick, z80=z80)
        status, why, cov = runchecks.rom_paths(report, rz, nexes)
        runchecks.add(runchecks.RUN, 'rom_paths', status, (why + '; ' if why else '') + 'the boot recording only: the '
                      'others start from matchdy2-start.z80, not this build\'s snapshot', coverage=cov)
        for nex in nexes:
            for line in report[nex][1]:
                say('ROM paths : %s: %s' % (os.path.basename(nex), line))
        ok = ok and status == 'pass'
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok


# ---------------------------------------------------------------------------------------------
# The .nxc: the player's Ocean .tap, the build's start state (the tape loaded, at the game's entry), the loading
# picture from the player's own file while patching, the menu's cheats
# ---------------------------------------------------------------------------------------------

TAP = 'Match Day II (1987)(Ocean).tap'
TAP_MD5 = '5bc9cf45db398bbaaf94425bad836668'
START = RECORD + '.z80'                 # tap2sna --start 41052 of the .tap: the tape loaded, PC at RANDOMIZE USR 41052
SCREEN_OFFSET = 194                     # the SCREEN$ data in the .tap (block at 191: 2 length bytes, the flag)
CHEATS = RECORD + '_nxc.pok'            # the menu's cheats, original bytes as guards (games/match_day_2.md)
VERSION = '1.1'                         # 1.1: solid players (games/match_day_2.md Design 3)
ZXDB = None


def make_nxc(ref_dir, build_dir, out, proof=None, info=None, patch_by=None, zxdb=None):
    """OUT.nxc from the auto build: TAP1 from the .tap with the start state, the loading picture from the player's own
    file while patching, the cheats as trainers; the .nxc must rebuild the sprite build byte for byte, and each trainer
    must write exactly its POKEs. -> (path, the tool's lines)."""
    from . import nxc, nxcout
    nxc.ZX0_DIR = nxcout.zx0_dir()
    tap = os.path.join(ref_dir, TAP)
    if hashlib.md5(open(tap, 'rb').read()).hexdigest() != TAP_MD5:
        raise ValueError('%s is not the Ocean release (MD5 %s)' % (tap, TAP_MD5))
    base = os.path.join(build_dir, RECORD + '_sprites.nex')
    game = open(tap, 'rb').read()
    tmp = out + '.0'
    argv = ['make', base, tap, '--start', os.path.join(ref_dir, START), '-o', tmp, '--file', TAP,
            '--title', 'Match Day II', '--publisher', 'Ocean, 1987', '--patch-version', VERSION, '--rom', '2']
    if patch_by:
        argv += ['--patch-by', patch_by]
    if zxdb:
        argv += ['--zxdb', str(zxdb)]
    for k, v in (proof or {}).items():
        argv += ['--proof', '%s=%s' % (k, v)]
    lines = nxcout._run(nxc, argv)
    f = open(tmp, 'rb').read()
    os.remove(tmp)
    f = nxc.set_field(f, game, 'build_screen', str(SCREEN_OFFSET))
    for k, v in (info or {}).items():
        f = nxc.set_field(f, game, k, v)
    skipped = []
    f = nxc.import_pok(f, game, open(os.path.join(ref_dir, CHEATS)).read(), publisher='Ocean, 1987', skipped=skipped)
    if skipped:
        raise ValueError('cheats refused: %s' % skipped)
    want = open(base, 'rb').read()
    if nxc.apply(f, game=game) != want:
        raise ValueError('the .nxc does not rebuild the sprite build')
    for name, pokes in nxc.parse_pok(open(os.path.join(ref_dir, CHEATS)).read()):
        got = nxc.apply(f, game=game, chosen=[nxc.sentence_case(name)])
        diff = [i for i in range(len(want)) if got[i] != want[i]]
        if len(diff) != len(pokes):
            raise ValueError('trainer %s changes %d bytes, its POKEs %d' % (name, len(diff), len(pokes)))
    open(out, 'wb').write(f)
    return out, lines


if __name__ == '__main__':
    import sys
    if len(sys.argv) >= 5 and sys.argv[1] == 'nxc':
        fields = json.load(open(sys.argv[5])) if len(sys.argv) > 5 else {}
        path, lines = make_nxc(sys.argv[2], sys.argv[3], sys.argv[4], fields.get('proof'), fields.get('info'),
                               fields.get('patch_by'), fields.get('zxdb'))
        print('\n'.join(l for l in lines if l.strip())[-2500:])
        print('wrote %s; rebuilds the sprite build exactly; every trainer writes only its POKEs' % path)
    else:
        print('python -m nexclash.match_day_2 nxc REFERENCE_DIR BUILD_DIR OUT.nxc [FIELDS.json]')
