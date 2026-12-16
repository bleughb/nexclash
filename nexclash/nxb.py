"""The .nxb picture pack, format 1.0 (draft agreed 2026-12-15 by both sides of the 0.2 ingredients: docs/formats/NXB.md):
write a pack, read one back the way each stage of the check table says, and the Next's codecs for its entries.

A pack holds a game's painted backdrops and gamefields outside the .nxc, beside it with the patch's stem and .nxb. The
patch names what it accepts in one INF1 key, after every menu key and within the 252 bytes a loader reads:
nxb=<game_id> <fits> <choice ID of the pack's toggle> <bank>:<offset> (single spaces, decimal). The loader checks the
header when it shows the menu and, when the pack's toggle is on and the pack passed, writes the pack's absolute path
into the 256 bytes at bank:offset. The patch does not name the codec (fits changes whenever the codec does): the game
checks the header's codec, game_id and fits itself when it first opens the pack. It reads one entry at a time.

write(path, target_system, game_id, fits, codec, entries, revision=1, align=0) -> the file's bytes
    entries: {key: bytes}; key = kind * 65536 + number. align=512 starts every entry on a 512-byte boundary.
menu_check(data, machine, game_id, fits, codecs=None) -> None, or the reason the option is greyed out
table_check(data) -> None, or the reason there are no pictures this session
entry(data, key) -> the entry's bytes, or None (not in the pack, or its CRC fails)
tool_check(data, ...) -> None, or the reason a tool refuses the pack (all of the above, every entry, the zero bytes)
inf1_value(game_id, fits, choice, bank, offset) -> INF1's nxb value; parse_inf1(value) -> its parts, or ValueError
set_inf1(f, game, value) -> the .nxc with nxb=value after every menu key (set it last); inf1_of(f) -> its parts or None
"""
import hashlib
import re
import struct
import zlib

MAGIC = b'NXBP'
HEADER = 512
ENTRY = 16
FIELDS = (('target_system', 24, 64), ('game_id', 88, 128), ('fits', 216, 64), ('codec', 280, 64))
GAME_ID = re.compile(r'^[a-z0-9]+(-[a-z0-9]+)*-[0-9]{4}$')
ID = re.compile(r'^[a-z][a-z0-9._-]*$')
MACHINES = {'spectrum-48k', 'spectrum-128k', 'spectrum-plus3', 'spectrum-next', 'cpc-464', 'cpc-6128', 'cpc-plus',
            'gx4000', 'aurora'}
KIND_PLACE, KIND_SCREEN = 0, 1          # the game's own places (rooms, stages, circuits); other painted screens
PATH_AREA = 256                         # the path's area at bank:offset: the bytes the loader may write, the NUL included
INF1_KEY = 'nxb'                        # INF1: nxb=<game_id> <fits> <choice> <bank>:<offset>
INF1_VALUE = re.compile(r'(\S+) (\S+) ([0-9]{1,3}) ([0-9]{1,3}):([0-9]{1,5})')
OLD_KEYS = ('game_id', 'pack_fits', 'pack_codec', 'pack_toggle', 'pack_path')     # the first draft's five keys


def crc(b):
    return zlib.crc32(b) & 0xFFFFFFFF


def key(kind, number):
    return kind * 65536 + number


def _text(value, size):
    b = value.encode('ascii')
    if not b or not all(0x21 <= c <= 0x7E for c in b) or len(b) >= size:
        raise ValueError('%r: 1 to %d printable characters, no spaces' % (value, size - 1))
    return b + bytes(size - len(b))


def write(path, target_system, game_id, fits, codec, entries, revision=1, align=0):
    keys = sorted(entries)
    if not keys or not all(0 <= k < 2 ** 32 and entries[k] for k in keys):
        raise ValueError('a pack holds at least one entry, each of 1 byte or more, keys 0 to 2^32-1')
    if not GAME_ID.match(game_id) or not ID.match(fits) or not 1 <= revision < 65536:
        raise ValueError('game_id, fits or revision does not follow the format')
    table, body = bytearray(), bytearray()
    at = HEADER + ENTRY * len(keys)
    for k in keys:
        if align:
            pad = -at % align
            body += bytes(pad)
            at += pad
        d = entries[k]
        table += struct.pack('<IIII', k, at, len(d), crc(d))
        body += d
        at += len(d)
    h = bytearray(HEADER)
    h[0:4] = MAGIC
    h[4], h[5] = 1, 0
    struct.pack_into('<HIHHIH', h, 6, HEADER, at, len(keys), ENTRY, crc(bytes(table)), revision)
    for (name, off, size), value in zip(FIELDS, (target_system, game_id, fits, codec)):
        h[off:off + size] = _text(value, size)
    struct.pack_into('<I', h, 508, crc(bytes(h[:508])))
    data = bytes(h) + bytes(table) + bytes(body)
    assert len(data) == at
    if path:
        with open(path, 'wb') as f:
            f.write(data)
    return data


def _field(h, off, size):
    return bytes(h[off:off + size]).split(b'\0', 1)[0].decode('ascii', 'replace')


def header(data):
    h = data[:HEADER]
    (hsize, length, count, esize, tcrc, rev) = struct.unpack_from('<HIHHIH', h, 6)
    f = {name: _field(h, off, size) for name, off, size in FIELDS}
    f.update(version=(h[4], h[5]), header_size=hsize, file_length=length, entry_count=count, entry_size=esize,
             table_crc=tcrc, revision=rev, header_crc=struct.unpack_from('<I', h, 508)[0])
    return f


def menu_check(data, machine, game_id, fits, codecs=None):
    """The menu, each launch: one 512-byte read and the file's size; game_id and fits as INF1 nxb names them. The patch
    does not name the codec (the game checks it): codecs=None, as a loader has it; a tool gives the codecs it reads."""
    if len(data) < HEADER:
        return 'too short'
    h = data[:HEADER]
    if h[0:4] != MAGIC:
        return 'not a pack'
    f = header(data)
    if f['version'][0] != 1:
        return 'newer format'
    if f['header_size'] != HEADER or f['entry_size'] != ENTRY:
        return 'header size'
    if crc(h[:508]) != f['header_crc']:
        return 'header damaged'
    if f['file_length'] != len(data):
        return 'wrong length'
    if machine not in f['target_system'].split(','):
        return 'other machine'
    if f['game_id'] != game_id:
        return 'other game'
    if f['fits'] != fits:
        return 'other build'
    if codecs is not None and f['codec'] not in codecs:
        return 'unknown codec'
    return None


def table(data):
    f = header(data)
    return [struct.unpack_from('<IIII', data, HEADER + ENTRY * i) for i in range(f['entry_count'])]


def table_check(data):
    """First use in the game: the table against table_crc, keys ascending, entries in place."""
    f = header(data)
    n = f['entry_count']
    if n < 1:
        return 'no entries'
    if crc(data[HEADER:HEADER + ENTRY * n]) != f['table_crc']:
        return 'table damaged'
    end, last = HEADER + ENTRY * n, None
    for k, off, length, _ in table(data):
        if last is not None and k <= last:
            return 'keys out of order'
        if off < end or length < 1 or off + length > f['file_length']:
            return 'entry out of place'
        end, last = off + length, k
    return None


def find(data, k):
    """Binary search of the table -> (offset, length, crc) or None."""
    t = table(data)
    lo, hi = 0, len(t)
    while lo < hi:
        mid = (lo + hi) // 2
        kk, off, length, c = t[mid]
        if kk == k:
            return off, length, c
        lo, hi = (mid + 1, hi) if kk < k else (lo, mid)
    return None


def entry(data, k):
    """Each entry, as it is read: binary search, then its CRC before decoding."""
    at = find(data, k)
    if at is None:
        return None
    b = data[at[0]:at[0] + at[1]]
    return b if crc(b) == at[2] else None


def tool_check(data, machine, game_id, fits, codecs, sha256=None):
    """Tools and installers: all of the above, every entry's CRC, the text fields and the zero bytes; the whole file's
    SHA-256 against the one recorded for it, when given."""
    why = menu_check(data, machine, game_id, fits, codecs) or table_check(data)
    if why:
        return why
    h = data[:HEADER]
    f = header(data)
    if h[22:24] != b'\0\0' or any(h[344:508]):
        return 'header zero bytes'
    if f['revision'] < 1:
        return 'revision'
    for name, off, size in FIELDS:
        raw = h[off:off + size]
        text = raw.split(b'\0', 1)[0]
        if len(text) == size or any(raw[len(text):]) or not text or not all(0x21 <= c <= 0x7E for c in text):
            return name + ' text'
    machines = f['target_system'].split(',')
    if len(set(machines)) != len(machines) or not set(machines) <= MACHINES:
        return 'target_system list'
    if not GAME_ID.match(f['game_id']) or not ID.match(f['fits']):
        return 'id pattern'
    used = bytearray(len(data))
    used[:HEADER + ENTRY * f['entry_count']] = b'\1' * (HEADER + ENTRY * f['entry_count'])
    for k, off, length, c in table(data):
        if crc(data[off:off + length]) != c:
            return 'entry %08X damaged' % k
        used[off:off + length] = b'\1' * length
    if any(data[i] for i in range(len(data)) if not used[i] and i >= HEADER):
        return 'padding not zero'
    if sha256 and hashlib.sha256(data).hexdigest() != sha256:
        return 'not the pack recorded (SHA-256)'
    return None


# ---------------------------------------------------------------------------------------------
# Codec nxc.layer2-320x256-zx0@1 (docs/formats/NXB.md "Next codecs"): one Layer 2 picture, 320 x 256 at 8 bits.
# ---------------------------------------------------------------------------------------------

L2_320 = 'nxc.layer2-320x256-zx0@1'
L2_PAGES, L2_PAGE = 10, 8192
L2_HEAD = 512 + 2 * L2_PAGES             # the palette, then the ten streams' lengths
L2_WINDOW = 16384                        # a reader maps two 8K pages: a stream must end within the page after its own


def l2_encode(pixels, palette, pack):
    """pixels: 81,920 bytes as Layer 2 holds them at 320 x 256 (a column at a time); palette: 512 bytes, two a colour
    as NEXTREG 0x44 takes them; pack: ZX0 compressor. -> the entry's bytes."""
    if len(pixels) != L2_PAGES * L2_PAGE or len(palette) != 512:
        raise ValueError('a 320 x 256 picture is 81,920 bytes and its palette 512')
    streams = [pack(pixels[i:i + L2_PAGE]) for i in range(0, len(pixels), L2_PAGE)]
    return bytes(palette) + struct.pack('<10H', *map(len, streams)) + b''.join(streams)


def l2_layout(data):
    """-> [(offset, length)] of the ten streams in the entry, or raise ValueError when the entry breaks the codec."""
    if len(data) < L2_HEAD:
        raise ValueError('shorter than its palette and lengths')
    lengths = struct.unpack_from('<10H', data, 512)
    at, out = L2_HEAD, []
    for n in lengths:
        if n < 1 or (at % L2_PAGE) + n > L2_WINDOW:
            raise ValueError('a stream is empty or runs past the reader\'s two-page window')
        out.append((at, n))
        at += n
    if at != len(data):
        raise ValueError('the lengths do not add up to the entry (%d, %d)' % (at, len(data)))
    return out


def l2_decode(data):
    """-> (pixels, palette): the decoder's own checks (nxc.unzx0) on each stream, every one exactly 8K."""
    from .nxc import unzx0
    pixels = bytearray()
    for at, n in l2_layout(data):
        page = unzx0(bytes(data[at:at + n]), L2_PAGE)
        if len(page) != L2_PAGE:
            raise ValueError('a stream does not give 8K')
        pixels += page
    return bytes(pixels), bytes(data[:512])


# ---------------------------------------------------------------------------------------------
# The patch's side: the reader's page (asm/lib/nxb_reader.asm), the builder's declaration, INF1, the .nxcr
# ---------------------------------------------------------------------------------------------

READER_PATH = 1024                      # nxb_path's offset in the reader's page: INF1 nxb=... BANK:1024


def crc_tables():
    """CRC-32 (zlib's) as the reader's table look-up wants it (nxb_crc): four 256-byte tables, one for each byte of an
    entry of the usual table."""
    t = []
    for i in range(256):
        c = i
        for _ in range(8):
            c = (c >> 1) ^ 0xEDB88320 if c & 1 else c >> 1
        t.append(c)
    return bytes((t[i] >> (8 * k)) & 255 for k in range(4) for i in range(256))


def reader_page(code, syms, base, ids, path=None):
    """The reader's 8K page as a build lists it: code (the assembled page from base on, lib/nxb_reader.asm first), its
    CRC-32 tables written at nxb_crc, ids = (game_id, fits, codec), the pack it reads, written at nxb_ids (the game
    refuses any other pack), and path (a test build's, for a loader that does not write it) at nxb_path; a release
    build leaves the path zero for the loader. -> a bytearray the game fills further (its own tables)."""
    if syms['nxb_path'] - base != READER_PATH or syms['nxb_crc'] != base or base % 0x2000:
        raise ValueError('the reader must start its page (nxb_crc at the page\'s start, nxb_path at +1024)')
    page = bytearray(8192)
    page[:len(code)] = code
    page[0:1024] = crc_tables()
    raw = b''
    for (name, _off, size), value in zip(FIELDS[1:], ids):
        if not value or len(value) >= size or not value.isascii() or not value.isprintable():
            raise ValueError('the reader\'s %s must be 1 to %d printable ASCII characters' % (name, size - 1))
        raw += value.encode('ascii') + b'\0'
    at = syms['nxb_ids'] - base
    if any(page[at:at + 256]):
        raise ValueError('nxb_ids is not the reader\'s 256 zero bytes')
    page[at:at + len(raw)] = raw
    if path:
        raw = path.encode('ascii') + b'\0'
        if len(raw) > PATH_AREA:
            raise ValueError('the pack path is %d bytes with its 0: %d at most' % (len(raw), PATH_AREA))
        page[READER_PATH:READER_PATH + len(raw)] = raw
    return page


def build(system, game_id, fits, codec, entries, made):
    """A game's pack, written and checked at every stage of the check table. entries: {key: bytes}; made: [{key, kind,
    number, what, from}] in the order the .nxcr lists them (from: the files each entry was made from). -> (the pack's
    bytes, made with each entry's offset, length and CRC-32 added)."""
    data = write(None, system, game_id, fits, codec, entries)
    wrong = tool_check(data, system, game_id, fits, [codec])
    if wrong:
        raise ValueError('the pack fails its own checks: %s' % wrong)
    rows = []
    for m in made:
        at = find(data, m['key'])
        rows.append(dict(m, offset=at[0], length=at[1], crc32='%08X' % at[2]))
    return data, rows


def declare(data, made, toggle, bank, rebuild, path=None):
    """What a game's builder hands the packager as a.nxc_pack (nxcout then sets INF1's nxb key, records the pack in
    the .nxcr and keeps the .nxb beside the .nxc): the pack (build()), the toggle that reads it, the bank of the
    reader's page, how the pack is made again, and the path a test build carries (None for a release build)."""
    h = header(data)
    return dict(toggle=toggle, data=data, made=made, rebuild=rebuild, path=path, game_id=h['game_id'], fits=h['fits'],
                codec=h['codec'], bank=bank, offset=READER_PATH)


def nxcr_record(pack, file_name):
    """The .nxcr's packs entry for a declared pack (declare()), named as it ships beside the .nxc."""
    data = pack['data']
    return dict(file=file_name, size=len(data), sha256=hashlib.sha256(data).hexdigest(), format='NXBP 1.0',
                game_id=pack['game_id'], fits=pack['fits'], codec=pack['codec'],
                option=pack['toggle'], path=pack.get('path'),
                entries=[dict(key='0x%08X' % m['key'], kind=m['kind'], number=m['number'], what=m['what'],
                              sources=m['from'], offset=m['offset'], length=m['length'], crc32=m['crc32'])
                         for m in pack['made']],
                rebuild=pack['rebuild'])


def pack_toggle(f, toggle):
    """The choice ID the .nxc f gives its toggle named toggle (INF1 nxb's third part)."""
    from . import nxc
    for e in nxc.sets(f):
        if e['name'].decode('ascii', 'replace') == toggle and e['kind'] in (nxc.KIND_TOGGLE, nxc.KIND_TOGGLE_LOGIC):
            return e['choice']
    raise ValueError('the patch has no toggle %r' % toggle)

def parse_inf1(value):
    """INF1's nxb value -> {game_id, fits, choice, bank, offset}, or ValueError."""
    m = INF1_VALUE.fullmatch(value or '')
    if not m:
        raise ValueError('nxb is <game_id> <fits> <choice> <bank>:<offset>, single spaces, decimal: %r' % value)
    out = dict(game_id=m[1], fits=m[2], choice=int(m[3]), bank=int(m[4]), offset=int(m[5]))
    if not GAME_ID.match(out['game_id']) or len(out['game_id']) >= 128:
        raise ValueError('nxb: the game_id does not follow the rule: %r' % out['game_id'])
    if not ID.match(out['fits']) or len(out['fits']) >= 64:
        raise ValueError('nxb: the fits ID does not follow the rule: %r' % out['fits'])
    if not 1 <= out['choice'] <= 255 or not 0 <= out['bank'] <= 223 or out['offset'] + PATH_AREA > 8192:
        raise ValueError('nxb: choice 1 to 255, bank 0 to 223, and the path area within the bank\'s first 8K: %r' % value)
    return out


def inf1_value(game_id, fits, choice, bank, offset=READER_PATH):
    """INF1's nxb value for a pack: checked as a loader will read it."""
    value = '%s %s %d %d:%d' % (game_id, fits, choice, bank, offset)
    parse_inf1(value)
    return value


def inf1_of(f):
    """The .nxc f's nxb key as a loader reads it (within the first TEXT_READ bytes of INF1) -> its parts, or None."""
    from . import nxc
    for line in dict(nxc.blocks(f)[1]).get(b'INF1', b'')[:nxc.TEXT_READ].split(b'\n'):
        k, eq, v = line.partition(b'=')
        if eq and k == INF1_KEY.encode():
            return parse_inf1(v.decode('latin-1'))
    return None


def set_inf1(f, game, value):
    """The .nxc f with INF1's nxb=value after every menu key (an nxb line already there, and the first draft's five
    keys, taken out), the same nonce and blocks, a new check value. Refused unless the line ends within the first
    TEXT_READ bytes, where a loader reads it. Set it last: nxc.py set puts a menu key set later among the menu's
    lines, before it, and a game whose packaging adds one (a tape step's build_screen) calls this again after."""
    from . import nxc
    parse_inf1(value)
    st, bl = nxc.check_key(f, game)[:2]
    out = [[t, d] for t, d in bl]
    for e in out:
        if e[0] != b'INF1':
            continue
        name = lambda line: line.partition(b'=')[0].decode('latin-1')
        lines = [l + b'\n' for l in e[1].split(b'\n') if l and name(l) not in (INF1_KEY,) + OLD_KEYS]
        menu = [l for l in lines if name(l) in nxc.MENU_KEYS]
        ours = ('%s=%s\n' % (INF1_KEY, value)).encode()
        e[1] = b''.join(menu + [ours] + [l for l in lines if name(l) not in nxc.MENU_KEYS])
        end = len(b''.join(menu)) + len(ours)
        if end > nxc.TEXT_READ:
            raise ValueError('INF1 nxb must end within the first %d bytes of INF1 (the menu keys take %d, it ends at %d)'
                             % (nxc.TEXT_READ, len(b''.join(menu)), end))
        break
    else:
        raise ValueError('the patch has no INF1')
    return nxc.seal(f[:nxc.CHECK_AT], out, st)


def inf1_check(f, game):
    """For selftest --tools, on any .nxc and its game: nxb set after every menu key, read back, nothing the patch gives
    changed, set again in place, the first draft's keys taken out, too long a line refused. -> [problems]."""
    from . import nxc
    bad = []
    value = inf1_value('test-game-1985', 'test-fit.1', 3, 13)
    g = set_inf1(f, game, value)
    if inf1_of(g) != dict(game_id='test-game-1985', fits='test-fit.1', choice=3, bank=13, offset=READER_PATH):
        bad.append('nxb not read back: %r' % inf1_of(g))
    names = [l.partition(b'=')[0].decode() for l in dict(nxc.blocks(g)[1])[b'INF1'].split(b'\n') if l]
    at = names.index(INF1_KEY)
    if any(n in nxc.MENU_KEYS for n in names[at:]) or any(n not in nxc.MENU_KEYS for n in names[:at]):
        bad.append('nxb not right after every menu key: %s' % names)
    if nxc.apply(g, game=game) != nxc.apply(f, game=game):
        bad.append('nxb changed what the patch gives')
    if set_inf1(g, game, value) != set_inf1(f, game, value) or names.count(INF1_KEY) != 1:
        bad.append('nxb set twice is not the same as once')
    long = nxc.set_field(f, game, 'publisher', 'P' * 60)          # menu keys of 60 bytes and more
    try:
        set_inf1(long, game, inf1_value('a' * 122 + '-1985', 'f' * 63, 255, 223, 7936))
        bad.append('a line ending past %d bytes accepted' % nxc.TEXT_READ)
    except ValueError:
        pass
    for v in ('test-game-1985 test-fit.1 3 13', 'test-game-1985  test-fit.1 3 13:1024', 'Test-1985 test-fit.1 3 13:1024'):
        try:
            parse_inf1(v)
            bad.append('a wrong nxb value accepted: %r' % v)
        except ValueError:
            pass
    return bad


def selftest():
    """The draft's test vector (nxc_amstrad docs/nxb-draft-vector-2026-12-15.json), written and read back."""
    data = write(None, 'spectrum-next', 'test-game-1985', 'test-fit.1', 'nxc.test-raw@1',
                 {1: b'ROOM ONE', 5: b'ROOM FIVE!', 0x10000: b'MENU'})
    assert hashlib.sha256(data).hexdigest() == '79816c5afb49fdf96b6002c139521e0f8383d0e953f5c3aed641eb4a731d0930'
    assert crc(b'123456789') == 0xCBF43926 and header(data)['table_crc'] == 0x6720B4D4
    assert tool_check(data, 'spectrum-next', 'test-game-1985', 'test-fit.1', ['nxc.test-raw@1']) is None
    assert entry(data, 5) == b'ROOM FIVE!' and entry(data, 2) is None
    bad = bytearray(data)
    bad[570] ^= 1
    assert entry(bytes(bad), 5) is None and entry(bytes(bad), 1) == b'ROOM ONE'
    return True
