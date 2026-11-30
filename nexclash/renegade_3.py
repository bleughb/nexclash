"""Renegade III - The Final Chapter (Imagine, 1989, 128K) - engine 'renegade_3': every figure as hardware sprites.

The game draws its figures masked into a screen-layout back buffer (bank 0, $C000-$D3FF), saving the background
under each on an undo stack, copies the buffer to the screen once an update ($9C11) and restores the backgrounds at
the top of the next update ($9887). The hooks (asm/renegade_3_hooks.asm) build sprites from the draw list at the
copy and run the game's own restore before the copy instead of after it, so the ULA only gets scenery.
Facts, design and results: games/renegade_3.md.
"""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from . import z80tonex as zt

RECORD = 'renegade_3'
PROFILE = Path(__file__).resolve().parents[1] / 'docs/profiles/renegade_3.json'
START_MD5 = 'c74603710b5b034e7b1529249b37c2fe'      # the recording's start: the menu (SPIN 0.5, SpeedLock 4 tape)
TAIL_ADDR = 0xBC00                                  # the undo store (write-first); boot_resume puts its bytes back
TAIL_N = 64
W_PAGE = 25
ALT_BANK = 12                                       # page 24 = the alt ROM image source, page 25 = the work page
ZXDB = '4090'
TAP_NAME = 'Renegade III - The Final Chapter (1989)(Imagine Software)[48-128K].tap'
TAP_MD5 = '2266bfd0c2f99c6e7c7d233b3ca1dadd'
LOAD_SCREEN = 'renegade3_loading.scr'                # the TAP's own loading picture, as its loader unpacks it
LOAD_MD5 = '24a517d90a8d3db3d2518973bd530d35'
# (address, original bytes, new: symbol or bytes). All in bank 2.
SITES = (
    (0x876D, 'CD8798', ('CD', 'e_top')),
    (0x87AD, 'CD119C', ('CD', 'e_copy')),
    (0x9849, 'CD55A1', ('CD', 'e_draw')),
    (0xA043, '21FF5A', ('CD', 'e_cls')),
    (0x65EB, '2135A0', ('CD', 'e_new')),
)
INTERIORS = tuple(a + k for a, _, _ in SITES for k in (1, 2))
# Trainers (bank 2): (address, original byte, trainer byte). No .pok exists for this game; all are read from its code.
TRAINERS = {
    'Infinite energy': [(0x963B, 0x3D, 0xB7)],              # a hit: DEC A of the energy ($8BEA) -> OR A
    'Infinite lives': [(0x9664, 0x35, 0xA6)],               # a life lost: DEC (HL) of the lives ($A035) -> AND (HL)
    'Infinite time': [(0x98AD, 0x35, 0xB4)],                # the clock's tick: DEC (HL) -> OR H (it returns at once)
    'Q+T skips a zone': [(0x8791, 0x3A, 0x3E), (0x8792, 0x41, 0x01), (0x8793, 0xA0, 0x00)],   # the game's own key, on
}
# Trainers in the work page: the zone a new game starts in (V_START; e_new at $65EB). Egypt only: a new game set to the
# castle or the future (2, 3) stopped with a blank play area in a play test (games/renegade_3.md "Cheats").
ZONE_TRAINERS = {'Start in Egypt': 1}
V_START_OFF = 0x1146                                # V_START in the work page (VARS $5100 + 70, slot 2 at $4000)

# Sprite colours: palette offset k -> body colour (Spectrum index; 1 = ink, black, in every offset).
# Offset 0: the player and every human (Target Renegade's owner choice: body white without bright, ink black).
# The rest is a PROPOSAL (games/renegade_3.md "Colours"), by kind of figure, until the owner answers.
KINDS = [
    ('player and people', 7),           # 0 owner choice (Target Renegade): grey body, black ink
    ('dinosaurs and aliens', 4),        # 1 proposal: green
    ('pterodactyl and birds', 2),       # 2 proposal: red
    ('mummies', 15),                    # 3 proposal: bright white
    ('jackal guards and robots', 5),    # 4 proposal: cyan
    ('time capsule', 3),                # 5 proposal: magenta
    ('fire, eggs and shots', 6),        # 6 proposal: yellow
    ('flying craft', 1),                # 7 proposal: blue
]
# Per zone: (first graphic address, last, kind). The first match wins; no match = kind 0.
RANGES = {
    0: [(0x6852, 0x69D3, 5), (0xEC00, 0xF3FF, 1), (0xF594, 0xF653, 1), (0xF432, 0xF553, 2), (0xF554, 0xF593, 6)],
    1: [(0x6852, 0x69D3, 5), (0xAF00, 0xB0FF, 4), (0xACA0, 0xACFF, 4), (0xB300, 0xB3FF, 4), (0xADE0, 0xAEFF, 4),
        (0xED00, 0xF0FF, 4), (0xAA00, 0xAC9F, 3), (0xB100, 0xB2FF, 3), (0xE800, 0xECFF, 3), (0xF100, 0xF1FF, 6)],
    2: [(0x6852, 0x69D3, 5), (0xB440, 0xB4FF, 2), (0xF500, 0xF6FF, 2)],
    3: [(0x6852, 0x69D3, 5), (0xF45C, 0xF8FF, 1), (0xB300, 0xB6FF, 1), (0xB700, 0xB8FF, 7), (0xB974, 0xB9FF, 6),
        (0xAA00, 0xB2FF, 4), (0xE800, 0xF3FF, 4)],
    4: [(0x6852, 0x69D3, 5)],
}


def load_profile():
    return json.loads(PROFILE.read_text())


def _profile_path():
    return str(PROFILE)


def is_renegade_3(snap):
    """The 128K game with bank 0 at $C000 and every site's original bytes (zt.Z80Snapshot or skoolkit Snapshot)."""
    try:
        if hasattr(snap, 'is128') and hasattr(snap, 'banks'):
            if not snap.is128:
                return False
            read = lambda a, n: bytes(snap.banks[5 if a < 0x8000 else 2][(a & 0x3FFF):(a & 0x3FFF) + n])
        else:
            if not getattr(snap, 'machine', '48K').startswith('128'):
                return False
            read = lambda a, n: bytes(snap.memory[a:a + n])
        return all(read(a, len(old) // 2) == bytes.fromhex(old) for a, old, _ in SITES)
    except (KeyError, TypeError, IndexError, AttributeError):
        return False


def spectrum9(idx):
    """Spectrum colour index (1-15, 8 = black) -> the Next's 9-bit RRRGGGBBB."""
    if idx & 7 == 0:
        return 0
    lv = 7 if idx & 8 else 5
    r, g, b = (lv if idx & 2 else 0), (lv if idx & 4 else 0), (lv if idx & 1 else 0)
    return r << 6 | g << 3 | b


def palette_bytes():
    """256 sprite palette entries for NEXTREG $44 (two writes each): offset k -> 16k+1 black, 16k+2 kind k's body."""
    out = bytearray(512)
    for k, (_, colour) in enumerate(KINDS):
        for i, c in ((16 * k + 1, 8), (16 * k + 2, colour)):
            v = spectrum9(c)
            out[2 * i], out[2 * i + 1] = v >> 1, v & 1
    return bytes(out)


def work_page():
    """The work page's first bytes: the pixel tables and the colour ranges (asm 'work page' layout)."""
    p = bytearray(8192)
    for j in range(4):
        hi, lo = 0x80 >> 2 * j, 0x40 >> 2 * j
        for v in range(256):
            p[0x0000 + 256 * j + v] = (0 if v & hi else 0x20) | (0 if v & lo else 0x02)     # TB: body nibble 2
            p[0x0400 + 256 * j + v] = (0x10 if v & hi else 0) | (0x01 if v & lo else 0)    # TG: ink nibble 1
    for z, ranges in RANGES.items():
        at = 0x1200 + 128 * z
        for i, (lo, hi, k) in enumerate(ranges):
            if i >= 15:
                raise ValueError('zone %d: too many colour ranges' % z)
            p[at + 8 * i:at + 8 * i + 5] = bytes([lo & 255, lo >> 8, hi & 255, hi >> 8, k << 4])
        p[at + 8 * len(ranges):at + 8 * len(ranges) + 2] = b'\xFF\xFF'
    p[0x1100 + 11] = 1          # V_CUR: pattern slots start stamped 0, neither this commit's nor the last's
    return bytes(p)


def kind_of(zone, gfx):
    for lo, hi, k in RANGES.get(zone if zone < 5 else 0, []):
        if lo <= gfx <= hi:
            return k
    return 0


class PlainPatch:
    """The control: the original game, only the converter's start."""
    name = 'Renegade III plain'
    uses_printer_buffer = False
    keep_printer_buffer = True          # the game reads data at $5B00-$5BFF (its text routine, $646B)
    hook_page_data = b''
    stub_extra = b''
    setup_call = None
    extra_banks = {}
    sites = []
    tail_addr = TAIL_ADDR

    def apply(self, snap):
        if not snap.is128 or snap.port7ffd & 7:
            raise ValueError('expected the Renegade III 128K snapshot with bank 0 at $C000')


class Patch:
    name = 'Renegade III sprites'
    uses_printer_buffer = False
    keep_printer_buffer = True          # the game reads data at $5B00-$5BFF (its text routine, $646B)
    tail_addr = TAIL_ADDR
    hook_page_data = b''

    def __init__(self, trainers=(), prof=None):
        prof = (prof or load_profile())['hooks']
        self.syms = {k: int(v, 16) for k, v in prof['syms'].items()}
        code = bytes.fromhex(prof['hooks'])
        page = bytearray(8192)
        page[:len(code)] = code
        self.page = bytes(page)
        setup = bytearray.fromhex(prof['setup'])
        pal = self.syms['palette'] - self.syms['setup']
        setup[pal:pal + 512] = palette_bytes()
        self.stub_extra = bytes(setup)
        self.setup_call = self.syms['setup']
        self.altrom = self.altrom0 = (0x2000, self.syms['rom_end'])
        self.slot1 = (2 * ALT_BANK, self.syms['regblock'])
        self.work = work_page()
        self.sites = []
        for a, old, new in SITES:
            out = b''
            for part in new:
                out += zt.w16(self.syms[part]) if part in self.syms else bytes.fromhex(part)
            old = bytes.fromhex(old)
            if len(out) != len(old):
                raise ValueError('site %04X: %d bytes for %d' % (a, len(out), len(old)))
            self.sites.append((a, old, out))
        work = bytearray(self.work)
        for name in trainers:
            if name in ZONE_TRAINERS:
                work[V_START_OFF] = ZONE_TRAINERS[name]
                continue
            for a, old, new in TRAINERS[name]:
                self.sites.append((a, bytes([old]), bytes([new])))
        self.work = bytes(work)
        self.extra_banks = {ALT_BANK: self.page + self.work}

    def apply(self, snap):
        if not snap.is128 or snap.port7ffd & 7:
            raise ValueError('expected the Renegade III 128K snapshot with bank 0 at $C000')
        if snap.pc != 0x6064:
            raise ValueError('expected the start snapshot (PC $6064, inside the interrupt routine)')
        for a, old, new in self.sites:
            bank = 5 if a < 0x8000 else 2 if a < 0xC000 else 0
            data = bytearray(snap.banks[bank])
            at = a & 0x3FFF
            if bytes(data[at:at + len(old)]) != old:
                raise ValueError('site %04X holds %s, expected %s' % (a, data[at:at + len(old)].hex(), old.hex()))
            data[at:at + len(new)] = new
            snap.banks[bank] = bytes(data)
        # the tail jumps to boot_resume, which puts the snapshot's bytes under the tail back and enters $6064
        tb = self.syms['tail_bytes'] - 0x2000
        page = bytearray(self.page)
        page[tb:tb + TAIL_N] = bytes(snap.banks[2][TAIL_ADDR - 0x8000:TAIL_ADDR - 0x8000 + TAIL_N])
        self.page = bytes(page)
        self.extra_banks[ALT_BANK] = self.page + self.work
        snap.pc = self.syms['boot_resume']


def build(start, out, trainers=(), sprites=True):
    """sprites=False: the plain control."""
    if hashlib.md5(Path(start).read_bytes()).hexdigest() != START_MD5:
        raise ValueError('expected the Renegade III start snapshot (MD5 %s)' % START_MD5)
    patch = Patch(trainers) if sprites else PlainPatch()
    zt.convert(str(start), str(out), quiet=True, patch=patch)
    Path(out).write_bytes(zt.automap_off(Path(out).read_bytes()))
    return patch


def boot_check(nex, start, patch):
    """The converter's stub and NEXLOAD (nextboot) to the game's start $6064: registers, the 128K banks against the
    patched start (boot_resume puts the tail area back), the extra bank, the alt ROM images, no sprites shown."""
    from . import nextboot
    s = zt.Z80Snapshot(str(start))
    plain = isinstance(patch, PlainPatch)
    if not plain:
        Patch.apply(Patch(), s)
        s.pc = 0x6064
    bad = []
    banks, _, _ = nextboot.load_nex(str(nex))
    for b, data in patch.extra_banks.items():
        if bytes(banks[b]) != bytes(data):
            bad.append(('extra bank', b))
    for nexload in (False, True):
        st = nextboot.boot(str(nex), 0x6064, nexload=nexload)
        bad += [('loader', nexload) + tuple(x) for x in st['bad']]
        R = st['R']
        want = {0: s.a, 1: s.f, 12: s.sp, 6: s.hl >> 8, 7: s.hl & 255, 8: s.ix >> 8, 9: s.ix & 255, 10: s.iy >> 8,
                11: s.iy & 255, 14: s.i, 27: s.im}
        bad += [('register', nexload, i, v, R[i]) for i, v in want.items() if R[i] != v]
        if bool(R[26]) != bool(s.iff1):
            bad.append(('IFF', nexload))
        for a in range(0x4000, 0x10000):
            if plain and TAIL_ADDR <= a < TAIL_ADDR + 0x40:
                continue
            bank = 5 if a < 0x8000 else 2 if a < 0xC000 else 0
            if st['mem'][a] != s.banks[bank][a & 0x3FFF]:
                bad.append(('RAM', nexload, hex(a)))
                break
        if not plain:
            end = patch.syms['hooks_end']
            for img in (0, 1):
                if bytes(st['alt'][img][0x2000:end]) != patch.page[:end - 0x2000]:
                    bad.append(('alt ROM image %d' % img, nexload))
        if st['nr'].get(0x15, 0) & 1:
            bad.append(('sprites on at entry', nexload))
    return bad


def loading_nex(nex, screen):
    """A built .nex -> the same with the loading picture in the NEX file (header byte 10 = 2): shown while patching."""
    if len(screen) != 6912 or nex[10] != 0:
        raise ValueError('expected a .nex without a screen and a 6,912-byte loading picture')
    head = bytearray(nex[:512])
    head[10] = 2
    return bytes(head) + screen + nex[512:]


def find_screen(z80):
    """The loading picture beside the snapshot, or None; a different file there is refused."""
    path = Path(z80).resolve().parent / LOAD_SCREEN
    if not path.is_file():
        return None
    data = path.read_bytes()
    if hashlib.md5(data).hexdigest() != LOAD_MD5:
        raise ValueError('%s is not the loading picture (MD5 %s)' % (LOAD_SCREEN, LOAD_MD5))
    return data


def trainer_blocks():
    from . import nxc
    out = [nxc.trn1(name, [(2, a - 0x8000, new) for a, _, new in edits]) for name, edits in TRAINERS.items()]
    out += [nxc.trn1(name, [(ALT_BANK, 0x2000 + V_START_OFF, z)]) for name, z in ZONE_TRAINERS.items()]
    return out


def package(start, tap, nex, out, proof=None, notes=None):
    """The .nxc: the player's TOSEC .tap, the recording's start state, the loading picture while patching, the
    trainers off by default. -> (patch bytes, tape summary)."""
    from . import nxc
    if hashlib.md5(Path(tap).read_bytes()).hexdigest() != TAP_MD5:
        raise ValueError('expected the TOSEC Imagine .tap (MD5 %s)' % TAP_MD5)
    names = list(TRAINERS) + list(ZONE_TRAINERS)
    fields = dict(file=Path(tap).name, title='Renegade III - The Final Chapter', zxdb_entry=ZXDB)
    info = dict(version='1.0', fix_label='Colour clash fix', publisher='Imagine Software',
                trainers_played='Each played from the menu on the original: energy, lives and the clock held; Q+T '
                                'completes the zone; Start in Egypt begins a new game in the second zone.',
                cheats_source='New: no POKEs for this game exist; all read from its code (Q+T is its own hidden '
                              'developer key, made always on).')
    if notes:
        info.update(notes)
    summary = {}
    f, _ = nxc.make(str(tap), str(nex), fields, info, start=str(start), trainer_blocks=trainer_blocks(),
                    tape_summary=summary, proof=proof or {'emulator': 'JNext and OverSpec', 'hardware': 'Awaiting a Spectrum Next test'})
    game = Path(tap).read_bytes()
    nxc.check_ula_screen(nxc.blocks(f)[1])
    f = nxc.set_field(f, game, 'build_screen', 'nex')
    Path(out).write_bytes(f)
    return f, summary, names


CMP = 'all registers but T and MEMPTR, R included (renegade_3_verify.CMP)'


def verify(patch, rzx_path, stop=None, collect=0, progress=None, nex=None, speed=0):
    """The differential check of one recording (renegade_3_verify.check) on the built .nex's banks."""
    from . import nxc
    from .renegade_3_verify import check
    return check(patch, rzx_path, nxc.nex_banks(Path(nex).read_bytes()), stop, collect, speed)


def unit_tests(patch, start, nex_banks, states=None):
    """Cases the recordings do not decide. -> Counter; failures end in '!'.
    - every site and trainer byte: a changed original is refused;
    - the hooks entered at each incoming speed (captured states of every event);
    - the clear with all 128 sprites shown: none left;
    - a new game with each start-zone trainer byte: the zone set, nothing else changed;
    - no free pattern slot: the copy drops its new figures cleanly (counted), MMU and speed restored."""
    from .renegade_3_verify import Runner, W_PAGE
    c = Counter()
    for a, old, new in SITES:
        for i in range(len(bytes.fromhex(old))):
            snap = zt.Z80Snapshot(str(start))
            bank = 5 if a < 0x8000 else 2
            data = bytearray(snap.banks[bank])
            data[(a & 0x3FFF) + i] ^= 1
            snap.banks[bank] = bytes(data)
            try:
                Patch().apply(snap)
                c['changed site accepted!'] += 1
            except ValueError:
                c['changed site bytes refused'] += 1
    snap = zt.Z80Snapshot(str(start))
    for name, edits in TRAINERS.items():
        for a, old, new in edits:
            c['trainer byte as expected' if snap.banks[2][a & 0x3FFF] == old else 'trainer byte differs!'] += 1
    if not states:
        c['no captured states (rebuild only)'] += 1
        return c

    class M:                                    # a captured state as the replay's memory object
        def __init__(self, banks, o7ffd):
            self.banks, self.o7ffd = [bytearray(b) for b in banks], o7ffd

    def runner(work, attrs, pattern):
        r = Runner(patch, nex_banks, kind_of)
        r.nx.pages[W_PAGE][:] = work
        r.nx.attrs = [list(x) for x in attrs]
        r.nx.pattern[:] = pattern
        return r
    for pc, cases in states.items():
        for banks, regs, o7ffd, work, attrs, pattern in cases:
            for speed in (1, 2, 3):
                r = runner(work, attrs, pattern)
                r.run(pc, M(banks, o7ffd), list(regs), speed)
                bad = {k: v for k, v in r.c.items() if k.endswith('!')}
                c['speed %d %04X' % (speed, pc) + (' failed!' if bad else ' cases')] += 1
    for banks, regs, o7ffd, work, attrs, pattern in states.get(0xA043, []):
        r = runner(work, [[40, 40, 0, 0xC0, 0x80] for _ in range(128)], pattern)
        r.nx.nr[0x15] = 1
        r.run(0xA043, M(banks, o7ffd), list(regs))
        c['clear with 128 sprites shown' + ('!' if r.nx.layer() or r.c.get('sprites left at a clear!') else '')] += 1
    for banks, regs, o7ffd, work, attrs, pattern in states.get(0x65EB, []):
        for zone in (1, 2, 3):
            r = runner(work, attrs, pattern)
            r.nx.pages[W_PAGE][V_START_OFF] = zone
            r.run(0x65EB, M(banks, o7ffd), list(regs))
            got = r.nx.pages[5][0x0034]                 # $A034: bank 2, page 5
            mem = r.c.get('memory!', 0)
            c['start zone %d' % zone + ('' if got == zone and mem == 1 else ' wrong!')] += 1
    for banks, regs, o7ffd, work, attrs, pattern in states.get(0x87AD, [])[:2]:
        w = bytearray(work)
        cur = w[0x1100 + 11]
        w[0x0800:0x0880] = bytes([cur]) * 128           # every slot shown by the last commit
        for e in range(64):
            w[0x0A00 + 24 * e + 1] = 0                  # no cache entry
        r = runner(bytes(w), attrs, pattern)
        r.run(0x87AD, M(banks, o7ffd), list(regs))
        cut = r.nx.pages[W_PAGE][0x1100 + 64]
        hard = {k for k in r.c if k.endswith('!')} - {'figures dropped!', 'sprite pixels!'}
        c['no free slot: dropped cleanly' if cut and not hard else 'no free slot!'] += 1
    return c


def negative_patches(patch):
    """Broken builds the differential check must reject: {name: function(banks) editing a copy of the .nex banks}."""
    sy = patch.syms

    def code(addr, data):
        def f(b):
            off = addr - 0x2000
            b[ALT_BANK][off:off + len(data)] = data
        return f

    def work(off, data):
        def f(b):
            b[ALT_BANK][0x2000 + off:0x2000 + off + len(data)] = data
        return f
    r_op = bytes([(patch.page[sy['r_copy'] - 0x2000 + 1] + 1) & 0x7F])
    return {
        'no early restore (figures stay in the buffer the copy shows)': code(sy['e_rest'], b'\0\0\0'),
        'body pixels left out (tables blank)': work(0, bytes(1024)),
        'mirror ignored': code(sy['pr2_m'], b'\x18'),
        'cache ignores the mirror': code(sy['lookup.lk_mir'], b'\0\0'),
        'R after the copy one off': code(sy['r_copy'] + 1, r_op),
    }


def negative_controls(patch, rzx_path, nex, stop=1500):
    """-> {control: failures found} over the first `stop` frames."""
    from . import nxc
    from .renegade_3_verify import check
    banks = nxc.nex_banks(Path(nex).read_bytes())
    out = {}
    for name, edit in negative_patches(patch).items():
        b = {k: bytearray(v) for k, v in banks.items()}
        edit(b)
        c, _, _ = check(patch, rzx_path, {k: bytes(v) for k, v in b.items()}, stop)
        out[name] = sum(v for k, v in c.items() if k.endswith('!'))
    return out


def auto(a, z80, name, out, say):
    """Plain control and sprite build, boot checks, every recording through the differential check, unit cases,
    negative controls."""
    from . import nxc, runchecks
    start, folder = Path(z80), Path(out)
    if hashlib.md5(start.read_bytes()).hexdigest() != START_MD5:
        raise ValueError('expected the Renegade III start snapshot (MD5 %s)' % START_MD5)
    plain, sprites = folder / (name + '.nex'), folder / (name + '_sprites.nex')
    control = build(start, plain, sprites=False)
    patch = build(start, sprites)
    errors = []
    for kind, file, p in (('Plain', plain, control), ('Sprites', sprites, patch)):
        bad = boot_check(file, start, p)
        if kind == 'Plain':
            bad = [x for x in bad if x[0] != 'RAM']     # the plain tail stays in the undo store (write-first)
        errors += bad
        say('%-10s: %s %s  boot %s' % (kind, file.name, hashlib.md5(file.read_bytes()).hexdigest(),
                                       'OK' if not bad else repr(bad[:3])))
    totals, states = Counter(), {}
    paths = list(getattr(a, 'rzx', None) or [])
    quick = getattr(a, 'quick', None)
    for path in paths:
        c, ex, st = verify(patch, path, quick, collect=0 if states else 2, nex=sprites)
        for k, v in st.items():
            states.setdefault(k, v)
        totals.update(c)
        wrong = sum(v for k, v in c.items() if k.endswith('!'))
        runchecks.measured(runchecks.RUN, 'sprite pictures ' + Path(path).name, c['pictures'], wrong, coverage=dict(c))
        say('Verify    : %s %d frames, %d pictures, %d figures, %d sprite pixels, %d wrong; %s' % (
            Path(path).name, c['frames'], c['pictures'], c['figures'], c['sprite pixels'], c['wrong pixels'],
            'PASSED' if not wrong else 'FAILED %r' % ex[:4]))
        if wrong:
            errors.append(Path(path).name)
    unit = unit_tests(patch, start, nxc.nex_banks(sprites.read_bytes()), states)
    say('Unit      : %s' % dict(unit))
    errors += [k for k in unit if k.endswith('!')]
    if paths and (not quick or quick >= 1500):
        neg = negative_controls(patch, paths[0], sprites)
        say('Negative  : %s' % neg)
        errors += ['negative control %s passed!' % k for k, v in neg.items() if not v]
    say('Result    : ' + ('FAILED %r' % errors[:5] if errors else ('PASSED' if paths else 'rebuilt, no recording')))
    return not errors


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('start', type=Path)
    ap.add_argument('-o', '--output', type=Path, required=True)
    ap.add_argument('--trainer', action='append', default=[])
    ap.add_argument('--plain', action='store_true')
    a = ap.parse_args()
    p = build(a.start, a.output, a.trainer, not a.plain)
    print(a.output, hashlib.md5(a.output.read_bytes()).hexdigest())
    print('boot', boot_check(a.output, a.start, p) or 'OK')


if __name__ == '__main__':
    main()
