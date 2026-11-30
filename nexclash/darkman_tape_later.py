"""Install the second tape side's walking renderer after its BK0 checksum (chapter 4) and BK6 checksum (chapter 6)."""
import json
import struct

from . import darkman


def install(patch, blocks):
    hooks = json.loads(darkman.PROFILE.with_name('darkman_tape_later.json').read_text())['hooks']
    address = {k: int(v, 16) for k, v in hooks['syms'].items()}
    for pc, original in ((0x5c36, 'cda1ad'), (0x816b, 'fb76f3'),
                         (0x5cf7, 'cde8a6'), (0x95b7, 'cd1b94'),
                         (0x8e15, '6f2600'), (0x8ee5, '6f2600'),
                         (0x90f0, '6f2600'), (0x9183, '6f2600'),
                         (0xa6e8, '218ca21193a101f800edb0218fa41184a3010a01edb0'
                                  '21fcb21133b201c800edb021b9b0113eaf017a01edb0c9'),
                         # The wipe the render arms after the ending and game over.
                         (0x678e, 'cda1ad'), (0x5d78, 'cda1ad'),
                         # Their first wait, which shows the last drawn page.
                         (0x6785, 'cd1b94'), (0x5d6f, 'cd1b94'),
                         # Chapter 6's exchange: BK6 $2180-$3A07 into bank 0 at $1950.
                         (0xb484, '2180e1dd2150d9018818')):
        patch.check_tape(blocks, 52, pc-0x5b00, original)

    # The matched BK0 directory record selects its original CRC in the loader.
    crc = bytearray(patch.extensions[0x3b00])
    if crc[0x138:0x13a] != bytes.fromhex('43bb'):
        raise ValueError('unexpected second-side BK0 CRC target')
    struct.pack_into('<H', crc, 0x138, address['bk0'])
    if crc[0x14a:0x14c] != bytes.fromhex('43bb'):
        raise ValueError('unexpected second-side BK6 CRC target')
    struct.pack_into('<H', crc, 0x14a, address['bk6'])   # chapter 6's poses
    patch.extensions[0x3b00] = crc
    patch.extensions[address['bk6']] = bytes.fromhex(hooks['bk6'])
    patch.extensions[address['later_entry']] = bytes.fromhex(hooks['gates'])

    work = bytearray(16384)
    for name, label in (('gates', 'later_entry'), ('room', 'room_rom'), ('scene', 'scene'),
                        ('preload', 'prepare'), ('install', 'installed'), ('repay', 'repay'),
                        ('capture', 'worker'), ('timer', 'timer'), ('wipe', 'arm'),
                        ('prepare6', 'prepare6'), ('bk6', 'bk6'), ('wipe6', 'arm6')):
        data = bytes.fromhex(hooks[name])
        start = address[label]
        work[start:start+len(data)] = data
    setup = bytearray(16384)
    for name, label in (('setup', 'setup'), ('clock', 'later_clock')):
        data = bytes.fromhex(hooks[name])
        start = address[label]-0xc000
        setup[start:start+len(data)] = data
    later6 = json.loads(darkman.PROFILE.with_name('darkman_tape_later6.json').read_text())['hooks']
    setup6 = bytearray(16384)
    data = bytes.fromhex(later6['setup'])
    start = int(later6['syms']['setup'], 16) - 0xc000
    setup6[start:start+len(data)] = data
    if {86, 87, 99} & patch.extra_banks.keys():
        raise ValueError('walking work or setup bank already in use')
    # Bank 99 = pages 198-199 (LATER6_SETUP); the chapter 6 atlas uses pages 184-197 at run time.
    patch.extra_banks.update({86: bytes(work), 87: bytes(setup), 99: bytes(setup6)})
