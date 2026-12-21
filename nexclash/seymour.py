"""Seymour Goes to Hollywood (Code Masters, Big Red Software, 1991, 128K) - engine 'seymour': Seymour and every object
drawn by the object routine 0xB3FB as hardware sprites. Facts and decisions: games/seymour.md; hooks:
asm/seymour_hooks.asm.

The patch target is the packed TOSEC tape. The build starts at the tape loader's entry 0x80A4 (seymour-start.z80 =
`tap2sna.py -c machine=128 --start 32932 TZX`): its LD-BYTES at 0x8000 jumps into the alt ROM feeder, which copies
each block from the tape's raw blocks (Next pages 32-40, supplied by the .nxc from the player's tape), and its last
jump into the unpacked game goes to the installer, which checks and writes the game sites (table in the hook page)
and jumps to 0xA980. The figures' pictures come from an atlas built ahead from the game's own plotters, run on a
0x00 and a 0xFF screen (Seymour: his masked pixels, ink bright white, his own black detail; objects: ink in the
object's colour byte, the paper inside the figure black, the paper outside it transparent).

    python nexclash.py auto seymour-start.z80 --rzx seymour-bot.rzx     (the TZX and seymour-loaded.z80 beside it)
"""
import collections
import copy
import hashlib
import json
import os

from . import enginekit
from .detectors import seymour_START_PC as START_PC, seymour_load_profile as load_profile

_HERE = os.path.dirname(os.path.abspath(__file__))
ROM_ORG = 0x386E
ALT_PAGE = 24                   # 16K bank 12: page 24 = alt ROM image of 0x2000-0x3FFF, page 25 = the hook page
HP = 25
TAIL_ADDR = 0x8200              # block 1's destination: written by the first load before anything reads it
TAPE_PAGES = (32, 33, 34, 38, 40)   # blocks 1-5 (lengths 5354, 4883, 32375, 10191, 2030), each from a page start
TAPE_BANKS = (16, 17, 18, 19, 20)
ATLAS_PAGE0 = 44                # atlas patterns from page 44 (bank 22) on
OBJ_E = 56                      # first object atlas entry (player: frame x 2 + mirror, 28 frames)
ENTRY = 0xA980                  # the game entry (the loader's last jump)
PLACED = 0xA9B0                 # the entry code after its copy into place (t_inst2 returns here)
FEED = 0x5E00                   # the tape start's feeder (feed_code): the spent BASIC, which the copy into place overwrites
INST2 = (0xA9AB, 'eeff32')      # t_inst's site in the entry code
OBJ_DONE = 0xB434               # after an object's plot (an interrupt before it finds the plot unfinished)
NSLOT = 9
PSPR, PPAT = 122, 108
SHP = 26                        # t_char's shadow page (bank 13, outside the build): the patterns a box covers
FIG = 0x0620                    # hook page: the figures shown (10 x 16: shown, entry, pattern, x, y, cols, rows, valid)
TZX = 'Seymour at the Movies (1991)(Codemasters)[128K].tzx'
TZX_MD5 = 'c1d1e7fea23bc9543064d17ee3ecc917'
START_MD5 = '92e6b93668187ff91320c291aa154151'
LOADED = 'seymour-loaded.z80'
LOADED_MD5 = '4e632265fb3bd35f43f7d5adef3166fb'
SCREEN = 'seymour_loading.scr'
SCREEN_MD5 = 'a8e188e85ca400bd35e8c07e0ae7c06d'
BLOCKS = (5354, 4883, 32375, 10191, 2030)

# the loader (in the start state): LD-BYTES -> the feeder; the final jump's operand -> the installer
LOADER_SITES = ((0x8000, 'e5dde1', 0xC3, 't_feed'), (0x816F, '2180a9', 0x21, 't_inst'))
# the game (written by the installer after unpacking): (addr, original, new opcode or bytes, hook symbol)
PLOT_W = (0x9108, 0x9113, 0x911E, 0x912A, 0x9201, 0x920D, 0x9218, 0x9223, 0x922E, 0x9239)   # LD (HL),B
ERASE_W = (0x927E, 0x9282, 0x9287, 0x928B, 0x9290, 0x9294)                                   # LD (DE),A
GAME_SITES = ([(0x8FD5, '3a8288', 0xC3, 't_plot'), (0x9244, '3eff32', 0xC3, 't_erase'),
               (0x88A3, 'cd088a', 0xCD, 't_isr'), (0xB431, 'cd0da2', 0xCD, 't_obj'),
               (0xB42C, 'cc5da1', 0xCC, 't_fill'), (0xB1A5, 'cddcb0', 0xCD, 't_objs'),
               (0xB1A8, '2101a6', 0xC3, 't_acopy'), (0xA4A5, 'c3bdb2', 0xC3, 't_clear'),
               (0xA091, 'f5c5d5', 0xC3, 't_char')]
              + [(a, '70', None, None) for a in PLOT_W] + [(a, '12', None, None) for a in ERASE_W])
OBJ_W = (0xA366, 0xA3F2, 0xA3FA, 0xA41F, 0xA42D, 0xA455, 0xA45D, 0xA48E, 0xA49C)            # LD (HL),A, toggled
FILL_W = 0xA1FD
# site kinds for the verifier: addr -> kind
KINDS = {0x8FD5: 'plot', 0x9244: 'erase', 0x88A3: 'isr', 0xB431: 'obj', 0xB42C: 'fill', 0xB1A5: 'objs',
         0xB1A8: 'acopy', 0xA4A5: 'clear', 0xA091: 'char'}
INTERIORS = tuple(a + k for a, o, op, s in GAME_SITES if op is not None for k in range(1, 3))
CMP = list(range(0, 15)) + list(range(16, 25)) + [26, 27]   # every register but R (the game never reads it), T
PALETTE = (0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE3, 0x1C, 0x1F, 0xFC, 0xFF)
CLIP = (8, 247, 48, 183)
STALE_EVERY = 1                 # objects' still-drawn check at every handler event
OPTIONS = ('orig', 'lives', 'energy')         # hook-page bytes 0xF0.. (one each): the .nxc toggles
CHEATS = {'lives': (0xABA3, 0x35, 0x00, 'Infinite lives', 'DEC (HL) on the lives 0x8869 -> NOP'),
          'energy': (0xC24C, 0x90, 0x00, 'Infinite energy', 'SUB B on the energy 0x886B -> NOP (bank 0)')}
DECISIONS = {'engine': 'seymour', 'start': 'seymour-start.z80 (the loader entry 0x80A4)',
             'figures': 'Seymour bright white with his own black detail; objects drawn by 0xB3FB in their own colour '
                        'byte, enclosed paper black, outside transparent; no white outline',
             'packaging': 'tape blocks 1-5 as Next pages 32-40; feeder at 0x8000, installer at the final jump'}


def _md5(b):
    return hashlib.md5(b).hexdigest()


# ---------------------------------------------------------------------------------------------
# Inputs: the tape's blocks, the unpacked game (for the atlas)
# ---------------------------------------------------------------------------------------------

def tape_blocks(tzx_bytes):
    """The loader's five blocks (flag 0xFF, after the BASIC), data only."""
    from . import tapeset
    bl = [b for b in tapeset.data_blocks(tzx_bytes, 'tzx') if b[0] == 0xFF][1:]
    if [len(b) - 2 for b in bl] != list(BLOCKS):
        raise ValueError('unexpected tape blocks %s' % [len(b) for b in bl])
    return [bytes(b[1:-1]) for b in bl]


def tape_banks(blocks):
    """{bank: 16K} with block k at page TAPE_PAGES[k]."""
    pages = {}
    for k, data in enumerate(blocks):
        p = TAPE_PAGES[k]
        for i in range(0, len(data), 8192):
            pages[p + i // 8192] = data[i:i + 8192]
    out = {}
    for b in TAPE_BANKS:
        out[b] = bytes(pages.get(2 * b, b'').ljust(8192, b'\0') + pages.get(2 * b + 1, b'').ljust(8192, b'\0'))
    return out


def game_state(loaded_z80, frames=400):
    """The game unpacked and set up: the end-of-tape start run on (no input) -> (banks list, registers, 7FFD)."""
    from .machine import Machine
    m = Machine(loaded_z80)
    for _ in range(frames):
        m.frame()
    mem = m.sim.memory
    return [bytes(mem.banks[b]) for b in range(8)], list(m.sim.registers), mem.o7ffd


# A 128K Next memory and machine for the simulators: nexclash/next128mem.py (shared pool)
from .next128mem import NextMem, _machine, _regs_of  # noqa: E402,F401


def run_to(sim, ret_pc, ret_sp, limit=4_000_000):
    R, m, ops = sim.registers, sim.memory, sim.opcodes
    n = 0
    while not (R[24] == ret_pc and R[12] == ret_sp):
        ops[m[R[24]]]()
        n += 1
        if n > limit:
            raise RuntimeError('no return to %04X (PC %04X)' % (ret_pc, R[24]))
    return n


# ---------------------------------------------------------------------------------------------
# Truth: the game's own plotters on a 0x00 and a 0xFF screen -> ink / opaque black / transparent per pixel
# ---------------------------------------------------------------------------------------------

def _scr(x, y):
    return 0x4000 | ((y & 0xC0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2) | (x >> 3)


def _bits(mem, fill):
    """{(x, y): bit} of every screen pixel whose byte differs from fill."""
    out = {}
    for y in range(192):
        for xc in range(32):
            v = mem[_scr(xc * 8, y)]
            if v != fill:
                for i in range(8):
                    out[(xc * 8 + i, y)] = v >> (7 - i) & 1
    return out


def _run_plot(banks, regs, o7, setup, entry_pc, fill):
    """Run the game routine at entry_pc (as a CALL) with poked variables on a screen of fill; -> NextMem."""
    from .build import rom48
    mem = NextMem(banks, o7, rom48())
    for a in range(0x4000, 0x5800):
        mem[a] = fill
    for a, v in setup.items():
        mem[a] = v
    sim, _ = _machine(mem, regs)
    R = sim.registers
    sp = 0x87F0
    for k, pc in enumerate(entry_pc):
        mem[sp - 2], mem[sp - 1] = 0xF0, 0xFF
        R[12], R[24] = sp - 2, pc
        run_to(sim, 0xFFF0, sp)
    return mem


def player_truth(banks, regs, o7, frame, flags, x=20, y=120):
    """Seymour's frame as the plot draws it at X x, Y y: {(px, py): 1 ink | 2 black}."""
    st = {0x8882: 0, 0x8886: frame, 0x8800: x, 0x87FF: y, 0x8802: flags, 38860: 0}
    m0 = _run_plot(banks, regs, o7, st, (0x8FD5,), 0x00)
    m1 = _run_plot(banks, regs, o7, st, (0x8FD5,), 0xFF)
    b0, b1 = _bits(m0, 0x00), _bits(m1, 0xFF)
    out = {}
    for p in set(b0) | set(b1):
        if b0.get(p, 0):
            out[p] = 1
        elif p in b1 and not b1[p]:
            out[p] = 2
    return out


def object_truth(banks, regs, o7, frame, mirror, x=40, y=60):
    """An object's frame as 0xA207's plot (overwrite mode) draws it at x, y: ink 1, enclosed paper 2 (flood fill
    from outside the drawn box, 4-connected), the rest transparent."""
    st = {34846: frame, 34848: x, 34847: y, 34843: 0x80 if mirror else 0, 34844: 0, 34845: 0}
    m0 = _run_plot(banks, regs, o7, st, (0xA13E, 0xA20D), 0x00)
    m1 = _run_plot(banks, regs, o7, st, (0xA13E, 0xA20D), 0xFF)
    b0, b1 = _bits(m0, 0x00), _bits(m1, 0xFF)
    box = set()
    for (px, py) in set(b0) | set(b1):
        nib = (px & ~3, py)
        if any(b0.get((nib[0] + k, py), 0) for k in range(4)) or any(not b1.get((nib[0] + k, py), 1)
                                                                   for k in range(4)):
            box.update((nib[0] + k, py) for k in range(4))
    ink = {p for p in box if b0.get(p, 0)}
    if not box:
        return {}
    xs, ys = [p[0] for p in box], [p[1] for p in box]
    x0, x1, y0, y1 = min(xs) - 1, max(xs) + 1, min(ys) - 1, max(ys) + 1
    out_set, todo = set(), [(x0, y0)]
    while todo:
        p = todo.pop()
        if p in out_set or p in ink or not (x0 <= p[0] <= x1 and y0 <= p[1] <= y1):
            continue
        out_set.add(p)
        todo += [(p[0] + 1, p[1]), (p[0] - 1, p[1]), (p[0], p[1] + 1), (p[0], p[1] - 1)]
    res = {p: 1 for p in ink}
    for p in box - ink:
        if p not in out_set:
            res[p] = 2
    return res


# ---------------------------------------------------------------------------------------------
# The atlas: 4-bit 16 x 16 patterns per (figure, mirror), packed into Next pages, index in the hook page
# ---------------------------------------------------------------------------------------------

def _grid(img, ox, oy):
    """img {(x, y): v} -> (dx, dy, cols, rows, patterns bytes) relative to the origin."""
    if not img:
        return 0, 0, 1, 1, bytes(128)
    xs, ys = [p[0] for p in img], [p[1] for p in img]
    gx, gy = min(xs), min(ys)
    cols, rows = (max(xs) - gx) // 16 + 1, (max(ys) - gy) // 16 + 1
    if cols * rows > 6:
        raise ValueError('figure needs %d x %d sprites' % (cols, rows))
    pats = bytearray()
    for r in range(rows):
        for c in range(cols):
            for yy in range(16):
                for xx in range(0, 16, 2):
                    a = img.get((gx + 16 * c + xx, gy + 16 * r + yy), 0)
                    b = img.get((gx + 16 * c + xx + 1, gy + 16 * r + yy), 0)
                    pats.append(a << 4 | b)
    dx, dy = gx - ox, gy - oy
    if not (-128 <= dx < 128 and -128 <= dy < 128):
        raise ValueError('figure offset out of range')
    return dx, dy, cols, rows, bytes(pats)


def object_frames(banks):
    """Object frames of a sane size (width at most 24 nibbles, height at most 64 rows); build_atlas keeps those that
    fit 6 sprites."""
    b0 = banks[0]
    out = []
    for f in range(256):
        off = b0[0x0C80 + 2 * f] | b0[0x0C81 + 2 * f] << 8
        a = 0x0E80 + off
        if a + 2 > 16384:
            continue
        w, h = b0[a], b0[a + 1]
        if 0 < w <= 24 and 0 < h <= 64:
            out.append(f)
    return out


def build_atlas(banks, regs, o7):
    """-> (index bytes 8 per entry, {page: 8K}, entries [(kind, frame, mirror, img dict, origin)])."""
    o7 = 0x10                                   # bank 0 at 0xC000 (the frames of both plotters)
    entries, skipped = [], []
    for f in range(28):
        for m in (0, 1):
            img = player_truth(banks, regs, o7, f, 0x80 if m else 0)
            entries.append(('player', f, m, img, (80, 120)))
    objs = set(object_frames(banks))
    for f in range(256):
        for m in (0, 1):
            img = object_truth(banks, regs, o7, f, m) if f in objs else {}
            entries.append(('object', f, m, img, (32, 60)))
    pages, index = {}, bytearray()
    page, off = ATLAS_PAGE0, 0
    cache = {}
    for kind, f, m, img, (ox, oy) in entries:
        try:
            dx, dy, cols, rows, pats = _grid(img, ox, oy)
        except ValueError:
            if kind == 'player':
                raise
            skipped.append((f, m))
            dx, dy, cols, rows, pats = _grid({}, ox, oy)
        key = pats
        if key in cache:
            pg, po = cache[key]
        else:
            if off + len(pats) > 8192:
                page, off = page + 1, 0
            pg, po = page, off
            buf = pages.setdefault(pg, bytearray(8192))
            buf[po:po + len(pats)] = pats
            off += len(pats)
            cache[key] = (pg, po)
        index += bytes([pg, po & 255, po >> 8, cols * rows, cols, rows, dx & 255, dy & 255])
    if page >= 80:
        raise ValueError('atlas needs pages up to %d' % page)
    build_atlas.skipped = skipped
    return bytes(index), {p: bytes(b) for p, b in pages.items()}, entries


# ---------------------------------------------------------------------------------------------
# The patch
# ---------------------------------------------------------------------------------------------

def site_table(syms, sites=GAME_SITES):
    t = bytearray()
    for a, old, op, sym in sites:
        o = bytes.fromhex(old)
        new = bytes([op]) + syms[sym].to_bytes(2, 'little') if op is not None else bytes(len(o))
        t += a.to_bytes(2, 'little') + bytes([len(o)]) + o + new
    return bytes(t + b'\0\0')


def game_site_bytes(syms, sites=GAME_SITES):
    return [(a, bytes.fromhex(old), bytes([op]) + syms[sym].to_bytes(2, 'little') if op is not None
             else bytes(len(bytes.fromhex(old)))) for a, old, op, sym in sites]


class SeymourPatch:
    """plain=True: the same start, feeder and installer, an empty site table (the game as it is, no sprites)."""

    def __init__(self, blocks, atlas, plain=False, prof=None, rom_code=None, hp_code=None, sites=GAME_SITES,
                 options=()):
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code = rom_code or bytes.fromhex(h['rom'])
        self.hp_code = hp_code or bytes.fromhex(h['hp'])
        self.stub_extra = bytes.fromhex(h['setup'])
        self.setup_call = 0xD000
        self.hook_page_data = b''
        self.uses_printer_buffer = True
        self.keep_printer_buffer = True        # the unpacker runs from 0x5B00 (NEXLOAD writes there)
        self.tail_addr = TAIL_ADDR
        self.max_tail = 256
        self.plain = plain
        self.name = ('Seymour Goes to Hollywood: %s (packed tape start, alt ROM feeder and installer)%s'
                     % ('the original renderer' if plain else 'Seymour and the objects as hardware sprites',
                        ''.join(' +' + o for o in options)))
        self.regblock = ROM_ORG + len(self.rom_code)
        if self.regblock + 20 > 0x3D00:
            raise ValueError('ROM hooks too long')
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        from .build import rom48
        rom = rom48()
        if any(b != 0xFF for b in rom[ROM_ORG:self.regblock + 20]):
            raise ValueError('alt ROM hook range is not free in the 48K ROM')
        page = bytearray(rom[0x2000:0x4000])
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        self.page = bytes(page)
        self.game_sites = [] if plain or 'orig' in options else game_site_bytes(self.syms, sites)
        hp = bytearray(8192)
        tbl = site_table(self.syms, [] if plain else sites)
        hp[0x0100:0x0100 + len(tbl)] = tbl
        index, pages, self.entries = atlas
        hp[0x0800:0x0800 + len(index)] = index
        hp[0x1A00:0x1A00 + len(self.hp_code)] = self.hp_code
        self.options = tuple(options)
        for o in self.options:
            hp[0xF0 + OPTIONS.index(o)] = 1
        self.hp = bytes(hp)
        self.atlas_pages = pages
        self.extra_banks = {12: self.page + self.hp}
        self.extra_banks.update(tape_banks(blocks))
        for p, data in pages.items():
            b = p // 2
            cur = bytearray(self.extra_banks.get(b, bytes(16384)))
            cur[(p & 1) * 8192:(p & 1) * 8192 + 8192] = data
            self.extra_banks[b] = bytes(cur)
        self.sites = [(a, bytes.fromhex(old), bytes([op]) + self.syms[sym].to_bytes(2, 'little'))
                      for a, old, op, sym in LOADER_SITES]

    def apply(self, snap):
        if not snap.is128 or snap.pc != START_PC:
            raise ValueError('expected the 128K start state at the loader entry 0x%04X' % START_PC)
        b2 = bytearray(snap.banks[2])
        for a, old, new in self.sites:
            cur = bytes(b2[a - 0x8000:a - 0x8000 + len(old)])
            if cur != old:
                raise ValueError('unexpected loader code at 0x%04X (%s, expected %s)' % (a, cur.hex(), old.hex()))
            b2[a - 0x8000:a - 0x8000 + len(new)] = new
        snap.banks[2] = bytes(b2)

    def alt_image(self):
        """The alt ROM image 1 as the stub writes it: Sinclair's ROM + the hooks + the register block."""
        from .build import rom48
        return bytes(rom48()[:0x2000]) + self.page


def build(start_z80, out, blocks, atlas, plain=False, options=()):
    from . import z80tonex as zt
    patch = SeymourPatch(blocks, atlas, plain=plain, options=options)
    conv = zt.convert(start_z80, out, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
    data = open(out, 'rb').read()
    open(out, 'wb').write(zt.automap_off(data))
    return patch, conv


# ---------------------------------------------------------------------------------------------
# Boot checks: the stub to the loader entry; the loader, fed, to the game with the sites written
# ---------------------------------------------------------------------------------------------

def boot_check(nex, z80, patch, tail):
    """The stub and tail (NEXLOAD's printer buffer too): every register, RAM bank, the alt ROM image and paging as
    the patched start state at 0x80A4."""
    from . import nextboot, z80tonex as zt
    s = zt.Z80Snapshot(z80)
    p = copy.copy(patch)
    p.apply(s)
    st = nextboot.boot(nex, START_PC, nexload=True)
    R, mem, bad = st['R'], st['mem'], list(st['bad'])
    w = lambda h, l: R[h] * 256 + R[l]
    got = [w(2, 3), w(4, 5), w(6, 7), w(0, 1), w(8, 9), w(10, 11), w(18, 19), w(20, 21), w(22, 23), w(16, 17),
           R[12], R[14], R[27], R[26]]
    exp = [s.bc, s.de, s.hl, s.a * 256 + s.f, s.ix, s.iy, s.bc_, s.de_, s.hl_, s.a_ * 256 + s.f_, s.sp, s.i,
           s.im, s.iff1]
    bad += [('register', i, g, e) for i, (g, e) in enumerate(zip(got, exp)) if g != e]
    t0, t1 = tail
    ram = s.banks[5] + s.banks[2] + s.banks[s.port7ffd & 7]
    diffs = [a for a in range(0x4000, 0x10000) if mem[a] != ram[a - 0x4000] and not t0 <= a < t1]
    if diffs:
        bad.append(('RAM differs', len(diffs), [hex(a) for a in diffs[:6]]))
    img = bytearray(patch.alt_image())
    regs = zt.build_tail(s, 0x8000, patch.slot1, True)[3]
    img[patch.regblock:patch.regblock + len(regs)] = regs
    view = bytes(mem[a] for a in range(0x4000))
    if view != bytes(img):
        d = [a for a in range(0x4000) if view[a] != img[a]]
        bad.append(('alt ROM image differs', len(d), [hex(a) for a in d[:6]]))
    if st['nr'].get(0x8C) != 0x80:
        bad.append(('$8C', st['nr'].get(0x8C)))
    if st['mmu'] != [0xFF, 0xFF, 10, 11, 4, 5, 2 * (s.port7ffd & 7), 2 * (s.port7ffd & 7) + 1]:
        bad.append(('MMU', st['mmu']))
    return bad, st


def loader_check(nex, patch, rzx_path, ep0_frames=1182):
    """From the NEX's boot through the tape loader fed by t_feed, the unpackers and t_inst to the game entry 0xA980:
    every RAM byte of the 8 banks equal to the recording's own state at 0xA980 with the game sites written (and the
    loader sites, which nothing reads again), registers equal but R. -> (problems, counts)."""
    from . import nextboot, rzx as RZ
    st = nextboot.boot(nex, PLACED, limit=200_000_000, nexload=True)
    got = {}

    def on_pc(pc, s):
        if not got:
            got['regs'] = list(s.registers)
            got['banks'] = [bytearray(s.memory.banks[b]) for b in range(8)]
    RZ.trace(rzx_path, [PLACED], on_pc, stop=ep0_frames)
    if not got:
        return ['the recording never reaches 0x%04X' % PLACED], {}
    exp = got['banks']
    sp = got['regs'][12]
    sites = [] if 'orig' in patch.options else patch.game_sites
    for o in patch.options:
        if o in CHEATS:
            a, old, new = CHEATS[o][:3]
            sites = sites + [(a, bytes([old]), bytes([new]))]
    for a, old, new in sites + [(INST2[0], bytes.fromhex(INST2[1]),
                                 b'\xC3' + patch.syms['t_inst2'].to_bytes(2, 'little'))]:
        bank = 5 if a < 0x8000 else 2 if a < 0xC000 else 0
        base = {5: 0x4000, 2: 0x8000, 0: 0xC000}[bank]
        exp[bank][a - base:a - base + len(new)] = new
    bad = []
    mm = list(st['mmu'])
    nb = 0
    for b in range(8):
        cur = bytes(st_page(st, 2 * b)) + bytes(st_page(st, 2 * b + 1))
        base = {5: 0x4000, 2: 0x8000}.get(b, 0xC000)
        d = [i for i in range(16384) if cur[i] != exp[b][i] and not (b == 2 and sp - 32 <= base + i < sp)]
        nb += 16384 - len(d)
        if d:
            bad.append(('bank %d: %d bytes differ' % (b, len(d)), [hex(base + i) for i in d[:6]]))
    R = st['R']
    rd = [i for i in CMP if i not in (24,) and R[i] != got['regs'][i]]
    if rd:
        bad.append(('registers differ', [(i, R[i], got['regs'][i]) for i in rd]))
    if mm != [0xFF, 0xFF, 10, 11, 4, 5, 0, 1]:
        bad.append(('MMU at the entry', mm))
    return bad, {'bytes equal': nb, 'registers': len(CMP) - len(rd), 'dead stack': 32}


# ---------------------------------------------------------------------------------------------
# The tape start: the delivery in the start state (docs/NXC_PATCHES.md 2, three layers)
# ---------------------------------------------------------------------------------------------

def feed_code():
    """The start's own feeder (at FEED): t_feed in RAM, so TAP1 alone (the fix off: no alt ROM) loads the game.
    0x8000 (LD-BYTES: HL = destination, DE = length) jumps here; the block by its length; each 8K page of it
    (TAPE_PAGES) at 0x6000 through MMU slot 3, LDIR; slot 3 back to page 11; then what the game's routine leaves (IX
    past the data, DE 0, H 0, A 0, F of CP 1, AF' 0x0045, 32919 = 3, border 0), as t_feed. Relative jumps only:
        push bc / push hl / push de / ld a,d / ld b,32 / cp 0x14 / jr z,k / ld b,33 / cp 0x13 / jr z,k / ld b,34 /
        cp 0x7E / jr z,k / ld b,38 / cp 0x27 / jr z,k / ld b,40
     k: ld a,b / ex de,hl
    pg: nextreg 0x53,a / push af / ld bc,0x2000 / or a / sbc hl,bc / jr c,last / jr z,last / push hl /
        ld hl,0x6000 / ldir / pop hl / pop af / inc a / jr pg
  last: add hl,bc / ld b,h / ld c,l / ld hl,0x6000 / ldir / pop af / nextreg 0x53,11 / pop de / pop hl / push hl /
        add hl,de / push hl / pop ix / pop hl / ld h,0 / ld de,0 / ex af,af' / ld bc,0x0045 / push bc / pop af /
        ex af,af' / xor a / out (254),a / ld a,3 / ld (32919),a / ld bc,0x0093 / push bc / pop af / pop bc / ret
    These are t_feed's own bytes (asm/seymour_hooks.asm, the profile): t_feed has no absolute jump or call."""
    h = load_profile()['hooks']
    syms = {k: int(v, 16) for k, v in h['syms'].items()}
    code = bytes.fromhex(h['rom'])[syms['t_feed'] - ROM_ORG:syms['t_inst'] - ROM_ORG]
    assert len(code) == 105 and code[-1] == 0xC9, 't_feed changed: check it is still relocatable'
    return code


def tape_start(start_z80, path=None):
    """The tape route's start (owner's three layers, 2026-12-01: TAP1 is applied with the fix on and off, SIT1 only
    with it on): seymour-start.z80 with the delivery, feed_code at FEED and JP FEED over LD-BYTES at 0x8000, as nxc
    writes a start (start_header + whole pages). The installer (0x816F, t_inst) stays the build's (SIT1). The builds
    keep the original start, their bytes unchanged: SIT1 puts JP t_feed and FEED's original bytes back. -> bytes."""
    from . import nxc
    raw = open(start_z80, 'rb').read()
    if _md5(raw) != START_MD5:
        raise ValueError('start state: expected seymour-start.z80 (MD5 %s)' % START_MD5)
    out = _edit_start(raw, [(FEED, feed_code()), (0x8000, b'\xC3' + FEED.to_bytes(2, 'little'))],
                      check=(0x8000, bytes.fromhex('e5dde1')))
    if path:
        open(path, 'wb').write(out)
    return out


def _edit_start(raw, edits, check=None):
    """A start (.z80 bytes) with [(address, bytes)] written in banks 5 / 2 / 0, as nxc writes a start."""
    from . import nxc
    banks = {b: bytearray(v) for b, v in nxc.snapshot_of(bytes(raw), nxc.KIND_Z80).banks.items()}

    def at(a, n):
        bank, base = (5, 0x4000) if a < 0x8000 else (2, 0x8000) if a < 0xC000 else (0, 0xC000)
        return banks[bank], a - base
    if check:
        b, o = at(check[0], len(check[1]))
        if bytes(b[o:o + len(check[1])]) != check[1]:
            raise ValueError('Seymour start: unexpected code at 0x%04X' % check[0])
    for a, new in edits:
        b, o = at(a, len(new))
        b[o:o + len(new)] = new
    return nxc.start_snapshot(nxc.start_header(bytes(raw)), {b: bytes(v) for b, v in banks.items()})


class _TapeWait(Exception):
    pass


def fed_run(raw, extra, stop=PLACED, limit=20_000_000, guard=True, fill=None):
    """A .z80 (bytes) on the Next model with Sinclair's 48K ROM in 0000-3FFF and no alt ROM, banks 16-20 = extra, from
    its PC to PC stop. guard: a tape wait raises _TapeWait: PC in the ROM's LD-BYTES (0x0556-0x05E2) or in the loader's
    own copy of it after 0x8000 (0x8001-0x80A3). fill: (address, n) written 0xAA first (the plain .nex's tail, which
    stays in the game's memory). -> (8 banks, registers, 7FFD)."""
    import tempfile
    from . import z80tonex as zt
    from .build import rom48
    fd, path = tempfile.mkstemp(suffix='.z80')
    with os.fdopen(fd, 'wb') as f:
        f.write(bytes(raw))
    try:
        s = zt.Z80Snapshot(path)
    finally:
        os.remove(path)
    mem = NextMem([bytes(s.banks[b]) for b in range(8)], s.port7ffd, rom48(), extra)
    if fill:
        for a in range(fill[0], fill[0] + fill[1]):
            mem[a] = 0xAA
    sim, _ = _machine(mem, _regs_of(s))
    R, ops = sim.registers, sim.opcodes
    n = 0
    while R[24] != stop:
        pc = R[24]
        if guard and (0x0556 <= pc <= 0x05E2 or 0x8001 <= pc < 0x80A4):
            raise _TapeWait('tape wait at 0x%04X' % pc)
        ops[mem[pc]]()
        n += 1
        if n > limit:
            raise _TapeWait('no 0x%04X in %d instructions (PC 0x%04X)' % (stop, limit, R[24]))
    return [mem.bank(b) for b in range(8)], list(R), mem.o7ffd


def delivery_tests(start, tapes, neg=True):
    """docs/ENGINE_CONTRACT.md delivery_tests: start + TAP1 alone (no SIT1: the fix off) loads the game without a tape.
    start: the tape start (.z80 path or bytes); tapes: [the TOSEC TZX] (seymour-loaded.z80, the end of the real tape,
    beside it). The start with the five blocks in banks 16-20 (as TAP1 places them), Sinclair's ROM and no alt ROM,
    from 0x80A4 to PLACED (the game's copy into place done), never waiting for the tape; there every RAM byte of the
    8 banks (32 bytes of dead stack below SP apart), every register but R and 7FFD equal seymour-loaded.z80 run on
    to PLACED. The plain .nex's tail bytes (0xAA here) are where nxc puts them: they must not matter. Negative controls: the start with LD-BYTES's original bytes at 0x8000 (no feed) must wait for the tape;
    with the feeder's page for block 3 one off it must differ. -> Counter, ! = failure"""
    import collections
    tzx = tapes[0]
    extra = tape_banks(tape_blocks(open(tzx, 'rb').read()))
    loaded = open(os.path.join(os.path.dirname(os.path.abspath(tzx)), LOADED), 'rb').read()
    if _md5(loaded) != LOADED_MD5:
        raise ValueError('%s differs' % LOADED)
    raw = start if isinstance(start, (bytes, bytearray)) else open(start, 'rb').read()
    exp = fed_run(loaded, extra, guard=False)     # the end of the real tape: inside its LD-BYTES
    sp = exp[1][12]

    from . import z80tonex as zt
    import tempfile
    fd, path = tempfile.mkstemp(suffix='.z80')
    with os.fdopen(fd, 'wb') as f:
        f.write(bytes(raw))
    try:
        s = zt.Z80Snapshot(path)
    finally:
        os.remove(path)
    b5 = bytes(s.banks[5])                      # where nxc's plain .nex puts its 88-byte tail (spec, "Clash fix off")
    tail = (0x5B00, 88) if not any(b5[0x1B00:0x1B58]) else (s.sp - 104, 88)

    def differs(raw_start):                     # -> None (a tape wait) or the count of differences
        try:
            got = fed_run(raw_start, extra, fill=tail)
        except _TapeWait:
            return None
        d = 0
        for b in range(8):
            base = {5: 0x4000, 2: 0x8000}.get(b, 0xC000)
            d += sum(1 for i in range(16384) if got[0][b][i] != exp[0][b][i] and
                     not (b in (5, 2) and sp - 32 <= base + i < sp))
        return d + sum(1 for i in CMP if i != 15 and got[1][i] != exp[1][i]) + (got[2] != exp[2])
    c = collections.Counter()
    d = differs(raw)
    c['delivery: the start alone to 0x%04X as the real tape (5 blocks; RAM, registers)' % PLACED if d == 0 else
      'delivery: the start alone %s!' % ('waits for the tape' if d is None else 'differs in %d places' % d)] += 1
    if neg:
        c['negative: start without the 0x8000 jump waits for the tape'
          if differs(_edit_start(raw, [(0x8000, bytes.fromhex('e5dde1'))])) is None
          else 'negative: start without the 0x8000 jump loaded the game!'] += 1
        code = bytearray(feed_code())
        i = code.index(bytes([0x06, TAPE_PAGES[2]]))
        code[i + 1] += 1
        d = differs(_edit_start(raw, [(FEED, bytes(code))]))
        c['negative: feeder with block 3 a page off differs or fails' if d != 0
          else 'negative: feeder with block 3 a page off matched!'] += 1
    return c


from .nextmodel import st_page   # the shared pool


# ---------------------------------------------------------------------------------------------
# The verifier: every hook event of the recording, the original and the patched code from the same real state
# ---------------------------------------------------------------------------------------------

def _rd(banks, o7, a):
    s = a >> 14
    b = {1: 5, 2: 2, 3: o7 & 7}.get(s)
    return banks[b][a & 0x3FFF]


class Next:
    """The build's Next-side state between events: hook page, sprite attributes, pattern RAM, t_char's shadow page."""

    def __init__(self, patch):
        self.hp = bytearray(patch.hp)
        self.attrs = [[0, 0, 0, 0x40, 0x80] for _ in range(128)]
        self.pattern = bytearray(16384)
        self.shadow = bytearray(8192)
        self.busy = None                        # the object slot whose plot an interrupt can find unfinished


def _patched_machine(patch, banks, regs, o7, nx, speed=0, sites=None):
    from .build import rom48  # noqa: F401
    mem = NextMem(banks, o7, patch.alt_image())
    mem.pages[ALT_PAGE + 1] = nx.hp
    mem.pages[SHP] = nx.shadow
    for p, data in patch.atlas_pages.items():
        mem.pages[p] = data if isinstance(data, bytearray) else bytearray(data)
    for a, old, new in (patch.game_sites if sites is None else sites):
        for k, v in enumerate(new):
            mem.view[(a + k) >> 13][(a + k) & 0x1FFF] = v
    sim, model = _machine(mem, regs, speed)
    # The simulator clears P/V for an LD A,I inside its interrupt window (a frame's first 32 T) and no handler then
    # runs inside the hook, so HK_IN's second read would see it too and the hook would leave interrupts off (2 of
    # 11,392 characters in seymour-bot.rzx). On the machine the handler runs and the second read is good (iff_audit;
    # silkworm.run_hook does the same).
    sim.int_active = 0
    model.attrs = nx.attrs
    model.pattern = nx.pattern
    return sim, model, mem


def _original_machine(banks, regs, o7):
    from .build import rom48
    mem = NextMem(banks, o7, rom48())
    sim, model = _machine(mem, regs)
    sim.int_active = 0                          # as the patched machine (_patched_machine)
    return sim, mem


def sprite_layer(nx, sprites):
    """{(x, y): (palette offset, value)} of the given sprites (screen pixels, the clip window applied)."""
    out = {}
    for n in sprites:
        a = nx.attrs[n]
        if not a[3] & 0x80:
            continue
        x = a[0] | (a[2] & 1) << 8
        y = a[1] | (a[4] & 1) << 8
        p = (a[3] & 63) << 1 | (a[4] >> 6 & 1)
        pal = a[2] >> 4
        base = p * 128
        for yy in range(16):
            for xx in range(16):
                b = nx.pattern[base + yy * 8 + xx // 2]
                v = b >> 4 if xx % 2 == 0 else b & 15
                sx, sy = x + xx - 32, y + yy - 32
                if v and CLIP[0] <= sx <= CLIP[1] and CLIP[2] <= sy <= CLIP[3]:
                    out[(sx, sy)] = (pal, v)
    return out


def _char_cell(banks, o7, ch):
    """The screen pixels the print routine 0xA091 is about to cover with character ch: 8 x 8 (16 x 16 for double-size
    text, 34940, below 0x80 in 128K mode, 35071 = 0) at column 34935 (4-pixel units), row 34934, clipped to the
    plotter's window 0xA4FC-0xA4FF (columns + 32) -> (x0, x1, y0, y1) half-open, or None (a control code, or clipped
    away)."""
    if ch < 0x20:
        return None
    w, h = (4, 16) if ch < 0x80 and not _rd(banks, o7, 35071) and _rd(banks, o7, 34940) else (2, 8)
    c0, r0 = _rd(banks, o7, 34935) + 32, _rd(banks, o7, 34934)
    c0, c1 = max(c0, _rd(banks, o7, 0xA4FC)), min(c0 + w, _rd(banks, o7, 0xA4FD))
    r0, r1 = max(r0, _rd(banks, o7, 0xA4FE)), min(r0 + h, 255, _rd(banks, o7, 0xA4FF))
    if c0 >= c1 or r0 >= r1:
        return None
    return (c0 - 32) * 4, (c1 - 32) * 4, r0, r1


def _changed_pixels(before, after):
    """[(x, y)] of the screen pixels that differ (bitmap only)."""
    out = []
    for i in range(0x1800):
        d = before[i] ^ after[i]
        if d:
            y = (i >> 8 & 7) | (i >> 2 & 0x38) | (i >> 5 & 0xC0)
            out += [((i & 31) * 8 + b, y) for b in range(8) if d & 0x80 >> b]
    return out


def _drawn_check(layer, before, after, pal):
    """The figure the original just drew against the sprite: every sprite ink pixel set in the original screen, every
    sprite black pixel clear, every pixel the original turned on (inside the clip) shown as ink. -> problems."""
    bad = 0
    for (x, y), (p, v) in layer.items():
        a = _scr(x, y)
        bit = after[a - 0x4000] >> (7 - (x & 7)) & 1
        if (v == 1 and not bit) or (v == 2 and bit) or p != pal:
            bad += 1
    for y in range(CLIP[2], CLIP[3] + 1):
        for x in range(CLIP[0], CLIP[1] + 1):
            a = _scr(x, y) - 0x4000
            if after[a] == before[a]:
                continue
            m = 0x80 >> (x & 7)
            if after[a] & m and not before[a] & m and layer.get((x, y), (0, 0))[1] != 1:
                bad += 1
    return bad


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Differential test at every hook site in the recording (each recorder episode from its own snapshot; in the
    first one from the game's copy into place 0xA9B0): the original and the patched routine from the same state to
    the same return, registers (all but R, T), all 128K of RAM but the screen, the sites and the dead stack below the
    return SP; the patched screen unchanged by the figures; the sprites against the pixels the original drew there
    (ink set, black clear, every new ink pixel shown, colour); hidden when the original's figure is gone (erase not
    followed by a plot, room clear); the alt ROM never written. -> (Counter, examples[, states])."""
    from . import rzx as RZ
    stats, ex, states = collections.Counter(), [], []
    excl = set()
    for a, old, new in patch.game_sites:
        excl.update(range(a, a + len(new)))
    st = {'sim': None, 'started': False, 'nx': Next(patch), 'n': 0}
    pcs = set(KINDS) | {PLACED, OBJ_DONE}

    def bad(key, info):
        stats[key] += 1
        if len(ex) < 8:
            ex.append((key, info))

    def on_pc(pc, s):
        if s is not st['sim']:                      # a new episode: its own start state, a fresh build state
            st['sim'] = s
            st['started'] = s.registers[24] != START_PC and not (0x5B00 <= s.registers[24] < 0x8200)
            st['nx'] = Next(patch)
        if pc == PLACED:
            st['started'] = True
            return
        if pc == OBJ_DONE:
            st['nx'].busy = None
            return
        if not st['started']:
            return
        kind = KINDS[pc]
        mem0 = s.memory
        banks = [bytes(mem0.banks[b]) for b in range(8)]
        regs = list(s.registers)
        o7 = mem0.o7ffd
        st['n'] += 1
        stats['seen ' + kind] += 1
        if collect and (stats['collected ' + kind] < collect or
                        stats['seen ' + kind] % 97 == 0 and stats['collected ' + kind] < 4 * collect):
            stats['collected ' + kind] += 1
            nx = st['nx']
            states.append((kind, banks, regs, o7, (bytes(nx.hp), [list(a) for a in nx.attrs], bytes(nx.pattern),
                                                   bytes(nx.shadow))))
        event(patch, kind, banks, regs, o7, st['nx'], stats, bad)
        if progress and st['n'] % 2000 == 0:
            progress(st['n'], stats)
    frames, err = RZ.trace(rzx_path, pcs, on_pc, stop=stop)
    stats['frames'] = frames
    if err:
        bad('desync!', err)
    return (stats, ex, states) if collect else (stats, ex)


def event(patch, kind, banks, regs, o7, nx, stats, bad, speed=0, sites=None):
    """One hook event: original vs patched from (banks, regs, o7); nx updated to the patched result."""
    sp, pc = regs[12], regs[24]
    pend0 = nx.hp[0]
    o_sim, o_mem = _original_machine(banks, regs, o7)
    p_sim, model, p_mem = _patched_machine(patch, banks, regs, o7, nx, speed, sites)
    full = kind in ('plot', 'erase', 'obj', 'fill', 'acopy', 'char')
    lay0 = sprite_layer(nx, range(128)) if kind == 'char' else None
    if kind in ('plot', 'erase'):
        ret_pc, ret_sp = o_mem[sp] | o_mem[sp + 1] << 8, sp + 2
    elif kind in ('obj', 'fill'):
        ret_pc, ret_sp = pc + 3, sp
    elif kind == 'acopy':
        ret_pc, ret_sp = 0xB1C1, sp
    elif kind == 'char':                            # PUSH AF / PUSH BC / PUSH DE, then the hook's own copies
        ret_pc, ret_sp = 0xA094, sp - 6
    else:                                           # hook only: the original's first instruction against the hook's run
        o_sim.opcodes[o_mem[pc]]()
        ret_pc, ret_sp = o_sim.registers[24], o_sim.registers[12]
    if full:
        run_to(o_sim, ret_pc, ret_sp)
    run_to(p_sim, ret_pc, ret_sp)
    OR, PR = o_sim.registers, p_sim.registers
    rd = [i for i in CMP if OR[i] != PR[i]]
    excl = set()
    for a, old, new in (patch.game_sites if sites is None else sites):
        excl.update(range(a, a + len(new)))
    md = []
    for b in range(8):
        base = {5: 0x4000, 2: 0x8000}.get(b, 0xC000)
        ob, pb = o_mem.bank(b), p_mem.bank(b)
        if ob == pb:
            continue
        for i in range(16384):
            if ob[i] != pb[i]:
                a = base + i if b in (5, 2) or b == (o7 & 7) else None
                if b == 5 and i < 0x1B00:
                    continue
                if a is not None and (a in excl or ret_sp - 64 <= a < ret_sp):
                    continue
                md.append((b, base + i))
    before = banks[5][:0x1B00]
    o_scr, p_scr = o_mem.bank(5)[:0x1B00], p_mem.bank(5)[:0x1B00]
    if kind == 'acopy':
        save = nx.hp[0x0400:0x0400 + 544]
        exp = bytearray(before)
        for r in range(17):
            for c in range(30):
                exp[0x18C1 - 0x0000 + 32 * r + c - 0x0000] = save[32 * r + c] | 64
        sd = [i for i in range(0x1B00) if p_scr[i] != exp[i]]
    elif kind == 'obj' and not (nx.hp[0x000D] | nx.hp[0x000E] << 8):
        sd = [i for i in range(0x1B00) if p_scr[i] != o_scr[i]]       # no slot: the game draws it on the ULA
    else:
        sd = [i for i in range(0x1B00) if p_scr[i] != before[i]]
    if p_mem.romw:
        bad('alt ROM written (%s)!' % kind, pc)
    if rd or md or sd:
        bad('%s MISMATCH!' % kind, ('%04X' % pc, 'regs', rd[:6], 'mem', [(b, '%04X' % a) for b, a in md[:6]],
                                   'screen', ['%04X' % (0x4000 + i) for i in sd[:6]]))
    else:
        stats[kind + ' ok'] += 1
    if model.nr.get(7, 0) & 3 != speed:
        bad('%s exit speed!' % kind, (speed, model.nr.get(7)))
    if PR[26] != OR[26]:
        bad('%s IFF!' % kind, (OR[26], PR[26]))
    if p_mem.mmu[2:6] != [10, 11, 4, 5]:
        bad('%s slots 2-5 left mapped!' % kind, p_mem.mmu)
    # sprites
    if kind == 'plot':
        layer = sprite_layer(nx, range(PSPR, PSPR + 6))
        draws = _rd(banks, o7, 0x8882) == 0 and _rd(banks, o7, 38860) != 254
        if draws:
            n = _drawn_check(layer, before, o_scr, 15)
            if n or not layer and any(o_scr[i] != before[i] for i in range(0x1800)):
                bad('player sprite pixels!', ('%04X' % pc, n, len(layer)))
            else:
                stats['player sprite pictures'] += 1
        elif layer:
            bad('player shown while the plot draws nothing!', pc)
    elif kind == 'isr':
        if pend0:
            if sprite_layer(nx, range(PSPR, PSPR + 6)):
                bad('player still shown after an erase with no plot!', pc)
            else:
                stats['player hidden after an erase'] += 1
        stats['isr events'] += 1
        figs = [('player', range(PSPR, PSPR + 6))]   # every figure shown is still drawn in the original (objects sampled)
        if stats['isr events'] % STALE_EVERY == 0:
            figs += [('object', range(6 * k, 6 * k + 6)) for k in range(NSLOT) if k != nx.busy]
        if True:
            pl = sprite_layer(nx, range(PSPR, PSPR + 6))    # what Seymour covers (drawn over it in both) is not asked
            for name, spr in figs:
                ink = [p for p, (pal, v) in sprite_layer(nx, spr).items() if v == 1 and (name == 'player' or p not in pl)]
                if ink:
                    on = sum(before[_scr(x, y) - 0x4000] >> (7 - (x & 7)) & 1 for x, y in ink)
                    if on * 2 < len(ink):
                        k = spr[0] // 6
                        e = nx.hp[0x10 + 8 * k:0x18 + 8 * k] if name == 'object' else b''
                        bad('stale %s sprite (%d of %d ink pixels in the original)!' % (name, on, len(ink)),
                            ('%04X' % pc, 'object %02X%02X frame %d x %d y %d' % (e[1], e[0], e[2], e[4], e[5])
                             if e else '', 'isr event %d' % stats['isr events']))
                    else:
                        stats['figures still drawn (sampled)'] += 1
    elif kind == 'obj':
        slot = nx.hp[0x000D] | nx.hp[0x000E] << 8
        nx.busy = (slot - 0x6010) // 8 if slot else None
        if slot:
            k = (slot - 0x6010) // 8
            layer = sprite_layer(nx, range(6 * k, 6 * k + 6))
            col = _rd(banks, o7, 34842)
            pal = (col & 7) | (8 if col & 0x40 else 0)
            if _rd(banks, o7, 34844):
                stats['object XOR draws'] += 1
                if layer:
                    on = sum(o_scr[_scr(x, y) - 0x4000] >> (7 - (x & 7)) & 1 for (x, y), (p_, v) in layer.items()
                             if v == 1)
                    if on * 2 < sum(1 for v in layer.values() if v[1] == 1):
                        bad('object shown after its XOR erase!', ('%04X' % pc, _rd(banks, o7, 34846)))
            else:
                n = _drawn_check(layer, before, o_scr, pal)
                if n:
                    bad('object sprite pixels!', ('%04X' % pc, n, len(layer), _rd(banks, o7, 34846)))
                else:
                    stats['object sprite pictures'] += 1
        else:
            stats['object without a slot (ULA)'] += 1
    elif kind == 'clear':
        if any(nx.attrs[n][3] & 0x80 for n in range(6 * NSLOT)):
            bad('object shown after the room clear!', pc)
    elif kind == 'char':                            # the box or text character about to cover what is under it
        cell = _char_cell(banks, o7, regs[0])
        lay1 = sprite_layer(nx, range(128))

        def out(lay):
            return {p: v for p, v in lay.items() if not (cell and cell[0] <= p[0] < cell[1] and cell[2] <= p[1] < cell[3])}
        under = len(lay1) - len(out(lay1))
        if under:
            bad('sprite shown under a box character!', ('%04X' % pc, 'char %02X' % regs[0], cell, under))
        if out(lay0) != out(lay1):
            bad('sprite pixels changed outside the character!', ('%04X' % pc, 'char %02X' % regs[0], cell))
        n = len(lay0) - len(out(lay0))
        if n:
            stats['characters over a figure'] += 1
            stats['figure pixels taken out under characters'] += n
        ret = _rd(banks, o7, sp) | _rd(banks, o7, sp + 1) << 8      # the original on to the print routine's return
        if regs[0] >= 0x20:
            run_to(o_sim, ret, sp + 2)
        drawn = _changed_pixels(before, o_mem.bank(5)[:0x1800]) if regs[0] >= 0x20 else []
        if any(not (cell and cell[0] <= x < cell[1] and cell[2] <= y < cell[3]) for x, y in drawn):
            bad('the original drew outside the character cell!', ('%04X' % pc, 'char %02X' % regs[0], cell,
                                                                  drawn[:3]))
        elif drawn:
            stats['characters drawn inside their cell'] += 1
    return o_mem, p_mem


# ---------------------------------------------------------------------------------------------
# Unit cases (what the recording does not reach), negative controls, the clock matrix
# ---------------------------------------------------------------------------------------------

def _run_case(patch, st, speed=0, iff=None, hp_edit=None, poke=None, attrs_shown=False):
    kind, banks, regs, o7, (hp, attrs, pattern, shadow) = st
    nx = Next(patch)
    nx.hp[:] = hp
    nx.attrs = [list(a) for a in attrs]
    nx.pattern[:] = pattern
    nx.shadow[:] = shadow
    if attrs_shown:
        for n in range(128):
            nx.attrs[n] = [40, 60, 0xF0, 0xC0, 0x80]
        for k in range(NSLOT):
            nx.hp[0x10 + 8 * k + 7] |= 0x81
    if hp_edit:
        hp_edit(nx.hp)
    regs = list(regs)
    if iff is not None:
        regs[26] = iff
    banks = [bytearray(b) for b in banks]
    for a, v in (poke or {}).items():
        b = 5 if a < 0x8000 else 2 if a < 0xC000 else o7 & 7
        banks[b][a & 0x3FFF] = v
    stats, ex = collections.Counter(), []

    def bad(k, info):
        stats[k] += 1
        ex.append((k, info))
    event(patch, kind, [bytes(b) for b in banks], regs, o7, nx, stats, bad, speed)
    return stats, ex, nx


def installer_case(patch, st, break_site=None, options=()):
    """t_inst2 from an in-game state (the game's code as unpacked): every site written and INSTALLED = 1; with one
    site's byte changed: nothing written and INSTALLED = 0. -> problems."""
    kind, banks, regs, o7, _ = st
    banks = [bytearray(b) for b in banks]
    for a, old, op, sym in GAME_SITES:          # the original bytes back (the state is the original game's)
        o = bytes.fromhex(old)
        banks[2 if a >= 0x8000 else 5][a & 0x3FFF:(a & 0x3FFF) + len(o)] = o
    if break_site is not None:
        banks[2][break_site & 0x3FFF] ^= 0xFF
    nx = Next(patch)
    for o in options:
        nx.hp[0xF0 + OPTIONS.index(o)] = 1
    for o in CHEATS:                            # the cheat bytes as the game has them
        a, old = CHEATS[o][:2]
        banks[2 if a < 0xC000 else 0][a & 0x3FFF] = old
    regs = list(regs)
    regs[12] = 0x87F6
    regs[24] = patch.syms['t_inst2']
    sim, model, mem = _patched_machine(patch, [bytes(b) for b in banks], regs, 0x10, nx, sites=[])
    run_to(sim, PLACED, 0x87F6)
    probs = []
    sites = [] if 'orig' in options else patch.game_sites
    for o in CHEATS:
        a, old, new = CHEATS[o][:3]
        if mem[a] != (new if o in options else old):
            probs.append('cheat %s: %02X' % (o, mem[a]))
    for a, old, new in sites:
        cur = bytes(mem[a + k] for k in range(len(new)))
        want = old if break_site is not None else new
        if a == break_site:
            continue
        if cur != want:
            probs.append('%04X %s' % (a, cur.hex()))
    if nx.hp[3] != (0 if break_site is not None or 'orig' in options else 1):
        probs.append('INSTALLED %d' % nx.hp[3])
    return probs


def unit_tests(patch, states):
    """From states the recording reached: every hook at the four CPU speeds and with interrupts on and off; an object
    with no slot free (drawn on the ULA as the original); an XOR draw of an object not shown (shown); the room clear
    with every sprite shown; the installer with every site as expected and with one site changed."""
    c = collections.Counter()
    for st in states:
        for sp in range(4):
            stats, ex, _ = _run_case(patch, st, speed=sp, iff=(sp & 1))
            c['%s at %d MHz%s' % (st[0], (3.5, 7, 14, 28)[sp] if sp < 3 else 28,
                                  ' FAIL!' if any(k.endswith('!') for k in stats) else ' ok')] += 1
            if any(k.endswith('!') for k in stats) and c['  example'] < 3:
                c['  example'] += 1
                c['  %s speed %d: %s' % (st[0], sp, ex[:2])] += 1
    objs = [s for s in states if s[0] == 'obj']
    for st in objs[:4]:
        def full(hp):
            for k in range(NSLOT):
                e = 0x10 + 8 * k
                hp[e:e + 8] = bytes([k + 1, 0x95, 0, 0, 0, 0, 0, 0x80])
        stats, ex, nx = _run_case(patch, st, hp_edit=full)
        okk = stats['object without a slot (ULA)'] and not any(k.endswith('!') for k in stats)
        c['object with no slot free%s' % ('' if okk else ' FAIL!')] += 1
        stats, ex, nx = _run_case(patch, st, poke={34844: 8}, hp_edit=lambda hp: hp.__setitem__(slice(0x10, 0x58),
                                                                                                bytes(72)))
        slot = nx.hp[0x0D] | nx.hp[0x0E] << 8
        shown = slot and sprite_layer(nx, range(6 * ((slot - 0x6010) // 8), 6 * ((slot - 0x6010) // 8) + 6))
        c['object XOR draw when not shown -> shown%s' % ('' if shown else ' FAIL!')] += 1
    for st in [s for s in states if s[0] == 'clear'][:4]:
        stats, ex, nx = _run_case(patch, st, attrs_shown=True)
        c['room clear with every sprite shown%s' % (' FAIL!' if any(k.endswith('!') for k in stats) else '')] += 1
    if states:
        st = states[0]
        p = installer_case(patch, st)
        c['installer, sites as expected%s' % (' FAIL! %s' % p[:2] if p else '')] += 1
        p = installer_case(patch, st, break_site=0x9244)
        c['installer, one site changed%s' % (' FAIL! %s' % p[:2] if p else '')] += 1
        import itertools
        for r in range(1, len(OPTIONS) + 1):
            for combo in itertools.combinations(OPTIONS, r):
                p = installer_case(patch, st, options=combo)
                c['installer, options %s%s' % ('+'.join(combo), ' FAIL! %s' % p[:2] if p else '')] += 1
    return c


def _broken_rom(patch, sym, new, hp=False):
    q = copy.copy(patch)
    a = patch.syms[sym]
    if hp:
        h = bytearray(patch.hp)
        h[a - 0x6000:a - 0x6000 + len(new)] = new
        q.hp = bytes(h)
    else:
        page = bytearray(patch.page)
        page[a - 0x2000:a - 0x2000 + len(new)] = new
        q.page = bytes(page)
    return q


def negative_patches(patch):
    """Broken builds every verification must catch."""
    neg = []
    h = bytearray(patch.hp)                     # Seymour's pictures mirrored the wrong way
    for i in range(28):
        e = 0x0800 + 16 * i
        h[e:e + 8], h[e + 8:e + 16] = h[e + 8:e + 16], h[e:e + 8]
    q = copy.copy(patch)
    q.hp = bytes(h)
    neg.append(('player pictures mirrored the wrong way', q))
    neg.append(('erase never marks the hide', _broken_rom(patch, 't_erase.neg', b'\0\0\0')))
    s0 = patch.syms['t_isr.neg'] - 0x2000          # HK_OUT: NEXTREG 0x53,11 / POP AF / NEXTREG 7,A (the speed back)
    neg.append(('music-call hook leaves 28 MHz', _broken_rom(patch, 't_isr.neg', bytes(patch.page[s0:s0 + 5]) + b'\0\0\0')))
    neg.append(('object writes left on', _broken_rom(patch, 't_obj.neg', b'\0\0\0')))
    neg.append(('object colour fill left on the screen', _broken_rom(patch, 't_fill.neg', b'\0\0\0')))
    neg.append(('room clear leaves the objects', _broken_rom(patch, 'hp_clear.neg', b'\0\0\0', hp=True)))
    neg.append(('attribute copy with the objects\' colours', _broken_rom(patch, 'hp_copy.neg', b'\x21\x01\xA6', hp=True)))
    neg.append(('box characters leave the figures on (1.1)', _broken_rom(patch, 't_char.neg', b'\0\0\0')))
    return neg


def negatives(patch, states, rzx_paths, stop=3000):
    """-> [(name, caught by)]: each broken build on the first frames of each recording in turn (until one catches it)
    and on the unit states."""
    out = []
    for name, q in negative_patches(patch):
        by = []
        for r in ([rzx_paths] if isinstance(rzx_paths, str) else rzx_paths):
            c = verify(q, r, stop=stop)[0]
            by = [k for k in c if k.endswith('!')]
            if by:
                break
        if not by:
            u = unit_tests(q, states)
            by = [k for k in u if 'FAIL!' in k]
        out.append((name, by[:2]))
    return out


# ---------------------------------------------------------------------------------------------
# auto
# ---------------------------------------------------------------------------------------------

def inputs(z80):
    d = os.path.dirname(os.path.abspath(z80))
    tzx = open(os.path.join(d, TZX), 'rb').read()
    if _md5(tzx) != TZX_MD5:
        raise ValueError('%s: not the TOSEC file (MD5 %s)' % (TZX, _md5(tzx)))
    loaded = os.path.join(d, LOADED)
    if _md5(open(loaded, 'rb').read()) != LOADED_MD5:
        raise ValueError('%s differs' % LOADED)
    return d, tape_blocks(tzx), loaded


def loading_nex(nex, screen):
    head = bytearray(nex[:512])
    if head[10] != 0 or len(screen) != 6912:
        raise ValueError('expected a NEX without a screen and a 6,912-byte picture')
    head[10] = 2
    return bytes(head) + screen + nex[512:]


def auto(a, z80, name, out, say):
    from . import runchecks
    say('Game      : %s' % name)
    say('Engine    : seymour (packed tape: alt ROM feeder + installer; Seymour and the objects as sprites)')
    if _md5(open(z80, 'rb').read()) != START_MD5:
        raise ValueError('start state: expected seymour-start.z80 (MD5 %s)' % START_MD5)
    d, blocks, loaded = inputs(z80)
    banks, regs, o7 = game_state(loaded)
    atlas = build_atlas(banks, regs, o7)
    say('Atlas     : %d entries (Seymour 56, objects %d), %d pages, %d bytes of patterns; skipped (over 6 sprites): %s' % (
        len(atlas[0]) // 8, len(atlas[0]) // 8 - 56, len(atlas[1]), sum(len(x) for x in atlas[1].values()),
        build_atlas.skipped or 'none'))
    ok = True
    built = {}
    for label, plain, fn in (('Plain', True, name + '.nex'), ('Sprites', False, name + '_sprites.nex')):
        path = os.path.join(out, fn)
        patch, conv = build(z80, path, blocks, atlas, plain=plain)
        bad, _ = boot_check(path, z80, patch, (conv[1], conv[1] + len(conv[2])))
        ok = ok and not bad
        built[label] = (patch, path)
        say('%-10s: %s  %s  boot %s (tail 0x%04X, %d bytes)' % (label, fn, _md5(open(path, 'rb').read()),
                                                               'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200],
                                                               conv[1], len(conv[2])))
    patch, spr = built['Sprites']
    scr = os.path.join(d, SCREEN)
    if os.path.exists(scr):
        sb = open(scr, 'rb').read()
        if _md5(sb) != SCREEN_MD5:
            raise ValueError('%s differs' % SCREEN)
        lpath = os.path.join(out, name + '_sprites_loading.nex')
        open(lpath, 'wb').write(loading_nex(open(spr, 'rb').read(), sb))
        say('Loading   : %s  %s (the game\'s loading picture in the NEX header)' % (
            os.path.basename(lpath), _md5(open(lpath, 'rb').read())))
        for o in OPTIONS:                        # the .nxc's toggles: one hook-page byte each
            vp = os.path.join(out, '%s_sprites_loading_%s.nex' % (name, o))
            tmp = vp + '.tmp'
            q, conv = build(z80, tmp, blocks, atlas, options=(o,))
            open(vp, 'wb').write(loading_nex(open(tmp, 'rb').read(), sb))
            os.remove(tmp)
            diff = sum(1 for x, y in zip(open(vp, 'rb').read(), open(lpath, 'rb').read()) if x != y)
            say('Option    : %s  %s (%s; %d byte differs from the default)' % (
                os.path.basename(vp), _md5(open(vp, 'rb').read()), o, diff))
            ok = ok and diff == 1
    json.dump(DECISIONS, open(os.path.join(out, name + '_decisions.json'), 'w'))
    ts = os.path.join(out, name + '_tape_start.z80')     # the .nxc's start: the delivery in it (three layers)
    tape_start(z80, ts)
    say('Tape start: %s  %s  (seymour-start.z80 + the feeder at 0x%04X, JP over LD-BYTES at 0x8000)' % (
        os.path.basename(ts), _md5(open(ts, 'rb').read()), FEED))
    dl = delivery_tests(ts, [os.path.join(d, TZX)])
    ok = ok and not any(k.endswith('!') for k in dl)
    say('Delivery  : %s' % ', '.join('%s %d' % kv for kv in sorted(dl.items())))
    json.dump({'tape': {'start': os.path.basename(ts), 'tape_banks': list(TAPE_BANKS)}},
              open(os.path.join(out, name + '_tape_outputs.json'), 'w'), indent=1)
    a.no_nxc = True                              # the .nxc is a tape target: make_nxc (games/seymour.md)
    if getattr(a, 'decisions', None):
        say('Result    : %s (rebuild, no verification)' % ('PASSED' if ok else 'FAILED'))
        return ok
    states = []
    for r in a.rzx or []:
        for label in ('Plain', 'Sprites'):
            p, path = built[label]
            bad, cnt = loader_check(path, p, r)
            ok = ok and not bad
            say('Loader    : %s: boot -> fed tape loader -> unpack -> copy into place -> sites: %s %s' % (
                label, 'all 131,072 RAM bytes and every register but R as the recording at 0x%04X' % PLACED
                if not bad else 'DIFFERS', bad[:3] if bad else ''))
        c, ex, st = verify(patch, r, stop=getattr(a, 'quick', None), collect=6)
        states += st
        c = collections.Counter({k: v for k, v in c.items() if not k.startswith(('collected ', 'seen '))})
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        miss = [k for k in ('plot ok', 'erase ok', 'isr ok', 'obj ok', 'fill ok', 'objs ok', 'acopy ok', 'clear ok',
                            'char ok', 'player sprite pictures', 'object sprite pictures') if not c[k]]
        if miss:
            fails['never reached: ' + ', '.join(miss)] = 1
        ok = ok and not fails
        runchecks.measured(runchecks.RUN, 'events_' + os.path.basename(r), sum(v for k, v in c.items()
                                                                             if k.endswith(' ok')), len(fails))
        say('Verify    : %s  %s -> %s' % (os.path.basename(r), ', '.join('%s %d' % kv for kv in sorted(c.items())
                                                                         if not kv[0].startswith('collected')),
                                         'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for e in ex[:6]:
            say('            %s' % str(e)[:200])
    if a.rzx:                                   # ROM paths from the game's copy into place on (the loader prefix is the
        import glob                             # feeder's, proven by loader_check with and without NEXLOAD)
        from . import nextboot
        for label in ('Plain', 'Sprites'):
            p, path = built[label]
            st0 = nextboot.boot(path, PLACED, limit=200_000_000, nexload=False)
            st1 = nextboot.boot(path, PLACED, limit=200_000_000, nexload=True)
            same = all(st_page(st0, n) == st_page(st1, n) for n in range(16)) and \
                list(st0['R'])[:24] == list(st1['R'])[:24]
            ok = ok and same
            say('Boot      : %s to 0x%04X with and without NEXLOAD\'s printer buffer: %s' % (
                label, PLACED, 'the same RAM and registers' if same else 'DIFFERENT!'))
        nexes = sorted(glob.glob(os.path.join(out, '*.nex')))
        res = nextboot.rom_paths(nexes, a.rzx, stop=getattr(a, 'quick', None), z80=z80, start_pc=PLACED)
        rst, why, cov = runchecks.rom_paths(res, a.rzx, nexes)
        runchecks.add(runchecks.RUN, 'rom_paths', rst, why, coverage=cov)
        ok = ok and rst == 'pass'
        say('ROM paths : from 0x%04X (start_pc): %s %s' % (PLACED, rst, why[:200]))
    if a.rzx and states:
        u = unit_tests(patch, states)
        uf = [k for k in u if 'FAIL!' in k]
        ok = ok and not uf
        say('Unit      : %s -> %s' % (', '.join('%s %d' % kv for kv in sorted(u.items()) if not kv[0].startswith('  ')),
                                     'PASS' if not uf else 'FAILED %s' % uf))
        neg = negatives(patch, states, a.rzx)
        caught = sum(1 for n, by in neg if by)
        ok = ok and caught == len(neg)
        for n, by in neg:                       # the broken build's own counters: worded so the report holds no MISMATCH
            by = [k.replace('MISMATCH', 'difference').replace(' FAIL!', ' caught') for k in by]     # (a passing run)
            say('Negative  : %s -> %s' % (n, 'DETECTED (%s)' % ', '.join(by) if by else 'NOT DETECTED!'))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok


# ---------------------------------------------------------------------------------------------
# The .nxc (a tape target: docs/NXC_PATCHES.md 2)
# ---------------------------------------------------------------------------------------------

PATCH_VERSION = '1.2'           # 1.2: t_char (no figure over the speech bubbles); 1.1: the feeder in the start (the fix
                                # off runs without a tape); 1.0: t_feed in SIT1
TOGGLES = (('Original graphics', 'orig', False), ('Infinite lives', 'lives', True), ('Infinite energy', 'energy', True))


def _fix_off_z80(got):
    """What original_with_pokes returns for the fix off, as the start's .z80: it is that file, or, for a 128K start with
    banks above 7 and room for the tail, the plain .nex, whose banks 0-7 and header (in the stub's bank) make the .z80 again."""
    if got[:8] != b'NextV1.2':
        return got
    from . import nxc
    banks = nxc.nex_banks(got)
    return nxc.start_snapshot(bytes(banks[got[139]][nxc.PLAIN_STUB_HEAD:][:nxc.START_SIZE]), banks)


def make_nxc(ref_dir, build_dir, name, out, proof=None, patch_by=None):
    """GAME.nxc from the auto outputs (the loading build and its option variants) and the player's TZX: TAP1 from the
    tape start (tape_start: the loader entry with the feeder; the fix off runs from it alone, delivery_tests on what
    the .nxc writes with the fix off) with the tape's blocks as banks 16-20, the loading picture shown while patching
    (build_screen=nex), the options as toggles; every combination of options rebuilt and compared. -> (path, lines)."""
    import itertools
    from . import nxc, nxcout
    nxc.ZX0_DIR = nxcout.zx0_dir()
    tzx = os.path.join(ref_dir, TZX)
    start = [x for x in (os.path.join(ref_dir, n) for n in ('seymour-start.z80', 'seymour.z80'))
             if os.path.exists(x) and _md5(open(x, 'rb').read()) == START_MD5][0]
    base = os.path.join(build_dir, name + '_sprites_loading.nex')
    game = open(tzx, 'rb').read()
    tstart = os.path.join(build_dir, name + '_tape_start.z80')   # the delivery in TAP1 (with the fix on and off)
    tape_start(start, tstart)
    argv = ['make', base, tzx, '--start', tstart, '-o', out, '--file', TZX, '--title', 'Seymour Goes to Hollywood',
            '--publisher', 'Code Masters, 1991', '--patch-version', PATCH_VERSION, '--no-cap']
    for b in TAPE_BANKS:
        argv += ['--tape-bank', str(b)]
    if patch_by:
        argv += ['--patch-by', patch_by]
    n = 0
    for label, o, logic in TOGGLES:
        argv += ['--toggle-logic' if logic else '--toggle',
                 '%s=%s' % (label, os.path.join(build_dir, '%s_sprites_loading_%s.nex' % (name, o)))]
        if logic:
            n += 1
            argv += ['--proof', 'toggle_%d=%s' % (n, CHEATS[o][4] + '; checked in play on the original')]
    for k, v in (proof or {}).items():
        argv += ['--proof', '%s=%s' % (k, v)]
    lines = nxcout.run_make(nxc, argv)
    f = nxc.set_field(open(out, 'rb').read(), game, 'build_screen', 'nex')
    open(out, 'wb').write(f)
    if nxc.apply(f, game=game) != open(base, 'rb').read():
        raise ValueError('the .nxc does not rebuild the default build')
    checked = []
    off = _fix_off_z80(nxc.original_with_pokes(f, game, []))                    # the clash fix off: TAP1 alone
    have = nxc.game_snapshot(nxc.check_key(f, game), game).banks
    if off != open(tstart, 'rb').read() or any(bytes(have[b]) != v for b, v in tape_banks(tape_blocks(game)).items()):
        raise ValueError('the .nxc with the fix off is not the tape start and the five blocks')
    dl = delivery_tests(off, [tzx])
    if any(k.endswith('!') for k in dl):
        raise ValueError('the .nxc with the fix off: %s' % dict(dl))
    checked.append('fix off: %s' % ', '.join('%s %d' % kv for kv in sorted(dl.items())))
    blocks = tape_blocks(game)
    loaded = os.path.join(ref_dir, LOADED)
    atlas = build_atlas(*game_state(loaded))
    sb = open(os.path.join(ref_dir, SCREEN), 'rb').read()
    for r in range(1, len(TOGGLES) + 1):
        for combo in itertools.combinations(TOGGLES, r):
            tmp = out + '.tmp.nex'
            build(start, tmp, blocks, atlas, options=tuple(o for _, o, _ in combo))
            want = loading_nex(open(tmp, 'rb').read(), sb)
            os.remove(tmp)
            got = nxc.apply(f, game=game, toggles=[label for label, _, _ in combo])
            if got != want:
                raise ValueError('options %s: the .nxc does not rebuild their build' % [c[1] for c in combo])
            checked.append('+'.join(c[1] for c in combo))
    return out, lines, checked


if __name__ == '__main__':
    import sys
    if len(sys.argv) >= 5 and sys.argv[1] == 'nxc':
        path, lines, checked = make_nxc(sys.argv[2], sys.argv[3], 'seymour', sys.argv[4],
                                        patch_by=sys.argv[5] if len(sys.argv) > 5 else None)
        print('\n'.join(l for l in lines if l.strip())[-2000:])
        print('combinations rebuilt exactly: %s' % ', '.join(checked))
    else:
        print('python -m nexclash.seymour nxc REFERENCE_DIR BUILD_DIR OUT.nxc [PATCH_BY]')
