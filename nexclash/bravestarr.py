"""BraveStarr, original Go! 128K packed retail snapshot."""

import hashlib
import json
from pathlib import Path

from skoolkit import CSimulator
from skoolkit.simutils import from_snapshot
from skoolkit.snapshot import Snapshot

from . import bravestarr_atlas, nxc, z80tonex
from .bravestarr_colours import colour_identity, nex_peek, recolour, sheets
from .hooklib import CMP_R as CMP
from tools.prototypes.bravestarr_packed import packed_nex, TARGET_MD5, TRAINERS

ROOT = Path(__file__).resolve().parents[1]
COLOURS = ROOT/'docs/profiles/bravestarr_colours.json'
RECOLOUR = {'game':'bravestarr', 'output':'sprites', 'colours':'docs/profiles/bravestarr_colours.json',
            'clear':True, 'note':'Unmirrored masked figures. XOR holes follow the original screen.'}


def load_colours():
    from . import coloursheet
    from .recolour import build_colours_path
    return coloursheet.load(build_colours_path(COLOURS))


UNPACKED_PC = 0xc800
SITES = {
    0xca0a: 'cdd8f7', 0xceff: 'cdd8f7', 0xc99e: 'cdd8f7',
    0xe147: '210048', 0xc806: '210048', 0xcd43: '2174cd', 0xe914: 'cdf8ea',
}


def load_profile():
    return json.loads((ROOT/'docs/profiles/bravestarr_render.json').read_text())


def is_bravestarr(snap):
    if getattr(snap, 'machine', '') != '128K' or snap.pc != 0x5bad:
        return False
    signature = load_profile()['signature']
    start = int(signature['address'], 16)
    expected = bytes.fromhex(signature['hex'])
    return bytes(snap.memory[start:start+len(expected)]) == expected


def unpack(target):
    if hashlib.md5(target.read_bytes()).hexdigest() != TARGET_MD5:
        raise ValueError('Expected the original packed Go! 128K snapshot')
    sim = from_snapshot(CSimulator, Snapshot.get(str(target)))
    sim.run(stop=0xc800)
    return sim


def check_sites(read):
    for addr, expected in SITES.items():
        want = bytes.fromhex(expected)
        if bytes(read(addr+i) for i in range(len(want))) != want:
            raise ValueError(f'unexpected BraveStarr hook site at {addr:04x}')


def negative_site_checks(read):
    for address in SITES:
        try:
            check_sites(lambda p: read(p) ^ int(p == address))
        except ValueError:
            continue
        raise AssertionError(f'modified BraveStarr site accepted at {address:04x}')
    return len(SITES)


def unit_tests(read):
    check_sites(read)
    return negative_site_checks(read)


def build(target, figures=True):
    raw = packed_nex(target)
    banks = nxc.nex_banks(raw)
    hooks = load_profile()['hooks']
    symbols = {k:int(v,16) for k,v in hooks['syms'].items()}
    bank = bytearray(banks[10])
    if figures:
        sim = unpack(target)
        check_sites(sim.memory.__getitem__)
        start = symbols['projectiles']
        extension = bytes.fromhex(hooks['render'])
        bank[start] = 2
        bank[start+1:start+1+len(extension)] = extension
        banks.update(bravestarr_atlas.build(sim.memory.__getitem__, load_colours()))
    # This build enters through the toolkit's fixed automap stub. The ESXDOS
    # calls need the file service until F_CLOSE, then we resume the original
    # automap-off startup. Both gates preserve the game's packed target bytes.
    saved_stub = bytes(bank[0x1e00:0x1e13])
    if saved_stub != z80tonex.automap_off_code(0xc000):
        raise ValueError('unexpected packed startup')
    bank[0x1700:0x1713] = saved_stub
    enable = z80tonex.read_nextreg(0x0a) + bytes.fromhex('f610') + z80tonex.nextreg_a(0x0a) + bytes.fromhex('c300d4')
    bank[0x1720:0x1720+len(enable)] = enable
    recover = bytes.fromhex(json.loads((ROOT/'docs/profiles/bravestarr.json').read_text())['hooks']['recover'])
    offset = recover.index(bytes.fromhex('c300de'))
    bank[0x1400+offset:0x1403+offset] = bytes.fromhex('c300d7')
    bank[0x1e00:0x1e13] = z80tonex.automap_off_code(0xd720)
    banks[10] = bank
    header = bytearray(raw[:512+6912])
    header[14:16] = z80tonex.w16(0xde00)
    header[9] = len(banks)
    for number in banks:
        header[18+number] = 1
    return bytes(header) + b''.join(banks[b] for b in nxc.ORDER if b in banks)


def package(target, nex, destination):
    data = target.read_bytes()
    trainers = [nxc.trn1(name, sites) for name,sites in TRAINERS.items()]
    patch, _ = nxc.make(str(target), nex, {'file':target.name,'title':'BraveStarr'},
                        {'version':'1.0','build_screen':'nex','fix_label':'Colour clash fix','publisher':'Go!, 1987'},
                        trainer_blocks=trainers, rules=[])
    if nxc.apply(patch,game=data) != nex.read_bytes():
        raise ValueError('BraveStarr NXC failed its round-trip')
    sites = nxc.patched_bytes(patch,data)
    if {n:group for n,group in sites.items() if n<8} != {5:{0x1dad}}:
        raise ValueError('Unexpected change to a retail game bank')
    destination.write_bytes(patch)


def verify(target, recording, stop=None):
    from . import bravestarr_verify
    return bravestarr_verify.run(target, recording, stop)


def boot_check(nex, original, figures):
    from . import nextboot
    state = nextboot.boot(nex, UNPACKED_PC, sysrom=nextboot.system_rom3()[0], nexload=True)
    if state['mmu'] != [255,255,10,11,4,5,0,1] or state['nr'][10] & 16:
        raise ValueError('packed handoff left unexpected paging')
    if any(state['R'][i] != original.registers[i] for i in CMP):
        raise ValueError('packed handoff changed a game register')
    expected = [bytearray(bank) for bank in original.memory.banks]
    if figures:
        hooks = load_profile()['hooks']
        syms = {k:int(v,16) for k,v in hooks['syms'].items()}
        base, end = syms['full_gate_source'], syms['full_gate_end']
        start = syms['projectiles']+1
        expected[5][0x1b80:0x1b80+end-base] = bytes.fromhex(hooks['render'])[base-start:end-start]
        for site, label in ((0xca0a,None),(0xceff,None),(0xc99e,None),(0xe147,'hide_dialog'),
                            (0xc806,'hide_score'),(0xcd43,'hide_pause'),(0xe914,'hide_map')):
            dest = 0x5b80 + (syms[label]-base if label else 0)
            expected[0][site-0xc000:site-0xc000+3] = bytes([0xcd if not label or label=='hide_map' else 0xc3,
                                                            dest & 255,dest >> 8])
    for bank, wanted in enumerate(expected):
        state['mmu'][4:6] = [bank*2,bank*2+1]
        if bytes(state['mem'][a] for a in range(0x8000,0xc000)) != wanted:
            raise ValueError(f'packed handoff changed unexpected bytes of bank {bank}')


def auto(a, z80, name, out, say):
    target, out = Path(z80), Path(out)
    plain, sprites = out/(name+'.nex'), out/(name+'_sprites.nex')
    plain.write_bytes(build(target, False))
    sprites.write_bytes(build(target))
    say(f'Plain     : {plain.name}')
    say(f'Sprites   : {sprites.name}')
    original = unpack(target)
    for f, figures in ((plain, False), (sprites, True)):
        boot_check(f, original, figures)
    say('Boot      : simulated both packed starts to $C800. Checked all eight banks, CPU and MMU.')
    if not getattr(a, 'pok', None):
        a.pok = str(ROOT/'docs/profiles/bravestarr_trainers.pok')
    count = unit_tests(original.memory.__getitem__)
    say(f'Unit      : all {count} altered retail sites rejected')
    for recording in a.rzx or ():
        say(f'Verify    : {verify(target, Path(recording), a.quick)}')
    say('Result    : PASSED')
    return True

if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation', choices=('patch','sheets'))
    parser.add_argument('target', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    if args.operation == 'sheets':
        print(sheets(args.target, args.output), 'masked poses')
    else:
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as temporary:
            image = Path(temporary)/'BraveStarr.nex'
            image.write_bytes(build(args.target))
            package(args.target, image, args.output)
