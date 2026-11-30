"""Install chapter 5 (rope, helicopter, ending) after the second side's BK3 checksum."""
import json
import struct

from . import darkman


def _hooks(name):
    return json.loads(darkman.PROFILE.with_name(name).read_text())['hooks']


def _put(bank, address, data, what):
    at = address & 0x3fff
    if any(bank[at:at+len(data)]):
        raise ValueError(f'chapter 5 {what} overlaps existing bytes at ${address:04X}')
    bank[at:at+len(data)] = data


def install(patch, blocks):
    hooks = _hooks('darkman_tape_rope.json')
    code = {k: bytes.fromhex(v) for k, v in hooks.items() if k not in ('source', 'syms', 'assembled_with')}
    sym = {k: int(v, 16) for k, v in hooks['syms'].items()}
    rope = _hooks('darkman_sprites.json')
    later = _hooks('darkman_tape_later.json')
    # The hooks call the checkpoint renderer's entry points by address.
    for name in ('rect', 'tile', 'byte_xy', 'rope_rom'):
        if int(rope['syms'][name], 16) != sym[name]:
            raise ValueError(f'rope renderer {name} moved')

    # Ocean's bytes the hooks replace or emulate: C010 EI / HALT / DI and the
    # wake's table read after it, the fade's EXX / DJNZ, and the scene calls.
    for block, pc, base, original in (
            (56, 0xc010, 0xc000, 'fb76f3'),
            (56, 0xc015, 0xc000, 'e6078787876f2600112ff719f9d1e12266c1ed537bc1'),
            (56, 0xcb12, 0xc000, 'd910ca'),
            (52, 0x5c43, 0x5b00, 'cdfcb7'),
            (52, 0x5c65, 0x5b00, 'cdeec4')):
        patch.check_tape(blocks, block, pc-base, original)

    # The matched BK3 directory record selects its original CRC in the loader.
    crc = bytearray(patch.extensions[0x3b00])
    if crc[0x13e:0x140] != bytes.fromhex('43bb'):
        raise ValueError('unexpected second-side BK3 CRC target')
    struct.pack_into('<H', crc, 0x13e, sym['bk3'])
    patch.extensions[0x3b00] = bytes(crc)

    gates = (('fadegate', 'fade_gate'), ('clockgate', 'clock_gate'), ('bridges', 'bk3'))
    entry = int(later['syms']['later_entry'], 16)
    rom = bytearray(patch.extensions[entry])
    for key, label in gates[:2]:
        at = sym[label]-entry
        if not 0 <= at <= len(rom)-len(code[key]) or any(rom[at:at+len(code[key])]):
            raise ValueError(f'chapter 5 gate {label} does not fit the side-two gates')
        rom[at:at+len(code[key])] = code[key]
    patch.extensions[entry] = bytes(rom)
    patch.extensions[sym['bk3']] = code['bridges']

    # Bank 86: the same gates, and the chapter 4 render's chain into $5C43.
    work = bytearray(patch.extra_banks[86])
    for key, label in gates + (('chain', 'chain'),):
        _put(work, sym[label], code[key], label)
    site = bytes.fromhex('ed91501aaf320504')  # NEXTREG $50,26; XOR A; LD ($0405),A
    timer = int(later['syms']['timer'], 16)
    if work.count(site, timer) != 1:
        raise ValueError('cannot locate the chapter 4 render exit')
    at = work.index(site, timer)
    work[at:at+4] = struct.pack('<BHB', 0xcd, sym['chain'], 0)  # CALL chain; NOP
    patch.extra_banks[86] = bytes(work)

    # Bank 88: the rope work bank, with the checkpoint renderer at $2600.
    if {88, 90, 91} & patch.extra_banks.keys():
        raise ValueError('rope work, atlas or ending bank already in use')
    bank = bytearray(16384)
    _put(bank, sym['rope_rom'], bytes.fromhex(rope['rope']), 'renderer')
    for key, label in gates + (('table', 'game_table'), ('predict', 'game_timer'),
                               ('fadeenter', 'fade_enter'), ('wake', 'wake'),
                               ('decode', 'decode'), ('loading', 'loading_wait'),
                               ('hud', 'setup_hud'), ('timer', 'timer_end'),
                               ('loadtable', 'load_table')):
        _put(bank, sym[label], code[key], label)

    # Bank 90: the checkpoint atlas decode at $D000 (MMU 6/7 = 180/181). It
    # decodes into pages 178/179 and returns before the upload; the loading
    # wait enters the upload through $F110, which ends at 14 MHz.
    setup = bytearray.fromhex(rope['setup'])
    pages = bytes.fromhex('ed915254ed915355')
    upload = bytes.fromhex('af013b30ed793e01cd')
    speed = bytes.fromhex('ed9207c9')
    if setup.count(pages) != 1 or setup.count(upload) != 1 or setup.count(speed) != 1:
        raise ValueError('unexpected rope atlas setup')
    at = setup.index(pages)
    setup[at+3], setup[at+7] = 178, 179
    split = setup.index(upload)
    setup[split:split+5] = bytes.fromhex('ed910702c9')        # NEXTREG 7,2; RET
    at = setup.index(speed)
    setup[at:at+4] = struct.pack('<BHB', 0xc3, 0xf100, 0)    # JP $F100
    atlas = bytearray(16384)
    _put(atlas, 0xd000, setup, 'atlas setup')
    _put(atlas, 0xf100, bytes.fromhex('ed910702c9'), 'upload exit')
    if sym['upload'] != 0xf110:
        raise ValueError('rope upload entry moved')
    _put(atlas, 0xf110, upload[:6] + struct.pack('<BH', 0xc3, 0xd000+split+6), 'upload entry')

    # Bank 91: the climbing figure, the cable rows and the fade's foreground columns.
    ending = bytearray(16384)
    for key, label in (('ending', 'ending'), ('cable', 'cable'), ('fadetimer', 'fade_timer'),
                       ('fadetable', 'fade_table')):
        _put(ending, sym[label], code[key], label)
    patch.extra_banks.update({88: bytes(bank), 90: bytes(atlas), 91: bytes(ending)})


def cable_unit_tests(negative=True):
    """The cable-row guards on synthetic states the recordings may not reach. -> Counter; failures end in '!'.
    Each case runs `cable` with the nine helicopter tiles listed and checks whether it retargets entries 4
    and 7 to a private pattern pair (slot 60, then 58) with rows 14-23, X 0-7 cleared. The negative control drops the
    covering-sprite exit and must be caught."""
    import collections
    from skoolkit.simulator import Simulator
    from .hooklib import NextModel, call
    hooks = _hooks('darkman_tape_rope.json')
    sym = {k: int(v, 16) for k, v in hooks['syms'].items()}
    code = bytearray.fromhex(hooks['cable'])
    # The host simulator keeps $0000-$3FFF read-only: move the work page's list to $8400.
    for old, new in (('3a0704', '3a0784'), ('211405', '211485'), ('210005', '210085')):
        if code.count(bytes.fromhex(old)) != 1:
            raise ValueError(f'cable operand {old} not found once')
        code = code.replace(bytes.fromhex(old), bytes.fromhex(new))
    atlas = bytes((7*k + k//128) & 255 for k in range(16384))

    class Model(NextModel):
        def nextreg(self, reg, v):
            if reg in (0x52, 0x53):
                at = 0x4000 if reg == 0x52 else 0x6000
                if v in (178, 179):
                    self.saved[reg] = self.mem[at:at+8192]
                    self.mem[at:at+8192] = atlas[(v-178)*8192:(v-177)*8192]
                else:
                    self.mem[at:at+8192] = self.saved.pop(reg)
            super().nextreg(reg, v)

    def run(body, world_y=80, x=0x40, attr=0x45, other=None, caller=0x1234, stage=0, repeat=1):
        m = [0]*65536
        m[sym['cable']:sym['cable']+len(body)] = body
        m[0x5800:0x5b00] = [attr]*768
        m[0xd167], m[0xd168] = world_y, x
        m[0x3e58], m[0x3e59] = 0x00, 0x7f
        m[0x7f00], m[0x7f01] = caller & 255, caller >> 8
        m[0xc81c] = stage
        entries = [other] if other else []
        for row in range(3):
            for col in range(3):
                pattern = 20 + 3*row + col
                entries.append((2*(x & 0xfc) + 16*col + 32, world_y + 16*row - 16, 0,
                                0xc0 | pattern >> 1, 0x80 | (pattern & 1) << 6))
        sim = Simulator(m, {'SP': 0xff00})
        nm = Model(sim)
        nm.mem, nm.saved = sim.memory, {}
        for _ in range(repeat):                     # game_timer lists the tiles afresh every frame
            for n, e in enumerate(entries):
                sim.memory[0x8500+5*n:0x8505+5*n] = e
            sim.memory[0x8407] = len(entries)
            call(sim, sym['cable'])
        return sim.memory, nm, 0x8500 + 5*(len(entries)-9)

    def cleared(mem, nm, first, slot=None):
        e4, e7 = mem[first+20:first+25], mem[first+35:first+40]
        got = e4[3] & 63
        if e4[3] & 0xc0 != 0xc0 or e7[3] != e4[3] or e4[4] != 0x80 or e7[4] != 0xc0 or got != (slot or 60):
            return False
        want = bytearray(atlas[24*128:25*128] + atlas[27*128:28*128])
        for row in range(14, 24):
            want[8*row:8*row+4] = bytes(4)
        return nm.c['pattern bytes'] == 256*(2 if slot else 1) and \
            bytes(nm.pattern[got*256:got*256+256]) == bytes(want)

    def untouched(mem, nm, first, slot=None):
        return nm.c['pattern bytes'] == 0 and mem[first+23] == 0xc0 | 24 >> 1 and mem[first+38] == 0xc0 | 27 >> 1

    x4, y4 = 2*0x40 + 16 + 32, 80
    cases = (('applied', {}, cleared),
             ('other attribute kept', {'attr': 0x46}, untouched),
             ('top beyond list kept', {'world_y': 47}, untouched),
             ('top at list edge applied', {'world_y': 48}, cleared),
             ('bottom beyond list kept', {'world_y': 144}, untouched),
             ('ending climb kept', {'caller': 0xc81b, 'stage': 2}, untouched),
             ('ending before climb applied', {'caller': 0xc81b, 'stage': 1}, cleared),
             ('covering sprite kept', {'other': (x4-8, y4+10, 0, 0xc0, 0x80)}, untouched),
             ('sprite right of the cable applied', {'other': (x4+8, y4+14, 0, 0xc0, 0x80)}, cleared),
             ('sprite left of the cable applied', {'other': (x4-16, y4+14, 0, 0xc0, 0x80)}, cleared),
             ('sprite below the cable applied', {'other': (x4, y4+24, 0, 0xc0, 0x80)}, cleared),
             ('sprite above the cable applied', {'other': (x4, y4-2, 0, 0xc0, 0x80)}, cleared))
    c = collections.Counter()
    for name, args, check in cases:
        c[name if check(*run(code, **args)) else name + '!'] += 1
    c['second frame uses the other pair' if cleared(*run(code, repeat=2), slot=58)
      else 'second frame uses the other pair!'] += 1
    if negative:
        broken = bytearray(code)
        exit_ = bytes.fromhex('e1c9')               # POP HL; RET when a sprite covers the cable
        if broken.count(exit_) != 1:
            raise ValueError('cable overlap exit not found')
        at = broken.index(exit_)
        broken[at:at+2] = bytes.fromhex('1800')     # JR $+2: carry on into the next entry
        caught = not untouched(*run(broken, other=(x4-8, y4+10, 0, 0xc0, 0x80)))
        c['negative control caught' if caught else 'negative control passed!'] += 1
    return c
