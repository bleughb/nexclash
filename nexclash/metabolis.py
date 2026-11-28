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
    0xcc11: ('21a05a36001120001936002b3600193600c9', 'hud_clear', None),
    0xcff3: ('56235e', 'gfx_de', 0xcff6),
    0xd030: ('7e2356', 'gfx_ad', 0xd033),
    0xd0ba: ('7ee640', 'bright', 0xd0bd),
    0xd6db: ('3ec332fbff', 'tile', 0xd6e0),
    0xcb99: ('cd50e1', 'tile_text', 0xe150),
    0xe794: ('cd50e1', 'tile_text', 0xe150),
    0xde09: ('e1c110f4', 'tile_sequence', None),
    0xd19f: ('aefe0a', 'random_xor', 0xd1a2),
    0xd1f6: ('772377', 'platform', 0xd1f9),
    0xd4f5: ('7efe07', 'place', 0xd4f8),
    0xd521: ('7ee603', 'random_direction', 0xd524),
    0xd5d7: ('7eee4277', 'heart', 0xd5db),
    0xd9f4: ('7e3de6075f7ee6f8b377', 'cycle_down', 0xd9fe),
    0xdd2c: ('7eee5577231b7ab320f6', 'flash', 0xdd36),
    0xdd6c: ('360723', 'final_fill', 0xdd6f),
    0xe00a: ('210058010003', 'start_fill', 0xe018),
    0xe021: ('010018', 'wipe_begin', 0xe024),
    0xe032: ('c110e8', 'wipe_end', None),
    0xe024: ('1ad557', 'wipe_de', 0xe027),
    0xe099: ('210058', 'wheel_fill', 0xe0c8),
    0xe002: ('cdade0', 'cycle_up', 0xe005),
    0xe110: ('edb0c9', 'hud_copy', None),
    0xe184: ('12d179', 'text', 0xe187),
    0xe30f: ('56235e', 'row_de', 0xe312),
    0xe345: ('7e2356', 'row_ad', 0xe348),
    0xe356: ('7ecb7720057ee6f8b277', 'paint', 0xe360),
    0xe890: ('3647230b78b120f8', 'title_fill', 0xe898),
    0xe898: ('2100003e08', 'title_pass', 0xe89d),
    0xeb89: ('722310fc', 'hud_left', 0xeb8d),
    0xeb91: ('722310fc', 'hud_right', 0xeb95),
    0xf16a: ('7efe0a', 'random_rise', 0xf16d),
    0xf20c: ('1ae647f6047723130b78b120f3', 'end_colour', 0xf219),
}


def rejoin(pc, memory, sp):
    """Resolve the original continuation, including the wipe's POP BC / DJNZ."""
    if pc == 0xde09:
        return 0xde0d if memory[sp+3] == 1 else 0xde01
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
        self.original_high = bytes(rom48()[0x2000:])
        self.altrom_low = (25, self.rom[:0x2000])
        self.extra_banks = {12: self.rom[0x2000:] + self.altrom_low[1],
                            14: self.original_high + bytes(8192)}
        # Place the bank switches in spare bytes of fully displaced game
        # routines. Code here remains executable with either high ROM selected.
        map_hook_rom_and_jump = bytes.fromhex('ed9151ffc3')  # NEXTREG $51,$FF / JP nn
        self.sites = []
        for pc, (old, name, _) in SITES.items():
            opcode = 0xcd if pc == 0xe002 else 0xc3
            jump = bytes((opcode,)) + self.symbols[name].to_bytes(2, 'little')
            if pc == 0xcc11:
                for dest in ('tile_text', 'tile'):
                    jump += map_hook_rom_and_jump + self.symbols[dest].to_bytes(2, 'little')
            elif pc in (0xe794, 0xcb99):
                jump = bytes.fromhex('cd14cc')  # CALL bridge, then the original printer
            elif pc == 0xd6db:
                jump = bytes.fromhex('c31bcc')  # may still have pristine ROM mapped
            elif pc == 0xdd2c:
                jump += map_hook_rom_and_jump + self.symbols['wipe_end'].to_bytes(2, 'little')
            elif pc == 0xe032:
                jump = bytes.fromhex('c32fdd')  # Exit the pass from either ROM view
            elif pc == 0xe356:
                jump += bytes.fromhex('ed9151ffc324e0')  # E359: select view, JP E024
            elif pc == 0xf20c:
                jump += bytes.fromhex('ed9251c39be8')  # F20F: select view, LD A,8
            elif pc == 0xd9f4:
                # Resume the TOSEC snapshot's suspended ROM interrupt with
                # the same visible high ROM as a wipe entered during play.
                jump += bytes.fromhex('ed91511cc33800')  # D9F7: map 28, JP 0038
            original = bytes.fromhex(old)
            if len(jump) > len(original):
                raise ValueError(f'bridge exceeds the checked instructions at {pc:04X}')
            self.sites.append((pc, original[:len(jump)], jump))

        # At E021, BC will be 6144. The native pass starts at E=0 and
        # advances by $1800. The assembler guards other alignments. A zero entry
        # permits the original LD/PUSH loop at the original clock without touching the shadow or hook ROM.
        # DD2F is the live pass-exit bridge. Other lower game sites are
        # restored while E00A runs, then reinstalled on the original exit.
        suspended = [(pc, old, new) for pc, old, new in self.sites
                     if 0xc000 <= pc < 0xe000 and pc != 0xdd2c]
        table = [(pc+i, x, y) for pc, old, new in suspended
                 for i, (x, y) in enumerate(zip(old, new)) if x != y]
        if not 0 < len(table) < 170:
            raise ValueError('wipe site table exceeds its page allocation')
        for offset, which in ((0x900, 1), (0xb00, 2)):
            triples = b''.join(row[0].to_bytes(2, 'little') + bytes((row[which],)) for row in table)
            work[offset:offset+1+len(triples)] = bytes((len(table),)) + triples
        sites = {pc+i for pc, old, _ in self.sites if pc >= 0xe000 or pc == 0xdd2c
                 for i in range(len(old))}
        sites.update((0xe8a7, 0xe8a8, 0xe8a9))
        ranges = (sites, range(self.origin, self.regblock+20), range(0x5800, 0x5b00))
        for high in range(256):
            kinds = [kind for kind, addresses in enumerate(ranges, 1)
                     if any((a - (high << 8)) % 65536 < 6144 for a in addresses)]
            # 0 = native, 1 = virtual, 2 = pristine ROM, 3 = compare attributes.
            # A mixed range always takes the virtual path.
            work[0x800+high] = kinds[0] if len(kinds) == 1 else int(bool(kinds))
        self.work_page = bytes(work)

    def shadow_page(self, attrs):
        """Only bytes displaced by the patch enter the sparse original-data lookup."""
        page = bytearray(8192)
        original = {pc+i: v for pc, old, _ in self.sites for i, v in enumerate(old)}
        # A title wipe with different HUD colours uses the virtual row reader.
        original.update({0xe8a7: 0x1a, 0xe8a8: 0xa6, 0xe8a9: 0x12})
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

    @staticmethod
    def resume_registers(pc, refresh, return_address):
        if pc == 0x0038 and return_address == 0xe8a9:
            # NEXTREG and JP fetch three M1s before reaching the saved PC.
            return 0xd9f7, (refresh & 128) | ((refresh - 3) & 127)
        return pc, refresh

    def apply(self, snap):
        if snap.is128:
            raise ValueError('48K only')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        stack = snap.sp - 0x4000
        return_address = int.from_bytes(ram[stack:stack+2], 'little')
        title_placement = snap.pc == 0xe75c or (snap.pc == 0x0038 and return_address == 0xe8a9)
        snap.pc, snap.r = self.resume_registers(snap.pc, snap.r, return_address)
        if ram[0xe8a7-0x4000:0xe8aa-0x4000] != bytes.fromhex('1aa612'):
            raise ValueError('unexpected title mask instructions at E8A7')
        for strip in range(1, 6):
            index = 0xd6bd + 4 * strip - 0x4000
            if int.from_bytes(ram[index:index+2], 'little') != 0x5a80 - 128 * strip:
                raise ValueError('unexpected room strip attribute destination')
        for pc,(old,_,_) in SITES.items():
            expected = bytes.fromhex(old)
            i = pc - 0x4000
            if ram[i:i+len(expected)] != expected:
                raise ValueError(f'unexpected instruction at {pc:04X}')
        for pc,old,new in self.sites:
            if ram[pc-0x4000:pc-0x4000+len(old)] != old:
                raise ValueError(f'unexpected patch bytes at {pc:04X}')
            ram[pc-0x4000:pc-0x4000+len(new)] = new
        if title_placement:
            ram[0xd4f5-0x4000:0xd4f8-0x4000] = bytes.fromhex(SITES[0xd4f5][0])
        for i,bank in enumerate((5,2,0)):
            snap.banks[bank] = bytes(ram[i*16384:(i+1)*16384])
        self.extra_banks[13] = self.work_page + self.shadow_page(ram[0x1800:0x1b00])
