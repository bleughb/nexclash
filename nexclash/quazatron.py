"""Quazatron (Hewson, 1986, 48K) engine 'quazatron': colour v1.0, built around a scrolling Layer 2 canvas.
Facts and design: games/quazatron.md; hooks: asm/quazatron_hooks.asm. Published as nxc 1.5 (2026-11-30: the default
engine for this snapshot, no longer opt-in; its differential proof is the pilot's matrix, not this module's verify).

Session 1 (2026-11-06) builds the scenery path: the game's background has a colour twin on a 320 x 256 Layer 2
canvas that wraps; scroll moves become an origin change; colour = the role of the drawing list that last cleared a
pixel (tag strip mirror of the game's column strip); inks follow the game's attributes at the commit (C05A).
Session 2 (2026-11-06): the pace limiter (a debt of hook time repaid from the game's delay at DD80, t_dly; a pace
window on each scroll move with fast scroll off), an image-keyed sprite pattern cache, a faster ink pass and paste;
the verifier checks sprites = model at every E656, the lock at every frame, the every-site clock matrix. The menu's
'Smooth scrolling' toggle is the fast+smooth build; 'Colour' is the main line.
Session 3 (2026-11-06): pace windows on the game's own E656 and scroll-step C05A (28 MHz, the original's time from
JNext-measured ratios, the debt repaid, the rest waited); the scroll moves run in the hook page; a monochrome gate
(V_MONO): the .nxc base is the monochrome build, Colour its Enhanced colours set; ROLETAB in sprite store page S0.
"""
import collections
import json
import os

ROM_ORG = 0x386E
ALT_PAGE = 24               # bank 12: the alt ROM image's page (z80tonex.altrom_fill)
HPAGE = 26                  # bank 13: hook code and state, mapped at slot 2 inside hooks
L2BANK = 18                 # Layer 2 canvas: banks 18-22 (cleared by setup, not in the .nex)
TAIL_ADDR = None            # z80tonex picks (checked below 0xC000)
SETUP = 0xD000
CMP = list(range(0, 24)) + [26, 27]     # all but T, MEMPTR (R compared: hooklib.CMP_R style)

# sites: address -> (original bytes, instruction to write: opcode, hook symbol)
SITES = {
    0xBE2E: ('cd7db0', 0xCD, 't_list'),
    0xBE82: ('cd44c0', 0xCD, 't_clr'),
    0xBFEC: ('cda5c1', 0xCD, 't_paste'),
    0xBFFB: ('cda5c1', 0xCD, 't_paste'),
    0xE10E: ('21ff94', 0xC3, 't_sd'),
    0xE11D: ('210084', 0xC3, 't_su'),
    0xE12C: ('210283', 0xC3, 't_sl'),
    0xE146: ('21fd95', 0xC3, 't_sr'),
    0xC05A: ('110083', 0xC3, 't_c05a'),
    0xB2C9: ('210040', 0xC3, 't_cls'),
    0xB1FB: ('ed5363b2', 0xC3, 't_prn'),
    0xE0DF: ('cd56e6', 0xCD, 't_spr'),
    0xE1A9: ('cd38be', 0xCD, 't_bs'),
    0xE6E6: ('c32dbd', 0xC3, 't_isr'),
    0xDD8A: ('672e00', 0xC3, 't_dly'),       # the pace limiter: the game's delay loop starts shorter by the debt
}
INTERIORS = (0xBE2F, 0xBE30, 0xBE83, 0xBE84, 0xBFED, 0xBFEE, 0xBFFC, 0xBFFD, 0xE10F, 0xE110, 0xE11E, 0xE11F, 0xE12D,
             0xE12E, 0xE147, 0xE148, 0xC05B, 0xC05C, 0xB2CA, 0xB2CB, 0xB1FC, 0xB1FD, 0xB1FE, 0xE0E0, 0xE0E1, 0xE1AA, 0xE1AB, 0xE6E7, 0xE6E8,
             0xDD8B, 0xDD8C)

# hook page layout (asm EQUs)
ROLETAB = 0xD800            # session 3: in sprite store page S0 (0xD800 at slot 6), sprite_store() puts it
ROLETAB_OFF = 0x1800
PALINIT_OFF = 0x80          # in the setup block (0xD080)
DECKPAL_OFF = 0x1100        # in sprite store page S0 (0xD100 at slot 6)
FLAGS_OFF = 0x1200          # in S0 (0xD200): 40 x 32 canvas cells, 0xFF = rewrite at the first commit
V_OX, V_OY, V_L2ON, V_DECKP = 0x4BC4, 0x4BC6, 0x4BC7, 0x4BC8
V_FAST, V_SMOOTH, V_DX, V_DY = 0x4BE8, 0x4BE9, 0x4BEA, 0x4BEC
V_MONO = 0x4CE0              # session 3: 1 = monochrome (the .nxc base), 0 = colour
V_CENTRE = 0x4CE2            # session 4: 1 = Centred view (with the E0DC / E1B3 patches; implies fast + smooth)
C_PRE = int(json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'docs', 'profiles',
                                       'quazatron.json')))['hooks']['syms']['c_pre'], 16)
                             # c_pre (pure Z80); session 8: in RAM at 0x5B40, the reference game has it there too
# session 7, the 'Cursor keys + Space' toggle (data only; replaced in session 8 by CURSOR_SITES below): option 2 on CONTROL SELECTION (the game's own cursor-keys
# table at AFE5: keys 7, 6, 5, 8 - the Next's cursor keys and an emulator's arrows) preselected, and its fire key 0
# (port EFFE bit 0) made SPACE (port 7FFE bit 0). P still pauses (B6AA) and fire (AFCA) resumes.
CURSOR_SITES_S7 = ((0xAFC4, bytes([0x01]), bytes([0x02])), (0xAFF2, bytes([0xEF]), bytes([0x7F])))   # (session 7's version)
# session 8: the cursor keys and SPACE folded into the game's own Kempston read: CALL kmap at B645 (pure Z80 in the
# printer buffer at 0x5BB0, its bytes a site of the toggle; R kept exact), the player chooses 4 (Kempston) as usual
K_CODE = bytes.fromhex(json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'docs', 'profiles',
                                                  'quazatron.json')))['hooks']['kmap'])
CURSOR_SITES_S8 = ((0xB645, bytes.fromhex('011f00ed78'), bytes([0xCD, 0xB0, 0x5B, 0x00, 0x00])),
                   (0x5BB0, bytes(len(K_CODE)), K_CODE))    # (session 8's version: it broke real joysticks)
# session 10 (Jon: the game's own option 2 already reads the cursor keys): the 'Space also fires' toggle, one data
# byte. Option 2's fire entry in the game's key table (AFF1-AFF3: port FE, row EF, mask FE = key 0) reads row 6F
# instead: rows EFFE and 7FFE at once, so bit 0 is low when 0 OR SPACE is held. The other options' entries, the
# Kempston read (option 4) and every other key are untouched.
CURSOR_SITES = ((0xAFF2, bytes([0xEF]), bytes([0x6F])),)
GPAGE = 27                   # session 5: the frame step's page (bank 13 upper half), at slot 7 only inside isr_step
PG27 = {'PDXI': 0xFF05, 'PDY': 0xFF07, 'VX': 0xFF09, 'VY': 0xFF0B, 'LOX': 0xFF10, 'HIX': 0xFF11, 'LOY': 0xFF12,
        'HIY': 0xFF13, 'UU': 0xFF02, 'LEFT': 0xFF03, 'PDXF': 0xFF04, 'FRESH': 0x4CF5}
FK, FD = 8, 8                # session 6: the camera filter: updates held, frames behind the newest (asm FK, FD)


class CamModel:
    """Session 6: the camera filter in the same integer arithmetic as page 27 (asm freset / hpush / filt), for the
    verifier. Per axis (x mod 320, y mod 256): VE = trunc(256 x the distance over the last FK updates / their frames)
    (0 over 255 frames; x distance held to +-127); target offset = VE x (frames since the newest - FD) while that is
    negative; err = the newest - PC (8.8) + the offset; V += ((VE + (err >> 4)) - V) >> 3; PC += V. A new update 65+ px
    or lines from PC on either axis, or a view's first copy, starts again at the player."""
    def __init__(self):
        self.fc = 0; self.hist = []; self.px = self.py = 0; self.vx = self.vy = 0     # px: 1/256 px (x mod 320 x 256)

    @staticmethod
    def tdiv(n, d):
        q = abs(n) // d
        return q if n >= 0 else -q

    def reset(self, x, y):
        self.hist = [(self.fc, x, y)]; self.px = x * 256; self.py = y * 256; self.vx = self.vy = 0

    def update(self, x, y):
        n320 = lambda v: (v + 160) % 320 - 160
        s8 = lambda v: (v + 128) % 256 - 128
        if abs(n320(x - (self.px >> 8))) >= 65 or abs(s8(y - (self.py >> 8))) >= 65:
            self.reset(x, y)
        else:
            self.hist = (self.hist + [(self.fc, x, y)])[-FK:]

    def frame(self):
        if len(self.hist) < 2:
            return
        n320 = lambda v: (v + 160) % 320 - 160
        s8 = lambda v: (v + 128) % 256 - 128
        (t0, x0, y0), (t1, x1, y1) = self.hist[0], self.hist[-1]
        dt = t1 - t0
        n = self.fc - t1 - FD
        for ax in 'xy':
            if ax == 'x':
                dp = max(-127, min(127, n320(x1 - x0))); pc, v, p1, mod = self.px, self.vx, x1, 320
                gap = n320(p1 - (pc >> 8))
            else:
                dp = s8(y1 - y0); pc, v, p1, mod = self.py, self.vy, y1, 256
                gap = s8(p1 - (pc >> 8))
            ve = self.tdiv(dp * 256, dt) if dt <= 255 else 0
            ve = (ve + 32768) % 65536 - 32768
            off = ve * n if n < 0 else 0
            err = gap * 256 - (pc & 255) + off
            v = v + (((ve + (err >> 4)) - v) >> 3)
            v = (v + 32768) % 65536 - 32768
            pc = (pc + v) % (mod * 256)
            if ax == 'x':
                self.px, self.vx = pc, v
            else:
                self.py, self.vy = pc, v

# session 4, Centred view: CALL D5BB at E0DC -> CALL c_pre; LD A,(AF94) at E1B3 -> JP E1EC (the edge bursts never start)
# session 8: c_pre lives in RAM at C_PRE (0x5B40, unused by the game) - its bytes are a site of the toggle too - and the
# compositing pace window: JP t_cmp at DC24 (LD HL,E700), CALL t_cmpo at DD79 (CALL B77D)
_P = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'docs', 'profiles', 'quazatron.json')))['hooks']
C_CODE = bytes.fromhex(_P['centre'])
CENTRE_SITES = ((0xE0DC, bytes.fromhex('cdbbd5'), bytes([0xCD, C_PRE & 255, C_PRE >> 8])),
                (0xE1B3, bytes.fromhex('3a94af'), bytes.fromhex('c3ece1')),
                (C_PRE, bytes(len(C_CODE)), C_CODE),
                (0xDC24, bytes.fromhex('2100e7'), bytes([0xC3]) + int(_P['syms']['t_cmp'], 16).to_bytes(2, 'little')),
                (0xDD79, bytes.fromhex('cd7db7'), bytes([0xCD]) + int(_P['syms']['t_cmpo'], 16).to_bytes(2, 'little')))
CENTRE_EVENTS = {0xDC24: 't_cmp', 0xDD79: 't_cmpo'}
TAGS = 0x4D00
TINK8 = 8                    # session 9: a tag's ink value (asm TINK8)

# --- the painting (our own; docs: games/quazatron.md "Colour") -------------------------------------------------
# Layer 2 palette: 0-15 the ZX inks (the ink a cell's attribute gives), 16-19 the deck's floor / wall / ramp / fringe
# (per paper colour, DECK), 20 arrow panels, 21 objects, 22 pads.
R_FLOOR, R_WALL, R_RAMP, R_FRINGE, R_FACE, R_ARROW, R_OBJECT, R_PAD, R_SCREEN, R_CONSOLE = range(16, 26)
# v3 (approved 2026-11-06): every scenery list's role (pilot work/s1/scenery_lists.png, mockup3.py ROLE3)
_F, _W, _R, _FR, _A, _O, _PD, _C = R_FLOOR, R_WALL, R_RAMP, R_FRINGE, R_ARROW, R_OBJECT, R_PAD, R_CONSOLE
ROLE = {0x9670: _FR, 0x9692: _FR, 0x96B4: _W, 0x96CD: _W, 0x96E0: _W, 0x96FE: _W, 0x9719: _W, 0x9737: _W,
        0x974F: _F, 0x976D: _F, 0x978B: _W, 0x97A2: _W, 0x97BE: _W, 0x97DB: _W, 0x97F7: _F, 0x9811: _W,
        0x9829: _F, 0x9848: _F, 0x9867: _R, 0x987F: _W, 0x988B: _W, 0x98A8: _W, 0x98C0: _W, 0x98DD: _W,
        0x98F6: _F, 0x9914: _F, 0x9930: _W, 0x9948: _W, 0x995C: _W, 0x9978: _W, 0x9990: _W, 0x99AB: _W,
        0x99C3: _F, 0x99E1: _F, 0x99FF: _R, 0x9A27: _R, 0x9A67: _A, 0x9AA6: _A, 0x9AD4: _O, 0x9AF2: _O,
        0x9B10: _C, 0x9B4C: _C, 0x9B88: _F, 0x9B9E: _F, 0x9BB4: _PD, 0x9BC2: _PD}
# per paper colour: floor, wall (face paper), ramp, fringe, face (the ink inside a wall part)
DECK = {4: ((110, 230, 110), (70, 150, 105), (150, 200, 90), (30, 80, 60), (35, 95, 70)),
        5: ((110, 225, 245), (60, 130, 175), (120, 190, 230), (30, 60, 110), (35, 80, 120)),
        7: ((225, 225, 225), (140, 140, 165), (190, 190, 210), (70, 70, 90), (85, 85, 105)),
        6: ((245, 230, 110), (180, 135, 60), (230, 190, 90), (100, 70, 30), (115, 85, 40)),
        3: ((240, 140, 240), (160, 80, 165), (220, 120, 200), (80, 40, 90), (100, 50, 105)),
        2: ((245, 140, 120), (165, 80, 75), (230, 120, 100), (90, 40, 40), (105, 50, 50)),
        1: ((140, 160, 255), (80, 95, 185), (120, 140, 230), (30, 30, 100), (50, 60, 125)),
        0: ((200, 200, 200), (120, 120, 120), (160, 160, 160), (50, 50, 50), (75, 75, 75))}
ACCENT = ((225, 180, 80), (255, 110, 60), (235, 80, 235), (70, 215, 225), (60, 75, 95))   # arrow, object, pad, screen, bezel
ZXRGB = [(0, 0, 0), (0, 0, 5), (5, 0, 0), (5, 0, 5), (0, 5, 0), (0, 5, 5), (5, 5, 0), (5, 5, 5),
         (0, 0, 0), (0, 0, 7), (7, 0, 0), (7, 0, 7), (0, 7, 0), (0, 7, 7), (7, 7, 0), (7, 7, 7)]   # RGB333


def rgb333(c):
    return tuple(min(7, (v * 7 + 127) // 255) for v in c)


def pal9(r, g, b):
    """Two NR 0x44 bytes. Never the global transparency 0xE3 (opaque play area)."""
    b1 = r << 5 | g << 2 | b >> 1
    if b1 == 0xE3:
        b1 = 0xE2
    return bytes([b1, b & 1])


def palinit():
    out = b''.join(pal9(*c) for c in ZXRGB)
    out += b''.join(pal9(*rgb333(c)) for c in DECK[4])
    out += b''.join(pal9(*rgb333(c)) for c in ACCENT)
    out += bytes(64 - len(out))
    assert len(out) == 64
    return out


def deckpal():
    out = b''.join(b''.join(pal9(*rgb333(c)) for c in DECK[p]) for p in range(8))
    assert len(out) == 80
    return out


def roletab():
    t = bytearray([R_FLOOR] * 192)
    for a, r in ROLE.items():
        t[(a - 0x9600) >> 3] = r
    return bytes(t)


# --- profile, detection ---------------------------------------------------------------------------------------
_HERE = os.path.dirname(os.path.abspath(__file__))


def _profile_path():
    return os.path.join(_HERE, '..', 'docs', 'profiles', 'quazatron.json')


def load_profile():
    return json.load(open(_profile_path()))


def is_quazatron(snap):
    """Quazatron's signature (B07D, the list drawer), 48K."""
    try:
        sg = load_profile()['signature']
    except FileNotFoundError:
        return False
    if snap.machine != '48K':
        return False
    sig = bytes.fromhex(sg['bytes'])
    return bytes(snap.memory[sg['addr']:sg['addr'] + len(sig)]) == sig


def _whole_rom_page(code=b'', centre=b''):
    """Image of 0x2000-0x3FFF for alt ROM image 1: Sinclair's ROM with `code` at ROM_ORG (its 0xFF area) and the
    session-4 c_pre (`centre`) at C_PRE."""
    from .build import rom48
    rom = rom48()
    if any(b != 0xFF for b in rom[ROM_ORG:ROM_ORG + len(code) + 20]) or ROM_ORG + len(code) + 20 > C_PRE:
        raise ValueError('alt ROM hook range is not free ($FF) in the 48K ROM')
    if centre and any(b != 0xFF for b in rom[C_PRE:C_PRE + len(centre)]):
        raise ValueError('c_pre range is not free')
    page = bytearray(rom[0x2000:0x4000])
    page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(code)] = code
    page[C_PRE - 0x2000:C_PRE - 0x2000 + len(centre)] = centre
    return bytes(page)


def ref_rom(prof=None):
    """The 16K ROM of the Centred-view REFERENCE game (the proofs' 'original' side): Sinclair's ROM with c_pre."""
    from .build import rom48
    prof = prof or load_profile()
    c = bytes.fromhex(prof['hooks']['centre'])
    rom = bytearray(rom48())
    rom[C_PRE:C_PRE + len(c)] = c
    return bytes(rom)


def hook_page(prof, fast=False, smooth=False, mono=False, centre=False):
    """The 8K hook page (slot 2 inside hooks): code, tables, state, FLAGS 0xFF (every cell rewritten at the first
    commit), TAGS 0. fast / smooth: the fast-scroll option (scroll steps at 28 MHz) and the smooth display."""
    code = bytes.fromhex(prof['hooks']['page'])
    pg = bytearray(8192)
    pg[0:len(code)] = code
    put = lambda a, b: pg.__setitem__(slice(a - 0x4000, a - 0x4000 + len(b)), b)
    put(V_FAST, bytes([3 if fast else 0, 1 if smooth else 0]))
    put(V_MONO, bytes([1 if mono else 0]))
    put(V_CENTRE, bytes([1 if centre else 0]))
    put(V_DX, (32).to_bytes(2, 'little'))
    put(V_DY, bytes([32]))
    put(0x4BF3, (32).to_bytes(2, 'little') + bytes([32]))     # TX, TY
    put(V_OX, (32).to_bytes(2, 'little'))
    put(V_OY, bytes([32]))
    put(V_L2ON, bytes([0]))
    put(V_DECKP, bytes([0xFF]))
    return bytes(pg)


def page2(prof):
    """Page 27 (GPAGE): the glide (session 4), mapped at slot 6 only inside isr_step."""
    g = bytes.fromhex(prof['hooks']['page2'])
    return g + bytes(8192 - len(g))


def xpage_image(prof, rom_code):
    """Session 9: page 25 (XPAGE, bank 12's upper half), mapped at slot 1 (0x2000-0x3FFF) only while hook work runs
    there: the moved hook routines (x_tags, x_clr, x_paste, x_inks, x_recell) from 0x2000, and a copy of the ROM
    trampolines at ROM_ORG, so an interrupt taken in page 25 reaches t_isr exactly as from the alt ROM."""
    x = bytes.fromhex(prof['hooks']['xpage'])
    if 0x2000 + len(x) > ROM_ORG:
        raise ValueError('page 25 code runs into the trampolines')
    pg = bytearray(8192)
    pg[0:len(x)] = x
    pg[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(rom_code)] = rom_code
    return bytes(pg)


class PlainPatch:
    """The plain .nex: no hooks; alt ROM image 1 = Sinclair's 48K ROM (the game reads ROM 0x0000-0x03FF as its random
    table, B5A3)."""
    name = 'Quazatron plain conversion, Sinclair\'s ROM as the alt ROM'
    stub_extra = b''
    setup_call = None
    hook_page_data = b''
    uses_printer_buffer = False
    tail_addr = TAIL_ADDR
    sites = []

    def __init__(self):
        self.regblock = ROM_ORG
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        self.page = _whole_rom_page()
        self.extra_banks = {12: self.page + bytes(8192)}

    def apply(self, snap):
        pass


class QuazatronPatch:
    name = 'Quazatron colour: scenery canvas on Layer 2 (session 1; droid sprites, smooth mode and pace to come)'

    def __init__(self, prof=None, fast=False, smooth=False, mono=False, centre=False, cursor=False):
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.rom_code = bytes.fromhex(h['rom'])
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        setup = bytes.fromhex(h['setup'])
        if len(setup) > PALINIT_OFF:
            raise ValueError('setup code runs into its palette')
        self.stub_extra = setup + bytes(PALINIT_OFF - len(setup)) + palinit()
        self.fast, self.smooth, self.centre = fast, smooth, centre
        self.setup_call = SETUP
        self.hook_page_data = b''
        self.uses_printer_buffer = False
        self.tail_addr = TAIL_ADDR
        self.regblock = ROM_ORG + len(self.rom_code)
        if self.regblock + 20 > 0x3D00:
            raise ValueError('ROM hooks too long')
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)          # session 8: c_pre is in RAM now
        self.page = _whole_rom_page(self.rom_code)
        self.sites = [(a, bytes.fromhex(old), bytes([op]) + self.syms[sym].to_bytes(2, 'little'))
                      for a, (old, op, sym) in SITES.items()]
        if centre:
            assert self.syms['c_pre'] == C_PRE
            self.sites += list(CENTRE_SITES)
        self.cursor = cursor
        if cursor:
            self.sites += list(CURSOR_SITES)
        self.extra_banks = {12: self.page + xpage_image(self.prof, self.rom_code),
                            13: hook_page(self.prof, fast, smooth, mono, centre) + page2(self.prof)}

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Quazatron patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        for a, old, new in self.sites:
            cur = bytes(ram[a - 0x4000:a - 0x4000 + len(old)])
            if cur != old:
                raise ValueError('unexpected code at %04X (%s, expected %s)' % (a, cur.hex(), old.hex()))
        for a, old, new in self.sites:
            ram[a - 0x4000:a - 0x4000 + len(new)] = new
        snap.banks[5] = bytes(ram[0:16384])
        snap.banks[2] = bytes(ram[16384:32768])
        snap.banks[0] = bytes(ram[32768:49152])


def build(z80, out, name='quazatron', say=print):
    """Plain and colour .nex with boot checks -> (ok, {kind: path})."""
    import hashlib
    from . import z80tonex as zt
    from .nextboot import check
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    ok, paths = True, {}
    banks, info = sprite_store(play_memory(z80))
    s0 = bytearray(banks[STORE_BANK][:8192])
    s0[DECKPAL_OFF:DECKPAL_OFF + 80] = deckpal()
    s0[FLAGS_OFF:FLAGS_OFF + 1280] = bytes([0xFF]) * 1280
    banks[STORE_BANK] = bytes(s0) + banks[STORE_BANK][8192:]
    say('Sprites   : %s' % info)
    builds = [('Plain', PlainPatch(), name + '.nex')]
    for kind, fast, smooth, mono, fn in (('Colour', False, False, False, name + '_colour.nex'),
                                         ('Fast+smooth', True, True, False, name + '_colour_fastscroll.nex'),
                                         ('Mono', False, False, True, name + '_mono.nex'),
                                         ('Mono+toggle', True, True, True, name + '_mono_fastscroll.nex')):
      for centre in (False, True):          # session 4: each with Centred view (the toggle's bytes only)
       for cursor in (False, True):         # session 7: and with Cursor keys + Space (session 10: Space also fires)
        k2, f2 = kind, fn
        if centre:
            k2, f2 = k2 + '+centre', f2[:-4] + '_centred.nex'
        if cursor:
            k2, f2 = k2 + '+space', f2[:-4] + '_space.nex'
        patch = QuazatronPatch(fast=fast, smooth=smooth, mono=mono, centre=centre, cursor=cursor)
        patch.extra_banks.update(banks)
        builds.append((k2, patch, f2))
    for kind, patch, fn in builds:
        p = os.path.join(out, fn)
        conv = zt.convert(z80, p, None, True, quiet=True, patch=patch)
        if conv[1] >= 0xC000 or conv[1] + len(conv[2]) > 0xC000:
            raise ValueError('start-up tail at 0x%04X ends above 0xC000' % conv[1])
        bad = check(p, z80, patch, (conv[1], conv[1] + len(conv[2])))
        ok = ok and not bad
        paths[kind] = p
        say('%-10s: %s  %s  boot %s  (tail 0x%04X, %d bytes)' % (kind, fn, md5(p), 'OK' if not bad else
                                                                  'MISMATCH %s' % str(bad[:3])[:300], conv[1], len(conv[2])))
    return ok, paths


# --- verifier (session 1 start; session 2 completes it: clock matrix, sprites, per-frame lock, negatives) -----------
ULAPAGE, L2PAGE, PC, SP, TS = 10, 36, 24, 12, 25
SPOS_OFF = 0x1000          # SPOS (0xD000 at slot 6) in sprite store page S0
GPAT_ADDR = 0x4CB0         # each group's first pattern (asm GPAT)
SPEED_LATCHES = (0x4BC0, 0x4BE6, 0x4BE7, 0x4BF2)
CMPV = list(range(0, 13)) + [14, 15] + list(range(16, 25))       # all but T, IFF/IM, MEMPTR; R included
NESTED = ('t_list', 't_clr', 't_paste')                         # inside BE38: run as part of t_bs when it is the caller


class NextState:
    """The Next side the hooks see: NR 0x52 / 0x56 / 7 and the rest, the pages (hook page, sprite store, canvas),
    the Layer 2 enable, sprite attributes and patterns. Carried from event to event."""
    def __init__(self, patch):
        self.nr = {7: 0, 0x52: ULAPAGE, 0x56: 0}
        self.pages = {}
        for bank, data in patch.extra_banks.items():
            self.pages[2 * bank] = bytearray(data[:8192])
            self.pages[2 * bank + 1] = bytearray(data[8192:16384])
        for p in range(L2PAGE, L2PAGE + 10):
            self.pages[p] = bytearray(8192)
        self.sel = 0
        self.l2 = 0
        self.attr = [[0] * 5 for _ in range(128)]
        self.pat = bytearray(16384)
        self.sidx = self.aidx = self.ptr = 0

    def nextreg(self, reg, val):
        self.nr[reg] = val

    def read_port(self, regs, port):
        if port & 0xFFFF == 0x253B and self.sel in (0x1E, 0x1F):     # session 11: the video line from T (224 T a line,
            v = (regs[25] // 224) % 312                                 # as cyclone.py): the shared limiter's waits end
            return v >> 8 & 1 if self.sel == 0x1E else v & 255          # (its no-counter give-up is 65,536 polls)
        if port & 0xFFFF == 0x253B:
            v = self.nr.get(self.sel, 0)
            return (v & 3) * 17 if self.sel == 7 else v
        return 0xFF

    def write_port(self, regs, port, value, *x):
        p = port & 0xFFFF
        if p == 0x243B:
            self.sel = value
        elif p == 0x123B:
            self.l2 = value
        elif p == 0x303B:
            self.sidx, self.aidx, self.ptr = value & 0x7F, 0, (value & 0x3F) * 256
        elif p & 0xFF == 0x57:
            self.attr[self.sidx & 0x7F][self.aidx] = value
            self.aidx += 1
            if (self.aidx == 4 and not value & 0x40) or self.aidx == 5:
                self.sidx, self.aidx = (self.sidx + 1) & 0x7F, 0
        elif p & 0xFF == 0x5B:
            self.pat[self.ptr & 0x3FFF] = value
            self.ptr += 1

    def var(self, a, n=1):
        pg = self.pages[HPAGE]
        return pg[a - 0x4000] if n == 1 else pg[a - 0x4000] | pg[a - 0x3FFF] << 8

    def canvas(self, x, y):
        return self.pages[L2PAGE + (x >> 5)][(x & 31) * 256 + (y & 255)]


def _mem(get, alt, ns, psite):
    class M:
        def __init__(s):
            s.ov = {}

        def __getitem__(s, a):
            if a < 0x2000 and ns.nr.get(0x50, 0xFF) != 0xFF:     # session 5: S0 at slot 0 inside the frame step
                return ns.pages[ns.nr[0x50]][a]
            if 0x2000 <= a < 0x4000 and ns.nr.get(0x51, 0xFF) != 0xFF:     # session 9: page 25 at slot 1 in hooks
                return ns.pages[ns.nr[0x51]][a - 0x2000]
            if a < 0x4000:
                return alt[a]
            if a < 0x6000 and ns.nr[0x52] != ULAPAGE:
                return ns.pages[ns.nr[0x52]][a - 0x4000]
            if 0xC000 <= a < 0xE000 and ns.nr[0x56] != 0:
                if ns.nr[0x56] == ULAPAGE:
                    a -= 0x8000                 # the screen page at slot 6: the game's 0x4000-0x5FFF
                else:
                    return ns.pages[ns.nr[0x56]][a - 0xC000]
            if a >= 0xE000 and ns.nr.get(0x57, 1) != 1:      # session 5: page 27 at slot 7 inside isr_step
                return ns.pages[ns.nr[0x57]][a - 0xE000]
            v = s.ov.get(a)
            if v is None:
                v = psite.get(a)
            return get(a) if v is None else v

        def __setitem__(s, a, v):
            if a < 0x2000 and ns.nr.get(0x50, 0xFF) != 0xFF:
                ns.pages[ns.nr[0x50]][a] = v
                return
            if a < 0x4000:
                return
            if a < 0x6000 and ns.nr[0x52] != ULAPAGE:
                ns.pages[ns.nr[0x52]][a - 0x4000] = v
            elif 0xC000 <= a < 0xE000 and ns.nr[0x56] not in (0, ULAPAGE):
                ns.pages[ns.nr[0x56]][a - 0xC000] = v
            elif a >= 0xE000 and ns.nr.get(0x57, 1) != 1:
                ns.pages[ns.nr[0x57]][a - 0xE000] = v
            else:
                s.ov[a - 0x8000 if 0xC000 <= a < 0xE000 and ns.nr[0x56] == ULAPAGE else a] = v

        def __len__(s):
            return 65536
    return M()


def _run(mem, regs, ns, stop_pc, stop_sp, slot, limit=3000000):
    from skoolkit.simulator import Simulator
    from .simpool import machine
    from . import z80n
    sim = machine(Simulator, mem, regs, slot)
    sim.set_tracer(ns)
    z80n.install(sim, ns.nextreg)
    R, ops, n = sim.registers, sim.opcodes, 0
    while not (R[PC] == stop_pc and R[SP] == stop_sp):
        ops[mem[R[PC]]]()
        n += 1
        if n > limit:
            return list(R), False
    return list(R), True


class _OrigNS(NextState):
    """The original's side: no pages mapped, no Next ports."""
    def __init__(self):
        self.nr = {7: 0, 0x52: ULAPAGE, 0x56: 0}
        self.pages, self.sel, self.l2 = {}, 0, 0
        self.attr = [[0] * 5 for _ in range(128)]
        self.pat = bytearray(16384)
        self.sidx = self.aidx = self.ptr = 0


def verify(patch, rzx_path, stop=None, collect=0, progress=None, model_dir=None, clocks=0):
    """Differential test, session 1 start. Replays the original; at every site runs the original and the patched code
    from the same state to the return point and compares the registers (R included) and the game memory written
    (writes below the entry SP are dead stack); the Next side is carried. At every commit (C05A): the canvas under the
    view = the colour model (pilot work/s1/mockup3.py Model3, the v3 rules) pixel for pixel: paper = the list role,
    ink = the cell's attribute ink (a wall face's ink: the face tone on the deck), a console's OR ink = its screen.
    model_dir: the folder of the pilot's model (default $QUAZATRON_MODEL)."""
    import sys
    from . import rzx
    from .nextboot import alt_image
    from .build import rom48
    model_dir = model_dir or os.environ.get('QUAZATRON_MODEL')
    sys.path.insert(0, model_dir)
    sys.path.insert(0, os.path.dirname(model_dir.rstrip('/')))
    import mockup3 as M3
    import cmodel2 as cm
    cm.REPO = os.path.dirname(_HERE)
    model = M3.Model3()
    c = collections.Counter()
    ex = collections.defaultdict(list)
    alt = alt_image(patch)
    centre = getattr(patch, 'centre', False)
    rom = rom48()             # session 8: Centred view's reference = the original + c_pre in its own RAM (the recording)
    cpre_build = {a: new for a, old, new in patch.sites if a == C_PRE}
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    sym = {v: k for k, v in patch.syms.items()}
    sites = {a: SITES[a][2] for a in SITES}
    if getattr(patch, 'centre', False):
        sites.update(CENTRE_EVENTS)
    ns = NextState(patch)
    span = [None]
    dbg_prev = [0]
    role_idx = {M3.F: R_FLOOR, M3.W: R_WALL, M3.R: R_RAMP, M3.FR: R_FRINGE, M3.A: R_ARROW, M3.O: R_OBJECT,
                M3.PD: R_PAD, M3.C: R_CONSOLE}

    def fail(k, e):
        c[k] += 1
        if len(ex[k]) < 5:
            ex[k].append(e)

    def event(pc, sim):
        r, m = sim.registers, sim.memory
        name = sites[pc]
        sp = r[SP]
        if name in NESTED and span[0] is not None and sp < span[0]:
            c['nested in t_bs (run inside it)'] += 1
            return
        if name not in NESTED and name != 't_isr':      # an interrupt inside BE38 does not end t_bs's span
            span[0] = sp if name == 't_bs' else None
        get = lambda a: m[a]
        regs = list(r)
        if centre and not c.get('centre: the build\'s c_pre checked'):
            c['centre: the build\'s c_pre checked'] = 1
            if bytes(m[C_PRE + i] for i in range(len(C_CODE))) != cpre_build.get(C_PRE):
                fail('centre: the build\'s c_pre differs from the reference\'s!', hex(C_PRE))
        if name in ('t_list', 't_clr', 't_paste', 't_spr', 't_bs'):
            stop_pc, stop_sp = pc + 3, sp
        elif name == 't_cmp':
            stop_pc, stop_sp = 0xDC27, sp
        elif name == 't_cmpo':
            stop_pc, stop_sp = 0xB77D, sp - 2
        elif name in ('t_c05a', 't_isr'):
            stop_pc, stop_sp = m[sp] | m[sp + 1] << 8, sp + 2
        else:
            stop_pc, stop_sp = {'t_dly': 0xDD93, 't_sd': 0xE119, 't_su': 0xE128, 't_sl': 0xE137, 't_sr': 0xE151, 't_cls': 0xB2CC,
                                't_prn': 0xB1FF}[name], sp
        if name == 't_list' and os.environ.get('QZ_TAGDEBUG') and m[0xAF17] == 8 and not c.get('dbg'):
            before = c.get('tags differ from the model!', 0)
            check_tags(m, after_list=True)
            if c.get('tags differ from the model!', 0) > before:
                c['dbg'] = 1
                l = r[6] << 8 | r[7]
                for row in range(8):
                    mrow, trow = '', ''
                    for px in range(32):
                        v = model.sh[(0x8080 + row * 4 + (px >> 3)) * 8 + (px & 7)]
                        k = model.tagkey.get(v & 0xFFFF, ('n',))
                        mrow += ('#' if v & cm.INK else '') + (k[1][:2] if k[0] == 'role' else k[0][:2]) + ' '
                        trow += '%02d ' % ns.pages[HPAGE][TAGS - 0x4000 + px * 152 + row]
                    print('M', row, mrow)
                    print('T', row, trow)
                print('FIRST DIVERGENCE before list (the previous list is %04x)' % dbg_prev[0], 'this list %04x AF0E %d AF10 %d AF16 %d AF17 %d parts %s' % (
                    l, m[0xAF0E] | m[0xAF0F] << 8, m[0xAF10], m[0xAF16], m[0xAF17],
                    [(x, y, op, len(rw)) for x, y, op, rw in list_parts(m, l)]))
        if name == 't_list':
            dbg_prev[0] = r[6] << 8 | r[7]
        on = _OrigNS()
        mo = _mem(get, rom, on, {})
        ro, ok_o = _run(mo, regs, on, stop_pc, stop_sp, 'qo')
        if clocks and c['clock ' + name] < clocks and name not in ('t_cmp', 't_cmpo'):
            clock_matrix(name, pc, get, regs, stop_pc, stop_sp)
        if clocks and name in ('t_cmp', 't_cmpo') and c['clock ' + name] < clocks:
            # session 8: the compositing window's two ends are one hook around game code that runs at 28 MHz: at
            # every incoming clock t_cmp must leave 28 MHz and latch that clock, and t_cmpo must give it back
            import copy
            c['clock ' + name] += 1
            for k in range(4):
                n2 = copy.deepcopy(ns); n2.nr[7] = 3 if name == 't_cmpo' else k
                if name == 't_cmpo':
                    n2.pages[HPAGE][0x4BE6 - 0x4000] = k            # VSPD2: the clock t_cmp latched
                r2, ok = _run(_mem(get, alt, n2, psite), regs, n2, stop_pc, stop_sp, 'qc')
                want = 3 if name == 't_cmp' else k
                c['clock matrix cases'] += 1
                if not ok or n2.nr.get(7, 0) & 3 != want:
                    fail('clock matrix: the compositing window\'s clock is wrong!', (name, k, n2.nr.get(7)))
        mp = _mem(get, alt, ns, psite)
        rp, ok_p = _run(mp, regs, ns, stop_pc, stop_sp, 'qp')
        c[name] += 1
        if not ok_o or not ok_p:
            fail('did not return!', (name, hex(pc), ok_o, ok_p))
            return
        bad = [(i, ro[i], rp[i]) for i in CMPV if ro[i] != rp[i]]
        if bad:
            fail('registers differ!' if any(i != 15 for i, a, b in bad) else 'R differs!', (name, hex(pc), bad[:4]))
        lo = sp - 64
        keys = {a for a in set(mo.ov) | set(mp.ov) if not lo <= a < sp}
        diff = [a for a in keys if mo.ov.get(a, get(a)) != mp.ov.get(a, get(a))]
        if diff:
            fail('memory differs!', (name, hex(pc), [hex(a) for a in sorted(diff)[:6]], len(diff)))
        if name == 't_c05a' and ns.var(V_L2ON):
            check_canvas(m, mo)
        if name == 't_paste':
            check_tags(m)
        if name == 't_spr' and ns.var(V_L2ON):
            check_sprites(get)
        if centre and ns.var(0x4CF5):        # session 6: FRESH set (a view's first copy): the model starts again
            sm['fresh'] = True
        if ns.var(V_L2ON) and name in ('t_isr', 't_spr'):      # every frame, and every update's placing
            if centre and name == 't_isr' and stop_pc >= 0x4000:
                ip_frame()                                       # session 9: the frame step's idec
            check_lock()
            if centre:
                ip_stats()
            if centre:      # (an interrupt in a ROM trampoline or c_pre runs no frame step: .rom path)
                check_smooth(name == 't_isr' and stop_pc >= 0x4000)
                if name == 't_isr' and stop_pc < 0x4000:
                    c['centre: frames without a frame step (interrupt in the alt ROM)'] += 1
        if name == 't_c05a':
            disp_commit(stop_pc not in (0xDD9D, patch.syms.get('c_ret')))
        if name == 't_isr':
            disp_frame(get)
        if ns.var(V_MONO):          # session 3: monochrome never shows Layer 2 or a sprite, nor runs a scroll step fast
            if ns.var(V_L2ON) or ns.l2 & 2 or ns.nr.get(0x15, 0) & 1 or ns.var(0x4CE1):
                fail('monochrome shows Layer 2 or sprites, or scrolls fast!', (name, hex(pc), ns.var(V_L2ON), ns.l2, ns.nr.get(0x15)))
            else:
                c['monochrome: Layer 2, sprites and fast scroll off after the hook'] += 1

    import numpy as _np
    dsp = {'valid': _np.zeros((320, 256), bool), 'snap': _np.zeros((320, 256), _np.uint8), 'on': 0, 'frame': 0,
           'dump': os.environ.get('QZ_DISPDUMP'), 'saved': 0, 'wxs': _np.zeros((320, 256), _np.int32),
           'wys': _np.zeros((320, 256), _np.int32), 'wx': 0, 'wy': 0, 'ptx': 0, 'pty': 0}

    def canvas_np():
        return _np.frombuffer(b''.join(bytes(ns.pages[L2PAGE + k]) for k in range(10)), _np.uint8).reshape(320, 256)

    def disp_commit(first):
        """Session 10: at every commit (C05A's hook: inks done, TX / TY set) the committed view's canvas pixels are
        what a viewer may be shown for their world place, until the canvas changes under them."""
        on = ns.var(V_L2ON)
        if not on:
            dsp['on'] = 0
            return
        tx, ty = ns.var(0x4BF3, 2), ns.var(0x4BF5)
        if not dsp['on'] or first:
            dsp['valid'][:] = False         # a view's first copy: nothing older is the same world place
            dsp['wx'] = dsp['wy'] = 0
        else:                               # the world place of the view: the canvas moves are its steps
            dsp['wx'] += (tx - dsp['ptx'] + 160) % 320 - 160
            dsp['wy'] += (ty - dsp['pty'] + 128) % 256 - 128
        dsp['ptx'], dsp['pty'] = tx, ty
        dsp['on'] = 1
        cv = canvas_np()
        xs = (_np.arange(256) + tx) % 320
        ys = (_np.arange(152) + ty) % 256
        ix = _np.ix_(xs, ys)
        dsp['valid'][ix] = True
        dsp['snap'][ix] = cv[ix]
        dsp['wxs'][ix] = (dsp['wx'] + _np.arange(256))[:, None]
        dsp['wys'][ix] = (dsp['wy'] + _np.arange(152))[None, :]
        c['display: commits'] += 1

    def disp_frame(get):
        """Session 10, at every frame Layer 2 is on: every play-area pixel shown (the Layer 2 scroll registers over the
        256 x 152 clip window) must be a pixel of a committed view, unchanged since: not a cell no view committed (a
        stale or never-drawn canvas cell) and not one a scroll step's strip clear or paste has written since (raw tags,
        before the commit's inks). The sprites are checked against their records by check_lock."""
        if not ns.var(V_L2ON) or not dsp['on'] or not ns.l2 & 2:
            return
        dsp['frame'] += 1
        sx = ((ns.nr.get(0x16, 0) | (ns.nr.get(0x71, 0) & 1) << 8) + 32) % 320
        sy = (ns.nr.get(0x17, 0) + 32) & 255
        xs = (_np.arange(256) + sx) % 320
        ys = (_np.arange(152) + sy) % 256
        ix = _np.ix_(xs, ys)
        cv = canvas_np()[ix]
        n320 = lambda v: (v + 160) % 320 - 160
        wox = dsp['wx'] + n320(sx - dsp['ptx'])
        woy = dsp['wy'] + (sy - dsp['pty'] + 128) % 256 - 128
        same = (dsp['wxs'][ix] == (wox + _np.arange(256))[:, None]) & (dsp['wys'][ix] == (woy + _np.arange(152))[None, :])
        at = get(0xB045)
        void = (at & 7) | (8 if at & 0x40 else 0)
        nv0 = ~dsp['valid'][ix] | ~same          # never committed for this place (or committed for another place)
        hid = nv0 & (cv == void)                 # session 10: the void's ink (x_ffill / cfill): hidden, not a glitch
        nv = nv0 & ~hid
        ch = ~nv0 & (cv != dsp['snap'][ix])
        bad = nv | ch
        if hid.any():
            c['display: frames with a margin cell in the void ink (no view drew it)'] += 1
            c['display: shown pixels in the void ink (no view drew them)'] += int(hid.sum())
        c['display: frames checked (every shown pixel from a committed view)'] += 1
        c['display: shown pixels checked'] += 256 * 152
        if bad.any():
            cols = _np.nonzero(bad.any(axis=1))[0]
            rows = _np.nonzero(bad.any(axis=0))[0]
            dark = int((bad & (cv >= 8) & (cv < 16)).sum())
            fail('display: a shown pixel is not from a committed view!', (dsp['frame'], int(nv.sum()), int(ch.sum()), dark,
                 (int(cols.min()), int(cols.max())), (int(rows.min()), int(rows.max())),
                 (sx, sy), (ns.var(0x4BF3, 2), ns.var(0x4BF5))))
            c['display: frames with a bad shown pixel'] += 1
            c['display: bad shown pixels: never committed'] += int(nv.sum())
            c['display: bad shown pixels: changed since the commit'] += int(ch.sum())
            c['display: bad shown pixels with an ink tag (8-15)'] += dark
            kind = 'changed' if ch.any() else 'never'
            if nv.any():
                cn = _np.nonzero(nv.any(axis=1))[0]; rn = _np.nonzero(nv.any(axis=0))[0]
                w_, h_ = int(cn.max() - cn.min() + 1), int(rn.max() - rn.min() + 1)
                c['display: never-committed area, frames %s x %s' % ('<=4' if w_ <= 4 else '<=8' if w_ <= 8 else '<=16' if w_ <= 16 else '>16',
                                                                      '<=4' if h_ <= 4 else '<=8' if h_ <= 8 else '>8')] += 1
            c['display: frames with a bad shown pixel (%s)' % kind] += 1
            if dsp['dump'] and dsp.setdefault('saved_' + kind, 0) < 40:
                dsp['saved_' + kind] += 1
                _np.savez_compressed('%s_%05d.npz' % (dsp['dump'], dsp['frame']), shown=cv, bad=bad, nv=nv,
                                     snap=dsp['snap'][ix])

    def clock_matrix(name, pc, get, regs, stop_pc, stop_sp):
        """The every-site matrix (hooklib.every_site): this event's hook entered at 3.5, 7, 14 and 28 MHz from the same
        state exits at the incoming clock with the same registers, game memory and Next state."""
        import copy
        import hashlib
        from . import hooklib
        out = {}

        def run(site, k):
            n2 = copy.deepcopy(ns)
            n2.nr[7] = k
            m2 = _mem(get, alt, n2, psite)
            r2, ok = _run(m2, regs, n2, stop_pc, stop_sp, 'qc')
            hp = bytearray(n2.pages[HPAGE])
            for a in SPEED_LATCHES:             # the latched incoming clock itself (VSPD, VSPD2, GSPD, ISRSPD)
                hp[a - 0x4000] = 0
            h = hashlib.md5(b''.join(bytes(hp if x == HPAGE else n2.pages[x]) for x in sorted(n2.pages)) + bytes(n2.pat)
                            + repr(sorted(m2.ov.items())).encode() + repr([r2[i] for i in CMPV]).encode()
                            + repr(n2.attr).encode()).hexdigest()
            return n2.nr.get(7, 0) & 3, (ok, h)
        cc, rows = hooklib.every_site([name], run)
        c['clock ' + name] += 1
        c['clock matrix cases'] += cc['cases']
        for k, v in cc.items():
            if k.endswith('!'):
                fail('clock matrix: %s' % k, (name, hex(pc)))

    def sdxy():
        tx, ty, dx, dy = ns.var(0x4BF3, 2), ns.var(0x4BF5), ns.var(V_DX, 2), ns.var(V_DY)
        sx = (tx - dx) % 320
        if sx >= 160:
            sx -= 320
        sy = (ty - dy) & 255
        if sy >= 128:
            sy -= 256
        return sx, sy, dx, dy

    def spos(g):
        b = ns.pages[STORE_BANK * 2][SPOS_OFF + 4 * g:SPOS_OFF + 4 * g + 4]
        return b[0] | b[1] << 8, b[2] | b[3] << 8

    ip = {'frmc': 0, 'frml': 0, 'it': 0, 'ir': 0, 'fct': 0, 'full': False, 'prev': [], 'n': 0, 'd': {}, 'map': {}}
    RT = {2: 128, 3: 85, 4: 64, 5: 51, 6: 43, 7: 37, 8: 32}

    def ip_update(groups):
        """Session 9, Centred view, at every E656 after p_spr: this verifier's own run of the droid and shot
        interpolation (asm ipre / ipol): each droid's or shot's group matched to the nearest group of the same key in
        the last update (within IRAD = 24 px on each axis, |dx| + |dy| least, the first on a tie, each taken once);
        its offset = that place - this one (the update's own placing shows all of it); IT = IR = the frame steps since
        the last update (2-8). Compared with the hook's DXA / DYA in S0 and IT / IR."""
        n320 = lambda v: (v + 160) % 320 - 160
        s8 = lambda v: (v + 128) % 256 - 128
        d = (ip['frmc'] - ip['frml']) & 255
        ip['frml'] = ip['frmc']
        T = min(8, max(2, d))
        ip['it'] = ip['ir'] = T
        ip['full'] = True
        prev = [list(x) if x else None for x in ip['prev']]
        cur = []
        ip['d'] = {}
        ip['map'] = {}
        ip['upd'] = True
        for g, (img, bx, by) in enumerate(groups):
            ip['d'][g] = (0, 0)
            if lk['pg0'] <= g < lk['pg1']:
                cur.append(None); continue
            key = img & 0xFC if img < 128 else img
            sbx = bx - 0x10000 if bx & 0x8000 else bx
            cx, cy = (lk['stx'] + sbx) % 320, (lk['sty'] + by) & 255
            cur.append([key, cx, cy])
            best = None
            for q, pv in enumerate(prev):
                if pv is None or pv[0] != key:
                    continue
                dx, dy = n320(pv[1] - cx), s8(pv[2] - cy)
                if abs(dx) > 24 or abs(dy) > 24:
                    continue
                if best is None or abs(dx) + abs(dy) < best[0]:
                    best = (abs(dx) + abs(dy), q, dx, dy)
            if best:
                prev[best[1]][0] = 0xFE
                ip['map'][g] = best[1]
                ip['d'][g] = (best[2], best[3])
                c['interpolation: droid / shot groups matched to their last place'] += 1
            else:
                c['interpolation: groups with no last place (new)'] += 1
        ip['prev'] = cur
        ip['n'] = len(groups)
        s0 = ns.pages[STORE_BANK * 2]
        sb = lambda v: v - 256 if v > 127 else v
        for g in range(ip['n']):
            got = (sb(s0[0x1B00 + g]), sb(s0[0x1C00 + g]))
            if got != ip['d'][g]:
                fail('interpolation: an offset differs from the model!', (g, got, ip['d'][g]))
                ip['d'][g] = got
        ip_regs('E656')

    def ip_frame():
        """Session 9: one frame step (asm idec): FRMC + 1; while IR: IR - 1, FCT = IR x RT[IT]."""
        ip['frmc'] = (ip['frmc'] + 1) & 255
        ip['full'] = False
        if ip['ir']:
            ip['ir'] -= 1
            ip['fct'] = ip['ir'] * RT[ip['it']]
        ip_regs('frame')

    def ip_regs(where):
        got = (ns.var(0x4B08), ns.var(0x4B09), ns.var(0x4B0A), ns.var(0x4B0C))
        if got != (ip['it'], ip['ir'], ip['frmc'], ip['fct'] if where == 'frame' else got[3]):
            fail('interpolation: IT / IR / FRMC / FCT differ from the model!', (where, got, ip['it'], ip['ir'], ip['frmc'], ip['fct']))
            ip['it'], ip['ir'], ip['frmc'] = got[:3]
            ip['fct'] = got[3]
        c['interpolation: checks (' + where + ')'] += 1

    def ip_px(g):
        """the px of group g's offset shown now: all of it at the update's own placing, then sign x ((|d| x FCT +
        128) >> 8) while IR, else 0 (asm iadd / ishr)"""
        d = ip['d'].get(g, (0, 0))
        if ip['full']:
            return d
        if not ip['ir']:
            return 0, 0
        r = lambda v: (1 if v >= 0 else -1) * ((abs(v) * ip['fct'] + 128) >> 8)
        return r(d[0]), r(d[1])

    def ip_stats():
        """Session 9 statistic: each droid's or shot's shown place on the canvas (its base + the view + the offset
        shown), against the frame before (the same group, or at an update the last update's group it was matched to):
        the largest move a frame, in px. Interpolation off (the nointerp9 negative) gives the jumps it removes."""
        n320 = lambda v: (v + 160) % 320 - 160
        cur, raw = {}, {}
        for g in range(ns.var(0x4BDF)):
            if lk['pg0'] <= g < lk['pg1']:
                continue
            bx, by = spos(g)
            sbx = bx - 0x10000 if bx & 0x8000 else bx
            ix, iy = ip_px(g)
            cur[g] = ((lk['stx'] + sbx + ix) % 320, (lk['sty'] + by + iy) & 255)
            raw[g] = ((lk['stx'] + sbx) % 320, (lk['sty'] + by) & 255)
        upd = ip.pop('upd', False)
        for key, now, last in (('shown (session 9)', cur, ip.get('shown', {})), ('without it (v1.2 s8)', raw, ip.get('raw', {}))):
            for g, (x, y) in now.items():
                q = ip['map'].get(g) if upd else g
                if q is None or q not in last:
                    continue
                m = max(abs(n320(x - last[q][0])), abs((y - last[q][1] + 128) % 256 - 128))
                c['interpolation: droid / shot move a frame, %s: %s px' % (key, m if m < 6 else '6+')] += 1
        ip['shown'], ip['raw'] = cur, raw

    def check_sprites(get):
        """At every E656: each draw record (last first) -> its groups, as p_spr makes them: the painted image
        (sprite_store's table), the pattern bytes in the group's slot = that image, the base position = the record's."""
        s0 = ns.pages[STORE_BANK * 2]
        n = min(get(0xAF09), 7)
        groups = []
        lk.update(pg0=0, pg1=0, stx=ns.var(0x4BF3, 2), sty=ns.var(0x4BF5), psx=get(0xAF94), psy=get(0xAF95))

        def group(lst, rows, typ, x, y):
            if len(groups) >= 21:
                return
            idx = lst - 0x9C00
            if idx < 0 or idx >= 0x1400:
                return
            v = s0[idx >> 1]
            if v == 255:
                return
            if v < 4:
                if not 1 <= typ <= 32:
                    return
                v = 4 * (typ - 1) + v
            groups.append((v, (x + 24) & 0xFFFF, ((y - 256 if y >= 200 else y) - 8 + rows) & 0xFFFF))
        w = lambda a: get(a) | get(a + 1) << 8
        grec = []
        for k in range(n - 1, -1, -1):
            grec.append((k, len(groups)))
            r = 0xA320 + 8 * k
            x, y = get(r + 2) | get(r + 3) << 8, get(r + 4)
            if get(r + 1) & 0x80:
                lk['pg0'] = len(groups)
                group(w(w(0xAF9C)), 0, 0, x, y)
                group(w(0xAF9E), get(0xAFA4), 0, x, y)
                group(w(w(0xAF9A)), 0, 0, x, y)
                group(w(w(0xDDAE)), 0, 0, x, y)
                group(w(w(0xAFA0)), 0, 0, x, y)
                lk['pg1'] = len(groups)
            else:
                group(get(r + 5) | get(r + 6) << 8, 0, get(r + 7), x, y)
        if ns.var(0x4BDE) != len(groups):
            fail('sprite group count differs from the records!', (len(groups), ns.var(0x4BDE)))
            return
        for g, (img, bx, by) in enumerate(groups):
            if spos(g) != (bx, by):
                fail('sprite base differs from the record!', (g, spos(g), (bx, by)))
            pat = ns.var(GPAT_ADDR + g)
            src = ns.pages[STORE_BANK * 2 + 1 + img // 10][(img % 10) * 768:(img % 10) * 768 + 768]
            if bytes(ns.pat[pat * 256:pat * 256 + 768]) != bytes(src):
                fail('sprite pattern is not the painted image!', (g, img, pat))
            else:
                c['sprite groups equal to the model'] += 1
        check_depth(groups, grec)
        if centre:
            ip_update(groups)
        c['sprite checks (E656)'] += 1

    def check_depth(groups, grec):
        """Session 10: the drawing order a viewer expects. The game draws the records in their depth-key order (C265
        keeps them sorted by byte 0 = (y >> 1) - (x >> 1) + 128 from the world position, C69D), the front one last,
        and a player's parts chassis, drive, weapon, dome, second weapon. Compose the groups' sprites as the Next
        does (NR 0x15 bit 6: sprite 0 on top, else sprite 127) and check that at every pixel two or more groups
        cover, the one shown is the one the game draws last."""
        nr15 = ns.nr.get(0x15, 0)
        if not nr15 & 1 or not groups:
            return
        rec_of = {}
        for i, (k, g0) in enumerate(grec):
            g1 = grec[i + 1][1] if i + 1 < len(grec) else len(groups)
            for g in range(g0, g1):
                rec_of[g] = k
        cover = {}
        for g in range(len(groups)):
            for i in range(3):
                a = ns.attr[3 * g + i]
                if not a[3] & 0x80:
                    continue
                X = a[0] | (a[2] & 1) << 8
                Y = a[1] | (a[4] & 1) << 8
                pb = (a[3] & 0x3F) * 256
                for yy in range(16):
                    row = ns.pat[pb + yy * 16:pb + yy * 16 + 16]
                    for xx in range(16):
                        if row[xx] != 0xE3:
                            cover.setdefault(((X + xx) & 0x1FF, (Y + yy) & 0x1FF), []).append(3 * g + i)
        for px, sl in cover.items():
            if len(sl) < 2:
                continue
            shown = min(sl) if nr15 & 0x40 else max(sl)
            want = min(sl)                      # the lowest group = drawn last by the game (p_spr's order)
            recs = {rec_of[s_ // 3] for s_ in sl}
            kind = 'two records' if len(recs) > 1 else 'one record (player parts)'
            if shown // 3 != want // 3:
                c['depth: a sprite pixel shows a figure the game draws behind (%s)!' % kind] += 1
            else:
                c['depth: overlapping sprite pixels in the game\'s drawing order (%s)' % kind] += 1

    lk = {'pg0': 0, 'pg1': 0, 'stx': 0, 'sty': 0, 'psx': 0, 'psy': 0}
    sm = {'prev': None, 'seg': None, 'frames': 0}

    def pg27(name, n=1):
        a = PG27[name] - 0xE000
        pg = ns.pages[GPAGE]
        return pg[a] if n == 1 else pg[a] | pg[a + 1] << 8

    def check_smooth(on_frame):
        if not on_frame:
            return
        """Centred view, at every frame: (1, session 6) the shown player equals this verifier's own run of the camera
        filter (CamModel) on the game's updates and the frame count; (2) while the
        camera is free (its target inside the canvas area it holds) the player sits at (128, 88) on the screen to the
        pixel; plus the per-frame camera move and the player's screen position, as statistics."""
        dx, dy = ns.var(V_DX, 2), ns.var(V_DY)
        tx, ty = ns.var(0x4BF3, 2), ns.var(0x4BF5)
        pdx, pdy = pg27('PDXI', 2), pg27('PDY', 2)
        n320 = lambda v: (v + 160) % 320 - 160
        s8 = lambda v: (v + 128) % 256 - 128
        scx, scy = n320(pdx - dx), (pdy >> 8) - dy & 255
        ox, oy = n320(pdx - 128 - tx), s8((pdy >> 8) - 88 - ty)
        lox, hix, loy, hiy = (s8(pg27(k)) for k in ('LOX', 'HIX', 'LOY', 'HIY'))
        freex, freey = lox <= ox <= hix, loy <= oy <= hiy
        if on_frame and sm['prev'] is not None:
            p = sm['prev']
            if freex and p['freex'] and scx != 128:
                fail('centre: the player is not at the fixed point while the camera is free!', ('x', scx))
            if freey and p['freey'] and scy != 88:
                fail('centre: the player is not at the fixed point while the camera is free!', ('y', scy))
            if freex and freey and p['freex'] and p['freey']:
                c['centre: frames with the camera free, the player at (128, 88)'] += 1
            mvx, mvy = n320(dx - p['dx']), s8(dy - p['dy'])
            c['centre: camera move a frame |dx|+|dy| = %d' % min(abs(mvx) + abs(mvy), 9)] += 1
            c['centre: frames checked against the filter model'] += 1
        # session 6: the camera filter, run here in the same integer arithmetic (CamModel) and compared every frame
        cm_ = sm.setdefault('cm', CamModel())
        if sm.get('fresh'):                 # a view's first copy: start again (no count, no update this frame)
            cm_.reset((lk['stx'] + lk['psx']) % 320, (lk['sty'] + lk['psy']) & 255)
            sm['fresh'] = False
        else:
            cm_.fc += 1
            if sm.get('stampl', 0) != ns.var(0x4CC9):
                sm['stampl'] = ns.var(0x4CC9)
                cm_.update((lk['stx'] + lk['psx']) % 320, (lk['sty'] + lk['psy']) & 255)
        cm_.frame()
        if (pdx * 256 + pg27('PDXF'), pdy) != (cm_.px, cm_.py):
            fail('centre: the shown player differs from the filter model!', ((pdx, pg27('PDXF'), pdy), (cm_.px, cm_.py)))
            cm_.px, cm_.py = pdx * 256 + pg27('PDXF'), pdy        # follow the hook from here (one report per divergence)
        sm['prev'] = dict(dx=dx, dy=dy, pdx=pdx, pdy=pdy, pdxf=pg27('PDXF'), left=pg27('LEFT'), stamp=ns.var(0x4CC9),
                          freex=freex, freey=freey)
        c['centre: player screen x %+d' % max(-9, min(9, scx - 128))] += 0

    def check_lock():
        """At every frame (each ISR) and update: the scroll registers show the shown origin (DX, DY); every group's
        3 sprites sit at its base + (TX - DX, TY - DY): locked to the scenery the canvas shows. Off mode: no offset.
        Session 5, Centred view: a droid's or shot's group at its base + (the view its record belongs to - DX, DY);
        the player's groups at their base - the player's record + the shown player (Pd - DX, Pd - DY)."""
        sx, sy, dx, dy = sdxy()
        if centre:
            n320 = lambda v: (v + 160) % 320 - 160
            sx, sy = n320(lk['stx'] - dx), (lk['sty'] - dy + 128) % 256 - 128
            pkx = n320(pg27('PDXI', 2) - dx) - lk['psx']
            pky = ((pg27('PDY', 2) >> 8) - dy & 255) - lk['psy']
        if not (patch.smooth or getattr(patch, "centre", False)) and (sx or sy):     # session 4: Centred view implies smooth
            fail('off mode: the shown origin is not the committed one!', (sx, sy))
        if (ns.nr.get(0x16, 0) | (ns.nr.get(0x71, 0) & 1) << 8) != (dx - 32) % 320 or ns.nr.get(0x17, 0) != (dy - 32) & 255:
            fail('Layer 2 scroll is not the shown origin!', (ns.nr.get(0x16), ns.nr.get(0x71), ns.nr.get(0x17), dx, dy))
        for g in range(ns.var(0x4BDF)):
            bx, by = spos(g)
            ox, oy = (pkx, pky) if centre and lk['pg0'] <= g < lk['pg1'] else (sx, sy)
            if centre and not lk['pg0'] <= g < lk['pg1']:     # session 9: a droid's or shot's interpolation offset
                ix, iy = ip_px(g)
                ox, oy = ox + ix, oy + iy
            for i in range(3):
                a = ns.attr[3 * g + i]
                X = a[0] | (a[2] & 1) << 8
                Y = a[1] | (a[4] & 1) << 8
                if X != (bx + ox) & 0x1FF or Y != (by + oy + 16 * i) & 0x1FF or a[3] != 0xC0 | (ns.var(GPAT_ADDR + g) + i):
                    fail('sprite not locked to the scenery!', (g, i, X, Y, (bx + ox) & 0x1FF, (by + oy + 16 * i) & 0x1FF))
                    return
        c['frames locked (sprites + scroll = shown origin)'] += 1

    def check_tags(m, after_list=False):
        rows, sh, pg = m[0xAF17], model.sh, ns.pages[HPAGE]
        w = 16 if m[0xAF2D] == 1 else 32        # session 9: the columns the paste takes (x_tags / x_clr keep only those)
        for row in range(rows):
            for px in range(w):
                v = sh[(0x8080 + row * 4 + (px >> 3)) * 8 + (px & 7)]
                key = model.tagkey.get(v & 0xFFFF, ('none',))
                exp = (24 if key[0] == 'screen' else R_FACE if key[0] == 'face' else TINK8) if v & cm.INK else \
                    role_idx.get(key[1]) if key[0] == 'role' else None
                if exp is None:
                    c['tag pixels the model cannot name'] += 1
                    continue
                got = pg[TAGS - 0x4000 + px * 152 + row]
                if got != exp:
                    fail('tags differ from the model!', (m[0xAF15], m[0xAF17], px, row, exp, got, key))
                else:
                    c['tag pixels equal'] += 1

    def check_canvas(m, mo):
        tx, ty = ns.var(0x4BF3, 2), ns.var(0x4BF5)
        sh = model.sh
        n_ok = 0
        for by in range(152):
            for bx in range(256):
                v = sh[(0x8300 + by * 32 + (bx >> 3)) * 8 + (bx & 7)]
                key = model.tagkey.get(v & 0xFFFF, ('none',))
                at = mo.ov.get(0x5800 + (by >> 3) * 32 + (bx >> 3), m[0x5800 + (by >> 3) * 32 + (bx >> 3)])
                atink = (at & 7) | (8 if at & 0x40 else 0)
                if v & cm.INK:
                    exp = 24 if key[0] == 'screen' else (20 if at & 7 == 0 else atink) if key[0] == 'face' else atink
                elif key[0] == 'role':
                    exp = role_idx[key[1]]
                else:
                    c['canvas pixels the model cannot name (snapshot bytes)'] += 1
                    continue
                got = ns.canvas((tx + bx) % 320, ty + by)
                if got != exp:
                    fail('canvas differs from the model!', (bx, by, exp, got, key))
                    c['canvas differs at commit %d, row band %d' % (c['commits checked'], by // 8)] += 1
                else:
                    n_ok += 1
        c['canvas pixels equal to the model'] += n_ok
        c['commits checked'] += 1

    mpcs = model.pcs()
    cst = {'exp': None, 'steps': 0}
    c_ret = patch.syms['c_ret']

    def on_centre(pc, sim):
        """Session 4: the one-step trigger against its rule, at most one step an update, and every settled step's
        background = a full render at the same origin (no corrupt strip)."""
        m = sim.memory
        if pc == C_PRE:
            if m[0xAF2C] == 0 and m[0xAF2B] == 0:
                s8 = lambda v: v - 256 if v > 127 else v
                dx, dy = s8(m[0xAF90]), s8(m[0xAF91])
                vx, vy = s8((dx + dy) & 255), s8((dy - dx) & 255)
                x, y = m[0xAF94], m[0xAF95]
                h = 0x0A if vx > 0 and x > 128 else 0x14 if vx < 0 and x < 128 else 0
                v = 0x1E if vy > 0 and y > 88 else 0x28 if vy < 0 and y < 88 else 0
                cst['exp'] = [e for e in (h, v) if e]
                c['centre: decisions'] += 1
                for e in cst['exp']:
                    c['centre: steps %02X' % e] += 1
                if not cst['exp']:
                    c['centre: no step'] += 1
        elif pc == 0xE0FB:
            if not cst['exp']:
                fail('centre: a step the rule did not ask for!', (hex(m[0xAF2B]), m[0xAF2C], m[0xAF94], m[0xAF95]))
            elif m[0xAF2B] != cst['exp'][0] or sim.registers[0] != 1:      # A = AF2C: one step
                fail('centre: the step differs from the rule!', (hex(m[0xAF2B]), sim.registers[0], cst['exp']))
            if cst['exp']:
                cst['exp'].pop(0)
            cst['steps'] += 1
            if cst['steps'] > 2:
                fail('centre: more than one step an axis in one update!', cst['steps'])
        elif pc == 0xD5BB:
            if cst['exp']:
                fail('centre: the rule asked for a step that did not come!', cst['exp'])
            cst['exp'] = None
            cst['steps'] = 0
        elif pc == c_ret:
            bg, tab = full_render(m)
            c['centre: settled steps checked (background = a full render)'] += 1
            if bg != bytes(m[0x8300:0x9600]) or tab != bytes(m[0xB024:0xB044]):
                fail('centre: a scrolled background differs from a full render!', (m[0xAF1C], m[0xAF1D]))
            v = (m[0xAF1C], m[0xAF1D])
            cst.setdefault('views', set()).add(v)

    cpcs = {C_PRE, 0xE0FB, 0xD5BB, c_ret} if centre else set()

    def hook(pc, sim):
        if pc in cpcs:
            on_centre(pc, sim)
        if pc in mpcs:
            model.on(pc, sim)
        if pc in sites:
            event(pc, sim)
    frames, err = rzx.trace(rzx_path, mpcs | set(sites) | cpcs, hook, stop=stop)
    if centre and cst.get('views'):
        vs = cst['views']
        c['centre: distinct view origins'] = len(vs)
    c['frames'] = frames
    if err:
        fail('replay desync!', err)
    return c, dict(ex), []


def full_render(mem):
    """Session 4: a full view render (E013-E043's set-up, then BE38) on a copy of memory at the same origin (AF1C,
    AF1D) -> (the background 0x8300-0x95FF, the column table B024-B043)."""
    from skoolkit.simulator import Simulator
    m = bytearray(mem[:65536])
    m[0xAF2C:0xAF36] = m[0xAF36:0xAF40]
    m[0xB024:0xB044] = bytes([0xFF]) * 32
    m[0xAF2B] = 0
    m[0x5EFE] = m[0x5EFF] = 0
    sim = Simulator(m, {'SP': 0x5EFE, 'PC': 0xBE38})
    R, ops, n = sim.registers, sim.opcodes, 0
    while R[PC] != 0:
        ops[m[R[PC]]]()
        n += 1
        if n > 3000000:
            raise RuntimeError('full render did not return')
    return bytes(m[0x8300:0x9600]), bytes(m[0xB024:0xB044])


def unit_tests(patch, states, neg=None):
    """Not built yet (session 2): the every-site clock matrix, negatives."""
    return collections.Counter({'unit tests not built!': 1})


def auto(a, z80, name, out, say):
    """Every build with its boot check. Recordings: this verify needs the pilot's colour model ($QUAZATRON_MODEL) and
    is not the published proof (games/quazatron.md), so a run with recordings never passes."""
    say('Game      : %s' % name)
    say('Engine    : quazatron (nxc 1.5: the base is the monochrome build, Colour its colour set; scenery canvas on Layer 2)')
    ok, paths = build(z80, out, name, say)
    rzxs = list(getattr(a, 'rzx', None) or [])
    for r in rzxs:
        cc, ex, st = verify(QuazatronPatch(), r, stop=getattr(a, 'quick', None))
        say('Verify    : %s -> %s' % (os.path.basename(r), dict(cc)))
    if not rzxs:
        say('Verify    : not requested; boot evidence only (the differential proof is the pilot\'s: games/quazatron.md)')
    ok = ok and not rzxs
    say('Result    : %s' % ('PASSED' if ok else 'FAILED (no differential verify in the toolkit)' if rzxs else 'FAILED'))
    return ok


# --- droid sprites: painted by parts (our own design; pilot runs/quazatron/work/s1/paint2.py, mock-up v2) ----------
# Every figure the draw records (A320) show becomes up to 3 sprites (16 x 48, the list origin at box (8, 40)) of an
# image painted at build time. Enemy (A000 type 1-32): image 4 (t - 1) + frame, the body frame list + the type's
# number plate, coloured by the type's class (the plate's letter) and rank. Player (record byte 1 bit 7): one image per
# part list (chassis, drive, weapon, dome, second weapon), each part its own colours. Shots and blasts: one image per
# list. A region (ink-closed paper run) takes one colour; plate band ink takes the plate colour; other ink is black.
# The runtime lists at 0x9D02-0x9F91 (mirrors the game builds at start) come from the snapshot run to play in the
# simulator (keys 4, ENTER, fire); they were identical in 8 dumps of 3 recordings and 2 decks (games/quazatron.md).
STORE_BANK = 23             # pages 46.. : 46 = list -> image table, 47.. = images, 10 a page (768 bytes each)
S0 = 2 * STORE_BANK
IMG = 768
PLATE = {1: 'X9', 2: 'X8', 3: 'U9', 4: 'U8', 5: 'U7', 6: 'R8', 7: 'R7', 8: 'R6', 9: 'R5', 10: 'B7', 11: 'B6',
         12: 'B5', 13: 'L6', 14: 'L5', 15: 'D0', 16: 'L4', 17: 'L3', 18: 'B4', 19: 'B3', 20: 'S6', 21: 'L2', 22: 'B2',
         23: 'C5', 24: 'S4', 25: 'S3', 26: 'S2', 27: 'S1', 28: 'C3', 29: 'C2', 30: 'C1', 31: 'AB', 32: 'A1'}
ENEMY_FRAMES = (0x9EF1, 0x9F41, 0xA975, 0xA9C5)
PLATE_LIST = 0xDDB0
PLAYER_DOMES = (0x9EA1, 0x9EC8, 0xAE2F, 0xAE56)
DRIVES = (0xAE07, 0xAE14, 0xAE1A, 0xAE21)
SHOTS = (0x9E0D, 0x9E30, 0x9E51, 0x9E7B, 0xAA80, 0xAAA3, 0xAAC5, 0xAAE6, 0xAB07, 0xAB21)
BLASTS = (0xAA17, 0xAA35, 0xAA58, 0xABE1, 0xAC24, 0xAC6B, 0xACB5, 0xACC9, 0xACDB, 0xACF0, 0xACFC, 0xAD36, 0xAD5C,
          0xAD7F, 0xADC4, 0xADE7, 0xA78A)
CLASS = {
    'X': dict(dome=(200, 205, 215), glint=(255, 255, 255), band=(40, 50, 80), letters=(255, 255, 255), base=(120, 130, 150)),
    'U': dict(dome=(190, 140, 240), glint=(240, 220, 255), band=(50, 20, 80), letters=(255, 220, 120), base=(110, 70, 170)),
    'R': dict(dome=(240, 70, 60), glint=(255, 200, 160), band=(70, 10, 10), letters=(255, 230, 80), base=(150, 40, 40)),
    'B': dict(dome=(70, 130, 255), glint=(200, 230, 255), band=(10, 20, 80), letters=(110, 240, 255), base=(40, 70, 170)),
    'L': dict(dome=(165, 245, 160), glint=(235, 255, 225), band=(5, 55, 15), letters=(255, 255, 140), base=(15, 125, 35)),   # v3
    'D': dict(dome=(250, 150, 40), glint=(255, 230, 160), band=(80, 40, 0), letters=(255, 255, 255), base=(160, 80, 30)),
    'S': dict(dome=(240, 90, 200), glint=(255, 210, 245), band=(70, 10, 60), letters=(160, 255, 220), base=(150, 40, 120)),
    'C': dict(dome=(60, 220, 220), glint=(210, 255, 255), band=(0, 60, 70), letters=(255, 150, 80), base=(30, 130, 140)),
    'A': dict(dome=(250, 210, 60), glint=(255, 250, 200), band=(90, 60, 0), letters=(255, 80, 80), base=(170, 120, 30)),
}
PLAYER = dict(pdome=(120, 230, 255), pglint=(255, 255, 255), chassis=(245, 245, 235), marking=(255, 90, 60),
              drive=(90, 110, 160), weapon=(255, 70, 70), weapon_ink=(180, 50, 50), drive_ink=(90, 110, 160))
EFFECT = dict(shot=(255, 240, 120), blast=(255, 140, 40))


def _mix(c, k):
    return tuple(int(v + (255 - v) * k) for v in c) if k >= 0 else tuple(int(v * (1 + k)) for v in c)


def scheme(t):
    """Class = the plate letter; rank in the class (type order = strength): weaker lighter, stronger deeper."""
    s = dict(CLASS[PLATE[t][0]])
    same = sorted(k for k in PLATE if PLATE[k][0] == PLATE[t][0])
    k = same.index(t) / (len(same) - 1) if len(same) > 1 else 0.5
    s['dome'] = _mix(s['dome'], 0.3 - 0.55 * k)
    s['base'] = _mix(s['base'], 0.25 - 0.6 * k)
    s['outline'] = (0, 0, 0)
    return s


def list_parts(mem, a):
    n = mem[a]; a += 1; out = []
    for _ in range(n):
        x = mem[a] - 256 if mem[a] & 0x80 else mem[a]
        y = mem[a + 1] - 256 if mem[a + 1] & 0x80 else mem[a + 1]
        f = mem[a + 2]; h = f & 63
        out.append((x, y, 'mask' if f & 0x80 else 'set' if f & 0x40 else 'or', mem[a + 3:a + 3 + h]))
        a += 3 + h
    return out


def render(mem, a, cv, tag, dy=0):
    for pi, (x, y, op, rows) in enumerate(list_parts(mem, a)):
        for r, g in enumerate(rows):
            for b in range(8):
                gb = (g >> (7 - b)) & 1
                p = (x + b, y + r + dy)
                if op == 'mask' and gb:
                    cv[p] = (0, (tag, pi))
                elif op == 'or' and gb:
                    cv[p] = (1, (tag, pi))
                elif op == 'set':
                    cv[p] = (gb, (tag, pi))
    return cv


def regions(cv):
    paper = {p for p, (ink, t) in cv.items() if not ink}
    seen, regs = {}, []
    for p in sorted(paper, key=lambda q: (q[1], q[0])):
        if p in seen:
            continue
        st, px = [p], []
        seen[p] = len(regs)
        while st:
            q = st.pop(); px.append(q)
            for d in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                r = (q[0] + d[0], q[1] + d[1])
                if r in paper and r not in seen:
                    seen[r] = len(regs); st.append(r)
        xs = [a for a, b in px]; ys = [b for a, b in px]
        regs.append((px, (min(xs), min(ys), max(xs), max(ys))))
    return regs


def paint_enemy(mem, t, frame):
    """{(x, y): rgb}: the body frame + the plate of type t, painted by regions."""
    m = bytearray(mem)
    a = (m[0x61B0] | m[0x61B1] << 8) + 2 * t
    f = m[0x61BC] | m[0x61BD] << 8
    m[0xDDCA:0xDDD2] = m[f + 8 * m[a]:f + 8 * m[a] + 8]
    m[0xDDD5:0xDDDD] = m[f + 8 * m[a + 1]:f + 8 * m[a + 1] + 8]
    cv = {}
    render(m, frame, cv, 0)
    render(m, PLATE_LIST, cv, 1)
    s = scheme(t)
    col = {}
    regs = regions(cv)
    dome = [r for r in regs if r[1][3] <= -17]
    base = [r for r in regs if r[1][1] >= -8]
    big_d = max(dome, key=lambda r: len(r[0]))[0] if dome else None
    big_b = max(base, key=lambda r: len(r[0]))[0] if base else None
    for px, bb in regs:
        c = (s['dome'] if px is big_d else s['glint'] if bb[3] <= -17 else s['base'] if px is big_b else
             _mix(s['base'], -0.4) if bb[1] >= -8 else s['letters'])
        for p in px:
            col[p] = c
    for p, (ink, tg) in cv.items():
        if ink:
            col[p] = s['band'] if tg[0] == 1 and tg[1] >= 2 else (0, 0, 0)
    return col


def paint_part(mem, lst, kind):
    cv = render(mem, lst, {}, 0)
    col = {}
    regs = regions(cv)
    big = max(regs, key=lambda r: len(r[0]))[0] if regs else None
    for px, bb in regs:
        if kind == 'dome':
            c = PLAYER['pdome'] if len(px) >= 6 else PLAYER['pglint']
        elif kind == 'chassis':
            c = PLAYER['chassis'] if px is big else PLAYER['marking']
        elif kind in ('shot', 'blast'):
            c = EFFECT[kind]
        else:
            c = PLAYER[kind]
        for p in px:
            col[p] = c
    for p, (ink, tg) in cv.items():
        if ink:
            col[p] = PLAYER[kind + '_ink'] if kind in ('drive', 'weapon') else (0, 0, 0)
    return col


def rgb332(c):
    r, g, b = (min(7, (v * 7 + 127) // 255) for v in c)
    v = r << 5 | g << 2 | b >> 1
    return 0xE2 if v == 0xE3 else v


def image_bytes(col):
    """16 x 48, origin at (8, 40), transparent 0xE3; pixels outside the box are dropped (counted by the caller)."""
    im = bytearray([0xE3] * IMG)
    lost = 0
    for (x, y), c in col.items():
        bx, by = x + 8, y + 40
        if 0 <= bx < 16 and 0 <= by < 48:
            im[by * 16 + bx] = rgb332(c)
        else:
            lost += 1
    return bytes(im), lost


def play_memory(z80):
    """The game's memory in play: the snapshot run in the simulator with the start keys (4, ENTER, fire)."""
    from .recorder import Recorder
    from .machine import parse_inputs
    r = Recorder(z80, log=lambda *a: None)
    st = lambda k, n: r.play([(frozenset() if k == '' else parse_inputs(k), n)])
    st('', 20); st('4', 5); st('', 10); st('ENTER', 5); st('', 100); st('K:FIRE', 8); st('', 200)
    return bytes(r.m.sim.memory[:65536])


def sprite_store(mem):
    """-> ({bank: bytes}, info). Page S0: (list - 0x9C00) >> 1 -> 0-3 enemy frame, 128+ image, 255 none."""
    w = lambda a: mem[a] | mem[a + 1] << 8
    table = bytearray([255] * 8192)
    images = []
    lost = 0
    for t in range(1, 33):
        for f in ENEMY_FRAMES:
            b, l = image_bytes(paint_enemy(mem, t, f)); images.append(b); lost += l
    for i, f in enumerate(ENEMY_FRAMES):
        table[(f - 0x9C00) >> 1] = i
    kinds = [(l, 'dome') for l in PLAYER_DOMES] + [(w(a), 'chassis') for a in range(0xA403, 0xA411, 2)] + \
            [(l, 'drive') for l in DRIVES] + [(w(a), 'weapon') for a in range(0xA411, 0xA433, 2)] + \
            [(l, 'shot') for l in SHOTS] + [(l, 'blast') for l in BLASTS]
    done = {}
    for lst, kind in kinds:
        if lst in done or not 0x9C00 <= lst < 0xB000 or lst in ENEMY_FRAMES:
            continue
        b, l = image_bytes(paint_part(mem, lst, kind)); lost += l
        done[lst] = len(images)
        table[(lst - 0x9C00) >> 1] = len(images)
        images.append(b)
    if len(images) > 255:
        raise ValueError('too many sprite images')
    table[ROLETAB_OFF:ROLETAB_OFF + 192] = roletab()      # p_tags reads it with S0 at slot 6 (session 3)
    pages = [bytes(table)]
    for k in range(0, len(images), 10):
        pg = b''.join(images[k:k + 10])
        pages.append(pg + bytes(8192 - len(pg)))
    if len(pages) % 2:
        pages.append(bytes(8192))
    banks = {STORE_BANK + i // 2: pages[i] + pages[i + 1] for i in range(0, len(pages), 2)}
    return banks, {'images': len(images), 'parts': len(done), 'pixels outside the box': lost, 'pages': len(pages)}
