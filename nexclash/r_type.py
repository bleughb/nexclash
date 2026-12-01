"""R-Type (Electric Dreams, 1988, 128K): Layer 2 scroll, hardware sprites and glide (engine 'r_type').

The game's own logic runs unchanged. Hooks (asm/r_type_hooks.asm) take over the display: the play area scrolls on
Layer 2, the figures the game plots become hardware sprites painted from colour tables, the ship glides between the
game's 4-pixel steps, and level 3's battleship is a tilemap. See games/r_type.md.

Nothing copied from the game is stored here. The level graphics are unpacked at build time from the player's snapshot
by the game's own unpacker (run in the simulator); docs/profiles/r_type_catalogue.json.gz holds only where each
graphic is (level, address, ink, geometry), never its bytes. The tape's loading screen is a side input beside the
snapshot, checked by MD5.
"""
import gzip
import hashlib
import json
import os
from pathlib import Path

from . import hooklib, simpool, z80tonex as Z

ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / 'docs' / 'profiles' / 'r_type.json'
CATALOGUE = ROOT / 'docs' / 'profiles' / 'r_type_catalogue.json.gz'
BEHIND = ROOT / 'docs' / 'profiles' / 'r_type_behind.json'
SOURCE_MD5 = '5a2179b4006d7888a1f7f821a4316bf5'      # Rtype.z80, the 128K snapshot the build is made from
DECODED_SHA256 = 'b70b5d3e4cb8b022190cb8fdbcb65e071925764914b1eb0d69b39482fac9aeb2'
UNPACK_LEVELS = [49, 50, 51, 52, 53, 54, 55, 56, 49]  # the level digits the loader asks for: 1-8, then 1 again
UNPACK_IX = 0xC4AE
PUBLISHER = 'Electric Dreams, 1988'
CMP = tuple(hooklib.CMP_R)
VERIFIED = False                                      # emulator evidence only; the simulator proof is a later stage


def load_profile():
    return json.loads(PROFILE.read_text())


def is_r_type(snap):
    """The 128K game at its display code: zt.Z80Snapshot (banks) or skoolkit's Snapshot (memory)."""
    sig = load_profile()['signature']
    banks = getattr(snap, 'banks', None)
    try:
        if banks is None:
            if getattr(snap, 'machine', '48K') == '48K':
                return False
            return all(bytes(snap.memory[int(a, 16):int(a, 16) + len(v) // 2]) == bytes.fromhex(v) for a, v in sig.items())
        if not getattr(snap, 'is128', False):
            return False
        return all(bytes(banks[2][int(a, 16) - 0x8000:int(a, 16) - 0x8000 + len(v) // 2]) == bytes.fromhex(v)
                   if int(a, 16) < 0xC000 else
                   bytes(banks[0][int(a, 16) - 0xC000:int(a, 16) - 0xC000 + len(v) // 2]) == bytes.fromhex(v)
                   for a, v in sig.items())
    except (KeyError, TypeError, IndexError):
        return False


# ---------------------------------------------------------------- level graphics, by the game's own unpacker

class Memory:
    """64K view over the snapshot's 8 banks (8K pages) with an MMU, ROM in pages 255; extra: {Next bank: 16K} more."""
    def __init__(self, banks, extra=None):
        from skoolkit import ROM128
        self.pages = {2 * i + j: bytearray(b[8192 * j:8192 * (j + 1)]) for i, b in enumerate(banks) for j in (0, 1)}
        for b, d in (extra or {}).items():
            self.pages[2 * b], self.pages[2 * b + 1] = bytearray(d[:8192]), bytearray(d[8192:16384])
        self.rom = Path(ROM128[1]).read_bytes()
        self.mmu = [255, 255, 10, 11, 4, 5, 0, 1]

    def __len__(self):
        return 65536

    def __getitem__(self, a):
        if isinstance(a, slice):
            return [self[i] for i in range(*a.indices(65536))]
        p = self.mmu[a >> 13]
        return self.rom[a] if p == 255 else self.pages[p][a & 8191]

    def __setitem__(self, a, v):
        p = self.mmu[a >> 13]
        if p != 255:
            self.pages[p][a & 8191] = v


class Model(hooklib.NextModel):
    def nextreg(self, n, v):
        super().nextreg(n, v)
        if 0x50 <= n <= 0x57:
            self.sim.memory.mmu[n - 0x50] = v

    def write_port(self, regs, port, value, *args):
        if port & 0x8002 == 0:
            self.sim.memory.mmu[6] = (value & 7) * 2
            self.sim.memory.mmu[7] = (value & 7) * 2 + 1
        return super().write_port(regs, port, value, *args)

    def read_port(self, regs, port):
        if port == 0x243B:
            return self.sel
        if port == 0x253B and 0x50 <= self.sel <= 0x57:
            return self.sim.memory.mmu[self.sel - 0x50]
        if port & 1 == 0:
            return 0xFF
        return super().read_port(regs, port)


def _until(sim, pc, limit):
    for _ in range(limit):
        if sim.registers[24] == pc:
            return
        sim.opcodes[sim.memory[sim.registers[24]]]()
    raise RuntimeError('unpacker did not return (PC %04X)' % sim.registers[24])


def unpack(snap, level, previous=None):
    """The game's level unpacker (8F31..8F4E) for level digit `level`, as its loader calls it. -> (64K image with
    the gameplay bank 0 at C000, the 8 banks after it)."""
    from .dizzy6 import _rw_simulator
    mem = Memory(previous or [bytes(snap.banks[i]) for i in range(8)])
    mem[0x600D] = level                 # the loader's filename digit, written by its low-IX call
    mem[0x719C] = level
    regs = [0] * 30
    regs[8:10] = [UNPACK_IX >> 8, UNPACK_IX & 255]
    regs[12] = 0xF000
    regs[24] = 0x8F31
    sim = simpool.machine(_rw_simulator(), mem, regs, slot='r_type-unpack')
    Model(sim, speed=0)
    _until(sim, 0x8F4E, 10000000)
    mem.mmu[6:] = [0, 1]                # the caller restores 7FFD = 10: gameplay bank 0 at C000
    return bytes(mem[a] for a in range(65536)), [bytes(mem.pages[2 * i]) + bytes(mem.pages[2 * i + 1]) for i in range(8)]


_IMAGES = {}


def images(snap):
    """[the snapshot's 64K, then each UNPACK_LEVELS level unpacked]: 10 images (cached per snapshot). A tape start
    (tape_start: snap.levels, the tape's 8 level blocks) has no unpacker: each level is its block loaded at C4AE over
    the image before, as the tape game loads it (tape_images)."""
    levels = getattr(snap, 'levels', None)
    key = hashlib.md5(b''.join(bytes(snap.banks[i]) for i in range(8)) + b''.join(levels or ())).hexdigest()
    if key not in _IMAGES:
        out = [bytes(snap.read(a) or 0 for a in range(65536))]
        if levels:
            out = tape_images(out[0], levels)
        else:
            prev = None
            for lv in UNPACK_LEVELS:
                data, prev = unpack(snap, lv, prev)
                out.append(data)
        if hashlib.sha256(b''.join(out)).hexdigest() != (TAPE_DECODED_SHA256 if levels else DECODED_SHA256):
            raise ValueError('the unpacked levels differ from the original game (not the R-Type snapshot this build knows)')
        _IMAGES[key] = out
    return _IMAGES[key]


def tape_images(first, levels):
    """[first, then per UNPACK_LEVELS digit: the image before with the loader's digit at 600D / 719C and level n's
    block at C4AE]: what the tape game holds after each level load (only the block's bytes change, so a shorter level
    leaves the longer one's tail; the second level 1 is all of level 1)."""
    out, cur = [bytes(first)], bytearray(first)
    for digit in UNPACK_LEVELS:
        block = levels[digit - 0x31]
        cur[0x600D] = cur[0x719C] = digit
        cur[UNPACK_IX:UNPACK_IX + len(block)] = block
        out.append(bytes(cur))
    return out


def image_of(level):
    """Which images() entry a corpus level byte's graphics are read from (0x30 = text, 0x39 = level 9 (the 8th unpack))."""
    return {0x30: 0, 0x39: 8}.get(level, level - 0x30)


# ---------------------------------------------------------------- the figure corpus, without graphics

def catalogue_from(corpus):
    """The corpus (capture_assets / normalize_assets output) -> the committed catalogue: cells keep level, address
    and ink only; plots point at cells by index. Run by the maintainer from the intake corpus."""
    cells = list(corpus['cells'])
    index = {k: i for i, k in enumerate(cells)}
    return {'schema': 1, 'game': 'r_type',
            'note': 'R-Type figure geometry (games/r_type.md): per cell level byte, graphics address, ink; the attribute '
                    'and bits are read from the player\'s snapshot (images()), never stored here.',
            'levels': corpus['levels'], 'normalization': corpus['normalization'],
            'cells': [[c['level'], c['address'], c['ink']] for c in corpus['cells'].values()],
            'plots': [[k, p['level'], p['address'], p['w'], p['h'], [[x, y, index[c]] for x, y, c in p['cells']]]
                      for k, p in corpus['plots'].items()],
            'figures': corpus['figures']}


def corpus(snap, catalogue=None):
    """The figure corpus as the colour build reads it, cells' attribute and bits from the snapshot's levels."""
    cat = catalogue or json.loads(gzip.decompress(CATALOGUE.read_bytes()))
    imgs = images(snap)
    cells, keys = {}, []
    for lv, addr, ink in cat['cells']:
        im = imgs[image_of(lv)]
        bits = list(im[addr + 1:addr + 9])
        k = '%02x:%04x:%x:%s' % (lv, addr, ink, bytes(bits).hex())
        cells[k] = {'level': lv, 'address': addr, 'ink': ink, 'attribute': im[addr], 'bits': bits}
        keys.append(k)
    plots = {k: {'level': lv, 'address': addr, 'w': w, 'h': h, 'cells': [[x, y, keys[i]] for x, y, i in cl]}
             for k, lv, addr, w, h, cl in cat['plots']}
    return {'levels': cat['levels'], 'normalization': cat['normalization'], 'cells': cells, 'plots': plots,
            'figures': cat['figures']}


def catalogue_md5():
    return hashlib.md5(CATALOGUE.read_bytes()).hexdigest()


# ---------------------------------------------------------------- the snapshot the colour tools read

_SOURCE = None


def set_source(z80):
    """The player's R-Type snapshot (path or zt.Z80Snapshot) for corpus() / the colour tools."""
    global _SOURCE
    snap = Z.Z80Snapshot(str(z80)) if isinstance(z80, (str, Path)) else z80
    if not is_r_type(snap):
        raise ValueError('not the R-Type 128K snapshot this engine knows')
    _SOURCE = snap
    return snap


def source():
    if _SOURCE is None:
        path = os.environ.get('NEXCLASH_R_TYPE_Z80')
        if not path:                            # else the reference copy, found as selftest finds it
            root = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
            for d in (os.environ.get('NEXCLASH_REFERENCE'), os.path.join(root, 'reference'),
                      os.path.join(root, '..', 'specnext', 'reference')):
                if d and os.path.isfile(os.path.join(d, 'r_type', 'Rtype.z80')):
                    path = os.path.join(d, 'r_type', 'Rtype.z80')
                    break
        if not path:
            raise ValueError('R-Type colour tools need the snapshot: set NEXCLASH_R_TYPE_Z80 to the .z80 '
                             '(or NEXCLASH_REFERENCE to specnext/reference)')
        set_source(path)
    return _SOURCE


# ---------------------------------------------------------------- side inputs (game data, never in this repo)

LOAD_SCREEN = 'r_type_loading.scr'            # the tape's 6,912-byte loading screen
LOAD_MD5 = 'acab5a1b9643d14c02284e057bc16854'
SHOWPIECE = 'r_type_showpiece.png'             # the owner's neon-glow 320x256 picture of the specification screen
SHOWPIECE_MD5 = '3023611302798e3bb5998fa42a77b2e3'
REVEAL_CALL = bytes.fromhex('7BFE9620053E09CD')   # spec_hold: ld a,e; cp 150; jr nz,+5; ld a,9; call g_call


def side_input(z80, name, md5):
    """A file beside the snapshot, or None. A different file under that name is refused."""
    path = Path(z80).resolve().parent / name
    if not path.is_file():
        return None
    if hashlib.md5(path.read_bytes()).hexdigest() != md5:
        raise ValueError('%s is not the expected file (MD5 %s)' % (name, md5))
    return path


# ---------------------------------------------------------------- the build

SLOT1_BANK = 24                 # hook page (bank 12 low half), slot 1 while the game runs
PACE = 4                        # 8690: the game's frame-count compare (original 3)
# The level unpack (8F40) writes 7FFD, which on the Next maps ROM over slots 0-1 and hides the hook page until
# something maps it back; its return (8F4E) jumps to a copy in 5C4C..5C59 (printer-buffer bytes the game never
# touches) that maps bank 24 back before EI.
RAMFIX = [(0x5C4C, None, '01fd7f3e10ed79ed9151%02x37fbc9' % SLOT1_BANK),
          (0x8F4E, '01fd7f', 'c34c5c')]
# FE03 without its tape prompts (REWIND SIDE 2, LOADING R TYPE LEVEL n, LOADED OK, STOP TAPE and their key
# waits). The 128K game unpacks each level from its own memory (8F1F), so the loads stay.
# The tape route's start carries NOTAPE (delivery: tape_start); NOLOGO is the build's own (SIT1).
NOTAPE = [(0xFE22, '200e', '180e'),            # JR NZ,FE32 -> JR FE32: no REWIND SIDE 2 + key
          (0xFE39, '0e01', '1820'),            # LD C,1 -> JR FE5B: no LOADING ... + key, no tape text
          (0xFE76, 'cdc5c2', '181000'),        # CALL C2C5 -> JR FE88: no level text
          (0xFE96, 'cd', 'c9')]                # CALL C2C5 -> RET: no LOADED OK, STOP TAPE + key
NOLOGO = [(0xFE16, 'cd4d8a', '000000')]        # CALL 8A4D -> nothing: the title plays the logo animation again
PROMPT_CODE = {0xC07F: 'text', 0xC081: 'text', 0xC2C5: 'line clear', 0xBF87: 'key wait'}   # what FE03's prompts call


def hooks():
    """{'code', 'glide', 'ship': bytes, 'syms': {name: address}} from the profile."""
    h = load_profile()['hooks']
    return {'code': bytes.fromhex(h['code']), 'glide': bytes.fromhex(h['glide']), 'ship': bytes.fromhex(h['ship']),
            'syms': {k: int(v, 16) if isinstance(v, str) else v for k, v in h['syms'].items()}}


def sites():
    """[(address, original bytes, opcode, hook symbol)] for every hook site."""
    return [(int(a, 16), bytes.fromhex(o), int(op, 16), lab) for a, o, op, lab in load_profile()['sites']]


def scenery_banks():
    """Banks 16-23: per level 1-8 the scenery see-through masks (r_type_masks): page 2n-2 of the bank pair = count +
    sorted 9-byte keys (attribute with the scenery bit, 8 bytes as drawn), next page the 8-byte masks in the same
    order (r_type_l2scroll.asm mask_find); key page 8190 = the level's first paint record (r_type_scenery)."""
    from . import r_type_masks as SM
    out, first = {}, 0
    for level, (table, stats) in sorted(SM.all_levels().items()):
        keys = sorted(table)
        assert len(keys) <= (8192 - 4) // 9 and len(keys) <= 1024, (level, len(keys))
        kp, mp = bytearray(8192), bytearray(8192)
        kp[0:2] = bytes([len(keys) & 255, len(keys) >> 8])
        kp[8190:8192] = bytes([first & 255, first >> 8])
        first += len(keys)
        for n, k in enumerate(keys):
            kp[2 + 9 * n:11 + 9 * n] = bytes([k[0]]) + bytes(k[1])
            mp[8 * n:8 * n + 8] = bytes(table[k])
        out[15 + level] = bytes(kp + mp)
    return out


def behind_flags():
    """Bank 13 low page: (level, graphic lo, hi) per figure drawn behind the scenery (docs/profiles/r_type_behind.json)."""
    out = bytearray()
    for f in json.loads(BEHIND.read_text())['flags']:
        if f['on']:
            g = int(f['graphic'], 16)
            out += bytes([int(f['level'], 0), g & 255, g >> 8])
    assert len(out) < 8192, 'too many behind-scenery flags'
    return bytes(out + bytes(8192 - len(out)))


class Plain:
    """The converter's patch interface; restores the snapshot's printer buffer (the converter's tail uses it)."""
    name = 'R-Type plain printer restoration'
    uses_printer_buffer = False
    hook_page_data = b''
    extra_banks = {}
    sites = []
    slot1 = None
    setup_call = Z.STUB_ORG + 0x1000
    stub_extra = b''

    def apply(self, snap):
        printer = bytes(snap.read(a) for a in range(0x5B00, 0x5C00))
        self.stub_extra = (b'\x21' + Z.w16(self.setup_call + 12) + b'\x11\x00\x5B'
                           + b'\x01\x00\x01\xED\xB0\xC9' + printer)
        assert len(self.stub_extra) == 268


class Patch(Plain):
    """The full build: hooks, colour tables, scenery masks, behind flags, glide, ship. showpiece=True adds RC1's
    start-up picture (r_type_showpiece.png beside the snapshot); the owner removed it on 2026-11-22."""
    name = 'R-Type Layer 2 scroll and sprites (not verified)'
    slot1 = (SLOT1_BANK, 0x3E00)
    notape = NOTAPE                     # written here; the tape route's start already has them

    def __init__(self, z80, colours=None, showpiece=False):
        from . import r_type_colour as RC
        snap = set_source(z80)
        h = hooks()
        self.syms = h['syms']
        self.hook_page_data = h['code']
        banks = {12: h['code']}
        cbanks, self.colour_info = RC.tables(RC.load_colours() if colours is None else colours)
        banks.update(cbanks)
        glide = h['glide']
        banks[13] = behind_flags() + bytes(0x100) + glide + bytes(8192 - 0x100 - len(glide))
        ship = h['ship']
        banks[63] = bytes(8192) + bytes(0x100) + ship + bytes(8192 - 0x100 - len(ship))
        banks.update(scenery_banks())
        self.showpiece = False
        if showpiece:
            src = side_input(z80, SHOWPIECE, SHOWPIECE_MD5)
            if src:
                from . import r_type_intro as I, r_type_showpiece as SP
                SP.SOURCE, SP.ORIGINAL = src, I.spec_image(snap)
                sp = SP.build()[0]
                cop = sp.pop(SP.COPPER_BANK)[:2049]     # mode byte, then the palette (glide page at 1800, COPPER_AT)
                banks.update(sp)
                b13 = bytearray(banks[13])
                b13[8192 + 0x17FF:8192 + 0x2000] = cop
                banks[13] = bytes(b13)
                self.showpiece = True
        if not self.showpiece:              # spec_hold: skip the reveal at 2 seconds (jr nz -> jr), the original screen only
            code = bytearray(banks[12])
            at = code.find(REVEAL_CALL)
            assert at >= 0 and code.find(REVEAL_CALL, at + 1) < 0, 'R-Type spec_hold reveal call'
            code[at + 3] = 0x18
            banks[12] = bytes(code)
        self.extra_banks = banks

    def apply(self, snap):
        super().apply(snap)
        backup = self.stub_extra[12:]
        setup = bytearray(self.stub_extra[:11] + Z.nextreg(0x51, SLOT1_BANK) + b'\xCD'
                          + Z.w16(self.syms['hook_setup']) + b'\xC9')
        setup[1:3] = Z.w16(self.setup_call + len(setup))
        self.stub_extra = bytes(setup) + backup

        def patch(addr, old, new):
            bank, base = (5, 0x4000) if addr < 0x8000 else (2, 0x8000) if addr < 0xC000 else (0, 0xC000)
            data = bytearray(snap.banks[bank])
            if old is not None:
                assert bytes(data[addr - base:addr - base + len(old)]) == old, 'R-Type site %04X' % addr
            data[addr - base:addr - base + len(new)] = new
            snap.banks[bank] = bytes(data)
        for addr, old, op, label in sites():
            patch(addr, old, bytes([op]) + Z.w16(self.syms[label]))
        patch(0x868F, bytes([0xFE, 3]), bytes([0xFE, PACE]))
        for addr, old, new in RAMFIX:
            patch(addr, old and bytes.fromhex(old), bytes.fromhex(new))
        for addr, old, new in self.notape + NOLOGO:
            patch(addr, bytes.fromhex(old), bytes.fromhex(new))


def build(z80, nex, colours=None, showpiece=False):
    """The game .nex (no intro, no loading screen). -> the Patch used."""
    p = Patch(z80, colours, showpiece)
    Z.convert(str(z80), str(nex), tail_req=0x5B00, force50=True, quiet=True, patch=p)
    return p


# ---------------------------------------------------------------- the tape route (games/r_type.md "Tape route")
# Rtype.z80 is a 128K conversion caught in a recording: its levels are packed in banks 1/3/4/6/7 with an unpacker
# no tape has, so a .nxc could only target that snapshot. The tape route builds from the tape's own 8 level blocks
# (the same bytes on every tape below, found by MD5): the start is Rtype.z80 with banks 1/3/4/6 = levels 1-4 and
# bank 7 zero, levels 5-8 in Next banks 58-61 (free: the build, Layer 2 48-57, the intro, the tilemap's bank 7
# page all elsewhere). The conversion's fetch (8F31) still answers the header load (600D = the wanted digit); its
# data load (8F40, the unpack_fast hook, back at 8F44) jumps at 8F44 to TAPE_FETCH: level n's pages at 0000, its
# block copied to IX (C4AE), return through 8F4E (RAMFIX: 7FFD = 10, hook page back, SCF, EI, RET). Only the block's
# bytes change, as when the original loads it from tape; the second level 1 is all of level 1 (owner decision).

TAPE_SETS = [['2d1e17efa08a303dc4bb783278f8cfd9'],                                     # Rtype.tap = [a2].tap
             ['9d87b903a12ebea32b575494ae1e275e', '123545eb9a7cce74379add94c06fe5e7'],  # MCM (ES) Side A + Side B .tzx
             ['d6139fbb3f7fb6f803b63c2f34a6a9da']]                                     # [+D multiload].tap
LEVEL_MD5 = ['9bca8d987a56d11fdce4b57997d148f5', '9335023dc9c548d732f0db932b9f4704', 'a22a7bddae71860d667342e624837d2e',
             '2040b066241fe131eaf9765aa7238de7', '4fc233f43d3f9d3439e65ef7ca2da3be', 'ad9dcbe215d0acf13e165a7744bef670',
             'f8a4112d25de5d682696091fb8dcf9b9', 'bccb300bed0f2bfbcdece94a79fba27e']   # each level block, flag and sum off
LEVEL_BANKS = (1, 3, 4, 6, 58, 59, 60, 61)      # level n in 16K bank LEVEL_BANKS[n-1] from offset 0
CONVERSION_BANKS = (1, 3, 4, 6, 7)              # the conversion's unpacker and packed levels: replaced
TAPE_DECODED_SHA256 = 'ea7052ea3072cd1133c3d666ac8559d74358285d2e9b9ad901d6b58cff0b7f0e'   # with the delivery (8F44, 5C5A, NOTAPE)
TAPE_FETCH = 0x5C5A                             # after RAMFIX's 5C4C code, in the printer-buffer bytes never accessed
TAPE_SITE = (0x8F44, '3e11ed', 'c3%02x%02x' % (TAPE_FETCH & 255, TAPE_FETCH >> 8))   # LD A,11; OUT -> JP TAPE_FETCH
TAPE_SCREEN_MD5 = LOAD_MD5                      # the SCREEN$ block, when the tape has one (not the +D multiload)


def fetch_code(levels, banks=LEVEL_BANKS):
    """TAPE_FETCH's bytes: DI; 7FFD = 10 (bank 0 at C000; on the Next ROM over 0000-3FFF); MMU0/1 = level n's pages
    (n = (719C) - '1'); LDIR its length from 0000 to IX; JP 8F4E. Then the table: per level page, page + 1, length."""
    t = TAPE_FETCH + 0x2E
    code = bytes.fromhex('f301fd7f3e10ed793a9c71d631878726006f11%02x%02x197eed925023'
                         '7eed9251234e2346dde5d1210000edb0c34e8f' % (t & 255, t >> 8))
    assert len(code) == 0x2E
    return code + b''.join(bytes([2 * b, 2 * b + 1]) + len(d).to_bytes(2, 'little') for b, d in zip(banks, levels))


def tape_levels(paths):
    """The 8 level blocks (flag and checksum off) from a tape set (paths, in order; one of TAPE_SETS), by MD5."""
    from . import tapeset
    ts, _ = tapeset.load(paths, TAPE_SETS)
    by = {hashlib.md5(b[1:-1]).hexdigest(): b[1:-1] for _, _, b in ts.all_blocks() if len(b) > 2}
    missing = [n + 1 for n, m in enumerate(LEVEL_MD5) if m not in by]
    if missing:
        raise ValueError('the tapes lack level block(s) %s' % missing)
    return [by[m] for m in LEVEL_MD5], ts


def tape_screen(ts):
    """The tape's 6,912-byte loading screen (its SCREEN$ block by MD5), or None."""
    for _, _, b in ts.all_blocks():
        if len(b) == 6914 and hashlib.md5(b[1:-1]).hexdigest() == TAPE_SCREEN_MD5:
            return b[1:-1]
    return None


def tape_start(z80, levels, path=None):
    """The tape route's start: z80 (Rtype.z80) with banks 1/3/4/6 = levels 1-4 and bank 7 zero, as nxc writes a start
    (start_header + whole pages), and the delivery (owner's three layers, 2026-12-01: TAP1 is applied with the fix on
    and off, SIT1 only on): TAPE_SITE's jump and the fetch, so the start alone loads every level without a tape, and
    NOTAPE, so it shows no tape prompt (2026-12-01; NOLOGO and Kempston stay in the build).
    path: written there. -> its bytes."""
    from . import nxc
    raw = Path(z80).read_bytes()
    banks = {b: bytes(v) for b, v in nxc.snapshot_of(raw, nxc.KIND_Z80).banks.items()}
    for b in CONVERSION_BANKS:
        banks[b] = bytes(16384)
    for b, d in zip(LEVEL_BANKS, levels):
        if b < 8:
            banks[b] = bytes(d) + bytes(16384 - len(d))
    addr, old, new = TAPE_SITE                  # the delivery: the jump and the fetch
    b2 = bytearray(banks[2])
    assert b2[addr - 0x8000:addr - 0x8000 + 3] == bytes.fromhex(old), 'R-Type site %04X' % addr
    b2[addr - 0x8000:addr - 0x8000 + 3] = bytes.fromhex(new)
    banks[2] = bytes(b2)
    fetch = fetch_code(levels)
    assert TAPE_FETCH + len(fetch) <= 0x5CB0, 'R-Type fetch past 5CAF'
    b5 = bytearray(banks[5])
    b5[TAPE_FETCH - 0x4000:TAPE_FETCH - 0x4000 + len(fetch)] = fetch
    banks[5] = bytes(b5)
    b0 = bytearray(banks[0])                    # and FE03 without its tape prompts (bank 0 at C000)
    for addr, old, new in NOTAPE:
        o = addr - 0xC000
        assert b0[o:o + len(old) // 2] == bytes.fromhex(old), 'R-Type site %04X' % addr
        b0[o:o + len(new) // 2] = bytes.fromhex(new)
    banks[0] = bytes(b0)
    out = nxc.start_snapshot(nxc.start_header(raw), banks)
    if path:
        Path(path).write_bytes(out)
    return out


def tape_snapshot(start, levels):
    """The start .z80 (path) as zt.Z80Snapshot, with .levels for images()."""
    snap = Z.Z80Snapshot(str(start))
    snap.levels = [bytes(d) for d in levels]
    return snap


class TapePatch(Patch):
    """The tape route's build: Patch on the tape start, levels 5-8 in their Next banks. The data load at TAPE_FETCH is
    the start's own (tape_start, delivery), and NOTAPE: checked here, not written (SIT1 holds the clash fix)."""
    name = 'R-Type Layer 2 scroll and sprites, levels from the tape (not verified)'
    notape = []

    def __init__(self, start, levels, colours=None):
        check_levels(levels)
        self.levels = [bytes(d) for d in levels]
        super().__init__(tape_snapshot(start, self.levels), colours)
        for b, d in zip(LEVEL_BANKS, self.levels):
            if b >= 8:
                assert b not in self.extra_banks, 'R-Type level bank %d is used' % b
                self.extra_banks[b] = d + bytes(16384 - len(d))
        self.fetch = fetch_code(self.levels)
        assert TAPE_FETCH + len(self.fetch) <= 0x5CB0, 'R-Type fetch past 5CAF'

    def apply(self, snap):
        for b, d in zip(LEVEL_BANKS, self.levels):
            if b < 8:
                assert bytes(snap.banks[b][:len(d)]) == d, 'R-Type tape start: level in bank %d' % b
        assert _peek(snap, TAPE_SITE[0], 3) == bytes.fromhex(TAPE_SITE[2]), 'R-Type tape start: no jump at 8F44'
        assert _peek(snap, TAPE_FETCH, len(self.fetch)) == self.fetch, 'R-Type tape start: no fetch at 5C5A'
        for addr, old, new in NOTAPE:
            assert _peek(snap, addr, len(new) // 2) == bytes.fromhex(new), 'R-Type tape start: no NOTAPE at %04X' % addr
        super().apply(snap)


def build_tape(start, levels, nex, colours=None):
    """The tape route's game .nex from its start (.z80 path) and the 8 level blocks. -> the TapePatch."""
    p = TapePatch(start, levels, colours)
    Z.convert(str(start), str(nex), tail_req=0x5B00, force50=True, quiet=True, patch=p)
    return p


# ---------------------------------------------------------------- engine contract

def _profile_path():
    return PROFILE


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """No simulator proof yet (games/r_type.md "Next session"): the hooks own the display and the Layer 2 / sprite
    model for them is the next stage."""
    raise NotImplementedError('R-Type: no differential verifier yet; the build is emulator-tested only (games/r_type.md)')


def _peek(snap, addr, n):
    bank, base = (5, 0x4000) if addr < 0x8000 else (2, 0x8000) if addr < 0xC000 else (0, 0xC000)
    return bytes(snap.banks[bank][addr - base:addr - base + n])


def site_checks(patch, snap):
    """Counter: every hook site, the pace compare, RAMFIX and NOTAPE hold what the build writes; failures end in !."""
    import collections
    c = collections.Counter()
    for addr, old, op, label in sites():
        c['site written' if _peek(snap, addr, 3) == bytes([op]) + Z.w16(patch.syms[label]) else 'site %04X wrong!' % addr] += 1
    c['pace compare' if _peek(snap, 0x868F, 2) == bytes([0xFE, PACE]) else 'pace compare wrong!'] += 1
    for addr, old, new in RAMFIX + NOTAPE + NOLOGO:
        new = bytes.fromhex(new)
        c['ram / tape fix written' if _peek(snap, addr, len(new)) == new else 'fix %04X wrong!' % addr] += 1
    if getattr(patch, 'fetch', None):           # the tape route: the data-load jump and the fetch code
        c['tape fetch written' if _peek(snap, TAPE_SITE[0], 3) == bytes.fromhex(TAPE_SITE[2])
          and _peek(snap, TAPE_FETCH, len(patch.fetch)) == patch.fetch else 'tape fetch wrong!'] += 1
    return c


def negative_patch(patch):
    """The broken input the negative control runs: the player's snapshot with the first hook site's first original
    byte changed. The build must refuse it (every site's original bytes are checked)."""
    import copy
    snap = copy.deepcopy(source())
    addr = sites()[0][0]
    bank, base = (5, 0x4000) if addr < 0x8000 else (2, 0x8000) if addr < 0xC000 else (0, 0xC000)
    data = bytearray(snap.banks[bank])
    data[addr - base] ^= 0xFF
    snap.banks[bank] = bytes(data)
    return snap


def unit_tests(patch, states, neg=True):
    """What no recording reaches yet (no replay: games/r_type.md "Evidence"): the patch applied to a copy of the player's
    snapshot writes every site and fix as built, and the negative control (a changed site byte) is refused.
    states: unused until the replay stage. -> Counter, failures end in !"""
    import copy
    snap = copy.deepcopy(source())
    copy.copy(patch).apply(snap)
    c = site_checks(patch, snap)
    if neg:
        try:
            copy.copy(patch).apply(negative_patch(patch))
            c['negative: a changed site byte was accepted!'] += 1
        except AssertionError:
            c['negative: changed site byte refused'] += 1
    return c


class _TapeModel(Model):
    """Model with the Next's 7FFD side effect the fetch relies on: ROM paged over 0000-3FFF (MMU0/1 = 255)."""
    def write_port(self, regs, port, value, *args):
        if port & 0x8002 == 0:
            self.sim.memory.mmu[0:2] = [255, 255]
        return super().write_port(regs, port, value, *args)


def fetch_runs(snap, extra, digits=UNPACK_LEVELS, fetch=None, slot1=SLOT1_BANK):
    """The built game's level loads in the simulator, as FE5B / FE88 call 8F1F: per digit the header load (IX 6000,
    DE 18) then the data load (IX C4AE), each to its RET (a return address 0100 on a stack at 5BFE). snap: the patched
    start (banks 0-7); extra: {Next bank: 16K}; fetch: other fetch bytes put at TAPE_FETCH (the negative control); slot1:
    the page in 2000-3FFF when the game calls (the hook page; 255 = ROM, the start alone).
    -> [(digit, bank 0 before, bank 0 after, 600D after the header load, carry both, IFF, MMU after)]"""
    from .dizzy6 import _rw_simulator
    mem = Memory([bytes(snap.banks[i]) for i in range(8)], extra)
    if fetch:
        for k, v in enumerate(fetch):
            mem[TAPE_FETCH + k] = v
    out = []
    for digit in digits:
        mem[0x719C] = digit
        before = bytes(mem.pages[0] + mem.pages[1])
        res = []
        for ix, de in ((0x6000, 18), (UNPACK_IX, 0)):
            mem.mmu = [255, slot1, 10, 11, 4, 5, 0, 1]
            mem[0x5BFE], mem[0x5BFF] = 0x00, 0x01
            regs = [0] * 30
            regs[4:6] = [de >> 8, de & 255]
            regs[8:10] = [ix >> 8, ix & 255]
            regs[12], regs[24] = 0x5BFE, 0x8F1F          # IFF 0: the data load must turn them on
            sim = simpool.machine(_rw_simulator(), mem, regs, slot='r_type-fetch')
            _TapeModel(sim, speed=0)
            _until(sim, 0x0100, 2000000)
            res.append((sim.registers[1] & 1, sim.registers[26], list(mem.mmu), mem[0x600D]))
        out.append((digit, before, bytes(mem.pages[0] + mem.pages[1]), res[0][3], res[0][0] and res[1][0], res[1][1],
                    res[1][2]))
    return out


LOADER_FROM = 0xFE19        # FE03's level load after the title's logo call: the prompts, two 8F1F calls, its RET


def loader_runs(snap, extra, digits=UNPACK_LEVELS, slot1=255):
    """FE03's level load as the game runs it, from LOADER_FROM to its RET (a return address 0100 on a stack at 5BFE),
    per digit with 719C = digit - 1 (FE32 counts it up; '0' takes the REWIND SIDE 2 branch). Stops at the first
    PROMPT_CODE address reached. -> [(digit, that address or None, -1 if no return, bank 0 after, 600D)]"""
    from .dizzy6 import _rw_simulator
    mem = Memory([bytes(snap.banks[i]) for i in range(8)], extra)
    out = []
    for digit in digits:
        mem[0x719C] = digit - 1
        mem.mmu = [255, slot1, 10, 11, 4, 5, 0, 1]
        mem[0x5BFE], mem[0x5BFF] = 0x00, 0x01
        regs = [0] * 30
        regs[12], regs[24] = 0x5BFE, LOADER_FROM
        sim = simpool.machine(_rw_simulator(), mem, regs, slot='r_type-loader')
        _TapeModel(sim, speed=0)
        hit = -1
        for _ in range(4000000):
            pc = sim.registers[24]
            if pc == 0x0100 or pc in PROMPT_CODE:
                hit = None if pc == 0x0100 else pc
                break
            sim.opcodes[sim.memory[pc]]()
        out.append((digit, hit, bytes(mem.pages[0] + mem.pages[1]), mem[0x600D]))
    return out


def tape_unit_tests(patch, conversion=None, neg=True):
    """The tape route's own checks: the build on a copy of the tape start (sites, fixes, fetch); every level load of
    UNPACK_LEVELS run in the simulator: C4AE..+length = the tape's block, the rest of bank 0 unchanged, 600D = the
    digit, carry set, interrupts on, ROM at 0000 and the hook page at 2000 again; with conversion (Rtype.z80's
    zt.Z80Snapshot) the block also equals what the conversion's own unpacker writes there. Negative controls: the
    fetch with levels 1 and 2 swapped in its own table must fail the level check; a level block with one byte
    changed and a changed site byte must be refused. -> Counter, failures end in !"""
    import copy
    c = unit_tests(patch, [], neg)
    snap = copy.deepcopy(source())
    copy.copy(patch).apply(snap)
    extra = dict(patch.extra_banks)             # the hook page (unpack_fast at 8F40) and the level banks
    conv = images(conversion) if conversion is not None else None

    def check(runs, tag):
        bad = 0
        for k, (digit, before, after, hdr, carry, iff, mmu) in enumerate(runs):
            block = patch.levels[digit - 0x31]
            lo, hi = UNPACK_IX - 0xC000, UNPACK_IX - 0xC000 + len(block)
            ok = (after[lo:hi] == block and after[:lo] == before[:lo] and after[hi:] == before[hi:] and hdr == digit
                  and carry and iff and mmu == [255, SLOT1_BANK, 10, 11, 4, 5, 0, 1])
            if conv is not None and tag == 'level':
                ok = ok and conv[k + 1][UNPACK_IX:UNPACK_IX + len(block)] == block
            bad += not ok
        return bad
    bad = check(fetch_runs(snap, extra), 'level')
    c['tape level loads (%s)' % ('= tape block = conversion' if conv is not None else '= tape block')] += len(UNPACK_LEVELS) - bad
    if bad:
        c['tape level loads wrong!'] += bad
    if neg:
        banks = list(LEVEL_BANKS)
        banks[0], banks[1] = banks[1], banks[0]
        swapped = fetch_code([patch.levels[1], patch.levels[0]] + patch.levels[2:], banks)
        n = check(fetch_runs(snap, extra, UNPACK_LEVELS[:2], swapped), 'negative')
        c['negative: swapped level table caught' if n == 2 else 'negative: swapped level table passed!'] += 1
        broken = [bytearray(d) for d in patch.levels]
        broken[4][100] ^= 0xFF
        try:
            check_levels(broken)
            c['negative: a changed level byte was accepted!'] += 1
        except ValueError:
            c['negative: changed level byte refused'] += 1
    return c


def check_levels(levels):
    """ValueError unless levels are the 8 level blocks this build knows (LEVEL_MD5)."""
    if len(levels) != 8 or [hashlib.md5(bytes(d)).hexdigest() for d in levels] != LEVEL_MD5:
        raise ValueError('not the R-Type level blocks this build knows')


def delivery_tests(start, tapes, neg=True):
    """docs/ENGINE_CONTRACT.md delivery_tests: start + TAP1 alone (no SIT1: the fix off) loads every level without a
    tape. start: the tape start (.z80 path or bytes); tapes: a tape set (paths), for levels 5-8 in their banks as TAP1
    rebuilds them. Each UNPACK_LEVELS load runs on the start's own bytes (8F1F, ROM in 2000-3FFF, no hook page):
    C4AE..+length = the block, the rest of bank 0 unchanged, 600D = the digit, carry, interrupts on, ROM back.
    No tape prompt: FE03's level load (loader_runs, from FE19) returns for every digit with the block at C4AE and 600D
    = the digit, never reaching PROMPT_CODE (the prompts' text, line clear and key wait).
    Negative controls: the same start with 8F44's original bytes back (no jump to the fetch) must fail the loads; with
    NOTAPE's original bytes back it must reach a prompt. -> Counter, ! = failure"""
    import collections
    from . import nxc
    levels, _ = tape_levels(tapes)
    raw = start if isinstance(start, (bytes, bytearray)) else Path(start).read_bytes()
    extra = {b: bytes(d) + bytes(16384 - len(d)) for b, d in zip(LEVEL_BANKS, levels) if b >= 8}
    n9 = len(UNPACK_LEVELS)

    def snap_of(raw_start):
        banks = nxc.snapshot_of(bytes(raw_start), nxc.KIND_Z80).banks
        return type('Start', (), {'banks': [bytes(banks[i]) for i in range(8)]})

    def loads(raw_start):
        try:
            runs = fetch_runs(snap_of(raw_start), extra, slot1=255)
        except RuntimeError:
            return 0
        good = 0
        for digit, before, after, hdr, carry, iff, mmu in runs:
            block = levels[digit - 0x31]
            lo, hi = UNPACK_IX - 0xC000, UNPACK_IX - 0xC000 + len(block)
            good += (after[lo:hi] == block and after[:lo] == before[:lo] and after[hi:] == before[hi:] and
                     hdr == digit and bool(carry) and bool(iff) and mmu == [255, 255, 10, 11, 4, 5, 0, 1])
        return good

    def quiet(raw_start):                       # -> (loads with no prompt, prompt addresses reached)
        good, hits = 0, set()
        for digit, hit, bank0, hdr in loader_runs(snap_of(raw_start), extra):
            block = levels[digit - 0x31]
            lo = UNPACK_IX - 0xC000
            good += hit is None and bank0[lo:lo + len(block)] == block and hdr == digit
            if hit is not None:
                hits.add(hit)
        return good, hits

    def without(edits):                         # the start with [(address, its original hex)] back
        banks = {b: bytearray(v) for b, v in nxc.snapshot_of(bytes(raw), nxc.KIND_Z80).banks.items()}
        for addr, old in edits:
            bank, base = (5, 0x4000) if addr < 0x8000 else (2, 0x8000) if addr < 0xC000 else (0, 0xC000)
            banks[bank][addr - base:addr - base + len(old) // 2] = bytes.fromhex(old)
        return nxc.start_snapshot(nxc.start_header(bytes(raw)), {b: bytes(v) for b, v in banks.items()})
    c = collections.Counter()
    n = loads(raw)
    c['delivery: level loads from the start alone'] += n
    if n != n9:
        c['delivery: level loads from the start alone failed!'] += n9 - n
    q, hits = quiet(raw)
    c['delivery: loader runs with no tape prompt'] += q
    if q != n9:
        c['delivery: tape prompt or failed load (%s)!' % ' '.join('%04X' % h for h in sorted(hits) if h >= 0)] += n9 - q
    if neg:
        assert _peek(snap_of(raw), TAPE_SITE[0], 3) == bytes.fromhex(TAPE_SITE[2]), 'R-Type start: no delivery'
        c['negative: start without the 8F44 jump fails' if loads(without([TAPE_SITE[:2]])) < n9
          else 'negative: start without the 8F44 jump loaded every level!'] += 1
        q, hits = quiet(without([(a, o) for a, o, _ in NOTAPE]))
        c['negative: start without NOTAPE reaches a prompt' if q == 0 and hits - {-1}
          else 'negative: start without NOTAPE showed no prompt!'] += 1
    return c


# colour sheets and recolour work on the game build (NAME_game.nex): the intro build carries the game's banks as data
from .r_type_colour import (RECOLOUR, COLOURS, load_colours, colour_identity, nex_peek,  # noqa: E402
                            recolour, sheets)


# The TipShop R-Type pokes (ladyeklipse/all-tipshop-pokes) that worked on RC1 in CSpect (2026-11-22). 50049 is in
# bank 0, the bank at C000 in play. Not here: "remove background scenery" (Layer 2 draws it: no effect), the three
# flying-direction pokes (no effect seen), "all attachments" (its routine lives in the printer buffer at 5B00).
TRAINERS = '''NInfinite lives
Z 8 37374 0 53
NImmunity
M 8 38253 58 210
M 8 38260 58 194
Z 0 50049 0 75
NAbsolute invincibility
Z 8 37362 201 205
NImmortality
M 8 37362 201 205
M 8 38240 0 205
Z 8 38241 0 254
Y
'''


def auto(a, z80, name, out, say):
    """nexclash.py auto: NAME_game.nex (the game: Layer 2 scroll, sprites, glide, battleship tilemap; the original
    specification screen, no high-resolution picture) and NAME_sprites.nex (the intro in front of it: the animated
    R-9 specification screen, the tape's loading screen when it is beside the snapshot). Not verified: no recording is replayed."""
    from . import r_type_intro as I
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    if not getattr(a, 'publisher', None):
        a.publisher = PUBLISHER
    if not getattr(a, 'pok', None):
        trainers = out / (name + '.pok')
        trainers.write_text(TRAINERS)
        a.pok = str(trainers)
    if hashlib.md5(Path(z80).read_bytes()).hexdigest() != SOURCE_MD5:
        say('Snapshot  : not the snapshot this build was made from (MD5 %s); building anyway' % SOURCE_MD5)
    say('Game      : R-Type (Electric Dreams, 1988, 128K)')
    say('Engine    : r_type; play area on Layer 2 (scroll, scenery colours), figures as hardware sprites, ship glide, '
        'level 3 battleship tilemap; the original logic unchanged')
    game = out / (name + '_game.nex')
    p = build(z80, game)                       # owner 2026-11-22: no high-resolution picture, the original screen only
    say('Game      : %s  %s' % (game.name, hashlib.md5(game.read_bytes()).hexdigest()))
    say('Colours   : %s' % ', '.join('%s %s' % kv for kv in p.colour_info.items()))
    unit = unit_tests(p, [])
    say('Unit      : %s' % ', '.join('%s %d' % kv for kv in sorted(unit.items())))
    if any(k.endswith('!') for k in unit):
        say('Result    : FAILED (unit tests)')
        return False
    screen = side_input(z80, LOAD_SCREEN, LOAD_MD5)
    say('Loading   : %s' % ('the tape\'s loading screen (%s)' % LOAD_SCREEN if screen else
                            'no %s beside the snapshot: builds without the loading screen' % LOAD_SCREEN))
    say('Intro     : rendering the R-9 (about a minute)')
    g = game.read_bytes()
    outputs = _variants(g, screen.read_bytes() if screen else None, out, name, say)
    (out / (name + '_outputs.json')).write_text(json.dumps(outputs, indent=1) + '\n')
    if os.environ.get('NEXCLASH_R_TYPE_FULL_INTRO'):           # RC1's own layout: full intro, game read from the file
        full = out / (name + '_fullintro.nex')
        full.write_bytes(I.combine(g, I.data(source(), say), screen.read_bytes() if screen else None))
        say('Full intro: %s  %s  (not in the .nxc)' % (full.name, hashlib.md5(full.read_bytes()).hexdigest()))
    if getattr(a, 'tape', None) and not tape_route(z80, name, out, say, a.tape):
        say('Result    : FAILED (tape route)')
        return False
    say('Boot      : not simulated (128K intro + game; emulator smoke test, games/r_type.md)')
    say('Verify    : none: not verified (emulator evidence only; games/r_type.md "Evidence")')
    say('Result    : BUILT, NOT VERIFIED')
    return True


def _variants(g, screen, out, stem, say):
    """STEM_sprites.nex and its intro toggle STEM_intro.nex from the game .nex bytes g, and the _loading pair with screen
    (6,912 bytes). -> the outputs manifest (nxcout: default, loading, toggles)."""
    from . import r_type_intro as I
    outputs = {'toggles': {I.OPTION: {'logic': False, 'what': 'the animated R-9 specification screen before the game '
                                      '(stick: turn the R-9 yourself, once)'}}}
    variants = [('default', g)]
    if screen:
        variants.append(('loading', g[:10] + bytes([2]) + g[11:512] + screen + g[512:]))
    for kind, nex in variants:
        suffix = '_loading' if kind == 'loading' else ''
        off, on, info = I.ingame(nex, source(), say, screen if kind == 'loading' else None)
        f_off, f_on = out / (stem + '_sprites' + suffix + '.nex'), out / (stem + '_intro' + suffix + '.nex')
        f_off.write_bytes(off)
        f_on.write_bytes(on)
        outputs[kind] = f_off.name
        outputs['toggles'][I.OPTION][kind] = f_on.name
        say('Sprites   : %s  %s  (game; the intro\'s banks unused)' % (f_off.name, hashlib.md5(off).hexdigest()))
        say('Intro     : %s  %s  (option "%s": %d picture pages, stick ship every %d of 256)' % (
            f_on.name, hashlib.md5(on).hexdigest(), I.OPTION, info['pages'], I.INGAME_GSTEP))
    return outputs


def tape_route(z80, name, out, say, tapes):
    """auto --tape: the same builds from the tape's level blocks (games/r_type.md "Tape route"): NAME_tape_start.z80 (the
    start nxc.py make takes as --start), NAME_tape_game.nex, NAME_tape_sprites / _intro (+ _loading: the screen beside
    the snapshot, else the tape's SCREEN$), NAME_tape_outputs.json; the TAP1 residual of this set. -> False on a failure."""
    from . import nxc
    conversion = source()                       # Rtype.z80: its unpacker's levels, the cross-check
    levels, ts = tape_levels(tapes)
    say('Tapes     : %s: the 8 level blocks (%d bytes) found by MD5' % (
        ' + '.join(Path(p).name for p in tapes), sum(len(d) for d in levels)))
    start = out / (name + '_tape_start.z80')
    tape_start(z80, levels, start)
    say('Tape start: %s  %s  (Rtype.z80, banks 1/3/4/6 = levels 1-4, bank 7 zero, 8F44 JP 5C5A + fetch, '
        'NOTAPE; levels 5-8 in banks 58-61)' % (start.name, hashlib.md5(start.read_bytes()).hexdigest()))
    dl = delivery_tests(start, tapes)
    say('Delivery  : %s' % ', '.join('%s %d' % kv for kv in sorted(dl.items())))
    if any(k.endswith('!') for k in dl):
        return False
    game = out / (name + '_tape_game.nex')
    p = build_tape(start, levels, game)
    say('Tape game : %s  %s' % (game.name, hashlib.md5(game.read_bytes()).hexdigest()))
    unit = tape_unit_tests(p, conversion)
    say('Tape unit : %s' % ', '.join('%s %d' % kv for kv in sorted(unit.items())))
    if any(k.endswith('!') for k in unit):
        return False
    side = side_input(z80, LOAD_SCREEN, LOAD_MD5)
    screen = side.read_bytes() if side else tape_screen(ts)
    say('Tape load : %s' % ('%s beside the snapshot' % LOAD_SCREEN if side else "the tape's SCREEN$" if screen else
                            'no loading screen (none beside the snapshot or on the tape)'))
    outputs = _variants(game.read_bytes(), screen, out, name + '_tape', say)
    outputs['tape'] = {'start': start.name, 'tape_banks': [b for b in LEVEL_BANKS if b >= 8]}
    (out / (name + '_tape_outputs.json')).write_text(json.dumps(outputs, indent=1) + '\n')
    files = [Path(x).read_bytes() for x in tapes]
    kinds = [nxc.kind_of_name(str(x)) for x in tapes]
    want = nxc.nex_banks((out / outputs['default']).read_bytes())
    table, made = nxc.make_tape_table(files[0] if len(files) == 1 else nxc.FileSet(files, kinds), kinds[0],
                                      start.read_bytes(), {b: want[b] for b in outputs['tape']['tape_banks']})
    say('Tape table: TAP1 %d bytes, %d copies, residual %d bytes in %d sites (of %d allowed)' % (
        made['table'], made['copies'], made['residual'], made['sites'], nxc.RESIDUAL_MAX))
    return made['residual'] <= nxc.RESIDUAL_MAX and len(table) <= nxc.TAPE_TABLE_MAX
