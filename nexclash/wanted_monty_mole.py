"""Wanted! Monty Mole (1984). Sprite overlay on the original bitmap and attributes."""
from array import array
from collections import Counter
import hashlib
import json
from pathlib import Path

from . import enginekit, hooklib, nextboot, z80tonex as zt
from .detectors import wanted_monty_mole_load_profile as load_profile

RECORD = 'wanted_monty_mole'
ROM = 0x386E
SITES = {
    0x8d94: ('cd54d2', 'copy'),
    0x8d97: ('dd21528d', 'arm'),
    0x9471: ('214a96', 'disarm'),
    0x8f00: ('cde0eb', 'plot'),
    0x8f2b: ('cde0eb', 'plot'),
    0x8e76: ('cd9b8e', 'crush_light'),
    0xf64d: ('af214c96', 'scan_flags'),
    0x9434: ('3a4996', 'room_ready'),
    0x946b: ('c33c94', 'before_halt'),
    0xec44: ('e6f8cb3f', 'close_plot'),
    0x8452: ('6f2600', 'open_erase'),
    0x8487: ('2b2b10d4', 'close_erase'),
    0x95b3: ('dd213fc5', 'open_coal'),
    0x95e4: ('c110df', 'close_coal'),
    0x95e8: ('dd6e02', 'see_coal'),
    0xfc18: ('7ccb3f', 'e_attr_start'),
    0x8116: ('112000', 'e_text_attr'),
    0xd254: ('210040', 'room_copy'),
    0x93ca: ('77ed434796', 'e_key_attr'),
    0x9603: ('77e11154cf', 'e_coal_attr'),
    0xf712: ('fd7e00', 'e_column_attr'),
    0x8ec7: ('cbf623', 'e_crusher_light'),
    0x8ed4: ('cbf623', 'e_crusher_bright'),
    0x8f9f: ('f5c5d5', 'start_irq'),
    0xcdef: ('f5c5d5', 'irq_outside'),
    0x9048: ('fde1dde1', 'finish_irq'),
    0xce0f: ('fde1dde1', 'irq_end_outside'),
    0xEC1B: ('2ae2ec', 'sampled_pixels'),
    0xEC41: ('3adfec', 'e_end'),
    0xEC6F: ('32dcec', 'open_plot'),
    0xECA2: ('32dcec', 'open_plot'),
    0xEC15: ('11e4ec', 'e_plot'),
    0x8456: ('1160ea', 'e_erase_start'),
    0x9630: ('fd2137c5', 'e_pickup_start'),
    0x8477: ('772313', 'e_rows'),
    0x847d: ('772313', 'e_rows'),
    0x8483: ('772a9984', 'e_last_row'),
    0xC62A: ('2154cf', 'e_clear'),
    0x908a: ('216092', 'e_floor'),
    0x90A8: ('0d0603', 'e_strip'),
    0xCAD1: ('210040', 'e_title'),
    0xF818: ('210040', 'e_title'),
    0xF804: ('210040', 'e_title'),
    0x8E2C: ('fd2127c5', 'start_crush'),
    0x963b: ('121424', 'e_coal'),
}
# The scanline table can extend past its nominal end into EBE0 when a
# figure straddles the screen. Leave those original instruction bytes readable.
PREPARE = {0xec6f, 0xeca2}
HOOK_END = {
    0x946b: 0x943c, 0x95b3: 0x95c4, 0x8f00: 0xebe0, 0x8f2b: 0xebe0,
    0x8e76: 0x8e9b, 0x8d94: 0xd257, 0xf64d: 0xf65b,
    0x8116: 0x8121, 0x8e2c: 0x8e76, 0x8ec7: 0x8ecf, 0x8ed4: 0x8edc,
    0x908a: 0x909a, 0x90a8: 0x90bc, 0xc62a: 0xc640, 0xd254: 0xd25f,
    0xec1b: 0xec3f, 0xf712: 0xf719,
}


# SHA-256 of all displayed scanline attributes, concatenated in update order.
# Reference runs observed every original memory store and omitted enemy ink writes.
SCENERY_SHA256 = {
    '71a93947aa283ed2d48dcd24c2f25624': '48b3751c92fdfe372f6c7ad7da4df0c14ef35810788a88384c4b1cb07e11f2a2',
    '68d471680d3ff5514e80c6f956568d99': '6deabb08e2e942c164ecee0df08ffdc87a77995f59a779db7c5ab84d19d8b1c8',
    '99b61ddd5d9e5a2acf8f903c1f662d59': '2c0f88edc7b5ea831d52c22df61553a165c1440d47b15b1c462babb277849b5a',
    'ce1d095fb60fe61819b4954a49a9e3a2': 'e810cb204a05bcfe55a0ae51bc7d681c9f99de72392082ce320226b2e3fd7c16',
    'b000db958867bcd4b873b6cbc18701d1': '3058c2948b29dc5dde5c5f2ee38b12e1c4595b809e33534ecc1f23a5823ea902',
}

INTERIORS = {a + i for a, (old, _) in SITES.items() for i in range(1, len(bytes.fromhex(old)))}
CMP = hooklib.CMP                         # no LD A,R in this release's RAM


# The recording visits these continuations after a native CALL inside a wrapper.
# They are observation points. No bytes are replaced at these addresses.
CONTINUATIONS = {0x8e79: ('c9', 'crush_tail'), 0x8f03: ('21', 'pose_tail'), 0x8f2e: ('c3', 'pose_tail')}
EVENTS = SITES | CONTINUATIONS


def hook_end(pc, mem, regs):
    sp = regs[12]
    if pc in PREPARE or pc == 0x8e79:
        return word(mem, sp)
    if pc == 0x8487:
        return word(mem, sp) if regs[2] == 1 else 0x845f
    if pc == 0x95e4:
        return word(mem, sp + 2) if mem[sp + 1] == 1 else 0x95c6
    if pc in (0x8f03, 0x8f2e):
        return pc
    return HOOK_END.get(pc, pc + len(bytes.fromhex(EVENTS[pc][0])))


def _profile_path():
    return Path(__file__).resolve().parents[1] / 'docs' / 'profiles' / (RECORD + '.json')


class Patch:
    name = 'Wanted! Monty Mole hardware sprites'
    keep_printer_buffer = uses_printer_buffer = True
    ram_slot1_after_alt = True
    setup_call = 0xD000
    hook_page_data = b''

    def __init__(self):
        h = load_profile()['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.altrom = ROM, self.syms['rom_end'] + 20
        self.slot1 = 24, self.syms['rom_end']
        page = bytearray(zt.rom48()[8192:])
        code = bytes.fromhex(h['rom'])
        if ROM + len(code) != self.slot1[1] or any(b != 255 for b in zt.rom48()[ROM:self.altrom[1]]):
            raise ValueError('hook exceeds the unused ROM range')
        page[ROM-0x2000:self.slot1[1]-0x2000] = code
        for block, label in [('timing', 'pace_start'), ('death', 'death_start'),
                             ('title', 'title_start'), ('player', 'player_start'),
                             ('extra', 'extra_start')]:
            offset = self.syms[label] - 0x2000
            data = bytes.fromhex(h[block])
            page[offset:offset+len(data)] = data
        self.page = bytes(page)
        self.stub_extra = bytes.fromhex(h['setup'])
        self.extra_banks = {12: self.page + bytes(8192), 13: bytes.fromhex(h['page']).ljust(16384, b'\0'),
                            14: bytes(16384), 15: bytes(16384), 16: bytes(16384)}
        # One 1K table per ink, four planes indexed by the game's source byte.
        self.extra_banks[17] = bytes(
            ink * (16 * ((bits >> (7-2*pair)) & 1) + ((bits >> (6-2*pair)) & 1))
            for ink in range(16) for pair in range(4) for bits in range(256))
        self.sites = []
        for a, (old, sym) in SITES.items():
            original = bytes.fromhex(old)
            op = 0xcd if sym in ('e_title', 'e_rows', 'copy', 'plot') else 0xc3
            replacement = bytes([op]) + self.syms[sym].to_bytes(2, 'little')
            # The retained renderer pads its multi-byte detours with NOP. The
            # timing hooks leave the checked trailing instruction bytes intact.
            keep = sym in ('close_plot', 'open_coal', 'close_erase', 'arm', 'scan_flags')
            suffix = original[3:] if keep else bytes(len(original) - 3)
            self.sites.append((a, original, replacement + suffix))


    def apply(self, snap):
        if snap.is128:
            raise ValueError('expected a 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        for a, original, replacement in self.sites:
            i = a - 0x4000
            if ram[i:i+len(original)] != original:
                raise ValueError('unexpected game code at %04X' % a)
            ram[i:i+len(original)] = replacement
        for i, bank in enumerate((5, 2, 0)):
            snap.banks[bank] = bytes(ram[i*16384:(i+1)*16384])


def word(mem, a):
    return mem[a] | mem[(a+1) & 65535] << 8


def write_nex(z80, path, patch):
    from .recolour import nex_offsets
    _, addr, tail, restore = zt.convert(str(z80), str(path), None, True, quiet=True,
                                        patch=patch, keep_printer_buffer=True)
    image = bytearray(zt.automap_off(path.read_bytes()))
    if isinstance(patch, Patch):
        banks = nex_offsets(image)
        stub = banks[zt.STUB_BANK]
        pos = image.index(tail, stub, stub + 4096)
        if tail[restore:restore+6] != b'\x31' + patch.slot1[1].to_bytes(2, 'little') + b'\xc1\xd1\xe1':
            raise ValueError('unrecognized register restore in the compact boot tail')
        page = bytearray(patch.page)
        for label, operand, value in [('boot_sp', 0, patch.slot1[1]), ('trampoline', 1, addr+restore+3)]:
            offset = patch.syms[label] + operand - 0x2000
            page[offset:offset+2] = value.to_bytes(2, 'little')
        patch.page = bytes(page)
        image[banks[12]:banks[12]+8192] = page
        jump = b'\xc3' + patch.syms['boot_measure'].to_bytes(2, 'little')
        image[pos+restore:pos+restore+3] = jump
    path.write_bytes(image)
    return addr, len(tail)


def check_boot(z80, path, patch, addr, length):
    """Account for the CTC bootstrap's private stack and the relocated mine data page."""
    import copy
    expected = copy.copy(patch)
    mine = False
    if patch:
        snap = zt.Z80Snapshot(str(z80))
        mine = snap.i == 0xc7
        boot = nextboot.boot(str(path), snap.pc, nexload=True, sysrom=nextboot.system_rom3()[0])
        page = bytearray(patch.page)
        top = patch.syms['boot_stack_top']
        # These 16 bytes are reserved solely for CALL and PUSH during startup.
        # Game SP, the register block, all live RAM and the rest of MMU1 are checked.
        page[top-16-8192:top-8192] = bytes(boot['mem'][i] for i in range(top-16, top))
        live = sum(bool(snap.read(0x964d + snap.read(a)) & 128 and
                        (snap.read(a+1) or snap.read(a+2))) for a in range(0xc53f, 0xc54e, 3))
        target = patch.syms['clear_markers' if live >= 3 else 'light_clear']
        at = patch.syms['clear_entry'] + 1 - 8192
        page[at:at+2] = target.to_bytes(2, 'little')
        if mine:
            page[patch.syms['game_data_page']-8192] = 36
            page[patch.syms['display_on']-8192] = 1
        expected.page = bytes(page)
    failures = nextboot.check(str(path), str(z80), expected, (addr, addr+length), nexload=True)
    if mine:
        # check() assumes physical page 11 in slot 3. Mine starts must have
        # page 36 there, with all 8192 bytes still visible at their game addresses.
        mapping = ('MMU', [255, 24, 10, 36, 4, 5, 0, 1])
        if boot['mmu'] != mapping[1]:
            failures.append(('mine page mapping', boot['mmu']))
        elif mapping in failures:
            failures.remove(mapping)
    return failures


def build(z80, out, name, say=print):
    patch = Patch()
    ok = True
    for label, suffix, pt in [('Plain', '', None), ('Sprites', '_sprites', patch)]:
        path = Path(out) / (name + suffix + '.nex')
        addr, length = write_nex(z80, path, pt)
        failures = check_boot(z80, path, pt, addr, length)
        failures += nextboot.automap_check(str(path))
        say('%-10s: %s %s; NEXLOAD boot %s, tail %04X+%d' % (
            label, path.name, hashlib.md5(path.read_bytes()).hexdigest(), failures or 'OK', addr, length))
        ok &= not failures
    return ok, patch


class Hardware:
    """Real hook instructions write ports and NextRegs. Keep their RAM across replay events."""
    def __init__(self, patch):
        from skoolkit import CSimulator
        from skoolkit.simulator import Simulator
        from . import z80n, simpool
        self.patch = patch
        self.native = CSimulator(bytearray(65536), {}) if CSimulator else None
        self.mem = self.native.memory if self.native else bytearray(65536)
        self.sim = simpool.machine(Simulator, self.mem, slot='wanted')
        self.sim.set_tracer(self)
        if self.native:
            self.native.set_tracer(self)
        z80n.install(self.sim, self.nextreg)
        self.alt = nextboot.rom_view(patch)
        self.cursor = patch.syms['last_src']
        self.pages = {bank*2+i: bytearray(data[i*8192:(i+1)*8192])
                      for bank, data in patch.extra_banks.items() for i in range(2)}
        self.display_mode = 0
        self.pages.update({11: bytearray(8192), 36: bytearray(8192)})
        self.default = {0: 255, 2: 10, 3: 11, 4: 4, 5: 5, 6: 0}
        self.mapping = self.default.copy()
        self.attrs = [bytearray(5) for _ in range(128)]
        self.pattern = bytearray(16384)
        self.speed = self.select = self.slot = self.pointer = 0
        self.changed = set()
        self.base_ticks = 0
        self.last_t = 0
        self.phase = 0
        self.death_mode = False
        self.fast = {patch.syms[a]: patch.syms[b] for a, b in
                     [('rectangle', 'flush'), ('upload_bytes', 'upload_done')]}

    def nextreg(self, reg, v):
        if reg == 0x50 or 0x52 <= reg <= 0x56:
            slot = reg - 0x50
            section = slice(slot*8192, (slot+1)*8192)
            if self.mapping[slot] == self.default[slot]:
                self.backup[slot] = self.mem[section]
            else:
                self.pages[self.mapping[slot]][:] = self.mem[section]
            if slot == 4 and v == 11 and self.default[3] == 11:
                self.pages[11][:] = self.backup[3]
            if slot == 3 and v == 36 and self.default[3] == 11:
                self.default[3] = 36
                self.backup[3] = self.pages[36][:]
            self.mapping[slot] = v
            self.mem[section] = (self.backup[slot] if v == self.default[slot] else self.pages[v])
        elif reg == 0x69:
            self.display_mode = v
        elif reg == 7:
            self.clock()
            self.speed = v
        elif reg == 0x34:
            self.slot = v & 127
        elif 0x35 <= reg <= 0x39:
            self.attrs[self.slot][reg-0x35] = v
            self.changed.add(self.slot)
        else:
            raise ValueError('unexpected NextReg %02x' % reg)

    def clock(self):
        t = self.sim.registers[25]
        self.base_ticks += (t - self.last_t) / (1 << self.speed)
        self.last_t = t

    def read_port(self, regs, port):
        if port in (0x183b, 0x193b):
            self.clock()
            # Cascaded CTC channels count down at one tick per two base T-states.
            ticks = int((self.phase + self.base_ticks) // 2)
            return -(ticks if port == 0x183b else ticks // 256) & 255
        if port == 0x243b:
            return self.select
        if port != 0x253b or self.select != 7:
            raise ValueError('unexpected IN %04x' % port)
        return self.speed

    def write_port(self, regs, port, value, *args):
        if port == 0x243b:
            self.select = value
        elif port == 0x303b:
            self.uploads += 1
            self.pointer = (value & 63)*256 + (value >> 7)*128
        elif port & 255 == 0x5b:
            self.pattern[self.pointer] = value
            self.pointer = (self.pointer+1) & 16383
        else:
            raise ValueError('unexpected OUT %04x' % port)

    def step(self):
        r = self.sim.registers
        pc = r[24]
        if self.native and pc in self.fast:
            self.native.registers[:] = array(self.native.registers.typecode, r)
            self.native.run(pc, self.fast[pc])
            r[:] = self.native.registers
        else:
            # SkoolKit models the bottom 16K as ROM. MMU1 on this build
            # is RAM. Honour the real store operand and source registers.
            opcode = self.mem[pc]
            if opcode in (0x22, 0x32) or (opcode == 0xed and self.mem[pc+1] in (0x43, 0x53)):
                dest = word(self.mem, pc+(2 if opcode == 0xed else 1))
                if (self.cursor <= dest < self.patch.syms['rom_end'] or
                        self.patch.syms['fgline'] <= dest < self.patch.syms['map_entry'] or
                        dest == self.patch.syms['startline']):
                    if opcode == 0x32:
                        self.mem[dest] = r[0]
                    else:
                        hi = 6 if opcode == 0x22 else (2 if self.mem[pc+1] == 0x43 else 4)
                        self.mem[dest:dest+2] = bytes((r[hi+1], r[hi]))
                        if opcode == 0xed and dest == self.cursor:
                            self.publications.append(word(self.mem, dest))
            self.sim.opcodes[opcode]()

    def event(self, addr, orig, regs, observe=None):
        self.publications = []
        self.backup = {}
        self.uploads = 0
        self.mem[:] = orig
        self.mem[:16384] = self.alt
        for a, old, new in self.patch.sites:
            self.mem[a:a+len(old)] = new
        self.changed.clear()
        self.base_ticks = self.last_t = 0
        r = self.sim.registers
        r[:] = regs
        r[25] = 0
        end = hook_end(addr, orig, regs)
        if addr in (0x8f9f, 0x9048) and self.death_mode:
            target = 'death_entry' if addr == 0x8f9f else 'death_leave'
            self.mem[addr+1:addr+3] = self.patch.syms[target].to_bytes(2, 'little')
        elif addr == 0x8e79:
            r[24] = self.patch.syms['crush_light'] + 3
        elif addr in (0x8f03, 0x8f2e):
            r[24] = self.patch.syms['pose_call'] + 3
            r[12] -= 2
            self.mem[r[12]:r[12]+2] = addr.to_bytes(2, 'little')
        steps = 0
        while r[24] != end:
            if observe:
                observe(self, r[24])
            self.step()
            steps += 1
            if steps > 250000:
                raise ValueError('hook %04X ran away at %04X' % (addr, r[24]))
        self.alt[self.cursor:self.patch.syms['rom_end']] = self.mem[self.cursor:self.patch.syms['rom_end']]
        span = slice(self.patch.syms['fgline'], self.patch.syms['map_entry'])
        self.alt[span] = self.mem[span]
        z = self.patch.syms['startline']
        self.alt[z:z+2] = self.mem[z:z+2]
        if addr in (0x8d97, 0x9471):
            self.death_mode = addr == 0x8d97
        self.clock()
        return self.base_ticks

    def tile(self, slot):
        x, y, hi, pattern, mode = self.attrs[slot]
        if not pattern & 128:
            return None
        if not pattern & 64 or mode & 0xbf != 0x80 or hi & 0xfe:
            raise ValueError('unexpected sprite mode')
        x += 256*(hi & 1) - 32
        y -= 32
        if x % 16 or y % 16 or not (0 <= x < 256 and 0 <= y < 192):
            raise ValueError('invalid tile coordinates')
        p = 256*(pattern & 63) + 2*(mode & 64)
        return (x // 16, y // 16), self.pattern[p:p+128]


def screen_cell(address):
    a = address - 0x4000
    x = (a & 31) * 8
    y = ((a >> 5) & 0xc0) | ((a >> 2) & 0x38) | ((a >> 8) & 7)
    return (x // 16, y // 16), (y % 16)*8 + (x % 16)//2


class Oracle:
    """Assign ink from the original game's individual stores, independently of tile allocation."""
    def __init__(self):
        self.tiles = {}
        self.colour = 15
        self.packed = [[bytes((((n >> (7-j)) & 1)*16 + ((n >> (6-j)) & 1))*ink
                              for j in range(0, 8, 2)) for n in range(256)] for ink in range(16)]

    def write(self, addr, bits, ink):
        if 0x4000 <= addr < 0x5800:
            key, offset = screen_cell(addr)
            if bits or key in self.tiles:
                tile = self.tiles.setdefault(key, bytearray(128))
                tile[offset:offset+4] = self.packed[ink][bits]

    def check(self, hw, c, fail):
        actual = {}
        for slot in range(128):
            tile = hw.tile(slot)
            if tile:
                key, data = tile
                if key in actual:
                    fail('duplicate tile', key)
                actual[key] = data
        want = {key: data for key, data in self.tiles.items() if any(data)}
        # A shown tile with no pixels displays nothing: the 1.1 outdoor player (ink 0) leaves such tiles.
        empty = [key for key, data in actual.items() if not any(data)]
        c['empty shown tiles'] = max(c['empty shown tiles'], len(empty))
        for key in empty:
            del actual[key]
        if actual != want:
            diff = [k for k in actual.keys() | want.keys() if actual.get(k) != want.get(k)]
            fail('sprite layer differs', (len(diff), diff[:4]))
        c['layer checks'] += 1
        c['peak sprites'] = max(c['peak sprites'], len(actual))


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    from . import rzx, simpool
    from skoolkit.simulator import Simulator
    hw, oracle = Hardware(patch), Oracle()
    c, ex, states = Counter(), {}, {}
    # Row stores restore old scenery. Other writers can replace figure pixels before their next plot.
    stores = {0x90a6, 0x90b1, 0x90b5, 0xEC2E, 0x8477, 0x847D, 0x8483, 0x8E6C, 0x963B, 0xF82A}
    ends = {0xEC41, 0x848B, 0x8E76, 0x9642, 0xC640, 0x90bc}
    active = []
    in_update, idle, extra, transfer = False, 0, 0, 0

    def fail(kind, detail):
        c[kind+'!'] += 1
        ex.setdefault(kind, (hex(pc_now[0]), detail))
        if kind == 'sprite layer differs':
            c['layer failures at %04X' % pc_now[0]] += 1

    pc_now = [0]
    expected_interiors = Counter()
    recording_md5 = hashlib.md5(Path(rzx_path).read_bytes()).hexdigest()
    room19_recording = recording_md5 == 'b000db958867bcd4b873b6cbc18701d1'
    scenery_hash = hashlib.sha256()
    # Keep the colour under each enemy-painted attribute. Full scenery stores
    # replace it. Crusher bit operations update only BRIGHT on that colour.
    paint = {0xfbf1, 0xfbf3, 0xfbf8, 0xfbfa, 0xfc02, 0xfc04, 0xfc0f, 0xfc11, 0xfc13}
    colour_store = {0x8119, 0x811b, 0x93ca, 0x9603, 0xf715}
    bright_set = {0x8ec7, 0x8ed4, 0x8ed7, 0x8eda}
    bright_clear = {0x8eca, 0x8ecd}
    under = {}
    row_cost = {}
    frame_clock = 0

    def end_frame(sim):
        nonlocal frame_clock
        frame_clock += sim.registers[25]

    def hit(pc, sim):
        nonlocal in_update, idle, extra, transfer
        pc_now[0] = pc
        if pc in paint | colour_store | bright_set | bright_clear:
            addr = sim.registers[6]*256 + sim.registers[7]
            if 0x5800 <= addr < 0x5b00:
                if pc in paint:
                    under.setdefault(addr, sim.memory[addr])
                elif pc in colour_store:
                    under.pop(addr, None)
                elif addr in under:
                    under[addr] = (under[addr] | 64) if pc in bright_set else (under[addr] & 191)
        if pc in (0xc62a, 0xf804, 0xf818, 0xcad1):
            under.clear()
        if pc == 0x943c:
            idle += 4
            return
        if pc == 0x943d:
            if in_update and idle:
                c['paced intervals'] += 1
                margin = idle - extra
                if c['paced intervals'] == 1 or margin < c['minimum margin T']:
                    c['minimum margin T'] = margin
                if extra > idle:
                    c['update exceeds HALT slack!'] += 1
                    c['worst deficit T'] = max(c['worst deficit T'], round(extra-idle))
                if extra-transfer > idle:
                    c['deficits even with free transfers'] += 1
            in_update, idle, extra, transfer = True, 0, 0, 0
            oracle.check(hw, c, fail)
            colours = bytearray(sim.memory[0x5800:0x5b00])
            for address, attr in under.items():
                colours[address-0x5800] = attr
            def expand(colours):
                return b''.join(colours[i:i+256]*8 for i in (0,256,512))
            expected = expand(colours)
            visible = hw.pages[11][:6144] if hw.display_mode == 2 else expand(sim.memory[0x5800:0x5b00])
            c['scenery scanline bytes checked'] += len(expected)
            scenery_hash.update(visible)
            if expected != visible:
                bad = next(i for i, value in enumerate(expected) if value != visible[i])
                fail('display attribute plane differs', (sim.tracer.context.frame_count, hex(bad), expected[bad], visible[bad]))
            if room19_recording and sim.tracer.context.frame_count == 26433:
                # The original enemy at x=118 ends at x=133. The scenery pixel
                # immediately to its right was white before FC13 painted the cell.
                m = sim.memory
                if m[0x9649] != 19 or not m[0x43d0] & m[0xd630] & 2:
                    fail('room 19 witness input differs', m[0x9649])
                ink = m[0x58d0] & 7 | (m[0x58d0] >> 3 & 8)
                if hw.display_mode == 2:
                    at = hw.pages[11][0x3d0]
                    ink = at & 7 | (at >> 3 & 8)
                for slot in range(128):
                    tile = hw.tile(slot)
                    if tile and tile[0] == (8, 3):
                        ink = (tile[1][3*8+3] >> 4) or ink
                c['room 19 scenery checks'] += 1
                if ink != 15:
                    fail('scenery colour changed', (134, 51, 'expected 15', ink))
        m, r = sim.memory, sim.registers
        if pc in (0x8477, 0x847d, 0x963b):
            expected_interiors[pc+1] += 1
            expected_interiors[pc+2] += 1
        elif pc == 0x8483:
            expected_interiors[pc+1] += 1
        if pc in (0x8f9f, 0xcdef):
            expected_interiors[pc+1] += 1
            expected_interiors[pc+2] += 1
        elif pc in (0x9048, 0xce0f):
            expected_interiors[pc+2] += 1
        if pc == 0x90a8:
            expected_interiors[0x90a9] += 1  # fall-through after DEC C
        if pc in (0xfc18, 0x8ec7, 0x8ed4):
            expected_interiors[pc+(1 if pc==0xfc18 else 2)] += 1
        if pc in (0x93ca,0x9603):
            expected_interiors[pc+1] += 1
            if pc==0x9603:
                expected_interiors[pc+2] += 1
        for a, interiors in ((0x8487,(1,2)), (0x8452,(1,)), (0x95e4,(1,)), (0xec44,(2,))):
            if pc == a:
                for offset in interiors:
                    expected_interiors[a+offset] += 1
        if pc == 0xf64d:
            expected_interiors[0xf64e] += 1
        if pc in INTERIORS:
            if expected_interiors[pc]:
                expected_interiors[pc] -= 1
            else:
                fail('unexpected interior entry', pc)
        if pc == 0x9254:
            addr = r[4]*256+r[5]
            c['point tests'] += 1
            c['figure dependent'] += bool((m[addr] ^ m[(addr+0x9260) & 65535]) & r[2])
        if pc == 0xec1b:
            # A fixed-length path. Test complete rows against the original subroutine.
            # Original cost is input-independent. Reconcile the measured saving on every row.
            addr = (word(m, word(m, 0xece2)) + word(m, 0xed14)) & 65535
            key = (addr & 255, m[addr], r[26]) if 0x4000 <= addr < 0x5800 else (addr,)
            key = (key, bool(r[2] % 4))
            if key in row_cost:
                extra -= row_cost[key]
                c['row calls'] += 1
                return
            sample_before = word(hw.alt, patch.syms['bus_sum'])
        if pc == 0xd254 and word(m, r[12]) == 0x8d97:
            return  # The death CALL at 8D94 has already run up to D257.
        if pc in EVENTS:
            c[EVENTS[pc][1]] += 1
            orig = bytes(m)
            old, label = EVENTS[pc]
            if orig[pc:pc+len(bytes.fromhex(old))] != bytes.fromhex(old):
                fail('patch site overwritten', hex(pc))
            if collect and len(states.setdefault(pc, [])) < collect:
                states[pc].append((orig, list(r)))
            cursor_before = bytes(hw.alt[hw.cursor:hw.cursor+2])
            hw.phase = frame_clock + r[25] + extra
            ticks = hw.event(pc, orig, list(r))
            if pc == 0xec1b:
                dest = r[4]*256+r[5]+2
                if hw.publications != [dest-2, dest-1, dest]:
                    fail('shifted source cursor differs', dest)
                # The recorded ISR can split this row. Replay the three cursor
                # stores at their individual visible writes below.
                hw.alt[hw.cursor:hw.cursor+2] = cursor_before
            so = simpool.machine(Simulator, bytearray(orig), list(r), slot='wanted-original', copy=True)
            end = hook_end(pc, orig, r)
            while so.registers[24] != end:
                so.opcodes[so.memory[so.registers[24]]]()
            if pc in (0x8f00, 0x8f2b):
                sp = hw.sim.registers[12]
                if (sp+2 != so.registers[12] or word(hw.mem, sp) != patch.syms['pose_call']+3
                        or word(hw.mem, sp+2) != pc+3):
                    fail('death plot continuation differs', pc)
                hw.mem[sp:sp+2] = so.memory[sp:sp+2]
                hw.sim.registers[12] += 2
            elif pc == 0x8e76:
                sp = so.registers[12]
                if word(hw.mem, sp) != patch.syms['crush_light']+3 or word(so.memory, sp) != 0x8e79:
                    fail('crusher continuation differs', pc)
                hw.mem[sp:sp+2] = so.memory[sp:sp+2]
            delta = ticks - (so.registers[25]-r[25])
            if ticks >= 69888 and hw.sim.registers[14] == 0xc7 and r[26]:
                fail('mapped hook exceeds interrupt period', (pc, ticks))
            if pc in PREPARE:
                c['shift calls'] += 1
            extra += delta
            transfer += hw.uploads*128*16/8
            c['pattern uploads'] += hw.uploads
            if pc == 0xec1b:
                if word(hw.alt, patch.syms['bus_sum']) == sample_before:
                    row_cost[key] = -delta
                c['row calls'] += 1
            if any(so.registers[i] != hw.sim.registers[i] for i in CMP):
                fail('registers differ', [(i, so.registers[i], hw.sim.registers[i]) for i in CMP
                                          if so.registers[i] != hw.sim.registers[i]])
            if hw.speed or hw.mapping != hw.default:
                fail('clock or MMU differs', hw.mapping)
            if hw.mem[0x4000:0x5b00] != so.memory[0x4000:0x5b00]:
                fail('ULA differs', pc)
            # Exclude guarded site bytes and the dead call stack below the restored SP.
            for a, old_bytes, _ in patch.sites:
                hw.mem[a:a+len(old_bytes)] = orig[a:a+len(old_bytes)]
            sp = r[12]
            depth = 10 if label == 'e_attr_start' or label in ('e_title', 'e_floor') else 8
            if label in ('start_irq', 'irq_outside'):
                depth = 20  # saved interrupt pairs, queue dispatch and its private-stack switch
            elif label in ('close_plot', 'close_erase', 'close_coal'):
                depth = 18  # saved target plus the nested net_time and CTC reads
            elif label in ('open_plot', 'open_erase', 'start_crush', 'e_crusher_bright', 'e_crusher_light',
                           'open_coal', 'finish_irq', 'before_halt'):
                depth = 16
            elif label in ('e_coal', 'e_last_row', 'e_rows'):
                depth = 12
            if pc == 0xec1b and r[2] % 4 == 0:
                depth = 10  # four register saves and the native-speed stack sample
            elif pc == 0x9434:
                depth = 12
            elif pc == 0x8e79:
                depth = 16
            elif pc in (0x8f00, 0x8f2b, 0x8f03, 0x8f2e):
                depth = 18
            live_sp = min(sp, so.registers[12])
            hw.mem[sp-depth:live_sp] = so.memory[sp-depth:live_sp]
            if hw.mem[0x4000:] != so.memory[0x4000:]:
                fail('live RAM differs', next(i for i in range(16384,65536) if hw.mem[i] != so.memory[i]))
            c['ULA checks'] += 1
            c['worst hook T'] = max(c['worst hook T'], round(ticks))
            c['total hook T'] += round(ticks)
            if pc == 0xec15:
                ret = word(m, sp)
                ix = r[8]*256+r[9]
                ink = (10 if m[0xece1] == 0x62 else 8) if m[0x9649] == 44 else 15
                if ret == 0x8b8f:
                    # 1.1: outdoors the native black player stays; no sprite pixels.
                    ink = 0 if m[0x9649] == 44 else 15
                if ret == 0x8843 and m[ix] == 0 and m[0x9649] != 44:
                    v = m[ix+9]
                    ink = (v & 7 | ((v >> 3) & 8)) if v & 7 else 8
                active.append(ink)
            if pc in (0xc62a, 0xf804, 0xf818, 0xcad1):
                oracle.tiles.clear()
        if pc in stores:
            if pc == 0xec2e:
                # e_pixels publishes BC (the shifted source pointer) immediately
                # after each raw ULA store. DE holds that pointer in the original.
                hw.alt[hw.cursor:hw.cursor+2] = bytes((r[5], r[4]))
                addr = r[6]*256+r[7]
                oracle.write(addr, r[0], active[-1] if active else 15)
                c['figure ink bits'] += r[0].bit_count()
            elif pc == 0x963b:
                addr = r[4]*256+r[5]
                attr = m[0x5800+((addr>>3)&0x300)+(addr&255)]
                bits = 0 if m[0xc537] == 255 else 255-r[0]
                oracle.write(addr, bits, ((attr>>3)&15) or 8)
            elif pc == 0x90a6:
                addr = r[6]*256+r[7]
                if 0x4000 <= addr < 0x5800:
                    key, offset = screen_cell(addr)
                    tile = oracle.tiles.get(key)
                    if tile is not None and m[0x90a4] == 0x2f:
                        mask = oracle.packed[15][255 ^ r[3]]
                        for j in range(4):
                            tile[offset+j] &= mask[j]
            elif pc in (0x90b1, 0x90b5):
                idx = 4 if pc == 0x90b5 else 6
                oracle.write(r[idx]*256+r[idx+1], 0, 0)
            elif pc in (0x8477, 0x847d, 0x8483):
                oracle.write(r[6]*256+r[7], 0, 0)
            elif pc == 0x8e6c:
                oracle.write(r[4]*256+r[5], r[0], 15)
            elif pc == 0xf82a and tuple(r[2:4]) == (0x1a,0xff):
                oracle.tiles.clear()
            c['original bitmap stores'] += 1
        if pc in ends:
            oracle.check(hw, c, fail)
        if pc == 0xec41 and active:
            active.pop()

    c['frames'], err = rzx.trace(str(rzx_path), EVENTS.keys() | paint | colour_store | bright_set | bright_clear | stores | ends | INTERIORS | {0x9254, 0x943c, 0x943d}, hit, stop=stop, on_frame_end=end_frame)
    if not stop and recording_md5 in SCENERY_SHA256:
        if scenery_hash.hexdigest() != SCENERY_SHA256[recording_md5]:
            fail('scenery recording digest differs', scenery_hash.hexdigest())
        else:
            c['original scenery digest matched'] += 1
    if err:
        fail('recording desync', err)
    return (c, ex, states) if collect else (c, ex)


def negative_patch(patch):
    """Drop the first OUTI in the upload. The slot then receives shifted, incomplete data."""
    import copy
    broken = copy.deepcopy(patch)
    page = bytearray(broken.extra_banks[13])
    i = patch.syms['upload_bytes'] - 0x6000
    assert page[i:i+2] == b'\xed\xa3'
    page[i:i+2] = b'\x23\x00'       # INC HL / NOP, one packed byte omitted
    broken.extra_banks[13] = bytes(page)
    return broken


def interrupt_row_tests(patch, sample):
    """Inject each handler at every assembled row instruction boundary, at all caller speeds."""
    c = Counter()
    m, regs = sample
    original_cursor = regs[4]*256 + regs[5] - 1
    for speed in range(4):
        for vector, epilogue in ((0x8f9f, 0x9048), (0xcdef, 0xce0f)):
            hw = Hardware(patch)
            hw.speed = speed
            hw.alt[patch.syms['game_speed']] = speed
            hw.alt[hw.cursor:hw.cursor+2] = original_cursor.to_bytes(2, 'little')
            r = list(regs)
            r[26] = 1
            next_source = original_cursor
            def interrupt(state, pc):
                nonlocal next_source
                regs = state.sim.registers
                before = list(regs)
                incoming = state.speed
                sp = regs[12] - 2
                state.mem[sp:sp+2] = pc.to_bytes(2, 'little')
                regs[12], regs[24], regs[26] = sp, vector, 0
                # Both original prologues have saved all six register pairs here.
                saved = 0x8fa7 if vector == 0x8f9f else 0xcdf7
                while regs[24] != saved:
                    state.step()
                if state.speed != speed or word(state.mem, state.cursor) != next_source:
                    c['interrupted speed or published byte differs!'] += 1
                regs[24] = epilogue
                while regs[24] != pc:
                    state.step()
                if state.speed != incoming or any(regs[i] != before[i] for i in CMP):
                    c['resumed row differs!'] += 1
                # The first LD (HL),A uses A from (BC); the second uses the
                # merged ULA byte. Only the first advances the source cursor.
                if state.mem[pc:pc+3] == bytes((0x77, 0xed, 0x43)):
                    next_source += 1
                c['row interrupt boundaries'] += 1
            hw.event(0xec1b, m, r, observe=interrupt)
            if hw.speed != speed or word(hw.alt, hw.cursor) != original_cursor+3:
                c['completed interrupted row differs!'] += 1
    return c


def interrupt_pace_tests(patch, sample):
    """Interrupt the foreground CTC reader and stall estimator at each caller clock."""
    c = Counter()
    memory, regs = sample
    for speed in range(4):
        for label in ('pace_start', 'plot_stalls'):
            hw = Hardware(patch)
            hw.speed = speed
            inputs = list(regs)
            inputs[26] = 1
            fired = False

            def interrupt(state, pc):
                nonlocal fired
                if fired or pc != patch.syms[label]:
                    return
                fired = True
                r = state.sim.registers
                saved = list(r)
                if not r[26] or state.speed != 3:
                    c['pace window disabled or wrong clock!'] += 1
                r[12] -= 2
                state.mem[r[12]:r[12]+2] = pc.to_bytes(2, 'little')
                r[24], r[26] = 0x8f9f, 0
                while r[24] != 0x8fa7:
                    state.step()
                if state.speed != speed:
                    c['mine handler inherited pace clock!'] += 1
                r[24] = 0x9048
                while r[24] != pc or r[12] != saved[12]:
                    state.step()
                if state.speed != 3 or any(r[i] != saved[i] for i in CMP):
                    c['pace window resumed incorrectly!'] += 1

            hw.event(0xec44, memory, inputs, observe=interrupt)
            if not fired or hw.speed != speed:
                c['pace interrupt or clock restore missed!'] += 1
            c['pace interrupt clock cases'] += 1
    return c


def deferred_interrupt_tests(patch, sample):
    """Inject IM2 during rendering. Run the game's vector from restored RAM at dispatch exit."""
    c = Counter()
    memory, regs = sample
    for mark in ('rectangle', 'flush', 'upload_bytes'):
        hw = Hardware(patch)
        data = bytearray(memory)
        # Stand-in for the game's 5B5B vector, incrementing a counter in live RAM.
        data[0x5b5b:0x5b67] = bytes.fromhex('f53a705b3c32705bf1fbc9').ljust(12, b'\0')
        data[0x5b70] = 0
        data[0xece4:0xed14] = bytes([0xaa])*48
        inputs = list(regs)
        inputs[14], inputs[26], inputs[27] = 0xc7, 1, 2
        hw.event(0xec15, bytes(data), inputs)
        hw.alt[hw.cursor:hw.cursor+2] = (0xed13).to_bytes(2, 'little')
        inputs[24] = 0xec41
        fired = serviced = False
        def inject(state, pc):
            nonlocal fired, serviced
            r = state.sim.registers
            if pc == 0x5b5b:
                serviced = True
                if state.mapping != state.default or state.speed != 0 or r[14] != 0xc7:
                    c['deferred handler saw private state!'] += 1
            if fired or pc != patch.syms[mark]:
                return
            fired = True
            if not r[26] or r[27] != 2:
                c['interrupt blocked during mapped work!'] += 1
                return
            vector = word(state.mem, (r[14] << 8) | 255)
            if vector != patch.syms['deferred_irq']:
                c['private interrupt vector differs!'] += 1
                return
            r[12] -= 2
            state.mem[r[12]:r[12]+2] = pc.to_bytes(2, 'little')
            r[24], r[26] = vector, 0
            while r[24] != pc:
                state.step()
            if not state.mem[patch.syms['irq_pending']] or state.mem[0x5b70]:
                c['interrupt not deferred!'] += 1
        ticks = hw.event(0xec41, bytes(data), inputs, observe=inject)
        if not fired or not serviced or hw.mem[0x5b70] != 1 or ticks >= 69888:
            c['deferred interrupt lost or duplicated!'] += 1
        c['deferred interrupt injections'] += 1
    return c


def secondary_interrupt_tests(patch, states):
    """Interrupt every coal row and eraser byte, immediately after its physical ULA store."""
    c = Counter()
    hw, expected = Hardware(patch), Oracle()
    # Fixtures use the original row table, coordinates and screen format.
    base_mem, base_regs = states[0xec15][0]
    memory = bytearray(base_mem)
    memory[0xc537:0xc53f] = bytes((0x81, 0x42, 0x24, 0x18, 0xff, 0x33, 0x66, 0x99))
    memory[0x5c7b] = 32
    memory[0x5804:0x5807] = bytes([0x78])*3
    def checked_irq(state, pc):
        r = state.sim.registers
        origin = list(r)
        sp = r[12]-2
        state.mem[sp:sp+2] = pc.to_bytes(2, 'little')
        r[12], r[24], r[26] = sp, 0x8f9f, 0
        while r[24] != 0x8fa7:
            state.step()
        expected.check(state, c, lambda kind, detail: c.update([kind+'!']))
        r[24] = 0x9048
        while r[24] != pc:
            state.step()
        if any(r[i] != origin[i] for i in CMP):
            c['secondary IRQ register mismatch!'] += 1
        c['secondary interrupt boundaries'] += 1

    def enter(site, addr, count, value, source_row=0):
        r = list(base_regs)
        r[24], r[26], r[27], r[14] = site, 1, 2, 0xc7
        r[0], r[2] = value, count
        r[4], r[5] = divmod(addr, 256)
        r[6:8] = r[4:6]
        r[10], r[11] = divmod(0xc537+source_row, 256)
        def observe(state, pc):
            # LD (small_cursor),HL or LD (small_cursor),DE immediately follows
            # the visible store in all three entry points.
            if site in (0x8477,0x847d,0x8483,0x963b):
                op = state.mem[pc]
                if op == 0x22 and word(state.mem,pc+1) == patch.syms['small_cursor'] or (
                        op == 0xed and state.mem[pc+1] == 0x53 and word(state.mem,pc+2) == patch.syms['small_cursor']):
                    checked_irq(state, pc)
        hw.event(site, bytes(memory), r, observe)
    for col in range(4, 7):
        enter(0x9630, 0x4000+col, 8, 0)
        for row, bits in enumerate(memory[0xc537:0xc53f]):
            addr = 0x4000+col+row*256
            expected.write(addr, bits, 15)
            enter(0x963b, addr, 8-row, 255-bits, row)
    row_table = 0xea60 + 2*100
    memory[row_table-2:row_table+2] = bytes((0,0x41,0,0x40))
    enter(0x8456, 200, 2, 100)
    for row in range(2):
        for col,site in enumerate((0x8477, 0x847d, 0x8483),4):
            addr = 0x4000+col+256*row
            expected.write(addr,0,0)
            enter(site,addr,2-row,0)
    return c


def unit_tests(patch, states):
    """Static-only caller contexts use the common entry, including blank patterns and overlapping tiles."""
    c = Counter()
    if 0xec15 not in states or not states[0xec15]:
        c['no plot state!'] += 1
        return c
    from . import simpool
    from skoolkit.simulator import Simulator
    mem, regs = states[0xec15][0]
    callers = [i for i in range(0x6000, 65533) if mem[i:i+3] == b'\xcd\xe0\xeb']
    hw, model = Hardware(patch), Oracle()
    for i, caller in enumerate(callers):
        data = bytearray(mem)
        r = list(regs)
        r[24] = caller
        data[0x9649] = 44
        data[0xecde] = (0, 1, 7, 8, 249, 255)[i % 6]
        data[0xecdf] = 79
        data[0xece0:0xece2] = (0x7780 if i%3 == 1 else 0x849c).to_bytes(2, 'little')
        sim = simpool.machine(Simulator, data, r, slot='caller', copy=True)
        for _ in range(3000):
            pc = sim.registers[24]
            if pc == 0xec15:
                break
            sim.opcodes[sim.memory[pc]]()
        else:
            c['caller missed hook!'] += 1
            continue
        m, r = sim.memory, sim.registers
        if word(m, r[12]) != caller+3:
            c['wrong caller return!'] += 1
        hw.event(0xec15, bytes(m), list(r))
        row = word(m, 0xece2)
        for j in range(16):
            start = word(m, row-2*j) + word(m, 0xed14)
            for k in range(3):
                model.write(start+k, m[0xece4+3*j+k], 8)
        hw.alt[hw.cursor:hw.cursor+2] = (0xed13).to_bytes(2, 'little')
        finish = list(r)
        finish[24] = 0xec41
        hw.event(0xec41, bytes(m), finish)
        model.check(hw, c, lambda kind, detail: c.update([kind+'!']))
    c['static caller contexts'] = len(callers)
    if len(callers) != 30:
        c['caller count!'] += 1

    for speed in range(4):
        for iff in (0, 1):
            state = Hardware(patch)
            state.speed = speed
            inputs = list(r)
            inputs[26] = iff
            state.event(0xec15, bytes(m), inputs)
            if state.speed != speed or state.sim.registers[26] != iff or state.mapping != state.default:
                c['speed, IFF or paging restoration!'] += 1
            c['clock and IFF cases'] += 1

    c.update(interrupt_pace_tests(patch, states[0xec44][0]))
    c.update(secondary_interrupt_tests(patch, states))
    c.update(deferred_interrupt_tests(patch, states[0xec15][0]))
    if states.get(0xec1b):
        c.update(interrupt_row_tests(patch, states[0xec1b][0]))

    # Break the actual port-writing code in the candidate's own hook bank.
    # Keep the broken code between events. Only the captured game's state is loaded.
    broken = negative_patch(patch)
    bad = Hardware(broken)
    bad.event(0xec15, bytes(m), list(r))
    bad.alt[bad.cursor:bad.cursor+2] = (0xed13).to_bytes(2, 'little')
    bad.event(0xec41, bytes(m), finish)
    expected = Oracle()
    for j in range(16):
        start = word(m, row-2*j) + word(m, 0xed14)
        for k in range(3):
            expected.write(start+k, m[0xece4+3*j+k], 8)
    caught = []
    expected.check(bad, Counter(), lambda kind, detail: caught.append(kind))
    c['negative control caught' if caught else 'negative missed!'] += 1
    return c


def independent_play(z80, recording, say):
    """Compare two free-running CPUs, including interrupt-driven state, at each update."""
    import os
    import re
    import tempfile
    from . import jnext, rzx
    from .machine import Machine

    if not os.environ.get('NEXCLASH_JNEXT_CARD'):
        say('Independent play requires a NextZXOS card in NEXCLASH_JNEXT_CARD.')
        return False

    class OriginalROM:
        # Supply the original upper 48K ROM for BEEPER in the control NEX.
        uses_printer_buffer = keep_printer_buffer = ram_slot1_after_alt = True
        hook_page_data = stub_extra = b''
        setup_call = None
        page = zt.rom48()[8192:]
        extra_banks = {12: page + bytes(8192)}
        slot1 = (24, ROM)
        altrom = (ROM, ROM + 20)

        def apply(self, snap):
            pass

    class FoundHalt(Exception):
        pass

    script = """var u = 0
var armed = 0
var acks = 0
var mine = 0
var seen_halt = 0
var first_halt = 0
var last_ack = 0
var previous_wake = 0
on execute 0x943c when seen_halt == 0 do
  set seen_halt = 1
  set first_halt = CYCLE
end
on execute 0x943c once do
  set armed = 1
end
on interrupt when armed == 1 do
  set acks = acks + 1
  set last_ack = CYCLE
end
on execute 0x8f9f when armed == 1 do
  set mine = mine + 1
end
on execute 0x943d do
  set u = u + 1
  log "UPDATE U=${u} ACK=${acks} MINE=${mine} HALT=${seen_halt} ELAPSED=${first_halt-previous_wake}"
  set previous_wake = last_ack
  set seen_halt = 0
  dump_mem 0x4000 4096
  dump_mem 0x5000 2816
  dump_mem 0xc500 288
  dump_mem 0x8d50 16
  dump_mem 0x9647 8
  dump_mem 0x5c76 8
end
"""
    def samples(path):
        line_bytes = re.compile(r'\] (?:0x)?([\da-fA-F]{4}): ((?:[\da-fA-F]{2}(?: |$))+)')
        update = re.compile(r'\] UPDATE U=(\d+) ACK=(\d+) MINE=(\d+) HALT=(\d+) ELAPSED=(-?\d+)')
        result = []
        with path.open() as log:
            for line in log:
                if found := update.search(line):
                    result.append((tuple(map(int, found.groups())), bytearray()))
                elif result and (found := line_bytes.search(line)):
                    result[-1][1].extend(bytes.fromhex(found[2]))
        return result

    def compare_pair(folder, seed, commands, label, count=2000):
        folder.mkdir()
        say('Independent start: '+label)
        commands += f'on execute 0x943d when u == {count} do\n  exit 0\nend\n'
        jobs = []
        for name, patch in [('control', OriginalROM()), ('sprites', Patch())]:
            nex = folder / (name + '.nex')
            write_nex(seed, nex, patch)
            jobs.append((str(nex), commands, str(folder / name), 10500, jnext.card(), str(folder / (name + '-home'))))
        if jnext.run_all(jobs) != [0, 0]:
            say('Independent play failed to run both NEX files.')
            return False
        original, patched = (samples(folder / name / 'run.log') for name in ('control', 'sprites'))
        for run in (original, patched):
            if (len(run) != count or run[0][0][1:3] != (1, 1) or
                    any(seq != n or seen != 1 or len(data) != 7232
                        for n, ((seq, _, _, seen, _), data) in enumerate(run, 1))):
                say('Independent play returned incomplete update, interrupt, screen or state samples.')
                return False
        unequal = [n for n, ((a, x), (b, y)) in enumerate(zip(original, patched), 1)
                   if a[:3] != b[:3] or x != y]
        say('Independent play: %d/%d updates matched screen, state and interrupt counts. First difference: %s.' %
            (count-len(unequal), count, unequal[0] if unequal else 'none'))
        for name, run in [('original', original), ('build', patched)]:
            _, acks, mine, _, _ = run[-1][0]
            say('%s after %d updates: %d interrupt acknowledgements, %d mine handler entries.' %
                (name, count, acks, mine))
        # The seed is already at HALT. Its initial absolute CYCLE includes the
        # loader. From update 2 both clocks start at the previous waking IRQ.
        phase = [(a[0], a[4], b[4]) for (a, _), (b, _) in zip(original[1:], patched[1:])
                 if a[4] != b[4]]
        say('HALT arrival: %d/%d intervals matched the original in 28 MHz ticks.' %
            (count-1-len(phase), count-1))
        if phase:
            n, expected, actual = phase[0]
            say('First HALT timing difference before update %d: original %d, build %d ticks.' %
                (n, expected, actual))
        return not unequal

    # Select keyboard controls and start from the title. Once gameplay starts,
    # key edges follow game updates so both machines see the same input.
    title_commands = []
    for frame, action, key in (
        (750, 'press', '1'), (762, 'release', '1'), (780, 'press', '0'), (792, 'release', '0'),
        (850, 'press', '1'), (862, 'release', '1'), (870, 'press', '0'), (882, 'release', '0'),
        (960, 'press', 'p'), (1060, 'release', 'p'), (1120, 'press', 'p'), (1240, 'release', 'p'),
    ):
        title_commands.append(f'on frame {frame} when u == 0 do\n  {action} "{key}"\nend')
    for update, action, key in ((1, 'release', 'p'), (15, 'press', 'p'), (23, 'release', 'p'),
                                (50, 'press', 'space'), (56, 'release', 'space')):
        title_commands.append(f'on execute 0x943d when u == {update} do\n  {action} "{key}"\nend')

    with tempfile.TemporaryDirectory() as td:
        folder = Path(td)
        seed = folder / 'halt.z80'

        def capture(pc, sim):
            if sim.tracer.context.frame_count >= 2600:
                machine = Machine(z80)
                machine.load((bytes(sim.memory), list(sim.registers), 0))
                seed.write_bytes(machine.z80_bytes())
                raise FoundHalt

        try:
            rzx.trace(str(recording), {0x943c}, capture)
        except FoundHalt:
            pass
        if not seed.exists():
            say('Independent play could not locate the indoor HALT.')
            return False
        indoor_ok = compare_pair(folder / 'indoor', seed, script, 'indoor HALT')
        title_ok = compare_pair(folder / 'title', z80, script + '\n'.join(title_commands) + '\n', 'title')
        games = _profile_path().parents[2] / 'games'
        title_profile = games / (RECORD + '.jnext.json')
        jump_profile = games / (RECORD + '_kempston.jnext.json')
        jump_inputs = jnext.Script(0)
        jump_inputs.update_input(jnext.schedule(jnext.load_profile(jump_profile), 600, unit='update'), 0x943d)
        jump_ok = compare_pair(folder / 'jump', seed, script + jump_inputs.text(), 'Kempston jump', 601)
        from . import pace
        ok = indoor_ok and title_ok and jump_ok
        for route, profile, transitions in (('title', title_profile, 2000), ('jump', jump_profile, 600)):
            pair = folder / route
            output = pair / 'pace'
            pace.main([str(pair / 'sprites.nex'), '--original', str(pair / 'control.nex'),
                       '--profile', str(profile), '--updates', str(transitions), '--max-frames', '10000',
                       '-o', str(output)])
            measured = json.loads((output / 'pace.json').read_text())['result']
            if not measured or measured['first_difference'] or measured['lockstep_upto'] != transitions+1:
                say(f'Pace did not measure {transitions} {route} updates in lockstep.')
                ok = False
                continue
            original, build = (pace.load(output / tag)[0] for tag in ('original', 'build'))
            windows = pace.windows(original, build, 20, transitions+1)
            penalties = [100 * (b/a-1) for _, _, a, b, _, _ in windows]
            gap = measured['build']['gap'] - measured['original']['gap']
            say('Pace %s: %d windows of 20 updates, %.3f%% to %+.3f%%. Interrupt gap change %+.3f ms.' %
                (route, len(windows), min(penalties), max(penalties), gap))
            ok &= len(windows) == transitions//20 and max(map(abs, penalties)) <= 2 and gap <= 5
        return ok


def auto(a, z80, name, out, say):
    say('Engine    : wanted_monty_mole (original ULA and a sparse hardware sprite overlay)')
    ok, patch = build(z80, out, name, say)
    for recording in a.rzx or []:
        c, ex, states = verify(patch, recording, stop=getattr(a, 'quick', None), collect=1)
        u = unit_tests(patch, states)
        say('Verify    : %s %s %s' % (Path(recording).name, dict(c), ex))
        say('Unit      : %s' % dict(u))
        ok &= bool(c['layer checks']) and not any(k.endswith('!') for k in c.keys() | u.keys())
    if not getattr(a, 'quick', None):
        for recording in a.rzx or []:
            if hashlib.md5(Path(recording).read_bytes()).hexdigest() == 'ce1d095fb60fe61819b4954a49a9e3a2':
                ok &= independent_play(z80, recording, say)
                break
    result = 'PASSED' if a.rzx else 'diagnostic rebuild only'
    say('Result    : %s' % (result if ok else 'FAILED'))
    return ok
