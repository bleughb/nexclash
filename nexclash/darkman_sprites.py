"""Darkman sprite renderers for original Ocean checkpoints and the tape-start pilot."""
import json
import struct
from pathlib import Path

from . import darkman, darkman_photo, z80tonex


class CheckpointPatch(darkman.LoadPatch):
    redirect = 0xC3  # JP

    def __init__(self, blocks):
        super().__init__(blocks)
        hooks = json.loads(darkman.PROFILE.with_name(self.profile).read_text())['hooks']
        symbols = {k: int(v, 16) for k, v in hooks['syms'].items()}
        origin = symbols[self.block + '_rom']
        code = bytes.fromhex(hooks[self.block])
        page = bytearray(self.page)
        off = origin - 0x2000
        assert self.slot1[1] + 20 <= origin and off + len(code) <= len(page)
        page[off:off + len(code)] = code
        self.page = bytes(page)
        self.extra_banks[12] = self.page + bytes(8192)
        self.altrom = self.altrom0 = (0x2000, origin + len(code))
        self.setup_call = 0xD000
        self.stub_extra = bytes.fromhex(hooks['setup'])
        if 'dma' in hooks:
            work = bytearray(self.extra_banks[13])
            data = bytes.fromhex(hooks['dma'])
            start = symbols['dma_code']
            work[start:start + len(data)] = data
            self.extra_banks[13] = bytes(work)
        self.sites = []
        for pc, expect, label in self.targets:
            old = bytes.fromhex(expect)
            new = struct.pack('<BH', self.redirect, symbols[label]).ljust(len(old), b'\0')
            self.sites.append((pc & 0x3FFF, old, new))

    def apply(self, snap):
        super().apply(snap)
        for (pc, _, _), (offset, old, new) in zip(self.targets, self.sites):
            bank = 5 if 0x4000 <= pc < 0x8000 else self.game_bank
            game = bytearray(snap.banks[bank])
            if game[offset:offset + len(old)] != old:
                raise ValueError(f'{self.block} code differs at bank {bank} offset {offset:04X}')
            game[offset:offset + len(old)] = new
            snap.banks[bank] = bytes(game)


class RopePatch(CheckpointPatch):
    profile = 'darkman_sprites.json'
    game_bank = 6
    block = 'rope'
    targets = ((0xD2F3, 'ed735ed3', 'rope_small'),
               (0xD581, 'ed73ddd5', 'rope_tall'),
               (0xD5E0, 'ed7330d6', 'rope_short'),
               (0xC41C, '316dd1', 'rope_end'))


def walking_sites(big, small):
    # The native Y=0 fast return precedes these two alignment branches.
    return tuple((base + delta, '6f2600', label)
                 for base, offsets, label in ((big, (0x16, 0xE6), 'room_big'),
                                               (small, (0x16, 0xA9), 'room_small'))
                 for delta in offsets)


class WarehousePatch(CheckpointPatch):
    profile = 'darkman_warehouse.json'
    game_bank = 2
    block = 'room'
    targets = walking_sites(0xB34A, 0xB625) + (
        (0xB93B, 'ed792188aa', 'room_flip5'),
        (0xB959, 'ed792188a9', 'room_flip7'),
        (0x8307, 'ed79c1', 'room_bank'))


class StreetPatch(WarehousePatch):
    profile = 'darkman_street.json'
    targets = walking_sites(0x9268, 0x9543) + (
        (0x903F, 'ed793e10', 'room_flip5'),
        (0x9073, 'ed793e18', 'room_flip7'),
        (0x8307, 'ed79c1', 'room_bank'))

    def bind_printer_copy(self, start, destination):
        stub = darkman.nxc.nex_banks(destination.read_bytes())[10][:0x1000]
        site = bytes.fromhex('11005b010001edb0')
        if stub.count(site) != 1:
            raise ValueError('cannot locate the original printer buffer copy')
        pos = stub.index(site)
        addr = int.from_bytes(stub[pos-2:pos], 'little')
        off = addr - 0xC000
        printer = z80tonex.Z80Snapshot(str(start)).banks[5][0x1B00:0x1C00]
        if stub[pos-3] != 0x21 or stub[off:off+256] != printer:
            raise ValueError('printer restore source differs from the checkpoint')
        hooks = json.loads(darkman.PROFILE.with_name(self.profile).read_text())['hooks']
        off = int(hooks['syms']['printer_source'], 16) - self.setup_call
        setup = bytearray(self.stub_extra)
        struct.pack_into('<H', setup, off, addr)
        self.stub_extra = bytes(setup)


class TimedStreetPatch(StreetPatch):
    """Render during Ocean's second regular interrupt wait at the 3.5 MHz game speed."""
    block = 'wait'
    redirect = 0xCD  # Keep the original CALL and its return address.
    targets = ((0x86EB, 'cd2590', 'wait_rom'),)


class LaterPatch(WarehousePatch):
    profile = 'darkman_later.json'
    targets = (
        (0x8965, 'dd21ef92', 'room_batch'),
        (0x9448, 'ed79218884', 'room_flip7'),
        (0xAD9A, 'ed79c9', 'room_damage'),
        (0x8307, 'ed79c1', 'room_bank'))


class RoadPatch(WarehousePatch):
    profile = 'darkman_road.json'
    targets = ((0x5D30, '31005b', 'road_clear5'),
               (0x5D51, '3100db', 'road_clear7'),
               (0x8E84, 'ed731b8f', 'road_car'),
               (0x8E0D, 'ed73818e', 'road_blast'),
               (0x8C0D, 'ed73b68c', 'road_projectile'),
               (0x8BA0, 'ed793e10', 'room_flip5'),
               (0x8BE6, 'ed793e18', 'room_flip7'),
               (0x8307, 'ed79c1', 'room_bank'))


def build(start, tape, dest, engine=RopePatch):
    patch = engine(darkman.tape_blocks(tape))
    z80tonex.convert(str(start), str(dest), quiet=True, patch=patch)
    if isinstance(patch, StreetPatch):
        patch.bind_printer_copy(start, Path(dest))
        z80tonex.convert(str(start), str(dest), quiet=True, patch=patch)
    Path(dest).write_bytes(z80tonex.automap_off(Path(dest).read_bytes()))
    return patch


class TapeStreetPatch(TimedStreetPatch):
    """Install the street, photo and warehouse renderers after Ocean verifies the data."""
    targets = ()

    def __init__(self, blocks):
        super().__init__(blocks)
        street = json.loads(darkman.PROFILE.with_name('darkman_tape_street.json').read_text())['hooks']
        warehouse = json.loads(darkman.PROFILE.with_name('darkman_tape_warehouse.json').read_text())['hooks']
        labels = {k: int(v, 16) for k, v in street['syms'].items()}
        room = {k: int(v, 16) for k, v in warehouse['syms'].items()}
        self.entry = labels['load_street']
        self.setup_call = None
        self.stub_extra = bytes.fromhex(street['setup'])
        supervisor = bytearray.fromhex(street['supervisor'])
        table = labels['warehouse_sites'] - self.entry
        for pc, old, symbol in WarehousePatch.targets:
            self.check_tape(blocks, 36, pc - 0x5B00, old)
            struct.pack_into('<HH', supervisor, table, pc, room[symbol])
            table += 4
        for block, offset, old in ((42, 0xEB, 'cd2590'), (42, 0x2CCD, '3a2990'),
                                   (36, 0x8608-0x5B00, 'cd265d'),
                                   (36, 0x9f35-0x5b00, 'cd265d'), (36, 0x9bf1-0x5b00, 'cd265d')):
            self.check_tape(blocks, block, offset, old)
        photo = json.loads(darkman.PROFILE.with_name('darkman_photo.json').read_text())['hooks']
        symbols = {k: int(v, 16) for k, v in photo['syms'].items()}
        table = labels['photo_sites'] - self.entry
        for pc, old, op, key in ((0xc605, '2128c8', 0xc3, 'gate_enter'),
                                 (0xd022, 'ed73a9d0', 0xc3, 'gate_face'),
                                 (0xc6cf, 'cd08c2', 0xcd, 'flash_off'),
                                 (0xc6e5, 'cd08c2', 0xcd, 'flash_on'),
                                 (0xc753, 'c408c2', 0xc4, 'flash_off'),
                                 (0xc756, '210000', 0xc3, 'gate_leave'),
                                 (0xc4d6, '21c805', 0xc3, 'gate_cursor')):
            self.check_tape(blocks, 40, pc-0xc000, old)
            struct.pack_into('<HBH', supervisor, table, pc, op, symbols[key])
            table += 5
        code = bytearray.fromhex(photo['code'])
        start = symbols['cursor_lookup']
        code[start:start+2048] = darkman_photo.cursor_lookup()
        colours = [0]*32
        for bright in (0,1):
            level = 7 if bright else 5
            for ink in range(8):
                r,g,b = [level if ink & bit else 0 for bit in (2,4,1)]
                colours[darkman_photo.colour(ink, bright)] = r*64 + g*8 + b
        colours[31] = 511
        at = symbols['palette']
        code[at:at+64] = bytes(v for rgb in colours for v in (rgb>>1, rgb&1))
        self.extra_banks[63] = bytes(code).ljust(16384, b'\0')
        for scene in range(3):
            rows, packets = darkman_photo.window_bank(blocks[40][1:-1], scene)
            self.extra_banks[64+2*scene] = rows.ljust(16384, b'\0')
            for slot, packet in enumerate(packets):
                page = 140+scene*5+slot
                bank = bytearray(self.extra_banks.get(page//2, bytes(16384)))
                offset = (page%2)*8192
                bank[offset:offset+8192] = packet
                self.extra_banks[page//2] = bytes(bank)
        self.extensions = {
            0x2600: self.page[0x600:self.altrom[1]-0x2000],
            self.entry: supervisor,
            room['room_rom']: bytes.fromhex(warehouse['room']),
            symbols['gate_enter']: bytes.fromhex(photo['gates']),
        }
        # Add new code to the ROM sources that the startup stub already copies.
        # Keep its two extra LDIR counts, and therefore its boot phase, identical.
        self.altrom = self.altrom0 = (0x2000, self.slot1[1] + 20)
        work = bytearray(16384)
        data = bytes.fromhex(warehouse['dma'])
        work[room['dma_code']:room['dma_code'] + len(data)] = data
        self.extra_banks[61] = bytes(work)
        self.extra_banks[62] = (bytes(0x1000) + bytes.fromhex(warehouse['setup'])).ljust(16384, b'\0')

    @staticmethod
    def check_tape(blocks, block, offset, original):
        old = bytes.fromhex(original)
        if blocks[block][1+offset:1+offset+len(old)] != old:
            raise ValueError(f'unexpected Darkman tape bytes at {block}+{offset:04x}')

    def apply(self, snap):
        super().apply(snap)
        bank = bytearray(snap.banks[2])
        if bank[0x3f64:0x3f67] != bytes.fromhex('cd0cbf'):
            raise ValueError('first bank-load CALL absent at $BF64')
        bank[0x3f64:0x3f67] = struct.pack('<BH', 0xc3, self.entry)
        snap.banks[2] = bytes(bank)


def build_tape_pilot(start, tape, dest):
    dest = Path(dest)
    patch = TapeStreetPatch(darkman.tape_blocks(tape))
    snap, *_ = z80tonex.convert(str(start), str(dest), quiet=True, patch=patch)
    banks = darkman.nxc.nex_banks(dest.read_bytes())
    for number in (z80tonex.ROM48_BANK, z80tonex.ROM128_0_BANK):
        bank = bytearray(banks[number])
        end = patch.altrom[1]
        for address, code in sorted(patch.extensions.items()):
            if not end <= address <= 0x4000-len(code):
                raise ValueError('Darkman ROM extensions overlap or exceed the ROM')
            bank[address:address+len(code)] = code
            end = address + len(code)
        banks[number] = bytes(bank)
    z80tonex.write_nex(str(dest), snap, banks)
    image = bytearray(z80tonex.automap_off(dest.read_bytes()))
    image[8] = 1  # The photo tables use game RAM above 768K.
    dest.write_bytes(image)
    return patch
