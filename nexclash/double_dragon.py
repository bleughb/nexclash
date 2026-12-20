"""Double Dragon (Mastertronic Plus). Tape-backed overlays and masked hardware sprites."""

import hashlib
import json
import struct
import zlib
from pathlib import Path

from . import enginekit, nxc, tapeset, z80tonex
from .hooklib import CMP_R as CMP
from .detectors import double_dragon_load_profile as load_profile

ROOT = Path(__file__).resolve().parents[1]
TAPE = '11bdbca5dedd65688699b1a646ccd36c'
START = '4d0e210215d820b31a5d9f4d2809585f'
TAIL_ADDR = 0xAE80
LIVES = (0x933D, 0x93B7, 0x93B5, 0x93A2, 0x93C0, 0x93BA, 0x945B)
TRAINERS = ('Infinite lives', 'Infinite credits', 'Freeze timer')
OPERANDS = (
    'caller',
    'cfrom',
    'cto',
    'compose',
    'entry',
    'skipsite',
    'skiptgt',
    'row_site',
    'row_target',
    'row_return',
)
CONFIG = OPERANDS + ('lives_site', 'credit_site', 'timer_site')
FEED_BLOCKS = range(3, 21)      # the tape blocks the fix off's feeder serves, in tape order (1-based)
FEED_FIRST = 8                  # the next one on the tape at the start: mission 2's stage stub
PATCH_VERSION = '1.1'           # 1.1: the feeder in the start (the fix off runs without a tape); 1.0: it read the tape
INIT_FETCHES = 39               # tape_init's M1 fetches to $EA9C, the ROM's tails included


def _unique(data, pattern):
    needle = bytes.fromhex(pattern)
    if data.count(needle) != 1:
        raise ValueError('Double Dragon site is missing or ambiguous: ' + pattern)
    return data.index(needle)


def _expect(data, addr, expected):
    if data[addr : addr + len(expected)] != expected:
        raise ValueError('unexpected Double Dragon bytes at $%04X' % addr)


def _word(n):
    return struct.pack('<H', n)


def level_layout(memory, mission):
    normal = _unique(memory, '1aa623b612c9')
    inverse = _unique(memory, 'c57e472f4f237e2fa14f1aa0b112c1c9')
    entry = _unique(memory, 'dd2100003a')
    compose = entry - 197
    save = entry - 12
    _expect(memory, save, bytes.fromhex('edb0e1'))
    _expect(memory, compose + 0x28, b'\x21' + _word(compose + 0x286))
    row = _unique(memory, 'c5e5ebcd') + 3
    _expect(memory, row + 3, b'\x01')
    _expect(memory, row + 26, b'\xeb\xe1\x01\x20\x00')
    lives = LIVES[mission - 1]
    timer = _unique(memory, '7e3d77feff20') + 1
    for addr, op in zip((lives, lives + 25, timer), (0x3D, 0x35, 0x3D)):
        _expect(memory, addr, bytes([op]))
    return dict(
        caller=_unique(memory, 'cd12e6cd') + 3,
        cfrom=compose + 0x29A,
        cto=compose + 0x29A,
        compose=compose + 0x28,
        entry=entry,
        skipsite=save,
        skiptgt=save + 1,
        row_site=row,
        row_target=row + 1,
        row_return=row + 26,
        normal=normal,
        inverse=inverse,
        lives_site=lives,
        credit_site=lives + 25,
        timer_site=timer,
    )


def _tables(page):
    for i in range(256):
        page[0x1000 + i] = ((i - 0xEC) // 2 * 16) & 255
        page[0x1100 + i] = (i & 30) // 2
        pixels = [1 + ((i >> s) & 1) if i & (16 << s) else 0 for s in (3, 2, 1, 0)]
        page[0x1200 + i] = pixels[0] * 16 + pixels[1]
        page[0x1300 + i] = pixels[2] * 16 + pixels[3]
        for pair in range(4):
            page[0x800 + pair * 256 + i] = 17 + 16 * ((i >> (7 - 2 * pair)) & 1) + ((i >> (6 - 2 * pair)) & 1)


class DragonPatch:
    name = 'Double Dragon'
    setup_call = 0xD000
    uses_printer_buffer = True
    tail_addr = TAIL_ADDR
    slot1 = (21, 0x3A00)
    altrom = (0x2000, 0x4000)
    ram_slot1_after_alt = True

    def __init__(self, tape):
        tapeset.match([tape], [[TAPE]])
        self.tape = Path(tape)
        self.raw = self.tape.read_bytes()
        self.blocks = tapeset.data_blocks(self.raw, 'tap')
        self.hooks = load_profile()['hooks']
        self.sym = {k: int(v, 16) for k, v in self.hooks['syms'].items()}
        self.stub_extra = bytes.fromhex(self.hooks['setup'])
        self.layouts = []
        self.extra_banks = {}
        self.extra_origins = []

    def _copy(self, bank, dst, block, src, size):
        data = self.blocks[block - 1][src + 1 : src + 1 + size]
        if len(data) != size or dst + size > 16384:
            raise ValueError('invalid tape copy')
        self.extra_banks.setdefault(bank, bytearray(16384))[dst : dst + size] = data
        self.extra_origins.append((block - 1, src + 1, size, bank, dst))

    def _mission(self, number, main):
        memory = bytes(0x9056) + main
        self.layouts.append(level_layout(memory, number))
        out = bytearray(main)
        sites = []
        if number < 7:
            address = _unique(main, 'dd2160ea119600cd5605') + 7
            sites.append((address, self.sym['loader'], 0xCD))
        # Later missions offer to rewind the tape after a game over. Both
        # the header and loader requests are identifiable by IX and DE.
        for pattern in ('dd2150c3111000af37cd5605', 'dd214ce111a00f3eff37cd5605'):
            needle = bytes.fromhex(pattern)
            pos = main.find(needle)
            while pos >= 0:
                sites.append((pos + len(needle) - 3, self.sym['restart'], 0xC3))
                pos = main.find(needle, pos + len(needle))
        for offset, target, opcode in sites:
            _expect(main, offset, bytes.fromhex('cd5605'))
            out[offset : offset + 3] = bytes([opcode]) + _word(target)
        return out

    def plan(self):
        """The tape copies into banks 16-30 (extra_origins) and the seven missions' layouts, with no snapshot. -> the
        seven mission images with their native tape calls."""
        self.layouts.clear()
        self.extra_banks.clear()
        self.extra_origins.clear()
        # The rewind copy and NEXLOAD printer-buffer repair read these
        # three banks directly from the player's tape.
        for block, src, bank, dst, size in (
            (5, 0, 28, 0, 6912),
            (4, 0xEADA - 0xE14C, 28, 0x1B5B, 2),
            (7, 0, 28, 0x1B5E, 0x24A2),
            (7, 0x24A2, 29, 0, 13552 - 0x24A2),
            (6, 0, 29, 0x1056, 0x2FAA),
            (6, 0x2FAA, 30, 0, 20726 - 0x2FAA),
            (4, 0, 30, 0x214C, 4000),
        ):
            self._copy(bank, dst, block, src, size)
        levels = [
            self._mission(i, self.blocks[block - 1][1:20727])
            for i, block in enumerate((6, 9, 11, 13, 15, 17, 19), 1)
        ]
        for i in range(6):
            b, stub, game = 16 + 2 * i, 8 + 2 * i, 9 + 2 * i
            self._copy(b, 0, game, 0, 16384)
            self._copy(b + 1, 0, game, 16384, 4342)
            self._copy(b + 1, 0x1800, stub, 0, 150)
        self._copy(27, 8192, 20, 0, 1360)
        return levels

    def apply(self, snap):
        if not snap.is128 or snap.pc != 0xEA9C or snap.port7ffd != 0x10:
            raise ValueError('expected the normalized Double Dragon tape start')
        levels = self.plan()
        for game, source in ((5, 28), (2, 29), (0, 30)):
            if snap.banks[game] != self.extra_banks[source]:
                raise ValueError('start bank %d differs from original tape' % game)
        for i in range(6):
            b, stub = 16 + 2 * i, 8 + 2 * i
            stub_call = _unique(self.blocks[stub - 1][1:151], 'cd5605')
            self.extra_banks[b + 1][0x1801 + stub_call : 0x1803 + stub_call] = _word(self.sym['block_load'])
            self.extra_banks[b][:] = levels[i + 1][:16384]
            self.extra_banks[b + 1][:4342] = levels[i + 1][16384:]
        for game, source in ((2, 29), (0, 30)):
            bank = self.extra_banks[source]
            if game == 2:
                bank[0x1056:] = levels[0][:0x2FAA]
            else:
                bank[:0x214C] = levels[0][0x2FAA:]
                _expect(bank, 0x2612, bytes.fromhex('fb76f3012c01'))
                _expect(bank, 0x285D, bytes.fromhex('c234e6ed7b65e8c9'))
                bank[0x2615:0x2618] = b'\xc3' + _word(self.sym['render'])
                bank[0x285E:0x2860] = _word(self.sym['copy_exit'])
            snap.banks[game] = bytes(bank)
        page = bytearray(8192)
        code = bytes.fromhex(self.hooks['code'])
        page[: len(code)] = code
        start = self.sym['loader'] - 8192
        loader = bytes.fromhex(self.hooks['loader'])
        page[start : start + len(loader)] = loader
        _tables(page)
        for i, layout in enumerate(self.layouts):
            table = self.sym['level_config'] - 8192 + i * 32
            for j, key in enumerate(CONFIG):
                value = _word(layout[key])
                page[table + 2 * j : table + 2 * j + 2] = value
                if i == 0:
                    pos = self.sym[key] - 8192 + int(key in OPERANDS)
                    page[pos : pos + 2] = value
        # The beeper samples the 128K BASIC ROM as a noise table. Its
        # waveform depends on bit four at the original addresses.
        from skoolkit import ROM128

        basic = Path(ROM128[1]).read_bytes()
        for addr, code in ((0x0554, 'f1c9'), (0x0CF6, 'c1c9'), (0x1E7D, 'ed79c9')):
            _expect(basic, addr, bytes.fromhex(code))
        low = basic[:8192]
        page[0x1D00:] = basic[0x3D00:]
        self.altrom_low = (25, low)
        self.extra_banks[12] = bytes(8192) + low
        self.hook_page_data = bytes(page)
        self.page = self.hook_page_data

    def plain_support(self):
        """Bank 1 is unmapped during play. The first selected trainer arms the IM 2 entry."""
        page = bytearray.fromhex(self.hooks['plain'])
        offset = self.sym['plain_image'] - 0xC000 - self.sym['plain_work']
        gates = offset + self.sym['plain_gates']
        page[gates : gates + 15] = bytes.fromhex(self.hooks['gate'] + self.hooks['portal'])
        table = offset + self.sym['plain_levels']
        for i, block in enumerate((6, 9, 11, 13, 15, 17, 19)):
            main = self.blocks[block - 1][1:20727]
            forward = 0
            if i < 6:
                forward = 0x9056 + _unique(main, '3cbeca61ea') + 2
                stub = self.blocks[7 + 2 * i][1:151]
                _expect(stub, (0x66 if i == 5 else 0x40), bytes.fromhex('c35690'))
            rewind = bytes.fromhex('dd214ce111a00f3eff37cd5605c360ea')
            returns = [0x9056 + j + len(rewind) - 3 for j in range(len(main)) if main.startswith(rewind, j)]
            if len(returns) != (0 if i == 0 else 2 if i == 1 else 1):
                raise ValueError('unexpected rewind sites in mission %d' % (i + 1))
            sites = [self.layouts[i][k] for k in CONFIG[-3:]] + [forward] + returns
            struct.pack_into('<6H', page, table + i * 12, *(sites + [0] * (6 - len(sites))))
        _expect(self.blocks[3], 1 + 0xEAD7 - 0xE14C, bytes.fromhex('c35690ed4d'))
        # Recover the first IRQ's temporarily borrowed bytes from their TAP origins.
        saved = offset + self.sym['plain_original']
        length = len(bytes.fromhex(self.hooks['arm']))
        # Interrupts can be enabled after a real ROM cassette read. Keep
        # the original IM 2 vectors valid while bank 1 is paged in.
        vector = 1 + 0xE200 - 0xE14C
        _expect(self.blocks[3], vector, bytes([0x5B]) * 257)
        copies = [(3, 1 + 0xEADA - 0xE14C, 2, 1, saved), (6, 1, length - 3, 1, saved + 3), (3, vector, 257, 1, 0x2200)]
        sites = [(1, 0, bytes(page[:saved])), (1, saved + length, bytes(page[saved + length :]))]
        return copies, sites

    def feed_support(self):
        """The fix off's tape delivery (the owner's three layers, 2026-12-01; games/double_dragon.md "Tape start"): the
        feeder in bank 1 with its tables, the gate and portal, and mission 1's stub load pointed at the gate. Every later
        tape block comes from the tape banks TAP1 fills (blocks 3-20 in tape order; block 3's 16 header bytes in bank 1).
        Needs plan(). -> (copies, sites): TAP1 copies (block, source, length, bank, offset) and (bank, offset, bytes)."""
        feed = bytearray.fromhex(self.hooks['feed'])
        at = self.sym['feed_at']

        def put(addr, data):                    # addr: the feeder's own (0000-1FFF) view
            o = addr + 0xE000 - at
            if o < 0 or o + len(data) > len(feed):
                raise ValueError('feeder table overflow at $%04X' % addr)
            feed[o : o + len(data)] = data

        table, chunks, sites, armed = [], [], [], None
        for n in FEED_BLOCKS:
            data = self.blocks[n - 1][1:-1]
            if n == 3:
                length, runs = 16, [(2 * 1 + 1, self.sym['f_header'], 16)]
            else:
                length = self._extent(n - 1)            # the game's DE: two tape bytes follow each checksum
                runs = self._chunks(n - 1, length)
            calls, region = [], 0xFF
            if n == 4:
                calls, region = [i + 1 for i in range(length) if data[i : i + 3] == bytes.fromhex('cd2af0')], 1
            elif n in (6, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19):  # mission 1, then stub and main pairs
                calls = [i + 1 for i in range(length) if data[i : i + 3] == bytes.fromhex('cd5605')]
                region = 1 if n % 2 == 0 and n != 6 else 0
            if len(calls) > 4 or (region != 0xFF and not calls):
                raise ValueError('tape block %d: %d tape calls' % (n, len(calls)))
            if n == 6:
                armed = [(0x9056 + c + 2) for c in calls]
            table += [length & 255, length >> 8, len(chunks), len(runs), region, len(calls),
                      (self.sym['f_sites'] + 2 * len(sites)) & 255, (self.sym['f_sites'] + 2 * len(sites)) >> 8]
            chunks += runs
            sites += calls
        if len(table) > 20 * 8 or len(chunks) > 48 or len(sites) > 32:
            raise ValueError('feeder tables too large')
        put(self.sym['f_pos'], bytes([FEED_FIRST - FEED_BLOCKS[0], len(FEED_BLOCKS)]))
        put(self.sym['f_armed'], b''.join(_word(a) for a in armed) + bytes(16 - 2 * len(armed)))
        put(self.sym['f_blocks'], bytes(table))
        put(self.sym['f_chunks'], b''.join(bytes([p]) + _word(o) + _word(n) for p, o, n in chunks))
        put(self.sym['f_sites'], b''.join(_word(c) for c in sites))
        bank1 = at - 0xC000
        header = self.sym['f_header'] + 0xE000 - at
        copies = [(2, 1, 16, 1, bank1 + header)]
        lit = [(1, bank1, bytes(feed[:header])), (1, bank1 + header + 16, bytes(feed[header + 16 :])),
               (1, self.sym['f_tail'] + 0x2000, bytes.fromhex(self.hooks['tail']))]
        portal = bytes.fromhex(self.hooks['portal'])
        lit += [(2, self.sym['plain_page'] - 0x8000, portal)]    # the gate: tape_init writes it (start_header)
        lit += [(2, a - 2 - 0x8000, _word(self.sym['plain_gate'])) for a in armed]
        return copies, lit

    def _extent(self, k):
        """Data bytes of block k (0-based) held from its first byte on in the tape banks: the length the game loads."""
        d = 0
        while any(kk == k and bank >= 16 and src <= d + 1 < src + n for kk, src, n, bank, _ in self.extra_origins):
            d = max(src + n - 1 for kk, src, n, bank, _ in self.extra_origins
                    if kk == k and bank >= 16 and src <= d + 1 < src + n)
        return d

    def _chunks(self, k, length):
        """Block k's (0-based) data bytes 0..length-1 as [(8K page, offset, length)] within single pages of the tape
        banks (extra_origins), longest origin first."""
        out, d = [], 0
        while d < length:
            best = None
            for kk, src, n, bank, dst in self.extra_origins:
                if kk == k and bank >= 16 and src <= d + 1 < src + n:
                    run = src + n - (d + 1)
                    if best is None or run > best[0]:
                        best = (run, bank, dst + d + 1 - src)
            if best is None:
                raise ValueError('tape block %d byte %d is in no tape bank' % (k + 1, d))
            run, bank, off = best
            while run and d < length:
                page, po = 2 * bank + off // 8192, off % 8192
                n = min(run, 8192 - po, length - d)
                out.append((page, po, n))
                d, off, run = d + n, off + n, run - n
        return out

    def start_header(self, original):
        """The tape start's header: original's (double_dragon_start.z80 bytes) entered at tape_init in bank 1 (7FFD
        $11), its R lowered by tape_init's INIT_FETCHES, and tape_init with the registers it restores. The plain .nex
        (fix off) builds its start-up tail in the 88 bytes at $5B00, which must stay zero in the start, so the gate at
        $5B54 is written by tape_init. -> (header, tape_init's bytes)"""
        head = bytearray(nxc.start_header(original))
        if head[32] | head[33] << 8 != 0xEA9C or head[35] != 0x10 or head[8] | head[9] << 8 != 0x5B54:
            raise ValueError('expected the normalized Double Dragon tape start')
        init = bytearray.fromhex(self.hooks['init'])

        def put(sym, data):
            at = self.sym[sym] - self.sym['tape_init']
            init[at : at + len(data)] = data

        put('init_af', bytes([0x21, head[1], head[0]]))           # LD HL,AF / PUSH HL ... POP AF
        put('init_bc', bytes([0x21]) + head[2:4])
        put('init_hl', bytes([0x21]) + head[4:6])
        put('init_de', bytes([0x11]) + head[13:15])
        put('init_gate', bytes.fromhex(self.hooks['gate']))
        head[32:34] = _word(self.sym['tape_init'])
        head[35] = 0x11
        head[11] = ((head[11] & 0x7F) - INIT_FETCHES) & 0x7F
        return bytes(head), bytes(init)

    def tape_start(self, original):
        """The fix off's start (TAP1 with the fix on and off): original (double_dragon_start.z80 bytes) with bank 1's
        trainer worker, feeder and tape_init, the portal and mission 1's call to the gate (start_header). Needs plan().
        -> (start bytes, TAP1 copies, TAP1 sites), the copies and sites for bank 1 and the start's literals only."""
        support, literals = self.plain_support()
        fcopies, fsites = self.feed_support()
        header, init = self.start_header(original)
        fsites = fsites + [(1, self.sym['tape_init'] - 0xC000, init)]
        snap = nxc.snapshot_of(original, nxc.KIND_Z80)
        banks = {b: bytearray(v) for b, v in snap.banks.items()}
        _expect(banks[1], 0, bytes(len(banks[1])))
        _expect(banks[2], 0x104E, bytes(8))
        _expect(banks[5], 0x1B00, bytes(0x5B))                  # the plain .nex's tail (88 bytes) and the gate
        for bank, dst, data in fsites:
            if bank == 2 and data == _word(self.sym['plain_gate']):
                _expect(banks[2], dst - 1, bytes.fromhex('cd5605'))
        copies = support + fcopies
        sites = literals + fsites
        for k, pos, n, bank, dst in copies:
            banks[bank][dst : dst + n] = self.blocks[k][pos : pos + n]
        for bank, dst, data in sites:
            banks[bank][dst : dst + len(data)] = data
        sites.sort(key=lambda x: (nxc.ORDER.index(x[0]), x[1]))
        return nxc.start_snapshot(header, {b: bytes(v) for b, v in banks.items()}), copies, sites

    def package(self, src, bare, dest):
        fields = dict(file=self.tape.name, title='Double Dragon', zxdb_entry='1456')
        info = dict(
            version=PATCH_VERSION,
            fix_label='Cyan fighters',
            publisher='Mastertronic Plus',
            build_screen='4128',
            trainers_played='Lives, credits and seconds are held independently.',
        )
        arm = [(5, 0x1B5B + j, v) for j, v in enumerate(bytes.fromhex(self.hooks['arm']))]
        trainers = [
            nxc.trn1(label, [(2, self.layouts[0][key] - 0x8000, 0), *arm]) for key, label in zip(CONFIG[-3:], TRAINERS)
        ]
        # Give the stock encoder original (unpatched) tape banks for its
        # source map. Added native CALLs and jumps belong in SIT1.
        tape_banks = sorted({b for _, _, _, b, _ in self.extra_origins})
        start = Path(src).read_bytes()
        copies = [
            (k, source, n, {28: 5, 29: 2, 30: 0}[b], dst)
            for k, source, n, b, dst in self.extra_origins
            if b in (28, 29, 30)
        ]
        copies += self.extra_origins
        # The fix off is the tape start: bank 1's trainer worker and feeder, the gate and mission 1's armed call.
        tape_start, support, literals = self.tape_start(start)
        copies.extend(support)
        header = nxc.start_header(tape_start)
        copies.sort(key=lambda x: (nxc.ORDER.index(x[3]), x[4]))
        table = nxc.tape_table(header, zlib.crc32(tape_start), copies, literals)
        tstart = Path(dest).with_name(Path(dest).stem + '_tape_start.z80')
        tstart.write_bytes(tape_start)
        native = Path(bare).read_bytes()
        # nxc.make derives both its bank sources and changed sites from the
        # table. Its standard matcher is allowed to choose short literals.
        # Replace those origins with the exact table and rebuild its SIT1.
        from . import nxcout
        f, _ = nxcout.nxc_make(
            str(self.tape),
            str(bare),
            fields,
            info,
            start=str(tstart),
            tape_banks=tape_banks,
            trainer_blocks=trainers,
            proof={
                'emulator': 'OverSpec',
                'hardware': 'Awaiting a Spectrum Next test',
                'coverage': 'Seven missions and eight trainer combinations',
            },
        )
        st = nxc.check_key(f, self.raw)[0]
        clean = nxc.TapeSnapshot(self.raw, nxc.KIND_TAP, table)
        changed = []
        for bank, data in nxc.nex_banks(native).items():
            if bank not in clean.banks:
                continue
            old = clean.banks[bank]
            i = 0
            while i < len(data):
                if data[i] == old[i]:
                    i += 1
                    continue
                j = i + 1
                while j < len(data) and data[j] != old[j]:
                    j += 1
                changed.append(struct.pack('<BHH', bank, i, j - i) + data[i:j])
                i = j
        sites = _word(len(changed)) + b''.join(changed)
        blocks = []
        for tag, data in nxc.blocks(f)[1]:
            if tag == nxc.TAPE_TAG:
                data = bytes([0, 1, 0]) + st.block(tag, 0)(nxc.zx0(table))
            elif tag == b'SIT1':
                data = st.block(tag)(nxc.zx0(sites))
            blocks.append((tag, data))
        f = nxc.seal(f[: nxc.CHECK_AT], blocks, st)
        if nxc.apply(f, game=self.raw) != native or _fix_off_z80(nxc.original_with_pokes(f, self.raw, [])) != tape_start:
            raise ValueError('packaged NEX or the fix off (the tape start) differs')
        Path(dest).write_bytes(f)
        return f


def _fix_off_z80(got):
    """What original_with_pokes returns for the clash fix off, as the start's .z80: it is that file, or, for a 128K start with
    banks above 7 and room for the tail, the plain .nex, whose banks 0-7 and header (in the stub's bank) make the .z80 again."""
    if got[:8] != b'NextV1.2':
        return got
    from . import nxc
    banks = nxc.nex_banks(got)
    return nxc.start_snapshot(bytes(banks[got[139]][nxc.PLAIN_STUB_HEAD:][:nxc.START_SIZE]), banks)


def build(src, tape, bare):
    if hashlib.md5(Path(src).read_bytes()).hexdigest() != START:
        raise ValueError('unsupported Double Dragon start')
    patch = DragonPatch(tape)
    z80tonex.convert(str(src), str(bare), quiet=True, patch=patch)
    bare = Path(bare)
    bare.write_bytes(z80tonex.automap_off(bare.read_bytes()))
    patch.output = bare.resolve()
    return patch


def _edit_start(raw, edits):
    """A start (.z80 bytes) with [(bank, offset, bytes)] written. -> bytes"""
    banks = {b: bytearray(v) for b, v in nxc.snapshot_of(bytes(raw), nxc.KIND_Z80).banks.items()}
    for bank, off, data in edits:
        banks[bank][off : off + len(data)] = data
    return nxc.start_snapshot(nxc.start_header(bytes(raw)), {b: bytes(v) for b, v in banks.items()})


def delivery_tests(start, tapes, neg=True):
    """docs/ENGINE_CONTRACT.md delivery_tests: start + TAP1 alone (no SIT1: the fix off) plays through every mission
    without a tape. start: the tape start (.z80 path or bytes); tapes: [the TAP] (double_dragon_start.z80, the
    original start, beside it). On the Next model with Sinclair's ROM, the tape banks as TAP1 fills them: the six
    stub requests (each to the stub's jump into the next overlay at 9056) and mission 7's rewind (to the opening
    loader's jump into mission 1), never running the ROM's LD-BYTES or the loader's $F02A reader; at each the 48K equal
    the original start's with the real tape (SkoolKit's tape tracer) but for the gate, the portal and the armed calls.
    Negative controls: the start with mission 1's call back on the ROM must wait for the tape; the feeder with mission
    2's first page one off must differ. -> Counter, ! = failure"""
    from collections import Counter

    from . import double_dragon_verify as V

    tapeset.match(tapes, [[TAPE]])
    raw = start if isinstance(start, (bytes, bytearray)) else Path(start).read_bytes()
    original = Path(tapes[0]).with_name('double_dragon_start.z80').read_bytes()
    if hashlib.md5(original).hexdigest() != START:
        raise ValueError('double_dragon_start.z80 beside the tape differs')
    patch = DragonPatch(tapes[0])
    patch.plan()
    want = V.tape_handovers(original, patch)
    gate = set(range(0x5B54, 0x5B5B)) | set(range(0x904E, 0x9056))

    regs = V.start_registers(original)

    def run(raw_start):
        try:
            got, at = V.fed_handovers(raw_start, patch)
        except V.TapeWait as e:
            return str(e)
        return [('start registers', [i for i in range(len(regs)) if at[i] != regs[i]])] + V.delivery_compare(got, want, gate)

    c = Counter()
    res = run(raw)
    if isinstance(res, str):
        c['delivery: the start alone %s!' % res] += 1
    else:
        for name, bad in res:
            if bad:
                c['delivery: %s differs from the real tape at %d places (first %s)!' % (name, len(bad), hex(bad[0]))] += 1
            else:
                c['delivery: start, handovers and rewind from the start alone as the real tape'] += 1
    if neg:
        snap = nxc.snapshot_of(bytes(raw), nxc.KIND_Z80)       # bank 1 at 0000 in the feeder's view: + 0x2000
        first = struct.unpack_from('<H', snap.banks[1], patch.sym['f_armed'] + 0x2000)[0]
        res = run(_edit_start(raw, [(2, first - 2 - 0x8000, bytes.fromhex('5605'))]))
        c['negative: start without the armed call waits for the tape' if isinstance(res, str) and 'tape wait' in res
          else 'negative: start without the armed call did not wait for the tape!'] += 1
        at = patch.sym['f_blocks'] + 8 * (9 - FEED_BLOCKS[0]) + 0x2000
        chunk = patch.sym['f_chunks'] + 5 * snap.banks[1][at + 2] + 0x2000
        res = run(_edit_start(raw, [(1, chunk, bytes([snap.banks[1][chunk] + 1]))]))
        c['negative: feeder with mission 2 a page off differs' if isinstance(res, str) or any(b for _, b in res)
          else 'negative: feeder with mission 2 a page off matched!'] += 1
        # The tape's picture (block 5) is reloaded to the screen at the rewind: a page off must change the screen.
        at = patch.sym['f_blocks'] + 8 * (5 - FEED_BLOCKS[0]) + 0x2000
        chunk = patch.sym['f_chunks'] + 5 * snap.banks[1][at + 2] + 0x2000
        res = run(_edit_start(raw, [(1, chunk, bytes([snap.banks[1][chunk] + 1]))]))
        screen = not isinstance(res, str) and any(0x4000 <= a < 0x5B00 for name, bad in res if name == 'rewind'
                                                  for a in bad)
        c['negative: tape picture a page off changes the screen at the rewind' if screen
          else 'negative: tape picture a page off left the screen unchanged!'] += 1
    return c


def boot_check(nex, snapshot, patch=None):
    from . import nextboot

    start = z80tonex.Z80Snapshot(snapshot)
    _, address, length = nextboot.tail_of(str(nex))
    bad = []
    for nexload in (False, True):
        bad.extend(nextboot.check(str(nex), snapshot, patch, (address, address + length), nexload=nexload))
        model = nextboot.boot(str(nex), start.pc, nexload=nexload, sysrom=nextboot.system_rom3()[0])
        if model['R'][15] != start.r:
            bad.append(('R', model['R'][15], start.r))
    return bad


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    from .double_dragon_verify import compare_with_negatives

    counts = compare_with_negatives(patch, rzx_path, stop)
    return counts, []


def unit_tests(patch, src, dest):
    """Every tool-menu selection, with and without the fix, against independent expected bytes."""
    from collections import Counter

    from .double_dragon_verify import fed_trainers

    checks = Counter()
    blob = patch.package(src, patch.output, dest)
    tape, original = patch.raw, Path(src).read_bytes()
    start = Path(dest).with_name(Path(dest).stem + '_tape_start.z80').read_bytes()
    game = Path(patch.output).read_bytes()
    title = nxc.text_fields(blob, b'INF1')
    if int(title['build_screen']) != 4128:
        checks['loading picture!'] += 1
    for mask in range(8):
        selected = [i + 1 for i in range(3) if mask & (1 << i)]
        output = nxc.apply(blob, game=tape, chosen=selected)
        banks = nxc.nex_banks(output)
        for bank, data in nxc.nex_banks(game).items():
            expected = bytearray(data)
            if bank == 2:
                for index in selected:
                    addr = patch.layouts[0][CONFIG[-3:][index - 1]]
                    expected[addr - 0x8000] = 0
            if bank == 5 and selected:
                arm = bytes.fromhex(patch.hooks['arm'])
                expected[0x1B5B : 0x1B5B + len(arm)] = arm
            if banks[bank] != expected:
                checks['trainer banks!'] += 1
        off = _fix_off_z80(nxc.original_with_pokes(blob, tape, selected))
        base = nxc.snapshot_of(start, nxc.KIND_Z80)
        result = nxc.snapshot_of(off, nxc.KIND_Z80)
        base.banks[2] = bytearray(base.banks[2])
        for index in selected:
            address = patch.layouts[0][CONFIG[-3:][index - 1]]
            base.banks[2][address - 0x8000] = 0
        if selected:
            bank = bytearray(base.banks[5])
            arm = bytes.fromhex(patch.hooks['arm'])
            bank[0x1B5B : 0x1B5B + len(arm)] = arm
            base.banks[5] = bank
        if (
            any(result.banks[b] != expected for b, expected in base.banks.items())
            or nxc.start_header(off) != nxc.start_header(start)
        ):
            checks['original trainers!'] += 1
        checks['fix-off handovers'] += fed_trainers(off, patch, selected)
        checks['menu combinations'] += 2
    return checks


def auto(a, z80, name, out, say):
    import tempfile
    from collections import Counter

    tapes = getattr(a, 'tape', None) or []
    tapeset.match(tapes, [[TAPE]])
    folder = Path(out)
    plain = folder / (name + '.nex')
    native = folder / (name + '_sprites.nex')
    z80tonex.convert(z80, str(plain), TAIL_ADDR, quiet=True, keep_printer_buffer=True)
    plain.write_bytes(z80tonex.automap_off(plain.read_bytes()))
    patch = build(z80, tapes[0], native)
    say('Game      : Double Dragon (Mastertronic Plus)')
    errors = []
    for kind, file, engine in [('Plain', plain, None), ('Sprites', native, patch)]:
        problems = boot_check(file, z80, engine)
        errors.extend(problems)
        say(
            '%-10s: %s %s  boot %s'
            % (
                kind,
                file.name,
                hashlib.md5(file.read_bytes()).hexdigest(),
                'OK' if not problems else repr(problems[:2]),
            )
        )
    start = folder / (name + '_tape_start.z80')     # the .nxc's start: the tape delivery in it (three layers)
    start.write_bytes(patch.tape_start(Path(z80).read_bytes())[0])
    say('Tape start: %s  %s  (double_dragon_start.z80 + the feeder in bank 1, gate, portal, mission 1 call armed)'
        % (start.name, hashlib.md5(start.read_bytes()).hexdigest()))
    delivery = delivery_tests(start, tapes)
    errors.extend(key for key in delivery if key.endswith('!'))
    say('Delivery  : %s' % ', '.join('%s %d' % kv for kv in sorted(delivery.items())))
    (folder / (name + '_tape_outputs.json')).write_text(
        json.dumps({'tape': {'start': start.name, 'tape_banks': sorted(patch.extra_banks)}}, indent=1) + '\n',
        newline='\n')
    with tempfile.TemporaryDirectory(prefix='dragon-menu-') as working:
        menu = Path(working) / (name + '.nxc')
        options = unit_tests(patch, z80, menu)
        failures = [key for key in options if key.endswith('!')]
        errors.extend(failures)
        say(
            'Unit      : %d menu selections, %d fix-off handovers (trainers), %s'
            % (
                options['menu combinations'],
                options['fix-off handovers'],
                'FAILED ' + repr(failures) if failures else 'PASSED',
            )
        )
        totals = Counter()
        for recording in a.rzx or []:
            counts, _ = verify(patch, recording, getattr(a, 'quick', None))
            totals.update(counts)
            say(
                'Verify    : %s, %d mission starts, %d frames, %d post-HALT copies, '
                '%d original update intervals, %d missing-sprite negatives, %d peak slots -> IDENTICAL'
                % (
                    Path(recording).name,
                    counts['missions'],
                    counts['frames'],
                    counts['updates'],
                    counts['intervals'],
                    counts['negatives'],
                    counts['peak slots'],
                )
            )
            say(
                'Archive   : %d fetch-count frame intervals differ from natural 128K timing'
                % counts['archive interval differences']
            )
    say('Result    : ' + ('FAILED' if errors else ('PASSED' if totals else 'rebuilt, no recording supplied')))
    return not errors


def main():
    """Package an existing build after checking that it matches a fresh conversion."""
    import argparse
    import tempfile

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('snapshot', type=Path)
    parser.add_argument('tape', type=Path)
    parser.add_argument('nex', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='dragon-package-') as folder:
        rebuilt = Path(folder) / 'default.nex'
        patch = build(args.snapshot, args.tape, rebuilt)
        if rebuilt.read_bytes() != args.nex.read_bytes():
            parser.error('the supplied NEX differs from the current build')
        patch.package(args.snapshot, rebuilt, args.output)


if __name__ == '__main__':
    main()
