"""Batman (Ocean, 1986, 48K). Original ULA picture and optional trainers."""
import argparse
from collections import Counter
import hashlib
from itertools import product
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from . import hooklib, nextboot, rzx, simrun, z80tonex
from .green_beret import PlainPatch
from .jack_the_nipper import restored_boot_check


SUPPORTED_STARTS = {
    'af9f1a6fb79c47bdf9a3ac15a5fef9c7',  # Ocean archive snapshot
    '9730b0dd1ac81ed2aa18545e921547cf',  # batman1.rzx start
}
TAPE_NAME = 'Batman (1986)(Ocean)[48-128K].tap'
TAPE_MD5 = '371a3d3745f88359e7ac2d712837b591'


def tape_bytes(path):
    tape = Path(path).read_bytes()
    if hashlib.md5(tape).hexdigest() != TAPE_MD5:
        raise ValueError('Expected the original 48-128K Ocean Batman TAP')
    return tape


def tape_patch(tape_path, start, built, output, development=None):
    """Keep even the saved menu and workspace out of TAP1 literal sites."""
    from . import nxc, nxcout
    tape = tape_bytes(tape_path)
    nxc.ZX0_DIR = nxcout.zx0_dir()
    base = Path(built).read_bytes()
    if hashlib.md5(base).hexdigest() != 'b09d9c7fa45c4a25df8102c73dbbc780':
        raise ValueError('Expected the verified Batman original-display loading build')
    target = dict(file=TAPE_NAME, title='Batman')
    info = dict(version='1.0', publisher='Ocean, 1986', patch_by='Jon Attree',
                fix_label='Next compatibility', build_screen='111', build='Batman original display')
    sets = {}
    if development:
        sets['Enhanced'] = str(development)
        info.update(version='1.1', notes='Development test. Enhanced timing and pixel proof in progress.')
    patch, _ = nxc.make(str(tape_path), str(built), target, info, start=str(start), rom=2, colours=sets)
    opened = nxc.check_key(patch, tape)
    st, blocks = opened[:2]
    extents = nxc.tape_blocks(tape, nxc.KIND_TAP)
    payloads = [tape[a:a+n] for a, n in extents]
    result = []
    for tag, body in blocks:
        if tag == nxc.TAPE_TAG:
            entry = nxc.parse_tap1(body)
            table = nxc.parse_tape_table(nxc.tape_table_of(st, entry), extents)
            copies = table['copies']
            # Short matches in the live menu, stack and lookup table fall below
            # the general packager's 16-byte threshold. Zero-filled gaps are free.
            for bank, offset, data in table['sites']:
                i = 0
                while i < len(data):
                    if not data[i]:
                        i += 1
                        continue
                    size = 1
                    match = None
                    while i + size <= len(data):
                        key = data[i:i + size]
                        found = next(((k, p.index(key)) for k, p in enumerate(payloads) if key in p), None)
                        if found is None:
                            break
                        match = (*found, size, bank, offset + i)
                        size += 1
                    if match is None:
                        raise ValueError('Saved state cannot be reconstructed from the tape')
                    copies.append(match)
                    i += match[2]
            copies.sort(key=lambda c: (nxc.ORDER.index(c[3]), c[4]))
            raw = nxc.tape_table(table['header'], table['crc'], copies, [])
            if len(raw) > nxc.TAPE_TABLE_MAX:
                raise ValueError('Batman tape table exceeds loader memory')
            body = body[:len(body)-len(entry['data'])] + st.block(tag, entry['stream'])(nxc.zx0(raw))
        result.append((tag, body))
    patch = nxc.seal(patch[:nxc.CHECK_AT], result, st)
    trainers = load_profile()['trainers']
    patch = nxc.import_pok(patch, tape, trainer_pok(start, trainers))
    original = nxc.original_with_pokes(patch, tape, [])
    snapshot = Path(start).read_bytes()
    if original != nxc.start_snapshot(nxc.start_header(snapshot), nxc.snapshot_of(snapshot, nxc.KIND_Z80).banks):
        raise ValueError('TAP1 did not reproduce the complete start')
    if nxc.patched_bytes(patch, tape).keys() & {0, 2, 5}:
        raise ValueError('Unexpected game RAM construction sites')
    for look, reference in [(None, base)] + ([('Enhanced', Path(development).read_bytes())] if development else []):
        for flags in product((False, True), repeat=2):
            chosen = [str(i) for i, enabled in enumerate(flags, 1) if enabled]
            candidate = nxc.apply(patch, game=tape, colours=look, chosen=chosen, ram_top=nxc.NEXT_1MB)
            expected = bytearray(reference)
            bank_offset = 512 + len(nxc.nex_screen(reference)) + list(nxc.nex_banks(reference)).index(2) * 16384
            for enabled, trainer in zip(flags, trainers):
                if enabled:
                    expected[bank_offset + trainer['address'] - 0x8000] = trainer['value']
            if candidate != expected:
                raise ValueError(f'Tape patch failed for {look} with trainers {chosen}')
    Path(output).write_bytes(patch)
    print(f'TAP1: {len(copies)} copies, {sum(c[2] for c in copies)} bytes from tape, '
          f'zero literal sites, {len(raw)} table bytes, {8 if development else 4} builds checked')


def upgrade_patch(approved, tape_path, start, enhanced_loading, output):
    """Add the painted option to the owner's existing package, preserving its other blocks."""
    from . import nxc, nxcout
    tape = tape_bytes(tape_path)
    original = Path(approved).read_bytes()
    if hashlib.md5(original).hexdigest() != '09aa45e822f96c4d3de15aaa569559e7':
        raise ValueError('Expected the approved Batman tape package')
    nxc.ZX0_DIR = nxcout.zx0_dir()
    opened = nxc.check_key(original, tape)
    nonce, _ = nxc.blocks(original)
    with TemporaryDirectory() as work:
        default = Path(work) / 'default.nex'
        default.write_bytes(nxc.apply(original, game=tape))
        with_set, _ = nxc.make(str(tape_path), str(default), dict(file=TAPE_NAME), {},
                               start=str(start), colours={'Enhanced': str(enhanced_loading)},
                               nonce=nonce, master=opened.master)
    colour, = [block for block in nxc.blocks(with_set)[1] if block[0] == nxc.BIG_TAG]
    merged = nxc.seal(original[:nxc.CHECK_AT], [*opened[1], colour], opened[0])
    release = nxc.set_version(merged, tape, '1.2')
    painted = Path(enhanced_loading).read_bytes()
    banks = list(nxc.nex_banks(painted))
    base = 512 + len(nxc.nex_screen(painted)) + banks.index(2) * 16384
    for flags in product((False, True), repeat=2):
        chosen = [str(i) for i, enabled in enumerate(flags, 1) if enabled]
        expected = bytearray(painted)
        for enabled, trainer in zip(flags, load_profile()['trainers']):
            if enabled:
                expected[base + trainer['address'] - 0x8000] = trainer['value']
        for look, wanted in ((None, nxc.apply(original, game=tape, chosen=chosen)), ('Enhanced', expected)):
            if nxc.apply(release, game=tape, colours=look, chosen=chosen, ram_top=nxc.NEXT_1MB) != wanted:
                raise ValueError(f'Batman 1.2 does not reproduce {look} with trainers {chosen}')
    Path(output).write_bytes(release)


CMP = hooklib.CMP_R + [24]  # include the current PC at each RZX boundary


def load_profile():
    return json.loads((Path(__file__).resolve().parents[1] / 'docs/profiles/batman.json').read_text())


def is_batman(snap):
    if snap.machine != '48K' or snap.memory[0x8E1D] != 0xE9:
        return False
    return all(bytes(snap.memory[s['addr']:s['addr'] + len(s['bytes']) // 2]).hex() == s['bytes']
               for s in load_profile()['signature'])

# Each indirect target at 8E1D selects a clipped width and source stride.
BLITS = {
    0x86A4: (1, 3), 0x86B9: (2, 3), 0x86D5: (3, 3),
    0x86F8: (1, 4), 0x870F: (2, 4), 0x872D: (3, 4), 0x8752: (4, 4),
    0x877D: (1, 5), 0x8796: (2, 5), 0x87B6: (3, 5), 0x87DD: (4, 5), 0x880A: (5, 5),
}
BLIT_RETURNS = {0x86B8, 0x86D4, 0x86F7, 0x870E, 0x872C, 0x8751,
                0x877C, 0x8795, 0x87B5, 0x87DC, 0x8809, 0x883C}
SCREEN_COPIES = {0x8324, 0x8342, 0x8344, 0x8362, 0x8364, 0x8366,
                 0x8384, 0x8386, 0x8388, 0x838A, 0x83A9, 0x83AB, 0x83AD, 0x83AF, 0x83B1}
OTHER_COPY_CALLERS = {0x7EDA, 0x7EE3, 0x7F17, 0x8421}
PLAYER_NODES = {0x8F1A, 0x8F2C}


def check_plots(recording, stop=None):
    """Measure unchanged masked plots and two proposed player overlays on the 48K game."""
    segments = rzx.read_segments(str(recording))
    if not segments or segments[0][0].machine != '48K':
        raise ValueError('Expected a 48K Batman recording')
    memory = segments[0][0].memory
    if any(memory[pc] != opcode for pc, opcode in ((0x8D35, 0xED), (0x8E1D, 0xE9), (0x86A4, 0xD9))):
        raise ValueError('Recording does not start with the Ocean Batman renderer')
    counts = Counter()
    expected = {}
    # Unlike a hardware sprite placed over the ULA, the original can paint over
    # individual black or ink pixels of either player piece later in the list.
    visible, silhouette, ink = (bytearray(256) for _ in range(3))
    object_addresses, graphics, heights = set(), set(), set()
    scene_copy = False

    def observe(pc, sim):
        nonlocal scene_copy
        m, regs = sim.memory, sim.registers
        if pc == 0x8D35:
            visible[:] = bytes(256)
            silhouette[:] = bytes(256)
            scene_copy = False
        elif pc == 0x8D9A:
            scene_copy = True
        elif pc in OTHER_COPY_CALLERS:
            scene_copy = False
        elif pc in SCREEN_COPIES:
            if scene_copy:
                source = regs[6] * 256 + regs[7]
                if source >> 8 != 0xA0:
                    raise ValueError('Unexpected source for room screen copy')
                i = source & 255
                differing = ink[i] ^ m[source]
                hidden = silhouette[i] & ~visible[i]
                counts['visible player pixel samples'] += visible[i].bit_count()
                counts['opaque black player samples'] += (visible[i] & ~ink[i]).bit_count()
                counts['covered player samples'] += hidden.bit_count()
                counts['wrong unclipped pixels'] += (differing & hidden).bit_count()
                counts['false ownership by equal colour'] += (hidden & ~differing).bit_count()
                counts['wrong clipped player pixels'] += (visible[i] & differing).bit_count()
        elif pc == 0x8E1D:
            if expected:
                raise ValueError('Next dispatch reached before previous blit returned')
            width, stride = BLITS[regs[6] * 256 + regs[7]]
            node = m[0x8DAA] + 256 * m[0x8DAB]
            player = node in PLAYER_NODES
            object_addresses.add(node)
            graphics.add(m[0x9692] & 127)
            height = regs[2] or 256
            if player:
                heights.add(height)
                counts['player dispatches'] += 1
            counts['dispatches'] += 1
            dest = regs[18] * 256 + regs[19]
            source = regs[20] * 256 + regs[21]
            mask = regs[22] * 256 + regs[23]
            if dest >> 8 != 0xA0:
                raise ValueError('Unexpected masked plot destination')
            for y in range(height):
                for x in range(width):
                    i = (dest + 6 * y + x) & 255
                    bits = m[(source + y * stride + x) & 65535]
                    keep = m[(mask + y * stride + x) & 65535]
                    opaque = bits | (255 ^ keep)
                    address = 0xA000 + i
                    expected[address] = (m[address] & keep) | bits
                    visible[i] &= 255 ^ opaque
                    if player:
                        ink[i] = (ink[i] & ~opaque) | bits
                        visible[i] |= opaque
                        silhouette[i] |= opaque
        elif pc in BLIT_RETURNS and expected:
            counts['returns checked'] += 1
            counts['bytes checked'] += len(expected)
            counts['wrong masked bytes'] += sum(m[a] != b for a, b in expected.items())
            expected.clear()

    watch = SCREEN_COPIES | OTHER_COPY_CALLERS | BLIT_RETURNS | {0x8D35, 0x8D9A, 0x8E1D}
    frames, desync = rzx.trace(str(recording), watch, observe, stop=stop)
    return dict(frames=frames, desync=desync, counts=dict(counts), pending_bytes=len(expected),
                object_addresses=len(object_addresses), graphics=len(graphics), player_heights=sorted(heights))


def build_plain(source, destination):
    """Restore all game RAM before the original IM 2 entry at 0xFFFF."""
    source, destination = Path(source), Path(destination)
    if destination.suffix.lower() != '.nex':
        raise ValueError('The plain output must be a .nex file')
    if hashlib.md5(source.read_bytes()).hexdigest() not in SUPPORTED_STARTS:
        raise ValueError('Unsupported Batman snapshot')
    # The plotter reads Sinclair ROM byte 2 via an empty object pointer.
    # This bootstrap provides that ROM and restores both the NEXLOAD workspace
    # and the temporary tail. Its upper-ROM working span misses vector 0x39FF.
    patch = PlainPatch()
    patch.name = 'Batman original display'
    patch.tail_addr = 0x7BFF
    with TemporaryDirectory(dir=destination.parent) as work:
        output = Path(work) / 'plain.nex'
        z80tonex.convert(str(source), str(output), patch=patch, quiet=True)
        output.write_bytes(z80tonex.automap_off(output.read_bytes()))
        output.replace(destination)
    return patch


def game_entry(nex, source, nexload):
    snap = z80tonex.Z80Snapshot(str(source))
    state = nextboot.boot(str(nex), snap.pc, nexload=nexload, sysrom=nextboot.system_rom3()[0],
                          nr={0x0A: 0x11, 0x15: 1, 0x07: 3})
    if (state['bad'] or state['R'][15] != snap.r or state['mem'][2] != 0x11
            or state['nr'][0x0A] & 0x10 or state['nr'][0x15] or state['nr'][0x07]):
        raise ValueError('Batman boot did not restore the expected ROM, R, automap, ULA or CPU speed')
    return state


def unit_tests(nex, source, patch):
    for loader in (False, True):
        problems = nextboot.check(str(nex), str(source), patch,
                                  (patch.tail_addr, patch.tail_addr + patch.tail_restore_bytes), nexload=loader)
        problems += restored_boot_check(str(nex), str(source), patch, nexload=loader)
        if problems:
            raise ValueError(f'Batman boot (NEXLOAD {loader}): {problems}')
        game_entry(nex, source, loader)


def negative_tail(nex, source, patch):
    """Damage the backup in the NEX, then require the game-entry check to see that byte in RAM."""
    from . import nxc
    raw = bytearray(nex.read_bytes())
    banks = list(nxc.nex_banks(raw))
    bank, slot = divmod(patch.slot1[0], 2)
    offset = 512 + len(nxc.nex_screen(raw)) + banks.index(bank) * 16384 + slot * 8192
    raw[offset + (patch.slot1[1] & 8191) + 20] ^= 1
    with TemporaryDirectory() as work:
        broken = Path(work) / 'tail.nex'
        broken.write_bytes(raw)
        problems = restored_boot_check(str(broken), str(source), patch, nexload=True)
    if problems != [('RAM at the game start differs (the tail too)', 1, [f'{patch.tail_addr:04X}'])]:
        raise ValueError(f'Corrupt Batman tail was not identified: {problems}')


def verify(entry, rzx_path, stop=None):
    """Compare each boundary with the stock replay, starting the second from the actual NEX boot."""
    memory = bytes(entry['mem'][a] for a in range(65536))
    expected = []
    total, _ = simrun.rzx_frames(rzx_path)
    boundaries = min(total, stop or total) + 1

    class Replay:
        frame_only = True

        def __init__(self, built):
            self.built = built

        def on_sim(self, sim):
            self.sim = sim
            if self.built:
                sim.memory[:] = memory
                for i in CMP:
                    sim.registers[i] = entry['R'][i]

        def on_frame(self, n):
            ram = hashlib.blake2b(bytes(self.sim.memory[0x4000:]), digest_size=16).digest()
            sample = (ram, tuple(self.sim.registers[i] for i in CMP))
            if not self.built:
                expected.append(sample)
            elif n > len(expected) or sample != expected[n - 1]:
                raise ValueError(f'{rzx_path}: game RAM or registers differ at boundary {n}')

        def on_desync(self, n, message):
            raise ValueError(f'{rzx_path}: desync at frame {n}: {message}')

    for built in (False, True):
        seen = simrun.play_rzx(rzx_path, Replay(built), stop=stop)
        if seen != boundaries:
            raise ValueError(f'{rzx_path}: replay visited {seen} of {boundaries} boundaries')
    return boundaries


def trainer_pok(source, trainers):
    snap = z80tonex.Z80Snapshot(str(source))
    lines = []
    for t in trainers:
        if snap.read(t['address']) != t['original']:
            raise ValueError(f"Unexpected original byte for {t['name']}")
        lines.extend(['N' + t['name'], 'Z 8 {address} {value} {original}'.format(**t)])
    return '\n'.join(lines + ['Y', ''])


def collision_units(recording, work, trainers):
    """Branch from the archive contact with no keys held, once per menu combination."""
    from skoolkit.snapshot import Snapshot
    from .machine import Machine
    cut = str(work / 'contact.rzx')
    if rzx.cut(recording, 29373, 200, cut) != 200:
        raise ValueError('Batman collision segment incomplete')
    start, _ = rzx.extract(cut)
    for lives, immune in product((False, True), repeat=2):
        snap = Snapshot.get(start)
        for enabled, t in zip((lives, immune), trainers):
            if snap.memory[t['address']] != t['original']:
                raise ValueError('Unexpected trainer site at collision')
            if enabled:
                snap.memory[t['address']] = t['value']
        m = Machine(snap)
        initial = m.sim.memory[0x8F01]
        timers = []
        for _ in range(200):
            m.frame()
            timers.append(m.sim.memory[0x9B06])
        observed = initial, m.sim.memory[0x8F01], max(timers), sum(bool(v) for v in timers)
        expected = 0x10, 0x10 if lives or immune else 0x09, 0 if immune else 12, 0 if immune else 122
        if observed != expected:
            raise ValueError(f'Batman collision, lives={lives} immunity={immune}: {observed} != {expected}')


def auto(a, z80, name, out, say):
    from . import batman_layer2, batman_replay, runchecks
    from .hard_drivin import with_screen
    source, out = Path(z80), Path(out)
    profile = load_profile()
    a.publisher = getattr(a, 'publisher', None) or 'Ocean, 1986'
    a.fix_label = getattr(a, 'fix_label', None) or 'Next compatibility'
    a.display_model = profile['display_model']
    a.nxc_rom = 2
    plain = out / (name + '.nex')
    patch = build_plain(source, plain)
    say('Game      : Batman (Ocean, 1986), original display')
    unit_tests(plain, source, patch)
    negative_tail(plain, source, patch)
    say(f'Plain     : {plain.name}  {hashlib.md5(plain.read_bytes()).hexdigest()}  boot OK')
    screen = source.with_name('batman.scr')
    loading = None
    tapes = getattr(a, 'tape', None) or []
    if len(tapes) > 1:
        raise ValueError('Batman takes one Ocean tape')
    if tapes or screen.is_file():
        data = tape_bytes(tapes[0])[111:7023] if tapes else screen.read_bytes()
        if hashlib.md5(data).hexdigest() != '8605b0815d9a3378997df5df8ba843e5':
            raise ValueError('Expected the Ocean Batman loading screen in batman.scr')
        loading = out / (name + '_loading.nex')
        with_screen(plain, loading, data)
        unit_tests(loading, source, patch)
        say(f'Loading   : {loading.name}, 6912 bytes of original tape screen, boot OK')
    else:
        say('Loading   : batman.scr absent, building without the tape picture')

    pok = trainer_pok(source, profile['trainers'])
    if getattr(a, 'pok', None):
        supplied = Path(a.pok)
        if (supplied.read_text() != pok and
                hashlib.md5(supplied.read_bytes()).hexdigest() != 'c1cbcd956050cdca8f9e6e58cb419f3a'):
            raise ValueError('Expected the Ocean archive POK or the two verified Batman trainers')
    pok_path = out / (name + '_verified.pok')
    pok_path.write_text(pok)
    a.pok = str(pok_path)
    manifest = dict(default=plain.name, plain=plain.name, loading=loading.name if loading else None)
    painting = source.with_name('Batman_PAINTING_SPRITES.png')
    layout = painting.with_name(painting.stem + '_layout.json')
    enhanced = None
    if painting.exists() or layout.exists():
        enhanced = out / (name + '_enhanced.nex')
        painted_patch = batman_layer2.build(source, enhanced, painting, layout)
        unit_tests(enhanced, source, painted_patch)
        look = dict(default=enhanced.name)
        if loading:
            enhanced_loading = out / (name + '_enhanced_loading.nex')
            with_screen(enhanced, enhanced_loading, data)
            unit_tests(enhanced_loading, source, painted_patch)
            look['loading'] = enhanced_loading.name
        manifest['colours'] = {'Enhanced': look}
        say(f'Enhanced  : {enhanced.name}, owner painting, boot OK')
    (out / (name + '_outputs.json')).write_text(json.dumps(manifest, indent=1))

    for recording in a.rzx or []:
        with TemporaryDirectory() as work:
            start = Path(work) / 'start.z80'
            _, ext = rzx.extract(recording, str(start))
            digest = hashlib.md5(start.read_bytes()).hexdigest()
            play, src = loading or plain, source
            if ext == 'z80' and digest in SUPPORTED_STARTS and digest != hashlib.md5(source.read_bytes()).hexdigest():
                play, src = Path(work) / 'recorded.nex', start
                other = build_plain(src, play)
                unit_tests(play, src, other)
            samples = verify(game_entry(play, src, True), recording, a.quick)
            say(f'Verify    : {Path(recording).name}, {samples - 1} frames, {samples} boundaries, '
                f'49152 RAM bytes and {len(CMP)} register fields each: IDENTICAL')
            if enhanced:
                painted = enhanced_loading if loading else enhanced
                if src == start:
                    painted = Path(work) / 'recorded_enhanced.nex'
                    painted_patch = batman_layer2.build(start, painted, painting, layout)
                    unit_tests(painted, start, painted_patch)
                frames, reads, pictures = batman_replay.verify(painted, recording, Path(work), a.quick)
                say(f'Enhanced  : {Path(recording).name}, {frames} frames, {reads} inputs, '
                    f'{pictures} matching positions, Layer 2 and ULA pictures')
                runchecks.measured(runchecks.RUN, 'Enhanced ' + Path(recording).name, pictures,
                                   coverage=dict(frames=frames, reads=reads))
            if samples > 29573 and hashlib.md5(Path(recording).read_bytes()).hexdigest() == '68b2492b14d871ea925ba989d2a88bcd':
                collision_units(recording, Path(work), profile['trainers'])
                say('Unit      : all four trainer combinations at archive contact, 200 frames each: PASS')
    say('Unit      : boot with and without NEXLOAD, wrong tail byte detected: PASS')
    say('Result    : PASSED')
    return True


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--plain', nargs=2, metavar=('SNAPSHOT', 'OUTPUT'),
                        help='build the original-display NEX')
    action.add_argument('--check-plots', metavar='RZX', help='measure original plots and player clipping')
    action.add_argument('--tape-patch', nargs=4, metavar=('TAP', 'START', 'LOADING_NEX', 'OUT'))
    action.add_argument('--upgrade', nargs=5, metavar=('APPROVED_NXC', 'TAP', 'START', 'ENHANCED_LOADING', 'OUT'))
    parser.add_argument('--development-colours', metavar='NEX', help='also package the experimental loading NEX')
    args = parser.parse_args()
    if args.upgrade:
        upgrade_patch(*args.upgrade)
    elif args.tape_patch:
        tape_patch(*args.tape_patch, development=args.development_colours)
    elif args.plain:
        build_plain(*args.plain)
    else:
        result = check_plots(args.check_plots)
        print(json.dumps(result, indent=2))
        counts = result['counts']
        if (result['desync'] or result['pending_bytes'] or not counts.get('visible player pixel samples')
                or counts.get('wrong masked bytes') or counts.get('wrong clipped player pixels')):
            raise SystemExit(1)
