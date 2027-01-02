#!/usr/bin/env python3
"""Make and apply .nxc v1 files; the reference the Z80 loader (firmware/nexclash.asm) must match
byte for byte. See spec/NXC-FORMAT.md.

    nxc.py PATCH [GAME] [-o OUT] [--trainer NAME_OR_NUMBER ...] [--original] [--colours NAME]
                 (without GAME, -o finds the game beside the patch, as the loader does: by name, then by length and MD5)
    nxc.py make NEX GAME -o OUT [--zxdb ENTRY] [--title T] [--publisher "Ocean, 1986"] [--patch-by N] [--colours-by N]
                 [--fix-label TEXT] [--patch-version V] [--rom 0|1|2] [--highest-bank N] [--proof KEY=VALUE ...] [--proof-file F] [--colours NAME=NEX ...] [--language NAME=NEX ...]
    nxc.py make NEX TAPE --start START.z80 -o OUT [--tape-bank N ...] [--tape-map BLOCK=STEPS ...] [--residual-max N] [as above]
    nxc.py tape-maps TAPE --start START.z80 [--also TAPE ...]   (byte maps a tape's loader decodes with)
    nxc.py add-dump PATCH KNOWN_GAME NEW_DUMP -o OUT [--file NAME] [--zxdb ENTRY] [--title TITLE]   (also add-target)
    nxc.py import-pok PATCH POK GAME -o OUT [--publisher "Ocean, 1986"] [--only "Name,Name"] [--top-bank 0-7]
    nxc.py credit PATCH GAME -o OUT [--patch-by NAME] [--colours-by NAME]
    nxc.py version PATCH GAME VERSION -o OUT   (the patch's own version, such as 1.0, shown as v1.0; '' removes it)
    nxc.py help PATCH GAME -o OUT --line KEY=TEXT ...   (the menu's help: fix, colours, language, trainer_N, toggle_N)
    nxc.py reject PATCH GAME -o OUT --dump DUMP=MESSAGE ... [--clear]   (REJ1: dumps known not to work, and why)
    nxc.py set PATCH GAME FIELD VALUE -o OUT   (one INF1 or PRF1 field, such as notes, enhanced_N, changes, tested, pace; '' removes it)
    nxc.py handoff-bas -o NXCHAND.BAS

Applying writes a .nex that carries its menu: it shows the menu when it starts, with any choices given here already on,
and applies what is chosen then. --bare writes one without it, with the choices given here fixed in it.

Applying, listing, adding a target, importing cheats and crediting need only Python 3's standard library. Making a
patch, or anything else that compresses, needs the zx0 compressor: set NXC_ZX0_DIR to its folder.
"""
import hashlib, os, re, struct, subprocess, sys, tempfile, zlib
HERE = os.path.dirname(os.path.abspath(__file__))
ZX0_DIR = os.environ.get('NXC_ZX0_DIR', os.path.join(HERE, 'zx0bin'))
MAGIC = b'NXC1'; ORDER = [5, 2, 0, 1, 3, 4, 6, 7] + list(range(8, 112)); BANK = 16384; DROP = 256
HEADER = 38; NONCE_AT = 6; CHECK_AT = 22; CHECK_SIZE = 16; MASTER_SIZE = 16
WRAP_CHECK = b'NXC1-KEY'; WRAP_SIZE = 24; TARGET_FIXED = 30; KEY_ROUNDS = 16
KIND_Z80 = 1; KIND_SNA = 2; KIND_TAP = 3; KIND_TZX = 4
KIND_NAMES = {KIND_Z80: 'z80', KIND_SNA: 'sna', KIND_TAP: 'tap', KIND_TZX: 'tzx'}
SNAPSHOT_KINDS = (KIND_Z80, KIND_SNA); TAPE_KINDS = (KIND_TAP, KIND_TZX)
LOADER_LEVEL = 3                                   # this tool does all there is; the Z80 loader is level 2
DOT_LEVEL = 2                                      # the level of that loader, firmware/nexclash.asm
SNA_ALONE = 'with a .sna as its only snapshot, the loader on the Next would refuse this patch, its tapes too: add a .z80 before it, or add it with add-dump --pc-only'
OPT_TAPE = 1; OPT_TAPE_SET = 2; OPT_RULES = 4; OPT_TAPE_MAPS = 8   # OPT1 byte 1: what a patch needs besides its level
LOADER_FLAGS = OPT_TAPE | OPT_TAPE_SET | OPT_RULES | OPT_TAPE_MAPS   # this tool reads tapes and sets of them, keeps to OPR1, and reads byte maps
MAP_XOR = 1; MAP_ADD = 2; MAP_ROTATE = 3; MAP_STEPS_MAX = 8      # a byte map's steps: XOR, ADD, rotate left; at most 8 of them
MAP_NAMES = {MAP_XOR: 'xor', MAP_ADD: 'add', MAP_ROTATE: 'rol'}
KIND_SET = 0x80; SET_FILES_MAX = 8; FILE_SHIFT = 12; BLOCK_MASK = 0x03FF   # a target of several tape files; a copy's file index, above its block
FIX_ONLY = 'that cheat needs the colour clash fix: it POKEs a bank the game itself does not have'
TAPE_TAG = b'TAP1'; TAPE_TABLE_MAX = 24576; RESIDUAL_MAX = 8192; TAPE_BLOCKS_MAX = 1024   # a tape table, and the data blocks it may name
START_SIZE = 55; COPY_SIZE = 10; TAPE_FIXED = 2; MIN_RUN = 16        # a .z80 v2 header; one copy; a TAP1's clear head
SCREEN_SIZES = ((1, 49152), (2, 6912), (4, 12288), (8, 12288), (16, 12288)); SCREEN_MAX = 92928; SCREEN_CHUNK = BANK
TARGETS_MAX = 32; FILE_NAME_MAX = 127
SITE_TABLE_MAX = 24576  # what a Next loader holds: three 8K pages
TRAINER_NAME_MAX = 25; TRAINER_POKES_MAX = 255; TRAINERS_SHOWN = 8; POKES_HELD = 128
SET_NAME_MAX = 25; SETS_MAX = 256
SET_TAG = b'SET2'; SET_STREAM = b'SEB'; SET_CRC_INDEX = 255   # a set's streams: tag SEB and its index; index its bank, or 255 for its CRC
BITMAP = BANK // 8; SET_CHUNK_MAX = BITMAP + BANK; SET_CHUNK_HEAD = 3   # a bank's chunk: a bit for each byte, then the bytes whose bits are set
KIND_COLOURS = 1; KIND_LANGUAGE = 2; KIND_TOGGLE = 3; KIND_TOGGLE_LOGIC = 4; TOGGLES_MAX = 5; TOGGLES_OLD = 4   # as many as a loader before 26.12.31 offers
KIND_NAMES_SET = {KIND_COLOURS: 'colours', KIND_LANGUAGE: 'language', KIND_TOGGLE: 'toggle', KIND_TOGGLE_LOGIC: 'toggle'}
TOGGLE_KINDS = (KIND_TOGGLE, KIND_TOGGLE_LOGIC)
BASE_SPRITE = 1; BASE_PLAIN = 2                    # the sprite build; the plain game, reserved
SET_FIXED = 5; SET_CRC = 4
BIG_TAG = b'SET3'; BIG_CARRIER_INDEX = 254; BIG_TABLE_INDEX = 253   # an option with a memory need and banks of its own; its streams for the carrier's CRC and its table
BIG_KINDS = (KIND_COLOURS, KIND_LANGUAGE); NEXT_1MB = 47; NEXT_2MB = 111   # what a SET3 may be, in this version; the highest 16K bank of each Next
NEEDS_HELP = 'Needs a 2MB Next'                     # the help a reader shows on the line of an option the machine has too little memory for
TEXT_READ = 252; CREDIT_NAME = 32  # what a loader reads of INF1, and keeps of a name
FIX_LABEL = 'Colour clash fix'; FIX_LABEL_MAX = 25; COLOURS_LABEL = 'Enhanced colours'; COLOURS_LABEL_MAX = 16; MENU_KEYS = ('publisher', 'patch_by', 'colours_by', 'fix_label', 'main_line', 'colours_label', 'version', 'game_language_name', 'build_screen', 'colours_on', 'stock_graphics', 'toggle_on_1', 'toggle_on_2', 'toggle_on_3', 'toggle_on_4', 'mark')   # the main line's name without INF1's fix_label
VERSION_MAX = 8; DESC_FIXED = 1; DESC_VERSION = 2; DESC_RULES = 4; DESC_LANG = 8   # INF1's version, shown as v and it; the description's flags
LANGUAGE_NAME_MAX = 12   # INF1's game_language_name: the Language line's value with no language set chosen, as a set's name is cut
RULES_TAG = b'OPR1'; RULES_MAX = 32; RULE_SIZE = 5; RULE_EXCLUDES = 1; RULE_NEEDS = 2; RULE_MENU_ONLY = 0x80   # OPR1: which options go together
RULE_WORDS = {RULE_EXCLUDES: 'excludes', RULE_NEEDS: 'needs', RULE_NEEDS | RULE_MENU_ONLY: 'implies', RULE_EXCLUDES | RULE_MENU_ONLY: 'excludes (menu only)'}
NO_CAP = 255; OLD_HOLD = 2; STATES_MAX = 65536   # the description's N with OPR1; what a loader before 26.12.31 lets be on at once in a patch without OPR1; the most menu states a writer goes through
CREDIT = "Built with NexClash by Dean Woodyatt (Bleugh.biz, bleughb/nexclash, GPL-3.0-or-later)"
PROOF_KEYS = ('replay', 'replay_when', 'emulator', 'emulator_when', 'hardware', 'hardware_when', 'coverage', 'coverage_when',
              'display_samples', 'display_exact', 'display_misses', 'display_approved', 'display_model', 'display_when',
              'timing', 'timing_when', 'pace', 'pace_measured', 'pace_where', 'pace_when', 'logic')

class Wrong(ValueError):
    """The file cannot be applied to this snapshot."""

def absorb(state, data):
    """The one mixing step. state: [s, i, j]."""
    s, i, j = state
    for b in data:
        i = (i + 1) & 255; j = (j + s[i] + b) & 255; s[i], s[j] = s[j], s[i]
    state[1], state[2] = i, j

class Stream:
    """An RC4-style state and the streams made from it. The base is keyed by dump_state or key_state. Each use has its
    own tag and index absorbed into a copy of the base, so a loader can skip a block it does not know."""
    def __init__(self, base):
        self.base = base
    def start(self, tag, index=0):
        """A copy of the base with tag and index absorbed: [s, i, j]."""
        st = [list(self.base[0]), self.base[1], self.base[2]]
        absorb(st, tag + bytes((index,)))
        return st
    @staticmethod
    def output(st, data):
        """data XORed with the state's next output bytes."""
        s, i, j = st; out = bytearray(len(data))
        for n, b in enumerate(data):
            i = (i + 1) & 255; j = (j + s[i]) & 255; s[i], s[j] = s[j], s[i]
            out[n] = b ^ s[(s[i] + s[j]) & 255]
        st[1], st[2] = i, j
        return bytes(out)
    def block(self, tag, index=0):
        """The xor function for one use: tag and index absorbed, 256 bytes dropped."""
        st = self.start(tag, index)
        self.output(st, bytes(DROP))
        return lambda data: self.output(st, data)

def fresh_state():
    return [list(range(256)), 0, 0]

def dump_state(nonce, game):
    """Keyed by one whole dump: nonce, the file (a set's files in order), nonce."""
    st = fresh_state(); absorb(st, nonce + keyed_bytes(game) + nonce)
    return Stream(st)

def key_state(nonce, master):
    """Keyed by the patch's master key: nonce, key, nonce, 16 times. One pass of 48 bytes would leave about 173 of the
    256 entries at their starting values, measured; 8 passes reach what a random permutation shows, and 16 is double that."""
    st = fresh_state(); absorb(st, (nonce + master + nonce) * KEY_ROUNDS)
    return Stream(st)

def check_value(f, st):
    """The file's keyed check: all of it but the check field, absorbed after CHK1 and index 0 under the master state."""
    s = st.start(b'CHK1')
    absorb(s, f[:CHECK_AT]); absorb(s, f[HEADER:])
    Stream.output(s, bytes(DROP))
    return Stream.output(s, bytes(CHECK_SIZE))

def zx0(data):
    if not os.path.exists(os.path.join(ZX0_DIR, 'zx0.exe' if os.name == 'nt' else 'zx0')):
        raise Wrong('making a patch needs the zx0 compressor: set NXC_ZX0_DIR to its folder')
    with tempfile.TemporaryDirectory() as d:
        a, b = os.path.join(d, 'i'), os.path.join(d, 'o')
        open(a, 'wb').write(data)
        subprocess.run([os.path.join(ZX0_DIR, 'zx0.exe' if os.name == 'nt' else 'zx0'), '-f', a, b], check=True, capture_output=True)
        return open(b, 'rb').read()

def unzx0(src, limit=BANK):
    """Decode a ZX0 (version 2) stream, as firmware/nexclash.asm does, with the same checks: at most limit bytes
    out, no copy from before the start of the output, no read past the input, and the input used up exactly."""
    out = bytearray(); i = 0; a = 0x80; last = 1
    def byte():
        nonlocal i
        if i >= len(src): raise Wrong('compressed block is damaged')
        i += 1
        return src[i - 1]
    def bit():
        nonlocal a
        carry = a >> 7; a = a << 1 & 255
        if a == 0:
            b = byte(); carry = b >> 7; a = (b << 1 | 1) & 255
        return carry
    def elias(n=1):
        while not bit():
            n = n << 1 | bit()
            if n > 0xFFFF: raise Wrong('compressed block is damaged')
        return n
    def copy(n):
        if last > len(out) or len(out) + n > limit: raise Wrong('compressed block is damaged')
        for _ in range(n): out.append(out[-last])
    while True:
        n = elias()                                 # literals
        if len(out) + n > limit or i + n > len(src): raise Wrong('compressed block is damaged')
        out += src[i:i + n]; i += n
        if not bit():
            copy(elias())                           # the last offset again
            if not bit(): continue
        while True:                                 # a new offset
            c = 0xFE
            while not bit():
                c = (c << 1 | bit()) & 255
            c = (c + 1) & 255
            if c == 0:
                if i != len(src): raise Wrong('compressed block is damaged')
                return bytes(out)
            low = byte(); last = 0x10000 - (0x8000 | c >> 1 << 8 | (c & 1) << 7 | low >> 1)
            n = (1 if low & 1 else elias(1 << 1 | bit())) + 1
            if n > 0xFFFF: raise Wrong('compressed block is damaged')
            copy(n)
            if not bit(): break

def sna_places(data):
    """(is128, 7FFD, {bank: its offsets in the file}) of a .sna: 27 bytes of registers, then 48K as banks 5, 2 and the one
    paged at 0xC000. A 128K file adds PC, 7FFD and a TR-DOS byte, then the banks in rising order other than 5, 2 and the
    paged one. A paged bank 5 or 2 is in the file twice, which is why there are two 128K lengths."""
    if len(data) == 27 + 3 * BANK:
        return False, 0, {5: [27], 2: [27 + BANK], 0: [27 + 2 * BANK]}
    if len(data) not in (131103, 147487): raise ValueError('a .sna is 49179, 131103 or 147487 bytes, not %d' % len(data))
    port = data[27 + 3 * BANK + 2]; top = port & 7; places = {5: [27], 2: [27 + BANK]}
    places.setdefault(top, []).append(27 + 2 * BANK)
    rest = [b for b in range(8) if b not in (2, 5, top)]
    if 27 + 3 * BANK + 4 + len(rest) * BANK != len(data): raise ValueError('a .sna of this length cannot page bank %d' % top)
    for n, b in enumerate(rest): places[b] = [27 + 3 * BANK + 4 + n * BANK]
    return True, port, places

def unpack_z80(src):
    """A .z80's packing: ED ED n v is n copies of v (n may be 0); an ED with fewer than three bytes after it in the
    stream, or not followed by ED, is itself."""
    out = bytearray(); i = 0; n = len(src)
    while i < n:
        if src[i] == 0xED and i + 3 < n and src[i + 1] == 0xED:
            out += bytes((src[i + 3],)) * src[i + 2]; i += 4
        else:
            out.append(src[i]); i += 1
    return bytes(out)

class Z80Snapshot:
    """A .z80 snapshot, as the spec's "Snapshots" reads it: version 1 (48K, one stream from offset 30), version 2 (an
    extended header of 23) or 3 (any other length), packed or not; banks 0 to 7 of a 128K game, or 5, 2 and 0 of a 48K
    one. Gives the same banks, version, is128 and port7ffd as the reader in Dean Woodyatt's NexClash
    (bleughb/nexclash, nexclash/z80tonex.py), which this replaces so that applying a patch needs no NexClash checkout;
    tests/test_snapshot_reader.py compares the two where NexClash is at hand."""
    def __init__(self, data):
        if isinstance(data, (str, os.PathLike)):
            with open(data, 'rb') as g: data = g.read()
        data = bytes(data)
        if len(data) < 30: raise ValueError('a .z80 is at least 30 bytes')
        h = data[:30]
        self.a, self.f, self.bc, self.hl = h[0], h[1], h[2] | h[3] << 8, h[4] | h[5] << 8
        pc = h[6] | h[7] << 8; self.sp = h[8] | h[9] << 8; self.i = h[10]
        flags12 = h[12] if h[12] != 255 else 1
        self.r = (h[11] & 0x7F) | (flags12 & 1) << 7; self.border = flags12 >> 1 & 7
        self.de, self.bc_, self.de_, self.hl_ = (h[13] | h[14] << 8, h[15] | h[16] << 8, h[17] | h[18] << 8, h[19] | h[20] << 8)
        self.a_, self.f_, self.iy, self.ix = h[21], h[22], h[23] | h[24] << 8, h[25] | h[26] << 8
        self.iff1, self.iff2, self.im = int(h[27] != 0), int(h[28] != 0), h[29] & 3
        self.is128 = False; self.port7ffd = 0; self.port1ffd = 0; self.ay_regs = [0] * 16; self.ay_last = 0; self.banks = {}
        if pc != 0:
            self.version = 1; self.pc = pc; body = data[30:]
            if flags12 & 0x20:
                if body.endswith(b'\x00\xED\xED\x00'): body = body[:-4]
                body = unpack_z80(body)
            if len(body) < 3 * BANK: raise ValueError('48K block is too short (%d bytes)' % len(body))
            self.banks = {5: body[:BANK], 2: body[BANK:2 * BANK], 0: body[2 * BANK:3 * BANK]}
            return
        if len(data) < 32: raise ValueError('the extended header is cut off')
        ext_len = data[30] | data[31] << 8; ext = data[32:32 + ext_len]
        if len(ext) < 23: raise ValueError('the extended header is cut off')
        self.version = 2 if ext_len == 23 else 3; self.pc = ext[0] | ext[1] << 8; hw = ext[2]
        self.is128 = hw in ((3, 4, 7, 9, 12, 13) if self.version == 2 else (4, 5, 6, 7, 9, 12, 13))
        if self.version == 3 and hw in (7, 12, 13) and ext_len >= 55: self.port1ffd = ext[54]
        if self.is128: self.port7ffd = ext[3]; self.ay_last = ext[6]; self.ay_regs = list(ext[7:23])
        j = 32 + ext_len
        while j < len(data):
            if j + 3 > len(data): raise ValueError('a page header is cut off')
            size = data[j] | data[j + 1] << 8; page = data[j + 2]; j += 3
            if size == 0xFFFF: block = data[j:j + BANK]; j += BANK
            else: block = unpack_z80(data[j:j + size]); j += size
            if len(block) != BANK: raise ValueError('page %d decompressed to %d bytes' % (page, len(block)))
            if self.is128:
                if 3 <= page <= 10: self.banks[page - 3] = block
            else:
                bank = {8: 5, 4: 2, 5: 0}.get(page)
                if bank is not None: self.banks[bank] = block
        missing = [b for b in (range(8) if self.is128 else (5, 2, 0)) if b not in self.banks]
        if missing: raise ValueError('snapshot is missing RAM banks %s' % missing)

class SnaSnapshot:
    """The banks of a .sna, with the same attributes as Z80Snapshot."""
    version = 0
    def __init__(self, data):
        self.is128, self.port7ffd, places = sna_places(data)
        self.banks = {b: data[at[0]:at[0] + BANK] for b, at in places.items()}

class FileSet(tuple):
    """A tape target of several files, in order: their bytes, with .kinds (each KIND_TAP or KIND_TZX). A single file is bytes."""
    def __new__(cls, files, kinds):
        self = super().__new__(cls, [bytes(x) for x in files]); self.kinds = tuple(kinds)
        if not 2 <= len(self) <= SET_FILES_MAX or len(self.kinds) != len(self) or any(k not in TAPE_KINDS for k in self.kinds):
            raise Wrong('a set of files is 2 to %d tapes, .tap or .tzx' % SET_FILES_MAX)
        return self

def files_of(game, kind=None):
    """[(bytes, kind)] of a game: one file, or each of a FileSet."""
    if isinstance(game, FileSet): return list(zip(game, game.kinds))
    return [(game, kind)]

def keyed_bytes(game):
    """What dump_base absorbs between the nonces: the file, or a set's files one after another, in order."""
    return b''.join(game) if isinstance(game, FileSet) else game

def kind_of_name(name):
    ext = os.path.splitext(name)[1].lower()
    for kind, n in KIND_NAMES.items():
        if ext == '.' + n: return kind
    raise Wrong('%s: a game file is .z80, .sna, .tap or .tzx' % name)

def snapshot_of(game, kind):
    """The snapshot object for a dump's bytes, of the kind its target entry names."""
    try:
        if kind == KIND_SNA: return SnaSnapshot(game)
        return Z80Snapshot(game)
    except (ValueError, IndexError) as e:
        raise Wrong('the game file is damaged: %s' % e)

def snapshot_banks(path):
    with open(path, 'rb') as g:
        return {k: bytes(v) for k, v in snapshot_of(g.read(), kind_of_name(path)).banks.items()}

# ---------------------------------------------------------------- tapes

# The TZX blocks a tape target may hold. A data block: (its head, where in the head its length is, the length's size); its
# bytes follow the head. Any other: (its head, where a count is or None, the count's size, bytes per count), skipped.
TZX_DATA = {0x10: (4, 2, 2), 0x11: (18, 15, 3), 0x14: (10, 7, 3)}
TZX_SKIP = {0x12: (4, None, 0, 0), 0x13: (1, 0, 1, 2), 0x15: (8, 5, 3, 1), 0x18: (4, 0, 4, 1), 0x19: (4, 0, 4, 1),
            0x20: (2, None, 0, 0), 0x21: (1, 0, 1, 1), 0x22: (0, None, 0, 0), 0x23: (2, None, 0, 0), 0x24: (2, None, 0, 0),
            0x25: (0, None, 0, 0), 0x26: (2, 0, 2, 2), 0x27: (0, None, 0, 0), 0x28: (2, 0, 2, 1), 0x2A: (4, 0, 4, 1),
            0x2B: (4, 0, 4, 1), 0x30: (1, 0, 1, 1), 0x31: (2, 1, 1, 1), 0x32: (2, 0, 2, 1), 0x33: (1, 0, 1, 3),
            0x35: (20, 16, 4, 1), 0x5A: (9, None, 0, 0)}
TZX_MAGIC = b'ZXTape!\x1a'

def tape_blocks(tape, kind, limit=None):
    """[(where its bytes start in the file, how many)] for a tape's data blocks, in the order the file stores them, or Wrong.
    A .tap's blocks are all data blocks, empty ones too, each 2 bytes of length then its bytes. A .tzx is TZX_MAGIC, major
    version 1, any minor, then blocks: 0x10, 0x11 and 0x14 are data, the other IDs in TZX_SKIP are skipped, any other ID is
    refused. A block's bytes are as stored: on a standard block the flag byte first and the checksum last. limit: stop once
    that many data blocks are found."""
    out = []; i = 0; end = len(tape)
    def take(at, size):
        if at + size > end: raise Wrong('the tape is damaged: a block runs past its end')
        return int.from_bytes(tape[at:at + size], 'little')
    if kind == KIND_TAP:
        while i < end and (limit is None or len(out) < limit):
            n = take(i, 2); i += 2
            if i + n > end: raise Wrong('the tape is damaged: a block runs past its end')
            out.append((i, n)); i += n
        return out
    if kind != KIND_TZX: raise Wrong('that is not a tape')
    if end < 10 or tape[:8] != TZX_MAGIC or tape[8] != 1: raise Wrong('the tape is not a TZX file of major version 1')
    i = 10
    while i < end and (limit is None or len(out) < limit):
        bid = tape[i]; i += 1
        if bid in TZX_DATA:
            head, at, size = TZX_DATA[bid]
            n = take(i + at, size)
            if i + head + n > end: raise Wrong('the tape is damaged: a block runs past its end')
            out.append((i + head, n)); i += head + n
        elif bid in TZX_SKIP:
            head, at, size, unit = TZX_SKIP[bid]
            n = 0 if at is None else take(i + at, size) * unit
            if i + head + n > end: raise Wrong('the tape is damaged: a block runs past its end')
            i += head + n
        else:
            raise Wrong('the tape has a TZX block of ID 0x%02X, which a tape target cannot hold' % bid)
    return out

def machine_banks(is128):
    return list(range(8)) if is128 else [5, 2, 0]

def start_header(start):
    """The 55-byte .z80 version 2 header TAP1 carries, from a .z80 of the state the build starts from: its registers, IM,
    border, machine (hardware mode 0 for 48K or 3 for 128K), 7FFD and AY registers, and nothing else."""
    snap = snapshot_of(start, KIND_Z80)
    head = bytearray(start[:30]); head[12] = (1 if head[12] == 255 else head[12]) & ~0x20 & 255
    ext = bytearray(23)
    if snap.version == 1:
        ext[0:2] = start[6:8]
    else:
        ext[:] = start[32:55]; ext[4] = 0; ext[5] &= 4
        if not snap.is128: ext[3] = ext[5] = ext[6] = 0; ext[7:23] = bytes(16)
    head[6:8] = b'\0\0'; ext[2] = 3 if snap.is128 else 0
    return bytes(head) + struct.pack('<H', 23) + bytes(ext)

def start_snapshot(header, banks, pokes=()):
    """The .z80 a loader writes for a tape target with the clash fix off: the start header, then the machine's banks as
    whole pages, with the POKEs in place."""
    is128 = header[34] == 3; out = bytearray(header)
    for b, o, v in pokes:
        if b not in machine_banks(is128): raise Wrong(FIX_ONLY)
    pages = ((3 + b, b) for b in range(8)) if is128 else ((8, 5), (4, 2), (5, 0))
    for page, b in pages:
        data = bytearray(banks[b])
        for pb, o, v in pokes:
            if pb == b: data[o] = v
        out += b'\xff\xff' + bytes((page,)) + data
    return bytes(out)

# The plain .nex: the clash fix off for a tape target whose TAP1 makes banks above 7. The start state's banks and the
# extra banks as TAP1 makes them, and in a spare bank a start-up stub, firmware/plain_stub.asm, the same for every game,
# with the start state's .z80 header after it. The stub sets the Next up as the original machine and builds a tail in the
# start state's memory that pages the ROM and the start's bank in, restores every register and jumps to its PC. As
# nexclash's z80tonex.py does for a .z80; nothing of a game is in it.
PLAIN_STUB = bytes.fromhex(
    'f331fedfed9107003e0acd58c1e6efed920a3e06cd58c1e6efed9206afd3e33e05cd58c1e6fbed9205ed911500013b12afed79ed91c0003a'
    '22c2fe03201c2127c2160001fdffed5106bf7eed792314cb6228f03a26c206ffed7921005b06587eb720082310f911005b18082a08c21198'
    'ff19ebd52177c1015800edb0dde1dde5e111360019dd7501dd74023a23c24fe6100f0f473a22c2fe032803013004dd7037dd71393e08cd58'
    'c1e6305f3a1dc20f0fe601b35f3a22c2fe031693200816a3cb692002cbfbdd733bdd723d3a0cc2feff20023e015f0fe607dd773f3a0ac2dd'
    '77413a1dc2e6035f16002161c1197edd771ddde5e101420009eb3a0bc2e67f4f3a0cc2feff20023e010fe680b14f2165c10612c57e23e521'
    '00c2856f7e1213e1c110f079d604e67f4779e680b01312133a01c212133a00c2122a08c2dd7530dd74313a1bc2b728023efbdd77322a20c2'
    'dd7534dd7435dde9013b24ed7904ed78c946565e5e0f10111213141615191a171802030d0e0405310000f101fd1fed79f1067fed79f1ed92'
    '08f1ed9203f1d3fef1ed47ed56c1d1e1d9f108dde1fde1c1d1e1f1ed4ff131000000c3000000000000000000000000000000000000000000'
    '000000000000000000000000000000')
PLAIN_STUB_BANK = 10; PLAIN_STUB_ORG = 0xC000; PLAIN_STUB_SP = 0xDFFE; PLAIN_STUB_HEAD = 0x200
PLAIN_TAIL_LEN = 88; PLAIN_TAIL_GAP = 16   # the tail's length, and its gap below the start's SP when 0x5B00 is taken
PLAIN_NEX_ORDER = [5, 2, 0, 1, 3, 4, 6, 7] + list(range(8, 112))

def plain_tail_at(header, bank5):
    """Where the stub builds its tail, from the start's header and bank 5 as the game starts: 0x5B00 if the
    PLAIN_TAIL_LEN bytes there are all zero, else PLAIN_TAIL_GAP bytes below the start's SP. Wrong if that is below
    0x5B00 or the tail would pass 0xBFFF, where the start's own bank 0xC000 takes the stub's away."""
    if not any(bank5[0x1B00:0x1B00 + PLAIN_TAIL_LEN]): return 0x5B00
    at = (header[8] | header[9] << 8) - PLAIN_TAIL_LEN - PLAIN_TAIL_GAP
    if 0x5B00 <= at and at + PLAIN_TAIL_LEN <= 0xC000: return at
    raise Wrong('the start state has no place for the plain .nex\'s start-up tail: neither 0x5B00 nor below its SP')

def plain_room(header, banks, pokes=()):
    """Whether the start leaves the plain .nex's tail a place (plain_tail_at), with the POKEs in bank 5."""
    five = bytearray(banks[5])
    for b, o, v in pokes:
        if b == 5: five[o] = v
    try: plain_tail_at(header, five)
    except Wrong: return False
    return True

def plain_nex(header, banks, pokes=(), top=NEXT_2MB):
    """The plain .nex for a tape start: header, the start's machine banks and every other bank of banks (the extra banks,
    as TAP1 makes them), with the POKEs in place, each in one of them, and the stub's bank: PLAIN_STUB_BANK, or the lowest
    bank from 8 that banks does not use if that one is taken. top: the highest bank it may list, OPT1 byte 2. Wrong if
    the tail has no place, or the stub no bank up to top."""
    for b, o, v in pokes:
        if b not in banks: raise Wrong(FIX_ONLY)
    if max(banks) > top: raise Wrong('the options block says less memory than the tape table makes')
    out = {b: bytearray(banks[b]) for b in banks}
    for b, o, v in pokes: out[b][o] = v
    stub_bank = PLAIN_STUB_BANK if PLAIN_STUB_BANK not in out else next((b for b in range(8, 112) if b not in out), 112)
    if stub_bank > top: raise Wrong('the plain .nex has no spare bank for its start-up stub within the patch\'s memory')
    plain_tail_at(header, out[5])
    out[stub_bank] = PLAIN_STUB + bytes(PLAIN_STUB_HEAD - len(PLAIN_STUB)) + bytes(header)
    border = 1 if header[12] == 255 else header[12]
    head = bytearray(512); head[0:8] = b'NextV1.2'
    head[8] = 1 if max(out) > NEXT_1MB else 0; head[9] = len(out); head[11] = border >> 1 & 7
    head[12:14] = struct.pack('<H', PLAIN_STUB_SP); head[14:16] = struct.pack('<H', PLAIN_STUB_ORG)
    for b in out: head[18 + b] = 1
    head[135:138] = bytes((3, 0, 0)); head[139] = stub_bank
    body = bytearray(head)
    for b in PLAIN_NEX_ORDER:
        if b in out: body += bytes(out[b]) + bytes(16384 - len(out[b]))
    return bytes(body)

def tape_table(header, crc, copies, sites, maps=()):
    """A TAP1 table's plain bytes. copies: (block, source offset, length, bank, offset); sites: (bank, offset, bytes);
    maps: (copy number, steps), each step (op, value), after the sites only if there are any."""
    out = bytearray(header) + struct.pack('<IH', crc, len(copies))
    for k, s, n, b, o in copies: out += struct.pack('<H', k) + s.to_bytes(3, 'little') + struct.pack('<HBH', n, b, o)
    out += struct.pack('<H', len(sites))
    for b, o, d in sites: out += struct.pack('<BHH', b, o, len(d)) + d
    if maps:
        out += struct.pack('<H', len(maps))
        for c, steps in maps: out += struct.pack('<HB', c, len(steps)) + b''.join(bytes(s) for s in steps)
    return bytes(out)

def check_steps(steps):
    """A byte map's steps, or Wrong: 1 to MAP_STEPS_MAX of them, each XOR or ADD of any value, or a rotation left by 1 to 7."""
    steps = tuple((int(op), int(v)) for op, v in steps)
    if not 1 <= len(steps) <= MAP_STEPS_MAX: raise Wrong('a byte map has 1 to %d steps' % MAP_STEPS_MAX)
    for op, v in steps:
        if op not in MAP_NAMES or not 0 <= v <= 255 or (op == MAP_ROTATE and not 1 <= v <= 7): raise Wrong('a byte map has a step that cannot be')
    return steps

def map_byte(steps, v):
    """One byte through a map's steps, in order."""
    for op, x in steps:
        if op == MAP_XOR: v ^= x
        elif op == MAP_ADD: v = (v + x) & 255
        else: v = ((v << x) | (v >> (8 - x))) & 255
    return v

def map_bytes(steps, data):
    """Bytes through a map."""
    return bytes(data).translate(bytes(map_byte(steps, v) for v in range(256)))

def steps_text(steps):
    """A map's steps as the command line takes them: xor:C1,add:11,xor:92."""
    return ','.join('%s:%02X' % (MAP_NAMES[op], v) for op, v in steps)

def parse_steps(text):
    """steps_text's inverse, or Wrong. Values are hexadecimal; a rotation's may be 1 to 7."""
    names = {v: k for k, v in MAP_NAMES.items()}; out = []
    for part in text.split(','):
        name, _, value = part.strip().partition(':')
        try:
            out.append((names[name.strip().lower()], int(value, 16)))
        except (KeyError, ValueError):
            raise Wrong('a byte map is steps such as xor:C1,add:11, not %r' % text)
    return check_steps(out)

def parse_tape_map(text):
    """A --tape-map argument, BLOCK=STEPS or FILE:BLOCK=STEPS (FILE from 0 in a set): (its block field, its steps), or Wrong."""
    where, _, steps = text.partition('=')
    f_, _, b_ = where.rpartition(':')
    try:
        fi, kb = int(f_ or '0', 0), int(b_, 0)
    except ValueError:
        raise Wrong('a tape map is BLOCK=STEPS or FILE:BLOCK=STEPS, not %r' % text)
    if not 0 <= fi < SET_FILES_MAX or not 0 <= kb < TAPE_BLOCKS_MAX: raise Wrong('a tape map names a block a table cannot')
    return fi << FILE_SHIFT | kb, parse_steps(steps)

def parse_tape_table(table, blocks):
    """A TAP1 table's parts, or Wrong: every rule of the format checked against the tape's data blocks. blocks: a list of
    them, or (tape, kind) to walk it only as far as the highest data block a copy names, as a reader does."""
    if len(table) < START_SIZE + 8: raise Wrong('a tape table is damaged')
    header = table[:START_SIZE]
    if header[6:8] != b'\0\0' or header[30:32] != b'\x17\0' or header[34] not in (0, 3): raise Wrong('a tape table is damaged')
    crc, count = struct.unpack_from('<IH', table, START_SIZE); i = START_SIZE + 6; copies = []; last = (-1, 0)
    if isinstance(blocks, tuple):                     # (tape, kind) or (FileSet, kind): walk each file as far as needed
        files = files_of(*blocks)
        named = [struct.unpack_from('<H', table, i + COPY_SIZE * n)[0] for n in range(count) if i + COPY_SIZE * (n + 1) <= len(table)]
        blocks = []; last_file = max([k >> FILE_SHIFT for k in named], default=0)
        for fi, (tape, kind) in enumerate(files):
            if fi < last_file:                        # a file before the last one named: walked to its end
                blocks.append(tape_blocks(tape, kind))
                if len(blocks[-1]) > TAPE_BLOCKS_MAX: raise Wrong('a tape of a set has more data blocks than a reader walks')
                continue
            mine = [k & BLOCK_MASK for k in named if k >> FILE_SHIFT == fi]
            blocks.append(tape_blocks(tape, kind, min(max(mine, default=-1), TAPE_BLOCKS_MAX - 1) + 1))
    elif blocks and not isinstance(blocks[0], list):
        blocks = [blocks]                             # one file's blocks
    def ordered(b, o, n):
        nonlocal last
        if b >= 112 or n < 1 or o + n > BANK: raise Wrong('a tape table is out of range')
        here = ORDER.index(b)
        if here < last[0] or (here == last[0] and o < last[1]): raise Wrong('a tape table is out of order')
        last = (here, o + n)
    for _ in range(count):
        if i + COPY_SIZE > len(table): raise Wrong('a tape table is damaged')
        k = struct.unpack_from('<H', table, i)[0]; s = int.from_bytes(table[i + 2:i + 5], 'little')
        n, b, o = struct.unpack_from('<HBH', table, i + 5); i += COPY_SIZE
        fi, kb = k >> FILE_SHIFT, k & BLOCK_MASK
        if k & ~(BLOCK_MASK | 7 << FILE_SHIFT) or fi >= len(blocks): raise Wrong('a tape table names a file the target does not have')
        if kb >= len(blocks[fi]) or kb >= TAPE_BLOCKS_MAX or s + n > blocks[fi][kb][1]: raise Wrong('a tape table names bytes the tape does not have')
        ordered(b, o, n); copies.append((k, s, n, b, o))
    if i + 2 > len(table): raise Wrong('a tape table is damaged')
    count = struct.unpack_from('<H', table, i)[0]; i += 2; sites = []; last = (-1, 0)
    for _ in range(count):
        if i + 5 > len(table): raise Wrong('a tape table is damaged')
        b, o, n = struct.unpack_from('<BHH', table, i); i += 5
        if i + n > len(table): raise Wrong('a tape table is damaged')
        ordered(b, o, n); sites.append((b, o, table[i:i + n])); i += n
    maps = {}
    if i < len(table):                                # byte maps: at least one, by rising copy number
        if i + 2 > len(table): raise Wrong('a tape table is damaged')
        count = struct.unpack_from('<H', table, i)[0]; i += 2; last = -1
        if not count: raise Wrong('a tape table is damaged')
        for _ in range(count):
            if i + 3 > len(table): raise Wrong('a tape table is damaged')
            c, n = struct.unpack_from('<HB', table, i); i += 3
            if c <= last or c >= len(copies) or i + 2 * n > len(table): raise Wrong('a tape table is damaged')
            try:
                maps[c] = check_steps(zip(table[i:i + 2 * n:2], table[i + 1:i + 2 * n:2]))
            except Wrong:
                raise Wrong('a tape table is damaged')
            last = c; i += 2 * n
    if i != len(table): raise Wrong('a tape table is damaged')
    return dict(header=header, crc=crc, copies=copies, sites=sites, maps=maps, is128=header[34] == 3)

class TapeSnapshot:
    """The banks a tape target supplies, from its TAP1 table, as the same attributes NexClash's Z80Snapshot has: the machine's
    banks as the start state has them, and any other bank the table writes. Every byte nothing writes is 0."""
    version = 2
    def __init__(self, tape, kind, table):
        t = parse_tape_table(table, (tape, kind)); files = files_of(tape, kind)
        blocks = [tape_blocks(x, xk, max([c[0] & BLOCK_MASK for c in t['copies'] if c[0] >> FILE_SHIFT == fi], default=-1) + 1)
                  for fi, (x, xk) in enumerate(files)]
        self.header, self.crc, self.is128 = t['header'], t['crc'], t['is128']
        self.port7ffd = self.header[35] if self.is128 else 0
        banks = {b: bytearray(BANK) for b in machine_banks(self.is128)}
        self.maps = t['maps']
        for c, (k, s, n, b, o) in enumerate(t['copies']):
            fi = k >> FILE_SHIFT; at = blocks[fi][k & BLOCK_MASK][0] + s; data = files[fi][0][at:at + n]
            banks.setdefault(b, bytearray(BANK))[o:o + n] = map_bytes(t['maps'][c], data) if c in t['maps'] else data
        for b, o, d in t['sites']:
            banks.setdefault(b, bytearray(BANK))[o:o + len(d)] = d
        self.banks = {b: bytes(v) for b, v in banks.items()}
        self.extra = sorted(set(self.banks) - set(machine_banks(self.is128)))
        if zlib.crc32(start_snapshot(self.header, self.banks)) != self.crc: raise Wrong('the game rebuilt from the tape fails its checksum')

def block_maps(value):
    """The maps of one block of a {block field: maps}: the value is one map's steps, or a list of several maps, for a
    loader that changes its decoding inside a block."""
    return [value] if value and not hasattr(value[0][0], '__len__') else list(value)

def tape_maps_of(texts):
    """{block field: maps} from --tape-map arguments; a block given twice has both maps."""
    out = {}
    for text in texts:
        k, steps = parse_tape_map(text); out.setdefault(k, []).append(steps)
    return {k: v[0] if len(v) == 1 else v for k, v in out.items()}

def tape_views(tape, kind, maps=None):
    """[(block field, steps or None, bytes)]: each data block of a tape, or of each file of a set, as stored, and a block a
    map names also through that map, or each of its maps. maps: {block field: steps, or a list of steps (block_maps)}; a map
    naming a block the tape does not have is Wrong."""
    files = files_of(tape, kind); views = []; maps = dict(maps or {}); found = set()
    for fi, (x, xk) in enumerate(files):
        for kb, (at, n) in enumerate(tape_blocks(x, xk)[:TAPE_BLOCKS_MAX]):
            k = fi << FILE_SHIFT | kb; data = x[at:at + n]
            views.append((k, None, data))
            if k in maps:
                for m in block_maps(maps[k]): views.append((k, check_steps(m), map_bytes(m, data)))
                found.add(k)
    if set(maps) - found: raise Wrong('a tape map names a data block the tape does not have')
    return views

def tape_index(views, index=None):
    """{MIN_RUN bytes: [(view, offset)]} over tape_views, at most 16 places for each."""
    index = {} if index is None else index
    for v, (_, _, data) in enumerate(views):
        for o in range(len(data) - MIN_RUN + 1):
            places = index.setdefault(data[o:o + MIN_RUN], [])
            if len(places) < 16: places.append((v, o))
    return index

def tape_copies(want, bank, views, index, built):
    """Copies taking from the tape every run of MIN_RUN bytes or more of want, a bank's bytes, longest first from each place,
    grown back over bytes not yet taken. Runs of zeros are not looked for: a bank starts as zeros. built gets them.
    Each copy is (block field, offset, length, bank, offset, steps or None): steps when it takes a block through its map."""
    out = []; i = 0; taken = 0; zero = bytes(MIN_RUN)
    while i <= BANK - MIN_RUN:
        key = bytes(want[i:i + MIN_RUN])
        if key == zero or key not in index: i += 1; continue
        best = None
        for v, o in index[key]:
            t = views[v][2]; n = len(t); m = MIN_RUN
            while i + m < BANK and o + m < n and t[o + m] == want[i + m]: m += 1
            if best is None or m > best[2]: best = (v, o, m)
        v, o, m = best; k, steps, t = views[v]
        while i > taken and o > 0 and t[o - 1] == want[i - 1]: i -= 1; o -= 1; m += 1
        out.append((k, o, m, bank, i, steps)); built[i:i + m] = want[i:i + m]; i += m; taken = i
    return out

def find_tape_maps(tape, kind, start, extra=None, least=256):
    """{block field: steps} for each data block of a tape, or of a set's files, whose bytes become at least least bytes of the
    start state (a .z80) or of an extra bank ({bank: bytes}) through one byte map of a form fit_steps tries, as a loader that decodes
    every byte alone the same way leaves them: what to give make or add-target as tape maps. A byte map keeps which bytes
    are equal, so each block is lined up with the start by that pattern first, then the map is fitted to the bytes. A loader
    may change its map inside a block (Speedlock does): such a block has a list of them, in the order they are met."""
    snap = snapshot_of(start, KIND_Z80)
    wants = [bytes(snap.banks[b]) for b in machine_banks(snap.is128)] + [bytes(v) for v in (extra or {}).values()]
    want = b''.join(wants); W = 32
    def shape(x):
        seen = {}; return bytes(seen.setdefault(c, len(seen)) for c in x)
    places = {}
    for p in range(0, len(want) - W + 1):
        w = want[p:p + W]
        if len(set(w)) >= 12: places.setdefault(shape(w), p)
    out = {}
    for k, steps, data in tape_views(tape, kind):
        o = 0; maps = []; step = max(W, len(data) // 64)
        while len(data) >= least and o < len(data) - W + 1:
            w = data[o:o + W]; p = places.get(shape(w)) if len(set(w)) >= 12 else None
            if p is None: o += step; continue
            pairs = {}; n = 0
            while o + n < len(data) and p + n < len(want):
                e, q = data[o + n], want[p + n]
                if pairs.setdefault(e, q) != q: break
                n += 1
            found = fit_steps(pairs) if n >= least and any(e != q for e, q in pairs.items()) else None
            if found is None: o += step; continue
            if not any(map_bytes(m, bytes(range(256))) == map_bytes(found, bytes(range(256))) for m in maps): maps.append(found)
            o += n
        if maps: out[k] = maps[0] if len(maps) == 1 else maps
    return out

def fit_steps(pairs):
    """The fewest steps of the forms XOR; ADD; a rotation alone, then XOR or ADD, or after XOR; XOR, ADD; ADD, XOR;
    XOR, ADD, XOR that map every byte of pairs, {from: to}, as it says; or None."""
    items = sorted(pairs.items()); (x0, p0) = items[0]; few = items[1:6]
    def fits(steps): return all(map_byte(steps, a) == b for a, b in items)
    for steps in (((MAP_XOR, x0 ^ p0),), ((MAP_ADD, (p0 - x0) & 255),)):
        if fits(steps): return steps
    rol = lambda v, r: ((v << r) | (v >> (8 - r))) & 255
    for r in range(1, 8):
        for steps in (((MAP_ROTATE, r),), ((MAP_ROTATE, r), (MAP_XOR, rol(x0, r) ^ p0)), ((MAP_ROTATE, r), (MAP_ADD, (p0 - rol(x0, r)) & 255)),
                      ((MAP_XOR, x0 ^ rol(p0, 8 - r)), (MAP_ROTATE, r))):
            if fits(steps): return steps
    for a in range(256):
        for steps in (((MAP_XOR, a), (MAP_ADD, (p0 - (x0 ^ a)) & 255)), ((MAP_ADD, a), (MAP_XOR, ((x0 + a) & 255) ^ p0))):
            if fits(steps): return steps
    for a in range(256):
        for b in range(256):
            c = ((x0 ^ a) + b) & 255 ^ p0
            if all((((x ^ a) + b) & 255) ^ c == p for x, p in few):
                steps = ((MAP_XOR, a), (MAP_ADD, b), (MAP_XOR, c))
                if fits(steps): return steps
    return None

def residual_sites(want, built, bank):
    """The sites making built into want, joining two that are 4 bytes apart or less."""
    out = []; i = 0
    while i < BANK:
        if want[i] == built[i]: i += 1; continue
        last = i; j = i + 1
        while j < BANK and j - last <= 4:
            if want[j] != built[j]: last = j
            j += 1
        out.append((bank, i, bytes(want[i:last + 1]))); i = last + 1
    return out

def make_tape_table(tape, kind, start, extra=None, maps=None):
    """(the TAP1 table, a summary) for a tape target: the start state's banks, from start (a .z80), taken from the tape
    wherever it holds them and carried as sites where it does not; and each bank of extra, {bank: its bytes}, taken from
    the tape alone, as a build that keeps a multiload's blocks in memory wants them. What the tape does not hold of an extra
    bank is for SIT1, as any change the build makes. maps, {block field: steps}: blocks a loader decodes byte by byte, whose
    bytes are also looked for through their map."""
    return build_tape_table(tape, kind, start_header(start), snapshot_of(start, KIND_Z80).banks, extra, maps)

def build_tape_table(tape, kind, header, banks, extra=None, maps=None):
    """make_tape_table, from the start header and the machine's banks as the state the build starts from has them."""
    files = files_of(tape, kind); views = tape_views(tape, kind, maps); index = tape_index(views)
    copies = []; sites = []; extra = extra or {}; machine = machine_banks(header[34] == 3)
    for b in extra:
        if b in machine or not 0 <= b < 112: raise Wrong('bank %d cannot be an extra bank of a %s game' % (b, '128K' if header[34] == 3 else '48K'))
    for b in ORDER:
        if b in machine: want = banks[b]
        elif b in extra: want = extra[b]
        else: continue
        built = bytearray(BANK)
        copies += tape_copies(want, b, views, index, built)
        if b in machine: sites += residual_sites(want, built, b)
    crc = zlib.crc32(start_snapshot(header, banks))
    mapped = [(c, x[5]) for c, x in enumerate(copies) if x[5]]
    table = tape_table(header, crc, [x[:5] for x in copies], sites, mapped)
    held = sum(len(d) for _, _, d in sites)
    return table, dict(copies=len(copies), sites=len(sites), residual=held, table=len(table), maps=len(mapped),
                       mapped=sum(copies[c][2] for c, _ in mapped),
                       from_tape=sum(c[2] for c in copies if c[3] in machine), blocks=sum(len(v[2]) for v in views if v[1] is None),
                       from_files=[sum(c[2] for c in copies if c[0] >> FILE_SHIFT == fi) for fi in range(len(files))])

# ---------------------------------------------------------------- trainers

def parse_pok(text):
    """The trainers of a .pok: [(name, [(bank field, address, value, original)])]. Y ends the file."""
    out = []; name = None; pokes = []
    for line in text.splitlines():
        line = line.strip()
        if not line: continue
        if line[0] == 'Y': break
        if line[0] == 'N':
            name = line[1:].strip(); pokes = []
        elif line[0] in 'MZ':
            f = line[1:].split()
            if name is None or len(f) != 4: raise ValueError('bad .pok line: %r' % line)
            pokes.append(tuple(int(x) for x in f))
            if line[0] == 'Z':
                out.append((name, pokes)); name = None
        else:
            raise ValueError('bad .pok line: %r' % line)
    return out

def sentence_case(name):
    """"Infinite Lives" as the menu shows it: "Infinite lives". All-capital words stay."""
    words = name.split(' ')
    return ' '.join(w if i == 0 or w.isupper() else w.lower() for i, w in enumerate(words))

def poke_bank(bank, address, snap, top=None):
    """(16K bank, offset) for a .pok line. Bank field 0 to 7: that bank paged at 0xC000. 8: no paging, so 0x4000 to
    0xBFFF are banks 5 and 2, and 0xC000 up is bank 0 on a 48K game. On a 128K game 8 does not say which bank is at
    0xC000 when the game reads the byte: the snapshot's 7FFD gives the bank paged when it was saved, which can be another
    (Rainbow Islands is saved with bank 1 there and runs its code from bank 0). So that needs top, the bank paged there in
    play, and is refused without it."""
    if not 0x4000 <= address <= 0xFFFF: raise Wrong('a POKE at %d is not in RAM' % address)
    if address < 0x8000: return 5, address - 0x4000
    if address < 0xC000: return 2, address - 0x8000
    if bank == 8 and not snap.is128: bank = 0
    elif bank == 8:
        if top is None:
            raise Wrong('a POKE at %d (0x%04X) has .pok bank 8 on a 128K game: the bank paged at 0xC000 in play need not be '
                        'bank %d, which the snapshot pages; name it in the .pok, or give it with --top-bank'
                        % (address, address, snap.port7ffd & 7))
        bank = top
    if not 0 <= bank <= 7: raise Wrong('a POKE names bank %d' % bank)
    return bank, address - 0xC000

def trn1(name, pokes):
    """One TRN1 block's data, flags 0. pokes: (bank, offset, value)."""
    label = name.encode('ascii')
    if not 1 <= len(label) <= TRAINER_NAME_MAX: raise ValueError('trainer name %r must be 1 to %d characters' % (name, TRAINER_NAME_MAX))
    if not 1 <= len(pokes) <= TRAINER_POKES_MAX: raise ValueError('trainer %r must have 1 to %d POKEs' % (name, TRAINER_POKES_MAX))
    return bytes((0, len(label))) + label + bytes((len(pokes),)) + b''.join(struct.pack('<BHB', *p) for p in pokes)

def parse_trn1(d):
    """(flags, name, [(bank, offset, value)]) from a TRN1 block's data, or Wrong."""
    if len(d) < 3: raise Wrong('a trainer block is damaged')
    size = d[1]
    if size < 1 or size > TRAINER_NAME_MAX or len(d) < 3 + size: raise Wrong('a trainer block is damaged')
    if d[0]: raise Wrong('a trainer block has flags this reader does not know')
    name = d[2:2 + size].decode('ascii', 'replace'); n = d[2 + size]
    if n < 1 or len(d) != 3 + size + 4 * n: raise Wrong('a trainer block is damaged')
    pokes = [struct.unpack_from('<BHB', d, 3 + size + 4 * k) for k in range(n)]
    for b, o, _ in pokes:
        if b >= 112 or o >= BANK: raise Wrong('a trainer POKE is out of range')
    return d[0], name, pokes

def trainers(f):
    """The patch's trainers, readable without the game: [(flags, name, pokes)]."""
    return [parse_trn1(d) for t, d in blocks(f)[1] if t == b'TRN1']

def chosen_pokes(f, chosen):
    """The POKEs of the chosen trainers (their 1-based numbers or names), in the order of the file."""
    every = trainers(f); out = []; want = []
    for c in chosen or ():
        numbers = [k for k, t in enumerate(every) if t[1] == c or str(k + 1) == str(c)]
        if not numbers: raise Wrong('this patch has no trainer %s' % c)
        want += numbers
    for k, t in enumerate(every):
        if k in want: out += t[2]
    return out

def patched_bytes(f, game):
    """What the patch itself decides in the finished build: {bank: None for a whole bank, or the set of offsets}."""
    st, bl = check_key(f, game)[:2]; out = {}
    sit = dict(bl)[b'SIT1']
    if sit:
        table = unzx0(st.block(b'SIT1')(sit), SITE_TABLE_MAX); i = 2
        for _ in range(struct.unpack_from('<H', table)[0]):
            b, o, l = struct.unpack_from('<BHH', table, i); i += 5 + l
            out.setdefault(b, set()).update(range(o, o + l))
    for t, body in bl:
        if t == SET_TAG:
            for b, chunk in read_set(st, parse_set(body))[1]:
                out.setdefault(b, set()).update(chunk_offsets(chunk))
    for t, body in bl:
        if t == b'BNK1': out[body[0]] = None
    return out

def select_trainers(entries, only):
    """The entries of a .pok named in only, a list of names as the .pok or the menu spells them, in the .pok's order.
    It selects and orders nothing else. A name it does not have, or cannot use, is an error."""
    usable = [e for e in entries if not any(v == 256 for _, _, v, _ in e[1])]
    for name in only:
        if not any(name in (e[0], sentence_case(e[0])) for e in entries):
            raise Wrong('this .pok has no trainer called %r' % name)
        if not any(name in (e[0], sentence_case(e[0])) for e in usable):
            raise Wrong('trainer %r asks the player for a value, which a patch cannot hold' % name)
    return [e for e in entries if e[0] in only or sentence_case(e[0]) in only]

def import_pok(f, game_path, pok_text, publisher=None, skipped=None, only=None, top_bank=None):
    """The patch with the trainers of a .pok added and INF1's publisher set: the same nonce and encrypted blocks, with
    a new check value. Refuses a POKE that lands on a byte the patch changes, or on a bank the patch supplies: its target
    there is not the game's own code. Original values in the .pok are not stored.
    only: names of the trainers to import; none: all of them. top_bank: the bank paged at 0xC000 in play, for .pok lines
    with bank 8 there on a 128K game, which are refused without it (see poke_bank)."""
    game = game_path if isinstance(game_path, (bytes, FileSet)) else read_file(game_path)   # a path, or the game itself
    opened = check_key(f, game); st, bl = opened[:2]
    snap = game_snapshot(opened, game)
    header = unzx0(st.block(b'NEX1')(dict(bl)[b'NEX1']), 512); touched = patched_bytes(f, game)
    made = []; entries = parse_pok(pok_text)
    for name, lines in (entries if only is None else select_trainers(entries, only)):
        if any(v == 256 for _, _, v, _ in lines):
            if skipped is not None: skipped.append((name, 'asks the player for a value'))
            continue
        pokes = []
        for bank_field, address, value, original in lines:
            try: b, o = poke_bank(bank_field, address, snap, top_bank)
            except Wrong as e: raise Wrong('%s: %s' % (name, e))
            if not header[18 + b]: raise Wrong('%s: POKE %d is in bank %d, which the build does not have' % (name, address, b))
            if b in touched and (touched[b] is None or o in touched[b]):
                raise Wrong('%s: POKE %d lands on a byte the patch changes' % (name, address))
            have = snap.banks[b][o]
            if original not in (0, have) and skipped is not None:
                skipped.append((name, 'POKE %d: .pok expects %d, this file has %d' % (address, original, have)))
            pokes.append((b, o, value))
        made.append(trn1(sentence_case(name)[:TRAINER_NAME_MAX], pokes))
    names = [parse_trn1(m)[1] for m in made]
    if len(set(names)) != len(names): raise Wrong('two trainers would have one name on the menu')
    out = []
    for t, body in bl:
        if t == b'TRN1': continue
        if t == b'OUT1': out += [[b'TRN1', m] for m in made]
        if t == b'INF1' and publisher:
            text_ = b''.join(l + b'\n' for l in body.split(b'\n') if l and not l.startswith(b'publisher='))
            body = b'publisher=%s\n' % publisher.encode() + text_
            label = next((l[10:] for l in body.split(b'\n') if l.startswith(b'fix_label=')), b'')
            if not fix_label_seen(body, label.decode()): raise Wrong('fix_label must end within the first %d bytes of INF1' % TEXT_READ)
            main = next((l[10:] for l in body.split(b'\n') if l.startswith(b'main_line=')), b'')
            if not fix_label_seen(body, main.decode(), b'main_line'): raise Wrong('main_line must end within the first %d bytes of INF1' % TEXT_READ)
            clabel = next((l[14:] for l in body.split(b'\n') if l.startswith(b'colours_label=')), b'')
            if not fix_label_seen(body, clabel.decode(), b'colours_label'): raise Wrong('colours_label must end within the first %d bytes of INF1' % TEXT_READ)
            ver = next((l[8:] for l in body.split(b'\n') if l.startswith(b'version=')), b'')
            if not fix_label_seen(body, ver.decode(), b'version'): raise Wrong('version must end within the first %d bytes of INF1' % TEXT_READ)
            own = next((l[19:] for l in body.split(b'\n') if l.startswith(b'game_language_name=')), b'')
            if not fix_label_seen(body, own.decode(), b'game_language_name'): raise Wrong('game_language_name must end within the first %d bytes of INF1' % TEXT_READ)
        out.append([t, body])
    return seal(f[:CHECK_AT], out, st)

def stock_graphics(f):
    """Opt-in verified Next build behind the main line's OFF state."""
    name = 'Original graphics'
    if (inf1_value(f, 'stock_graphics') != name.encode() or big_sets(f)
            or toggles_of(f) or rules_of(f)):
        return None
    names = colour_sets(f)
    return name if names and names[-1] == name else None


def original_with_pokes(f, game, chosen, path=None, checked=False, ram_top=None, language=None):
    """The player's game with the chosen trainers applied; what the loader writes with the clash fix off. With no trainer it
    is the game file itself, unchecked, as the format says, if it has a target's length: a file of no target's length is
    refused as a loader refuses it (with REJ1's message for a dump known not to work), never handed back. With checked,
    as for a file named on the command line or found under another name, it must unlock the patch even then. With a
    trainer, the game must unlock the patch, and a .z80 becomes version 2 or 3 with its pages stored whole, under its own
    header (a version 1 file becomes version 2, 48K; pages other than the RAM banks are not kept), and a .sna keeps its
    layout. A tape, trainer or not, must unlock the patch, and becomes the start state's .z80, as its TAP1 has it, or,
    when the table makes banks above 7 for a 128K start that leaves the stub's tail a place (plain_room), the plain .nex
    of its start and those banks; a 48K start, or one with no place for the tail, keeps the .z80.
    ram_top: as apply's, for the plain .nex: one listing a bank above it is refused."""
    stock = stock_graphics(f)
    if stock:
        return apply_enter(f, game, chosen=chosen, colours=stock, language=language, ram_top=NEXT_2MB if ram_top is None else ram_top)
    if language:
        raise Wrong('this patch does not offer languages with original graphics')
    ts = targets(f)
    if (not chosen and not checked and not isinstance(game, FileSet) and any(matches(t, game) for t in ts)
            and not any(is_tape(t) and matches(t, game) for t in ts)): return game
    opened = check_key(f, game); kind = opened.target['kind'] & ~KIND_SET
    if kind in TAPE_KINDS:
        snap = game_snapshot(opened, game)
        if snap.is128 and any(b > 7 for b in snap.banks) and plain_room(snap.header, snap.banks, chosen_pokes(f, chosen)):
            out = plain_nex(snap.header, snap.banks, chosen_pokes(f, chosen), dict(opened[1])[b'OPT1'][2])
            if ram_top is not None and max(b for b in range(112) if out[18 + b]) > ram_top: raise Wrong('this patch needs a 2MB Next')
            return out
        return start_snapshot(snap.header, snap.banks, chosen_pokes(f, chosen))
    if not chosen: return game
    snap = snapshot_of(game, kind)
    banks = {k: bytearray(v) for k, v in snap.banks.items()}
    pokes = chosen_pokes(f, chosen)
    for b, o, v in pokes:
        if b not in banks: raise Wrong(FIX_ONLY)
        banks[b][o] = v
    if kind == KIND_SNA: return sna_with(game, snap, pokes)
    if snap.version == 1:
        head = bytearray(game[:30]); pc = game[6:8]; head[6:8] = b'\0\0'
        head[12] = (1 if head[12] == 255 else head[12]) & ~0x20 & 255
        head += struct.pack('<H', 23) + pc + bytes(21)
    else:
        head = bytearray(game[:32 + (game[30] | game[31] << 8)])
    out = bytes(head)
    pages = ((3 + b, b) for b in range(8)) if snap.is128 else ((8, 5), (4, 2), (5, 0))
    for page, b in pages:
        out += b'\xff\xff' + bytes((page,)) + bytes(banks[b])
    return out

def sna_with(game, snap, pokes):
    """A .sna with POKEs in place, in every place a bank is held."""
    out = bytearray(game); places = sna_places(game)[2]
    for b, o, v in pokes:
        for at in places[b]: out[at + o] = v
    return bytes(out)

def screen_size(flags):
    """The bytes between a .nex's header and its banks, from its byte 10, as .nexload reads them: a palette of 512 unless
    bit 7 is set or a ULA, hi-res or hi-colour screen is there; then each screen listed. Bits 5 and 6 are V1.3's screens."""
    if not flags: return 0
    if flags & 0x60: raise Wrong('a .nex loading screen of V1.3 (byte 10 has bit 5 or 6 set) cannot be packaged')
    return (0 if flags & 0x9A else 512) + sum(n for bit, n in SCREEN_SIZES if flags & bit)

def check_nex(d):
    """What a patch can hold: a .nex V1.0 to V1.2 with, between its header and banks, a loading screen and nothing else."""
    if len(d) < 512 or d[:4] != b'Next' or d[4:8] not in (b'V1.0', b'V1.1', b'V1.2'): raise ValueError('not a .nex V1.0 to V1.2')
    screen_size(d[10])
    if any(v > 1 for v in d[18:130]): raise ValueError('a .nex bank flag must be 0 or 1')
    if sum(d[18:130]) != d[9]: raise ValueError('a .nex must count the banks it lists')

def nex_screen(d):
    return d[512:512 + screen_size(d[10])]

def nex_banks(d):
    off = 512 + screen_size(d[10]); out = {}
    for b in ORDER:
        if d[18 + b]:
            out[b] = d[off:off + BANK]; off += BANK
    if off != len(d):
        raise ValueError('.nex has %d bytes past its banks' % (len(d) - off))
    return out

def block(tag, data):
    return tag + struct.pack('<I', len(data)) + data

def text(fields):
    made = ''.join('%s=%s\n' % kv for kv in fields.items() if kv[1] not in (None, ''))
    for line in made.split('\n'):
        if not line.isascii() or not (line.isprintable() or not line): raise ValueError('text must be printable ASCII: %r' % line)
    return made.encode()

def check_file_name(name):
    """A target's file: a bare name, or Wrong. name: bytes. It is never a path, so it can never open another path."""
    if not 1 <= len(name) <= FILE_NAME_MAX: raise Wrong('a game file name must be 1 to %d bytes' % FILE_NAME_MAX)
    if any(c < 32 or c > 126 or c in b'/\\:*?"<>|' for c in name) or b'..' in name or name[:1] == b' ' or name[-1:] in (b' ', b'.'):
        raise Wrong('a game file name must be a bare name, not %r' % name)

def target_block(index, kind, game, nonce, master, fields):
    """One TGT1 block's data for one accepted dump, or for a FileSet, one accepted set of tape files: fields['file'] is then
    a list of their names, in order."""
    if kind not in KIND_NAMES: raise ValueError('unknown container kind')
    names = fields.get('file'); names = list(names) if isinstance(names, (list, tuple)) else [str(names or '')]
    files = files_of(game, kind)
    if len(names) != len(files): raise Wrong('a set of files needs a name for each')
    for n in names: check_file_name(n.encode('latin-1', 'replace'))
    if len({n.lower() for n in names}) != len(names): raise Wrong('two files of a set have one name')
    lines = dict(file=names[0])
    for k, n in enumerate(names[1:], 2): lines['file_%d' % k] = n
    lines.update(title=fields.get('title'), zxdb_entry=fields.get('zxdb_entry'), source=fields.get('source'), md5=hashlib.md5(files[0][0]).hexdigest())
    for k, (x, _) in enumerate(files[1:], 2): lines['md5_%d' % k] = hashlib.md5(x).hexdigest()
    body = text(lines)
    found = parse_target_text(body, len(files))
    if not found[0] or any(n is None for n in found[2]): raise Wrong('the file names must end within the first %d bytes' % TEXT_READ)
    wrap = dump_state(nonce, game).block(b'TGT1', index)(WRAP_CHECK + master)
    if len(files) == 1: return struct.pack('<BBI', index, kind, len(game)) + wrap + body
    rest = b''.join(struct.pack('<BI', k_, len(x)) for x, k_ in files[1:])
    return struct.pack('<BBI', index, files[0][1] | KIND_SET, len(files[0][0])) + wrap + bytes((len(files),)) + rest + body

def parse_target_text(body, files=1):
    """(file, title, [file_2 .. file_n]) from a TGT1 block's text as a reader takes them: within TEXT_READ bytes, ended by a
    newline. files: how many the entry names."""
    window = body[:TEXT_READ]; found = {}
    for line in window.split(b'\n')[:-1]:
        k, _, v = line.partition(b'=')
        found.setdefault(k, v)
    more = [found.get(b'file_%d' % k) for k in range(2, files + 1)]
    return found.get(b'file'), found.get(b'title'), more

def parse_target(d):
    """A TGT1 block's fields, or Wrong: index, kind, length, wrap, file, title and its text; and files, [(name, kind, length)]
    of every file it names, the first being file, kind and length. A set's kind is its first file's with KIND_SET."""
    if len(d) < TARGET_FIXED: raise Wrong('a target block is too short')
    index, kind, length = struct.unpack_from('<BBI', d); head = TARGET_FIXED; more = []
    if kind & KIND_SET:
        if len(d) < head + 1 or not 2 <= d[head] <= SET_FILES_MAX or len(d) < head + 1 + 5 * (d[head] - 1):
            raise Wrong('a target block is damaged')
        n = d[head]
        more = [struct.unpack_from('<BI', d, head + 1 + 5 * k) for k in range(n - 1)]
        if kind & ~KIND_SET not in TAPE_KINDS or any(k_ not in TAPE_KINDS for k_, _ in more): raise Wrong('a set of files may hold only tapes')
        head += 1 + 5 * (n - 1)
    body = d[head:]; name, title, others = parse_target_text(body, 1 + len(more))
    if name is None or None in others: raise Wrong('a target block has no file name')
    for x in [name] + others: check_file_name(x)
    names = [x.decode('ascii') for x in [name] + others]
    if len({x.lower() for x in names}) != len(names): raise Wrong('a target block names one file twice')
    files = [(names[0], kind & ~KIND_SET if more else kind, length)] + [(nm, k_, n_) for nm, (k_, n_) in zip(names[1:], more)]
    return dict(index=index, kind=kind, length=length, wrap=d[6:TARGET_FIXED], file=names[0], title=title, text=body, files=files)

def readable(e):
    """Whether this tool reads a target entry of that kind: a single game file, or a set of tapes."""
    return e['kind'] in KIND_NAMES or (e['kind'] & KIND_SET and e['kind'] & ~KIND_SET in TAPE_KINDS)

def is_tape(e):
    return (e['kind'] & ~KIND_SET) in TAPE_KINDS

def matches(e, game):
    """Whether a game's file, or set of files, has the kinds' count and lengths a target entry names."""
    if not readable(e): return False
    if isinstance(game, FileSet):
        return len(e['files']) == len(game) and all(n == len(x) and k == xk for (_, k, n), x, xk in zip(e['files'], game, game.kinds))
    return len(e['files']) == 1 and e['length'] == len(game)

def targets(f):
    """Every target entry, readable without the game."""
    return [parse_target(d) for t, d in blocks(f)[1] if t == b'TGT1']

def proof_text(proof):
    """PRF1's text: only the keys the format defines. Nothing merged: a replay is not an emulator run, and neither is hardware."""
    for k in proof or ():
        if k not in PROOF_KEYS and not re.match(r'toggle_[0-9]{1,3}\Z', k): raise ValueError('%s is not a PRF1 key' % k)
    return text(proof or {})

def writer_order(bl):
    """The blocks as a writer puts them (spec, "File layout"): every block but BNK1 first, in their own order, then the BNK1
    blocks in theirs, so that a loader's walks for its menu's blocks, which stop at what they want, never step over the
    banks. A reader takes any order. Since 26.12.05; until then a tool that added a block put it at the end."""
    return [x for x in bl if x[0] != b'BNK1'] + [x for x in bl if x[0] == b'BNK1']

def seal(head, bl, st):
    """The file from its header's first 22 bytes and its blocks, in the writer's order (writer_order), with the check
    value worked out."""
    f = bytes(head) + bytes(CHECK_SIZE) + b''.join(block(t, d) for t, d in writer_order(bl))
    return f[:CHECK_AT] + check_value(f, st) + f[HEADER:]

def language_info(game_language=None, codes=(), text_by=None, sets=()):
    """INF1's language keys: game_language, language_codes, text_by. codes: 'NAME=CODE' of sets the patch has, by name."""
    code = re.compile(r'[a-z]{2,3}\Z'); out = {}
    if game_language:
        if not code.match(game_language): raise Wrong('%s is not an ISO 639 code' % game_language)
        out['game_language'] = game_language
    pairs = []
    for item in codes:
        if '=' not in item: raise Wrong('%s is not NAME=CODE' % item)
        name, value = item.split('=', 1)
        if not code.match(value): raise Wrong('%s is not an ISO 639 code' % value)
        if name not in sets: raise Wrong('the patch has no language set %s' % name)
        if any(c in name for c in ',='): raise Wrong('a language with a code cannot have , or = in its name')
        pairs.append('%s=%s' % (name, value))
    if pairs: out['language_codes'] = ','.join(pairs)
    if text_by:
        if not text_by.isascii() or not text_by.isprintable(): raise Wrong('a name must be printable ASCII')
        out['text_by'] = text_by
    return out

def make(z80, nex, target, info, nonce=None, level=None, rom=0, proof=None, colours=None, trainer_blocks=(), master=None, more_dumps=(), languages=None, highest_bank=None,
         toggles=None, rules=None,
         start=None, tape_banks=(), residual_max=None, tape_summary=None, set_top=None, tape_maps=None, rejects=()):
    """A patch from a game file (.z80, .sna, .tap or .tzx) and the .nex built from it. colours and languages: {name: path of
    the .nex with it, or (path, choice)}. more_dumps: (path, target fields) of others accepted. Before anything is returned,
    every dump named must rebuild exactly that .nex.
    A tape needs start, the .z80 of the state the build starts from, and may name tape_banks: banks the .nex lists beyond
    the game's own that hold blocks of the tape, such as a multiload's, taken from the tape wherever they match it. Refused
    if more than residual_max bytes (RESIDUAL_MAX by default) of the start state are not on the tape. tape_summary, a dict,
    gets what the tape table holds. rejects: [(path or bytes, kind, message)], dumps known not to work, for REJ1. tape_maps, {block field: steps}: blocks a tape's loader decodes byte by byte, as
    find_tape_maps finds them; a table that uses one sets OPT1's byte-map flag.
    rules: OPR1's, as set_rules takes them; None for no block. With rules, options the rules never let be on together may
    change the same bytes, and every combination they allow is built and checked.
    A colour or language .nex that lists banks the build does not becomes a SET3: an option with a memory need and those
    banks of its own, which a reader offers only on a machine that has the memory. Its need is the highest bank its .nex
    needs, or set_top's {name: bank} if higher. At most one, and no other set of its kind."""
    paths = list(z80) if isinstance(z80, (list, tuple)) else [z80]
    datas = [read_file(x) for x in paths]
    with open(nex, 'rb') as g: out = g.read()
    check_nex(out)
    want = nex_banks(out); game_kind = kind_of_name(paths[0]); tape = None
    game = datas[0] if len(paths) == 1 else FileSet(datas, [kind_of_name(x) for x in paths])
    if game_kind in TAPE_KINDS:
        if start is None: raise Wrong('a tape target needs --start, the .z80 of the state the build starts from')
        with open(start, 'rb') as g: first = g.read()
        for b in tape_banks:
            if b not in want: raise Wrong('tape bank %d is not a bank the .nex lists' % b)
        tape, made_tape = make_tape_table(game, game_kind, first, {b: want[b] for b in tape_banks}, tape_maps)
        limit = RESIDUAL_MAX if residual_max is None else residual_max
        if made_tape['residual'] > limit:
            raise Wrong('%d bytes of the start state are not on the tape, more than %d: is the tape encrypted or packed?' % (made_tape['residual'], limit))
        if len(tape) > TAPE_TABLE_MAX: raise Wrong('the tape table is %d bytes, more than a loader holds, %d' % (len(tape), TAPE_TABLE_MAX))
        if tape_summary is not None: tape_summary.update(made_tape)
        have = TapeSnapshot(game, game_kind, tape).banks
    elif start is not None or tape_banks or tape_maps:
        raise Wrong('--start, --tape-bank and --tape-map are for a tape target')
    else:
        have = snapshot_banks(z80)
    sites = bytearray(); count = 0; whole = []
    for b, data in want.items():
        if b in have and len(have[b]) == BANK:
            old = have[b]; i = 0
            while i < BANK:
                if old[i] != data[i]:
                    j = i
                    while j < BANK and old[j] != data[j]: j += 1
                    sites += struct.pack('<BHH', b, i, j - i) + data[i:j]; count += 1; i = j
                else:
                    i += 1
        else:
            whole.append((b, data.rstrip(b'\0')))
    if count and 2 + len(sites) > SITE_TABLE_MAX: raise ValueError('the patch site table is too big for a loader')
    nonce = nonce or os.urandom(16); master = master or os.urandom(MASTER_SIZE)
    st = key_state(nonce, master)
    head = st.block(b'NEX1')(zx0(out[:512]))
    table = st.block(b'SIT1')(zx0(struct.pack('<H', count) + bytes(sites))) if count else b''
    info = dict(info); info.setdefault('credit', CREDIT)
    info = {**{k: info[k] for k in MENU_KEYS if k in info}, **{k: v for k, v in info.items() if k not in MENU_KEYS}}   # what the menu shows, first
    if info.get('stock_graphics'):
        stock = info['stock_graphics']
        if stock != 'Original graphics' or not colours or list(colours)[-1] != stock:
            raise Wrong('stock_graphics requires Original graphics as the last colour set')
        if not fix_label_seen(text(info), stock, b'stock_graphics'):
            raise Wrong('stock_graphics must fit in the menu metadata window')
    if info.get('fix_label') not in (None, ''): check_fix_label(info['fix_label'])
    if info.get('main_line') not in (None, ''): check_main_line(info['main_line'])
    if info.get('colours_label') not in (None, ''): check_fix_label(info['colours_label'], 'colours label', COLOURS_LABEL_MAX)
    if info.get('colours_on') not in (None, ''):
        check_fix_label(info['colours_on'], 'colours on', COLOURS_LABEL_MAX)
        if len(colours or {}) != 1: raise Wrong('colours_on is for a patch whose colours line offers one colour set, not a SET3')
    if info.get('version') not in (None, ''): check_version(info['version'])
    if not fix_label_seen(text(info), info.get('fix_label')): raise Wrong('fix_label must end within the first %d bytes of INF1' % TEXT_READ)
    if not fix_label_seen(text(info), info.get('main_line'), b'main_line'): raise Wrong('main_line must end within the first %d bytes of INF1' % TEXT_READ)
    if not fix_label_seen(text(info), info.get('colours_label'), b'colours_label'): raise Wrong('colours_label must end within the first %d bytes of INF1' % TEXT_READ)
    if not fix_label_seen(text(info), info.get('colours_on'), b'colours_on'): raise Wrong('colours_on must end within the first %d bytes of INF1' % TEXT_READ)
    if not fix_label_seen(text(info), info.get('version'), b'version'): raise Wrong('version must end within the first %d bytes of INF1' % TEXT_READ)
    if info.get('game_language_name') not in (None, ''): check_language_name(info['game_language_name'])
    if not fix_label_seen(text(info), info.get('game_language_name'), b'game_language_name'): raise Wrong('game_language_name must end within the first %d bytes of INF1' % TEXT_READ)
    bl = [[b'TGT1', target_block(0, game_kind, game, nonce, master, target)], [b'INF1', text(info)], [b'PRF1', proof_text(proof)], [b'ROM1', bytes((rom,))]]
    names = [parse_trn1(t)[1] for t in trainer_blocks]
    if len(set(names)) != len(names): raise ValueError('two trainers have one name')
    bl += [[b'TRN1', t] for t in trainer_blocks]
    bl += [[b'OUT1', st.block(b'OUT1')(struct.pack('<II', zlib.crc32(out), len(out)))], [b'NEX1', head], [b'SIT1', table]]
    if tape is not None: bl.append([TAPE_TAG, bytes((0, 1, 0)) + st.block(TAPE_TAG, 0)(zx0(tape))])
    for b, data in whole:
        body = struct.pack('<BH', b, len(data))
        if data: body += st.block(b'BNK1', b)(zx0(data))
        bl.append([b'BNK1', body])
    # Sets: changes to the finished banks, each with the CRC of the whole file with it alone.
    screen_of_out = nex_screen(out)
    chosen = [(KIND_COLOURS, n, v) for n, v in (colours or {}).items()] + [(KIND_LANGUAGE, n, v) for n, v in (languages or {}).items()]
    toggles = toggles or {}                          # {name: (path, logic)}
    if len(toggles) > TOGGLES_MAX: raise ValueError('a patch can have at most %d toggles' % TOGGLES_MAX)
    for n, (path, logic) in toggles.items():
        chosen.append((KIND_TOGGLE_LOGIC if logic else KIND_TOGGLE, n, path))
    if len(chosen) > SETS_MAX: raise ValueError('a patch can have at most %d sets' % SETS_MAX)
    made = []; next_choice = {}; sizes = []; choice_of = {}; big_pending = []; painted_of = {}
    for stream_index, (kind, name, source) in enumerate(chosen):
        path, choice = source if isinstance(source, tuple) else (source, None)
        next_choice[kind] = next_choice.get(kind, 0) + 1
        choice = next_choice[kind] if choice is None else choice
        choice_of[(kind, name)] = choice
        with open(path, 'rb') as g: painted = g.read()
        added = [b for b in range(112) if painted[18 + b] and not out[18 + b]] if len(painted) >= 512 else []
        if added:
            if kind not in BIG_KINDS: raise ValueError('only a colour or language set may add banks')
            if big_pending and kind != big_pending[0][1]: raise ValueError('the sets that add banks must all be of one kind')
            big_pending.append((stream_index, kind, choice, name, painted, added)); continue
        if painted[:512] != out[:512] or len(painted) != len(out) or nex_screen(painted) != screen_of_out:
            raise ValueError('a set must only change banks of the same build')
        paint = nex_banks(painted); ranges = []; frames = b''; plain_size = held = 0
        label = name.encode('ascii')
        if not 1 <= len(label) <= SET_NAME_MAX: raise ValueError('set name %r must be 1 to %d characters' % (name, SET_NAME_MAX))
        for b in want:                               # in .nex order, as a loader needs them
            chunk = make_chunk(want[b], paint[b])
            if chunk is None: continue
            ranges += [(b, *r) for r in spans(chunk_offsets(chunk))]; plain_size += len(chunk); held = max(held, len(chunk))
            stream = set_use(st, stream_index, b)(zx0(chunk))
            frames += struct.pack('<BH', b, len(stream)) + stream
        made.append((kind, name, sorted(ranges))); painted_of[stream_index] = (kind, paint)
        body = bytes((stream_index, kind, choice, BASE_SPRITE, len(label))) + label + set_use(st, stream_index, SET_CRC_INDEX)(struct.pack('<I', zlib.crc32(painted))) + frames
        bl.append([SET_TAG, body]); sizes.append(dict(name=name, decoded=plain_size, largest=held, stored=len(frames), banks=len({r[0] for r in ranges})))
    for stream_index, kind, choice, name, painted, added in big_pending:
        if any(k == kind for k, _ in painted_of.values()): raise ValueError('a set that adds banks has its kind\'s line to itself')
        first = big_pending[0]
        if added != first[5] or any(nex_banks(painted)[b] != nex_banks(first[4])[b] for b in added):
            raise ValueError('sets that add banks are alternatives on one line: the same banks, holding the same bytes')
        if bytes(extended_header(out[:512], dict(added=added))) != painted[:512] or nex_screen(painted) != screen_of_out \
                or len(painted) != len(out) + BANK * len(added):
            raise ValueError('a set that adds banks must be the same build with those banks listed, and nothing else in its header changed')
        paint = nex_banks(painted); label = name.encode('ascii')
        if not 1 <= len(label) <= SET_NAME_MAX: raise ValueError('set name %r must be 1 to %d characters' % (name, SET_NAME_MAX))
        top = max(lowest_memory(painted), (set_top or {}).get(name, 0))
        if top > 111: raise ValueError('a set cannot need more than bank 111')
        ranges = []; frames = b''; plain_size = held = 0
        for b in ORDER:
            if b not in paint: continue
            chunk = make_chunk(want[b] if b in want else bytes(BANK), paint[b])
            if chunk is None: continue
            ranges += [(b, *r) for r in spans(chunk_offsets(chunk))]; plain_size += len(chunk); held = max(held, len(chunk))
            stream = set_use(st, stream_index, b)(zx0(chunk))
            frames += struct.pack('<BH', b, len(stream)) + stream
        offs = {}; at = 512 + len(screen_of_out)
        for b in ORDER:
            if painted[18 + b]: offs[b] = at; at += BANK
        carrier = bytearray(painted)
        for b in want: carrier[offs[b]:offs[b] + BANK] = want[b]
        table = sorted(painted_of)
        crcs = []
        for other in table:                           # this option with each other set alone: the same length and layout
            both = bytearray(painted); paint2 = painted_of[other][1]
            for b in want:
                if paint2[b] != want[b]:
                    for o in range(BANK):
                        if paint2[b][o] != want[b][o]: both[offs[b] + o] = paint2[b][o]
            crcs.append(zlib.crc32(bytes(both)))
        made.append((kind, name, sorted(r for r in ranges if r[0] in want)))
        body = (bytes((stream_index, kind, choice, BASE_SPRITE, len(label))) + label + bytes((top, len(added))) + bytes(added)
                + bytes((len(table),)) + bytes(table) + set_use(st, stream_index, SET_CRC_INDEX)(struct.pack('<I', zlib.crc32(painted)))
                + set_use(st, stream_index, BIG_CARRIER_INDEX)(struct.pack('<I', zlib.crc32(bytes(carrier))))
                + set_use(st, stream_index, BIG_TABLE_INDEX)(struct.pack('<%dI' % len(crcs), *crcs)) + frames)
        bl.append([BIG_TAG, body]); sizes.append(dict(name=name, decoded=plain_size, largest=held, stored=len(frames), banks=len({r[0] for r in ranges}),
                                                      top=top, added=added))
    if info.get('stock_graphics') and (big_pending or toggles or rules):
        raise Wrong('the stock graphics profile takes ordinary colour and language sets and trainers')
    for i, one in enumerate(made):
        for other in made[i + 1:]:
            if rules is None and (one[0] != other[0] or one[0] in TOGGLE_KINDS):     # toggles go with everything, even each other; with rules, set_rules checks
                clash = first_overlap(one[2], other[2])
                if clash: raise ValueError('sets %r and %r can be chosen together but both change bank %d offset %d' % (one[1], other[1], clash[0], clash[1]))
    toggled = [e for e in made if e[0] in TOGGLE_KINDS]
    for t in trainer_blocks:                         # and with every trainer
        for b, o, v in parse_trn1(t)[2]:
            for e in toggled:
                if first_overlap(e[2], [(b, o, o + 1)]): raise ValueError('trainer %r writes a byte toggle %r changes' % (parse_trn1(t)[1], e[1]))
    if len({e[1].lower() for e in toggled}) != len(toggled): raise ValueError('two toggles have one name')
    for kind, name, _ in toggled:
        if kind == KIND_TOGGLE_LOGIC:
            choice = choice_of[(kind, name)]
            if not (proof or {}).get('toggle_%d' % choice): raise ValueError('toggle %r changes the game logic: PRF1 needs a toggle_%d line saying what and how it was checked' % (name, choice))
    if len({(e[0], e[1]) for e in made}) != len(made): raise ValueError('two sets of one kind have one name')
    screen = nex_screen(out)
    for k in range(0, len(screen), SCREEN_CHUNK):
        part = screen[k:k + SCREEN_CHUNK]; index = k // SCREEN_CHUNK; plain = part.rstrip(b'\0')
        bl.append([b'SCR1', struct.pack('<BH', index, len(plain)) + (st.block(b'SCR1', index)(zx0(plain)) if plain else b'')])
    wanted, flags = options_for([game_kind | (KIND_SET if isinstance(game, FileSet) else 0)], bool(screen))
    if tape is not None and made_tape['maps']: flags |= OPT_TAPE_MAPS
    if level is not None: wanted = level
    least = lowest_memory(out)
    if highest_bank is None: highest_bank = least
    if not least <= highest_bank <= 111: raise ValueError('the highest bank must be from %d, which the .nex needs, to 111' % least)
    bl.insert(0, [b'OPT1', bytes((wanted, flags, highest_bank))])
    f = seal(MAGIC + bytes((1, 0)) + nonce, bl, st)
    if apply(f, game=game) != out: raise Wrong('the patch does not rebuild the build it was made from')
    if tape is not None and tape_banks and info.get('main_line') != 'none':      # the clash fix off's plain .nex: Wrong if it cannot be made, its tail's place too; main_line=none: no loader ever makes one
        opened = check_key(f, game); snap = game_snapshot(opened, game)
        if snap.is128: plain_nex(snap.header, snap.banks, (), dict(opened[1])[b'OPT1'][2])
    for stream_index, kind, choice, name, painted, added in big_pending:
        if apply(f, game=game, **{'colours' if kind == KIND_COLOURS else 'language': name}) != painted:
            raise Wrong('the patch does not rebuild the build with %s' % name)
    for path, fields in more_dumps:
        fields = dict(fields); maps = fields.pop('tape_maps', None)
        if isinstance(path, (list, tuple)): f = add_target(f, game, FileSet([read_file(x) for x in path], [kind_of_name(x) for x in path]), kind_of_name(path[0]), fields, tape_maps=maps, pc_only=True)
        else: f = add_target(f, game, read_file(path), kind_of_name(path), fields, tape_maps=maps, pc_only=True)
    if dict(blocks(f)[1])[b'OPT1'][0] > DOT_LEVEL >= wanted: raise Wrong(SNA_ALONE)      # once all are in: a .z80 may follow the .sna
    if rules is not None: f = set_rules(f, game, rules)
    if rejects: f = set_rejects(f, game, [(read_file(p_) if isinstance(p_, str) else p_, k_, t_) for p_, k_, t_ in rejects])
    return f, dict(sites=count, site_bytes=len(sites), whole=[b for b, _ in whole], whole_bytes=sum(len(d) for _, d in whole), sets=sizes)

def lowest_memory(nex):
    """The highest 16K bank a .nex is known to need: the highest it lists, or past a 1MB Next's 47 if its header asks for 1792K.
    Pages used only at run time, such as Layer 2 buffers, are not in the file: an author can only raise this."""
    listed = [b for b in range(112) if nex[18 + b]]
    return max(listed + ([48] if nex[8] else []) + [0])

def memory_text(bank):
    return '%dK of RAM, up to 16K bank %d: %s' % ((bank + 1) * 16, bank, 'a 1MB Next has it' if bank <= 47 else 'needs a 2MB Next')

def level_for(kinds, screen=False):
    """OPT1's level: 3 with .sna but no .z80 among the snapshot targets, otherwise 2 with a loading screen, otherwise 1."""
    return options_for(kinds, screen)[0]

def options_for(kinds, screen=False):
    """OPT1's level and flags. The level is worked out from the snapshot targets alone; with none, the tape flag is set, and
    with only sets of tape files (a kind with KIND_SET), the sets' flag too."""
    snaps = [k for k in kinds if k in SNAPSHOT_KINDS]
    flags = (0 if snaps else OPT_TAPE) | (OPT_TAPE_SET if all(k & KIND_SET for k in kinds) else 0)
    return (3 if snaps and KIND_Z80 not in snaps else 2 if screen else 1), flags

def add_target(f, known_game, new_game, kind, fields, residual_max=None, tape_maps=None, pc_only=False):
    """The patch accepting one more dump. known_game unlocks it. Refused unless the new dump rebuilds the same .nex, byte
    for byte; only the banks matter, as the .nex carries its own start-up state.
    A tape joins the TAP1 of a tape it rebuilds the same banks with, which changes only that block's clear head. Otherwise
    it gets a TAP1 of its own, under the next stream index, made from the known dump's banks and start state: its extra
    banks must be wholly on the new tape. tape_maps: the new tape's byte maps, as make takes them; a table that uses one
    sets OPT1's byte-map flag, which stays set. Refused too if the loader on the Next takes the patch and would no longer:
    one .sna beside tapes alone makes it level 3, and that loader then refuses its tapes as well; pc_only allows it."""
    opened = check_key(f, known_game); st, bl = opened[:2]
    have = targets(f)
    if len(have) >= TARGETS_MAX: raise Wrong('a patch can accept at most %d dumps' % TARGETS_MAX)
    new_files = files_of(new_game, kind)
    names = fields.get('file'); names = list(names) if isinstance(names, (list, tuple)) else [str(names or '')]
    if len(names) != len(new_files): raise Wrong('a set of files needs a name for each')
    digests = [hashlib.md5(x).hexdigest() for x, _ in new_files]
    def set_digests(t):
        found = dict(l.partition(b'=')[::2] for l in t['text'].split(b'\n') if b'=' in l)
        return [found.get(b'md5', b'').decode()] + [found.get(b'md5_%d' % k, b'').decode() for k in range(2, len(t['files']) + 1)]
    if any(set_digests(t) == digests for t in have): raise Wrong('this patch already accepts that dump')
    known_files = {}                                   # a name names one file: the same length and MD5 wherever it is used
    for t in have:
        for (nm, k_, n_), dg in zip(t['files'], set_digests(t)): known_files[nm.lower()] = (n_, dg)
    for nm, (x, _), dg in zip(names, new_files, digests):
        if nm.lower() in known_files and known_files[nm.lower()] != (len(x), dg):
            raise Wrong('this patch already has a target with that file name' if len(new_files) == 1 else 'this patch already names %s as another file' % nm)
    if len(new_files) == 1 and any(nm.lower() == names[0].lower() for t in have for nm, _, _ in t['files']):
        raise Wrong('this patch already has a target with that file name')
    first = len(new_files[0][0])
    if any(t['length'] == first and (t['kind'] & ~KIND_SET) != kind for t in have): raise Wrong('this patch has a target of another kind with that length')
    rest = [(nm.lower(), len(x)) for nm, (x, _) in zip(names[1:], new_files[1:])]
    for t in have:
        if t['length'] == first and [(nm.lower(), n_) for nm, _, n_ in t['files'][1:]] != rest:
            raise Wrong('this patch has a target whose first file has that length, but other further files')
    if not fields.get('title') and have and have[0]['title']: fields = dict(fields, title=have[0]['title'].decode('ascii', 'replace'))
    nonce = f[NONCE_AT:CHECK_AT]
    entry = target_block(len(have), kind, new_game, nonce, opened.master, fields)
    out = []; last = max(i for i, (t, _) in enumerate(bl) if t == b'TGT1')
    for i, (t, d) in enumerate(bl):
        out.append([t, d])
        if i == last: out.append([b'TGT1', entry])
    mapped = False
    if kind in TAPE_KINDS: out, mapped = add_tape_table(out, st, opened, known_game, new_game, kind, len(have), residual_max, tape_maps)
    elif tape_maps: raise Wrong('tape maps are for a tape target')
    kinds = [t['kind'] for t in have] + [kind | (KIND_SET if isinstance(new_game, FileSet) else 0)]
    for e in out:
        if e[0] == b'OPT1':
            level, flags = options_for(kinds, any(t == b'SCR1' for t, _ in bl))
            if level > DOT_LEVEL >= e[1][0] and not pc_only:
                raise Wrong(SNA_ALONE)
            # the targets decide the tape flags; the byte-map and rules flags are the tables' and OPR1's, and stay
            e[1] = bytes((level, flags | (e[1][1] & (OPT_TAPE_MAPS | OPT_RULES)) | (OPT_TAPE_MAPS if mapped else 0))) + e[1][2:3]
    made = seal(f[:CHECK_AT], out, st)
    check_structure(blocks(made)[1])
    try:
        same = apply(made, game=new_game) == apply(f, game=known_game)
    except Wrong as e:
        raise Wrong('that dump does not rebuild the same banks: %s' % e)
    if not same: raise Wrong('that dump does not rebuild the same banks')
    return made

def add_tape_table(out, st, opened, known_game, new_game, kind, index, residual_max=None, maps=None):
    """(the blocks, whether a table it made has byte maps), with tape target index given a TAP1: a place in one that
    rebuilds the known dump's banks, or a new one."""
    known = game_snapshot(opened, known_game)
    for n, (t, d) in enumerate(out):
        if t != TAPE_TAG: continue
        e = parse_tap1(d)
        try:
            fits = len(e['targets']) < TARGETS_MAX and TapeSnapshot(new_game, kind, tape_table_of(st, e)).banks == known.banks
        except Wrong:
            fits = False
        if fits:
            out[n] = [t, bytes((e['stream'], len(e['targets']) + 1)) + bytes(e['targets'] + [index]) + e['data']]
            return out, False
    if isinstance(known, TapeSnapshot): header = known.header
    elif opened.target['kind'] == KIND_Z80: header = start_header(known_game)
    else: raise Wrong('a tape can only join a patch through a .z80 or a tape it already accepts')
    machine = machine_banks(header[34] == 3)
    table, made = build_tape_table(new_game, kind, header, {b: known.banks[b] for b in machine},
                                   {b: known.banks[b] for b in getattr(known, 'extra', ())}, maps)
    if made['residual'] > (RESIDUAL_MAX if residual_max is None else residual_max):
        raise Wrong('%d bytes of the start state are not on that tape' % made['residual'])
    if len(table) > TAPE_TABLE_MAX or TapeSnapshot(new_game, kind, table).banks != known.banks:
        raise Wrong('that tape does not hold what the patch takes from tape')
    streams = [parse_tap1(d)['stream'] for t, d in out if t == TAPE_TAG]
    stream = max(streams) + 1 if streams else 0
    if stream > 255: raise Wrong('a patch can have at most 256 tape tables')
    at = max(n for n, (t, _) in enumerate(out) if t in (TAPE_TAG, b'SIT1')) + 1
    out.insert(at, [TAPE_TAG, bytes((stream, 1, index)) + st.block(TAPE_TAG, stream)(zx0(table))])
    return out, made['maps'] > 0

def parse_tap1(d):
    """The clear part of a TAP1 block, or Wrong: its stream index, the tape targets it serves, and its stream."""
    if len(d) < TAPE_FIXED or not 1 <= d[1] <= TARGETS_MAX or len(d) <= TAPE_FIXED + d[1]: raise Wrong('a tape block is damaged')
    return dict(stream=d[0], targets=list(d[TAPE_FIXED:TAPE_FIXED + d[1]]), data=d[TAPE_FIXED + d[1]:])

def tape_table_of(st, e):
    """A parsed TAP1 block's table, decrypted and decoded."""
    return unzx0(st.block(TAPE_TAG, e['stream'])(e['data']), TAPE_TABLE_MAX)

def game_snapshot(opened, game):
    """The banks and paging of the game opened, as a snapshot object: from its TAP1 for a tape."""
    kind = opened.target['kind'] & ~KIND_SET
    if kind not in TAPE_KINDS: return snapshot_of(game, kind)
    for t, d in opened[1]:
        if t == TAPE_TAG:
            e = parse_tap1(d)
            if opened.target['index'] in e['targets']: return TapeSnapshot(game, kind, tape_table_of(opened[0], e))
    raise Wrong('this patch file is damaged')

def blocks(f):
    """The nonce and blocks, or Wrong: every length is checked against the file."""
    if len(f) < HEADER or f[:4] != MAGIC or f[4] != 1 or f[5] != 0:
        raise Wrong('not a .nxc v1 file')
    nonce = f[NONCE_AT:CHECK_AT]; i = HEADER; out = []
    while i < len(f):
        if i + 8 > len(f): raise Wrong('file ends inside a block header')
        tag = f[i:i + 4]; n = struct.unpack_from('<I', f, i + 4)[0]; i += 8
        if i + n > len(f): raise Wrong('file ends inside a block')
        out.append((tag, f[i:i + n])); i += n
    return nonce, out

def parse_set(d, big=False):
    """The clear part of a SET2 block, or with big of a SET3, or Wrong. A SET3 adds, after the name: the highest 16K bank
    the game needs with it on, its added banks (a count, then each), and the stream indices of the SET2 blocks its table
    has a CRC for (a count, then each); its data is then its three CRCs, its table and its chunks."""
    if len(d) < SET_FIXED or not 1 <= d[4] <= SET_NAME_MAX or len(d) < SET_FIXED + d[4]: raise Wrong('a set block is damaged')
    e = dict(stream=d[0], kind=d[1], choice=d[2], base=d[3], name=d[SET_FIXED:SET_FIXED + d[4]], data=d[SET_FIXED + d[4]:], big=big)
    if not big: return e
    x = e['data']
    if len(x) < 2 or len(x) < 3 + x[1]: raise Wrong('a set block is damaged')
    k = x[1]; added = list(x[2:2 + k]); m = x[2 + k]
    if len(x) < 3 + k + m: raise Wrong('a set block is damaged')
    e.update(top=x[0], added=added, table=list(x[3 + k:3 + k + m]), data=x[3 + k + m:])
    if e['top'] > NEXT_2MB or any(b >= 112 or b < 8 for b in added) or added != sorted(set(added)) or (added and e['top'] < added[-1]) \
            or len(set(e['table'])) != m:
        raise Wrong('a set block is damaged')
    return e

def set_use(st, stream, index):
    """The xor function for one of a set's streams: tag SEB and its stream index, index its bank or SET_CRC_INDEX."""
    return st.block(SET_STREAM + bytes((stream,)), index)

def make_chunk(old, new):
    """A bank's chunk from the bank without a set and with it: a bitmap of the bytes that differ, then those bytes in
    order. None if none differ. At most SET_CHUNK_MAX bytes, whatever the bank holds."""
    bitmap = bytearray(BITMAP); values = bytearray()
    for i in range(BANK):
        if old[i] != new[i]:
            bitmap[i >> 3] |= 0x80 >> (i & 7); values.append(new[i])
    return bytes(bitmap) + bytes(values) if values else None

def check_chunk(chunk):
    """A chunk's shape, or Wrong: a bitmap, and exactly as many bytes after it as the bitmap has bits, at least one."""
    if len(chunk) <= BITMAP or len(chunk) > SET_CHUNK_MAX: raise Wrong('a set is damaged')
    if sum(bin(c).count('1') for c in chunk[:BITMAP]) != len(chunk) - BITMAP: raise Wrong('a set is damaged')

def chunk_offsets(chunk):
    """The offsets in its bank that a chunk changes, rising, each with the place of its byte in the same order."""
    return [i * 8 + n for i, c in enumerate(chunk[:BITMAP]) if c for n in range(8) if c & 0x80 >> n]

def spans(offsets):
    """Rising offsets as (start, end) runs."""
    out = []
    for o in offsets:
        if out and out[-1][1] == o: out[-1][1] = o + 1
        else: out.append([o, o + 1])
    return [tuple(r) for r in out]

def read_set(st, e, streams=None):
    """(the CRC of the file with this set alone, [(bank, chunk)]) of a parsed SET2 block, or Wrong: its CRC, then chunks of
    1 byte bank, 2 bytes stream length and the stream, in rising .nex order, each with a good stream and shape. streams: a
    dict given gets each chunk's stream, decrypted, by bank."""
    d = e['data']
    if len(d) < SET_CRC: raise Wrong('a set is damaged')
    crc = struct.unpack('<I', set_use(st, e['stream'], SET_CRC_INDEX)(d[:SET_CRC]))[0]
    i = SET_CRC; out = []; last = -1
    if e.get('big'):
        m = len(e['table'])
        if len(d) < SET_CRC * (2 + m): raise Wrong('a set is damaged')
        e['carrier'] = struct.unpack('<I', set_use(st, e['stream'], BIG_CARRIER_INDEX)(d[i:i + SET_CRC]))[0]; i += SET_CRC
        e['crcs'] = dict(zip(e['table'], struct.unpack('<%dI' % m, set_use(st, e['stream'], BIG_TABLE_INDEX)(d[i:i + SET_CRC * m])))); i += SET_CRC * m
    while i < len(d):
        if i + SET_CHUNK_HEAD > len(d): raise Wrong('a set is damaged')
        b, n = struct.unpack_from('<BH', d, i); i += SET_CHUNK_HEAD
        if b >= 112 or ORDER.index(b) <= last or i + n > len(d): raise Wrong('a set is out of order, or out of range')
        last = ORDER.index(b)
        stream = set_use(st, e['stream'], b)(d[i:i + n]); i += n
        if streams is not None: streams[b] = stream
        chunk = unzx0(stream, SET_CHUNK_MAX)
        check_chunk(chunk)
        out.append((b, chunk))
    return crc, out

def first_overlap(a, b):
    """The first place two sorted lists of (bank, start, end) overlap, or None. One pass of each."""
    i = j = 0
    while i < len(a) and j < len(b):
        x, y = a[i], b[j]
        if x[0] < y[0] or (x[0] == y[0] and x[2] <= y[1]): i += 1
        elif y[0] < x[0] or (y[0] == x[0] and y[2] <= x[1]): j += 1
        else: return x[0], max(x[1], y[1])
    return None

def sets(f):
    """Every SET2 block, readable without the game: stream, kind, choice, base, name, data."""
    return [parse_set(d) for t, d in blocks(f)[1] if t == SET_TAG]

def big_sets(f):
    """Every SET3 block, readable without the game: as sets gives, and top, added, table."""
    return [parse_set(d, True) for t, d in blocks(f)[1] if t == BIG_TAG]

def big_offered(f, kind=None):
    """The SET3 options a reader offers (of one kind): those with the sprite build as their base and a kind this version has."""
    every = [e for e in big_sets(f) if e['base'] == BASE_SPRITE and e['kind'] in BIG_KINDS]
    first = [e for e in every if e['kind'] == every[0]['kind']] if every else []   # alternatives on the first one's line
    return first if kind is None else [e for e in first if e['kind'] == kind]

def offered(f, kind, big=False):
    """The sets of a kind a loader offers, in file order: those whose base is the sprite build. With big, a SET3 of that
    kind too, which has its kind's line to itself, so is the kind's only set."""
    return big_offered(f, kind) if big and big_offered(f, kind) else [e for e in sets(f) if e['kind'] == kind and e['base'] == BASE_SPRITE]   # never both: check_structure

def option_top(f, e=None):
    """The highest 16K bank the rebuilt game needs: OPT1's byte 2, or with SET3 option e on, its own."""
    opt = dict(blocks(f)[1])[b'OPT1']
    return max(opt[2], e['top']) if e is not None and e.get('big') else opt[2]

def fits(f, e, ram_top):
    """Whether option e can be offered on a machine whose highest 16K bank is ram_top (None: any)."""
    return ram_top is None or not e.get('big') or e['top'] <= ram_top

def colour_sets(f):
    """The names of a patch's colour sets, readable without the game."""
    return [e['name'].decode('ascii', 'replace') for e in offered(f, KIND_COLOURS)]

def toggles_of(f):
    """The names of a patch's toggles a loader offers, in file order, and whether each changes the game logic."""
    on = [e for e in sets(f) if e['kind'] in TOGGLE_KINDS and e['base'] == BASE_SPRITE][:TOGGLES_MAX]
    return [(e['name'].decode('ascii', 'replace'), e['kind'] == KIND_TOGGLE_LOGIC) for e in on]

def languages(f):
    """The names of a patch's language sets, readable without the game."""
    return [e['name'].decode('ascii', 'replace') for e in offered(f, KIND_LANGUAGE)]

# ---------------------------------------------------------------- OPR1: which options go together

def parse_rules(d):
    """OPR1's rules, [(type, (kind, choice), (kind, choice))], or Wrong if the block is not that shape."""
    if not d or d[0] > RULES_MAX or len(d) != 1 + RULE_SIZE * d[0]: raise Wrong('the option rules block is damaged')
    out = []
    for k in range(d[0]):
        t, ka, ca, kb, cb = d[1 + RULE_SIZE * k:1 + RULE_SIZE * (k + 1)]
        if t & ~RULE_MENU_ONLY not in (RULE_EXCLUDES, RULE_NEEDS): raise Wrong('the option rules block is damaged')
        out.append((t, (ka, ca), (kb, cb)))
    return out

def rule_options(f, ram_top=None):
    """Every option the menu offers, as a rule would name it: {(kind, choice): (line, state)}, state being what the line
    reads with it on: a kind's set from 1, a toggle 1. A rule may not name a SET3 option in this version."""
    out = {}
    for i, (kind, name, key, payload) in enumerate(menu_lines(f, ram_top)):
        if kind == 2:
            for n, e in enumerate(payload): out[(e['kind'], e['choice'])] = (i, n + 1)
        elif kind == 3: out[(payload['kind'], payload['choice'])] = (i, 1)
    return out

def rules_of(f):
    """OPR1's rules, or None for a patch without the block. Wrong if a rule names an option the menu does not offer, one
    option twice, or two sets of one kind, which cannot be on together anyway."""
    d = [x for t, x in blocks(f)[1] if t == RULES_TAG]
    if not d: return None
    if len(d) > 1: raise Wrong('the option rules block is repeated')
    rules = parse_rules(d[0]); opts = rule_options(f)
    big = {(e['kind'], e['choice']) for e in big_offered(f)}
    for t, a, b in rules:
        if a not in opts or b not in opts or opts[a][0] == opts[b][0] or a in big or b in big: raise Wrong('the option rules block is damaged')
    return rules

def option_name(f, o):
    for e in sets(f) + big_offered(f):
        if (e['kind'], e['choice']) == o and e['base'] == BASE_SPRITE: return e['name'].decode('ascii', 'replace')
    return '%s %d' % (KIND_NAMES_SET.get(o[0], 'kind %d' % o[0]), o[1])

def rule_text(f, r):
    return '%s %s %s' % (option_name(f, r[1]), RULE_WORDS[r[0]], option_name(f, r[2]))

def broken_rules(rules, on, hard_only=False):
    """The rules a set of options {(kind, choice)} breaks; with hard_only, not those the menu alone keeps to."""
    out = []
    for r in rules:
        t, a, b = r
        if hard_only and t & RULE_MENU_ONLY: continue
        if (t & ~RULE_MENU_ONLY == RULE_EXCLUDES and a in on and b in on) or (t & ~RULE_MENU_ONLY == RULE_NEEDS and a in on and b not in on):
            out.append(r)
    return out

def line_rules(f, rules, ram_top=None):
    """The rules in the menu's own terms, as its description carries them: (type, line A, state A, line B, state B)."""
    opts = rule_options(f, ram_top)
    return [(t & ~RULE_MENU_ONLY,) + opts[a] + opts[b] for t, a, b in rules]

def menu_settle(states, rules, keyed):
    """What firmware/menu.asm does after line keyed's key has changed its state, with the description's rules (line_rules):
    lines are changed until every rule is kept, never the keyed line or one already changed, each line at most once. Returns the
    lines it changed, [(line, on)], or None when the rules cannot be kept that way, and then every set and toggle is off
    (a writer makes sure that never happens). The spec's "The menu" has the same steps."""
    kept = {keyed}; also = []
    def note(line, on):
        for k, (l_, _) in enumerate(also):
            if l_ == line: also[k] = (line, on); return
        also.append((line, on))
    changed = True
    while changed:
        changed = False
        for t, la, sa, lb, sb in rules:
            a = states[la] == sa; b = states[lb] == sb
            if t == RULE_EXCLUDES and a and b:
                if lb not in kept: off = lb
                elif la not in kept: off = la
                else: return None
                states[off] = 0; kept.add(off); note(off, False); changed = True
            elif t == RULE_NEEDS and a and not b:
                if lb in kept:
                    if la in kept: return None
                    states[la] = 0; kept.add(la); note(la, False)
                else:
                    states[lb] = sb; kept.add(lb); note(lb, True)
                changed = True
    return also

def menu_key(states, line, counts, rules):
    """A set's or toggle's key, with the main line on: the line steps (a toggle turns on or off), then the rules are kept.
    counts: {line: how many sets it steps through, 1 for a toggle}. Returns menu_settle's list, or None."""
    states[line] = (states[line] + 1) % (counts[line] + 1)
    also = menu_settle(states, rules, line)
    if also is None:
        for l_ in counts: states[l_] = 0
    return also

def option_bits(st, e):
    """{bank: the bitmap of what option e changes, as an int}."""
    return {b: int.from_bytes(chunk[:BITMAP], 'big') for b, chunk in read_set(st, e)[1]}

def overlap(x, y):
    return any(b in y and x[b] & y[b] for b in x)

def rules_report(f, st, rules):
    """What a writer must know of a patch's rules, or Wrong: the menu's states, from all off, by its keys, every one keeping
    the rules and every option reachable; every pair of options that can be on together changing different bytes; every
    toggle apart from every trainer's POKEs; and whether a reader without OPR1, holding two at once with no rules, could
    make a combination the rules forbid that would neither play by them nor be refused for overlapping."""
    lines = menu_lines(f); opts = rule_options(f); lr = line_rules(f, rules)
    counts = {i: (len(p) if k == 2 else 1) for i, (k, _, _, p) in enumerate(lines) if k in (2, 3)}
    by_state = {v: o for o, v in opts.items()}
    entry = {(e['kind'], e['choice']): e for e in sets(f) + big_offered(f) if e['base'] == BASE_SPRITE}
    big = set(entry) - {(e['kind'], e['choice']) for e in sets(f)}
    bits = {o: option_bits(st, entry[o]) for o in opts}
    order = sorted(counts)
    total = 1
    for l_ in order: total *= counts[l_] + 1
    if total > STATES_MAX: raise Wrong('the menu has %d states, more than a writer checks, %d' % (total, STATES_MAX))
    def on_of(states): return {by_state[(l_, states[l_])] for l_ in order if states[l_]}
    start = tuple(0 for _ in range(len(lines))); seen = {start}; todo = [start]; reached = set()
    while todo:
        s = todo.pop()
        for l_ in order:
            t = list(s); also = menu_key(t, l_, counts, lr)
            if also is None: raise Wrong('the rules cannot be kept when %s is keyed from %s' % (lines[l_][1], sorted(option_name(f, o) for o in on_of(s)) or 'all off'))
            if broken_rules(rules, on_of(t)): raise Wrong('the menu would break a rule')
            t = tuple(t)
            if t not in seen: seen.add(t); todo.append(t)
    for s in seen: reached |= on_of(s)
    missing = [o for o in opts if o not in reached]
    if missing: raise Wrong('the rules leave %s impossible to turn on' % option_name(f, missing[0]))
    import itertools
    allowed = []
    for combo in itertools.product(*[range(counts[l_] + 1) for l_ in order]):
        on = {by_state[(l_, v)] for l_, v in zip(order, combo) if v}
        if not broken_rules(rules, on): allowed.append(on)
    together = set()
    for on in allowed:
        for x in on:
            for y in on:
                if x < y: together.add((x, y))
    for x, y in sorted(together):
        if overlap(bits[x], bits[y]): raise Wrong('%s and %s can be on together but change the same bytes' % (option_name(f, x), option_name(f, y)))
    for t_ in trainers(f):
        for b, o, v in t_[2]:
            for x in opts:
                if x[0] in TOGGLE_KINDS and b in bits[x] and bits[x][b] >> (BANK - 1 - o) & 1:
                    raise Wrong('trainer %r writes a byte toggle %r changes' % (t_[1], option_name(f, x)))
    old = []                                          # what a reader without OPR1 can make: two on at most, no rules
    for combo in itertools.product(*[range(counts[l_] + 1) for l_ in order]):
        on = {by_state[(l_, v)] for l_, v in zip(order, combo) if v}
        if on & big or len(on) > OLD_HOLD or not broken_rules(rules, on): continue    # a reader without OPR1 knows no SET3 either
        if any(overlap(bits[x], bits[y]) for x in on for y in on if x < y): continue     # refused there before any file
        hard = broken_rules(rules, on, hard_only=True)
        if hard: old.append((sorted(on), hard))
    return dict(allowed=allowed, reached=len(seen), old_unsafe=old, lines=lr)

def resolve_option(f, name):
    """An option by its name on the menu, or KIND:NAME (colours, language, toggle) when two share a name: (kind, choice)."""
    kind = None
    if ':' in name and name.split(':', 1)[0] in ('colours', 'language', 'toggle'):
        kind, name = name.split(':', 1)
    found = [o for o in rule_options(f) if option_name(f, o) == name and (kind is None or KIND_NAMES_SET[o[0]] == kind)]
    if not found: raise Wrong('this patch offers no option called %s' % name)
    if len(found) > 1: raise Wrong('two options are called %s: name it as colours:, language: or toggle:' % name)
    return found[0]

def rules_block(rules):
    return bytes((len(rules),)) + b''.join(bytes((t,) + a + b) for t, a, b in rules)

def set_rules(f, game, rules, check_all=True):
    """The patch with OPR1 holding rules, [(type, option, option)], each option (kind, choice) or a name resolve_option
    takes; [] writes the block with no rule, which lifts the two-at-once limit on its own; None removes the block. OPT1's
    bit 2 is set only when a reader without OPR1 could make a combination the rules forbid that it would not refuse.
    With check_all, every combination the rules allow is built and checked against its CRC. The same nonce and key."""
    st, bl = check_key(f, game)[:2]
    out = [[t, d] for t, d in bl if t != RULES_TAG]
    out[0] = [b'OPT1', bytes((out[0][1][0], out[0][1][1] & ~OPT_RULES, out[0][1][2]))]
    if rules is None: return seal(f[:CHECK_AT], out, st)
    plain = seal(f[:CHECK_AT], out, st)
    made = []
    for t, a, b in rules:
        a = a if isinstance(a, tuple) else resolve_option(plain, a); b = b if isinstance(b, tuple) else resolve_option(plain, b)
        if t & ~RULE_MENU_ONLY not in (RULE_EXCLUDES, RULE_NEEDS) or t & ~(RULE_MENU_ONLY | 3): raise Wrong('a rule is excludes, needs or implies')
        if a == b: raise Wrong('a rule names %s twice' % option_name(plain, a))
        if (t, a, b) in made: raise Wrong('a rule is given twice')
        fifth = [e for e in sets(plain) if e['kind'] in TOGGLE_KINDS and e['base'] == BASE_SPRITE][TOGGLES_OLD:]
        if any((e['kind'], e['choice']) in (a, b) for e in fifth):
            raise Wrong('a rule cannot name the toggle after the fourth: a loader before 26.12.31 refuses the patch as damaged. Put one without a rule last')
        made.append((t, a, b))
    if len(made) > RULES_MAX: raise Wrong('a patch has at most %d rules' % RULES_MAX)
    at = max(i for i, (t, _) in enumerate(out) if t in (b'INF1', b'TRN1', SET_TAG, HELP_TAG, b'TGT1')) + 1
    out.insert(at, [RULES_TAG, rules_block(made)])
    g = seal(f[:CHECK_AT], out, st)
    rules_of(g)
    report = rules_report(g, st, made)
    if report['old_unsafe']:
        out[0] = [b'OPT1', bytes((out[0][1][0], out[0][1][1] | OPT_RULES, out[0][1][2]))]
        g = seal(f[:CHECK_AT], out, st)
    if check_all:
        for on in report['allowed']:
            apply(g, game=game, colours=next((option_name(g, o) for o in on if o[0] == KIND_COLOURS), None),
                  language=next((option_name(g, o) for o in on if o[0] == KIND_LANGUAGE), None),
                  toggles=[option_name(g, o) for o in sorted(on) if o[0] in TOGGLE_KINDS])
    g = bytes(g); set_rules.report = report
    return g

def check_structure(bl):
    """Everything that can be checked without the game, in the order a loader meets it: the first step of every route."""
    tags = [t for t, _ in bl]; indices = set()
    for need in (b'OPT1', b'INF1', b'OUT1', b'NEX1', b'SIT1'):
        if tags.count(need) != 1: raise Wrong('a required block is missing or repeated')
    d = dict(bl)
    opt = d[b'OPT1']
    if len(opt) != 3: raise Wrong('the options block must be 3 bytes')
    if opt[2] > 111: raise Wrong('the options block names a bank that cannot be')
    if opt[0] > LOADER_LEVEL or opt[1] & ~LOADER_FLAGS: raise Wrong('this patch needs a newer loader')
    if len(d[b'OUT1']) != 8: raise Wrong('the output block has the wrong length')
    count = kinds = snaps = singles = 0; tapes = set(); served = []; streams = set()
    for t, data in bl:
        if t == b'TGT1':
            e = parse_target(data)
            if e['index'] != count or count >= TARGETS_MAX: raise Wrong('a target block is out of place')
            count += 1; kinds += readable(e); snaps += e['kind'] in SNAPSHOT_KINDS; singles += e['kind'] in KIND_NAMES
            if is_tape(e) and readable(e): tapes.add(e['index'])
        elif t == b'TRN1': parse_trn1(data)
        elif t in (SET_TAG, BIG_TAG):
            index = parse_set(data, t == BIG_TAG)['stream']
            if index in indices: raise Wrong('a set repeats a stream index')
            indices.add(index)
        elif t == TAPE_TAG:
            e = parse_tap1(data)
            if e['stream'] in streams: raise Wrong('a tape block repeats a stream index')
            streams.add(e['stream']); served += e['targets']
    if not kinds: raise Wrong('this patch needs a newer loader' if count else 'a required block is missing or repeated')
    if b'SCR1' in tags and opt[0] < 2: raise Wrong('a patch with a loading screen must say level 2 or above')
    if len(served) != len(set(served)) or set(served) != tapes: raise Wrong('a tape block does not match the tape targets')
    if tapes and not snaps and not opt[1] & OPT_TAPE: raise Wrong('a patch with only tape targets must say so in its options block')
    if kinds and not singles and not opt[1] & OPT_TAPE_SET: raise Wrong('a patch with only sets of tape files must say so in its options block')
    if tags.count(RULES_TAG) > 1: raise Wrong('the option rules block is repeated')
    if tags.count(REJECT_TAG) > 1: raise Wrong('the known-dumps block is repeated')
    if REJECT_TAG in tags: parse_rejects(d[REJECT_TAG])
    if RULES_TAG in tags: parse_rules(d[RULES_TAG])
    elif opt[1] & OPT_RULES: raise Wrong('the options block asks for option rules the patch does not have')
    plain = {parse_set(x)['stream'] for t, x in bl if t == SET_TAG}
    offered_big = None
    for t, x in bl:
        if t == BIG_TAG:
            e = parse_set(x, True)
            if e['top'] < opt[2] or not set(e['table']) <= plain: raise Wrong('a set block is damaged')
            if e['base'] == BASE_SPRITE and e['kind'] in BIG_KINDS:
                if offered_big is None: offered_big = e
                elif e['kind'] == offered_big['kind'] and (e['top'], e['added'], e['table']) != (offered_big['top'], offered_big['added'], offered_big['table']):
                    raise Wrong('a set block is damaged')     # alternatives on one line: one need, one set of banks, one table
    if offered_big is not None and any(parse_set(x)['kind'] == offered_big['kind'] and parse_set(x)['base'] == BASE_SPRITE for t, x in bl if t == SET_TAG):
        raise Wrong('a set block is damaged')                # a SET3's kind's line is its own

class Opened(tuple):
    """What check_key found: (stream, blocks, .nex CRC, .nex length), with .master and .target."""
    master = None; target = None

def check_key(f, game):
    """The one validation route: every check before anything is decompressed. The file's shape, then the game against each
    target entry of its length, the master key, the keyed check over the file. Returns an Opened."""
    nonce, bl = blocks(f)
    check_structure(bl)
    base = None; found = None; master = None
    for t, d in bl:
        if t != b'TGT1': continue
        e = parse_target(d)
        if not matches(e, game): continue
        if base is None: base = dump_state(nonce, game)
        plain = base.block(b'TGT1', e['index'])(e['wrap'])
        if plain[:8] == WRAP_CHECK:
            found, master = e, plain[8:]
            break
    if found is None:
        why = reject_for(f, game)
        if why: raise Wrong('this dump is known not to work: %s' % why)
        if isinstance(game, FileSet): raise Wrong('these are not the files this patch was made for')
        for t, d in bl:
            if t == b'TGT1':
                e = parse_target(d)
                if readable(e) and len(e['files']) > 1 and e['length'] == len(game):
                    raise Wrong('this patch also needs %s beside it' % ', '.join(nm for nm, _, _ in e['files'][1:]))
        raise Wrong('this is not the game file this patch was made for')
    st = key_state(nonce, master)
    if check_value(f, st) != f[CHECK_AT:HEADER]: raise Wrong('this patch file is damaged')
    crc, size = struct.unpack('<II', st.block(b'OUT1')(dict(bl)[b'OUT1']))
    done = Opened((st, bl, crc, size)); done.master = master; done.target = found
    return done

def read_screen(bl, st, header):
    """What lies between the .nex's header and its banks, from its SCR1 blocks: one for each 16K, as the header sizes it."""
    size = screen_size(header[10]); chunks = (size + SCREEN_CHUNK - 1) // SCREEN_CHUNK; parts = {}
    for tag, d in bl:
        if tag != b'SCR1': continue
        if len(d) < 3: raise Wrong('a screen block is too short')
        k, n = struct.unpack_from('<BH', d)
        if k >= chunks or k in parts: raise Wrong('a screen block is out of range')
        room = min(SCREEN_CHUNK, size - k * SCREEN_CHUNK)
        if n > room or (not n and len(d) != 3): raise Wrong('a screen block is the wrong length')
        plain = unzx0(st.block(b'SCR1', k)(d[3:]), n) if n else b''
        if len(plain) != n: raise Wrong('a screen block is the wrong length')
        parts[k] = plain + bytes(room - n)
    if len(parts) != chunks: raise Wrong('a screen block is missing')
    return b''.join(parts[k] for k in range(chunks))

def extended_header(header, e):
    """The .nex header with SET3 option e's banks added: each one's flag, the count, and byte 8 if one is above a 1MB Next's."""
    h = bytearray(header)
    for b in e['added']:
        if h[18 + b]: raise Wrong('a set adds a bank the .nex already lists')
        h[18 + b] = 1
    h[9] += len(e['added'])
    if any(b > NEXT_1MB for b in e['added']): h[8] = 1
    return h

def apply(f, z80=None, game=None, banks=None, colours=None, chosen=None, language=None, toggles=(), ram_top=None, carrier=False, info=None):
    """The .nex, from the patch and the player's snapshot; raises Wrong otherwise.
    Nothing is decompressed or written until the key and the keyed check pass, which is
    what keeps a damaged file away from a decompressor with no bounds checks.
    colours, language: a set of each kind, by name, a SET3 option among them. chosen: trainers to apply, by number from 1
    or by name, after the output's checksum. ram_top: the highest 16K bank of the machine it is for (NEXT_1MB, NEXT_2MB),
    or None not to check: an option that needs more is refused. carrier: with nothing chosen, the file a menu .nex starts
    from when it carries the SET3 option: its banks added and its chunks for them applied, and nothing else. info: a dict
    given gets what apply_packed needs: each BNK1 bank's decrypted stream, the banks a chosen set or trainer changes,
    the highest bank the build needs, and the chosen sets, each with its chunks' streams."""
    if game is None:
        with open(z80, 'rb') as g: game = g.read()
    opened = check_key(f, game); st, bl, crc, size = opened[:4]
    header = unzx0(st.block(b'NEX1')(dict(bl)[b'NEX1']), 512)
    if len(header) != 512 or header[:4] != b'Next': raise Wrong('the .nex header is damaged')
    if any(header[18 + b] for b in range(dict(bl)[b'OPT1'][2] + 1, 112)): raise Wrong('the options block says less memory than the .nex lists')
    if ram_top is not None and dict(bl)[b'OPT1'][2] > ram_top: raise Wrong('this patch needs a 2MB Next')
    d = dict(bl)[b'SIT1']
    table = unzx0(st.block(b'SIT1')(d), SITE_TABLE_MAX) if d else b''
    whole = {}; streams = {}
    for tag, d in bl:
        if tag == b'BNK1':
            if len(d) < 3: raise Wrong('a bank block is too short')
            b, n = struct.unpack_from('<BH', d)
            if n > BANK or b >= 112 or b in whole: raise Wrong('a bank block is out of range')
            if not header[18 + b]: raise Wrong('a bank block is for a bank the .nex does not list')
            if not n and len(d) != 3: raise Wrong('a bank block is the wrong length')
            streams[b] = st.block(b'BNK1', b)(d[3:]) if n else b''
            whole[b] = (unzx0(streams[b], n) if n else b'')
            if len(whole[b]) != n: raise Wrong('a bank has the wrong length')
    selected = []; picked = []
    for kind, wanted in ((KIND_COLOURS, colours), (KIND_LANGUAGE, language)):
        if wanted is None: continue
        found = [e for e in offered(f, kind, big=True) if e['name'] == wanted.encode()]
        if not found: raise Wrong('this patch has no %s set called %s' % (KIND_NAMES_SET[kind], wanted))
        if not fits(f, found[0], ram_top): raise Wrong('%s: %s' % (wanted, NEEDS_HELP))
        found[0]['streams'] = {}
        selected.append(read_set(st, found[0], found[0]['streams'])); picked.append(found[0])
    on = offered(f, KIND_TOGGLE) + offered(f, KIND_TOGGLE_LOGIC)
    on = sorted(on, key=lambda e: [x['stream'] for x in sets(f)].index(e['stream']))[:TOGGLES_MAX]
    for wanted in toggles or ():
        found = [e for e in on if e['name'] == wanted.encode()]
        if not found: raise Wrong('this patch has no toggle called %s' % wanted)
        found[0]['streams'] = {}
        selected.append(read_set(st, found[0], found[0]['streams'])); picked.append(found[0])
    rules = rules_of(f)
    if rules:
        broken = broken_rules(rules, {(e['kind'], e['choice']) for e in picked}, hard_only=True)
        if broken: raise Wrong('the patch\'s rules do not allow that: %s' % rule_text(f, broken[0]))
    for i, one in enumerate(selected):
        for two in selected[i + 1:]:
            other = dict(two[1])
            for b, chunk in one[1]:
                if b in other and any(x & y for x, y in zip(chunk[:BITMAP], other[b][:BITMAP])): raise Wrong('two sets chosen together change the same bytes')
    big = next((e for e in picked if e.get('big')), None)
    if carrier:
        if picked or chosen: raise Wrong('a carrier has nothing chosen')
        big = (big_offered(f) or [None])[0]
        if big is None: raise Wrong('this patch has no option with banks of its own')
        if not fits(f, big, ram_top): raise Wrong('%s: %s' % (big['name'].decode('ascii', 'replace'), NEEDS_HELP))
        whole_crc, big_chunks = read_set(st, big)
        selected = [(whole_crc, [(b, c) for b, c in big_chunks if b in big['added']])]
    base_header = header
    if big is not None: header = extended_header(header, big)
    if banks is None:
        snap = game_snapshot(opened, game); banks = snap.banks
        if any(not header[18 + b] for b in getattr(snap, 'extra', ())): raise Wrong('a tape table writes a bank the .nex does not list')
    have = {k_: bytearray(v) for k_, v in banks.items()}
    if table:
        if len(table) < 2: raise Wrong('the patch site table is damaged')
        count = struct.unpack_from('<H', table)[0]; i = 2
        for _ in range(count):
            if i + 5 > len(table): raise Wrong('the patch site table is damaged')
            b, o, l = struct.unpack_from('<BHH', table, i); i += 5
            if b not in have or b >= 112 or not header[18 + b] or b in whole or o + l > BANK or i + l > len(table):
                raise Wrong('a patch site is out of range')
            have[b][o:o + l] = table[i:i + l]; i += l
        if i != len(table): raise Wrong('the patch site table is damaged')
    out = bytearray(header) + read_screen(bl, st, header); offs = {}
    for b in ORDER:
        if header[18 + b]:
            offs[b] = len(out)
            if b in whole: out += whole[b] + bytes(BANK - len(whole[b]))
            elif big is not None and b in big['added']: out += bytes(BANK)
            elif b in have and len(have[b]) == BANK: out += have[b]
            else: raise Wrong('bank %d is in neither the patch nor the snapshot' % b)
    if len(out) != size + (BANK * len(big['added']) if big is not None else 0): raise Wrong('the rebuilt .nex fails its checksum')
    expected = crc
    if carrier: expected = big['carrier']
    elif big is not None:
        expected = selected[picked.index(big)][0]
        for e, (set_crc, _) in zip(picked, selected):
            if e is big: continue
            if e['stream'] not in big['crcs']: raise Wrong('a set is damaged')
            expected ^= big['crcs'][e['stream']] ^ selected[picked.index(big)][0]
    else:
        for set_crc, _ in selected: expected ^= set_crc ^ crc
    for n, (set_crc, chunks) in enumerate(selected):
        mine = carrier or (n < len(picked) and picked[n] is big)
        for b, chunk in chunks:
            if b not in offs or (not mine and not base_header[18 + b]): raise Wrong('a set is out of range')
            for place, o in enumerate(chunk_offsets(chunk), BITMAP): out[offs[b] + o] = chunk[place]
    if zlib.crc32(bytes(out)) != expected: raise Wrong('the rebuilt .nex fails its checksum')
    written = {}
    for _, chunks in selected[len(selected) - len(toggles or ()):]:
        for b, chunk in chunks: written[b] = bytes(x | y for x, y in zip(written.get(b, bytes(BITMAP)), chunk[:BITMAP]))
    for b, o, v in chosen_pokes(f, chosen):
        if b not in offs: raise Wrong('a trainer POKE is in a bank the build does not have')
        if b in written and written[b][o >> 3] & (0x80 >> (o & 7)): raise Wrong('a trainer and a toggle chosen together change the same byte')
        out[offs[b] + o] = v
    if info is not None:
        info.update(streams=streams, touched={b for _, chunks in selected for b, _ in chunks} | {b for b, _, _ in chosen_pokes(f, chosen)},
                    top=option_top(f, big), opened=opened, sets=picked)
    return bytes(out)

# ---------------------------------------------------------------- a packed .nex

PAK_TAG = b'PAK1'     # optional: for each BNK1 bank its CRC term and its stream's CRC-32, so a reader need not decode it
PKS_TAG = b'PKS1'     # optional, one for each set with a chunk on a BNK1 bank or a bank it adds: each such chunk's term and its stream's CRC-32
PAK_STUB = os.path.join(HERE, '..', 'firmware', 'pakstub.bin')   # assembled from firmware/pakstub.asm
PAK_PARAMS = 10; PAK_LIST_END = 0x1D00; PAK_ROOM = (0x1E00, 0x2000); PAK_TAIL = 0x2000; PAK_ENTRY = 0xC000

def crc_term(data, reg=0):
    """The CRC-32 register after data, from reg, as a reader runs it before the final inversion."""
    return zlib.crc32(data, reg ^ 0xFFFFFFFF) ^ 0xFFFFFFFF

def pak_entries(st, bl):
    """{bank: (its CRC term, its stream's CRC-32)} for each BNK1 block: the term of the whole 16K bank as built (zeros
    after its data) from a register of 0, and the CRC-32 of its stream decrypted, as a packed .nex holds it."""
    out = {}
    for tag, d in bl:
        if tag != b'BNK1': continue
        b, n = struct.unpack_from('<BH', d)
        stream = st.block(b'BNK1', b)(d[3:]) if n else b''
        out[b] = (crc_term((unzx0(stream, n) if n else b'').ljust(BANK, b'\0')), zlib.crc32(stream))
    return out

def pak_bytes(entries):
    return bytes((len(entries),)) + b''.join(struct.pack('<BII', b, *entries[b]) for b in sorted(entries))

def parse_pak(d):
    """PAK1, decrypted: {bank: (term, stream CRC)}, or Wrong."""
    if not d or len(d) != 1 + 9 * d[0]: raise Wrong('the packed banks block is damaged')
    out = {}
    for i in range(d[0]):
        b, t, c = struct.unpack_from('<BII', d, 1 + 9 * i)
        if b >= 112 or b in out: raise Wrong('the packed banks block is damaged')
        out[b] = (t, c)
    return out

def pks_blocks(st, bl):
    """The PKS1 blocks (spec, "PKS1"): for each SET2 block with a chunk on a BNK1 bank, and each SET3 block with a chunk on
    a bank it adds (since 26.12.04) or on a BNK1 bank (since 26.12.05), in file order, its stream index, then, encrypted,
    a count and for each such chunk its bank, the term of the bytes it changes (the bank's term with the chunk applied
    XOR without, a bank a SET3 adds being zeros without), and the CRC-32 of its stream decrypted."""
    whole = {}
    for tag, d in bl:
        if tag != b'BNK1': continue
        b, n = struct.unpack_from('<BH', d)
        whole[b] = (unzx0(st.block(b'BNK1', b)(d[3:]), n) if n else b'').ljust(BANK, b'\0')
    out = []
    for tag, d in bl:
        if tag not in (SET_TAG, BIG_TAG): continue
        e = parse_set(d, tag == BIG_TAG); streams = {}; entries = {}
        base = {**whole, **{b: bytes(BANK) for b in e['added']}} if e['big'] else whole
        for b, chunk in read_set(st, e, streams)[1]:
            if b not in base: continue
            new = bytearray(base[b])
            for place, o in enumerate(chunk_offsets(chunk), BITMAP): new[o] = chunk[place]
            entries[b] = (crc_term(base[b]) ^ crc_term(bytes(new)), zlib.crc32(streams[b]))
        if entries: out.append(bytes((e['stream'],)) + st.block(PKS_TAG, e['stream'])(pak_bytes(entries)))
    return out

def pks_of(f, st, wanted):
    """{set's stream index: {bank: (term, stream CRC)}} for the stream indices wanted, from the first PKS1 block for each,
    as the dot command reads them: one of another length than 1 + 9n, n at most 112, is taken as none; a bank of 112 or
    above, or given twice, is damage."""
    out = {}
    for tag, d in blocks(f)[1]:
        if tag != PKS_TAG or not d or d[0] not in wanted or d[0] in out: continue
        x = st.block(PKS_TAG, d[0])(d[1:])
        out[d[0]] = parse_pak(x) if x and x[0] <= 112 and len(x) == 1 + 9 * x[0] else {}
    return out

def with_pak(f, game):
    """The patch with PAK1 and its PKS1 blocks (spec, "PAK1", "PKS1"), worked out from its BNK1 and SET2 blocks: the
    same nonce, key and other blocks, a new check value. Any it had are replaced, so it writes the same bytes again. Its
    builds are unchanged, byte for byte."""
    st, bl = check_key(f, game)[:2]
    out = [[t, d] for t, d in bl if t not in (PAK_TAG, PKS_TAG)]
    out.append([PAK_TAG, st.block(PAK_TAG)(pak_bytes(pak_entries(st, bl)))])
    out += [[PKS_TAG, d] for d in pks_blocks(st, bl)]
    return seal(f[:CHECK_AT], out, st)

def pak_spare(header, m0):
    """The banks the packed .nex may keep streams in besides its own (spec, "A packed .nex"), highest first: those from 8
    below the highest the build lists that it does not list, but M0 and the two lowest others (a chunk's pages may be
    there, pak_chunks)."""
    holes = [b for b in range(8, 112) if not header[18 + b] and b != m0]
    top = max(b for b in range(112) if header[18 + b])
    return sorted((b for b in holes[2:] if b < top), reverse=True)

def pak_layout(packable, lengths, tail_end, spare=(), selfish=()):
    """Where each packed bank's stream lies: ({bank: (region, offset)}, [banks that must be written whole]). The streams
    are placed from the highest bank down, each whole and right-aligned in what is left of the first region opened that
    has the room (since 26.12.04; before, only the last one opened). The regions are opened in this order, as they are
    needed: M0's second page (region None, room up to tail_end, open from the start), the spare banks (pak_spare, which no stream is decoded
    into, so any bank's stream may be there), then the packable banks from the top, 16K each, which must be above the
    stream's own bank: when the next would be that bank or below, the bank is written whole, and that region is not
    opened. But a bank of selfish, one with no BNK1 stream (since 26.12.04), whose stream (its chunk's) no region opened
    has the room for, and that is at most 16K, is opened as a region itself and holds it: the stub decodes a bank's chunk
    before the bank. That region is not opened again in its turn."""
    order = sorted(packable, reverse=True)
    seq = [None] + list(spare) + order
    room = {None: tail_end}; opened = [None]; nxt = 1; placed = {}; raw = []; own = set()   # M0's page open from the start
    for b in order:
        n = lengths[b]
        if not n: continue
        r = next((r for r in opened if room[r] >= n), 'none')
        if r == 'none' and b in selfish and n <= BANK:
            r = b; own.add(b); opened.append(b); room[b] = BANK
        while r == 'none':
            while nxt < len(seq) and (seq[nxt] in raw or seq[nxt] in own): nxt += 1
            if nxt == len(seq) or (seq[nxt] is not None and seq[nxt] not in spare and seq[nxt] <= b):
                raw.append(b); break
            r = seq[nxt]; nxt += 1
            opened.append(r); room[r] = tail_end if r is None else BANK
            if room[r] < n: r = 'none'
        else:
            room[r] -= n; placed[b] = (r, room[r])
    return placed, raw

def pak_m0(header, m0, ram_top, shadow):
    """M0, the bank of the packed .nex's stub: m0, the bank after the most the game needs, if the Next has it; otherwise
    the lowest from 8 the build does not list, after the entry bank in .nex order when the shadow is used (its bytes are
    the entry bank's, and M0 is written in its own place); None for none (spec, "A packed .nex")."""
    top = NEXT_2MB if ram_top is None else ram_top
    if m0 <= top: return m0
    for b in range(8, top + 1):
        if not header[18 + b] and (not shadow or header[139] < 8 or b > header[139]): return b
    return None

def pak_refusal(header, m0, sp, pc):
    """Why a build is not packed, or None: then the bare .nex is written."""
    why = menu_refusal(header, m0)
    if why: return why
    if pc < PAK_ENTRY: return 'its start address is not in its entry bank'
    return None

def apply_enter(f, game, chosen=None, colours=None, language=None, toggles=(), ram_top=NEXT_2MB, pack_path=None):
    """What the dot command writes on ENTER with the clash fix on, on a Next whose highest 16K bank is ram_top, with an
    8K page to spare: the packed .nex when the build can be packed, otherwise the bare .nex. pack_path: the pack's
    absolute path, its check passed: with its toggle on, written at nxb's BANK:OFFSET (with_pack_path)."""
    d = apply_packed(f, game, chosen, colours, language, toggles, ram_top) or \
        apply(f, game=game, colours=colours, chosen=chosen, language=language, toggles=toggles, ram_top=ram_top)
    return with_pack_toggle(f, d, toggles, pack_path)

def with_pack_toggle(f, nex, toggles, pack_path):
    """A bare or packed .nex with the pack's path in, as the dot command writes it after the output's CRC: only with the
    pack's toggle among toggles and a path, its check passed."""
    p = pack_of(f)
    return nex if pack_path is None or p is None or p['name'] not in (toggles or ()) else with_pack_path(f, nex, pack_path)

def pak_trainer_banks(f, ram_top):
    """The banks any trainer the menu offers changes, chosen or not: a packed .nex writes them whole, so that a build kept
    by the dot command's cache can take any of them later; and the bank of a pack's path (pack_bank), so that the dot
    command can write the path into the file."""
    shown = sum(1 for line in menu_lines(f, NEXT_2MB if ram_top is None else ram_top) if line[0] == 0)
    return {b for b, _, _ in chosen_pokes(f, list(range(1, shown + 1)))} | ({pack_bank(f)} - {None})

def pak_chunks(f, st, info, header, m0, ram_top, pokes, shadow_high=False):
    """({bank: its chunk's stream} for each bank the stub can apply a chosen set's chunk to, the three 8K pages it decodes
    a chunk into), or ({}, ()): one chunk on the bank, with a PKS1 entry for it, of any chosen set on a BNK1 bank (a
    SET3's since 26.12.05) or (since 26.12.04) of the SET3 on a bank it adds; not a bank a trainer changes (pokes), nor
    the entry bank. The pages: S1 and S2, the two lowest banks from 8 up that the build does not list, besides M0, on this
    Next, give 2 x S1, 2 x S1 + 1 and 2 x S2; or (since 26.12.05) with S1 alone, 2 x S1, 2 x S1 + 1 and M0's second page,
    2 x M0 + 1, unless the shadow is in that page (shadow_high), as the stub would decode over it."""
    pks = pks_of(f, st, {e['stream'] for e in info['sets']})
    count = {}
    for e in info['sets']:
        for b in e['streams']: count[b] = count.get(b, 0) + 1
    out = {b: s for e in info['sets'] for b, s in e['streams'].items()
           if count[b] == 1 and b in pks.get(e['stream'], {}) and b not in pokes and b != header[139]
           and (b in info['streams'] or (e.get('big') and b in e['added']))}
    top = NEXT_2MB if ram_top is None else ram_top
    scratch = [b for b in range(8, top + 1) if not header[18 + b] and b != m0][:2]
    if out and len(scratch) == 2: return out, (2 * scratch[0], 2 * scratch[0] + 1, 2 * scratch[1])
    if out and scratch and not shadow_high: return out, (2 * scratch[0], 2 * scratch[0] + 1, 2 * m0 + 1)
    return {}, ()

def apply_packed(f, game, chosen=None, colours=None, language=None, toggles=(), ram_top=None, bare=None):
    """The packed .nex (spec, "A packed .nex") for these choices, or None when the build is not packed and the bare .nex
    is the one. The bare .nex with each BNK1 bank no trainer the menu offers changes (pak_trainer_banks) left out, and no
    chosen set either unless it is one the stub applies (pak_chunks), its stream lying instead, decrypted, in a bank
    above it or in M0 (pak_m0), followed by its chunk's stream, whose stub decodes them before it starts the build. So
    too each bank a chosen SET3 adds whose chunk the stub applies, with no stream of its own; such a bank, or a BNK1 bank
    with no stream, may hold its chunk's stream itself (pak_layout)."""
    info = {}
    full = apply(f, game=game, colours=colours, chosen=chosen, language=language, toggles=toggles, ram_top=ram_top, info=info)
    if bare is not None and bare != full: raise Wrong('not the bare .nex for these choices')
    header = bytearray(full[:512])
    sp, pc = struct.unpack_from('<HH', header, 12)
    m0 = pak_m0(header, info['top'] + 1, ram_top, ((sp - STUB_SHADOW) & 0xFFFF) >= 0xC000)
    if m0 is None or pak_refusal(header, m0, sp, pc): return None
    streams = info['streams']
    pokes = pak_trainer_banks(f, ram_top)
    lo = ((sp - STUB_SHADOW) & 0xFFFF) - 0xC000; shadow = lo >= 0
    hi = lo + STUB_SHADOW
    chunks, pages = pak_chunks(f, info['opened'][0], info, header, m0, ram_top, pokes, shadow and lo >= PAK_TAIL)
    packable = sorted(b for b in set(streams) | set(chunks) if (b not in info['touched'] or b in chunks) and b not in pokes and b != header[139])   # the entry bank whole
    tail_end = BANK - PAK_TAIL
    if shadow and lo >= PAK_TAIL: tail_end = min(tail_end, lo - PAK_TAIL)
    if pages and pages[2] == 2 * m0 + 1: tail_end = 0       # M0's second page a chunk's (since 26.12.05): no streams there
    pieces = {b: streams.get(b, b'') + chunks.get(b, b'') for b in packable}
    spare = pak_spare(header, m0)
    placed, raw = pak_layout(packable, {b: len(pieces[b]) for b in packable}, tail_end, spare, {b for b in packable if not streams.get(b)})
    packed = [b for b in packable if b not in raw]
    if not any(b in chunks for b in packed): pages = ()
    regions = {reg for reg, _ in placed.values() if reg is not None}
    left_out = [b for b in packed if b not in regions]
    if len(left_out) <= len(regions & set(spare)): return None
    stub = bytearray(open(PAK_STUB, 'rb').read())
    listing = bytearray((len(packed),))
    for b in packed:
        if b in placed:
            reg, at = placed[b]; n = len(streams.get(b, b''))
            listing += struct.pack('<BBHH', b, 2 * m0 + 1 if reg is None else 2 * reg, at if n else 0xFFFF, at + n if b in chunks else 0xFFFF)
        else:
            listing += struct.pack('<BBHH', b, 0, 0xFFFF, 0xFFFF)
    end = len(stub) + len(listing)
    if end > PAK_LIST_END: return None
    free = ((end, PAK_LIST_END), PAK_ROOM)
    jump = pc - PAK_ENTRY
    if jump and not any(a <= jump and jump + 3 <= z for a, z in free): return None
    if shadow and lo < PAK_TAIL and (not any(a <= lo and hi <= z for a, z in free) or (jump and jump < hi and lo < jump + 3)): return None
    stub[-PAK_PARAMS:] = struct.pack('<BHHBB3B', 2 * m0, pc, sp, 2 * header[139], int(shadow), *(pages or (0, 0, 0)))
    m0_bank = bytearray(BANK)
    m0_bank[:end] = stub + listing
    if jump: m0_bank[jump:jump + 3] = bytes((0xC3, PAK_ENTRY & 255, PAK_ENTRY >> 8))
    offs = {}; at = 512 + screen_size(header[10])
    for b in ORDER:
        if header[18 + b]: offs[b] = at; at += BANK
    if shadow:
        e = offs[header[139]]
        m0_bank[lo:hi] = full[e + lo:e + hi]
    for b, (reg, o) in placed.items():
        if reg is None: m0_bank[PAK_TAIL + o:PAK_TAIL + o + len(pieces[b])] = pieces[b]
    region_bank = {r_: bytearray(BANK) for r_ in regions}
    for b, (reg, o) in placed.items():
        if reg is not None: region_bank[reg][o:o + len(pieces[b])] = pieces[b]
    out_header = bytearray(header)
    for b in left_out: out_header[18 + b] = 0
    for b in regions: out_header[18 + b] = 1
    out_header[18 + m0] = 1
    out_header[9] = sum(out_header[18:18 + 112])
    out_header[139] = m0
    if max([m0] + [p >> 1 for p in pages]) > 47: out_header[8] = 1
    out = bytearray(out_header) + full[512:512 + screen_size(header[10])]
    for b in ORDER:
        if not out_header[18 + b]: continue
        if b == m0: out += m0_bank
        elif b in regions: out += region_bank[b]
        else: out += full[offs[b]:offs[b] + BANK]
    return bytes(out)

# ---------------------------------------------------------------- the menu, and a .nex that carries it

MENU_TITLE = 54   # two bar rows of 27
HELP_TAG = b'HLP1'; HELP_MAX = 64; HELP_READ = 1024; MENU_ROW = 32; MENU_LINES = 10   # help: two rows of 32
STUB = os.path.join(HERE, '..', 'firmware', 'nxcstub.bin')   # assembled from firmware/nxcstub.asm, with firmware/menu.asm
STUB_RULES = os.path.join(HERE, '..', 'firmware', 'nxcstub2.bin')   # the same, with MENU_RULES: for a patch with OPR1
STUB_LANG = os.path.join(HERE, '..', 'firmware', 'nxcstub3.bin')   # with MENU_RULES and MENU_LANG: for a description with DESC_LANG
STUB_PARAMS = 8; STUB_DESC_END = 0x1D00; STUB_BLOCK = 57; MENU_ENTRY = 0xC000; NO_DATA = 0xFFFFFF
STUB_SHADOW = 16; SHADOW_ROOM = ((0x1D40, 0x2000), (0x3F80, 0x4000))   # M0's room for .nexload's bytes below a stack in the entry bank

REJECT_TAG = b'REJ1'; REJECTS_MAX = 32; REJECT_TEXT_MAX = 64; REJECT_FIXED = 26   # dumps known not to work, and why

def parse_rejects(d):
    """REJ1's entries, [(kind, length, CRC-32, MD5 bytes, message)], or Wrong: every rule checked."""
    if not d or not 1 <= d[0] <= REJECTS_MAX: raise Wrong('the known-dumps block is damaged')
    out = []; i = 1
    for _ in range(d[0]):
        if i + REJECT_FIXED > len(d): raise Wrong('the known-dumps block is damaged')
        kind, length, crc = struct.unpack_from('<BII', d, i); md5 = d[i + 9:i + 25]; m = d[i + 25]; i += REJECT_FIXED
        text = d[i:i + m]; i += m
        if kind not in KIND_NAMES or not 1 <= m <= REJECT_TEXT_MAX or len(text) != m or any(not 32 <= c < 127 for c in text):
            raise Wrong('the known-dumps block is damaged')
        out.append((kind, length, crc, md5, text.decode('ascii')))
    if i != len(d): raise Wrong('the known-dumps block is damaged')
    return out

def rejects_of(f):
    """REJ1's entries, [] without one."""
    d = [x for t, x in blocks(f)[1] if t == REJECT_TAG]
    return parse_rejects(d[0]) if d else []

def reject_for(f, game, kind=None):
    """The message REJ1 gives for a game file, or any file of a set: one with an entry's length and, as a reader checks one
    or the other, its MD5 or CRC-32; None otherwise. kind: the file's, when known."""
    files = list(game) if isinstance(game, FileSet) else [game]
    for kind_, length, crc, md5, text in rejects_of(f):
        for x in files:
            if len(x) == length and (kind in (None, kind_)) and (hashlib.md5(x).digest() == md5 or zlib.crc32(x) == crc):
                return text
    return None

def reject_entry(data, kind, text):
    """One REJ1 entry for a dump's bytes, or Wrong if the message is not 1 to REJECT_TEXT_MAX printable ASCII characters."""
    raw = text.encode('ascii', 'replace') if isinstance(text, str) else bytes(text)
    if not 1 <= len(raw) <= REJECT_TEXT_MAX or not all(32 <= c < 127 for c in raw) or not text.isascii():
        raise Wrong('a known dump\'s message is 1 to %d printable ASCII characters' % REJECT_TEXT_MAX)
    if kind not in KIND_NAMES: raise Wrong('a known dump is a .z80, .sna, .tap or .tzx')
    return struct.pack('<BII', kind, len(data), zlib.crc32(data)) + hashlib.md5(data).digest() + bytes((len(raw),)) + raw

def set_rejects(f, game, dumps):
    """The patch with REJ1 naming dumps known not to work, [(bytes, kind, message)], after any it has; none at all removes
    the block. The same nonce and encrypted blocks, with a new check value. A dump a target accepts, or one named twice,
    is refused: a reader asks REJ1 only when no target takes the file."""
    st, bl = check_key(f, game)[:2]
    entries = rejects_of(f)
    have = {(k, n, md5) for k, n, _, md5, _ in entries}
    body = b''.join(struct.pack('<BII', k, n, c) + md5 + bytes((len(t),)) + t.encode() for k, n, c, md5, t in entries)
    for data, kind, text in dumps:
        key = (kind, len(data), hashlib.md5(data).digest())
        if key in have: raise Wrong('a known dump is named twice')
        for t in targets(f):
            if t['kind'] & ~KIND_SET == kind and t['length'] == len(data) and hashlib.md5(data).hexdigest() in target_md5s(t)[:1]:
                raise Wrong('a known dump is one this patch accepts')
        have.add(key); body += reject_entry(data, kind, text)
    if len(have) > REJECTS_MAX: raise Wrong('a patch can name at most %d known dumps' % REJECTS_MAX)
    out = [[t, d] for t, d in bl if t != REJECT_TAG]
    if have:
        at = max(i for i, (t, _) in enumerate(out) if t == b'TGT1') + 1
        out.insert(at, [REJECT_TAG, bytes((len(have),)) + body])
    return seal(f[:CHECK_AT], out, st)

def help_texts(f):
    """HLP1's lines as a reader takes them: from its first HELP_READ bytes, each value's first HELP_MAX characters, anything
    unprintable as ?. {} without the block."""
    body = dict(blocks(f)[1]).get(HELP_TAG, b'')[:HELP_READ]; out = {}
    for line in body.split(b'\n')[:-1] if body else ():
        k, eq, v = line.partition(b'=')
        if eq and k.decode('latin-1') not in out and v:
            out[k.decode('latin-1')] = ''.join(chr(c) if 32 <= c < 127 else '?' for c in v[:HELP_MAX])
    return out

def wrap_help(text):
    """A help text as two rows of MENU_ROW: a word that would cross the end of the first row starts the second, padded
    with spaces. Wrong if it is then longer than HELP_MAX or not printable ASCII."""
    if not text or '\n' in text or not text.isascii() or not text.isprintable(): raise Wrong('help is 1 to %d printable ASCII characters' % HELP_MAX)
    text = ' '.join(text.split())
    if len(text) > MENU_ROW and text[MENU_ROW] != ' ' and ' ' in text[:MENU_ROW]:
        cut = text.rindex(' ', 0, MENU_ROW)
        text = text[:cut].ljust(MENU_ROW) + text[cut + 1:]
    elif len(text) > MENU_ROW and text[MENU_ROW] == ' ':
        text = text[:MENU_ROW] + text[MENU_ROW + 1:]
    if len(text) > HELP_MAX: raise Wrong('help does not fit two rows of %d: %r' % (MENU_ROW, text))
    return text

def menu_lines(f, ram_top=None, on_labels=True):
    """The menu's lines as every reader shows them: [(kind, name, help key, payload)], kind 0 trainer, 1 the main line, 2 a
    kind of set (payload its SET2 entries, or its one SET3), 3 a toggle (payload its entry); trainers (payload their POKEs)
    fill what the main line, the kinds and the toggles leave of ten, at most TRAINERS_SHOWN. ram_top: a menu .nex for a
    machine whose highest 16K bank that is leaves out a SET3 option that needs more, as a reader before SET3 does; None
    keeps it. on_labels False: a toggle's line under its set's own name even with INF1's toggle_on_N (a menu .nex's stub
    does not invert a line, so it shows what a reader before the key shows)."""
    kinds = [(KIND_NAMES_SET[k], (colours_on(f) or colours_label(f)) if k == KIND_COLOURS else 'Language', [e for e in offered(f, k, big=True) if fits(f, e, ram_top)])
             for k in (KIND_COLOURS, KIND_LANGUAGE)]
    kinds = [x for x in kinds if x[2]]
    tg = [e for e in sets(f) if e['kind'] in TOGGLE_KINDS and e['base'] == BASE_SPRITE][:TOGGLES_MAX]
    room = min(TRAINERS_SHOWN, MENU_LINES - has_main_line(f) - len(kinds) - len(tg))
    out = [(0, t[1], 'trainer_%d' % (n + 1), t[2]) for n, t in enumerate(trainers(f)[:room])]
    if has_main_line(f): out.append((1, fix_label(f), 'fix', None))
    out += [(2, label, key, es) for key, label, es in kinds]
    out += [(3, (on_labels and toggle_on(f, e)) or e['name'].decode('ascii', 'replace'), 'toggle_%d' % (n + 1), e) for n, e in enumerate(tg)]
    return out

def set_help(f, game, texts):
    """The patch with HLP1 holding texts, {key: text}, each wrapped as wrap_help does; an empty text removes its key, and
    no keys left removes the block. The same nonce and encrypted blocks, with a new check value."""
    st, bl = check_key(f, game)[:2]
    keys = {k for _, _, k, _ in menu_lines(f)} | {'colours', 'language', 'fix', 'colours_on'}
    have = dict(help_texts(f))
    for k, v in texts.items():
        if k not in keys: raise Wrong('this patch has no menu line %s' % k)
        if v: have[k] = wrap_help(v)
        else: have.pop(k, None)
    order = [k for _, _, k_, _ in menu_lines(f) for k in ([k_, 'colours_on'] if k_ == 'colours' else [k_]) if k in have]   # colours_on's after colours'
    body = b''.join(b'%s=%s\n' % (k.encode(), have[k].encode()) for k in order)
    if len(body) > HELP_READ: raise Wrong('the help must end within the first %d bytes of its block' % HELP_READ)
    out = [[t, d] for t, d in bl if t != HELP_TAG]
    if body:
        at = max(i for i, (t, _) in enumerate(out) if t in (b'INF1', b'TRN1', SET_TAG) or t == b'TGT1') + 1
        out.insert(at, [HELP_TAG, body])
    return seal(f[:CHECK_AT], out, st)

def menu_text(v, n):
    return ''.join(chr(c) if 32 <= c < 127 else '?' for c in v[:n]).encode()

def set_runs(chunks):
    """A set as a menu .nex carries it: each chunk decoded, as a bank, its length and the chunk (its bitmap, then a byte
    for each bit set), then a bank of 0xFF."""
    return b''.join(struct.pack('<BH', b, len(chunk)) + chunk for b, chunk in chunks) + b'\xff'

def menu_presets(f, chosen=None, colours=None, language=None, toggles=(), ram_top=None):
    """The states a menu .nex's lines start with, from choices as apply takes them: {line index: state}."""
    lines = menu_lines(f, ram_top); out = {}
    numbers = [k for k, t in enumerate(trainers(f)) for c in chosen or () if t[1] == c or str(k + 1) == str(c)]
    for c in chosen or ():
        if not any(t[1] == c or str(k + 1) == str(c) for k, t in enumerate(trainers(f))): raise Wrong('this patch has no trainer %s' % c)
    for i, (kind, name, key, payload) in enumerate(lines):
        if kind == 0 and int(key.split('_')[1]) - 1 in numbers: out[i] = 1
        if kind == 2:
            want = colours if key == 'colours' else language
            if want is not None:
                names = [e['name'].decode('ascii', 'replace') for e in payload]
                if want not in names: raise Wrong('this patch has no %s set called %s' % (key, want))
                out[i] = names.index(want) + 1
        if kind == 3 and name in (toggles or ()): out[i] = 1
    for t in toggles or ():
        if not any(l[0] == 3 and l[1] == t for l in lines): raise Wrong('this patch has no toggle called %s' % t)
    for key, want in (('colours', colours), ('language', language)):
        if want is not None and not any(l[0] == 2 and l[2] == key for l in lines): raise Wrong('this patch has no %s set called %s' % (key, want))
    rules = rules_of(f)
    if rules is not None:
        opts = {v: o for o, v in rule_options(f, ram_top).items()}
        broken = broken_rules(rules, {opts[(i, v)] for i, v in out.items() if lines[i][0] >= 2 and v})
        if broken: raise Wrong('the menu cannot start like that: %s' % rule_text(f, broken[0]))
    return out

def menu_description(f, st=None, presets=None, ram_top=None, pack_why=None):
    """(the description firmware/menu.asm draws, the data its lines point at) for a menu .nex, its lines starting in the
    states presets gives ({line: state}, off without). Without st (the patch's key), sets and toggles get no data. A SET3
    option carries only its chunks for the banks the base lists: the menu .nex holds its own banks already. pack_why: the
    pack's check failed, for that reason (PACK_HELP): its toggle's line says so as its help."""
    lines = menu_lines(f, ram_top, on_labels=False); helps = help_texts(f)
    pack = pack_of(f) if pack_why else None
    title = next((t['title'] for t in targets(f) if t.get('title')), b'') or b''
    pub = inf1_value(f, 'publisher') or b''
    colours = (inf1_value(f, 'colours_by') or b'') if any(k == 2 and key == 'colours' for k, _, key, _ in lines) else b''
    ver = inf1_value(f, 'version') or b''; rules = rules_of(f)
    own = game_language_name(f) if any(k == 2 and key == 'language' for k, _, key, _ in lines) else ''
    inv = colours_on(f) if any(k == 2 and key == 'colours' for k, _, key, _ in lines) else ''   # its line [ ON] with no set
    d = bytearray((DESC_FIXED | (DESC_VERSION if ver else 0) | (DESC_RULES if rules is not None else 0) | (DESC_LANG if own or inv else 0),
                   NO_CAP, len(lines)))
    for v, n in ((title.upper() if isinstance(title, bytes) else title.encode().upper(), MENU_TITLE), (pub, MENU_ROW), (colours, CREDIT_NAME), (inf1_value(f, 'patch_by') or b'', CREDIT_NAME)):
        d += menu_text(v, n) + b'\0'
    if ver: d += menu_text(ver, VERSION_MAX) + b'\0'       # only with its flag, so a patch without one has the description it had
    data = bytearray(); where = []
    for i, (kind, name, key, payload) in enumerate(lines):
        d += bytes((kind, 1 if kind == 1 else (presets or {}).get(i, 0), len(payload) if kind == 2 else 0))
        help_ = (inv and key == 'colours' and helps.get('colours_on')) or helps.get(key, '')
        if pack and key == 'toggle_%d' % (pack['toggle'] + 1): help_ = PACK_HELP[pack_why]
        d += menu_text(name.encode(), 25) + b'\0' + menu_text(help_.encode(), HELP_MAX) + b'\0'
        if kind == 2:
            for e in payload: d += menu_text(e['name'], 25) + b'\0'
            if own or inv:      # only with its flag, so a patch without one has the description it had; 1: colours_on's line
                d += (own.encode() if key == 'language' else b'\x01' if inv and key == 'colours' else b'') + b'\0'
        if kind == 1 or (st is None and kind != 0): where.append(NO_DATA); continue
        where.append(len(data))
        if kind == 0:
            data += bytes((len(payload),)) + b''.join(struct.pack('<BHB', b, o, v) for b, o, v in payload)
        else:
            for e in (payload if kind == 2 else [payload]):
                data += set_runs([(b, c) for b, c in read_set(st, e)[1] if not e.get('big') or b not in e['added']])
    for w in where: d += struct.pack('<I', w)[:3]
    if rules is not None:                           # only with its flag, so a patch without OPR1 has the description it had
        d += bytes((len(rules),)) + b''.join(bytes(r) for r in line_rules(f, rules, ram_top))
    return bytes(d), bytes(data)

def stub_binary(rules=False, lang=False):
    """The stub a menu .nex carries: nxcstub3.bin for a description with DESC_LANG, otherwise nxcstub2.bin for a patch
    with OPR1, otherwise nxcstub.bin, which every other patch has always carried."""
    with open(STUB_LANG if lang else STUB_RULES if rules else STUB, 'rb') as g: return g.read()

def menu_refusal(header, top):
    """Why a build cannot carry its menu, or None."""
    pc = struct.unpack_from('<H', header, 14)[0]
    if header[4:8] != b'V1.2': return 'its .nex is %s, not V1.2' % header[4:8].decode('latin-1')
    if struct.unpack_from('<H', header, 140)[0]: return 'its .nex passes its file handle on, so would read into the menu banks'
    if pc < 0x4000 + STUB_BLOCK or 1 <= pc & 0x1FFF <= 4: return 'its start address, %#06x, leaves no room for the handoff' % pc
    if top > 111: return 'it needs more banks than a Next has'
    return None

def set_or_poke_touches(f, st, bank, lo, hi, ram_top=None):
    """Whether any trainer, set or toggle the menu offers changes bank's bytes lo to hi."""
    for kind, _, _, payload in menu_lines(f, ram_top):
        if kind == 0 and any(b == bank and lo <= o < hi for b, o, _ in payload): return True
        for e in (payload if kind == 2 else [payload] if kind == 3 else []):
            for b, chunk in read_set(st, e)[1]:
                if b == bank and any(lo <= o < hi for o in chunk_offsets(chunk)): return True
    return False

def apply_menu(f, game, chosen=None, colours=None, language=None, toggles=(), ram_top=None, pack_path=None, pack_why=None):
    """The .nex that carries its menu (spec, "A .nex that carries its menu"): the bare .nex with nothing chosen, its header
    changed to start the stub, then the menu banks: the stub, its parameters and the description, then the data. The
    choices, as apply takes them, are where its menu starts. With a SET3 option the machine has the memory for (ram_top,
    None for any), the bare part is its carrier, and the menu banks start above its need. As the dot command writes it for
    a patch with a pack: pack_path, its check passed, written at nxb's BANK:OFFSET whatever the toggle; pack_why, it failed, and
    why (PACK_HELP), the toggle's help."""
    presets = menu_presets(f, chosen, colours, language, toggles, ram_top)
    big = [e for k, _, _, p in menu_lines(f, ram_top) if k == 2 for e in p if e.get('big')]
    bare = apply(f, game=game, carrier=bool(big), ram_top=ram_top)
    opened = check_key(f, game); st, bl = opened[:2]
    header = bytearray(bare[:512])
    m0 = option_top(f, big[0] if big else None) + 1
    desc, data = menu_description(f, st, presets, ram_top, pack_why)
    stub = bytearray(stub_binary(rules_of(f) is not None, bool(desc[0] & DESC_LANG)))
    if len(stub) + len(desc) > STUB_DESC_END: raise Wrong('the menu is too big for its bank')
    count = 1 + -(-len(data) // BANK); top = m0 + count - 1
    why = menu_refusal(header, top)
    if why: raise Wrong('this build cannot carry its menu: %s; --bare writes it with the choices fixed' % why)
    pc, sp = struct.unpack_from('<H', header, 14)[0], struct.unpack_from('<H', header, 12)[0]
    lo = ((sp - STUB_SHADOW) & 0xFFFF) - 0xC000; shadow = lo >= 0       # the bytes .nexload may write below a stack in the entry bank
    m0_bank = bytearray(BANK)
    if shadow:
        hi = lo + STUB_SHADOW
        if not any(a <= lo and hi <= b for a, b in SHADOW_ROOM + ((len(stub) + len(desc), STUB_DESC_END),)):
            raise Wrong('this build cannot carry its menu: its stack, at %#06x, lies where the stub works; --bare writes it with the choices fixed' % sp)
        at = 512 + screen_size(header[10])
        for b in ORDER:
            if header[18 + b]:
                if b == header[139]: m0_bank[lo:hi] = bare[at + lo:at + hi]
                at += BANK
        if set_or_poke_touches(f, st, header[139], lo, hi, ram_top): raise Wrong('this build cannot carry its menu: a choice changes the bytes below its stack')
    stub[-STUB_PARAMS:] = struct.pack('<BHHBBB', 2 * m0, pc, sp, 2 * header[139], count, int(shadow))
    for b in range(m0, top + 1): header[18 + b] = 1
    header[9] += count
    struct.pack_into('<H', header, 14, MENU_ENTRY); header[139] = m0
    if top > 47: header[8] = 1
    m0_bank[:len(stub) + len(desc)] = stub + desc
    banks = [bytes(m0_bank)] + [data[i:i + BANK].ljust(BANK, b'\0') for i in range(0, len(data), BANK)]
    out = bytes(header) + bare[512:] + b''.join(banks)
    return out if pack_path is None or pack_why else with_pack_path(f, out, pack_path)

def inf1_value(f, key):
    """An INF1 line as a loader takes it: from the first TEXT_READ bytes, ended by a newline; otherwise None."""
    text = dict(blocks(f)[1]).get(b'INF1', b'')[:TEXT_READ]
    start = 0
    while True:
        end = text.find(b'\n', start)
        if end < 0: return None
        if text[start:end].startswith(key.encode() + b'='): return text[start + len(key) + 1:end]
        start = end + 1

def check_fix_label(v, what='fix label', most=FIX_LABEL_MAX):
    if not isinstance(v, str) or not 1 <= len(v) <= most or not v.isascii() or not v.isprintable():
        raise Wrong('a %s is 1 to %d printable ASCII characters: %r' % (what, most, v))

def fix_label_seen(body, label, key=b'fix_label'):
    """Whether a loader reading the first TEXT_READ bytes of INF1 text body finds its fix_label line (or key's) whole, if it
    has one."""
    if not label: return True
    line = b'%s=%s\n' % (key, label.encode())
    at = (b'\n' + body).find(b'\n' + line)
    return at >= 0 and at + len(line) <= TEXT_READ

def fix_label(f):
    """The menu's main line as a loader names it: INF1's fix_label, its first FIX_LABEL_MAX characters with anything
    unprintable as ?, or FIX_LABEL if the key is absent, empty or cut off."""
    v = inf1_value(f, 'fix_label')
    if not v: return FIX_LABEL
    return ''.join(chr(c) if 32 <= c < 127 else '?' for c in v[:FIX_LABEL_MAX])

def has_main_line(f):
    """Whether the menu has its main line. INF1's main_line=none: the patch is always the rebuilt NexClash game (a game with
    no colour to clash and no reason to play the original from the patch), so no line is shown and nothing turns it off;
    absent, empty or cut off: the line, as always."""
    return inf1_value(f, 'main_line') != b'none'

def check_main_line(v):
    if v != 'none': raise Wrong('main_line is none (the menu has no main line) or absent')

def colours_label(f):
    """The menu's colours line as a loader names it: INF1's colours_label, read as fix_label is, or COLOURS_LABEL if the
    key is absent, empty or cut off. For a patch whose colour option is not colours: painted backgrounds, say."""
    v = inf1_value(f, 'colours_label')
    if not v: return COLOURS_LABEL
    return ''.join(chr(c) if 32 <= c < 127 else '?' for c in v[:COLOURS_LABEL_MAX])

def colours_on(f):
    """INF1's colours_on as a loader reads it (spec, "INF1"), for a patch whose colours line offers one set: the line's
    name, the line then reading [ ON] with no set chosen and [OFF] with its set; '' when it is absent, empty or cut off,
    or the line offers other than one set."""
    if len(offered(f, KIND_COLOURS, big=True)) != 1: return ''
    v = inf1_value(f, 'colours_on') or b''
    return ''.join(chr(c) if 32 <= c < 127 else '?' for c in v[:COLOURS_LABEL_MAX])

def toggle_on(f, e):
    """INF1's toggle_on_N for toggle e (N its choice; spec, "INF1"): the line's name, the line then reading [ ON] with
    its set not chosen and [OFF] with it, the other way round; '' when absent, empty or cut off."""
    if not 1 <= e['choice'] <= 4: return ''
    v = inf1_value(f, 'toggle_on_%d' % e['choice']) or b''
    return ''.join(chr(c) if 32 <= c < 127 else '?' for c in v[:COLOURS_LABEL_MAX])

def check_toggle_on(f, n):
    """Wrong unless the patch offers a toggle of choice n, as toggle_on_N needs."""
    if not any(e['choice'] == n for e in sets(f) if e['kind'] in TOGGLE_KINDS and e['base'] == BASE_SPRITE):
        raise Wrong('toggle_on_%d is for a patch with a toggle of choice %d' % (n, n))

def check_colours_on(f):
    """Wrong unless the patch's colours line offers exactly one set, a SET2, as colours_on needs."""
    if len(offered(f, KIND_COLOURS, big=True)) != 1 or big_offered(f, KIND_COLOURS):
        raise Wrong('colours_on is for a patch whose colours line offers one colour set, not a SET3')

def check_language_name(v):
    if not isinstance(v, str) or not 1 <= len(v) <= LANGUAGE_NAME_MAX or not v.isascii() or not v.isprintable():
        raise Wrong("the game's language name is 1 to %d printable ASCII characters, as the Language line shows it: %r" % (LANGUAGE_NAME_MAX, v))

def game_language_name(f):
    """The game's own language as the menu's Language line names it with no language set chosen: INF1's
    game_language_name, its first LANGUAGE_NAME_MAX characters with anything unprintable as ?, or '' if the key is absent,
    empty or cut off, when the line reads [ ON] and [OFF] as it always did."""
    v = inf1_value(f, 'game_language_name') or b''
    return ''.join(chr(c) if 32 <= c < 127 else '?' for c in v[:LANGUAGE_NAME_MAX])

def check_version(v):
    if not isinstance(v, str) or not 1 <= len(v) <= VERSION_MAX or not v.isascii() or not v.isprintable() or ' ' in v or v[0] in 'vV':
        raise Wrong('a version is 1 to %d printable ASCII characters with no spaces, without the v the menu adds: %r' % (VERSION_MAX, v))

def patch_version(f):
    """The patch's version as a loader shows it, without the v: INF1's version, its first VERSION_MAX characters with
    anything unprintable as ?, or '' if the key is absent, empty or cut off."""
    v = inf1_value(f, 'version') or b''
    return ''.join(chr(c) if 32 <= c < 127 else '?' for c in v[:VERSION_MAX])

def credit_line(f):
    """The menu's credit rows, or None: "Colours: b" (only with a colour set, b cut to 23) above "Patch: a" (cut to 25),
    each only if it is there, joined by a newline. With a version, the patch row is 32 wide and ends in v and it, and a is
    cut to leave a blank column before the v; without a, the row is the version alone. Anything unprintable is ?."""
    def name(key, n):
        v = inf1_value(f, key) or b''
        return ''.join(chr(c) if 32 <= c < 127 else '?' for c in v[:CREDIT_NAME])[:n]
    rows = []
    b = name('colours_by', 23) if colour_sets(f) else ''
    ver = patch_version(f)
    a = name('patch_by', 23 - len(ver) if ver else 25)
    if b: rows.append('Colours: ' + b)
    if ver: rows.append(('Patch: ' + a if a else '').ljust(MENU_ROW - 1 - len(ver)) + 'v' + ver)
    elif a: rows.append('Patch: ' + a)
    return '\n'.join(rows) or None

def set_credits(f, game, patch_by=None, colours_by=None):
    """The patch with INF1's patch_by and colours_by set, or removed if '': the same nonce and encrypted blocks, with a
    new check value. They go right after any publisher line, and must end within the first TEXT_READ bytes, or a loader
    would never see them. None leaves a key as it is."""
    st, bl = check_key(f, game)[:2]
    def line(k, v):
        if v is not None and ('\n' in v or not v.isascii() or not v.isprintable()): raise Wrong('a name must be printable ASCII')
        return b'' if not v else b'%s=%s\n' % (k, v.encode())
    out = []
    for t, body in bl:
        if t == b'INF1':
            lines = [l + b'\n' for l in body.split(b'\n') if l]
            old = {k: next((l for l in lines if l.startswith(k + b'=')), b'') for k in (b'patch_by', b'colours_by')}
            new = [line(b'patch_by', patch_by) if patch_by is not None else old[b'patch_by'],
                   line(b'colours_by', colours_by) if colours_by is not None else old[b'colours_by']]
            rest = [l for l in lines if not l.startswith((b'patch_by=', b'colours_by='))]
            first = [l for l in rest if l.startswith(b'publisher=')]
            label = [l for l in rest if l.startswith((b'fix_label=', b'colours_label=', b'version=', b'game_language_name=', b'build_screen='))]   # the menu's lines first, the fix label, version and language name after the names
            body = b''.join(first + new + label + [l for l in rest if l not in first and l not in label])
            if len(b''.join(first + new + label)) > TEXT_READ: raise Wrong('the menu lines must end within the first %d bytes of INF1' % TEXT_READ)
        out.append([t, body])
    return seal(f[:CHECK_AT], out, st)

def set_version(f, game, version):
    """The patch with INF1's version set, or removed if '': the same nonce and encrypted blocks, with a new check value.
    It goes after the menu's other lines, which must end within the first TEXT_READ bytes, or a loader would never see it."""
    st, bl = check_key(f, game)[:2]
    if version: check_version(version)
    out = []
    for t, body in bl:
        if t == b'INF1':
            lines = [l + b'\n' for l in body.split(b'\n') if l]
            rest = [l for l in lines if not l.startswith(b'version=')]
            menu = [l for l in rest if l.partition(b'=')[0].decode('latin-1') in MENU_KEYS]
            new = [b'version=%s\n' % version.encode()] if version else []
            body = b''.join(menu + new + [l for l in rest if l not in menu])
            if len(b''.join(menu + new)) > TEXT_READ: raise Wrong('the menu lines must end within the first %d bytes of INF1' % TEXT_READ)
        out.append([t, body])
    return seal(f[:CHECK_AT], out, st)

# ---------------------------------------------------------------- a picture pack beside the patch (.nxb)

PACK_KEY = 'nxb'        # INF1, right after the menu's lines: nxb=GAME_ID FITS CHOICE BANK:OFFSET
PACK_READ = TEXT_READ   # a loader reads it in INF1's first 252 bytes, as the menu's lines; a line cut off there is absent
PACK_AREA = 256         # the bytes at nxb's BANK:OFFSET: zero as built; the pack's absolute path, then zeros, once it passed
PACK_EXT = '.nxb'
NXB_MAGIC = b'NXBP'; NXB_HEADER = 512; NXB_ENTRY = 16; NXB_MACHINE = 'spectrum-next'
NXB_FIELDS = (('target_system', 24, 64), ('game_id', 88, 128), ('fits', 216, 64))      # what the menu's check reads
GAME_ID_RULE = r'[a-z0-9]+(-[a-z0-9]+)*-[0-9]{4}'; FITS_RULE = r'[a-z][a-z0-9._-]*'
PACK_HELP = {'missing': 'Needs its .nxb beside the patch', 'damaged': 'Its .nxb pack is damaged',
             'other': 'The .nxb is for another build', 'long': 'The path to its .nxb is too long'}   # the line's help when it is N/A

def inf1_head(f, limit=PACK_READ):
    """INF1's lines in its first limit bytes, as a loader reads them: {key: value}, the first of a key winning, a line not
    ended by a newline within them absent."""
    text = dict(blocks(f)[1]).get(b'INF1', b'')[:limit]
    out = {}
    for line in text.split(b'\n')[:-1]:
        k, eq, v = line.partition(b'=')
        if eq: out.setdefault(k.decode('latin-1'), v.decode('latin-1'))
    return out

PACK_SHAPE = r'([^ ]+) ([^ ]+) ([0-9]{1,3}) ([0-9]{1,3}):([0-9]{1,5})'   # as a loader reads nxb's value

def parse_pack(v):
    """nxb's value as a loader reads it: (game_id, fits, choice, bank, offset), or None if it is not GAME_ID FITS CHOICE
    BANK:OFFSET, single spaces between, decimal numbers, with the 256 bytes within a 16K bank below 112."""
    m = re.fullmatch(PACK_SHAPE, v or '')
    if not m: return None
    game_id, fits, choice, bank, off = m.group(1), m.group(2), int(m.group(3)), int(m.group(4)), int(m.group(5))
    return (game_id, fits, choice, bank, off) if bank < 112 and off + PACK_AREA <= BANK else None

def pack_toggles(f):
    return [e for e in sets(f) if e['kind'] in TOGGLE_KINDS and e['base'] == BASE_SPRITE][:TOGGLES_MAX]

def pack_of(f):
    """INF1's nxb key as a loader takes it, or None for a patch without a pack: dict(game_id, fits, choice, toggle (its
    index among the toggles the menu offers), name (its line's), bank, offset). A loader takes a pack only when the value
    has its shape (parse_pack) and CHOICE is the choice of a toggle the menu offers whose kind is 3 (it changes only what
    is shown). It does not check GAME_ID or FITS against their rules: a pack's header that is not the same fails."""
    v = parse_pack(inf1_head(f).get(PACK_KEY))
    if v is None: return None
    game_id, fits, choice, bank, off = v
    tg = pack_toggles(f)
    at = next((n for n, e in enumerate(tg) if e['choice'] == choice), None)
    if at is None or tg[at]['kind'] != KIND_TOGGLE: return None
    return dict(game_id=game_id, fits=fits, choice=choice, toggle=at, name=tg[at]['name'].decode('ascii', 'replace'),
                bank=bank, offset=off)

def pack_bank(f):
    """The bank of nxb's BANK:OFFSET, which a packed .nex writes whole, as a trainer's; None without a pack."""
    p = pack_of(f)
    return None if p is None else p['bank']

def nxb_check(nxb, pack):
    """The menu's check of a pack's first 512 bytes and its length against the patch's nxb key (pack, as pack_of gives):
    None when it passes, or why the line is N/A: 'damaged' or 'other' (PACK_HELP). The codec is not checked here: the
    patch's fits changes whenever it does, and the game's reader checks it at first use."""
    h = nxb[:NXB_HEADER]
    if len(h) < NXB_HEADER or h[:4] != NXB_MAGIC: return 'damaged'
    hsize, length, _, esize = struct.unpack_from('<HIHH', h, 6)
    if hsize != NXB_HEADER or esize != NXB_ENTRY or zlib.crc32(h[:508]) & 0xFFFFFFFF != struct.unpack_from('<I', h, 508)[0] or length != len(nxb):
        return 'damaged'
    if h[4] != 1: return 'other'
    text = {}
    for name, off, size in NXB_FIELDS:
        raw = h[off:off + size]
        if 0 not in raw: return 'other'
        text[name] = raw[:raw.index(0)]
    if NXB_MACHINE.encode() not in text['target_system'].split(b','): return 'other'
    for name in ('game_id', 'fits'):
        if text[name] != pack[name].encode('latin-1'): return 'other'
    return None

def pack_path_bytes(path):
    """The 256 bytes for the pack's absolute path: the path, then zeros. Wrong if it is longer than 255."""
    b = path.encode('latin-1')
    if len(b) >= PACK_AREA or 0 in b: raise Wrong('the pack\'s path is 1 to %d characters' % (PACK_AREA - 1))
    return b + bytes(PACK_AREA - len(b))

def with_pack_path(f, nex, path):
    """The .nex (bare, packed or carrying its menu) with the pack's path at nxb's BANK:OFFSET: where the dot command writes it,
    after the header, the screen and the 16K of each bank the .nex's own header lists before it in .nex order. Unchanged
    without a pack, or if the bank is not in it."""
    p = pack_of(f)
    if p is None or not nex[18 + p['bank']]: return nex
    at = 512 + screen_size(nex[10]) + BANK * sum(1 for b in ORDER[:ORDER.index(p['bank'])] if nex[18 + b]) + p['offset']
    out = bytearray(nex)
    out[at:at + PACK_AREA] = pack_path_bytes(path)
    return bytes(out)

def check_pack_key(f, game, value):
    """Wrong if INF1's nxb key cannot be value for this patch: GAME_ID FITS CHOICE BANK:OFFSET, single spaces between;
    GAME_ID and FITS by their rules (spec/NXB-FORMAT.md, "Header"); CHOICE the choice of a toggle the menu offers that
    changes only what is shown; BANK:OFFSET a place in a bank the .nex lists whose 256 bytes are zero as built and that
    no trainer, set or toggle changes."""
    words = value.split(' ')
    if len(words) != 4: raise Wrong('nxb is GAME_ID FITS CHOICE BANK:OFFSET, with single spaces between, such as nxb=3d-stock-car-championship-1988 stock-car-3d.circuits.1 3 13:1024')
    game_id, fits, choice, place = words
    if not (re.fullmatch(GAME_ID_RULE, game_id) and len(game_id) <= 127):
        raise Wrong('nxb\'s GAME_ID is lower-case words and digits joined by -, ending in the year, such as 3d-stock-car-championship-1988; at most 127 characters')
    if not (re.fullmatch(FITS_RULE, fits) and len(fits) <= 63):
        raise Wrong('nxb\'s FITS starts with a lower-case letter, then lower-case letters, digits, ., _ or -; at most 63 characters')
    tg = pack_toggles(f)
    e = next((e for e in tg if str(e['choice']) == choice), None)
    if not re.fullmatch(r'[0-9]{1,3}', choice) or e is None: raise Wrong('nxb\'s CHOICE is the choice of a toggle the menu offers: %s' % (', '.join('%d (%s)' % (e['choice'], e['name'].decode('ascii', 'replace')) for e in tg) or 'this patch has none'))
    if e['kind'] != KIND_TOGGLE: raise Wrong('nxb\'s CHOICE must be a toggle that changes only what is shown, not the game logic')
    v = parse_pack(value)
    if v is None: raise Wrong('nxb\'s BANK:OFFSET is in decimal, the bank below 112 and OFFSET + %d at most %d' % (PACK_AREA, BANK))
    bank, off = v[3], v[4]
    bare = apply(f, game=game)
    if not bare[18 + bank]: raise Wrong('nxb\'s bank %d is not one the .nex lists' % bank)
    at = 512 + screen_size(bare[10]) + BANK * sum(1 for b in ORDER[:ORDER.index(bank)] if bare[18 + b]) + off
    if any(bare[at:at + PACK_AREA]): raise Wrong('nxb\'s %d bytes at %d:%d are not zero in the build' % (PACK_AREA, bank, off))
    if set_or_poke_touches(f, check_key(f, game)[0], bank, off, off + PACK_AREA): raise Wrong('a trainer, set or toggle changes nxb\'s bytes at %d:%d' % (bank, off))

MARKS = ('beta', 'bronze', 'silver', 'gold')   # INF1 mark: how well the patch was checked, lowest first
NOTE_MAX = 1024     # INF1's notes, enhanced_N, changes, fixes and tested: one line each, for the .nfo
INFO_KEYS = ('publisher', 'patch_by', 'colours_by', 'fix_label', 'main_line', 'colours_label', 'version', 'game_language_name', 'build_screen', 'colours_on', 'toggle_on_1', 'toggle_on_2', 'toggle_on_3', 'toggle_on_4', 'mark', 'build', 'nex_md5', 'nexclash', 'credit',
             'game_language', 'language_codes', 'text_by', 'trainers_played', 'cheats_source', 'notes', 'changes', 'fixes', 'tested', 'colours_default', PACK_KEY)   # and enhanced_N
NOTE_KEYS = ('notes', 'changes', 'fixes', 'tested')
PACE_TARGETS = {'ORIGINAL': 'original', 'SLOWDOWN REMOVED': 'slowdown removed', 'TURBO': 'turbo'}
CHANGE_SEP = ' | '; PACE_SEP = '; '

def change_entries(v):
    """INF1's changes as [(version, what changed)], in the order written; [] for none or a value that is not entries."""
    out = []
    for item in (v.split(CHANGE_SEP) if v else ()):
        version, sep, what = item.partition(': ')
        if not sep or not what.strip(): return []
        out.append((version, what))
    return out

def fix_entries(v):
    """INF1's fixes as [what was wrong in the game as it was sold, and is mended], in the order written; [] for none or an empty entry."""
    out = [item.strip() for item in v.split(CHANGE_SEP)] if v else []
    return out if all(out) else []

def pace_entries(v):
    """PRF1's pace_measured as [(scene, penalty)], penalty a signed percentage such as +0.15%; [] for none or a value
    that is not entries."""
    out = []
    for item in (v.split(PACE_SEP) if v else ()):
        scene, sep, penalty = item.rpartition(': ')
        if not sep or not scene.strip() or not re.fullmatch(r'[+-][0-9]+(\.[0-9]+)?%', penalty): return []
        out.append((scene, penalty))
    return out

def field_place(f, key):
    """Which block a field of `set` goes in, b'INF1' or b'PRF1', with its key as stored; Wrong for one this tool does not
    know. 'enhanced' alone is enhanced_N of the patch's one colour set."""
    if key == 'enhanced':
        cs = offered(f, KIND_COLOURS, big=True)
        if len(cs) != 1: raise Wrong('this patch has %d colour sets: say which, as enhanced_N, N its choice' % len(cs))
        key = 'enhanced_%d' % cs[0]['choice']
    if key in INFO_KEYS: return b'INF1', key
    m = re.fullmatch(r'enhanced_([0-9]{1,3})', key)
    if m:
        if not any(e['choice'] == int(m.group(1)) for e in offered(f, KIND_COLOURS, big=True)): raise Wrong('this patch has no colour set of choice %s' % m.group(1))
        return b'INF1', key
    if key in PROOF_KEYS or re.fullmatch(r'toggle_[0-9]{1,3}', key): return b'PRF1', key
    raise Wrong('%s is not a field of INF1 or PRF1 that this tool sets' % key)

def check_field(key, value):
    """Wrong if value cannot be key's: '' removes a field, but never credit."""
    if not value:
        if key == 'credit': raise Wrong('a patch always has a credit')
        return
    if '\n' in value or not value.isascii() or not value.isprintable(): raise Wrong('%s must be one line of printable ASCII' % key)
    if key == 'fix_label': check_fix_label(value)
    elif key == 'main_line': check_main_line(value)
    elif key in ('colours_label', 'colours_on'): check_fix_label(value, key.replace('_', ' '), COLOURS_LABEL_MAX)
    elif re.fullmatch(r'toggle_on_[1-4]', key): check_fix_label(value, 'toggle on', COLOURS_LABEL_MAX)
    elif key == 'version': check_version(value)
    elif key == 'mark' and value not in MARKS: raise Wrong('mark is one of %s' % ', '.join(MARKS))
    elif key == 'build_screen' and value != 'nex' and not (value.isdigit() and len(value) <= 5 and int(value) < 65536): raise Wrong('build_screen is the offset in the game file of a 6912-byte screen, 0 to 65535, or nex (the patch holds a ULA loading screen)')
    elif key == 'game_language_name': check_language_name(value)
    elif key == 'nex_md5' and not re.fullmatch(r'[0-9a-f]{32}', value): raise Wrong('nex_md5 is 32 lower-case hexadecimal digits')
    elif key == 'game_language' and not re.fullmatch(r'[a-z]{2,3}', value): raise Wrong('game_language is an ISO 639 code, such as en')
    elif key in NOTE_KEYS or key.startswith('enhanced_'):
        if len(value) > NOTE_MAX: raise Wrong('%s is at most %d characters' % (key, NOTE_MAX))
        if key == 'changes':
            entries = change_entries(value)
            if not entries: raise Wrong('changes is entries of VERSION: what changed, separated by %r' % CHANGE_SEP)
            for version, _ in entries: check_version(version)
        if key == 'fixes' and not fix_entries(value): raise Wrong('fixes is one entry for each fault mended, separated by %r' % CHANGE_SEP)
    elif key == 'pace' and value not in PACE_TARGETS: raise Wrong('pace is one of %s' % ', '.join(PACE_TARGETS))
    elif key == 'pace_measured' and not pace_entries(value):
        raise Wrong('pace_measured is entries of SCENE: PENALTY, such as "the first room: +0.15%%", separated by %r' % PACE_SEP)

def check_ula_screen(bl):
    """Wrong unless the patch's loading screen is a ULA screen alone: one SCR1, index 0, of 1 to 6912 bytes, which
    build_screen=nex has the loader show at ENTER."""
    pieces = [d for t, d in bl if t == b'SCR1']
    if len(pieces) != 1 or pieces[0][0] != 0 or not 0 < struct.unpack_from('<H', pieces[0], 1)[0] <= 6912:
        raise Wrong('build_screen=nex needs a loading screen that is a ULA screen alone (byte 10 of the .nex header is 2)')


def set_field(f, game, key, value):
    """The patch with one field of INF1 or PRF1 set, or removed if value is '': the same nonce and encrypted blocks, with a
    new check value, as credit and version do. INF1 keeps the menu's lines (MENU_KEYS) first, and refuses a change that
    would end them past the first TEXT_READ bytes, where a loader would not see them; then the pack's key (PACK_KEY),
    which must end within the first PACK_READ too; another field goes after them."""
    block_tag, key = field_place(f, key)
    check_field(key, value)
    if key == 'colours_on' and value: check_colours_on(f)
    if key.startswith('toggle_on_') and value: check_toggle_on(f, int(key[-1]))
    st, bl = check_key(f, game)[:2]
    if key == 'build_screen' and value == 'nex': check_ula_screen(bl)
    if key == PACK_KEY and value: check_pack_key(f, game, value)
    new = b'%s=%s\n' % (key.encode(), value.encode()) if value else b''
    out = [[t, d] for t, d in bl]
    if block_tag == b'PRF1' and not any(t == b'PRF1' for t, _ in out):
        out.insert(next(i for i, (t, _) in enumerate(out) if t == b'INF1') + 1, [b'PRF1', b''])
    for entry in out:
        if entry[0] != block_tag: continue
        lines = [l + b'\n' for l in entry[1].split(b'\n') if l]
        name = lambda l: l.partition(b'=')[0].decode('latin-1')
        at = next((i for i, l in enumerate(lines) if name(l) == key), None)
        if at is not None: lines[at:at + 1] = [new] if new else []
        elif new and key in MENU_KEYS:
            menu = [i for i, l in enumerate(lines) if name(l) in MENU_KEYS and MENU_KEYS.index(name(l)) < MENU_KEYS.index(key)]
            lines.insert(menu[-1] + 1 if menu else 0, new)
        elif new: lines.append(new)
        if block_tag == b'INF1':
            menu = [l for l in lines if name(l) in MENU_KEYS]
            pack = [l for l in lines if name(l) == PACK_KEY]
            lines = menu + pack + [l for l in lines if name(l) not in MENU_KEYS + (PACK_KEY,)]
            if len(b''.join(menu)) > TEXT_READ: raise Wrong('the menu lines must end within the first %d bytes of INF1' % TEXT_READ)
            if len(b''.join(menu + pack)) > PACK_READ: raise Wrong('the nxb key must end within the first %d bytes of INF1, after the menu\'s lines (%d bytes here)' % (PACK_READ, len(b''.join(menu))))
        entry[1] = b''.join(lines)
        break
    out = [e for e in out if not (e[0] == b'PRF1' and not e[1])]
    return seal(f[:CHECK_AT], out, st)

def text_fields(f, tag):
    """A clear text block's fields, all of it, as a reader takes them: {key: value}, the first of a key winning."""
    out = {}
    for line in dict(blocks(f)[1]).get(tag, b'').split(b'\n'):
        k, eq, v = line.partition(b'=')
        if eq: out.setdefault(k.decode('latin-1'), v.decode('latin-1'))
    return out

def handoff_bas():
    """The BASIC program browser.cfg's line and the NXC Games item merge into the snapshot loader (whose lines start
    at 10 and end before 9000). Line 0: IF %x=1 THEN CLS:.nexload nexclash.nex, the loader's .nex. Line 1: IF %x=3 THEN
    GO TO 9000, the loader's menu left (BACK, C or BREAK) when NXC Games started it (NR $7F), which then ends with no
    report: 9000 runs NXC Games again on that game (.nxc back), and a game chosen there is merged in and started as the
    item starts one; none, the program ends (GO TO 9999), and NextZXOS's menu is back. %x=2, the .z80, goes on to lines
    2 to 7 and the snapshot loader. Lines 2 to 7: the loader shows its "To begin loading, press ENTER" page for every
    snapshot with no options saved, so they save its own defaults for the game (SNAPLOAD.BAS's saveOpts with nothing
    changed: 3 MHz, the joysticks left as they are) with NextZXOS's .metadata, unless there are some, as its
    decodeOpts asks. Where .metadata fails or is missing (it needs NextZXOS 2.09), ON ERROR goes on, and the page
    shows. A browser.cfg line cannot branch by itself: IF ... ELSE and ON both fell through to the menu when tried
    from a browser line under JNext, so the branch has to be in a program. "%x=0" is a line of its own, as a dot
    command after it on its line was not run (OverSpec, NextZXOS 26.11). A +3DOS file, tokenised by hand."""
    def num(n):                                     # a number in a line: its digits, then 14 and the 5-byte form
        return str(n).encode() + b'\x0e\x00\x00' + struct.pack('<H', n) + b'\x00'
    IF, THEN, CLS, GO_TO, MERGE, CD = b'\xfa', b'\xcb', b'\xfb', b'\xec', b'\xd5', b'\xa0'
    DIM, OPEN, CLOSE, RETURN, TO, ON_ERROR = b'\xe9', b'\xd3', b'\xd4', b'\xfe', b'\xcc', b'\x90\x8f'
    game = b'"c:/tmp/nexclash.z80" LOAD'
    lines = [
        (0, IF + b'%x=1' + THEN + CLS + b':.nexload nexclash.nex'),
        (1, IF + b'%x=3' + THEN + GO_TO + num(9000)),
        (2, ON_ERROR + CLOSE + num(2) + b':' + ON_ERROR + b':' + GO_TO + num(8)),
        (3, DIM + b'v$(' + num(100) + b'):' + OPEN + num(2) + b',"v>v$"'),
        (4, b'.metadata r ' + game),
        (5, RETURN + b'#' + num(2) + TO + b'n:' + CLOSE + num(2)),
        (6, IF + b'n<' + num(10) + THEN + b'.metadata w ' + game + b' l0001E0000 0'),
        (7, ON_ERROR),
        (9000, b'%x=0'),
        (9001, b'.nxc back:' + IF + b'%g' + THEN + MERGE + b'"c:/tmp/nxcgame.bas":' + CD + b'd$:.$ nxcload p$:' + CD
         + b'"c:/tmp":' + GO_TO + num(0)),
        (9002, GO_TO + num(9999)),
    ]
    program = b''.join(struct.pack('>H', n) + struct.pack('<H', len(code) + 1) + code + b'\r' for n, code in lines)
    head = bytearray(128)
    head[0:11] = b'PLUS3DOS\x1a\x01\x00'
    head[11:15] = struct.pack('<I', 128 + len(program))
    head[15] = 0
    head[16:22] = struct.pack('<HHH', len(program), 0x8000, len(program))
    head[127] = sum(head[:127]) & 255
    return bytes(head) + program

def refuse_same(output, *inputs):
    """An output path must not be any of its own inputs."""
    for path in inputs:
        if path and os.path.exists(output) and os.path.samefile(output, path):
            raise Wrong('the output %s is one of the inputs' % output)

def reject_args(items):
    """[(bytes, kind, message)] from DUMP=MESSAGE arguments."""
    out = []
    for item in items:
        path, eq, text = item.partition('=')
        if not eq: raise Wrong('%s is not DUMP=MESSAGE' % item)
        kind = kind_of_name(path)
        out.append((read_file(path), kind, text))
    return out

def drop_rejects(f, game):
    """The patch without REJ1."""
    st, bl = check_key(f, game)[:2]
    return seal(f[:CHECK_AT], [[t, d] for t, d in bl if t != REJECT_TAG], st)

def print_rejects(f):
    for kind, length, crc, md5, text in rejects_of(f):
        print('known not to work: %s, %d bytes, MD5 %s: %s' % (KIND_NAMES[kind], length, md5.hex(), text))

def read_file(path):
    with open(path, 'rb') as g: return g.read()

def game_arg(path, also=()):
    """A game from the command line: one file, or with --also a set of tapes in that order."""
    if not also: return read_file(path)
    paths = [path] + list(also)
    return FileSet([read_file(x) for x in paths], [kind_of_name(x) for x in paths])

def target_md5s(e):
    """The MD5s a target entry's text gives, in its files' order (md5, then md5_2 to md5_n), None where one is missing."""
    found = {}
    for line in e['text'].split(b'\n'):
        k, eq, v = line.partition(b'=')
        if eq: found.setdefault(k.decode('latin-1'), v.decode('latin-1'))
    return [found.get('md5' if k == 0 else 'md5_%d' % (k + 1)) for k in range(len(e['files']))]

def find_game(patch_path, f=None):
    """The game beside a patch, found as a loader finds it (spec, "Applying a patch", step 3): (what was found, the game,
    as bytes or a FileSet). In order: each single-file target's file, then the patch's own name with .z80, any of a listed
    length, the first that unlocks the patch; only if none of those is there with a listed length, any file in the folder
    with the length and MD5 of a single-file target, whatever its name; then a set of tapes, by its files' names. Names are
    matched without regard to case, as FAT does. Wrong otherwise, with the loader's messages."""
    f = f if f is not None else read_file(patch_path)
    folder = os.path.dirname(os.path.abspath(patch_path))
    listing = sorted(n for n in os.listdir(folder) if os.path.isfile(os.path.join(folder, n)))
    def there(name):
        return next((os.path.join(folder, n) for n in listing if n.lower() == name.lower()), None)
    ts = [e for e in targets(f) if readable(e)]
    singles = [e for e in ts if len(e['files']) == 1]
    lengths = {e['length'] for e in singles}
    if not ts: raise Wrong('Patch needs a newer reader: it has no target this one reads')
    needs = ts[0]['file']
    wrong = False; listed = False
    own = os.path.splitext(os.path.basename(patch_path))[0] + '.z80'
    for name in [e['file'] for e in singles] + [own]:
        path = there(name)
        if path is None or os.path.samefile(path, patch_path): continue
        game = read_file(path)
        if len(game) not in lengths: wrong = True; continue
        listed = True
        try:
            check_key(f, game)
            return path, game
        except Wrong:
            wrong = True
    if not listed:
        for n in listing:
            path = os.path.join(folder, n)
            if os.path.samefile(path, patch_path) or os.path.getsize(path) not in lengths: continue
            game = read_file(path); digest = hashlib.md5(game).hexdigest()
            if any(e['length'] == len(game) and target_md5s(e)[0] == digest for e in singles): return path, game
            wrong = True
        for e in ts:
            if len(e['files']) == 1: continue
            first = there(e['files'][0][0])
            if first is None: continue
            if os.path.getsize(first) != e['files'][0][2]: wrong = True; continue
            paths = [first]
            for name, kind, length in e['files'][1:]:
                path = there(name)
                if path is None: raise Wrong('Game not beside the patch: needs this game file: %s' % name)
                if os.path.getsize(path) != length: raise Wrong('Wrong game file for this patch: needs this game file: %s' % name)
                paths.append(path)
            return paths, FileSet([read_file(p) for p in paths], [k for _, k, _ in e['files']])
    raise Wrong('%s: needs this game file: %s' % ('Wrong game file for this patch' if wrong else 'Game not beside the patch', needs))

def rule_arguments(ap):
    ap.add_argument('--excludes', action='append', default=[], metavar='A=B', help='options A and B are never on together; turning one on turns the other off. Names as on the menu, or colours:, language:, toggle: and the name; repeatable')
    ap.add_argument('--needs', action='append', default=[], metavar='A=B', help='A works only with B on: turning A on turns B on, turning B off turns A off; repeatable')
    ap.add_argument('--implies', action='append', default=[], metavar='A=B', help='as --needs in the menu, for an A that turns B on by itself when it runs, so that A alone still plays, as a reader without rules may make it; repeatable')
    ap.add_argument('--no-cap', action='store_true', help='write OPR1 even with no rule, so that any options may be on together')

def rules_from(a):
    """The rules the arguments give, or None when they give none and no --no-cap."""
    out = []
    for items, t in ((a.excludes, RULE_EXCLUDES), (a.needs, RULE_NEEDS), (a.implies, RULE_NEEDS | RULE_MENU_ONLY)):
        for item in items:
            x, eq, y = item.partition('=')
            if not eq or not x or not y: raise Wrong('%s is not A=B' % item)
            out.append((t, x, y))
    return out if out or a.no_cap else None

def print_rules(f):
    rules = rules_of(f)
    if rules is None: return
    print('options: any together' + ('' if rules else ', no rules') + (' (older loaders refuse it)' if dict(blocks(f)[1])[b'OPT1'][1] & OPT_RULES else ''))
    for r in rules: print('rule:', rule_text(f, r))

def main(argv):
    try:
        run(argv)
    except (Wrong, OSError) as e:
        raise SystemExit('Refused: %s' % e)
    except (ValueError, subprocess.CalledProcessError) as e:
        raise SystemExit('Cannot make that: %s' % e)

def run(argv):
    import argparse
    if argv[:1] == ['handoff-bas']:
        ap = argparse.ArgumentParser(prog='nxc.py handoff-bas', description='Write NXCHAND.BAS, for browser.cfg.')
        ap.add_argument('-o', '--output', required=True)
        a = ap.parse_args(argv[1:])
        with open(a.output, 'wb') as g: g.write(handoff_bas())
        print('wrote', a.output)
        return
    if argv[:1] == ['help']:
        ap = argparse.ArgumentParser(prog='nxc.py help', description="Set the menu's help text for its lines (HLP1).")
        ap.add_argument('patch'); ap.add_argument('game'); ap.add_argument('-o', '--output', required=True)
        ap.add_argument('--also', action='append', default=[], metavar='TAPE', help='a further file of the game, for a set of tapes; repeatable, in order')
        ap.add_argument('--line', action='append', default=[], metavar='KEY=TEXT', help='fix, colours, colours_on, language, trainer_N or toggle_N, then its help, up to two rows of %d; an empty TEXT removes it; repeatable' % MENU_ROW)
        a = ap.parse_args(argv[1:])
        refuse_same(a.output, a.patch, a.game, *a.also)
        texts = {}
        for kv in a.line:
            k, eq, v = kv.partition('=')
            if not eq: raise Wrong('--line takes KEY=TEXT')
            texts[k] = v
        f = set_help(read_file(a.patch), game_arg(a.game, a.also), texts)
        with open(a.output, 'wb') as g: g.write(f)
        for k, v in help_texts(f).items(): print('%s: %r' % (k, v))
        return
    if argv[:1] == ['reject']:
        ap = argparse.ArgumentParser(prog='nxc.py reject', description="Name dumps known not to work (REJ1), each with a short reason a reader shows instead of its plain refusal.")
        ap.add_argument('patch'); ap.add_argument('game'); ap.add_argument('-o', '--output', required=True)
        ap.add_argument('--also', action='append', default=[], metavar='TAPE', help='a further file of the game, for a set of tapes; repeatable, in order')
        ap.add_argument('--dump', action='append', default=[], metavar='DUMP=MESSAGE', help='a dump and why it cannot work, up to %d printable ASCII characters; repeatable' % REJECT_TEXT_MAX)
        ap.add_argument('--clear', action='store_true', help='remove the entries the patch has first')
        a = ap.parse_args(argv[1:])
        refuse_same(a.output, a.patch, a.game, *a.also)
        f = read_file(a.patch); game = game_arg(a.game, a.also)
        if a.clear: f = drop_rejects(f, game)
        f = set_rejects(f, game, reject_args(a.dump))
        with open(a.output, 'wb') as g: g.write(f)
        print_rejects(f); print('wrote', a.output, len(f), 'bytes')
        return
    if argv[:1] == ['version']:
        ap = argparse.ArgumentParser(prog='nxc.py version', description="Set the patch's own version, in INF1, shown on the menu's Patch: row as v and it.")
        ap.add_argument('patch'); ap.add_argument('game'); ap.add_argument('version', help="such as 1.0, up to %d characters, without the v; '' removes it" % VERSION_MAX)
        ap.add_argument('-o', '--output', required=True)
        ap.add_argument('--also', action='append', default=[], metavar='TAPE', help='a further file of the game, for a set of tapes; repeatable, in order')
        a = ap.parse_args(argv[1:])
        refuse_same(a.output, a.patch, a.game, *a.also)
        f = set_version(read_file(a.patch), game_arg(a.game, a.also), a.version)
        with open(a.output, 'wb') as g: g.write(f)
        print('version:', patch_version(f) or '(none)'); print('menu line:', credit_line(f)); print('wrote', a.output, len(f), 'bytes')
        return
    if argv[:1] == ['pak']:
        ap = argparse.ArgumentParser(prog='nxc.py pak', description="Add PAK1 (spec, \"PAK1\"): each BNK1 bank's CRC term and its stream's CRC-32, so that the dot command need not decode a bank it leaves packed. The same nonce, key and other blocks; every build the same.")
        ap.add_argument('patch'); ap.add_argument('game'); ap.add_argument('-o', '--output', required=True)
        ap.add_argument('--also', action='append', default=[], metavar='TAPE', help='a further file of the game, for a set of tapes; repeatable, in order')
        a = ap.parse_args(argv[1:])
        refuse_same(a.output, a.patch, a.game, *a.also)
        f = with_pak(read_file(a.patch), game_arg(a.game, a.also))
        with open(a.output, 'wb') as g: g.write(f)
        print('PAK1: %d banks' % len(parse_pak(check_key(f, game_arg(a.game, a.also))[0].block(PAK_TAG)(dict(blocks(f)[1])[PAK_TAG])))); print('wrote', a.output, len(f), 'bytes')
        return
    if argv[:1] == ['set']:
        ap = argparse.ArgumentParser(prog='nxc.py set', description="Set one field of INF1 or PRF1, such as notes, enhanced_N, changes, tested, credit or pace, keeping the patch's key.")
        ap.add_argument('patch'); ap.add_argument('game'); ap.add_argument('field'); ap.add_argument('value', help="one line of printable ASCII; '' removes the field")
        ap.add_argument('-o', '--output', required=True)
        ap.add_argument('--also', action='append', default=[], metavar='TAPE', help='a further file of the game, for a set of tapes; repeatable, in order')
        a = ap.parse_args(argv[1:])
        refuse_same(a.output, a.patch, a.game, *a.also)
        f0 = read_file(a.patch)
        tag, key = field_place(f0, a.field)
        f = set_field(f0, game_arg(a.game, a.also), a.field, a.value)
        with open(a.output, 'wb') as g: g.write(f)
        print('%s %s: %s' % (tag.decode(), key, text_fields(f, tag).get(key, '(none)'))); print('wrote', a.output, len(f), 'bytes')
        return
    if argv[:1] == ['import-pok']:
        ap = argparse.ArgumentParser(prog='nxc.py import-pok', description="Add a .pok's trainers to a patch.")
        ap.add_argument('patch'); ap.add_argument('pok'); ap.add_argument('game'); ap.add_argument('-o', '--output', required=True)
        ap.add_argument('--publisher', help='INF1 publisher line for the menu, such as "Ocean, 1986"')
        ap.add_argument('--only', help='import only these trainers, comma-separated, as the .pok names them: "Name,Name"')
        ap.add_argument('--also', action='append', default=[], metavar='TAPE', help='a further file of the game, for a set of tapes; repeatable, in order')
        ap.add_argument('--top-bank', type=int, choices=range(8), metavar='0-7',
                        help='on a 128K game, the bank paged at 0xC000 in play, for .pok lines with bank 8 at 0xC000 or above')
        a = ap.parse_args(argv[1:]); notes = []
        only = [n.strip() for n in a.only.split(',')] if a.only is not None else None
        refuse_same(a.output, a.game, a.pok, *a.also)
        with open(a.pok, encoding='latin-1') as g: pok = g.read()
        f = import_pok(read_file(a.patch), game_arg(a.game, a.also), pok, a.publisher, notes, only, a.top_bank)
        with open(a.output, 'wb') as g: g.write(f)
        for n, why in notes: print('note: %s: %s' % (n, why))
        for k, t in enumerate(trainers(f)):
            print('%d  %-25s %s' % (k + 1, t[1], ' '.join('bank %d +%d=%d' % p for p in t[2])))
        print('wrote', a.output, len(f), 'bytes')
        return
    if argv[:1] == ['credit']:
        ap = argparse.ArgumentParser(prog='nxc.py credit', description="Set the names on the menu's credit line, in INF1.")
        ap.add_argument('patch'); ap.add_argument('game'); ap.add_argument('-o', '--output', required=True)
        ap.add_argument('--also', action='append', default=[], metavar='TAPE', help='a further file of the game, for a set of tapes; repeatable, in order')
        ap.add_argument('--patch-by', help="who made the patch; an empty name removes it")
        ap.add_argument('--colours-by', help="who painted the colours, shown only if the patch has a colour set; an empty name removes it")
        a = ap.parse_args(argv[1:])
        refuse_same(a.output, a.game, *a.also)
        f = set_credits(read_file(a.patch), game_arg(a.game, a.also), a.patch_by, a.colours_by)
        with open(a.output, 'wb') as g: g.write(f)
        print('menu line:', credit_line(f)); print('wrote', a.output, len(f), 'bytes')
        return
    if argv[:1] == ['rules']:
        ap = argparse.ArgumentParser(prog='nxc.py rules', description="Set which options go together (OPR1), keeping the patch's key. With no rule given, the block is written with none, which lifts the limit of two at once on its own.")
        ap.add_argument('patch'); ap.add_argument('game'); ap.add_argument('-o', '--output', required=True)
        ap.add_argument('--also', action='append', default=[], metavar='TAPE', help='a further file of the game, for a set of tapes; repeatable, in order')
        rule_arguments(ap)
        ap.add_argument('--remove', action='store_true', help='remove the block: the menu holds two at once again')
        a = ap.parse_args(argv[1:])
        refuse_same(a.output, a.patch, a.game, *a.also)
        rules = None if a.remove else (rules_from(a) or [])
        f = set_rules(read_file(a.patch), game_arg(a.game, a.also), rules)
        with open(a.output, 'wb') as g: g.write(f)
        print_rules(f); print('wrote', a.output, len(f), 'bytes')
        return
    if argv[:1] == ['make']:
        ap = argparse.ArgumentParser(prog='nxc.py make', description="Package a finished .nex and the game it was built from as a patch.")
        ap.add_argument('nex'); ap.add_argument('game', help='the .z80, .sna, .tap or .tzx the .nex was built from'); ap.add_argument('-o', '--output', required=True)
        ap.add_argument('--also', action='append', default=[], metavar='TAPE', help='for a tape: a further file of the release, such as its side B; repeatable, in order')
        ap.add_argument('--start', help='for a tape: the .z80 of the state the build starts from, taken from that tape')
        ap.add_argument('--tape-bank', action='append', default=[], metavar='N', help='for a tape: a bank the .nex lists beyond the game\'s own that holds blocks of the tape, such as a multiload\'s; repeatable, or N,N')
        ap.add_argument('--residual-max', type=int, help='for a tape: the most bytes of the start state not on the tape that the patch may carry (%d)' % RESIDUAL_MAX)
        ap.add_argument('--tape-map', action='append', default=[], metavar='BLOCK=STEPS', help='for a tape: a data block its loader decodes byte by byte, and how, such as 5=xor:C1,add:11,xor:92 (FILE:BLOCK in a set, from 0); repeatable, also for one block; tape-maps finds them')
        ap.add_argument('--file', help='the name a player has the game under; its own name by default')
        ap.add_argument('--reject', action='append', default=[], metavar='DUMP=MESSAGE', help='a dump known not to work, and why, up to %d characters, which a reader shows instead of its plain refusal; repeatable' % REJECT_TEXT_MAX)
        ap.add_argument('--zxdb', help='its ZXDB entry'); ap.add_argument('--title'); ap.add_argument('--publisher', help='for the menu, such as "Ocean, 1986"')
        ap.add_argument('--source', help='where a player gets the file, for the .nfo only, such as "TOSEC, ZXDB"')
        ap.add_argument('--patch-by'); ap.add_argument('--colours-by'); ap.add_argument('--credit', help="INF1's credit; a patch from NexClash keeps the default")
        ap.add_argument('--fix-label', metavar='TEXT', help='the menu\'s name for the NexClash build\'s line, 1 to %d characters, for a game "%s" does not fit, such as Colour' % (FIX_LABEL_MAX, FIX_LABEL))
        ap.add_argument('--no-main-line', action='store_true', help='no main line in the menu (INF1 main_line=none): the patch is always the NexClash build, for a game where playing the original from the patch makes no sense')
        ap.add_argument('--colours-label', metavar='TEXT', help='the menu\'s name for the colours line, 1 to %d characters, for a patch whose colour option is something else, such as Backgrounds; "%s" without it' % (COLOURS_LABEL_MAX, COLOURS_LABEL))
        ap.add_argument('--patch-version', metavar='V', help="the patch's own version, such as 1.0, up to %d characters; the menu shows v1.0" % VERSION_MAX)
        ap.add_argument('--build', help="what INF1 calls the build; the .nex's own name by default")
        ap.add_argument('--rom', type=int, choices=(0, 1, 2), default=0, help='0 not stated; 1 runs on the Next\'s own ROM; 2 needs the Sinclair 48K ROM, carried in the alt ROM')
        ap.add_argument('--highest-bank', type=int, help='the highest 16K bank the build uses at run time, if above the highest it lists')
        ap.add_argument('--set-highest-bank', action='append', default=[], metavar='NAME=N', help='for a set whose .nex lists banks the build does not (a SET3): the highest 16K bank it uses at run time, if above the highest it lists')
        ap.add_argument('--proof', action='append', default=[], metavar='KEY=VALUE', help='a PRF1 field; repeatable')
        ap.add_argument('--proof-file', help='PRF1 fields, as lines of KEY=VALUE')
        ap.add_argument('--colours', action='append', default=[], metavar='NAME=NEX', help='a colour set: the same build with it applied; repeatable')
        ap.add_argument('--language', action='append', default=[], metavar='NAME=NEX', help='a language set, the same way; repeatable')
        ap.add_argument('--toggle', action='append', default=[], metavar='NAME=NEX', help='a toggle that changes only what is shown: the same build with it on; repeatable, at most %d' % TOGGLES_MAX)
        ap.add_argument('--toggle-logic', action='append', default=[], metavar='NAME=NEX', help='a toggle that changes the game logic, as a bug fix does; needs a toggle_N proof line')
        ap.add_argument('--stock-graphics', action='store_true', help='use the last colour set, Original graphics, for the main line off, keeping the language selector')
        ap.add_argument('--game-language', metavar='CODE', help="the language the game itself is in, as an ISO 639 code such as en")
        ap.add_argument('--game-language-name', metavar='NAME', help="the language the game itself is in, as the menu's Language line names it with no language set chosen, such as Spanish; 1 to %d characters" % LANGUAGE_NAME_MAX)
        ap.add_argument('--language-code', action='append', default=[], metavar='NAME=CODE', help="a language set's ISO 639 code; repeatable")
        ap.add_argument('--text-by', help='who translated the text; kept in INF1, not on the menu')
        rule_arguments(ap)
        a = ap.parse_args(argv[1:])
        refuse_same(a.output, a.nex, a.game, *a.also)
        def named(items):
            out = {}
            for item in items:
                if '=' not in item: raise Wrong('%s is not NAME=NEX' % item)
                name, path = item.split('=', 1)
                refuse_same(a.output, path)
                out[name] = path
            return out
        lines = list(a.proof)
        if a.proof_file:
            with open(a.proof_file, encoding='ascii') as g: lines += [l.rstrip('\n') for l in g if l.strip() and not l.startswith('#')]
        proof = {}
        for line in lines:
            if '=' not in line: raise Wrong('%s is not KEY=VALUE' % line)
            k, v = line.split('=', 1)
            proof[k.strip()] = v.strip()
        target = dict(file=a.file or os.path.basename(a.game), title=a.title, zxdb_entry=a.zxdb, source=a.source)
        if a.also: target['file'] = [target['file']] + [os.path.basename(x) for x in a.also]
        with open(a.nex, 'rb') as g: built = g.read()
        info = dict(publisher=a.publisher, patch_by=a.patch_by, colours_by=a.colours_by, fix_label=a.fix_label, main_line='none' if a.no_main_line else None, colours_label=a.colours_label, version=a.patch_version, game_language_name=a.game_language_name,
                    build=a.build or os.path.splitext(os.path.basename(a.nex))[0], nex_md5=hashlib.md5(built).hexdigest())
        if a.stock_graphics: info['stock_graphics'] = 'Original graphics'
        if a.credit: info['credit'] = a.credit
        info.update(language_info(a.game_language, a.language_code, a.text_by, named(a.language)))
        tape_banks = [int(x, 0) for item in a.tape_bank for x in item.split(',') if x.strip()]; summary = {}
        if a.start: refuse_same(a.output, a.start)
        tog = {n: (p_, False) for n, p_ in named(a.toggle).items()}
        tog.update({n: (p_, True) for n, p_ in named(a.toggle_logic).items()})
        f, made = make([a.game] + a.also if a.also else a.game, a.nex, target, info, rom=a.rom, proof=proof, colours=named(a.colours), languages=named(a.language), highest_bank=a.highest_bank, toggles=tog,
                       rules=rules_from(a), start=a.start, tape_banks=tape_banks, residual_max=a.residual_max, tape_summary=summary,
                       tape_maps=tape_maps_of(a.tape_map) or None, rejects=reject_args(a.reject),
                       set_top={k: int(v, 0) for k, v in (x.split('=', 1) for x in a.set_highest_bank)})
        if summary:
            print('tape: %d data blocks; %d copies take %d bytes of the start state from it; %d bytes in %d sites are not on it; table %d bytes'
                  % (summary['blocks'], summary['copies'], summary['from_tape'], summary['residual'], summary['sites'], summary['table']))
            if summary['maps']: print('tape: %d copies take %d bytes through byte maps; the patch needs a loader that reads them' % (summary['maps'], summary['mapped']))
        for key, value in (('publisher', a.publisher), ('patch_by', a.patch_by), ('colours_by', a.colours_by)):
            if value and inf1_value(f, key) is None: raise Wrong('the menu names must end within the first %d bytes of INF1' % TEXT_READ)
        with open(a.output, 'wb') as g: g.write(f)
        print('rebuilds it exactly, MD5', info['nex_md5']); print(memory_text(dict(blocks(f)[1])[b'OPT1'][2]))
        together = bool(colour_sets(f)) + bool(languages(f)) + len(toggles_of(f))
        if together > OLD_HOLD and rules_of(f) is None:
            print('note: %d choices can be on together, but without OPR1 a loader before 26.12.31 lets no more than %d be on at once: --no-cap, or rules, lift that' % (together, OLD_HOLD))
        print_rules(f)
        for one in made["sets"]:
            print('set %s: %d bytes decoded in %d banks, %d at most at once, %d stored' % (one['name'], one['decoded'], one['banks'], one['largest'], one['stored']))
            if 'top' in one: print('set %s adds banks %s: %s' % (one['name'], ','.join(map(str, one['added'])), memory_text(one['top'])))
        print('wrote', a.output, len(f), 'bytes')
        return
    if argv[:1] == ['nxb-check']:
        ap = argparse.ArgumentParser(prog='nxc.py nxb-check', description="The menu's check of a patch's picture pack, as the dot command makes it: the pack's first 512 bytes and its length against INF1's nxb key.")
        ap.add_argument('patch'); ap.add_argument('pack', nargs='?', help='the .nxb; by default the patch\'s own name with %s, beside it' % PACK_EXT)
        a = ap.parse_args(argv[1:])
        f = read_file(a.patch); p = pack_of(f)
        if p is None: raise Wrong('this patch has no pack: INF1 has no nxb key, in its first %d bytes, whose CHOICE names a toggle of kind 3' % PACK_READ)
        path = a.pack or os.path.splitext(a.patch)[0] + PACK_EXT
        print('pack: %s for the %s line (toggle_%d); game_id %s, fits %s; its path at bank %d offset %d'
              % (os.path.basename(path), p['name'], p['toggle'] + 1, p['game_id'], p['fits'], p['bank'], p['offset']))
        try:
            with open(path, 'rb') as g: why = nxb_check(g.read(), p)
        except FileNotFoundError:
            why = 'missing'
        if why: raise SystemExit('Refused: %s: the %s line is N/A, its help "%s"' % (why, p['name'], PACK_HELP[why]))
        print('passes: the %s line is offered' % p['name'])
        return
    if argv[:1] == ['tape-maps']:
        ap = argparse.ArgumentParser(prog='nxc.py tape-maps', description="Find a tape's data blocks that its loader decodes byte by byte into the start state, and the maps that do it, for make's --tape-map.")
        ap.add_argument('tape'); ap.add_argument('--start', required=True, help='the .z80 of the state the build starts from')
        ap.add_argument('--also', action='append', default=[], metavar='TAPE', help='a further file of the release; repeatable, in order')
        a = ap.parse_args(argv[1:])
        with open(a.start, 'rb') as g: first = g.read()
        found = find_tape_maps(game_arg(a.tape, a.also), kind_of_name(a.tape), first)
        for k, steps in ((k, m) for k, v in sorted(found.items()) for m in block_maps(v)):
            print('--tape-map %s%d=%s' % ('%d:' % (k >> FILE_SHIFT) if a.also else '', k & BLOCK_MASK, steps_text(steps)))
        if not found: print('no block of the tape becomes the start state through a byte map')
        return
    if argv[:1] in (['add-dump'], ['add-target']):
        ap = argparse.ArgumentParser(prog='nxc.py ' + argv[0], description='Accept one more dump or tape, if it rebuilds the same banks.')
        ap.add_argument('patch'); ap.add_argument('known'); ap.add_argument('new'); ap.add_argument('-o', '--output', required=True)
        ap.add_argument('--file', help='the name a player has it under; the new file\'s own name by default')
        ap.add_argument('--zxdb', help='its ZXDB entry'); ap.add_argument('--title')
        ap.add_argument('--source', help='as for make')
        ap.add_argument('--residual-max', type=int, help='for a tape: as for make')
        ap.add_argument('--known-also', action='append', default=[], metavar='TAPE', help='a further file of the known release; repeatable, in order')
        ap.add_argument('--also', action='append', default=[], metavar='TAPE', help='a further file of the new release; repeatable, in order')
        ap.add_argument('--tape-map', action='append', default=[], metavar='BLOCK=STEPS', help='for a tape: as for make')
        ap.add_argument('--pc-only', action='store_true', help='allow a .sna that makes the loader on the Next refuse the whole patch')
        a = ap.parse_args(argv[1:])
        refuse_same(a.output, a.known, a.new, *a.known_also, *a.also)
        fields = dict(file=a.file or os.path.basename(a.new), zxdb_entry=a.zxdb, title=a.title, source=a.source)
        if a.also: fields['file'] = [fields['file']] + [os.path.basename(x) for x in a.also]
        f = add_target(read_file(a.patch), game_arg(a.known, a.known_also), game_arg(a.new, a.also), kind_of_name(a.new), fields, a.residual_max,
                       tape_maps_of(a.tape_map) or None, a.pc_only)
        with open(a.output, 'wb') as g: g.write(f)
        print('accepts', len(targets(f)), 'dumps; wrote', a.output, len(f), 'bytes')
        return
    ap = argparse.ArgumentParser(description='Apply or list a .nxc patch.')
    ap.add_argument('patch'); ap.add_argument('game', nargs='?', help='the game; without it, -o finds it beside the patch, as the loader does'); ap.add_argument('-o', '--output')
    ap.add_argument('--colours', help='a colour set by name; omit for the default; has no effect with --original')
    ap.add_argument('--language', help='a language set by name; has no effect with --original')
    ap.add_argument('--toggle', action='append', default=[], help='a toggle by name, on; repeatable; no effect with --original')
    ap.add_argument('--trainer', action='append', help='a trainer by number from 1 or by name; repeatable')
    ap.add_argument('--original', action='store_true', help='no patch: write the game itself, or with trainers a snapshot of it with them in; for a tape, the start state as a .z80, or a .nex when its table makes banks above 7')
    ap.add_argument('--also', action='append', default=[], metavar='TAPE', help='a further file of the game, for a patch that wants a set of tapes; repeatable, in order')
    ap.add_argument('--bare', action='store_true', help='a .nex without the menu, with the choices given here fixed in it; by default the .nex carries the menu, which starts with the choices given here')
    ap.add_argument('--packed', action='store_true', help='with --bare: the packed .nex the dot command writes on ENTER when it can (spec, "A packed .nex"): its BNK1 banks left out, their streams decoded by a stub as it starts; the bare .nex when it cannot be packed')
    ap.add_argument('--ram', choices=('1mb', '2mb'), help='the Next it is for: an option that needs more memory is refused, and a menu .nex leaves it out; by default nothing is checked and a menu .nex keeps every option')
    ap.add_argument('--pack-path', metavar='PATH', help="for a patch with a picture pack: the pack's absolute path on the Next, as the dot command writes it once the pack's check passes, into a bare .nex with the pack's toggle on and into a .nex that carries its menu")
    a = ap.parse_args(argv); f = read_file(a.patch)
    ram_top = {None: None, '1mb': NEXT_1MB, '2mb': NEXT_2MB}[a.ram]
    if colours_on(f): print('colour sets: (default) %s, on; %s, with %s off' % (colours_on(f), colour_sets(f)[0], colours_on(f)))
    else: print('colour sets:', ', '.join(['(default)'] + colour_sets(f) + [e['name'].decode('ascii', 'replace') for e in big_offered(f, KIND_COLOURS)]))
    for e in big_offered(f):
        print('%s: %s, its own banks %s' % (e['name'].decode('ascii', 'replace'), memory_text(option_top(f, e)), ','.join(map(str, e['added'])) or 'none'))
    if languages(f): print('languages:', ', '.join(['%s (default)' % game_language_name(f) if game_language_name(f) else '(default)'] + languages(f)))
    if toggles_of(f): print('toggles:', ', '.join(n + (' (changes the game logic)' if lg else '') for n, lg in toggles_of(f)))
    pack = pack_of(f)
    if pack: print('pack: %s beside it, for the %s line; game_id %s, fits %s; its path at bank %d offset %d' % (os.path.splitext(os.path.basename(a.patch))[0] + PACK_EXT, pack['name'], pack['game_id'], pack['fits'], pack['bank'], pack['offset']))
    print('trainers:', ', '.join(t[1] for t in trainers(f)) or '(none)')
    print_rules(f)
    print('version:', patch_version(f) or '(none)')
    print('needs', memory_text(dict(blocks(f)[1]).get(b'OPT1', bytes(3))[2:3][0] if len(dict(blocks(f)[1]).get(b'OPT1', b'')) == 3 else 0))
    print_rejects(f)
    for t in targets(f):
        print('accepts ' + ' + '.join('%s, %s, %d bytes' % (nm, KIND_NAMES.get(k_, 'unknown kind'), n_) for nm, k_, n_ in t['files']))
    for t, d in blocks(f)[1]:
        if t in (b'INF1', b'PRF1'): print(d.decode(errors='replace'), end='')
    if a.game or a.output:
        output = a.output or 'out.nex'
        if a.game: game = game_arg(a.game, a.also)
        else:
            found, game = find_game(a.patch, f)
            print('found beside it:', ', '.join(os.path.basename(x) for x in (found if isinstance(found, list) else [found])))
        refuse_same(output, a.patch, *(a.game, *a.also) if a.game else (found if isinstance(found, list) else [found]))
        if a.original: d = original_with_pokes(f, game, a.trainer, checked=True, ram_top=ram_top, language=a.language)    # a named file, as one under another name
        elif a.bare and a.packed:
            d = apply_packed(f, game, chosen=a.trainer, colours=a.colours, language=a.language, toggles=a.toggle, ram_top=ram_top)
            if d is None:
                print('not packed: the bare .nex')
                d = apply(f, game=game, colours=a.colours, chosen=a.trainer, language=a.language, toggles=a.toggle, ram_top=ram_top)
            d = with_pack_toggle(f, d, a.toggle, a.pack_path)
        elif a.bare: d = with_pack_toggle(f, apply(f, game=game, colours=a.colours, chosen=a.trainer, language=a.language, toggles=a.toggle, ram_top=ram_top), a.toggle, a.pack_path)
        else: d = apply_menu(f, game, chosen=a.trainer, colours=a.colours, language=a.language, toggles=a.toggle, ram_top=ram_top, pack_path=a.pack_path)
        if a.pack_path is not None:
            if pack_of(f) is None: raise Wrong('--pack-path is for a patch with a picture pack')
            pack_path_bytes(a.pack_path)
        with open(output, 'wb') as g: g.write(d)
        print('wrote', output, hashlib.md5(d).hexdigest())

if __name__ == '__main__':
    main(sys.argv[1:])
