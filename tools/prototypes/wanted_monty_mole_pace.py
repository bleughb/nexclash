"""Build the unstamped timing experiment from a normal Wanted sprite NEX.

Usage: python tools/prototypes/wanted_monty_mole_pace.py [--ctc] INPUT.nex OUTPUT.nex
The same overlay applies to the title and indoor snapshot builds.
"""
import argparse
import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from nexclash import recolour
from tools import asm2profile


def install_ctc_start(image, banks, symbols, offset):
    # Match the compact 48K boot tail, bounded to the loader's code. Its
    # preceding JP contains the run address of the relocated tail.
    prefix = bytes.fromhex('01fd1f3e04ed7901fd7f3e30ed79ed910800ed910393ed918c80ed91511831')
    stub = banks[10]
    tail = image.find(prefix, stub, stub + 4096)
    if tail < stub + 14:
        raise ValueError('Missing compact 48K register-restore tail')
    if image[tail-3] != 0xc3 or image[tail-14] != 0x11 or image[tail-6] != 0x32:
        raise ValueError('Unrecognized compact loader tail')
    destination = image[tail-2:tail]
    if image[tail-13:tail-11] != destination:
        raise ValueError('Loader copy and jump addresses differ')
    stack_operand = tail + len(prefix)
    resume = int.from_bytes(destination, 'little') + len(prefix) + 2
    stack_word = image[stack_operand:stack_operand+2]
    if image[stack_operand+2:stack_operand+5] != bytes.fromhex('c1d1e1'):
        raise ValueError('Missing register restore after the stack load')
    stack_slot = offset(symbols['boot_sp'])
    return_slot = offset(symbols['trampoline'] + 1)
    image[stack_slot:stack_slot+2] = stack_word
    image[return_slot:return_slot+2] = resume.to_bytes(2, 'little')
    image[stack_operand-1:stack_operand+2] = b'\xc3' + symbols['boot_measure'].to_bytes(2, 'little')


def build(source, *, ctc=False):
    image = bytearray(source)
    banks = recolour.nex_offsets(image)
    required_banks = (0, 2, 5, 10, 12, 13) if ctc else (0, 2, 5, 12, 13)
    if any(bank not in banks for bank in required_banks):
        raise ValueError('expected a Wanted! Monty Mole development sprite NEX')
    for bank, expected in [
        (12, '6f21c3ca7a960a968d08c6c6f1ad6915bc8a5104bbcccd9ffecdc331abf55f79'),
        (13, '1b48d900478087c646793ab016323128f3419aaeeba7148dced7bf75059723da'),
    ]:
        start = banks[bank]
        if hashlib.sha256(image[start:start+16384]).hexdigest() != expected:
            raise ValueError(f'Unexpected development renderer in bank {bank}')

    assembly = Path(__file__).resolve().with_suffix('.asm')
    if ctc:
        assembly = assembly.with_name('wanted_monty_mole_ctc.asm')
    blocks, symbols = asm2profile.assemble(str(assembly), asm2profile.sjasm.find())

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
    if ctc:
        i = offset(0x2b00)
        if i + len(blocks['extra']) > offset(0x386e):
            raise ValueError('CTC overlay overlaps the base renderer')
        image[i:i+len(blocks['extra'])] = blocks['extra']
        for address, original, target in [
            (0xf64d, 'af214c96', 'scan_flags'),
            (0x3926, 'ed57ea', 'plot_setup_rest'),
            (0xec1b, 'c3ab3a', 'sampled_pixels'),
        ]:
            redirect(address, bytes.fromhex(original), jump_to(target))
        # The two bytes following CALL dispatch name its action.
        redirect(0x3a15, bytes.fromhex('4362'), symbols['timed_strip'].to_bytes(2, 'little'))
        redirect(0x3a1d, bytes.fromhex('8d62'), symbols['timed_floor'].to_bytes(2, 'little'))
        install_ctc_start(image, banks, symbols, offset)
    return image


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ctc', action='store_true', help='build the round 5 pickup and timing experiment')
    parser.add_argument('input', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    if args.input.resolve() == args.output.resolve():
        parser.error('choose a separate output file for the prototype')
    try:
        result = build(args.input.read_bytes(), ctc=args.ctc)
        args.output.write_bytes(result)
    except (OSError, ValueError) as error:
        parser.exit(1, f'{parser.prog}: {error}\n')
