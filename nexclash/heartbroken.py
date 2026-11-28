"""Heartbroken's owner-plane adapter. Producers use the 48K bitmap's byte ordering."""
from .pixel_ownership import EMPTY_ROW, OwnerPlane

BITMAP = 0x4000
BACKUP = 0x9500
SAVE_SIZE = 0x1000
# Four ROM prints per 2x2-cell object. The loop index at E5DE selects the object.
ANIMATED = (0xabf3, 0xac00, 0xac1e, 0xac2b)
PICKUP = (0xbc18, 0xbc25, 0xbc5b, 0xbc68)
BOLT = 0xcc33
PRINT_CALLS = (*ANIMATED, *PICKUP, BOLT)


def word(memory, addr):
    return memory[addr] | memory[addr + 1] << 8


def screen_byte(bx, y):
    if not 0 <= y < 192 or not 0 <= bx < 32:
        raise ValueError(f"outside screen: {bx}, {y}")
    return (y & 192) * 32 + (y & 7) * 256 + (y & 56) * 4 + bx


def masked_owner(parent, memory):
    if parent == 0xc682:
        return 1  # player
    if parent == 0xb672:
        return 32 + word(memory, 0xe5de)  # indexed moving foe
    if parent == 0xba6d:
        return 33  # explicit enemy array index 1
    if parent == 0xe2e0:
        return 2  # rescue
    if parent in (0xc459, 0xd42c):
        return 3  # explosion sequence
    if word(memory, 0x5c7b) == 0xff58:
        return 0  # blank eraser restores from the backup on every bit
    raise ValueError(f"unknown masked producer {parent:04x}")


def printer_owner(pc, memory):
    if pc == BOLT:
        return 4
    base = 64 if pc in ANIMATED else 96
    if pc not in ANIMATED + PICKUP:
        raise ValueError(f"unknown figure printer {pc:04x}")
    return base + word(memory, 0xe5de)


class Drawing:
    """Original CPU memory is read-only to the adapter. The game owns its screen writes."""

    def __init__(self):
        self.live = OwnerPlane(6144)
        self.saved = OwnerPlane(SAVE_SIZE)
        self.printer = 0

    def save(self):
        self.saved.copy(0, self.live, 0, SAVE_SIZE)

    def restore(self):
        self.live.copy(0, self.saved, 0, SAVE_SIZE)

    def masked(self, memory, owner, ink, paper):
        """Use the game's aligned scratch and the same source as AND (HL) at E760."""
        bx, y = memory[0xe72e] // 8, 175 - memory[0xe72f]
        width, height = memory[0xe759], memory[0xe752]
        offset, delta = memory[0xe75e], word(memory, 0xe74a)
        for dy in range(height):
            for dx in range(width):
                pos = screen_byte(bx + dx, y + dy)
                src = BITMAP + pos + delta - BACKUP
                if not 0 <= src < SAVE_SIZE:
                    raise ValueError(f"unknown background source {src + BACKUP:04x}")
                addr = 0x5b00 + dy * width + dx
                mask, image = memory[addr + offset], memory[addr]
                self.live.plot(pos, mask, image, owner, ink, paper, self.saved.rows[src])
                yield pos, src, mask, image

    def print_row(self, pos, image, keep, inverse, ink):
        """ROM PO-CHAR byte: (old & keep) ^ image ^ inverse, B=0 for figure glyphs."""
        if self.printer:
            if keep or inverse:
                raise ValueError("unclassified figure printer mode")
            # The routine writes paper through every hole in its one-bit glyph.
            self.live.plot(pos, image, image, self.printer, ink, 0, EMPTY_ROW)
        else:
            if keep == 0:
                self.live.rows[pos] = EMPTY_ROW
            elif keep == 255:
                # A scenery XOR owns the pixels it actually toggles.
                self.live.plot(pos, image ^ inverse, 0, 0, 0, 0)
            else:
                raise ValueError("unclassified ROM printer mode")


def load_profile(present=False, *, timing=False):
    import json
    from pathlib import Path
    name = 'heartbroken_present.json' if present else 'heartbroken.json'
    if timing:
        name = 'heartbroken_timing.json'
    return json.loads((Path(__file__).resolve().parents[1] / 'docs/profiles' / name).read_text())


class Patch:
    """Integrated owner-map diagnostic for the original Atlantis program."""
    name = 'Heartbroken pixel ownership diagnostic'
    uses_printer_buffer = keep_printer_buffer = True
    tail_addr = 0x5f00
    max_tail = 160
    setup_call = 0xd000
    hook_page_data = b''
    altrom = (0x2000, 0x4000)

    def __init__(self, present=False, *, timing=False):
        from .build import rom48
        present = present or timing
        hooks = load_profile(present, timing=timing)['hooks']
        self.symbols = {k: int(v, 16) for k, v in hooks['syms'].items()}
        self.stub_extra = bytes.fromhex(hooks['setup'])
        self.work = bytes.fromhex(hooks['work'])
        code = bytes.fromhex(hooks['rom'])
        rom = bytearray(rom48())
        org = 0x386e
        self.slot1 = (24, org + len(code))
        self.hook_range = (org, org + len(code))
        if any(b != 255 for b in rom[org:org + len(code) + 20]) or rom[0xba8:0xbab] != bytes.fromhex('3e08a7'):
            raise ValueError("unexpected Sinclair ROM at hook site")
        if rom[0x38:0x53] != bytes.fromhex('f5e52a785c2322785c7cb52003fd3440c5d5cdbf02d1c1e1f1fbc9'):
            raise ValueError("unexpected IM 1 handler")
        if present:
            if rom[0xbce:0xbd1] != bytes.fromhex('e1c10d'):
                raise ValueError("unexpected ROM glyph epilogue")
            rom[0xbce:0xbd1] = self.jump('char_end')
        rom[0x38:0x3b] = self.jump('irq')
        rom[org:org + len(code)] = code
        rom[0xba8:0xbab] = self.jump('char_gate')
        self.page = bytes(rom[0x2000:])
        self.altrom_low = (25, bytes(rom[:0x2000]))
        self.extra_banks = {12: self.page + self.altrom_low[1], 15: self.work.ljust(16384, b'\0')}
        self.extra_banks.update((bank, bytes(16384)) for bank in range(16, 22 if present else 21))
        self.sites = [(0xe700, bytes.fromhex('21005b'), self.jump('plot_start')),
                      (0xe74c, bytes.fromhex('dd21005b'), self.jump('masked_gate') + b'\0'),
                      (0xe780, bytes.fromhex('210040'), self.jump('save_gate')),
                      (0xe78d, bytes.fromhex('210095'), self.jump('restore_gate'))]
        self.deferred_sites = []
        if present:
            for pc, old, gate in ((0xe6a8, '11e05b', 'refresh_strip'),
                                  (0x95f6, '210200', 'refresh_title_clear'),
                                  (0xde17, '210200', 'refresh_room_clear'),
                                  (0xff23, '2175eb', 'refresh_attrs')):
                # The first save overwrites this title code. The timing
                # build shows it directly on the ULA before the handoff.
                if timing and pc == 0x95f6:
                    continue
                sites = self.deferred_sites if timing else self.sites
                sites.append((pc, bytes.fromhex(old), self.jump(gate)))
        for pc in PRINT_CALLS:
            dest = 0xf073 if pc == BOLT else 0xfa59
            label = 'bolt_gate' if pc == BOLT else 'anim_gate' if pc in ANIMATED else 'pickup_gate'
            self.sites.append((pc, b'\xcd' + dest.to_bytes(2, 'little'), self.jump(label, 0xcd)))

        if timing:
            self.extra_banks[23] = bytes(16384)  # dirty-word address index in page 46
            self.extra_banks[15] = self.work.ljust(8192, b'\0') + bytes.fromhex(hooks['packet']).ljust(8192, b'\0')
            self.deferred_sites.extend([
                (0xc89d, bytes.fromhex('210100'), self.jump('delay_in')),
                (0xe7f7, bytes.fromhex('11281e'), self.jump('tone_start')),
                (0xde55, bytes.fromhex('210000'), self.jump('clear_cursor')),
            ])
            # The ROM installs these guarded JPs only when an owner producer
            # first runs. Check the assembled address table against the recipe.
            start = self.symbols['direct_sites'] - org
            table = b''.join(pc.to_bytes(2, 'little') + new[1:]
                             for pc, _, new in self.deferred_sites) + bytes(2)
            if code[start:start + len(table)] != table:
                raise ValueError("deferred site table differs from the assembled ROM")
            # Setup fills alt image 0 with the working IRQ and printer. The
            # normal boot tail selects image 1 with the original low ROM.
            self.extra_banks[22] = self.altrom_low[1] + self.page
            passive = bytearray(self.page)
            for gate, wake in [('plot_start', 'wake_plot'), ('save_gate', 'wake_save'),
                               ('restore_gate', 'wake_restore'), ('anim_gate', 'wake_anim'),
                               ('pickup_gate', 'wake_pickup'), ('bolt_gate', 'wake_bolt')]:
                offset = self.symbols[gate] - 0x2000
                passive[offset:offset + 3] = self.jump(wake)
            self.page = bytes(passive)
            self.altrom_low = (25, bytes(rom48()[:0x2000]))
            self.extra_banks[12] = self.page + self.altrom_low[1]

    def jump(self, label, op=0xc3):
        return bytes([op]) + self.symbols[label].to_bytes(2, 'little')

    def apply(self, snap):
        if snap.is128:
            raise ValueError("48K snapshot required")
        bank = bytearray(snap.banks[0])
        middle = bytearray(snap.banks[2])
        for site, old, _ in self.sites + self.deferred_sites:
            data = bank if site >= 0xc000 else middle
            pos = site & 0x3fff
            if data[pos:pos+len(old)] != old:
                raise ValueError(f"unexpected game code at {site:04x}")
        for site, old, new in self.sites:
            data = bank if site >= 0xc000 else middle
            pos = site & 0x3fff
            data[pos:pos+len(old)] = new
        snap.banks[0], snap.banks[2] = bytes(bank), bytes(middle)


def build_diagnostic(snapshot, output, present=False, *, timing=False):
    """Convert a matching start and check both Next boot paths before returning."""
    from pathlib import Path
    from . import nextboot, z80tonex
    patch = Patch(present, timing=timing)
    _, tail, body, _ = z80tonex.convert(str(snapshot), str(output), quiet=True, patch=patch)
    path = Path(output)
    path.write_bytes(z80tonex.automap_off(path.read_bytes()))
    for nexload in (False, True):
        errors = nextboot.check(str(path), str(snapshot), patch, (tail, tail + len(body)), nexload=nexload)
        if errors:
            raise ValueError(f"Heartbroken diagnostic boot failed: {errors}")
    errors = nextboot.automap_check(str(path))
    if errors:
        raise ValueError(f"Heartbroken diagnostic automap check failed: {errors}")


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description="Build the Heartbroken pixel ownership diagnostic NEX")
    parser.add_argument('snapshot')
    parser.add_argument('output')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--timing', action='store_true', help='build the experimental 48K timing candidate')
    mode.add_argument('--present', action='store_true', help='build the border-presentation candidate')
    args = parser.parse_args()
    build_diagnostic(args.snapshot, args.output, args.present, timing=args.timing)
