"""Inferno: the copier-window hybrid build and its gate.

--copier-window-build makes the NEXes (the full game from the tape with --cw-full --cw-driver, English with
--cw-english, cheats with --cw-cheats); --copier-window-checks is the gate (games/inferno.md). The earlier
load-time sprite-store experiments (5-7 Nov 2026) were removed; what they taught is in docs/kb/lessons.
"""
import argparse
import textwrap
import re
from collections import Counter
from functools import reduce, lru_cache
import json
from pathlib import Path

ROM_ORG, ALT_PAGE, STATE_PAGE = 0x386E, 24, 68
SAVE_PAGE, LOAD_FRONT = 123, 0x0574
SD_AUTO = 0xFC06                        # the autosave entry in page 123 (asm sd_code), called from the driver
CHEATS = ('fuel', 'ammo')               # asm sd_cheat, page 123 1C09-1C0A: 1 = on (the .nxc's logic toggles)
EN_LEVEL, EN_START, EN_MAIN, EN_INTRO, EN_LEVELS = 0x050E, 0x05C5, 118, 119, 124
TAPE_FIRST, TAPE_LAST = 32, 55
CMP = tuple(i for i in range(30) if i not in (15, 25, 29))
ROOT = Path(__file__).resolve().parent.parent


def _profile_path():
    return ROOT / 'docs/profiles/inferno.json'


def load_profile():
    return json.loads(_profile_path().read_text())







def actor_descriptor(memory, image):
    """Read a candidate from the live original table; positions/owners are not asset keys."""
    ptr = memory[0xC100 + image] | memory[0xC100 + ((image + 1) & 255)] << 8
    if not 0x4000 <= ptr <= 0xFFFF:
        raise ValueError('actor pointer outside RAM: %02X -> %04X' % (image, ptr))
    page = memory[ptr] & 3
    pos, tiles = ptr + 1, []
    for row in range(256):
        if pos >= 65536:
            raise ValueError('actor record wraps')
        width = memory[pos]
        pos += 1
        if not width:
            return {'image': image, 'pointer': ptr, 'tiles': tuple(tiles)}
        if width > 128 or pos + width + 2 > 65536:
            raise ValueError('invalid actor run at %04X' % (pos - 1))
        dx, dy = memory[pos:pos + 2]
        dx, dy = (dx - 256 if dx > 127 else dx), (dy - 256 if dy > 127 else dy)
        pos += 2
        tiles.extend((dx + j, dy, memory[pos + j] + 256 * page) for j in range(width))
        pos += width
    raise ValueError('unterminated actor record')


@lru_cache(maxsize=32768)
def tile_pixels(raw):
    """Original tile pixels, Spectrum colour index; both black brightnesses normalize to zero."""
    attr = raw[8]
    bright = (attr >> 3) & 8
    ink, paper = (attr & 7) | bright, ((attr >> 3) & 7) | bright
    ink = ink if ink & 7 else 0
    paper = paper if paper & 7 else 0
    return bytes(ink if row & (128 >> x) else paper for row in raw[:8] for x in range(8))


def raw_tile(memory, tile):
    return bytes(memory[0xDC00 + 8 * tile:0xDC08 + 8 * tile]) + bytes((memory[0xFC00 + tile],))



















def map_tiles(memory):
    return tuple(memory[a] | (memory[a + 1] & 3) << 8 for a in range(0x9B00, 0x9F80, 2))













def tape_blocks(path):
    """Refuse unsupported content rather than silently losing a tape control block."""
    from skoolkit.tape import parse_tzx
    tape = parse_tzx(str(path))
    if tape.warnings:
        raise ValueError('TZX warnings: ' + str(tape.warnings))
    blocks = []
    for b in tape.blocks:
        if b.block_id == 0x10:
            data = bytes(b.data)
            if len(data) < 2 or reduce(int.__xor__, data, 0):
                raise ValueError('invalid block/checksum at TZX block %d' % b.number)
            blocks.append(data)
        elif b.block_id not in (0x20, 0x30):
            raise ValueError('unsupported TZX block %02x' % b.block_id)
    if len(blocks) != 32:
        raise ValueError('Inferno requires the 32 original header/data blocks')
    for i in range(0, len(blocks), 2):
        h, d = blocks[i:i + 2]
        if len(h) != 19 or h[0] != 0 or d[0] != 255:
            raise ValueError('invalid header/data pair %d' % (i // 2))
        if int.from_bytes(h[12:14], 'little') != len(d) - 2:
            raise ValueError('header length mismatch at pair %d' % (i // 2))
    return blocks


def packed_tape(blocks, start=4):
    """Pack raw blocks unchanged; descriptors address byte 0 (the flag) and include checksum."""
    if not 0 <= start <= len(blocks) <= 32:
        raise ValueError('invalid tape cursor/count')
    payload = bytearray()
    state = bytearray(8192)
    state[0:2] = bytes((start, len(blocks)))
    for i, block in enumerate(blocks):
        if not 2 <= len(block) <= 65535:
            raise ValueError('invalid raw block length')
        page, off = divmod(len(payload), 8192)
        desc = bytes((TAPE_FIRST + page,)) + off.to_bytes(2, 'little') + len(block).to_bytes(2, 'little')
        state[0x100 + 5 * i:0x105 + 5 * i] = desc
        payload.extend(block)
    if len(payload) > (TAPE_LAST - TAPE_FIRST + 1) * 8192:
        raise ValueError('tape exceeds reserved pages')
    pages = {TAPE_FIRST + i: bytearray(payload[i * 8192:(i + 1) * 8192]).ljust(8192, b'\0')
             for i in range((len(payload) + 8191) // 8192)}
    pages[STATE_PAGE] = state
    return pages


EN_CHARS = {'é': 0x80, 'ě': 0x82, 'Ě': 0x83, 'š': 0x84, 'č': 0x86, 'ř': 0x88, 'Ř': 0x89, 'ž': 0x8A, 'Ž': 0x8B, 'ý': 0x8C,
            'á': 0x8E, 'í': 0x90, 'ó': 0x96, 'ť': 0x98, 'ů': 0x9A, 'ú': 0x9C}


PC_USED = [0]


def _story_spans(old, new, base):
    """Changed bytes as (address, bytes) runs; a gap of up to 4 unchanged bytes costs no more than a new header."""
    runs, run = [], None
    for i in (i for i in range(len(new)) if new[i] != old[i]):
        if run and i - run[1] <= 4:
            run[1] = i
        else:
            if run:
                runs.append(run)
            run = [i, i]
    if run:
        runs.append(run)
    return [(base + a, bytes(new[a:b + 1])) for a, b in runs]


def _story_title(memory, image, screen):
    """The picture's top half (its title) from the English screen: cell by cell, bitmap and attribute.

    The screens' normal colours are 205, the game's 215; any non-zero level below 255 is normal. A cell
    that already shows the same colours (both blacks are one) is left alone."""
    def colour(rgb):
        r, g, b = rgb
        return (b > 0) | (r > 0) << 1 | (g > 0) << 2, int(255 in rgb)
    items = []
    for cell_row in range(12):
        base = 0x5800 + 32 * cell_row
        attrs = list(memory[base:base + 32])
        rows = [list(memory[screen(cell_row * 8 + y):screen(cell_row * 8 + y) + 32]) for y in range(8)]
        for col in range(32):
            a = attrs[col]
            ink, paper, bright = a & 7, a >> 3 & 7, a >> 6 & 1
            want = [[colour(image[col * 8 + x, cell_row * 8 + y]) for x in range(8)] for y in range(8)]
            shown = lambda y, x: (ink if rows[y][col] & 128 >> x else paper, bright)
            if all(want[y][x] == shown(y, x) or want[y][x][0] == shown(y, x)[0] == 0 for y in range(8) for x in range(8)):
                continue
            used = {c for line in want for c in line}
            indices = sorted({i for i, _ in used})
            clash = len(indices) > 2 or len({b for i, b in used if i}) > 1
            if clash:                                   # 14 cells where a title letter meets a star or moon:
                changed = Counter(want[y][x] for y in range(8) for x in range(8)   # black paper, the letters' ink,
                                  if want[y][x][0] and want[y][x] != shown(y, x))   # every other pixel in that ink
                paper = 0 if 0 in indices else paper
                ink, bright = changed.most_common(1)[0][0] if changed else (ink, bright)
            else:
                if not set(indices) <= {ink, paper}:
                    paper = paper if paper in indices else indices[0]
                    rest = [i for i in indices if i != paper]
                    ink = rest[0] if rest else ink
                bright = max((b for i, b in used if i), default=bright)     # the flag stripes: same colours, BRIGHT
            for y in range(8):
                rows[y][col] = sum(128 >> x for x in range(8) if ink != paper and
                                   (want[y][x][0] != paper if clash else want[y][x][0] == ink))
            attrs[col] = a & 0x80 | bright << 6 | paper << 3 | ink
        for y in range(8):
            address = screen(cell_row * 8 + y)
            items += _story_spans(memory[address:address + 32], rows[y], address)
        items += _story_spans(memory[base:base + 32], attrs, base)
    return items


HEADER_UNPACK = 0x86D9          # the attract header's unpacker: 48 pixel rows then 6 attribute rows at 4000
HEADER_DATA = 0x8758            # its data starts at the byte after this (HL = 86DF + 79, then INC HL)


def _header_runs(data, at, count):
    """The unpacker's runs: control C, length C/2+1; bit 0 set repeats one byte, clear copies that many."""
    out = []
    while len(out) < count:
        at += 1
        length, repeat = (data[at] >> 1) + 1, data[at] & 1
        at += 1
        out.append(data[at])
        for _ in range(length - 1):
            if not repeat:
                at += 1
            out.append(data[at])
    if len(out) != count:
        raise ValueError('attract header run crosses a section end')
    return out, at


def _header_pack(values):
    """Fewest bytes in the unpacker's run format (a run never crosses a section end)."""
    n = len(values)
    cost, step = [0] + [None] * n, [None] * (n + 1)
    for end in range(1, n + 1):
        for length in range(1, min(128, end) + 1):
            start = end - length
            options = [(1 + length, False)]
            if length > 1 and len(set(values[start:end])) == 1:
                options.append((2, True))
            for size, repeat in options:
                if cost[end] is None or cost[start] + size < cost[end]:
                    cost[end], step[end] = cost[start] + size, (length, repeat)
    runs, end = [], n
    while end:
        length, repeat = step[end]
        start = end - length
        runs.append(bytes(((length - 1) << 1 | repeat,)) + (bytes(values[start:start + 1]) if repeat else bytes(values[start:end])))
        end = start
    return b''.join(reversed(runs))


def attract_header(ram):
    """English credits header for the attract mode: HUDEBNI CAST -> MUSIC, GRAFICKA CAST -> GRAPHICS.

    The header is packed after its unpacker (86D9) in the main block. The two words are redrawn from the
    header's own 3x4 font (letter positions below), centred where the Czech stood, and packed again in the
    same format. Returns (address, bytes) for the English main table."""
    if bytes(ram[HEADER_UNPACK:HEADER_UNPACK + 13]) != bytes.fromhex('01 79 00 CD 52 00 3B 3B E1 09 11 00 40'):
        raise ValueError('unexpected attract header unpacker')
    bitmap, at = _header_runs(ram, HEADER_DATA, 1536)
    attrs, end = _header_runs(ram, at, 192)
    pixel = [[bool(bitmap[y * 32 + x // 8] & 128 >> x % 8) for x in range(256)] for y in range(48)]
    source = [row[:] for row in pixel]
    glyphs = {'P': (8, 11, 3), 'M': (32, 11, 5), 'G': (200, 11, 3), 'R': (204, 11, 3), 'A': (208, 11, 3),
              'I': (216, 11, 1), 'C': (218, 11, 3), 'H': (10, 27, 3), 'U': (14, 27, 3), 'S': (47, 27, 3)}
    for text, top, (x0, y0, x1, y1) in (('MUSIC', 27, (10, 24, 54, 31)), ('GRAPHICS', 11, (200, 8, 247, 15))):
        xs = [x for x in range(x0, x1 + 1) for y in range(top, top + 4) if source[y][x]]
        for y in range(y0, y1 + 1):                    # the Czech words and their accents
            pixel[y][x0:x1 + 1] = [False] * (x1 + 1 - x0)
        x = round((min(xs) + max(xs)) / 2 - (sum(glyphs[c][2] + 1 for c in text) - 1) / 2)
        for c in text:
            gx, gy, width = glyphs[c]
            for row in range(4):
                pixel[top + row][x:x + width] = source[gy + row][gx:gx + width]
            x += width + 1
    new_bitmap = [sum(128 >> b for b in range(8) if pixel[y][c * 8 + b]) for y in range(48) for c in range(32)]
    packed = _header_pack(new_bitmap) + _header_pack(attrs)
    if len(packed) > end - HEADER_DATA:
        raise ValueError('English attract header packs to %d bytes, %d available' % (len(packed), end - HEADER_DATA))
    check = bytearray(ram)
    check[HEADER_DATA + 1:HEADER_DATA + 1 + len(packed)] = packed
    got, at = _header_runs(check, HEADER_DATA, 1536)
    if got != new_bitmap or _header_runs(check, at, 192)[0] != attrs:
        raise ValueError('English attract header does not unpack to its picture')
    return HEADER_DATA + 1, packed


def story_tables(reference, folder, table, pages):
    """Patches for each level picture, as drawn by the game's own routine: its white-on-blue text cells and its title."""
    from PIL import Image
    from skoolkit.simulator import Simulator, SP
    from .build import rom48
    blocks = tape_blocks(reference / 'Inferno.tzx')
    pages[121] = bytearray(8192)
    for index in range(6):
        memory = list(rom48()) + [0] * 49152
        code = blocks[9 + 4 * index][1:-1] if False else blocks[5 + 4 * index][1:-1]
        memory[0xC350:0xC350 + len(code)] = code
        memory[0xFFF0:0xFFF2] = [0x76, 0x76]
        sim = Simulator(memory)
        sim.registers[SP] = 0xFF00
        memory[0xFF00:0xFF02] = [0xF0, 0xFF]
        sim.run(0xC350, 0xFFF0)
        image = Image.open(folder / ('level%da.png' % index)).convert('RGB').load()
        screen = lambda row: 0x4000 | (row & 0xC0) << 5 | (row & 7) << 8 | (row & 0x38) << 2
        items = []
        for row in range(96, 192):                      # the text box: white-on-blue cells
            address = screen(row)
            line = list(memory[address:address + 32])
            for col in range(32):
                if memory[0x5800 + (row >> 3) * 32 + col] & 0x3F == 0x0F:
                    line[col] = sum(128 >> x for x in range(8) if min(image[col * 8 + x, row]) > 100)
            items += _story_spans(memory[address:address + 32], line, address)
        items += _story_title(memory, image, screen)
        block = table(items, 2048)
        page, at = (127 if index < 3 else 121), 0x800 * (index % 3 + 1)
        pages[page][at:at + len(block)] = block


def english_pages(reference, path):
    """Text tables from the reviewed translation, which stays with the reference files (no game text here)."""
    import json
    from skoolkit.snapshot import get_snapshot
    data = json.loads(Path(path).read_text(encoding='utf8'))
    code = lambda s: bytes(EN_CHARS.get(c, ord(c)) for c in s)
    def table(entries, limit):
        out = bytearray()
        for dest, raw in entries:
            out += len(raw).to_bytes(2, 'little') + dest.to_bytes(2, 'little') + raw
        out += bytes(2)
        if len(out) > limit:
            raise ValueError('English table exceeds its page: %d' % len(out))
        return out
    ram = bytes(get_snapshot(str(reference / 'Inferno1_end.z80')))
    entries = []
    for cz, en in data['main']:
        old, new = code(cz), code(en)
        hits = [m.start() for m in re.finditer(re.escape(old), ram[0x6000:0x8700])]
        if not hits or len(new) > len(old):
            raise ValueError('English main entry %r: %d places, %d > %d bytes' % (cz, len(hits), len(new), len(old)))
        entries += [(0x6000 + hit, new.ljust(len(old), b' ')) for hit in hits]
    table_at = 0x6EAD                                  # command table: handler16 + 3 letters, first match wins
    if bytes(ram[table_at + 2:table_at + 5]) != b'HES' or bytes(ram[table_at + 37:table_at + 40]) != b'POM':
        raise ValueError('unexpected command table')
    hes, pom = bytes(ram[table_at:table_at + 5]), bytes(ram[table_at + 35:table_at + 40])
    entries.append((table_at, pom[:2] + b'HEL'))       # first, so a lone H is help and not the password prompt
    entries.append((table_at + 35, hes[:2] + b'PAS'))
    for index, old, new in ((1, b'RAP', b'REP'), (2, b'RED', b'KEY'), (5, b'ZBR', b'WEA'), (6, b'KON', b'QUI')):
        if bytes(ram[table_at + 5 * index + 2:table_at + 5 * index + 5]) != old:
            raise ValueError('unexpected command table entry')
        entries.append((table_at + 5 * index + 2, new))
    lines = []
    for para in data['intro'].strip().split('\n\n'):
        lines += textwrap.wrap(para, 36) + ['']
    intro = b''.join((b' ' + code(l) if l else b'') + b'\r\x80' for l in lines) + b'\r\x80\r\x80\r\0'
    if 0xABE3 + len(intro) > 0xC9B2:
        raise ValueError('English intro too long')
    entries.append(attract_header(ram))
    pages = {EN_MAIN: table(entries, 8192), EN_INTRO: table([(0xABE3, intro)], 8192)}
    for p in range(EN_LEVELS, EN_LEVELS + 4):
        pages[p] = bytearray(8192)
    for level in range(1, 7):
        mem = bytes(get_snapshot(str(reference / ('Inferno%d_end.z80' % level))))
        word = lambda a: mem[a] | mem[a + 1] << 8
        places = {'planet': word(0xABE0)}
        for mission in range(4):
            for i, what in enumerate(('brief', 'win', 'retry')):
                places['m%d.%s' % (mission + 1, what)] = word(0xABE2 + 22 * mission + 2 * i)
        end = bytes((13, 255))
        pointers = {'planet': 0xABE0}
        for mission in range(4):
            for i, what in enumerate(('brief', 'win', 'retry')):
                pointers['m%d.%s' % (mission + 1, what)] = 0xABE2 + 22 * mission + 2 * i
        size = {what: mem[dest:dest + 1024].index(255) + 1 for what, dest in places.items()}
        clusters, items = [], []
        for what in sorted(places, key=places.get):
            if clusters and clusters[-1][-1][1] + clusters[-1][-1][2] == places[what]:
                clusters[-1].append((what, places[what], size[what]))
            else:
                clusters.append([(what, places[what], size[what])])
        better = data.get('levels_pc', {})
        for cluster in clusters:                       # strings of a cluster may share its space: pointers follow
            room = sum(c[2] for c in cluster)
            key = lambda what: '%d.%s' % (level, what)
            chosen = {c[0]: code(data['levels'][key(c[0])]) + end for c in cluster}
            if sum(map(len, chosen.values())) > room:
                raise ValueError('English level %d cluster too long' % level)
            for what, _, _ in sorted(cluster, key=lambda c: len(better.get(key(c[0]), ''))):
                if key(what) in better:
                    new = code(better[key(what)]) + end
                    if sum(map(len, chosen.values())) - len(chosen[what]) + len(new) <= room:
                        chosen[what] = new
                        PC_USED[0] += 1
            at = cluster[0][1]
            for what, _, _ in cluster:
                items.append((at, chosen[what]))
                items.append((pointers[what], at.to_bytes(2, 'little')))
                at += len(chosen[what])
        block = table(items, 4096)
        index = level - 1
        pages[EN_LEVELS + index // 2][4096 * (index & 1):4096 * (index & 1) + len(block)] = block
    story_tables(reference, Path(path).parent / 'screens', table, pages)
    return pages


def loader_rom(code=None):
    from .build import rom48
    rom = bytearray(rom48())
    prof = load_profile()
    entry = prof['loader']['entry']
    old = bytes.fromhex(prof['loader']['original'])
    if rom[entry:entry + len(old)] != old:
        raise ValueError('unexpected ROM loader entry')
    code = code if code is not None else bytes.fromhex(prof['hooks']['rom'])
    if ROM_ORG + len(code) > 0x3D00 or any(b != 255 for b in rom[ROM_ORG:ROM_ORG + len(code) + 20]):
        raise ValueError('loader does not fit unused ROM')
    hooks = prof['hooks']
    front = bytes.fromhex(hooks['loadfront'])
    if LOAD_FRONT + len(front) > 0x05E3:
        raise ValueError('load front does not fit the old edge loop')
    rom[entry:entry + 3] = b'\xC3' + LOAD_FRONT.to_bytes(2, 'little')
    rom[LOAD_FRONT:LOAD_FRONT + len(front)] = front
    save = bytes.fromhex(hooks['savehook'])
    if bytes(rom[0x04C6:0x04C9]) != bytes.fromhex('21801F') or 0x04C6 + len(save) > 0x053F:
        raise ValueError('unexpected ROM SA-BYTES body')
    rom[0x04C6:0x04C6 + len(save)] = save
    for key, at, end in (('enlevel', EN_LEVEL, 0x0558), ('enstart', EN_START, 0x05DA), ('enstory', 0x0558, 0x0562),
                         ('enstory2', 0x05DA, 0x0605)):
        blob = bytes.fromhex(hooks[key])
        if at + len(blob) > end:
            raise ValueError('%s does not fit %04X-%04X' % (key, at, end))
        rom[at:at + len(blob)] = blob
    rom[ROM_ORG:ROM_ORG + len(code)] = code
    return rom


class LoaderMemory:
    """48K RAM unchanged, alt ROM and slot-0 tape/state mapping; all writes audited."""
    def __init__(self, ram, pages, code=None):
        self.ram = list(ram)
        self.rom = loader_rom(code)
        self.pages = {p: bytearray(v) for p, v in pages.items()}
        self.mmu0 = 255
        self.writes = []
        self.maps = []

    def __getitem__(self, a):
        if isinstance(a, slice):
            return [self[i] for i in range(*a.indices(65536))]
        if a < 8192 and self.mmu0 != 255:
            return self.pages[self.mmu0][a]
        return self.rom[a] if a < 16384 else self.ram[a]

    def __setitem__(self, a, v):
        self.writes.append((a, v, self.mmu0))
        if a < 8192 and self.mmu0 != 255:
            self.pages[self.mmu0][a] = v
        elif a >= 16384:
            self.ram[a] = v
        else:
            raise AssertionError('write to read-only ROM: %04X' % a)

    def nextreg(self, reg, value):
        if reg != 0x50:
            raise AssertionError('unexpected NextReg %02X' % reg)
        if value != 255 and value != STATE_PAGE and not TAPE_FIRST <= value <= TAPE_LAST:
            raise AssertionError('unallocated page %d' % value)
        self.mmu0 = value
        self.maps.append(value)







def expected_tile(memory, tile, flash=0):
    """Independent pixel truth, including both ULA FLASH phases and bright black normalization."""
    a = memory[0xFC00 + tile]
    bright = 8 if a & 64 else 0
    ink, paper = (a & 7) | bright, ((a >> 3) & 7) | bright
    if a & 128 and flash:
        ink, paper = paper, ink
    ink, paper = ink if ink & 7 else 0, paper if paper & 7 else 0
    return bytes(ink if memory[0xDC00 + tile * 8 + row] & (128 >> x) else paper
                 for row in range(8) for x in range(8))

























@lru_cache(maxsize=1)
def actor_row_lookup():
    """128KiB immutable row decoder; no game assets or silhouette decisions."""
    data = bytearray()
    for attr in range(128):
        bright = 8 if attr & 64 else 0
        ink, paper = attr & 7, (attr >> 3) & 7
        ink = (ink | bright) if bright and ink else ink + 1 if ink else 0
        paper = (paper | bright) if bright and paper else paper + 1 if paper else 0
        for row in range(256):
            for shift in (6, 4, 2, 0):
                pair = (row >> shift) & 3
                data.append(((ink if pair & 2 else paper) << 4) | (ink if pair & 1 else paper))
    return bytes(data)


















def owned_payload(pages,page,offset,size):
    result = bytearray()
    while size:
        count = min(size,8192-offset)
        result += pages[page][offset:offset+count]
        page,offset,size = page+1,0,size-count
    return bytes(result)






@lru_cache(maxsize=1)
def actor_fill_lookup():
    """Generic zero-pixel flags, final colouring and eight-pixel horizontal closure."""
    flags = bytes((2 if n >> 4 == 0 else 0) | (1 if n & 15 == 0 else 0) for n in range(256))
    finish,reach = bytearray(),bytearray()
    for exterior in range(4):
        for n in range(256):
            a,b = n >> 4,n & 15
            finish.append((a if a or exterior & 2 else 1)*16+(b if b or exterior & 1 else 1))
    for passable in range(256):
        for seeds in range(256):
            value = seeds & passable
            while True:
                new = (value | value << 1 | value >> 1) & passable
                if new == value:
                    break
                value = new
            reach.append(value)
    return flags,bytes(finish),bytes(reach)
























def copper_frame_template(attributes):
    """Fixed 1548-byte program; compiler must supply all 128 five-byte sprite records."""
    if len(attributes) != 640:
        raise ValueError('copper frame needs 128 complete sprite records')
    program = bytearray((0x80, 224))
    for sprite in range(128):
        program.extend((0x34, sprite))
        for field in range(5):
            program.extend((0x35 + field, attributes[sprite * 5 + field]))
    program.extend((0x6E, 0x80, 0x6B, 0x8B, 0x15, 1, 0x7F, 0, 255, 255))
    return bytes(program)










class CapturePatch:
    """Capture-only runtime. No sprite or Layer 2 registers are enabled by these hooks."""
    def __init__(self, code=None):
        prof = load_profile()
        self.syms = {k: int(v, 16) for k, v in prof['hooks']['syms'].items()}
        self.code = code if code is not None else bytes.fromhex(prof['hooks']['capture'])
        self.rom = loader_rom()
        org = self.syms['cap_scene']
        if org + len(self.code) >= 0x3D00 or any(v != 255 for v in self.rom[org:org + len(self.code)]):
            raise ValueError('capture code overlaps live ROM')
        self.rom[org:org + len(self.code)] = self.code
        lo, low = self.syms['cap_chk'], bytes.fromhex(prof['hooks']['caplo'])
        regblock = self.syms['rom_end']        # the stub writes 20 register bytes here at boot
        if lo < regblock + 20 or lo + len(low) > 0x3A00 or any(v != 255 for v in self.rom[lo:lo + len(low)]):
            raise ValueError('capture entry block overlaps live ROM or the stub register block')
        self.rom[lo:lo + len(low)] = low
        # page 80: the copier window and the hooks' timing helpers (cw_tin / cw_tout)
        self.head = bytes.fromhex(prof['hooks']['cwhead'])
        self.sites, self.stops = {}, {}
        for address, spec in prof['capture_sites'].items():
            a = int(address, 16)
            old = bytes.fromhex(spec['original'])
            new = b'\xC3' + self.syms[spec['symbol']].to_bytes(2, 'little') + bytes(len(old) - 3)
            self.sites[a] = old, new
            self.stops[a] = int(spec['stop'], 16)
        self.site_bytes = {a + j for a, (old, new) in self.sites.items() for j in range(len(old))}

    def apply_memory(self, memory):
        ram = list(memory)
        for a, (old, new) in self.sites.items():
            if bytes(ram[a:a + len(old)]) != old:
                raise ValueError('unexpected capture site bytes at %04X' % a)
            ram[a:a + len(new)] = new
        return ram


class CaptureMemory(LoaderMemory):
    """Page 68 state, page 80 (window + hook timing helpers), CTC channel 3 on the wall clock
    (`wall`, 3.5MHz T, set by the runner), NextReg $C8 (ULA interrupt seen) / $22 bit 7 (/INT) from
    the frame IRQ pulses in `irqs` (wall times; a pulse lasts CW_INT_PULSE T)."""
    def __init__(self, ram, state, patch, clk=1, ctc=True, phase=0, count0=0, irqs=()):
        self.ram, self.rom = ram, patch.rom
        self.pages = {STATE_PAGE: bytearray(state)}
        head = getattr(patch, 'head', None)
        if head is not None:
            page = bytearray(8192)
            page[:len(head)] = head
            page[CW_CLK] = clk
            self.pages[CW_PAGE] = page
        self.mmu0, self.speed = 255, 0
        self.writes, self.maps, self.fast_reads = [], [], 0
        self.ctc, self.phase, self.count0 = ctc, phase, count0
        self.wall, self.irqs, self.c8_clear, self.nr_sel, self.c8_reads = 0.0, sorted(irqs), -1e9, None, []
        self.ctc_writes = []

    def int_active(self):
        return any(t <= self.wall < t + CW_INT_PULSE for t in self.irqs)

    def c8(self):
        """Bit 0 set by a pulse since the last clear; a clear during a pulse does not take."""
        return int(any(t + CW_INT_PULSE > self.c8_clear and t <= self.wall for t in self.irqs))

    def read_port(self, regs, port):
        if port == CW_CTC_PORT:
            if not self.ctc:
                return 255                      # no CTC: floating bus, never counts
            return (self.count0 - int((self.wall + self.phase) // CW_TICK)) & 255
        if port == 0x253B and self.nr_sel == 0xC8:
            self.c8_reads.append(self.wall)
            return self.c8()
        if port == 0x253B and self.nr_sel == 0x22:
            return 0x80 if self.int_active() else 0
        if self.mmu0 == 255 and self.speed == 0 and port & 0xFF in (0x1F, 0xFE):
            return 255                          # game code (update model): as the original simulator
        raise AssertionError('unexpected port read %04X' % port)

    def write_port(self, regs, port, value, *args):
        if port == 0x243B and value in (0xC8, 0x22):
            self.nr_sel = value
        elif port == CW_CTC_PORT:
            self.ctc_writes.append(value)
        elif port & 0xFF == 0x6B and self.speed == 3:
            if getattr(self, 'dma', None) is None:   # the 8F7C map copy (zxnDMA, continuous)
                from .dma import DMA

                def stall(n):                       # CPU held while it runs: TECHNIQUES 1.0 2K copy,
                    regs[25] += round(n * CAP_DMA_CYCLES)   # 381.6 us at 28MHz (28MHz cycles a byte)
                self.dma = DMA(lambda a: LoaderMemory.__getitem__(self, a), self.__setitem__, None, stall=stall)
            self.dma.feed(value)
        else:
            raise AssertionError('unexpected port write %04X' % port)

    def __getitem__(self, a):
        if self.speed == 3 and isinstance(a, int):
            self.fast_reads += 1
        return super().__getitem__(a)

    def nextreg(self, reg, value):
        if reg == 0x07:
            if value not in (0, 3):
                raise AssertionError('unexpected CPU speed')
            self.speed = value
        elif reg == 0x50 and (value in (255, STATE_PAGE) or (value == CW_PAGE and CW_PAGE in self.pages)):
            self.mmu0 = value
            self.maps.append(value)
        elif reg == 0xC8 and value == 1:
            self.c8_clear = self.wall
        else:
            raise AssertionError('capture changed an unowned register/page')


def run_capture(patch, memory, registers, state, site, memory_class=CaptureMemory, limit=10000):
    """Differential instruction test through the displaced original instruction(s).

    No game-RAM exclusions except the checked patch bytes; even original CALL stack bytes must
    match. All temporary stack/register storage is in page 68. At every interrupt-enabled
    boundary, mapping/speed and original register/stack state must be safe for the game ISR.
    """
    from skoolkit.simulator import Simulator, SP
    from .dizzy6 import _rw_simulator
    from . import z80n, simpool
    source = list(memory)
    if registers[24] != site:
        raise AssertionError('capture state is not at the requested site')
    patched_ram = patch.apply_memory(source)
    original = simpool.machine(Simulator, source, registers, 'inferno.capture.original', copy=True)
    end = patch.stops[site]
    while original.registers[24] != end:
        original.opcodes[original.memory[original.registers[24]]]()
    mem = memory_class(patched_ram, state, patch)
    sim = simpool.machine(_rw_simulator(), mem, registers, 'inferno.capture.patched')
    sim.set_tracer(mem)
    r = sim.registers
    if r[26] != 1 or r[27] != 2:
        raise AssertionError('capture entry is not the proved IFF=1/IM2 gameplay domain')
    if site in (0x959B, 0x96A1) and r[6] != 0xC1:
        raise AssertionError('actor lookup does not use the C100 table')
    z80n.install(sim, mem.nextreg)
    elapsed, steps = 0.0, 0
    safe = [i for i in CMP if i != 24]
    timed = site in HOOK_TIMED and CW_PAGE in getattr(mem, 'pages', {})
    if timed:
        x0 = int.from_bytes(mem.pages[CW_PAGE][CW_X:CW_X + 2], 'little')
    while r[24] != end:
        if steps >= limit:
            raise AssertionError('capture did not return')
        if r[24] in patch.site_bytes and r[24] not in patch.sites:
            raise AssertionError('capture jumped into a patched instruction interior')
        # Fetching the opcode is a real memory read too; charge the extra 28MHz wait below.
        before, speed, reads = r[25], mem.speed, mem.fast_reads
        pc, page = r[24], mem.mmu0
        mem.wall = elapsed
        opcode = mem[r[24]]
        sim.opcodes[opcode]()
        # Transition instructions charged at 3.5MHz is a conservative bound.
        instruction_cost = _cost(r, before, speed, reads, mem)
        elapsed += instruction_cost
        if hasattr(mem, 'cost_components'):
            syms = patch.syms
            kind = ('scenery_source_compile' if page == 69 and syms['render_textmap.tm_source'] <= pc < syms['render_textmap.tm_full'] else
                    'scenery_map_bookkeeping' if page == 69 and pc < syms['render_textmap_end'] else 'frame_wrapper_prepare')
            mem.cost_components[kind] += instruction_cost
        if r[26] and opcode != 0xFB:   # EI: no IRQ before the next instruction
            if mem.mmu0 != 255 or mem.speed != 0 or getattr(mem,'mmu1',255) != 255 or getattr(mem,'mmu2',10) != 10:
                raise AssertionError('interrupt-enabled scratch mapping/fast beeper')
            if not (all(r[i] == registers[i] for i in safe) or
                    all(r[i] == original.registers[i] for i in safe)):
                raise AssertionError('interrupt-enabled intermediate register/stack state')
        steps += 1
    diffs = [i for i in CMP if r[i] != original.registers[i]]
    if diffs:
        raise AssertionError('capture registers differ: ' + str(diffs))
    if timed and r[15] != original.registers[15]:
        raise AssertionError('capture R %02X != %02X' % (r[15], original.registers[15]))
    expected_ram = original.memory[16384:]
    for a, (old, new) in patch.sites.items():
        expected_ram[a - 16384:a - 16384 + len(new)] = new
    actual_ram = mem.ram[16384:]
    if actual_ram != expected_ram:
        diffs = [i + 16384 for i, (a, b) in enumerate(zip(actual_ram, expected_ram)) if a != b]
        raise AssertionError('capture touched game RAM: ' + str(diffs[:8]))
    if mem.pages[STATE_PAGE][:0x3F0] != state[:0x3F0]:
        raise AssertionError('capture touched loader descriptors/cursor')
    added = elapsed - (original.registers[25] - registers[25])
    if timed and mem.pages[CW_PAGE][CW_CLK] == 1:
        x1 = int.from_bytes(mem.pages[CW_PAGE][CW_X:CW_X + 2], 'little')
        measured = x1 if site == 0x8F7C else (x1 - x0) & 0xFFFF
        measured -= 65536 if measured >= 32768 else 0
        mem.x_measured = measured
        if abs(measured - added) > HOOK_X_TOL:
            raise AssertionError('capture X %d != added %.1f' % (measured, added))
    if hasattr(mem, 'cost_components'):
        mem.cost_components['frame_wrapper_prepare'] -= original.registers[25] - registers[25]
    return mem.pages[STATE_PAGE], added, steps




HOOK_TIMED = (0x8F7C, 0x959B, 0x96A1)   # hooks that measure X and restore R (milestone 3)
CAP_DMA_CYCLES = 381.6 * 28 / 2048      # zxnDMA memory copy, 28MHz cycles a byte (hardware 2K figure)
HOOK_X_TOL = 12                         # T: two sync-loop latencies (KSYNC 6) + 28MHz rounding


class PausePatch(CapturePatch):
    """One checked initialization boundary, after original DI and before IM2 setup."""
    def __init__(self,code=None):
        h=load_profile()['hooks']
        self.code=bytes.fromhex(h['pause']) if code is None else code
        self.rom=loader_rom()
        org=int(h['syms']['pause_loading'],16)
        if org+len(self.code)>=0x3D00 or any(b!=255 for b in self.rom[org:org+len(self.code)]):
            raise ValueError('loading pause overlaps live ROM')
        self.rom[org:org+len(self.code)]=self.code
        self.sites={0x8EF9:(bytes.fromhex('329891'),b'\xC3'+org.to_bytes(2,'little'))}
        self.stops={0x8EF9:0x8EFC}
        self.site_bytes=set(range(0x8EF9,0x8EFC))








DRIVER_WRITE = {
    68: [(0x1D00, 0x1EF0)],
    75: [(0x1EC0, 0x1EE0), (0x1F00, 0x1FF0)],
    76: [(0x0C00, 0x1180), (0x1E90, 0x1EC0), (0x1F00, 0x1FF0)],
    78: [(0x1E80, 0x1E96), (0x1F00, 0x1FF0)],
    79: [(0x0800, 0x1800), (0x1E80, 0x1EA0), (0x1F00, 0x1FF0)],
    81: [(0x1800, 0x1BF0), (0x1C00, 0x1C80)],
    69: [(0x1C80, 0x1CC0), (0x1EA0, 0x1EAA), (0x1EB0, 0x1EC0), (0x1F00, 0x1FF0)],   # setup_display: colours, flags, stack
    82: [(0x1000, 0x2000)],                             # selection state, reset at load
    83: [(0, 0x2000)], 84: [(0, 0x2000)],
    **{p: [(0, 0x2000)] for p in range(85, 96)},
}


NR05_TEST = 0xBD                        # a Sinclair-2 / MD-2 / 60 Hz setting: only joystick 1 may change


class DriverMemory:
    """Whole loading driver from the 8EF9 gate: every page and slot, guarded writes and mappings."""
    def __init__(self, ram, rom, pages):
        self.ram, self.rom, self.pages = list(ram), rom, pages
        self.slots = [255, 255, 10, 11, 4, 5, 0, 1]
        self.reads = self.speed = self.selected = 0
        self.nr = {}

    def __getitem__(self, a):
        if isinstance(a, slice):
            return [self[i] for i in range(*a.indices(65536))]
        self.reads += 1
        s, p = a >> 13, self.slots[a >> 13]
        if p == 255:
            return self.rom[a]
        if s >= 2 and p in (10, 11, 4, 5, 0, 1):
            return self.ram[a]
        return self.pages[p][a & 8191]

    def __setitem__(self, a, v):
        s, p = a >> 13, self.slots[a >> 13]
        if p == 255:
            raise AssertionError('driver wrote ROM at %04X' % a)
        if s >= 2 and p in (10, 11, 4, 5, 0, 1):
            if a != 0x9198:
                raise AssertionError('driver wrote original RAM at %04X' % a)
            self.ram[a] = v
            return
        o = a & 8191
        if p in DRIVER_WRITE:
            if not any(l <= o < h for l, h in DRIVER_WRITE[p]):
                raise AssertionError('driver wrote page %d offset %04X' % (p, o))
        elif not (112 <= p <= 117 or p == 122 or 136 <= p < 216):
            raise AssertionError('driver wrote unowned page %d' % p)
        self.pages[p][o] = v

    def nextreg(self, reg, value):
        allowed = {0x50: (68, 69, 75, 76, 78, 79, 81, 255), 0x51: (68, 69, 75, 76, 78, 79, 82, 83, 84, 112, 113, 114, 115, 116, 122, 255),
                   0x52: (10, 113, 114, 115, 116, 117, 122, *range(85, 96), *range(96, 112), *range(136, 216)),
                   0x53: (11, *range(128, 136), *range(136, 216)), 0x57: (1, SAVE_PAGE)}
        if reg == 7 and value in range(4):
            self.speed = value
        elif reg == 5 and value & 0xC8 == 0x40 and value & 0x37 == self.nr.get(5, NR05_TEST) & 0x37:
            self.nr[5] = value                          # joystick 1 = Kempston 1, the rest kept
        elif reg in (0x62, 0x15, 0x6B, 0x64, 0x68, 0x69, 0x1C, 0x1B, 0x2F, 0x30, 0x31, 0x43, 0x40, 0x44, 0x6E, 0x6F):
            self.nr[reg] = value
        elif reg in allowed and value in allowed[reg]:
            self.slots[reg - 0x50] = value
        else:
            raise AssertionError('driver set NextReg %02X to %d' % (reg, value))

    def read_port(self, registers, port):
        if port != 0x253B or self.selected not in (5, 7, 0x14, 0x15, 0x40, 0x41, 0x43, 0x44, 0x57, 0x69, 0x6B):
            raise AssertionError('driver read unexpected IO')
        if self.selected == 0x57:
            return self.slots[7]
        if self.selected == 7:
            return self.speed | (self.speed << 4)
        return {5: self.nr.get(5, NR05_TEST), 0x14: 0xE3, 0x41: self.nr.get(0x40, 0) & 0x7F}.get(self.selected, 0)

    def write_port(self, registers, port, value, *args):
        if port & 0xFF == 0xFE and value < 8:           # the loading bars: border colour only, beeper bit clear
            return
        if port != 0x243B or value not in (5, 7, 0x14, 0x15, 0x40, 0x41, 0x43, 0x44, 0x57, 0x69, 0x6B):
            raise AssertionError('driver wrote IO')
        self.selected = value


def driver_pages(driver=None, owned=None):
    h = load_profile()['hooks']
    pages = {p: bytearray(8192) for p in (68, 75, 76, 78, 79, 81, *range(83, 96), *range(136, 216))}
    pages[82] = select_page()
    pages[69] = cw_work_renderer()
    pages[74] = bytearray(copper_frame_template(bytes(640))).ljust(8192, b'\0')
    for p in (*range(112, 118), 122):
        pages[p] = bytearray([0xE3]) * 8192             # exposes any byte the driver fails to set
    table = actor_row_lookup()
    pages.update({p: bytearray(table[(p - 96) * 8192:(p - 95) * 8192]) for p in range(96, 112)})
    flags, finish, reach = actor_fill_lookup()
    pages.update({p: bytearray(reach[(p - 128) * 8192:(p - 127) * 8192]) for p in range(128, 136)})
    stub = bytes.fromhex(h['drvworker'])
    for p, code in ((75, h['pack']), (76, h['fill']), (78, h['job']), (79, h['owned'] if owned is None else owned)):
        code = bytes.fromhex(code)
        pages[p][:len(code)] = code
        pages[p][0x1D00:0x1D00 + len(stub)] = stub
        pages[p][0x1FF0:0x1FF2] = b'\x00\x1D'
    pages[76][0x600:0x700], pages[76][0x800:0xC00] = flags, finish
    code = bytes.fromhex(h['driver'] if driver is None else driver)
    pages[81][:len(code)] = code
    tail = bytes.fromhex(h['drvpage'])
    pages[81][0x1D00:0x1D00 + len(tail)] = tail
    stub = bytes.fromhex(h['drv68'])
    pages[68][0x1D80:0x1D80 + len(stub)] = stub
    return pages


def run_loading_driver(memory, registers, speed=0, driver=None, owned=None, limit=400_000_000):
    """Gate + driver as assembled, from 8EF9 to 8EFC, against the original's single instruction."""
    from . import simpool, z80n
    from .dizzy6 import _rw_simulator
    from skoolkit.simulator import Simulator, SP
    patch = PausePatch()
    original = simpool.machine(Simulator, list(memory), registers, 'inferno.driver.original', copy=True)
    original.opcodes[original.memory[0x8EF9]]()
    mem = DriverMemory(patch.apply_memory(memory), patch.rom, driver_pages(driver, owned))
    mem.speed = speed
    regs = list(registers)
    sim = simpool.machine(_rw_simulator(), mem, regs, 'inferno.driver.patched')
    sim.set_tracer(mem)
    z80n.install(sim, mem.nextreg)
    r, steps = sim.registers, 0
    while r[24] != 0x8EFC:
        if steps > limit:
            raise AssertionError('driver failed to return')
        if r[24] == SD_AUTO and mem.slots[7] == SAVE_PAGE:
            # The autosave (page 123): SD card I/O, outside this model; it keeps every register and
            # touches only page 123 and its private stack. JNext runs it (games/inferno.md).
            sp = r[SP]
            r[24], r[SP] = mem[sp] | mem[(sp + 1) & 65535] << 8, (sp + 2) & 65535
            mem.autosaves = getattr(mem, 'autosaves', 0) + 1
            continue
        sim.opcodes[mem[r[24]]]()
        if r[26] or r[27] != 1 or r[14] != registers[14]:
            raise AssertionError('driver changed IFF/IM/I')
        steps += 1
    compared = tuple(i for i in range(30) if i not in (25, 29))
    bad = [(i, original.registers[i], r[i]) for i in compared if r[i] != original.registers[i]]
    if bad:
        raise AssertionError('driver changed original registers: %s' % bad)
    expected = list(original.memory)
    expected[0x8EF9:0x8EFC] = patch.sites[0x8EF9][1]
    if mem.ram != expected or mem.slots != [255, 255, 10, 11, 4, 5, 0, 1] or mem.speed != speed:
        raise AssertionError('driver failed RAM/mapping/caller-speed contract')
    state = mem.pages[81]
    word = lambda a: int.from_bytes(state[a:a + 2], 'little')
    return {'pages': mem.pages, 'stored': word(0x181A), 'duplicates': word(0x181C), 'rejected': word(0x181E),
            'fail': state[0x1820], 'instructions': steps, 'equivalent_T': (r[25] + mem.reads) / 8}






SEL_READY, SEL_ROLE, SEL_N, SEL_MASKS = 0x1000, 0x1001, 0x1004, 0x1060
SEL_HEAD, SEL_TAIL, SEL_PREV, SEL_NEXT = 0x1040, 0x1041, 0x1280, 0x1300
SLOTS = 128
SEL_NEW, SEL_EVICT, SEL_QN = 0x103C, 0x103D, 0x1046
SEL_SLOT_ID, SEL_FLAG, SEL_ID_SLOT, SEL_LIST = 0x1100, 0x1200, 0x1400, 0x1800
PAT_MAX = 704


def select_page(code=None):
    """Page 82: selection code at 0 (slot 2, 4000); state reset as the driver does it."""
    page = bytearray(8192)
    code = bytes.fromhex(load_profile()['hooks']['cwsel']) if code is None else code
    page[:len(code)] = code
    page[SEL_ROLE], page[SEL_HEAD], page[SEL_TAIL] = 0x24, 0, SLOTS - 1
    page[SEL_PREV:SEL_PREV + SLOTS] = bytes(i - 1 if i else SLOTS for i in range(SLOTS))
    page[SEL_NEXT:SEL_NEXT + SLOTS] = bytes(i + 1 for i in range(SLOTS))
    page[SEL_SLOT_ID:SEL_SLOT_ID + 2 * SLOTS] = b'\xFF' * (2 * SLOTS)
    page[SEL_ID_SLOT:SEL_ID_SLOT + PAT_MAX] = b'\xFF' * PAT_MAX
    return page






def index_tables(pages, phase=0):
    """Decode the index as the runtime reads it; phase 1 headers are in page 84 at 1000."""
    p, out = pages[83], {}
    for image in range(256):
        hdr = pages[84] if phase else p
        at0 = 0x1000 + image * 6 if phase else image * 6
        h = hdr[at0:at0 + 6]
        if h[0] == 1:
            at = h[2] | h[3] << 8
            out[image] = (h[4], h[5], [(p[at + 5 * i], p[at + 5 * i + 1], p[at + 5 * i + 2],
                                        p[at + 5 * i + 3] | p[at + 5 * i + 4] << 8) for i in range(h[1])])
    return out




class SelectState:
    """Python model of the page-82 store; select_expected() is its only mutator."""
    def __init__(self, page=None):
        p = page if page is not None else select_page()
        self.role = p[SEL_ROLE]
        self.tick = p[0x1054]
        self.lru, s = [], p[SEL_HEAD]
        while s != SLOTS:
            self.lru.append(s)
            if len(self.lru) > SLOTS or p[SEL_NEXT + s] != SLOTS and p[SEL_PREV + p[SEL_NEXT + s]] != s:
                raise AssertionError('recency list broken')
            s = p[SEL_NEXT + s]
        if len(self.lru) != SLOTS or self.lru[-1] != p[SEL_TAIL]:
            raise AssertionError('recency list incomplete')
        self.masks = [int.from_bytes(p[SEL_MASKS + 16 * i:SEL_MASKS + 16 * i + 16], 'little') for i in range(3)]
        self.ids = [p[SEL_SLOT_ID + 2 * s] | p[SEL_SLOT_ID + 2 * s + 1] << 8 for s in range(SLOTS)]
        self.flags = list(p[SEL_FLAG:SEL_FLAG + SLOTS])
        if p[0x104C] != sum(1 for f in self.flags if f):
            raise AssertionError('dirty count %d, flags %d' % (p[0x104C], sum(1 for f in self.flags if f)))
        self.id_slot = {i: p[SEL_ID_SLOT + i] for i in range(PAT_MAX) if p[SEL_ID_SLOT + i] != 255}

    def tuple(self):
        return (self.role, self.tick, tuple(self.lru), tuple(self.masks), tuple(self.ids), tuple(self.flags),
                tuple(sorted(self.id_slot.items())))


def select_expected(state, index, log, index1=None):
    """Oracle: (ready, [(slot, col, row)]) for one selection attempt; mutates state exactly as the assembly."""
    b = (state.role >> 4) & 3
    state.masks[b] = 0
    out = []
    for rec in log:
        use = index1[rec['image']] if index1 and state.tick & 4 and rec['image'] in index1 else index.get(rec['image'])
        if use is None:
            return 0, out
        left, top, chunks = use
        for cx, cy, mask, pid in chunks:
            col, row = (left + cx + rec['x']) & 255, (top + cy + rec['y']) & 255
            if not any(mask & 1 << c and ((col + (c & 1)) & 255) < 32 and ((row + (c >> 1)) & 255) < 18 for c in range(4)):
                continue
            slot = state.id_slot.get(pid)
            if slot is None:
                used = state.masks[0] | state.masks[1] | state.masks[2]
                best = next((s for s in state.lru if not used >> s & 1), None)
                if best is None:
                    return 0, out
                if state.ids[best] != 0xFFFF:
                    state.id_slot.pop(state.ids[best], None)
                state.ids[best], state.flags[best] = pid, 1
                state.id_slot[pid] = slot = best
            state.masks[b] |= 1 << slot
            state.lru.remove(slot)
            state.lru.append(slot)
            if len(out) >= 128:
                return 0, out
            out.append((slot, col, row))
    c, p = state.role & 3, (state.role >> 2) & 3
    state.role = c << 4 | b << 2 | p
    state.tick = (state.tick + 1) & 255
    for slot, _, _ in out:                               # everything the frame uses is uploaded before the commit
        state.flags[slot] = 0
    return 1, out








def driver_stream(ram, image):
    """The exact serialized stream the store keeps for a C100 index; ValueError if malformed."""
    actor = actor_descriptor(ram, image)
    ptr, pos, stream = actor['pointer'], actor['pointer'] + 1, bytearray((ram[actor['pointer']],))
    while ram[pos]:
        width, dx, dy = ram[pos:pos + 3]
        stream += bytes((width, dx, dy))
        pos += 3
        for j in range(width):
            stream.append(ram[pos])
            stream += raw_tile(ram, ram[pos] + 256 * (ram[ptr] & 3))
            pos += 1
    stream.append(0)
    return bytes(stream)


def dispatch_expected(store, live, page68):
    """Oracle for the window dispatch: (ready, reasons), from the store and the live original RAM."""
    if page68[0x3F5]:
        return 0, ['log overflow']
    for record in capture_log(page68):
        image = record['image']
        e = bytes(store[79][0x800 + 16 * image:0x810 + 16 * image])
        if e[0] != 1:
            return 0, ['no entry']
        if e[11:14] != bytes(3):
            return 0, ['phase/generation']
        try:
            stream = driver_stream(live, image)
        except ValueError:
            return 0, ['malformed live record']
        if owned_payload(store, e[1], int.from_bytes(e[2:4], 'little'), int.from_bytes(e[4:6], 'little')) != stream:
            return 0, ['changed content']
    return 1, []


def driver_store(result):
    """Owned-store pages of a driver run: metadata page and the used pages only."""
    pages = result['pages']
    return {p: bytes(pages[p]) for p in (79, 82, 83, 84, *range(85, 96), *range(136, 216)) if p in (79, 82, 83, 84) or 85 <= p < 96 or any(pages[p])}






def sprite_port(pages, state, port, value):
    """4-bit pattern RAM model: 303B selects (slot * 2 + bit 7) * 128, 5B writes and advances. True if handled."""
    if port == 0x303B:
        state[0] = ((value & 0x3F) * 2 + (value >> 7)) * 128
        state[1:] = [(value & 0x7F) * 5]
        return True
    if port & 0xFF == 0x5B:
        pages['sprite'][state[0]] = value
        state[0] += 1
        return True
    if port & 0xFF == 0x57:                              # attributes: slot from 303B, 5 bytes or 4 without the extended bit
        state[1] = state[1] if len(state) > 1 else 0
        slot, i = state[1] // 5, state[1] % 5
        pages['attr'][slot * 5 + i] = value
        if i == 3 and not value & 0x40:
            pages['attr'][slot * 5 + 4] = 0
            state[1] = (slot + 1) * 5
        else:
            state[1] += 1
        return True
    return False


def program_attrs(program, n):
    """The five attribute values of the first n Copper entries (program + 2, 12 bytes each)."""
    return b''.join(bytes(program[2 + 12 * i + 3 + 2 * f] for f in range(5)) for i in range(n))


def attributes_expected(out, previous=0):
    """Five attribute bytes per list entry, signed tile positions, 4-bit pattern = slot."""
    a = bytearray()
    for slot, col, row in out:
        x = ((col - 256 if col > 127 else col) * 8 + 32) & 0x1FF
        a += bytes((x & 255, (row * 8 + 80) & 255, x >> 8, 0xC0 | slot >> 1, 0x80 | (slot & 1) << 6))
    return bytes(a)


def patterns_uploaded(page, sprite, pattern_pages, out):
    """(ok, count): every slot of the list holds its owner's 128 bytes."""
    ids = [page[SEL_SLOT_ID + 2 * s] | page[SEL_SLOT_ID + 2 * s + 1] << 8 for s in range(SLOTS)]
    for slot in {e[0] for e in out}:
        pid = ids[slot]
        at = pid % 64 * 128
        if bytes(sprite[slot * 128:slot * 128 + 128]) != bytes(pattern_pages[85 + pid // 64][at:at + 128]):
            return False, slot
    return True, 0


SPRITE_NEXTREGS = (0x15, 0x19, 0x1C, 0x40, 0x41, 0x43, 0x4B, 0x6B, 0x6E)








def select_list(page):
    n = page[SEL_N]
    return [tuple(page[SEL_LIST + 3 * i:SEL_LIST + 3 * i + 3]) for i in range(n)]






def driver_boundary_state(path):
    """Original RAM and registers at the first 8EF9 of a recording."""
    import skoolkit.rzxplay as rp
    from skoolkit.snapshot import Snapshot
    from types import SimpleNamespace
    from .rzx import parse_rzx, InputRecording
    blocks = parse_rzx(str(path))
    while blocks and isinstance(blocks[-1].obj, Snapshot):
        blocks.pop()
    ctx = rp.RZXContext(None)
    ctx.total_frames = 2000
    class Sink:
        def write(self, text):
            pass
    ctx.tracefile, hold = Sink(), []
    def event(tf, context, fc, pc):
        if pc == 0x8EF9 and not hold:
            hold.append((list(context.simulator.memory), list(context.simulator.registers), context.frame_count))
            context.stop = True
    old, rp.trace_exec = rp.trace_exec, event
    try:
        opts = SimpleNamespace(cmio=False, python=False, quiet=True, stop=2000, force=False)
        while blocks and not ctx.stop:
            rp.process_block(blocks.pop(0).obj, opts, 0, ctx)
    finally:
        rp.trace_exec = old
    if not hold:
        raise AssertionError('8EF9 not reached in %s' % path)
    return hold[0]










class FramePatch(CapturePatch):
    """Capture + modal cancellation + hidden post-copy scenery preparation."""
    def __init__(self):
        super().__init__()
        h = load_profile()['hooks']
        for block, symbol in (('modal','modal_hide'),('framehook','frame_hook')):
            code, org = bytes.fromhex(h[block]), int(h['syms'][symbol],16)
            if org+len(code) >= 0x3D00 or any(v != 255 for v in self.rom[org:org+len(code)]):
                raise ValueError('frame hook overlaps live ROM')
            self.rom[org:org+len(code)] = code
        self.sites[0x9019] = bytes.fromhex('31D586'), b'\xC3'+int(h['syms']['modal_hide'],16).to_bytes(2,'little')
        self.sites[0x8F95] = bytes.fromhex('3A49AC'), b'\xC3'+int(h['syms']['frame_hook'],16).to_bytes(2,'little')
        self.stops.update({0x9019:0x901C, 0x8F95:0x8F98})
        self.site_bytes = {a+j for a,(old,new) in self.sites.items() for j in range(len(old))}
        self.renderer = bytearray(8192)
        for block,symbol in (('textmap','render_textmap'),('queue','queue_frame'),('prepare','prepare_frame'),('display','setup_display')):
            org = int(h['syms'][symbol],16)
            code = bytes.fromhex(h[block])
            self.renderer[org:org+len(code)] = code
        for phase in range(2):
            self.renderer[0x400+phase*256:0x500+phase*256] = bytes((a&127)*2 for a in range(256))


class FrameMemory(CaptureMemory):
    def __init__(self, ram, state, patch, previous=None, display=None):
        super().__init__(ram, state, patch)
        self.pages[69] = bytearray(previous[69]) if previous else bytearray(patch.renderer)
        self.pages[14] = bytearray(previous[14]) if previous else bytearray([0xE3]*8192)
        self.mmu1, self.mmu2 = 255, 10
        self.nr = dict(display or {0x6B:0x0B, 0x6E:0x80, 0x7F:0})
        self.selected, self.text_writes = 0, set()
        self.cost_components = Counter()

    def __getitem__(self, a):
        if isinstance(a,slice):
            return [self[i] for i in range(*a.indices(65536))]
        if self.speed == 3:
            self.fast_reads += 1
        if a < 8192 and self.mmu0 != 255:
            return self.pages[self.mmu0][a]
        if 8192 <= a < 16384 and self.mmu1 != 255:
            return self.pages[self.mmu1][a-8192]
        if 0x4000 <= a < 0x6000 and self.mmu2 == 14:
            return self.pages[14][a-0x4000]
        return self.rom[a] if a < 16384 else self.ram[a]

    def __setitem__(self, a, v):
        if a < 8192 and self.mmu0 != 255:
            self.pages[self.mmu0][a] = v
        elif 8192 <= a < 16384 and self.mmu1 != 255:
            self.pages[self.mmu1][a-8192] = v
        elif 0x4000 <= a < 0x6000 and self.mmu2 == 14:
            offset = a-0x4000
            front = 1 if self.nr[0x6E] == 0x86 else 0
            if self.nr[0x6B]&128 and (front*0x600 <= offset < front*0x600+0x600 or
                    0xC00+front*0x800 <= offset < 0x1400+front*0x800):
                raise AssertionError('frame worker changed visible map/definitions')
            self.pages[14][offset] = v
            self.text_writes.add(offset)
        elif a >= 16384:
            raise AssertionError('frame wrote original game RAM')
        else:
            raise AssertionError('frame wrote unmapped ROM')

    def nextreg(self, reg, value):
        if reg == 0x50 and value in (68,69,255):
            self.mmu0 = value
        elif reg == 0x51 and value in (68,255):
            self.mmu1 = value
        elif reg == 0x52 and value in (14,10):
            self.mmu2 = value
        elif reg == 0x07 and value in (0,3):
            if value == 0 and (self.mmu1 != 255 or self.mmu2 != 10):
                raise AssertionError('frame restored speed before original mapping')
            self.speed = value
        else:
            raise AssertionError('hidden frame preparation changed display/unowned register')

    def write_port(self, regs, port, value, *args):
        if port != 0x243B:
            raise AssertionError('frame wrote unowned port')
        self.selected = value

    def read_port(self, regs, port):
        if port != 0x253B or self.selected not in self.nr:
            raise AssertionError('frame read unowned register')
        return self.nr[self.selected]


def run_frame(patch, ram, registers, state, previous=None, display=None):
    memories = []
    def factory(m,s,p):
        mem = FrameMemory(m,s,p,previous,display)
        memories.append(mem)
        return mem
    result,cost,steps = run_capture(patch,ram,registers,state,0x8F95,factory,limit=200000)
    mem = memories[0]
    ready = mem.pages[69][0x1EAC]
    if mem.mmu1 != 255 or mem.mmu2 != 10 or mem.pages[69][0x1EA1]:
        raise AssertionError('frame mapping or premature sprite/display readiness')
    if ready:
        half, flash = mem.pages[69][0x1E80:0x1E82]
        expected_ram = list(ram)
        expected_ram[0x9B00:0x9F80] = state[0x400:0x880]
        data = mem.pages[14]
        for cell,tile in enumerate(map_tiles(expected_ram)):
            at = half*0x600+(cell//32)*80+(cell%32)*2
            slot = data[at]+((data[at+1]&1)<<8)
            attr = data[at+1]>>1
            raw = bytes(data[0xC00+slot*8:0xC08+slot*8])+bytes((attr,))
            if tile_pixels(raw) != expected_tile(expected_ram,tile,flash):
                raise AssertionError('post-copy frame pixels differ from clean scenery')
    elif mem.text_writes:
        raise AssertionError('unready frame wrote display memory')
    return {'ready':ready,'equivalent_T':cost,'added_ms':cost/3500,'instructions':steps,
            'cost_components_T':dict(mem.cost_components),
            'pages':{p:bytes(v) for p,v in mem.pages.items()}}








def capture_log(state):
    """Decode the kernel's retained run lists independently of their original memory pointers."""
    if state[0x3F5]:
        raise ValueError('capture log overflow')
    count = state[0x3F4]
    end = int.from_bytes(state[0x3F2:0x3F4], 'little')
    at, records = 0x900, []
    for i in range(count):
        ix = state[at] | state[at + 1] << 8
        x, y, image, page = state[at + 2:at + 6]
        at += 6
        tiles = []
        while True:
            width = state[at]
            at += 1
            if not width:
                break
            dx, dy = state[at:at + 2]
            dx, dy = dx - 256 if dx > 127 else dx, dy - 256 if dy > 127 else dy
            at += 2
            tiles.extend((dx + j, dy, state[at + j] + 256 * (page & 3)) for j in range(width))
            at += width
        records.append({'ix': ix, 'x': x, 'y': y, 'image': image, 'tiles': tuple(tiles)})
    if at != end:
        raise ValueError('capture length/count disagreement')
    return records


class BootstrapPatch:
    """Diagnostic loader-only build, starting at the original tape's first USR 24200.

    Tail 5D30 is untouched through the 2,000-frame initial startup scan; later lifetime
    is NOT yet proved. This class is deliberately unavailable through auto detection.
    """
    name = 'Inferno diagnostic bank loader (no sprites; not a release)'
    uses_printer_buffer = True
    keep_printer_buffer = True
    tail_addr, max_tail = 0x5D30, 0x100
    stub_extra, hook_page_data, setup_call = b'', b'', None
    sites = ()

    def __init__(self, blocks):
        self.pages = packed_tape(blocks)
        rom = loader_rom()
        self.regblock = int(load_profile()['hooks']['syms']['rom_end'], 16)
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (0x2000, 0x4000)
        self.altrom_low = (26, bytes(rom[:8192]))
        self.page = bytes(rom[8192:])
        self.extra_banks = {12: self.page + bytes(8192), 13: self.altrom_low[1] + bytes(8192)}
        saves = bytearray(16384)                              # empty named saves (SAVE/LOAD), page 123 0000-1BFF;
        sd = bytes.fromhex(load_profile()['hooks']['sdsave'])  # their SD-card code at 1C00 (runs at FC00, slot 7)
        if len(sd) > 0x400:
            raise ValueError('SD save code does not fit page 123 1C00-1FFF')
        saves[(SAVE_PAGE & 1) * 8192 + 0x1C00:(SAVE_PAGE & 1) * 8192 + 0x1C00 + len(sd)] = sd
        self.extra_banks[SAVE_PAGE // 2] = bytes(saves)
        for p, data in self.pages.items():
            bank = p // 2
            image = bytearray(self.extra_banks.get(bank, bytes(16384)))
            off = (p & 1) * 8192
            image[off:off + 8192] = data
            self.extra_banks[bank] = bytes(image)

    def apply(self, snap):
        if snap.is128 or snap.pc != 24200:
            raise ValueError('bootstrap requires the original tape at first USR 24200')
        # Check the compressed main entry, before decompression or any game patch.
        sig = bytes.fromhex('CDFECECD56D3C310D3')
        ram = snap.banks[5] + snap.banks[2] + snap.banks[0]
        if bytes(ram[24200 - 16384:24200 - 16384 + len(sig)]) != sig:
            raise ValueError('unexpected compressed main entry')






























# --- Copier window (claude/inferno-copier-window) ------------------------------------------
# Original pacing: the copier 9790 OUTs the A700 beeper buffer once per cell and calls the 9907
# limiter after row 6; the next interrupt resumes it. Milestone 1 replaced 9790..97FB by the
# translated head in page 80 (no OUT, exact RAM/registers/R, logged OUT changes). Milestone 2
# OUTs each change at its original T and enters 9907 at the original time, polled on CTC
# channel 3, with frame IRQs inside the window taken by cw_irq (page 80 byte 0 = IM2 JR offset).
CW_PAGE = 80
CW_ROWS = 13
CW_CELLS = 32 * CW_ROWS
CW_HEAD_T0, CW_HEAD_PER_G = 79477, 101
CW_CLK, CW_X, CW_NIRQ = 0x1810, 0x1811, 0x181D   # page-80 variables (asm EQUs)
CW_KT = 0x1847             # signed T: measured speed-switch pair excess over the model (cw_cal)
CW_CTC_PORT, CW_TICK = 0x1B3B, 32                # CTC channel 3, prescaler 256
CW_ISR = (94, 10)          # original no-op ISR (998E = 0): T and M1 incl. the IM2 acknowledge
CW_INT_PULSE = 32          # /INT length, 3.5MHz T
CW_TOL = 56                # OUT/9907 tolerance: one 32 T tick, +-16 rounding, poll latency


def cw_out_t(k, g):
    """Original uncontended T of the OUT for head cell k (from 9790 entry); g = tiles >=16 before it."""
    r = k // 32
    return 121 + (r + 1) * 54 + r * 66 + k * 187 + (19 if k > 255 else 0) + 69 + CW_HEAD_PER_G * g


class CopierWindowPatch(CapturePatch):
    """Capture patch whose 8F92 tail enters the copier window instead of JP 9790.

    window_only: the milestone-2 vehicle installs only the 8F92 site (cap_done, then the window);
    no capture hooks run before it, so the earlier-hook time X is 0 at run time.
    work (milestone 3b): the 8F95 work (prepare_frame + render_textmap) runs as a page-69 coroutine
    in the window's waits (cw_work) and is finished at 8F95 (JP wk_hook; R restored there)."""
    def __init__(self, head=None, window_only=False, rom_code=None, work=False, work_code=None):
        super().__init__()
        h = load_profile()['hooks']
        rom_code = bytes.fromhex(h['cwrom']) if rom_code is None else bytes(rom_code)
        org = self.syms['cw_go']
        if org + len(rom_code) >= 0x3D00 or any(v != 255 for v in self.rom[org:org + len(rom_code)]):
            raise ValueError('copier-window trampoline overlaps live ROM')
        self.rom[org:org + len(rom_code)] = rom_code
        tail = self.syms['cap_done_tail']
        if bytes(self.rom[tail:tail + 12]) != bytes.fromhex('ED9150FFED910700FBC39097'):
            raise ValueError('unexpected cap_done tail')
        self.rom[tail:tail + 3] = b'\xC3' + org.to_bytes(2, 'little')
        self.head = bytes.fromhex(h['cwhead']) if head is None else bytes(head)
        if self.head[0] != self.syms['cw_irq'] - 1:
            raise ValueError('page-80 byte 0 is not the IM2 JR offset to cw_irq')
        if window_only:
            self.sites = {a: v for a, v in self.sites.items() if a == 0x8F92}
            self.site_bytes = {a + j for a, (old, new) in self.sites.items() for j in range(len(old))}
            self.stops = {}
        self.stops = dict(self.stops)
        self.stops[0x8F92] = 0x9907
        self.work = bool(work)
        if self.work:
            if window_only:
                raise ValueError('the 8F95 work needs the capture hooks')
            self.sites[0x8F95] = bytes.fromhex('3A49AC'), b'\xC3' + self.syms['wk_hook'].to_bytes(2, 'little')
            self.stops[0x8F95] = 0x8F98
            self.site_bytes = {a + j for a, (old, new) in self.sites.items() for j in range(len(old))}
            self.renderer = cw_work_renderer(work_code)


def cw_work_renderer(work_code=None):
    """Page 69 of a work build: FramePatch's renderer image (textmap, queue, prepare, display and the
    palette tables) plus the coroutine (cwwork at wk_enter)."""
    h = load_profile()['hooks']
    page = bytearray(8192)
    for block, symbol in (('textmap', 'render_textmap'), ('queue', 'queue_frame'), ('prepare', 'prepare_frame'), ('display', 'setup_display')):
        org = int(h['syms'][symbol], 16)
        code = bytes.fromhex(h[block])
        page[org:org + len(code)] = code
    for phase in range(2):
        page[0x400 + phase * 256:0x500 + phase * 256] = bytes((a & 127) * 2 for a in range(256))
    code = bytes.fromhex(h['cwwork']) if work_code is None else bytes(work_code)
    org = int(h['syms']['wk_enter'], 16)
    if any(page[org:org + len(code)]):
        raise ValueError('work code overlaps the renderer page')
    page[org:org + len(code)] = code
    code = bytes.fromhex(h['cwdx'])
    org = int(h['syms']['wk_dispatch'], 16)
    if any(page[org:org + len(code)]):
        raise ValueError('dispatch code overlaps the renderer page')
    page[org:org + len(code)] = code
    stub = bytes.fromhex(h['drvworker'])
    page[0x1D00:0x1D00 + len(stub)] = stub             # the 8EF9 driver calls setup_display through it
    page[0x1FF0:0x1FF2] = b'\x00\x1D'
    return page


CW_WKEN, CW_WKN = 0x1848, 0x1853        # page 80: work build flag (2), slices run
WK_STATE = 0x1EC0                       # page 69: 0 idle, 1 suspended, 2 done
DX_READY, DX_N = 0x1EE0, 0x1EEF         # page 69: dispatch result (item 2), records matched
WK_SP = 0x1EC5                          # page 69: the suspended work's SP
# page-69 bytes that are the 8F95 work's results (prepare_frame/render_textmap state; not its stack/SP saves)
WK_RESULT = [(0x0800, 0x0C00), (0x1000, 0x1800), (0x1E80, 0x1E86), (0x1E88, 0x1E89), (0x1E8B, 0x1E8D),
             (0x1EAC, 0x1EAD)]   # Q_READY (1EA1) is now the selection's output: checked against its oracle


class CopierWindowMemory(CaptureMemory):
    """Page 80 window state, a CTC channel 3 down counter on the model's wall clock, port FE log."""
    def __init__(self, ram, state, patch, clk=1, x=0, ctc=True, phase=0, count0=0, irqs=()):
        super().__init__(ram, state, patch, clk, ctc, phase, count0, irqs)
        self.pages[CW_PAGE][CW_X:CW_X + 2] = (x & 0xFFFF).to_bytes(2, 'little')
        self.outs, self.game_outs, self.log_outs = [], [], True

    def write_port(self, regs, port, value, *args):
        if port & 0xFF == 0xFE:
            (self.outs if self.log_outs else self.game_outs).append((self.wall, value))
        else:
            super().write_port(regs, port, value)


class CopierWorkMemory(CopierWindowMemory):
    """+ the 8F95 work (milestone 3b): page 69 (code, state, stacks), page 14 (textmap output),
    slot 1 = page 68 and slot 2 = page 14 as the work maps them, and the display registers that
    prepare_frame reads (static here: no display layer). The work may not write game RAM."""
    def __init__(self, ram, state, patch, *args, pages=None, display=None):
        super().__init__(ram, state, patch, *args)
        self.pages[CW_PAGE][CW_WKEN] = 2
        self.pages[69] = bytearray(pages[69]) if pages else bytearray(patch.renderer)
        self.pages[14] = bytearray(pages[14]) if pages else bytearray([0xE3] * 8192)
        self.pages.setdefault(79, bytearray(8192))
        self.pages.setdefault(82, select_page())
        self.pages.setdefault('sprite', bytearray(16384))
        self.pages.setdefault(74, bytearray(copper_frame_template(bytes(640))).ljust(8192, b'\0'))
        self.spr = [0, 0]
        self.mmu1, self.mmu2 = 255, 10
        self.nr = dict(display or {0x6B: 0x0B, 0x6E: 0x80, 0x7F: 0})

    def __getitem__(self, a):
        if isinstance(a, slice):
            return [self[i] for i in range(*a.indices(65536))]
        if self.speed == 3:
            self.fast_reads += 1
        if a < 8192 and self.mmu0 != 255:
            return self.pages[self.mmu0][a]
        if 8192 <= a < 16384 and self.mmu1 != 255:
            return self.pages[self.mmu1][a - 8192]
        if 0x4000 <= a < 0x6000 and self.mmu2 in (14, 82):
            return self.pages[self.mmu2][a - 0x4000]
        return self.rom[a] if a < 16384 else self.ram[a]

    def __setitem__(self, a, v):
        if 8192 <= a < 16384 and self.mmu1 != 255:
            if self.mmu1 in (79, 83, 84) or 85 <= self.mmu1 < 96 or self.mmu1 >= 136:
                raise AssertionError('dispatch wrote the owned store')
            self.pages[self.mmu1][a - 8192] = v
        elif 0x4000 <= a < 0x6000 and self.mmu2 == 14:
            self.pages[14][a - 0x4000] = v
        elif 0x4000 <= a < 0x6000 and self.mmu2 == 82:
            if a < 0x5000:
                raise AssertionError('selection wrote its code')
            self.pages[82][a - 0x4000] = v
        elif self.mmu0 == 69 and a >= 0x4000:
            raise AssertionError('8F95 work wrote game RAM %04X' % a)
        else:
            super().__setitem__(a, v)

    def nextreg(self, reg, value):
        if reg in SPRITE_NEXTREGS:
            self.nr_sprite = getattr(self, 'nr_sprite', {})
            self.nr_sprite[reg] = value
        elif reg == 0x50 and value == 69:
            self.mmu0 = value
            self.maps.append(value)
        elif reg == 0x51 and (value in (68, 74, 79, 83, 84, 255) or 85 <= value < 96 or 136 <= value < 216):
            self.mmu1 = value
        elif reg == 0x52 and value in (14, 10, 82):
            self.mmu2 = value
        else:
            if reg == 0x07 and value == 0 and (self.mmu1 != 255 or self.mmu2 != 10):
                raise AssertionError('speed restored before the original mapping')
            super().nextreg(reg, value)

    def write_port(self, regs, port, value, *args):
        if sprite_port(self.pages, self.spr, port, value):
            return
        if port == 0x243B and value in self.nr:
            self.nr_sel = value
        else:
            super().write_port(regs, port, value)

    def read_port(self, regs, port):
        if port == 0x253B and self.nr_sel in self.nr:
            return self.nr[self.nr_sel]
        return super().read_port(regs, port)


def _cost(r, before, speed, reads, mem):
    """Equivalent 3.5MHz T of one step; 28MHz reads carry one wait; transitions charged at 3.5MHz
    (mem.fast_switch: at 28MHz instead - the other bound, for the self-calibration check)."""
    fast = speed == 3 and mem.speed == 3 or (speed != mem.speed and getattr(mem, 'fast_switch', False))
    return (r[25] - before + (mem.fast_reads - reads if speed == 3 else 0)) / (8 if fast else 1)


def run_cw_window(patch, memory, registers, x=0, clk=1, ctc=True, phase=0, count0=0, irqs=(), limit=600000,
                  fast_switch=False, kt=0, frame=False, frame_irq=None, store=None):
    """8F92 -> 9907 differentially, on one wall clock (3.5MHz T from the 8F92 state).

    Original: CALL 9790 path with frame IRQs (if any) at the given wall times. Patched: cap_done +
    window, entered x late (the time earlier hooks would have added; written to CW_X), CTC model with
    the given phase. Checked: every register incl. R; all RAM except, with IRQs, the 4 bytes below the
    final SP, which 9907's PUSH DE / PUSH HL overwrite (run in both, then all RAM must match); the
    OUT (254) stream = the original's value changes in order, each at its original T within CW_TOL,
    or late (head not yet there); 9907 at its original time within CW_TOL. Without IRQs also the
    milestone-1 log against cw_out_t and the head T model.
    Work patch (milestone 3b): the 8F95 work runs in slices inside the window's waits (DI, page 69;
    reported: slices, work T, spans). frame: then 8F95 -> 8F98 (run_cw_frame) from the original's
    8F95 state; its page 14/69/68 results must equal run_frame's (the 8F95 work run at 8F95)."""
    from skoolkit.simulator import Simulator, SP
    from .dizzy6 import _rw_simulator
    from . import z80n, simpool
    source = list(memory)
    site = registers[24]
    if site not in (0x8F92, 0x8F7C):
        raise AssertionError('state is not at 8F92 or 8F7C')
    if site == 0x8F7C and (x or 0x8F7C not in patch.sites):
        raise AssertionError('an 8F7C state needs the capture hooks (they measure X)')
    if source[0x998E]:
        raise AssertionError('998E set at %04X' % site)
    start = registers[25]
    foot = set()
    game_pc = lambda pc: pc >= 0x4000 and not (0x998B <= pc < 0x99BC or pc >= 0xFFF4)   # not the ISR
    work = getattr(patch, 'work', False)
    mem = (CopierWorkMemory if work else CopierWindowMemory)(patch.apply_memory(source), bytearray(8192), patch,
                                                             clk, x, ctc, phase, count0, irqs)
    if work and store:
        mem.pages.update({p: bytearray(v) for p, v in store.items()})
    mem.log_outs = site == 0x8F92
    mem.fast_switch = fast_switch
    mem.pages[CW_PAGE][CW_KT] = kt & 0xFF
    sim = simpool.machine(_rw_simulator(), mem, registers, 'inferno.cw.patched')
    sim.set_tracer(mem)
    r = sim.registers
    z80n.install(sim, mem.nextreg)
    syms = patch.syms
    waits = [(syms['cw_wait'], syms['cw_wait_end'])]
    elapsed, steps, wait_t = float(x), 0, 0.0
    pending, p_taken, p_lost, prev = sorted(irqs), [], [], registers[24]
    di_spans, di_start, entered_9790, reached_8f92, x_window, p8f92 = [], None, False, site == 0x8F92, None, None
    # Where each IRQ meets the game: a game-code IRQ before 8F92, or one a hook lost and compensated
    # (cap_lost), acts at a game instruction - the hooks shift the game by X, so the original takes it
    # at that same instruction (as an RZX does), not at the same wall time; level code reads R. IRQs
    # in the window (and pulses nothing compensated) keep their wall time.
    anchors, gcount, unanchored = {}, 0, []
    lost_at = syms_lost = patch.syms.get('cap_lost')
    work_t, work_spans, w_start, state68 = 0.0, [], None, None
    while r[24] != 0x9907:
        if steps >= limit:
            raise AssertionError('copier window did not reach 9907')
        pc = r[24]
        if pc in patch.site_bytes and pc not in patch.sites:
            raise AssertionError('jumped into a patched instruction interior')
        if r[26]:
            if di_start is not None:
                di_spans.append((di_start - x, elapsed - di_start))
                di_start = None
            if not ((mem.mmu0 == 255 and mem.speed == 0) or (mem.mmu0 == CW_PAGE and mem.speed == 3)
                    or (mem.mmu0 == 255 and mem[prev] == 0xFB)) or getattr(mem, 'mmu1', 255) != 255 \
                    or getattr(mem, 'mmu2', 10) != 10:   # EI: no IRQ before the next instruction
                raise AssertionError('interrupt-enabled scratch mapping or fast game code')
        elif di_start is None:
            di_start = elapsed
        while pending and elapsed >= pending[0] + CW_INT_PULSE:
            p_lost.append(pending.pop(0))
            unanchored.append(p_lost[-1])
        if pending and elapsed >= pending[0] and r[26]:
            if mem[0x998E]:
                raise AssertionError('998E set at an IRQ inside the window')
            before, speed, reads, sp, game_isr = r[25], mem.speed, mem.fast_reads, r[12], mem.mmu0 == 255
            mem.wall = elapsed
            if sim.accept_interrupt(r, mem, prev):
                p_taken.append(pending.pop(0))
                if game_isr and not reached_8f92:
                    foot.update((sp - j) & 0xFFFF for j in range(1, 5))
                    anchors[p_taken[-1]] = gcount
                elapsed += _cost(r, before, speed, reads, mem)
                prev = r[24]
                continue
        if pc == 0x9790:
            entered_9790 = True
        if pc == lost_at and mem.mmu0 != CW_PAGE and not reached_8f92:
            # compensated as an ISR before the next game instruction; the pulse may still be active
            # (cap_lost waits for /INT to drop), so it can still be in `pending`
            seen = [w for w in unanchored + pending if w <= elapsed and w not in anchors]
            if seen:
                anchors[min(seen)] = gcount
                if min(seen) in unanchored:
                    unanchored.remove(min(seen))
        if game_pc(pc) and not reached_8f92:
            gcount += 1
        if pc == 0x8F92 and not reached_8f92:
            reached_8f92, p8f92, mem.log_outs = True, elapsed, True
            x_window = int.from_bytes(mem.pages[CW_PAGE][CW_X:CW_X + 2], 'little')
        if work and pc == syms['cw_go'] and state68 is None:
            state68 = bytes(mem.pages[STATE_PAGE])      # the capture as the 8F95 work will find it
        mem.wall = elapsed
        before, speed, reads, page = r[25], mem.speed, mem.fast_reads, mem.mmu0
        prev = pc
        sim.opcodes[mem[pc]]()
        cost = _cost(r, before, speed, reads, mem)
        elapsed += cost
        if page == CW_PAGE and any(a <= pc < b for a, b in waits):
            wait_t += cost
        if page == 69:
            work_t += cost
            if w_start is None:
                w_start = elapsed - cost
        elif w_start is not None:
            work_spans.append((w_start - x, elapsed - cost - w_start))
            w_start = None
        steps += 1
    if di_start is not None:
        di_spans.append((di_start - x, elapsed - di_start))
    original = simpool.machine(Simulator, source, registers, 'inferno.cw.original', copy=True)
    o, om = original.registers, original.memory
    pending = sorted(w for w in irqs if w not in anchors)
    at_game = sorted(anchors.values())
    o_taken, outs, t0, prev, ocount = [], [], None, registers[24], 0
    sp92, o8f92 = (registers[12] if site == 0x8F92 else None), None
    while o[24] != 0x9907:
        now = o[25] - start
        while pending and now >= pending[0] + CW_INT_PULSE:
            raise AssertionError('original held interrupts off at %d' % pending[0])
        due = (pending and now >= pending[0]) or (at_game and o8f92 is None and ocount >= at_game[0])
        if due and o[26]:
            sp = o[12]
            if original.accept_interrupt(o, om, prev):
                if at_game and o8f92 is None and ocount >= at_game[0]:
                    at_game.pop(0)
                else:
                    pending.pop(0)
                o_taken.append(now)
                if o8f92 is None:           # game-code IRQ before 8F92: PC and the ISR's AF below SP
                    foot.update((sp - j) & 0xFFFF for j in range(1, 5))
                prev = o[24]
                continue
        if o[24] == 0x8F92 and o8f92 is None:
            sp92, o8f92 = o[12], now
            if at_game:
                raise AssertionError('game-instruction IRQ anchor not reached before 8F92')
        if game_pc(o[24]) and o8f92 is None:
            ocount += 1
        if o[24] == 0x9790 and t0 is None:
            t0, map9790 = o[25], bytes(om[0x9B00:0x9F80])
        if o[24] == 0x97C5:
            outs.append((o[25] - start, o[0]))
        if om[0x998E]:
            raise AssertionError('998E set inside the original head')
        prev = o[24]
        original.opcodes[om[o[24]]]()
    head_t, o9907 = o[25] - t0, o[25] - start
    o_regs, o_ram = list(o), bytes(om[16384:])
    for _ in range(2):                      # 9907: PUSH DE / PUSH HL
        original.opcodes[om[o[24]]]()
    errors = []
    diffs = [i for i in CMP if r[i] != o_regs[i]]
    if diffs:
        errors.append('registers ' + str(diffs))
    if r[15] != o_regs[15]:
        errors.append('R %02X != %02X' % (r[15], o_regs[15]))
    expected = bytearray(o_ram)
    for a, (old, new) in patch.sites.items():
        expected[a - 16384:a - 16384 + len(new)] = new
    sp = o_regs[12]
    dead = {(sp - j) & 0xFFFF for j in range(1, 5)}   # window CALLs / IRQ pushes; 9907 overwrites them
    early = set()   # an IRQ before the copier's own SP: its pushes lie below the caller's SP, as in the original
    if irqs:
        early = {(sp92 - j) & 0xFFFF for j in range(1, 7)}
        # game-code IRQs between 8F7C and 8F92 come at other instructions in the two runs (the hooks
        # shift the game by X): their PC/AF pushes are garbage below the caller's SP in both
        early |= {a for a in foot if (sp92 - a) & 0xFFFF <= 0x400}
    bad = [i + 16384 for i, (u, v) in enumerate(zip(mem.ram[16384:], expected)) if u != v and i + 16384 not in dead | early]
    if bad:
        errors.append('RAM %s' % [hex(a) for a in bad[:6]])
    if dead:
        for _ in range(2):
            sim.opcodes[mem[r[24]]]()
        after = bytearray(original.memory[16384:])
        for a, (old, new) in patch.sites.items():
            after[a - 16384:a - 16384 + len(new)] = new
        left = [i + 16384 for i, (u, v) in enumerate(zip(mem.ram[16384:], after)) if u != v and i + 16384 not in early]
        if left:
            errors.append('bytes below SP not overwritten by 9907 PUSH DE / PUSH HL: %s' % [hex(a) for a in left[:4]])
    change_k = [i for i, (t, v) in enumerate(outs) if i == 0 or v != outs[i - 1][1]]
    changes = [outs[i] for i in change_k]
    fallback = entered_9790
    stream = outs if fallback else changes
    if [v for t, v in mem.outs] != [v for t, v in stream]:
        errors.append('OUT values differ (%d written, %d expected)' % (len(mem.outs), len(stream)))
        dts = []
    else:
        dts = [pt - ot for (pt, pv), (ot, ov) in zip(mem.outs, stream)]
    d9907 = elapsed - o9907
    # an IRQ handled inside the window delays an OUT due within one cell after it (handler + /INT wait)
    irq_near = {i for i, (t, v) in enumerate(stream) for w in o_taken if 0 <= t - w <= 400}
    # an OUT due within 64 T of an IRQ: the 32 T clock cannot order them, so it may move by one ISR
    irq_edge = {i for i, (t, v) in enumerate(stream) for w in o_taken if -64 <= t - w <= CW_ISR[0] + 64}
    irq_delayed = [i for i, d in enumerate(dts) if (i in irq_near and CW_TOL < d <= CW_TOL + 40)
                   or (i in irq_edge and CW_TOL < abs(d) <= CW_TOL + CW_ISR[0] + 8)]
    late = [i for i, d in enumerate(dts) if d > CW_TOL and i not in irq_delayed]
    if not fallback:
        if any(d < -CW_TOL for i, d in enumerate(dts) if i not in irq_delayed):
            errors.append('OUT early by %.0f T' % -min(dts))
        first_ok = min([i for i, d in enumerate(dts) if abs(d) <= CW_TOL], default=len(dts))
        if any(i > first_ok for i in late):
            errors.append('late OUT after an on-time OUT')
        if abs(d9907) > CW_TOL:
            errors.append('9907 off by %.0f T' % d9907)
        if not irqs:
            rows = list(mem.pages[CW_PAGE][0x1700:0x1700 + CW_ROWS])
            if len(outs) != CW_CELLS or CW_HEAD_T0 + CW_HEAD_PER_G * sum(rows) != head_t:
                errors.append('head T model')
            model, g = _cw_out_model(bytes(0x9B00) + map9790)
            if [t - (t0 - start) for t, v in outs] != model or g != sum(rows):
                errors.append('OUT T model')
    return {'values': [v for t, v in stream], 'change_k': change_k, 'irq_delayed': [round(dts[i]) for i in irq_delayed], 'errors': errors, 'fallback': fallback, 'dts': dts, 'late': len(late),
            'late_T': max([dts[i] for i in late], default=0), 'd9907': d9907, 'o9907': o9907,
            'changes': len(changes), 'G': None if irqs else sum(mem.pages[CW_PAGE][0x1700:0x1700 + CW_ROWS]),
            'wait_T': wait_t, 'busy_T': elapsed - x - wait_t, 'di_spans': di_spans,
            'irqs_taken': len(p_taken), 'irqs_lost': p_lost, 'original_irqs': len(o_taken),
            'clk': mem.pages[CW_PAGE][CW_CLK], 'ctc_writes': mem.ctc_writes, 'steps': steps,
            'x_window': x_window, 'x_true': None if p8f92 is None or o8f92 is None else p8f92 - o8f92,
            'p8f92': p8f92 if site == 0x8F7C else 0.0,
            'kt': mem.pages[CW_PAGE][CW_KT] - (256 if mem.pages[CW_PAGE][CW_KT] > 127 else 0),
            # lost pulses that began just after a hook's last $C8 read: between that read and the IRQ
            # sample after its EI + NEXTREG 7,0 (charged at 3.5MHz here) nothing can see them
            # = lost before 8F92, not compensated, and no $C8 read while/just after it (a read that did see
            # it and still did not compensate is a failure, not a gap)
            'irqs_gap': [w for w in p_lost if w not in anchors and (p8f92 is None or w < p8f92)
                         and not any(w <= c <= w + 60 for c in mem.c8_reads)],
            'irqs_anchored': len(anchors),
            'work_T': work_t, 'work_spans': work_spans, 'slices': len(work_spans),
            'work_done': bool(work) and mem.pages[69][WK_STATE] == 2,
            'dx': ((mem.pages[69][DX_READY], mem.pages[69][DX_N], bytes(mem.pages[STATE_PAGE]), list(mem.ram),
                    mem.pages[69][0x1EAC])
                   if work and store else None),
            'sel': bytes(mem.pages[82]) if work and store else None,
            'qready': mem.pages[69][0x1EA1] if work and store else None,
            'sprite': bytes(mem.pages['sprite']) if work and store else None,
            'attr': bytes(mem.pages[74]) if work and store else None,
            'frame': (run_cw_frame(patch, original, mem.pages, state68, phase=phase, count0=count0, irq=frame_irq)
                      if work and frame else None)}


def run_cw_frame(patch, original, pages, state68, phase=0, count0=0, irq=None, release=300):
    """Milestone 3b: 8F95 -> 8F98 after a window run. original: the original machine just past 9907
    (state proven equal to the patched one there); it is run to 8F95 with one frame IRQ `release`
    instructions in (the one that ends the 9907 limiter). From that 8F95 state the work patch's
    hook (wk_hook) finishes the work with the window run's pages 68/69/14 and returns to 8F98:
    registers incl. R and all RAM equal to the original's 8F98 (irq: a pulse at that T after 8F95,
    inside the hook: lost and compensated; the original takes the no-op ISR at 8F98); pages 14,
    68 (bar the capture stack/SP) and 69's results (WK_RESULT) equal run_frame (FramePatch, the
    work at 8F95) from the same 8F95 state and the capture as the window found it."""
    from skoolkit.simulator import Simulator, SP
    from .dizzy6 import _rw_simulator
    from . import z80n, simpool
    o, om = original.registers, original.memory
    prev, steps = o[24], 0
    while o[24] != 0x8F95:
        if steps == release and o[26]:
            if not original.accept_interrupt(o, om, prev):
                raise AssertionError('limiter IRQ not accepted')
        prev = o[24]
        original.opcodes[om[o[24]]]()
        steps += 1
        if steps > 400000:
            raise AssertionError('original did not reach 8F95')
    ram, regs = bytes(om[0:65536]), list(o)
    errors = []
    # the original 8F95 -> 8F98 (+ the no-op ISR at 8F98 when a pulse is tested)
    ref = simpool.machine(Simulator, bytearray(ram), regs, 'inferno.cwf.original', copy=True)
    q, qm = ref.registers, ref.memory
    while q[24] != 0x8F98:
        ref.opcodes[qm[q[24]]]()
    t_orig = q[25] - regs[25]
    if irq is not None:
        sp = q[12]
        if not ref.accept_interrupt(q, qm, 0x8F95):
            raise AssertionError('original IRQ at 8F98 not accepted')
        while not (q[24] == 0x8F98 and q[12] == sp):
            ref.opcodes[qm[q[24]]]()
    mem = CopierWorkMemory(patch.apply_memory(list(ram)), pages[STATE_PAGE], patch, 1, 0, True, phase, count0,
                           () if irq is None else (irq,), pages=pages)
    sim = simpool.machine(_rw_simulator(), mem, regs, 'inferno.cwf.patched')
    sim.set_tracer(mem)
    r = sim.registers
    z80n.install(sim, mem.nextreg)
    elapsed, n = 0.0, 0
    resumed = mem.pages[69][WK_STATE]
    while r[24] != 0x8F98:
        if n > 300000:
            raise AssertionError('8F95 hook did not return')
        if r[24] in patch.site_bytes and r[24] not in patch.sites:
            raise AssertionError('8F95 hook jumped into a patched instruction interior')
        if r[26] and r[24] != 0x8F95 and mem[(r[24] - 1) & 0xFFFF] != 0xFB:
            if mem.mmu0 != 255 or mem.speed != 0 or mem.mmu1 != 255 or mem.mmu2 != 10:
                raise AssertionError('interrupt-enabled scratch mapping in the 8F95 hook')
        before, speed, reads = r[25], mem.speed, mem.fast_reads
        mem.wall = elapsed
        sim.opcodes[mem[r[24]]]()
        elapsed += _cost(r, before, speed, reads, mem)
        n += 1
    diffs = [i for i in CMP if r[i] != q[i]]
    if diffs:
        errors.append('8F98 registers ' + str(diffs))
    if r[15] != q[15]:
        errors.append('8F98 R %02X != %02X' % (r[15], q[15]))
    expected = bytearray(qm[16384:])
    for a, (old, new) in patch.sites.items():
        expected[a - 16384:a - 16384 + len(new)] = new
    below = {(regs[12] - j) & 0xFFFF for j in range(1, 5)} if irq is not None else set()   # the ISR's pushes
    bad = [i + 16384 for i, (u, v) in enumerate(zip(mem.ram[16384:], expected)) if u != v and i + 16384 not in below]
    if bad:
        errors.append('8F98 RAM %s' % [hex(a) for a in bad[:6]])
    good = run_frame(FramePatch(), list(ram), regs, bytearray(state68))
    gp = good['pages']
    if resumed != 2:            # 3c: not finished in the window: dropped; 8F95 writes nothing but readiness 0
        if mem.pages[69][0x1EAC] or mem.pages[69][0x1EA1]:
            errors.append('dropped frame left readiness set')
        if bytes(mem.pages[14]) != bytes(pages[14]) or bytes(mem.pages[STATE_PAGE]) != bytes(pages[STATE_PAGE]):
            errors.append('8F95 wrote page 14/68 for a dropped frame')
        if any(mem.pages[69][a] != pages[69][a] for a in range(0x0800, 0x1800)):
            errors.append('8F95 wrote page 69 work data for a dropped frame')
        return {'errors': errors, 'ready': False, 'state_at_8f95': resumed, 'hook_T': elapsed,
                'added_T': elapsed - t_orig, 'reference_T': good['equivalent_T']}
    if bytes(mem.pages[14]) != gp[14]:
        errors.append('page 14 differs from the 8F95 work')
    if any(bytes(mem.pages[69][a:b]) != gp[69][a:b] for a, b in WK_RESULT):
        errors.append('page 69 results differ from the 8F95 work')
    keep = lambda p: bytes(p[:CAP_SP_OFF]) + bytes(p[CAP_SP_OFF + 2:0x1F80])
    if keep(mem.pages[STATE_PAGE]) != keep(gp[STATE_PAGE]):
        errors.append('page 68 differs from the 8F95 work')
    return {'errors': errors, 'ready': bool(gp[69][0x1EAC]), 'state_at_8f95': resumed,
            'hook_T': elapsed, 'added_T': elapsed - t_orig, 'reference_T': good['equivalent_T']}


CAP_SP_OFF = 0x03F0                     # page 68: CAP_SP (the legacy frame hook saves the game SP there)


def _cw_out_model(memory):
    """Original T (from 9790 entry) of all 416 head OUTs, from the tile map alone; and G."""
    g, ts = 0, []
    for k in range(CW_CELLS):
        ts.append(cw_out_t(k, g))
        g += memory[0x9F7E - 2 * k] >= 16
    return ts, g


def _cw_states(reference, levels, stop, every, sites=(0x8F92,)):
    """Entry states (RAM, registers, last port FE value) at 8F92 (and/or 8F7C: the update model)
    from the original recordings. One site: {level: states}; several: {site: {level: states}}."""
    from .simrun import run

    class Grab:
        def __init__(self):
            self.sim, self.n, self.port = None, {s: 0 for s in sites}, None
            self.states = {s: [] for s in sites}

        def on_sim(self, sim):
            self.sim = sim

        def before(self, pc):
            m = self.sim.memory
            if m[pc] == 0xD3 and m[(pc + 1) & 0xFFFF] == 0xFE:
                self.port = self.sim.registers[0]
            if pc in self.n:
                self.n[pc] += 1
                if self.n[pc] % every == 0:
                    self.states[pc].append((bytes(m[a] for a in range(65536)), list(self.sim.registers), self.port))
    out = {s: {} for s in sites}
    for level in levels:
        g = Grab()
        run(str(reference / ('Inferno%s.z80' % level)), [str(reference / ('Inferno%s.rzx' % level))], g, stop=stop)
        for s in sites:
            out[s][level] = g.states[s]
    return out[sites[0]] if len(sites) == 1 else out


def _cw_variant(patch_head, old, new, offset=0):
    """Head bytes with one unique pattern changed (negative controls)."""
    at = patch_head.find(old)
    if at < 0 or patch_head.find(old, at + 1) >= 0:
        raise AssertionError('control pattern not unique: ' + old.hex())
    code = bytearray(patch_head)
    code[at + offset:at + offset + len(new)] = new
    return code


def copier_window_controls(head, syms):
    """Broken windows that the checks must reject (each uses its own changed bytes)."""
    c = {}
    c['change detection removed (JP Z -> JP)'] = (_cw_variant(head, bytes.fromhex('FDBE00CA'), b'\xC3', 3), False)
    c['tile count INC C removed'] = (_cw_variant(head, bytes.fromhex('D50C'), b'\x00', 1), False)
    rk = head.find(bytes.fromhex('3A02186FC6'))   # LD A,(CW_R) / LD L,A / ADD A,CW_M1K
    if rk < 0 or head.find(bytes.fromhex('3A02186FC6'), rk + 1) >= 0:
        raise AssertionError('CW_M1K pattern')
    code = bytearray(head)
    code[rk + 5] = (code[rk + 5] + 1) & 0xFF
    c['R constant off by one'] = (code, False)
    a, b = syms['cw_irq'], syms['cw_wait']   # cw_irq only (cw_wkback counts the same way)
    c['IRQ T not added'] = (head[:a] + _cw_variant(head[a:b], bytes.fromhex('ED34') + CW_ISR[0].to_bytes(2, 'little'),
                                                   bytes.fromhex('ED340000')) + head[b:], True)
    c['IRQ M1 not added'] = (head[:a] + _cw_variant(head[a:b], bytes((0xC6, CW_ISR[1])), b'\xC6\x00') + head[b:], True)
    c['pad 3 ticks late'] = (_cw_pad_variant(head, syms, 96), False)
    c['OUT deadlines 3 ticks early'] = (_cw_krb_variant(head, -96), False)
    return c


def _cw_pad_variant(head, syms, delta):
    pat = bytes.fromhex('3A191821')         # LD A,(CW_RBF) / LD HL,6104+1024+16-CW_KPAD
    at = head.find(pat)
    if at < 0 or head.find(pat, at + 1) >= 0:
        raise AssertionError('CW_KPAD pattern')
    code = bytearray(head)
    v = (int.from_bytes(code[at + 4:at + 6], 'little') + delta) & 0xFFFF
    code[at + 4:at + 6] = v.to_bytes(2, 'little')
    return code


def _cw_krb_variant(head, delta):
    at = head.find(bytes.fromhex('23ED34'))  # INC HL / ADD HL,CW_KRB
    if at < 0 or head.find(bytes.fromhex('23ED34'), at + 1) >= 0:
        raise AssertionError('CW_KRB pattern not unique')
    code = bytearray(head)
    v = (int.from_bytes(code[at + 3:at + 5], 'little') + delta) & 0xFFFF
    code[at + 3:at + 5] = v.to_bytes(2, 'little')
    return code


def _cw_rom_variant(patch, lo, hi, old, new, count=1):
    """The patch with a byte pattern in its ROM range [lo, hi) changed (negative controls)."""
    rom = bytes(patch.rom[lo:hi])
    at = [i for i in range(len(rom)) if rom.startswith(old, i)]
    if len(at) != count:
        raise AssertionError('control pattern %s found %d times' % (old.hex(), len(at)))
    for i in at:
        patch.rom[lo + i:lo + i + len(new)] = new
    return patch


def copier_window_update_controls():
    """Broken hooks / window entries the update model must reject: name -> (patch, IRQ kind). IRQ
    kind: None; 'hook' (a pulse inside the 8F7C hook: lost); 'entry' (inside the window's entry DI
    span: lost); 'before' (a pulse taken by game code before an actor hook); 'slice' (inside the first
    work slice: lost); 'frame' (inside the 8F95 hook: lost). Milestone 3b: the work patch throughout."""
    def p(head=None, rom_code=None, work_code=None):
        return CopierWindowPatch(head, rom_code=rom_code, work=True, work_code=work_code)
    s = p().syms
    hooks = load_profile()['hooks']
    cap, lo = bytes.fromhex(hooks['capture']), bytes.fromhex(hooks['caplo'])
    a0, l0 = s['cap_scene'], s['cap_chk']   # caplo starts at cap_chk
    at = cap.find(b'\x1E\x00\xCD')          # LD HL,K / LD A,KR / LD E,0 / CALL cap_out (scene)
    pat = cap[at - 5:at]
    if at < 5 or pat[0] != 0x21 or pat[3] != 0x3E or cap.find(b'\x1E\x00\xCD', at + 1) >= 0:
        raise AssertionError('scene exit constants not found')
    kx = (int.from_bytes(pat[1:3], 'little') + 96) & 0xFFFF
    c = {}
    c['hook X constant 3 ticks high'] = (_cw_rom_variant(p(), a0, a0 + len(cap), pat, b'\x21' + kx.to_bytes(2, 'little')), None)
    c['hook R constant off by one'] = (_cw_rom_variant(p(), a0, a0 + len(cap), pat, pat[:4] + bytes(((pat[4] + 1) & 0xFF,))), None)
    klr = lo.find(b'\xAA\xE6\x7F\xAA') - 2   # ADD A,CAP_KLR / XOR D / AND 7F / XOR D (R + 10 in cap_lost)
    ka = lo.find(b'\xED\x35')                  # ADD DE,CAP_KLOST
    if klr < 0 or lo[klr] != 0xC6 or ka < 0:
        raise AssertionError('cap_lost constants not found')
    c['lost IRQ: R not added'] = (_cw_rom_variant(p(), l0, l0 + len(lo), lo[klr:klr + 2], bytes((0xC6, (lo[klr + 1] - 10) & 0xFF))), 'hook')
    kl = int.from_bytes(lo[ka + 2:ka + 4], 'little')
    c['lost IRQ: X not adjusted'] = (_cw_rom_variant(p(), l0, l0 + len(lo), lo[ka:ka + 4], b'\xED\x35' + ((kl + 94) & 0xFFFF).to_bytes(2, 'little')), 'hook')
    c['hook $C8 clear removed'] = (_cw_rom_variant(p(), 0x3900, 0x3C00, b'\xED\x91\xC8\x01', bytes(4), 4), 'before')
    c['window entry lost IRQ not counted'] = (p(_cw_variant(p().head, bytes.fromhex('ED780F30'), b'\x18', 3)), 'entry')
    # 3b: the work in the window's waits and its 8F95 finish
    work = bytes.fromhex(load_profile()['hooks']['cwwork'])
    poll = bytes.fromhex('3E1BDB3BFD953DFA')            # LD A,1B / IN A,(3B) / SUB IYl / DEC A / JP M
    if work.count(poll) != 2:
        raise AssertionError('work poll pattern')
    c['work ignores the slice end (polls never yield)'] = (p(work_code=work.replace(poll, poll[:6] + b'\xAF\xFA')), None)
    c['slice lost pulse not counted'] = (p(_cw_variant(p().head, bytes.fromhex('7C0F30'), b'\x18', 2)), 'slice')
    wsp = b'\xED\x73' + WK_SP.to_bytes(2, 'little')          # LD (WK_SP),SP in wk_yield
    if work.count(wsp) != 1:
        raise AssertionError('WK_SP save pattern')
    c['yield loses SP'] = (p(work_code=work.replace(wsp, bytes(4))), None)
    lost = bytes.fromhex('C60AA8E67FA8')               # wk_lost: ADD A,10 / XOR B / AND 7F / XOR B
    if work.count(lost) != 1:
        raise AssertionError('wk_lost pattern')
    c['8F95 lost pulse not counted'] = (p(work_code=work.replace(lost, b'\xC6\x00' + lost[2:])), 'frame')
    return c


def copier_window_update_checks(states, every_irq=50, controls=True, sample=1, only=None, stores=None):
    """Milestone 3 update model: 8F7C -> 9907 with the capture hooks (X measured on the CTC, R
    restored) and the window, on one wall clock. Per state: registers incl. R, RAM, OUT changes and
    9907 on time; X measured against the true added time. Every every_irq-th state: frame IRQs before,
    inside and after the hooks and in the window's entry DI span (lost pulses compensated), and the
    negative controls."""
    patch = CopierWindowPatch(work=True)
    ctl = copier_window_update_controls() if controls else {}
    stores = stores or {}
    counts, failures, detected = Counter(), [], Counter()
    xerr, d9907s, xs, busy, wait, gaps = [], [], [], [], [], []
    work_ms, f_added, f_full = [], [], []
    sel_pages, sel_index, sprite_pages, attr_pages = {}, {}, {}, {}
    run, prev_i = 0, None       # consecutive dropped frames (consecutive updates only when sample == 1)
    first = next(c for c in states.values() if c)[0]   # any state: cw_cal's result does not depend on it
    # the other bound for the speed switches: charged at 28MHz; the first window measures them (cw_cal)
    kt_fast = run_cw_window(patch, first[0], first[1], clk=0, fast_switch=True)['kt']
    if kt_fast > -30:
        raise AssertionError('cw_cal did not measure the fast speed switches (%d)' % kt_fast)
    head = bytearray(patch.head)
    at = head.find(bytes.fromhex('3A4718' '5F879F5719'))   # cw_tout: LD A,(CW_KT) .. ADD HL,DE
    if at < 0 or head.find(bytes.fromhex('3A4718' '5F879F5719'), at + 1) >= 0:
        raise AssertionError('cw_tout KT pattern')
    head[at + 7] = 0
    ctl_kt = CopierWindowPatch(bytes(head), work=True)

    def fail(level, i, what, res):
        if len(failures) < 80:
            failures.append({'level': level, 'state': i, 'case': what,
                             'errors': res['errors'][:3] if isinstance(res, dict) else [str(res)]})
        counts['failures'] += 1

    for level, cases in states.items():
        for i, (ram, regs, port) in enumerate(cases):
            if not _cw_pick(level, i, sample, only):
                continue
            n = _cw_n(level, i)
            counts['states'] += 1
            phase, count0 = (n * 13) % CW_TICK, (n * 37) & 255
            store = stores.get(level)
            if store and level in sel_pages:
                store = {**store, 82: sel_pages[level], 'sprite': sprite_pages[level], 74: attr_pages[level]}   # store state and pattern RAM carry across consecutive updates
            try:
                res = run_cw_window(patch, ram, regs, phase=phase, count0=count0, frame=True, store=store)
            except AssertionError as e:
                fail(level, i, 'no IRQ', e)
                continue
            if res.get('dx') is not None and res['work_done']:
                got, matched, page68, live, scene = res['dx']
                try:
                    want, reasons = dispatch_expected(stores[level], live, page68)
                    want = want if scene else 0
                except ValueError as e:
                    fail(level, i, 'dispatch oracle', e)
                    continue
                counts['dispatch ready' if want else 'dispatch not ready'] += 1
                counts.update({'dispatch miss: ' + k: 1 for k in reasons})
                counts['dispatch records matched'] += matched
                if got != want:
                    fail(level, i, 'dispatch', {'errors': ['DX_READY %d, oracle %d: %s' % (got, want, reasons)]})
                if res['sel'] is not None:
                    before = sel_pages.get(level, store[82])
                    state, log = SelectState(before), capture_log(page68) if not page68[0x3F5] else []
                    if want:
                        index, index1 = sel_index.setdefault(level, (index_tables({83: stores[level][83], 84: stores[level][84]}), index_tables({83: stores[level][83], 84: stores[level][84]}, 1)))
                        ready, out = select_expected(state, index, log, index1)
                    else:
                        ready, out = 0, []
                    page = res['sel']
                    if page[SEL_READY] != ready or (ready and select_list(page) != out) or (want and SelectState(page).tuple() != state.tuple()):
                        fail(level, i, 'selection', {'errors': ['SEL_READY %d, oracle %d, lists %s' % (page[SEL_READY], ready, select_list(page) == out)]})
                    counts['selection ready' if ready else 'selection not ready'] += 1
                    if want and not ready:
                        counts['selection not ready after dispatch ready'] += 1
                    if ready:
                        good, slot = patterns_uploaded(page, res['sprite'], stores[level], out)
                        if not good:
                            fail(level, i, 'upload', {'errors': ['slot %d pattern differs' % slot]})
                        counts['frames with all patterns verified'] += 1
                        if program_attrs(res['attr'], len(out)) != attributes_expected(out):
                            fail(level, i, 'attributes', {'errors': ['attribute bytes differ']})
                        counts['frames with attributes verified'] += 1
                        counts['patterns uploaded'] += sum(before[SEL_FLAG + s] != 0 and page[SEL_FLAG + s] == 0 for s in range(SLOTS))
                    if res['qready'] != ready:
                        fail(level, i, 'queue ready', {'errors': ['Q_READY %d, selection %d' % (res['qready'], ready)]})
                    counts['selection chunks'] += len(out)
                    counts['selection new patterns'] += page[SEL_NEW]
                    counts['selection evictions'] += page[SEL_EVICT]
                    counts['max frame chunks'] = max(counts['max frame chunks'], len(out))
            if res.get('sel') is not None:
                sprite_pages[level] = res['sprite']
                attr_pages[level] = res['attr']
                sel_pages[level] = res['sel']                    # a dropped attempt's partial state is the real next state
            if res['errors'] or res['fallback']:
                fail(level, i, 'no IRQ', res)
            fr = res['frame']
            if fr['errors']:
                fail(level, i, '8F95 finish', fr)
            counts['work slices'] += res['slices']
            counts['work done in the window'] += res['work_done']
            counts['dropped: work started, not finished'] += fr['state_at_8f95'] == 1
            counts['dropped: no slice'] += fr['state_at_8f95'] == 0
            counts['frames ready'] += fr['ready']
            drop = fr['state_at_8f95'] != 2
            run = run + 1 if drop and prev_i == (level, i - sample) else int(drop)
            prev_i = (level, i)
            counts['max consecutive dropped frames'] = max(counts['max consecutive dropped frames'], run)
            work_ms.append(res['work_T'])
            f_added.append(fr['added_T'])
            f_full.append(fr['reference_T'])
            xw = res['x_window'] - (65536 if res['x_window'] >= 32768 else 0)
            xerr.append(xw - res['x_true'])
            xs.append(res['x_true'])
            d9907s.append(res['d9907'])
            busy.append(res['busy_T'] - res['p8f92'])   # the window's own busy time
            wait.append(res['wait_T'])
            counts['OUT changes'] += res['changes']
            counts['late OUTs (burst prefix after X)'] += res['late']
            if n % every_irq:
                continue
            spans = [(s, l) for s, l in res['di_spans'] if s < res['p8f92'] - 1]
            entry = [(s, l) for s, l in res['di_spans'] if s >= res['p8f92'] - 1][:1]
            points = []
            for s, l in spans[:3] + spans[-1:]:
                points += [s - 28, s - 8, s + 4, s + l / 2, s + l - 24, s + l - 8, s + l + 4]
            for s, l in entry:
                points += [s + 2, s + l / 2, s + l - 4]
            for s, l in res['work_spans'][:2] + res['work_spans'][-1:]:   # inside work slices (DI, page 69)
                points += [s + 4, s + l / 2, s + l - 8]
            points += [j * res['o9907'] / 9 for j in range(1, 9)]
            for t in sorted(set(round(v, 1) for v in points if 0 < v < res['o9907'] - 300)):
                try:
                    ri = run_cw_window(patch, ram, regs, phase=phase, count0=count0, irqs=(t,))
                except AssertionError as e:
                    fail(level, i, 'IRQ at %.0f' % t, e)
                    continue
                counts['IRQ injections'] += 1
                if ri['irqs_gap']:     # unseen by design in this model: the game may diverge (it reads R)
                    counts['IRQ in a post-check gap (model; lost uncompensated)'] += 1
                    gaps.append(ri['d9907'])
                    continue
                counts['IRQ in a DI span (lost, compensated)'] += bool(ri['irqs_lost'])
                counts['IRQ at a game instruction (original anchored there)'] += ri['irqs_anchored']
                d9907s.append(ri['d9907'])
                if ri['errors'] or ri['original_irqs'] != 1:
                    fail(level, i, 'IRQ at %.0f' % t, ri)
            if fr['hook_T'] > 120:      # a pulse inside the 8F95 hook (DI): lost, compensated (R + 10)
                t = max(40.0, fr['hook_T'] / 2 - 40)
                try:
                    rj = run_cw_window(patch, ram, regs, phase=phase, count0=count0, frame=True, frame_irq=t)['frame']
                except AssertionError as e:
                    rj = {'errors': [str(e)]}
                counts['IRQ in the 8F95 hook (lost, compensated)'] += 1
                if rj['errors']:
                    fail(level, i, '8F95 IRQ at %.0f' % t, rj)
            rf = run_cw_window(patch, ram, regs, phase=phase, count0=count0, fast_switch=True, kt=kt_fast)
            counts['fast speed-switch runs (cw_cal correction)'] += 1
            d9907s.append(rf['d9907'])
            if rf['errors']:
                fail(level, i, 'fast speed switches', rf)
            bad = run_cw_window(ctl_kt, ram, regs, phase=phase, count0=count0, fast_switch=True, kt=kt_fast)['errors']
            detected['speed-switch correction not applied in hooks' + (' detected' if bad else ' MISSED')] += 1
            for name, (bp, kind) in ctl.items():
                irq = ()
                if kind == 'hook' and spans:
                    irq = (spans[0][0] + spans[0][1] / 2,)
                elif kind == 'entry' and entry:
                    irq = (entry[0][0] + entry[0][1] / 2,)
                elif kind == 'before' and len(spans) > 1:
                    irq = ((spans[0][0] + spans[0][1] + spans[1][0]) / 2,)
                elif kind == 'slice' and res['work_spans']:
                    irq = (res['work_spans'][0][0] + res['work_spans'][0][1] / 2,)
                if kind and kind != 'frame' and not irq:
                    continue
                if (kind == 'frame' and fr['hook_T'] <= 120) or (name.startswith(('work', 'yield')) and res['slices'] < 2):
                    continue            # nothing for the control to break in this state
                try:
                    rc = run_cw_window(bp, ram, regs, phase=phase, count0=count0, irqs=irq, frame=True,
                                       frame_irq=max(40.0, fr['hook_T'] / 2 - 40) if kind == 'frame' else None)
                    bad = rc['errors'] + rc['frame']['errors']
                except AssertionError as e:
                    bad = [str(e)]
                detected[name + (' detected' if bad else ' MISSED')] += 1
    q = lambda v, f: round(sorted(v)[min(len(v) - 1, int(f * len(v)))], 1) if v else None
    return {'counts': dict(counts), 'failures': failures,
            'x_error_T': {'min': q(xerr, 0), 'p1': q(xerr, .01), 'median': q(xerr, .5), 'p99': q(xerr, .99), 'max': q(xerr, 1)},
            'x_T': {'min': q(xs, 0), 'median': q(xs, .5), 'max': q(xs, 1)},
            'd9907_T': {'min': q(d9907s, 0), 'max': q(d9907s, 1)},
            'kt_fast_switches_T': kt_fast,
            'post_check_gap_d9907_T': {'min': q(gaps, 0), 'max': q(gaps, 1)},
            'window_busy_ms_max': round(max(busy, default=0) / 3500, 3),
            'window_wait_ms_min': round(min(wait, default=0) / 3500, 3),
            'work_in_window_T': {'min': q(work_ms, 0), 'median': q(work_ms, .5), 'max': q(work_ms, 1)},
            'frame_8f95_added_T': {'min': q(f_added, 0), 'median': q(f_added, .5), 'p90': q(f_added, .9), 'max': q(f_added, 1)},
            'frame_work_at_8f95_before_T': {'min': q(f_full, 0), 'median': q(f_full, .5), 'max': q(f_full, 1)},
            'negative_controls': dict(detected),
            'scope': 'update model 8F7C -> 9907 -> 8F98 in the simulator: capture hooks + copier window + the 8F95 '
                     'work in its waits (milestone 3b), finished at 8F95; CTC, frame IRQ and NextReg $C8/$22 models '
                     '(a $C8 clear during a pulse does not take); uncontended T with 28MHz read waits, speed '
                     'transitions charged at 3.5MHz; 9907 -> 8F95 by the original with one limiter IRQ; no hardware'}


def _cw_n(level, i):
    """State number: sets the CTC phase and the every-50th IRQ/control sample. Depends only on
    (level, index), so one level, a sample or a single state checks exactly what the full run does."""
    return int(level) * 1000 + i


def _cw_pick(level, i, sample=1, only=None):
    if only:
        return '%s:%d' % (level, i) in only
    return i % sample == 0


def _cw_store(reference, level, cache):
    """The owned store the 8EF9 driver builds for a level (cached beside the states)."""
    import pickle
    from hashlib import md5
    tag = md5((load_profile()['hooks']['driver'] + load_profile()['hooks']['cwsel']).encode()).hexdigest()[:8]
    path = Path('%s.store%s.%s' % (cache, level, tag)) if cache else None
    if path and path.exists():
        return pickle.loads(path.read_bytes())
    ram, regs, frame = driver_boundary_state(Path(reference) / ('Inferno%s.rzx' % level))
    store = driver_store(run_loading_driver(ram, regs))
    if path:
        path.write_bytes(pickle.dumps(store))
    return store


def _cw_load_states(reference, levels, stop, every, cache):
    """{site: {level: states}} for 8F92 and 8F7C; with cache, one pickle per level (<cache>.<level>)."""
    import pickle
    both, missing = {0x8F92: {}, 0x8F7C: {}}, []
    for level in levels:
        f = Path('%s.%s' % (cache, level)) if cache else None
        if f is not None and f.exists():
            d = pickle.loads(f.read_bytes())
            for s in both:
                both[s][level] = d[s]
        else:
            missing.append(level)
    if missing:
        got = _cw_states(Path(reference), missing, stop, every, sites=(0x8F92, 0x8F7C))
        for level in missing:
            for s in both:
                both[s][level] = got[s][level]
            if cache:
                Path('%s.%s' % (cache, level)).write_bytes(pickle.dumps({s: both[s][level] for s in both}))
    return both


def _cw_merge(parts):
    """Merge per-level results: counts add ('max ...'/'min ...' keep the extreme), failures concatenate,
    T ranges keep min/max (percentiles stay per level, under 'per_level_results')."""
    def counts(dicts):
        out = Counter()
        for d in dicts:
            for k, v in d.items():
                if k.startswith('max'):
                    out[k] = max(out.get(k, v), v)
                elif k.startswith('min'):
                    out[k] = min(out.get(k, v), v)
                else:
                    out[k] += v
        return dict(out)

    def ranges(dicts):
        dicts = [d for d in dicts if d and d.get('min') is not None]
        return {'min': min(d['min'] for d in dicts), 'max': max(d['max'] for d in dicts)} if dicts else {}

    def merge(rs):
        out = {'counts': counts([r['counts'] for r in rs]), 'failures': sum((r['failures'] for r in rs), []),
               'negative_controls': counts([r['negative_controls'] for r in rs])}
        for k in rs[0]:
            if k.endswith('_T') and isinstance(rs[0][k], dict):
                out[k] = ranges([r[k] for r in rs])
            elif k.endswith('_ms_max'):
                out[k] = max(r[k] for r in rs)
            elif k.endswith('_ms_min'):
                out[k] = min(r[k] for r in rs)
            elif k in ('scope', 'kt_fast_switches_T'):
                out[k] = rs[0][k]
        return out
    out = merge(parts)
    out['per_level'] = {}
    for r in parts:
        out['per_level'].update(r.get('per_level', {}))
    if all('update' in r for r in parts):
        out['update'] = merge([r['update'] for r in parts])
        out['update']['scope'] = parts[0]['update']['scope']
    out['per_level_results'] = parts
    return out


def copier_window_parallel(reference, levels, jobs, args):
    """One process per level (`--jobs`): the same checks, about 6x faster on 6 cores; merged JSON."""
    import subprocess
    import sys
    import tempfile
    tmp = Path(tempfile.mkdtemp(prefix='cw_levels_'))
    procs, outs = [], []
    for level in levels:
        out = tmp / ('level%s.json' % level)
        cmd = [sys.executable, '-m', 'nexclash.inferno', '--copier-window-checks', str(reference),
               '--cw-levels', level, '--json', str(out)] + args
        procs.append((level, subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=open(tmp / ('level%s.err' % level), 'w'))))
        outs.append(out)
        while sum(p.poll() is None for _, p in procs) >= jobs:
            procs[[p.poll() is None for _, p in procs].index(True)][1].wait()
    for level, p in procs:
        p.wait()
    parts = []
    for level, out in zip(levels, outs):
        if not out.exists():
            raise AssertionError('level %s produced no result: %s' % (level, (tmp / ('level%s.err' % level)).read_text()[-2000:]))
        parts.append(json.loads(out.read_text()))
    return _cw_merge(parts)


def copier_window_checks(reference, levels=('1', '2', '3', '4', '5', '6'), stop=2000, every=1, xs=None, cache=None,
                         update=True, sample=1, only=None):
    """Copier window milestone 2 on every sampled 8F92 state.

    Per state: window-only patch (x = 0), CTC phase varied per state. With xs (per-level lists of the
    capture hooks' measured time before 8F92, aligned with the states): the same state entered x late
    (accumulate-X), which must still enter 9907 on time; late OUTs are reported. Every 50th state: IRQ
    injection at 20 points over 8F92..9907, units (untested/absent CTC) and negative controls."""
    reference = Path(reference)
    patch = CopierWindowPatch(window_only=True)
    syms = patch.syms
    controls = {name: (CopierWindowPatch(code, window_only=True), needs_irq)
                for name, (code, needs_irq) in copier_window_controls(patch.head, syms).items()}
    counts, failures, detected, per = Counter(), [], Counter(), {}
    dts_all, late_x, d9907s = [], [], []
    both = _cw_load_states(reference, levels, stop, every, cache)
    states = both[0x8F92]

    def fail(level, i, what, res):
        if len(failures) < 12:
            failures.append({'level': level, 'state': i, 'case': what, 'errors': res['errors'][:3] if isinstance(res, dict) else [str(res)]})
        counts['failures'] += 1

    for level, cases in states.items():
        w = per.setdefault(level, Counter())
        xlist = (xs or {}).get(level)
        if xlist is not None and len(xlist) != len(cases):
            raise AssertionError('X list does not align with level %s states' % level)
        for i, (ram, regs, port) in enumerate(cases):
            if not _cw_pick(level, i, sample, only):
                continue
            n = _cw_n(level, i)
            counts['states'] += 1
            phase, count0 = (n * 13) % CW_TICK, (n * 37) & 255
            res = run_cw_window(patch, ram, regs, phase=phase, count0=count0)
            counts['OUT changes'] += res['changes']
            if res['errors'] or res['fallback']:
                fail(level, i, 'x=0', res)
            dts_all.extend(res['dts'])
            d9907s.append(res['d9907'])
            counts['late OUTs at x=0'] += res['late']
            if res['late'] - (1 if res['values'] and res['values'][0] == port else 0) > 0:
                counts['states with late level changes at x=0'] += 1
                counts['max late T at x=0'] = max(counts['max late T at x=0'], round(res['late_T']))
            w['max_window_ms'] = max(w['max_window_ms'], round(res['o9907'] / 3500, 3))
            w['max_busy_ms'] = max(w['max_busy_ms'], round(res['busy_T'] / 3500, 3))
            w['min_wait_ms'] = min(w.get('min_wait_ms', 99), round(res['wait_T'] / 3500, 3))
            spans = [s for t, s in res['di_spans']]
            counts['max entry DI span T'] = max(counts['max entry DI span T'], round(spans[0]))
            counts['max exit DI span T'] = max(counts['max exit DI span T'], round(spans[-1]))
            counts['max other DI span T'] = max([counts['max other DI span T']] + [round(s) for s in spans[1:-1]])
            if xlist is not None:
                x = int(round(xlist[i]))
                rx = run_cw_window(patch, ram, regs, x=x, phase=phase, count0=count0)
                counts['accumulate-X states'] += 1
                if rx['errors']:
                    fail(level, i, 'x=%d' % x, rx)
                d9907s.append(rx['d9907'])
                if rx['late']:
                    counts['accumulate-X states with late OUTs'] += 1
                    counts['accumulate-X late OUTs'] += rx['late']
                    late_x.append(rx['late_T'])
                    # a late first OUT that repeats the port's current value changes nothing physical
                    physical = rx['late'] - (1 if rx['values'][0] == port else 0)
                    if physical > 0:
                        counts['accumulate-X states with late level changes'] += 1
            if n % 50 == 0:
                end = res['o9907']
                for j, t in enumerate([1 + j * (end - 300) / 19 for j in range(20)] + [40.0, 80.0, 120.0]):
                    ri = run_cw_window(patch, ram, regs, phase=phase, count0=count0, irqs=(t,))
                    counts['IRQ injections'] += 1
                    if ri['irqs_lost']:     # entry DI span: compensated from NextReg $C8 (milestone 3)
                        counts['IRQ in the entry DI span (compensated)'] += 1
                        counts['IRQ in the entry DI span max at T'] = max(counts['IRQ in the entry DI span max at T'], round(t))
                    else:
                        counts['IRQ taken in window' if ri['irqs_taken'] else 'IRQ taken by game code'] += 1
                    if ri['irq_delayed']:
                        counts['OUTs delayed by an IRQ handler'] += len(ri['irq_delayed'])
                        counts['max IRQ-delayed OUT T'] = max(counts['max IRQ-delayed OUT T'], max(ri['irq_delayed']))
                    if ri['errors'] or ri['original_irqs'] != 1:
                        fail(level, i, 'irq at %.0f' % t, ri)
                if end * 0.2 + 69888 < end - 500:
                    ri = run_cw_window(patch, ram, regs, phase=phase, count0=count0, irqs=(end * 0.2, end * 0.2 + 69888))
                    counts['IRQ double injections'] += 1
                    if ri['errors'] or ri['irqs_taken'] != 2:
                        fail(level, i, 'two irqs', ri)
                for name, (bp, needs_irq) in controls.items():
                    try:
                        bad = run_cw_window(bp, ram, regs, phase=phase, count0=count0,
                                            irqs=(end * 0.5,) if needs_irq else ())['errors']
                    except AssertionError as e:
                        bad = [str(e)]
                    detected[name + (' detected' if bad else ' MISSED')] += 1
                for clk, ctc, want in ((0, True, 1), (0, False, 2), (2, True, 2)):
                    ru = run_cw_window(patch, ram, regs, clk=clk, ctc=ctc, phase=phase, count0=count0)
                    counts['CTC unit clk=%d ctc=%s' % (clk, ctc)] += 1
                    if want == 1:   # first window after boot: the test runs before the time base read
                        ok = (ru['clk'] == 1 and not ru['fallback'] and ru['ctc_writes'] == [0x27, 0] and ru['d9907'] > 0
                              and not [e for e in ru['errors'] if not e.startswith('9907 off')])
                        counts['max first-window late T'] = max(counts['max first-window late T'], round(ru['d9907']))
                    else:           # original copier at original speed; R not restored
                        ok = ru['clk'] == 2 and ru['fallback'] and not [e for e in ru['errors'] if not e.startswith('R ')]
                        counts['max fallback 9907 late T'] = max(counts['max fallback 9907 late T'], round(ru['d9907']))
                    if not ok:
                        fail(level, i, 'CTC unit %d/%s' % (clk, ctc), ru)
    for level, w in per.items():
        per[level] = dict(w)
    dts_all.sort()
    q = lambda v, f: round(v[min(len(v) - 1, int(f * len(v)))]) if v else None
    out = {'counts': dict(counts), 'failures': failures, 'per_level': per,
           'out_offset_T': {'min': q(dts_all, 0), 'p1': q(dts_all, .01), 'median': q(dts_all, .5), 'p99': q(dts_all, .99), 'max': q(dts_all, 1)},
           'd9907_T': {'min': round(min(d9907s)) if d9907s else None, 'max': round(max(d9907s)) if d9907s else None},
           'accumulate_X_late_T': {'max': round(max(late_x, default=0)), 'median': q(sorted(late_x), .5)},
           'negative_controls': dict(detected),
           'scope': 'copier window 8F92->9907 in the simulator (uncontended T, 28MHz read waits, CTC and IRQ '
                    'models); no contention, no hardware'}
    if update:
        stores = {level: _cw_store(reference, level, cache) for level in levels}
        out['update'] = copier_window_update_checks(both[0x8F7C], sample=sample, only=only, stores=stores)
        out['failures'] = failures + out['update']['failures']
    return out


class CopierWindowSnapshotPatch(BootstrapPatch):
    """Software diagnostic from level 1: the copier window at 8F92 (cap_done + page 80), the bank
    loader as in the capture diagnostic; no sprite/Layer 2 display. window_only: no capture hooks
    (milestone 2, X = 0); else the capture hooks too (milestone 3: X measured, R restored, map copy
    by DMA). work (milestone 3b): + the 8F95 work in the window's waits, finished at 8F95 (page 69,
    bank 34's upper half; CW_WKEN set in page 80). Hardware test vehicle for pace and sound against
    the plain Inferno.nex; not a release."""
    name = 'Inferno copier-window diagnostic (no sprites; not a release)'
    tail_addr, max_tail = 0x9A80, 128

    def __init__(self, blocks, window_only=True, work=False, driver=False, fullgame=False, english=None, cheats=()):
        super().__init__(blocks)
        if cheats:                             # the Tipshop POKEs, applied by sd_auto at each play start
            saves = bytearray(self.extra_banks[SAVE_PAGE // 2])
            at = (SAVE_PAGE & 1) * 8192 + 0x1C09
            if saves[at - 9] != 0xC3 or any(saves[at:at + len(CHEATS)]):
                raise ValueError('sd_cheat is not at page 123 1C09')
            for c in cheats:
                saves[at + CHEATS.index(c)] = 1
            self.extra_banks[SAVE_PAGE // 2] = bytes(saves)
        self.fullgame = fullgame
        if fullgame:
            self.tail_addr, self.max_tail = BootstrapPatch.tail_addr, BootstrapPatch.max_tail   # 9A80 holds compressed game data here
        self.window = CopierWindowPatch(window_only=window_only, work=work)
        if driver:                             # the 8EF9 gate joins the alt ROM and the sites
            gate = PausePatch()
            org = int(load_profile()['hooks']['syms']['pause_loading'], 16)
            code = gate.code
            if any(b != 255 for b in self.window.rom[org:org + len(code)]):
                raise ValueError('8EF9 gate overlaps the window ROM')
            self.window.rom[org:org + len(code)] = code
            self.window.sites[0x8EF9] = gate.sites[0x8EF9]
            h = load_profile()['hooks']                # leaving gameplay (death, break): hide the new layers
            code, org = bytes.fromhex(h['modalx']), 0x3BE0
            if any(b != 255 for b in self.window.rom[org:org + len(code)]):
                raise ValueError('modal hook overlaps the window ROM')
            self.window.rom[org:org + len(code)] = code
            self.window.sites[0x901C] = bytes.fromhex('FD213A5C'), b'\xC3' + org.to_bytes(2, 'little') + b'\x00'
            code, org = bytes.fromhex(h['wohook']), 0x3B90       # the copier's write-out: time for the pending work
            if any(b != 255 for b in self.window.rom[org:org + len(code)]):
                raise ValueError('write-out hook overlaps the window ROM')
            self.window.rom[org:org + len(code)] = code
            self.window.sites[0x980B] = bytes.fromhex('F3F1D8'), b'\xC3' + org.to_bytes(2, 'little')
        self.page = bytes(self.window.rom[8192:])
        self.extra_banks[12] = self.page + bytes(8192)
        rb = self.regblock - 0x2000            # the stub writes 20 register bytes there at boot
        if any(v != 255 for v in self.page[rb:rb + 20]):
            raise ValueError('hook code in the stub register block %04X-%04X' % (self.regblock, self.regblock + 19))
        head = bytearray(8192)
        head[:len(self.window.head)] = self.window.head      # CW_CLK = 0: CTC tested at first use
        if CW_PAGE // 2 in self.extra_banks:
            raise ValueError('page 80 already allocated')
        if work:
            head[CW_WKEN] = 2
            image = bytearray(self.extra_banks.get(69 // 2, bytes(16384)))
            if any(image[8192:]):
                raise ValueError('page 69 already allocated')
            image[8192:] = self.window.renderer
            self.extra_banks[69 // 2] = bytes(image)
            if 79 // 2 in self.extra_banks:
                raise ValueError('page 79 already allocated')
            self.extra_banks[79 // 2] = bytes(16384)    # empty store (no driver in this build): every dispatch misses
            if 82 // 2 in self.extra_banks:
                raise ValueError('page 82 already allocated')
            self.extra_banks[82 // 2] = bytes(select_page()) + bytes(8192)   # 83: index, written at 8EF9; 84-95 too
            if driver:
                pages = driver_pages()
                image = bytearray(self.extra_banks[69 // 2])
                stub = bytes.fromhex(load_profile()['hooks']['drv68'])   # page 68 holds the tape descriptors: add the gate's stub only
                image[0x1D80:0x1D80 + len(stub)] = stub
                self.extra_banks[69 // 2] = bytes(image)
                for even in (74, 76, 78, *range(96, 112, 2), *range(128, 136, 2)):
                    if even // 2 in self.extra_banks and even != 78:
                        raise ValueError('page %d already allocated' % even)
                    self.extra_banks[even // 2] = bytes(pages.get(even, bytes(8192))) + bytes(pages.get(even + 1, bytes(8192)))
                head_tail = bytes(pages[81])
        else:
            head_tail = bytes(8192)
        self.extra_banks[CW_PAGE // 2] = bytes(head) + (head_tail if work and driver else bytes(8192))
        self.sites = [(a, old, new) for a, (old, new) in self.window.sites.items()]
        if english and not fullgame:                   # diagnostic: level text only, the main code is not patched
            self.window.sites[0x718F] = bytes.fromhex('3A3573'), bytes((0xC3,)) + EN_LEVEL.to_bytes(2, 'little')
            for p, data in english.items():
                bank = bytearray(self.extra_banks.get(p // 2, bytes(16384)))
                bank[(p & 1) * 8192:(p & 1) * 8192 + 8192] = bytes(data).ljust(8192, bytes(1))
                self.extra_banks[p // 2] = bytes(bank)
        if fullgame:                                   # hooks arrive from the page-80 table after decompression
            if english:
                self.sites.append((0x718F, bytes.fromhex('3A3573'), bytes((0xC3,)) + EN_LEVEL.to_bytes(2, 'little')))
                self.sites.append((0x7166, bytes.fromhex('CD50C3'), bytes((0xCD,)) + (0x0558).to_bytes(2, 'little')))
            h = load_profile()['hooks']
            stub = bytes.fromhex(h['wistub'])
            rom = bytearray(self.page)
            at = 0x3BD0 - 0x2000
            if any(v != 255 for v in rom[at:at + len(stub)]):
                raise ValueError('installer stub overlaps')
            rom[at:at + len(stub)] = stub
            if english:                                # the installer continues into the text tables
                jump = stub.index(bytes.fromhex('C3885E'))
                rom[at + jump + 1:at + jump + 3] = EN_START.to_bytes(2, 'little')
                for p, data in english.items():
                    bank = bytearray(self.extra_banks.get(p // 2, bytes(16384)))
                    bank[(p & 1) * 8192:(p & 1) * 8192 + 8192] = bytes(data).ljust(8192, b'\0')
                    self.extra_banks[p // 2] = bytes(bank)
                if 7 in self.extra_banks:
                    raise ValueError('bank 7 is taken: the story screens need it black')
                self.extra_banks[7] = bytes(16384)     # shadow screen, shown while a story picture is drawn
            self.page = bytes(rom)
            self.extra_banks[12] = self.page + bytes(8192)
            table = bytearray()
            for a, old, new in self.sites:
                table += bytes((len(new),)) + a.to_bytes(2, 'little') + new
            table.append(0)
            image = bytearray(self.extra_banks[CW_PAGE // 2])
            if any(image[0x1C00:0x1C00 + len(table)]):
                raise ValueError('page 80 table overlaps')
            image[0x1C00:0x1C00 + len(table)] = table
            self.extra_banks[CW_PAGE // 2] = bytes(image)
            self.sites = []

    def apply(self, snap):
        if self.fullgame:
            super().apply(snap)                         # first USR 24200, compressed entry checked
            ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
            text = b'"24200"'
            at = [i for i in range(len(ram) - 7) if ram[i:i + 7] == text]
            if len(at) != 2:
                raise ValueError('expected two USR 24200 statements, found %d' % len(at))
            import os
            if not os.environ.get('INFERNO_NO_REDIRECT'):     # bisection build: everything but the redirect
                ram[at[1]:at[1] + 7] = b'"15312"'       # the second USR: installer, then 24200
            snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:16384]), bytes(ram[16384:32768]), bytes(ram[32768:])
            return
        if snap.is128:
            raise ValueError('copier-window diagnostic expects original 48K Inferno')
        source = [0] * 16384 + list(snap.banks[5] + snap.banks[2] + snap.banks[0])
        ram = self.window.apply_memory(source)[16384:]
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:16384]), bytes(ram[16384:32768]), bytes(ram[32768:])


def copier_window_build(reference, folder, hooks=False, work=False, driver=False, level=None, fullgame=False, name=None, english=None, cheats=()):
    """Inferno_copier_window_diagnostic.nex (window only), with hooks Inferno_copier_window_m3_
    diagnostic.nex (capture hooks + window), with work Inferno_copier_window_m3b_diagnostic.nex (+ the
    8F95 work in the window's waits) + boot checks (NEXLOAD and foreign ROM3) + page-80/69 bytes."""
    from . import z80tonex, nextboot
    from .build import rom48
    from hashlib import md5
    reference, folder = Path(reference), Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    snapshot = reference / ((name + '.z80' if name.startswith('Inferno') else 'Inferno_%s.z80' % name) if name else 'Inferno%d.z80' % level if level else 'Inferno.z80')
    if fullgame:
        import subprocess, sys
        snapshot = folder / 'Inferno_bootstrap.z80'
        subprocess.run([sys.executable, '-c', 'from skoolkit.tap2sna import main; import sys; main(sys.argv[1:])',
                        str(reference / 'Inferno.tzx'), '--start', '24200', str(snapshot)], check=True, capture_output=True)
    work = work or driver
    hooks = hooks or work
    patch = CopierWindowSnapshotPatch(tape_blocks(reference / 'Inferno.tzx'), window_only=not hooks, work=work, driver=driver, fullgame=fullgame, english=english_pages(reference, english) if english else None, cheats=cheats)
    nex = folder / ('Inferno_full_game.nex' if fullgame else ('%s.nex' % name if name.startswith('Inferno') else 'Inferno_%s.nex' % name) if name else 'Inferno_level%d.nex' % level if level else 'Inferno_driver_diagnostic.nex' if driver else 'Inferno_copier_window_m3b_diagnostic.nex' if work else
                    'Inferno_copier_window_m3_diagnostic.nex' if hooks else 'Inferno_copier_window_diagnostic.nex')
    _, tail, data, _ = z80tonex.convert(str(snapshot), str(nex), quiet=True, patch=patch)
    if driver:                                  # tables sit in banks 48+: the loader must refuse a 1 MB machine
        image = bytearray(nex.read_bytes())
        image[8] = 1
        nex.write_bytes(image)
    checks = {}
    for name, foreign in [('Sinclair', None), ('foreign ROM3', bytes(v ^ 0xA5 for v in rom48()))]:
        checks[name] = nextboot.check(str(nex), str(snapshot), patch, (tail, tail + len(data)),
                                      nexload=True, sysrom=foreign)
    # Hook bytes as the game finds them AFTER the stub (it writes its register block into the alt ROM;
    # 3a's cap_in sat under it and every hook crashed on hardware, 2026-11-08).
    from skoolkit.snapshot import Snapshot
    alt = nextboot.boot(str(nex), Snapshot.get(str(snapshot)).pc, nexload=True)['alt'][1]
    want = patch.window.rom
    hit = ['%04X' % a for a in range(0x2000, 0x3D00) if want[a] != rom48()[a] and alt[a] != want[a]]
    checks['hook bytes after boot'] = (['%d hook bytes overwritten, first %s' % (len(hit), hit[:4])] if hit else [])
    raw = nex.read_bytes()
    if raw.find(patch.extra_banks[CW_PAGE // 2]) < 0:
        checks['page 80'] = ['window page not in the NEX']
    if raw.find(patch.page[0x3CB0 - 0x2000:0x3CB0 - 0x2000 + len(bytes.fromhex(load_profile()['hooks']['cwrom']))]) < 0:
        checks['alt ROM'] = ['window trampoline not in the NEX']
    if driver:
        missing = [b for b in (37, 38, 39, 40, 41, *range(48, 56), *range(64, 68)) if raw.find(patch.extra_banks[b]) < 0]
        if missing:
            checks['driver banks'] = ['not in the NEX: %s' % missing]
        if raw[8] != 1:
            checks['RAM required'] = ['header does not ask for the expanded machine']
        if patch.extra_banks[34][1] == 0:
            checks['tape descriptors'] = ['page 68 has no tape blocks']
    if work and raw.find(patch.extra_banks[69 // 2][8192:]) < 0:
        checks['page 69'] = ['work page not in the NEX']
    return {'boot_checks': checks, 'tail': [tail, tail + len(data)], 'sites': ['%04X' % a for a, o, n in patch.sites],
            'nex_md5': md5(raw).hexdigest(), 'cwhead_md5': md5(patch.window.head).hexdigest(),
            'scope': 'level-1 snapshot; %s, bank loader as the capture diagnostic; boot state checked in '
                     'software, the window itself only in the simulator; not a release'
                     % ('capture hooks (X, R, DMA map copy) + copier window + the 8F95 work in its waits (8F95 finishes)'
                        if work else 'capture hooks (X, R, DMA map copy) + copier window' if hooks else 'copier window only (8F92)')}




def main():
    ap = argparse.ArgumentParser(description=__doc__)
    action = ap.add_mutually_exclusive_group(required=True)
    action.add_argument('--copier-window-checks', type=Path)
    ap.add_argument('--every', type=int, default=1)
    ap.add_argument('--cw-x', type=Path, help='per-level capture X (JSON) for the accumulate-X runs')
    ap.add_argument('--cw-cache', type=Path, help='state cache prefix: one pickle per level, <prefix>.<level> (written if absent)')
    ap.add_argument('--cw-levels', help='copier-window checks: these levels only, e.g. 3,6')
    ap.add_argument('--cw-sample', type=int, default=1, help='copier-window checks: every Nth state (same per-state cases)')
    ap.add_argument('--cw-only', help='copier-window checks: just these states, e.g. 3:182,6:27 (rerun failures)')
    ap.add_argument('--jobs', type=int, default=1, help='copier-window checks: one process per level, this many at once')
    ap.add_argument('--cw-hooks', action='store_true', help='--copier-window-build with the capture hooks (milestone 3)')
    ap.add_argument('--cw-work', action='store_true', help='--copier-window-build with hooks + the 8F95 work in the window (3b)')
    ap.add_argument('--cw-english', type=Path, help='--copier-window-build --cw-full: translation JSON (kept with the reference files)')
    ap.add_argument('--cw-full', action='store_true', help='--copier-window-build: from the tape start (intro, all levels, ending)')
    ap.add_argument('--cw-cheats', default='', help='--copier-window-build --cw-full: cheats on, comma-separated: %s' % ', '.join(CHEATS))
    ap.add_argument('--cw-name', help='--copier-window-build: start from Inferno_NAME.z80 (e.g. outro)')
    ap.add_argument('--cw-level', type=int, help='--copier-window-build: start from level N (its recording snapshot, for hardware tests)')
    ap.add_argument('--cw-driver', action='store_true', help='--copier-window-build with the 8EF9 driver and its pages too (no display)')
    action.add_argument('--copier-window-build', type=Path)
    ap.add_argument('--quick', type=int, default=2000)
    ap.add_argument('--out', type=Path, default=Path('work/inferno'))
    ap.add_argument('--json', type=Path)
    a = ap.parse_args()
    if not (a.copier_window_build or a.copier_window_checks):
        ap.error('no check/build action selected')
    if a.copier_window_checks:
        xs = None
        if a.cw_x:
            xs = {k: (v['X'] if isinstance(v, dict) else v) for k, v in json.loads(a.cw_x.read_text()).items()}
        levels = tuple(a.cw_levels.split(',')) if a.cw_levels else ('1', '2', '3', '4', '5', '6')
        only = set(a.cw_only.split(',')) if a.cw_only else None
        if only and not a.cw_levels:
            levels = tuple(sorted({s.split(':')[0] for s in only}))
        if a.jobs > 1 and len(levels) > 1:
            passed = ['--quick', str(a.quick), '--cw-sample', str(a.cw_sample)]
            for flag, value in (('--cw-x', a.cw_x), ('--cw-cache', a.cw_cache), ('--cw-only', a.cw_only)):
                if value:
                    passed += [flag, str(value)]
            result = copier_window_parallel(a.copier_window_checks, levels, a.jobs, passed)
        else:
            result = copier_window_checks(a.copier_window_checks, levels=levels, stop=a.quick, every=a.every, xs=xs,
                                          cache=a.cw_cache, sample=a.cw_sample, only=only)
        if a.json:
            a.json.write_text(json.dumps(result, indent=2) + '\n')
        print(json.dumps(result))
        return int(bool(result['failures']))
    if a.copier_window_build:
        result = copier_window_build(a.copier_window_build, a.out, hooks=a.cw_hooks, work=a.cw_work, driver=a.cw_driver, level=a.cw_level, fullgame=a.cw_full, name=a.cw_name, english=a.cw_english, cheats=tuple(c for c in a.cw_cheats.split(',') if c))
        if a.json:
            a.json.write_text(json.dumps(result, indent=2) + '\n')
        print(json.dumps(result))
        return int(any(result['boot_checks'].values()))
    ap.error('no check/build action selected')
    return 2


if __name__ == '__main__':
    raise SystemExit(main())
