"""Experimental painted Layer 2 renderer. Build separately from the released look."""
import argparse
from pathlib import Path

from skoolkit.snapshot import get_snapshot

from . import batman, batman_art, z80tonex as Z
from .enginekit import restore_tail
from .green_beret import PlainPatch


SITES = (
    (0x8D39, 'cd3d88', 'scene_begin', 0xCD),
    (0x8DE2, '3ad58c', 'save_source', 0xCD),
    (0x8DF7, '09eb09', 'save_crop', 0xCD),
    (0x8E19, '3ad68c', 'plot', 0xC3),
    (0x8D9A, 'c3ea82', 'scene_copy', 0xC3),
    (0x82EA, '2ad18c', 'display', 0xC3),
    (0x83E3, '210040', 'clear_screen', 0xC3),
)
L2_BANK = 42


class Layer2Patch(PlainPatch):
    name = 'Batman painted Layer 2 experiment'
    tail_addr = 0x7BFF

    def __init__(self, art, rooms, lifted=None, *, hooks=None):
        super().__init__()
        if hooks is None:
            hooks = batman.load_profile()['hooks']
        self.syms = {k: int(v, 16) for k, v in hooks['syms'].items()}
        page = bytearray(self.page)
        code = bytes.fromhex(hooks['colour'])
        page[0x800:0x800 + len(code)] = code
        widths = self.syms['widths'] - 8192
        for addr, (width, _) in batman.BLITS.items():
            page[widths + (addr & 255)] = width
        self.pages = {}
        p, used = 27, 8192
        graphics = batman_art.graphics()
        graphics[0x0e] = graphics[0x17]
        art = dict(art)
        art[0x0e] = lifted if lifted is not None else batman_art.lifted_boot(art[0x17])
        for g, (address, w, h) in graphics.items():
            allocated = ((h + 3) // 4) * 256
            if used + 2 * allocated > 8192:
                p, used = p + 1, 0
                self.pages[p] = bytearray(8192)
            meta = self.syms['metadata'] - 8192 + 4 * g
            page[meta:meta + 4] = bytes((address & 255, used // 256, (used + allocated) // 256, p))
            for y, row in enumerate(art[g]):
                for flipped, pixels in enumerate((row, row[::-1])):
                    at = used + flipped * allocated + y * 64 + 8
                    self.pages[p][at:at + 8*w] = pixels
            used += 2 * allocated
        if p >= 2 * L2_BANK:
            raise ValueError('Painted graphics overlap Layer 2')
        materials = self.syms['room_colours'] - 8192
        page[materials] = len(rooms)
        lookup = bytearray(8192)
        # An aligned room address supplies a 12-bit key. Unmapped rooms
        # retain the painter's fallback palette.
        lookup[4096:] = bytes([255]) * 4096
        for i, (room, tones) in enumerate(rooms.items()):
            lookup[4096 + (room & 0xF0) * 16 + (room >> 8)] = i
            at = materials + 1 + 5*i
            page[at:at+5] = room.to_bytes(2, 'little') + bytes(tones)
        for value in range(256):
            for x in range(8):
                lookup[value*8+x] = (29 if value & (0x100 >> x) else 31) if value & (128 >> x) else 1
            # High nibble is pillar ink, low nibble is the mask.
            for x in range(4):
                bit = 8 >> x
                lookup[2048 + value*4 + x] = 30 if (value >> 4) & bit else 0 if value & bit else 1
        self.pages[26] = lookup
        for p in range(2*L2_BANK, 2*L2_BANK + 6):
            self.pages[p] = bytes([255]) * 8192
        init = [(0x69, 0), (0x12, L2_BANK), (0x70, 0), (0x16, 0), (0x17, 0),
                (0x15, 0), (0x1C, 1), (0x18, 0), (0x18, 255), (0x18, 0), (0x18, 191),
                (0x43, 0x10), (0x40, 0)]
        init += [(0x41, rgb) for rgb in batman_art.PALETTE]
        init += [(0x40, 255), (0x41, 0xE3), (0x14, 0xE3), (0x69, 0x80)]
        address = self.syms['layer_init'] - 8192
        setup = b''.join(Z.nextreg(r, v) for r, v in init)
        page[address:address + len(setup)] = setup
        self.page = bytes(page)

    def apply(self, snap):
        # The title advances the RNG while polling input. Use the stock boot
        # path, then install the display hooks on the first room draw.
        entry = 0x8D35
        original = bytes.fromhex('ed53d38ccd3d88')
        for addr, expected in [(entry, original)] + [
                (addr, bytes.fromhex(old)) for addr, old, _, _ in SITES]:
            if bytes(snap.read(addr+i) for i in range(len(expected))) != expected:
                raise ValueError(f'Unexpected hook site at {addr:04x}')
        new = Z.nextreg(0x51, 24) + b'\xcd' + self.syms['activate'].to_bytes(2, 'little')
        self.sites = [(entry, original, new)]
        ram = bytearray(snap.banks[2])
        offset = entry & 16383
        ram[offset:offset+len(new)] = new
        snap.banks[2] = bytes(ram)
        restore_tail(self, snap)
        private = bytearray(self.page)
        # Before activation IM 2 follows the stock trampoline.
        private[0x19FF:0x1A01] = (0xFFF4).to_bytes(2, 'little')
        self.pages[24] = bytes(private)
        for bank in {p // 2 for p in self.pages}:
            self.extra_banks[bank] = self.pages.get(2*bank, bytes(8192)) + self.pages.get(2*bank+1, bytes(8192))


def build(source, output, painted=None, layout=None, *, patch_factory=None):
    from hashlib import md5
    if md5(Path(source).read_bytes()).hexdigest() not in batman.SUPPORTED_STARTS:
        raise ValueError('Unsupported Batman snapshot')
    memory = get_snapshot(str(source))
    art = batman_art.images(memory)
    base = art[0x17].copy()
    lifted = batman_art.lifted_boot(base)
    if painted:
        batman_art.repaint(art, painted, layout)
        # Carry the owner's paint through on every unanimated pixel.
        lifted = [bytes(c if c != b else p for c, b, p in zip(alt, orig, paint))
                  for alt, orig, paint in zip(lifted, base, art[0x17])]
    if patch_factory is None:
        patch_factory = Layer2Patch
    patch = patch_factory(art, batman_art.room_palettes(memory), lifted)
    Z.convert(str(source), str(output), patch=patch, quiet=True)
    output = Path(output)
    output.write_bytes(Z.automap_off(output.read_bytes()))
    return patch


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('source')
    ap.add_argument('output', nargs='?')
    ap.add_argument('--sheet', type=Path, help='write the painting and reference sheets and layouts')
    ap.add_argument('--painted', type=Path)
    ap.add_argument('--layout', type=Path)
    args = ap.parse_args()
    if bool(args.painted) != bool(args.layout):
        ap.error('--painted and --layout go together')
    if not args.output and not args.sheet:
        ap.error('specify an output NEX or a sheet directory')
    if args.sheet:
        memory = get_snapshot(args.source)
        art = batman_art.images(memory)
        args.sheet.mkdir(parents=True, exist_ok=True)
        batman_art.sheet(art, args.sheet, batman_art.room_palettes(memory)[0x8A40])
    if args.output:
        build(args.source, args.output, args.painted, args.layout)
