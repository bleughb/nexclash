"""Install the road checkpoint renderer in a post-CRC, row-timed tape build."""
import json
import struct

from . import darkman


def install(patch, blocks):
    hooks = json.loads(darkman.PROFILE.with_name('darkman_tape_road.json').read_text())['hooks']
    address = {k: int(v, 16) for k, v in hooks['syms'].items()}
    # Runtime changes are confined to the BN6 road overlay.
    for pc, expected in ((0x86d5, 'cd748b'), (0x8e84, 'ed731b8f'),
                         (0x8e0d, 'ed73818e'), (0x8c0d, 'ed73b68c'),
                         (0x8eae, '32138f'), (0x8e2c, '32788e'),
                         (0x8c41, '32ae8c'), (0x8ab4, '21b6a2'),
                         (0x8ad0, '21b6a2'), (0x8b29, '21b5a2'),
                         (0xad27, 'd910cd'), (0xad34, 'c3de5c')):
        patch.check_tape(blocks, 46, pc-0x8600, expected)

    # Spend part of the existing first-load delay on the road atlas. The
    # continuation uses the 16-bit loop counter prepared by the new gateway.
    delay = bytes.fromhex('06031100001b7bb2c2')
    supervisor = bytearray(patch.extensions[patch.entry])
    at = 0x34a0-patch.entry
    if supervisor[at:at+len(delay)] != delay:
        raise ValueError('unexpected first-load preparation delay')
    struct.pack_into('<BH', supervisor, at, 0xc3, address['start'])
    patch.extensions[patch.entry] = supervisor
    gates = bytes.fromhex(hooks['gates'])
    patch.extensions[address['start']] = gates

    # Lower 8K is the working page. Upper 8K holds the same gateways the
    # alternate ROM exposes after Ocean writes port 7FFD.
    work = bytearray(16384)
    for pc, code in ((address['draw_start'], bytes.fromhex(hooks['draw'])),
                     (address['start'], gates),
                     (address['room_rom'], bytes.fromhex(hooks['hook'])),
                     (address['install'], bytes.fromhex(hooks['install']))):
        work[pc:pc+len(code)] = code

    setup = bytearray.fromhex(hooks['setup'])
    cars = struct.unpack_from('<31H', blocks[46], 1+0xca7)
    warehouse = struct.unpack_from('<73H', blocks[36], 1+0x500c)
    offset = address['road_copies']-address['setup']
    for pose, pointer in enumerate(cars):
        source = warehouse.index(pointer)
        # Two NEXTREGs, LD HL/source, LD DE/destination, LD BC/1024, LDIR.
        expected = bytes.fromhex('ed915300ed9152') + bytes([162+pose//8]) + b'\x21\x00\x60'
        if setup[offset:offset+11] != expected:
            raise ValueError('unexpected road atlas copy')
        setup[offset+3] = 108+source//8
        struct.pack_into('<H', setup, offset+9, 0x6000+1024*(source%8))
        offset += 19
    atlas = bytearray(16384)
    at = address['setup']-0xc000
    atlas[at:at+len(setup)] = setup
    for turn in range(54):
        at = 8192+128*turn
        for row in range(18):
            left = 24+8*min(26, max(0, turn+1-row))
            atlas[at:at+6] = bytes((0x80, 8*row, 0x1c, 2, 0x19, left))
            at += 6
        atlas[at:at+2] = b'\xff\xff'
    if {79, 80} & patch.extra_banks.keys():
        raise ValueError('road work or setup bank already in use')
    patch.extra_banks.update({79: bytes(work), 80: bytes(atlas)})
