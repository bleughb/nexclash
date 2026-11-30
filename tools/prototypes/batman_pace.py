"""Build the unstamped Batman pacing experiment using the normal artwork pipeline."""
import argparse
from functools import partial
from pathlib import Path
import sys

from skoolkit.snapshot import get_snapshot

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]

import asm2profile
from nexclash import batman, batman_layer2


# Additional stock instructions displaced by the prototype's runtime installer.
SITES = {
    0x6714: 'cd8067',
    0x6735: '30e6c9',
    0x7F20: 'c3d68e',
    0x840D: '2100a0',
    0x8421: 'cdea82',
    0x8D3C: '3a3f6a',
}


def build(source, output, painted=None, layout=None):
    memory = get_snapshot(str(source))
    for address, hex_bytes in SITES.items():
        expected = bytes.fromhex(hex_bytes)
        if bytes(memory[address:address + len(expected)]) != expected:
            raise ValueError(f'Unexpected timing hook site at {address:04X}')
    blocks, symbols = asm2profile.assemble(str(Path(__file__).with_suffix('.asm')),
                                          asm2profile.sjasm.find())
    exported = batman.load_profile()['hooks']['syms']
    hooks = {'colour': blocks['colour'].hex(),
             'syms': {name: f'{symbols[name]:04X}' for name in exported}}
    factory = partial(batman_layer2.Layer2Patch, hooks=hooks)
    return batman_layer2.build(source, output, painted, layout, patch_factory=factory)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--painted', type=Path)
    parser.add_argument('--layout', type=Path)
    args = parser.parse_args()
    if bool(args.painted) != bool(args.layout):
        parser.error('--painted and --layout go together')
    build(args.source, args.output, args.painted, args.layout)
