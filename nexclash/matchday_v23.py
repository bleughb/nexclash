"""Match Day (Ocean, 1984) 2.4 - engine 'matchday_v23': the owner's painted look as two menu options over the
published 2.2 build (NEXCLASH_REWORK=matchday_v23 with --altrom-fill whole; games/match_day.md "2.3", "2.4").

2.2 is matchday_v21's build: with both options off this engine's sprite build is that build with one more bank listed,
bank 11, all zeros (2.4: the picture pack's reader goes in its lower page when Painted scenery is on, and an .nxc
toggle cannot add a bank). The options are byte changes in banks every build lists, made from
asm/matchday_v23_hooks.asm (which includes matchday_v21's hooks unchanged) and the owner's paintings:

  Enhanced colours (colour set 'Enhanced', the painted players): the row tables (banks 13-15) from the painted sheet
    (match_day_PAINTING_SPRITES_painted.png); a palette bank per team pair holds 0 see-through, 1 strip, 2 socks,
    3 strip in shadow, 4 socks in shadow (KIT, by the game's 3-bit kit colour, so Change Team Colours and the
    controlled player's socks keep working), 5-15 the sheet's eleven other colours (9-bit); no pitch-green fill.
  Painted scenery (toggle, the painted pitch): Layer 2 (banks 16-18) between the sprites and the ULA holds the
    painted pitch (match_day_PITCH_painted.png, 1024 x 184) at the game's camera (0xE60B): s_frame draws the world
    columns that came into view after each crowd-copier call and sets the X scroll; the crowd (CROWD) is the painted
    crowd tiles (match_day_CROWD_TILES_painted.png) placed as the game's copier places its own ('tiles', default) or
    the still stand of the pitch picture ('still', a build setting); a copper list keeps the clock box and the
    score line on the ULA. 2.4: the painting is not in the build. It is the one entry of the picture pack beside the
    patch (Match Day (1984)(Ocean).nxb, docs/formats/NXB.md; codec nxc.match-day-pitch-zx0@1: its colours, then the
    pitch's 32 pages and the crowd's 2, each ZX0-packed), read at start-up by the shared reader (asm/lib/nxb_reader.asm,
    bank 11's lower page) and unpacked into pages 40-73 (not in the .nex; a 1MB Next has them). Without the pack, or
    with a damaged or another game's, PS_OK stays 0 and the game plays as with the option off.

The verifier is matchday_v21's, loaded as a private copy (B) with: the Layer 2 write window and X scroll modelled,
the painted pages allowed at slot 6, NEXTREG 0x16 / 0x44 allowed, and after every match-loop pass a layer check:
the shown Layer 2 equals the painting at the camera, row for row, and the crowd rows equal the painted tiles where
the copier put the game's (the copier's own placement checked against the ULA in the same pass). matchday_v21.py
itself is not touched.

The recipe (.nxcr): every asset both ways (recipe()): the figures' row tables and ball rows (base and Enhanced
colours), the kit and painted colours, the fill colour, the loading screen as NXCR assets; the pack's entry as a
pending asset (nexclash/recipe_codecs.py, codec nxc.match-day-pitch-zx0@1). NEXCLASH_ASSETS_FROM=FOLDER (a recipe's
export with its recipe.nxcr) builds every option and the pack from the files. NEXCLASH_PACK_PATH=c:/... makes a test
build with the pack's path written in, for a loader that does not write it.

CLI (the owner's one command after editing a painting; the inputs are read beside the snapshot):
    python -m nexclash.matchday_v23 build GAME.z80 [-o DIR] [--crowd tiles|still]
"""
import collections
import hashlib
import importlib.util
import json
import os
from . import nxb
from .detectors import matchday_v23__HERE as _HERE

CROWD = 'tiles'                         # build setting: 'tiles' (the painted crowd tiles, animated) or 'still'


def _private_base():
    """matchday_v21 loaded a second time under its own name, so this engine's overrides never reach the real one."""
    spec = importlib.util.spec_from_file_location('nexclash._matchday_v21_for_v23', os.path.join(_HERE, 'matchday_v21.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


B = _private_base()
CMP = B.CMP
TAIL_ADDR, ROM_ORG, ALT_PAGE, INTERIORS = B.TAIL_ADDR, B.ROM_ORG, B.ALT_PAGE, getattr(B, 'INTERIORS', None)

# ---- inputs (beside the snapshot: the reference folder)
PITCH_PNG = 'match_day_PITCH_painted.png'
CROWD_PNG = 'match_day_CROWD_TILES_painted.png'
SHEET_PNG = 'match_day_PAINTING_SPRITES_painted.png'
SHEET_LAYOUT = 'match_day_PAINTING_SPRITES_layout.json'
SCREEN = 'match_day_loading.scr'        # the published patch's loading picture (SCR1), for the _loading builds

# ---- the figures' colour contract (the owner's brief, 2026-12-01)
SEE = (100, 100, 100)                   # see-through on the sheet
STANDINS = {(255, 182, 109): 1, (145, 145, 255): 2, (182, 109, 36): 3, (73, 73, 182): 4}
# the game's 3-bit kit colour (Spectrum ink 0-7) -> (kit, kit in shadow): the owner's proposed shades
KIT = {0: ('242424', '000000'), 1: ('0000B6', '00006D'), 2: ('B60000', '6D0000'), 3: ('B600B6', '6D006D'),
       4: ('00B600', '006D00'), 5: ('00B6B6', '006D6D'), 6: ('B6B600', '6D6D00'), 7: ('B6B6B6', '6D6D6D')}
FILL_STOPGAP = (73, 146, 73)            # Painted scenery alone: the 2.2 figures' fill (index 13) in the darker mown green

# ---- Next memory (asm/matchday_v23_hooks.asm)
L2BANK, PITCH_PG, CROWD_PG = 16, 40, 72
SV_ON_A, SV_CAM_A = 0xDE00, 0xDE02      # ST + 0x1E00 / 0x1E02 in the state page (slot 6 at 0xC000)
PS_OK_OFF = 0x1E04                      # ST + 0x1E04: 1 when s_setup read the painting from the pack (state page offset)

# ---- the picture pack (docs/formats/NXB.md): one entry, the pitch and the crowd tiles
PACK_BANK, PACK_PAGE = 11, 22           # the reader's page: bank 11's lower page (every build lists bank 11)
PACK_BUF = 74                           # pages 74-81: where the entry is read to (memory every Next has)
PACK_GAME_ID = 'match-day-1984'         # nxc-common catalogue/zx-spectrum.json
PACK_FITS = 'match-day.pitch.1'         # what the patch accepts: this entry, this codec
PACK_CODEC = 'nxc.match-day-pitch-zx0@1'
PACK_SYSTEM = 'spectrum-next'
PACK_TOGGLE = 'Painted scenery'
PACK_KEY = 1                            # kind 0 (the game's places), number 1: the pitch
STREAMS = 34                            # the 32 pitch pages, then the 2 crowd pages: pages 40-73
OPS = (0x9939, 0x9947, 0x9955, 0x9963, 0x9971, 0x997F, 0x998D)   # the crowd copier's 7 source operands
TILE0 = 0xE048                          # the game's crowd tiles: shift s, block j at TILE0 + 0x120 s + 0x60 j


def _profile_path():
    return os.path.join(_HERE, '..', 'docs', 'profiles', 'match_day_v23.json')


def load_profile():
    return json.load(open(_profile_path()))


def _syms():
    return {k: int(v, 16) for k, v in load_profile()['hooks']['syms'].items()}


def nine(rgb):
    """(r, g, b) on the Next's levels -> the two NEXTREG 0x44 bytes."""
    r, g, b = (min(7, round(v * 7 / 255)) for v in rgb)
    return (r << 5) | (g << 2) | (b >> 1), b & 1


def _hex(c):
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


# =============================================================================================
# The painted figures
# =============================================================================================
def read_figures(png, layout_path):
    """The painted sheet -> (colour map in matchday_v21's form {key: [check, kind, 8 nibbles, clear bits]}, the
    eleven colours of entries 5-15, report). Every pixel a figure shows is read explicitly: a stand-in colour is
    its live entry, grey is see-through, any other colour one of at most eleven; a pixel painted two ways in two
    copies keeps the first (counted)."""
    from PIL import Image
    from . import coloursheet as cs
    lay = cs.load_layout(layout_path)
    img = Image.open(png).convert('RGB')
    if list(img.size) != lay['size']:
        raise ValueError('%s is %dx%d, its layout says %dx%d' % ((png,) + img.size + tuple(lay['size'])))
    seen = {}
    counts = collections.Counter()
    for comp in lay['composites']:
        parts = cs._parts_of(comp)
        own = cs.owners(dict(parts=parts), clear=True)
        ox, oy = comp.get('ox', 0), comp.get('oy', 0)
        own = {(x, y): v for (x, y), v in own.items() if ox <= x < ox + comp['w'] and oy <= y < oy + comp['h']}
        for (px, py), (n, i) in own.items():
            c, r, key, bit, code, dflt = parts[n]['pixels'][i]
            v = img.getpixel((comp['x'] + px - ox, comp['y'] + py - oy))
            k = (key, bit)
            if k in seen:
                if seen[k][0] != v:
                    counts['pixels painted two ways in two copies (first kept)'] += 1
                continue
            seen[k] = (v, parts[n]['entries'][key][0])
    other = collections.Counter(v for v, _ in seen.values() if v not in STANDINS and v != SEE)
    if len(other) > 11:
        raise ValueError('the sheet uses %d colours besides the stand-ins and grey: at most 11' % len(other))
    fixed = sorted(other, key=lambda c: (-other[c], c))
    index = dict(STANDINS)
    index.update({c: 5 + i for i, c in enumerate(fixed)})
    cmap = {}
    for (key, bit), (v, check) in seen.items():
        e = cmap.setdefault(key, [check, 1, [0] * 8, 0])
        if v == SEE:
            e[3] |= 0x80 >> bit
            counts['see-through'] += 1
        else:
            e[2][bit] = index[v]
            counts['entry %d' % index[v]] += 1
    cmap = {k: (e if e[3] else e[:3]) for k, e in cmap.items()}
    return cmap, fixed, counts


# =============================================================================================
# The painted pitch and crowd
# =============================================================================================
class Art:
    """The painting as the build stores it: Layer 2 palette, the pitch's rows as indices, its 32 column pages, the
    crowd tiles' 12 pictures (t = shift * 3 + block, the game's order) and their 2 pages."""

    def __init__(s, pitch_png, crowd_png):
        from PIL import Image
        from .l2pal import collisions
        im = Image.open(pitch_png).convert('RGB')
        if im.size != (1024, 184):
            raise ValueError('%s is %dx%d: the pitch picture is 1024 x 184' % ((pitch_png,) + im.size))
        cr = Image.open(crowd_png).convert('RGB')
        if cr.size != (102, 104):
            raise ValueError('%s is %dx%d: the crowd tiles are 102 x 104' % ((crowd_png,) + cr.size))
        px, cp = im.load(), cr.load()
        cols = sorted(set(im.getdata()) | {cp[34 * k + x, 26 * r + y] for k in range(3) for r in range(4)
                                             for x in range(32) for y in range(24)})
        if len(cols) > 255:
            raise ValueError('%d colours: Layer 2 holds 255 here' % len(cols))
        s.colours = cols
        s.pal = [nine(c) for c in cols]
        top = [b1 for b1, _ in s.pal]
        if collisions(top, '8bit'):
            raise ValueError('a painted colour is the Next\'s see-through colour 0xE3: %s' % collisions(top, '8bit'))
        idx = {c: i for i, c in enumerate(cols)}
        s.rows = [bytes(idx[px[x, y]] for x in range(1024)) for y in range(184)]
        s.pitch_pages = []
        for j in range(32):
            pg = bytearray(8192)
            for k in range(32):
                x = 32 * j + k
                pg[256 * k:256 * k + 184] = bytes(s.rows[y][x] for y in range(184))
            s.pitch_pages.append(bytes(pg))
        # PNG cell (column 2 - block, row shift) = the game's tile t = 3 * shift + block (checked in games/match_day.md)
        s.tiles = []
        for t in range(12):
            sh, blk = divmod(t, 3)
            s.tiles.append([bytes(idx[cp[34 * (2 - blk) + x, 26 * sh + y]] for x in range(32)) for y in range(24)])
        s.crowd_pages = []
        for p in range(2):
            pg = bytearray(8192)
            for t in range(8 * p, min(12, 8 * p + 8)):
                o = (t & 7) * 768
                pg[o:o + 768] = b''.join(s.tiles[t])
            s.crowd_pages.append(bytes(pg))
        sha = lambda q: hashlib.sha256(open(q, 'rb').read()).hexdigest()
        s.sources = [dict(file=os.path.basename(q), sha256=sha(q)) for q in (pitch_png, crowd_png)]

    def pages(s):
        """{Next page: bytes} at run time."""
        d = {PITCH_PG + j: p for j, p in enumerate(s.pitch_pages)}
        d.update({CROWD_PG + j: p for j, p in enumerate(s.crowd_pages)})
        return d

    @classmethod
    def from_pages(cls, palette, pages):
        """The painting as a pack entry holds it (entry_decode, or a recipe's export read back): palette = 2n bytes as
        NEXTREG 0x44 takes them, pages = the 34 pages 40-73. The same checks as the paintings get."""
        from .l2pal import collisions
        if len(pages) != STREAMS or any(len(p) != 8192 for p in pages) or not 2 <= len(palette) <= 510 or len(palette) % 2:
            raise ValueError('the painting is 34 pages of 8K and 1 to 255 colours')
        s = cls.__new__(cls)
        s.pal = [(palette[i], palette[i + 1]) for i in range(0, len(palette), 2)]
        if collisions([b1 for b1, _ in s.pal], '8bit'):
            raise ValueError('a painted colour is the Next\'s see-through colour 0xE3')
        s.colours = [tuple(((b1 << 1 | (b2 & 1)) >> k & 7) * 255 // 7 for k in (6, 3, 0)) for b1, b2 in s.pal]
        s.pitch_pages, s.crowd_pages = [bytes(p) for p in pages[:32]], [bytes(p) for p in pages[32:]]
        for j, pg in enumerate(s.pitch_pages):
            if any(pg[256 * k + 184:256 * k + 256] != bytes(72) for k in range(32)):
                raise ValueError('pitch page %d has bytes below row 183' % (PITCH_PG + j))
        if s.crowd_pages[0][8 * 768:] != bytes(8192 - 8 * 768) or s.crowd_pages[1][4 * 768:] != bytes(8192 - 4 * 768):
            raise ValueError('a crowd page has bytes past its tiles')
        s.rows = [bytes(s.pitch_pages[x // 32][256 * (x % 32) + y] for x in range(1024)) for y in range(184)]
        s.tiles = [[bytes(s.crowd_pages[t // 8][(t & 7) * 768 + 32 * y:(t & 7) * 768 + 32 * y + 32]) for y in range(24)]
                   for t in range(12)]
        if max(max(r) for r in s.rows) >= len(s.pal) or max(max(r) for t in s.tiles for r in t) >= len(s.pal):
            raise ValueError('the painting uses a colour its palette does not have')
        return s

    def palette(s):
        return b''.join(bytes(p) for p in s.pal)

    def entry(s):
        """The pack entry, codec nxc.match-day-pitch-zx0@1: n, n colours (two bytes each, as NEXTREG 0x44 takes them),
        the 34 streams' lengths (u16), the 34 ZX0 streams (pages 40-73 in order). Checked by entry_layout."""
        import struct
        pg = s.pitch_pages + s.crowd_pages
        streams = [zx0(p) for p in pg]
        data = bytes((len(s.pal),)) + s.palette() + struct.pack('<%dH' % STREAMS, *map(len, streams)) + b''.join(streams)
        entry_layout(data)
        return data


def entry_layout(data):
    """-> (palette bytes, [(offset, length)] of the 34 streams), or ValueError where the entry breaks the codec as the
    game's pk_check refuses it: no colour, an empty stream, a stream past the page after the one it starts in, the
    lengths not adding up to the entry."""
    import struct
    if not data or not data[0] or len(data) < 1 + 2 * data[0] + 2 * STREAMS:
        raise ValueError('no colours, or shorter than its colours and lengths')
    n = data[0]
    lengths = struct.unpack_from('<%dH' % STREAMS, data, 1 + 2 * n)
    at, out = 1 + 2 * n + 2 * STREAMS, []
    for k in lengths:
        if k < 1 or (at % 8192) + k > 16384:
            raise ValueError('a stream is empty or runs past the reader\'s two-page window')
        out.append((at, k))
        at += k
    if at != len(data):
        raise ValueError('the lengths do not add up to the entry (%d, %d)' % (at, len(data)))
    return bytes(data[1:1 + 2 * n]), out


def entry_decode(data):
    """A pack entry -> Art (the decoder's own checks on each stream: exactly 8K out)."""
    from .nxc import unzx0
    palette, streams = entry_layout(data)
    pages = []
    for at, k in streams:
        page = unzx0(bytes(data[at:at + k]), 8192)
        if len(page) != 8192:
            raise ValueError('a stream does not give 8K')
        pages.append(page)
    return Art.from_pages(palette, pages)


def copper_list():
    """Lines 0-25: Layer 2 clipped to x 0-223 (the clock box is the ULA's); from line 26 x 0-255; lines 0-183 only."""
    mv = lambda r, v: bytes((r, v))
    clip = lambda x2: mv(0x1C, 1) + mv(0x18, 0) + mv(0x18, x2) + mv(0x18, 0) + mv(0x18, 183)
    wait = lambda line, h=0: bytes((0x80 | (h << 1) | (line >> 8), line & 255))
    return clip(223) + wait(26) + clip(255) + b'\xff\xff'


_ZX0 = {}


def zx0(data):
    from .nxcout import zx0_dir
    import subprocess
    import tempfile
    h = hashlib.md5(data).hexdigest()
    if h not in _ZX0:
        with tempfile.TemporaryDirectory() as d:
            a, b = os.path.join(d, 'i'), os.path.join(d, 'o')
            open(a, 'wb').write(data)
            subprocess.run([os.path.join(zx0_dir(), 'zx0'), '-f', a, b], check=True, capture_output=True)
            _ZX0[h] = open(b, 'rb').read()
    return _ZX0[h]


# =============================================================================================
# The build: matchday_v21's patch with an option's bytes
# =============================================================================================
class PaintPatch(B.MatchDayPatch):
    """matchday_v21's sprite build; enhanced = (colour map, eleven colours) or None, art = Art or None (Painted
    scenery), crowd = 'tiles' or 'still', pack_path = the pack's path written into a test build (None: the loader's).
    Neither option: matchday_v21's build with bank 11 listed, all zeros. imported: {asset id: bytes} read back from a
    recipe's export (IMPORTED), written over what the build makes from the paintings."""

    def __init__(self, enhanced=None, art=None, crowd=CROWD, pack_path=None, imported=None):
        B.MatchDayPatch.__init__(self, colours=enhanced[0] if enhanced else {})
        self.enhanced, self.art, self.crowd, self.pack_path = enhanced, art, crowd, pack_path
        self.imported = dict(IMPORTED if imported is None else imported)
        self.pack = self.pack_made = None
        n0 = len(self.stub_extra)
        if not enhanced and not art:
            return
        pr = load_profile()['hooks']
        sy = _syms()
        page = bytearray(self.page)
        stub = bytearray(self.stub_extra)

        def put(addr, data):
            page[addr - 0x2000:addr - 0x2000 + len(data)] = data

        def site(addr, old, new):
            o = addr - 0x2000
            if bytes(page[o:o + len(old)]) != old:
                raise ValueError('hook code at 0x%04X is %s, expected %s' % (addr, page[o:o + len(old)].hex(), old.hex()))
            page[o:o + len(new)] = new
        w16 = lambda v: bytes((v & 255, v >> 8))
        if enhanced:
            put(sy['pe_begin'], bytes.fromhex(pr['pe']))
            kit = b''.join(bytes(nine(_hex(KIT[c][0]))) for c in range(8)) + \
                b''.join(bytes(nine(_hex(KIT[c][1]))) for c in range(8))
            fix = b''.join(bytes(nine(c)) for c in enhanced[1]) + bytes(22 - 2 * len(enhanced[1]))
            # what the tables were made from, kept apart from the page: the palette check compares the colours shown
            # with these, so a broken table in the page (the 'kit' negative) cannot vouch for itself
            self.kit_bytes = bytes(self.imported.get('kit-colours', kit))
            self.fix_bytes = bytes(self.imported.get('painted-colours', fix))
            put(sy['PE_KIT'], self.kit_bytes)
            put(sy['PE_FIX'], self.fix_bytes)
            site(sy['getbank'], b'\x79\xE6\x07', b'\xC3' + w16(sy['pg_getbank']))
            stub += bytes(max(0, 0x80 - len(stub)))
            stub[sy['PE_FLAG'] - 0xD000] = 1
        if art:
            ps = bytearray.fromhex(pr['ps'])
            if crowd == 'still':                       # the stand from the pitch picture: rows 0-183, no tiles
                b0 = sy['ps_begin']
                ps[sy['s_frame.crowd'] - b0:sy['s_frame.crowd'] - b0 + 4] = bytes(4)
                ps[sy['s_cols.y0a'] + 1 - b0] = 0
                ps[sy['s_cols.y0b'] + 1 - b0] = 0xFF
                ps[sy['s_cols.y0c'] + 1 - b0:sy['s_cols.y0c'] + 3 - b0] = w16(64)
            put(sy['ps_begin'], bytes(ps))
            k = self.rom_code.find(b'\xCD' + w16(sy['w_close']), sy['e_frpost'] - ROM_ORG)
            site(ROM_ORG + k, b'\xCD' + w16(sy['w_close']), b'\xCD' + w16(sy['s_frame']))
            for e in ('e_cls', 'e_exit'):
                k = self.rom_code.find(b'\xCD' + w16(sy['hideall']), sy[e] - ROM_ORG)
                site(ROM_ORG + k, b'\xCD' + w16(sy['hideall']), b'\xCD' + w16(sy['s_off']))
            # the setup's NEXTREG 0x15,0x01 (just before its RET and PALROW) -> JP s_setup / NOP
            at = sy['PALROW'] - 5 - 0xD000
            if bytes(stub[at:at + 5]) != b'\xED\x91\x15\x01\xC9':
                raise ValueError('setup does not end NEXTREG 0x15,0x01 / RET')
            stub[at:at + 4] = b'\xC3' + w16(sy['s_setup']) + b'\x00'
            stub += bytes(max(0, sy['FILLSTOP'] + 3 - 0xD000 - len(stub)))
            put_s = lambda addr, data: stub.__setitem__(slice(addr - 0xD000, addr - 0xD000 + len(data)), data)
            put_s(sy['s_setup'], bytes.fromhex(pr['setup']))
            cop = copper_list()
            put_s(sy['PS_COP'], bytes((len(cop),)) + cop)
            put_s(sy['FILLSTOP'], self.imported.get('fill-colour', bytes(nine(FILL_STOPGAP))) + b'\x01')   # s_setup skips it with Enhanced on
            self.pack, self.pack_made = picture_pack(art)
        self.page = bytes(page)
        self.stub_extra = bytes(stub[:max(n0, _last_nonzero(stub))])

    def pack_page(self):
        """Bank 11's lower page with Painted scenery: the reader (asm/lib/nxb_reader.asm), its CRC-32 tables, the IDs
        of the pack it reads (game_id, fits, codec) and, in a test build only, the pack's path."""
        return bytes(nxb.reader_page(bytes.fromhex(load_profile()['hooks']['pack']), _syms(), 0xE000,
                                     (PACK_GAME_ID, PACK_FITS, PACK_CODEC), self.pack_path))

    def apply(self, snap):
        imp = self.imported
        frames, ball = (imp.get('figures-painted'), imp.get('ball-painted')) if self.enhanced else \
            (imp.get('figures'), imp.get('ball'))
        if frames is not None and ball is not None:     # the row tables read back from a recipe's export
            ram = snap.banks[5] + snap.banks[2] + snap.banks[0]
            self.cmap = cmap_from_tables(lambda a: ram[a - 0x4000], frames, ball)
        B.MatchDayPatch.apply(self, snap)
        if frames is not None and ball is not None and (
                self.extra_banks[14] + self.extra_banks[15] != frames or
                self.extra_banks[13][B.BALLTAB_OFF:B.BALLTAB_OFF + len(ball)] != ball):
            raise ValueError('the row tables read back are not ones the build can make')
        # every build lists bank 11, so that Painted scenery is a toggle: the reader's page is its bytes
        self.extra_banks[PACK_BANK] = (self.pack_page() if self.art else bytes(8192)) + bytes(8192)


def cmap_from_tables(peek, frames, ball):
    """The colour map (matchday_v21's form) that gives these row tables exactly: frames = banks 14-15 (32K, frame and
    upper-body rows at (address - FRAME_TAB) * 4), ball = the ball rows (BALLTAB_OFF in the state page, 512 bytes);
    peek = the game's own graphics. A recipe's export of the tables read back: the build and its verifier then work
    from what the tables hold (every pixel's nibble, a pixel the game draws or fills that the table leaves 0 cleared)."""
    cmap = {}

    def take(a, rows, fill, nibs):
        fm = B.enclosed_mask(rows) if fill else [0] * len(rows)
        for r, (v, f) in enumerate(zip(rows, fm)):
            ra = a + 2 * r
            row = nibs(ra)
            for x in range(16):
                ga, bit = ra + x // 8, x % 8
                c = row[x // 2] >> (4 if x % 2 == 0 else 0) & 15
                e = cmap.setdefault(B.key(ga), [peek(ga), 1, [0] * 8, 0])
                e[2][bit] = c
                if not c and (v >> (15 - x) & 1 or f >> (15 - x) & 1):
                    e[3] |= 0x80 >> bit
    rd = lambda a, n: [peek(a + 2 * r) << 8 | peek(a + 2 * r + 1) for r in range(n)]
    tab = lambda ra: frames[(ra - B.FRAME_TAB) * 4:(ra - B.FRAME_TAB) * 4 + 8]
    for f in range(B.FRAMES):
        take(B.FRAME_TAB + 56 * f, rd(B.FRAME_TAB + 56 * f, 28), True, tab)
    for u in range(B.UPPERS):
        take(B.UPPER_TAB + 36 * u, rd(B.UPPER_TAB + 36 * u, 18), True, tab)
    for a in range(B.BALL0, B.BALLEND, 2):
        take(a, rd(a, 1), False, lambda ra: ball[(ra - B.BALL0) * 4:(ra - B.BALL0) * 4 + 8])
    return {k: (e if e[3] else e[:3]) for k, e in cmap.items()}


def picture_pack(art):
    """-> (the .nxb's bytes, [what its entry is made from]): one entry, kind 0 number 1, the pitch and the crowd tiles
    in codec nxc.match-day-pitch-zx0@1, checked at every stage of the check table (nxb.build)."""
    data = art.entry()
    made = [dict(key=nxb.key(nxb.KIND_PLACE, PACK_KEY), kind=nxb.KIND_PLACE, number=PACK_KEY,
                 what='the pitch (1024 x 184) and the twelve crowd tiles (32 x 24), with their colours',
                 **{'from': list(getattr(art, 'sources', []))})]
    if len(data) > 8 * 8192 - 1:
        raise ValueError('the painting is more than the reader\'s buffer holds')
    return nxb.build(PACK_SYSTEM, PACK_GAME_ID, PACK_FITS, PACK_CODEC, {made[0]['key']: data}, made)


def loading_nex(nex, screen):
    """A built .nex -> the same with the loading picture in its header (byte 10 = 2), as the published 2.2's."""
    if len(screen) != 6912 or nex[10] != 0:
        raise ValueError('expected a .nex without a screen and a 6,912-byte screen')
    head = bytearray(nex[:512])
    head[10] = 2
    return bytes(head) + screen + nex[512:]


def _last_nonzero(b):
    n = len(b)
    while n and not b[n - 1]:
        n -= 1
    return n


OVERRIDE = {}                           # the CLI's --pitch / --crowd / --sheet: {input name: path}
# A rebuild from a recipe's export: NEXCLASH_ASSETS_FROM names the folder the assets were exported into (each under its
# recipe file name, the recipe beside them as recipe.nxcr); auto reads them back (import_recipe) into IMPORTED, and every
# build and the pack are made from them instead of from the paintings. Unchanged, they give the same builds and pack.
IMPORTED = {}


def inputs(z80):
    d = os.path.dirname(os.path.abspath(z80))
    p = lambda n: OVERRIDE.get(n) or os.path.join(d, n)
    missing = [n for n in (PITCH_PNG, CROWD_PNG, SHEET_PNG, SHEET_LAYOUT) if not os.path.exists(p(n))]
    if missing:
        raise ValueError('beside the snapshot: %s missing (the owner\'s paintings, staged in the reference folder)'
                         % ', '.join(missing))
    return p(PITCH_PNG), p(CROWD_PNG), p(SHEET_PNG), p(SHEET_LAYOUT)


LOOKS = (('sprites', False, False), ('enhanced', True, False), ('sprites_scenery', False, True),
         ('enhanced_scenery', True, True))


def sources(z80):
    """-> (colour map, eleven colours, figures report, Art): from the paintings beside the snapshot, or, after
    import_recipe, from a recipe's export (IMPORTED: the paintings are then not needed)."""
    if IMPORTED:
        pc = IMPORTED['painted-colours']
        fixed = [tuple(((pc[i] << 1 | (pc[i + 1] & 1)) >> k & 7) * 255 // 7 for k in (6, 3, 0))
                 for i in range(0, 22, 2)]
        return {}, fixed, {'read back from the recipe\'s export': 1}, IMPORTED['art']
    pitch, crowd_png, sheet, layout = inputs(z80)
    cmap, fixed, rep = read_figures(sheet, layout)
    return cmap, fixed, rep, Art(pitch, crowd_png)


def look_patch(z80, look, crowd=CROWD, pack_path=None, src=None):
    """The PaintPatch of a look (LOOKS, or a look with _still / _tiles)."""
    cmap, fixed, _, art = src or sources(z80)
    base = look.rsplit('_', 1)[0] if look.endswith(('_still', '_tiles')) else look
    cr = look.rsplit('_', 1)[1] if base != look else crowd
    en, sc = dict((n, (e, s_)) for n, e, s_ in LOOKS)[base]
    return PaintPatch((cmap, fixed) if en else None, art if sc else None, cr, pack_path)


def build_all(z80, out, name, say=print, crowd=CROWD, pack_path=None):
    """Plain + the four looks (+ the other crowd setting's two scenery looks as extra builds). -> {look: (path,
    patch)}, ok, Art. The picture pack is the same for every scenery look: <name>.nxb in out."""
    from . import z80tonex as zt
    from .nextboot import check
    src = sources(z80)
    cmap, fixed, rep, art = src
    say('Figures   : %d graphics bytes, 11 colours %s; %s' % (len(cmap), ' '.join('%02X%02X%02X' % c for c in fixed),
                                                             ', '.join('%s %d' % kv for kv in sorted(rep.items()))))
    say('Pitch     : %s, %d colours' % (', '.join(x['file'] for x in art.sources), len(art.pal)))
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    res, ok = {}, True
    looks = list(LOOKS) + [(n + '_' + ('still' if crowd == 'tiles' else 'tiles'), e, s) for n, e, s in LOOKS if s]
    scr = os.path.join(os.path.dirname(os.path.abspath(z80)), SCREEN)
    screen = IMPORTED.get('loading-screen') or (open(scr, 'rb').read() if os.path.exists(scr) else None)
    pack = None
    for look, en, sc in looks:
        patch = look_patch(z80, look, crowd, pack_path, src)
        path = os.path.join(out, '%s_%s.nex' % (name, look))
        conv = zt.convert(z80, path, None, True, quiet=True, patch=patch)
        bad = check(path, z80, patch, (conv[1], conv[1] + len(conv[2])), nexload=True)
        ok = ok and not bad
        extra = ''
        if sc:
            if pack is not None and patch.pack != pack[0]:
                raise ValueError('two scenery looks made different packs')
            pack = (patch.pack, patch.pack_made)
            extra = '; reader in bank %d%s' % (PACK_BANK, ', pack path written in: %s' % pack_path if pack_path else '')
        say('Build     : %-28s %s  boot %s%s' % (os.path.basename(path), md5(path), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200], extra))
        res[look] = (path, patch)
        if screen:                              # the published patch shows the tape's picture while it builds
            open(path[:-4] + '_loading.nex', 'wb').write(loading_nex(open(path, 'rb').read(), screen))
    open(os.path.join(out, name + '.nxb'), 'wb').write(pack[0])
    json.dump(pack[1], open(os.path.join(out, name + '_nxb.json'), 'w'), indent=1)     # what its entry is made from
    say('Pack      : %s.nxb  %d bytes, 1 entry (%d bytes), SHA-256 %s, fits %s, codec %s' % (
        name, len(pack[0]), pack[1][0]['length'], hashlib.sha256(pack[0]).hexdigest(), PACK_FITS, PACK_CODEC))
    return res, ok, art, pack


# =============================================================================================
# The recipe (.nxcr): every asset the options and the pack add, each both ways (nexclash/recipe_codecs.py)
# =============================================================================================
ASSET_LEN = {'figures': 32768, 'figures-painted': 32768, 'ball': 512, 'ball-painted': 512, 'kit-colours': 32,
             'painted-colours': 22, 'fill-colour': 2}


def import_recipe(folder):
    """IMPORTED from a recipe's export in folder (recipe.nxcr beside the files) -> how many assets were read back."""
    from . import recipe_codecs
    doc = json.load(open(os.path.join(folder, 'recipe.nxcr')))
    every = dict(doc['assets'], **doc.get('pending_assets', {}))
    IMPORTED.clear()
    n = 0
    for key, a in every.items():
        path = os.path.join(folder, a['file'])
        if a['codec'] == 'nxc.spectrum-loading-screen@1':
            continue                            # read below, against the screen the build would carry
        value = recipe_codecs.import_file(a, path)
        if a['codec'] == PACK_CODEC:
            IMPORTED['art'] = Art.from_pages(*value)
            h = hashlib.sha256(open(path, 'rb').read()).hexdigest()
            IMPORTED['art'].sources = [dict(file=a['file'], sha256=h)]
        else:
            IMPORTED[key] = value
        n += 1
    screen = doc['assets'].get('loading-screen')
    if screen:
        z = os.path.join(_REF_DIR[0], SCREEN) if _REF_DIR[0] else None
        if not z or not os.path.exists(z):
            raise ValueError('the loading screen is read back against the tape\'s (%s beside the snapshot)' % SCREEN)
        IMPORTED['loading-screen'] = recipe_codecs.import_file(screen, os.path.join(folder, screen['file']),
                                                               open(z, 'rb').read())
        n += 1
    for key, length in ASSET_LEN.items():
        if len(IMPORTED.get(key, b'')) != length:
            raise ValueError('the recipe\'s export has no %s of %d bytes' % (key, length))
    if 'art' not in IMPORTED:
        raise ValueError('the recipe\'s export has no picture pack entry')
    return n


_REF_DIR = [None]                       # the snapshot's folder (auto sets it): the tape's loading screen is there


def recipe(patch, screen_sha, pack_name, pack_made):
    """What the .nxcr says beyond what nxcr.create reads from the patch: -> dict(descriptions, declarations, pending,
    coverage) for nxcr.create. patch: the finished .nxc; screen_sha: the loading screen's SHA-256; pack_name: the .nxb's
    file name beside the patch; pack_made: what its entry is made from (nxb.build, or the toolkit's .nxcr)."""
    from . import nxc
    sy = _syms()
    stream = {e['name'].decode('ascii'): e['stream'] for e in nxc.sets(patch)}
    scen = stream[PACK_TOGGLE]
    span = lambda bank, offset, length: dict(bank=bank, offset=offset, length=length)
    rows = lambda what: dict(rows=4096, layout='one graphics row a PNG row (16 pixels): frames and upper bodies at '
                                                 '(address - 0xC460) * 4 in banks 14-15', colours=what)
    tables = lambda sfx, what: {
        'figures' + sfx: dict(label='The figures\' row tables: every player and keeper frame and upper body, a row of 16 '
                                    'sprite pixels at 4 bits, %s' % what, kind='sprites', access='editable',
                              file='figures%s.png' % sfx, codec='nxc.next-patterns-4bpp@1', params=rows(what),
                              spans=[span(14, 0, 16384), span(15, 0, 16384)]),
        'ball' + sfx: dict(label='The ball\'s and its shadow\'s rows, as the figures\' (%s)' % what, kind='sprites',
                           access='editable', file='ball%s.png' % sfx, codec='nxc.next-patterns-4bpp@1',
                           params=dict(rows=64, layout='0xA108-0xA187 at (address - 0xA108) * 4'),
                           spans=[span(13, B.BALLTAB_OFF, 512)])}
    colours = lambda aid, label, at, n: {aid: dict(label=label, kind='palettes', access='editable', file=aid + '.png',
                                                   codec='nxc.next-palette@1', params=dict(colours=n),
                                                   spans=[span(12, at - 0x2000, 2 * n)])}
    descriptions = {
        'Enhanced': 'Jon Attree\'s painted players (2026-12-01): skin, hair, boots and a dark edge, the team kit with its '
                    'shading. The row tables hold the painted sheet\'s indices (figures-painted, ball-painted); each '
                    'team\'s strip and socks still come from the game, with a darker shade for each kit colour '
                    '(kit-colours) and eleven painted colours (painted-colours). Adds pg_getbank (a JP at getbank, '
                    '0x%04X). Off by default.' % sy['getbank'],
        PACK_TOGGLE: 'Jon Attree\'s painted pitch and crowd on Layer 2 under the players, following the game\'s view, '
                     'read at start-up from the .nxb picture pack beside the patch (pitch-and-crowd). Adds s_frame, '
                     's_crowd, s_off and s_setup and the pack\'s reader in bank 11. Without the pack, or with another, '
                     'the game plays as with the option off. With Enhanced colours off, the old figures\' pitch-green '
                     'fill is drawn in the mown green (fill-colour). Off by default.',
    }
    verification = ('Replayed against the original game\'s recordings at every hook (nexclash matchday_v23.verify: '
                    'registers, memory, every sprite pixel, Layer 2 against the painting at the camera) and unit tests '
                    'on the paths the recordings do not reach.')
    hook = lambda label, effect, binding, text, mapped=None: dict(
        label=label, effect=effect, binding=binding, description=text, verification=verification,
        **({'mapped': mapped} if mapped else {}))
    declarations = {
        'hooks': hook('The figures as sprites (2.2)', 'display', 'base',
                      'matchday_v21\'s hooks in the alternate ROM (bank 12): the players, keepers, ball and shadow as '
                      'hardware sprites over the game\'s own XOR drawing, which is removed; the game decides every '
                      'move. Unchanged since 2.2.', dict(tables('', 'the game\'s own shapes: strip, socks and the '
                                                                   'pitch-green fill'))),
        'painted-players': hook('The painted players', 'display', 'Enhanced',
                                'The row tables, kit shades and painted colours Enhanced colours uses.',
                                dict(tables('-painted', 'the painted sheet\'s indices'),
                                     **colours('kit-colours', 'Each kit colour (0-7) and its shade in the shadow: 16 '
                                               'colours', sy['PE_KIT'], 16),
                                     **colours('painted-colours', 'The eleven painted colours (palette entries 5-15)',
                                               sy['PE_FIX'], 11))),
        'hook-frame': hook('Pitch and crowd (s_frame, s_crowd)', 'display', PACK_TOGGLE,
                           'e_frpost\'s CALL w_close (0x%04X) is CALL s_frame: the world columns that came into view are '
                           'drawn into Layer 2 from pages 40-71 and the X scroll set from the camera (0xE60B); the crowd '
                           'tiles from pages 72-73 where the game\'s copier put its own. Only when s_setup read the '
                           'painting (PS_OK).' % sy['e_frpost']),
        'hook-off': hook('Layer 2 off (s_off)', 'display', PACK_TOGGLE,
                         'e_cls and e_exit\'s CALL hideall are CALL s_off: Layer 2 off for the menus, the walk-on and '
                         'half time.'),
        'setup': hook('Set-up (s_setup, the stub at 0x%04X)' % sy['s_setup'], 'other', PACK_TOGGLE,
                      'The setup\'s last NEXTREG is JP s_setup: the painting read from the pack through the shared reader '
                      '(bank 11, 0xE000 at slot 7; INF1 nxb), unpacked into pages 40-73 and its colours made Layer 2\'s; '
                      'then Layer 2 and the copper list that keeps the clock box and the score line on the ULA; with '
                      'Enhanced colours off the figures\' fill colour.',
                      {'fill-colour': dict(label='The old figures\' pitch-green fill with Painted scenery alone '
                                                 '(index 13 of every sprite palette bank)', kind='palettes',
                                           access='editable', file='fill-colour.png', codec='nxc.next-palette@1',
                                           params=dict(colours=1), spans=[span(10, sy['FILLSTOP'] - 0xC000, 2)])}),
        'loading-screen': hook('Loading screen', 'display', 'base', 'The tape\'s own loading screen, shown while the '
                               'patch applies.', {'loading-screen': dict(
                                   label='Loading screen', kind='loading-screens', access='editable',
                                   file='loading-screen.png', codec='nxc.spectrum-loading-screen@1',
                                   params=dict(source='nex-ula', sha256={'target-0': screen_sha}), spans=[])}),
    }
    pending = {}
    for m in pack_made:
        pending['pitch-and-crowd'] = dict(
            label='The painted pitch (1024 x 184) and the twelve crowd tiles (32 x 24), with their colours',
            kind='playfields', view='set-%d' % scen, access='editable', owner=scen, file='pitch-and-crowd.png',
            codec=PACK_CODEC, requires=['nxcr.pack-entry@1'], spans=[],
            params=dict(pack=pack_name, key='0x%08X' % m['key'], offset=m['offset'], length=m['length'],
                        crc32=m['crc32'], sources=m['from']))

    def coverage(sets, cov):
        names = {x['name'] for x in sets}
        cov = dict(cov, sprites='complete', options='complete', **{'loading-screens': 'complete'})
        cov['palettes'] = 'complete' if 'Enhanced' in names or PACK_TOGGLE in names else cov.get('palettes', 'unmapped')
        if PACK_TOGGLE in names:
            cov['playfields'] = 'complete'
        return cov
    return dict(descriptions=descriptions, declarations=declarations, pending=pending, coverage=coverage)


# =============================================================================================
# Verify: matchday_v21's verifier (private copy B) with Layer 2 and the painted pages
# =============================================================================================
class NS23(B.NextState):
    def __init__(s, banks, art=None):
        B.NextState.__init__(s, banks)
        s.art = art.pages() if art else {}
        s.l2 = bytearray(49152)
        s.p123b = 0
        s.pal9 = {}                         # (palette select bits 6-4 of NR 0x43, index) -> 9-bit colour
        s.p44 = None

    def clone(s):
        art, s.art = s.art, None
        try:
            c = B.NextState.clone(s)
        finally:
            s.art = art
        c.art = art
        return c

    def nextreg(s, reg, val):
        if reg == 0x44:
            s.events.append(('nr', reg, val))
            s.nr[reg] = val
            if s.p44 is None:
                s.p44 = val
            else:
                s.pal9[((s.nr.get(0x43, 0) >> 4) & 7, s.pal_i & 255)] = s.p44 << 1 | (val & 1)
                s.p44 = None
                if not s.nr.get(0x43, 0) & 0x80:
                    s.pal_i = (s.pal_i + 1) & 255
            return
        if reg == 0x40:
            s.p44 = None
        B.NextState.nextreg(s, reg, val)

    def out(s, port, v):
        if port == 0x123B:
            s.p123b = v
            s.events.append(('l2', v))
            return
        B.NextState.out(s, port, v)

    def page_of(s, a):
        if 0xC000 <= a < 0xE000:
            p = s.nr[0x56]
            if p in s.art:
                return s.art[p], a - 0xC000, p
        return B.NextState.page_of(s, a)


# ---- recolour: the record's recolour engine (records.own_modules, last). The published build is 2.2 (rework v21's,
# = this rework's sprites with both options off); matchday_v21's recolour (in B) recolours it from the old sheet's map.
# The painted look's own colours are rebuilt from the paintings instead (CLI `build`). Dean's 1.0 build has its own
# engine's hooks, so the record's base build is not this engine's (outputs ()); the guard runs on rework v23's sprites.
RECOLOUR = dict(B.RECOLOUR, outputs=(), rework='v23', rework_outputs=['sprites'])


def recolour(nex, cmap):
    """2.2's build (rework v21 = this rework with both options off) + a colour map -> (bytes, info): matchday_v21's."""
    return B.recolour(nex, cmap)


def default_map_for_nex(nex):
    """The map 2.2 was built with: docs/profiles/match_day_colours.json, absent = the role defaults ({})."""
    from .recolour import colours_path, load_map
    p = colours_path(B)
    return load_map(p, B) if os.path.exists(p) else {}


_BasePv = B._Pv


class _Pv23(_BasePv):
    def __setitem__(s, a, v):
        if a < 0x4000 and s.ns.p123b & 1:
            third = (s.ns.p123b >> 6) & 3
            if third > 2:
                s.romw += 1
                return
            s.ns.l2[third * 16384 + a] = v
            return
        _BasePv.__setitem__(s, a, v)


_BaseVerifier = B.Verifier


PACK_READ = [True]          # the verifier's model of the start-up read: True = s_setup read the painting (PS_OK 1);
                            # False = no pack, or a refused one (PS_OK 0): Layer 2 must stay off, as with the option off


class Verifier23(_BaseVerifier):
    def __init__(s, patch, bits=None):
        _BaseVerifier.__init__(s, patch, bits)
        art = getattr(patch, 'art', None)
        s.read = bool(art) and PACK_READ[0]
        s.ns = NS23(patch.extra_banks, art if s.read else None)
        s.art = art if s.read else None
        s.missing = bool(art) and not s.read
        if art:
            s.ns.pages[B.STATE_PG][PS_OK_OFF] = int(s.read)     # what s_setup leaves at start-up
        s.y0 = 0 if getattr(patch, 'crowd', CROWD) == 'still' else 24
        s.ok_pages = (0, B.STATE_PG, B.TAB_PG) + tuple(range(B.NIB_PG, B.NIB_PG + 4)) + tuple(s.ns.art)

    def off_check(s):
        """No painting this session (PS_OK 0): after every match-loop pass Layer 2 was never turned on, never written
        and never scrolled; the build plays as with the option off."""
        s.note('layer: passes checked with no painting')
        ns = s.ns
        if ns.p123b & 3 or ns.nr.get(0x16) is not None or any(ns.l2):
            s.fail('layer: Layer 2 on, scrolled or written with no painting', (ns.p123b, ns.nr.get(0x16)))

    def _safety(s, R0):
        each0 = _BaseVerifier._safety(s, R0)
        ns = s.ns

        def each(R):
            p = ns.nr[0x56]
            if p in ns.art:                 # a painted page at slot 6 (read only, never the IM 2 handler's slot)
                ns.nr[0x56] = B.STATE_PG
                try:
                    each0(R)
                finally:
                    ns.nr[0x56] = p
            else:
                each0(R)
        return each

    def layer_check(s, get, o):
        """After a match-loop pass (e_frame .. e_frpost .. s_frame): Layer 2 on, its window closed, the X scroll the
        camera, every shown row the painting at the camera, the crowd rows the painted tiles where the copier put
        the game's (and the game's own tiles at those places on the ULA, when the copier ran)."""
        ns, art = s.ns, s.art
        cam = o[0xE60B] | o[0xE60C] << 8
        s.note('layer: passes checked')
        if ns.p123b & 0x3F != 2:
            s.fail('layer: Layer 2 not on with its write window closed', (ns.p123b,))
            return
        sc = ns.nr.get(0x16)
        if sc != cam & 255:
            s.fail('layer: X scroll is not the camera', (sc, cam))
            return
        if not 0 <= cam <= 768:
            s.fail('layer: camera outside 0-768', (cam,))
            return
        bad = 0
        for row in range(s.y0, 184):
            line = ns.l2[row * 256:row * 256 + 256]
            if bytes(line[sc:] + line[:sc]) != art.rows[row][cam:cam + 256]:
                bad += 1
        if bad:
            s.fail('layer: rows not the painting at the camera', (bad, cam))
        if s.y0:
            e0 = ((-cam) & 0x18) >> 3
            src = [((o[a] | o[a + 1] << 8) - 96) for a in OPS]
            ts = [(v - TILE0) // 96 if (v - TILE0) % 96 == 0 and 0 <= (v - TILE0) // 96 < 12 else None for v in src]
            if None in ts:
                s.fail('layer: a copier operand is not a crowd tile', ([hex(v) for v in src],))
                return
            copied = get(0x9898) != 0xC9
            rbad = ubad = 0
            for r in range(24):
                line = ns.l2[r * 256:r * 256 + 256]
                shown = bytes(line[sc:] + line[:sc])[:224]
                want = bytearray()
                for c in range(28):
                    p, i = divmod((c - e0) % 28, 4)
                    want += art.tiles[ts[p]][r][8 * i:8 * i + 8]
                    if copied:
                        a = 0x4000 | ((r & 7) << 8) | ((r >> 3) << 5) | c
                        if o[a] != get(src[p] + 4 * r + i):
                            ubad += 1
                if shown != bytes(want):
                    rbad += 1
            if rbad:
                s.fail('layer: crowd rows not the painted tiles at the copier\'s places', (rbad, cam, ts))
            if ubad:
                s.fail('layer: the copier did not put the game\'s tiles where the model says', (ubad, cam))
            elif copied:
                s.note('layer: copier placement checked against the ULA')

    def palette_check(s):
        """Enhanced colours: every allocated bank's 16 entries are the kit table's (PE_KIT) and the painted ones
        (PE_FIX), as the patch was made from them (KIT and the painting, or a recipe's import), never as the page
        holds them."""
        kt, fx = s.patch.kit_bytes, s.patch.fix_bytes
        nine2 = lambda t, i: t[2 * i] << 1 | (t[2 * i + 1] & 1)
        stp = s.ns.pages[B.STATE_PG]
        for combo in range(64):
            b1 = stp[0x680 + combo]
            if not b1:
                continue
            bank = b1 - 1
            strip, socks = combo >> 3, combo & 7
            kit = lambda c, sh: nine2(kt, c + 8 * sh)
            want = [kit(strip, 0), kit(socks, 0), kit(strip, 1), kit(socks, 1)] + [nine2(fx, i) for i in range(11)]
            got = [s.ns.pal9.get((2, 16 * bank + i)) for i in range(1, 1 + len(want))]
            s.note('palette: banks checked')
            if got != want:
                s.fail('palette: a bank is not its kit and the painted colours', (bank, strip, socks))


B._Pv = _Pv23
B.Verifier = Verifier23
B.ALLOWED_NR = set(B.ALLOWED_NR) | {0x16, 0x44}
_run_event = B.run_event


def run_event(v, kind, get, R):
    res = _run_event(v, kind, get, R)
    if res is not None and kind == 'frame':
        if v.art is not None:
            v.layer_check(get, res[0])
        elif getattr(v, 'missing', False):
            v.off_check()
        if getattr(v.patch, 'enhanced', None):
            v.palette_check()
    return res


B.run_event = run_event


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    return B.verify(patch, rzx_path, stop, collect, progress)


def unit_tests(patch, states, neg=None, negsafe=None, negstack=None):
    return B.unit_tests(patch, states, neg, negsafe, negstack)


# =============================================================================================
# The start-up read (s_setup, the reader, nxb_job) on a simulated card: cases and negative controls
# =============================================================================================
TEST_PATH = 'c:/nxc/games/Match Day/Match Day (1984)(Ocean).nxb'
STUB_PAGES = (20, 21)                   # the stub bank (10) at slots 6 and 7 when the setup runs
CARD_MS_PER_KB = 66.0 / 40              # Jon's Next (2026-12-15 card test): a 40 KB room read in about 66 ms
CARD_OPEN_MS = 9 + 2                    # and the header (9 ms) and the table (2 ms)


class SetupMachine(object):
    """s_setup on SkoolKit's Simulator as the stub runs it: slots 4 to 7 paged (8K pages), NextReg, RST 8 with the
    DivMMC automap on as NextZXOS's esxDOS API on a card (nexclash/nxbreader.py's model). -> what it leaves."""

    SLOTS = {0x54: 0x8000, 0x55: 0xA000, 0x56: 0xC000, 0x57: 0xE000}

    def __init__(self, patch, card, path):
        from skoolkit.simulator import Simulator
        from . import z80n, nxbreader
        self.pages = {}
        for bank, data in patch.extra_banks.items():
            self.pages[2 * bank], self.pages[2 * bank + 1] = bytes(data[:8192]), bytes(data[8192:])
        stub = bytearray(8192)
        stub[0x1000:0x1000 + len(patch.stub_extra)] = patch.stub_extra
        self.pages[STUB_PAGES[0]], self.pages[STUB_PAGES[1]] = bytes(stub), bytes(8192)
        if path and not patch.pack_path:           # the loader writes the path, as INF1 nxb says
            pg = bytearray(self.pages[2 * PACK_BANK])
            pg[nxb.READER_PATH:nxb.READER_PATH + len(path) + 1] = path.encode() + b'\0'
            self.pages[2 * PACK_BANK] = bytes(pg)
        self.nr = {0x07: 0, 0x0A: 0x01, 0x8C: 0x80, 0x50: 0xFF, 0x51: 0xFF, 0x54: 4, 0x55: 5,
                   0x56: STUB_PAGES[0], 0x57: STUB_PAGES[1]}
        m = [0] * 65536
        for reg, base in self.SLOTS.items():
            m[base:base + 8192] = self.pages.get(self.nr[reg], bytes(8192))
        self.sim = Simulator(m, {'SP': 0xDFF0})
        self.m, self.R = m, self.sim.registers
        self.sel, self.events, self.port123b = 0, [], []
        self.card, self.files, self.calls, self.bad = dict(card), {}, [], []
        self.esx = nxbreader.Machine.esx.__get__(self)      # the shared card model
        z80n.install(self.sim, self.nextreg)
        self.sim.set_tracer(self)

    def nextreg(self, reg, val):
        if reg in self.SLOTS:
            base, old = self.SLOTS[reg], self.nr[reg]
            self.pages[old] = bytes(self.m[base:base + 8192])
            self.m[base:base + 8192] = self.pages.get(val, bytes(8192))
        self.nr[reg] = val
        self.events.append((reg, val))

    def page(self, p):
        for reg, base in self.SLOTS.items():
            if self.nr[reg] == p:
                return bytes(self.m[base:base + 8192])
        return self.pages.get(p)

    def read_port(self, registers, port):
        return self.nr.get(self.sel, 0) if port == 0x253B else 0xFF

    def write_port(self, registers, port, value, *x):
        if port == 0x243B:
            self.sel = value
        elif port == 0x253B:
            self.nextreg(self.sel, value)
        elif port == 0x123B:
            self.port123b.append(value)

    def run(self, limit=200000000):
        """s_setup from its first byte to its RET. -> T-states."""
        R, m = self.R, self.m
        sp = 0xDFF0
        m[sp], m[sp + 1] = 0xF0, 0xFF
        R[12], R[24], R[26] = sp, _syms()['s_setup'], 0
        t0, n, ops = R[25], 0, self.sim.opcodes
        while R[24] != 0xFFF0:
            if R[24] == 0x0008 and self.nr[0x0A] & 0x10:
                self.esx()
                continue
            ops[m[R[24]]]()
            n += 1
            if n > limit:
                raise RuntimeError('s_setup: no return (PC %04X)' % R[24])
        if R[12] != sp + 2:
            self.bad.append('s_setup did not give back its stack')
        return R[25] - t0

    def palette(self, which):
        """{index: 9-bit} written to palette which (NR 0x43's value) by NEXTREG 0x44 pairs."""
        out, sel, at, first = {}, None, 0, None
        for reg, val in self.events:
            if reg == 0x43:
                sel = val
            elif reg == 0x40:
                at, first = val, None
            elif reg == 0x44 and sel == which:
                if first is None:
                    first = val
                else:
                    out[at] = first << 1 | (val & 1)
                    at, first = (at + 1) & 255, None
        return out


def setup_cases(patch, enhanced_patch=None):
    """-> Counter: the start-up read of the build with Painted scenery (patch) on every path the pack can take, each
    case's name ending ' ok' or '!' (a failure); 'T read' and 'card bytes read' for the case with the pack."""
    sy = _syms()
    art = patch.art
    good = patch.pack
    path = patch.pack_path or TEST_PATH
    c = collections.Counter()

    def check(ok, name):
        c[name + (' ok' if ok else '!')] += 1

    entry = nxb.entry(good, nxb.key(nxb.KIND_PLACE, PACK_KEY))
    other = lambda gid=PACK_GAME_ID, fits=PACK_FITS, codec=PACK_CODEC, e=entry: nxb.write(
        None, PACK_SYSTEM, gid, fits, codec, {nxb.key(nxb.KIND_PLACE, PACK_KEY): e})

    def run(card, name, want_read, pt=path, p=patch):
        mc = SetupMachine(p, card, pt)
        t = mc.run()
        ok_flag = mc.page(B.STATE_PG)[PS_OK_OFF]
        pages = {q: mc.page(q) for q in range(PITCH_PG, PITCH_PG + STREAMS)}
        l2pal = mc.palette(0x10)
        fill = mc.palette(0x20)
        back = all(mc.nr[r] == v for r, v in ((0x54, 4), (0x55, 5), (0x56, STUB_PAGES[0]), (0x57, STUB_PAGES[1]),
                                               (0x07, 0), (0x0A, 0x01), (0x8C, 0x80), (0x50, 0xFF), (0x51, 0xFF)))
        check(back and not mc.bad, '%s: slots 4 to 7, the speed, the automap and the ROMs given back; every card call '
                                   'as the card test made it' % name)
        if want_read:
            check(ok_flag == 1, '%s: PS_OK 1' % name)
            check(all(pages[q] == art.pages()[q] for q in pages), '%s: pages 40-73 hold the painting' % name)
            check(l2pal == {i: b1 << 1 | (b2 & 1) for i, (b1, b2) in enumerate(art.pal)},
                  '%s: Layer 2\'s palette is the entry\'s colours' % name)
            check(mc.nr.get(0x12) == L2BANK and mc.nr.get(0x70) == 0 and mc.nr.get(0x62) == 0xC0
                  and mc.port123b[-1:] == [0], '%s: Layer 2 set up and off, the copper list running' % name)
            fs = sy['FILLSTOP'] - 0xD000
            want_fill = {} if p.enhanced else {13 + 16 * k: p.stub_extra[fs] << 1 | (p.stub_extra[fs + 1] & 1)
                                                for k in range(16)}
            check(fill == want_fill, '%s: the figures\' fill %s' % (name, 'left alone (Enhanced colours)'
                                                                      if p.enhanced else 'in the mown green'))
        else:
            check(ok_flag == 0, '%s: PS_OK 0' % name)
            check(not any(pg and any(pg) for pg in pages.values()) and not l2pal and not fill and
                  not any(r in (0x12, 0x70, 0x62, 0x16) for r, _ in mc.events) and not mc.port123b,
                  '%s: nothing painted, Layer 2 untouched, the figures\' fill as with the option off' % name)
        return mc, t

    mc, t = run({path: good}, 'pack beside the patch', True)
    c['T read'] = t
    c['card bytes read'] = len(entry) + 512 + 16          # the header, the one-entry table, the entry
    if enhanced_patch is not None:
        run({path: enhanced_patch.pack}, 'pack, with Enhanced colours', True, p=enhanced_patch)
    mc, _ = run({path: good}, 'no path (an older loader, or the option off)', False, pt=None) \
        if not patch.pack_path else (None, None)
    if mc is not None:
        check(mc.calls == [], 'no path: no card call')
    mc, _ = run({}, 'no pack on the card', False)
    check(mc.calls == [0x9A], 'no pack: one F_OPEN, nothing more')
    off, length, _ = nxb.find(good, nxb.key(nxb.KIND_PLACE, PACK_KEY))
    hurt = bytearray(good)
    hurt[off + length // 2] ^= 0x01
    mc, _ = run({path: bytes(hurt)}, 'the entry damaged (one bit)', False)
    check(mc.page(2 * PACK_BANK)[sy['nxb_bad'] - 0xE000] & 1, 'the entry damaged: marked failed')
    hurt = bytearray(good)
    hurt[100] ^= 0x01
    run({path: bytes(hurt)}, 'the header damaged', False)
    run({path: other(gid='another-game-1986')}, 'another game\'s pack', False)
    run({path: other(fits='match-day.pitch.2')}, 'pictures made for another build (fits)', False)
    run({path: other(codec='nxc.layer2-320x256-zx0@1')}, 'another codec', False)
    bad = bytearray(entry)
    bad[1 + 2 * entry[0]] ^= 1                    # stream 0's length one off: the lengths do not add up
    mc, _ = run({path: other(e=bytes(bad))}, 'an entry that breaks the codec (its CRC right)', False)
    check(mc.page(2 * PACK_BANK)[sy['nxb_bad'] - 0xE000] & 1, 'an entry that breaks the codec: marked failed')
    bad = bytearray(entry)
    bad[0] = 0                                    # no colours
    run({path: other(e=bytes(bad))}, 'an entry with no colours', False)
    return c


SETUP_NEGATIVES = {
    'the codec\'s layout never checked (pk_check: OR A / RET)': ('pk_check', 0, b'\xB7\xC9'),
    'the CRC-32 never compared (nxb_crc_cmp: OR A / RET)': ('nxb_crc_cmp', 0, b'\xB7\xC9'),
    'another game\'s pack accepted (nxb_idcmp: XOR A / RET)': ('nxb_idcmp', 0, b'\xAF\xC9'),
    'each stream unpacked a page on (pk_show: LD A,PITCH_PG+1)': ('pk_show', None, None),
    'no colours given to Layer 2 (pk_show: the palette loop skipped)': ('pk_show', 'pal', None),
    'PS_OK set without the painting (s_setup: RET Z -> NOP)': ('s_setup', 'retz', None),
}


def setup_negative(patch, label):
    """A copy of patch with one fault (SETUP_NEGATIVES[label]) in the reader's page or s_setup."""
    import copy
    sym, off, new = SETUP_NEGATIVES[label]
    q = copy.copy(patch)
    q.extra_banks = dict(patch.extra_banks)
    sy = _syms()
    if sym == 's_setup':
        stub = bytearray(q.stub_extra)
        at = stub.index(b'\xC8', sy['s_setup'] - 0xD000)      # RET Z after the reader's result
        stub[at] = 0
        q.stub_extra = bytes(stub)
        return q
    pg = bytearray(q.extra_banks[PACK_BANK])
    at = sy[sym] - 0xE000
    if off == 'pal':
        k = pg.index(b'\xED\x91\x43\x10', at)              # NEXTREG 0x43,0x10 ... the palette loop: jump past it
        end = pg.index(b'\xDD\x21', k)                        # LD IX,pk_lens
        pg[k:k + 3] = b'\xC3' + (0xE000 + end).to_bytes(2, 'little')
    elif off is None:
        k = pg.index(bytes((0x3E, PITCH_PG)), at)               # LD A,PITCH_PG
        pg[k + 1] = PITCH_PG + 1
    else:
        pg[at + off:at + off + len(new)] = new
    q.extra_banks[PACK_BANK] = bytes(pg)
    return q


def setup_tests(patch, enhanced_patch=None):
    """-> (cases Counter, {negative label: caught}). Each negative control must make a case fail."""
    c = setup_cases(patch, enhanced_patch)
    negs = {}
    for label in SETUP_NEGATIVES:
        try:
            nc = setup_cases(setup_negative(patch, label))
            negs[label] = any(k.endswith('!') for k in nc)
        except RuntimeError:
            negs[label] = True
    return c, negs


def read_time(c, entry_len):
    """-> (ms, frames at 50 Hz): the start-up read, CPU (28 MHz) plus the card at the speed measured on Jon's Next."""
    ms = c['T read'] / 28000.0 + CARD_OPEN_MS + CARD_MS_PER_KB * entry_len / 1024.0
    return ms, ms / 20.0


# =============================================================================================
# auto: the builds, every look verified on every recording (in parallel), the layer negatives
# =============================================================================================
def _verify_job(args):
    look, z80, rzx, stop, crowd, read = args
    PACK_READ[0] = read
    patch = _applied(z80, look_patch(z80, look, crowd))
    c, ex, st = verify(patch, rzx, stop=stop, collect=40 if look == 'enhanced_scenery' and read else 0)
    u = None
    if st:
        neg, negsafe = B.negative_patches(patch)
        u = dict(unit_tests(patch, st, neg, negsafe, B.negative_stack(patch)))
    return look + ('' if read or not patch.art else ' (no pack)'), os.path.basename(rzx), dict(c), \
        {k: [str(x)[:200] for x in e] for k, e in ex.items()}, u


def _setup_job(args):
    """The start-up read on a simulated card (setup_tests), Painted scenery alone and with Enhanced colours."""
    z80, pack_path = args
    src = sources(z80)
    sc = _applied(z80, look_patch(z80, 'sprites_scenery', CROWD, pack_path, src))
    en = _applied(z80, look_patch(z80, 'enhanced_scenery', CROWD, pack_path, src))
    c, negs = setup_tests(sc, en)
    entry = nxb.entry(sc.pack, nxb.key(nxb.KIND_PLACE, PACK_KEY))
    return dict(c), negs, read_time(c, len(entry))


def _applied(z80, patch):
    """The patch applied as convert applies it (its banks made), the .nex itself thrown away."""
    import tempfile
    from . import z80tonex as zt
    with tempfile.TemporaryDirectory() as d:
        zt.convert(z80, os.path.join(d, 'x.nex'), None, True, quiet=True, patch=patch)
    return patch


def _negative_job(args):
    """The options' negatives on the first frames of the short recording, each must fail its check: 'scroll' (the X
    scroll from the camera's high byte) and 'crowd' (s_frame's crowd call NOPed) the layer check; 'kit' (the kit
    colours replaced by their shadows in PE_KIT) the palette check; 'guard' (s_frame's PS_OK test NOPed, no pack read)
    the no-painting check."""
    which, z80, rzx, stop = args
    sy = _syms()
    PACK_READ[0] = which != 'guard'
    patch = _applied(z80, look_patch(z80, 'enhanced' if which == 'kit' else 'sprites_scenery'))
    page = bytearray(patch.page)
    if which == 'scroll':                       # LD A,(CAMERA) / NEXTREG 0x16,A reads the camera's high byte
        q = page.find(bytes.fromhex('3a0be6ed9216'), sy['s_frame'] - 0x2000)
        page[q + 1] = 0x0C
    elif which == 'crowd':                      # the crowd mirror skipped
        at = sy['s_frame.crowd'] - 0x2000
        page[at:at + 4] = bytes(4)
    elif which == 'guard':                      # LD A,(PS_OK) / OR A / JP Z,w_close: drawn whatever s_setup read
        at = sy['s_frame'] - 0x2000
        if page[at:at + 5] != b'\x3a' + sy['PS_OK'].to_bytes(2, 'little') + b'\xb7\xca':
            raise ValueError('s_frame does not start with its PS_OK test')
        page[at:at + 7] = bytes(7)
    else:                                       # kit entries 1-2 get the shadow colours
        k = sy['PE_KIT'] - 0x2000
        page[k:k + 16] = page[k + 16:k + 32]
    patch.page = bytes(page)
    c, ex, _ = verify(patch, rzx, stop=stop)
    hits = sum(n for k, n in c.items() if k.startswith(('layer:', 'palette:')) and k.endswith('!'))
    return which, hits, dict(c)


def verify_units_and_negatives(jobs, negs, setup=None):
    """Every look on every recording (with the unit tests and their negative controls on the both-on look), Painted
    scenery's looks again with no pack read, the options' negatives and the start-up read's tests, all in parallel.
    -> (verify results, negative results, setup results)"""
    import multiprocessing
    with multiprocessing.get_context('fork' if 'fork' in multiprocessing.get_all_start_methods() else 'spawn').Pool(len(jobs) + len(negs) + 1) as pool:
        nres = pool.map_async(_negative_job, negs)
        sres = pool.apply_async(_setup_job, (setup,)) if setup else None
        vres = pool.map(_verify_job, jobs)
        return vres, nres.get(), sres.get() if sres else None


def auto(a, z80, name, out, say):
    from . import z80tonex as zt, nextboot
    say('Game      : %s' % name)
    say('Engine    : matchday_v23 (2.4: the painted look as two options over matchday_v21\'s 2.2 build, the painting '
        'in the picture pack beside the patch; both off = that build with bank 11 listed, all zeros)')
    if zt.ALTROM_FILL != 'whole':
        raise ValueError('matchday_v23 builds on the whole alt ROM image: --altrom-fill whole')
    if not nextboot.next_rom():
        nextboot.NEXT_ROM = nextboot.next_rom(required=True, beside=z80)
    say('ROM model : %s' % nextboot.rom_model())
    _REF_DIR[0] = os.path.dirname(os.path.abspath(z80))
    given = os.environ.get('NEXCLASH_ASSETS_FROM')
    if given:
        say('Assets    : %d read back from the recipe\'s export in %s: every build and the pack made from them' % (
            import_recipe(given), given))
    # A test build for a loader that does not write the pack's path yet: the path written into every scenery build.
    pack_path = getattr(a, 'pack_path', None) or os.environ.get('NEXCLASH_PACK_PATH') or None
    a.pack_path = pack_path
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    conv = zt.convert(z80, plain, TAIL_ADDR, True, quiet=True, keep_printer_buffer=True)
    bad = nextboot.check(plain, z80, None, (conv[1], conv[1] + len(conv[2])), nexload=True)
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH'))
    res, ok, art, (pack, made) = build_all(z80, out, name, say, pack_path=pack_path)
    ok = ok and not bad
    ld = lambda look: (name + '_%s_loading.nex' % look) if os.path.exists(os.path.join(out, name + '_%s_loading.nex' % look)) else None
    decl = {'default': name + '_sprites.nex', 'loading': ld('sprites'), 'plain': name + '.nex',
            'colours': {'Enhanced': {'default': name + '_enhanced.nex', 'loading': ld('enhanced')}},
            'toggles': {PACK_TOGGLE: {'logic': False, 'what': 'the owner\'s painted pitch and crowd on Layer 2, read '
                                                              'from the .nxb beside the patch',
                                      'default': name + '_sprites_scenery.nex', 'loading': ld('sprites_scenery'),
                                      'colours': {'Enhanced': {'default': name + '_enhanced_scenery.nex',
                                                               'loading': ld('enhanced_scenery')}}}},
            'other': [name + '.nxb', name + '_nxb.json']}
    json.dump(decl, open(os.path.join(out, name + '_outputs.json'), 'w'), indent=1)
    a.nxc_pack = nxb.declare(pack, made, PACK_TOGGLE, PACK_BANK, path=pack_path,
                             rebuild='NEXCLASH_REWORK=matchday_v23 python nexclash.py auto <game>.z80 --altrom-fill whole '
                                     'writes <game>.nxb beside the builds (docs/records/match_day.json; the paintings '
                                     'beside the snapshot, or NEXCLASH_ASSETS_FROM=<a recipe\'s export>)')
    if getattr(a, 'decisions', None):
        say('Result    : %s (rebuild, no verification)' % ('PASSED' if ok else 'FAILED'))
        return ok
    rzxs = []
    for r in list(a.rzx or []):
        from skoolkit.rzxplay import parse_rzx
        from skoolkit.snapshot import Snapshot as SS
        from . import rzx as RZ
        if sum(1 for b in parse_rzx(r) if isinstance(b.obj, SS)) > 1:
            s2 = os.path.join(out, os.path.splitext(os.path.basename(r))[0] + '_stripped.rzx')
            RZ.strip(r, s2)
            r = s2
        rzxs.append(r)
    stop = getattr(a, 'quick', None)
    # every look on every recording; Painted scenery's two looks again as a session with no pack (or a refused one)
    jobs = [(look, z80, r, stop, CROWD, True) for look, _, _ in LOOKS for r in rzxs] + \
        [(look, z80, r, stop, CROWD, False) for look, _, sc in LOOKS if sc for r in rzxs]
    short = min(rzxs, key=os.path.getsize) if rzxs else None
    negs = [(w, z80, short, min(stop or 4000, 4000)) for w in ('scroll', 'crowd', 'kit', 'guard')] if short else []
    vres, nres, sres = verify_units_and_negatives(jobs, negs, (z80, pack_path))
    for look, rz, c, ex, u in vres:
        fails = {k: n for k, n in c.items() if k.endswith('!')}
        ok = ok and not fails
        say('Verify    : %-28s %s  %d frames, objects %d, builds %d, ball %d, passes %d (layer %d, no painting %d, '
            'palette %d), clears %d, exits %d, %d sprite pixels -> %s' % (
                look, rz, c.get('frames', 0), c.get('obj', 0), c.get('bd', 0), c.get('ball', 0), c.get('frame', 0),
                c.get('layer: passes checked', 0), c.get('layer: passes checked with no painting', 0),
                c.get('palette: banks checked', 0), c.get('cls', 0), c.get('exit', 0),
                c.get('obj: sprite pixels compared', 0) + c.get('ball: sprite pixels compared', 0),
                'IDENTICAL' if not fails else 'FAILED %s' % fails))
        if c.get('frames'):
            real = sum(c.get('T %s patched at 3.5 MHz' % k, 0) + c.get('T %s patched at 28 MHz' % k, 0) // 6 -
                       c.get('T %s original' % k, 0) for k in B.EV_SITES.values())
            say('Speed     : %-28s %s  patched vs original, real time (28 MHz T / 6, as 2.1): %+d T per game frame '
                '(%+.2f %% of 69,888 T)' % (look, rz, real // c['frames'], 100.0 * real / c['frames'] / 69888))
        for k, n in sorted(c.items()):
            if k.startswith(('layer', 'palette', 'IM 1')) or k.endswith('!'):
                say('            %s: %d' % (k, n))
        for k, e in ex.items():
            say('            %s: %s' % (k, str(e)[:240]))
        if u:
            uf = {k: n for k, n in u.items() if k.endswith('!')}
            ok = ok and not uf
            say('Unit      : %s, %d cases -> %s' % (look, sum(n for k, n in u.items() if k.endswith(' ok')),
                                                    'PASS' if not uf else 'FAIL %s' % uf))
    for which, hits, c in nres:
        ok = ok and hits > 0
        say('Negative  : %s: %s' % ({'scroll': 'Painted scenery, X scroll from the wrong byte of the camera',
                                     'crowd': 'Painted scenery, crowd tiles not drawn',
                                     'kit': 'Enhanced colours, kit colours replaced by their shadows',
                                     'guard': 'Painted scenery with no pack read, Layer 2 drawn anyway'}[which],
                                    'detected (%d failures)' % hits if hits else 'NOT DETECTED!'))
    sc, negs, (ms, frames) = sres
    sf = {k: n for k, n in sc.items() if k.endswith('!')}
    ok = ok and not sf and all(negs.values())
    say('Pack read : start-up read on a simulated card, %d cases -> %s' % (
        sum(n for k, n in sc.items() if k.endswith(' ok')), 'PASS' if not sf else 'FAIL %s' % sorted(sf)))
    for label, caught in negs.items():
        say('Negative  : start-up read, %s: %s' % (label, 'detected' if caught else 'NOT DETECTED!'))
    say('Pack time : once, at start-up, before the game\'s first frame: %d T at 28 MHz + %d bytes from the card = '
        'about %.0f ms (%.1f frames); never during play' % (sc['T read'], sc['card bytes read'], ms, frames))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok


def _main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(prog='python -m nexclash.matchday_v23', description=__doc__.split('\n\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    b = sub.add_parser('build', help='the four looks from the paintings beside GAME.z80')
    b.add_argument('z80')
    b.add_argument('-o', '--out', default='.')
    b.add_argument('--crowd', choices=('tiles', 'still'), default=CROWD, help='the default look\'s crowd')
    b.add_argument('--pitch', help='the painted pitch (default: %s beside GAME.z80)' % PITCH_PNG)
    b.add_argument('--crowd-tiles', help='the painted crowd tiles (default: %s)' % CROWD_PNG)
    b.add_argument('--sheet', help='the painted figure sheet (default: %s; its layout beside it)' % SHEET_PNG)
    a = ap.parse_args(argv)
    if a.pitch:
        OVERRIDE[PITCH_PNG] = a.pitch
    if a.crowd_tiles:
        OVERRIDE[CROWD_PNG] = a.crowd_tiles
    if a.sheet:
        OVERRIDE[SHEET_PNG] = a.sheet
        lay = os.path.join(os.path.dirname(os.path.abspath(a.sheet)), SHEET_LAYOUT)
        if os.path.exists(lay):
            OVERRIDE[SHEET_LAYOUT] = lay
    from . import z80tonex as zt
    zt.ALTROM_FILL = 'whole'
    os.makedirs(a.out, exist_ok=True)
    name = os.path.splitext(os.path.basename(a.z80))[0]
    res, ok, _, _ = build_all(a.z80, a.out, name, crowd=a.crowd)
    for look, (p, _) in res.items():
        for f in (p, p[:-4] + '_loading.nex'):
            if os.path.exists(f):
                d = zt.automap_off(open(f, 'rb').read())
                open(f, 'wb').write(d)
                print('%-50s %s' % (os.path.basename(f), hashlib.md5(d).hexdigest()))
    print('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(_main())
