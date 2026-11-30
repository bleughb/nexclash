"""Impossamole (Core Design / Gremlin Graphics, 1990, 128K): moving figures as hardware sprites.

The build starts from the tape entry (the state at USR $CC25 after the BASIC loader) and takes the five
levels from the player's tape into Next banks 16-25. games/impossamole.md has the design and the checks.
"""
import argparse
import hashlib
import json
from pathlib import Path

from . import tapeset, z80tonex as zt

PROFILE = Path(__file__).resolve().parents[1] / 'docs/profiles/impossamole.json'
TAPE_MD5 = '66208dd233f9b994ef743f50f97428d7'
START_MD5 = '87f938a8549d43f723bb63bfd3e9af55'
LEVEL_MD5 = ('0e2ea80ab5be1fbbf522cbe5067a302b', '11e93d682e2875121646f761ed1f177f', '81ece72e0501ff4c4a9972cea501bb19',
             '1a91036e72cf5ced10bd4cc9dbbf7e12', 'e8ec25021a1d40ea2d78e7de36f2f217')
SCREEN_OFFSET = 461                     # the 6,912-byte loading picture in the tape (TZX file offset)
SCREEN_MD5 = '76bdab5280ae0d96297856a307d08b23'
LEVEL_LEN = 0x51DF
LEVEL_BANK = 16                         # level n in banks 16 + 2n and 17 + 2n
TAIL_ADDR = 0x5D88                      # BASIC's dead stack below SP $5DE8 (games/impossamole.md)
W_PAGE = 25
# (address, original bytes, symbol or literal bytes). All sites are in bank 0 at $C000-$FFFF.
SITES = (
    (0xC044, 'DD21B4BE', ('CD', 'h_pass', '00')),
    (0xC060, 'DD21B4BE', ('CD', 'h_pass', '00')),
    (0xC20D, 'CD7AE4', ('CD', 'h_kern0')),
    (0xC27E, 'CD7AE4', ('CD', 'h_kern1')),
    (0xC34C, 'CD7AE4', ('CD', 'h_kern2')),
    (0xC3F2, 'CD7AE4', ('CD', 'h_kern3')),
    (0xC869, '210040', ('CD', 'h_cls')),
    (0xCCCE, 'CD21FF', ('CD', 'h_sync')),
    (0xCD65, '210017', ('CD', 'h_pause')),
    (0xCD90, '212865', ('CD', 'h_resume')),
    (0xCDC3, 'CD21FF', ('CD', 'h_syncs')),
    (0xCDD5, 'CD21FF', ('CD', 'h_sync10')),
    (0xCDE7, 'CD21FF', ('CD', 'h_sync12')),
    (0xCE1A, 'CD61C5', ('CD', 'h_pub2')),
    (0xD638, 'CD69C8', ('C3', 'h_load')),
)
# Trainers (bank 0): (address, original byte, enabled byte). Infinite energy is the archive POKE 53432,0 (touch
# damage, $D0B4 subtracts this operand). The other two are new: the shot hit at $F635 subtracts the actor's damage
# with SUB B ($F638); the death at $CCFF continues while $FE20 (a pickup's extra life) is set: JR Z,$CD10 removed.
TRAINERS = {
    'Infinite energy': [(0xD0B8, 0x01, 0x00)],
    'No damage from shots': [(0xF638, 0x90, 0x00)],
    'Infinite lives': [(0xCD03, 0x28, 0x00), (0xCD04, 0x0B, 0x00)],
}
ZXDB = '2460'
TAPE_BANKS = tuple(range(LEVEL_BANK, LEVEL_BANK + 10))


def load_profile():
    return json.loads(PROFILE.read_text())


def is_impossamole(snap):
    """The 128K tape entry with bank 0 at $C000 (zt.Z80Snapshot or skoolkit's Snapshot): the first three sites."""
    try:
        if hasattr(snap, 'is128') and hasattr(snap, 'banks'):
            if not snap.is128 or snap.port7ffd & 7:
                return False
            read = lambda a, n: bytes(snap.banks[0][a - 0xC000:a - 0xC000 + n])
        else:
            if not getattr(snap, 'machine', '48K').startswith('128'):
                return False
            read = lambda a, n: bytes(snap.memory[a:a + n])
        return all(read(a, len(old) // 2) == bytes.fromhex(old) for a, old, _ in SITES[:3])
    except (KeyError, TypeError, IndexError, AttributeError):
        return False


def tape_levels(raw):
    """The five levels from the player's tape, by their ID blocks (flag $80, ID n) -> [bytes] x 5."""
    blocks = tapeset.data_blocks(raw, 'tzx' if raw[:7] == b'ZXTape!' else 'tap')
    levels = {}
    for i, b in enumerate(blocks[:-1]):
        if len(b) == 3 and b[0] == 0x80 and len(blocks[i + 1]) == LEVEL_LEN + 2 and blocks[i + 1][0] == 0xFF:
            levels[b[1]] = bytes(blocks[i + 1][1:1 + LEVEL_LEN])
    out = [levels.get(n) for n in range(5)]
    if any(x is None or hashlib.md5(x).hexdigest() != m for x, m in zip(out, LEVEL_MD5)):
        raise ValueError('expected the Gremlin Impossamole tape with its five levels')
    return out


def loading_screen(raw):
    scr = raw[SCREEN_OFFSET:SCREEN_OFFSET + 6912]
    if hashlib.md5(scr).hexdigest() != SCREEN_MD5:
        raise ValueError('expected the loading picture at offset %d' % SCREEN_OFFSET)
    return scr


def work_page():
    """The work page's initial bytes: the lookup tables (games/impossamole.md "Design")."""
    p = bytearray(8192)
    for r in range(32):
        p[0x15A0 + 2 * r:0x15A2 + 2 * r] = (r * 44).to_bytes(2, 'little')
    for t in range(12):
        p[0x15F0 + t] = t * 22
    for k in range(4):
        for m in range(256):
            p[0x1A00 + 256 * k + m] = (0xF0 if m & (0x80 >> 2 * k) else 0) | (0x0F if m & (0x40 >> 2 * k) else 0)
    for a in range(256):
        for base, shift in ((0x1E00, 0), (0x1F00, 3)):
            idx = (a >> shift) & 7 | (8 if a & 0x40 else 0)
            p[base + a] = (idx if idx & 7 else 8) * 0x11
    return bytes(p)


class Patch:
    name = 'Impossamole sprites'
    uses_printer_buffer = False
    tail_addr = TAIL_ADDR
    hook_page_data = b''

    def __init__(self, tape, trainers=(), sprites=True, only=None):
        raw = Path(tape).read_bytes()
        if hashlib.md5(raw).hexdigest() != TAPE_MD5:
            raise ValueError('expected the Gremlin Impossamole TZX (MD5 %s)' % TAPE_MD5)
        self.levels = tape_levels(raw)
        prof = load_profile()['hooks']
        self.syms = {k: int(v, 16) for k, v in prof['syms'].items()}
        code = bytes.fromhex(prof['hooks'])
        page = bytearray(8192)
        page[:len(code)] = code
        self.page = bytes(page)
        self.stub_extra = bytes.fromhex(prof['setup'])
        self.setup_call = self.syms['setup']
        self.altrom = self.altrom0 = (0x2000, self.syms['rom_end'])
        self.slot1 = (24, self.syms['regblock'])
        self.sprites = sprites
        self.sites = []
        chosen = SITES if sprites else [x for x in SITES if x[0] == 0xD638]
        if only is not None:
            chosen = [x for x in SITES if x[0] in only or x[0] == 0xD638]
        for a, old, new in chosen:
            out = b''
            for part in new:
                out += zt.w16(self.syms[part]) if part in self.syms else bytes.fromhex(part)
            old = bytes.fromhex(old)
            if len(out) != len(old):
                raise ValueError('site %04X: %d bytes for %d' % (a, len(out), len(old)))
            self.sites.append((a, old, out))
        for name in trainers:
            for a, old, new in TRAINERS[name]:
                self.sites.append((a, bytes([old]), bytes([new])))
        self.extra_banks = {12: self.page + work_page()}
        for n, data in enumerate(self.levels):
            self.extra_banks[LEVEL_BANK + 2 * n] = data[:16384]
            self.extra_banks[LEVEL_BANK + 2 * n + 1] = data[16384:] + bytes(32768 - LEVEL_LEN)

    def apply(self, snap):
        if not snap.is128 or snap.pc != 0xCC25 or snap.port7ffd != 0x10:
            raise ValueError('expected the Impossamole tape entry (128K, PC $CC25, 7FFD $10)')
        bank = bytearray(snap.banks[0])
        for a, old, new in self.sites:
            at = a - 0xC000
            if bytes(bank[at:at + len(old)]) != old:
                raise ValueError('site %04x holds %s, expected %s' % (a, bank[at:at + len(old)].hex(), old.hex()))
            bank[at:at + len(new)] = new
        snap.banks[0] = bytes(bank)
        # The tail jumps to boot_resume, which puts the snapshot's bytes under the tail back and enters $CC25.
        tb = self.syms['tail_bytes'] - 0x2000
        page = bytearray(self.page)
        page[tb:tb + 80] = bytes(snap.banks[5][TAIL_ADDR - 0x4000:TAIL_ADDR - 0x4000 + 80])
        self.page = bytes(page)
        self.extra_banks[12] = self.page + self.extra_banks[12][8192:]
        snap.pc = self.syms['boot_resume']


def build(start, tape, out, trainers=(), sprites=True, only=None):
    """sprites=False: the plain control, the original graphics with only the levels from memory."""
    if hashlib.md5(Path(start).read_bytes()).hexdigest() != START_MD5:
        raise ValueError('expected the Impossamole tape entry snapshot (MD5 %s)' % START_MD5)
    patch = Patch(tape, trainers, sprites, only)
    zt.convert(str(start), str(out), quiet=True, patch=patch)
    Path(out).write_bytes(zt.automap_off(Path(out).read_bytes()))
    return patch


def boot_check(nex, start, patch):
    """The converter's stub and NEXLOAD (nextboot) to the game's entry $CC25: registers, the 128K banks against
    the patched start (boot_resume puts the tail area back), the extra banks, the alt ROM images, no sprites."""
    from . import nextboot
    s = zt.Z80Snapshot(str(start))
    patch.apply(s)
    bad = []
    banks, _, _ = nextboot.load_nex(str(nex))
    for b, data in patch.extra_banks.items():
        if bytes(banks[b]) != bytes(data):
            bad.append(('extra bank', b))
    _, tail, length = nextboot.tail_of(str(nex))
    for nexload in (False, True):
        st = nextboot.boot(str(nex), 0xCC25, nexload=nexload)
        bad += [('loader', nexload) + tuple(x) for x in st['bad']]
        R = st['R']
        want = {0: s.a, 1: s.f, 12: s.sp, 6: s.hl >> 8, 7: s.hl & 255, 8: s.ix >> 8, 9: s.ix & 255, 10: s.iy >> 8,
                11: s.iy & 255, 14: s.i, 27: s.im}
        bad += [('register', nexload, i, v, R[i]) for i, v in want.items() if R[i] != v]
        if bool(R[26]) != bool(s.iff1):
            bad.append(('IFF', nexload))
        for a in range(0x4000, 0x10000):
            if nexload and 0x5B00 <= a < 0x5C00:        # (the game writes its map there before reading it)
                continue
            bank = 5 if a < 0x8000 else 2 if a < 0xC000 else 0
            if st['mem'][a] != s.banks[bank][a & 0x3FFF]:
                bad.append(('RAM', nexload, hex(a)))
                break
        end = patch.syms['hooks_end']                # (the stub's register block follows at $3E00)
        for img in (0, 1):
            if bytes(st['alt'][img][0x2000:end]) != patch.page[:end - 0x2000]:
                bad.append(('alt ROM image %d' % img, nexload))
        if st['nr'].get(0x15, 0) & 1:
            bad.append(('sprites on at entry', nexload))
    return bad


def package(start, tape, nex, out, proof=None):
    """The .nxc: the player's TZX, the tape entry as the start, the five levels from the tape into banks 16-25,
    the loading picture while patching, three trainers off by default. -> the patch bytes."""
    from . import nxc
    trainers = [nxc.trn1(name, [(0, a - 0xC000, new) for a, _, new in edits]) for name, edits in TRAINERS.items()]
    fields = dict(file=Path(tape).name, title='Impossamole', zxdb_entry=ZXDB)
    info = dict(version='1.0', fix_label='Colour clash fix', publisher='Gremlin Graphics', build_screen=str(SCREEN_OFFSET),
                trainers_played='Each kept on its own damage: touches, shots, or the game-over check.',
                cheats_source='Infinite energy: the archive POKE. No damage from shots, Infinite lives: new.')
    summary = {}
    f, _ = nxc.make(str(tape), str(nex), fields, info, start=str(start), tape_banks=list(TAPE_BANKS),
                    trainer_blocks=trainers, tape_summary=summary,
                    proof=proof or {'emulator': 'JNext and OverSpec', 'hardware': 'Awaiting a Spectrum Next test'})
    Path(out).write_bytes(f)
    return f, summary


CMP = ('AF', 'BC', 'DE', 'HL', "AF'", "BC'", "DE'", "HL'", 'IX', 'IY', 'SP', 'PC', 'I', 'IFF', 'IM')   # R: never read


def verify(patch, rzx_path, stop=None, collect=0, progress=None, nex=None):
    from . import nxc
    from .impossamole_verify import check
    return check(patch, rzx_path, nxc.nex_banks(Path(nex).read_bytes()), stop, progress, collect)


def unit_tests(patch, start, nex, states=None):
    """Cases the recordings do not decide: every guarded site and trainer byte refuses a changed original, the
    trainers' bytes are what the menu writes, the hooks at all four incoming speeds, the clear with every sprite shown.
    -> Counter; failures end in '!'."""
    from collections import Counter
    c = Counter()
    for a, old, new in SITES:
        for i in range(len(bytes.fromhex(old))):
            snap = zt.Z80Snapshot(str(start))
            bank = bytearray(snap.banks[0])
            bank[a - 0xC000 + i] ^= 1
            snap.banks[0] = bytes(bank)
            try:
                Patch.apply(patch, snap)
                c['changed site accepted!'] += 1
            except ValueError:
                c['changed site bytes refused'] += 1
    snap = zt.Z80Snapshot(str(start))
    for name, edits in TRAINERS.items():
        for a, old, new in edits:
            c['trainer byte as expected' if snap.banks[0][a - 0xC000] == old else 'trainer byte differs!'] += 1
    if states:
        from .impossamole_verify import speed_cases, clear_case
        c.update(speed_cases(patch, nex, states))
        c.update(clear_case(patch, nex, states))
    return c


def negative_controls(patch, rzx_path, nex, stop=1500):
    """Broken builds the same check must reject: no colour table (wrong ink), no earlier glyphs (overlaps), no
    scenery in the published glyphs (the ULA keeps the figures). -> {control: failures found}."""
    from . import nxc
    from .impossamole_verify import check
    banks = nxc.nex_banks(Path(nex).read_bytes())
    syms = patch.syms
    out = {}

    def broken(label, edit):
        b = {k: bytearray(v) for k, v in banks.items()}
        edit(b)
        c, _, _ = check(patch, rzx_path, {k: bytes(v) for k, v in b.items()}, stop)
        out[label] = sum(v for k, v in c.items() if k.endswith('!') and k != 'speed writes')
    broken('ink table blank', lambda b: b[12].__setitem__(slice(0x2000 + 0x1E00, 0x2000 + 0x1F00), bytes(256)))
    rect = syms['scenery']
    broken('scenery skipped', lambda b: b[12].__setitem__(slice(rect - 0x2000, rect - 0x2000 + 1), b'\xC9'))
    return out


def auto(a, z80, name, out, say):
    """Plain control and sprite build from the tape entry and the player's tape, boot checks, the .nxc and its
    menu, unit cases, every recording through the differential check, negative controls."""
    import tempfile
    from collections import Counter
    from . import nxc, runchecks
    start, folder = Path(z80), Path(out)
    if hashlib.md5(start.read_bytes()).hexdigest() != START_MD5:
        raise ValueError('expected the Impossamole tape entry snapshot')
    tapes = list(getattr(a, 'tape', None) or []) or sorted(start.parent.glob('Impossamole*.tzx'))
    tape = next((Path(t) for t in tapes if hashlib.md5(Path(t).read_bytes()).hexdigest() == TAPE_MD5), None)
    if tape is None:
        raise ValueError('supply the Gremlin Impossamole TZX with --tape (MD5 %s)' % TAPE_MD5)
    a.tape = []
    plain, sprites = folder / (name + '.nex'), folder / (name + '_sprites.nex')
    control = build(start, tape, plain, sprites=False)
    patch = build(start, tape, sprites)
    errors = []
    for kind, file, p in (('Plain', plain, control), ('Sprites', sprites, patch)):
        bad = boot_check(file, start, p)
        errors += bad
        say('%-10s: %s %s  boot %s' % (kind, file.name, hashlib.md5(file.read_bytes()).hexdigest(),
                                       'OK' if not bad else repr(bad[:3])))
    raw = tape.read_bytes()
    with tempfile.TemporaryDirectory(prefix='impossamole-nxc-') as d:
        f, summary = package(start, tape, sprites, Path(d) / 'Impossamole.nxc')
        menu = Counter()
        for k in range(1 << len(TRAINERS)):
            chosen = [i + 1 for i in range(len(TRAINERS)) if k >> i & 1]
            names = [n for i, n in enumerate(TRAINERS) if k >> i & 1]
            want = Path(d) / 'want.nex'
            build(start, tape, want, trainers=names)
            got = nxc.apply(f, game=raw, chosen=chosen)
            menu['menu selections' if got == zt.automap_off(want.read_bytes()) or got == want.read_bytes()
                 else 'menu selection differs!'] += 1
        say('NXC       : %d bytes, %d from the tape, %d carried; %s' % (
            len(f), summary.get('from_tape', 0), summary.get('residual', 0), dict(menu)))
        errors += [k for k in menu if k.endswith('!')]
    totals, states = Counter(), {}
    for path in list(getattr(a, 'rzx', None) or []):
        c, ex, st = verify(patch, path, getattr(a, 'quick', None), collect=0 if states else 2, nex=sprites)
        states = states or st
        totals.update(c)
        wrong = sum(v for k, v in c.items() if k.endswith('!'))
        runchecks.measured(runchecks.RUN, 'sprite pictures ' + Path(path).name, c['pictures'], wrong, coverage=dict(c))
        say('Verify    : %s %d frames, %d pictures, %d owned pixels, %d published glyph cells as scenery, '
            '%d level loads, %s' % (Path(path).name, c['frames'], c['pictures'], c['owned pixels'],
                                     c['glyph cells as scenery'], c['level loads'],
                                     'PASSED' if not wrong else 'FAILED %r' % ex[:4]))
        if wrong:
            errors.append(Path(path).name)
    unit = unit_tests(patch, start, nxc.nex_banks(sprites.read_bytes()), states)
    say('Unit      : %s' % dict(unit))
    errors += [k for k in unit if k.endswith('!')]
    paths = list(getattr(a, 'rzx', None) or [])
    quick = getattr(a, 'quick', None)
    if paths and (not quick or quick >= 1500):
        neg = negative_controls(patch, paths[0], sprites)
        say('Negative  : %s' % neg)
        errors += ['negative control %s passed!' % k for k, v in neg.items() if not v]
    say('Result    : ' + ('FAILED %r' % errors[:5] if errors else ('PASSED' if paths else 'rebuilt, no recording')))
    return not errors


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('start', type=Path)
    ap.add_argument('tape', type=Path)
    ap.add_argument('-o', '--output', type=Path, required=True)
    ap.add_argument('--trainer', action='append', default=[])
    ap.add_argument('--plain', action='store_true', help='the control: original graphics, levels from memory')
    a = ap.parse_args()
    build(a.start, a.tape, a.output, a.trainer, not a.plain)
    print(a.output, hashlib.md5(a.output.read_bytes()).hexdigest())


if __name__ == '__main__':
    main()
