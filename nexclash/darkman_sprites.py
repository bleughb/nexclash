"""Resident sprite-pattern experiment on original Ocean gameplay checkpoints."""
import json
import struct
from pathlib import Path

from . import darkman, z80tonex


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
