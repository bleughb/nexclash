"""Build the five-level Ocean tape as one NEX. Run with --help for inputs."""
import argparse
import hashlib
import json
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


def tape_directory(tape):
    """(directory, stream): the reader's 30 records (the 17-byte header, then up to three (page, offset, count)
    spans in the tape banks) and the 30 payloads end to end, as they lie from bank TAPE_BANKS.start."""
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
    return bytes(directory), stream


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
    directory, stream = tape_directory(tape)
    for level, files in enumerate(levels(tape), 1):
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
        ts = out / 'simpsons_tape_start.z80'             # TAP1: the reader in bank 0, so the fix off plays with no tape
        tape_start(start, raw, ts)
        patch = tape_bytes(ts, tape, out / 'simpsons_sprites.nex', out / 'simpsons_enhanced.nex', proof)
        nxcr.publish(out / ('Simpsons %s.nxc' % PATCH_VERSION), patch, [tape])


def tape_bytes(start, tape, default, enhanced, proof=None):
    """start: the tape start (tape_start), never the level 1 snapshot itself."""
    raw = tape.read_bytes()
    from . import nxcout
    nxc.ZX0_DIR = nxcout.zx0_dir()
    summary = {}
    patch, stats = nxcout.nxc_make(tape, default, {'file': tape.name, 'title': TITLE},
                     {'publisher': 'Ocean, 1991', 'version': PATCH_VERSION, 'patch_by': 'Jon Attree',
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
    ts = Path(spr).parent / 'simpsons_tape_start.z80'    # written by auto beside the builds
    destination = Path(out) / ('Simpsons %s.nxc' % PATCH_VERSION)
    destination.write_bytes(tape_bytes(ts, tape, Path(spr), Path(colours['Enhanced'])))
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
    outputs = dict(default='simpsons_sprites.nex', colours={'Enhanced': {'default': 'simpsons_enhanced.nex'}})
    (folder / (start.stem + '_outputs.json')).write_text(json.dumps(outputs), encoding='utf8')
    say('Boot      : simulated with and without the NEXLOAD printer buffer, both builds OK')
    ts = folder / 'simpsons_tape_start.z80'              # the NXC's start (TAP1): the reader in bank 0, the stub
    tape_start(start, tape, ts)
    dl = delivery_tests(ts.read_bytes(), tape, folder / 'simpsons_sprites.nex')
    ok = not any(k.endswith('!') for k in dl)
    say('Tape start: %s %s (reader in bank 0 at 0x%04X, stub at 0x%04X)' % (
        ts.name, hashlib.md5(ts.read_bytes()).hexdigest(), _hooks()[0]['multi_read'], STUB))
    say('Delivery  : %s' % dict(dl))
    (folder / 'simpsons_tape_outputs.json').write_text(json.dumps(
        {'tape': {'start': ts.name, 'tape_banks': list(TAPE_BANKS)}}, indent=1) + '\n', newline='\n')
    if a.rzx:
        simpsons_single_verify.verify(start, tape, folder, a.rzx, getattr(a, 'quick', None), say)
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok


# The tape route's start (NXC 1.3). The builds serve LD-BYTES at $82D6 from their alternate ROM; with the colour fix
# off there is none, and the plain game would wait for the tape at every level. The start therefore holds the build's
# own reader and directory in RAM bank 0, which no load and no play uses (zero in all five level snapshots; the loader
# pages banks 1, 3, 4, 6 and 7 only), and a stub above the IM2 table ($8000-$8100, below the deepest stack the
# snapshots show, $8168) that pages bank 0's upper half into slot 1 at the reader's own address. The stub also puts
# back the $21 at $8208 that play in level 3 can overwrite, as the builds do at $8191.
STUB = 0x8101
READER_PAGE = 1                     # bank 0's upper half: slot 1 shows it at 0x2000-0x3FFF
RELOAD = 0x8190                     # Ocean's loader: carry clear loads the next level, carry set level 1
LOADED = START_SITE                 # 0x8236: all six files in, before JP $8520
DEAD_STACK = 0x8170                 # the loader's SP is $8180: the stub's CALL leaves different dead bytes below it
LOAD_CHAIN = [(False, 2), (False, 3), (False, 4), (False, 5), (True, 1), (False, 2)]
PART_BANK = ((5, 0x5B15), (2, 0x8520), (7, 0xDB00), (3, 0xC000), (4, 0xC000), (6, 0xC000))   # OUTs $17 $13 $14 $16


def _hooks():
    h = simpsons.load_profile()['hooks']
    return {k: int(v, 16) for k, v in h['syms'].items()}, h


def stub_code(reader, restore=True, unmap=True):
    """nextreg $51,1 / LD A,$21 / LD ($8208),A / CALL reader / nextreg $51,$FF / RET (17 bytes)."""
    return (bytes.fromhex('ED915101') + (bytes.fromhex('3E21320882') if restore else bytes(5)) + b'\xCD' +
            reader.to_bytes(2, 'little') + (bytes.fromhex('ED9151FF') if unmap else bytes(4)) + b'\xC9')


def start_edits(tape, restore=True, unmap=True, directory=None):
    """[(bank, offset, bytes)] the tape start writes: the reader (to multi_begin) and its directory in bank 0, the stub
    and JP STUB at $82D6 in bank 2. TAP1 copies the tape into the tape banks only in runs of nxc.MIN_RUN bytes, so a
    shorter payload (level 3's sixth file is one byte) is missing there with the fix off: the start keeps those after
    the directory, and their records point at them (page READER_PAGE, which the reader maps into slot 0 like any)."""
    sy, h = _hooks()
    if not 0x2000 <= sy['multi_read'] < sy['multi_begin'] <= sy['multi_blocks'] < 0x4000:
        raise ValueError('the reader is not in slot 1')
    reader = bytes.fromhex(h['reader'])[:sy['multi_begin'] - sy['multi_read']]
    if directory is None:
        directory, stream = tape_directory(tape)
        directory, short = bytearray(directory), bytearray()
        for r in range(0, len(directory), 32):
            n = int.from_bytes(directory[r + 11:r + 13], 'little')
            if n < nxc.MIN_RUN:
                page, offset = directory[r + 17], int.from_bytes(directory[r + 18:r + 20], 'little')
                at = (page - 2 * TAPE_BANKS.start) * 8192 + offset
                here = sy['multi_blocks'] + len(directory) + len(short) - 0x2000
                directory[r + 17:r + 32] = struct.pack('<BHH', READER_PAGE, here, n).ljust(15, b'\0')
                short += stream[at:at + n]
        directory = bytes(directory + short)
    if sy['multi_blocks'] + len(directory) > 0x4000:
        raise ValueError('the directory does not fit in slot 1')
    return [(0, sy['multi_read'], reader), (0, sy['multi_blocks'], directory),
            (2, STUB - 0x8000, stub_code(sy['multi_read'], restore, unmap)),
            (2, LOAD_SITE - 0x8000, b'\xC3' + STUB.to_bytes(2, 'little'))]


def _start_with(raw, edits):
    """A start (.z80 bytes) with [(bank, offset, bytes)] written, as nxc writes a start."""
    banks = {b: bytearray(v) for b, v in nxc.snapshot_of(bytes(raw), nxc.KIND_Z80).banks.items()}
    for b, o, new in edits:
        banks[b][o:o + len(new)] = new
    return nxc.start_snapshot(nxc.start_header(bytes(raw)), {b: bytes(v) for b, v in banks.items()})


def _start_banks(raw):
    return {b: bytes(v) for b, v in nxc.snapshot_of(bytes(raw), nxc.KIND_Z80).banks.items()}


def tape_start(start, tape, path=None, **kw):
    """The tape route's start: simpsons_l1.z80 with start_edits, so the fix off plays every level with no tape. The
    builds keep their own bytes there (SIT1, the fix on). -> bytes."""
    raw = start if isinstance(start, (bytes, bytearray)) else Path(start).read_bytes()
    tape = tape if isinstance(tape, (bytes, bytearray)) else Path(tape).read_bytes()
    if hashlib.md5(raw).hexdigest() != START_MD5:
        raise ValueError('expected the level 1 start snapshot, MD5 ' + START_MD5)
    bk = _start_banks(raw)
    edits = start_edits(tape, **kw)
    if bk[2][LOAD_SITE - 0x8000:LOAD_SITE - 0x7FFD] != bytes.fromhex('C36205'):
        raise ValueError('unexpected bytes at $%04X' % LOAD_SITE)
    for b, o, new in edits[:3]:
        if any(bk[b][o:o + len(new)]):
            raise ValueError('bank %d at 0x%04X is not free in the start' % (b, o))
    out = _start_with(raw, edits)
    if path:
        Path(path).write_bytes(out)
    return out


def tape_pages(tape):
    """{page: 8K}: the 30 payloads as they lie in the tape banks (the builds' and the fix off's)."""
    stream = tape_directory(tape)[1]
    return {2 * TAPE_BANKS.start + i // 8192: bytes(stream[i:i + 8192]).ljust(8192, b'\0')
            for i in range(0, len(stream), 8192)}


def tap1_pages(tape):
    """tape_pages as TAP1 leaves them with the fix off: a payload shorter than nxc.MIN_RUN is not copied."""
    pages = {p: bytearray(v) for p, v in tape_pages(tape).items()}
    directory = tape_directory(tape)[0]
    for r in range(0, len(directory), 32):
        n = int.from_bytes(directory[r + 11:r + 13], 'little')
        if n < nxc.MIN_RUN:
            page, offset = directory[r + 17], int.from_bytes(directory[r + 18:r + 20], 'little')
            pages[page][offset:offset + n] = bytes(n)
    return {p: bytes(v) for p, v in pages.items()}


class _Wait(Exception):
    pass


class _Mem(object):
    """The Next as a CPU sees it: 8K pages through MMU slots, a slot holding $FF the ROM image; 7FFD pages slots 6-7."""

    def __init__(self, pages, rom, port):
        self.pages = {p: bytearray(v) for p, v in pages.items()}
        self.rom, self.port = rom, port
        self.mmu = [0xFF, 0xFF, 10, 11, 4, 5, 2 * (port & 7), 2 * (port & 7) + 1]

    def nextreg(self, reg, v):
        if 0x50 <= reg <= 0x57:
            self.mmu[reg - 0x50] = v

    def write_port(self, registers, port, value, *_):
        if not port & 0x8002:
            self.port = value
            self.mmu[6:8] = [2 * (value & 7), 2 * (value & 7) + 1]

    def __getitem__(self, a):
        m = self.mmu[a >> 13]
        return self.rom[a] if m == 0xFF else self.pages.setdefault(m, bytearray(8192))[a & 0x1FFF]

    def __setitem__(self, a, v):
        m = self.mmu[a >> 13]
        if m == 0xFF:
            raise _Wait('write to ROM at %04X' % a)
        self.pages.setdefault(m, bytearray(8192))[a & 0x1FFF] = v

    def __len__(self):
        return 65536

    def bank(self, b):
        return bytes(self.pages.get(2 * b, bytes(8192))) + bytes(self.pages.get(2 * b + 1, bytes(8192)))


def _run(m, regs, rom_code, limit=3_000_000):
    """Ocean's loader from RELOAD to LOADED. rom_code False (the fix off): a PC in the ROM is a wait for the tape.
    -> the registers."""
    from skoolkit.simutils import PC
    from . import z80n
    from .sk import _rw_simulator
    sim = _rw_simulator()(m, {})
    sim.set_tracer(m)
    R = sim.registers
    for k, v in regs.items():
        R[k] = v
    R[PC] = RELOAD
    z80n.install(sim, m.nextreg)
    ops = sim.opcodes
    n = 0
    while R[PC] != LOADED:
        p = R[PC]
        if p < 0x4000 and m.mmu[p >> 13] == 0xFF and not rom_code:
            raise _Wait('waits at 0x%04X' % p)
        ops[m[p]]()
        n += 1
        if n > limit:
            raise _Wait('no end in %d instructions (PC 0x%04X)' % (limit, R[PC]))
    return list(R)


def _payload_errors(m, files):
    bad = []
    for (header, payload), (b, addr) in zip(files, PART_BANK):
        o = addr & 0x3FFF
        if m.bank(b)[o:o + len(payload)] != payload:
            bad.append(header[1:11].decode().strip())
    return bad


def _chain(m, tape, rom_code, regs0=None):
    """LOAD_CHAIN on m, $8208 spoilt before each load as play in level 3 leaves it. -> [(registers, errors)]."""
    from skoolkit.simutils import F
    out = []
    lv = levels(tape)
    for restart, level in LOAD_CHAIN:
        m[0x8208] = 0x82
        if not restart:
            m[0x81A3] = level - 1
        regs = dict(regs0 or {})
        regs[F] = 1 if restart else 0
        R = _run(m, regs, rom_code)
        out.append((R, _payload_errors(m, lv[level - 1])))
    return out


def _off_mem(start, pages):
    bk = _start_banks(start)
    pg = {}
    for b, v in bk.items():
        pg[2 * b], pg[2 * b + 1] = v[:8192], v[8192:]
    pg.update(pages)
    return _Mem(pg, bytes(16384), nxc.snapshot_of(bytes(start), nxc.KIND_Z80).port7ffd
                if hasattr(nxc.snapshot_of(bytes(start), nxc.KIND_Z80), 'port7ffd') else 7)


INTRO_FRAMES = 250                  # a level's intro is drawn and still by frame ~200 after $8236
INTRO_PART = 2                      # the level's second file ($8520, bank 2) holds the intro picture and text
INTRO_MD5 = {2: 'e810f109f6a975da2fd6a241da931b8c', 3: 'a25016ef0da6f83325581838cbe89b32',
             4: '594d069fdcd2dc443c08caef62d8ec24', 5: '7323bd66a783460eb802e0048f7fa431'}


class _PlayMem(_Mem):
    """_Mem that drops writes to the ROM once the game runs, as the machine does (the game writes $0000 at $9E81)."""
    play = False

    def __setitem__(self, a, v):
        if not (self.play and self.mmu[a >> 13] == 0xFF):
            _Mem.__setitem__(self, a, v)


def intro_screen(start, pages, level, frames=INTRO_FRAMES):
    """The fix off's next-level load of `level` ($8190, carry clear, from level - 1) on start + pages, then the game
    from $8236 for `frames` frames (an IM 2 interrupt each 69,888 T, I and IM the start's), no tape. -> the shown
    screen's 6,912 bytes (bank 7 when 7FFD bit 3 is set, else bank 5)."""
    from skoolkit.simutils import F, PC, T, IFF, IM, I
    from . import z80n
    from .sk import _rw_simulator
    m0 = _off_mem(start, pages)
    m = _PlayMem.__new__(_PlayMem)
    m.__dict__.update(m0.__dict__)
    m[0x8208] = 0x82
    m[0x81A3] = level - 1
    sim = _rw_simulator()(m, {})
    sim.set_tracer(m)
    R = sim.registers
    R[F], R[PC], R[I], R[IM] = 0, RELOAD, start[10], start[29] & 3
    z80n.install(sim, m.nextreg)
    ops = sim.opcodes
    frame, due = 0, None
    while frame < frames:
        p = R[PC]
        if p == LOADED and due is None:
            m.play, due = True, R[T] + 69888
        if p < 0x4000 and m.mmu[p >> 13] == 0xFF:
            raise _Wait('ROM at 0x%04X%s' % (p, '' if m.play else ': waits for the tape'))
        ops[m[p]]()
        if due is not None and R[T] >= due:
            due += 69888
            frame += 1
            if R[IFF]:
                sim.accept_interrupt(R, m, p)
        elif due is None and R[T] > 400_000_000:
            raise _Wait('the load never reaches $8236')
    return m.bank(7 if m.port & 8 else 5)[:0x1B00]


def _blank_file(pages, directory, level, part):
    """pages with the bytes the reader takes for file simp-<level><part> zeroed (its directory spans)."""
    out = {p: bytearray(v) for p, v in pages.items()}
    r = ((level - 1) * 6 + part - 1) * 32
    for s in range(r + 17, r + 32, 5):
        page, offset, count = struct.unpack_from('<BHH', directory, s)
        if page:
            out[page][offset:offset + count] = bytes(count)
    return {p: bytes(v) for p, v in out.items()}


def delivery_tests(start, tapes, build=None, neg=True, pages=None):
    """The fix off's loads (start: the tape start, .z80 bytes or path; tapes: the Ocean TAP, or a list of it; pages: the
    tape banks the fix off gets, default as TAP1 leaves them) against the build's (its .nex, default simpsons_sprites.nex
    beside a start path: the reader in its alternate ROM): LOAD_CHAIN, levels 2-5, a restart in level 1 and level 2
    again, each from $8190 to $8236 with $8208 spoilt. Each load: the 6 payloads where the tape puts them, registers
    (but R) and MMU as the build's, and RAM banks 1-7 as the build's wherever the two starts agreed. The screen: for
    levels 2-5 the game then runs INTRO_FRAMES frames and shows the level's intro picture and text as the tape's
    (INTRO_MD5). Negatives: the original start waits for the tape; no $8208 restore loads the wrong files; an empty
    directory never ends; a directory one page off loads other bytes; the one-byte file read from the tape banks is
    missing (TAP1 leaves it out); slot 1 left on bank 0 differs from the build; for each of levels 2-5, its intro file
    (part INTRO_PART) blanked in the tape banks changes the intro screen. -> Counter, '!' = failed."""
    from collections import Counter
    from skoolkit.simutils import F
    from . import nxc as _n
    tape = tapes[0] if isinstance(tapes, (list, tuple)) else tapes
    tape = tape if isinstance(tape, (bytes, bytearray)) else Path(tape).read_bytes()
    if build is None:
        build = Path(start).with_name('simpsons_sprites.nex')
    start = start if isinstance(start, (bytes, bytearray)) else Path(start).read_bytes()
    pages = pages or tap1_pages(tape)
    nb = _n.nex_banks(Path(build).read_bytes())
    img = bytes(0x2000) + bytes(nb[HOOK_PAGES[0] // 2][:8192])
    bpages = {}
    for b, v in nb.items():
        bpages[2 * b], bpages[2 * b + 1] = bytes(v[:8192]), bytes(v[8192:16384])
    off = _off_mem(start, pages)
    bld = _Mem(bpages, img, off.port)
    d0 = {(b, i) for b in range(1, 8) for i, (x, y) in enumerate(zip(off.bank(b), bld.bank(b))) if x != y}
    res = Counter()
    got_b = _chain(bld, tape, True)
    m = _off_mem(start, pages)
    lv = levels(tape)
    for (restart, level), (Rb, eb) in zip(LOAD_CHAIN, got_b):
        m[0x8208] = 0x82
        if not restart:
            m[0x81A3] = level - 1
        Ro = _run(m, {F: 1 if restart else 0}, False)
        eo = _payload_errors(m, lv[level - 1])
        name = 'delivery level %d%s' % (level, ' (restart)' if restart else '')
        same_r = all(Ro[i] == Rb[i] for i in range(len(Ro)) if i not in (15, 25))
        if eo or eb or not same_r:
            res[name + ' !'] += 1
            res['%s: payloads %s / build %s, registers %s' % (name, eo, eb, 'same' if same_r else 'differ') + ' !'] += 1
            continue
        res[name] += 1
    # RAM and MMU after the whole chain (each load overwrote what the next compares)
    after = {(b, i) for b in range(1, 8) for i, (x, y) in enumerate(zip(m.bank(b), bld.bank(b))) if x != y}
    dead = {(2, a - 0x8000) for a in range(DEAD_STACK, 0x8180)}     # below the loader's SP: our CALL frame's leftovers
    after -= dead
    if after - d0:
        res['RAM differs from the build outside the starts\' own differences: %d bytes, first %s !' % (
            len(after - d0), sorted(after - d0)[:4])] += 1
    else:
        res['delivery RAM banks 1-7 = the build\'s (%d start differences kept)' % len(after & d0)] += 1
    if m.mmu != bld.mmu or m.port != bld.port:
        res['MMU %s / build %s !' % (m.mmu, bld.mmu)] += 1
    else:
        res["delivery MMU and 7FFD = the build's"] += 1
    shots = {}
    for level, want in INTRO_MD5.items():          # the between-level picture and text come from the loaded files
        try:
            shots[level] = intro_screen(start, pages, level)
            ok = hashlib.md5(shots[level]).hexdigest() == want
        except _Wait as e:
            ok, shots[level] = False, str(e)
        res["delivery level %d intro screen = the tape's (%d frames after the load)" % (level, INTRO_FRAMES)
            + ('' if ok else ' !')] += 1
    if not neg:
        return res

    def caught(start_bytes, pg=None):
        mm = _off_mem(start_bytes, pg or pages)
        try:
            ch = _chain(mm, tape, False)
        except _Wait:
            return True
        return any(e for _, e in ch) or any(
            any(R[i] != Rb[i] for i in range(len(R)) if i not in (15, 25)) for (R, _), (Rb, _) in zip(ch, got_b)) \
            or mm.mmu != bld.mmu
    sy = _hooks()[0]
    tdir = tape_directory(tape)[0]

    def with_dir(d):
        return _start_with(start, [(0, sy['multi_blocks'], bytes(d))])

    def with_stub(**kw):
        return _start_with(start, [(2, STUB - 0x8000, stub_code(sy['multi_read'], **kw))])
    off_page = bytearray(tdir)
    for r in range(0, len(off_page), 32):
        for s in range(r + 17, r + 32, 5):
            if off_page[s]:
                off_page[s] += 1
    negs = {
        'the original $82D6 waits for the tape': caught(
            _start_with(start, [(2, LOAD_SITE - 0x8000, bytes.fromhex('C36205'))])),
        'no $8208 restore loads the wrong files': caught(with_stub(restore=False)),
        'an empty directory never ends': caught(with_dir(bytes(len(tdir)))),
        'a directory one page off loads other bytes': caught(with_dir(off_page)),
        'the short file read from the tape banks is missing': caught(with_dir(tdir)),
        'slot 1 left on bank 0 differs from the build': caught(with_stub(unmap=False))}
    for level in INTRO_MD5:                         # a screen-level negative: the intro file left out changes the intro
        try:
            blank = intro_screen(start, _blank_file(pages, tdir, level, INTRO_PART), level)
        except _Wait:
            blank = None
        negs['level %d intro file simp-%d%d blanked changes the intro screen' % (level, level, INTRO_PART)] = \
            blank != shots[level] and isinstance(shots[level], bytes)
    for k, v in negs.items():
        res['negative %s' % k + ('' if v else ' !')] += 1
    return res


PATCH_VERSION = '1.3'
TAPE_NAME = 'Simpsons - Bart vs the Space Mutants (1991)(Ocean)[128K].tap'
NXC_CHANGE = ('1.3: with the painted graphics off the game still plays every level with no tape: the start holds the '
              'same level reader the painted builds use, in memory the game never touches')


def _fix_off_z80(got):
    """What original_with_pokes returns for the fix off, as the start's .z80: it is that file, or, for a 128K start with
    banks above 7 and room for the tail, the plain .nex, whose banks 0-7 and header (in the stub's bank) make the .z80 again."""
    if got[:8] != b'NextV1.2':
        return got
    from . import nxc
    banks = nxc.nex_banks(got)
    return nxc.start_snapshot(bytes(banks[got[139]][nxc.PLAIN_STUB_HEAD:][:nxc.START_SIZE]), banks)


def make_nxc(ref_dir, build_dir, out, published, patch_by=None):
    """GAME.nxc 1.3 from the player's tape: the start is tape_start (the reader in bank 0; TAP1, applied with the fix on
    and off), the 30 payloads in banks 25-45 as before, the published patch's own builds (its base and Enhanced, rebuilt
    from it), its trainer, ROM1 and INF1/PRF1 text carried (version, nex_md5 and the new changes line apart). Checked:
    both builds rebuild exactly; the fix off writes the tape start and the tape banks, and delivery_tests passes on them
    against the base build's own loads. -> (path, checks)."""
    from . import nxcout
    nxc.ZX0_DIR = nxcout.zx0_dir()
    ref_dir, build_dir = Path(ref_dir), Path(build_dir)
    tap = ref_dir / 'simpsons.tap'
    game = tap.read_bytes()
    pub = Path(published).read_bytes()
    build_dir.mkdir(parents=True, exist_ok=True)
    nb = {'base': build_dir / 'simpsons_nxc_sprites.nex', 'enhanced': build_dir / 'simpsons_nxc_enhanced.nex'}
    nb['base'].write_bytes(nxc.apply(pub, game=game))
    nb['enhanced'].write_bytes(nxc.apply(pub, game=game, colours='Enhanced'))
    inf = nxc.text_fields(pub, b'INF1')
    checks = ["builds: the published %s's own" % inf.get('version')]
    ts = build_dir / 'simpsons_tape_start.z80'
    tape_start(ref_dir / 'simpsons_l1.z80', game, ts)
    proof = dict(nxc.text_fields(pub, b'PRF1'))
    trainers = [nxc.trn1(name, pokes) for _, name, pokes in nxc.trainers(pub)]
    info = {k: v for k, v in inf.items() if k not in ('version', 'nex_md5', 'changes')}
    info.update(version=PATCH_VERSION, nex_md5=hashlib.md5(nb['base'].read_bytes()).hexdigest(),
                changes=NXC_CHANGE + nxc.CHANGE_SEP + inf.get('changes', ''))
    if patch_by:
        info['patch_by'] = patch_by
    summary = {}
    rom = dict(nxc.blocks(pub)[1])[b'ROM1'][0]
    f, _ = nxcout.nxc_make(str(tap), str(nb['base']), dict(file=TAPE_NAME, title=TITLE), info, rom=rom, proof=proof,
                    colours={'Enhanced': str(nb['enhanced'])}, trainer_blocks=trainers, start=str(ts),
                    tape_banks=list(TAPE_BANKS), residual_max=10240, tape_summary=summary)
    for k, v in inf.items():                             # INF1 fields make does not take, in the published order
        if k not in ('version', 'nex_md5', 'changes') and nxc.text_fields(f, b'INF1').get(k) != info.get(k, v):
            f = nxc.set_field(f, game, k, info.get(k, v))
    if nxc.text_fields(f, b'INF1').get('changes') != info['changes']:
        f = nxc.set_field(f, game, 'changes', info['changes'])
    for k in ('version', 'nex_md5', 'changes'):
        if nxc.text_fields(f, b'INF1').get(k) != info[k]:
            raise ValueError('INF1 %s not as made' % k)
    if nxc.help_texts(f) != nxc.help_texts(pub) or nxc.trainers(f) != nxc.trainers(pub):
        raise ValueError('help or trainers differ from the published patch')
    if nxc.text_fields(f, b'PRF1') != nxc.text_fields(pub, b'PRF1'):
        raise ValueError('PRF1 differs from the published patch')
    for o, col in (('base', None), ('enhanced', 'Enhanced')):
        if nxc.apply(f, game=game, colours=col) != nb[o].read_bytes():
            raise ValueError('the .nxc does not rebuild the %s build' % o)
    checks.append('rebuilds the base and Enhanced exactly')
    if nxc.chosen_pokes(f, [1]) != nxc.chosen_pokes(pub, [1]):
        raise ValueError('the trainer POKEs differ')
    off = _fix_off_z80(nxc.original_with_pokes(f, game, []))                    # the painted graphics off: TAP1 alone
    have = nxc.game_snapshot(nxc.check_key(f, game), game).banks
    if off != ts.read_bytes():
        raise ValueError('the .nxc with the fix off is not the tape start')
    pages = {}
    for b in TAPE_BANKS:
        pages[2 * b], pages[2 * b + 1] = bytes(have[b][:8192]), bytes(have[b][8192:16384])
    want = tap1_pages(game)                              # the short file is the start's own (start_edits)
    holes = sum(1 for p, v in want.items() for x, y in zip(v, pages[p]) if x != y)
    if holes:
        raise ValueError("the fix off's tape banks differ from the tape in %d bytes" % holes)
    dl = delivery_tests(off, game, nb['base'], pages=pages)
    if any(k.endswith('!') for k in dl):
        raise ValueError('the .nxc with the fix off: %s' % dict(dl))
    checks.append("fix off: the tape banks = the payloads of 16 bytes or more; %d level loads = the build's reader, "
                  "%d negatives" % (
        sum(v for k, v in dl.items() if k.startswith('delivery level')),
        sum(v for k, v in dl.items() if k.startswith('negative'))))
    checks.append('tape: %s' % summary)
    Path(out).write_bytes(f)
    return out, checks


if __name__ == '__main__':
    import sys
    if len(sys.argv) >= 6 and sys.argv[1] == 'nxc':       # nxc REFERENCE_DIR BUILD_DIR OUT.nxc PUBLISHED.nxc [PATCH_BY]
        path, checks = make_nxc(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5],
                                patch_by=sys.argv[6] if len(sys.argv) > 6 else None)
        data = Path(path).read_bytes()
        print('wrote %s %d bytes MD5 %s' % (path, len(data), hashlib.md5(data).hexdigest()))
        print('\n'.join(checks))
        sys.exit(0)
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('start', type=Path, help='simpsons_l1.z80, beside simpsons_colours_1_2.json')
    ap.add_argument('tape', type=Path, help='the Ocean 128K TAP')
    ap.add_argument('output', type=Path)
    ap.add_argument('--nxc', action='store_true')
    args = ap.parse_args()
    build(args.start, args.tape, args.output, args.nxc)
