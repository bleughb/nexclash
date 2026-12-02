"""Match Day (Ocean, 1984) 2.3 - engine 'matchday_v23': the owner's painted look as two menu options over the
published 2.2 build (NEXCLASH_REWORK=matchday_v23 with --altrom-fill whole; games/match_day.md "2.3").

2.2 is matchday_v21's build, unchanged: with both options off this engine's sprite build is that build byte for byte.
The options are byte changes in banks 2.2 already has (an .nxc toggle cannot add banks), made from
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
    score line on the ULA. The painting is ZX0-packed into free bytes of the stub bank and pages 25, 27 and 31 and
    unpacked at start-up into pages 40-73 (not in the .nex; a 1MB Next has them).

The verifier is matchday_v21's, loaded as a private copy (B) with: the Layer 2 write window and X scroll modelled,
the painted pages allowed at slot 6, NEXTREG 0x16 / 0x44 allowed, and after every match-loop pass a layer check:
the shown Layer 2 equals the painting at the camera, row for row, and the crowd rows equal the painted tiles where
the copier put the game's (the copier's own placement checked against the ULA in the same pass). matchday_v21.py
itself is not touched.

CLI (the owner's one command after editing a painting; the inputs are read beside the snapshot):
    python -m nexclash.matchday_v23 build GAME.z80 [-o DIR] [--crowd tiles|still]
"""
import collections
import hashlib
import importlib.util
import json
import os

_HERE = os.path.dirname(os.path.abspath(__file__))
REWORK = 'matchday_v23'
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
OPS = (0x9939, 0x9947, 0x9955, 0x9963, 0x9971, 0x997F, 0x998D)   # the crowd copier's 7 source operands
TILE0 = 0xE048                          # the game's crowd tiles: shift s, block j at TILE0 + 0x120 s + 0x60 j


def _profile_path():
    return os.path.join(_HERE, '..', 'docs', 'profiles', 'match_day_v23.json')


def load_profile():
    return json.load(open(_profile_path()))


def is_matchday_v23(snap):
    """Match Day and the opt-in asked for: NEXCLASH_REWORK=matchday_v23."""
    return os.environ.get('NEXCLASH_REWORK') == REWORK and B.is_matchday(snap)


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

    def pages(s):
        """{Next page: bytes} at run time."""
        d = {PITCH_PG + j: p for j, p in enumerate(s.pitch_pages)}
        d.update({CROWD_PG + j: p for j, p in enumerate(s.crowd_pages)})
        return d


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


# where packed streams may lie: (name, address at start-up, page mapped at slot 5 for it or 0, size)
REGIONS = (('stub', 0xD400, 0, 0xDE00 - 0xD400), ('hook', 0xE000, 0, 0x2000), ('p25', 0xA000, 25, 0x2000),
           ('p27', 0xB010, 27, 0x2000 - 0x1010), ('p31', 0xAFC0, 31, 0x2000 - 0x0FC0))


# =============================================================================================
# The build: matchday_v21's patch with an option's bytes
# =============================================================================================
class PaintPatch(B.MatchDayPatch):
    """matchday_v21's sprite build; enhanced = (colour map, eleven colours) or None, art = Art or None (Painted
    scenery), crowd = 'tiles' or 'still'. Neither: matchday_v21's build exactly."""

    def __init__(self, enhanced=None, art=None, crowd=CROWD):
        B.MatchDayPatch.__init__(self, colours=enhanced[0] if enhanced else {})
        self.enhanced, self.art, self.crowd = enhanced, art, crowd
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
            put(sy['PE_KIT'], kit)
            put(sy['PE_FIX'], fix)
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
            stub += bytes(max(0, 0xDE00 - 0xD000 - len(stub)))
            put_s = lambda addr, data: stub.__setitem__(slice(addr - 0xD000, addr - 0xD000 + len(data)), data)
            put_s(sy['s_setup'], bytes.fromhex(pr['setup']))
            put_s(sy['PS_PAL'], bytes((len(art.pal),)) + b''.join(bytes(p) for p in art.pal))
            cop = copper_list()
            put_s(sy['PS_COP'], bytes((len(cop),)) + cop)
            put_s(sy['FILLSTOP'], bytes(nine(FILL_STOPGAP)) + b'\x01')   # s_setup skips it with Enhanced on
            self.layout = self._place(art, put_s, sy)
            self.stub_tail = stub
        self.page = bytes(page)
        self.stub_extra = bytes(stub[:max(n0, _last_nonzero(stub))])

    def _place(self, art, put_s, sy):
        """Pack each page, place the streams first-fit (largest first) in REGIONS, write the table. -> placement."""
        pages = art.pages()
        packed = {p: zx0(d) for p, d in pages.items()}
        free = {r[0]: [r[1], r[3]] for r in REGIONS}
        self.region_data = {r[0]: bytearray(r[3]) for r in REGIONS}
        place = {}
        for p in sorted(packed, key=lambda q: -len(packed[q])):
            n = len(packed[p])
            for name, addr, pg, size in REGIONS:
                if free[name][1] >= n:
                    at = free[name][0]
                    o = at - addr
                    self.region_data[name][o:o + n] = packed[p]
                    free[name][0] += n
                    free[name][1] -= n
                    place[p] = (name, at, pg, n)
                    break
            else:
                raise ValueError('the painting does not fit: page %d (%d bytes packed) has no room left' % (p, n))
        tab = bytes((len(place),)) + b''.join(bytes((p, place[p][2])) + bytes((place[p][1] & 255, place[p][1] >> 8))
                                              for p in sorted(place))
        if sy['PS_TAB'] + len(tab) > 0xD400:
            raise ValueError('stream table too long')
        put_s(sy['PS_TAB'], tab)
        put_s(0xD400, bytes(self.region_data['stub']))
        self.hook_page_data = bytes(self.region_data['hook'][:_last_nonzero(self.region_data['hook'])])
        return place

    def apply(self, snap):
        B.MatchDayPatch.apply(self, snap)
        if self.art:
            b12 = bytearray(self.extra_banks[12])
            b12[8192:16384] = self.region_data['p25']
            self.extra_banks[12] = bytes(b12)
            for name, bank, off in (('p27', 13, 0x3010), ('p31', 15, 0x2FC0)):
                b = bytearray(self.extra_banks[bank])
                d = self.region_data[name]
                if any(b[off:off + len(d)]):
                    raise ValueError('bank %d is not free at 0x%04X' % (bank, off))
                b[off:off + len(d)] = d
                self.extra_banks[bank] = bytes(b)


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


def build_all(z80, out, name, say=print, crowd=CROWD):
    """Plain + the four looks (+ the other crowd setting's two scenery looks as extra builds). -> {look: (path,
    patch)}, ok."""
    from . import z80tonex as zt
    from .nextboot import check
    pitch, crowd_png, sheet, layout = inputs(z80)
    cmap, fixed, rep = read_figures(sheet, layout)
    say('Figures   : %s: %d graphics bytes, 11 colours %s; %s' % (os.path.basename(sheet), len(cmap),
                                                                  ' '.join('%02X%02X%02X' % c for c in fixed),
                                                                  ', '.join('%s %d' % kv for kv in sorted(rep.items()))))
    art = Art(pitch, crowd_png)
    say('Pitch     : %s, %d colours; crowd tiles %s' % (os.path.basename(pitch), len(art.colours), os.path.basename(crowd_png)))
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    res, ok = {}, True
    looks = list(LOOKS) + [(n + '_' + ('still' if crowd == 'tiles' else 'tiles'), e, s) for n, e, s in LOOKS if s]
    for look, en, sc in looks:
        cr = crowd if not look.endswith(('_still', '_tiles')) else look.rsplit('_', 1)[1]
        patch = PaintPatch((cmap, fixed) if en else None, art if sc else None, cr)
        path = os.path.join(out, '%s_%s.nex' % (name, look))
        conv = zt.convert(z80, path, None, True, quiet=True, patch=patch)
        bad = check(path, z80, patch, (conv[1], conv[1] + len(conv[2])), nexload=True)
        ok = ok and not bad
        extra = ''
        if sc:
            used = collections.Counter()
            for p, (rg, at, pg, n) in patch.layout.items():
                used[rg] += n
            extra = '; painting packed %d bytes (%s)' % (sum(used.values()), ', '.join('%s %d' % kv for kv in sorted(used.items())))
        say('Build     : %-28s %s  boot %s%s' % (os.path.basename(path), md5(path), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200], extra))
        res[look] = (path, patch)
        scr = os.path.join(os.path.dirname(os.path.abspath(z80)), SCREEN)
        if os.path.exists(scr):                 # the published patch shows the tape's picture while it builds
            open(path[:-4] + '_loading.nex', 'wb').write(loading_nex(open(path, 'rb').read(), open(scr, 'rb').read()))
    return res, ok, art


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


class Verifier23(_BaseVerifier):
    def __init__(s, patch, bits=None):
        _BaseVerifier.__init__(s, patch, bits)
        s.ns = NS23(patch.extra_banks, getattr(patch, 'art', None))
        s.art = getattr(patch, 'art', None)
        s.y0 = 0 if getattr(patch, 'crowd', CROWD) == 'still' else 24
        s.ok_pages = (0, B.STATE_PG, B.TAB_PG) + tuple(range(B.NIB_PG, B.NIB_PG + 4)) + tuple(s.ns.art)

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
        """Enhanced colours: every allocated bank's 16 entries are the kit table's and the painted ones."""
        pe = s.patch.enhanced
        stp = s.ns.pages[B.STATE_PG]
        for combo in range(64):
            b1 = stp[0x680 + combo]
            if not b1:
                continue
            bank = b1 - 1
            strip, socks = combo >> 3, combo & 7
            kit = lambda c, sh: (lambda t: t[0] << 1 | t[1])(nine(_hex(KIT[c][sh])))
            want = [kit(strip, 0), kit(socks, 0), kit(strip, 1), kit(socks, 1)] + \
                [(lambda t: t[0] << 1 | t[1])(nine(c)) for c in pe[1]]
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
        if getattr(v.patch, 'enhanced', None):
            v.palette_check()
    return res


B.run_event = run_event


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    return B.verify(patch, rzx_path, stop, collect, progress)


def unit_tests(patch, states, neg=None, negsafe=None, negstack=None):
    return B.unit_tests(patch, states, neg, negsafe, negstack)


# =============================================================================================
# auto: the builds, every look verified on every recording (in parallel), the layer negatives
# =============================================================================================
def _verify_job(args):
    look, z80, rzx, stop, crowd = args
    pitch, crowd_png, sheet, layout = inputs(z80)
    en, sc = dict((n, (e, s_)) for n, e, s_ in LOOKS)[look]
    cmap, fixed, _ = read_figures(sheet, layout) if en else (None, None, None)
    art = Art(pitch, crowd_png) if sc else None
    patch = _applied(z80, PaintPatch((cmap, fixed) if en else None, art, crowd))
    c, ex, st = verify(patch, rzx, stop=stop, collect=40 if look == 'enhanced_scenery' else 0)
    u = None
    if st:
        neg, negsafe = B.negative_patches(patch)
        u = dict(unit_tests(patch, st, neg, negsafe, B.negative_stack(patch)))
    return look, os.path.basename(rzx), dict(c), {k: [str(x)[:200] for x in e] for k, e in ex.items()}, u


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
    colours replaced by their shadows in PE_KIT) the palette check."""
    which, z80, rzx, stop = args
    pitch, crowd_png, sheet, layout = inputs(z80)
    sy = _syms()
    if which == 'kit':
        patch = _applied(z80, PaintPatch(read_figures(sheet, layout)[:2], None, CROWD))
    else:
        patch = _applied(z80, PaintPatch(None, Art(pitch, crowd_png), CROWD))
    page = bytearray(patch.page)
    if which == 'scroll':                       # LD A,(CAMERA) / NEXTREG 0x16,A reads the camera's high byte
        q = page.find(bytes.fromhex('3a0be6ed9216'), sy['s_frame'] - 0x2000)
        page[q + 1] = 0x0C
    elif which == 'crowd':                      # the crowd mirror skipped
        at = sy['s_frame.crowd'] - 0x2000
        page[at:at + 4] = bytes(4)
    else:                                       # kit entries 1-2 get the shadow colours
        k = sy['PE_KIT'] - 0x2000
        page[k:k + 16] = page[k + 16:k + 32]
    patch.page = bytes(page)
    c, ex, _ = verify(patch, rzx, stop=stop)
    hits = sum(n for k, n in c.items() if k.startswith(('layer:', 'palette:')) and k.endswith('!'))
    return which, hits, dict(c)


def verify_units_and_negatives(jobs, negs):
    """Every look on every recording (with the unit tests and their negative controls on the both-on look) and
    Painted scenery's negatives, all in parallel. -> (verify results, negative results)"""
    import multiprocessing
    with multiprocessing.get_context('fork').Pool(len(jobs) + len(negs) or 1) as pool:
        nres = pool.map_async(_negative_job, negs)
        vres = pool.map(_verify_job, jobs)
        return vres, nres.get()


def auto(a, z80, name, out, say):
    from . import z80tonex as zt, nextboot
    say('Game      : %s' % name)
    say('Engine    : matchday_v23 (2.3: the painted look as two options over matchday_v21\'s 2.2 build; both off = '
        'that build)')
    if zt.ALTROM_FILL != 'whole':
        raise ValueError('matchday_v23 builds on the whole alt ROM image: --altrom-fill whole')
    if not nextboot.next_rom():
        nextboot.NEXT_ROM = nextboot.next_rom(required=True, beside=z80)
    say('ROM model : %s' % nextboot.rom_model())
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    conv = zt.convert(z80, plain, TAIL_ADDR, True, quiet=True, keep_printer_buffer=True)
    bad = nextboot.check(plain, z80, None, (conv[1], conv[1] + len(conv[2])), nexload=True)
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH'))
    res, ok, art = build_all(z80, out, name, say)
    ok = ok and not bad
    ld = lambda look: (name + '_%s_loading.nex' % look) if os.path.exists(os.path.join(out, name + '_%s_loading.nex' % look)) else None
    decl = {'default': name + '_sprites.nex', 'loading': ld('sprites'), 'plain': name + '.nex',
            'colours': {'Enhanced': {'default': name + '_enhanced.nex', 'loading': ld('enhanced')}},
            'toggles': {'Painted scenery': {'logic': False, 'what': 'the owner\'s painted pitch and crowd on Layer 2',
                                            'default': name + '_sprites_scenery.nex', 'loading': ld('sprites_scenery'),
                                            'colours': {'Enhanced': {'default': name + '_enhanced_scenery.nex',
                                                                     'loading': ld('enhanced_scenery')}}}}}
    json.dump(decl, open(os.path.join(out, name + '_outputs.json'), 'w'), indent=1)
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
    jobs = [(look, z80, r, stop, CROWD) for look, _, _ in LOOKS if look != 'sprites' for r in rzxs]
    short = min(rzxs, key=os.path.getsize) if rzxs else None
    negs = [(w, z80, short, min(stop or 4000, 4000)) for w in ('scroll', 'crowd', 'kit')] if short else []
    vres, nres = verify_units_and_negatives(jobs, negs)
    for look, rz, c, ex, u in vres:
        fails = {k: n for k, n in c.items() if k.endswith('!')}
        ok = ok and not fails
        say('Verify    : %-17s %s  %d frames, objects %d, builds %d, ball %d, passes %d (layer %d, palette %d), '
            'clears %d, exits %d, %d sprite pixels -> %s' % (
                look, rz, c.get('frames', 0), c.get('obj', 0), c.get('bd', 0), c.get('ball', 0), c.get('frame', 0),
                c.get('layer: passes checked', 0), c.get('palette: banks checked', 0), c.get('cls', 0), c.get('exit', 0),
                c.get('obj: sprite pixels compared', 0) + c.get('ball: sprite pixels compared', 0),
                'IDENTICAL' if not fails else 'FAILED %s' % fails))
        if c.get('frames'):
            real = sum(c.get('T %s patched at 3.5 MHz' % k, 0) + c.get('T %s patched at 28 MHz' % k, 0) // 6 -
                       c.get('T %s original' % k, 0) for k in B.EV_SITES.values())
            say('Speed     : %-17s %s  patched vs original, real time (28 MHz T / 6, as 2.1): %+d T per game frame '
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
                                     'kit': 'Enhanced colours, kit colours replaced by their shadows'}[which],
                                                     'detected (%d layer failures)' % hits if hits else 'NOT DETECTED!'))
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
    res, ok, _ = build_all(a.z80, a.out, name, crowd=a.crowd)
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
