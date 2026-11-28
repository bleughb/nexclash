"""Metabolis 48K. Assembled attribute-shadow component; private diagnostic build."""
import json
from pathlib import Path
from .build import rom48

PROFILE = Path(__file__).resolve().parents[1] / 'docs/profiles/metabolis.json'
# Site, complete displaced instructions, hook entry and fixed rejoin (if any).
SITES = {
    0xcfbb: ('d92afcff', 'figure_begin', 0xcfbf),
    0xd02c: ('c1e1d1', 'figure_end', 0xd02f),
    0xe2b1: ('d92afcff', 'overlap_begin', 0xe2b5),
    0xe303: ('c1e1d1', 'overlap_end', 0xe306),
    0xcc11: ('21a05a', 'hud_clear', None),
    0xcff3: ('56235e', 'gfx_de', 0xcff6),
    0xd030: ('7e2356', 'gfx_ad', 0xd033),
    0xd0ba: ('7ee640', 'bright', 0xd0bd),
    0xd113: ('732322f8ff', 'tile', 0xd118),
    0xd19f: ('aefe0a', 'random_xor', 0xd1a2),
    0xd1f6: ('772377', 'platform', 0xd1f9),
    0xd4f5: ('7efe07', 'place', 0xd4f8),
    0xd521: ('7ee603', 'random_direction', 0xd524),
    0xd5d7: ('7eee4277', 'heart', 0xd5db),
    0xd9f4: ('7e3de6075f7ee6f8b377', 'cycle_down', 0xd9fe),
    0xdd2c: ('7eee5577', 'flash', 0xdd30),
    0xdd6c: ('360723', 'final_fill', 0xdd6f),
    0xe010: ('364723', 'start_fill', 0xe013),
    0xe021: ('010018', 'wipe_begin', 0xe024),
    0xe032: ('c110e8', 'wipe_end', None),
    0xe024: ('1ad557', 'wipe_de', 0xe027),
    0xe0a1: ('72237a', 'wheel_fill', 0xe0a4),
    0xe0b5: ('7e3ce6075f7ee6f8b377230b78b120f0', 'cycle_up', 0xe0c5),
    0xe110: ('edb0c9', 'hud_copy', None),
    0xe184: ('12d179', 'text', 0xe187),
    0xe30f: ('56235e', 'row_de', 0xe312),
    0xe345: ('7e2356', 'row_ad', 0xe348),
    0xe356: ('7ecb77', 'paint', 0xe360),
    0xe890: ('3647230b78b1', 'title_fill', 0xe896),
    0xe8a7: ('1aa612231310f9', 'wipe_hl', 0xe8ae),
    0xeb89: ('722310fc', 'hud_left', 0xeb8d),
    0xeb91: ('722310fc', 'hud_right', 0xeb95),
    0xf16a: ('7efe0a', 'random_rise', 0xf16d),
    0xf211: ('772313', 'end_colour', 0xf214),
}


def rejoin(pc, memory, sp):
    """Resolve the original continuation, including the wipe's POP BC / DJNZ."""
    if pc == 0xe032:
        return 0xe035 if memory[sp+1] == 1 else 0xe01d
    return SITES[pc][2] or (memory[sp] | memory[sp+1] << 8)


class AttributePatch:
    name = 'Metabolis attribute-shadow diagnostic'
    uses_printer_buffer = keep_printer_buffer = True
    tail_addr, max_tail = 0x4000, 0x100
    hook_page_data = stub_extra = b''
    setup_call = None
    altrom = (0x2000, 0x4000)

    def __init__(self):
        hooks = json.loads(PROFILE.read_text())['hooks']
        self.symbols = {k: int(v, 16) for k, v in hooks['syms'].items()}
        self.origin = self.symbols['start']
        self.code = bytes.fromhex(hooks['rom'])
        self.regblock = self.origin + len(self.code)
        self.slot1 = (24, self.regblock)
        rom = bytearray(rom48())
        if rom[self.origin:self.regblock+20] != b'\xff'*(len(self.code)+20):
            raise ValueError('hook area is occupied in the source ROM')
        rom[self.origin:self.regblock] = self.code
        self.rom = bytes(rom)
        self.page = self.rom[0x2000:]
        # Page 26 retains the ROM gateways across a slot-1 page switch.
        work = bytearray(self.page)
        data = bytes.fromhex(hooks['work'])
        off = self.symbols['private_start'] - 0x2000
        work[off:off+len(data)] = data
        self.work_page = bytes(work)
        self.original_high = bytes(rom48()[0x2000:])
        self.altrom_low = (25, self.rom[:0x2000])
        self.extra_banks = {12: self.rom[0x2000:] + self.altrom_low[1],
                            14: self.original_high + bytes(8192)}
        self.sites = []
        for pc, (old, name, _) in SITES.items():
            jump = b'\xc3' + self.symbols[name].to_bytes(2, 'little')
            if pc == 0xe890:
                # Two gateways share a six-byte straight-line span. The short
                # branch from E8A7 leaves E8A9 intact for a mid-wipe IM1 return.
                jump += b'\xc3' + self.symbols['wipe_hl'].to_bytes(2, 'little')
            elif pc == 0xe8a7:
                jump = bytes((0x18, (0xe893 - (pc+2)) & 255))
            self.sites.append((pc, bytes.fromhex(old)[:len(jump)], jump))

    def shadow_page(self, attrs):
        """Only bytes displaced by the patch enter the sparse original-data lookup."""
        page = bytearray(8192)
        original = {pc+i: v for pc, old, _ in self.sites for i, v in enumerate(old)}
        original.update(dict.fromkeys(range(self.origin, self.regblock+20), 255))
        directory = {}
        values = {}
        for a, value in sorted(original.items()):
            high = a >> 8
            table = directory.setdefault(high, len(directory)+1)
            index = values.setdefault(value, len(values)+1)
            if table >= 0x17 or index >= 256:
                raise ValueError('read-through table exceeds shadow page')
            page[high] = 0x80 + table
            page[256*table+(a&255)] = index
            page[0x1700+index] = value
        page[0x1800:0x1b00] = attrs
        return page

    def apply(self, snap):
        if snap.is128:
            raise ValueError('48K only')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        for pc,(old,_,_) in SITES.items():
            expected = bytes.fromhex(old)
            i = pc - 0x4000
            if ram[i:i+len(expected)] != expected:
                raise ValueError(f'unexpected instruction at {pc:04X}')
        for pc,_,new in self.sites:
            ram[pc-0x4000:pc-0x4000+len(new)] = new
        for i,bank in enumerate((5,2,0)):
            snap.banks[bank] = bytes(ram[i*16384:(i+1)*16384])
        self.extra_banks[13] = self.work_page + self.shadow_page(ram[0x1800:0x1b00])
