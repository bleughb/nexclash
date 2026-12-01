"""Build Kosmos 1.2: masked figures as bright white hardware sprites, shown only in cells whose ink and paper differ, as
the original shows them; the patch accepts the TOSEC dumps. See games/kosmos.md."""
import argparse
from hashlib import md5
import json
from pathlib import Path
import re
import zlib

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
VERSION = '1.2'

# The files the patch accepts, in target order: (MD5, name in the patch), named as the newest TOSEC set
# (2025-03-13) names them, and 1.0's snapshot under its 1.0 name. Each rebuilds the banks of TARGET, the
# snapshot the build starts from: the .z80s through SIT1, the tapes through TAP1 tables. Found in the
# reference folder by MD5. games/kosmos.md "Accepted files".
MAIN = ('4065615456fa92b7f5eb0372828cfa00', 'Kosmos (1989)(Atlantis).z80')
SNAPSHOTS = (('fc23e88a05b8df159941a062ed3e6530', 'Kosmos (1989)(Atlantis)[a].z80'),
             (TARGET, 'Kosmos (1989)(Atlantis Software).z80'))
PACKED = (('7a0d70c3f3800685944e4ba1fab0603c', 'Kosmos (1989)(Atlantis)[a].tzx'),
          ('233daab99713289f0edd132c36a74481', 'Kosmos (1989)(Atlantis)[a3].tap'),
          ('07d6f420979a917f291f0b83dbd794fe', 'Kosmos (1989)(Atlantis)[a].tap'))
PLAIN = (('259d90d83b30a590f4c2e969f988e232', 'Kosmos (1989)(Atlantis).tzx'),
         ('0659cf9de38630962d0cb45fb3db77ab', 'Kosmos (1989)(Atlantis).tap'))
ZXDB = {'259d90d83b30a590f4c2e969f988e232', '0659cf9de38630962d0cb45fb3db77ab'}   # files ZXDB entry 2760 lists

# The original tape (TOSEC's [a].tzx, [a].tap and [a3].tap) holds the game packed. Its Kc block loads at
# $5FB4 and starts with KC_HEAD: copy the unpacker (UNPACK) to $5B8C, move the block down 100 bytes,
# then unpack backwards from $F124 to $FFFF. A run is $B7, a count, then its byte; with bit 7 of the
# count set it is that many zeros, or for a count of 1 or 2, that many $B7s.
KC_BLOCK, KC_ORG, KC_MOVE = 5, 0x5fb4, 100
RUNS_FROM = 0x9e00            # runs of one byte from here up come from the tape (packed_table)
KC_HEAD = bytes.fromhex('21cc5f118c5b013700d5edb0211860 11b45f01e89fc3c333'.replace(' ', ''))
UNPACK = bytes.fromhex('2124f111ffffe501b35fb7ed42e1c87efeb72804eda818ee2b46cb782810cb'
                       'b878a7280cfe033e0030063eb718022b7e121b10fc2b18cf')


def load_profile():
    path = Path(__file__).resolve().parents[1] / 'docs/profiles/kosmos.json'
    return json.loads(path.read_text())


class Patch:
    name = 'Kosmos colour clash fix'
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
        self.extra_banks = {12: self.page + self.altrom_low[1], 15: work.ljust(8192, b'\0') + bytes.fromhex(hooks['clock']).ljust(8192, b'\0')}
        # At normal speed, select one dataset per X shift. Each record holds
        # a measured plot duration, first byte time and 24 row adjustments.
        source = Path(__file__).resolve().parents[1] / 'docs/profiles/kosmos_clock.zlib'
        timings = zlib.decompress(source.read_bytes())
        if len(timings) != 8 * 156 * 52:
            raise ValueError('Invalid Kosmos native timing table')
        for shift in range(8):
            bank = bytearray(16384)
            for phase in range(156):
                start = (shift * 156 + phase) * 52
                bank[phase * 64:phase * 64 + 52] = timings[start:start + 52]
            self.extra_banks[27 + shift] = bytes(bank)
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


def unpack_kc(data):
    """Memory $5FB4-$FFFF as the Kc block's own code leaves it (KC_HEAD, UNPACK): {address: (value, where
    in data the byte was read, or None for a byte of a run)}."""
    if data[:len(KC_HEAD)] != KC_HEAD or data[len(KC_HEAD):len(KC_HEAD) + len(UNPACK)] != UNPACK:
        raise ValueError('Unexpected Kosmos tape loader')
    mem = {a: (data[a - KC_ORG + KC_MOVE], a - KC_ORG + KC_MOVE) for a in range(KC_ORG, KC_ORG + len(data) - KC_MOVE)}
    hl, de = 0xf124, 0xffff
    while hl != KC_ORG - 1:
        if mem[hl][0] != 0xb7:
            mem[de] = mem[hl]
            hl -= 1
            de -= 1
            continue
        count = mem[hl - 1][0]
        hl -= 2
        if count & 0x80:
            count &= 0x7f
            value = 0xb7 if 0 < count < 3 else 0
        else:
            value = mem[hl][0]
            hl -= 1
        for _ in range(count or 256):
            mem[de] = (value, None)
            de -= 1
    return mem


def packed_table(tape, kind, start, runs_from=None):
    """(TAP1 table, summary) making the start state's banks from the original packed tape. Every byte the
    tape holds as it is comes from it: literals from where the unpacker reads them, other runs of 16 or
    more from wherever the tape has them. The unpacked runs of one byte at runs_from and above (the code)
    are taken piece by piece from the longest run of that byte on the tape; only the runs below runs_from
    (graphics), the screen as drawn, variables, stack and the title tune's state are carried as sites."""
    runs_from = RUNS_FROM if runs_from is None else runs_from
    blocks = nxc.tape_blocks(tape, kind)
    at, n = blocks[KC_BLOCK]
    unpacked = unpack_kc(tape[at + 1:at + n - 1])
    snap = nxc.snapshot_of(start, nxc.KIND_Z80)
    header, origin = nxc.start_header(start), {5: 0x4000, 2: 0x8000, 0: 0xc000}
    memory = bytearray(0x10000)
    for b, a in origin.items():
        memory[a:a + 0x4000] = snap.banks[b]
    longest = {}                                  # byte value: (block, offset, length) of its longest run
    for k, (at_k, n_k) in enumerate(blocks):
        i = 0
        while i < n_k:
            j = i
            while j < n_k and tape[at_k + j] == tape[at_k + i]:
                j += 1
            if j - i > longest.get(tape[at_k + i], (0, 0, 0))[2]:
                longest[tape[at_k + i]] = (k, i, j - i)
            i = j
    source = [None] * 0x10000                     # (block, offset in its stored bytes) of each byte taken
    run_at = None
    for a in range(KC_ORG, 0x10000):
        value, read = unpacked[a]
        if memory[a] != value or (read is None and (value == 0 or a < runs_from)):
            run_at = None
            continue
        if read is not None:
            source[a], run_at = (KC_BLOCK, read + 1), None
            continue
        if run_at is None or unpacked[a - 1][0] != value or source[a - 1] is None or unpacked[a - 1][1] is not None:
            run_at = a
        k, o, length = longest[value]
        source[a] = (k, o + (a - run_at) % length)
    copies, sites = [], []
    index = nxc.tape_index(tape, blocks)
    for b in nxc.ORDER:
        if b not in origin:
            continue
        base, want, built = origin[b], snap.banks[b], bytearray(nxc.BANK)
        for k, o, length, _, i in nxc.tape_copies(want, b, tape, blocks, index, bytearray(nxc.BANK)):
            for d in range(length):
                if source[base + i + d] is None:
                    source[base + i + d] = (k, o + d)
        i = 0
        while i < nxc.BANK:
            if source[base + i] is None:
                i += 1
                continue
            k, o = source[base + i]
            j = i + 1
            while j < nxc.BANK and source[base + j] == (k, o + j - i):
                j += 1
            copies.append((k, o, j - i, b, i))
            built[i:j] = want[i:j]
            i = j
        i = 0
        while i < nxc.BANK:
            if built[i] == want[i]:
                i += 1
                continue
            j = i + 1
            while j < nxc.BANK and built[j] != want[j]:
                j += 1
            sites.append((b, i, bytes(want[i:j])))
            i = j
    crc = zlib.crc32(nxc.start_snapshot(header, snap.banks))
    table = nxc.tape_table(header, crc, copies, sites)
    if len(table) > nxc.TAPE_TABLE_MAX or nxc.TapeSnapshot(tape, kind, table).banks != snap.banks:
        raise ValueError('The Kosmos tape table does not rebuild the start')
    carried = {}
    for b, o, d in sites:
        for a in range(origin[b] + o, origin[b] + o + len(d)):
            where = ('screen' if a < 0x5b00 else 'system' if a < 0x6098 else 'graphics runs' if a < runs_from
                     else 'game state')
            carried[where] = carried.get(where, 0) + 1
    return table, dict(copies=len(copies), sites=len(sites), table=len(table), carried=carried,
                       from_tape=sum(c[2] for c in copies))


def tape_unit_tests(tape, start):
    """The packed table rebuilds the start; each byte of the loader it models, changed, is refused; and the
    table with one copy's source a byte out fails the reader's checksum (negative control)."""
    table, made = packed_table(tape, nxc.KIND_TZX, start)
    at = nxc.tape_blocks(tape, nxc.KIND_TZX)[KC_BLOCK][0] + 1
    refused = 0
    for i in range(len(KC_HEAD) + len(UNPACK)):
        damaged = bytearray(tape)
        damaged[at + i] ^= 0xff
        try:
            unpack_kc(bytes(damaged[at:]))
        except ValueError:
            refused += 1
        else:
            raise ValueError(f'a changed loader byte at Kc+{i} was accepted')
    parts = nxc.parse_tape_table(table, nxc.tape_blocks(tape, nxc.KIND_TZX))
    k, o, n, b, i = parts['copies'][len(parts['copies']) // 2]
    copies = list(parts['copies'])
    copies[len(copies) // 2] = (k, o + 1 if o == 0 else o - 1, n, b, i)
    try:
        nxc.TapeSnapshot(tape, nxc.KIND_TZX, nxc.tape_table(parts['header'], parts['crc'], copies, parts['sites']))
    except nxc.Wrong:
        pass
    else:
        raise ValueError('a table with a copy out of place passed')
    return dict(made, refused=refused)


def add_tapes(f, known, tapes, table):
    """The patch f (opened by known) accepting each tape of tapes, [(bytes, kind, name in the patch)],
    through one new TAP1 holding table. Each must rebuild exactly what known does."""
    opened = nxc.check_key(f, known)
    st, bl = opened[:2]
    have, nonce = nxc.targets(f), f[nxc.NONCE_AT:nxc.CHECK_AT]
    out = [[t, d] for t, d in bl]
    last = max(i for i, (t, _) in enumerate(out) if t == b'TGT1')
    indices = list(range(len(have), len(have) + len(tapes)))
    for k, (data, kind, name) in enumerate(tapes):
        entry = nxc.target_block(indices[k], kind, data, nonce, opened.master,
                                 dict(file=name, title=have[0]['title'].decode('ascii')))
        out.insert(last + 1 + k, [b'TGT1', entry])
    streams = [nxc.parse_tap1(d)['stream'] for t, d in out if t == nxc.TAPE_TAG]
    stream = max(streams) + 1 if streams else 0
    at = max(i for i, (t, _) in enumerate(out) if t in (nxc.TAPE_TAG, b'SIT1')) + 1
    out.insert(at, [nxc.TAPE_TAG, bytes((stream, len(indices))) + bytes(indices)
                    + st.block(nxc.TAPE_TAG, stream)(nxc.zx0(table))])
    kinds = [t['kind'] for t in have] + [kind for _, kind, _ in tapes]
    for e in out:
        if e[0] == b'OPT1':
            e[1] = bytes(nxc.options_for(kinds, any(t == b'SCR1' for t, _ in bl))) + e[1][2:3]
    made = nxc.seal(f[:nxc.CHECK_AT], out, st)
    nxc.check_structure(nxc.blocks(made)[1])
    want = nxc.apply(f, game=known)
    for data, _, name in tapes:
        if nxc.apply(made, game=data) != want:
            raise ValueError(f'{name} does not rebuild the same build')
    return made


def accepted(reference):
    """[(bytes, name in the patch)] of every accepted file, in target order, found under reference by MD5."""
    found = {}
    for path in sorted(reference.rglob('*')):
        if path.is_file() and path.stat().st_size < 0x10000:
            found.setdefault(md5(path.read_bytes()).hexdigest(), path)
    missing = [name for digest, name in (MAIN,) + SNAPSHOTS + PACKED + PLAIN if digest not in found]
    if missing:
        raise ValueError(f'Not in the reference folder: {", ".join(missing)}')
    return [(found[digest].read_bytes(), name) for digest, name in (MAIN,) + SNAPSHOTS + PACKED + PLAIN]


def make_package(snapshot, nex, reference, package):
    """Kosmos 1.2's .nxc: the build of snapshot (TARGET) from every accepted file, with the trainers and
    the tape picture shown while patching. Returns each packed tape's table summary."""
    files = accepted(reference)
    snaps, tapes = files[1:1 + len(SNAPSHOTS)], files[1 + len(SNAPSHOTS):]
    entry = lambda data, name: dict(file=name, title='Kosmos', zxdb_entry='2760' if md5(data).hexdigest() in ZXDB else None)
    from tempfile import TemporaryDirectory
    with TemporaryDirectory() as work:
        paths = []
        for k, (data, name) in enumerate(files[:1 + len(SNAPSHOTS)]):
            paths.append(Path(work) / f'{k}.z80')
            paths[-1].write_bytes(data)
        patchdata, _ = nxc.make(str(paths[0]), str(nex), entry(*files[0]),
                                dict(fix_label='Colour clash fix', publisher='Atlantis Software, 1989', version=VERSION),
                                more_dumps=[(str(p), entry(*f)) for p, f in zip(paths[1:], snaps)])
    main = files[0][0]
    groups, summaries = {}, {}            # tapes whose tables are the same share one TAP1
    for data, name in tapes[:len(PACKED)]:
        table, summaries[name] = packed_table(data, nxc.kind_of_name(name), snapshot.read_bytes())
        groups.setdefault(table, []).append((data, nxc.kind_of_name(name), name))
    for table, members in groups.items():
        patchdata = add_tapes(patchdata, main, members, table)
    for data, name in tapes[len(PACKED):]:
        patchdata = nxc.add_target(patchdata, main, data, nxc.kind_of_name(name), entry(data, name))
    patchdata = nxc.import_pok(patchdata, main, (reference / 'checked-trainers.pok').read_text())
    patchdata = nxc.set_field(patchdata, main, 'build_screen', 'nex')
    built = nex.read_bytes()
    for data, name in files:
        if nxc.apply(patchdata, game=data) != built:
            raise ValueError(f'NXC reconstruction from {name} failed')
    package.write_bytes(patchdata)
    return summaries


def build(snapshot, out, reference=None, package=None, patch=None):
    if package and not reference:
        raise ValueError('Packaging requires the staged loading screen and trainers')
    if package and md5(snapshot.read_bytes()).hexdigest() != TARGET:
        raise ValueError('The build starts from Kosmos 1.0\'s snapshot (TARGET)')
    patch = patch or Patch()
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
        return make_package(snapshot, out, reference, package)


def is_kosmos(snapshot):
    if snapshot.machine != '48K':
        return False
    # Heartbroken has the same blitter. Check Kosmos-specific dispatcher,
    # update-loop and star-plot callers before selecting this engine.
    sites = ((0xa7f7, '210f00'), (0xbb33, '2100e7cdddf8'),
             (0xb04d, 'cd59fa'), (0xce6c, 'cddf22'))
    return all(bytes(snapshot.memory[pc:pc + len(code) // 2]) == bytes.fromhex(code)
               for pc, code in sites)


# The replay compares IFF1 and IM at each recorded interrupt boundary, with
# the screen, sprites and memory (kosmos_verify; games/kosmos.md).
CMP = (26, 27)


def negative_patch():
    """The colour control: the bright white atlas and pair tables hold bright cyan."""
    patch = Patch()
    white, cyan = 15, 13
    atlas = bytearray(patch.extra_banks[25])
    atlas[white * 1024:(white + 1) * 1024] = atlas[cyan * 1024:(cyan + 1) * 1024]
    pairs = bytearray(patch.extra_banks[26])
    pairs[white * 512:(white + 1) * 512] = pairs[cyan * 512:(cyan + 1) * 512]
    patch.extra_banks[25], patch.extra_banks[26] = bytes(atlas), bytes(pairs)
    return patch


def frame_control_patch():
    """The frame control: the hidden-cell test (asm tile_cells) never finds a cell whose ink and paper
    match, so the sprites show what the original hides there, as 1.1 did (jattree/nxc#16)."""
    patch = Patch()
    work = bytearray(patch.extra_banks[15])
    test = bytes.fromhex('aee607fe01cb18')          # XOR (HL) / AND 7 / CP 1 / RR B
    if work.count(test) != 1:
        raise ValueError('Kosmos hidden-cell test not found')
    work[work.index(test) + 4] = 0                    # CP 0: never a carry, every cell shown
    patch.extra_banks[15] = bytes(work)
    return patch


def unit_tests(patch, z80):
    """Original bytes accepted; each guarded game or ROM site, changed, refused."""
    from unittest.mock import patch as replace
    from .z80tonex import Z80Snapshot
    patch.apply(Z80Snapshot(str(z80)))
    sites = [pc for pc, _, _ in GATES] + list(PRINTS) + [pc - 2 for pc in ROOM_WRITES] + [0xcdac, 0xce6c]
    for pc in sites:
        snap = Z80Snapshot(str(z80))
        bank = 0 if pc >= 0xc000 else 2
        damaged = bytearray(snap.banks[bank])
        damaged[pc & 0x3fff] ^= 255
        snap.banks[bank] = bytes(damaged)
        try:
            Patch().apply(snap)
        except ValueError as error:
            if f'{pc:04x}' not in str(error):
                raise
        else:
            raise ValueError(f'changed site at ${pc:04x} was accepted')
    roms = (0x38, 0xba8, 0xbe4, 0x2303, 0x2592, 0x386e)
    for pc in roms:
        rom = bytearray(rom48())
        rom[pc] ^= 255
        with replace(__name__ + '.rom48', lambda: rom):
            try:
                Patch()
            except ValueError as error:
                if f'{pc:04x}' not in str(error):
                    raise
            else:
                raise ValueError(f'changed ROM at ${pc:04x} was accepted')
    return len(sites), len(roms)


def verify(patch, rzx_path, stop=None, *, work, archive):
    from . import kosmos_verify
    return kosmos_verify.replay(Path(rzx_path), Path(work), Path(archive), stop, patch)


def negative_control(rzx_path, work, archive):
    """The colour control must fail the replay with wrong sprite samples."""
    try:
        verify(negative_patch(), rzx_path, 50, work=work, archive=archive)
    except ValueError as error:
        if 'replay differences' not in str(error):
            raise
        return str(error)
    raise ValueError('the cyan colour control passed the replay')


FRAME_FIELDS = 620      # the archive's first alien over the frame's side is at field 549


def frame_control(rzx_path, work, archive):
    """The frame control must fail the archive replay: sprite pixels outside the frame and wrong samples."""
    try:
        verify(frame_control_patch(), rzx_path, FRAME_FIELDS, work=work, archive=archive)
    except ValueError as error:
        found = re.search(r'replay differences: \[(\d+), (\d+), (\d+),.*outside the frame \[(\d+), (\d+)\]', str(error))
        if not found or not int(found[2]) or not int(found[4]):
            raise
        return dict(fields=int(found[1]), wrong_fields=int(found[2]), wrong=int(found[3]),
                    outside=int(found[4]), outside_fields=int(found[5]))
    raise ValueError('the frame control passed the replay')


def auto(args, z80, name, out, say):
    from tempfile import TemporaryDirectory
    snapshot = Path(z80)
    reference = snapshot.parent
    trainers = reference / 'checked-trainers.pok'
    if trainers.is_file() and not getattr(args, 'pok', None):
        args.pok = str(trainers)
    screen = reference / 'loading.scr'
    target = Path(out) / (name + '_sprites.nex')
    patch = Patch()
    build(snapshot, target, reference if screen.exists() else None, patch=patch)
    say(f'Sprites   : {target.name}')
    say('Boot      : simulated normal and NEXLOAD startup with DivMMC automap off')
    games, roms = unit_tests(patch, snapshot)
    say(f'Unit      : original bytes accepted, {games} changed game sites and {roms} changed ROM sites refused')
    tape = reference / 'Kosmos (1989)(Atlantis Software).tzx'
    if tape.is_file() and md5(snapshot.read_bytes()).hexdigest() == TARGET:
        made = tape_unit_tests(tape.read_bytes(), snapshot.read_bytes())
        say(f'Unit      : original tape table rebuilds the start ({made["copies"]} copies, {sum(made["carried"].values())} '
            f'bytes carried), {made["refused"]} changed loader bytes refused')
    recordings = [Path(r) for r in (args.rzx or ())]
    archive = reference / 'overspec-classic.zip'
    for recording in recordings:
        with TemporaryDirectory(dir=out) as work:
            counts = verify(patch, recording, args.quick, work=work, archive=archive)
            say(f'Verify    : {recording.name}, {counts[0]} fields, {counts[7]} ATTR reads, '
                'logical screen, saved bitmap, variables and sprite pixels PASSED')
    if recordings:
        from . import kosmos_verify
        with TemporaryDirectory(dir=out) as work:
            plots = kosmos_verify.check_clock(reference, Path(work))
            say(f'Unit      : native plot clock regenerated from keyboard.z80, {plots} shift and phase records identical')
        # The keyboard start plots a figure within its first ten fields.
        control = next((r for r in recordings if r.name == 'keyboard.rzx'), recordings[0])
        with TemporaryDirectory(dir=out) as work:
            negative_control(control, work, archive)
            say(f'Unit      : cyan colour control refused by the {control.name} replay')
        archive_rzx = next((r for r in recordings if r.name == 'kosmos.rzx'), None)
        if archive_rzx:
            with TemporaryDirectory(dir=out) as work:
                found = frame_control(archive_rzx, work, archive)
                say(f'Unit      : frame control (no hidden cells) refused by the first {FRAME_FIELDS} archive fields: '
                    f'{found["outside"]} sprite pixels outside the frame in {found["outside_fields"]} fields, '
                    f'{found["wrong"]} wrong samples in {found["wrong_fields"]}')
    say('Result    : PASSED')
    return True

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('snapshot', type=Path)
    parser.add_argument('out', type=Path)
    parser.add_argument('--reference', type=Path)
    parser.add_argument('--package', type=Path)
    args = parser.parse_args()
    build(args.snapshot, args.out, args.reference, args.package)
