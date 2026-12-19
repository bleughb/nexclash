"""Build Cyberun sprite art from the player's 48K image.

Feasibility component. Pose coordinates start at the top left. The native art
reader advances from the bottom row. Palette index 0 is transparent. Index 1
can select any opaque ink, including black.
"""
from dataclasses import dataclass


def word(memory, address):
    return memory[address] | memory[address + 1] << 8


def packed_pattern(rows, left, top):
    """Pack a 16 by 16 tile, padding its right and bottom edges."""
    data = bytearray(128)
    for y, row in enumerate(rows[top:top + 16]):
        for x in range(16):
            bit = left + x
            if bit // 8 < len(row) and row[bit // 8] & (128 >> (bit % 8)):
                data[y * 8 + x // 2] |= 16 if x % 2 == 0 else 1
    return bytes(data)


@dataclass
class Pose:
    address: int
    width: int  # native bytes per row
    height: int
    tiles: dict

    def row(self, atlas, offset):
        """Read one native image byte back from the hardware patterns."""
        if not 0 <= offset < self.width * self.height:
            raise IndexError(offset)
        row, col = divmod(offset, self.width)
        y = self.height - 1 - row
        pattern = atlas.patterns[self.tiles[col // 2, y // 16]]
        index = (y % 16) * 8 + (col % 2) * 4
        value = 0
        for pair in pattern[index:index + 4]:
            value = (value << 2) | ((pair >> 4) << 1) | (pair & 1)
        return value


# Half-open spans of 16-bit pointers used by ADBE / A19F. The small direct
# entries in AF3F..AF54 also feed the extra rectangle call at C0BB.
OBJECT_TABLES = ((0xaf7b, 0xafd7), (0x9894, 0x98d8), (0x98fa, 0x990a),
                 (0xb936, 0xb93a), (0xaf3f, 0xaf55))


class Atlas:
    def __init__(self):
        self.poses = {}
        self.by_byte = {}
        self.patterns = []
        self._ids = {}

    def add(self, key, address, rows):
        width, height = len(rows[0]), len(rows)
        if not width or any(len(row) != width for row in rows):
            raise ValueError("non-rectangular figure")
        top_down = rows[::-1]
        tiles = {}
        for y in range(0, height, 16):
            for x in range(0, width * 8, 16):
                pattern = packed_pattern(top_down, x, y)
                if pattern not in self._ids:
                    self._ids[pattern] = len(self.patterns)
                    self.patterns.append(pattern)
                tiles[x // 16, y // 16] = self._ids[pattern]
        pose = Pose(address, width, height, tiles)
        self.poses[key] = pose
        return pose

    @classmethod
    def objects(cls, memory):
        if len(memory) != 65536 or bytes(memory[0xadbe:0xadc8]) != bytes.fromhex('dd4e000600213daf0909'):
            raise ValueError("expected Cyberun's 48K figure table reader")
        atlas = cls()
        headers = {word(memory, a) for lo, hi in OBJECT_TABLES for a in range(lo, hi, 2)}
        for header in sorted(headers):
            width, height = memory[header:header + 2]
            if not 1 <= width <= 6 or not 1 <= height <= 64:
                raise ValueError(f"invalid figure at {header:04x}")
            start = header + 2
            end = start + width * height
            pose = atlas.add(header, start, [memory[i:i + width] for i in range(start, end, width)])
            for address in range(start, end):
                if address in atlas.by_byte:
                    raise ValueError(f"overlapping figure definitions at {address:04x}")
                atlas.by_byte[address] = pose, address - start
        return atlas


def ship_image(memory, parts, cargo, extension):
    """Compose the writable ship picture from retail art for a known configuration.

    Starts with a cleared workspace as at DD41. The caller supplies the fitted
    slot mask, carried cargo ID (or None), and the C905 centre-strip height.
    """
    if not 0 <= parts <= 511 or (cargo is not None and not 0 <= cargo < 9) or not 0 <= extension <= 18:
        raise ValueError("invalid ship configuration")
    base = 0xf6b9
    image = bytearray(0xf800 - base)
    image[0xf755-base:0xf755-base+84] = memory[0xc891:0xc891+84]
    for slot in range(9):
        if not parts & (1 << slot):
            continue
        header = word(memory, 0xaf95 + slot * 2)
        dest = word(memory, 0xafd7 + slot * 2) - base
        width, height = memory[header:header + 2]
        pixels = header + 2
        mask = pixels + width * height
        for y in range(height):
            for x in range(width):
                index = dest + 6 * y + x
                offset = width * y + x
                if memory[mask] != 255:
                    image[index] &= memory[mask + offset]
                image[index] |= memory[pixels + offset]
    if cargo is not None:
        header = word(memory, 0xaf7b + 2 * cargo)
        width, height = memory[header:header + 2]
        for y in range(height):
            for x in range(width):
                value = memory[header + 2 + y * width + x]
                image[y*6 + x+1] ^= value >> 4
                image[y*6 + x+2] ^= (value << 4) & 255
    for y in range(extension):
        image[y*6+2:y*6+4] = memory[0x7721+y*2:0x7723+y*2]
    return bytes(image)


def _trim(rows):
    """Trim empty edges. In a fragment, bit 0 is the leftmost pixel."""
    occupied = [y for y, row in enumerate(rows) if row]
    if not occupied:
        return ()
    rows = rows[occupied[0]:occupied[-1] + 1]
    left = min((row & -row).bit_length() - 1 for row in rows if row)
    return tuple(row >> left for row in rows)


def _mirror(row, width):
    return int(f'{row:0{width}b}'[::-1], 2)


def _fragments(rows, width):
    for side in (16, 8, 4, 2):
        mask = (1 << side) - 1
        for y in range(0, len(rows), max(2, side // 2)):
            for x in range(0, width, min(side, 8)):
                tile = [(row >> x) & mask for row in rows[y:y + side]]
                if any(tile):
                    yield _trim(tile)
                    yield _trim([_mirror(row, side) for row in tile])


def _native_rows(data, width):
    return [int.from_bytes(data[i:i + width], 'big')
            for i in range(0, len(data), width)]


def _ship_fragments(memory, parts, cargo):
    native = _native_rows(ship_image(memory, parts, cargo, 0)[:318], 6)
    yield from _fragments(native[::-1], 48)
    height = 14
    for slot in range(9):
        if parts & (1 << slot):
            header = word(memory, 0xaf95 + 2 * slot)
            height = max(height, memory[header - 1])
    start = 40 - height
    if cargo is not None:
        start = 0
        height += 5
    if parts & 256:
        height += 11
    yield from _fragments(native[start:start + height][::-1], 48)


def _effect_fragments(memory):
    for key in range(14, 19):
        address = word(memory, 0xaf3d + key * 2)
        width = 2 if key <= 16 else 4
        size = width * memory[address]
        rows = _native_rows(memory[address + 1:address + 1 + size], width)
        yield from _fragments(rows[::-1], width * 8)
    for strip in range(6):
        address = word(memory, 0xb8cf + strip * 2)
        rows = []
        for y in range(memory[address]):
            start = address + 1 + 2 * y
            rows.append(int.from_bytes(bytes(memory[start:start + 2]) * 4, 'big'))
        yield from _fragments(rows[::-1], 64)
    for start in (0xb3da, 0xb3e2):
        yield from _fragments(_native_rows(memory[start:start + 8], 8), 64)


def _fade_fragments(memory, rows, width):
    """Model the bottom-up byte rotation at the four native even shifts."""
    for shift in (0, 2, 4, 6):
        for stage in range(1, 8):
            stripe = memory[0xa2fa + stage]
            faded = []
            for row in rows:
                mask = 0
                for _ in range(width + bool(shift)):
                    mask = (mask << 8) | stripe
                    stripe = (stripe >> 1) | ((stripe & 1) << 7)
                if shift:
                    mask >>= 8 - shift
                faded.append(_mirror(row & mask, width * 8))
            faded.reverse()
            for side in (16, 8):
                for y in range(0, len(faded), side):
                    for x in range(0, width * 8, side):
                        shape = _trim([(r >> x) & ((1 << side) - 1)
                                       for r in faded[y:y + side]])
                        if shape:
                            yield shape


def fragment_bank(memory, ship_configs, capacity=12288):
    """Build the bank for the feasibility publisher, ordered by shape ID.

    Each key is a top-down tuple with low bits at the left. Each value is the
    128-byte 4-bit Next pattern. Supply (fitted slot mask, cargo ID or None)
    pairs for the ship configurations in scope. The default bank uses pages
    32 through 223 on a 2 MB Next. Call once when preparing the game image.
    """
    from collections import Counter

    atlas = Atlas.objects(memory)
    shapes = {_trim([row]) for row in range(1, 256)}
    fades = Counter()
    for pose in atlas.poses.values():
        size = pose.width * pose.height
        rows = _native_rows(memory[pose.address:pose.address + size], pose.width)
        shapes.update(_fragments(rows[::-1], pose.width * 8))
        fades.update(_fade_fragments(memory, rows, pose.width))
    for parts, cargo in ship_configs:
        shapes.update(_ship_fragments(memory, parts, cargo))
    shapes.update(_effect_fragments(memory))
    if len(shapes) > capacity:
        raise ValueError(f'{len(shapes)} base fragments exceed capacity {capacity}')
    ranked = sorted(fades.keys() - shapes, key=lambda s: (
        -fades[s], -sum(row.bit_count() for row in s), s))
    shapes.update(ranked[:capacity - len(shapes)])
    bank = {}
    for shape in sorted(shapes):
        rows = [_mirror(row, 16).to_bytes(2, 'big') for row in shape]
        bank[shape] = packed_pattern(rows, 0, 0)
    return bank


def cell_probe(snapshot, output):
    """Build the unstamped, game-driven 48K cell-compositor timing diagnostic."""
    from hashlib import sha256
    import json
    from pathlib import Path

    from . import z80tonex
    from .build import rom48
    from .enginekit import restore_tail
    from .green_beret import PlainPatch, ROM_ORG, ALT_PAGE

    profile = Path(__file__).resolve().parents[1] / 'docs/profiles/cyberun.json'
    hooks = json.loads(profile.read_text())['hooks']
    syms = {k: int(v, 16) for k, v in hooks['syms'].items()}
    rom, cells, collector = (bytes.fromhex(hooks[k]) for k in ('rom', 'cells', 'collector'))
    vectors = (
        ('scratch_and', 0xa6, (0xa6b4, 0xa6ba, 0xa6c0, 0xa6c6, 0xa6cc, 0xa6d2,
                              0xa6e5, 0xa6ec, 0xa6f3, 0xa6f9, 0xa701, 0xa708, 0xa70f, 0xa716, 0xa71d, 0xa724)),
        ('scratch_or', 0xb6, (0xa734, 0xa739, 0xa73e, 0xa743, 0xa748, 0xa74d, 0xa75f,
                             0xa764, 0xa76b, 0xa770, 0xa777, 0xa77c, 0xa783, 0xa788, 0xa78f, 0xa794)),
        ('direct_and', 0xa6, (0xa62b, 0xa631, 0xa637, 0xa63d, 0xa643, 0xa649,
                              0xa7a8, 0xa7b0, 0xa7b8, 0xa7c0, 0xa7c8, 0xa7d0, 0xb365)),
        ('direct_or', 0xb6, (0xa679, 0xa67e, 0xa683, 0xa688, 0xa68d, 0xa692,
                             0xa7d9, 0xa7e0, 0xa7e7, 0xa7ee, 0xa7f5, 0xa7fc, 0xb342)),
    )
    sites = []
    low = bytearray(rom48()[:8192])
    low[0x1000:0x1000+len(collector)] = collector
    for last, stride, row, byte_cost in (
            (0xa647, 6, 120, 33), (0xa7cc, 8, 120, 45),
            (0xa691, 5, 89, 32), (0xa7f9, 7, 89, 45)):
        for width in range(1, 7):
            entry = last - stride * (width - 1)
            low[0xe00 + (entry & 255)] = round((row + width * byte_cost) / 3.5)
    low[0x1d00:0x1e00] = bytes(1 + (v & 7) + 7 * bool((v & 7) and (v & 64)) for v in range(256))
    low[0xf00:0x1000] = bytes(1 + ((v >> 3) & 7) + 7 * bool((v & 56) and (v & 64)) for v in range(256))
    low[0x1f00:] = bytes((i & 0xc0) >> 2 | (i & 31) >> 1 for i in range(256))
    for i, (symbol, op, addresses) in enumerate(vectors, 1):
        vector = i * 8
        low[vector:vector+3] = b'\xc3' + syms[symbol].to_bytes(2, 'little')
        for addr in addresses:
            sites.append((addr, bytes([op, 0x77]), bytes([0xc7 + vector, 0])))
    low[0x30:0x33] = b'\xc3' + syms['fade_and'].to_bytes(2, 'little')
    sites.append((0xa4bd, bytes.fromhex('a677'), bytes.fromhex('f700')))
    sites.append((0xe45d, bytes.fromhex('3244ce'),
                  b'\xcd' + syms['terrain_column'].to_bytes(2, 'little')))
    # The replay retains the five mutable JR displacements. POP DE and
    # INC SP only advance the native art stream. The geometry pass needs
    # addresses alone, so its one-byte stores call RST 28 on a private stack.
    low[0x28:0x2b] = b'\xc3' + syms['terrain_retire'].to_bytes(2, 'little')
    sites.append((0xe24d, bytes.fromhex('473a49ce'),
                  b'\xc3' + syms['terrain_entry'].to_bytes(2, 'little') + b'\x00'))
    for address, name, original in (
        (0xa3df, 'mask_load_clipped', 'e1257c'), (0xa427, 'mask_load', 'e1257c'),
        (0xa534, 'mask_store_clipped', 'd1157a'), (0xa565, 'mask_store', 'd1157a'),
    ):
        sites.append((address, bytes.fromhex(original), b'\xc3' + syms[name].to_bytes(2, 'little')))
    for symbol, original, calls, jumps in (
        ('collide', 0x9056, (0x909e, 0x90ac, 0xb6f4), ()),
        ('ship_collide', 0xba21, (0xc3c5,), ()),
        ('landscape', 0xd0bd, (0xdeb3,), ()),
        ('rect_entry', 0xa303, (0xc0bb,), (0xad24,)),
        ('direct_entry', 0xa59f, (0xc48e, 0xc4e1, 0xc5cf, 0xc691, 0xc774), (0xc2de, 0xc32e)),
        ('strip_entry', 0xb336, (0xb5d0,), ()),
        ('erase_strip_entry', 0xb356, (0xb5cd,), ()),
        ('live_update', 0xc374, (0xf46c, 0xf49e), ()),
        ('native_ending', 0x9f2c, (0xf52a,), ()),
    ):
        for addr in calls + jumps:
            op = b'\xcd' if addr in calls else b'\xc3'
            sites.append((addr, op + original.to_bytes(2, 'little'), op + syms[symbol].to_bytes(2, 'little')))

    for addr, original, name in ((0x9f2c, '2108b7', 'clear_plain'), (0xdcf3, '21c157', 'clear_stripes')):
        sites.append((addr, bytes.fromhex(original), b'\xcd' + syms[name].to_bytes(2, 'little')))
    sites.append((0xaa77, bytes.fromhex('3a205c'),
                  b'\xcd' + syms['pickup_clear'].to_bytes(2, 'little')))
    sites.append((0xd848, bytes.fromhex('3a41ce'),
                  b'\xc3' + syms['landscape_end'].to_bytes(2, 'little')))
    sites.append((0xc99c, bytes.fromhex('d55758'),
                  b'\xc3' + syms['paint_entry'].to_bytes(2, 'little')))
    sites.append((0xdb66, bytes.fromhex('41e57d'),
                  b'\xc3' + syms['scenery_strip'].to_bytes(2, 'little')))
    sites.append((0xf4b7, bytes.fromhex('11ddf4'),
                  b'\xcd' + syms['native_message'].to_bytes(2, 'little')))
    sites.append((0xf24f, bytes.fromhex('463a375c'),
                  b'\xc3' + syms['random_sample'].to_bytes(2, 'little') + b'\x00'))
    originals = bytearray(8192)
    next_offset = 256
    for addr, old, new in sites:
        for offset, (before, after) in enumerate(zip(old, new)):
            if before == after:
                continue
            hi, lo = divmod(addr + offset, 256)
            if not originals[hi]:
                if next_offset + 256 > len(originals):
                    raise ValueError('Cyberun original-byte table exceeds one page')
                originals[hi] = 0x80 + next_offset // 256
                next_offset += 256
            entry = (originals[hi] - 0x80) * 256 + lo
            originals[entry] = before ^ after

    # Indexed by the cell's fallback pen and two packed per-pixel pens.
    pen_pairs = bytes(((pair & 0xf0) or (ink << 4)) | ((pair & 15) or ink)
                      for ink in range(16) for pair in range(256))

    # Page 40 pen keys for the sprite-free test: ink pen at $0800, paper pen
    # plus the FLASH bit at $0900 (the bright-black rule of the pen tables).
    scenery = bytearray(16384)
    scenery[0x800:0x900] = low[0x1d00:0x1e00]
    scenery[0x900:0xa00] = bytes(low[0xf00 + v] | (v & 0x80) for v in range(256))

    solid_pairs = bytes(((pen << 4) if mask & (2 << shift) else 0) |
                        (pen if mask & (1 << shift) else 0)
                        for pen in range(16) for shift in (6, 4, 2, 0) for mask in range(256))

    class Probe(PlainPatch):
        def apply(self, snap):
            if snap.is128:
                raise ValueError('expected Cyberun 48K')
            ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
            start, stop = 0xe249, 0xe2bd
            original = bytes(ram[start-0x4000:stop-0x4000])
            if sha256(original).hexdigest() != '7aa92b5a71e2094115e0a3e9cb50393fc31e2fbe18c14f2e9600b781e142af8c':
                raise ValueError('unexpected Cyberun terrain plot')
            copy = bytearray(original)
            for addr in (0xe25b, 0xe264, 0xe269, 0xe284, 0xe285, 0xe28a, 0xe2a3,
                         0xe2a6, 0xe2a7, 0xe2ad, 0xe2b2, 0xe2b8, 0xe2b9):
                copy[addr-start] = 0
            for addr in (0xe25c, 0xe260, 0xe265, 0xe267, 0xe26a, 0xe26c,
                         0xe2a8, 0xe2ac, 0xe2af, 0xe2b1, 0xe2b7):
                copy[addr-start] = 0xef
            for addr in (0xe24a, 0xe286, 0xe28b, 0xe2a0, 0xe2b3, 0xe2ba):
                offset = addr-start+1
                dest = int.from_bytes(copy[offset:offset+2], 'little') - start
                assert 0 <= dest < len(copy)
                copy[offset:offset+2] = (syms['terrain_copy'] + dest).to_bytes(2, 'little')
            copy[0xe296-start:0xe299-start] = bytes(3)
            copy[0xe280-start] = 0xc9
            live_cells = bytearray(cells)
            offset = syms['terrain_copy'] - syms['cells_init']
            live_cells[offset:offset+len(copy)] = copy
            for addr, old, new in sites:
                off = addr - 0x4000
                if ram[off:off+len(old)] != old:
                    raise ValueError(f'unexpected Cyberun code at {addr:04x}')
                ram[off:off+len(old)] = new
            for i, bank in enumerate((5, 2, 0)):
                snap.banks[bank] = bytes(ram[i*16384:(i+1)*16384])
            page = bytearray(self.page)
            page[ROM_ORG-8192:ROM_ORG-8192+len(rom)] = rom
            self.page = bytes(page)
            self.slot1 = ALT_PAGE, ROM_ORG + len(rom)
            restore_tail(self, snap)
            self.extra_banks = {12: self.page + bytes(8192), 15: bytes(8192) + live_cells.ljust(8192, b'\0'),
                                16: bytes(16384), 17: bytes(16384), 18: bytes(low) + bytes(originals),
                                19: pen_pairs.ljust(16384, b'\0'), 20: bytes(scenery),
                                21: bytes(16384), 22: bytes(16384), 23: solid_pairs, 24: bytes(16384)}

    patch = Probe()
    patch.name = 'Cyberun cell timing diagnostic'
    patch.tail_addr = 0x5b00
    z80tonex.convert(str(snapshot), str(output), patch=patch, quiet=True)
    path = Path(output)
    path.write_bytes(z80tonex.automap_off(path.read_bytes()))
