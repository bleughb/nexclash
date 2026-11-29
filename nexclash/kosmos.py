"""Build the Kosmos renderer trial. See games/kosmos.md for the open release gates."""
import argparse
from hashlib import md5
import json
from pathlib import Path

from . import nextboot, nxc, z80tonex
from .build import rom48
from .comando_quatro import loading_nex


# Each guard covers the whole instruction replaced. Keep these Kosmos-specific,
# since other Atlantis games share the large blitter and the ROM print veneer.
GATES = (
    (0xa7f7, '210f00', 'update_clock'),
    (0xe700, '21005b', 'plot_start'),
    (0xe76a, '7723dd23', 'masked_store'),
    (0xe780, '210048', 'save_gate'),
    (0xe78d, '21009e', 'restore_gate'),
    (0xe7ed, '210040', 'flash_gate'),
    (0xe85e, 'edb0e1', 'strip_save'),
    (0xe87e, 'edb0c1', 'strip_move'),
    (0xe892, 'edb0c9', 'strip_wrap'),
    (0xe899, '772310fc', 'strip_fill'),
    (0xe8aa, '21c458', 'save_attrs'),
    (0xe89e, '213ce4', 'restore_attrs'),
    (0xe42a, 'e54843', 'attr_fill_row'),
    (0xe656, '3a8d5c', 'attr_reset'),
)
PRINTS = (0xb04d, 0xe1aa, 0xe1dc, 0xe21f, 0xe248, 0xb66d, 0xb67a, 0xb6a6, 0xb6b3)
ROOM_WRITES = (0xd9b9, 0xd9d5, 0xd9f1, 0xda0d, 0xdae7, 0xdb0d, 0xdb33, 0xdb59)
TARGET = '6a31ea3298d9bd29b14220e631e60811'
SCREEN = '308453ff92b8636d8dd02730d8f364b0'


def load_profile():
    path = Path(__file__).resolve().parents[1] / 'docs/profiles/kosmos.json'
    return json.loads(path.read_text())


class Patch:
    name = 'Kosmos sprite trial'
    uses_printer_buffer = keep_printer_buffer = True
    tail_addr = 0x5fa2
    max_tail = 160
    setup_call = 0xd000
    hook_page_data = b''
    altrom = (0x2000, 0x4000)

    def __init__(self):
        hooks = load_profile()['hooks']
        self.symbols = {name: int(value, 16) for name, value in hooks['syms'].items()}
        self.stub_extra = bytes.fromhex(hooks['setup'])
        work = bytes.fromhex(hooks['work'])
        code = bytes.fromhex(hooks['rom'])
        org = 0x386e
        rom = bytearray(rom48())
        guards = ((0x38, bytes.fromhex('f5e52a785c2322785c7cb52003fd3440c5d5cdbf02d1c1e1f1fbc9')),
                  (0xba8, bytes.fromhex('3e08a7')), (0xbe4, bytes.fromhex('ed5b8f5c')),
                  (0x2303, bytes.fromhex('77c3db0b')),
                  (0x2592, bytes.fromhex('7ec3282d')),
                  (org, bytes([255]) * (len(code) + 20)))
        for address, expected in guards:
            if rom[address:address + len(expected)] != expected:
                raise ValueError(f'Unexpected Sinclair ROM at {address:04x}')
        for address, label in ((0x38, 'irq'), (0xba8, 'char_gate'), (0xbe4, 'attr_print'), (0x2303, 'dot_gate'), (0x2592, 'attr_read')):
            rom[address:address + 3] = self.branch(label)
        rom[org:org + len(code)] = code
        self.slot1 = (24, org + len(code))
        self.page = bytes(rom[8192:])
        self.altrom_low = (25, bytes(rom[:8192]))
        self.extra_banks = {12: self.page + self.altrom_low[1], 15: work.ljust(16384, b'\0')}
        self.extra_banks[25] = bytes.fromhex(hooks['atlas'])
        atlas = self.extra_banks[25]
        # The empty-background composer addresses each colour byte by page and nibble key.
        pairs = bytes(atlas[ink * 1024 + key * 4 + 2 + pair]
                      for ink in range(16) for pair in range(2) for key in range(256))
        self.extra_banks[26] = pairs.ljust(16384, b'\0')
        self.extra_banks.update((bank, bytes(16384)) for bank in range(20, 25))

    def branch(self, label, opcode=0xc3):
        return bytes([opcode]) + self.symbols[label].to_bytes(2, 'little')

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Kosmos requires a 48K snapshot')
        sites = [(pc, bytes.fromhex(old), self.branch(label).ljust(len(old) // 2, b'\0'))
                 for pc, old, label in GATES]
        sites.extend((pc - 2, bytes.fromhex('d1eb73'), self.branch('room_paint', 0xcd))
                     for pc in ROOM_WRITES)
        for pc in PRINTS:
            label = 'bolt_gate' if pc == 0xb04d else 'pickup_gate'
            sites.append((pc, bytes.fromhex('cd59fa'), self.branch(label, 0xcd)))
        banks = {i: bytearray(snap.banks[i]) for i in (0, 2)}
        # dot_work distinguishes these two callers by the native return PC.
        for pc in (0xcdac, 0xce6c):
            offset = pc & 0x3fff
            if banks[0][offset:offset + 3] != bytes.fromhex('cddf22'):
                raise ValueError(f'Unexpected Kosmos star plot at {pc:04x}')
        for pc, expected, change in sites:
            bank = banks[0 if pc >= 0xc000 else 2]
            offset = pc & 0x3fff
            if bank[offset:offset + len(expected)] != expected:
                raise ValueError(f'Unexpected Kosmos instruction at {pc:04x}')
            bank[offset:offset + len(change)] = change
        snap.banks.update({i: bytes(data) for i, data in banks.items()})


def build(snapshot, out, reference=None, package=None):
    if package and not reference:
        raise ValueError('Packaging requires the staged loading screen and trainers')
    if package and md5(snapshot.read_bytes()).hexdigest() != TARGET:
        raise ValueError('The patch target must be the TOSEC main dump')
    patch = Patch()
    _, tail, body, _ = z80tonex.convert(str(snapshot), str(out), quiet=True, patch=patch)
    out.write_bytes(z80tonex.automap_off(out.read_bytes()))
    for loader in (False, True):
        errors = nextboot.check(str(out), str(snapshot), patch, (tail, tail + len(body)), nexload=loader)
        if errors:
            raise ValueError(errors)
    errors = nextboot.automap_check(str(out))
    if errors:
        raise ValueError(errors)
    if reference:
        screen = (reference / 'loading.scr').read_bytes()
        if md5(screen).hexdigest() != SCREEN:
            raise ValueError('Unexpected tape loading screen')
        out.write_bytes(loading_nex(out.read_bytes(), screen))
    if package:
        data = snapshot.read_bytes()
        patchdata, _ = nxc.make(str(snapshot), str(out), dict(file=snapshot.name, title='Kosmos'),
                                dict(fix_label='Sprite renderer trial', publisher='Atlantis Software'))
        patchdata = nxc.import_pok(patchdata, str(snapshot), (reference / 'checked-trainers.pok').read_text())
        patchdata = nxc.set_field(patchdata, data, 'build_screen', 'nex')
        if nxc.apply(patchdata, game=data) != out.read_bytes():
            raise ValueError('Default NXC reconstruction failed')
        package.write_bytes(patchdata)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('snapshot', type=Path)
    parser.add_argument('out', type=Path)
    parser.add_argument('--reference', type=Path)
    parser.add_argument('--package', type=Path)
    args = parser.parse_args()
    build(args.snapshot, args.out, args.reference, args.package)
