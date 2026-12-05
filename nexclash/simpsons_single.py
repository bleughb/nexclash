"""Build the five-level Ocean tape as one NEX. Run with --help for inputs."""
import argparse
import hashlib
import struct
from pathlib import Path

from . import nxc, simpsons, z80tonex

TAPE_MD5 = '8e08c32c3265f6c4a65cf7e5f72b9913'
START_MD5 = '14ee8b0b105fbf8b58bfeaed03e97a13'
TAPE_BANKS = range(25, 46)
HOOK_PAGES = (24, 16, 17, 18, 19)
# Level 1's active pages are saved by multi_install after the boot stub returns.
COLOUR_SOURCES = ((20, 21, 92, 93, 94), tuple(range(34, 40)), tuple(range(40, 44)),
                  tuple(range(44, 50)), (22, 23, 25))
# Page 95 is free after boot. Page 91 is the unused half of the last tape bank.
ENHANCED_SOURCES = (COLOUR_SOURCES[0] + (95,), COLOUR_SOURCES[1], COLOUR_SOURCES[2] + (91,),
                    COLOUR_SOURCES[3], COLOUR_SOURCES[4])
COLOURS_NAME = 'simpsons_colours_1_2.json'


def load_colours(start):
    return simpsons.load_colours(path=start.with_name(COLOURS_NAME))


LIVES = ((55778,), (56607,), (55736,), (55649,), (55111, 55649))
LOAD_SITE = 0x82D6
START_SITE = 0x8236
TITLE = 'The Simpsons: Bart vs. the Space Mutants'


def levels(tape):
    """Extract the six CODE header/payload pairs per level of this tape release."""
    if hashlib.md5(tape).hexdigest() != TAPE_MD5:
        raise ValueError('expected the 128K Ocean TAP, MD5 ' + TAPE_MD5)
    blocks = [tape[o + 1:o + n - 1] for o, n in nxc.tape_blocks(tape, nxc.KIND_TAP)]
    return [list(zip(blocks[i:i + 12:2], blocks[i + 1:i + 12:2])) for i in range(8, 68, 12)]


def play_memory(files):
    view = bytearray(65536)
    for header, payload in files[:2]:
        addr = int.from_bytes(header[13:15], 'little')
        view[addr:addr + len(payload)] = payload
    return view


# The five versions of Ocean's copy from the staging area to both upper banks.
SCENE_COPY = (0xA1A1, 0x9E78, 0x8754, 0x8F7A, 0x886E)


def scene_hook(mem, level, hooks, sy):
    """Bind the non-play hook to this level's tile count and two original draw calls."""
    site = SCENE_COPY[level - 1]
    copy = bytes(mem[site:site + 11])
    base = site + (41 if level == 1 else 35)
    render = int.from_bytes(mem[base + 7:base + 9], 'little')
    passes = bytes(mem[render:render + 22])
    spill = int.from_bytes(copy[4:6], 'little') + int.from_bytes(copy[7:9], 'little') - 65536
    if (not 0 < spill <= sy['V_SPEED'] or mem[site+11:site+18] != bytes.fromhex('3e0701fd7fed79')
            or copy[:4] != bytes.fromhex('21004011') or copy[6] != 1 or copy[9:] != b'\xed\xb0'
            or mem[site+18:site+29] != copy or mem[base:base+3] != b'\x21' + copy[4:6]
            or mem[base+3] != 0x22 or mem[base+6] != 0xc3
            or passes[:2] != b'\xdd\x21' or passes[4:9] != bytes.fromhex('fd210058cd')
            or passes[11] != 0xcd or passes[14:16] != b'\xdd\x21'
            or passes[18:] != bytes.fromhex('fd2100d8')):
        raise ValueError(f'unexpected scene copy or tile renderer in level {level}')
    origin = sy['multi_scene']
    code = bytearray.fromhex(hooks['scene'])

    def put(label, offset, data):
        n = sy['multi_scene.' + label] - origin + offset
        code[n:n + len(data)] = data
    put('first', 0, mem[site:site+18])
    put('second', 0, copy)
    if level == 1:
        put('reset', 0, mem[site+30:site+36])
    put('base', 0, mem[base:base+6])
    put('front', 0, passes[:14])
    put('back', 0, passes[14:])
    put('draw', 1, passes[9:11])
    return (site, copy[:3], b'\xc3' + struct.pack('<H', origin)), code


def make_patch(start, tape, painted):
    """Start in level 1. Every reload uses the original TAP payloads, including restarts."""
    if hashlib.md5(start.read_bytes()).hexdigest() != START_MD5:
        raise ValueError('expected the level 1 start snapshot, MD5 ' + START_MD5)
    cmap = load_colours(start) if painted else None
    if painted and not cmap:
        raise ValueError('Enhanced needs ' + COLOURS_NAME + ' beside the snapshot')
    first = simpsons.Patch(z80=start, colours=cmap if painted else None)
    sy = first.syms
    hooks = first.prof['hooks']
    pages = {}
    control = bytearray.fromhex(hooks['install']).ljust(8192, b'\0')
    source_at = sy['multi_save_pages'] - 0x4000
    if tuple(control[source_at:source_at + 5]) != COLOUR_SOURCES[0]:
        raise ValueError('initial colour save page mismatch')
    directory = bytearray()
    stream = bytearray()
    for level, files in enumerate(levels(tape), 1):
        for part, (header, payload) in enumerate(files, 1):
            length, addr = struct.unpack_from('<HH', header, 11)
            if len(payload) != length or header[1:11].rstrip() != f'simp-{level}{part}'.encode():
                raise ValueError(f'wrong Ocean block at level {level} part {part}')
            spans = bytearray(header)
            pos = len(stream)
            stream.extend(payload)
            while pos < len(stream):
                page, offset = divmod(pos, 8192)
                count = min(8192 - offset, len(stream) - pos)
                spans.extend(struct.pack('<BHH', 2 * TAPE_BANKS.start + page, offset, count))
                pos += count
            if len(spans) > 32:
                raise ValueError('tape block needs more than three source pages')
            directory.extend(spans.ljust(32, b'\0'))
        pt = simpsons.Patch(mem=play_memory(files), colours=cmap if painted else None)
        if pt.level != level or (level == 1 and pt.sites != first.sites):
            raise ValueError(f'graphics sites differ at level {level}')
        lives = LIVES[level - 1]
        # The second level 5 site is just beyond its block, inherited from level 4.
        if files[3][1][lives[0] - 0xC000] != 1:
            raise ValueError(f'unexpected lives instruction operand at level {level}')
        sources = COLOUR_SOURCES[level - 1]
        if painted:
            sources = ENHANCED_SOURCES[level - 1][:len(pt.planes)]
            if len(sources) != len(pt.planes):
                raise ValueError(f'level {level} needs {len(pt.planes)} colour pages')
            if level == 1:
                # Use the descriptor's source list to save the boot pages for restart.
                ptr = sy['multi_install.save_list'] + 1 - 0x4000
                control[ptr:ptr + 2] = struct.pack('<H', sy['multi_levels'] + 2)
                control[sy['multi_install.save_count'] + 1 - 0x4000] = len(sources)
        scene_site, scene = scene_hook(play_memory(files), level, hooks, sy)
        if level == 1:
            first.sites.append(scene_site)
        image = bytearray(pt.page)
        offset = sy['multi_scene'] - 0x2000
        image[offset:offset + len(scene)] = scene
        image[0x1800:0x1A00] = bytes(v for c in pt.palette for v in (c >> 1, c & 1))
        hook_page = HOOK_PAGES[level - 1]
        pages[hook_page] = image
        for i, source in enumerate(sources):
            page = simpsons.CPAGE + i if level == 1 else source
            pages[page] = pt.planes.get(simpsons.CPAGE + i, bytes(8192))
        desc = bytes((hook_page, len(sources), *sources)).ljust(8, b'\0')
        desc += b''.join(struct.pack('<H', addr) + new for addr, _, new in [*pt.sites, scene_site])
        desc += struct.pack('<HH', lives[0], lives[-1])
        off = sy['multi_levels'] - 0x4000 + 64 * (level - 1)
        control[off:off + len(desc)] = desc

    if (len(stream) + 16383) // 16384 != len(TAPE_BANKS):
        raise ValueError('tape data exceeds reserved banks')
    for i in range(0, len(stream), 8192):
        page = 2 * TAPE_BANKS.start + i // 8192
        if page in pages:
            raise ValueError(f'tape payload overlaps colour page {page}')
        pages[page] = stream[i:i + 8192].ljust(8192, b'\0')
    pages[26], pages[27] = first.work, control
    first.sites += [(0x8191, bytes.fromhex('318081'), b'\xc3' + struct.pack('<H', sy['multi_begin'])),
                    (LOAD_SITE, bytes.fromhex('C36205'), b'\xc3' + struct.pack('<H', sy['multi_read'])),
                    (START_SITE, bytes.fromhex('C32085'), b'\xc3' + struct.pack('<H', sy['multi_finish']))]
    page = pages[24]
    off = sy['multi_read'] - 0x2000
    reader = bytes.fromhex(hooks['reader'])
    page[off:off + len(reader)] = reader
    off = sy['multi_blocks'] - 0x2000
    page[off:off + len(directory)] = directory
    first.page = bytes(page)
    first.altrom = first.altrom0 = (0x2000, 0x2000 + off + len(directory))
    first.setup_call = sy['multi_setup']
    first.stub_extra = first.stub_extra.ljust(first.setup_call - 0xD000, b'\0') + bytes.fromhex(hooks['multisetup'])
    first.extra_banks = {b: bytes(pages.get(2*b, bytes(8192))) + bytes(pages.get(2*b+1, bytes(8192)))
                         for b in {p // 2 for p in pages}}
    return first


def build(start, tape, out, package=False, proof=None):
    out.mkdir(parents=True, exist_ok=True)
    raw = tape.read_bytes()
    for painted, name in ((False, 'simpsons_sprites'), (True, 'simpsons_enhanced')):
        patch = make_patch(start, raw, painted)
        path = out / (name + '.nex')
        z80tonex.convert(str(start), str(path), patch=patch, quiet=True)
        path.write_bytes(z80tonex.automap_off(path.read_bytes()))
        bad = simpsons.boot_check(path, start, patch)
        if bad:
            raise ValueError(f'{name} boot mismatch: {bad[:3]}')
        print(name, hashlib.md5(path.read_bytes()).hexdigest(), 'both boots passed', flush=True)
    if package:
        from . import nxcr
        patch = tape_bytes(start, tape, out / 'simpsons_sprites.nex', out / 'simpsons_enhanced.nex', proof)
        nxcr.publish(out / 'Simpsons 1.2.nxc', patch, [tape])


def tape_bytes(start, tape, default, enhanced, proof=None):
    raw = tape.read_bytes()
    from . import nxcout
    nxc.ZX0_DIR = nxcout.zx0_dir()
    summary = {}
    patch, stats = nxc.make(tape, default, {'file': tape.name, 'title': TITLE},
                     {'publisher': 'Ocean, 1991', 'version': '1.2', 'patch_by': 'Jon Attree',
                      'colours_by': 'Jon Attree', 'build': 'simpsons_sprites',
                      'build_screen': str(nxc.tape_blocks(raw, nxc.KIND_TAP)[5][0] + 1),
                      'notes': 'All five levels load from memory, with no tape changes. Enhanced uses the sprite sheet the owner reviewed and edited.'},
                     proof=proof, start=start, colours={'Enhanced': enhanced},
                     tape_banks=TAPE_BANKS, residual_max=10240, tape_summary=summary,
                     trainer_blocks=[nxc.trn1('Infinite lives', [(3, LIVES[0][0] - 0xC000, 0)])])
    print('Ocean TAP', summary, stats, flush=True)
    return patch


def package_tape(a, z80, out, name, spr, rep, say, colours, toggles, checks, needs=()):
    tape = Path(a.tape[0])
    destination = Path(out) / 'Simpsons 1.2.nxc'
    destination.write_bytes(tape_bytes(Path(z80), tape, Path(spr), Path(colours['Enhanced'])))
    a.nxcr_media = [tape]
    say('NXC       : ' + destination.name)
    return str(destination)


def auto(a, z80, out, say):
    from . import simpsons_single_verify
    if len(a.tape) != 1:
        raise ValueError('expected one Ocean 128K tape')
    start, tape, folder = Path(z80), Path(a.tape[0]), Path(out)
    build(start, tape, folder)
    a.tape_packager = package_tape
    # The complete-tape engine names its variants independently of the input snapshot.
    import json
    outputs = dict(default='simpsons_sprites.nex', colours={'Enhanced': {'default': 'simpsons_enhanced.nex'}})
    (folder / (start.stem + '_outputs.json')).write_text(json.dumps(outputs), encoding='utf8')
    say('Boot      : simulated with and without the NEXLOAD printer buffer, both builds OK')
    if a.rzx:
        simpsons_single_verify.verify(start, tape, folder, a.rzx, getattr(a, 'quick', None), say)
    say('Result    : PASSED')
    return True


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('start', type=Path, help='simpsons_l1.z80, beside simpsons_colours_1_2.json')
    ap.add_argument('tape', type=Path, help='the Ocean 128K TAP')
    ap.add_argument('output', type=Path)
    ap.add_argument('--nxc', action='store_true')
    args = ap.parse_args()
    build(args.start, args.tape, args.output, args.nxc)
