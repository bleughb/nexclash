"""Photo-window descriptors. All actual picture bytes are read by the Z80 from BN1."""
import struct


def colour(index, bright):
    return 1 if not index else index + (8 if bright else 1)


def cursor_lookup():
    table = bytearray(2048)
    for attr in range(128):
        palette = (0, colour(attr >> 3 & 7, attr & 64), colour(attr & 7, attr & 64))
        # Per source bit the ink wins, then the mask chooses paper or transparency.
        kinds = (1, 2, 0, 2)
        for bits in range(16):
            table[attr*16+bits] = 16*palette[kinds[bits >> 2]] + palette[kinds[bits & 3]]
    return table


def window_bank(bn1, scene):
    """Each visible prefix of Ocean's 10 double rows needs at most three strips.
    Share reflected strips within the round. Store only source addresses and
    sprite attributes. One table row is a complete six-sprite update.
    """
    def word(at):
        return int.from_bytes(bn1[at-0xc000:at-0xbffe], 'little')

    faces = set(bn1[0xea0+4*scene:0xea4+4*scene]) | set(range(8, 13))
    if not faces <= set(range(13)):
        raise ValueError('photo face outside the BN1 pointer table')
    rows = bytearray(8192)
    dictionary = {}
    tiles = []
    for face in sorted(faces):
        source = word(0xce6b + 2*face)
        if not 0xc000 <= source <= 0x10000-80:
            raise ValueError('photo source outside BN1')
        pieces = {}
        for end in range(1, 11):
            start = end - (end & -end)
            dy = 2*start
            height = 2*(end-start)
            for half in range(2):
                addr = source + 4*dy + 2*half
                at = addr-0xc000
                lines = tuple(int.from_bytes(bn1[j:j+2], 'big') for j in range(at, at+4*height, 4))
                if lines not in dictionary:
                    tile = len(tiles)
                    tiles.append((addr, height))
                    mirror = tuple(int(f'{v:016b}'[::-1], 2) for v in lines)
                    for key, flags in ((lines,0), (mirror,8), (lines[::-1],4), (mirror[::-1],12)):
                        dictionary.setdefault(key, (tile, flags))
                tile, flags = dictionary[lines]
                pieces[end,half] = (half*16, dy - (16-height if flags & 4 else 0), flags, tile)
        for height in range(11):
            pos = (face*16 + height)*32
            attrs = bytearray()
            n = height
            while n:
                for half in range(2):
                    x,y,flags,tile = pieces[n,half]
                    attrs.extend((x, (20-2*height+y)&255, flags | 0x10, 0xc0 | tile//2, 0x80 | (tile%2)*64))
                n -= n & -n
            while len(attrs)<30:
                attrs.extend((0,0,0,0x40,0x80))
            rows[pos:pos+30] = attrs
    if len(tiles) > 120:
        raise ValueError('photo windows no longer leave six cursor patterns')
    pos = 0x1a00
    for addr,height in tiles:
        struct.pack_into('<HB',rows,pos,addr,height)
        pos += 3
    # The second set has two bright blue ink cells at the top right of
    # the lower windows. The other 43 window rows use bright white ink.
    # Encode the exceptional strips from BN1 at boot, just like the faces.
    accents = {}
    accent_patterns = {}
    for face in sorted(faces) if scene == 1 else ():
        source = word(0xce6b + 2*face) + 3
        for height in (9, 10):
            skip = 20 - 2*height
            lines = bytes(skip) + bn1[source-0xc000:source-0xc000+(4-skip)*4:4]
            if not any(lines):
                continue
            if lines not in accents:
                tile = len(tiles) + len(accents)
                if tile >= 120:
                    raise ValueError('photo accents overlap cursor patterns')
                at = 0x1c00 + len(accents)*5
                struct.pack_into('<HHB', rows, at, source, 0x4000 + tile*128 + skip*8, 4-skip)
                accents[lines] = tile
            accent_patterns[face, height] = accents[lines]
    positions = word(0xceac + 2*scene) - 0xc000
    packets = []
    for slot in range(5):
        column, y = bn1[positions+2*slot:positions+2*slot+2]
        x = 40 + 2*(column & 0xfc)
        page = bytearray(8192)
        for face in faces:
            for height in range(11):
                at = (face*16+height)*32
                for offset in range(at, at+30, 5):
                    dx,dy,flags,pattern,mode = rows[offset:offset+5]
                    sx = x+dx
                    page[offset:offset+5] = bytes((sx&255, (32+y+dy)&255,
                                                  flags | (sx>>8), pattern, mode))
                if slot >= 3 and (face, height) in accent_patterns:
                    # Heights 9 and 10 need four sprites. The fifth draws blue
                    # ink over the original white pixels in the two 8x4 corners.
                    tile = accent_patterns[face, height]
                    sx = x+24
                    page[at+20:at+25] = bytes((sx&255, 32+y, sx>>8,
                                                0xc0 | tile//2, 0x80 | (tile%2)*64))
        packets.append(page)
    return bytes(rows), packets
