"""Metabolis 48K engine 'metabolis' (nxc 1.0): figures as sprites over the original scenery, an attribute shadow for the
game's own colour reads. Facts: games/metabolis.md; hooks: asm/metabolis_hooks.asm."""
import collections
import json
import os
from pathlib import Path
from . import enginekit
from .build import rom48

PROFILE = Path(__file__).resolve().parents[1] / 'docs/profiles/metabolis.json'
# Site, complete displaced instructions, hook entry and fixed rejoin (if any).
SITES = {
    0xecb2: ('00000000000000', 'irq_clock', None),
    0xecf3: ('cd6dec', None, 0xecf6),
    0xd3b5: ('227cffed4378ff', 'publish_walk', 0xd3bc),
    0xdaeb: ('ed4378ff16053a7eff', 'publish_lift', 0xdaf4),
    0xd01d: ('232304', 'row_clock_cf', 0xd020),
    0xe339: ('232304', 'row_clock_e2', 0xe33c),
    0xcfe6: ('cd76cf', 'entry_clock', 0xcfe9),
    0xe2dc: ('cd76cf', 'entry_clock', 0xe2df),
    0xcfbb: ('d92afcff', 'figure_begin', 0xcfbf),
    0xd02c: ('c1e1d1', 'figure_end', 0xd02f),
    0xe2b1: ('d92afcff', 'overlap_begin', 0xe2b5),
    0xe303: ('c1e1d1', 'overlap_end', 0xe306),
    0xcc11: ('21a05a36001120001936002b3600193600c9', 'hud_clear', None),
    0xcff3: ('56235e', 'gfx_de', 0xcff6),
    0xd030: ('7e2356', 'gfx_ad', 0xd033),
    0xd0ab: ('c5790602e6072807041804', 'bright_x', None),
    0xd0b6: ('c57818f3', 'bright_y', None),
    0xd0ba: ('7ee64020031910f8', None, 0xd0c2),
    0xd0c2: ('c1c9', None, None),
    0xd6db: ('3ec332fbff', 'tile', 0xd6e0),
    0xcb99: ('cd50e1', 'tile_text', 0xe150),
    0xe794: ('cd50e1', 'tile_text', 0xe150),
    0xde09: ('e1c110f4', 'tile_sequence', None),
    0xd19f: ('aefe0a', 'random_xor', 0xd1a2),
    0xd142: ('21426011080047', 'begin_room', 0xd149),
    0xd1f6: ('772377', 'platform', 0xd1f9),
    0xd4f5: ('7efe07', 'place', 0xd4f8),
    0xd521: ('7ee603', 'random_direction', 0xd524),
    0xd5d7: ('7eee42772310f9', 'heart', 0xd5de),
    0xd9f4: ('7e3de6075f7ee6f8b377', 'cycle_down', 0xd9fe),
    0xdd2c: ('7eee5577231b7ab320f6', 'flash', 0xdd36),
    0xdd6c: ('360723', 'final_fill', 0xdd6f),
    0xe00a: ('210058010003', 'start_fill', 0xe018),
    0xe021: ('010018', None, 0xe024),
    0xe032: ('c110e8', None, None),
    0xe024: ('1ad557', 'wipe_de', 0xe027),
    0xe099: ('210058', 'wheel_fill', 0xe0c8),
    0xe002: ('cdade0', 'cycle_up', 0xe005),
    0xe110: ('edb0c9', 'hud_copy', None),
    0xe184: ('12d179', 'text', 0xe187),
    0xe30f: ('56235e', 'row_de', 0xe312),
    0xe345: ('7e2356', 'row_ad', 0xe348),
    0xe351: ('cd9acf', 'paint', 0xe354),
    0xe36b: ('c943fa', 'finish_paint', None),
    0xe72b: ('cd9ad7', 'title_paint', 0xe72e),
    0xe72e: ('76cdfed3', None, 0xe732),
    0xe751: ('c13e01', None, 0xe754),
    0xe8b9: ('c90000', None, None),
    0xcfaa: ('c658', None, 0xcfac),
    0xe88a: ('210058018002', 'title_fill', 0xe890),
    0xe898: ('2100003e08', 'title_pass', 0xe89d),
    0xeb89: ('722310fc', 'hud_left', 0xeb8d),
    0xeb91: ('722310fc', 'hud_right', 0xeb95),
    0xf1a2: ('3e2032eacf', 'rising_done', 0xf1a7),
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
            original = bytes.fromhex(old)
            opcode = 0xcd if pc in (0xe002, 0xe351, 0xe72b) else 0xc3
            if name is None or pc in (0xd01d, 0xe339, 0xcfe6, 0xe2dc):
                # These are checked and saved for temporary runtime edits.
                jump = original
            else:
                jump = bytes((opcode,)) + self.symbols[name].to_bytes(2, 'little')
            if pc in (0xd0ba, 0xe72e, 0xe751, 0xe8b9, 0xcfaa):
                # Verified in apply(). The native bytes can be borrowed temporarily at runtime.
                continue
            if pc == 0xecb2:
                jump = bytes.fromhex('ed91535ac3') + self.symbols[name].to_bytes(2, 'little')
            if pc in (0xd3b5, 0xdaeb):
                jump = bytes.fromhex('ed915427c3') + self.symbols[name].to_bytes(2, 'little')
            if pc == 0xd0ab:
                # D0AE is vacated by the horizontal probe. The native loop
                # branches here on either exit to restore its HL and MMU.
                jump += b'\xc3' + self.symbols['bright_return'].to_bytes(2, 'little')
            elif pc == 0xd0c2:
                jump = bytes.fromhex('18ea')  # JR D0AE
            elif pc == 0xcc11:
                for dest in ('tile_text', 'tile'):
                    jump += map_hook_rom_and_jump + self.symbols[dest].to_bytes(2, 'little')
                jump += original[len(jump):]
            elif pc in (0xe794, 0xcb99):
                jump = bytes.fromhex('cd14cc')  # CALL bridge, then the original printer
            elif pc == 0xd142:
                # The attract wipe can leave pristine high ROM mapped at E77A.
                jump = map_hook_rom_and_jump + self.symbols['begin_room'].to_bytes(2, 'little')
            elif pc == 0xd6db:
                jump = bytes.fromhex('c31bcc')  # may still have pristine ROM mapped
            elif pc == 0xdd2c:
                # Restore the complete checked flash loop on a wipe.
                jump += bytes.fromhex('ed91530bc9') + original[8:]
            elif pc == 0xf20c:
                jump += bytes.fromhex('ed9251c39be8')  # F20F: select view, LD A,8
            elif pc == 0xd9f4:
                # Resume the TOSEC snapshot's suspended ROM interrupt with
                # the same visible high ROM as a wipe entered during play.
                jump += bytes.fromhex('ed91511cc33800')  # D9F7: map 28, JP 0038
            if len(jump) > len(original):
                raise ValueError(f'bridge exceeds the checked instructions at {pc:04X}')
            self.sites.append((pc, original[:len(jump)], jump))

        # The room wipe reads its own executable bytes. Save both complete
        # images, including bytes changed dynamically by the title/room paths.
        table = [(pc + i, old_byte, new_byte)
                 for pc, old, new in self.sites
                 for i, (old_byte, new_byte) in enumerate(zip(old, new))]
        table.extend((0xe8a7 + i, byte, byte)
                     for i, byte in enumerate(bytes.fromhex('1aa612')))
        if not 0 < len(table) <= 255:
            raise ValueError('wipe site table exceeds its page allocation')
        for offset, which in ((0x900, 1), (0x1100, 2)):
            triples = b''.join(row[0].to_bytes(2, 'little') + bytes((row[which],)) for row in table)
            work[offset:offset+1+len(triples)] = bytes((len(table),)) + triples
        # CF9A maps (y, x) to one of 24 rows of 32 attributes.
        # The painter uses the page-27 alias, then returns a game address.
        for value in range(256):
            row = (191-value)//8
            work[0xd00+value] = 0x98+(row>>3) if row>=0 else 0
            work[0xe00+value] = (row*32)&255 if row>=0 else 0
            work[0xf00+value] = value>>3
            work[0x1000+value] = value-0x40 if 0x98<=value<=0x9b else value
        # The normal painter is already on page 26. A resume from game ROM
        # must select that page first. Both entries share the final jump.
        offset = self.symbols['finish_paint'] - 0x2000
        if work[offset:offset+5] != bytes.fromhex('ed91511ac3'):
            raise ValueError('unexpected painter return gateway')
        work[offset:offset+3] = work[offset+4:offset+7]
        attract = bytes.fromhex(hooks['attract'])
        offset = self.symbols['attract_work'] - 0x2000
        work[offset:offset + len(attract)] = attract
        offset = 0x3e00 - 0x2000
        data = bytes.fromhex(hooks['scene'])
        if offset + len(data) > len(work):
            raise ValueError('scene helpers exceed private page 26')
        work[offset:offset+len(data)] = data
        self.work_page = bytes(work)
        self.extra_banks[19] = (bytes.fromhex(hooks['effects']).ljust(8192, b'\0') +
                                bytes.fromhex(hooks['masks']).ljust(8192, b'\0'))
        self.extra_banks[45] = (bytes.fromhex(hooks['irq']).ljust(8192, b'\0') +
                                bytes.fromhex(hooks['title_mix']).ljust(8192, b'\0'))
        self.extra_banks[22] = bytes(16384)  # XOR effect canvas and rendering scratch
        self.sprite_init = bytes.fromhex(hooks['setup'])
        self.title_code = bytes.fromhex(hooks['title'])
        self.native_gates = bytes.fromhex(hooks['gates'])
        self.boot = bytes.fromhex(hooks['boot'])
        self.resume = bytes.fromhex(hooks['resume'])

    def native_start(self, snap, ram):
        """Restore the loader's screen bytes and resume through a read-only Sinclair ROM."""
        syms = self.symbols
        boot = bytearray(8192)
        resume = bytearray(8192)
        offset = syms['boot_setup'] - 0x2000
        boot[offset:offset+len(self.boot)] = self.boot
        # Page 30 runs the native title between HALTs. Mirror its palette setup
        # at the same address that the game renderer uses on page 26.
        offset = syms['sprite_setup'] - 0x2000
        end = syms['sprite_palette'] - 0x2000 + 8
        boot[offset:end] = self.work_page[offset:end]
        offset = syms['title_entry'] - 0x2000
        boot[offset:offset+len(self.title_code)] = self.title_code
        offset = syms['boot_resume']
        resume[offset:offset+len(self.resume)] = self.resume

        # NEXTREG in the alternate ROM selects page 30 for the following JP.
        offset = syms['start_native_boot'] + 4 - 0x2000
        boot[offset:offset+3] = self.page[offset:offset+3]
        offset = syms['boot_screen'] - 0x2000
        boot[offset:offset+64] = ram[:64]

        slot = snap.pc >> 13
        base = slot * 8192
        boot[syms['boot_map_slot'] - 0x2000] = 0x50 + slot
        for site, value in (('boot_stack', base+0x1f00), ('boot_jump', base+syms['boot_resume'])):
            offset = syms[site] - 0x2000
            boot[offset:offset+2] = value.to_bytes(2, 'little')
        for site, value in (('boot_game_sp', snap.sp), ('boot_last_jump', snap.pc-5)):
            offset = syms[site]
            resume[offset:offset+2] = value.to_bytes(2, 'little')
        # POP AF, LD SP, JP, EI/NOP and the two M1 fetches of NEXTREG.
        resume[syms['boot_refresh']] = (snap.r & 128) | ((snap.r - 6) & 127)
        offset = snap.pc - base - 5
        resume[offset:offset+5] = bytes((0xfb if snap.iff1 else 0, 0xed, 0x91,
                                         0x50+slot, 1 if slot == 7 else 0xff))
        self.extra_banks[15] = bytes(boot + resume)

        n = syms['boot_fill_length']
        original = syms['boot_fill_original'] - 0x2000
        prefix = syms['boot_prefix'] - 0x2000
        i = 0xe013 - 0x4000
        if ram[i:i+n] != boot[original:original+n]:
            raise ValueError('unexpected startup fill at E013')
        if any(ram[0xec80-0x4000:0xec80-0x4000+syms['boot_loop_length']]):
            raise ValueError('the startup wipe gateway needs the original padding at EC80')
        ram[i:i+n] = boot[prefix:prefix+n]
        off = 0
        while addr := int.from_bytes(self.native_gates[off:off+2], 'little'):
            length = self.native_gates[off+2]
            start = off+3
            end = start+length
            i = addr-0x4000
            if ram[i:i+length] != self.native_gates[start:end]:
                raise ValueError(f'unexpected native title instructions at {addr:04X}')
            ram[i:i+length] = self.native_gates[end:end+length]
            off = end+length
        snap.pc = syms['start_native_boot']
        snap.iff1 = snap.iff2 = 0

    def sprite_banks(self, ram):
        from .lunar_jetman import _shape, patterns
        pages = {}
        for start, count, page in ((0x9e2a, 128, 32), (0xbb76, 75, 34), (0xceea, 4, 36), (0xc4d7, 8, 48)):
            for index in range(count):
                offset = start - 0x4000 + 32 * index
                ink = {(x, 15-y) for y in range(16) for x in range(16)
                       if ram[offset + 2*y + x//8] & (0x80 >> (x % 8))}
                tile = patterns(_shape(ink, 16, 16, outline=False), 1, 1)
                bank = pages.setdefault(page//2 + index//128, bytearray(16384))
                pos = index%128 * 128
                bank[pos:pos+128] = tile
        # One byte per pixel lets the overlap renderer address both
        # silhouettes without unpacking either one in the frame budget.
        expanded = {}
        for bank, data in pages.items():
            raw = bytearray(32768)
            raw[::2] = bytes(value >> 4 for value in data)
            raw[1::2] = bytes(value & 15 for value in data)
            dest = 25 + 2*(bank-16)
            expanded[dest] = bytes(raw[:16384])
            expanded[dest+1] = bytes(raw[16384:])
        # Title silhouettes are row masks, padded vertically by the renderer.
        # Hidden figures select the zero half of this bank.
        masks = bytearray(16384)
        for page, count, dest in ((32, 64, 0), (33, 64, 2048), (34, 64, 4096),
                                  (35, 11, 6144), (36, 4, 6656)):
            raw = pages[page//2]
            for figure in range(count):
                for y in range(16):
                    row = (page & 1)*8192 + figure*128 + 8*y
                    bits = sum(1 << (15-x) for x in range(16)
                               if (raw[row+x//2] >> (0 if x & 1 else 4)) & 15)
                    offset = 8192 + dest + figure*32 + 2*y
                    masks[offset:offset+2] = bits.to_bytes(2, 'big')
        return {**pages, **expanded, 46: bytes(masks)}

    @staticmethod
    def effect_bank(ram):
        from .lunar_jetman import _shape
        data = bytearray(16384)
        for address, count, first in ((0xb0aa, 40, 0), (0xba2f, 4, 40), (0xca8f, 4, 44)):
            for index in range(count):
                src = address + index*32 - 0x4000
                ink = {(x, 15-y) for y in range(16) for x in range(16)
                       if ram[src+2*y+x//8] & (128 >> (x%8))}
                for (x,y), kind in _shape(ink, 16, 16, outline=False).items():
                    data[256*(first+index)+16*y+x] = kind
        return bytes(data)

    def vertical_banks(self, ram):
        """Two adjacent 16-row patterns for each reachable pair of XOR lanes.

        A visible update of height k+1 toggles at native Y=home-k and
        home-k-1. Reversing the motion cancels the same deltas in reverse.
        A completed descent toggles the one-row delta at home. Its parity
        survives into the next ascent until the room is redrawn.
        """
        from .lunar_jetman import _shape
        banks = {}
        for base, first_bank in ((0xc496, 20), (0xc476, 21)):
            data = bytearray(16384)
            ink = set()
            source = ram[base-0x4000:base-0x4000+32]
            def delta(depth):
                changed = set()
                for y in range(depth + 1):
                    for x in range(16):
                        if source[2*y + x//8] & (128 >> (x % 8)):
                            changed.symmetric_difference_update(((x, depth-y), (x, depth+1-y)))
                return changed
            for level in range(16):
                if level:
                    ink ^= delta(level)
                for parity in range(2):
                    art = _shape(ink ^ (delta(0) if parity else set()), 16, 17, outline=False)
                    start = 512 * (level + 16*parity)
                    for (x, y), kind in art.items():
                        data[start+16*y+x] = kind
            banks[first_bank] = bytes(data)
        return banks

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
            if table >= 0x18 or index >= 256:
                raise ValueError('read-through table exceeds shadow page')
            page[high] = 0x80 + table
            page[256*table+(a&255)] = index
            page[0x1b00+index] = value
        page[0x1800:0x1b00] = attrs
        return page

    def apply(self, snap):
        if snap.is128:
            raise ValueError('48K only')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        stack = snap.sp - 0x4000
        return_address = int.from_bytes(ram[stack:stack+2], 'little')
        title_placement = snap.pc == 0xe75c or (snap.pc == 0x0038 and return_address == 0xe8a9)
        if ram[0xe8a7-0x4000:0xe8aa-0x4000] != bytes.fromhex('1aa612'):
            raise ValueError('unexpected title mask instructions at E8A7')
        if ram[0xd6f3-0x4000:0xd6fa-0x4000] != bytes.fromhex('227affdd218cff'):
            raise ValueError('unexpected first player return at D6F3')
        if ram[0xe035-0x4000:0xe043-0x4000] != bytes.fromhex('c9e5c511003c6f260029292919cd'):
            raise ValueError('unexpected wipe return and following routine')
        for strip in range(1, 6):
            index = 0xd6bd + 4 * strip - 0x4000
            if int.from_bytes(ram[index:index+2], 'little') != 0x5a80 - 128 * strip:
                raise ValueError('unexpected room strip attribute destination')
        for pc,(old,_,_) in SITES.items():
            expected = bytes.fromhex(old)
            i = pc - 0x4000
            if ram[i:i+len(expected)] != expected:
                raise ValueError(f'unexpected instruction at {pc:04X}')
        self.extra_banks.update(self.sprite_banks(ram))
        self.extra_banks.update(self.vertical_banks(ram))
        self.extra_banks[23] = self.effect_bank(ram)
        if title_placement and snap.im == 1:
            self.setup_call, self.stub_extra = None, b''
            self.native_start(snap, ram)
        else:
            self.setup_call, self.stub_extra = 0xd000, self.sprite_init
            self.extra_banks.pop(15, None)
            for pc, old, new in self.sites:
                i = pc - 0x4000
                if ram[i:i+len(old)] != old:
                    raise ValueError(f'unexpected patch bytes at {pc:04X}')
                ram[i:i+len(new)] = new
        for i, bank in enumerate((5, 2, 0)):
            snap.banks[bank] = bytes(ram[i*16384:(i+1)*16384])
        self.extra_banks[13] = self.work_page + self.shadow_page(ram[0x1800:0x1b00])


TARGET_MD5 = '3ed7616a0f06647a0a97e0027291d897'      # Metabolis (1985)(Gremlin Graphics Software).z80
SCREEN_MD5 = '2aa792ea0cd7ab9e16cd47402caf48db'      # the tape's loading picture
TRAINERS = (('No life-force loss', 0xD7D9, 0x2A, 0xC9), ('Steady heartbeat', 0xD5C0, 0x3D, 0xB7))


def package(game, screen_path, output):
    """The owner's menu patch: the clash fix built from the original dump, both trainers (off), the loading picture."""
    import hashlib
    import tempfile
    from . import nxc
    game, output = Path(game), Path(output)
    if hashlib.md5(game.read_bytes()).hexdigest() != TARGET_MD5:
        raise ValueError('expected the original Gremlin Graphics dump')
    screen = Path(screen_path).read_bytes()
    if hashlib.md5(screen).hexdigest() != SCREEN_MD5:
        raise ValueError('expected the original tape loading picture')
    with tempfile.TemporaryDirectory() as directory:
        nex = Path(directory) / 'metabolis.nex'
        build(game, nex, screen)
        banks = nxc.nex_banks(nex.read_bytes())
        blocks = []
        for name, pc, old, new in TRAINERS:
            if banks[0][pc - 0xC000] != old:
                raise ValueError(f'unexpected trainer byte at {pc:04X}')
            blocks.append(nxc.trn1(name, [(0, pc - 0xC000, new)]))
        patch, _ = nxc.make(str(game), str(nex), dict(file=game.name, title='Metabolis'),
                            dict(title='Metabolis', fix_label='Colour clash', build_screen='nex',
                                 notes='Figures as hardware sprites over the original scenery.'),
                            trainer_blocks=blocks, nonce=bytes(range(16)), master=bytes(range(nxc.MASTER_SIZE)))
    for mask in range(4):
        chosen = [i for i in range(2) if mask & (1 << i)]
        result = nxc.apply(patch, str(game), chosen=[i + 1 for i in chosen])
        bank = bytearray(banks[0])
        for i in chosen:
            bank[TRAINERS[i][1] - 0xC000] = TRAINERS[i][3]
        if nxc.nex_banks(result) != banks | {0: bytes(bank)} or nxc.nex_screen(result) != screen:
            raise ValueError(f'menu patch reconstruction failed for selection {mask}')
    output.write_bytes(patch)


def build(game, nex, screen=None):
    """The build as published: the patch, DivMMC automap off, then the loading screen (when given). -> (patch, tail)"""
    from . import z80tonex
    from .hard_drivin import with_screen
    patch = AttributePatch()
    _, tail_addr, tail, _ = z80tonex.convert(str(game), str(nex), patch=patch, quiet=True)
    Path(nex).write_bytes(z80tonex.automap_off(Path(nex).read_bytes()))
    if screen is not None:
        with_screen(nex, nex, screen)
    return patch, (tail_addr, tail_addr + len(tail))


# --- the engine contract (docs/ENGINE_CONTRACT.md): nexclash.py auto builds the published nxc 1.0 ------------------
# The differential proof (attribute boundaries, wipes, overlaps, pace) is the pilot's and not ported
# (games/metabolis.md): verify reports that as a failure, so a run with recordings never passes. The unit tests and
# negative controls below cover what auto itself checks.
LOAD_SCREEN = 'metabolis.scr'           # the tape's 6,912-byte screen, beside the snapshot: game data, never in this repo
CMP = list(range(0, 24)) + [26, 27]     # every register, R included, not T / MEMPTR


def _profile_path():
    return PROFILE


def load_profile():
    return enginekit.load_profile('metabolis')


def is_metabolis(snap):
    """The Gremlin Graphics 48K release: every patch site holds its original instructions."""
    return snap.machine == '48K' and all(bytes(snap.memory[pc:pc + len(old) // 2]) == bytes.fromhex(old)
                                         for pc, (old, _, _) in SITES.items())


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Not ported: the boundary, wipe, overlap and pace checks are the pilot's scripts (games/metabolis.md)."""
    return collections.Counter({'differential verifier not in the toolkit (games/metabolis.md)!': 1}), {}


def unit_tests(builds, screen=None):
    """builds: (label, .nex bytes): the trainer bytes the menu patch offers hold their originals, and a build with the
    loading screen has the banks of the first build and the screen given. -> Counter, failures end in '!'"""
    from . import nxc
    c = collections.Counter()
    first = nxc.nex_banks(builds[0][1])
    for label, d in builds:
        banks = nxc.nex_banks(d)
        for name, pc, old, _ in TRAINERS:
            ok = banks[0][pc - 0xC000] == old
            c['%s: %s byte original%s' % (label, name, '' if ok else '!')] += 1
        if nxc.nex_screen(d):
            ok = banks == first and nxc.nex_screen(d) == screen
            c['%s: the first build\'s banks and the loading screen%s' % (label, '' if ok else ' differ!')] += 1
    return c


def _one_byte_off(d, bank, offset):
    """The .nex d with one byte of a bank inverted."""
    from .nxc import nex_banks, screen_size, ORDER
    at = 512 + screen_size(d[10]) + 16384 * [b for b in ORDER if d[18 + b]].index(bank) + offset
    assert nex_banks(d)[bank][offset] == d[at]
    return d[:at] + bytes([d[at] ^ 0xFF]) + d[at + 1:]


def negative_controls(nex, z80, tail):
    """Broken inputs the checks must catch: a snapshot with one site byte changed is refused; one game byte inverted
    (0x9000) fails the boot check; a trainer byte changed fails the unit test. -> {control: caught}"""
    from . import z80tonex
    from .nextboot import check
    snap = z80tonex.Z80Snapshot(str(z80))
    b0 = snap.banks[0]
    snap.banks[0] = b0[:0x0FBB] + bytes([b0[0x0FBB] ^ 0xFF]) + b0[0x0FBC:]
    try:
        AttributePatch().apply(snap)
        site = False
    except ValueError:
        site = True
    d = Path(nex).read_bytes()
    neg = Path(str(nex) + '.negative')
    neg.write_bytes(_one_byte_off(d, 2, 0x1000))
    try:
        boot = bool(check(str(neg), str(z80), AttributePatch(), tail=tail, nexload=True)) and \
            not check(str(nex), str(z80), AttributePatch(), tail=tail, nexload=True)
    finally:
        neg.unlink()
    unit = any(k.endswith('!') for k in unit_tests([('negative', _one_byte_off(d, 0, TRAINERS[0][1] - 0xC000))]))
    return {'site check, CFBB changed': site, 'boot check, one byte off': boot, 'unit test, trainer byte': unit}


def auto(a, z80, name, out, say):
    """nexclash.py auto: the published build (with the loading screen when LOAD_SCREEN is beside the snapshot; also
    without), boot-checked, then the unit tests and negative controls."""
    import hashlib
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    say('Game      : %s' % name)
    say('Engine    : metabolis (Metabolis, Gremlin Graphics 48K; nxc 1.0: figures as sprites, attribute shadow)')
    if hashlib.md5(Path(z80).read_bytes()).hexdigest() != TARGET_MD5:
        raise ValueError('expected the original Gremlin Graphics dump (MD5 %s)' % TARGET_MD5)
    p = Path(z80).resolve().parent / LOAD_SCREEN
    screen = p.read_bytes() if p.is_file() else None
    if screen is None:
        say('Loading   : no %s beside the snapshot: builds without the loading screen' % LOAD_SCREEN)
    elif hashlib.md5(screen).hexdigest() != SCREEN_MD5:
        raise ValueError('%s is not the original tape loading picture (MD5 %s)' % (LOAD_SCREEN, SCREEN_MD5))
    from .nextboot import check
    ok, built = True, []
    for label, scr, stem in [('Sprites', None, name + '_sprites')] + ([('Spr+scr', screen, name + '_sprites_loading')]
                                                                        if screen else []):
        path = out / (stem + '.nex')
        patch, tail = build(z80, path, scr)
        d = path.read_bytes()
        built.append((label, d))
        say('%-10s: %s  %s' % (label, path.name, hashlib.md5(d).hexdigest()))
        if scr is None:                 # nextboot reads a .nex without a screen; the other has the same banks (unit)
            bad = check(str(path), str(z80), AttributePatch(), tail=tail, nexload=True)
            ok = ok and not bad
            say('Boot      : %s' % ('simulated, OK (registers, RAM, slots; NEXLOAD\'s printer buffer)' if not bad
                                    else 'MISMATCH %s' % str(bad[:3])[:300]))
            first = (path, tail)
    counts = unit_tests(built, screen)
    fail = {k: v for k, v in counts.items() if k.endswith('!')}
    ok = ok and not fail
    say('Unit      : %s' % dict(counts))
    neg = negative_controls(first[0], z80, first[1])
    missed = [k for k, v in neg.items() if not v]
    ok = ok and not missed
    say('Negatives : %d of %d broken inputs caught%s' % (len(neg) - len(missed), len(neg), '; MISSED %s' % missed if missed else ''))
    rzxs = list(getattr(a, 'rzx', None) or [])
    for r in rzxs:
        c, _ = verify(patch, r)
        say('Verify    : %s: %s' % (os.path.basename(r), dict(c)))
    if not rzxs:
        say('Verify    : not requested; boot evidence only (the differential proof is the pilot\'s: games/metabolis.md)')
    ok = ok and not rzxs
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='Metabolis owner menu patch')
    parser.add_argument('game', type=Path)
    parser.add_argument('-o', '--output', type=Path, required=True)
    parser.add_argument('--screen', type=Path, help='original tape SCR (default: metabolis.scr beside the game)')
    args = parser.parse_args()
    package(args.game, args.screen or args.game.with_name('metabolis.scr'), args.output)
