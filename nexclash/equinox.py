"""Equinox retail compositor under measurement. The shipped trainer diagnostic uses plain startup."""
import hashlib
import json
from pathlib import Path

from . import z80tonex


def load_profile():
    return json.loads((Path(__file__).resolve().parents[1] / 'docs/profiles/equinox.json').read_text())


def transition_banks():
    """Build the two-pixel XOR transition tables ahead of play.

    A ternary digit represents untouched, source paper, or source ink. A pair
    of digits chooses one of nine pages. Each page maps the old packed pixels
    to their two successors, with zero reserved for sprite transparency.
    """
    banks = {}
    for attr in range(128):
        page = 40 + attr // 2
        if page >= 94:
            page += 2
        bank = banks.setdefault(page // 2, bytearray(16384))
        base = (page % 2) * 8192 + (attr % 2) * 4096
        bright = (attr >> 3) & 8
        ink = ((attr & 7) | bright) or 8
        paper = (((attr >> 3) & 7) | bright) or 8
        def nibble(old, op):
            if not op:
                return old
            return 0 if old else (ink if op == 2 else paper)
        for op in range(9):
            high, low = divmod(op, 3)
            start = base + 256*op
            bank[start:start+256] = bytes(nibble(v >> 4, high)*16 + nibble(v & 15, low) for v in range(256))
        for index in range(256):
            art, native = divmod(index, 16)
            for pair, left in enumerate((8, 2)):
                right = left >> 1
                high = (1 + bool(native & left)) if art & left else 0
                low = (1 + bool(native & right)) if art & right else 0
                bank[base+256*(9+pair)+index] = 0xa0+16*(attr%2)+3*high+low
    return {bank: bytes(data) for bank, data in banks.items()}


def pose_banks(game):
    """Two-byte source rows as an ahead-of-play atlas, eight horizontal shifts.

    Each four-byte row starts with its combined ink. Adjacent poses in a page
    are contiguous, including a two-pose, 32-row object. The first pose is
    the native wide blank at E6F0. No game instructions enter the atlas.
    """
    pages = []
    for shift in range(8):
        page = bytearray(8192)
        for pose in range((0xf570-0xe6f0)//32):
            src = 0xe6f0 + pose*32
            for row in range(16):
                word = int.from_bytes(game[src+row*2:src+row*2+2], 'big')
                a,b,c = (word << (8-shift)).to_bytes(3,'big')
                pos = pose*64 + row*4
                page[pos:pos+4] = bytes((a|b|c,a,b,c))
        pages.append(bytes(page))
    return {53+i//2: pages[i]+pages[i+1] for i in range(0,8,2)}


class SpritePatch:
    uses_printer_buffer = True
    tail_addr = 0x7200
    max_tail = 79

    def __init__(self):
        hooks = load_profile()['hooks']
        sym = {key: int(value, 16) for key, value in hooks['syms'].items()}
        self.setup_call = sym['sprite_setup']
        self.stub_extra = bytes.fromhex(hooks['setup']).ljust(self.setup_call-0xd000, b'\0') + bytes.fromhex(hooks['spritesetup'])
        gates = bytes.fromhex(hooks['gates'])
        first = sym['gate_rom']
        regs = first + len(gates)
        self.altrom = (first, regs + 20)
        self.slot1 = (21, regs)
        self.hook_page_data = bytes(first-0x2000) + gates
        self.page = self.hook_page_data.ljust(8192, b'\0')
        work = bytearray(bytes.fromhex(hooks['work']).ljust(16384, b'\0'))
        table = sym['brush_by_return'] - sym['work_start']
        # These callers draw from previously coloured cells. The shared low return
        # byte of BC30, BE30 and C630 also selects this policy for all three.
        for caller in (0x9b14, 0x9b48, 0xc630, 0xc6be, 0xc6df, 0xbc30, 0xbc7e,
                       0xbdd7, 0xbe1e, 0xbe30, 0xbe92, 0xc134):
            work[table + ((caller + 3) & 255)] = 255
        for caller, attr in ((0x96cd, 0x46), (0xa2ba, 0x46), (0xa35e, 0x42)):
            work[table + ((caller + 3) & 255)] = attr
        self.extra_banks = {15: bytes(work), 16: bytes(16384), 17: bytes(16384)}
        self.extra_banks.update(transition_banks())
        self.sites = []
        for address, original, dest, opcode in (
                (0xcab3, 'e521b2', 'gate_draw', 0xc3),
                (0xceb2, 'c5e5d5', 'gate_cell', 0xc3),
                (0x9f26, 'e5cd78', 'gate_room', 0xc3),
                (0x9f55, 'c5d5e5', 'gate_screen', 0xc3),
                (0x9d77, 'e1ae77', 'gate_beam', 0xc3),
                (0x9dc4, 'e1ae77', 'gate_erase', 0xc3)):
            self.sites.append((address, bytes.fromhex(original), bytes([opcode])+sym[dest].to_bytes(2,'little')))

    def apply(self, snap):
        if snap.is128 or snap.banks[0][0x3b9a:0x3c9a] != snap.banks[5][0x1b00:0x1c00]:
            raise ValueError('Equinox needs the original 48K printer-buffer copy')
        memory = bytes(16384) + snap.banks[5] + snap.banks[2] + snap.banks[0]
        from .equinox_timing import price_banks
        self.extra_banks.update(pose_banks(memory))
        self.extra_banks.update(price_banks(memory))
        for addr, expected, change in self.sites:
            index = (5, 2, 0)[(addr-0x4000)//16384]
            bank = bytearray(snap.banks[index])
            pos = addr & 0x3fff
            if bytes(bank[pos:pos+len(expected)]) != expected:
                raise ValueError(f'Unexpected Equinox code at {addr:04X}')
            bank[pos:pos+len(change)] = change
            snap.banks[index] = bytes(bank)


def build_probe(target, output):
    if hashlib.md5(Path(target).read_bytes()).hexdigest() != load_profile()['snapshot_md5']:
        raise ValueError('Unexpected Equinox snapshot')
    patch = SpritePatch()
    result = z80tonex.convert(str(target), str(output), patch.tail_addr, patch=patch, quiet=True)
    output = Path(output)
    output.write_bytes(z80tonex.automap_off(output.read_bytes()))
    return result
