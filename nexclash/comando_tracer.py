"""Comando Tracer (Dinamic, 1989). Build the original-graphics trainer diagnostic."""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile

from . import nextboot, nxc, z80tonex

PROFILE = Path(__file__).resolve().parents[1] / 'docs/profiles/comando_tracer.json'
# Address, original byte, enabled byte. The store at D788 has an FD prefix.
TRAINERS = {
    'Infinite lives': [(0xC5D9, 0x3D, 0x00), (0xDBB0, 0xF2, 0x3A)],
    'Ignore time limit': [(0xC45B, 0xCA, 0x3A), (0xD727, 0xCA, 0x3A)],
    'Infinite energy': [(0xC276, 0xCD, 0x3A)],
    'Keep used colours': [(0xD789, 0x36, 0x22)],
    'Use any colour': [(0xD77E, 0xDD, 0xFD)],
    'Hold to fire': [(0xB586, 0xCA, 0xC3)],
}


class BootSetup:
    uses_printer_buffer = True
    slot1 = altrom = None
    hook_page_data = b''

    def __init__(self, hooks):
        self.setup_call = int(hooks['syms']['setup'], 16)
        self.stub_extra = bytes.fromhex(hooks['setup'])
        self.extra_banks = {}

    def apply(self, snap):
        if snap.banks[5][0x1B00:0x1C00] != snap.banks[0][0x3397:0x3497]:
            raise ValueError('Printer buffer differs from its source at $F397')


def diagnostic(snapshot, tape):
    """Return an NXC keyed to the original 48K TOSEC dump. All trainers start off."""
    profile = json.loads(PROFILE.read_text())
    game = snapshot.read_bytes()
    if hashlib.md5(game).hexdigest() != profile['target_md5']:
        raise ValueError('Expected the original Spanish TOSEC snapshot')
    tape_data = tape.read_bytes()
    screens = [tape_data[start+1:start+6913] for start, length in nxc.tape_blocks(tape_data, nxc.KIND_TAP)
               if length == 6914 and tape_data[start] == 255]
    if len(screens) != 1 or hashlib.md5(screens[0]).hexdigest() != profile['screen_md5']:
        raise ValueError('Expected the release tape with the Comando Tracer loading screen')
    patch = BootSetup(profile['hooks'])
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / 'diagnostic.nex'
        snap, addr, tail, _ = z80tonex.convert(snapshot, out, int(profile['tail'], 16), patch=patch, quiet=True)
        nex = bytearray(z80tonex.automap_off(out.read_bytes()))
        nex[10] = 2
        nex[512:512] = screens[0]
        out.write_bytes(nex)
        errors = nextboot.check(out, snapshot, patch, tail=(addr, addr+len(tail)), nexload=True,
                                sysrom=nextboot.system_rom3()[0])
        if errors:
            raise ValueError(f'Diagnostic boot differs from the snapshot: {errors}')
        trainers = []
        for name, edits in TRAINERS.items():
            pokes = []
            for address, original, enabled in edits:
                bank, offset = nxc.poke_bank(8, address, snap)
                if snap.banks[bank][offset] != original:
                    raise ValueError(f'{name}: unexpected byte at ${address:04X}')
                pokes.append((bank, offset, enabled))
            trainers.append(nxc.trn1(name, pokes))
        packed, stats = nxc.make(snapshot, out, {'file': snapshot.name, 'title': 'Comando Tracer'},
                                 {'fix_label': 'Plain boot test', 'publisher': 'Dinamic Software'},
                                 trainer_blocks=trainers)
    if stats['sites'] or stats['whole'] != [10]:
        raise ValueError('The diagnostic must take all three game banks from the player file')
    packed = nxc.set_field(packed, game, 'build_screen', 'nex')
    return nxc.set_help(packed, game, {'fix': 'Original graphics. Trainer diagnostic only.'})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('snapshot', type=Path)
    parser.add_argument('tape', type=Path)
    parser.add_argument('-o', '--output', type=Path, required=True)
    args = parser.parse_args()
    nxc.refuse_same(args.output, args.snapshot, args.tape)
    args.output.write_bytes(diagnostic(args.snapshot, args.tape))
