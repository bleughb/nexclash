"""Enumerate the retail graphics tables and run the original image generator offline."""

from collections import defaultdict
from struct import pack

from .machine import Machine


def word(data, i):
    return int.from_bytes(data[i : i + 2], "little")


def jobs(memory):
    """Read four graphics slots per stage and the packed five-byte boss job table."""
    entries = set()
    for stage in range(15):
        table = word(memory, 0x8200 + 6 * stage)
        for i in range(4):
            src, mask = word(memory, table + 4 * i), word(memory, table + 4 * i + 2)
            if not src:
                entries.add((0xCE00, 0x7260, 0x734C, "special"))
                break
            entries.add((0xBC00 + i * 0x600, src, mask, "regular"))
    for off in range(0x8300, 0x8391, 5):
        entries.add(
            (memory[off] * 256, word(memory, off + 1), word(memory, off + 3), "job")
        )
    return sorted(entries)


def image(machine, dst, src, mask, mode):
    sim = machine.sim
    r, m = sim.registers, sim.memory
    if mode == "job" and src & 0x8000:
        m[0x5B00:0x5B80] = bytes(128)
        m[0x5B80:0x5C00] = bytes([255]) * 128
        m[0x5B00:0x5B40] = m[src & 0x7FFF : (src & 0x7FFF) + 64]
        m[0x5B80:0x5BA0] = m[mask : mask + 32]
        src, mask = 0x5B00, 0x5B80
    r[6], r[7] = divmod(src, 256)
    r[4], r[5] = divmod(mask, 256)
    r[2], r[3] = divmod(dst, 256)
    r[12] = 0xEB00
    m[0xEB00:0xEB02] = b"\x00\xfb"
    r[24] = 0xA5BB if mode == "special" else 0xA5F7
    sim.run(stop=0xFB00)
    return bytes(m[dst : dst + 0x600])


def decode(key, raw):
    """Return relative byte columns, row numbers, opacity masks and native ink bits."""
    pc, src, height, param = key
    out = []

    def row(y, x, keep, bits):
        mask = bits | (~keep & 255)
        if mask:
            out.append((x, y, mask, bits))

    p = 0
    widths = {0x83FA: 12, 0x84DF: 9, 0x8536: 9, 0x857A: 4, 0x849D: 8, 0x9AF2: 8}
    stride = widths[pc]
    count = 1 if pc == 0x9AF2 else height
    skip = height // 2
    for k in range(count):
        d = raw[p : p + stride]
        if pc == 0x83FA:
            spec = (
                (0, 0, 0, 1),
                (0, -1, 3, 4),
                (0, -2, 6, 7),
                (0, -3, 8, 9),
                (1, 0, 0, 2),
                (1, -1, 3, 5),
                (1, -2, 6, 11),
                (1, -3, 8, 10),
            )
        elif pc in (0x84DF, 0x8536):
            spec = (
                (0, 0, 1, 0),
                (0, -1, 3, 2),
                (0, -2, 5, 4),
                (1, 0, 1, 8),
                (1, -1, 3, 7),
                (1, -2, 5, 6),
            )
        else:
            spec = ()
        for dy, x, keep, ink in spec:
            row(2 * k + dy, x, d[keep], d[ink])
        if pc == 0x849D:
            for i, x in enumerate((0, -1, -2, -3, -3, -2, -1, 0)):
                row(2 * k + i // 4, x, 255, d[i])
        if pc == 0x857A:
            for y in range(2):
                bits = word(d, 2 * y) << (2 * (param - 1))
                row(2 * k + y, 0, 255, bits & 255)
                row(2 * k + y, -1, 255, (bits >> 8) & 255)
        if pc == 0x9AF2:
            for i, v in enumerate(d):
                row(i // 4, i % 4, 255 if i % 4 in (0, 3) else 0, v)
        p += stride
        if pc in (0x83FA, 0x84DF):
            skip -= param
            if skip < 0:
                skip += height
                p += stride
    return out


def pack_shape(rows, patterns):
    left = min((x for x, y, mask, ink in rows), default=0)
    top = min((y for x, y, mask, ink in rows), default=0)
    result = {}
    for x, y, mask, ink in rows:
        dx, dy = x - left, y - top
        tile = result.setdefault((dx // 2, dy // 16), bytearray(128))
        for bit in range(8):
            if mask & (128 >> bit):
                px = (dx % 2) * 8 + bit
                tile[(dy % 16) * 8 + px // 2] |= (1 if ink & (128 >> bit) else 2) << (
                    4 * (1 - px % 2)
                )
    return tuple(
        (
            left * 8 + 16 * x,
            top + 16 * y,
            patterns.setdefault(bytes(tile), len(patterns)),
        )
        for (x, y), tile in sorted(result.items())
    )


def all_keys():
    for base in range(0xBC00, 0xE000, 0x600):
        for off, h in ((0, 2), (8, 3), (0x14, 4), (0x24, 5)):
            for shift in range(1, 5):
                yield 0x857A, base + off, h, shift
        for pc, offsets, rows, max_skip in [
            (0x84DF, [0x38, 0x6E, 0xA4, 0xDA], 6, 1),
            (0x84DF, [0x110, 0x158, 0x1A0, 0x1E8], 8, 2),
            (0x84DF, [0x230, 0x28A, 0x2E4], 10, 1),
            (0x83FA, [0x33E], 10, 1),
            (0x84DF, [0x3B6], 12, 1),
            (0x83FA, [0x422], 12, 1),
            (0x83FA, [0x4B2], 16, 3),
        ]:
            for off in offsets:
                for skip in range(max_skip + 1):
                    yield pc, base + off, rows - skip, skip
    for i in range(7):
        yield 0x8536, 0xE200 + i * 144, 16, 0
    yield 0x8536, 0xDF72, 15, 0
    yield 0x849D, 0xE0D0, 16, 0
    yield 0x849D, 0xE150, 12, 0
    for offset, h in ((0xE1B0, 8), (0xE1D0, 6), (0xE1E8, 4), (0xE1F8, 2)):
        yield 0x857A, offset, h, 1
    for i in range(8):
        yield 0x9AF2, 0x80DE + 4 * i, 2, 0


def source_size(key):
    pc, _, h, b = key
    if pc == 0x9AF2:
        return 8
    stride = {0x83FA: 12, 0x84DF: 9, 0x849D: 8, 0x8536: 9, 0x857A: 4}[pc]
    return stride * (h + (b if pc in (0x83FA, 0x84DF) else 0))


def native_atlas(machine):
    base_mem = bytes(machine.sim.memory)
    # Native stage setup fills this mask before the image generator uses it.
    machine.sim.memory[0xFE00:0xFF02] = bytes([255]) * 258
    variants = defaultdict(set)
    for base in range(0xBC00, 0xE000, 0x600):
        variants[base].add(base_mem[base : base + 0x600])
    for base, src, mask, kind in jobs(base_mem):
        variants[base].add(image(machine, base, src, mask, kind))
    poses = {}
    patterns = {}
    entries = {}
    for key in all_keys():
        pc, src, h, b = key
        base = 0xBC00 + (src - 0xBC00) // 0x600 * 0x600
        n = source_size(key)
        if base in variants and pc != 0x8536:
            offset = src - base
            ins = {data[offset : offset + n] for data in variants[base]}
        else:
            ins = {base_mem[src : src + n]}
        for raw in sorted(ins):
            shape = pack_shape(decode(key, raw), patterns)
            entries[key, raw] = poses.setdefault(shape, len(poses))
    return entries, poses, patterns


KINDS = (0x83FA, 0x84DF, 0x849D, 0x8536, 0x857A, 0x9AF2)
DIR = 32
WORK = 34
FONT = 35
PAT = 36
HEAD = 0x2000


def ptr(page, addr):
    return pack("<BH", page, addr)


class Arena:
    """Place each resolver and pose within one MMU page."""

    def __init__(self, pages):
        self.pages = pages
        self.order = iter([24, 25, 26, 27, 28, 29, 30, 31, 96, 97, 98, 99, 100, 101])
        self.page = None

    def put(self, data):
        if self.page is None or self.pos + len(data) > 8192:
            self.page = next(self.order)
            self.pages[self.page] = bytearray(8192)
            self.pos = 0
        p = self.pos
        self.pages[self.page][p : p + len(data)] = data
        self.pos += len(data)
        return ptr(self.page, HEAD + p)


def resolver(group, poses, arena):
    """Read the source bytes which distinguish the known native images at this key."""
    choices = set(group.values())
    if len(choices) == 1:
        return arena.put(b"\0" + poses[next(iter(choices))])

    # Pick the byte that most reduces the largest ambiguous group.
    def cost(i):
        parts = defaultdict(set)
        for raw, v in group.items():
            parts[raw[i]].add(v)
        return max(map(len, parts.values())), sum(map(len, parts.values()))

    idx = min(range(len(next(iter(group)))), key=cost)
    parts = defaultdict(dict)
    for raw, v in group.items():
        parts[raw[idx]][raw] = v
    assert len(parts) > 1
    return arena.put(
        bytes([len(parts)])
        + pack("<H", idx)
        + b"".join(
            bytes([v]) + resolver(g, poses, arena) for v, g in sorted(parts.items())
        )
    )


def build(snapshot, paint=None):
    machine = Machine(str(snapshot))
    memory = bytes(machine.sim.memory)
    lookup, poses, pats = native_atlas(machine)
    pages = {DIR: bytearray(8192), FONT: bytearray(8192)}
    arena = Arena(pages)

    def tiles(shape):
        return b"".join(pack("<bbH", x // 8, y, i) for x, y, i in shape)

    if paint is None:
        desc = [arena.put(bytes([len(shape)]) + tiles(shape))
                for shape in sorted(poses, key=poses.__getitem__)]
    else:
        from .space_harrier_paint import compile_paint
        lookup, descriptors, pats, palettes = compile_paint(lookup, poses, pats, paint)
        desc = []
        for variants in descriptors:
            data = bytearray()
            for bank, shape in variants:
                data.extend([len(shape), bank])
                data.extend(tiles(shape))
            if len(variants) == 2:
                data[0] |= 128
            desc.append(arena.put(data))
        for i, palette in enumerate(palettes):
            offset = 2048 + 16 * i
            pages[FONT][offset:offset + len(palette)] = bytes(palette)
    grouped = defaultdict(dict)
    for (k, raw), v in lookup.items():
        grouped[k][raw] = v
    buckets = defaultdict(list)
    for (pc, src, h, b), group in sorted(grouped.items()):
        kind = KINDS.index(pc)
        tag = kind ^ h ^ b ^ (src >> 8) ^ (src & 255)
        entry = pack("<BBBH", kind, h, b, src) + resolver(group, desc, arena)
        buckets[tag].append(entry)
    idx = 512
    for k in range(256):
        page = pages[DIR]
        page[2 * k : 2 * k + 2] = pack("<H", HEAD + idx)
        for entry in buckets[k]:
            page[idx : idx + 8] = entry
            idx += 8
        page[idx] = 255
        idx += 1
    # The upper 4 KiB caches the resolved pose at the same offset plus 4096.
    if idx > 4096:
        raise ValueError("Space Harrier pose directory overlaps its runtime cache")
    # Native ROM and game font pairs. Only 8 by 2 dots of each tile are opaque.
    for block, base in enumerate((0x3C00, 0x5D00)):
        for off in range(0, 1024, 2):
            tile = bytearray(128)
            for row, v in enumerate(memory[base + off : base + off + 2]):
                for x in range(8):
                    tile[8 * row + x // 2] |= (1 if v & (128 >> x) else 2) << (
                        4 * (1 - x % 2)
                    )
            i = pats.setdefault(bytes(tile), len(pats))
            n = block * 1024 + off
            pages[FONT][n : n + 2] = pack("<H", i)
    for raw, i in pats.items():
        pg = PAT + i // 64
        if paint is not None and pg >= 92:
            # Two overflow pages in bank 11 keep this set within a 1 MB Next.
            if pg >= 94:
                raise ValueError("Painted tiles exceed the 1 MB atlas")
            pg -= 70
        elif pg >= 92:
            pg += 12
        assert pg < 112
        data = pages.setdefault(pg, bytearray(8192))
        off = i % 64 * 128
        data[off : off + 128] = raw
    return pages
