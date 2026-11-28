"""Build the unstamped timing experiment from a normal Wanted sprite NEX.

Usage: python tools/prototypes/wanted_monty_mole_pace.py INPUT.nex OUTPUT.nex
The same overlay applies to the title and indoor snapshot builds.
"""
import argparse
import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from nexclash import recolour
from tools import asm2profile


def build(source):
    image = bytearray(source)
    banks = recolour.nex_offsets(image)
    if any(bank not in banks for bank in (0, 2, 5, 12, 13)):
        raise ValueError('expected a Wanted! Monty Mole development sprite NEX')
    for bank, expected in [
        (12, '6f21c3ca7a960a968d08c6c6f1ad6915bc8a5104bbcccd9ffecdc331abf55f79'),
        (13, '1b48d900478087c646793ab016323128f3419aaeeba7148dced7bf75059723da'),
    ]:
        start = banks[bank]
        if hashlib.sha256(image[start:start+16384]).hexdigest() != expected:
            raise ValueError(f'Unexpected development renderer in bank {bank}')

    blocks, symbols = asm2profile.assemble(str(Path(__file__).resolve().with_suffix('.asm')),
                                           asm2profile.sjasm.find())

    def offset(address):
        if address < 0x4000:
            return banks[12] + address - 0x2000
        return banks[(5, 2, 0)[address // 0x4000 - 1]] + (address & 0x3fff)

    def redirect(address, expected, replacement):
        i = offset(address)
        if image[i:i+len(expected)] != expected:
            raise ValueError(f'Unexpected code at 0x{address:04X}')
        image[i:i+len(replacement)] = replacement

    def jump_to(target):
        return b'\xc3' + symbols[target].to_bytes(2, 'little')

    for address, block in [(0x2400, 'timing'), (0x2800, 'death'), (0x2a00, 'title')]:
        i = offset(address)
        image[i:i+len(blocks[block])] = blocks[block]

    for address, original, target in [
        (0xec6f, 'base_e_prepare', 'open_plot'), (0xeca2, 'base_e_prepare', 'open_plot'),
        (0x8f9f, 'base_irq_mine', 'start_irq'), (0x9048, 'base_irq_end_mine', 'finish_irq'),
        (0x8e2c, 'base_e_crusher', 'start_crush'), (0xd254, 'base_e_room_save', 'room_copy'),
    ]:
        redirect(address, jump_to(original), jump_to(target))

    for address, original, target in [
        (0xec44, 'e6f8cb3f', 'close_plot'), (0x95b3, 'dd213fc5', 'open_coal'),
        (0x95e4, 'c110df', 'close_coal'), (0x95e8, 'dd6e02', 'see_coal'),
        (0x8452, '6f2600', 'open_erase'), (0x8487, '2b2b10', 'close_erase'),
        (0x8e76, 'cd9b8e', 'crush_light'), (0x946b, 'c33c94', 'before_halt'),
        (0x9434, '3a4996', 'room_ready'), (0x386e, 'f5ed57', 'map_entry'),
        (0x3904, '3aed3b', 'map_exit'), (0x8d97, 'dd21528d', 'arm'),
        (0x9471, '214a96', 'disarm'),
    ]:
        redirect(address, bytes.fromhex(original), jump_to(target))

    # The private vector is already installed on entry and stays active
    # until the game mappings and stack are back.
    redirect(0x389f, bytes.fromhex('2a8374'), bytes.fromhex('c3b238'))
    redirect(0x38d8, b'\xf3', b'\x00')

    for address, original, target in [
        (0x8d94, 'cd54d2', 'copy'), (0x8f00, 'cde0eb', 'plot'), (0x8f2b, 'cde0eb', 'plot'),
    ]:
        redirect(address, bytes.fromhex(original), b'\xcd' + symbols[target].to_bytes(2, 'little'))
    return image


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    if args.input.resolve() == args.output.resolve():
        parser.error('choose a separate output file for the prototype')
    try:
        result = build(args.input.read_bytes())
        args.output.write_bytes(result)
    except (OSError, ValueError) as error:
        parser.exit(1, f'{parser.prog}: {error}\n')
