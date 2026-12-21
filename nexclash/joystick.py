"""Joystick to keys: an NXC option any engine can expose (shared plumbing, no game in it; docs/JOYSTICK.md).

A game with fixed keys and no Kempston read ignores a joystick in the Next's default Kempston mode. Two routes:

1. Mode (no patching): the Next turns joystick 1 into key presses itself when NextReg 0x05 selects a key mode
   (Sinclair 1 = 6-0, Sinclair 2 = 1-5, Cursor = 5-8 + 0, or, from core 3.01.10, user-defined keys). The build with
   the option on has the stub set joystick 1's mode (stub_code(), read by z80tonex.build_stub through
   z80tonex.JOYSTICK); joystick 2, the scandoubler bit and the 50 Hz bit are kept as the stub leaves them. The
   default build is unchanged: z80tonex.JOYSTICK is None for every existing build.
2. Patch: where no mode fits the game's keys, the game's own keyboard reads also read Kempston port 0x1F and clear
   the mapped key bits (active low): hook() per site, a site list and a key map per game, nothing else. R, the flags
   and every register other than the read's own come back as the original leaves them.

Option (the notes line `- Joystick: VALUE: evidence`, the NXC menu line `Joystick: ...`, off by default):
  sinclair1 | sinclair2 | cursor            route 1, a fixed mode
  keys:right=P,left=O,up=Q,down=A,fire=SPACE  route 1, user-defined keys (core 3.01.10+; older cores: unchanged)
  patch:right=P,left=O,up=Q,down=A,fire=SPACE route 2 (the engine lists the sites)
  none                                      no option (the game reads a joystick itself, or has no use for one)

Register facts and how far each is proved: FACTS. `python -m nexclash.joystick` = selfcheck() (made-up games only).
"""
import re

from .machine import KEYPOS, ROWS

# ------------------------------------------------------------------------------------------- facts
FACTS = (
    ('NR 0x05 bits 7:6 = joystick 1 mode bits 1:0, bit 3 = its bit 2; bits 5:4 + bit 1 = joystick 2; bit 2 = 60 Hz; bit 0 '
     'scandoubler', 'doc: core nextreg.txt 3.01.05 and the Next manual 3rd ed. (NextREG 05); unproved on hardware'),
    ('modes 000 Sinclair 2, 001 Kempston 1, 010 Cursor, 011 Sinclair 1, 100 Kempston 2, 101 MD 1, 110 MD 2',
     'doc: both sources agree (the manual prints the bits in column order 7, 6, 3); unproved on hardware'),
    ('mode 111 = user-defined keys from core 3.01.10 (I/O mode up to 3.01.05; I/O mode moved to NR 0x0B)',
     'doc: core changelog.md 3.01.10 "new user defined key joystick type", manual 3rd ed.; unproved on hardware'),
    ('user-defined keys: NR 0x28 = 0x80, NR 0x29 = 0 (joystick 1) or 16, then 12 bytes to NR 0x2B in MD order R L D U '
     'B C A START Y Z X MODE, each = membrane row << 3 | column, column 7 = no action; the map cannot be read back',
     'doc: manual 3rd ed. (NextREG 05, 28h, 29h, 2Bh); unproved on hardware'),
    ('membrane row n = the half-row read with address line A(8+n) low (row 0 CAPS SHIFT..V, row 7 SPACE..B), column = '
     'the bit in the port 0xFE read', 'assumed from JNext\'s matrix names ("0,0" CAPS SHIFT, "7,1" SYMBOL SHIFT); '
     'unproved on hardware'),
    ('core version: NR 0x01 bits 7:4 major, 3:0 minor; NR 0x0E sub-minor', 'doc: manual 3rd ed. (NextREG 01h, 0Eh)'),
    ('a new 50/60 Hz value reads back as the old one until the next frame: write the 50 Hz bit with the joystick bits '
     'in one read-modify-write', 'docs/NEXT_REGISTERS.md $05 (a published Next port design note)'),
    ('Kempston port 0x1F: bit 0 right, 1 left, 2 down, 3 up, 4 fire, 1 = pressed', 'hw: docs/kb/hardware.json ports'),
    ('Sinclair 1 = 6 left, 7 right, 8 down, 9 up, 0 fire; Sinclair 2 = 1 left, 2 right, 3 down, 4 up, 5 fire; Cursor = '
     '5 left, 6 down, 7 up, 8 right, 0 fire', 'doc: the Interface 2 / cursor layouts (hardware.json names the keys); the '
     'Next\'s wiring of each unproved on hardware'),
    ('a .nex has no exit: a reset returns to NextZXOS, which sets NR 0x05 from its own settings',
     'unproved on hardware (hardware test: the joystick mode after a reset)'),
)

NR_JOY = 0x05
MODES = {'sinclair2': 0, 'kempston1': 1, 'cursor': 2, 'sinclair1': 3, 'kempston2': 4, 'md1': 5, 'md2': 6, 'keys': 7}
JOY1_KEEP = 0x37                 # NR 0x05 bits that are not joystick 1's: 5:4 + 1 (joystick 2), 2 (60 Hz), 0 (scandoubler)
HZ60 = 0x04
KEYS_MIN_CORE = (3, 1, 10)       # the first core with the user-defined key joystick (core changelog)
KEMPSTON_BIT = {'right': 0, 'left': 1, 'down': 2, 'up': 3, 'fire': 4}
MD_ORDER = ('right', 'left', 'down', 'up', 'fire', 'c', 'a', 'start', 'y', 'z', 'x', 'mode')    # NR 0x2B byte order
NO_KEY = 0x07                    # column 7: no action
FIXED = {                        # the keys each fixed mode presses, by direction (FACTS: the layouts)
    'sinclair1': {'left': '6', 'right': '7', 'down': '8', 'up': '9', 'fire': '0'},
    'sinclair2': {'left': '1', 'right': '2', 'down': '3', 'up': '4', 'fire': '5'},
    'cursor': {'left': '5', 'down': '6', 'up': '7', 'right': '8', 'fire': '0'},
}
MENU = {'sinclair1': 'Joystick: Sinclair 1', 'sinclair2': 'Joystick: Sinclair 2', 'cursor': 'Joystick: Cursor',
        'keys': 'Joystick: keys', 'patch': 'Joystick: Kempston'}
NOTE_KEY = '- Joystick:'
ROUTES = ('sinclair1', 'sinclair2', 'cursor', 'keys', 'patch', 'none')


class Option(object):
    """A parsed option: route (ROUTES), keymap {direction: key name} (keys / patch; the fixed modes' own layout)."""

    def __init__(self, route, keymap=None):
        self.route, self.keymap = route, dict(keymap or FIXED.get(route, {}))

    def __repr__(self):
        return 'joystick=%s' % self.text()

    def text(self):
        if self.route in ('keys', 'patch'):
            return '%s:%s' % (self.route, ','.join('%s=%s' % (d, self.keymap[d]) for d in MD_ORDER if d in self.keymap))
        return self.route

    def menu(self):
        return MENU.get(self.route)


def parse(text):
    """'sinclair1' | 'joystick=keys:right=P,...' | 'patch:...' | 'none' -> Option. ValueError names the problem."""
    t = text.strip()
    if t.lower().startswith('joystick='):
        t = t[len('joystick='):]
    route, _, rest = t.partition(':')
    route = route.strip().lower()
    if route not in ROUTES:
        raise ValueError('joystick option %r: one of %s' % (text, '|'.join(ROUTES)))
    if route not in ('keys', 'patch'):
        if rest.strip():
            raise ValueError('joystick option %r: %s takes no key map' % (text, route))
        return Option(route)
    km = {}
    for part in rest.split(','):
        d, eq, k = part.partition('=')
        d, k = d.strip().lower(), k.strip().upper()
        if not eq or d not in (MD_ORDER if route == 'keys' else KEMPSTON_BIT):
            raise ValueError('joystick option %r: %r is not direction=KEY (%s)' % (
                text, part, ', '.join(MD_ORDER if route == 'keys' else KEMPSTON_BIT)))
        if k not in KEYPOS:
            raise ValueError('joystick option %r: %r is not a Spectrum key (%s)' % (text, k, ' '.join(KEYPOS)))
        if d in km:
            raise ValueError('joystick option %r: %s given twice' % (text, d))
        km[d] = k
    if not km:
        raise ValueError('joystick option %r: an empty key map' % text)
    return Option(route, km)


def setting(notes):
    """The notes' joystick line: -> (Option or None, evidence or problem). None, '' when the notes have no line."""
    for line in notes.splitlines():
        if line.startswith(NOTE_KEY):
            v = line[len(NOTE_KEY):].strip()
            m = re.match(r'((?:keys|patch):\S+|\S+?)(?::\s*(.*))?$', v)
            try:
                return parse(m.group(1) if m else v), ((m.group(2) or '') if m else '').strip()
            except ValueError as e:
                return None, str(e)
    return None, ''


# ------------------------------------------------------------------------------------------- route 1: the mode
def nr05_joy1(value, mode):
    """NR 0x05 with joystick 1's mode set to mode (0-7), the other bits as in value."""
    return value & JOY1_KEEP | (mode & 3) << 6 | (mode >> 2 & 1) << 3


def joy1_mode(value):
    return (value >> 6 & 3) | (value >> 3 & 1) << 2


def joy2_mode(value):
    return (value >> 4 & 3) | (value >> 1 & 1) << 2


def key_code(key):
    """NR 0x2B byte for a Spectrum key name: membrane row << 3 | column (FACTS: row numbering unproved)."""
    row, bit = KEYPOS[key]
    return ((row ^ 0xFF).bit_length() - 1) << 3 | bit


def keymap_bytes(keymap):
    """The 12 NR 0x2B bytes for a user-defined key joystick, MD order; directions not mapped = no action."""
    return bytes(key_code(keymap[d]) if d in keymap else NO_KEY for d in MD_ORDER)


def _read_nr(reg):                   # A = NextReg[reg]: LD BC,$243B / LD A,reg / OUT (C),A / INC B / IN A,(C)
    return bytes([0x01, 0x3B, 0x24, 0x3E, reg, 0xED, 0x79, 0x04, 0xED, 0x78])


def _nr(reg, val):
    return bytes([0xED, 0x91, reg, val & 0xFF])


def _rmw05(mode, force50):
    """Joystick 1's mode and, with force50, the 50 Hz bit in ONE read-modify-write (FACTS: the rate reads back old)."""
    keep = JOY1_KEEP & ~(HZ60 if force50 else 0) & 0xFF
    bits = nr05_joy1(0, mode)
    return _read_nr(NR_JOY) + bytes([0xE6, keep, 0xF6, bits, 0xED, 0x92, NR_JOY])     # AND keep / OR bits / NEXTREG 5,A


def stub_code(opt, force50=True):
    """Position-independent start-up code for z80tonex.build_stub (replaces its 50 Hz line). Fixed modes: the mode in
    NR 0x05. keys: on core 3.01.10+ the key map (NR 0x28 / 0x29 / 0x2B) and mode 111, else only the 50 Hz line (an
    older core reads 111 as I/O mode: no joystick at all). patch / none: only the 50 Hz line."""
    plain = (_read_nr(NR_JOY) + bytes([0xE6, 0xFB, 0xED, 0x92, NR_JOY])) if force50 else b''
    if opt is None or opt.route in ('patch', 'none'):
        return plain
    if opt.route != 'keys':
        return _rmw05(MODES[opt.route], force50)
    ma, mi, sub = KEYS_MIN_CORE
    body = _nr(0x28, 0x80) + _nr(0x29, 0x00) + b''.join(_nr(0x2B, v) for v in keymap_bytes(opt.keymap))
    body += _rmw05(MODES['keys'], force50)
    body += bytes([0x18, len(plain)])                                     # JR over the plain line
    gate = _read_nr(0x01) + bytes([0xFE, ma << 4 | mi])                   # CP major.minor
    sub_t = _read_nr(0x0E) + bytes([0xFE, sub])                           # CP sub-minor
    # CP mm: C = older (skip), NZ = newer (go), Z = same minor: then the sub-minor decides
    skip_to_plain = len(sub_t) + 2 + len(body)                            # from after 'JR NZ,go' to plain
    code = gate + bytes([0x38, 2 + skip_to_plain])                        # JR C,plain (over JR NZ + sub test + body)
    code += bytes([0x20, len(sub_t) + 2])                                 # JR NZ,go
    code += sub_t + bytes([0x38, len(body)])                              # JR C,plain
    return code + body + plain


class building(object):
    """`with joystick.building(opt): z80tonex.convert(...)`: the stub of every build inside sets the option (route 1);
    z80tonex.JOYSTICK is put back after it, error or not."""

    def __init__(self, opt):
        self.opt = opt

    def __enter__(self):
        from . import z80tonex
        self.was, z80tonex.JOYSTICK = z80tonex.JOYSTICK, self.opt
        return self.opt

    def __exit__(self, *exc):
        from . import z80tonex
        z80tonex.JOYSTICK = self.was
        return False


def nex_check(nex, pc_stop, opt, force50=True, user=0x45, core=(0x33, 0)):
    """Boot a build (nextboot.boot) with NR 0x05 = user (joystick 1 Kempston, scandoubler, 60 Hz) and the core version
    `core` (NR 0x01, NR 0x0E), to the game's start: -> problems (empty: joystick 1 in the option's mode, joystick 2
    and the scandoubler as the user had them, 50 Hz when forced; no option: joystick 1 as the user had it)."""
    from . import nextboot
    st = nextboot.boot(nex, pc_stop, nr={NR_JOY: user, 0x01: core[0], 0x0E: core[1]})
    v, bad = st['nr'].get(NR_JOY, user), []
    route = opt.route if opt is not None else 'none'
    want = MODES.get(route, joy1_mode(user)) if route != 'keys' or core >= (KEYS_MIN_CORE[0] << 4 | KEYS_MIN_CORE[1],
                                                                            KEYS_MIN_CORE[2]) else joy1_mode(user)
    if joy1_mode(v) != want:
        bad.append('joystick 1 mode %d at the start, %d wanted (NR 0x05 %02X)' % (joy1_mode(v), want, v))
    if joy2_mode(v) != joy2_mode(user) or (v ^ user) & 1:
        bad.append('joystick 2 or the scandoubler changed (NR 0x05 %02X from %02X)' % (v, user))
    if force50 and v & HZ60:
        bad.append('60 Hz left on (NR 0x05 %02X)' % v)
    return bad


def toggle(variant, opt, loading=None, colours=None):
    """The NAME_outputs.json "toggles" entry: variant = the build with the option (same length and layout)."""
    keys = opt.text().partition(':')[2]
    what = {'patch': 'joystick 1 (Kempston) also presses the game\'s keys %s' % keys,
            'keys': 'joystick 1 presses %s (core 3.01.10+)' % keys}.get(
        opt.route, 'joystick 1 in %s mode at the start (the game\'s keys %s)' % (
            opt.route, ' '.join('%s=%s' % kv for kv in sorted(opt.keymap.items()))))
    return {opt.menu(): {'logic': False, 'what': what, 'default': variant, 'loading': loading, 'colours': colours or {}}}


def next_keys(nr05, row, joy, keys=0x1F):
    """Model of the documented key modes for tests: the port 0xFE bits 0-4 a read of half-row(s) `row` returns with
    joystick 1's buttons `joy` (Kempston bits) and the keyboard's own bits `keys` (0 = pressed)."""
    mode = joy1_mode(nr05)
    name = {v: k for k, v in MODES.items()}[mode]
    for d, k in FIXED.get(name, {}).items():
        r, bit = KEYPOS[k]
        if joy >> KEMPSTON_BIT[d] & 1 and not (row & (r ^ 0xFF)):
            keys &= ~(1 << bit)
    return keys


# ------------------------------------------------------------------------------------------- route 2: the patch
def scan(mem, lo=0x4000, hi=0x10000, even=False):
    """Static list of keyboard-read candidates (leads: data can look like code): IN A,($FE) (even=True: any even port,
    which the ULA also answers) and IN r,(C), with the row select when the instruction before is LD A,n / XOR A /
    LD B,n / LD BC,nn. -> [{at, form, reg, port, row}]."""
    out = []
    for a in range(lo, min(hi, 65536) - 1):
        b0, b1 = mem[a], mem[a + 1]
        if b0 == 0xDB and (b1 == 0xFE or even and not b1 & 1):
            row = mem[a - 1] if a >= 2 and mem[a - 2] == 0x3E else 0x00 if a >= 1 and mem[a - 1] == 0xAF else None
            out.append({'at': a, 'form': 'in_a_n', 'reg': 'a', 'port': b1, 'row': row})
        elif b0 == 0xED and b1 & 0xC7 == 0x40 and b1 != 0x70:
            row = mem[a - 1] if a >= 2 and mem[a - 2] == 0x06 else mem[a - 1] if a >= 3 and mem[a - 3] == 0x01 else None
            out.append({'at': a, 'form': 'in_r_c', 'reg': 'bcdehl?a'[b1 >> 3 & 7], 'port': None, 'row': row})
    return out


class ReadLog(object):
    """The port-read log (lesson read-the-inputs-from-the-code): wraps a tracer with read_port; keeps {pc: rows} of
    every even-port read (the PC is the IN's own)."""

    def __init__(self, inner):
        self.inner, self.reads = inner, {}

    def read_port(self, regs, port):
        if not port & 1:
            self.reads.setdefault(regs[24], set()).add(port >> 8)
        return self.inner.read_port(regs, port)

    def write_port(self, regs, port, value, *x):
        return self.inner.write_port(regs, port, value, *x)


_BAD_OPS = ('JR', 'JP', 'CALL', 'RET', 'RST', 'DJNZ', 'HALT', 'PUSH', 'POP', 'LD A,R', 'LD R,A', 'EX (SP)', 'LD SP',
            'INC SP', 'DEC SP', 'ADD HL,SP', 'ADC HL,SP', 'SBC HL,SP', 'IN ', 'INI', 'IND', 'EI', 'DI', 'IM ')


def _dis(mem):
    from types import SimpleNamespace as NS
    from skoolkit.disassembler import Disassembler
    cfg = NS(defb_size=8, defm_size=65, defw_size=1, handle_rst=False, wrap=False, opcodes='', asm_hex=True,
             asm_lower=False, imaker=lambda a, o, b: NS(address=a, operation=o, bytes=b))
    return Disassembler(list(mem), cfg)


def _m1s(code):
    """M1 cycles (R steps) of one instruction: 2 for a CB / ED / DD / FD prefix, else 1."""
    return 2 if code[0] in (0xCB, 0xED, 0xDD, 0xFD) else 1


class Site(object):
    """One keyboard read to hook: at, form ('in_a_n' / 'in_r_c'), reg, span (the bytes replaced, >= 3: the IN and the
    instructions after it, run in the hook), orig (those bytes), m1 (their R steps), merge ('all' | 'fire' | 'none')."""

    def __init__(self, at, form, reg, orig, m1, merge='all'):
        self.at, self.form, self.reg, self.orig, self.m1, self.merge = at, form, reg, bytes(orig), m1, merge
        self.span = len(self.orig)


def site_at(mem, at, merge='all'):
    """The site whose IN is at `at`: the IN plus whole instructions after it until >= 3 bytes. ValueError when one of
    them cannot run from the hook (a jump, a return, the stack, R, interrupts, another port read)."""
    if merge not in ('all', 'fire', 'none'):
        raise ValueError('%04X: merge is all|fire|none' % at)
    b0, b1 = mem[at], mem[at + 1]
    if b0 == 0xDB and not b1 & 1:
        form, reg = 'in_a_n', 'a'
    elif b0 == 0xED and b1 & 0xC7 == 0x40 and b1 != 0x70:
        form, reg = 'in_r_c', 'bcdehl?a'[b1 >> 3 & 7]
    else:
        raise ValueError('%04X: not IN A,(even n) / IN r,(C) (%02X %02X)' % (at, b0, b1))
    d = _dis(mem)
    a, orig, m1 = at + 2, bytearray(mem[at:at + 2]), _m1s([b0])
    while len(orig) < 3:
        i = d.disassemble(a, a + 1, 'h')[0]
        op = i.operation.upper()
        if any(op.startswith(x) or (x.startswith('EX') and x in op) for x in _BAD_OPS) or 'SP' in op.split(',')[0]:
            raise ValueError('%04X: %s after the read cannot run inside the hook; choose another site' % (a, i.operation))
        orig += bytes(i.bytes)
        m1 += _m1s(i.bytes)
        a += len(i.bytes)
    return Site(at, form, reg, orig, m1, merge)


def entries(keymap, merge='all'):
    """[(half-row byte, key bit, Kempston bit)] for the merge; merge 'fire' keeps the fire entry only."""
    out = []
    for d, k in sorted(keymap.items(), key=lambda kv: KEMPSTON_BIT.get(kv[0], 9)):
        if d not in KEMPSTON_BIT or (merge == 'fire' and d != 'fire'):
            continue
        row, bit = KEYPOS[k]
        out.append((row, bit, KEMPSTON_BIT[d]))
    return out


def _merge_bits(kbit, jbit):
    """D bit kbit cleared when E bit jbit is set, in the same time whatever E holds (no branch on the joystick: a held
    direction costs no extra T-states, so the patched game runs alike with a key or the joystick):
    LD A,E / AND 1<<j / rotate j -> k / CPL / AND D / LD D,A."""
    n = (kbit - jbit) % 8
    rot = b'\x07' * n if n <= 4 else b'\x0F' * (8 - n)     # RLCA / RRCA
    return bytes([0x7B, 0xE6, 1 << jbit]) + rot + b'\x2F\xA2\x57'


def hook(site, keymap, org, ram, kempston=0x1F):
    """The hook for one site, assembled for org; ram = 6 bytes of writable hook RAM (R, value, A, HL x2, temp).
    Reads the port as the site does, reads Kempston, clears each mapped key bit whose half-row the read selects while
    its direction is held, then gives the read's register the merged value with the original's flags (IN A,(n):
    unchanged; IN r,(C): S Z P F5 F3 from the value, H = N = 0, C kept), runs the displaced instructions and sets R
    to what the original leaves at the return point. -> bytes."""
    RR, RV, RA, RHL, RT = ram, ram + 1, ram + 2, ram + 3, ram + 5
    w = lambda v: bytes([v & 255, v >> 8 & 255])
    c = bytearray()
    # R at the return point: original R_site + site.m1; here A = R_site + 4 (CALL 1, PUSH AF 1, LD A,R 2); after the
    # LD R,A: LD A,(RT) 1 + RET 1 + NOP padding.
    pad = site.span - 3
    delta = (site.m1 - 4 - 2 - pad) % 128
    c += b'\xF5\xED\x5F'                                  # PUSH AF / LD A,R
    c += b'\xC5\x4F\xE6\x80\x47\x79'                      # PUSH BC / LD C,A / AND $80 / LD B,A / LD A,C
    c += bytes([0xC6, delta, 0xE6, 0x7F]) + b'\xB0'       # ADD A,delta / AND $7F / OR B
    c += b'\x32' + w(RR) + b'\xC1\xF1'                    # LD (RR),A / POP BC / POP AF
    c += b'\xF5\xC5\xD5'                                  # PUSH AF / PUSH BC / PUSH DE
    if site.form == 'in_a_n':
        c += bytes([0x47, 0x0E, site.orig[1]])            # LD B,A / LD C,n   (the port the original reads)
    c += b'\xED\x50'                                      # IN D,(C)          keys
    c += bytes([0x0E, kempston, 0xED, 0x58])              # LD C,$1F / IN E,(C)  Kempston (B = the row select)
    c += b'\x7B\xE6\x1F\x5F'                              # LD A,E / AND $1F / LD E,A
    by_row = {}
    for row, kbit, jbit in ([] if site.merge == 'none' else entries(keymap, site.merge)):
        by_row.setdefault(row, []).append((kbit, jbit))
    for row, keys in by_row.items():                      # one row test per half-row (Sinclair 1: one for all five)
        body = b''.join(_merge_bits(kbit, jbit) for kbit, jbit in keys)
        c += bytes([0x78, 0xE6, row ^ 0xFF, 0x20, len(body)]) + body   # LD A,B / AND sel / JR NZ,next row (not read)
    c += b'\x7A\x32' + w(RV) + b'\xD1\xC1'                # LD A,D / LD (RV),A / POP DE / POP BC
    if site.form == 'in_a_n':
        c += b'\xF1\x3A' + w(RV)                          # POP AF / LD A,(RV)  (flags: the entry's)
    else:
        c += b'\xF1\x32' + w(RA)                          # POP AF / LD (RA),A
        c += b'\x22' + w(RHL)                             # LD (RHL),HL
        c += b'\xF5\xE1\x7D\xE6\x01\x67'                  # PUSH AF / POP HL / LD A,L / AND 1 / LD H,A  (H = entry C)
        c += b'\x3A' + w(RV) + b'\xB7\xF5'                # LD A,(RV) / OR A / PUSH AF  (F from the value, C = 0)
        c += b'\x7C\x21\x00\x00\x39\xB6\x77\xF1'          # LD A,H / LD HL,0 / ADD HL,SP / OR (HL) / LD (HL),A / POP AF
        c += b'\x2A' + w(RHL)                             # LD HL,(RHL)
        if site.reg != 'a':
            c += bytes([0x40 | 'bcdehl?a'.index(site.reg) << 3 | 7])   # LD r,A
            c += b'\x3A' + w(RA)                          # LD A,(RA)
    c += site.orig[2:]                                    # the displaced instructions
    c += b'\x32' + w(RT) + b'\x3A' + w(RR) + b'\xED\x4F\x3A' + w(RT) + b'\xC9'   # R out / RET
    return bytes(c)


def site_bytes(site, org):
    """CALL org, then NOPs to the end of the span (their R steps are counted in hook())."""
    return b'\xCD' + bytes([org & 255, org >> 8]) + b'\x00' * (site.span - 3)


def apply(mem, sites, keymap, org, ram):
    """Write each site's hook from org on (one after another) and its CALL into mem (a flat 64K list or bytearray).
    Refuses a site whose bytes are not the original's. -> {site.at: hook address}; the hooks end at max + its length
    (hook_span() gives the range for missing_sites)."""
    at, out = org, {}
    for s in sites:
        if s.merge == 'none':
            continue
        if bytes(mem[s.at:s.at + s.span]) != s.orig:
            raise ValueError('%04X: the bytes are not the original\'s' % s.at)
        h = hook(s, keymap, at, ram)
        mem[at:at + len(h)] = list(h) if isinstance(mem, list) else h
        sb = site_bytes(s, at)
        mem[s.at:s.at + s.span] = list(sb) if isinstance(mem, list) else sb
        out[s.at] = at
        at += len(h)
    return out


def snap_view(snap, bank=None):
    """A flat 64K list of a z80tonex snapshot: banks 5 and 2 at 0x4000 / 0x8000, at 0xC000 `bank` (None: the bank paged
    in the snapshot; 48K: its third 16K)."""
    top = bank if bank is not None else (snap.port7ffd & 7) if snap.is128 else 0
    return [0] * 0x4000 + list(snap.banks[5]) + list(snap.banks[2]) + list(snap.banks[top])


def apply_snap(snap, sites, keymap, org, ram):
    """apply() on a snapshot's banks (z80tonex.Z80Snapshot, or anything with banks / is128 / port7ffd, e.g. in a convert()
    patch's apply(snap)). sites = [(bank or None, Site)]: bank = the 16K bank a site at 0xC000+ sits in (None: the one
    paged in the snapshot; 0x4000-0xBFFF: banks 5 / 2). ram = one address, or {site.at: address} so that a read the
    interrupt handler makes has hook RAM of its own (a hook does not DI). 128K: the hooks must sit at 0x4000-0xBFFF (paged
    at every site); a 48K snapshot takes any org. -> {site.at: hook address}"""
    if snap.is128 and not 0x4000 <= org < 0xC000:
        raise ValueError('%04X: 128K hooks go at 0x4000-0xBFFF (banks 5 / 2, paged at every site)' % org)
    at, out = org, {}
    for bank, s in sites:
        mem = snap_view(snap, bank)
        r = ram.get(s.at) if isinstance(ram, dict) else ram
        if r is None:
            raise ValueError('%04X: no hook RAM given' % s.at)
        done = apply(mem, [s], keymap, at, r)
        if not done:
            continue
        out.update(done)
        at += len(hook(s, keymap, at, r))
        top = bank if bank is not None else (snap.port7ffd & 7) if snap.is128 else 0
        if top in (2, 5) and s.at >= 0xC000:
            raise ValueError('%04X: bank %d at 0xC000; give the site at its 0x4000-0xBFFF address' % (s.at, top))
        for b, lo in ((top, 0xC000), (5, 0x4000), (2, 0x8000)):          # the fixed banks last: they win
            snap.banks[b] = bytes(mem[lo:lo + 0x4000])
    if at > (0xC000 if snap.is128 else 0x10000):
        raise ValueError('hooks from %04X run to %04X: past the fixed banks' % (org, at))
    for r in (set(ram.values()) if isinstance(ram, dict) else {ram}):
        if r < at and org < r + 6:
            raise ValueError('hook RAM %04X-%04X lies inside the hooks %04X-%04X' % (r, r + 5, org, at - 1))
    return out


def missing_sites(candidates, sites, keymap, reads=None, hooks=(0, 0)):
    """Sites the list leaves out: static candidates (scan()) not listed, and, from a port-read log ({pc: rows}),
    reads of a mapped half-row from a PC no site covers (hooks = (lo, hi): the hooks' own reads). -> ['%04X: why']."""
    listed = {s.at for s in sites} | set(range(*hooks))
    rows = {r for r, _k, _j in entries(keymap)}
    bad = ['%04X: %s read not in the site list (static scan)' % (c['at'], c['form']) for c in candidates
           if c['at'] not in listed]
    for pc, rs in sorted((reads or {}).items()):
        if pc not in listed and any(not (sel & (r ^ 0xFF)) for sel in rs for r in rows):
            bad.append('%04X: reads a mapped half-row and is not hooked (port-read log)' % pc)
    return bad


# ------------------------------------------------------------------------------------------- trial on a snapshot
def _pass_frame(m, held, pass_pc, digest, log):
    """machine.Machine.frame with digest(m) appended to log at every arrival at pass_pc (the game's own loop point)."""
    from .machine import PC, T, IFF
    m.held, m.ins = held, []
    regs = m.sim.registers

    def after(fc, pc, t0):
        if regs[PC] == pass_pc:
            log.append(digest(m))
    pc = regs[PC]
    while regs[T] < m.frame_t:
        pc = m.sim.exec_frame(100, None, after)
    regs[T] = 0
    if regs[IFF]:
        mem = m.sim.memory
        if mem[pc] == 0x76:
            regs[PC] = (regs[PC] + 1) % 65536
        m.sim.accept_interrupt(regs, mem, 0)


def trial(path, opt, sites, org, ram, start='', pass_pc=None, split=None, frames=200, truth=None, out=None):
    """A route-2 patch tried on a real snapshot in the shared machine (machine.Machine), against the original, at the
    game's own loop point pass_pc (the notes' `Pace pass`): the hooks add time, so states are compared pass by pass, not
    frame by frame. Both run the start schedule (`Pace start`, simrun.parse_keys) to frame `split`; each case then runs
    `frames` frames from that state. truth = the game's own key map {direction: key} from its notes (default: the
    option's); the patch's joystick must equal truth's key in the patched game (an option that maps a direction to
    another key fails):
      key = joystick: the patch holding truth's key for a direction = the patch holding that Kempston direction;
      reaches:        that direction changes the game (only where the original's key changes it in the window);
      ignored:        the original with the Kempston direction = with nothing (a note when not: it reads Kempston);
      timing (note):  original vs patch with no input (the hooks add time; a game that reads R as a random number
                      or times itself from the interrupt drifts, as it would on the machine).
    Compared at each pass: every RAM byte but the hook bytes, the site bytes and the stack below SP (the hooks push
    there), and the registers but R, T and PC (a HALT's length moves R). sites = [(bank or None, at, merge)].
    -> (problems, report lines)"""
    from .machine import Machine
    from .simrun import parse_keys, held_at
    from .z80tonex import load_snapshot
    s = load_snapshot(path)
    view = {}
    placed = []
    for bank, at, merge in sites:
        view.setdefault(bank, snap_view(s, bank))
        placed.append((bank, site_at(view[bank], at, merge)))
    hooks = apply_snap(s, placed, opt.keymap, org, ram)
    end = org + sum(len(hook(st, opt.keymap, hooks[st.at], ram.get(st.at) if isinstance(ram, dict) else ram))
                    for _b, st in placed if st.at in hooks)
    rams = set(ram.values()) if isinstance(ram, dict) else {ram}
    skip = set(range(org, end)) | {r + i for r in rams for i in range(6)} | {
        st.at + i for _b, st in placed for i in range(st.span)}
    mo, mp = Machine(path), Machine(path)
    is128 = mo.is128
    if is128:
        for b in range(8):
            mp.sim.memory.banks[b][:] = s.banks[b]
    else:
        mp.sim.memory[0x4000:0x10000] = list(s.banks[5]) + list(s.banks[2]) + list(s.banks[0])
    sk_banks = {}                          # 128K: (bank, offset) of each skipped address in the fixed banks
    for a in skip:
        if 0x4000 <= a < 0xC000:
            sk_banks[(5 if a < 0x8000 else 2, a & 0x3FFF)] = True
    top = (s.port7ffd & 7) if is128 else 0
    for b, st in placed:
        if st.at >= 0xC000:
            for i in range(st.span):
                sk_banks[(top if b is None else b, (st.at & 0x3FFF) + i)] = True

    def digest(m):
        r = m.sim.registers
        sp = r[12]
        if is128:
            parts = []
            for b in range(8):
                d = bytearray(m.sim.memory.banks[b])
                for (bb, o) in sk_banks:
                    if bb == b:
                        d[o] = 0
                parts.append(bytes(d))
            mem = parts
            for b, base in ((5, 0x4000), (2, 0x8000)):
                if base <= sp < base + 0x4000:
                    d = bytearray(mem[b])
                    d[0:sp - base] = bytes(sp - base)
                    mem[b] = bytes(d)
            mem = b''.join(mem)
        else:
            d = bytearray(m.sim.memory[0x4000:0x10000])
            for a in skip:
                if a >= 0x4000:
                    d[a - 0x4000] = 0
            lo = max(0x4000, sp - 0x100)
            d[lo - 0x4000:sp - 0x4000] = bytes(sp - lo)
            mem = bytes(d)
        import hashlib
        return hashlib.sha1(mem + bytes(v & 255 for i, v in enumerate(r[:25]) if i not in (15, 24))).hexdigest()

    sched = parse_keys(start)
    for f in range(split or 0):
        h = frozenset(held_at(sched, f))
        mo.frame(h)
        mp.frame(h)
    so, sp_ = mo.save(), mp.save()

    def go(sa, ha, sb, hb):
        """-> (passes compared, first differing pass or None): mo from state sa holding ha, mp from sb holding hb."""
        mo.load(sa)
        mp.load(sb)
        la, lb = [], []
        for _f in range(frames):
            _pass_frame(mo, frozenset(ha), pass_pc, digest, la)
            _pass_frame(mp, frozenset(hb), pass_pc, digest, lb)
        n = min(len(la), len(lb))
        return n, next((i for i in range(n) if la[i] != lb[i]), None)

    bad, lines = [], []

    def say(ok, label, n, first, why=None):
        lines.append('%-4s %-46s %d passes, %s' % (ok, label, n, 'all identical' if first is None else
                                                    'differ from pass %d' % first))
        if ok == 'FAIL':
            bad.append('%s: %s' % (label, why))
    n, first = go(so, (), sp_, ())
    say('note', 'timing: original vs patch, no input', n, first)
    for d, k in sorted((truth or opt.keymap).items(), key=lambda kv: KEMPSTON_BIT.get(kv[0], 9)):
        if d not in KEMPSTON_BIT:
            continue
        kj = 'K:' + d.upper()
        n, first = go(sp_, (k,), sp_, (kj,))
        say('OK' if n and first is None else 'FAIL', 'patch: key %s = Kempston %s' % (k, d), n, first,
            'no pass reached' if not n else 'the joystick is not the key from pass %s' % first)
        n, f_used = go(so, (k,), so, ())
        if f_used is None:
            say('note', 'original: key %s changes nothing here' % k, n, f_used)
            continue
        n, first = go(sp_, (kj,), sp_, ())
        say('OK' if first is not None else 'FAIL', 'patch: Kempston %s reaches the game' % d, n, first,
            'Kempston %s changed nothing (key %s does)' % (d, k))
        n, first = go(so, (kj,), so, ())
        say('OK' if first is None else 'note', 'original: Kempston %s ignored' % d, n, first)
    if out:
        lines.insert(0, out)
    return bad, lines


# ------------------------------------------------------------------------------------------- selfcheck
class _Ports(object):
    """Made-up machine ports: port 0xFE = the keyboard (held key names) through the Next's documented key mode from
    nr05 (next_keys), port 0x1F = joystick 1 when it is in Kempston mode (else 0: unproved, the test's choice)."""

    def __init__(self, held=(), joy=0, nr05=0x40):
        self.held, self.joy, self.nr05 = set(held), joy, nr05

    def read_port(self, regs, port):
        if not port & 1:
            row, keys = port >> 8, 0x1F
            for k in self.held:
                r, bit = KEYPOS[k]
                if not row & (r ^ 0xFF):
                    keys &= ~(1 << bit)
            return 0xE0 | next_keys(self.nr05, row, self.joy, keys)
        if port & 0xFF == 0x1F:
            return self.joy if joy1_mode(self.nr05) == MODES['kempston1'] else 0
        return 0xFF

    def write_port(self, regs, port, value, *x):
        pass


def _run(mem, pc, ports, stop, regs=None, limit=20000):
    from skoolkit.simulator import Simulator
    sim = Simulator(list(mem), {'PC': pc, 'SP': 0xF000, **(regs or {})})
    log = ReadLog(ports)
    sim.set_tracer(log)
    R, m, ops, n = sim.registers, sim.memory, sim.opcodes, 0
    while R[24] != stop:
        ops[m[R[24]]]()
        n += 1
        if n > limit:
            raise RuntimeError('made-up game never reached %04X' % stop)
    return sim, log.reads


GAME_A = 0x8000      # Sinclair keys: reads 6-0, stores the keys held (bit set = held) at 0x9000
_A = bytes([0x3E, 0xEF, 0xDB, 0xFE, 0x2F, 0xE6, 0x1F, 0x32, 0x00, 0x90, 0x00])
GAME_B = 0x8000      # QAOP + SPACE, both read forms, an any-key read, R and the flags stored
_B = bytes([
    0x3E, 0xFB, 0xDB, 0xFE, 0x2F, 0xE6, 0x01, 0x32, 0x00, 0x90,          # 8000 Q:     LD A,$FB / IN A,($FE) / CPL ...
    0x37, 0x01, 0xFE, 0xFD, 0xED, 0x58, 0x7B, 0xF5, 0xE1, 0x22, 0x08, 0x90,   # 800A A: SCF / LD BC,$FDFE / IN E,(C) / LD A,E / PUSH AF / POP HL / LD (9008),HL
    0x7B, 0x2F, 0xE6, 0x01, 0x32, 0x01, 0x90,                            # 8016        LD A,E / CPL / AND 1 / LD (9001),A
    0x3E, 0xDF, 0xDB, 0xFE, 0x2F, 0xE6, 0x03, 0x32, 0x02, 0x90,          # 801D O P
    0x3E, 0x7F, 0xDB, 0xFE, 0x1F, 0x3F, 0x9F, 0x32, 0x03, 0x90,          # 8027 SPACE: RRA / CCF / SBC A,A
    0xAF, 0xDB, 0xFE, 0x2F, 0xE6, 0x1F, 0x32, 0x04, 0x90,                # 8031 any key: XOR A / IN A,($FE) / CPL
    0xED, 0x5F, 0x32, 0x05, 0x90, 0xF5, 0xE1, 0x22, 0x06, 0x90,          # 803A LD A,R / LD (9005),A / PUSH AF / POP HL
    0x00])                                                               # 8044 stop
B_SITES = (0x8002, 0x800E, 0x801F, 0x8029, 0x8032)
B_STOP = 0x8044
HOOKS, HRAM = 0xA000, 0xB000
QAOP = 'patch:right=P,left=O,up=Q,down=A,fire=SPACE'


def _game(code, at=0x8000):
    mem = [0] * 65536
    mem[at:at + len(code)] = list(code)
    return mem


def _state(sim, lo=0x9000, hi=0x9010):
    R = sim.registers
    return [R[i] for i in (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 14, 15)] + list(sim.memory[lo:hi])


def _boot(code, nr):
    """Run stub code on a NextReg model (ports 0x243B / 0x253B, NEXTREG). -> NextRegs after it and the writes."""
    from skoolkit.simulator import Simulator
    st, log = dict(nr), []

    class P(object):
        sel = 0

        def read_port(s, regs, port):
            return st.get(s.sel, 0) if port == 0x253B else 0xFF

        def write_port(s, regs, port, v, *x):
            if port == 0x243B:
                s.sel = v
            elif port == 0x253B:
                st[s.sel] = v
                log.append((s.sel, v))
    mem = [0] * 65536
    body = bytes(code) + b'\x76'
    mem[0xC000:0xC000 + len(body)] = list(body)
    sim = Simulator(mem, {'PC': 0xC000, 'SP': 0xDFFE})
    sim.set_tracer(P())
    R, ed = sim.registers, sim.after_ED
    from skoolkit.simulator import R2

    def nn():
        p = R[24]
        st[mem[p + 2]] = mem[p + 3]
        log.append((mem[p + 2], mem[p + 3]))
        R[15] = R2[R[15]]
        R[24] = p + 4

    def na():
        p = R[24]
        st[mem[p + 2]] = R[0]
        log.append((mem[p + 2], R[0]))
        R[15] = R2[R[15]]
        R[24] = p + 3
    ed[0x91], ed[0x92] = nn, na
    n = 0
    while sim.memory[R[24]] != 0x76:
        sim.opcodes[sim.memory[R[24]]]()
        n += 1
        if n > 5000:
            raise RuntimeError('stub code never ended')
    return st, log


def _build_check():
    """Game A as a 48K .z80 through z80tonex.convert, without and with the option: the same length, the bytes apart only
    in the stub's bank, the default unchanged by the module, each boot (nex_check) as wanted. -> problems."""
    import os
    import tempfile
    from skoolkit.snapshot import write_snapshot
    from . import z80tonex
    bad = []
    with tempfile.TemporaryDirectory() as d:
        ram = [0] * 49152
        ram[GAME_A - 0x4000:GAME_A - 0x4000 + len(_A) + 2] = list(_A) + [0x18, 0xFE]      # ... JR $ (the start: GAME_A)
        z = os.path.join(d, 'a.z80')
        write_snapshot(z, ram, ('pc=%d' % GAME_A, 'sp=65000'), ('iff=0',), '48K')
        plain, joy = os.path.join(d, 'a.nex'), os.path.join(d, 'a_joystick.nex')
        z80tonex.convert(z, plain, None, True, quiet=True)
        with building(parse('sinclair1')):
            z80tonex.convert(z, joy, None, True, quiet=True)
        if z80tonex.JOYSTICK is not None:
            bad.append('building() left z80tonex.JOYSTICK set')
        again = os.path.join(d, 'b.nex')
        z80tonex.convert(z, again, None, True, quiet=True)
        p, j, a = (open(f, 'rb').read() for f in (plain, joy, again))
        diff = [i for i in range(min(len(p), len(j))) if p[i] != j[i]]
        if p != a:
            bad.append('the default build changed after a joystick build')
        if len(p) != len(j) or not diff or diff[-1] - diff[0] >= 16384:
            bad.append('joystick build: length %d / %d, %d bytes apart over %d' % (
                len(p), len(j), len(diff), diff[-1] - diff[0] + 1 if diff else 0))
        bad += ['default build: ' + x for x in nex_check(plain, GAME_A, None)]
        bad += ['joystick build: ' + x for x in nex_check(joy, GAME_A, parse('sinclair1'))]
        if not nex_check(plain, GAME_A, parse('sinclair1')):
            bad.append('negative missed: nex_check passed the default build as a joystick build')
    return bad


def _trial_check():
    """trial() on made-up game B as a looping 48K snapshot (EI / HALT, then B's reads; pass point = B's start): the QAOP
    patch passes against the QAOP key map, an option that sends up to W fails it, and 128K org rules hold. -> problems"""
    import os
    import tempfile
    from skoolkit.snapshot import write_snapshot
    bad = []
    with tempfile.TemporaryDirectory() as d:
        ram = [0] * 49152
        loop = bytes([0xFB, 0x76]) + _B[:-1] + bytes([0x18, (0x7FFE - (GAME_B + len(_B) - 1 + 2)) & 0xFF])
        ram[0x7FFE - 0x4000:0x7FFE - 0x4000 + len(loop)] = list(loop)
        ram[0x20FF:0x2101] = [0x00, 0x62]                    # IM 2, I = 0x60: the vector 0x60FF -> 0x6200 EI / RETI
        ram[0x2200:0x2203] = [0xFB, 0xED, 0x4D]              # (the ROM's IM 1 routine reads the keyboard: a site)
        z = os.path.join(d, 'b.z80')
        write_snapshot(z, ram, ('pc=%d' % 0x7FFE, 'sp=65000', 'i=96'), ('iff=1', 'im=2'), '48K')
        sites = [(None, a, 'all') for a in B_SITES]
        po = parse(QAOP)
        b1, lines = trial(z, po, sites, HOOKS, HRAM, '', GAME_B, 4, 12, po.keymap)
        if b1 or sum(x.startswith('OK') for x in lines) != 15:
            bad.append('trial on made-up game B: %s' % (b1 or lines)[:3])
        b2, _ = trial(z, parse(QAOP.replace('up=Q', 'up=W')), sites, HOOKS, HRAM, '', GAME_B, 4, 12, po.keymap)
        if not any(x.startswith('patch: key Q = Kempston up') for x in b2):
            bad.append('negative missed: trial passed an option that sends up to W (%s)' % b2[:2])
    from types import SimpleNamespace as NS
    try:
        apply_snap(NS(is128=True, port7ffd=0, banks={b: bytes(16384) for b in range(8)}), [], {}, 0xC000, 0xB000)
        bad.append('apply_snap took 128K hooks at 0xC000')
    except ValueError:
        pass
    return bad


def selfcheck():
    bad = []
    want = lambda ok, why: ok or bad.append(why)
    # parsing, notes, menu
    o = parse('joystick=keys:right=P,left=O,up=Q,down=A,fire=SPACE')
    want(o.route == 'keys' and o.keymap['fire'] == 'SPACE' and o.text().startswith('keys:right=P'), 'keys option read wrong')
    want(parse('sinclair1').keymap['right'] == '7', 'sinclair1 layout wrong')
    for t in ('sinclair3', 'keys:', 'patch:right=PP', 'patch:start=P', 'cursor:right=P', 'patch:up=Q,up=W'):
        try:
            parse(t)
            bad.append('bad option %r accepted' % t)
        except ValueError:
            pass
    want(setting('- Joystick: sinclair1: the game reads 6-0 only')[0].route == 'sinclair1' and
         setting('- Joystick: patch:up=Q,fire=M: no 0x1F read')[0].keymap == {'up': 'Q', 'fire': 'M'} and
         setting('x') == (None, '') and setting('- Joystick: maybe')[0] is None, 'notes line read wrong')
    want(all(m and len(m) <= 25 for m in MENU.values()), 'menu line too long')
    t = toggle('x_joystick.nex', parse('sinclair1'))
    want(list(t) == ['Joystick: Sinclair 1'] and t['Joystick: Sinclair 1']['logic'] is False, 'toggle entry wrong')
    # NR 0x05 layout and the key codes
    want(nr05_joy1(0x45, 3) == 0xC5 and joy1_mode(0xC5) == 3 and joy2_mode(0xC5) == 0, 'NR 0x05 joystick 1 bits wrong')
    want(nr05_joy1(0x00, 4) == 0x08 and joy1_mode(0x08) == 4 and nr05_joy1(0x3F, 0) == 0x37, 'NR 0x05 mode bit 2 wrong')
    want(key_code('SHIFT') == 0x00 and key_code('SYM') == 0x39 and key_code('P') == 0x28, 'key codes wrong')
    want(keymap_bytes({'right': 'P'})[0] == 0x28 and keymap_bytes({'right': 'P'})[1:] == bytes([NO_KEY]) * 11,
         'key map bytes wrong')
    # route 1: the stub sets joystick 1, keeps joystick 2 / scandoubler, clears 60 Hz in the same write
    user = nr05_joy1(0x10 | HZ60 | 1, MODES['kempston1'])          # joystick 2 = cursor-ish bits, 60 Hz, scandoubler
    for name in ('sinclair1', 'sinclair2', 'cursor'):
        st, log = _boot(stub_code(parse(name)), {NR_JOY: user})
        v = st[NR_JOY]
        want(joy1_mode(v) == MODES[name] and joy2_mode(v) == joy2_mode(user) and v & 1 and not v & HZ60 and
             [r for r, _ in log] == [NR_JOY], '%s: NR 0x05 after the stub %02X' % (name, v))
    st, _ = _boot(stub_code(parse('sinclair1'), force50=False), {NR_JOY: user})
    want(st[NR_JOY] & HZ60, 'allow-60hz build: the joystick write cleared 60 Hz')
    st, _ = _boot(stub_code(None), {NR_JOY: user})
    want(st[NR_JOY] == user & ~HZ60, 'no option: not the plain 50 Hz line')
    ko = parse('keys:right=P,left=O,up=Q,down=A,fire=SPACE')
    for core, on in (((0x31, 10), True), ((0x31, 9), False), ((0x30, 99), False), ((0x32, 0), True), ((0x31, 5), False)):
        st, log = _boot(stub_code(ko), {NR_JOY: user, 0x01: core[0], 0x0E: core[1]})
        maps = [v for r, v in log if r == 0x2B]
        want((joy1_mode(st[NR_JOY]) == 7) == on and (maps == list(keymap_bytes(ko.keymap))) == on and
             not st[NR_JOY] & HZ60 and joy2_mode(st[NR_JOY]) == joy2_mode(user),
             'keys on core %02X.%d: mode %d, %d map bytes' % (core[0], core[1], joy1_mode(st[NR_JOY]), len(maps)))
    # made-up game A (Sinclair keys): joystick right reaches the game's key result through the mode
    st, _ = _boot(stub_code(parse('sinclair1')), {NR_JOY: user})
    ga = _game(_A)
    sim, _ = _run(ga, GAME_A, _Ports(joy=1, nr05=st[NR_JOY]), GAME_A + 10)
    want(sim.memory[0x9000] == 0x08, 'game A: joystick right with the option is not key 7 (%02X)' % sim.memory[0x9000])
    sim, _ = _run(ga, GAME_A, _Ports(joy=1, nr05=user), GAME_A + 10)
    want(sim.memory[0x9000] == 0, 'game A: joystick right reached the game without the option')
    neg = bytearray(stub_code(parse('sinclair1')))                   # negative: the mode written to joystick 2's bits
    neg[neg.index(0xF6) + 1] = 0x30
    st2, _ = _boot(bytes(neg), {NR_JOY: user})
    sim, _ = _run(ga, GAME_A, _Ports(joy=1, nr05=st2[NR_JOY]), GAME_A + 10)
    want(sim.memory[0x9000] == 0, 'negative missed: a mode in joystick 2\'s bits still reached game A')
    bad += _build_check()
    bad += _trial_check()
    # made-up game B (QAOP via the patch)
    po = parse(QAOP)
    gb = _game(_B)
    cand = [c for c in scan(gb, 0x8000, 0x8050)]
    want([c['at'] for c in cand] == list(B_SITES), 'scan found %s' % ['%04X' % c['at'] for c in cand])
    sites = [site_at(gb, a, 'all') for a in B_SITES]
    pb = list(gb)
    apply(pb, sites, po.keymap, HOOKS, HRAM)
    base, _ = _run(gb, GAME_B, _Ports(), B_STOP)
    for held, joy in (((), 0), (('Q',), 0), (('SPACE', 'O'), 0), (('A',), 0)):
        o_, _ = _run(gb, GAME_B, _Ports(held, joy), B_STOP)
        p_, _ = _run(pb, GAME_B, _Ports(held, joy), B_STOP)
        want(_state(o_) == _state(p_) and o_.memory[0x9000:0x9010] == p_.memory[0x9000:0x9010],
             'game B: keys %s, no joystick: the patched game differs (registers, R, flags or results)' % (held,))
    for jd, addr, val in (('up', 0x9000, 1), ('down', 0x9001, 1), ('left', 0x9002, 2), ('right', 0x9002, 1),
                          ('fire', 0x9003, 0xFF), ('fire', 0x9004, 0x01)):
        p_, _ = _run(pb, GAME_B, _Ports((), 1 << KEMPSTON_BIT[jd]), B_STOP)
        o_, _ = _run(gb, GAME_B, _Ports((), 1 << KEMPSTON_BIT[jd]), B_STOP)
        want(p_.memory[addr] == val and o_.memory[addr] != val,
             'game B: joystick %s does not reach the key result at %04X (%02X)' % (jd, addr, p_.memory[addr]))
        want(p_.registers[15] == o_.registers[15], 'game B: joystick %s: R differs' % jd)
    # flags of IN r,(C) with the carry set before it (0x9008: F after the read and LD A,E)
    p_, _ = _run(pb, GAME_B, _Ports((), 1 << KEMPSTON_BIT['down']), B_STOP)
    q_, _ = _run(gb, GAME_B, _Ports(('A',)), B_STOP)
    want(p_.memory[0x9008:0x900A] == q_.memory[0x9008:0x900A],
         'game B: IN E,(C) flags with joystick down differ from the key A held')
    # negatives: a merge into the wrong bit; a missing site; R one off
    wrong = dict(po.keymap, up='W')
    pw = list(gb)
    apply(pw, sites, wrong, HOOKS, HRAM)
    p_, _ = _run(pw, GAME_B, _Ports((), 1 << KEMPSTON_BIT['up']), B_STOP)
    want(p_.memory[0x9000] != 1, 'negative missed: up merged into W still read as Q')
    short = [s for s in sites if s.at != 0x801F]
    pm = list(gb)
    apply(pm, short, po.keymap, HOOKS, HRAM)
    _, reads = _run(pm, GAME_B, _Ports(), B_STOP)
    miss = missing_sites(cand, short, po.keymap, reads, (HOOKS, HRAM))
    want(any(m.startswith('801F') and 'static' in m for m in miss) and any(m.startswith('801F') and 'log' in m for m in miss),
         'negative missed: the O/P site left out was not reported (%s)' % miss)
    want(not missing_sites(cand, sites, po.keymap, _run(pb, GAME_B, _Ports(), B_STOP)[1], (HOOKS, HRAM)),
         'full site list reported missing')
    pr = list(pb)
    h = hook(sites[0], po.keymap, HOOKS, HRAM)
    k = h.index(0xC6) + 1
    pr[HOOKS + k] = (pr[HOOKS + k] + 1) & 0x7F
    p_, _ = _run(pr, GAME_B, _Ports(), B_STOP)
    want(p_.registers[15] != base.registers[15] or p_.memory[0x9005] != base.memory[0x9005],
         'negative missed: R one off at a site')
    try:
        site_at(_game(bytes([0xDB, 0xFE, 0x18, 0x00])), 0x8000)
        bad.append('a site followed by JR accepted')
    except ValueError:
        pass
    return bad


def sites_report(path):
    """`python -m nexclash.joystick sites SNAPSHOT`: the static keyboard-read candidates in every bank (scan()), Kempston
    reads (IN A,($1F) / LD C,$1F before IN r,(C)), and which half-rows the LD-before reads name. Leads: confirm with the
    port-read log (discover's ports_read, or ReadLog on a run). -> lines."""
    from .z80tonex import load_snapshot
    s = load_snapshot(path)
    banks = ({5: 0x4000, 2: 0x8000, **{b: 0xC000 for b in (0, 1, 3, 4, 6, 7)}} if s.is128 else {None: 0x4000})
    out, rows, kemp = [], {}, []
    for b, base in banks.items():
        data = s.banks[b] if s.is128 else bytes(s.read(a) for a in range(0x4000, 0x10000))
        mem = [0] * base + list(data) + [0] * (65536 - base - len(data))
        for a in range(base, base + len(data) - 1):
            if mem[a] == 0xDB and mem[a + 1] == 0x1F or (mem[a] == 0x0E and mem[a + 1] == 0x1F and mem[a + 2] == 0xED):
                kemp.append('%s%04X' % ('' if b is None else 'bank %d ' % b, a))
        for c in scan(mem, base, base + len(data)):
            where = '%s%04X' % ('' if b is None else 'bank %d ' % b, c['at'])
            keys = ' '.join(k for r, ks in ROWS.items() if c['row'] is not None and not c['row'] & (r ^ 0xFF) for k in ks)
            table = 0x7E in (mem[c['at'] - 1], mem[c['at'] - 2])          # LD A,(HL) [INC HL] before: a key table
            out.append('  %-12s %-6s %s' % (where, c['form'], 'all rows (any key)' if c['row'] == 0 else
                                            'row %02X: %s' % (c['row'], keys or 'none') if c['row'] is not None else
                                            'row from a key table at (HL): read the table' if table else 'row from a register'))
            if c['row'] is not None:
                rows[c['row']] = rows.get(c['row'], 0) + 1
    head = ['%s: %d keyboard-read candidates%s' % (path, len(out), ' (128K, every bank)' if s.is128 else ''),
            'Kempston reads: %s' % (', '.join(kemp) or 'none found (no IN A,($1F), no LD C,$1F; IN r,(C))')]
    for name, ks in FIXED.items():
        r = {KEYPOS[k][0] for k in ks.values()}
        if r and all(x in rows for x in r):
            head.append('the mode %s\'s half-row(s) %s are read (a menu may read them too): check its keys against the '
                        'game\'s key table' % (
                name, ' '.join('%02X' % x for x in sorted(r))))
    return head + out


def _notes_value(notes, key):
    for line in notes.splitlines():
        if line.startswith('- %s:' % key):
            return line.split(':', 1)[1].strip()
    return None


def trial_main(argv):
    """`python -m nexclash.joystick trial SNAPSHOT NOTES.md --sites [BANK:]ADDR[:MERGE],... --org ADDR --ram ADDR
    [--split N] [--frames N] [--option OPT]`: trial() with the notes' `Pace start`, `Pace pass` and `Joystick` line (the
    key map; a fixed mode becomes the patch of that layout). Addresses hex. Exit 1 on a problem."""
    import argparse
    ap = argparse.ArgumentParser(prog='python -m nexclash.joystick trial')
    ap.add_argument('snapshot')
    ap.add_argument('notes')
    ap.add_argument('--sites', required=True)
    ap.add_argument('--org', required=True)
    ap.add_argument('--ram', required=True)
    ap.add_argument('--split', type=int, default=None)
    ap.add_argument('--frames', type=int, default=150)
    ap.add_argument('--option', default=None, help='the patch to try (default: the notes\' key map as a patch)')
    a = ap.parse_args(argv)
    notes = open(a.notes, encoding='utf8').read()
    truth, why = setting(notes)
    if truth is None or truth.route == 'none' or not truth.keymap:
        print('%s: no `- Joystick:` key map (%s)' % (a.notes, why or 'no line'))
        return 2
    opt = parse(a.option) if a.option else Option('patch', truth.keymap)
    pp = _notes_value(notes, 'Pace pass')
    if not pp:
        print('%s: no `- Pace pass:` line (the loop point the trial compares at)' % a.notes)
        return 2
    start = _notes_value(notes, 'Pace start') or ''
    from .simrun import parse_keys
    split = a.split if a.split is not None else max([(b if b is not None else x) for x, b, _k in parse_keys(start)] or [0]) + 60
    sites = []
    for part in a.sites.split(','):
        f = part.strip().split(':')
        bank = int(f.pop(0)[4:]) if f[0].lower().startswith('bank') else None
        sites.append((bank, int(f[0], 16), f[1] if len(f) > 1 else 'all'))
    bad, lines = trial(a.snapshot, opt, sites, int(a.org, 16), int(a.ram, 16), start, int(pp, 0), split, a.frames,
                       truth.keymap, 'trial %s against %s (split at frame %d)' % (opt.text(), truth.text(), split))
    print('\n'.join(lines))
    print('trial: %s' % ('PASS' if not bad else 'FAIL ' + '; '.join(bad)))
    return 1 if bad else 0


if __name__ == '__main__':
    import sys
    if sys.argv[1:2] == ['sites'] and len(sys.argv) == 3:
        print('\n'.join(sites_report(sys.argv[2])))
        raise SystemExit(0)
    if sys.argv[1:2] == ['trial']:
        raise SystemExit(trial_main(sys.argv[2:]))
    if sys.argv[1:]:
        print('usage: python -m nexclash.joystick [sites SNAPSHOT | trial SNAPSHOT NOTES.md --sites ... --org --ram]')
        raise SystemExit(2)
    b = selfcheck()
    print('joystick selfcheck: %s' % ('PASS' if not b else 'FAIL ' + '; '.join(b)))
    raise SystemExit(1 if b else 0)
