"""Renegade III - The Final Chapter (Imagine, 1989, 128K) - engine 'renegade_3': every figure as hardware sprites.

The game draws its figures masked into a screen-layout back buffer (bank 0, $C000-$D3FF), saving the background
under each on an undo stack, copies the buffer to the screen once an update ($9C11) and restores the backgrounds at
the top of the next update ($9887). The hooks (asm/renegade_3_hooks.asm) build sprites from the draw list at the
copy and run the game's own restore before the copy instead of after it, so the ULA only gets scenery.
Facts, design and results: games/renegade_3.md.
"""
import argparse
import hashlib
from collections import Counter
from pathlib import Path

from . import enginekit, z80tonex as zt
from .detectors import renegade_3_SITES as SITES

RECORD = 'renegade_3'
PROFILE = Path(__file__).resolve().parents[1] / 'docs/profiles/renegade_3.json'
ENHANCED_PROFILE = PROFILE.with_name('renegade_3_enhanced.json')      # 1.1: the Enhanced colour set's hooks
FIGURES = str(PROFILE.with_name('renegade_3_figures.json'))   # 1.2: the default figures' pens and palette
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
# Start in Egypt (1.1): the zone loader ($60BF) streams each zone's graphics from banks 1, 3, 4, 6 in zone order, and
# only zone 0's path resets the stream pointer ($6127, bank index $6133). A new game that starts in zone 1 read zone 0's
# data as zone 1's (an empty play area; 1.0's cheat did that). So the cheat also points the zone 1 path at a helper in
# the alt ROM image's free space that sets the pointer to zone 1's place in the stream (bank 1 + $2F50) first.
EGYPT_HELPER = 0x2A00                               # alt ROM image (hook page) address, beyond hooks_end
EGYPT_CODE = bytes.fromhex('AF' '323361' '2150EF' '222761' '1100AA' 'C9')   # XOR A, LD ($6133),A, LD HL,$EF50,
#                                                     LD ($6127),HL, LD DE,$AA00 (the instruction it replaces), RET
EGYPT_SITE = (0x60EC, '1100AA', 'CD002A')            # the zone 1 path's LD DE,$AA00 -> CALL EGYPT_HELPER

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


def load_profile(enhanced=False):
    return enginekit.load_profile('renegade_3_enhanced' if enhanced else 'renegade_3')


def _profile_path():
    return str(PROFILE)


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

    def __init__(self, trainers=(), prof=None, paint=None, figures=True):
        self.paint = {k: v for k, v in (paint or {}).items() if k != 'palette'}     # a colour map: Enhanced colours
        self.figures = figures and not self.paint       # 1.2: the default figures (no map; False: the 1.0 build)
        prof = (prof or load_profile(bool(self.paint or self.figures)))['hooks']
        self.syms = {k: int(v, 16) for k, v in prof['syms'].items()}
        code = bytes.fromhex(prof['hooks'])
        page = bytearray(8192)
        page[:len(code)] = code
        self.page = bytes(page)
        self.wcode = bytes.fromhex(prof.get('wcode', ''))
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
                if self.syms['hooks_end'] > EGYPT_HELPER or any(self.page[EGYPT_HELPER - 0x2000:EGYPT_HELPER - 0x2000 + 16]):
                    raise ValueError('the Start in Egypt helper would land on hook code')
                page = bytearray(self.page)
                page[EGYPT_HELPER - 0x2000:EGYPT_HELPER - 0x2000 + len(EGYPT_CODE)] = EGYPT_CODE
                self.page = bytes(page)
                self.sites.append((EGYPT_SITE[0], bytes.fromhex(EGYPT_SITE[1]), bytes.fromhex(EGYPT_SITE[2])))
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
        if self.paint or self.figures:
            self.enhance({b: bytes(snap.banks[b]) for b in range(8)})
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

    def enhance(self, game_banks):
        """The Enhanced set (a map) or the 1.2 figures (none) from the game's banks: palettes, the work page's masks,
        ranges, pen map and code, the pen pages (nexclash/renegade_3_paint.py)."""
        from . import renegade_3_paint as rp
        game = rp.Game(game_banks)
        self.enhanced = rp.Enhanced(game, self.paint) if self.paint else rp.Figures(game, rp.figure_map(FIGURES))
        setup = bytearray(self.stub_extra)
        pal = self.syms['palette'] - self.syms['setup']
        setup[pal:pal + 512] = self.enhanced.colours.palette_bytes()
        self.stub_extra = bytes(setup)
        self.work = self.enhanced.work(self.work, self.wcode, self.page[:self.syms['tail_bytes'] - 0x2000])
        self.extra_banks = {ALT_BANK: self.page + self.work, **self.enhanced.banks()}


def build(start, out, trainers=(), sprites=True, paint=None):
    """sprites=False: the plain control; paint: a colour map, the Enhanced colour set (empty: the 1.2 figures)."""
    if hashlib.md5(Path(start).read_bytes()).hexdigest() != START_MD5:
        raise ValueError('expected the Renegade III start snapshot (MD5 %s)' % START_MD5)
    patch = Patch(trainers, paint=paint) if sprites else PlainPatch()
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
    helper = [(ALT_BANK, EGYPT_HELPER - 0x2000 + i, v) for i, v in enumerate(EGYPT_CODE)]
    site = [(5, EGYPT_SITE[0] - 0x4000 + i, v) for i, v in enumerate(bytes.fromhex(EGYPT_SITE[2]))]
    out += [nxc.trn1(name, [(ALT_BANK, 0x2000 + V_START_OFF, z)] + helper + site) for name, z in ZONE_TRAINERS.items()]
    return out


def package(start, tap, nex, out, proof=None, notes=None, colours=None):
    """The .nxc: the player's TOSEC .tap, the recording's start state, the loading picture while patching, the
    trainers off by default; colours: {name: .nex} colour sets ({'Enhanced': the Enhanced loading build}).
    -> (patch bytes, tape summary, trainer names)."""
    from . import nxc
    if hashlib.md5(Path(tap).read_bytes()).hexdigest() != TAP_MD5:
        raise ValueError('expected the TOSEC Imagine .tap (MD5 %s)' % TAP_MD5)
    names = list(TRAINERS) + list(ZONE_TRAINERS)
    fields = dict(file=Path(tap).name, title='Renegade III - The Final Chapter', zxdb_entry=ZXDB)
    info = dict(version='1.2', fix_label='Colour clash fix', publisher='Imagine Software',
                trainers_played='Each played from the menu on the original: energy, lives and the clock held; Q+T '
                                'completes the zone; Start in Egypt begins a new game in the second zone.',
                cheats_source='New: no POKEs for this game exist; all read from its code (Q+T is its own hidden '
                              'developer key, made always on).')
    if notes:
        info.update(notes)
    summary = {}
    from . import nxcout
    f, _ = nxcout.nxc_make(str(tap), str(nex), fields, info, start=str(start), trainer_blocks=trainer_blocks(),
                    tape_summary=summary, colours={k: str(v) for k, v in (colours or {}).items()} or None,
                    proof=proof or {'emulator': 'JNext and OverSpec', 'hardware': 'Awaiting a Spectrum Next test'})
    game = Path(tap).read_bytes()
    nxc.check_ula_screen(nxc.blocks(f)[1])
    f = nxc.set_field(f, game, 'build_screen', 'nex')
    Path(out).write_bytes(f)
    return f, summary, names


# ---- Enhanced colours and recolour (docs/COLOURS.md RECOLOUR; nexclash/renegade_3_paint.py) ----
# The default build reads no colour map: its colours are the 1.2 figures (renegade_3_figures.json, read back from the
# published 1.2 build; the 1.0 colours were KINDS). The Enhanced set's map is renegade_3_enhanced_colours.json (the
# owner's approved painting, 2026-11-30). An empty map is the default build: recolour turns the two into each other,
# rewriting only the stub's palettes (bank 10), the hook and work pages (bank 12) and the pen pages (banks 13 up).
COLOURS = str(PROFILE.with_name('renegade_3_colours.json'))
ENHANCED_COLOURS = str(PROFILE.with_name('renegade_3_enhanced_colours.json'))
# The selftest guard takes the default output; enhanced_unit_tests checks recolour default <-> Enhanced byte for byte.
RECOLOUR = {'game': RECORD, 'output': 'sprites', 'colours': 'docs/profiles/renegade_3_colours.json',
            'clear': False,
            'note': 'Renegade III colour map. Keys: shared:ADDR (the player, the time capsule) or zoneZ:ADDR, ADDR the '
                    '(mask, graphic) pair\'s mask byte, bit 0 the leftmost pixel; values index the sheet palette '
                    '(nexclash/renegade_3_paint.py SHEET_MASTER). Empty: the 1.2 figures (the default).',
            'default_hint': '(the Enhanced set\'s map is docs/profiles/renegade_3_enhanced_colours.json: copy the '
                            '_colours.json there, then rebuild, verify and stamp)'}
COLOUR_BANK0 = 13                                   # the first pen bank (renegade_3_paint.PAGE0 // 2)


def load_colours(path=None):
    """The map of the default build: none (its colours are the 1.2 figures); kept for the recolour contract."""
    from . import coloursheet, recolour
    p = recolour.build_colours_path(path or COLOURS)
    return coloursheet.load(p) if Path(p).is_file() else {}


def enhanced_colours(path=None):
    """The Enhanced set's map, through build_colours_path (the selftest guard's empty map builds the default)."""
    from . import coloursheet, recolour
    return coloursheet.load(path or recolour.build_colours_path(ENHANCED_COLOURS))


class _Peek:
    def __init__(self, banks):
        self.banks = banks


def nex_peek(nex):
    from . import recolour as rc
    return _Peek(rc.banks(nex))


def colour_identity(peek):
    """docs/COLOURS.md "Identity" from a build's or a snapshot's banks (peek.banks)."""
    from . import renegade_3_paint as rp
    return rp.identity(rp.Game(peek.banks))


def default_map_for_nex(nex):
    """The map a build holds: the Enhanced map for an Enhanced build (pen banks, body masks in the work page), else
    empty (the 1.2 figures: masks $FF; or a 1.0 build: no pen banks)."""
    from . import coloursheet, recolour as rc
    bk = rc.banks(nex)
    return coloursheet.load(ENHANCED_COLOURS) if COLOUR_BANK0 in bk and bk[ALT_BANK][0x2000:0x2400] != b'\xFF' * 0x400 \
        else {}


def _rebank(nex, new):
    """.nex bytes with banks replaced, added or removed (None) -> .nex bytes as z80tonex.write_nex lays them out."""
    from . import recolour as rc
    from .nextboot import nex_screen_size
    have = rc.banks(nex)
    for b, v in new.items():
        if v is None:
            have.pop(b, None)
        else:
            have[b] = bytes(v)
    head = bytearray(nex[:512])
    for b in range(112):
        head[18 + b] = 1 if b in have else 0
    head[9] = len(have)
    return bytes(head) + bytes(nex[512:512 + nex_screen_size(nex[10])]) + b''.join(
        have[b] for b in zt.BANK_FILE_ORDER if b in have)


def recolour(nex, cmap):
    """The build with colour map cmap: empty -> the default (1.2 figures), else the Enhanced colours. Refuses a .nex that is
    not a Renegade III build of the start snapshot (hook sites, hook code of either set, the figures' graphics).
    The game's banks are never changed; the trainer byte and the tail's saved bytes are kept."""
    from . import recolour as rc, renegade_3_paint as rp
    cmap = {k: v for k, v in (cmap or {}).items() if k != 'palette'}
    bk = rc.banks(nex)
    if any(b not in bk for b in (0, 1, 2, 3, 4, 5, 6, 7, 10, ALT_BANK)):
        raise ValueError('not a Renegade III build (banks %s)' % sorted(bk))
    p10 = Patch(figures=False)
    for a, old, new in p10.sites:
        b = 5 if a < 0x8000 else 2
        if bk[b][a & 0x3FFF:(a & 0x3FFF) + len(new)] != new:
            raise ValueError('not a Renegade III build: site %04X' % a)
    pe = load_profile(True)['hooks']
    page_e = bytearray(8192)
    page_e[:len(bytes.fromhex(pe['hooks']))] = bytes.fromhex(pe['hooks'])
    tb = p10.syms['tail_bytes'] - 0x2000
    if int(pe['syms']['tail_bytes'], 16) - 0x2000 != tb:
        raise ValueError('the two hook sets keep the tail bytes apart')
    hp = bk[ALT_BANK][:8192]
    end = p10.syms['hooks_end'] - 0x2000
    cut = lambda d: bytes(d[:tb]) + bytes(TAIL_N) + bytes(d[tb + TAIL_N:end])
    if cut(hp) not in (cut(p10.page), cut(page_e)):
        raise ValueError('not a Renegade III build: hook code of neither colour set')
    game = rp.Game(bk)
    if game.inputs_md5() != rp.INPUTS_MD5:
        raise ValueError('not the Renegade III figures (graphics %s)' % game.inputs_md5())
    work = bytearray(p10.work)
    work[V_START_OFF] = bk[ALT_BANK][8192 + V_START_OFF]
    pal = 0x1000 + p10.syms['palette'] - p10.syms['setup']
    b10 = bytearray(bk[10])
    new = {b: None for b in bk if COLOUR_BANK0 <= b < zt.ROM128_0_BANK}        # the pen banks (46, 47: the ROMs)
    enh = rp.Enhanced(game, cmap) if cmap else rp.Figures(game, rp.figure_map(FIGURES))
    page = bytearray(page_e)
    work = enh.work(work, bytes.fromhex(pe['wcode']), bytes(page_e[:tb]))
    b10[pal:pal + 512] = enh.colours.palette_bytes()
    new.update(enh.banks())
    page[tb:tb + TAIL_N] = hp[tb:tb + TAIL_N]
    page[end:0x1E00] = hp[end:0x1E00]                  # beyond the hooks: a trainer's helper (Start in Egypt), kept
    new[10], new[ALT_BANK] = bytes(b10), bytes(page) + bytes(work)
    out = _rebank(nex, new)
    nb = rc.banks(out)
    return out, {'banks changed': sorted(b for b in set(nb) | set(bk) if nb.get(b) != bk.get(b)),
                 'colour set': 'Enhanced' if cmap else '1.2 figures (no paint)',
                 'palette banks': len(enh.colours.banks) if cmap else 16}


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
    for label, want in egypt_loads(start).items():
        c[label + ('' if want else '!')] += 1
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
        if not isinstance(pc, int):
            continue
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
    # a frame interrupt inside the converter: the interrupt routine's 7FFD writes put the ROM back in slot 1 after any
    # instruction that runs with interrupts on; the pen copy (Enhanced and the 1.2 figures) must still show the model's
    # colours (control: the pen copy's DI removed, so the paging lands between the mapping and the reads)
    if getattr(patch, 'enhanced', None):
        sy = patch.syms
        lo, hi = sy['wcode'], sy['wcode_end']
        jz = sy['pe_val'] + 2 - sy['wcode']                 # JR Z,pe_ok after the check
        for label, edit in (('', None), (' (control: the check byte ignored)', jz)):
            for banks, regs, o7ffd, work, attrs, pattern in states.get(0x87AD, [])[:2]:
                r = Runner(patch, nex_banks, kind_of)
                w = bytearray(work)
                if edit is not None:
                    if w[0x1600 + edit] != 0x28:
                        raise ValueError('the check\'s JR Z is not where expected')
                    w[0x1600 + edit] = 0x18
                r.nx.pages[W_PAGE][:] = w
                r.nx.attrs = [list(x) for x in attrs]
                r.nx.pattern[:] = pattern
                for e in range(64):
                    r.nx.pages[W_PAGE][0x0A00 + 24 * e + 1] = 0     # every figure converted again
                r.nx.inject = (lo, hi, 13, sy['pe_retry'])
                r.run(0x87AD, M(banks, o7ffd), list(regs))
                n, again = r.nx.c['interrupt paging injected'], r.nx.c['pen copy made again']
                bad = sorted(k for k in r.c if k.endswith('!'))
                ok = (not bad and again) if edit is None else ('sprite pixels!' in bad)
                c['interrupt paging every 13th converter instruction%s: %s' % (
                    label, 'held' if edit is None else 'caught') + ('' if ok and n else ' FAILED %s!' % bad)] += 1
                c['  injected %d, pen copies made again %d%s' % (n, again, label)] += 1
    # the zone rows of the G_ZONE values the recordings never show (4 as 3, 5 and up as 0): a zone's first copy
    # run again with the value; the cache is emptied (the zone changes), the sprites must equal the model's
    for z, values in ((3, (4,)), (0, (5, 9, 255))):
        for banks, regs, o7ffd, work, attrs, pattern in states.get(('zone', z), [])[:1]:
            for v in values:
                b2 = bytearray(banks[2])
                b2[0x2034] = v
                bb = list(banks)
                bb[2] = bytes(b2)
                r = runner(work, attrs, pattern)
                r.run(0x87AD, M(bb, o7ffd), list(regs))
                bad = {k for k in r.c if k.endswith('!')}
                c['G_ZONE %d drawn as zone %d%s' % (v, z, ' failed %s!' % sorted(bad) if bad else '')] += 1
    return c


def egypt_loads(start):
    """Start in Egypt: the game's zone loader ($60BF) run from the start state with G_ZONE 1 (nothing loaded yet, as at a
    new game with the cheat), with the cheat's helper and site, and with 1.0's cheat bytes alone. -> {label: as wanted}:
    with the helper zone 1's graphics arrive at $AA00 and $D800; 1.0's cheat brought other bytes (zone 0's)."""
    from skoolkit.pagingtracer import Memory
    from skoolkit.simulator import Simulator
    from skoolkit.simutils import PC, SP
    from . import renegade_3_paint as rp
    from .renegade_3_verify import OrigPorts
    snap = zt.Z80Snapshot(str(start))
    zone1 = rp.Game({b: bytes(snap.banks[b]) for b in range(8)}).views[1]
    n1, n2 = rp.BLOCKS[1]
    out = {}
    for label, helper in (('Start in Egypt loads zone 1 (the helper)', True),
                          ('1.0\'s Start in Egypt bytes load other graphics (shown)', False)):
        mem = Memory([bytearray(snap.banks[b]) for b in range(8)], 0x10)
        mem.roms = tuple(bytearray(r) for r in mem.roms)
        mem.out7ffd(0x10)                               # slot 0 from the copied ROMs
        if helper:
            mem.roms[1][EGYPT_HELPER:EGYPT_HELPER + len(EGYPT_CODE)] = EGYPT_CODE
            a, old, new = EGYPT_SITE
            if bytes(mem[a + i] for i in range(3)) != bytes.fromhex(old):
                raise ValueError('the zone 1 path differs at %04X' % a)
            for i, v in enumerate(bytes.fromhex(new)):
                mem[a + i] = v
        mem[0xA034], mem[0xA042] = 1, 0xFF
        sim = Simulator(mem, {'SP': 0x5FF0, 'PC': 0x60BF})
        sim.set_tracer(OrigPorts(mem))
        mem[0x5FF0], mem[0x5FF1] = 0xFE, 0xFF
        n = 0
        while sim.registers[PC] != 0xFFFE:
            sim.opcodes[mem[sim.registers[PC]]]()
            n += 1
            if n > 2_000_000:
                raise RuntimeError('the zone loader did not return')
        got = bytes(mem[0xAA00 + i] for i in range(n1)) + bytes(mem[0xD800 + i] for i in range(n2))
        same = got == zone1[0xAA00:0xAA00 + n1] + zone1[0xD800:0xD800 + n2] and sim.registers[SP] == 0x5FF2
        out[label] = same if helper else not same
    return out


def enhanced_unit_tests(start, sprites_nex, enhanced_nex):
    """Enhanced cases the recordings do not decide. -> lines; ValueError on a failure.
    - the colour map refused: an unknown key, other graphics bytes, transparent paint, paint on ink or on a hole, an
      index off the sheet palette, 16 colours in one figure;
    - every body pixel's pen gives its colour in its bank, ink and holes pen 0 (the pen pages decoded);
    - recolour turns the default (1.2 figures) and Enhanced into each other byte for byte and refuses a damaged site,
      hook code or graphics;
    - the identity is the approved sheet's."""
    from . import renegade_3_paint as rp
    snap = zt.Z80Snapshot(str(start))
    game = rp.Game({b: bytes(snap.banks[b]) for b in range(8)})
    cmap = enhanced_colours(ENHANCED_COLOURS)
    done = []
    k0 = sorted(cmap)[0]
    s0 = next(s for s in game.shapes() if rp.key(s['zk'], s['a']) == k0) if any(
        rp.key(s['zk'], s['a']) == k0 for s in game.shapes()) else game.shapes()[0]
    pix = game.pixels(s0)
    ink = next((a, b) for a, b, code in pix if code == 1)
    hole = next((a, b) for a, b, code in pix if code == 0)
    body = [(a, b) for a, b, code in pix if code == 2]

    def entry(a):
        m, g = game.pair(s0['zk'], a)
        return [m << 8 | g, 'mask/gfx', [0] * 8]
    cases = {}
    cases['an unknown key'] = {'zone2:1234': [0, 'mask/gfx', [3] + [0] * 7]}
    e = entry(body[0][0])
    e[0] ^= 1
    e[2][body[0][1]] = 3
    cases['other graphics bytes'] = {rp.key(s0['zk'], body[0][0]): e}
    e = entry(body[0][0]) + [0x80 >> body[0][1]]
    cases['transparent paint'] = {rp.key(s0['zk'], body[0][0]): e}
    e = entry(ink[0])
    e[2][ink[1]] = 3
    cases['paint on ink'] = {rp.key(s0['zk'], ink[0]): e}
    e = entry(hole[0])
    e[2][hole[1]] = 3
    cases['paint on a hole'] = {rp.key(s0['zk'], hole[0]): e}
    e = entry(body[0][0])
    e[2][body[0][1]] = len(rp.SHEET_MASTER)
    cases['an index off the sheet palette'] = {rp.key(s0['zk'], body[0][0]): e}
    many = {}
    for n, (a, b) in enumerate(body[:15]):
        many.setdefault(rp.key(s0['zk'], a), entry(a))[2][b] = 2 + n       # 15 colours + black
    cases['16 colours in one figure'] = many
    for why, m in cases.items():
        try:
            rp.Colours(game, m)
        except ValueError:
            done.append('refused: ' + why)
            continue
        raise ValueError('the map was accepted with %s' % why)
    # the pens, decoded from the pages the build holds
    enh = rp.Enhanced(game, cmap)
    col = enh.colours
    banks_e = {b: v for b, v in zt_banks(enhanced_nex).items()}
    page = lambda p: banks_e[p >> 1][(p & 1) * 8192:(p & 1) * 8192 + 8192]
    pal = col.palette_bytes()
    n = 0
    for i, s in enumerate(col.shapes):
        bank = col.bank_of[i]
        for a, b, code in game.pixels(s):
            q = enh.page_of[(s['zk'], a >> 12)]
            at = ((a << 1) & 0x1FFF) + (b >> 1)
            pen = page(q)[at] >> (0 if b & 1 else 4) & 15
            if code != 2:
                if pen:
                    raise ValueError('%s %04X bit %d: pen %d on ink or a hole' % (s['zk'], a, b, pen))
                continue
            want = col.colour[(rp.key(s['zk'], a), b)]
            i2 = 16 * bank + pen
            if not pen or pal[2 * i2] != want:
                raise ValueError('%s %04X bit %d: pen %d shows %s, painted %s' % (s['zk'], a, b, pen, pal[2 * i2], want))
            n += 1
    done.append('%d body pixels of %d figures: each pen shows its painted colour in its bank (%d banks)' % (
        n, len(col.shapes), len(col.banks)))
    # recolour both ways, and its refusals
    one, enhb = Path(sprites_nex).read_bytes(), Path(enhanced_nex).read_bytes()
    if recolour(one, cmap)[0] != enhb or recolour(enhb, {})[0] != one or recolour(enhb, cmap)[0] != enhb:
        raise ValueError('recolour does not turn the default and Enhanced into each other')
    done.append('recolour: default (1.2 figures) <-> Enhanced byte for byte')
    from . import recolour as rc
    for why, b, off in (('a damaged site', 2, 0x87AD - 0x8000 + 1), ('damaged hook code', ALT_BANK, 0x0300),
                        ('another graphics byte', 5, 0x7000 - 0x4000)):
        d = bytearray(rc.banks(enhb)[b])
        d[off] ^= 0x40
        bad, _ = rc.splice(enhb, {b: bytes(d)})
        try:
            recolour(bad, cmap)
        except ValueError:
            done.append('recolour refused: ' + why)
            continue
        raise ValueError('recolour accepted ' + why)
    ident = colour_identity(nex_peek(enhb))
    if ident['geometry'] != '943afe5d92d1b59d5fd2801c98616657' or ident['inputs'] != {'start_snapshot': START_MD5}:
        raise ValueError('identity %r' % ident)
    done.append('identity: the approved sheet\'s (start snapshot, the four zones\' figure tables)')
    return done


def zt_banks(nex):
    from . import recolour as rc
    return rc.banks(Path(nex).read_bytes())


def negative_patches(patch):
    """Broken builds the differential check must reject: {name: (function(banks) editing a copy of the .nex banks,
    function(patch) editing a copy of the patch or None)}. 1.0: five; Enhanced: four of its colour route; the 1.2
    figures: those four and four of the hooks (the 1.0 converter's mirror is not theirs)."""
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
    hooks = {
        'no early restore (figures stay in the buffer the copy shows)': (code(sy['e_rest'], b'\0\0\0'), None),
        'body pixels left out (tables blank)': (work(0, bytes(1024)), None),
        'mirror ignored': (code(sy['pr2_m'], b'\x18'), None),
        'cache ignores the mirror': (code(sy['lookup.lk_mir'], b'\0\0'), None),
        'R after the copy one off': (code(sy['r_copy'] + 1, r_op), None),
    }
    if getattr(patch, 'enhanced', None):
        from . import renegade_3_paint as rp
        enh = patch.enhanced
        wc = patch.wcode
        m = sy['pr2e_m'] - sy['wcode']
        swaps = [i for i in range(m, len(wc) - 1) if wc[i:i + 2] == b'\xED\x23']
        nop = lambda b: [work(rp.WCODE_OFF + i, b'\0\0')(b) for i in swaps]

        def pal10(p):
            setup = bytearray(p.stub_extra)
            at = p.syms['palette'] - p.syms['setup']
            setup[at:at + 512] = palette_bytes()
            p.stub_extra = bytes(setup)
        tb10 = work_page()[:1024]
        blank = bytearray(enh.pmap(patch.page[:sy['tail_bytes'] - 0x2000]))
        for i in range(0, 256, 4):
            blank[i] = enh.zero_page
        out = {
            'blank pen pages (every 4K on the zero page)': (work(rp.PMAP_OFF, bytes(blank)), None),
            'mirrored pens not swapped': (nop, None),
            '1.0 body tables (nibble 2, not masks)': (work(0, tb10), None),
            '1.0 palettes': (lambda b: None, pal10),
        }
        if isinstance(enh, rp.Figures):
            out.update({k: v for k, v in hooks.items() if k != 'mirror ignored'})
        return out
    return hooks


def negative_control(patch, rzx_path, nex, name, stop=1500):
    """-> failures the check found in the build broken by control `name` over the first `stop` frames."""
    import copy
    from . import nxc
    from .renegade_3_verify import check
    banks = nxc.nex_banks(Path(nex).read_bytes())
    edit, pedit = negative_patches(patch)[name]
    b = {k: bytearray(v) for k, v in banks.items()}
    edit(b)
    p = patch
    if pedit:
        p = copy.copy(patch)
        pedit(p)
    c, _, _ = check(p, rzx_path, {k: bytes(v) for k, v in b.items()}, stop)
    return sum(v for k, v in c.items() if k.endswith('!'))


def negative_controls(patch, rzx_path, nex, stop=1500):
    """-> {control: failures found} over the first `stop` frames."""
    return {name: negative_control(patch, rzx_path, nex, name, stop) for name in negative_patches(patch)}


def _job_patch(start, mode):
    """The applied patch of a colour set (its tail bytes and Enhanced data), as build() makes it."""
    p = Patch(paint=enhanced_colours() if mode == 'Enhanced' else None)
    p.apply(zt.Z80Snapshot(str(start)))
    return p


def _verify_job(job):
    """One check in a worker: (label, mode, start, nex, rzx, stop, collect, control) -> (label, counts, examples,
    states)."""
    label, mode, start, nex, rzx_path, stop, collect, control = job
    patch = _job_patch(start, mode)
    if control:
        return label, {'failures': negative_control(patch, rzx_path, nex, control, stop)}, [], {}
    c, ex, st = verify(patch, rzx_path, stop, collect=collect, nex=nex)
    return label, dict(c), ex, st


def auto(a, z80, name, out, say):
    """Plain control, the default sprite build (the 1.2 figures) and the Enhanced set (+ the loading picture builds when the picture is
    beside the snapshot), boot checks, recolour both ways, every recording through the differential check with both
    colour sets, unit cases, negative controls of both sets (NEXCLASH_WORKERS processes)."""
    import os
    from concurrent.futures import ProcessPoolExecutor
    from . import nxc, runchecks
    start, folder = Path(z80), Path(out)
    if hashlib.md5(start.read_bytes()).hexdigest() != START_MD5:
        raise ValueError('expected the Renegade III start snapshot (MD5 %s)' % START_MD5)
    plain, sprites, enhanced = (folder / (name + s + '.nex') for s in ('', '_sprites', '_enhanced'))
    control = build(start, plain, sprites=False)
    patch = build(start, sprites)
    cmap = enhanced_colours()
    enh = build(start, enhanced, paint=cmap)
    errors = []
    for kind, file, p in (('Plain', plain, control), ('Sprites', sprites, patch), ('Enhanced', enhanced, enh)):
        bad = boot_check(file, start, p)
        if kind == 'Plain':
            bad = [x for x in bad if x[0] != 'RAM']     # the plain tail stays in the undo store (write-first)
        errors += bad
        say('%-10s: %s %s  boot %s' % (kind, file.name, hashlib.md5(file.read_bytes()).hexdigest(),
                                       'OK' if not bad else repr(bad[:3])))
    say('Enhanced  : %d painted graphics pairs%s' % (len(cmap), '; = recolour of the default build' if cmap else
                                                     ' (an empty map: the default build)'))
    if recolour(sprites.read_bytes(), cmap)[0] != enhanced.read_bytes():
        errors.append('recolour of the default build differs from the Enhanced build')
    screen = find_screen(start)
    if screen:
        for f in (sprites, enhanced):
            f.with_name(f.stem + '_loading.nex').write_bytes(loading_nex(f.read_bytes(), screen))
        say('Loading   : %s_loading.nex, %s_loading.nex (the loading picture while patching)' % (sprites.stem, enhanced.stem))
    paths = list(getattr(a, 'rzx', None) or [])
    quick = getattr(a, 'quick', None)
    modes = (('1.2', sprites), ('Enhanced', enhanced)) if cmap else (('1.2', sprites),)
    jobs = [('%s %s' % (mode, Path(path).name), mode, str(start), str(nex), str(path), quick, 2 if k == 0 else 0, None)
            for k, path in enumerate(paths) for mode, nex in modes]
    if paths and (not quick or quick >= 1500):
        jobs += [('control %s: %s' % (mode, n), mode, str(start), str(nex), str(paths[0]), 1500, 0, n)
                 for mode, nex in modes for n in negative_patches(enh if mode == 'Enhanced' else patch)]
    workers = int(os.environ.get('NEXCLASH_WORKERS', 0)) or min(len(jobs) or 1, os.cpu_count() or 1, 8)
    if workers > 1 and len(jobs) > 1:
        with ProcessPoolExecutor(max_workers=min(workers, len(jobs))) as ex:
            results = list(ex.map(_verify_job, jobs))
    else:
        results = [_verify_job(j) for j in jobs]
    states = {}
    for (label, c, ex, st), job in zip(results, jobs):
        if job[7]:
            say('Negative  : %s: %d failures in 1,500 frames' % (label, c['failures']))
            if not c['failures']:
                errors.append('negative control %s passed!' % label)
            continue
        states.setdefault(job[1], {}).update(st)
        wrong = sum(v for k, v in c.items() if k.endswith('!'))
        runchecks.measured(runchecks.RUN, 'sprite pictures ' + label, c['pictures'], wrong, coverage=dict(c))
        say('Verify    : %s %d frames, %d pictures, %d figures, %d sprite pixels, %d wrong; %s' % (
            label, c['frames'], c['pictures'], c['figures'], c['sprite pixels'], c['wrong pixels'],
            'PASSED' if not wrong else 'FAILED %r' % ex[:4]))
        if wrong:
            errors.append(label)
    for mode, nex, p in (('1.2', sprites, patch), ('Enhanced', enhanced, enh)):
        if mode == 'Enhanced' and not cmap:
            continue
        unit = unit_tests(p, start, nxc.nex_banks(nex.read_bytes()), states.get(mode))
        say('Unit      : %s %s' % (mode, dict(unit)))
        errors += [k for k in unit if k.endswith('!')]
    if cmap:
        try:
            for line in enhanced_unit_tests(start, sprites, enhanced):
                say('Unit      : Enhanced %s' % line)
        except ValueError as e:
            errors.append('Enhanced unit: %s!' % e)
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
