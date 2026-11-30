"""Decode the native BraveStarr plot geometry. Addresses refer to the unpacked 128K game."""

from functools import lru_cache

from .pixel_ownership import EMPTY_ROW, OwnerPlane


@lru_cache(maxsize=256)
def reverse_byte(value):
    return int(f'{value:08b}'[::-1], 2)


def shape_rows(read, kind, source, height, image_offset, shift):
    """Return native preserve masks and ink ahead of composition, MSB on the left."""
    if kind in ('shot', 'burst'):
        width = 1 if kind == 'shot' else 2
        return tuple(((), tuple(read(source + y * width + x) for x in range(width)))
                     for y in range(height))
    width = 1 if kind == 'small' else 3
    mirror = kind == 'mirror'
    result = []
    for y in range(height):
        start = source + y * width
        def aligned(address, pad):
            line = bytes([read(address + x) for x in range(width)] + [pad])
            bits = int.from_bytes(line, 'big') >> shift
            bits |= ((1 << shift) - 1 if pad else 0) << (8 * len(line) - shift)
            data = bits.to_bytes(len(line), 'big')
            return tuple(reverse_byte(b) for b in reversed(data)) if mirror else tuple(data)
        result.append((aligned(start, 255), aligned(start + image_offset, 0)))
    return tuple(result)


DIRECTORY = 32
FIRST_SHAPE = 33
WORK_PAGE = 56


def shapes():
    # Native pose strides are 2 * height * 3 bytes, including the separate mask.
    for start, end, height in ((0x8400, 0x9480, 32), (0x9540, 0x9fc0, 32),
                               (0x9fc0, 0xa0e0, 24), (0xa0e0, 0xa200, 16),
                               (0xa200, 0xa320, 24), (0x6c20, 0x6da0, 32)):
        for addr in range(start, end, height * 6):
            yield addr, height, 3
    for addr, height in ((0x68cc,32), (0x698c,24), (0x6a1c,16)):
        yield addr, height, 3
    for addr in (*range(0x9500,0x9540,16), *range(0xc780,0xc7c0,16)):
        yield addr, 8, 1


def palette_index(colour, bright):
    return 1 if colour == 0 else colour + (8 if bright else 1)


def figure_paper(height):
    # Most frequent paper among wholly unclashed retail draws, by native format.
    # Bright cyan for the player, actors, pickups and effects. The 16-row actors
    # live predominantly on the normal-yellow floor.
    return palette_index(6, False) if height == 16 else palette_index(5, True)


def build(read, colours=None):
    """Compile native poses, both facings and four horizontal phases into 4bpp.

    Every byte is ready for sprite pattern RAM. Transparent nibbles leave earlier
    figures or scenery visible. No shifted figure or coloured pattern is made in play.
    """
    colours = colours or {}
    row = OwnerPlane(1)
    pages = {}
    def page(n):
        if n not in pages:
            pages[n] = bytearray(8192)
        return pages[n]
    directory = page(DIRECTORY)
    highs = sorted({s >> 8 for s, _, _ in shapes()})
    for group, hi in enumerate(highs):
        ptr = 512 + group * 64
        directory[hi*2:hi*2+2] = ptr.to_bytes(2, 'little')
    assert 512 + len(highs)*64 <= 4096
    shape_page, offset = FIRST_SHAPE, 0
    for index, (addr, height, width) in enumerate(shapes(),1):
        ptr = int.from_bytes(directory[2*(addr>>8):2*(addr>>8)+2], 'little')
        directory[ptr + (addr & 255)//4] = index
        for facing in range(2 if width == 3 else 1):
            for phase in range(4):
                kind = 'small' if width == 1 else 'mirror' if facing else 'large'
                rows = shape_rows(read, kind, addr, height, height*width, phase if facing else phase*2)
                fragments = bytearray()
                for y,(mask,image) in enumerate(rows):
                    for bx,(keep,ink) in enumerate(zip(mask,image)):
                        covered = 255 ^ keep | ink
                        colour = figure_paper(height)
                        # Compile the shared renderer's owned ink and paper samples.
                        # At runtime the two packed nibbles carry this ownership
                        # directly, with zero reserved for the uncovered scenery.
                        row.plot(0, covered, ink, 1, 1, colour, under=EMPTY_ROW)
                        pixels = [sample & 255 for sample in row.rows[0]]
                        if colours:
                            for bit, default in enumerate(pixels):
                                x = bx*8 + bit
                                x = (width+1)*8-1-x-phase if facing else x-phase*2
                                if not default or not 0 <= x < width*8:
                                    continue
                                src = addr + (height+y)*width + x//8
                                entry = colours.get(f'{src:04X}')
                                if entry and entry[:2] == [read(src),read(src-height*width)]:
                                    index = entry[2][x%8]
                                    if not 0 <= index <= 15:
                                        raise ValueError('4bpp paint index outside the sprite palette')
                                    clear = len(entry)>3 and entry[3] & (128 >> (x%8))
                                    pixels[bit] = 0 if clear else index or default
                        fragments.extend(left*16+right for left,right in zip(pixels[::2],pixels[1::2]))
                if offset + len(fragments) > 8192:
                    shape_page += 1
                    offset = 0
                assert shape_page < min(WORK_PAGE, 94)
                at = 4096 + index*32 + (4*facing + phase)*4
                directory[at:at+4] = bytes([shape_page, offset & 255, offset>>8, height])
                page(shape_page)[offset:offset+len(fragments)] = fragments
                offset += len(fragments)
    page(WORK_PAGE)
    page(WORK_PAGE + 1)
    index = page(WORK_PAGE + 2)
    for offset in range(4096):
        y, bx = divmod(offset,36)
        index[4096+offset] = (y//16)*16 + (bx-4)//2 if y < 112 and bx >= 4 else 255
    banks = {}
    for n,data in pages.items():
        bank=banks.setdefault(n//2,bytearray(16384))
        start=(n&1)*8192
        bank[start:start+8192]=data
    return banks
