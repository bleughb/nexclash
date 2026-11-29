"""Trantor playfield ownership. Addresses use the game's linear back-buffer layout."""

from .pixel_ownership import BITS, EMPTY_ROW, OwnerPlane, sprite_tiles

PIXELS = 0x6400
END = 0x7400
ATTRS = 0x6100
PLAYER_SAVE = 0x7401
LARGE_SAVE = 0xcaa0
PLAYER = 1
PARTICLES = 7
SHIELD = 8


def address(byte_x, y):
    return PIXELS + 32 * y + byte_x


class Drawing:
    """Keep machine addresses even when a masked plot crosses into attributes.

    The low byte of each sample records the producer's original bitmap bit.
    Colour resolution is separate because the game also paints attribute cells.
    """

    def __init__(self):
        self.live = OwnerPlane(65536)
        self.previous = {}

    def save_under(self, bitmap, backing, restore=False):
        for y in range(64):
            src, dest = bitmap + 32 * y, backing + 5 * y
            if restore:
                src, dest = dest, src
            self.live.copy(dest, self.live, src, 5)

    def masked(self, memory, base, image, mirrored, owner):
        for y in range(64):
            for col in range(5):
                data = memory[image + 5 * y + col]
                if mirrored:
                    data = memory[0x6000 + data]
                    offset = 4 - col
                    table = 0xaf00 if col < 3 else 0xae00
                else:
                    offset = col
                    table = 0xae00 if col < 2 else 0xaf00
                addr = base + 32 * y + offset
                cover = data | (255 ^ memory[table + data])
                self.live.plot(addr, cover, data, owner, 1, 0)

    def toggle(self, addr, mask, before, owner):
        """Second XOR of the same bit by this painter recovers its prior sample."""
        if not mask:
            return
        row = list(self.live.rows[addr])
        for i, bit in enumerate(BITS):
            if mask & bit:
                key = (owner, addr, bit)
                if key in self.previous:
                    row[i] = self.previous.pop(key)
                else:
                    self.previous[key] = row[i]
                    row[i] = (owner << 8) | int(not (before & bit))
        self.live.rows[addr] = tuple(row)

    def wipe(self, addr, keep):
        self.live.plot(addr, keep ^ 255, 0, 0, 0, 0)

    def clear(self, base, length):
        self.live.rows[base:base+length] = [EMPTY_ROW] * length

    def patterns(self):
        return sprite_tiles(self.live, 32, 128, address, 255, group_owners=True)


def nibble(attr, ink):
    colour = (attr if ink else attr >> 3) & 7
    return 1 if not colour else colour + (8 if attr & 64 else 1)


class ParticlePatch:
    """Native diagnostic for the two copies bracketed by particle XOR passes."""

    name = 'Trantor particle timing diagnostic'
    uses_printer_buffer = True
    keep_printer_buffer = False
    setup_call = 0xd000
    hook_page_data = b''
    altrom = (0x2000, 0x4000)

    def __init__(self):
        from .build import rom48

        hooks = load_profile()['hooks']
        self.symbols = {k: int(v, 16) for k, v in hooks['syms'].items()}
        code = bytes.fromhex(hooks['rom'])
        work = bytearray.fromhex(hooks['work'])
        for name, ink in [('ink_table', True), ('paper_table', False)]:
            start = self.symbols[name] - 0x8000
            work[start:start+256] = bytes(nibble(a, ink) for a in range(256))
        rom = bytearray(rom48())
        start = 0x386e
        end = start + len(code)
        if rom[start:end] != bytes([255]) * len(code):
            raise ValueError('unexpected Sinclair ROM hook space')
        rom[start:end] = code
        self.ship_page = bytes.fromhex(hooks['ship'])
        self.setup = bytes.fromhex(hooks['setup'])
        self.stub_extra = self.setup
        self.slot1 = (24, end)
        self.hook_range = (start, end)
        self.page = bytes(rom[0x2000:])
        self.altrom_low = (25, bytes(rom[:0x2000]))
        self.extra_banks = {12: self.page + self.altrom_low[1],
                            15: bytes(work).ljust(16384, b'\0')}
        self.sites = []
        for pc, expected, symbol in (
                (0xe2b3, 'cde8dd', 'capture_gate'), (0xe62d, 'cde8dd', 'capture_gate'),
                (0xe2b6, 'cd3ad5', 'present_gate'), (0xe630, 'cd3ad5', 'present_gate'),
                (0xe2f2, 'cd3ae3', 'death_exit'), (0xe63c, 'af3201db', 'title_exit')):
            op = 0xc3 if symbol == 'title_exit' else 0xcd
            old = bytes.fromhex(expected)
            new = (bytes([op]) + self.symbols[symbol].to_bytes(2, 'little')).ljust(len(old), b'\0')
            self.sites.append((pc, old, new))

    def apply(self, snap):
        if snap.is128:
            raise ValueError('48K snapshot required')
        # The installed patch contains only source addresses and lengths for
        # NEXLOAD's printer-buffer repair. Both source windows are mapped at setup.
        printer = bytes(snap.banks[5][0x1b00:0x1c00])
        banks = {i: bytearray(snap.banks[i]) for i in (0, 5)}
        for addr, old, new in self.sites:
            bank = banks[0 if addr >= 0xc000 else 5]
            pos = addr & 0x3fff
            if bank[pos:pos+len(old)] != old:
                raise ValueError(f'unexpected Trantor instruction at {addr:04x}')
            bank[pos:pos+len(old)] = new
        for index, bank in banks.items():
            snap.banks[index] = bytes(bank)
        windows = ((0x8000, bytes(snap.banks[2])), (0x6000, bytes(snap.banks[5][0x2000:0x3400])))
        runs = bytearray()
        offset = 0
        while offset < len(printer):
            size = min(255, len(printer) - offset)
            while size:
                piece = printer[offset:offset+size]
                addr = next((base + at for base, window in windows
                             if (at := window.find(piece)) >= 0), None)
                if addr is not None:
                    break
                size -= 1
            if not size:
                raise ValueError('cannot restore printer byte from the target')
            runs.extend(addr.to_bytes(2, 'little'))
            runs.append(size)
            offset += size
        self.stub_extra = self.setup + runs + bytes(3)


class OwnershipPatch(ParticlePatch):
    """Track paint across the five copier callers and both backing stores."""
    name = 'Trantor playfield ownership timing diagnostic'

    def __init__(self, accelerated=False, border=0):
        super().__init__()
        if border not in (0, 1, 2) or (border and not accelerated):
            raise ValueError('border presentation requires the interrupt clock wrapper')
        work = bytearray(self.extra_banks[15])
        work[self.symbols['border_mode'] - 0x8000] = border
        self.extra_banks[15] = bytes(work)
        irq = work[self.symbols['irq_ram_image']-0x8000:self.symbols['irq_ram_end']-0x8000]
        self.extra_banks[42] = (bytes(256)+irq).ljust(16384,bytes(1))
        self.extra_banks[19] = bytes(16384)
        self.extra_banks[20] = self.ship_page.ljust(16384, bytes(1))
        # Layer 2 is clipped to the first 96 rows (the first 24 KiB).
        for bank in (40, 41):
            self.extra_banks[bank] = bytes(16384)
        self.sites = []
        # Work surfaces for live samples and the per-painter reversible XORs.
        for bank in [*range(16, 19), *range(22, 40)]:
            self.extra_banks[bank] = bytes(16384)
        def hook(pc, old, target, op=0xcd):
            old = bytes.fromhex(old)
            new = bytes([op]) + self.symbols[target].to_bytes(2, 'little')
            self.sites.append((pc, old, new.ljust(len(old), b'\0')))
        for pc, old, target in (
                (0x6d65, 'ed5b4873', 'intro_ship'),
                (0x6dab, '2a4a73', 'intro_flame'),
                (0x6de0, '2a4873', 'intro_erase'),
                (0x7036, 'e5f5219673', 'intro_xor'),
                (0x6bc4, '210050', 'intro_retire')):
            hook(pc, old, target, 0xc3)
        hook(0xd246, 'dd2a82fb', 'right_row', 0xc3)
        hook(0xd2a3, 'dd2a82fb', 'left_row', 0xc3)
        for pc in (0xea77,0xe28b,0xe2b6,0xe630,0xd604):
            hook(pc, 'cd3ad5', 'copy_gate')
        for pc, old, target, op in (
                (0xea36, '21005b', 'scene_gate', 0xc3),
                (0xd240, 'cd00d3', 'player_save', 0xcd),
                (0xd299, 'cd00d3', 'player_save', 0xcd),
                (0xeba0, 'cd06d3', 'save_gate', 0xcd),
                (0xea7a, 'cd21d3', 'player_restore', 0xcd),
                (0xe2a8, 'cd21d3', 'player_restore', 0xcd),
                (0xebcc, 'cd28d3', 'restore_gate', 0xcd),
                (0xebb1, 'cd4ad2', 'large_right', 0xcd),
                (0xebbd, 'cda7d2', 'large_left', 0xcd),
                (0xec0e, '1101ff', 'object_gate', 0xcd),
                (0xde1a, '1aae77', 'dot_gate', 0xcd),
                (0xeb11, 'b67723', 'shield_gate', 0xcd),
                (0xd5f5, '7ea277', 'wipe_gate', 0xcd),
                (0xd5b6, '210048', 'end_hide', 0xc3),
                (0xe2f2, 'cd3ae3', 'full_death_exit', 0xcd),
                (0xe63c, 'af3201db', 'full_title_exit', 0xc3)):
            if accelerated and target == 'scene_gate':
                target = 'fast_scene'
            hook(pc,old,target,op)
        if accelerated:
            for pc, old, target, op in (
                    (0xeaeb, '3a6bfb', 'fast_done', 0xc3),
                    (0xcdcf, '21ff73', 'scroll_left', 0xcd),
                    (0xce46, '210164', 'scroll_right', 0xcd),
                    (0xcdeb, '3a5cfb', 'scroll_end', 0xcd),
                    (0xce62, '3a5cfb', 'scroll_end', 0xcd),
                    (0xe62d, 'cde8dd', 'fast_dots', 0xcd),
                    (0xe2b3, 'cde8dd', 'fast_dots', 0xcd),
                    (0xe633, 'cde8dd', 'fast_undots', 0xcd),
                    (0xe2b9, 'cde8dd', 'fast_undots', 0xcd),
                    (0xd5a1, 'cddad5', 'fast_wipe', 0xcd),
                    (0xd5b3, 'cddad5', 'fast_wipe', 0xcd)):
                hook(pc,old,target,op)
        # In a turbo window the RAM thunk runs NEXTREG 7,game_clock,
        # CALL original_ISR, NEXTREG 7,3, RET. It needs writable operands.
        irq_entry = bytes.fromhex('ed910700cd0000ed910703c9')
        self.sites.append((0xfe20, bytes(len(irq_entry)), irq_entry))
        if accelerated:
            self.sites.append((0xfe2c, bytes(len(irq_entry)), irq_entry))

        # Character drawing samples the blank glyph at $3c00. The ending scans
        # the ROM as pixel data through the original LDI chain. Switch maps
        # from RAM for each native call, sharing the font thunk's return.
        if accelerated:
            font = bytes.fromhex('ed918c90 cd26d5 1824')  # JR $fe42
            # The ending scrolls live RAM, including its own stack, onto
            # the screen. Switch once around the loop to retain its stack.
            enter = bytes.fromhex('6169 ed918c90 c9')  # H=C, L=C, with C=0
            leave = bytes.fromhex('212950 ed918c80 c9')
            self.sites.extend([(0xfe15, bytes(len(font)), font),
                               (0xfe38, bytes(len(enter+leave)), enter+leave),
                               (0xe474, bytes.fromhex('2100000e00'), bytes.fromhex('0e00cd38fe')),
                               (0xe496, bytes.fromhex('212950'), bytes.fromhex('cd3ffe'))])
            for pc in (0xd775, 0xe222, 0xe231, 0xe249, 0xe3f2, 0xe42a, 0xe4ef, 0xe944):
                self.sites.append((pc, bytes.fromhex('cd26d5'), bytes.fromhex('cd15fe')))

    def apply(self, snap):
        from .trantor_atlas import build, object_times
        if self.extra_banks[15][self.symbols['border_mode'] - 0x8000]:
            self.extra_banks.update(build(snap.read))
            self.extra_banks[15] = self.extra_banks[15][:8192] + object_times(snap.read)
        super().apply(snap)


def build_sprites(snapshot, output):
    """Build the original-colour sprite NEX and verify both boot modes."""
    from hashlib import md5
    from pathlib import Path
    from . import nextboot, z80tonex

    if md5(Path(snapshot).read_bytes()).hexdigest() != '50c665e674e5831125889f5e89ff2eec':
        raise ValueError('expected the original Go! 48K Trantor snapshot')
    patch = OwnershipPatch(accelerated=True, border=1)
    _, tail, body, _ = z80tonex.convert(str(snapshot), str(output), tail_req=0x5c08,
                                        quiet=True, patch=patch)
    path = Path(output)
    path.write_bytes(z80tonex.automap_off(path.read_bytes()))
    for loader in (False, True):
        errors = nextboot.check(str(path), str(snapshot), patch, (tail, tail + len(body)), nexload=loader)
        if errors:
            raise ValueError(f'Trantor boot check failed: {errors}')
    errors = nextboot.automap_check(str(path))
    if errors:
        raise ValueError(f'Trantor automap check failed: {errors}')


build_diagnostic = build_sprites  # Compatibility with the earlier diagnostic entry point.


# The recording samples R explicitly twice. Native replay supplies those
# recorded inputs. Free-running JNext separately checks the natural seed.
from .hooklib import CMP

def load_profile():
    import json
    from pathlib import Path
    return json.loads((Path(__file__).resolve().parents[1] / 'docs/profiles/trantor.json').read_text())


def is_trantor(snap):
    if getattr(snap, 'machine', None) != '48K':
        return False
    signature = load_profile()['signature']
    addr = signature['addr']
    expected = bytes.fromhex(signature['bytes'])
    return bytes(snap.memory[addr:addr+len(expected)]) == expected


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    from .trantor_verify import replay
    counts = replay(*patch, rzx_path, stop=stop)
    return (counts, {}, [counts]) if collect else (counts, {})


def negative_controls(states):
    from collections import Counter
    cases = sum(counts['corrupt pattern detected'] for counts in states)
    return Counter({'corrupt pattern detected' if cases else 'missing visible negative!': cases or 1})


def unit_tests(patch, states):
    return negative_controls(states)


def _read_image(pc, address, mem, regs):
    # Match the original caller, before its patched CALL via high RAM.
    # Ship erase also tests offscreen bytes and uses the same clean image.
    if pc in (0x6ded, 0x6e02):
        return 0
    if pc == 0xd52a or 0xcec6 <= pc <= 0xceee:
        sp = regs[12] + (4 if pc == 0xd52a else 0)
        ret = mem[sp & 65535] | mem[(sp+1) & 65535] << 8
        if (pc == 0xd52a and ret-3 in (0xd775,0xe222,0xe231,0xe249,0xe3f2,0xe42a,0xe4ef,0xe944)
                or pc != 0xd52a and ret == 0xe485):
            return 0
    return None


def auto(a, z80, name, out, say):
    from hashlib import md5
    from pathlib import Path
    from . import nextboot, runchecks, z80tonex as zt
    from .hard_drivin import with_screen
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    plain, sprites, loading = [out/(name+suffix+'.nex') for suffix in ('','_sprites','_sprites_loading')]
    say('Game      : '+name)
    say('Engine    : Trantor, original colours and hardware sprites')
    _, tail, body, _ = zt.convert(z80, str(plain), tail_req=0x5c08, keep_printer_buffer=True, quiet=True)
    plain.write_bytes(zt.automap_off(plain.read_bytes()))
    for nexload in (False, True):
        bad = nextboot.check(str(plain), z80, tail=(tail,tail+len(body)), nexload=nexload)
        if bad:
            raise ValueError(f'plain boot: {bad}')
    build_sprites(z80, sprites)
    say('Plain     : '+plain.name+' boot OK')
    say('Sprites   : '+sprites.name+' boot OK')
    say('Boot      : simulated, original entry with and without NEXLOAD')
    tapes = list(getattr(a, 'tape', None) or [])
    tape = Path(tapes[0]) if tapes else Path(z80).with_suffix('.tap')
    if len(tapes) > 1 or not tape.is_file():
        raise ValueError('supply the original Go! tape with --tape for its loading picture')
    data = tape.read_bytes()
    screen = data[169:169+6912]
    if md5(screen).hexdigest() != '3bf7fd570e1270535951ae6c4b43dc3b':
        raise ValueError('unexpected Trantor tape loading screen')
    with_screen(sprites, loading, screen)
    if not getattr(a,'title',None): a.title = 'Trantor'
    if not getattr(a,'publisher',None): a.publisher = 'Go!, 1987'
    if not getattr(a,'fix_label',None): a.fix_label = 'Original colours'
    if not getattr(a,'pok',None):
        trainer = out/(name+'_verified.pok')
        trainer.write_text(''.join(f'N{label}\nZ 8 {addr} {new} {old}\n' for label,addr,new,old in (
            ('Infinite Energy',56596,0,60), ('Infinite Time',56711,0,61), ('Infinite Ammo',54236,0,60),
            ('Stop enemy respawns',52514,0,61), ('Block lethal contact',61008,201,58),
            ('Keep collected shield',60145,0,61)))+'Y\n')
        a.pok = str(trainer)
    paths = list(getattr(a,'rzx',None) or [])
    passed = True
    if paths:
        builds = list(map(str,(plain,sprites,loading)))
        coverage = {}
        for path in paths:
            stop = getattr(a,'quick',None)
            counts, _, states = verify((plain,sprites),path,stop,collect=1)
            units = unit_tests((plain,sprites),states)
            if not counts['pictures'] or any(k.endswith('!') for k in units):
                raise ValueError(f'no measured publication or negative control: {path}, {counts}, {units}')
            failures = {k:v for k,v in counts.items() if k.endswith('!') and v}
            passed &= not failures
            verdict = 'FAILED '+str(failures) if failures else 'PASSED'
            if 'continuous ending strips' in counts:
                runchecks.measured(runchecks.RUN,'continuous ending pixels',
                                   counts['continuous ending strips']*21,
                                   failures.get('continuous ending bytes!',0),
                                   coverage={'interrupts':counts['recorded interrupts']})
            say(f'Verify    : {Path(path).name}, {counts["frames"]} frames, {counts["paired segments"]} paired calls, {counts["pictures"]} pictures, {counts["pixels"]} pixels {verdict}')
            say(f'Unit      : {dict(units)}')
            start = 0x700d if Path(path).name == 'trantor.rzx' else None
            result = nextboot.rom_paths(builds,[path],stop=stop,z80=z80,start_pc=start,read_image=_read_image)
            status,reason,cov = runchecks.rom_paths(result,[path],builds)
            for info in result.values():
                for line in info[1]: say('ROM paths : '+line)
            if status != 'pass':
                runchecks.add(runchecks.RUN,'rom_paths',status,reason,coverage=cov)
                return False
            for nex,rows in cov.items(): coverage.setdefault(nex,{}).update(rows)
        runchecks.add(runchecks.RUN,'rom_paths','pass',coverage=coverage)
    if paths:
        say('Result    : '+('PASSED' if passed else 'FAILED'))
    else:
        say('Result    : rebuilt without replay')
    return passed


if __name__ == '__main__':
    import argparse

    parser = argparse.ArgumentParser(description='Build the original-colour Trantor sprite NEX')
    parser.add_argument('snapshot')
    parser.add_argument('output')
    args = parser.parse_args()
    build_sprites(args.snapshot, args.output)
