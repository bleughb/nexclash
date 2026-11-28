"""Trantor playfield ownership. Addresses use the game's linear back-buffer layout."""

from .pixel_ownership import BITS, EMPTY_ROW, OwnerPlane, sprite_tiles

PIXELS = 0x6400
END = 0x7400
ATTRS = 0x6100
PLAYER_SAVE = 0x7401
LARGE_SAVE = 0xcaa0
PLAYER = 1
PARTICLES = 7
SHIELD = 8


def address(byte_x, y):
    return PIXELS + 32 * y + byte_x


class Drawing:
    """Keep machine addresses even when a masked plot crosses into attributes.

    The low byte of each sample records the producer's original bitmap bit.
    Colour resolution is separate because the game also paints attribute cells.
    """

    def __init__(self):
        self.live = OwnerPlane(65536)
        self.previous = {}

    def save_under(self, bitmap, backing, restore=False):
        for y in range(64):
            src, dest = bitmap + 32 * y, backing + 5 * y
            if restore:
                src, dest = dest, src
            self.live.copy(dest, self.live, src, 5)

    def masked(self, memory, base, image, mirrored, owner):
        for y in range(64):
            for col in range(5):
                data = memory[image + 5 * y + col]
                if mirrored:
                    data = memory[0x6000 + data]
                    offset = 4 - col
                    table = 0xaf00 if col < 3 else 0xae00
                else:
                    offset = col
                    table = 0xae00 if col < 2 else 0xaf00
                addr = base + 32 * y + offset
                cover = data | (255 ^ memory[table + data])
                self.live.plot(addr, cover, data, owner, 1, 0)

    def toggle(self, addr, mask, before, owner):
        """Second XOR of the same bit by this painter recovers its prior sample."""
        if not mask:
            return
        row = list(self.live.rows[addr])
        for i, bit in enumerate(BITS):
            if mask & bit:
                key = (owner, addr, bit)
                if key in self.previous:
                    row[i] = self.previous.pop(key)
                else:
                    self.previous[key] = row[i]
                    row[i] = (owner << 8) | int(not (before & bit))
        self.live.rows[addr] = tuple(row)

    def wipe(self, addr, keep):
        self.live.plot(addr, keep ^ 255, 0, 0, 0, 0)

    def clear(self, base, length):
        self.live.rows[base:base+length] = [EMPTY_ROW] * length

    def patterns(self):
        return sprite_tiles(self.live, 32, 128, address, 255, group_owners=True)


def nibble(attr, ink):
    colour = (attr if ink else attr >> 3) & 7
    return 1 if not colour else colour + (8 if attr & 64 else 1)


class ParticlePatch:
    """Native diagnostic for the two copies bracketed by particle XOR passes."""

    name = 'Trantor particle timing diagnostic'
    uses_printer_buffer = True
    keep_printer_buffer = False
    setup_call = 0xd000
    hook_page_data = b''
    altrom = (0x2000, 0x4000)

    def __init__(self):
        import json
        from pathlib import Path
        from .build import rom48

        profile = Path(__file__).resolve().parents[1] / 'docs/profiles/trantor.json'
        hooks = json.loads(profile.read_text())['hooks']
        self.symbols = {k: int(v, 16) for k, v in hooks['syms'].items()}
        code = bytes.fromhex(hooks['rom'])
        work = bytearray.fromhex(hooks['work'])
        for name, ink in [('ink_table', True), ('paper_table', False)]:
            start = self.symbols[name] - 0x8000
            work[start:start+256] = bytes(nibble(a, ink) for a in range(256))
        rom = bytearray(rom48())
        start = 0x386e
        end = start + len(code)
        if rom[start:end] != bytes([255]) * len(code):
            raise ValueError('unexpected Sinclair ROM hook space')
        rom[start:end] = code
        self.ship_page = bytes.fromhex(hooks['ship'])
        self.setup = bytes.fromhex(hooks['setup'])
        self.stub_extra = self.setup
        self.slot1 = (24, end)
        self.hook_range = (start, end)
        self.page = bytes(rom[0x2000:])
        self.altrom_low = (25, bytes(rom[:0x2000]))
        self.extra_banks = {12: self.page + self.altrom_low[1],
                            15: bytes(work).ljust(16384, b'\0')}
        self.sites = []
        for pc, expected, symbol in (
                (0xe2b3, 'cde8dd', 'capture_gate'), (0xe62d, 'cde8dd', 'capture_gate'),
                (0xe2b6, 'cd3ad5', 'present_gate'), (0xe630, 'cd3ad5', 'present_gate'),
                (0xe2f2, 'cd3ae3', 'death_exit'), (0xe63c, 'af3201db', 'title_exit')):
            op = 0xc3 if symbol == 'title_exit' else 0xcd
            old = bytes.fromhex(expected)
            new = (bytes([op]) + self.symbols[symbol].to_bytes(2, 'little')).ljust(len(old), b'\0')
            self.sites.append((pc, old, new))

    def apply(self, snap):
        if snap.is128:
            raise ValueError('48K snapshot required')
        # The installed patch contains only source addresses and lengths for
        # NEXLOAD's printer-buffer repair. Both source windows are mapped at setup.
        printer = bytes(snap.banks[5][0x1b00:0x1c00])
        banks = {i: bytearray(snap.banks[i]) for i in (0, 5)}
        for addr, old, new in self.sites:
            bank = banks[0 if addr >= 0xc000 else 5]
            pos = addr & 0x3fff
            if bank[pos:pos+len(old)] != old:
                raise ValueError(f'unexpected Trantor instruction at {addr:04x}')
            bank[pos:pos+len(old)] = new
        for index, bank in banks.items():
            snap.banks[index] = bytes(bank)
        windows = ((0x8000, bytes(snap.banks[2])), (0x6000, bytes(snap.banks[5][0x2000:0x3400])))
        runs = bytearray()
        offset = 0
        while offset < len(printer):
            size = min(255, len(printer) - offset)
            while size:
                piece = printer[offset:offset+size]
                addr = next((base + at for base, window in windows
                             if (at := window.find(piece)) >= 0), None)
                if addr is not None:
                    break
                size -= 1
            if not size:
                raise ValueError('cannot restore printer byte from the target')
            runs.extend(addr.to_bytes(2, 'little'))
            runs.append(size)
            offset += size
        self.stub_extra = self.setup + runs + bytes(3)


class OwnershipPatch(ParticlePatch):
    """Playfield diagnostic including the five copier callers and both backing stores."""
    name = 'Trantor playfield ownership timing diagnostic'

    def __init__(self, accelerated=False, border=0):
        super().__init__()
        if border not in (0, 1, 2) or (border and not accelerated):
            raise ValueError('border presentation requires the interrupt clock wrapper')
        work = bytearray(self.extra_banks[15])
        work[self.symbols['border_mode'] - 0x8000] = border
        self.extra_banks[15] = bytes(work)
        self.extra_banks[19] = bytes(16384)
        self.extra_banks[20] = self.ship_page.ljust(16384, bytes(1))
        # Layer 2 is clipped to the first 96 rows (the first 24 KiB).
        for bank in (40, 41):
            self.extra_banks[bank] = bytes(16384)
        self.sites = []
        # Work surfaces for live samples and the per-painter reversible XORs.
        for bank in [*range(16, 19), *range(22, 40)]:
            self.extra_banks[bank] = bytes(16384)
        def hook(pc, old, target, op=0xcd):
            old = bytes.fromhex(old)
            new = bytes([op]) + self.symbols[target].to_bytes(2, 'little')
            self.sites.append((pc, old, new.ljust(len(old), b'\0')))
        for pc, old, target in (
                (0x6d65, 'ed5b4873', 'intro_ship'),
                (0x6dab, '2a4a73', 'intro_flame'),
                (0x6de0, '2a4873', 'intro_erase'),
                (0x7036, 'e5f5219673', 'intro_xor'),
                (0x6bc4, '210050', 'intro_retire')):
            hook(pc, old, target, 0xc3)
        hook(0xd246, 'dd2a82fb', 'right_row', 0xc3)
        hook(0xd2a3, 'dd2a82fb', 'left_row', 0xc3)
        for pc in (0xea77,0xe28b,0xe2b6,0xe630,0xd604):
            hook(pc, 'cd3ad5', 'copy_gate')
        for pc, old, target, op in (
                (0xea36, '21005b', 'scene_gate', 0xc3),
                (0xd240, 'cd00d3', 'player_save', 0xcd),
                (0xd299, 'cd00d3', 'player_save', 0xcd),
                (0xeba0, 'cd06d3', 'save_gate', 0xcd),
                (0xea7a, 'cd21d3', 'player_restore', 0xcd),
                (0xe2a8, 'cd21d3', 'player_restore', 0xcd),
                (0xebcc, 'cd28d3', 'restore_gate', 0xcd),
                (0xebb1, 'cd4ad2', 'large_right', 0xcd),
                (0xebbd, 'cda7d2', 'large_left', 0xcd),
                (0xec0e, '1101ff', 'shift_end' if accelerated else 'object_gate', 0xcd),
                (0xde1a, '1aae77', 'dot_gate', 0xcd),
                (0xeb11, 'b67723', 'shield_gate', 0xcd),
                (0xd5f5, '7ea277', 'wipe_gate', 0xcd),
                (0xd5b6, '210048', 'end_hide', 0xc3),
                (0xe2f2, 'cd3ae3', 'full_death_exit', 0xcd),
                (0xe63c, 'af3201db', 'full_title_exit', 0xc3)):
            if accelerated and target == 'scene_gate':
                target = 'fast_scene'
            hook(pc,old,target,op)
        if accelerated:
            for pc, old, target, op in (
                    (0xebd2, 'e5f5dd7e0d', 'shift_begin', 0xc3),
                    (0xebf1, 'f1e607', 'rotate_begin', 0xc3),
                    (0xeaeb, '3a6bfb', 'fast_done', 0xc3),
                    (0xe62d, 'cde8dd', 'fast_dots', 0xcd),
                    (0xe2b3, 'cde8dd', 'fast_dots', 0xcd),
                    (0xe633, 'cde8dd', 'fast_undots', 0xcd),
                    (0xe2b9, 'cde8dd', 'fast_undots', 0xcd),
                    (0xd5a1, 'cddad5', 'fast_wipe', 0xcd),
                    (0xd5b3, 'cddad5', 'fast_wipe', 0xcd)):
                hook(pc,old,target,op)
        # In a turbo window the RAM thunk runs NEXTREG 7,game_clock,
        # CALL original_ISR, NEXTREG 7,3, RET. It needs writable operands.
        irq_entry = bytes.fromhex('ed910700cd0000ed910703c9')
        self.sites.append((0xfe20, bytes(len(irq_entry)), irq_entry))

    def apply(self, snap):
        from .trantor_atlas import build
        if self.extra_banks[15][self.symbols['border_mode'] - 0x8000]:
            self.extra_banks.update(build(snap.read))
        super().apply(snap)


def build_diagnostic(snapshot, output):
    """Build the sprite timing diagnostic from the Go! release and verify both boot modes."""
    from hashlib import md5
    from pathlib import Path
    from . import nextboot, z80tonex

    if md5(Path(snapshot).read_bytes()).hexdigest() != '50c665e674e5831125889f5e89ff2eec':
        raise ValueError('expected the original Go! 48K Trantor snapshot')
    patch = OwnershipPatch(accelerated=True, border=1)
    _, tail, body, _ = z80tonex.convert(str(snapshot), str(output), tail_req=0x758f,
                                        quiet=True, patch=patch)
    path = Path(output)
    path.write_bytes(z80tonex.automap_off(path.read_bytes()))
    for loader in (False, True):
        errors = nextboot.check(str(path), str(snapshot), patch, (tail, tail + len(body)), nexload=loader)
        if errors:
            raise ValueError(f'Trantor boot check failed: {errors}')
    errors = nextboot.automap_check(str(path))
    if errors:
        raise ValueError(f'Trantor automap check failed: {errors}')


if __name__ == '__main__':
    import argparse

    parser = argparse.ArgumentParser(description='Build the Trantor sprite timing diagnostic')
    parser.add_argument('snapshot')
    parser.add_argument('output')
    args = parser.parse_args()
    build_diagnostic(args.snapshot, args.output)
