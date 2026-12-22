"""The scenery paint hook: what a later Layer 2 paint of the backgrounds needs from a sprite build (owner, 2026-12-22:
painting is required, sprites and scenery). Shared plumbing, no game in it.

Every sprite engine names `scenery_map(peek)` (docs/ENGINE_CONTRACT.md): the attribute map and, where the game draws its
scenery from tiles, the tile map, read from the game's memory as the build runs, so a painter can key a Layer 2 picture
to the same cells later without a new survey. A game with no tile map of its own takes ula_map (the screen's 768
attribute cells); one with a map of its own passes its address and size through tile_map.
"""

ATTRS, CELLS = 0x5800, 768
SCHEMA = 1


def ula_map(peek):
    """peek(addr) -> byte. -> {'schema', 'attrs': 768 bytes (row by row), 'tiles': None, 'source': 'ula'}."""
    return {'schema': SCHEMA, 'attrs': bytes(peek(ATTRS + i) & 0xFF for i in range(CELLS)), 'tiles': None, 'source': 'ula'}


def tile_map(peek, addr, width, height, attrs=True):
    """A game's own tile map: width x height bytes at addr (row by row), with the screen's attribute map (attrs=False:
    none, a game whose scenery colour lives in its tiles). -> the ula_map dict with 'tiles' and 'source': 'tiles'."""
    if not (0 <= addr <= 0xFFFF and width > 0 and height > 0 and addr + width * height <= 0x10000):
        raise ValueError('tile map 0x%X, %d x %d does not fit the 64K view' % (addr, width, height))
    out = ula_map(peek) if attrs else {'schema': SCHEMA, 'attrs': None}
    out.update(tiles={'addr': addr, 'width': width, 'height': height,
                      'bytes': bytes(peek(addr + i) & 0xFF for i in range(width * height))}, source='tiles')
    return out


def selfcheck():
    bad = []
    mem = bytearray(65536)
    mem[ATTRS:ATTRS + CELLS] = bytes((i * 7) & 0xFF for i in range(CELLS))
    mem[0x9000:0x9006] = b'\x01\x02\x03\x04\x05\x06'
    peek = mem.__getitem__
    m = ula_map(peek)
    if m['attrs'] != bytes(mem[ATTRS:ATTRS + CELLS]) or m['tiles'] is not None or m['source'] != 'ula':
        bad.append('ula_map wrong')
    t = tile_map(peek, 0x9000, 3, 2)
    if t['tiles']['bytes'] != b'\x01\x02\x03\x04\x05\x06' or t['attrs'] != m['attrs'] or t['source'] != 'tiles':
        bad.append('tile_map wrong')
    try:
        tile_map(peek, 0xFFFF, 4, 4)
        bad.append('a tile map past 64K was accepted')
    except ValueError:
        pass
    return bad


if __name__ == '__main__':
    b = selfcheck()
    print('scenerypaint selfcheck: %s' % ('PASS' if not b else 'FAIL ' + '; '.join(b)))
    raise SystemExit(1 if b else 0)
