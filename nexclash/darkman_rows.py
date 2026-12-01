"""Experimental warehouse row publication for the tape pilot (not a release build)."""
import json
import struct

from . import darkman


def _row_delays():
    # Layout index = 4 * horizontal alignment + vertical tile remainder.
    native_ticks = (93464, 92784, 95192, 92080, 94144, 94008, 96392, 93256)
    native_fetches = (119, 109, 125, 42, 113, 114, 2, 47)
    result = bytearray(8192)
    end = 0x1000
    for core, (base, per_upload, period, fine_ticks) in enumerate((
        ((51973, 51887, 52489, 51711, 52157, 52217, 52813, 52029), 1477, 30, (5, 7, 9)),
        ((47620, 47534, 48136, 47358, 47804, 47864, 48460, 47676), 1441, 24, (4, 6, 7)),
    )):
        fine = {0: b''}
        for ticks in range(1, 128):
            options = [fine[ticks-cost]+op for cost, op in zip(fine_ticks, (b'\x00', b'\x13', b'\x3e\x00'))
                       if ticks-cost in fine]
            if options:
                fine[ticks] = min(options, key=len)
        tails = {}
        for layout, target in enumerate(native_ticks):
            for misses in range(28):
                budget = target-base[layout]-per_upload*misses
                loops, remainder = divmod(budget-40, period)
                fine_time = remainder+40
                if loops < 0:
                    raise ValueError('warehouse uploads exceed native draw time')
                if fine_time not in tails:
                    code = fine[fine_time]+b'\xc9'
                    tails[fine_time] = 0x4000+end
                    result[end:end+len(code)] = code
                    end += len(code)
                offset = 2048*core + 256*layout + 8*misses
                struct.pack_into('<HHB', result, offset, loops+1, tails[fine_time],
                                 (native_fetches[layout]-24) % 128)
    assert end <= 0x1c00  # Room for the two dispatch templates above this point.
    return result


def install(patch, blocks):
    """Add row hooks to an already checked street/photo/warehouse tape patch."""
    def profile(name):
        hooks = json.loads(darkman.PROFILE.with_name(name+'.json').read_text())['hooks']
        return hooks, {key: int(value, 16) for key, value in hooks['syms'].items()}

    rows, addr = profile('darkman_warehouse_rows')
    _, street = profile('darkman_tape_street')
    _, room = profile('darkman_tape_warehouse')
    def block(key):
        return bytes.fromhex(rows[key])

    wh = blocks[36][1:-1]
    def native(pc, length):
        return wh[pc-0x5b00:pc-0x5b00+length]

    for pc, expected in ((0x86b0, 'cd76ac'), (0x86a1, 'cdf09f'), (0xa173, '3af981'),
                         (0xa17f, '8450856f'), (0x9ffd, '031192d0'),
                         (0x9088, 'fe08'), (0x90c0, 'c5cdb2a1')):
        patch.check_tape(blocks, 36, pc-0x5b00, expected)
    supervisor = bytearray(block('supervisor'))
    for name, length in (('photo_sites', 35), ('warehouse_sites', 62)):
        old = street[name]-patch.entry
        new = addr[name]-patch.entry
        supervisor[new:new+length] = patch.extensions[patch.entry][old:old+length]
    # The game-over path paints one last page between two native waits.
    # Keeping the earlier on-exposure publisher here can cost two interrupts.
    start = addr['warehouse_sites']-patch.entry
    patch.check_tape(blocks, 36, 0x9be8-0x5b00, 'cd76ac')
    waits = {0x9be5: (0x9be5, 0xb928), 0x9beb: (0x9be8, addr['entry'])}
    for off in range(start, start+60, 5):
        site, op, target = struct.unpack_from('<HBH', supervisor, off)
        if site in waits:
            assert op == 0xcd and target == room['warehouse_wait']
            pc, target = waits.pop(site)
            struct.pack_into('<HBH', supervisor, off, pc, op, target)
    assert not waits
    patch.extensions[patch.entry] = supervisor
    hooks = bytearray(patch.extensions[room['room_rom']])
    offset = addr['entry']-room['room_rom']
    assert addr['entry'] == room['damage5'] and addr['rom_end'] <= room['warehouse_leave']
    hooks[offset:offset+len(block('rom'))] = block('rom')
    patch.extensions[room['room_rom']] = hooks
    patch.extensions[addr['hit302']] = block('switch')
    patch.extensions[addr['dispatch_start']] = block('objects')

    work = bytearray(patch.extra_banks[61])
    tile = addr['warehouse_tile_loop']
    if work[tile:tile+6] != bytes.fromhex('11000cdd7e02'):
        raise ValueError('unexpected warehouse tile loop')
    for name, label in (('begin', 'begin'), ('finish', 'first_end')):
        off = addr[label]
        work[off:off+len(block(name))] = block(name)
    work[0x100:0x200] = bytes([32])*256
    for i, (pose, x1, x2, p1, p2) in enumerate((
        (9,29,30,9,10), (137,31,30,24,25), (11,30,29,11,14), (139,30,31,26,29)
    )):
        work[0x100+pose] = i*8
        work[i*8:i*8+8] = bytes([26,x1,p1,5,31,x2,p2,5])
    work[8192:] = _row_delays()
    # Each table holds the original and fast preambles, with a second copy
    # preserving Ocean's immediate RET NZ when its title code is active.
    turbo_off = bytes.fromhex('ed910700')
    for ci, (core, name) in enumerate((('302','old'), ('303','new'))):
        hit = b'\xc3'+struct.pack('<H', addr['hit'+core])+turbo_off
        hud = struct.pack('<H', addr['hud'+core])+turbo_off
        original = native(0xa173,3)+native(0xa17f,4)+native(0x86a2,2)+native(0x9ffd,4)
        for page, replacement in enumerate((hit+hud, original)):
            off = 0x80+16*(2*ci+page)
            work[off:off+13] = replacement
            work[off+64:off+77] = original[:3]+replacement[3:]
        off = 0x3c00+128*ci
        work[off:off+40] = native(0x9088,40)
        template = block(name)
        work[off:off+len(template)] = template
        struct.pack_into('<HBHBH', work, off+40, addr[name+'_mid_native'],
                         0xc3, addr[name+'_high'], 0xc3, addr[name+'_low'])
    struct.pack_into('<HH', work, room['damage_targets'], 0x8323, 0x8323)
    patch.extra_banks[61] = bytes(work)
