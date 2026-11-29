"""Build the BraveStarr packed-start trainer diagnostic from the original Go! 128K snapshot."""
import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from nexclash import nxc, z80tonex as z

ROOT = Path(__file__).resolve().parents[2]
TARGET_MD5 = '54806bd3eb71452ae2342a5d034ac015'
TRAINERS = {
    'No gargoyles': [(0, 0x165f, 0xc9), (0, 0x168a, 0xc9)],
    'Keep nine days': [(5, 0x1be8, 0xcd), (5, 0x1be9, 0xe7), (5, 0x1bea, 0xb7)],
    'Start with full firepower': [(5, 0x1beb, 0xec), (5, 0x1bec, 0xc9), (5, 0x1bed, 4)],
}


class PackedStart:
    slot1 = (21, 0x3fc0)
    uses_printer_buffer = True
    setup_call = 0xd000
    extra_banks = {}

    def __init__(self, hooks):
        self.hook_page_data = bytes.fromhex(hooks['page'])
        self.stub_extra = bytes.fromhex(hooks['setup'])

    def apply(self, snapshot):
        bank = bytearray(snapshot.banks[5])
        if bank[0x1dad] != 0xc8 or any(bank[0x1dc0:0x1df5]):
            raise ValueError('Unexpected unpacker or startup tail')
        bank[0x1dad] = 0x20
        snapshot.banks[5] = bytes(bank)


def packed_nex(target):
    game = target.read_bytes()
    if hashlib.md5(game).hexdigest() != TARGET_MD5:
        raise ValueError('Expected the original Go! 128K Z80 snapshot')
    hooks = json.loads((ROOT / 'docs/profiles/bravestarr.json').read_text())['hooks']
    with TemporaryDirectory() as work:
        base = Path(work) / 'packed.nex'
        _, tail, code, _ = z.convert(str(target), base, tail_req=0x5dc0, patch=PackedStart(hooks), quiet=True)
        if tail != 0x5dc0 or len(code) != 53:
            raise ValueError('Startup tail layout changed')
        data = bytearray(z.automap_off(base.read_bytes()))
        # F_SEEK in read_printer expects a 512-byte header, one ULA screen, then bank 5.
        if data[10] or data[139] != 10 or data[14:16] != z.w16(0xde00) or len(data) != 512 + 9 * 16384:
            raise ValueError('Unexpected NEX layout for printer-buffer recovery')
        screen = bytes(z.Z80Snapshot(str(target)).banks[5][:6912])
        data[10] = 2
        data[512:512] = screen
        recovery = bytes.fromhex(hooks['recover'])
        start = len(data) - 16384 + 0x1400
        if any(data[start:start + len(recovery)]):
            raise ValueError('Printer recovery would overwrite setup code')
        data[start:start + len(recovery)] = recovery
        data[14:16] = z.w16(0xd400)
        data[140:142] = z.w16(0xdaff)
        return bytes(data)


def build(target, output):
    data = packed_nex(target)
    game = target.read_bytes()
    with TemporaryDirectory() as work:
        base = Path(work) / 'packed.nex'
        base.write_bytes(data)
        patch, _ = nxc.make(str(target), base, {'file': target.name, 'title': 'BraveStarr trainer diagnostic'},
                            {'build_screen': 'nex', 'fix_label': 'Packed-start diagnostic', 'publisher': 'Go!, 1987'},
                            trainer_blocks=[nxc.trn1(name, pokes) for name, pokes in TRAINERS.items()], rules=[])
        if nxc.patched_bytes(patch, game) != {5: {0x1dad}, 10: None} or nxc.apply(patch, game=game) != data:
            raise ValueError('Game-bank diff or default NEX did not round-trip')
        output.write_bytes(patch)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    build(args.target, args.output)
