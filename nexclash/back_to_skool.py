"""Back to Skool (Microsphere, 1985, 48K) - engine 'back_to_skool': every object a hardware sprite.

The Skool design on other code (games/back_to_skool.md): one routine composes every play-area cell (0x606C): the
map's tile into a scratch (0xE170), then each object whose 3 x 4 cell box covers the cell, (scratch OR pixels) AND
mask, mirrored through the bit-reverse table at 0xB600 when the object's graphic has bit 7 set, then the scratch to
the screen. 32 objects, page 0xB7 + k: +0 graphic (bit 7 = mirrored), +1 school column, +2 screen row; which objects
the composer draws depends on the scroll column (0x7FFF). The dirty-cell redraw (0x62A0) recomposes changed cells;
the two scrolls (0x61C2, 0x61F8) move the view by whole columns, 8 a call, drawing each new column.
Build: a copy of the scratch before the objects (h_bg) goes to the screen instead of the composed cell (e_fin), so
the ULA keeps the school and every register and the scratch stay the original's; after each redraw, each scroll
step and at the new game's scroll-in, every object is shown as four 16 x 16 4-bit sprites (asm/back_to_skool_hooks.asm).
Written beside Skool Daze: the frame picture (frame_pixels, frame_patterns, frame_key), the Next-state model of the
verifier and the simulator plumbing are this engine's own copies of Skool Daze's (nexclash/skool_daze.py) as they were
when this game was built; the painted-school layer is its own copy too (asm/back_to_skool_layer.inc). Each game keeps
its own engine (tools/poolcheck.py); the painting code is the shared nexclash/skool_paint.py.
"""
import collections
import hashlib
import os

from . import enginekit
from . import runchecks
from .hooklib import CMP_R

RECORD = 'back_to_skool'
PAGE = 24                       # hook page: MMU slot 1 (bank 12, first half) for the whole game
STATE_ORG = 0x2A00              # hook state, the layer (0x3000), the hooks: ROM bytes the game never runs (romuse)
CMP = CMP_R
TAIL_ADDR = 0x7F00              # both builds' tails (57 / 79 bytes): the game's dirty flags, cleared by the new game's
PLAIN_TAIL = TAIL_ADDR          # init (0xF5D3) before anything reads them (0x5E95, unread by the RNG, is code the game
                                # runs at frames 1,975 / 11,178: games/back_to_skool.md Memory)
LOADING = ('back_to_skool_loading.scr', '67ec6064e5787f49bbf1882da1646854')


def load_profile():
    return enginekit.load_profile(RECORD)


# ---------------------------------------------------------------------------------------------
# The Skool family's frame picture and the verifier's Next-state model (this engine's copies, see the docstring)
# ---------------------------------------------------------------------------------------------

def scr(row, col, n=0):
    return 0x4000 + ((row & 0x18) << 8) + ((row & 7) << 5) + col + (n << 8)


def frame_pixels(get, ttab, gfx, state):
    """The Skool family's frame picture: 12 tiles (3 columns x 4 rows; tile id at page ttab + 4 c + r, byte
    state; 0 = blank) of 8 graphic + 8 mask rows (page gfx + 2n / + 2n + 1, byte = tile id) -> 32 rows x 24
    codes: 0 clear (mask 1, graphic 0), 1 ink (mask 1, graphic 1), 2 paper enclosed by ink (mask 0), 3 the mask
    edge outside the figure (mask 0, reached from the box edge through non-ink pixels)."""
    rows = []
    for y in range(32):
        r, n = y >> 3, y & 7
        row = []
        for c in range(3):
            tid = get((ttab + c * 4 + r) * 256 + state)
            gb = get((gfx + 2 * n) * 256 + tid) if tid else 0
            mb = get((gfx + 2 * n + 1) * 256 + tid) if tid else 0xFF
            for bit in range(8):
                m, v = mb >> (7 - bit) & 1, gb >> (7 - bit) & 1
                row.append(0 if m and not v else 1 if m else 2)
        rows.append(row)
    seen = set()
    todo = [(x, y) for y in range(32) for x in range(24)
            if (rows[y][x] == 0 or (rows[y][x] == 2 and (x in (0, 23) or y in (0, 31))))]
    while todo:
        x, y = todo.pop()
        if (x, y) in seen:
            continue
        seen.add((x, y))
        if rows[y][x] == 2:
            rows[y][x] = 3
        for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
            if 0 <= nx < 24 and 0 <= ny < 32 and (nx, ny) not in seen and rows[ny][nx] in (0, 2):
                todo.append((nx, ny))
    return rows


def frame_patterns(px):
    """A frame picture -> its four 16 x 16 4-bit patterns (top left, top right, bottom left, bottom right; 512
    bytes), the picture at the left of a 32-pixel-wide box."""
    out = bytearray()
    for r0 in (0, 16):
        for c0 in (0, 16):
            for y in range(r0, r0 + 16):
                row = px[y][c0:c0 + 16] + [0] * 8
                out += bytes(row[2 * i] << 4 | row[2 * i + 1] for i in range(8))
    return bytes(out)


def frame_key(px):
    """Content key of one frame (the 24 x 32 picture its 12 tiles' pixel and mask bytes make: lines, body,
    clear), canonical over left-right mirroring -> (key, mirrored). The same picture in another game of the
    family (Back to Skool, which mirrors frames at run time) gets the same key, and a mirrored frame finds the
    paint of its twin, mirrored (mirrored = True: column c of this frame is column 23 - c of the keyed one)."""
    flat = bytes(v for row in px for v in row)
    mir = bytes(v for row in px for v in reversed(row))
    a, b = hashlib.md5(flat).hexdigest()[:16], hashlib.md5(mir).hexdigest()[:16]
    return (a, False) if a <= b else (b, True)


class NextState:
    def __init__(self):
        self.nr = {7: 0}
        self.sel = 0
        self.attr = [[0, 0, 0, 0, 0] for _ in range(128)]
        self.pat = bytearray(16384)
        self.patp = 0
        self.clip = [0, 255, 0, 191]
        self.clipi = 0
        self.other = []

    def nextreg(self, reg, val):
        self.nr[reg] = val
        if 0x35 <= reg <= 0x39:
            self.attr[self.nr.get(0x34, 0) & 0x7F][reg - 0x35] = val
        elif reg == 0x1C:
            if val & 2:
                self.clipi = 0
        elif reg == 0x19:
            self.clip[self.clipi & 3] = val
            self.clipi += 1
        elif reg not in (0x34, 7):
            self.other.append(('nextreg', reg, val))

    def port(self, port, val):
        if port & 0xFF == 0x5B:
            self.pat[self.patp % 16384] = val
            self.patp += 1
        elif port == 0x303B:
            self.patp = (val & 0x3F) * 256 + (128 if val & 0x80 else 0)
        elif port == 0x243B:
            self.sel = val
        else:
            self.other.append(('port', port, val))

    def visible(self, i):
        return bool(self.attr[i][3] & 0x80)

    def sprite(self, i):
        """(X, Y, palette offset, pattern bytes) of a shown 4-bit sprite, else None."""
        a0, a1, a2, a3, a4 = self.attr[i]
        if not a3 & 0x80:
            return None
        n = (a3 & 0x3F) * 2 + (1 if a4 & 0x40 else 0)
        return (a0 + (a2 & 1) * 256, a1 + (a4 & 1) * 256, a2 & 0xF0, bool(a3 & 0x40 and a4 & 0x80),
                bytes(self.pat[n * 128:n * 128 + 128]))


class _Ports:
    def __init__(self, ns):
        self.ns = ns

    def read_port(self, regs, port):
        if port == 0x253B:
            return self.ns.nr.get(self.ns.sel, 0) & 3 if self.ns.sel == 7 else self.ns.nr.get(self.ns.sel, 0)
        return 0xFF

    def write_port(self, regs, port, value, *x):
        self.ns.port(port, value)


def _run(sim, stop, limit=2000000, check=None):
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while R[24] != stop:
        if check:
            check(R)
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return False
    return True


_SIM = []


def _sim():
    if not _SIM:
        from .sk import _rw_simulator          # the shared pool
        _SIM.append(_rw_simulator())
    return _SIM[0]


class Game:
    """The profile's game table, as attributes."""

    def __init__(self, prof):
        t = prof['bts']
        for k, v in t.items():
            setattr(self, k, v)


# ---------------------------------------------------------------------------------------------
# The model: background cells, objects, patterns
# ---------------------------------------------------------------------------------------------

def bg_cell(g, get, D, E, force=False):
    """The 8 pixel bytes the composer puts in the scratch before any object: the map's tile for screen row D, school
    column E (zeros while the composer's background load is XOR A, before the first game; force: the map's tile)."""
    if get(g.bg_op) != 0x1A and not force:
        return [0] * 8
    t = get(g.colpage * 256 + E)
    H = g.maprow0 + D
    tile = get(H * 256 + t)
    m = 0x88
    for _ in range(t & 3):
        m = (m >> 1) | ((m & 1) << 7)
    v = get(H * 256 + 0x90 + (t >> 2)) & m
    base = 0x80 + (0x10 if v & 0xF0 else 0) + (8 if v & 0x0F else 0)
    return [get((base + n) * 256 + tile) for n in range(8)]


def drawn(g, s):
    """Objects the composer draws with the scroll column s, in its order (the depth order)."""
    for lo, g1, g2 in g.groups:
        if s >= lo:
            return list(range(g1)) + list(range(g2, g.nobj))
    raise ValueError(s)


def gfx_of(g, gr):
    return g.gfx[0] if (gr | 0x80) < g.gfx_split else g.gfx[1]


def compose_cell(g, get, D, E, objs=None):
    b = bg_cell(g, get, D, E)
    rev = lambda v: get(g.revtab + v)
    for k in drawn(g, get(g.scroll)) if objs is None else objs:
        p = (g.obj0 + k) * 256
        gr, x, y = get(p), get(p + 1), get(p + 2)
        dx, dr = (E - x) & 255, (D - y) & 255
        if dx >= 3 or dr >= 4:
            continue
        c = 2 - dx if gr & 0x80 else dx
        tid = get((g.ttab + 4 * c + dr) * 256 + (gr | 0x80))
        if not tid:
            continue
        G = gfx_of(g, gr)
        for n in range(8):
            px, mk = get((G + 2 * n) * 256 + tid), get((G + 2 * n + 1) * 256 + tid)
            if gr & 0x80:
                px, mk = rev(px), rev(mk)
            b[n] = (b[n] | px) & mk
    return b


def obj_pixels(g, get, gr):
    """Graphic gr (bit 7 ignored) as a 24 x 32 picture of codes 0 clear, 1 ink, 2 enclosed paper, 3 the edge."""
    gr &= 0x7F
    return frame_pixels(get, g.ttab, gfx_of(g, gr), gr | 0x80)


def frame_store(g, get, patterns=None, banks=None):
    """-> (table: 512 bytes, 4 per graphic: frame (16 bits), palette offset << 4, 0; frames: 512 bytes each, frame 0
    blank). patterns: {graphic: 512 pattern bytes} (the painting; a graphic not given: the game's picture, codes 1-3);
    banks: {graphic: palette bank}. Identical patterns share a frame."""
    frames, index, table = [bytes(512)], {bytes(512): 0}, bytearray(512)
    for gr in range(128):
        pat = (patterns or {}).get(gr)
        if pat is None:
            pat = frame_patterns(obj_pixels(g, get, gr))
        if pat not in index:
            index[pat] = len(frames)
            frames.append(pat)
        table[4 * gr:4 * gr + 2] = index[pat].to_bytes(2, 'little')
        table[4 * gr + 2] = ((banks or {}).get(gr, 0) & 15) << 4
    return bytes(table), frames


# ---------------------------------------------------------------------------------------------
# The owner's painting (nexclash/skool_paint.py, shared with Skool Daze): files named in the profile's "painting"
# ---------------------------------------------------------------------------------------------

FRPAGE, REFPAGE, SCHPAGE, L2PAGE, SCHCOLS = 26, 34, 42, 74, 6
LAYER_ORG = 0x3000


class Painting:
    """The painted look: his poses (both games' sheets; the shared pictures are on Skool Daze's) and palettes, his
    school as Layer 2 columns, REF (what the painting depicts per map cell). folder: where the files are."""

    def __init__(self, folder, prof=None):
        from . import skool_paint as sp
        prof = prof or load_profile()
        t = prof['painting']
        def path(n):                            # the folder itself, or the owner's layout: a sub-folder per game
            for sub in ('', 'Back to Skool', 'Skool Daze'):
                if os.path.exists(os.path.join(folder, sub, n)):
                    return os.path.join(folder, sub, n)
            return os.path.join(folder, n)
        self.path = path
        names = [x for pair in t['sheets'] for x in pair] + [t['school']] + list(t['reference'])
        for n in names:
            if not os.path.exists(path(n)):
                raise FileNotFoundError('painting input %s not found in %s' % (n, folder))
        self.folder, self.files, self.names = folder, t, names
        self.poses = sp.read_poses([(path(a), path(b)) for a, b in t['sheets']])
        self.palettes = sp.palettes(self.poses)
        self.school_cols, self.school_index = sp.school_palette(path(t['school']))
        self.transp = sp.free_transparent(self.school_cols + [c for v in self.palettes.values() for c in v])
        self.school = sp.school_columns(path(t['school']), self.school_index)

    def md5s(self):
        return {n: hashlib.md5(open(self.path(n), 'rb').read()).hexdigest() for n in self.names}

    def frames(self, g, get):
        """-> ({graphic: 512 pattern bytes}, {graphic: bank}, [characters by bank], [graphics no picture covers]).
        A graphic's pose is found by the picture's mirror-safe key; its bank is the pose's character."""
        from . import skool_paint as sp
        pats, banks, chars, missing = {}, {}, [], []
        for gr in range(128):
            px = obj_pixels(g, get, gr)
            if not any(v for row in px for v in row):
                continue
            key, mirrored = frame_key(px)
            pose = self.poses.get(key)
            if pose is None:
                missing.append(gr)
                continue
            if pose.character not in chars:
                chars.append(pose.character)
            banks[gr] = chars.index(pose.character)
            pats[gr] = sp.pose_patterns(sp.pose_grid(pose, mirrored), self.palettes[pose.character])
        if len(chars) > 16:
            raise ValueError('%d painted characters: the sprites have 16 palette banks' % len(chars))
        return pats, banks, chars, missing

    def sprite_palette(self, chars):
        from . import skool_paint as sp
        pal = bytearray(512)
        for b, ch in enumerate(chars):
            for i, c in enumerate(self.palettes[ch]):
                pal[2 * (16 * b + 1 + i):2 * (16 * b + 1 + i) + 2] = bytes(sp.nine_bit(c))
        return bytes(pal)

    def layer2_palette(self):
        from . import skool_paint as sp
        out = bytearray()
        for c in sp.layer2_palette(self.school_cols, self.transp[1]):
            out += bytes(sp.nine_bit(c))
        return bytes(out)

    def reference(self, g, get):
        """REF pages: 16 bytes a map cell (8 pixel bytes, attribute), cell = row * MAPW + column."""
        from . import skool_paint as sp
        t = self.files
        ref = sp.reference_cells(self.path(t['reference'][0]), self.path(t['reference'][1]),
                                 lambda r, c: bg_cell(g, get, r, c, force=True))
        out = bytearray(8 * 8192)
        for (r, c), (lines, a) in ref.items():
            i = r * g.mapw + c
            out[16 * i:16 * i + 9] = lines + bytes([a])
        return bytes(out), ref


def painting_folder(z80):
    """The painting's files: NEXCLASH_SKOOL_PAINTING (the owner's folder, both games' sub-folders) when set, else
    the snapshot's folder."""
    f = os.environ.get('NEXCLASH_SKOOL_PAINTING')
    return f if f else os.path.dirname(os.path.abspath(z80))


# ---------------------------------------------------------------------------------------------
# The patch
# ---------------------------------------------------------------------------------------------

class BtsPatch:
    name = 'Back to Skool objects -> hardware sprites over the owner\'s painted school (Layer 2), hooks in a slot-1 RAM page'

    def __init__(self, painting, prof=None, page_code=None):
        from .build import rom48
        self.prof = prof or load_profile()
        self.g = g = Game(self.prof)
        h = self.prof['hooks']
        self.syms = s = {k: int(v, 16) for k, v in h['syms'].items()}
        code = page_code or bytes.fromhex(h['page'])
        if STATE_ORG + len(code) > 0x3D00:
            raise ValueError('hook page code reaches 0x3D00 (DivMMC automap range)')
        rom = rom48()
        page = bytearray(rom[0x2000:0x4000])        # ROM bytes outside the hook block stay (the RNG walk reads them)
        page[STATE_ORG - 0x2000:STATE_ORG - 0x2000 + len(code)] = code
        self.page = bytes(page)
        self.painting = painting
        self.setup0 = bytearray.fromhex(h['setup'])
        self.setup_call = 0xD000
        self.hook_page_data = b''
        self.uses_printer_buffer = False
        self.keep_printer_buffer = True         # the RNG walk reads the printer buffer
        self.tail_addr = TAIL_ADDR
        self.max_tail = 128
        self.slot1 = (PAGE, s['regs'])
        self.altrom = (0x2000, 0x2000)              # Sinclair's ROM in slot 0; slot 1 is the RAM page
        self.ram_slot1_after_alt = True
        jp = lambda sym: b'\xC3' + s[sym].to_bytes(2, 'little')
        self.sites = [(g.bg_site, b'\x21\x70\xE1', jp('h_bg')),
                      (g.fin_site, b'\x21\x70\xE1', jp('e_fin')),
                      (g.stl_site, b'\xC1\x10\xDE', jp('h_stl')),
                      (g.str_site, b'\xC1\x10\xDE', jp('h_str')),
                      (g.new_site, b'\x32\xFF\x7F', jp('h_new')),
                      (g.box_site, b'\xD5\x3E\x03', jp('h_box'))]
        for a in g.refresh_sites:
            self.sites.append((a, b'\xCD' + g.refresh.to_bytes(2, 'little'), b'\xCD' + s['e_ref'].to_bytes(2, 'little')))
        self.sites.append((g.bcell_site, b'\xCD\x25\x61', b'\xCD' + s['h_bcell'].to_bytes(2, 'little')))
        self.sites.append((g.text_site, b'\xCD\x77\x6A', b'\xCD' + s['h_text'].to_bytes(2, 'little')))
        self.extra_banks = {}

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Back to Skool patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        get = lambda a: ram[a - 0x4000]
        sig = self.prof['signature']
        sa = int(sig['addr'])
        if bytes(ram[sa - 0x4000:sa - 0x4000 + len(sig['bytes']) // 2]).hex() != sig['bytes']:
            raise ValueError('not the original Back to Skool code (signature at %d)' % sa)
        for a, old, new in self.sites:
            cur = bytes(ram[a - 0x4000:a - 0x4000 + len(old)])
            if cur != old:
                raise ValueError('unexpected code at %04X (%s, expected %s)' % (a, cur.hex(), old.hex()))
        for a, old, new in self.sites:
            ram[a - 0x4000:a - 0x4000 + len(new)] = new
        g = self.g
        pats, banks, chars, missing = self.painting.frames(g, get)
        self.chars, self.unpainted = chars, missing
        for gr in missing:                          # a picture no painted pose covers: the game's shape, black lines
            px = obj_pixels(g, get, gr)
            pats[gr] = frame_patterns([[0 if v == 0 else 1 if v in (1, 3) else 2 for v in row] for row in px])
            banks[gr] = 0
        self.table, self.frames = frame_store(g, get, pats, banks)
        setup = bytearray(self.setup0)
        o = self.syms['palette'] - 0xD000
        setup[o:o + 512] = self.painting.sprite_palette(chars)
        o = self.syms['l2pal'] - 0xD000
        setup[o:o + 512] = self.painting.layer2_palette()
        if self.painting.transp[0] != 0xE3:
            raise ValueError('the paintings use the see-through colour 0xE3: change TRANSP in the hooks')
        self.stub_extra = bytes(setup)
        self.ref, self.refcells = self.painting.reference(g, get)
        self.store_banks()
        snap.banks[5] = bytes(ram[0:16384])
        snap.banks[2] = bytes(ram[16384:32768])
        snap.banks[0] = bytes(ram[32768:49152])

    def store_banks(self):
        """Pages: 24 hooks, 25 frame table, 26.. frames, REFPAGE.. REF (8), SCHPAGE.. the painted school (32)."""
        pages = {PAGE: self.page, PAGE + 1: self.table + bytes(8192 - len(self.table))}
        data = b''.join(self.frames)
        if len(data) > 8192 * (REFPAGE - FRPAGE):
            raise ValueError('%d frames: more than the store pages hold' % len(self.frames))
        for i in range(0, len(data), 8192):
            pages[FRPAGE + i // 8192] = data[i:i + 8192].ljust(8192, b'\0')
        for i in range(8):
            pages[REFPAGE + i] = self.ref[i * 8192:(i + 1) * 8192]
        g = self.g
        colb = g.rows * 64
        for i in range(0, g.mapw, SCHCOLS):
            chunk = self.painting.school[i * colb:(i + SCHCOLS) * colb]
            pages[SCHPAGE + i // SCHCOLS] = chunk.ljust(8192, b'\0')
        banks = {}
        for pg, d in pages.items():
            b = banks.setdefault(pg // 2, bytearray(16384))
            b[(pg & 1) * 8192:(pg & 1) * 8192 + 8192] = d
        self.pages = pages
        self.extra_banks = {b: bytes(d) for b, d in banks.items()}


# ---------------------------------------------------------------------------------------------
# The patched machine for the verifier
# ---------------------------------------------------------------------------------------------

GAME_SLOTS = {0x53: (11, 0x6000), 0x54: (4, 0x8000), 0x55: (5, 0xA000)}


class Hooked:
    """The patched machine's persistent side: the hook page (RAM at 0x2000-0x3FFF), the alt ROM below it, the
    patched site bytes, the Next state, the Next pages (store, REF, school, Layer 2) and the build's own ULA screen
    (the original's, but cells the build redrew hold the background: bscr)."""

    def __init__(self, patch):
        from .build import rom48
        self.patch = patch
        self.page = bytearray(patch.page)
        self.rom = rom48()[:0x2000]
        self.psite = {a + i: v for a, old, new in patch.sites for i, v in enumerate(new)}
        self.ns = NextState()
        self.pages = {}
        for bank, data in patch.extra_banks.items():
            self.pages[2 * bank], self.pages[2 * bank + 1] = data[:8192], data[8192:]
        for i in range(6):
            self.pages[L2PAGE + i] = bytearray(8192)
        self.slots = {r: v[0] for r, v in GAME_SLOTS.items()}
        self.bscr = None                        # the build's screen 0x4000-0x5AFF after the last event
        self.oscr = None                        # the original's, then

    def mmu(self, mem):
        """NextReg handler: MMU slots 3-5 show the page written; writes to a mapped Next page are kept."""
        def nr(reg, val):
            self.ns.nextreg(reg, val)
            if reg in GAME_SLOTS:
                gp, base = GAME_SLOTS[reg]
                cur = self.slots[reg]
                if cur == gp:
                    self.game[reg] = bytes(mem[base:base + 0x2000])
                else:
                    if not isinstance(self.pages[cur], bytearray):
                        self.pages[cur] = bytearray(self.pages[cur])
                    self.pages[cur][:] = mem[base:base + 0x2000]
                if val == gp:
                    mem[base:base + 0x2000] = self.game[reg]
                elif val in self.pages:
                    mem[base:base + 0x2000] = self.pages[val]
                else:
                    raise ValueError('MMU %d set to page %d, not one of the build' % (reg - 0x50, val))
                self.slots[reg] = val
        self.game = {}
        return nr

    def memory(self, mem):
        m = bytearray(mem)
        m[0:0x2000] = self.rom
        m[0x2000:0x4000] = self.page
        for a, v in self.psite.items():
            m[a] = v
        if self.bscr is not None:               # the original's writes since the last event, over the build's screen
            o, b, n = self.oscr, self.bscr, bytes(mem[0x4000:0x5B00])
            if n != o:
                b = bytearray(b)
                for i in range(6912):
                    if n[i] != o[i]:
                        b[i] = n[i]
            m[0x4000:0x5B00] = b
        return m


def event(h, mem, regs, stop):
    """Original and patched code from the same state (mem: 64K of the original, regs) to `stop`.
    -> (failures, original memory after, patched memory after, patched T minus original T)."""
    from .simpool import machine
    from .z80n import install
    Sim = _sim()
    fl = []
    o = bytearray(mem)
    so = machine(Sim, o, list(regs), 'bts-o')
    if not _run(so, stop, limit=8000000):
        return ['original did not reach %04X' % stop], o, o, 0
    p = h.memory(mem)
    pstart = bytes(p[0x4000:0x5B00])
    sp = machine(Sim, p, list(regs), 'bts-p')
    install(sp, h.mmu(sp.memory))
    sp.set_tracer(_Ports(h.ns))
    speed = h.ns.nr.get(7, 0)
    sp0 = regs[12]
    low = [sp0]

    def check(R):
        if R[12] < low[0]:
            low[0] = R[12]
        if R[8:12] != regs[8:12] or R[14] != regs[14] or R[26] != regs[26]:
            fl.append('interrupt context (IX, IY, I or IFF) changed inside a hook')
    try:
        reached = _run(sp, stop, limit=8000000, check=check if h.check_regs else None)
    except Exception as x:                      # a broken hook running away (a negative control)
        return ['hook crashed: %s' % str(x)[:80]], o, p, 0
    if not reached:
        return ['hook did not reach %04X' % stop], o, p, 0
    for i in CMP:
        if so.registers[i] != sp.registers[i]:
            fl.append('register %d: original %02X, patched %02X' % (i, so.registers[i], sp.registers[i]))
    if h.ns.nr.get(7, 0) != speed:
        fl.append('speed not restored: entered at %d, left at %d' % (speed, h.ns.nr.get(7, 0)))
    for r, (gp, _) in GAME_SLOTS.items():
        if h.slots[r] != gp:
            fl.append('MMU slot %d left at page %d' % (r - 0x50, h.slots[r]))
    if sp0 - low[0] > 48:
        fl.append('hook stack %d bytes deep' % (sp0 - low[0]))
    if p[0:0x2000] != h.rom:
        fl.append('hook wrote the ROM')
    ps = h.patch.syms
    for lo, hi in ((0x2000, STATE_ORG), (ps['state_end'], LAYER_ORG), (LAYER_ORG, ps['v_scen']), (ps['hooks_start'], ps['hooks_end'])):
        if p[lo:hi] != h.page[lo - 0x2000:hi - 0x2000]:
            fl.append('hook code or ROM bytes in the page changed (%04X-%04X)' % (lo, hi))
    h.page[:] = p[0x2000:0x4000]
    h.pstart = pstart
    h.bscr, h.oscr = bytes(p[0x4000:0x5B00]), bytes(o[0x4000:0x5B00])
    return fl, o, p, sp.registers[25] - so.registers[25]


Hooked.check_regs = True


def compare_memory(h, mem, o, p, regs, c):
    """Game memory after both runs: equal, except the dead stack and screen bytes where the patch left an object
    out of a composed cell. -> failures."""
    g = h.patch.g
    fl = []
    sp0 = regs[12]
    get = o.__getitem__
    psite = h.psite
    for base in range(0x4000, 0x10000, 256):
        if o[base:base + 256] == p[base:base + 256]:
            continue
        for a in range(base, base + 256):
            vo, vp = o[a], p[a]
            if vo == vp or a in psite:
                continue
            if sp0 - 48 <= a < sp0:
                continue
            if a < 0x5B00 and vo == mem[a] and vp == h.pstart[a - 0x4000]:
                continue                        # neither run wrote it: the build's screen from earlier events
            if a < 0x5800:
                rel = a - 0x4000
                row = ((rel >> 8) & 0x18) | ((rel >> 5) & 7)
                col, n = rel & 31, (rel >> 8) & 7
                if row < g.rows:
                    D, E = row, (get(g.scroll) + col) & 255
                    if vo == compose_cell(g, get, D, E)[n] and vp == bg_cell(g, get, D, E)[n]:
                        c['screen bytes with an object left out'] += 1
                        continue
            fl.append('memory %04X: original %02X, patched %02X' % (a, vo, vp))
            if len(fl) > 3:
                return fl
    return fl


def expected_sprites(g, get, v_cut, pb_of, patterns_of):
    """{sprite: None (hidden) or (X, Y, attribute-2 bits, 128 pattern bytes as shown)} the commit must leave."""
    out = {}
    s = get(g.scroll)
    shown = set(drawn(g, s))
    for k in range(g.nobj):
        p = (g.obj0 + k) * 256
        gr = get(p)
        dx = (get(p + 1) - s + 2) & 255
        dy = (get(p + 2) + 3) & 255
        if v_cut >= 32 or k not in shown or dx >= 34 or dy >= 24:
            for j in range(4):
                out[4 * k + j] = None
            continue
        pats = patterns_of(gr & 0x7F)
        X, Y = dx * 8 + 16, dy * 8 + 8
        mir = bool(gr & 0x80)
        for j in range(4):
            half = (j & 1) ^ (1 if mir else 0)              # which half of the picture this sprite holds
            xx = X - 8 + 16 * (j & 1) if mir else X + 16 * (j & 1)
            out[4 * k + j] = (xx, Y + 16 * (j >> 1), pb_of(gr & 0x7F) | (8 if mir else 0),
                              pats[128 * ((j & 2) + half):128 * ((j & 2) + half) + 128])
    return out


def _sprite(ns, i):
    """(X, Y, attribute-2 bits without X8, pattern bytes) of a shown 4-bit sprite, else None."""
    a0, a1, a2, a3, a4 = ns.attr[i]
    if not a3 & 0x80 or not a3 & 0x40 or not a4 & 0x80:
        return None if not a3 & 0x80 else ('not a 4-bit sprite',)
    n = (a3 & 0x3F) * 2 + (1 if a4 & 0x40 else 0)
    return (a0 + (a2 & 1) * 256, a1 + (a4 & 1) * 256, a2 & 0xFE, bytes(ns.pat[n * 128:n * 128 + 128]))


def _store_lookup(patch):
    tab = patch.table
    pats = {}

    def pat(gr):
        if gr not in pats:
            f = tab[4 * gr] | tab[4 * gr + 1] << 8
            pats[gr] = patch.frames[f]
        return pats[gr]
    return pat, (lambda gr: tab[4 * gr + 2])


def check_sprites(h, mem, c):
    g = h.patch.g
    get = mem.__getitem__
    ps = h.patch.syms
    v_cut = h.page[ps['v_cut'] - 0x2000]
    pat, pb = _store_lookup(h.patch)
    want = expected_sprites(g, get, v_cut, pb, pat)
    fl = []
    for i, w in want.items():
        got = _sprite(h.ns, i)
        if w is None:
            if got is not None:
                fl.append('sprite %d shown, object hidden' % i)
        elif got is None:
            fl.append('sprite %d hidden, object shown' % i)
        elif tuple(got[:3]) != tuple(w[:3]) or got[3] != w[3]:
            fl.append('sprite %d: %s, expected %s%s' % (i, got[:3], w[:3], '' if got[3] == w[3] else ' (pattern)'))
        else:
            c['sprites checked'] += 1
        if len(fl) > 3:
            break
    if v_cut < 32 and h.ns.clip != [v_cut * 8, 255, 0, g.clip_y2]:
        fl.append('clip window %s with %d cut columns' % (h.ns.clip, v_cut))
    return fl


def sprite_layer(h, mem, rows):
    """The 256 x 8*rows layer of the game's own frame codes (1 ink, 2 enclosed paper, 3 edge) at the places the commit
    must leave its sprites (expected_sprites), mirroring and the clip included: what the original composed."""
    g = h.patch.g
    get = mem.__getitem__
    v_cut = h.page[h.patch.syms['v_cut'] - 0x2000]
    codes = {}

    def pat(gr):
        if gr not in codes:
            codes[gr] = frame_patterns(obj_pixels(g, get, gr))
        return codes[gr]
    W, H = 256, 8 * rows
    lay = [bytearray(W) for _ in range(H)]
    x0 = v_cut * 8
    for i, w in expected_sprites(g, get, v_cut, lambda gr: 0, pat).items():
        if w is None:
            continue
        X, Y, a2, pt = w
        mir = a2 & 8
        for yy in range(16):
            y = Y - 32 + yy
            if not 0 <= y < H:
                continue
            for xx in range(16):
                x = X - 32 + xx
                if 0 <= x < W and x >= x0:
                    sx = 15 - xx if mir else xx
                    b = pt[yy * 8 + (sx >> 1)]
                    v = b >> 4 if not sx & 1 else b & 15
                    if v:
                        lay[y][x] = v
    return lay


def layer2_expected(h, mem, row, col):
    """The 64 Layer 2 bytes screen cell (row, col) must show: the build's ULA cell against REF (what the painting
    depicts) by asm/skool_layer.inc's rules: equal -> the painting; same attribute, other pixels -> the painting with
    the differing pixels in the cell's ink or paper; another attribute -> the cell in its ink and paper (swapped in
    FLASH's phase)."""
    from .skool_paint import SPECTRUM_BASE
    patch, g = h.patch, h.patch.g
    scr0 = h.bscr
    mc = (mem[g.scroll] + col) & 255
    i = row * g.mapw + mc
    cell = [scr0[scr(row, col, n) - 0x4000] for n in range(8)]
    attr = scr0[0x1800 + row * 32 + col]
    ref, refa = patch.ref[16 * i:16 * i + 8], patch.ref[16 * i + 8]
    mode = 0 if (bytes(cell) == ref and attr == refa) else 1 if attr == refa else 2
    br = 8 if attr & 64 else 0
    ink, pap = SPECTRUM_BASE + (attr & 7) + br, SPECTRUM_BASE + ((attr >> 3) & 7) + br
    if attr & 128 and h.page[patch.syms['v_flph'] - 0x2000] and mode == 2:
        ink, pap = pap, ink
    colb = g.rows * 64
    out = bytearray(64)
    for n in range(8):
        for b in range(8):
            paint = patch.painting.school[mc * colb + (row * 8 + n) * 8 + b]
            bit = cell[n] >> (7 - b) & 1
            if mode == 0 or (mode == 1 and not ((cell[n] ^ ref[n]) >> (7 - b) & 1)):
                out[8 * n + b] = paint
            else:
                out[8 * n + b] = ink if bit else pap
    return bytes(out)


def layer2_check(h, mem, c):
    """The Layer 2 the hooks keep against layer2_expected, every school cell on screen; its scroll and switch."""
    g, ps = h.patch.g, h.patch.syms
    v_cut = h.page[ps['v_cut'] - 0x2000]
    if v_cut >= 32:
        return [] if not h.ns.nr.get(0x69, 0) & 0x80 else ['Layer 2 shown with no school column on screen']
    fl = []
    left = mem[g.scroll]
    if h.page[ps['v_l2left'] - 0x2000] != left:
        fl.append('Layer 2 ring holds view %d, the view is %d' % (h.page[ps['v_l2left'] - 0x2000], left))
    if h.ns.nr.get(0x16) != (left & 31) * 8 or not h.ns.nr.get(0x69, 0) & 0x80:
        fl.append('Layer 2 X scroll %s / switch %s' % (h.ns.nr.get(0x16), h.ns.nr.get(0x69)))
    bad = 0
    for row in range(g.rows):
        for col in range(v_cut, 32):
            want = layer2_expected(h, mem, row, col)
            x = ((left + col) & 31) * 8
            got = bytearray(64)
            for n in range(8):
                y = row * 8 + n
                pg = h.pages[L2PAGE + y // 32]
                o = (y % 32) * 256 + x
                got[8 * n:8 * n + 8] = pg[o:o + 8]
            if bytes(got) != want:
                bad += 1
                if c['  layer 2 example'] < 3:
                    c['  layer 2 example'] += 1
                    c['  layer 2 cell row %d col %d (map %d) differs' % (row, col, left + col)] += 1
            else:
                c['layer 2 cells checked'] += 1
    if bad:
        fl.append('Layer 2 differs from the painting and the rules in %d cells' % bad)
    return fl


def screen_check(h, mem, c):
    """End to end: the original's screen = background model + the sprite layer the Next state shows, in every
    play-area cell the composer drew (cells it did not draw - speech bubbles, text - are counted)."""
    g = h.patch.g
    get = mem.__getitem__
    lay = sprite_layer(h, mem, g.rows)
    left = get(g.scroll)
    bad = 0
    for row in range(g.rows):
        for col in range(32):
            D, E = row, (left + col) & 255
            got = [get(scr(row, col, n)) for n in range(8)]
            if got != compose_cell(g, get, D, E):
                c['screen cells not the composer\'s (bubbles, text)'] += 1
                continue
            bg = bg_cell(g, get, D, E)
            for n in range(8):
                y = row * 8 + n
                for bit in range(8):
                    v = lay[y][col * 8 + bit]
                    want = 1 if v == 1 else 0 if v in (2, 3) else bg[n] >> (7 - bit) & 1
                    if (got[n] >> (7 - bit) & 1) != want:
                        bad += 1
            c['screen cells compared'] += 1
    return ['screen != background + sprites in %d pixels' % bad] if bad else []


# ---------------------------------------------------------------------------------------------
# Verify: the C replay of the original; an event at every commit site
# ---------------------------------------------------------------------------------------------

SEQUENTIAL = ((0x61E3, 1), (0x6219, 1), (0x6AE4, 1))  # sites of two instructions: (first, its length)


def event_sites(g):
    kinds = {a: 'redraw' for a in g.refresh_sites}
    for a in g.scroll_l_entries:
        kinds[a] = 'scroll left'
    for a in g.scroll_r_entries:
        kinds[a] = 'scroll right'
    kinds[g.new_site] = 'new game'
    kinds[g.box_site] = 'message box'
    kinds[g.bcell_site] = 'bubble cell'
    kinds[g.text_site] = 'bubble text'
    return kinds


NO_COMMIT = ('message box', 'bubble cell', 'bubble text')     # events whose hook marks cells, no commit


def mem64(m):
    """The simulator's 64K as bytes: a 128K replay's paged memory slot by slot (the same bytes, without 65,536 calls)."""
    slots = getattr(m, 'memory', None)
    if isinstance(slots, list) and len(slots) == 4 and all(len(x) == 0x4000 for x in slots):
        return b''.join(bytes(x) for x in slots)
    return bytes(m)


def verify(patch, rzx_path, stop=None, collect=0, progress=None, screen_every=50, model=True):
    from . import rzx
    g = patch.g
    c = collections.Counter()
    ex = collections.defaultdict(list)
    h = Hooked(patch)
    kinds = event_sites(g)
    interiors = {a + i for a, old, new in patch.sites for i in range(1, len(old))}
    seq = {a + n: a for a, n in SEQUENTIAL}         # an instruction boundary inside a site, reached from its first
    firsts = set(seq.values())
    last = [None, 0, 0]
    states = []
    frame = [0]

    def fail(k, info=()):
        c[k + '!'] += 1
        if len(ex[k]) < 5:
            ex[k].append((frame[0],) + tuple(info))

    def on_pc(pc, sim):
        if pc in firsts:
            last[:] = [pc, sim.registers[25], frame[0]]
            if pc not in kinds:
                return
        elif pc in interiors:
            t, f = sim.registers[25], frame[0]
            # sequential: right after the site's first instruction, or after an interrupt taken between the two
            # (the next frame's start, its handler run: the original returns there, the build's hook is atomic)
            after = (f == last[2] and 0 < t - last[1] <= 12) or (f == last[2] + 1 and t < 3000)
            if seq.get(pc) != last[0] or not after:
                fail('a jump into a patched instruction', ('%04X' % pc,))
            last[0] = None
            return
        if pc == g.rng_read:
            hl = sim.registers[6] * 256 + sim.registers[7]
            if 0x4000 <= hl < 0x5800:
                c['RNG reads of the screen'] += 1
                rel = hl - 0x4000
                row = ((rel >> 8) & 0x18) | ((rel >> 5) & 7)
                if row < g.rows:
                    m = sim.memory
                    get = m.__getitem__
                    D, E, n = row, (get(g.scroll) + (rel & 31)) & 255, (rel >> 8) & 7
                    if bg_cell(g, get, D, E)[n] != m[hl]:
                        c['RNG reads of an object pixel (differs in the build)'] += 1
            elif STATE_ORG <= hl < patch.syms['hooks_page_end']:
                c['RNG reads of the hook range (differs in the build)'] += 1
            return
        kind = kinds[pc]
        c[kind] += 1
        if kind == 'new game':                  # the screen was just cleared by both: the build's ULA is the original's
            h.bscr = None                       # (the merge below sees writes by value only: a 0 over a 0 is missed)
        regs = list(sim.registers)
        mem = mem64(sim.memory)
        op = mem[pc]
        stop_at = pc + 3 if op in (0xCD, 0x32) else mem[regs[12]] | mem[regs[12] + 1] << 8
        if collect and len(states) < collect and (c[kind] % 37 == 1 or kind != 'redraw'):
            states.append((kind, regs, mem))
        fl, o, p, t = event(h, mem, regs, stop_at)
        c['hook T (patched minus original)'] += t
        if not fl:
            fl = compare_memory(h, mem, o, p, regs, c)
        if not fl and kind not in NO_COMMIT:        # every other event ends with a commit
            fl = check_sprites(h, o, c)
        if not fl and kind not in NO_COMMIT and screen_every and sum(c[k] for k in set(kinds.values())) % screen_every == 0:
            fl = screen_check(h, o, c) + layer2_check(h, o, c)
            c['screen checks'] += 1
        for k in fl:
            fail('%s: %s' % (kind, k), ('site %04X stop %04X' % (pc, stop_at),))

    def on_frame_end(sim):
        frame[0] += 1
        if progress and frame[0] % 5000 == 0:
            progress(frame[0], c)
    pcs = set(kinds) | {g.rng_read} | interiors | firsts
    n, err = rzx.trace(rzx_path, pcs, on_pc, stop=stop, on_frame_end=on_frame_end)
    c['frames'] = n
    if err:
        fail('replay desynchronised', (err[:80],))
    return (c, dict(ex), states) if collect else (c, dict(ex))


# ---------------------------------------------------------------------------------------------
# Unit tests: edges the recording may not reach, every speed, the pattern pool cycling, the composer alone
# ---------------------------------------------------------------------------------------------

def unit_tests(patch, states):
    g = patch.g
    c = collections.Counter()
    redraw = [s for s in states if s[0] == 'redraw' and s[2][g.bg_op] == 0x1A]
    if not redraw:
        c['no redraw state captured FAIL!'] += 1
        return c
    kind, regs, mem = redraw[-1]
    h = Hooked(patch)
    ps = patch.syms
    pc = regs[24]
    stop_at = pc + 3
    cases = []
    for k in (0, 7, 12, 20, 27, 31):                     # a small girl, older children, teachers, Eric, small objects
        for dx in (-3, -2, 0, 29, 31, 32):
            for dy in (-4, -3, 0, 17, 20, 21):
                for mir in (0, 0x80):
                    cases.append((k, dx, dy, mir))
    for n, (k, dx, dy, mir) in enumerate(cases):
        m = bytearray(mem)
        s = m[g.scroll]
        p = (g.obj0 + k) * 256
        m[p + 1] = (s + dx) & 255
        m[p + 2] = dy & 255
        m[p] = ((m[p] + n) & 0x7F) | mir                 # a new graphic each case: the pool turns over
        h.ns.nr[7] = n % 4                               # entered at each CPU speed
        for v_cut in ((0,) if n % 7 else (0, 5, 32)):
            h.page[ps['v_cut'] - 0x2000] = v_cut
            fl, o, pm, _ = event(h, m, regs, stop_at)
            if not fl:
                fl = compare_memory(h, m, o, pm, regs, collections.Counter())
            if not fl:
                fl = check_sprites(h, o, collections.Counter())
            c['redraw hook, an object at an edge' + (' FAIL!' if fl else ' ok')] += 1
            if fl and c['  example'] < 3:
                c['  example'] += 1
                c['  k=%d dx=%d dy=%d mir=%d cut=%d: %s' % (k, dx, dy, mir, v_cut, fl[:2])] += 1
    nc = 0                                               # the composer alone: a cell under each shown object
    for _, regs2, mem2 in redraw[:6]:
        get = mem2.__getitem__
        s = mem2[g.scroll]
        for k in drawn(g, s):
            p = (g.obj0 + k) * 256
            x, y = mem2[p + 1], mem2[p + 2]
            cell = next(((y + r, x + cc) for r in range(4) for cc in range(3)
                         if 0 <= x + cc - s < 32 and 0 <= y + r < g.rows
                         and compose_cell(g, get, y + r, x + cc, [k]) != bg_cell(g, get, y + r, x + cc)), None)
            if cell is None:
                continue
            D, E = cell
            m = bytearray(mem2)
            r2 = list(regs2)
            r2[6], r2[7] = D, E - s                      # HL = (screen row, screen column)
            r2[12] = (regs2[12] - 2) & 0xFFFF
            m[r2[12]], m[r2[12] + 1] = 0xF0, 0xFF        # return to 0xFFF0
            r2[24] = g.composer
            h.ns.nr[7] = nc % 4
            fl, o, pm, _ = event(h, m, r2, 0xFFF0)
            row, col = D, E - s
            if not fl:
                if [o[scr(row, col, n)] for n in range(8)] != compose_cell(g, o.__getitem__, D, E):
                    fl.append('original cell not composed')
                if [pm[scr(row, col, n)] for n in range(8)] != bg_cell(g, o.__getitem__, D, E):
                    fl.append('patched cell is not the background')
            c['composer hooks, a cell with an object' + (' FAIL!' if fl else ' ok')] += 1
            if fl and c['  example'] < 3:
                c['  example'] += 1
                c['  composer k=%d D=%d E=%d: %s' % (k, D, E, fl[:2])] += 1
            nc += 1
    if not nc:
        c['composer hooks: no cell with an object in the states FAIL!'] += 1
    for k, v in layer2_units(patch, redraw[-1]).items():
        c[k] += v
    for kind2 in ('scroll right', 'scroll left', 'new game'):     # the scroll and new-game hooks at every speed
        st = [s for s in states if s[0] == kind2]
        for i, (_, regs2, mem2) in enumerate(st[:4]):
            h.ns.nr[7] = i % 4
            h.page[ps['v_cut'] - 0x2000] = 3
            op = mem2[regs2[24]]
            stop2 = regs2[24] + 3 if op in (0xCD, 0x32) else mem2[regs2[12]] | mem2[regs2[12] + 1] << 8
            fl, o, pm, _ = event(h, mem2, regs2, stop2)
            if not fl:
                fl = compare_memory(h, mem2, o, pm, regs2, collections.Counter())
            if not fl:
                fl = check_sprites(h, o, collections.Counter())
            vc = h.page[ps['v_cut'] - 0x2000]
            if not fl and kind2 == 'scroll left' and vc != 0:
                fl = ['cut columns not counted down (%d left)' % vc]
            if not fl and kind2 == 'new game' and vc != 32:
                fl = ['cut columns not reset (%d)' % vc]
            c['%s hook%s' % (kind2, ' FAIL!' if fl else ' ok')] += 1
    return c


def layer2_units(patch, state):
    """Layer 2 follows the game's drawing: (1) the composer marks the cell it drew; (2) a message box drawn over the
    school (the game's 0x6AE4 from a play state), then a redraw: Layer 2 shows it by the rules (layer2_check)."""
    g, ps = patch.g, patch.syms
    c = collections.Counter()
    kind, regs, mem = state
    h = Hooked(patch)
    h.page[ps['v_cut'] - 0x2000] = 0
    fl, o, _, _ = event(h, mem, regs, regs[24] + 3)
    fl = fl or layer2_check(h, o, collections.Counter())
    c['layer 2 after a redraw' + (' FAIL!' if fl else ' ok')] += 1
    s = mem[g.scroll]
    for row, col in ((3, 4), (12, 20), (20, 31)):     # (1) the composer alone on cell (row, col)
        r2 = list(regs)
        r2[6], r2[7] = row, col
        r2[12] = (regs[12] - 2) & 0xFFFF
        m = bytearray(o)
        m[r2[12]], m[r2[12] + 1] = 0xF0, 0xFF
        r2[24] = g.composer
        for n in range(8):                              # something else in the cell: the composer changes it
            m[scr(row, col, n)] ^= 0x5A
        fl, o2, _, _ = event(h, m, r2, 0xFFF0)
        i = ps['v_dirty'] - 0x2000 + row * 4 + col // 8
        if not fl and not h.page[i] & (0x80 >> (col & 7)):
            fl = ['cell (%d, %d) not marked' % (row, col)]
        c['layer 2: the composer marks its cell' + (' FAIL!' if fl else ' ok')] += 1
        if fl and c['  layer2 example'] < 2:
            c['  layer2 example'] += 1
            c['  cell (%d, %d): %s' % (row, col, fl[:2])] += 1
    for row, col in ((2, 3), (10, 12), (18, 24)):     # (2) a message box, then a redraw
        r2 = list(regs)
        a = 0x5800 + row * 32 + col
        r2[4], r2[5] = a >> 8, a & 255                 # DE = the top left's attribute address
        r2[6], r2[7] = 0x90, 0x00                       # HL = 24 attributes + 192 pixel bytes (game data)
        r2[12] = (regs[12] - 2) & 0xFFFF
        m = bytearray(o2)
        m[r2[12]], m[r2[12] + 1] = 0xF0, 0xFF
        r2[24] = g.box_site
        fl, ob, _, _ = event(h, m, r2, 0xFFF0)
        if not fl:
            fl, o3, _, _ = event(h, bytes(ob), regs, regs[24] + 3)
        if not fl:
            fl = layer2_check(h, o3, collections.Counter())
        c['layer 2: a message box, then a redraw' + (' FAIL!' if fl else ' ok')] += 1
        if fl and c['  layer2 example'] < 2:
            c['  layer2 example'] += 1
            c['  box at (%d, %d): %s' % (row, col, fl[:2])] += 1
        o2 = o3 if not fl else o2
    s0 = o2[g.scroll]                                    # (2b) a box over ring column 31, then the game erases it
    col = max(0, min(24, ((31 - s0) & 31) - 3))
    for row in (6, 13):
        r2 = list(regs)
        a = 0x5800 + row * 32 + col
        r2[4], r2[5] = a >> 8, a & 255
        r2[6], r2[7] = 0x90, 0x00
        r2[12] = (regs[12] - 2) & 0xFFFF
        m = bytearray(o2)
        m[r2[12]], m[r2[12] + 1] = 0xF0, 0xFF
        r2[24] = g.box_site
        fl, ob, _, _ = event(h, m, r2, 0xFFF0)
        if not fl:
            fl, o3, _, _ = event(h, bytes(ob), regs, regs[24] + 3)
        if not fl:
            m = bytearray(o3)
            for rr in range(row, row + 3):              # the game's dirty flags: the redraw recomposes the box's cells
                for cc in range(col, col + 8):
                    m[0x7F00 + rr * 4 + cc // 8] |= 0x80 >> (cc & 7)
            fl, o4, _, _ = event(h, bytes(m), regs, regs[24] + 3)
            if not fl:
                gone = all([o4[scr(rr, cc, n)] for n in range(8)] == compose_cell(g, o4.__getitem__, rr, (s0 + cc) & 255)
                           for rr in range(row, row + 3) for cc in range(col, col + 8))
                fl = layer2_check(h, o4, collections.Counter()) + ([] if gone else ['the box was not erased'])
                o2 = o4 if not fl else o2
        c['layer 2: a box over ring column 31, erased' + (' FAIL!' if fl else ' ok')] += 1
        if fl and c['  layer2 example'] < 2:
            c['  layer2 example'] += 1
            c['  erased box at (%d, %d): %s' % (row, col, fl[:2])] += 1
    for site, ret, row, col, line in ((g.bcell_site, 0x694B, 4, 9, 0), (g.text_site, 0x6A6E, 7, 17, 4)):   # (3) bubble
        r2 = list(regs)
        a = scr(row, col, line)
        r2[4], r2[5] = a >> 8, a & 255                 # DE = the screen address
        r2[6], r2[7] = 0x90, 0x40                       # HL = source bytes (game data)
        r2[12] = (regs[12] - 2) & 0xFFFF
        m = bytearray(o2)
        m[r2[12]], m[r2[12] + 1] = 0xF0, 0xFF
        r2[24] = site
        fl, ob, _, _ = event(h, m, r2, ret)
        if not fl:
            fl, o3, _, _ = event(h, bytes(ob), regs, regs[24] + 3)
        if not fl:
            fl = layer2_check(h, o3, collections.Counter())
        c['layer 2: a bubble %s, then a redraw' % ('cell' if site == g.bcell_site else 'text chunk') + (' FAIL!' if fl else ' ok')] += 1
        if fl and c['  layer2 example'] < 2:
            c['  layer2 example'] += 1
            c['  bubble at (%d, %d): %s' % (row, col, fl[:2])] += 1
        o2 = o3 if not fl else o2
    return c


def _broken(patch, sym, new):
    import copy
    q = copy.copy(patch)
    a = patch.syms[sym] - 0x2000
    page = bytearray(patch.page)
    page[a:a + len(new)] = new
    q.page = bytes(page)
    return q


def negative_patches(patch):
    import copy
    no_fin = copy.copy(patch)
    no_fin.sites = [s for s in patch.sites if s[0] != patch.g.fin_site]
    return [('R one off in the background fill', _broken(patch, 'neg_bg', b'\x00\x00')),
            ('hook leaves the CPU at 28 MHz', _broken(patch, 'neg_spd', b'\x00\x00\x00')),
            ('commit skipped', _broken(patch, 'neg_skip', b'\x00\x00\x00')),
            ('sprites one row low', _broken(patch, 'neg_y', b'\xC6\x09')),
            ('hidden objects left shown', _broken(patch, 'neg_hide', b'\x00\x00\x00\x00')),
            ('patterns never redrawn', _broken(patch, 'neg_cache', b'\xC9')),
            ('frame copy skipped', _broken(patch, 'neg_copy', b'\x00\x00\x00\x00')),
            ('R one off in the composer hook', _broken(patch, 'neg_fr', b'\xC6\x23')),
            ('composed cell not marked for Layer 2', _broken(patch, 'neg_mark', b'\x00')),
            ('Layer 2 cells never redrawn', _broken(patch, 'neg_upd', b'\x00\x00\x00')),
            ('message box not marked for Layer 2', _broken(patch, 'neg_box', b'\x00\x00\x00')),
            ('bubble cells not marked for Layer 2', _broken(patch, 'neg_text', b'\x00\x00\x00')),
            ('composer hooks leave the CPU at 28 MHz', _broken(patch, 'neg_fs', b'\x00\x00\x00')),
            ('moved objects not placed again', _broken(patch, 'neg_same', b'\x18')),
            ('changed records skipped', _broken(patch, 'neg_rec', b'\x18')),
            ('background not stored', _broken(patch, 'neg_fin', b'\x00')),
            ('composer hook not applied (objects stay in the ULA)', no_fin)]


# ---------------------------------------------------------------------------------------------
# Build and auto
# ---------------------------------------------------------------------------------------------

def build(z80, out, name, say=print, patch=None):
    from . import z80tonex as zt
    from .nextboot import check
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    conv = zt.convert(z80, plain, PLAIN_TAIL, True, quiet=True, keep_printer_buffer=True)
    bad = check(plain, z80, None, (conv[1], conv[1] + len(conv[2])))
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = patch or make_patch(z80)
    spr = os.path.join(out, name + '_sprites.nex')
    conv = zt.convert(z80, spr, None, True, quiet=True, patch=patch)
    bad2 = check(spr, z80, patch, (conv[1], conv[1] + len(conv[2])))
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    say('Painting  : %s; %d characters (palette banks); graphics no painted picture covers: %s' % (
        ', '.join('%s %s' % (n, m[:8]) for n, m in sorted(patch.painting.md5s().items())), len(patch.chars),
        ' '.join(str(gr) for gr in patch.unpainted) or 'none'))
    scrf = os.path.join(os.path.dirname(os.path.abspath(z80)), LOADING[0])
    if os.path.exists(scrf):                    # the tape's loading screen (the TAP's first block)
        data = open(scrf, 'rb').read()
        if hashlib.md5(data).hexdigest() != LOADING[1]:
            raise ValueError('%s is not the original tape\'s loading screen' % scrf)
        from .enginekit import loading_nex     # the shared pool
        ld = os.path.join(out, name + '_sprites_loading.nex')
        open(ld, 'wb').write(loading_nex(open(spr, 'rb').read(), data))
        say('Loading   : %s  %s  (the tape\'s loading screen, 6912 bytes)' % (os.path.basename(ld), md5(ld)))
    return not bad and not bad2, patch


def make_patch(z80):
    """The build's patch: the owner's painted look, read from painting_folder(z80)."""
    return BtsPatch(Painting(painting_folder(z80)))


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : back_to_skool (background-only cells, objects as 4-bit sprites at the redraw, scroll steps, new game)')
    ok, patch = build(z80, out, name, say, make_patch(z80))
    rzxs = list(a.rzx or [])
    if not rzxs:
        say('Verify    : no recording given: build only')
    for r in rzxs:
        c, ex, states = verify(patch, r, stop=getattr(a, 'quick', None), collect=40)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['redraw'] or not c['sprites checked']:
            fails['no redraw reached: nothing verified'] = 1
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
        quick = min(getattr(a, 'quick', None) or 2500, 2500)
        missed = []
        for nm, q in negative_patches(patch):
            cq = verify(q, r, stop=quick, screen_every=5)[0]
            if not any(k.endswith('!') for k in cq) and not any(k.endswith('FAIL!') for k in unit_tests(q, states)):
                missed.append(nm)
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        runchecks.negatives(runchecks.RUN, {nm: nm not in missed for nm, _q in negative_patches(patch)},
                            name='negative controls (%s)' % os.path.basename(r))
        say('Units     : %s; negative controls: %d of %d caught' % (
            ', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if not k.startswith('  ')),
            len(negative_patches(patch)) - len(missed), len(negative_patches(patch))))
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d redraws, %d + %d scroll calls, %d new games, %d message boxes, %d sprites '
            'checked, %d screen checks (%d cells, %d Layer 2 cells), %d screen bytes with an object left out, RNG reads '
            'of an object pixel %d of %d, of the hook range %d -> %s' % (
                os.path.basename(r), c['frames'], c['redraw'], c['scroll left'], c['scroll right'], c['new game'],
                c['message box'], c['sprites checked'], c['screen checks'], c['screen cells compared'],
                c['layer 2 cells checked'],
                c['screen bytes with an object left out'],
                c['RNG reads of an object pixel (differs in the build)'], c['RNG reads of the screen'],
                c['RNG reads of the hook range (differs in the build)'],
                'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:220]))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
