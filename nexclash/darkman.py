"""Darkman's original Ocean turbo loader, with its tape blocks in Next RAM."""
import hashlib
import json
import struct
import zlib
from functools import reduce
from operator import xor
from pathlib import Path

from skoolkit.snapshot import write_snapshot
from skoolkit.tape import parse_tzx

from . import enginekit, nxc, z80tonex
from .detectors import darkman_load_profile as load_profile

TAPE_MD5 = 'df83ed0c07669720b9a98ec73e0ca2fd'
START_MD5 = '5b736ef022a435976edf069b5cd4e736'
CMP = tuple(i for i in range(30) if i != 25)  # elapsed tape time is intentionally different
PROFILE = Path(__file__).resolve().parents[1] / 'docs/profiles/darkman.json'
# Name pointers in Ocean's file lists, including the terminating NUL.
NAMES = (('TITLE', 0xBED0), ('MAINCODE', 0xBED6), ('BN0', 0xBEE8), ('BN1', 0xBEEC),
         ('BN3', 0xBEF0), ('BN4', 0xBEF4), ('BN6', 0xBEF8), ('BN7', 0xBEFC),
         ('MAINLD2', 0xBEDF), ('BK0', 0xBF9F), ('BK3', 0xBFA3), ('BK4', 0xBFA7),
         ('BK6', 0xBFAB), ('BK7', 0xBFAF))
# Final C from Ocean's EAR sampler and refresh increments (entry $BA82 to
# its caller). Measured on the checksum-pinned TZX with actual pulse timings.
EAR = (127,95,0,127,32,95,0,127,95,127,32,95,127,32,32,95,
       0,127,95,127,95,127,95,127,95,127,32,95)
REFRESH = (106,21,65,11,81,79,36,106,106,119,113,3,4,123,107,82,
           65,64,70,0,14,21,66,74,108,70,5,78)

# Block, offset within payload, untrained byte, trained byte. BN1 survives
# the second load, including its photo clock. Both halves use that same site.
TRAINERS = {
    'Energy (all levels)': ((42, 0x2BEA, 0x3D, 0xB7), (36, 0x4689, 0x3D, 0xB7),
                            (46, 0x260D, 0x3D, 0xB7), (52, 0x5233, 0x3D, 0xB7)),
    'Photo timers': ((40, 0x0528, 0x3D, 0),),
    'Mask timers': ((36, 0x0816, 0x3D, 0), (52, 0x0ABF, 0x3D, 0)),
    'Level 3 clock': ((46, 0x24B2, 0x3D, 0),),
    'Level 4 bomb timer': ((52, 0x504E, 0x3D, 0),),
    'Level 5 lives': ((56, 0x055E, 0x3D, 0),),
    'Skip level 1': ((42, 0x018E, 9, 0),),
}
# Physical destination at the end of Ocean's load, before the level exchanges.
BANK_BASE = {40: 4, 42: 6, 46: 3, 56: 6}


def tape_blocks(path):
    raw = Path(path).read_bytes()
    if hashlib.md5(raw).hexdigest() != TAPE_MD5:
        raise ValueError('expected the original Ocean 128K Darkman TZX')
    return {b.number: bytes(b.data) for b in parse_tzx(raw).blocks if b.data}

def tape_start(blocks, path):
    """Start at Ocean's first file selector after BOOT copied its relocatable loader.
    Use the same 128K bank order ($BEE7=0) as the original TOSEC snapshot.
    Both the zero-filled start and all loader bytes can be rebuilt from the tape.
    """
    boot = blocks[32][1:-1]
    banks = [bytearray(16384) for _ in range(8)]
    banks[2][0x3A00:0x3FD0] = boot[0x7C:]
    write_snapshot(str(path), banks, ['pc=48943', 'sp=48838', 'i=130', 'iy=23610'],
                   ['7ffd=19', 'iff=0', 'im=2'], '128K')

class LoadPatch:
    name = 'Darkman memory loader'
    uses_printer_buffer = False
    keep_printer_buffer = True
    setup_call = None
    stub_extra = hook_page_data = b''
    tail_addr = 0xBD00

    def __init__(self, blocks):
        hooks = load_profile()['hooks']
        directory = int(hooks['syms']['directory'], 16)
        reader = int(hooks['syms']['read'], 16)
        page = bytearray(8192)
        code = bytes.fromhex(hooks['reader'])
        page[:len(code)] = code
        self.extra_banks = {}
        entries = bytearray()
        descriptions = bytearray()
        first_desc = directory + 6 * len(NAMES) + 2
        bank = 25
        numbers = (*range(33, 49, 2), *range(51, 63, 2))
        for i, ((name, pointer), number) in enumerate(zip(NAMES, numbers, strict=True)):
            header, payload = blocks[number], blocks[number + 1]
            if (header[1:9].rstrip() != name.encode() or len(header) != 18 or
                    int.from_bytes(header[9:11], 'little') != len(payload)-2 or
                    any(b[0] != 255 or reduce(xor, b) for b in (header, payload))):
                raise ValueError(f'invalid tape file {name}')
            record = header + payload
            entries += struct.pack('<H', pointer)
            for part, (offset, length) in enumerate(((1, 16), (19, len(payload)-2))):
                entries += struct.pack('<H', first_desc + len(descriptions))
                spans = []
                while length:
                    index, start = divmod(offset, 8192)
                    count = min(8192-start, length)
                    spans.append(struct.pack('<BHH', bank*2+index, start, count))
                    offset += count
                    length -= count
                if not offset % 8192:
                    raise ValueError('checksum falls outside final mapped page')
                k = 2*i + part
                descriptions.extend((EAR[k], REFRESH[k], len(spans)))
                descriptions.extend(b''.join(spans))
            for offset in range(0, len(record), 16384):
                self.extra_banks[bank] = record[offset:offset+16384].ljust(16384, b'\0')
                bank += 1
        directory_bytes = entries + bytes(2) + descriptions
        offset = directory-reader
        page[offset:offset+len(directory_bytes)] = directory_bytes
        regblock = directory+len(directory_bytes)
        self.slot1 = (24, regblock)
        self.altrom = self.altrom0 = (reader, regblock+20)
        self.page = bytes(page)
        self.tape_banks = tuple(self.extra_banks)
        self.extra_banks[12] = self.page + bytes(8192)
        work = bytearray(16384)
        positions = [int(hooks['syms'][k], 16) for k in ('first_table', 'later_table')]
        self.menu = []
        for label, sites in TRAINERS.items():
            selections = []
            for number, offset, old, new in sites:
                if blocks[number][1+offset] != old:
                    raise ValueError(f'{label}: wrong opcode in block {number} at {offset:04X}')
                if number in (36, 52):
                    address = 0x5B00 + offset
                    physical_bank = 5 if address < 0x8000 else 2
                else:
                    physical_bank = BANK_BASE[number]
                    address = 0xC000 + offset
                page = 2*physical_bank + ((address >> 13) & 1)
                side = int(number >= 52)
                pos = positions[side]
                work[pos:pos+4] = struct.pack('<BHB', page, 0xC000+(address & 8191), old)
                selections.append((13, pos+3, new))
                positions[side] += 4
            self.menu.append(nxc.trn1(label, selections))
        self.extra_banks[13] = bytes(work)
        self.exits = [(offset, bytes.fromhex(old), b'\xc3'+struct.pack('<H', int(hooks['syms'][symbol], 16)))
                      for offset, old, symbol in [(0x3F6D, 'C3A384', 'after_first'),
                                                  (0x3F9C, 'C3005B', 'after_later')]]
        self.site = b'\xc3' + struct.pack('<H', reader)

    def apply(self, snap):
        bank = bytearray(snap.banks[2])
        if bank[0x3A82:0x3A85] != bytes.fromhex('E5DDE1'):
            raise ValueError('Ocean turbo reader absent at $BA82')
        bank[0x3A82:0x3A85] = self.site
        for offset, old, new in self.exits:
            if bank[offset:offset+3] != old:
                raise ValueError(f'unexpected loader exit at {0x8000+offset:04X}')
            bank[offset:offset+3] = new
        snap.banks[2] = bytes(bank)

def build(start, tape, dest):
    patch = LoadPatch(tape_blocks(tape))
    z80tonex.convert(str(start), str(dest), quiet=True, patch=patch)
    dest.write_bytes(z80tonex.automap_off(dest.read_bytes()))
    return patch

class RopePatch(LoadPatch):
    """Level-five display experiment on a state reached through the Ocean loader."""
    def __init__(self, blocks):
        super().__init__(blocks)
        hooks = load_profile()['hooks']
        symbols = {key: int(value, 16) for key, value in hooks['syms'].items()}
        self.rope_sites = []
        for addr, original, label in ((0xC31D, 'ED7BD2C4', 'rope_begin'), (0xC41C, '316DD1', 'rope_end')):
            old = bytes.fromhex(original)
            offset = addr - 0xC000
            new = (b'\xC3'+struct.pack('<H', symbols[label])).ljust(len(old), b'\0')
            if blocks[56][1+offset:1+offset+len(old)] != old:
                raise ValueError(f'level 5 original differs at {addr:04X}')
            self.rope_sites.append((offset, old, new))
        code = bytes.fromhex(hooks['rope'])
        off = symbols['rope_rom']-0x2000
        page = bytearray(self.page)
        page[off:off+len(code)] = code
        self.page = bytes(page)
        self.extra_banks[12] = self.page + bytes(8192)
        self.altrom = self.altrom0 = (0x2000, 0x2000+off+len(code))
        work = bytearray(self.extra_banks[13])
        for key in range(256):
            native, scratch = divmod(key, 16)
            pixels = [0 if (native^scratch)&bit else 2 if native&bit else 1 for bit in (8,4,2,1)]
            work[symbols['LUT1']+key] = pixels[0]*16 + pixels[1]
            work[symbols['LUT2']+key] = pixels[2]*16 + pixels[3]
        self.extra_banks[13] = bytes(work)
        self.stub_extra = bytes.fromhex(hooks['setup'])
        self.setup_call = 0xD000

    def apply(self, snap):
        super().apply(snap)
        top = bytearray(snap.banks[6])
        for offset, old, new in self.rope_sites:
            if top[offset:offset+len(old)] != old:
                raise ValueError(f'expected a loaded original level 5 at {0xC000+offset:04X}')
            top[offset:offset+len(old)] = new
        snap.banks[6] = bytes(top)


def build_sprites(start, tape, dest):
    """The release build: every chapter's figures as hardware sprites (darkman_sprites.build_tape_pilot)."""
    from . import darkman_sprites
    return darkman_sprites.build_tape_pilot(start, tape, dest, rope_sprites=True)


def package(tape, destination, diagnostic=False):
    """Build Darkman.nxc (the colour clash fix, or with diagnostic=True the original-graphics memory
    loader) from the player's verified tape, with the seven cheat switches off by default."""
    from tempfile import TemporaryDirectory

    tape = Path(tape)
    with TemporaryDirectory() as tmp:
        start = Path(tmp) / 'start.z80'
        nex = Path(tmp) / 'darkman.nex'
        tape_start(tape_blocks(tape), start)
        patch = (build if diagnostic else build_sprites)(start, tape, nex)
        from . import nxcr
        nxcr.publish(destination, tape_bytes(tape, start, nex, patch, diagnostic), [tape])


def plain_start(start, tape):
    """The clash fix off's start state (1.1): the tape start with the memory reader and both cheat tables in it, as
    build() has them, so both tape sides load from memory with no start-up code. Ocean's call at $BA82 and both loader
    exits map the reader's page themselves (plain_call, plain_exits), and its two final jumps return through the
    exits that put the ROM back. -> ({machine bank: bytes}, {12: reader page, 13: cheat records})"""
    hooks = load_profile()['hooks']
    sym = {k: int(v, 16) for k, v in hooks['syms'].items()}
    patch = LoadPatch(tape_blocks(tape))
    banks = {b: bytearray(v) for b, v in nxc.snapshot_of(Path(start).read_bytes(), nxc.KIND_Z80).banks.items()}
    bank = banks[2]
    call = bytes.fromhex(hooks['plain_call'])
    exits = bytes.fromhex(hooks['plain_exits'])
    at = sym['plain_exits'] - 0x8000
    if bank[0x3A82:0x3A82+len(call)] != bytes.fromhex('E5DDE13EFFB737') or any(bank[at:at+len(exits)]):
        raise ValueError('unexpected Ocean loader in the tape start')
    bank[0x3A82:0x3A82+len(call)] = call
    bank[at:at+len(exits)] = exits
    for offset, old, symbol in ((0x3F6D, 'C3A384', 'plain_first'), (0x3F9C, 'C3005B', 'plain_later')):
        if bank[offset:offset+3] != bytes.fromhex(old):
            raise ValueError(f'unexpected loader exit at {0x8000+offset:04X}')
        bank[offset:offset+3] = b'\xc3' + struct.pack('<H', sym[symbol])
    page = bytearray(patch.page)
    for symbol, old, back in (('install.first_done', 0x84A3, 'plain_first_done'),
                              ('install.later_done', 0x5B00, 'plain_later_done')):
        offset = sym[symbol] - 0x2000
        if page[offset:offset+3] != b'\xc3' + struct.pack('<H', old):
            raise ValueError(f'unexpected reader exit at {sym[symbol]:04X}')
        page[offset+1:offset+3] = struct.pack('<H', sym[back])
    return ({b: bytes(v) for b, v in banks.items()},
            {12: bytes(page) + bytes(8192), 13: patch.extra_banks[13]})


def plain_tape(result, tape, start, nex, patch):
    """result with its TAP1 table holding plain_start (the clash fix off) and its SIT1 remade against it: the
    builds with the fix on are unchanged, as BNK1 still gives banks 12 and 13 whole."""
    raw = tape.read_bytes()
    machine, extra = plain_start(start, tape)
    opened = nxc.check_key(result, raw)
    st, blocks = opened[:2]
    entry = next(nxc.parse_tap1(d) for t, d in blocks if t == nxc.TAPE_TAG)
    old = nxc.tape_table_of(st, entry)
    parts = nxc.parse_tape_table(old, (raw, nxc.KIND_TZX))
    if parts['sites']:
        raise ValueError('the tape start already has sites')
    clean = nxc.TapeSnapshot(raw, nxc.KIND_TZX, old).banks
    sites = [s for b in sorted({**machine, **extra}, key=nxc.ORDER.index)
             for s in nxc.residual_sites(machine[b] if b in machine else extra[b], clean.get(b, bytes(nxc.BANK)), b)]
    table = nxc.tape_table(parts['header'], zlib.crc32(nxc.start_snapshot(parts['header'], machine)), parts['copies'],
                           sites, sorted(parts['maps'].items()))
    want = nxc.nex_banks(Path(nex).read_bytes())
    fixed = nxc.TapeSnapshot(raw, nxc.KIND_TZX, table).banks
    changed = [s for b, data in want.items() if b in clean for s in nxc.residual_sites(data, fixed[b], b)]
    count = len(changed)
    changed = b''.join(struct.pack('<BHH', b, o, len(d)) + d for b, o, d in changed)
    out = []
    for tag, d in blocks:
        if tag == nxc.TAPE_TAG:
            d = d[:len(d)-len(entry['data'])] + st.block(tag, entry['stream'])(nxc.zx0(table))
        elif tag == b'SIT1':
            d = st.block(tag)(nxc.zx0(struct.pack('<H', count) + bytes(changed))) if count else b''
        out.append((tag, d))
    return nxc.seal(result[:nxc.CHECK_AT], out, st)


def tape_bytes(tape, start, nex, patch, diagnostic=False):
    from . import nxcout
    nxc.ZX0_DIR = nxcout.zx0_dir()
    meta = ({'version': 'test', 'fix_label': 'Memory loading',
             'notes': 'Memory loader and trainers. Original graphics.'} if diagnostic else
            {'version': '1.2', 'fix_label': 'Colour clash fix',
             'notes': "Moving figures as hardware sprites over Ocean's own picture. Both tape sides load from memory."})
    summary = {}
    result, _ = nxcout.nxc_make(
        tape, nex, {'file': tape.name, 'title': 'Darkman'},
        {'publisher': 'Ocean, 1991', 'build_screen': str(0x1F52), **meta},
        start=start, tape_banks=patch.tape_banks, trainer_blocks=patch.menu,
        residual_max=0, tape_summary=summary)
    if summary['sites'] or summary['residual'] or nxc.apply(result, game=tape.read_bytes()) != nex.read_bytes():
        raise ValueError('the NXC did not reproduce the tape-derived build')
    result = plain_tape(result, tape, start, nex, patch)
    machine, extra = plain_start(start, tape)
    off = nxc.nex_banks(nxc.original_with_pokes(result, tape.read_bytes(), []))
    if nxc.apply(result, game=tape.read_bytes()) != nex.read_bytes() or \
            any(off.get(b) != data for b, data in {**machine, **extra}.items()):
        raise ValueError('the NXC did not reproduce the build, or the clash fix off lacks the memory loader')
    return result


def package_tape(a, z80, out, name, spr, rep, say, colours, toggles, checks, needs=()):
    tape = Path(a.tape[0])
    dest = Path(out) / (name + '.nxc')
    dest.write_bytes(tape_bytes(tape, Path(z80), Path(spr), a.darkman_build))
    a.nxcr_media = [tape]
    say('NXC       : ' + dest.name)
    return str(dest)


def verify(tape, output):
    from .darkman_verify import check
    check(tape, built=output)


def unit_tests(tape, patch, output):
    banks = nxc.nex_banks(output.read_bytes())
    blocks = tape_blocks(tape)
    source = iter(patch.tape_banks)
    for num in (*range(33, 49, 2), *range(51, 63, 2)):
        original = blocks[num] + blocks[num+1]
        for i in range(0, len(original), 16384):
            assert banks[next(source)] == original[i:i+16384].ljust(16384, b'\0')
    assert next(source, None) is None


def negative_control(output):
    from .darkman_verify import advance, boot_sim
    state, sim = boot_sim(output)
    old = state['mmu'][6:]
    state['mmu'][6:] = [50, 51]  # first file, data following its header
    sim.memory[0xC013] ^= 1
    state['mmu'][6:] = old
    advance(sim, 0xBA68)  # Ocean rejects the payload CRC


def auto(a, z80, name, out, say):
    tapes = getattr(a, 'tape', None) or []
    if len(tapes) != 1 or hashlib.md5(Path(z80).read_bytes()).hexdigest() != START_MD5:
        say('FAILED: expected the tape-derived Darkman start and the original Ocean 128K TZX.')
        return False
    tape = Path(tapes[0])
    output = Path(out) / 'darkman_memory_loader.nex'
    patch = build(Path(z80), tape, output)
    unit_tests(tape, patch, output)
    negative_control(output)
    say('Unit      : 17 source banks match the tape. Ocean rejected a corrupt TITLE.')
    say('Plain     : darkman_memory_loader.nex (original graphics, both tape loads)')
    sprites = Path(out) / 'darkman_sprites.nex'
    a.darkman_build = build_sprites(Path(z80), tape, sprites)
    from .darkman_tape_rope import cable_unit_tests
    cable = cable_unit_tests()
    if any(k.endswith('!') for k in cable):
        say(f'FAILED: cable unit tests {dict(cable)}')
        return False
    say(f'Unit      : {sum(cable.values())} helicopter cable guard cases, negative control caught')
    say('Sprites   : darkman_sprites.nex (moving figures as hardware sprites, chapters 1 to 6)')
    if not getattr(a, 'no_record', False):
        verify(tape, output)
        say('Boot      : simulated NextZXOS boot into the Ocean loader')
        say('Verify    : PASSED both loads, 28 reads and two handoffs against real tape pulses')
        from .darkman_verify import check_sprites
        points = check_sprites(tape, built=sprites)
        say(f'Verify    : PASSED sprite build, {points} handoffs against real tape pulses, RAM equal outside the declared hook sites')
    a.tape_packager = package_tape
    outputs = dict(plain=output.name, default=sprites.name)
    (Path(out) / (name + '_outputs.json')).write_text(json.dumps(outputs), encoding='utf8')
    return True


if __name__ == '__main__':
    import argparse

    parser = argparse.ArgumentParser(description=package.__doc__)
    parser.add_argument('tape', type=Path)
    parser.add_argument('destination', type=Path)
    options = parser.parse_args()
    package(options.tape, options.destination)
