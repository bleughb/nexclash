"""Turrican II - The Final Fight (Rainbow Arts, 1991, 128K). A multiload: every tape block is a packed, separate
assembly of the engine. The build serves each block by its flag from NEX pages filled from the player's TZX and
installs the level's sites at the block's own unpacker handover (games/turrican_2.md "Tape and packaging")."""

import re
import struct
from pathlib import Path

from . import tapeset

ROOT = Path(__file__).resolve().parents[1]
TZX = 'fa0fc0af32703563f3038e9698d89bae'
# Tape flag -> level. Flag 1 is the main block (title, ending, name entry); the ending reloads it.
LEVELS = {1: 'main', 2: '1.1', 3: '1.2', 4: '2.1', 5: '2.2', 6: '3.1', 7: '3.2', 8: '3.3', 9: '4.1', 10: '4.2',
          11: '5.1', 12: '5.2'}
# The archive POK's 11 addresses, one per level in tape order: each is that level's DEC A in the digit counter.
POK = {2: 42167, 3: 61933, 4: 40962, 5: 41803, 6: 27184, 7: 39699, 8: 31685, 9: 31626, 10: 33267, 11: 35188,
       12: 34988}
LOAD = 0x5DC0           # every block loads here (IX), DE 0xBFFF, flag at 0x4000, through ROM LD-BYTES
HANDOVER = 0x4074       # the unpacker's last JP, copied from block offset 0x82 (0x5E42 as loaded)
HANDOVER_SRC = LOAD + 0x82

PREFIX = '21 CE 5D 11 00 40 01 81 00 ED B0 C3 00 40'          # copy the 129-byte unpacker to 0x4000, jump there
STUB = 'DD 21 C0 5D 11 FF BF 3A 00 40 37 CD 56 05 F3 C2 01 40 C3 C0 5D'   # the 64-byte stub copied to 0x4001
LDI28 = ' ED A0' * 28
COPIER = {
    'exx': 'ED 73 ?? ?? 31 ?? ?? D9 21 02 D0 11 02 58 D9 3E 10 08 3E 08 D1 1C 1C 6B 62 CB BA' + LDI28,
    'stored': 'ED 73 ?? ?? 31 ?? ?? 21 02 D0 11 02 58 22 ?? ?? ED 53 ?? ?? 3E 10 08 3E 08 D1 1C 1C 6B 62 CB BA' + LDI28,
}
LIMITER = 'FD 21 ?? ?? FB 76 F3 FD 22 ?? ?? C9'               # LD IY,n (written by the game); EI; HALT; DI
DELAY = '01 68 01 0B 78 B1 20 FB'                             # the 360-loop delay after the HALT (worlds 1-3)
WIPE_TAIL = 'CD ?? ?? CD ?? ?? EB 3E ?? 3D 20 ?? CD ?? ?? CD ?? ?? CD ?? ?? CD ?? ?? CD ?? ?? C3 ?? ??'
WIPE_IN = '3A D6 5D B7 C4 ?? ?? 3E FF 32 ?? ?? 18 0B'
WIPE_OUT = '3A D6 5D B7 C4 ?? ?? AF 32 ?? ?? 21 0E 06 22 ?? ??'
WIPE_COPY = ('E5 D5 7C 32 ?? ?? 26 00 29 11 ?? ?? 19 5E 23 56 23 4E 23 46 C5 3E 00 87 20 ?? 21 ?? ?? EB 01 04 00 09 '
             'EB D5 EB 7C 0F 0F 0F E6 03 F6 58 67')
TEXT_FONT = '6F 26 00 29 29 29 01 00 3C 09 EB 3E 08 08 E1'   # the message printer's ROM font address (0x3C00 + 8 x code)
TEXT_HEAD = 'ED 73 ?? ?? 2A ?? ?? 22 ?? ??'                  # its entry, at most 0x40 bytes before (three variants)
COUNTER = 'DD 7E 00 3D DD 77 00 FE FF C0 DD 36 00 09 DD 2B 10 EE'   # digit decrement: time, lives, specials
# Figure plotters into the back buffer: entry LD (nn),SP; 16-bit operands wild (each level is its own assembly).
PLOTTERS = (
    ('player', 'ED 73 ?? ?? 7B E6 F8 1F 1F 1F 3C 32 ?? ?? C6 02 32 ?? ?? 21 ?? ?? 3A ?? ?? 82 87 4F 06 00 09 F9'),
    ('player', 'ED 73 ?? ?? 7B E6 F8 1F 1F 1F 3C 32 ?? ?? C6 02 32 ?? ?? 21 ?? ?? 7A 87 4F 06 00 09 F9 3A ?? ??'),
    ('player', 'ED 73 ?? ?? 7B E6 F8 1F 1F 1F 3C 32 ?? ?? 32 ?? ?? C6 02 32 ?? ?? 21 ?? ?? 7A 87 4F 06 00 09 F9'),
    ('ship', 'ED 73 ?? ?? 7C E6 F8 1F 1F 1F 3C 32 ?? ?? 26 00 11 ?? ?? 29 19 F9 11 ?? ?? 3E 10 08 E1 01 00 00'),
    ('ship', 'ED 73 ?? ?? 7C E6 F8 1F 1F 1F 3C 32 ?? ?? 11 ?? ?? 26 00 29 19 F9 11 ?? ?? 3E 10 08 E1 01 00 00'),
    ('ship', 'ED 73 ?? ?? 7C E6 F8 1F 1F 1F 3C 32 ?? ?? 11 ?? ?? 3A ?? ?? A7 20 00 26 00 29 19 F9 11 ?? ?? 3E 10'),
    ('shot', 'ED 73 ?? ?? 21 ?? ?? 3E 08 32 ?? ?? D1 EB 01 00 00 09 1A 4F 13 1A A6 B1 77 13 EB 3E 00 3D 20 E9'),
    ('small', 'ED 73 ?? ?? DD 7E 00 6F 26 00 29 11 ?? ?? 19 F9 DD 7E 01 E6 F8 1F 1F 1F 3C 32 ?? ?? 11 00 00 3E 08'),
    ('small_n', 'ED 73 ?? ?? DD 7E 00 6F 26 00 29 11 ?? ?? 19 F9 DD 7E 01 E6 FC 1F 1F 1F 3C 32 ?? ?? 11 00 00 3E 08'),
    ('m16', 'ED 73 ?? ?? 7C 32 ?? ?? 7D E6 F8 1F 1F 1F 32 ?? ?? 01 ?? ?? 21 00 00 29 09 F9 3E 10 08 E1 ED 4B ?? ??'),
    ('m16_left', 'ED 73 ?? ?? 7C 32 ?? ?? 7D E6 F8 1F 1F 1F 32 ?? ?? 01 ?? ?? 21 00 00 29 09 F9 3E 10 08 E1 01 00 00 '
                 '09 1A 4F 13 1A A6 B1 77 13 13 13 08 3D 20 EC'),
    ('m16_right', 'ED 73 ?? ?? 7C 32 ?? ?? 7D E6 F8 1F 1F 1F 32 ?? ?? 01 ?? ?? 21 00 00 29 09 F9 3E 10 08 E1 01 00 00 '
                  '09 13 13 2C 1A 4F 13 1A A6 B1 77 13 08 3D 20 EB'),
    ('m24', 'ED 73 ?? ?? 7C 32 ?? ?? 7D E6 F8 1F 1F 1F 32 ?? ?? 01 ?? ?? 21 00 00 29 09 F9 3E 18 08 E1 01 00 00'),
    ('m24_wide', 'ED 73 ?? ?? 7C 32 ?? ?? 7D E6 F8 1F 1F 1F C6 02 32 ?? ?? 01 ?? ?? 2A ?? ?? 29 09 F9 3E 18 08 E1'),
    ('n24', 'ED 73 ?? ?? 7C 32 ?? ?? 7D E6 FC 1F 1F 1F 32 ?? ?? 01 ?? ?? 21 00 00 29 09 F9 3E 18 08 E1 01 00 00'),
    ('n24_wide', 'ED 73 ?? ?? 7C 32 ?? ?? 7D E6 FC 1F 1F 1F C6 02 32 ?? ?? 01 ?? ?? 2A ?? ?? 29 09 F9 3E 18 08 E1'),
    ('o16', 'ED 73 ?? ?? 1A 32 ?? ?? 7C E6 F8 32 ?? ?? 7D E6 F8 1F 1F 1F 32 ?? ?? 5F 16 00 01 ?? ?? 21 00 00'),
    ('o16_n', 'ED 73 ?? ?? 1A 32 ?? ?? 7C E6 F8 32 ?? ?? 7D E6 FC 1F 1F 1F 32 ?? ?? 5F 16 00 01 ?? ?? 21 00 00'),
)
NO_COLOUR = ('player', 'ship', 'shot', 'small', 'small_n')     # the plotters that write no attribute (Q1: option 2)
MASKED = re.compile(rb'\xA6(?:[\xB0-\xB7]|\xF6.)\x77', re.S)  # AND (HL) ; OR r / OR n ; LD (HL),A


def _rx(pattern):
    return re.compile(b''.join(b'.' if x == '??' else re.escape(bytes([int(x, 16)])) for x in pattern.split()), re.S)


def find(mem, pattern, lo=0x5000):
    """Every address in lo-0xFFFF where the hex pattern (?? = any byte) matches."""
    return [m.start() for m in _rx(pattern).finditer(bytes(mem), lo)]


def _one(mem, pattern, what, lo=0x5000):
    hits = find(mem, pattern, lo)
    if len(hits) != 1:
        raise ValueError('Turrican II %s: %d matches' % (what, len(hits)))
    return hits[0]


def _one_of(mem, patterns, what):
    hits = [a for p in patterns for a in find(mem, p)]
    if len(hits) != 1:
        raise ValueError('Turrican II %s: %d matches' % (what, len(hits)))
    return hits[0]


def _word(mem, a):
    return mem[a] | mem[a + 1] << 8


def tape_blocks(raw):
    """{flag: data bytes as LD-BYTES stores them (the block's data, then its checksum byte)} for the 12 game blocks."""
    out = {}
    for b in tapeset.data_blocks(raw, 'tzx'):
        if 1 <= b[0] <= 12 and len(b) > 1000:
            if b[0] in out:
                raise ValueError('Turrican II tape: flag %d twice' % b[0])
            out[b[0]] = bytes(b[1:])
    if sorted(out) != list(range(1, 13)):
        raise ValueError('Turrican II tape: flags %s, expected 1-12' % sorted(out))
    return out


def unpack(data, rom=None):
    """Run a block's own prefix and unpacker in a flat 64K machine (the 48K BASIC ROM below 0x4000, as 7FFD = 0x10 pages
    it in every recording: the main block's unpacker reads past 0xFFFF into it and stops on its first byte) up to the
    handover JP at 0x4074. -> (64K memory, the handover's target)."""
    from skoolkit import ROM128
    from skoolkit.simulator import Simulator
    if not data.startswith(bytes.fromhex(PREFIX)):
        raise ValueError('Turrican II block: no unpacker prefix')
    mem = bytearray(65536)
    mem[:0x4000] = rom if rom is not None else Path(ROM128[1]).read_bytes()
    mem[LOAD:LOAD + len(data)] = data
    if mem[HANDOVER_SRC] != 0xC3:
        raise ValueError('Turrican II block: no handover JP')
    target = _word(mem, HANDOVER_SRC + 1)
    sim = Simulator(mem, {'PC': LOAD, 'SP': 0xBFFF})
    r, ops = sim.registers, sim.opcodes
    for _ in range(5_000_000):
        if r[24] == HANDOVER:
            if _word(mem, HANDOVER + 1) != target:
                raise ValueError('Turrican II block: the handover JP changed while unpacking')
            return mem, target
        ops[mem[r[24]]]()
    raise RuntimeError('Turrican II block: the unpacker did not reach 0x4074')


def level_layout(mem, flag):
    """Every code address the patch uses in one block's own assembled copy (unpacked memory), each found by pattern with
    its original bytes checked. Raises ValueError when a site is missing, ambiguous or claimed twice."""
    mem = bytes(mem)
    if flag == 1:
        stubs = find(mem, STUB)
        if len(stubs) != 2:
            raise ValueError('Turrican II main block: %d load stubs' % len(stubs))
        return dict(flag=1, name='main', stub=stubs)
    lay = dict(flag=flag, name=LEVELS[flag], stub=_one(mem, STUB, 'load stub'))
    forms = {k: find(mem, p) for k, p in COPIER.items()}
    if sum(len(v) for v in forms.values()) != 1:
        raise ValueError('Turrican II copier: %s' % forms)
    lay['copier_form'] = [k for k, v in forms.items() if v][0]
    lay['copier'] = forms[lay['copier_form']][0]
    lay['copier_call'] = _one(mem, 'CD %02X %02X' % (lay['copier'] & 255, lay['copier'] >> 8), 'copier call')
    lay['limiter'] = _one(mem, LIMITER, 'HALT limiter')
    lay['halt'] = lay['limiter'] + 4
    calls = find(mem, 'CD %02X %02X' % (lay['limiter'] & 255, lay['limiter'] >> 8))
    near = [c for c in calls if 0 < lay['copier_call'] - c < 0x60]
    delay = find(mem, DELAY)
    if len(near) > 1 or len(delay) > 1 or bool(near) != bool(delay):
        raise ValueError('Turrican II pacing: limiter calls %s, delays %s' % (near, delay))
    lay['loop_halt_call'] = near[0] if near else None          # worlds 1-3 halt once per update; 4-5 never in play
    lay['delay'] = delay[0] if delay else None
    if lay['delay'] is not None and not lay['loop_halt_call'] < lay['delay'] < lay['copier_call']:
        raise ValueError('Turrican II pacing: the delay is not between the HALT and the copier')
    tail = _one(mem, WIPE_TAIL, 'wipe tail')
    tile, scroll, attr = (_word(mem, tail + k) for k in (19, 22, 28))
    lay['tile'], lay['attr'] = tile, attr
    # In the update loop the tile pass, then (in some levels other calls), the scroll pass and the attribute pass;
    # the same pair also follows the message printer. The loop's is the last before the copier call.
    pair = find(mem, 'CD %02X %02X CD %02X %02X' % (scroll & 255, scroll >> 8, attr & 255, attr >> 8))
    before = [a + 3 for a in pair if a + 3 < lay['copier_call']]
    if not before or lay['copier_call'] - max(before) > 0x100:
        raise ValueError('Turrican II: no attribute pass call in the loop')
    lay['attr_call'] = max(before)
    tcall = bytes.fromhex('CD %02X %02X' % (tile & 255, tile >> 8))
    if tcall not in mem[lay['attr_call'] - 12:lay['attr_call'] - 3]:
        raise ValueError('Turrican II: no tile pass call before the loop\'s attribute pass')
    if not lay['attr_call'] < lay['copier_call']:
        raise ValueError('Turrican II: the attribute pass call is not before the copier call')
    lay['wipe_in'] = _one(mem, WIPE_IN, 'wipe in')
    lay['wipe_out'] = _one(mem, WIPE_OUT, 'wipe out')
    lay['wipe_copy'] = _one(mem, WIPE_COPY, 'wipe block copier')
    font = _one(mem, TEXT_FONT, 'text printer font address')
    lay['text'] = mem.rfind(b'\xED\x73', font - 0x40, font)
    if lay['text'] < 0 or find(mem, TEXT_HEAD, lay['text'])[:1] != [lay['text']]:
        raise ValueError('Turrican II: no text printer entry before %04X' % font)
    lay['counter'] = _one(mem, COUNTER, 'digit counter') + 3
    if lay['counter'] != POK[flag]:
        raise ValueError('Turrican II counter at %04X, the archive POKE says %04X' % (lay['counter'], POK[flag]))
    plot = {}
    for kind, pattern in PLOTTERS:
        for a in find(mem, pattern):
            if a in plot:
                raise ValueError('Turrican II plotter %04X claimed by %s and %s' % (a, plot[a], kind))
            plot[a] = kind
    kinds = set(plot.values())
    for need in ('m16', 'm16_left', 'm16_right'):
        if need not in kinds:
            raise ValueError('Turrican II level %s: no %s plotter' % (LEVELS[flag], need))
    if len([k for k in plot.values() if k in ('player', 'ship')]) != 1:
        raise ValueError('Turrican II level %s: not exactly one player or ship plotter' % LEVELS[flag])
    # Completeness: every masked write lies in a found plotter (the nearest LD (nn),SP before it).
    for m in MASKED.finditer(mem, 0x5000):
        head = mem.rfind(b'\xED\x73', max(0x5000, m.start() - 0x300), m.start())
        if head not in plot:
            raise ValueError('Turrican II level %s: masked write at %04X outside the known plotters'
                             % (LEVELS[flag], m.start()))
    lay['plotters'] = sorted(plot.items())
    return lay


def sites(lay):
    """[(name, address, original bytes)] for one level: what the installer patches. Each address's bytes come from
    the pattern match; this list is the check (check_sites)."""
    out = [('copier_call', lay['copier_call'], b'\xCD' + struct.pack('<H', lay['copier'])),
           ('attr_call', lay['attr_call'], b'\xCD' + struct.pack('<H', lay['attr'])),
           ('halt', lay['halt'], b'\xFB\x76\xF3'),
           ('wipe_in', lay['wipe_in'], b'\x3A\xD6\x5D'),
           ('wipe_out', lay['wipe_out'], b'\x3A\xD6\x5D'),
           ('text', lay['text'], None),
           ('counter', lay['counter'], b'\x3D')]
    if lay['delay'] is not None:
        out.append(('delay', lay['delay'], b'\x01\x68\x01'))
    out += [('plot_' + kind, a, None) for a, kind in lay['plotters']]
    return out


def check_sites(mem, lay):
    """Original bytes at every site: a CALL keeps its target, a routine head is LD (nn),SP. -> number of sites."""
    n = 0
    for name, a, orig in sites(lay):
        want = orig if orig is not None else b'\xED\x73'
        if bytes(mem[a:a + len(want)]) != want:
            raise ValueError('Turrican II %s %s at %04X: %s, expected %s' % (
                lay['name'], name, a, bytes(mem[a:a + len(want)]).hex(), want.hex()))
        n += 1
    return n


def layouts(raw):
    """{flag: (unpacked memory, handover target, layout)} for all 12 blocks of the player's TZX."""
    out = {}
    for flag, data in tape_blocks(raw).items():
        mem, target = unpack(data)
        lay = level_layout(mem, flag)
        lay['start'] = target
        if flag > 1:
            check_sites(mem, lay)
        out[flag] = (mem, target, lay)
    return out


# ---------------------------------------------------------------------------------------------------------------
# The build (stage 2 step 1: block service, installer, trampolines at every site)
# ---------------------------------------------------------------------------------------------------------------
import hashlib
import json

START = 'turrican_2_start.z80'      # tap2sna's 128K load of the TZX up to the main block's unpacker (make_start)
TAIL_ADDR = 0xA000                  # unpacked over by the main block before anything reads it
ALT_LOW_BANK, BLOCK_BANK = 9, 16    # bank 9: alt ROM low image (page 18), poke lists (page 19); blocks from bank 16
JP_SITES = ('wipe_in', 'wipe_out', 'text', 'delay')   # plus every plotter head: JP to a trampoline
CALL_SITES = ('copier_call', 'attr_call')            # CALL a trampoline that jumps to the original target
TRAINERS = (('Infinite lives, time and specials', 1),)


def _profile_path():
    return ROOT / 'docs/profiles/turrican_2.json'


def load_profile():
    return json.loads(_profile_path().read_text())


def is_turrican_2(snap):
    sig = load_profile()['signature']
    addr, code = int(sig['addr'], 16), bytes.fromhex(sig['bytes'])
    return snap.machine.startswith('128K') and bytes(snap.memory[addr:addr + len(code)]) == code


def make_start(tzx, out):
    """The start snapshot: SkoolKit tap2sna's simulated 128K LOAD "" of the TZX, stopped at the main block's unpacker
    (PC 0x5DC0): zeroed RAM, the tape's BASIC, loader and main block, and the ROM's own system state."""
    from skoolkit import tap2sna
    if hashlib.md5(Path(tzx).read_bytes()).hexdigest() != TZX:
        raise ValueError('not the original Rainbow Arts TZX')
    tap2sna.main(['-c', 'machine=128', '--start', '0x5DC0', '--tape-stop', '7', str(tzx), str(out)])


def instr_len(op):
    """Lengths of the instructions a site displaces (only these occur): LD (nn),SP; LD A,(nn); LD BC,nn."""
    return {0xED: 4, 0x3A: 3, 0x01: 3}[op]


def handover_restores(data, target_word):
    """Bytes the redirected handover leaves different from the original once the block has unpacked: the block's own
    copy of the JP target survives when the unpacked data does not cover it (the main block). -> [(addr, bytes)]
    (0x4075, the unpacker's copy in screen memory, is the installer's own job)."""
    plain = unpack(data)[0]
    moved = bytearray(data)
    moved[HANDOVER_SRC + 1 - LOAD:HANDOVER_SRC + 3 - LOAD] = struct.pack('<H', target_word)
    mem = unpack(bytes(moved))[0]
    diff = [a for a in range(0x4000, 0x10000) if mem[a] != plain[a] and a not in (HANDOVER + 1, HANDOVER + 2)]
    out = []
    for a in diff:
        if out and out[-1][0] + len(out[-1][1]) == a:
            out[-1] = (out[-1][0], out[-1][1] + bytes([plain[a]]))
        else:
            out.append((a, bytes([plain[a]])))
    if any(a not in (HANDOVER_SRC + 1, HANDOVER_SRC + 2) for a in diff):
        raise ValueError('Turrican II: the redirected handover changes more than its own JP')
    return out


def level_pokes(mem, lay, sym):
    """One level's installer list and what the verifier needs about it.
    -> (entries [(mask, addr, bytes)], jp_sites {addr}, displaced {hook page addr}, neutral jumps {hook page addr})."""
    entries, jp_sites, displaced, neutral = [], set(), set(), set()
    t = sym['tramp']
    named = [(n, lay[n]) for n in JP_SITES if lay.get(n) is not None] + [('plot', a) for a, _ in lay['plotters']]
    for name, a in named:
        n = instr_len(mem[a])
        code = bytes(mem[a:a + n]) + b'\xC3' + struct.pack('<H', a + n)
        entries.append((0, t, code))
        entries.append((0, a, b'\xC3' + struct.pack('<H', t)))
        jp_sites.add(a)
        displaced.add(t)
        neutral.add(t + n)
        t += len(code)
    for name in CALL_SITES:
        a = lay[name]
        target = _word(mem, a + 1)
        entries.append((0, t, b'\xC3' + struct.pack('<H', target)))
        entries.append((0, a, b'\xCD' + struct.pack('<H', t)))
        neutral.add(t)
        t += 3
    if t > sym['tramp_end']:
        raise ValueError('Turrican II level %s: trampolines overflow' % lay['name'])
    entries.append((TRAINERS[0][1], lay['counter'], b'\x00'))
    return entries, jp_sites, displaced, neutral


def encode_pokes(lists):
    """{flag: entries} -> the 8K poke page: a word per flag 0-12 (offset of its list), then the lists."""
    page = bytearray(8192)
    at = 2 * 13
    for flag in range(13):
        struct.pack_into('<H', page, 2 * flag, at)
        for mask, addr, data in lists.get(flag, []):
            if not 1 <= len(data) <= 127:
                raise ValueError('poke entry of %d bytes' % len(data))
            head = bytes([len(data)]) if not mask else bytes([0x80 | len(data), mask])
            rec = head + struct.pack('<H', addr) + data
            page[at:at + len(rec)] = rec
            at += len(rec)
        page[at] = 0
        at += 1
        if at > 8192:
            raise ValueError('Turrican II poke lists exceed 8K')
    return bytes(page)


def apply_pokes(mem, entries, options=0):
    """What the installer does to RAM (and the hook page) with one list: for host checks and the verifier."""
    for mask, addr, data in entries:
        if not mask or options & mask:
            mem[addr:addr + len(data)] = data


class TurricanPatch:
    name = 'Turrican II'
    setup_call = None
    stub_extra = b''
    uses_printer_buffer = True      # 0x5B00-0x5BFF hold the 128K ROM's own state in the start snapshot: the stub
    keep_printer_buffer = True      # puts them back after NEXLOAD (turrican_2_verify.boot_check, both boots)
    tail_addr = TAIL_ADDR
    altrom = (0x2000, 0x4000)
    ram_slot1_after_alt = True

    def __init__(self, tzx):
        self.tzx = Path(tzx)
        self.raw = self.tzx.read_bytes()
        if hashlib.md5(self.raw).hexdigest() != TZX:
            raise ValueError('not the original Rainbow Arts TZX (MD5 %s)' % TZX)
        self.hooks = load_profile()['hooks']
        self.sym = {k: int(v, 16) for k, v in self.hooks['syms'].items()}
        self.slot1 = (21, self.sym['regblock'])
        self.blocks = tape_blocks(self.raw)
        self.levels = layouts(self.raw)
        self.extra_banks, self.lists, self.harness = {}, {}, {}
        self.block_pages = {}

    def apply(self, snap):
        from skoolkit import ROM128
        if not snap.is128 or snap.pc != LOAD or snap.port7ffd != 0x10:
            raise ValueError('expected the Turrican II start (PC 0x5DC0, 7FFD 0x10)')
        main = self.blocks[1]
        if bytes(snap.banks[5][LOAD - 0x4000:]) + bytes(snap.banks[2][:LOAD + len(main) - 0x8000]) != main:
            raise ValueError('start snapshot: the main block differs from the TZX')
        sym = self.sym
        # Block pages: each block from its own first 8K page.
        pages, page = {}, 2 * BLOCK_BANK
        for flag in range(1, 13):
            data = self.blocks[flag]
            self.block_pages[flag] = page
            for k in range(0, len(data), 8192):
                pages[page] = data[k:k + 8192]
                page += 1
        if page > 2 * 48:
            raise ValueError('Turrican II block pages pass bank 47')
        for p, data in pages.items():
            bank = self.extra_banks.setdefault(p // 2, bytearray(16384))
            bank[(p & 1) * 8192:(p & 1) * 8192 + len(data)] = data
        # Poke lists: every level's sites and trampolines; the main block's surviving JP target.
        for flag, (mem, target, lay) in self.levels.items():
            entries = [(0, a, b) for a, b in handover_restores(self.blocks[flag], sym['installer'])]
            if flag > 1:
                more, jp_sites, displaced, neutral = level_pokes(mem, lay, sym)
                entries += more
                self.harness[flag] = dict(jp_sites=jp_sites, displaced=displaced, neutral=neutral)
            self.lists[flag] = entries
        alt = bytearray(16384)
        low = bytearray(Path(ROM128[1]).read_bytes()[:8192])
        if low[0x0556:0x0559] != b'\x14\x08\x15':
            raise ValueError('unexpected ROM at LD-BYTES')
        low[0x0556:0x0559] = b'\xC3' + struct.pack('<H', sym['ld_bytes'])
        alt[:8192] = low
        alt[8192:] = encode_pokes(self.lists)
        self.extra_banks[ALT_LOW_BANK] = alt
        self.altrom_low = (2 * ALT_LOW_BANK, bytes(low))
        # The hook page: code, block table, the start's flag and target, the ROM font.
        rom = Path(ROM128[1]).read_bytes()
        hp = bytearray(rom[0x2000:0x4000])     # ROM bytes wherever the hooks have nothing (games/turrican_2.md)
        code = bytes.fromhex(self.hooks['code'])
        hp[:len(code)] = code
        for flag in range(1, 13):
            struct.pack_into('<BH', hp, sym['block_table'] - 0x2000 + 3 * flag, self.block_pages[flag],
                             len(self.blocks[flag]))
        hp[sym['cur_flag'] - 0x2000] = 1
        struct.pack_into('<H', hp, sym['orig_target'] - 0x2000, self.levels[1][1])
        if hp[0x1800:] != rom[0x3800:0x4000]:
            raise ValueError('Turrican II hook page: 0x3800-0x3FFF must stay the ROM\'s')
        self.hook_page_data = self.page = bytes(hp)
        self.extra_banks = {b: bytes(v) for b, v in self.extra_banks.items()}
        # The start: the main block's handover goes to the installer.
        b5 = bytearray(snap.banks[5])
        at = HANDOVER_SRC + 1 - 0x4000
        if bytes(b5[at:at + 2]) != struct.pack('<H', self.levels[1][1]):
            raise ValueError('start snapshot: unexpected main block handover')
        b5[at:at + 2] = struct.pack('<H', sym['installer'])
        snap.banks[5] = bytes(b5)


def build(src, tzx, nex):
    """The NEX from the start snapshot and the player's TZX. -> the patch object (its tables feed the verifier)."""
    from . import z80tonex
    patch = TurricanPatch(tzx)
    z80tonex.convert(str(src), str(nex), quiet=True, patch=patch)
    Path(nex).write_bytes(z80tonex.automap_off(Path(nex).read_bytes()))
    patch.output = Path(nex).resolve()
    return patch
