"""Assemble private sprite banks from the original Comando Tracer graphics."""
from pathlib import Path

from . import nextboot, z80tonex
from .build import rom48
from .comando_tracer_atlas import atlas, resident


def pattern_banks(ram):
    """Precompute horizontal extents for each top/bottom crop of a pattern."""
    packed, poses, dot = resident(ram.__getitem__)
    patterns, edges = bytearray(packed), bytearray(16384)
    for index in range(dot + 1):
        tile = packed[index*128:(index+1)*128]
        for crop in range(32):
            rows = range(crop+1) if crop < 16 else range(crop-16, 16)
            xs = [x for y in rows for x in range(16)
                  if (tile[y*8+x//2] >> (0 if x & 1 else 4)) & 15]
            edges[index*32+crop] = 16*min(xs)+max(xs) if xs else 0xf0

    # The puzzle repaints individual 8x8 attributes after drawing the figure.
    cells = []
    full = atlas(ram.__getitem__)
    for source in (0x954b, 0x839b):
        for y in (0, 8):
            for x in range(3):
                index = dot + 1 + len(cells)
                if index >= 128:
                    raise ValueError('puzzle cells exceed hardware pattern RAM')
                for row in range(8):
                    offset = 8*(row+y) + 4*(x % 2)
                    start = 128*index + 8*row
                    patterns[start:start+4] = full[source].tiles[x//2][offset:offset+4]
                cells.append(index)
    return {16: bytes(patterns), 17: bytes(edges)}, poses, dot, bytes(cells)


def use_retail_rom(patch):
    """The HUD copies pseudo-random Sinclair ROM bytes into the native bitmap."""
    rom = rom48()
    patch.altrom = (0x2000, 0x4000)
    patch.slot1 = (24, 0x386e)
    patch.page = rom[8192:]
    patch.altrom_low = (25, rom[:8192])
    patch.extra_banks[12] = patch.page + patch.altrom_low[1]


class SpritePatch:
    uses_printer_buffer = True
    slot1 = altrom = None

    def __init__(self, profile):
        hooks = profile['hooks']
        self.symbols = symbols = {k: int(v, 16) for k, v in hooks['syms'].items()}
        self.setup_call = symbols['setup']
        self.stub_extra = bytes.fromhex(hooks['setup'])
        self.private_page = bytearray(8192)
        for offset, name in ((0, 'hooks'), (0x1c00, 'panel')):
            block = bytes.fromhex(hooks[name])
            self.private_page[offset:offset+len(block)] = block
        self.sites = []
        def redirect(address, original, name, opcode=0xcd):
            old = bytes.fromhex(original)
            new = bytes([opcode])+symbols[name].to_bytes(2, 'little')
            self.sites.append((address, old, new.ljust(len(old), bytes(1))))
        for address in (0xb7cf, 0xb855, 0xb8bf, 0xb8fc, 0xb94a):
            redirect(address, 'cd14de', 'g_actor')
        redirect(0xac34, 'cd55b7', 'g_begin')
        redirect(0xac46, 'cd51ca', 'g_show')
        redirect(0xd4cb, '2100e8', 'g_panel_start')
        redirect(0xd4ff, '3e583211de', 'g_panel_reveal', 0xc3)
        redirect(0xd78e, 'cddbd5', 'g_panel_hide')
        redirect(0xd7a4, 'cd6ed6', 'g_panel_add')
        redirect(0xac92, 'c3f9c5', 'g_over', 0xc3)
        redirect(0xb0b1, 'f296da', 'g_level', 0xf2)
        gates = bytes.fromhex(hooks['gates'])
        self.sites.append((0xe500, bytes(len(gates)), gates))
        self.guards = [(0xd4ad, bytes.fromhex('cdaede')), (0xdd82, bytes.fromhex('cdaede')),
                       (0xdeae, bytes.fromhex('545d13')), (0xe4ff, bytes(1))]

    def apply(self, snap):
        ram = bytes(16384)+b''.join(snap.banks[b] for b in (5, 2, 0))
        for address, old in self.guards + [(a, b) for a, b, _ in self.sites]:
            if ram[address:address+len(old)] != old:
                raise ValueError(f'unexpected original bytes at ${address:04x}')
        if ram[0x5b00:0x5c00] != ram[0xf397:0xf497]:
            raise ValueError('printer buffer differs from its original sound table')
        self.extra_banks, poses, dot, cells = pattern_banks(ram)
        use_retail_rom(self)
        page = self.private_page.copy()
        at = self.symbols['panel_parts']-0x2000
        page[at:at+len(cells)] = cells
        page[self.symbols['dot_part']-0x2000+3] = dot
        cursor = 0x3800
        for source, parts in poses.items():
            slot = 0x1000 + 2*((source >> 4) & 1023)
            if any(page[slot:slot+2]):
                raise ValueError(f'pose directory collision at ${source:04x}')
            data = bytes([len(parts)]) + b''.join(bytes(part) for part in parts)
            if cursor+len(data) > 0x3c00:
                raise ValueError('pose directory exceeds private memory')
            page[slot:slot+2] = cursor.to_bytes(2, 'little')
            page[cursor-0x2000:cursor-0x2000+len(data)] = data
            cursor += len(data)
        self.hook_page_data = bytes(page)
        for address, old, new in self.sites:
            bank = (5, 2, 0)[(address-0x4000)//16384]
            offset = address % 16384
            data = bytearray(snap.banks[bank])
            data[offset:offset+len(old)] = new
            snap.banks[bank] = bytes(data)


def build(snapshot, output, patch):
    _, tail, body, _ = z80tonex.convert(str(snapshot), str(output), 0xbab5, patch=patch, quiet=True)
    path = Path(output)
    path.write_bytes(z80tonex.automap_off(path.read_bytes()))
    for nexload in (False, True):
        errors = nextboot.check(path, snapshot, patch, (tail, tail+len(body)), nexload=nexload)
        if errors:
            raise ValueError(f'Comando Tracer boot differs at game entry: {errors}')
    if nextboot.automap_check(str(path)):
        raise ValueError('Comando Tracer starts with DivMMC automap enabled')
