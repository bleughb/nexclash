"""Comando Tracer (Dinamic, 1989). Hardware sprites and the original trainer diagnostic."""
import argparse
import hashlib
from pathlib import Path
import tempfile

from . import enginekit, nextboot, nxc, z80tonex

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


def load_profile():
    return enginekit.load_profile('comando_tracer')


def is_comando_tracer(snap):
    if getattr(snap, 'is128', False) or getattr(snap, 'machine', '48K') != '48K':
        return False
    sig = load_profile()['signature']
    address, test = int(sig['address'], 16), bytes.fromhex(sig['bytes'])
    if hasattr(snap, 'memory'):
        return bytes(snap.memory[address:address+len(test)]) == test
    offset = address % 16384
    return snap.banks[2][offset:offset+len(test)] == test


class BootSetup:
    uses_printer_buffer = True
    slot1 = altrom = None
    hook_page_data = b''

    def __init__(self, hooks, *, retail_rom=False):
        self.retail_rom = retail_rom
        self.setup_call = int(hooks['syms']['setup'], 16)
        self.stub_extra = bytes.fromhex(hooks['setup'])
        self.extra_banks = {}

    def apply(self, snap):
        if self.retail_rom:
            from .comando_tracer_sprites import use_retail_rom
            use_retail_rom(self)
        if snap.banks[5][0x1B00:0x1C00] != snap.banks[0][0x3397:0x3497]:
            raise ValueError('Printer buffer differs from its source at $F397')


def loading_screen(tape):
    tape_data = tape.read_bytes()
    screens = [tape_data[start+1:start+6913] for start, length in nxc.tape_blocks(tape_data, nxc.KIND_TAP)
               if length == 6914 and tape_data[start] == 255]
    if len(screens) != 1 or hashlib.md5(screens[0]).hexdigest() != load_profile()['screen_md5']:
        raise ValueError('Expected the release tape with the Comando Tracer loading screen')
    return screens[0]


def diagnostic(snapshot, tape):
    """Return an NXC keyed to the original 48K TOSEC dump. All trainers start off."""
    profile = load_profile()
    game = snapshot.read_bytes()
    if hashlib.md5(game).hexdigest() != profile['target_md5']:
        raise ValueError('Expected the original Spanish TOSEC snapshot')
    screen = loading_screen(tape)
    patch = BootSetup(profile['hooks'])
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / 'diagnostic.nex'
        snap, addr, tail, _ = z80tonex.convert(snapshot, out, int(profile['tail'], 16), patch=patch, quiet=True)
        nex = bytearray(z80tonex.automap_off(out.read_bytes()))
        nex[10] = 2
        nex[512:512] = screen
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


# The executable gate returns to the same game PC. The original Z80
# refresh count and undocumented MEMPTR are instruction-path dependent.
CMP = ('AF','BC','DE','HL',"AF'","BC'","DE'","HL'",'IX','IY','SP','PC','I','IFF1','IFF2','IM','halted')


def verify(patch, rzx_path, stop=None, *, image):
    from .comando_tracer_verify import check
    return check(rzx_path, image, patch, stop)


def unit_tests(patch, snapshot):
    """Each original opcode and deferred operand must reject a one-byte change."""
    tested = 0
    for address, old in patch.guards + [(a, b) for a, b, _ in patch.sites]:
        damaged = z80tonex.Z80Snapshot(str(snapshot))
        bank = (5, 2, 0)[(address-0x4000)//16384]
        mem = bytearray(damaged.banks[bank])
        mem[address % 16384] ^= 1
        damaged.banks[bank] = bytes(mem)
        try:
            patch.apply(damaged)
        except ValueError as error:
            if f'{address:04x}' not in str(error):
                raise
        else:
            raise ValueError(f'accepted a changed site at ${address:04x}')
        tested += 1
    return tested


def negative_control(patch, archive, image):
    # Break the actual build's resident artwork, run the same oracle and
    # require both a measured picture and a genuine foreground mismatch.
    patterns=nxc.nex_banks(image)[16]
    if image.count(patterns)!=1:
        raise ValueError('pattern bank not uniquely located in the built NEX')
    broken=image.replace(patterns,bytes(len(patterns)),1)
    counts=verify(patch,archive,1600,image=broken)
    if not counts['mask!'] or not counts['game pictures']:
        raise ValueError('blank pattern bank escaped the sprite-pixel comparison')
    return counts['mask!']


def auto(a, z80, name, out, say):
    from . import runchecks
    from .comando_tracer_stream import run as uninterrupted
    from .comando_quatro import loading_nex
    from .comando_tracer_sprites import SpritePatch, build
    profile = load_profile()
    snapshot, dest = Path(z80), Path(out)
    if hashlib.md5(snapshot.read_bytes()).hexdigest() != profile['target_md5']:
        raise ValueError('expected the original Spanish TOSEC snapshot')
    tapes = list(getattr(a, 'tape', ()) or ())
    if not tapes:
        tapes = list(snapshot.parent.glob('Comando Tracer*.tap'))
    if len(tapes) != 1:
        raise ValueError('supply the Comando Tracer 48-128K release tape with --tape')
    screen = loading_screen(Path(tapes[0]))
    # The tape supplies artwork only. nxcout must bind the package to the snapshot.
    a.tape = []
    plain, sprites, loading = [dest/(name+suffix+'.nex') for suffix in ('','_sprites','_sprites_loading')]
    patch = SpritePatch(profile)
    build(snapshot, plain, BootSetup(profile['hooks'], retail_rom=True))
    build(snapshot, sprites, patch)
    loading.write_bytes(loading_nex(sprites.read_bytes(), screen))
    say(f'Plain     : {plain.name}')
    say(f'Sprites   : {sprites.name}, {loading.name}')
    say('Boot      : simulated normal and NEXLOAD starts matched, DivMMC automap off, 128 slots hidden')
    guards = unit_tests(patch, snapshot)
    say(f'Unit      : {guards} separate changed sites rejected')
    if not getattr(a,'pok',None):
        pok = dest/(name+'_verified.pok')
        lines = []
        for label, edits in TRAINERS.items():
            lines.append('N'+label)
            for idx, (addr, old, new) in enumerate(edits):
                tag='Z' if idx==len(edits)-1 else 'M'
                lines.append(f'{tag} 8 {addr} {new} {old}')
        pok.write_text('\n'.join(lines+['Y','']))
        a.pok = str(pok)
    for key,val in [('title','Comando Tracer'), ('publisher','Dinamic Software'), ('fix_label','Colour clash fix')]:
        if not getattr(a,key,None):
            setattr(a,key,val)
    paths = list(getattr(a, 'rzx', ()) or ())
    mapped = {}
    if paths:
        for output in (plain,sprites,loading):
            state=nextboot.boot(str(output),0xfdfd,nexload=True,sysrom=nextboot.system_rom3()[0])
            if state['bad'] or state['mmu'][:2]!=[255,255] or state['nr'].get(0x8c)!=128:
                raise ValueError(f'{output.name}: unexpected initial ROM mapping')
            _,tail,length=nextboot.tail_of(str(output))
            memory=state['mem']
            mapped[output.name]=(bytes(memory[i] for i in range(16384)), tail,
                                 bytes(memory[i] for i in range(tail,tail+length)))
        if len(set(mapped.values()))!=1:
            raise ValueError('plain, sprite and loading builds differ in ROM or startup tail at game entry')
    rom_coverage={key:{} for key in mapped}
    for path in paths:
        metrics=verify(patch,path,getattr(a,'quick',None),image=sprites.read_bytes())
        wrong=sum(value for key,value in metrics.items() if key.endswith('!'))
        runchecks.measured(runchecks.RUN,'sprite checkpoints '+Path(path).name,metrics['returns'],wrong,coverage=metrics)
        say(f'Verify    : {Path(path).name} {metrics}')
        if wrong or not metrics['returns']:
            say('Result    : FAILED')
            return False
        measured=uninterrupted(path,sprites,patch,getattr(a,'quick',None))
        say(f'Continuous: {Path(path).name} {measured}')
        runchecks.measured(runchecks.RUN,'continuous screen reads '+Path(path).name,
                           measured['screen reads'],measured['errors'],coverage=measured)
        runchecks.measured(runchecks.RUN,'shown picture '+Path(path).name,
                           measured['shown checks'],measured['shown wrong'],coverage=measured)
        if not measured['ROM reads'] or measured['errors']:
            raise ValueError('no verified native ROM access stream')
        if measured['shown wrong']:
            say('Result    : FAILED (the Next shows a stale picture over the playfield)')
            return False
        for build_name in rom_coverage:
            rom_coverage[build_name][Path(path).name]=dict(frames=measured['frames'],
                how='retail 48K ROM; exact native PC, address and value', reads=measured['ROM reads'])
    if paths:
        # All three normal entry points installed the same ROM and tail above.
        # The continuous core checked actual fetch/data cycles against the retail
        # original for every input recording, including reads after hook returns.
        runchecks.add(runchecks.RUN,'rom_paths','pass',coverage=rom_coverage)
    archive = next((Path(p) for p in paths if Path(p).name=='comtracer.rzx'),None)
    quick = getattr(a,'quick',None)
    if archive and (not quick or quick>=1600):
        detected=negative_control(patch,archive,sprites.read_bytes())
        say(f'Unit      : blanking resident patterns produced {detected} wrong pixels')
    say('Result    : '+('PASSED' if paths else 'rebuilt without replay'))
    return True


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('snapshot', type=Path)
    parser.add_argument('tape', type=Path)
    parser.add_argument('-o', '--output', type=Path, required=True)
    args = parser.parse_args()
    nxc.refuse_same(args.output, args.snapshot, args.tape)
    args.output.write_bytes(diagnostic(args.snapshot, args.tape))
