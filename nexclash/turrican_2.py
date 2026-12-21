"""Turrican II - The Final Fight (Rainbow Arts, 1991, 128K). A multiload: every tape block is a packed, separate
assembly of the engine. The build serves each block by its flag from NEX pages filled from the player's TZX and
installs the level's sites at the block's own unpacker handover (games/turrican_2.md "Tape and packaging")."""

import json
import re
import struct
from pathlib import Path

from . import enginekit, tapeset
from .detectors import turrican_2_load_profile as load_profile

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
# The printer's forms: (form bits, body). Its row variable x 2 indexes its row table (bit 0: as 16 bits, else 8);
# 8 times a character it takes two rows and writes the font row to both (bit 1: to the first row and the line
# below it); the string ends with 255 or 0. Form bits are the hooks' lv_tform.
_TEXT_HEAD = 'ED 73 ?? ?? 2A ?? ?? 22 ?? ?? 3A ?? ?? '
_TEXT_FONT = '13 ED 53 ?? ?? 6F 26 00 29 29 29 01 00 3C 09 EB 3E 08 08 E1 ED 4B ?? ?? 09 1A 47 CB 3F B0 77 '
TEXT_FORMS = (
    (0, _TEXT_HEAD + '87 6F 26 00 11 ?? ?? 19 22 ?? ?? 31 00 00 11 00 00 1A FE FF 28 34 ' + _TEXT_FONT +
     'E1 ED 4B ?? ?? 09 77 13 08 3D 20 E7 3A ?? ?? 3C 32 ?? ?? 18 C1'),             # 1.1, 1.2, 3.x, 4.x, 5.2
    (1, _TEXT_HEAD + '6F 26 00 29 11 ?? ?? 19 22 ?? ?? 31 00 00 11 00 00 1A FE FF 28 34 ' + _TEXT_FONT +
     'E1 ED 4B ?? ?? 09 77 13 08 3D 20 E7 3A ?? ?? 3C 32 ?? ?? 18 C1'),             # 2.2
    (0, _TEXT_HEAD + '87 6F 26 00 11 ?? ?? 19 22 ?? ?? 31 00 00 11 00 00 1A B7 28 31 ' + _TEXT_FONT +
     'E1 ED 4B ?? ?? 09 77 13 08 3D 20 E7 21 ?? ?? 34 18 C5'),                      # 5.1
    (2, _TEXT_HEAD + '87 6F 26 00 11 ?? ?? 19 22 ?? ?? 31 00 00 11 00 00 1A B7 28 2D ' + _TEXT_FONT +
     '24 77 E1 13 08 3D 20 EB 21 ?? ?? 34 18 C9'),                                  # 2.1
)
COUNTER = 'DD 7E 00 3D DD 77 00 FE FF C0 DD 36 00 09 DD 2B 10 EE'   # digit decrement: time, lives, specials
# Figure plotters into the back buffer: entry LD (nn),SP; 16-bit operands wild (each level is its own assembly).
PLOTTERS = (
    ('player', 'ED 73 ?? ?? 7B E6 F8 1F 1F 1F 3C 32 ?? ?? C6 02 32 ?? ?? 21 ?? ?? 3A ?? ?? 82 87 4F 06 00 09 F9'),
    ('player', 'ED 73 ?? ?? 7B E6 F8 1F 1F 1F 3C 32 ?? ?? C6 02 32 ?? ?? 21 ?? ?? 7A 87 4F 06 00 09 F9 3A ?? ??'),
    ('player', 'ED 73 ?? ?? 7B E6 F8 1F 1F 1F 3C 32 ?? ?? 32 ?? ?? C6 02 32 ?? ?? 21 ?? ?? 7A 87 4F 06 00 09 F9'),
    ('ship', 'ED 73 ?? ?? 7C E6 F8 1F 1F 1F 3C 32 ?? ?? 26 00 11 ?? ?? 29 19 F9 11 ?? ?? 3E 10 08 E1 01 00 00'),
    ('ship', 'ED 73 ?? ?? 7C E6 F8 1F 1F 1F 3C 32 ?? ?? 11 ?? ?? 26 00 29 19 F9 11 ?? ?? 3E 10 08 E1 01 00 00'),
    ('ship_t', 'ED 73 ?? ?? 7C E6 F8 1F 1F 1F 3C 32 ?? ?? 11 ?? ?? 3A ?? ?? A7 20 00 26 00 29 19 F9 11 ?? ?? 3E 10'),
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
NO_COLOUR = ('player', 'ship', 'ship_t', 'shot', 'small', 'small_n')   # the plotters that write no attribute (Q1)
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
    # The message loop (text printer, then tile, scroll and attribute passes, then figures; the printer's tail jumps
    # to the copier): its CALL after the attribute pass and that JP. 3.3's loop has no scroll or attribute pass
    # (the buffer's attributes stay as the last update left them): its CALL after the tile pass.
    t, tl, at = lay['text'], tile, attr
    ms = find(mem, 'CD %02X %02X CD %02X %02X CD ?? ?? CD %02X %02X CD ?? ??' % (t & 255, t >> 8, tl & 255, tl >> 8,
                                                                                at & 255, at >> 8))
    jp = find(mem, 'C3 %02X %02X' % (lay['copier'] & 255, lay['copier'] >> 8))
    lay['msg_snap'] = ms[0] + 12 if len(ms) == 1 else None
    if not ms:
        ms = find(mem, 'CD %02X %02X CD %02X %02X CD ?? ??' % (t & 255, t >> 8, tl & 255, tl >> 8))
        lay['msg_snap'] = ms[0] + 6 if len(ms) == 1 else None
    lay['text_jp'] = jp[0] if len(jp) == 1 and 0 < jp[0] - t < 0x80 else None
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
    if len([k for k in plot.values() if k in ('player', 'ship', 'ship_t')]) != 1:
        raise ValueError('Turrican II level %s: not exactly one player or ship plotter' % LEVELS[flag])
    # Completeness: every masked write lies in a found plotter (the nearest LD (nn),SP before it).
    for m in MASKED.finditer(mem, 0x5000):
        head = mem.rfind(b'\xED\x73', max(0x5000, m.start() - 0x300), m.start())
        if head not in plot:
            raise ValueError('Turrican II level %s: masked write at %04X outside the known plotters'
                             % (LEVELS[flag], m.start()))
    lay['plotters'] = sorted(plot.items())
    return lay


def text_vars(mem, lay):
    """The text printer's form and variables (its row, column, string address and string pointer), read from its own
    code: -> (form bits, row, column, string, pointer). Raises ValueError for a printer of another form."""
    a = lay['text']
    forms = [(f, len(body.split())) for f, body in TEXT_FORMS if find(mem, body, a)[:1] == [a]]
    if len(forms) != 1:
        raise ValueError('Turrican II level %s: the text printer at %04X is not of a known form' % (lay['name'], a))
    form, n = forms[0]
    code = bytes(mem[a:a + n])
    strv, ptr, row = _word(mem, a + 5), _word(mem, a + 8), _word(mem, a + 11)
    cols = {_word(mem, a + k + 2) for k in range(len(code) - 3) if code[k:k + 2] == b'\xED\x4B'}
    incs = {_word(mem, a + n - 8), _word(mem, a + n - 4)} if code[-2:] == b'\x18\xC1' else {_word(mem, a + n - 5)}
    sp_at = code.index(b'\x31\x00\x00\x11\x00\x00')
    if len(cols) != 1 or incs != cols or ptr != a + sp_at + 4 or _word(mem, a + sp_at - 2) != a + sp_at + 1 or \
            _word(mem, a + code.index(b'\xED\x53') + 2) != ptr:
        raise ValueError('Turrican II level %s: the text printer\'s variables do not agree' % lay['name'])
    return (form, row, cols.pop(), strv, ptr)


# No tape messages (1.1, with the clash fix on; games/turrican_2.md "Round 7"): the blocks come from memory, so the
# game's tape messages and the waits that go with them are skipped. Each is found by its code and the string it prints.
NT_STOP = '3E 17 06 0A 21 ?? ?? CD ?? ??'                # a level's start: STOP TAPE, then 60 frames
NT_START = 'CD ?? ?? 3E 16 06 0A 21 ?? ?? CD ?? ??'      # its end: sound off, START TAPE, 60 frames
NT_REWIND = 'CD ?? ?? 3E 06 06 0A 21 ?? ?? CD ?? ?? 06 05 C5 CD ?? ?? C1 10 F9'   # sound off, REWIND TO START OF
                                                         # LEVEL (a continue) or OF TAPE (game over), 5 frames, START
MAIN_MSG = '21 ?? ?? CD ?? ?? 06 FA C5 CD ?? ?? C1 10 F9 CD ?? ??'   # the main block: message, 250 frames, a fade
NT_TEXT = {'stop': b'STOP TAPE', 'start': b'START TAPE', 'rewind level': b'REWIND TO START OF LEVEL',
           'rewind tape': b'REWIND TO START OF TAPE'}
NT_PRINT = '32 ?? ?? 78 32 ?? ?? 22 ?? ?? 3E ?? 32 ?? ??'   # a level's message routine: its row, column and string,
                                                         # then a game timer the update loop counts down (1, 3.3: 20)


def notape_sites(mem, flag, target):
    """The no-tape-messages changes in one block's unpacked memory -> [(address, new bytes, original bytes, what)].
    A level: at the STOP TAPE routine's head what its message leaves the game, the timer its message routine sets
    (LD A,n; LD (timer),A; RET: the player's flashing after a death or a pickup, which reads it; Round 7), and RET
    after the sound-off CALL of the START TAPE and both REWIND routines (the sound still goes off; the caller goes on
    as after the message, and the next block's unpack writes over the level). The main block: a JR over the
    message, its 250 frames and its fade (at its start, STOP TAPE; before a new game's load, START TAPE); the main
    block also holds a stale copy of that code below its start, which nothing reaches."""
    mem = bytes(mem)
    text = lambda a, what: mem[a:a + len(NT_TEXT[what])] == NT_TEXT[what]
    out = []
    if flag == 1:
        hits = [a for a in find(mem, MAIN_MSG) if a >= target]
        whats = ['stop' if text(_word(mem, a + 1) + 3, 'stop') else 'start' if text(_word(mem, a + 1) + 3, 'start')
                 else None for a in hits]
        if sorted(map(str, whats)) != ['start', 'stop']:
            raise ValueError('Turrican II main block: tape messages %s at %s' % (whats, hits))
        return [(a, b'\x18\x10', mem[a:a + 2], w) for a, w in zip(hits, whats)]
    term = lambda a, what: text(a, what) and mem[a + len(NT_TEXT[what])] in (0x00, 0xFF)
    stop = [a for a in find(mem, NT_STOP) if term(_word(mem, a + 5), 'stop')]
    start = [a for a in find(mem, NT_START) if term(_word(mem, a + 8), 'start')]
    rew = {w: [a for a in find(mem, NT_REWIND) if term(_word(mem, a + 8), w)] for w in ('rewind level', 'rewind tape')}
    if len(stop) != 1 or len(start) != 1 or any(len(v) != 1 for v in rew.values()):
        raise ValueError('Turrican II level %s: tape messages stop %s start %s rewind %s' % (LEVELS[flag], stop,
                                                                                            start, rew))
    pr = _word(mem, stop[0] + 8)
    if find(mem, NT_PRINT, pr)[:1] != [pr]:
        raise ValueError('Turrican II level %s: the message routine at %04X is not of the known form' % (LEVELS[flag],
                                                                                                         pr))
    out.append((stop[0], bytes([0x3E, mem[pr + 11], 0x32]) + mem[pr + 13:pr + 15] + b'\xC9', mem[stop[0]:stop[0] + 6],
                'stop'))
    out += [(a + 3, b'\xC9', b'\x3E', w) for w, a in [('start', start[0])] + [(w, v[0]) for w, v in rew.items()]]
    return out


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
# The build: block service, installer, the clash fix's hooks in the FIX_ON levels
# ---------------------------------------------------------------------------------------------------------------
import hashlib

START = 'turrican_2_start.z80'      # tap2sna's 128K load of the TZX up to the main block's unpacker (make_start)
TAIL_ADDR = 0xA000                  # unpacked over by the main block before anything reads it
MU_N = 0xF0                         # ST music: CTC channel 2's reload (asm MU_N; the verifier's CTC model)
ALT_LOW_BANK, BLOCK_BANK = 9, 16    # bank 9: alt ROM low image (page 18), poke lists (page 19); blocks from bank 16
WORK_BANK = 42                      # pages 84 (attribute copies, zero) and 85 (conversion tables)
TRAINERS = (('Infinite lives, time and specials', 1),)
TRAINER_BYTE = 0x4040               # bank 5: the trainer bits, copied to the hooks at boot (asm TRAINER_BYTE); a TRN1
                                    # POKE here; the main block's prefix overwrites it with its unpacker at once
FIX_ON = tuple(range(2, 13))        # levels with the clash fix: all 11
# The original copier call's time (CALL to the instruction after it) depends on the line it starts on (the screen
# writes meet the ULA's fetches): two models, the EXX form (uncontended code) and the stored form (its code in bank
# 5), fitted to 1,500 to 4,500 calls in JNext's 128K timing (run folder tmp/r5/copfit.py; asm cop_time). The
# present's window lasts that long. (A fixed 1.1 time made 2.2's updates about 4 lines late at each HALT; in
# worlds 4 and 5 the call starts on any line: 85,840 to 92,180 T.)
COPIER_MODEL = {'exx': 'cmod_exx', 'stored': 'cmod_stored'}
# Locator kind -> the hooks' figure kind (asm/turrican_2_hooks.asm K_*)
KINDS = {'m16': 0, 'm16_left': 0, 'm16_right': 0, 'n24': 1, 'n24_wide': 2, 'm24': 3, 'm24_wide': 4, 'o16': 5,
         'o16_n': 5, 'small': 6, 'small_n': 6, 'shot': 7, 'player': 8, 'ship': 9, 'ship_t': 10}
PLAYER_SITE = '3A ?? ?? FE FF CA ?? ?? 3E 20 08 E1 01 ?? 00'   # the player plotter's mirror test (graphic in DE)
HIDE_SITES = ('wipe_in', 'wipe_out')
NEW_GAME = '3E 02 32 00 40'         # the main block's new game and continue: LD A,2 (the first level's flag); LD (4000),A


def make_start(tzx, out):
    """The start snapshot: SkoolKit tap2sna's simulated 128K LOAD "" of the TZX, stopped at the main block's unpacker
    (PC 0x5DC0): zeroed RAM, the tape's BASIC, loader and main block, and the ROM's own system state."""
    from skoolkit import tap2sna
    if hashlib.md5(Path(tzx).read_bytes()).hexdigest() != TZX:
        raise ValueError('not the original Rainbow Arts TZX')
    tap2sna.main(['-c', 'machine=128', '--start', '0x5DC0', '--tape-stop', '7', str(tzx), str(out)])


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


def rowtab(mem, lay):
    """The level's row table (row-table row -> back buffer line address): the copier's LD SP,nn points at its row 24."""
    return _word(mem, lay['copier'] + 5) - 48


STUB_COPY = ('21 ?? ?? 11 01 40 01 40 00', '21 ?? ?? 11 01 40 D5 01 40 00')   # LD HL,template; LD DE,0x4001;
                                                # (PUSH DE;) LD BC,64: the stub copied before a load


def stub_template(mem):
    """The block's load stub (copied to 0x4001 before every load): the one template its copies name, STUB there."""
    srcs = {_word(mem, a + 1) for pat in STUB_COPY for a in find(mem, pat)}
    if len(srcs) != 1 or find(mem, STUB, min(srcs))[:1] != [min(srcs)]:
        raise ValueError('Turrican II: stub templates %s' % sorted(srcs))
    return srcs.pop()


def player_site(mem, lay):
    """The player plotter's mirror test, where DE holds the graphic and SP the first row's table entry."""
    head = [a for a, k in lay['plotters'] if k == 'player']
    if not head:
        return None
    hits = [h for h in find(mem, PLAYER_SITE, head[0]) if h - head[0] < 0x80]
    if len(hits) != 1:
        raise ValueError('Turrican II level %s: player mirror test %s' % (lay['name'], hits))
    return hits[0]


def copier_m1(mem, lay):
    """M1 cycles of one copier call, its RET included, mod 128 (R: the copier hook leaves R as the original)."""
    from skoolkit.simulator import Simulator
    m = bytearray(mem)
    m[0x3FFE:0x4000] = b'\x00\x00'
    sim = Simulator(m, {'PC': lay['copier'], 'SP': 0x3FFE, 'R': 0})
    r, ops = sim.registers, sim.opcodes
    for _ in range(200000):
        if r[24] == 0 and r[12] == 0x4000:
            return r[15] & 0x7F
        ops[m[r[24]]]()
    raise RuntimeError('Turrican II copier did not return')


def copier_source(mem, lay):
    """The copier's attribute source: (its LD HL,0xD002 operand, the variable the stored form keeps it in, or None for
    the EXX form, which keeps it in HL')."""
    c = lay['copier']
    if lay['copier_form'] == 'exx':
        return c + 9, None
    var = _word(mem, c + 14)                    # LD (nn),HL after LD HL,0xD002; LD DE,0x5802
    if mem[c + 13] != 0x22 or bytes(mem[var - 1:var + 2]) != b'\x21\x00\x00':
        raise ValueError('Turrican II level %s: the stored copier\'s variable is not its LD HL,nn' % lay['name'])
    return c + 8, var


def stub(at, target, info, displaced, ret, sym):
    """A site stub at `at` (hook page): ld (v_hsp),sp; ld sp,svc_stack; push hl; ld hl,info; call target; pop hl;
    ld sp,(v_hsp); the displaced instruction; jp ret; then the info bytes. -> bytes."""
    w = lambda v: struct.pack('<H', v)
    code = (b'\xED\x73' + w(sym['v_hsp']) + b'\x31' + w(sym['svc_stack']) + b'\xE5' + b'\x21' + w(0) +
            b'\xCD' + w(target) + b'\xE1' + b'\xED\x7B' + w(sym['v_hsp']) + displaced + b'\xC3' + w(ret))
    code = bytearray(code)
    code[9:11] = w(at + len(code))
    return bytes(code) + info


def level_pokes(mem, lay, sym, flag, fix_on=FIX_ON):
    """One level's installer list and what the verifier needs about it.
    -> (entries [(mask, addr, bytes)], sites {addr: name}). Levels outside fix_on get only the trainer byte."""
    entries, sites = [], {}
    if flag in fix_on:
        w = lambda v: struct.pack('<H', v)
        t = sym['lv_stubs']
        nxt, msg = lay['attr_call'] + 3, lay['msg_snap']
        if mem[nxt] != 0xCD or msg is None or mem[msg] != 0xCD or lay['text_jp'] is None:
            raise ValueError('Turrican II level %s: no snapshot sites or no message copy' % lay['name'])
        params = (bytes([1]) + w(rowtab(mem, lay)) + bytes([copier_m1(mem, lay)]) + w(_word(mem, nxt + 1)) +
                  w(_word(mem, msg + 1)) + w(lay['copier_call'] + 3))
        form, *tv = text_vars(mem, lay)
        src, cvar = copier_source(mem, lay)
        params += b''.join(w(v) for v in tv) + bytes([form]) + w(sym[COPIER_MODEL[lay['copier_form']]])
        params += w(cvar or 0) + bytes([lay['loop_halt_call'] is None])
        entries.append((0, sym['lv_on'], params))
        sp_op = _word(mem, lay['copier'] + 2)
        entries += [(0, sym['cop_call'] + 1, w(lay['copier'])), (0, sym['cop_jp'] + 1, w(lay['copier'])),
                    (0, sym['cop_sp'] + 1, w(sp_op)), (0, sym['cop_src'] + 1, w(src)),
                    (0, sym['cop_src2'] + 1, w(src))]
        entries += [(0, nxt, b'\xCD' + w(sym['snap'])), (0, msg, b'\xCD' + w(sym['snap2'])),
                    (0, lay['copier_call'], b'\xCD' + w(sym['copier_hook'])),
                    (0, lay['text_jp'], b'\xC3' + w(sym['copier_hook']))]
        sites[nxt], sites[msg], sites[lay['copier_call']], sites[lay['text_jp']] = \
            'snap', 'snap2', 'copier_call', 'text_jp'
        if lay['loop_halt_call'] is not None:     # worlds 1-3: the HALT hook keeps the original's interrupts
            entries += [(0, sym['halt_jp'] + 1, w(lay['limiter'])),
                        (0, lay['loop_halt_call'], b'\xCD' + w(sym['halt_hook']))]
            sites[lay['loop_halt_call']] = 'halt_call'
        hooks = [(name, lay[name], sym['hide_common'], 0) for name in HIDE_SITES]
        for a, kind in lay['plotters']:
            if kind not in KINDS:
                raise ValueError('Turrican II level %s: no hook for the %s plotter' % (lay['name'], kind))
            if kind == 'player':
                a = player_site(mem, lay)
            hooks.append(('plot_' + kind, a, sym['plot_common'], KINDS[kind]))
        for name, a, target, kind in hooks:
            n = 3 if mem[a] == 0x3A else 4 if mem[a] == 0xED else 0
            if not n or (mem[a] == 0xED and mem[a + 1] != 0x73):
                raise ValueError('Turrican II level %s %s at %04X: unexpected %s' % (lay['name'], name, a,
                                                                                    bytes(mem[a:a + 4]).hex()))
            code = stub(t, target, bytes([kind]) + w(a), bytes(mem[a:a + n]), a + n, sym)
            entries += [(0, t, code), (0, a, b'\xC3' + w(t))]
            sites[a] = name
            t += len(code)
        if t > sym['tramp_end']:
            raise ValueError('Turrican II level %s: stubs overflow' % lay['name'])
    entries.append((TRAINERS[0][1], lay['counter'], b'\x00'))
    return entries, sites


# ST music (1.4, "ST music", a menu choice; turrican_2_music, games/turrican_2.md "Round 9"): polls of the CTC's
# frame count where the game runs long without a hook, each a trampoline (three NOPs, SP on the hooks' stack, CALL
# mu_poll, the displaced instructions, JP back); the main block's music tick; the level's tune at each handover.
MU_SITES = (('mu_tile', 'tile', '3E ?? 21 ?? ?? 22 ?? ?? 32 ?? ?? 3A ?? ?? D6 02', 5, (3,)),  # its row loop: LD (n),HL
            ('mu_scroll', 'scroll', '01 90 00 09 22 ?? ?? 22 ?? ??', 0, (3,)),             # its row loop: LD BC,0x90
            ('mu_lim', 'limiter', LIMITER, 7, (4,)))         # after the limiter's HALT: LD (n),IY
MU_MAIN = {0xB9E4: 'CD D0 82', 0x82D9: '3E', 0x87A6: '3E 0F', 0x9AD1: '3A D3 5D'}   # its tick's CALL, the player's
                                        # on / off and master volume (LD A,n operands), the completed test


def music_sites(mem, lay):
    """The level's four music poll sites -> [(name, address, [displaced instruction lengths])], each found once in
    its routine's own first 0x100 bytes (the limiter's: at its offset)."""
    tail = _one(mem, WIPE_TAIL, 'wipe tail')
    base = {'tile': _word(mem, tail + 19), 'scroll': _word(mem, tail + 22), 'attr': _word(mem, tail + 28),
            'limiter': lay['limiter']}
    out = []
    for name, routine, pat, off, ins in MU_SITES:
        hits = [h + off for h in find(mem, pat) if 0 <= h - base[routine] < 0x100]
        if len(hits) != 1:
            raise ValueError('Turrican II level %s: music site %s %s' % (lay['name'], name, hits))
        out.append((name, hits[0], ins))
    return out


def music_pokes(mem, lay, sym, flag, at):
    """One block's ST music entries from `at` (the end of its stubs) -> (entries, harness): a level's trampolines and
    site JPs and its tune request; the main block's tick CALL and a stop. harness: sites, displaced instructions."""
    from . import turrican_2_music as TM
    w = lambda v: struct.pack('<H', v)
    order = [t[0] for t in TM.TUNES]
    if flag == 1:
        for a, b in MU_MAIN.items():
            if bytes(mem[a:a + len(bytes.fromhex(b))]) != bytes.fromhex(b):
                raise ValueError('Turrican II main block: %04X is not %s' % (a, b))
        return [(0, 0xB9E4, b'\xCD' + w(sym['mu_main'])), (0, sym['mu_req'], b'\x80'),
                (0, sym['mu_limt'], bytes(4))], {}
    entries, sites, displaced = [], {}, []
    for name, a, ins in music_sites(mem, lay):
        n = sum(ins)
        disp = bytes(mem[a:a + n])
        code = (b'\x00\x00\x00\xED\x73' + w(sym['mu_tsp']) + b'\x31' + w(sym['svc_stack']) + b'\xCD' +
                w(sym['mu_poll']) + b'\xED\x7B' + w(sym['mu_tsp']) + disp + b'\xC3' + w(a + n))
        k = at + 17
        for ln in ins:
            displaced.append(k)
            k += ln
        entries += [(0, at, code), (0, a, b'\xC3' + w(at) + b'\x00' * (n - 3))]
        sites[a] = name
        if name == 'mu_lim':            # its return from mu_poll, and the update loop's limiter call's return: the
            lret = lay['loop_halt_call'] + 3 if lay['loop_halt_call'] is not None else 0     # player waits for the
            entries.append((0, sym['mu_limt'], w(at + 13) + w(lret)))                       # copier window there
        at += len(code)
    if at > sym['MU_GLUE']:
        raise ValueError('Turrican II level %s: the music trampolines reach the glue' % lay['name'])
    entries.append((0, sym['mu_req'], bytes([0x80 | order.index(TM.LEVEL_SUB[flag]) + 1])))
    return entries, {'mu_sites': sites, 'mu_displaced': displaced}


def music_changes(sym, hooks, hp):
    """ST music in the hook page (hp: its bytes without it) -> [(address, bytes)]: mu_main (between the steady block
    and the stubs: ROM bytes without it), the glue (after the stubs: zero without it), hlib_line's head (for Steady
    speed's wait), the copier window's wait's line reading (CALL mu_wpoll)."""
    w = lambda v: struct.pack('<H', v)
    head, glue = bytes.fromhex(hooks['mhead']), bytes.fromhex(hooks['mglue'])
    if sym['mu_main'] != sym['st_end'] or sym['mu_main'] + len(head) > sym['tramp'] or \
            sym['MU_GLUE'] + len(glue) != sym['tramp_end']:
        raise ValueError('Turrican II ST music: the glue is not where the build leaves room')
    if any(hp[sym['MU_GLUE'] - 0x2000:sym['tramp_end'] - 0x2000]):
        raise ValueError('Turrican II ST music: the glue\'s room is not zero')
    old = b'\x01\x3B\x24'
    at = sym['hlib_line'] - 0x2000
    if hp[at:at + 3] != old:
        raise ValueError('Turrican II ST music: hlib_line does not start LD BC,0x243B')
    glue = bytearray(glue)
    code = bytes.fromhex(hooks['code'])
    # The copier window's wait: its loop's one CALL of the line reading becomes CALL mu_wpoll (mu_wread: the reading)
    lo, hi = sym['hlib_pace_wait'] - 0x2000, sym['hlib_pace_wait.ok'] - 0x2000
    now = b'\xCD' + w(sym['hlib_now'])
    loop = code.find(now, lo, hi)               # its poll: CALL hlib_now
    if loop < 0 or code.find(now, loop + 1, hi) >= 0:
        raise ValueError('Turrican II ST music: not one line reading in hlib_pace_wait\'s loop')
    wcall = 0x2000 + loop
    struct.pack_into('<H', glue, sym['mu_wread'] + 1 - sym['MU_GLUE'], sym['hlib_now'])
    st = bytes.fromhex(hooks['steady'])         # Steady speed's wait: its loop's CALL hlib_line, by its return
    lo, hi = sym['st_wait.loop'] - sym['st_begin'], sym['st_wait.due'] - sym['st_begin']
    call = b'\xCD' + w(sym['hlib_line'])
    k = st.find(call, lo, hi)
    if k < 0 or st.find(call, k + 1, hi) >= 0:
        raise ValueError('Turrican II ST music: not one hlib_line call in st_wait\'s loop')
    struct.pack_into('<H', glue, sym['mu_w2'] + 1 - sym['MU_GLUE'], sym['st_begin'] + k + 3)
    if hp[wcall - 0x2000] != 0xCD:
        raise ValueError('Turrican II ST music: hlib_pace_wait\'s reading is not a CALL')
    return [(sym['mu_main'], head), (sym['MU_GLUE'], bytes(glue)), (sym['hlib_line'], b'\xC3' + w(sym['mu_line'])),
            (wcall + 1, w(sym['mu_wpoll']))]


def music_banks(patch, snap):
    """ST music's pages into the build's banks: the player's and the rings' (bank 6, bank 3 low), the data (banks 1,
    3 high, 4) and the tape blocks' pages after each block's last byte. The 128K banks must be zero in the start
    (the game never pages them). -> the layout report."""
    from . import turrican_2_music as TM
    sym = patch.sym
    for b in (1, 3, 4, 6):
        if any(snap.banks[b]):
            raise ValueError('Turrican II ST music: bank %d of the start is not zero' % b)
    tails = []
    for flag, p0 in patch.block_pages.items():
        n = len(patch.blocks[flag])
        last = p0 + (n - 1) // 8192
        if n % 8192:
            tails.append((last, n % 8192))
        nxt = patch.block_pages.get(flag + 1)
        if nxt is None and last % 2 == 0:
            tails.append((last + 1, 0))         # the last block's bank: its upper page
    pages, report = TM.pages(patch.music, sym, bytes.fromhex(patch.hooks['music']), tails)
    tailmap = dict(tails)
    for p, data in pages.items():
        bank = bytearray(patch.extra_banks.get(p // 2, bytes(16384)))
        o = (p & 1) * 8192
        start = tailmap.get(p, 0)
        if any(bank[o + start:o + 8192]):
            raise ValueError('Turrican II ST music: page %d is not free from %d' % (p, start))
        bank[o + start:o + 8192] = data[start:]
        patch.extra_banks[p // 2] = bank
    return report


def tables():
    """The conversion page: for colour index c (0-15) and (pix nibble << 4 | mask nibble) i, the 4 pixels as two bytes
    (left pixel in the high nibble) at c x 512 + i and c x 512 + 256 + i. Pixel: pix bit -> c, else mask bit clear ->
    1 (black), else 0 (transparent)."""
    page = bytearray(8192)
    for c in range(16):
        for i in range(256):
            p, m = i >> 4, i & 15
            px = [c if p >> b & 1 else 0 if m >> b & 1 else 1 for b in (3, 2, 1, 0)]
            page[c * 512 + i] = px[0] << 4 | px[1]
            page[c * 512 + 256 + i] = px[2] << 4 | px[3]
    return bytes(page)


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


def block_pages(blocks):
    """The tape banks: each block (data and checksum byte, as LD-BYTES stores it) from its own first 8K page, from bank
    BLOCK_BANK on (TAP1 fills them from the player's tape; the fix on's ld_bytes and the fix off's feeder read them).
    -> ({flag: first page}, {bank: 16384 bytes})"""
    pages, first, page = {}, {}, 2 * BLOCK_BANK
    for flag in range(1, 13):
        data = blocks[flag]
        first[flag] = page
        for k in range(0, len(data), 8192):
            pages[page] = data[k:k + 8192]
            page += 1
    if page > 2 * WORK_BANK:
        raise ValueError('Turrican II block pages reach the work bank')
    banks = {}
    for p, data in pages.items():
        bank = banks.setdefault(p // 2, bytearray(16384))
        bank[(p & 1) * 8192:(p & 1) * 8192 + len(data)] = data
    return first, {b: bytes(v) for b, v in banks.items()}


class TurricanPatch:
    name = 'Turrican II'
    setup_call = None
    stub_extra = b''
    uses_printer_buffer = True      # 0x5B00-0x5BFF hold the 128K ROM's own state in the start snapshot: the stub
    keep_printer_buffer = True      # puts them back after NEXLOAD (turrican_2_verify.boot_check, both boots)
    tail_addr = TAIL_ADDR
    altrom = (0x2000, 0x4000)
    ram_slot1_after_alt = True

    def __init__(self, tzx, fix_on=FIX_ON, options=0, start_flag=2, notape=False, steady=False, enhanced=None,
                 music=None):
        self.fix_on, self.options, self.start_flag, self.notape = tuple(fix_on), options, start_flag, notape
        self.steady, self.enhanced = steady, enhanced      # enhanced: (sheet PNG, layout) or None
        self.music = music                                 # music: the ST trace file (turrican_2_music) or None
        self.setup_call = 0xD000
        self.tzx = Path(tzx)
        self.raw = self.tzx.read_bytes()
        if hashlib.md5(self.raw).hexdigest() != TZX:
            raise ValueError('not the original Rainbow Arts TZX (MD5 %s)' % TZX)
        self.hooks = load_profile()['hooks']
        self.sym = {k: int(v, 16) for k, v in self.hooks['syms'].items()}
        self.stub_extra = bytes.fromhex(self.hooks['setup'])
        if self.sym['WORK_PAGE'] != 2 * WORK_BANK or self.sym['TABLE_PAGE'] != 2 * WORK_BANK + 1:
            raise ValueError('Turrican II: the hooks\' work pages are not bank %d' % WORK_BANK)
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
        self.block_pages, banks = block_pages(self.blocks)
        for b, data in banks.items():
            self.extra_banks[b] = bytearray(data)
        # Poke lists: every level's sites, stubs and parameters; the main block's surviving JP target.
        for flag, (mem, target, lay) in self.levels.items():
            entries = [(0, a, b) for a, b in handover_restores(self.blocks[flag], sym['installer'])]
            if flag == 1 and self.start_flag != 2:      # a test build: a new game starts at another level
                hits = find(mem, NEW_GAME)
                if len(hits) != 2:
                    raise ValueError('Turrican II main block: new game requests %s' % hits)
                entries += [(0, a + 1, bytes([self.start_flag])) for a in hits]
            if flag > 1:
                more, sites = level_pokes(mem, lay, sym, flag, self.fix_on)
                entries += more
                self.harness[flag] = dict(sites=sites)
            if self.notape:
                for a, new, old, what in notape_sites(mem, flag, target):
                    if bytes(mem[a:a + len(old)]) != old:
                        raise ValueError('Turrican II %s: the %s message site at %04X differs' % (lay['name'], what, a))
                    entries.append((0, a, new))
            if self.music:
                end = max([a + len(d) for _, a, d in entries if sym['lv_stubs'] <= a < sym['tramp_end']] +
                          [sym['lv_stubs']])
                more, mh = music_pokes(mem, lay, sym, flag, end)
                entries += more
                self.harness.setdefault(flag, {}).update(mh)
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
        if self.notape:     # the unpack at 28 MHz: ld_bytes leaves it on, the installer restores the speed it latched
            latch = _word(hp, sym['ld_bytes.fast'] + 2 - 0x2000)
            for at, old, new in ((sym['ld_bytes.fast'] + 1, b'\x3A', b'\x3E\x03\x00'),
                                 (sym['installer.latch'] + 14, b'\x32', b'\x00\x00\x00')):
                o = at - 0x2000
                if hp[o:o + 3] != old + struct.pack('<H', latch) or not 0x3000 <= latch < 0x3200:
                    raise ValueError('Turrican II hook page: unexpected speed latch at %04X' % at)
                hp[o:o + 3] = new
        if self.steady:
            for at, data in steady_changes(sym, self.hooks, bytes(hp)):
                hp[at - 0x2000:at - 0x2000 + len(data)] = data
        if self.enhanced:
            for at, data in enhanced_changes(sym, bytes(hp)):
                hp[at - 0x2000:at - 0x2000 + len(data)] = data
        ram = sym['tramp'] - 0x2000
        hp[ram:sym['regblock'] - 0x2000] = bytes(sym['regblock'] - sym['tramp'])   # stubs, lists, variables: zero
        if self.music:
            for at, data in music_changes(sym, self.hooks, bytes(hp)):
                hp[at - 0x2000:at - 0x2000 + len(data)] = data
        for flag in range(1, 13):
            struct.pack_into('<BH', hp, sym['block_table'] - 0x2000 + 3 * flag, self.block_pages[flag],
                             len(self.blocks[flag]))
        hp[sym['cur_flag'] - 0x2000] = 1
        if sym['TRAINER_BYTE'] != TRAINER_BYTE or snap.banks[5][TRAINER_BYTE - 0x4000]:
            raise ValueError('Turrican II: the trainer byte is not a zero byte at %04X' % TRAINER_BYTE)
        struct.pack_into('<H', hp, sym['orig_target'] - 0x2000, self.levels[1][1])
        if hp[0x1800:] != rom[0x3800:0x4000]:
            raise ValueError('Turrican II hook page: 0x3800-0x3FFF must stay the ROM\'s')
        self.hook_page_data = self.page = bytes(hp)
        self.extra_banks[WORK_BANK] = bytes(8192) + tables()
        if self.enhanced:           # its code over colour index 0's tables (no figure uses index 0); its own pages
            enh = bytes.fromhex(self.hooks['enh'])
            if sym['en_begin'] != 0 or sym['en_end'] != len(enh) or len(enh) > 512:
                raise ValueError('Turrican II Enhanced colours: the code is not colour index 0\'s 512 bytes')
            work = bytearray(self.extra_banks[WORK_BANK])
            work[8192:8192 + len(enh)] = enh
            self.extra_banks[WORK_BANK] = bytes(work)
            self.en_pics, self.en_slices, self.en_rgb, self.en_report = enhanced_images(*self.enhanced, self.levels)
            for p, data in enhanced_pages(self.en_pics, self.en_slices, self.en_rgb, self.hooks).items():
                bank = bytearray(self.extra_banks.get(p // 2, bytes(16384)))
                bank[(p & 1) * 8192:(p & 1) * 8192 + 8192] = data
                self.extra_banks[p // 2] = bytes(bank)
        if self.music:
            self.music_report = music_banks(self, snap)
        self.extra_banks = {b: bytes(v) for b, v in self.extra_banks.items()}
        # The start keeps the main block's handover target and the screen's zeros at PL_P_AT: the set-up points the
        # handover at the installer and clears PL_P_AT at boot, so the trainer's POKEs of them (for the clash fix off)
        # change nothing here. The trainer bits: build() (TRN1 POKEs).
        at = HANDOVER_SRC + 1 - 0x4000
        if bytes(snap.banks[5][at:at + 2]) != struct.pack('<H', self.levels[1][1]):
            raise ValueError('start snapshot: unexpected main block handover')
        p = sym['PL_P_AT'] - 0x4000
        if any(snap.banks[5][p:p + sym['PL_P_LEN']]) or any(snap.banks[1]):
            raise ValueError('start snapshot: the trainer\'s screen bytes or bank 1 are not zero')

    def trainer_pokes(self):
        """The trainer as the .nxc's TRN1 POKEs, all in bank 5 -> [(5, offset, value)]: TRAINER_BYTE (the clash fix
        reads it at boot) and, for the clash fix off, pl_p in the screen at PL_P_AT with the main block's handover
        (BLOCK_JP) pointed at it (the routine itself is in bank 1 of the fix-off start: plain_bank1). With the fix on
        the set-up puts both back: only TRAINER_BYTE counts there."""
        sym = self.sym
        put = {TRAINER_BYTE: TRAINERS[0][1]}
        for k, v in enumerate(bytes.fromhex(self.hooks['pl_p'])):
            put[sym['PL_P_AT'] + k] = v
        put[sym['BLOCK_JP']], put[sym['BLOCK_JP'] + 1] = sym['PL_P_AT'] & 0xFF, sym['PL_P_AT'] >> 8
        return [(5, a - 0x4000, v) for a, v in sorted(put.items())]

    def plain_bank1(self):
        """Bank 1 of the clash fix off's start, the tape start (the game never pages it; games/turrican_2.md "Tape
        start"): plain_t's image, the gate's (plain_t2), the screen bytes pl_p takes (the start's zeros), the main
        block's target and table entry as the start values, the handover table (per flag tc_dummy until tape_init puts
        the trainer choice's counter there; the stub's CALL 0x0556 operand; the block's own copy of its handover target:
        the main block's BLOCK_JP, which the feeder changes, a level's tc_jp's own operand, as the unpack has written the
        level's code over its copy), the feeder with its block table (each block's first page in the tape banks and its
        length) and exit, the counters (the main block: tc_dummy) and dummies tape_init picks from, pl_p's image and
        tape_init (its register operands zero: tape_start fills them). -> 16384 bytes"""
        sym, h = self.sym, self.hooks
        bank = bytearray(16384)
        b1 = lambda a: a - 0xC000

        def put(at, data):
            bank[b1(at):b1(at) + len(data)] = data

        for name, at in (('pl_t', 'b1_tcore'), ('pl_t2', 'b1_t2')):
            put(sym[at], bytes.fromhex(h[name]))
        if len(bytes.fromhex(h['pl_t'])) != sym['PL_TC_LEN'] or len(bytes.fromhex(h['pl_t2'])) != sym['PL_T2_LEN'] or \
                sym['b1_tcore'] + sym['PL_TC_LEN'] > sym['b1_t2'] or sym['b1_t2'] + sym['PL_T2_LEN'] > sym['b1_p']:
            raise ValueError('Turrican II: the fix-off trainer images overlap in bank 1')
        struct.pack_into('<HH', bank, b1(sym['b1_orig']), self.levels[1][1], sym['b1_tab'] + 8)
        pages = block_pages(self.blocks)[0]
        for flag in range(1, 13):
            mem, target, lay = self.levels[flag]
            if flag > 1 and mem[lay['counter']] != 0x3D:
                raise ValueError('Turrican II level %s: no DEC A at the counter' % lay['name'])
            stb = stub_template(mem)
            if bytes(mem[stb:stb + 21]) != bytes.fromhex(STUB.replace(' ', '')):
                raise ValueError('Turrican II %s: the stub template differs' % LEVELS[flag])
            cnt, rst = (sym['tc_dummy'], sym['BLOCK_JP']) if flag == 1 else (lay['counter'], sym['tc_jp'] + 1)
            struct.pack_into('<HHH', bank, b1(sym['b1_tab']) + 8 * flag, sym['tc_dummy'], stb + 12, rst)
            struct.pack_into('<BH', bank, b1(sym['f_tab']) + 3 * flag, pages[flag], len(self.blocks[flag]))
            struct.pack_into('<H', bank, b1(sym['b1_dums']) + 2 * (flag - 1), sym['tc_dummy'])
            struct.pack_into('<H', bank, b1(sym['b1_cnts']) + 2 * (flag - 1), cnt)
        put(sym['b1_plp'], bytes.fromhex(h['pl_p']))
        put(sym['feed_at'], bytes.fromhex(h['feed']))
        put(sym['f_exit'] + 0xC000, bytes.fromhex(h['fexit']))
        put(sym['tape_init'], bytes.fromhex(h['init']))
        if sym['feed_end'] > sym['f_exit'] or sym['init_end'] > 0xC700 or \
                sym['b1_plp'] + sym['PL_P_LEN'] > sym['feed_at']:
            raise ValueError('Turrican II: the fix-off feeder overlaps in bank 1')
        return bytes(bank)


# Steady speed's beat per flag in lines (311 a frame): the original's pace in its quiet scenes, the fastest third of
# 1,500 updates in JNext (Round 6's runs; updates over 20 frames, messages, left out; run folder tmp/r7/probes/beat.py).
# Worlds 1-3 halt once an update and show whole frames: the quiet third rounded to a frame (1.1 5.00, 1.2 4.71,
# 2.1 5.99, 2.2 4.99, 3.1 5.70, 3.2 4.99, 3.3 5.16); worlds 4-5 never halt: the quiet third itself (4.1 6.22,
# 4.2 6.23, 5.1 4.79, 5.2 4.44 frames).
STEADY_BEAT = {2: 5 * 311, 3: 5 * 311, 4: 6 * 311, 5: 5 * 311, 6: 6 * 311, 7: 5 * 311, 8: 5 * 311, 9: 1934, 10: 1938,
               11: 1490, 12: 1381}


def steady_changes(sym, hooks, hp):
    """Steady speed in the hook page (hp: its bytes without it) -> [(address, bytes)]: the steady block (the ROM's bytes
    without it) with its beat table, the installer's exit speed, the HALT hook's head, the present's waits, the plain
    present and two line readings (hlib_pace_tick's head, the snapshot's exit). Each site's original bytes checked."""
    w = lambda v: struct.pack('<H', v)
    block = bytearray(bytes.fromhex(hooks['steady']))
    if sym['st_begin'] != sym['code_end'] or sym['st_begin'] + len(block) != sym['st_end'] or \
            sym['st_end'] > sym['tramp']:
        raise ValueError('Turrican II: the steady block is not between the code and the stubs')
    for flag, lines in STEADY_BEAT.items():
        struct.pack_into('<H', block, sym['st_beats'] - sym['st_begin'] + 2 * flag, lines)
    latch = _word(bytes.fromhex(hooks['code']), sym['ld_bytes.fast'] + 2 - 0x2000)     # svc_speed
    sites = ((sym['installer.out'] + 1, b'\x3A' + w(latch), b'\xCD' + w(sym['st_speed'])),
             (sym['halt_hook'], b'\xED\x73', b'\xC3' + w(sym['st_halt'])),
             (sym['copier_hook.safe'], b'\xCD' + w(sym['safe']), b'\xCD' + w(sym['st_wait'])),
             (sym['cop_src2.pwait'], b'\xCD' + w(sym['hlib_pace_wait']), b'\x00\x00\x00'),
             (sym['cop_plain.valid'], b'\x32' + w(sym['v_valid']), b'\xCD' + w(sym['st_plain'])),
             (sym['hlib_pace_tick'], b'\xCD', b'\xC3' + w(sym['st_tick'])),        # its CALL hlib_since
             (sym['snap_go.out'], b'\x2A' + w(sym['v_x']), b'\xCD' + w(sym['st_snap'])))
    out = [(sym['st_begin'], bytes(block))]
    for at, old, new in sites:
        if hp[at - 0x2000:at - 0x2000 + len(old)] != old:
            raise ValueError('Turrican II steady speed: unexpected bytes at %04X' % at)
        out.append((at, new))
    return out


# Enhanced colours (1.2: a menu choice, off by default; games/turrican_2.md "Round 8"). The owner's painted sheet and
# its layout (EN_SHEET, EN_LAYOUT) are record inputs in NEXCLASH_REFERENCE/turrican_2 (they hold the game's pictures).
EN_SHEET, EN_LAYOUT = 'Turrican_II_PAINTING_SPRITES.png', 'Turrican_II_PAINTING_SPRITES_layout.json'
EN_INDEX_PAGE = 82                  # bank 41 low: the palette slices, their loader, the directory, the levels' indexes
EN_IMAGE_PAGES = (83,) + tuple(range(86, 96))     # bank 41 high, banks 43-47: the pictures (a 1MB Next has them)
EN_BANKS = (41, 43, 44, 45, 46, 47)
EN_COLOURS = 14                     # painted colours a palette slice holds (0 clear, 1 black, 2-15)
EN_DIR, EN_ENT = 0x300, 9           # in the index page: the directory (13 words), then each level's index


def enhanced_images(png, layout, levels):
    """The painted pictures from the owner's sheet (coloursheet.read: the map its pixels give) and each source's
    graphic bytes in its level's unpacked memory (check bytes compared): ink pixels in their painted colour, mask-only
    pixels black, the rest clear. Colours packed into palette slices (best fit, EN_COLOURS each). Sources the sheet
    holds at one address in several colours (the o16 boxes) are told apart by the entry's ink and bright; the 25
    direct playfield graphics are not figures and are left out. -> (pictures {flag: {(g, W, colour or 0xFF): (rows of
    local indices, slice)}}, slices [[sheet palette index]], the sheet's palette RGB, report Counter)"""
    import collections
    from . import coloursheet as CS
    cmap, rep = CS.read(str(png), str(layout))
    lay = CS.load_layout(str(layout))
    rgb = [tuple(c) for c in lay['palette']]
    flags = {v: k for k, v in LEVELS.items()}
    report = collections.Counter(rep)
    srcs = collections.defaultdict(dict)
    for key, e in cmap.items():
        sid, off = key.rsplit(':', 1)
        srcs[sid][int(off, 16)] = e
    defaults = {}                              # a source's ink colour on the sheet (the o16 entry colour)
    for comp in lay['composites']:
        for part in comp.get('parts', []):
            f = part['pixels']
            defaults.setdefault(part['id'], {f[k + 5] for k in range(0, len(f), 6) if f[k + 4] == 1})
    groups = collections.Counter(tuple(sid.split('/')[:3]) for sid in srcs if 'direct' not in sid)
    pics, sets = {}, {}
    for sid, offs in sorted(srcs.items()):
        if 'direct' in sid:
            report['direct playfield graphics left out'] += 1
            continue
        lv, a, geo, _ = sid.split('/')
        w8, rows = map(int, geo.split('x'))
        W, flag, g = w8 // 8, flags[lv], int(a, 16)
        mem = levels[flag][0]
        opaque = any(o % 2 for o in offs) or (len(offs) == W * rows and max(offs) < W * rows)
        if any(mem[g + o] != e[0] for o, e in offs.items()):
            raise ValueError('Turrican II Enhanced: %s does not match the level\'s graphic bytes' % sid)
        img = []
        for r in range(rows):
            line = []
            for c in range(W):
                o = r * W + c if opaque else 2 * (r * W + c)
                pix, mask, e = mem[g + o], 0 if opaque else mem[g + o + 1], offs.get(o)
                for b in range(8):
                    if pix & 0x80 >> b:
                        n = e[2][b] if e else 0
                        if not n:
                            raise ValueError('Turrican II Enhanced: %s has an unpainted ink pixel' % sid)
                        line.append(n)
                        report['ink pixels'] += 1
                    elif not mask & 0x80 >> b:
                        line.append(1)
                        report['black pixels'] += 1
                    else:
                        line.append(0)
            img.append(line)
        colour = 0xFF
        if groups[(lv, a, geo)] > 1:
            d = defaults.get(sid, set())
            if len(d) != 1 or not 1 <= min(d) <= 15:
                raise ValueError('Turrican II Enhanced: %s has no single entry colour' % sid)
            n = min(d)
            colour = 0 if n == 1 else (n - 1 if n <= 8 else (n - 8) | 0x40)
        key = (g, W, colour)
        if key in pics.setdefault(flag, {}):
            raise ValueError('Turrican II Enhanced: two pictures for %s' % (key,))
        pics[flag][key] = img
        sets[(flag, key)] = {n for line in img for n in line} - {0, 1}
    slices = []
    for k in sorted(sets, key=lambda k: (-len(sets[k]), k)):
        fits = [(len(sl | sets[k]) - len(sl), i) for i, sl in enumerate(slices) if len(sl | sets[k]) <= EN_COLOURS]
        if fits:
            slices[min(fits)[1]] |= sets[k]
        else:
            slices.append(set(sets[k]))
    if len(slices) > 15:
        raise ValueError('Turrican II Enhanced: %d palette slices' % len(slices))
    slices = [sorted(sl) for sl in slices]
    out = {}
    for flag, d in pics.items():
        out[flag] = {}
        for key, img in d.items():
            si = next(i for i, sl in enumerate(slices) if sets[(flag, key)] <= set(sl))
            local = {0: 0, 1: 1}
            local.update({n: 2 + j for j, n in enumerate(slices[si])})
            out[flag][key] = ([[local[n] for n in line] for line in img], si + 1)
    report['pictures'] = sum(len(v) for v in out.values())
    report['palette slices'] = len(slices)
    return out, slices, rgb, report


def _rgb9(c):
    """An RGB triple -> the Next's 9-bit colour as NR 0x44 takes it (RRRGGGBB, then the low blue bit)."""
    r, g, b = (min(7, (v * 7 + 127) // 255) for v in c)
    return bytes([r << 5 | g << 2 | b >> 1, b & 1])


def enhanced_pages(pics, slices, rgb, hooks):
    """The Enhanced colours' pages: the index page (EN_INDEX_PAGE: N, the slices' 9-bit entries; en_palette at 0x200;
    the directory at EN_DIR; each level's index: 64 bucket heads, then EN_ENT-byte entries) and the picture pages
    (4-bit pairs, left pixel high, W x 4 bytes a row; no picture across a page). -> {page: bytes}"""
    idx = bytearray(8192)
    idx[0] = len(slices)
    for si, sl in enumerate(slices):
        cols = [(0, 0, 0), (0, 0, 0)] + [rgb[n] for n in sl]
        cols += [(0, 0, 0)] * (16 - len(cols))
        idx[1 + 32 * si:1 + 32 * (si + 1)] = b''.join(_rgb9(c) for c in cols)
    code = bytes.fromhex(hooks['enpal'])
    idx[0x200:0x200 + len(code)] = code
    pages = {p: bytearray(8192) for p in EN_IMAGE_PAGES}
    order, at = list(EN_IMAGE_PAGES), 0
    page = order.pop(0)
    base = EN_DIR + 2 * 13
    for flag in sorted(pics):
        d = pics[flag]
        struct.pack_into('<H', idx, EN_DIR + 2 * flag, 0xE000 + base)
        heads = bytearray(64)
        entries = []
        for n, ((g, W, colour), (img, si)) in enumerate(sorted(d.items())):
            data = b''.join(bytes([line[k] << 4 | line[k + 1] for k in range(0, len(line), 2)]) for line in img)
            if at + len(data) > 8192:
                page, at = order.pop(0), 0
            pages[page][at:at + len(data)] = data
            h = ((g & 255) ^ (g >> 8)) & 63
            entries.append(bytearray([g & 255, g >> 8, W, colour, page]) + struct.pack('<H', 0xE000 + at) +
                           bytes([si << 4, heads[h]]))
            heads[h] = n + 1
            at += len(data)
        blob = bytes(heads) + b''.join(entries)
        if base + len(blob) > 8192 or n + 1 > 255:
            raise ValueError('Turrican II Enhanced: the index page is full')
        idx[base:base + len(blob)] = blob
        base += len(blob)
    out = {EN_INDEX_PAGE: bytes(idx)}
    out.update({p: bytes(v) for p, v in pages.items()})
    return out


def enhanced_changes(sym, hp):
    """Enhanced colours in the hook page (hp: its bytes without it) -> [(address, bytes)]: the build's figure call, the
    figure's colours call, the pattern's step store and its two source calls, add_sprite's x store, show's palette
    mask. Each site's original bytes checked."""
    w = lambda v: struct.pack('<H', v)
    sites = ((sym['build.fcall'], b'\xCD' + w(sym['figure']), b'\xCD' + w(sym['en_figure'])),
             (sym['figure.cells'], b'\xCD' + w(sym['colours']), b'\xCD' + w(sym['en_fig'])),
             (sym['pattern.op'], b'\x32' + w(sym['p_step']), b'\xCD' + w(sym['en_op'])),
             (sym['pattern.sa'], b'\xCD' + w(sym['pattern.src']), b'\xCD' + w(sym['en_src'])),
             (sym['pattern.sb'], b'\xCD' + w(sym['pattern.src']), b'\xCD' + w(sym['en_src'])),
             (sym['add_sprite.x'], b'\x73\x23\x72', b'\xCD' + w(sym['en_x'])),
             (sym['show.pal'], b'\xE6\x01', b'\xE6\xF1'))
    out = []
    for at, old, new in sites:
        if hp[at - 0x2000:at - 0x2000 + len(old)] != old:
            raise ValueError('Turrican II Enhanced colours: unexpected bytes at %04X' % at)
        out.append((at, new))
    return out


PATCH_VERSION = '1.4'             # 1.4: Atari ST music; 1.3: the feeder in the start (the fix off plays with no tape)
INIT_FETCHES = 85                 # tape_init's M1 fetches to 0x5DC0, the ROM's tails included


def start_header(patch, original):
    """The tape start's header: original's (turrican_2_start.z80 bytes) entered at tape_init in bank 1 (7FFD 0x11),
    its R lowered by tape_init's INIT_FETCHES; and tape_init with the registers it restores (A, F, BC, DE, HL; the
    others it leaves alone). -> (header, tape_init's bytes)"""
    from . import nxc
    sym = patch.sym
    head = bytearray(nxc.start_header(original))
    if head[32] | head[33] << 8 != LOAD or head[35] != 0x10:
        raise ValueError('expected the Turrican II start (PC 0x5DC0, 7FFD 0x10)')
    init = bytearray.fromhex(patch.hooks['init'])

    def put(name, data):
        at = sym[name] - sym['tape_init']
        init[at:at + len(data)] = data

    put('init_af', bytes([0x21, head[1], head[0]]))           # LD HL,AF / PUSH HL ... POP AF
    put('init_bc', bytes([0x21]) + head[2:4])
    put('init_hl', bytes([0x21]) + head[4:6])
    put('init_de', bytes([0x11]) + head[13:15])
    head[32:34] = struct.pack('<H', sym['tape_init'])
    head[35] = 0x11
    head[11] = ((head[11] & 0x7F) - INIT_FETCHES) & 0x7F
    return bytes(head), bytes(init)


def tape_start(start, patch, out=None):
    """The clash fix off's start, the tape start (TAP1 with the fix on and off; games/turrican_2.md "Tape start"):
    turrican_2_start.z80 (start: path or bytes) with bank 1 = plain_bank1 and tape_init's operands, entered at
    tape_init. Every later block comes from the tape banks TAP1 fills; nothing reads the tape. -> bytes (written to
    out when given)"""
    from . import nxc
    first = start if isinstance(start, (bytes, bytearray)) else Path(start).read_bytes()
    snap = nxc.snapshot_of(bytes(first), nxc.KIND_Z80)
    if any(snap.banks[1]):
        raise ValueError('start snapshot: bank 1 is not zero')
    header, init = start_header(patch, bytes(first))
    banks = {b: bytes(snap.banks[b]) for b in range(8)}
    bank1 = bytearray(patch.plain_bank1())
    at = patch.sym['tape_init'] - 0xC000
    bank1[at:at + len(init)] = init
    banks[1] = bytes(bank1)
    data = nxc.start_snapshot(header, banks)
    if out is not None:
        Path(out).write_bytes(data)
    return data


DELIVERY_SEQ = tuple(range(2, 13)) + (1, 2)  # every level in turn, the ending's reload of the main block, a new game
MAIN_TARGET = 0x9A7C                    # the main block's handover (its BLOCK_JP's target)


def request_at(mem):
    """The game's request for a block in mem (64K): its LD (0x4000),A right before the stub's copy to 0x4001 (the
    lowest of them). -> address"""
    hits = sorted(a - 3 for pat in STUB_COPY for a in find(mem, pat) if bytes(mem[a - 3:a]) == b'\x32\x00\x40')
    if not hits:
        raise ValueError('Turrican II: no block request in memory')
    return hits[0]


def real_handovers(start, tzx, seq=DELIVERY_SEQ):
    """The real tape (SkoolKit's LoadTracer, the ROM's own LD-BYTES on the TZX's pulses, no fast load): from the start
    snapshot (turrican_2_start.z80: bytes or path) to the main block's handover, then for each flag of seq the game's
    request for it (A = flag, PC = request_at) to its handover. -> [(event, 8 banks, registers, 7FFD)], the start's
    own state first (event 'start')."""
    import contextlib
    import io
    from skoolkit import CSimulator
    from skoolkit.loadtracer import LoadTracer
    from skoolkit.simutils import from_snapshot
    from skoolkit.snapshot import Snapshot
    from skoolkit.tape import parse_tzx
    raw = Path(tzx).read_bytes()
    lv = layouts(raw)
    tape = [b for b in parse_tzx(raw, timings=True).blocks if b.timings]
    for b in tape:
        b.keys = None
    first = {b.data[0]: i for i, b in enumerate(tape) if b.data and len(b.data) > 1000}
    data = start if isinstance(start, (bytes, bytearray)) else Path(start).read_bytes()
    sim = from_snapshot(CSimulator, Snapshot.get(bytes(data), 'z80'))
    R, mem = sim.registers, sim.memory
    config = dict(first_edge=0, polarity=0, pause=True, in_min_addr=0x8000, accelerators=set(), accelerate_dec_a=0,
                  list_accelerators=0, stop=0, fast_load=False, finish_tape=False, timeout=3_000_000_000,
                  tracefile=None, trace_line=None, prefix='$', byte_fmt='02X', word_fmt='04X')

    def state(event):
        return event, [bytes(mem.banks[b]) for b in range(8)], list(R), mem.o7ffd

    def go(blocks, stop):
        lt = LoadTracer(sim, blocks, dict(config, stop=stop), None)
        sim.set_tracer(lt, False, False)
        with contextlib.redirect_stdout(io.StringIO()):
            lt.run(0, mem.o7ffd, 0, [0] * 16, 0)
        if R[24] != stop:
            raise ValueError('Turrican II real tape: no 0x%04X (PC 0x%04X)' % (stop, R[24]))
    out = [state('start')]
    go(tape[first[1]:first[1] + 1], MAIN_TARGET)
    out.append(state('main'))
    for flag in seq:
        R[0], R[24] = flag, request_at(bytes(mem[a] for a in range(65536)))
        go(tape[first[flag]:first[flag] + 1], lv[flag][1])
        out.append(state(flag))
    return out


class _TapeWait(Exception):
    pass


class _Stuck(Exception):
    pass


class FedMem:
    """mem[a] for a SkoolKit Simulator on the Next: 8K pages (RAM page n = bank n // 2), MMU slots (0xFF in slots 0
    and 1: the ROM, never written), 7FFD paging (it puts the ROM back in slots 0 and 1, bank n in 6 and 7) and NEXTREG
    0x50-0x57."""

    def __init__(self, banks, o7ffd, rom, extra):
        self.pages = {}
        for b, data in list(enumerate(banks)) + list(extra.items()):
            self.pages[2 * b], self.pages[2 * b + 1] = bytearray(data[:8192]), bytearray(data[8192:])
        self.rom = [bytes(rom[:8192]), bytes(rom[8192:16384])]
        self.mmu = [0xFF, 0xFF, 10, 11, 4, 5, 0, 1]
        self.view = [None] * 8
        self.out7ffd(o7ffd)

    def map(self, slot, page):
        self.mmu[slot] = page
        self.view[slot] = self.rom[slot] if page == 0xFF and slot < 2 else self.pages.setdefault(page, bytearray(8192))

    def out7ffd(self, v):
        self.o7ffd = v
        for s, p in enumerate((0xFF, 0xFF, self.mmu[2], self.mmu[3], self.mmu[4], self.mmu[5], 2 * (v & 7),
                               2 * (v & 7) + 1)):
            self.map(s, p)

    def __getitem__(self, a):
        return self.view[a >> 13][a & 0x1FFF]

    def __setitem__(self, a, v):
        if self.mmu[a >> 13] != 0xFF:
            self.view[a >> 13][a & 0x1FFF] = v

    def __len__(self):
        return 65536

    def bank(self, b):
        return bytes(self.pages[2 * b]) + bytes(self.pages[2 * b + 1])


def fed_handovers(start, tzx, seq=DELIVERY_SEQ, edit=None, stuck=None):
    """The tape start (bytes or path) on the Next (FedMem; 128K ROM 1, the ROM the game pages, in 0000-3FFF; banks 16+
    the tape banks as TAP1 fills them) with no tape: from tape_init to the original start's PC (0x5DC0), the main
    block's handover, then for each flag of seq the game's request (as real_handovers) to its handover. A tape wait
    (PC in the ROM's LD-BYTES, 0x0556-0x05E2) raises _TapeWait. edit(mem) changes the machine first (the negative
    controls). stuck: an instruction count after which a request that reaches no handover ends the run with the
    machine as it is then (event 'stuck'); else it raises _TapeWait. -> [(event, 8 banks, registers, 7FFD)] as
    real_handovers"""
    from skoolkit import ROM128
    from skoolkit.simulator import Simulator
    from . import nxc, z80n
    raw = Path(tzx).read_bytes()
    lv = layouts(raw)
    data = start if isinstance(start, (bytes, bytearray)) else Path(start).read_bytes()
    snap = nxc.snapshot_of(bytes(data), nxc.KIND_Z80)
    head = nxc.start_header(bytes(data))
    mem = FedMem([bytes(snap.banks[b]) for b in range(8)], head[35], Path(ROM128[1]).read_bytes(),
                 block_pages(tape_blocks(raw))[1])
    if edit:
        edit(mem)
    sim = Simulator(mem, {})
    R = sim.registers
    w = lambda o: head[o] | head[o + 1] << 8
    R[0], R[1], R[2], R[3], R[6], R[7] = head[0], head[1], head[3], head[2], head[5], head[4]
    R[12], R[24] = w(8), w(32)
    R[15] = head[11] & 0x7F | (head[12] & 1) << 7
    R[4], R[5], R[10], R[11], R[8], R[9] = head[14], head[13], head[24], head[23], head[26], head[25]
    R[14] = head[10]
    R[16:24] = [head[21], head[22], head[16], head[15], head[18], head[17], head[20], head[19]]
    R[26], R[27] = head[27], head[29] & 3

    class Ports:
        def read_port(self, regs, port):
            return 0xFF

        def write_port(self, regs, port, value, *x):
            if port & 0x8002 == 0 and not mem.o7ffd & 0x20:
                mem.out7ffd(value)

    def nextreg(reg, v):
        if 0x50 <= reg <= 0x57:
            mem.map(reg - 0x50, v)
    z80n.install(sim, nextreg)
    sim.set_tracer(Ports())
    ops = sim.opcodes

    def go(stop, sp=None, limit=30_000_000):
        n = 0
        while not (R[24] == stop and (sp is None or R[12] == sp)):
            pc = R[24]
            if 0x0556 <= pc <= 0x05E2 and mem.mmu[0] == 0xFF:
                raise _TapeWait('tape wait at 0x%04X' % pc)
            ops[mem[pc]]()
            n += 1
            if n > (stuck or limit):
                if stuck:
                    raise _Stuck
                raise _TapeWait('no 0x%04X in %d instructions (PC 0x%04X)' % (stop, limit, R[24]))

    def state(event):
        return event, [mem.bank(b) for b in range(8)], list(R), mem.o7ffd
    go(LOAD)
    out = [state('start')]
    go(MAIN_TARGET, 0x4A00)
    out.append(state('main'))
    for flag in seq:
        R[0], R[24] = flag, request_at(bytes(mem[a] for a in range(65536)))
        try:
            go(lv[flag][1], 0x4A00)
        except _Stuck:
            out.append(state('stuck'))
            break
        out.append(state(flag))
    return out


def _allowed(sym, lv, event, sp):
    """The addresses (64K, bank 0 at 0xC000) where the tape start's machine may differ from the real tape's at event
    (bank 1 is never compared): at the start, the dead stack and the plain .nex's tail below SP and pl_p and BLOCK_JP
    (tape_init puts them in place, as the trainer's POKEs do); at every handover the gate and plain_t in the printer
    buffer (dead in play; the ROM's interrupt reads only 0x5B66 and 0x5B88-0x5B8A) and the block's stub template's
    CALL 0x0556 operand (the gate's address)."""
    if event == 'start':
        return set(range(sp - 104, sp)) | set(range(sym['PL_P_AT'], sym['PL_P_AT'] + sym['PL_P_LEN'])) | \
            {sym['BLOCK_JP'], sym['BLOCK_JP'] + 1}
    stb = stub_template(lv[1 if event == 'main' else event][0]) + 12
    return set(range(sym['plain_t2'], sym['plain_t2'] + sym['PL_T2_LEN'])) | \
        set(range(sym['plain_t'], sym['plain_t'] + sym['PL_TC_LEN'])) | {stb, stb + 1}


def _diffs(got, exp):
    """64K addresses (bank 0 at 0xC000; banks 3, 4, 6 and 7 as 0x10000 + 0x4000 x bank + offset) where the two
    machines' banks 0, 2-7 differ."""
    base = {5: 0x4000, 2: 0x8000, 0: 0xC000}
    return {base.get(b, 0x10000 + 0x4000 * b) + i for b in (0, 2, 3, 4, 5, 6, 7) for i in range(16384)
            if got[b][i] != exp[b][i]}


def delivery_tests(start, tapes, neg=True):
    """docs/ENGINE_CONTRACT.md delivery_tests: the tape start + TAP1 alone (no SIT1: the fix off) plays with no tape.
    start: the tape start (.z80 path or bytes); tapes: the staged tape set (the original TZX; turrican_2_start.z80,
    the start snapshot, beside it). The real tape (real_handovers: the ROM's LD-BYTES on the TZX's pulses) and the
    tape start on the Next with the tape banks and no tape (fed_handovers) from the start to the main block's
    handover, then each level's block in turn, the ending's reload of the main block and a new game's first level
    (DELIVERY_SEQ): at the start every register (R too) and at each handover every register but R, 7FFD and every RAM
    byte of banks 0 and 2-7 equal, but for _allowed's (the plain .nex's tail, 0xAA here, below SP). The trainer on
    (the TRN1 POKEs): the same, with each level's counter its archive POKE (0) at its handover. Negative controls: the
    main block's handover entry without the gate (the stub keeps CALL 0x0556) must wait for the tape; the feeder's
    page for flag 3 one on must differ; the main block skipped at the ending's reload (its length 0) must change the
    screen (the ending's text and the title are the main block's). -> Counter, ! = failure"""
    import collections
    from . import nxc
    tzx = next(t for t in tapes if hashlib.md5(Path(t).read_bytes()).hexdigest() == TZX)
    first = Path(tzx).resolve().parent / START
    raw = bytes(start) if isinstance(start, (bytes, bytearray)) else Path(start).read_bytes()
    patch = TurricanPatch(tzx)
    sym, lv = patch.sym, patch.levels
    exp = real_handovers(first.read_bytes(), tzx)
    sp = exp[0][2][12]
    b5 = bytes(nxc.snapshot_of(raw, nxc.KIND_Z80).banks[5])
    tail = (0x5B00, 88) if not any(b5[0x1B00:0x1B58]) else (sp - 104, 88)   # nxc's plain .nex tail (#22)

    def poke(mem, a, v):
        mem.pages[{0x4000: 10, 0x6000: 11, 0x8000: 4, 0xA000: 5}.get(a & 0xE000, (a >> 13) - 6 + 2)][a & 0x1FFF] = v

    def b1(mem, a, data):                       # bank 1 (pages 2, 3) at 0xC000
        for k, v in enumerate(data):
            mem.pages[2 + ((a + k - 0xC000) >> 13)][(a + k) & 0x1FFF] = v

    def edit_of(more=None, trainer=False):
        def edit(mem):
            for a in range(tail[0], tail[0] + tail[1]):
                poke(mem, a, 0xAA)
            if trainer:
                for b, o, v in patch.trainer_pokes():
                    mem.pages[2 * b + (o >> 13)][o & 0x1FFF] = v
            if more:
                more(mem)
        return edit

    def compare(got, trainer=False):            # -> (events equal, differences)
        bad = 0
        for (ev, gb, gr, g7), (_, eb, er, e7) in zip(got, exp):
            extra = {lv[ev][2]['counter']} if trainer and isinstance(ev, int) and ev > 1 else set()
            d = _diffs(gb, eb) - _allowed(sym, lv, ev, sp)
            if extra and _rd(gb, extra) != 0:
                bad += 1
            bad += len(d - extra) + (g7 != e7) + sum(1 for i in range(28) if i not in (13, 25) and
                                                     (i != 15 or ev == 'start') and gr[i] != er[i])
        return len(got) == len(exp) and bad == 0, bad

    def _rd(banks, addrs):
        a = next(iter(addrs))
        b, o = (5, a - 0x4000) if a < 0x8000 else (2, a - 0x8000) if a < 0xC000 else (0, a - 0xC000)
        return banks[b][o]

    def run(edit):
        try:
            return fed_handovers(raw, tzx, edit=edit)
        except _TapeWait:
            return None
    c = collections.Counter()
    for trainer in (False, True):
        got = run(edit_of(trainer=trainer))
        ok, bad = compare(got, trainer) if got else (False, None)
        name = 'delivery, trainer %s' % ('on' if trainer else 'off')
        c['%s: the start alone as the real tape (%d handovers: main, levels 1.1-5.2, the ending\'s main block, 1.1; '
          'RAM, registers)' % (name, len(exp) - 1) if ok else '%s: %s!' % (
              name, 'waits for the tape' if got is None else 'differs in %d places' % bad)] += 1
    if neg:
        ent = sym['b1_tab'] + 8 + 2            # the main block's stub field: tc_dummy (plain_t writes no gate)
        got = run(edit_of(lambda m: b1(m, ent, struct.pack('<H', sym['tc_dummy']))))
        c['negative: no gate in the main block\'s stub waits for the tape' if got is None else
          'negative: no gate in the main block\'s stub loaded the game!'] += 1
        ft = sym['f_tab'] + 3 * 3
        page = block_pages(patch.blocks)[0][3] + 1
        got = run(edit_of(lambda m: b1(m, ft, bytes([page]))))
        c['negative: the feeder\'s page for flag 3 one on differs' if got is None or not compare(got)[0] else
          'negative: the feeder\'s page for flag 3 one on matched!'] += 1
        ft = sym['f_tab'] + 3 * 1 + 1            # its length 0: the last level's code stays and the request reaches
        try:                                     # no handover; the screen 2M instructions on
            got = fed_handovers(raw, tzx, edit=edit_of(lambda m: b1(m, ft, b'\x00\x00')), stuck=2_000_000)
        except _TapeWait:
            got = None
        i = len(exp) - 2                       # the ending's reload
        n = 0 if got is None or len(got) <= i else \
            sum(1 for k in range(0x1B00) if got[i][1][5][k] != exp[i][1][5][k])
        c['negative: the main block skipped at the ending\'s reload changes %d screen bytes' % n if n else
          'negative: the main block skipped at the ending\'s reload left the screen as the real tape\'s!'] += 1
    return c


def negative_controls(dl, n=3):
    """delivery_tests' negative controls: all n ran and each was caught (a failed one ends in '!'). -> errors"""
    neg = [k for k in dl if k.startswith('negative')]
    return (['negative controls: %d ran, %d expected!' % (len(neg), n)] if len(neg) != n else []) +         [k for k in neg if k.endswith('!')]


def build(src, tzx, nex, fix_on=FIX_ON, options=0, start_flag=2, notape=False, steady=False, enhanced=None,
          music=None):
    """The NEX from the start snapshot and the player's TZX; fix_on=() gives the plain control (the tape service
    only), options = the trainer bits; start_flag: a test build whose new game (and continue) loads that level first;
    notape: no tape messages (1.1's default; off, the build is 1.0's byte for byte); steady: Steady speed (1.1's
    menu choice); enhanced: (sheet PNG, layout) for Enhanced colours (1.2's menu choice); music: the ST trace file for
    ST music (1.4's menu choice). -> the patch object (its tables feed the verifier)."""
    from . import z80tonex
    patch = TurricanPatch(tzx, fix_on, options, start_flag, notape, steady, enhanced, music)
    z80tonex.convert(str(src), str(nex), quiet=True, patch=patch)
    data = z80tonex.automap_off(Path(nex).read_bytes())
    if options & TRAINERS[0][1]:                    # the trainer build is the base with the TRN1 POKEs, as nxc applies
        data = nex_poke(data, patch.trainer_pokes())
    Path(nex).write_bytes(data)
    patch.output = Path(nex).resolve()
    return patch


def nex_poke(data, pokes):
    """POKEs [(5, offset, value)] into a NEX's bank 5 (its first bank, after any loading screen) -> bytes."""
    from . import nxc
    out = bytearray(data)
    first = 512 + nxc.screen_size(out[10])
    if not out[18 + 5]:
        raise ValueError('the NEX has no bank 5')
    for b, o, v in pokes:
        if b != 5:
            raise ValueError('nex_poke: bank 5 only')
        out[first + o] = v
    return bytes(out)


def enhanced_bytes(base, checked, default, product):
    """The Enhanced colours' changes are one set: what the checked build (1.0's + Enhanced) changes from 1.0's equals
    what the product (the default + Enhanced) changes from the default, byte for byte and bank for bank.
    -> (equal, {'bytes': changed bytes, 'banks': banks added})"""
    from . import nxc
    a, b, c, d = (nxc.nex_banks(x) for x in (base, checked, default, product))
    diff = lambda x, y: {(k, o, y[k][o]) for k in y for o in range(16384) if k not in x or x[k][o] != y[k][o]}
    one, two = diff(a, b), diff(c, d)
    return one == two and set(b) - set(a) == set(d) - set(c), {'bytes': len(two), 'banks': len(set(d) - set(c))}


def music_bytes(base, checked, default, product, patches):
    """The ST music's changes are one set: outside the poke page (bank 9's upper half, whose lists the no-tape
    changes lay out differently) what the checked build (1.0's + ST music) changes from 1.0's equals what the product
    (the default + ST music) changes from the default; in it, each level's list gains the same entries in both.
    patches: the four builds' TurricanPatch objects in the same order. -> (equal, {'bytes', 'entries'})"""
    from . import nxc
    a, b, c, d = (nxc.nex_banks(x) for x in (base, checked, default, product))
    page = lambda k, o: k == ALT_LOW_BANK and o >= 8192
    diff = lambda x, y: {(k, o, y[k][o]) for k in y for o in range(16384)
                         if (k not in x or x[k][o] != y[k][o]) and not page(k, o)}
    one, two = diff(a, b), diff(c, d)
    pa, pb, pc, pd = patches
    added = lambda x, y: {f: sorted(set(y.lists[f]) - set(x.lists[f])) for f in y.lists}
    ea, eb = added(pa, pb), added(pc, pd)
    same = one == two and set(b) == set(a) and set(d) == set(c) and ea == eb
    return same, {'bytes': len(two), 'entries': sum(len(v) for v in eb.values())}


def enhanced_palette_check(patch, written=None):
    """The index page's palette slices against the sheet's colours (each painted colour in its slice's place, 0 and 1
    black), and, given the entries a run wrote ({index: (byte, byte)}), those against the page. -> [faults]"""
    out, want = [], {}
    for si, sl in enumerate(patch.en_slices):
        cols = [(0, 0, 0), (0, 0, 0)] + [patch.en_rgb[n] for n in sl]
        for j, c in enumerate(cols):
            want[16 * (si + 1) + j] = tuple(_rgb9(c))
    page = patch.extra_banks[EN_INDEX_PAGE // 2][(EN_INDEX_PAGE & 1) * 8192:]
    for k, v in want.items():
        if tuple(page[1 + 2 * (k - 16):3 + 2 * (k - 16)]) != v:
            out.append('Enhanced palette page entry %d' % k)
    if written is not None:
        for k, v in want.items():
            if tuple(written.get(k, ())) != v:
                out.append('Enhanced palette entry %d as written' % k)
                break
    return out


def notape_bytes(base, default):
    """Where the default build (no tape messages) differs from 1.0's: {'lists': bytes in the poke page (bank 9's
    upper half, ALT_LOW_BANK), 'hook page': bytes in page 21 (bank 10's upper half), 'other': anything else}."""
    from . import nxc
    if base[:512] != default[:512] or len(base) != len(default):
        return {'lists': 0, 'hook page': 0, 'other': max(len(base), len(default))}
    a, b = nxc.nex_banks(base), nxc.nex_banks(default)
    out = {'lists': 0, 'hook page': 0, 'other': 0}
    for bank in a:
        for o in range(16384):
            if a[bank][o] != b[bank][o]:
                out['lists' if bank == ALT_LOW_BANK and o >= 8192 else 'hook page' if bank == 10 and o >= 8192 else
                    'other'] += 1
    return out


# ---------------------------------------------------------------------------------------------------------------
# The .nxc for the player's TZX (docs/NXC_PATCHES.md): the clash fix build as the base, the trainer as a TRN1 POKE
# ---------------------------------------------------------------------------------------------------------------
NXC_TITLE = 'Turrican II: The Final Fight'
NXC_TRAINER = 'Infinite lives and time'     # TRAINERS[0] on the menu (25 characters at most)
NXC_STEADY = 'Steady speed'                 # the toggle (1.1)
NXC_COLOURS = 'Enhanced'                    # the colour set (1.2): the menu's Enhanced colours line shows its name
NXC_MUSIC = 'Atari ST music'                # the toggle (1.4): the Atari ST score (turrican_2_music)


def _fix_off_z80(got):
    """What original_with_pokes returns for the clash fix off, as the start's .z80: it is that file, or, for a 128K start with
    banks above 7 and room for the tail, the plain .nex, whose banks 0-7 and header (in the stub's bank) make the .z80 again."""
    if got[:8] != b'NextV1.2':
        return got
    from . import nxc
    banks = nxc.nex_banks(got)
    return nxc.start_snapshot(bytes(banks[got[139]][nxc.PLAIN_STUB_HEAD:][:nxc.START_SIZE]), banks)


def package(start, tzx, out_dir, info, proof=None, helps=None, name='Turrican II.nxc', start_flag=2, notape=True,
            steady=True, enhanced=None, music=None):
    """The .nxc: banks from the player's TZX (the blocks' banks too), the clash fix build as the base, the trainer as
    TRN1 POKEs (TurricanPatch.trainer_pokes), the clash fix off's start = the tape start (tape_start: the trainer's
    routine and the feeder in bank 1, entered at tape_init; written beside the .nxc as turrican_2_tape_start.z80).
    Checks that every menu selection rebuilds: the fix on, trainer off and on, gives the builds with options 0 and 1;
    the fix off gives the tape start, with the trainer its POKEs in place and nothing else. start_flag: a test copy
    whose new game loads that level first; notape: the fix on without the tape messages (1.1's default); steady: the
    Steady speed toggle (NXC_STEADY: the base build with Steady speed, a toggle that changes the game's pace, so its
    proof line toggle_1 is needed),
    every combination with the trainer rebuilt too; enhanced: (sheet PNG, layout) for the Enhanced colours line (the
    base build with them: a colour set that adds its banks, NXC_COLOURS), every combination rebuilt; music: the ST
    trace for the ST music toggle (NXC_MUSIC: display and sound only, kind 3; OPR1 with no rule, so all three may be on
    together), every combination rebuilt. -> (path, {selection: MD5}, tape summary)"""
    from . import nxc, nxcout
    nxc.ZX0_DIR = nxcout.zx0_dir()
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    nexes = {}
    for opt in (0, 1):
        for st in ((False, True) if steady else (False,)):
            for en in ((None, enhanced) if enhanced else (None,)):
                for mu in ((None, music) if music else (None,)):
                    nexes[opt, st, bool(en), bool(mu)] = out / ('turrican_2_sprites%s%s%s%s.nex' % (
                        '_steady' if st else '', '_enhanced' if en else '', '_music' if mu else '',
                        '_trainer' if opt else ''))
                    p = build(start, tzx, nexes[opt, st, bool(en), bool(mu)], options=opt, start_flag=start_flag,
                              notape=notape, steady=st, enhanced=en, music=mu)
                    if not st and not en and not mu:
                        patch = p
    banks = sorted({p // 2 for flag, p0 in patch.block_pages.items()
                    for p in range(p0, p0 + (len(patch.blocks[flag]) + 8191) // 8192)})
    raw = Path(tzx).read_bytes()
    pokes = patch.trainer_pokes()
    if len(pokes) > nxc.POKES_HELD:
        raise ValueError('Turrican II: %d trainer POKEs, more than a loader holds (%d)' % (len(pokes), nxc.POKES_HELD))
    trainer = nxc.trn1(NXC_TRAINER, pokes)
    summary = {}
    off = out / 'turrican_2_tape_start.z80'
    tstart = tape_start(start, patch, off)
    toggles = {NXC_STEADY: (str(nexes[0, True, False, False]), True)} if steady else {}
    if music:
        toggles[NXC_MUSIC] = (str(nexes[0, False, False, True]), False)
    colours = {NXC_COLOURS: str(nexes[0, False, True, False])} if enhanced else None
    f, _ = nxcout.nxc_make(str(tzx), str(nexes[0, False, False, False]), {'file': Path(tzx).name, 'title': NXC_TITLE}, info,
                    proof=proof, start=str(off), tape_banks=banks, tape_summary=summary, trainer_blocks=[trainer],
                    toggles=toggles or None, colours=colours, rules=[] if music else None)
    if helps:
        f = nxc.set_help(f, raw, helps)
    md5 = lambda b: hashlib.md5(b).hexdigest()
    sel = {}
    for (opt, st, en, mu), nex in sorted(nexes.items()):
        got = nxc.apply(f, game=raw, chosen=[1] if opt else [],
                        toggles=((NXC_STEADY,) if st else ()) + ((NXC_MUSIC,) if mu else ()),
                        colours=NXC_COLOURS if en else None)
        if got != nex.read_bytes():
            raise ValueError('Turrican II .nxc: the fix on, trainer %s, steady %s, enhanced %s, ST music %s, does not '
                             'rebuild its build' % (opt, st, en, mu))
        sel['fix on, trainer %s%s%s%s' % ('on' if opt else 'off', ', steady speed' if st else '',
                                          ', enhanced colours' if en else '', ', ST music' if mu else '')] = md5(got)
    want = nxc.snapshot_of(tstart, nxc.KIND_Z80)
    for chosen in ([], [1]):
        z80 = _fix_off_z80(nxc.original_with_pokes(f, raw, chosen))
        got = nxc.snapshot_of(z80, nxc.KIND_Z80)
        expect = {b: bytearray(want.banks[b]) for b in range(8)}
        for b, o, v in (pokes if chosen else ()):
            expect[b][o] = v
        if any(bytes(got.banks[b]) != bytes(expect[b]) for b in range(8)) or \
                nxc.start_header(z80) != nxc.start_header(tstart) or (not chosen and z80 != tstart):
            raise ValueError('Turrican II .nxc: the fix off, trainer %s, is not the tape start' % bool(chosen))
        sel['fix off, trainer %s' % ('on' if chosen else 'off')] = md5(z80)
    path = out / name
    path.write_bytes(f)
    return path, sel, summary


# ---------------------------------------------------------------------------------------------------------------
# auto (docs/ENGINE_CONTRACT.md): the record's rebuild and verify recipes
# ---------------------------------------------------------------------------------------------------------------
from . import hooklib  # noqa: E402
CMP = hooklib.CMP_R                     # every register with R, IFF and IM (turrican_2_verify.compare2)
RECORDINGS = {'1.1': 2, '1.2': 3, '2.1': 4, '2.2': 5, '3.1': 6, '3.2': 7, '3.3': 8, '4.1': 9, '4.2': 10, '5.1': 11,
              '5.2': 12}                        # recording name -> its level's flag


def unpack_writes(data, lo, hi, rom=None):
    """Addresses in lo..hi-1 a block's prefix and unpacker write (the same byte from two different fills)."""
    from skoolkit import ROM128
    from skoolkit.simulator import Simulator
    rom = rom if rom is not None else Path(ROM128[1]).read_bytes()
    runs = []
    for fill in (0x00, 0xA5):
        m = bytearray([fill]) * 65536
        m[:0x4000] = rom
        m[LOAD:LOAD + len(data)] = data
        sim = Simulator(m, {'PC': LOAD, 'SP': 0xBFFF})
        r, ops = sim.registers, sim.opcodes
        while r[24] != HANDOVER:
            ops[m[r[24]]]()
        runs.append(m)
    return {a for a in range(lo, hi) if runs[0][a] == runs[1][a]}


def rom_known():
    """The record's rom_paths_known as nextboot.rom_paths takes them: [(image, lo, hi, why)]."""
    from . import recstore
    rec = next(r for r in recstore.all_records() if r['name'] == 'turrican_2')
    return [(k['image'], int(k['from'], 16), int(k['to'], 16), k['why']) for k in rec.get('rom_paths_known', [])]


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """One level recording in lockstep (turrican_2_verify.rzx_check; the level from the file name, as RECORDINGS).
    -> (Counter of its counts, examples)"""
    from collections import Counter
    from . import turrican_2_verify as V
    res = V.rzx_check(str(patch.output), patch, rzx_path, RECORDINGS[Path(rzx_path).stem], stop)
    return Counter({k: v for k, v in res.items() if isinstance(v, int)}), res['examples']


def unit_tests(patch, nex, z80):
    """The paths the recordings do not reach: both boots, every flag served and refused, every block's installer
    with the trainer off and on, the trainer POKEs at boot, and the negative control (another block's list must
    fail). -> Counter, failures end in '!'"""
    from collections import Counter
    from . import turrican_2_verify as V
    out = Counter(V.unit_tests(patch, nex))
    if V.boot_check(nex, z80, patch):
        out['boot!'] += 1
    return out


def _pool(jobs):
    """turrican_2_verify.run_job over jobs in a process pool (NEXCLASH_WORKERS=1: serial). -> {name: result}"""
    import concurrent.futures
    import os
    from . import turrican_2_verify as V
    workers = int(os.environ.get('NEXCLASH_WORKERS', 0)) or min(len(jobs), os.cpu_count() or 1)
    if workers <= 1:
        return dict(V.run_job(j) for j in jobs)
    with concurrent.futures.ProcessPoolExecutor(workers) as pool:
        return dict(pool.map(V.run_job, jobs))


def auto(a, z80, name, out, say):
    """The plain control (the tape service only), the clash fix build (1.0's) and the default build (1.1: no tape
    messages; 1.0's bytes but for those) with boot checks; the tape start (the .nxc's start, the fix off's delivery in
    it: NAME_tape_start.z80, NAME_tape_outputs.json) and its delivery_tests (the trainer off and on, negative
    controls); the .nxc's menu selections rebuilt; the unit tests; with recordings (a.rzx, a.quick = frames each)
    every recording in lockstep, the scripted route through game over and a second game, and the default build against
    1.0's through every level change (notape_check). -> True on PASS."""
    import tempfile
    from collections import Counter
    from . import runchecks
    from . import turrican_2_verify as V
    tapes = [t for t in (getattr(a, 'tape', None) or []) if hashlib.md5(Path(t).read_bytes()).hexdigest() == TZX]
    if not tapes:
        raise ValueError('Turrican II needs the original Rainbow Arts TZX (--tape), MD5 %s' % TZX)
    tzx = tapes[0]
    folder = Path(out)
    folder.mkdir(parents=True, exist_ok=True)
    plain, sprites = folder / (name + '.nex'), folder / (name + '_sprites.nex')
    default, steady = folder / (name + '_default.nex'), folder / (name + '_steady.nex')
    enhanced, en_check = folder / (name + '_enhanced.nex'), folder / (name + '_enhanced_check.nex')
    music, mu_check = folder / (name + '_music.nex'), folder / (name + '_music_check.nex')
    en = [next((Path(t) for t in (getattr(a, 'tape', None) or []) if Path(t).name == n), None)
          for n in (EN_SHEET, EN_LAYOUT)]
    from . import turrican_2_music as TM
    mu = next((str(t) for t in (getattr(a, 'tape', None) or []) if Path(t).name == TM.TRACE), None)
    if mu is None:
        raise ValueError('Turrican II needs the ST music trace (--tape %s; turrican_2_music.trace)' % TM.TRACE)
    if None in en:
        raise ValueError('Turrican II needs the owner\'s painted sheet and its layout (--tape %s, %s)' % (EN_SHEET,
                                                                                                         EN_LAYOUT))
    say('Game      : Turrican II - The Final Fight (Rainbow Arts, 128K, the original TZX)')
    errors = []
    patch = build(z80, tzx, plain, fix_on=())
    for kind, file, p in (('Plain', plain, patch), ('Sprites', sprites, None), ('Default', default, 'notape'),
                          ('Steady', steady, 'steady'), ('Enhanced', enhanced, 'enhanced'),
                          ('Enh check', en_check, 'en_check'), ('ST music', music, 'music'),
                          ('Mus check', mu_check, 'mu_check')):
        if p is None:
            p = patch = build(z80, tzx, sprites)
        elif p == 'notape':
            p = patch_nt = build(z80, tzx, default, notape=True)
        elif p == 'steady':
            p = build(z80, tzx, steady, notape=True, steady=True)
        elif p == 'enhanced':
            p = build(z80, tzx, enhanced, notape=True, enhanced=en)
        elif p == 'en_check':
            p = patch_e = build(z80, tzx, en_check, enhanced=en)
        elif p == 'music':
            p = patch_mp = build(z80, tzx, music, notape=True, music=mu)
        elif p == 'mu_check':
            p = patch_m = build(z80, tzx, mu_check, music=mu)
        bad = V.boot_check(file, z80, p)
        errors += bad
        say('%-10s: %s %s  boot %s' % (kind, file.name, hashlib.md5(file.read_bytes()).hexdigest(),
                                      'OK (with and without NEXLOAD)' if not bad else 'MISMATCH %r' % bad[:2]))
    same, ebits = enhanced_bytes(sprites.read_bytes(), en_check.read_bytes(), default.read_bytes(),
                                 enhanced.read_bytes())
    errors += [] if same else ['Enhanced colours: the product\'s changes are not the checked build\'s']
    pal_bad = enhanced_palette_check(patch_e)
    errors += pal_bad
    say('Enhanced  : %(pictures)d painted pictures (%(ink pixels)d ink, %(black pixels)d black pixels from the sheet and the '
        'levels\' graphic bytes), %(palette slices)d palette slices; ' % patch_e.en_report +
        'the product\'s %d changed bytes and %d added banks are the checked build\'s; palette page = the sheet\'s '
        'colours -> %s' % (ebits['bytes'], ebits['banks'], 'PASSED' if same and not pal_bad else 'FAILED'))
    same, mbits = music_bytes(sprites.read_bytes(), mu_check.read_bytes(), default.read_bytes(), music.read_bytes(),
                              (patch, patch_m, patch_nt, patch_mp))
    errors += [] if same else ['ST music: the product\'s changes are not the checked build\'s']
    rep = patch_mp.music_report
    say('ST music  : %(tunes)d tunes, %(frames)d frames, %(stream bytes)d stream bytes (8 streams a tune, LZ), '
        '%(drum samples)d drum samples (%(sample bytes)d bytes), %(placed)d of %(room)d bytes of room; ' % rep +
        'every stream decodes; the product\'s %d changed bytes and %d poke list entries are the checked build\'s -> '
        '%s' % (mbits['bytes'], mbits['entries'], 'PASSED' if same else 'FAILED'))
    ts = folder / (name + '_tape_start.z80')          # the .nxc's start: the delivery in it (three layers)
    tape_start(z80, patch, ts)
    dl = delivery_tests(ts, tapes)
    say('Tape start: %s %s (tape_init and the feeder in bank 1, the gate in the printer buffer)' % (
        ts.name, hashlib.md5(ts.read_bytes()).hexdigest()))
    dfail = [k for k in dl if k.endswith('!')] + negative_controls(dl)
    errors += dfail
    say('Delivery  : %s -> %s' % (', '.join('%s %d' % kv for kv in sorted(dl.items())),
                                  'FAILED' if dfail else 'PASSED'))
    runchecks.measured(runchecks.RUN, 'delivery', sum(dl.values()), len(dfail))
    banks = sorted({p // 2 for flag, p0 in block_pages(patch.blocks)[0].items()
                    for p in range(p0, p0 + (len(patch.blocks[flag]) + 8191) // 8192)})
    (folder / (name + '_tape_outputs.json')).write_text(json.dumps(
        {'tape': {'start': ts.name, 'tape_banks': banks}}, indent=1), newline='\n')
    diff = notape_bytes(sprites.read_bytes(), default.read_bytes())
    errors += [] if diff['other'] == 0 else ['default build: %d bytes outside the no-tape changes' % diff['other']]
    say('Default   : 1.0\'s build (the sprites output) but for the no-tape changes: %d bytes in the poke lists, %d in '
        'the hook page, %d elsewhere -> %s' % (diff['lists'], diff['hook page'], diff['other'],
                                               'PASSED' if diff['other'] == 0 else 'FAILED'))
    with tempfile.TemporaryDirectory(prefix='turrican2-nxc-') as d:
        path, sel, summary = package(z80, tzx, d, {'publisher': 'check', 'version': 'check'},
                                     proof={'toggle_1': 'check'}, enhanced=en, music=mu)
        if sel['fix on, trainer off'] != hashlib.md5(default.read_bytes()).hexdigest():
            errors.append('nxc base')
    say('NXC       : %d selections rebuilt (clash fix on x trainer off/on x Steady speed off/on x Enhanced colours '
        'off/on x ST music off/on; clash fix off x trainer off/on), %d trainer POKEs, %d bytes carried' % (len(sel),
                                                                                         len(patch.trainer_pokes()),
                                                                  summary.get('residual', 0)))
    rzxs = {Path(r).stem: r for r in (a.rzx or [])}
    jobs = []
    if rzxs:
        quick = getattr(a, 'quick', None)
        jobs += [('rzx', n, patch, str(sprites), r, RECORDINGS[n], quick) for n, r in rzxs.items()]
        jobs += [('rzx', 'enh ' + n, patch_e, str(en_check), r, RECORDINGS[n], quick) for n, r in rzxs.items()]
        jobs += [('route', 'enh route', patch_e, str(en_check))]
        jobs += [('rzx', 'mus ' + n, patch_m, str(mu_check), r, RECORDINGS[n], quick) for n, r in rzxs.items()]
        jobs += [('route', 'mus route', patch_m, str(mu_check))]
        jobs += [('route', 'route', patch, str(sprites))]
        jobs += [('notape', 'notape boot', patch, str(sprites), patch_nt, str(default), None, None)]
        jobs += [('steady', 'steady ' + n, str(z80), str(tzx), RECORDINGS[n], getattr(a, 'quick', None) and 60 or
                  V.STEADY_UPDATES) for n in sorted(rzxs)]
        if '1.2' in rzxs:
            jobs += [('unit2', 'unit2', patch, str(sprites), rzxs['1.2'])]
    res = _pool(jobs) if jobs else {}
    u = unit_tests(patch, str(sprites), z80)
    ufail = [k for k in u if k.endswith('!')]
    errors += ufail
    say('Unit      : %s -> %s' % (', '.join('%s %d' % kv for kv in u.items()), 'FAILED %r' % ufail if ufail else
                                  'PASSED'))
    runchecks.measured(runchecks.RUN, 'unit', sum(u.values()), len(ufail))
    if 'unit2' in res:
        u2 = res['unit2']['unit2']
        f2 = [k for k in u2 if k.endswith('!')]
        errors += f2
        say('Unit2     : %d cases (window, HALT hook, DMA fallback, R, colour, attribute source, text; negative '
            'controls caught) -> %s' % (len(u2), 'FAILED %r' % f2 if f2 else 'PASSED'))
    tot = Counter()
    for n in sorted(rzxs):
        r = res[n]
        ok = r['frames'] and r['diff'] == 0 and r['px_bad'] == 0 and r['attr_bad'] == 0 and not r.get('off_bad') \
            and not r.get('present_count_bad') and (getattr(a, 'quick', None) or 'end_state' in r)
        tot.update(frames=r['frames'], equal=r['equal'], presents=r['presents'], px=r['px_checked'],
                   bad=r['px_bad'] + r['attr_bad'] + r['diff'], text=r.get('text_px', 0))
        if not ok:
            errors.append('verify ' + n)
        say('Verify    : %s.rzx %d/%d frames equal (registers with R, all 128K), %d presents, %d sprite pixels, '
            '%d wrong -> %s' % (n, r['equal'], r['frames'], r['presents'], r['px_checked'],
                                r['px_bad'] + r['attr_bad'], 'PASSED' if ok else 'FAILED'))
    etot = Counter()
    for n in sorted(rzxs):
        r = res['enh ' + n]
        ok = r['frames'] and r['diff'] == 0 and r['px_bad'] == 0 and r['attr_bad'] == 0 and not r.get('off_bad') \
            and not r.get('present_count_bad') and (getattr(a, 'quick', None) or 'end_state' in r) and \
            not enhanced_palette_check(patch_e, r['spr_pal'])
        etot.update(frames=r['frames'], equal=r['equal'], presents=r['presents'], px=r['px_checked'],
                    bad=r['px_bad'] + r['attr_bad'] + r['diff'], text=r.get('text_px', 0))
        if not ok:
            errors.append('enhanced ' + n)
    if rzxs:
        r = res['enh route']
        rok = r['diff_frames'] == 0 and r['px_bad'] == 0 and r['attr_bad'] == 0 and not r.get('off_bad')
        errors += [] if rok else ['enhanced route']
        say('Enhanced  : %d recordings %d/%d frames equal (registers with R, all 128K), %d presents, %d sprite pixels '
            'against the painted pictures, %d wrong; the route %d/%d frames, %d pixels, %d wrong; the palette slices '
            'as written -> %s' % (len(rzxs), etot['equal'], etot['frames'], etot['presents'], etot['px'], etot['bad'],
                                  r['equal_frames'], r['frames'], r['px_checked'], r['px_bad'] + r['attr_bad'],
                                  'PASSED' if rok and not [e for e in errors if e.startswith('enhanced')] else
                                  'FAILED'))
        runchecks.measured(runchecks.RUN, 'enhanced', etot['frames'] + r['frames'],
                           len([e for e in errors if e.startswith('enhanced')]))
    mt = Counter()
    for n in sorted(rzxs):
        r = res['mus ' + n]
        m = r['music']
        ok = r['frames'] and r['diff'] == 0 and r['px_bad'] == 0 and r['attr_bad'] == 0 and not r.get('off_bad') \
            and not r.get('present_count_bad') and (getattr(a, 'quick', None) or 'end_state' in r) and \
            m['matched'] and not m['unmatched'] and not m['uploads_bad']
        mt.update(frames=r['frames'], equal=r['equal'], presents=r['presents'], px=r['px_checked'],
                  bad=r['px_bad'] + r['attr_bad'] + r['diff'], ticks=m['matched'], tbad=m['unmatched'],
                  up=m['uploads'], ubad=m['uploads_bad'])
        if not ok:
            errors.append('music ' + n)
    if rzxs:
        r = res['mus route']
        rok = r['diff_frames'] == 0 and r['px_bad'] == 0 and r['attr_bad'] == 0 and not r.get('off_bad')
        errors += [] if rok else ['music route']
        say('ST music  : %d recordings %d/%d frames equal (registers with R, all 128K but the music\'s own banks 1, 3, 4, 6), '
            '%d presents, %d sprite pixels, %d wrong; the second AY after each of %d player ticks equal to the level\'s '
            'tune\'s frames in order (%d not), %d Copper lists each a run of a drum sample (%d not); the route %d/%d '
            'frames -> %s' % (len(rzxs), mt['equal'], mt['frames'], mt['presents'], mt['px'], mt['bad'], mt['ticks'],
                              mt['tbad'], mt['up'], mt['ubad'], r['equal_frames'], r['frames'],
                              'PASSED' if rok and not [e for e in errors if e.startswith('music')] else 'FAILED'))
        runchecks.measured(runchecks.RUN, 'music', mt['frames'] + r['frames'],
                           len([e for e in errors if e.startswith('music')]))
    if rzxs:
        runchecks.measured(runchecks.RUN, 'lockstep', tot['frames'], tot['bad'] + len([e for e in errors if
                                                                                     e.startswith('verify')]))
        r = res['route']
        ok = r['diff_frames'] == 0 and r['px_bad'] == 0 and r['attr_bad'] == 0 and not r.get('off_bad')
        errors += [] if ok else ['route']
        say('Route     : %d/%d frames equal from the boot (loads %s: time out, continue, game over, title, a second '
            'game), %d presents, %d sprite pixels, %d wrong -> %s' % (
                r['equal_frames'], r['frames'], ', '.join(str(x[2]) for x in r['orig_loads']), r['presents'],
                r['px_checked'], r['px_bad'] + r['attr_bad'], 'PASSED' if ok else 'FAILED'))
        runchecks.measured(runchecks.RUN, 'route', r['frames'], 0 if ok else 1)
        # The ROM paths (nextboot.rom_paths) of both builds over each recording up to its level's end: the next
        # block's LD-BYTES call is the tape service's (ld_bytes; the route and unit tests check its contract).
        jobs = [('notape', 'notape ' + n, patch, str(sprites), patch_nt, str(default), res[n]['kept_state'],
                  RECORDINGS[n]) for n in sorted(rzxs) if 'kept_state' in res[n]]
        known, nexes = rom_known(), [str(plain), str(sprites)]
        for n, r in rzxs.items():
            stop = int(res[n]['end'].rsplit(' ', 1)[1]) if 'end' in res[n] else getattr(a, 'quick', None)
            jobs += [('rom', 'rom ' + n, nexes, r, stop, z80, known)]
        res.update(_pool(jobs) if jobs else {})
        _rom_check(res, rzxs, nexes, patch, say, errors)
        # No tape messages: the default build against 1.0's from each recording's state before its START TAPE and
        # along the route from the boot (turrican_2_verify.notape_check).
        nt, bad_nt = Counter(), []
        for k in sorted(x for x in res if x.startswith('notape ')):
            ok, c = V.notape_ok(res[k])
            nt.update(c)
            nt['runs'] += 1
            if not ok:
                bad_nt.append(k)
        errors += bad_nt
        say('No tape   : %d runs, %d block changes, %d message frames skipped; after each, %d frames in lockstep with '
            '1.0 (registers, all 128K, %d presents\' pictures), only the message routines\' own variables and the '
            'stack below SP left different (%d bytes) -> %s' % (nt['runs'], nt['changes'], nt['skipped'], nt['lock'],
                                                               nt['presents'], nt['left'],
                                                               'FAILED %r' % bad_nt if bad_nt else 'PASSED'))
        runchecks.measured(runchecks.RUN, 'notape', nt['lock'], len(bad_nt))
        # Steady speed: the game's work per update as the default build's (turrican_2_verify.steady_check).
        sc, bad_st = Counter(), []
        for k in sorted(x for x in res if x.startswith('steady ')):
            r = res[k]
            sc.update(updates=r['updates'], equal=r['equal'], present_bad=r['present_bad'])
            if not r['updates'] or r['equal'] != r['updates'] or r['present_bad']:
                bad_st.append(k)
        errors += bad_st
        say('Steady    : %d levels, %d/%d updates equal to the default build\'s (registers but R, all 128K but the ROM '
            'interrupt\'s counts and the stack below SP; same keys each update), %d presents\' pictures different '
            '-> %s' % (len([k for k in res if k.startswith('steady ')]), sc['equal'], sc['updates'],
                       sc['present_bad'], 'FAILED %r' % bad_st if bad_st else 'PASSED'))
        runchecks.measured(runchecks.RUN, 'steady', sc['updates'], len(bad_st))
    say('Result    : ' + ('FAILED %r' % errors[:6] if errors else 'PASSED' if rzxs else 'rebuilt, no recording'))
    return not errors


def _rom_check(res, rzxs, nexes, patch, say, errors):
    """The ROM path check's status from the per-recording replays. A read of the start-up tail is no fault when every
    block's unpack writes the whole tail (each recording starts after its level's block unpacked over it)."""
    from . import nextboot, runchecks
    tail = nextboot.tail_of(nexes[1])
    lo, hi = tail[1], tail[1] + tail[2]
    covered = all(len(unpack_writes(patch.blocks[f], lo, hi)) == hi - lo for f in range(1, 13))
    report = {}
    for n in sorted(rzxs):
        for nex, (kind, lines, faults, cover) in res['rom ' + n]['report'].items():
            k, l0, f0, c0 = report.setdefault(nex, (kind, [], {}, {}))
            l0 += lines
            for rec, fl in faults.items():
                fl = [x for x in fl if not (covered and x[0] == 'tail')]
                if fl:
                    f0[rec] = fl
            c0.update(cover)
    status, why, cov = runchecks.rom_paths(report, list(rzxs.values()), nexes)
    if covered:
        why = (why + '; ' if why else '') + 'tail reads: every block unpacks over 0x%04X-0x%04X' % (lo, hi - 1)
    runchecks.add(runchecks.RUN, 'rom_paths', status, why, coverage=cov)
    if status != 'pass':
        errors.append('rom_paths')
    say('ROM paths : %s (both builds, %d recordings to their level ends; the LD-BYTES call for the next block is the '
        'tape service\'s)%s' % (status.upper(), len(rzxs), ': ' + why if why else ''))
