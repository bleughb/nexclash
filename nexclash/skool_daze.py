"""Skool Daze (Microsphere, 1985, 48K) - engine 'skool_daze', the Skool engine: every character a hardware sprite.

Game facts (games/skool_daze.md): one routine composes every play-area cell (0x610B): the background tile into a
scratch (0x7F01), then each of the 21 characters that covers the cell, (cell OR graphic) AND mask, then the scratch
to the screen. Characters are 24 x 32 (3 x 4 tiles) from their buffers (page 152 + k: +0x60 state, +0x61 y,
+0x62 x); the skool column at screen column 0 is LEFTCOL (0x7F00). The dirty-cell refresh 0x6992 redraws changed
cells; the scroll steps 0x6000 / 0x609B move the view one column. At the return of each of them the screen holds
exactly background + characters as their buffers say (work/model.py over the whole recording).
Build: the composer's last loop (scratch -> screen, 0x6177) becomes a hook that writes the background tile with
every register and the scratch as the original leaves them, so the ULA keeps the background;
the six CALL / JP sites of the refresh and the scroll steps go through hooks (asm/skool_hooks.inc) that run the
game's routine and then show each character as four 16 x 16 4-bit sprites (lines index 1, body index 2) in a
palette bank of its own. Every game address is in the profile's "skool" table (Back to Skool: a second profile).
"""
import collections
import hashlib
import json
import os

from . import enginekit
from .hooklib import CMP_R

RECORD = 'skool_daze'
PAGE = 24                       # hook page: MMU slot 1 (bank 12, first half) for the whole game
LAYER_ORG = 0x3000              # the painted school's code in the hook page
SCHCOLS = 6                     # painted school columns a store page
SLOT3 = 11                      # the 48K page at 0x6000; the frame table is page 25, frames from page 26
HOOK_ORG = 0x386E
CMP = CMP_R
_HERE = os.path.dirname(os.path.abspath(__file__))


def load_profile():
    return enginekit.load_profile(RECORD)


def _profile_path():
    return os.path.join(_HERE, '..', 'docs', 'profiles', RECORD + '.json')


def is_skool_daze(snap):
    try:
        return enginekit.signature_matches(snap, load_profile(), '48K')
    except FileNotFoundError:
        return False


class Game:
    """The profile's game table, as attributes."""

    def __init__(self, prof):
        t = prof['skool']
        for k, v in t.items():
            setattr(self, k, v)
        self.refresh_sites = tuple(t['refresh_sites'])
        self.teachers = tuple(t['teachers'])


# ---------------------------------------------------------------------------------------------
# The model: background cells, characters, patterns
# ---------------------------------------------------------------------------------------------

def scr(row, col, n=0):
    return 0x4000 + ((row & 0x18) << 8) + ((row & 7) << 5) + col + (n << 8)


def bg_cell(g, get, D, E):
    H = 0x80 + 8 * ((E & 0x60) >> 5)
    L = get(D * 256 + E)
    return [get((H + n) * 256 + L) for n in range(8)]


def gfx_page(g, k):
    return g.gfx_teachers if g.teachers[0] <= g.char0 + k < g.teachers[1] else g.gfx_boys


def compose_cell(g, get, D, E, chars=None):
    b = bg_cell(g, get, D, E)
    for k in range(g.nchar) if chars is None else chars:
        p = (g.char0 + k) * 256
        x, y = get(p + 0x62), get(p + 0x61)
        if not (x <= E < x + 3 and y <= D < y + 4):
            continue
        tid = get((g.ttab + (E - x) * 4 + (D - y)) * 256 + get(p + 0x60))
        if not tid:
            continue
        G = gfx_page(g, k)
        for n in range(8):
            b[n] = (b[n] | get((G + 2 * n) * 256 + tid)) & get((G + 2 * n + 1) * 256 + tid)
    return b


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


def char_pixels(g, get, k, state):
    return frame_pixels(get, g.ttab, gfx_page(g, k), state)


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


def patterns(g, get, k, state):
    return frame_patterns(char_pixels(g, get, k, state))


def painted_pattern(get, ttab, gfx, state, painting, pal=None):
    """The four 4-bit patterns of a frame from the owner's painting: his pose for the frame's picture (frame_key, a
    mirrored frame his pose mirrored), indices into the palette of the pose's character (or pal, the drawing
    character's: the verifier passes it). A frame no painted picture covers (a state the game never shows in the
    recordings) keeps the game's shape: ink and edge index 1 (black, first in every palette), paper index 2.
    -> (512 bytes, painted?)"""
    from . import skool_paint as sp
    px = frame_pixels(get, ttab, gfx, state)
    key, mirrored = frame_key(px)
    pose = painting.poses.get(key) if painting else None
    if pose is None:
        return frame_patterns([[0 if v == 0 else 2 if v == 2 else 1 for v in row] for row in px]), False
    return sp.pose_patterns(sp.pose_grid(pose, mirrored), pal or painting.palettes[pose.character]), True


def frame_store(g, get, painting=None):
    """-> (table: 1024 bytes, set x 512 + 2 x state -> 16-bit frame; frames: 512 bytes each, frame 0 blank; frames
    a painted picture covers). Every state of both graphic sets is made, used or not; identical patterns share a frame."""
    frames, index, table = [bytes(512)], {bytes(512): 0}, bytearray(1024)
    painted = 0
    for s, gfx in enumerate((g.gfx_boys, g.gfx_teachers)):
        for st in range(256):
            if painting:
                pat, ok = painted_pattern(get, g.ttab, gfx, st, painting)
                painted += ok
            else:
                pat = frame_patterns(frame_pixels(get, g.ttab, gfx, st))
            if pat not in index:
                index[pat] = len(frames)
                frames.append(pat)
            table[s * 512 + 2 * st:s * 512 + 2 * st + 2] = index[pat].to_bytes(2, 'little')
    if len(frames) > 16 * (REFPAGE - FRPAGE):
        raise ValueError('%d frames: more than the store pages hold' % len(frames))
    return bytes(table), frames, painted


def frame_key(px):
    """Content key of one frame (the 24 x 32 picture its 12 tiles' pixel and mask bytes make: lines, body,
    clear), canonical over left-right mirroring -> (key, mirrored). The same picture in another game of the
    family (Back to Skool, which mirrors frames at run time) gets the same key, and a mirrored frame finds the
    paint of its twin, mirrored (mirrored = True: column c of this frame is column 23 - c of the keyed one)."""
    flat = bytes(v for row in px for v in row)
    mir = bytes(v for row in px for v in reversed(row))
    a, b = hashlib.md5(flat).hexdigest()[:16], hashlib.md5(mir).hexdigest()[:16]
    return (a, False) if a <= b else (b, True)


# ---------------------------------------------------------------------------------------------
# Colours: one palette bank per kind of character; index 1 = lines, index 2 = body
# ---------------------------------------------------------------------------------------------

def load_colours():
    prof = load_profile()
    return prof.get('colours') or {}


def kind_of(prof, k):
    for name, ks in prof['kinds'].items():
        if k in ks:
            return name
    raise ValueError('character %d has no kind in the profile' % k)


def palette_and_banks(prof, colours=None):
    """-> (256-byte sprite palette: bank b = kind b, index 1 ink, 2 paper, 3 the mask edge (black); per-character
    palette offset << 4)."""
    colours = colours if colours is not None else load_colours()
    kinds = list(prof['kinds'])
    pal = bytearray(256)
    for b, name in enumerate(kinds):
        c = colours[name]
        pal[16 * b + 1] = int(c['ink'], 16)
        pal[16 * b + 2] = int(c['paper'], 16)
        pal[16 * b + 3] = int(c.get('edge', '00'), 16)
    g = Game(prof)
    banks = bytes(kinds.index(kind_of(prof, k)) << 4 for k in range(g.nchar))
    return bytes(pal), banks


# ---------------------------------------------------------------------------------------------
# The owner's painting (inputs beside the snapshot; names in the profile's "painting")
# ---------------------------------------------------------------------------------------------

FRPAGE, REFPAGE, SCHPAGE, L2PAGE = 26, 52, 56, 72


class Painting:
    """The painted look: poses and palettes from the painted sheets, the painted school, REF. folder = where the
    files are (the reference folder beside the snapshot)."""

    def __init__(self, folder, prof=None):
        from . import skool_paint as sp
        prof = prof or load_profile()
        t = prof['painting']
        path = lambda n: os.path.join(folder, n)
        for n in [x for pair in t['sheets'] for x in pair] + [t['school'], t['reference'][0], t['reference'][1]]:
            if not os.path.exists(path(n)):
                raise FileNotFoundError('painting input %s not found in %s' % (n, folder))
        self.folder, self.files = folder, t
        self.poses = sp.read_poses([(path(a), path(b)) for a, b in t['sheets']])
        self.palettes = sp.palettes(self.poses)
        kinds = list(prof['kinds'])
        missing = [k for k in kinds if k not in self.palettes]
        if missing:
            raise ValueError('no painted pictures for %s' % ', '.join(missing))
        self.school_cols, self.school_index = sp.school_palette(path(t['school']))
        self.transp = sp.free_transparent(self.school_cols + [c for v in self.palettes.values() for c in v])
        self.school = sp.school_columns(path(t['school']), self.school_index)

    def md5s(self):
        import hashlib
        t = self.files
        names = [x for pair in t['sheets'] for x in pair] + [t['school']] + list(t['reference'])
        return {n: hashlib.md5(open(os.path.join(self.folder, n), 'rb').read()).hexdigest() for n in names}

    def sprite_palette(self, prof):
        """512 bytes: bank b (kind b) entries 16 b + 1.. = the kind's colours (9-bit pairs); per-character offsets."""
        from . import skool_paint as sp
        kinds = list(prof['kinds'])
        pal = bytearray(512)
        for b, name in enumerate(kinds):
            for i, c in enumerate(self.palettes[name]):
                pal[2 * (16 * b + 1 + i):2 * (16 * b + 1 + i) + 2] = bytes(sp.nine_bit(c))
        g = Game(prof)
        return bytes(pal), bytes(kinds.index(kind_of(prof, k)) << 4 for k in range(g.nchar))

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
        ref = sp.reference_cells(os.path.join(self.folder, t['reference'][0]), os.path.join(self.folder, t['reference'][1]),
                                 lambda r, c: bg_cell(g, get, g.row0 + r, c))
        out = bytearray(4 * 8192)
        for (r, c), (lines, a) in ref.items():
            i = r * g.mapw + c
            out[16 * i:16 * i + 9] = lines + bytes([a])
        return bytes(out), ref


# ---------------------------------------------------------------------------------------------
# The patch
# ---------------------------------------------------------------------------------------------

class SkoolPatch:
    name = 'Skool Daze characters -> hardware sprites (background-only cells, hooks in a slot-1 RAM page)'

    def __init__(self, prof=None, page_code=None, colours=None, painting=None):
        from .build import rom48
        self.prof = prof or load_profile()
        self.g = g = Game(self.prof)
        h = self.prof['hooks']
        self.syms = s = {k: int(v, 16) for k, v in h['syms'].items()}
        code = page_code or bytes.fromhex(h['page'])
        if HOOK_ORG + len(code) > 0x3D00:
            raise ValueError('hook page code reaches 0x3D00 (DivMMC automap range)')
        rom = rom48()
        if any(b != 0xFF for b in rom[HOOK_ORG:HOOK_ORG + len(code)]):
            raise ValueError('hook range is not free ($FF) in the 48K ROM')
        self.painting = painting
        if painting is None:
            raise ValueError('the Skool Daze build needs the owner\'s painting (Painting(folder))')
        pal, banks = painting.sprite_palette(self.prof)
        layer = bytes.fromhex(h['layer'])
        page = bytearray(rom[0x2000:0x4000])        # ROM bytes outside the hook code stay (the RNG walk reads them)
        page[HOOK_ORG - 0x2000:HOOK_ORG - 0x2000 + len(code)] = code
        page[LAYER_ORG - 0x2000:LAYER_ORG - 0x2000 + len(layer)] = layer
        if LAYER_ORG + len(layer) > HOOK_ORG:
            raise ValueError('layer code reaches the hooks')
        o = s['v_pal'] - 0x2000
        page[o:o + g.nchar] = banks
        self.page = bytes(page)
        setup = bytearray.fromhex(h['setup'])
        o = s['palette'] - 0xD000
        setup[o:o + 512] = pal
        o = s['l2pal'] - 0xD000
        setup[o:o + 512] = painting.layer2_palette()
        if painting.transp[0] != 0xE3:
            raise ValueError('the paintings use the see-through colour 0xE3: change TRANSP in the hooks')
        self.stub_extra = bytes(setup)
        self.setup_call = 0xD000
        self.hook_page_data = b''
        self.uses_printer_buffer = False
        self.keep_printer_buffer = True         # the RNG reads 0x5B4C before writing it (auto's ROM path check)
        self.tail_addr = TAIL_ADDR
        self.max_tail = 128
        self.slot1 = (PAGE, s['regs'])
        self.altrom = (0x2000, 0x2000)              # Sinclair's ROM in slot 0; slot 1 is the RAM page
        self.ram_slot1_after_alt = True
        call = lambda op, sym: bytes([op]) + s[sym].to_bytes(2, 'little')
        self.sites = [(g.final_loop, b'\x06\x08\x11', call(0xC3, 'e_fin'))]
        for a, op in zip(g.refresh_sites, g.refresh_ops):    # CALL or JP REFRESH, kept CALL or JP
            self.sites.append((a, bytes([op]) + g.refresh.to_bytes(2, 'little'), call(op, 'e_ref')))
        self.sites.append((g.scroll_r_site, bytes([0xCD]) + g.scroll_r.to_bytes(2, 'little'), call(0xCD, 'e_sr')))
        self.sites.append((g.scroll_l_site, bytes([0xCD]) + g.scroll_l.to_bytes(2, 'little'), call(0xCD, 'e_sl')))
        self.extra_banks = {}

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Skool Daze patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        get = lambda a: ram[a - 0x4000]
        sig = self.prof['signature']
        sa = int(sig['addr'])
        if bytes(ram[sa - 0x4000:sa - 0x4000 + len(sig['bytes']) // 2]).hex() != sig['bytes']:
            raise ValueError('not the original Skool Daze code (signature at %d)' % sa)
        for a, old, new in self.sites:
            cur = bytes(ram[a - 0x4000:a - 0x4000 + len(old)])
            if cur != old:
                raise ValueError('unexpected code at %04X (%s, expected %s)' % (a, cur.hex(), old.hex()))
        for a, old, new in self.sites:
            ram[a - 0x4000:a - 0x4000 + len(new)] = new
        self.table, self.frames, self.painted_frames = frame_store(self.g, get, self.painting)
        self.ref, self.refcells = self.painting.reference(self.g, get)
        self.store_banks()
        snap.banks[5] = bytes(ram[0:16384])
        snap.banks[2] = bytes(ram[16384:32768])
        snap.banks[0] = bytes(ram[32768:49152])

    def store_banks(self):
        """Pages: 24 hooks, 25 frame table, 26.. frames, REFPAGE.. REF (4), SCHPAGE.. the painted school (16)."""
        pages = {PAGE: self.page, PAGE + 1: self.table + bytes(8192 - len(self.table))}
        data = b''.join(self.frames)
        for i in range(0, len(data), 8192):
            pages[FRPAGE + i // 8192] = data[i:i + 8192].ljust(8192, b'\0')
        for i in range(4):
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


TAIL_ADDR = 0x5E58              # never read in the whole recording, the RNG walk included (work/rngwalk.py: 0x5E51-0x5ECC)


# ---------------------------------------------------------------------------------------------
# Next-side state (sprite attributes, pattern RAM, NextRegs) seen by the hook simulator
# ---------------------------------------------------------------------------------------------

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
        from .dizzy6 import _rw_simulator
        _SIM.append(_rw_simulator())
    return _SIM[0]


def expected_sprites(g, get, v_cut, banks):
    """{sprite: None (hidden) or (X, Y, palette offset, True, 128 pattern bytes)} the commit must leave."""
    out = {}
    for k in range(g.nchar):
        p = (g.char0 + k) * 256
        dx = (get(p + 0x62) - get(g.leftcol) + 2) & 255
        dy = (get(p + 0x61) - (g.row0 - 3)) & 255
        if v_cut >= 32 or dx >= 34 or dy >= 24:
            for j in range(4):
                out[4 * k + j] = None
            continue
        pats = patterns(g, get, k, get(p + 0x60))
        X, Y = dx * 8 + 16, dy * 8 + 8
        for j in range(4):
            out[4 * k + j] = (X + 16 * (j & 1), Y + 16 * (j >> 1), banks[k], True, pats[128 * j:128 * j + 128])
    return out


class Hooked:
    """The patched machine's persistent side: the hook page (RAM at 0x2000-0x3FFF), the alt ROM below it, the
    patched site bytes, the Next state."""

    def __init__(self, patch):
        from .build import rom48
        self.patch = patch
        self.page = bytearray(patch.page)
        self.rom = rom48()[:0x2000]
        self.psite = {a + i: v for a, old, new in patch.sites for i, v in enumerate(new)}
        self.ns = NextState()
        self.pages = {}                         # Next 8K pages the build adds (the hook page, the frame store)
        for bank, data in patch.extra_banks.items():
            self.pages[2 * bank], self.pages[2 * bank + 1] = data[:8192], data[8192:]
        self.mmu3 = SLOT3

    def mmu(self, mem):
        """NextReg handler for the patched simulator: MMU slot 3 (0x6000-0x7FFF) shows the page written."""
        def nr(reg, val):
            self.ns.nextreg(reg, val)
            if reg == 0x53:
                if self.mmu3 == SLOT3 and val != SLOT3:
                    self.game3 = bytes(mem[0x6000:0x8000])
                if val == SLOT3:
                    if self.mmu3 != SLOT3:
                        mem[0x6000:0x8000] = self.game3
                elif val in self.pages:
                    mem[0x6000:0x8000] = self.pages[val]
                else:
                    raise ValueError('MMU 3 set to page %d, not one of the build' % val)
                self.mmu3 = val
        return nr

    def memory(self, mem):
        m = bytearray(mem)
        m[0:0x2000] = self.rom
        m[0x2000:0x4000] = self.page
        for a, v in self.psite.items():
            m[a] = v
        return m


def event(h, mem, regs, stop, tag='o'):
    """Original and patched code from the same state (mem: 64K of the original, regs) to `stop`.
    -> (failures, original memory after, patched memory after, patched T minus original T)."""
    from .simpool import machine
    from .z80n import install
    Sim = _sim()
    fl = []
    o = bytearray(mem)
    so = machine(Sim, o, list(regs), 'sd-o')
    if not _run(so, stop):
        return ['original did not reach %04X' % stop], o, o, 0
    p = h.memory(mem)
    sp = machine(Sim, p, list(regs), 'sd-p')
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
        reached = _run(sp, stop, check=check)
    except Exception as x:                      # a broken hook running away (a negative control)
        return ['hook crashed: %s' % str(x)[:80]], o, p, 0
    if not reached:
        return ['hook did not reach %04X' % stop], o, p, 0
    for i in CMP:
        if so.registers[i] != sp.registers[i]:
            fl.append('register %d: original %02X, patched %02X' % (i, so.registers[i], sp.registers[i]))
    if h.ns.nr.get(7, 0) != speed:
        fl.append('speed not restored: entered at %d, left at %d' % (speed, h.ns.nr.get(7, 0)))
    if h.mmu3 != SLOT3:
        fl.append('MMU slot 3 left at page %d' % h.mmu3)
    if sp0 - low[0] > 40:
        fl.append('hook stack %d bytes deep' % (sp0 - low[0]))
    if p[0:0x2000] != h.rom:
        fl.append('hook wrote the ROM')
    ps = h.patch.syms
    if p[0x2000:ps['hooks_end']] != h.page[:ps['hooks_end'] - 0x2000]:
        fl.append('hook code or ROM bytes in the page changed')
    h.page[:] = p[0x2000:0x4000]
    return fl, o, p, sp.registers[25] - so.registers[25]


def compare_memory(h, mem, o, p, regs, c):
    """Game memory after both runs: equal, except the composer's scratch, the dead stack and screen bytes where
    the patch left a character out of a composed cell. -> failures."""
    g = h.patch.g
    fl = []
    sp0 = regs[12]
    get = o.__getitem__
    scratch = range(g.scratch[0], g.scratch[0] + g.scratch[1])
    psite = h.psite
    for base in range(0x4000, 0x10000, 256):
        if o[base:base + 256] == p[base:base + 256]:
            continue
        for a in range(base, base + 256):
            vo, vp = o[a], p[a]
            if vo == vp or a in psite:
                continue
            if a in scratch:
                continue
            if sp0 - 48 <= a < sp0:
                continue
            if a < 0x5800:
                rel = a - 0x4000
                row = ((rel >> 8) & 0x18) | ((rel >> 5) & 7)
                col, n = rel & 31, (rel >> 8) & 7
                if row < g.rows:
                    D, E = g.row0 + row, get(g.leftcol) + col
                    if vo == compose_cell(g, get, D, E)[n] and vp == bg_cell(g, get, D, E)[n]:
                        c['screen bytes with a character left out'] += 1
                        continue
            fl.append('memory %04X: original %02X, patched %02X' % (a, vo, vp))
            if len(fl) > 3:
                return fl
    return fl


def check_sprites(h, mem, c):
    g = h.patch.g
    get = mem.__getitem__
    ps = h.patch.syms
    v_cut = h.page[ps['v_cut'] - 0x2000]
    banks = bytes(h.page[ps['v_pal'] - 0x2000:ps['v_pal'] - 0x2000 + g.nchar])
    want = expected_sprites(g, get, v_cut, banks)
    fl = []
    for i, w in want.items():
        got = h.ns.sprite(i)
        if w is None:
            if got is not None:
                fl.append('sprite %d shown, character hidden' % i)
        elif got is None:
            fl.append('sprite %d hidden, character shown' % i)
        elif tuple(got[:4]) != tuple(w[:4]) or got[4] != w[4]:
            fl.append('sprite %d: %s, expected %s%s' % (i, got[:4], w[:4], '' if got[4] == w[4] else ' (pattern)'))
        else:
            c['sprites checked'] += 1
        if len(fl) > 3:
            break
    for i in range(4 * g.nchar, 128):
        if h.ns.visible(i):
            fl.append('sprite %d shown (past the characters)' % i)
            break
    if v_cut < 32 and h.ns.clip != [v_cut * 8, 255, 0, h.patch.prof['skool']['clip_y2']]:
        fl.append('clip window %s with %d cut columns' % (h.ns.clip, v_cut))
    return fl


def screen_check(h, mem, c):
    """End to end: the original's screen = background model + the sprite layer the Next state shows, in every
    play-area cell the composer drew (cells it did not draw - speech bubbles, text - are counted)."""
    g = h.patch.g
    get = mem.__getitem__
    W, H = 256, 8 * g.rows
    lay = [bytearray(W) for _ in range(H)]
    for i in range(4 * g.nchar):
        s = h.ns.sprite(i)
        if s is None:
            continue
        X, Y, _, _, pat = s
        for yy in range(16):
            y = Y - 32 + yy
            if not 0 <= y < H:
                continue
            for xx in range(16):
                x = X - 32 + xx
                if 0 <= x < W and x >= h.ns.clip[0]:
                    b = pat[yy * 8 + (xx >> 1)]
                    v = b >> 4 if not xx & 1 else b & 15
                    if v:
                        lay[y][x] = v
    left = get(g.leftcol)
    bad = 0
    for row in range(g.rows):
        for col in range(32):
            D, E = g.row0 + row, left + col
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
# Verify: the C replay of the original; an event at every site
# ---------------------------------------------------------------------------------------------

def verify(patch, rzx_path, stop=None, collect=0, progress=None, screen_every=50):
    from . import rzx
    g = patch.g
    c = collections.Counter()
    ex = collections.defaultdict(list)
    h = Hooked(patch)
    kinds = {a: 'refresh' for a in g.refresh_sites}
    kinds[g.scroll_r_site] = 'scroll right'
    kinds[g.scroll_l_site] = 'scroll left'
    states = []
    frame = [0]

    def fail(k, info=()):
        c[k + '!'] += 1
        if len(ex[k]) < 5:
            ex[k].append((frame[0],) + tuple(info))

    def on_pc(pc, sim):
        if pc == g.rng_read:
            hl = sim.registers[6] * 256 + sim.registers[7]
            if 0x4000 <= hl < 0x5800:
                c['RNG reads of the screen'] += 1
                rel = hl - 0x4000
                row = ((rel >> 8) & 0x18) | ((rel >> 5) & 7)
                if row < g.rows:
                    m = sim.memory
                    get = m.__getitem__
                    D, E, n = g.row0 + row, get(g.leftcol) + (rel & 31), (rel >> 8) & 7
                    if bg_cell(g, get, D, E)[n] != m[hl]:
                        c['RNG reads of a character pixel (differs in the build)'] += 1
            return
        kind = kinds[pc]
        c[kind] += 1
        regs = list(sim.registers)
        mem = bytes(sim.memory)
        op = mem[pc]
        stop_at = pc + 3 if op == 0xCD else mem[regs[12]] | mem[regs[12] + 1] << 8
        if collect and len(states) < collect and c[kind] % 37 == 1:
            states.append((kind, regs, mem))
        fl, o, p, t = event(h, mem, regs, stop_at)
        c['hook T (patched minus original)'] += t
        if not fl:
            fl = compare_memory(h, mem, o, p, regs, c)
        if not fl:
            fl = check_sprites(h, o, c)
        if not fl and screen_every and (c['refresh'] + c['scroll right'] + c['scroll left']) % screen_every == 0:
            fl = screen_check(h, o, c)
            c['screen checks'] += 1
        for k in fl:
            fail('%s: %s' % (kind, k), ('site %04X stop %04X' % (pc, stop_at),))

    def on_frame_end(sim):
        frame[0] += 1
        if progress and frame[0] % 5000 == 0:
            progress(frame[0], c)
    pcs = set(kinds) | {g.rng_read}
    n, err = rzx.trace(rzx_path, pcs, on_pc, stop=stop, on_frame_end=on_frame_end)
    c['frames'] = n
    if err:
        fail('replay desynchronised', (err[:80],))
    return (c, dict(ex), states) if collect else (c, dict(ex))


# ---------------------------------------------------------------------------------------------
# Unit tests: edges the recording may not reach, every speed, the pattern pool cycling
# ---------------------------------------------------------------------------------------------

def unit_tests(patch, states):
    g = patch.g
    c = collections.Counter()
    refresh = [s for s in states if s[0] == 'refresh']
    if not refresh:
        c['no refresh state captured FAIL!'] += 1
        return c
    kind, regs, mem = refresh[0]
    h = Hooked(patch)
    ps = patch.syms
    pc = regs[24]
    stop_at = pc + 3 if mem[pc] == 0xCD else mem[regs[12]] | mem[regs[12] + 1] << 8
    cases = []
    left = mem[g.leftcol]
    for k in (0, 11, 15, g.nchar - 1):                   # a little boy, a teacher, a big boy, Eric
        for dx in (-3, -2, 0, 29, 31, 32):
            for dy in (-4, -3, 0, 17, 20, 21):
                cases.append((k, dx, dy))
    for n, (k, dx, dy) in enumerate(cases):
        m = bytearray(mem)
        p = (g.char0 + k) * 256
        m[p + 0x62] = (left + dx) & 255
        m[p + 0x61] = (g.row0 + dy) & 255
        m[p + 0x60] = (m[p + 0x60] + n) & 255            # a new state each case: the pool turns over
        h.ns.nr[7] = n % 4                               # entered at each CPU speed
        for v_cut in ((0,) if n % 7 else (0, 5, 32)):
            h.page[ps['v_cut'] - 0x2000] = v_cut
            fl, o, pm, _ = event(h, m, regs, stop_at)
            if not fl:
                fl = compare_memory(h, m, o, pm, regs, collections.Counter())
            if not fl:
                fl = check_sprites(h, o, collections.Counter())
            key = 'refresh hook, character at an edge' + (' FAIL!' if fl else ' ok')
            c[key] += 1
            if fl and c['  example'] < 3:
                c['  example'] += 1
                c['  k=%d dx=%d dy=%d cut=%d: %s' % (k, dx, dy, v_cut, fl[:2])] += 1
    nc = 0                                               # the composer itself: a cell under each visible
    for _, regs2, mem2 in refresh[:6]:                   # character, patched (background) against original
        get = mem2.__getitem__
        left = mem2[g.leftcol]
        for k in range(g.nchar):
            p = (g.char0 + k) * 256
            x, y = mem2[p + 0x62], mem2[p + 0x61]
            cell = next(((y + r, x + c) for r in range(4) for c in range(3)
                         if left <= x + c < left + 32 and g.row0 <= y + r < g.row0 + g.rows
                         and sd_cell_has(g, get, y + r, x + c, k)), None)
            if cell is None:
                continue
            D, E = cell
            m = bytearray(mem2)
            r2 = list(regs2)
            r2[4], r2[5] = D, E
            r2[12] = (regs2[12] - 2) & 0xFFFF
            m[r2[12]], m[r2[12] + 1] = 0xF0, 0xFF                # return to 0xFFF0
            r2[24] = g.composer
            h.ns.nr[7] = nc % 4
            fl, o, pm, _ = event(h, m, r2, 0xFFF0)
            row, col = D - g.row0, E - left
            if not fl:
                if [o[scr(row, col, n)] for n in range(8)] != compose_cell(g, o.__getitem__, D, E):
                    fl.append('original cell not composed')
                if [pm[scr(row, col, n)] for n in range(8)] != bg_cell(g, o.__getitem__, D, E):
                    fl.append('patched cell is not the background')
            c['composer hook, a cell with a character' + (' FAIL!' if fl else ' ok')] += 1
            if fl and c['  example'] < 3:
                c['  example'] += 1
                c['  composer k=%d D=%d E=%d: %s' % (k, D, E, fl[:2])] += 1
            nc += 1
    if not nc:
        c['composer hook: no cell with a character in the states FAIL!'] += 1
    for kind2 in ('scroll right', 'scroll left'):            # the scroll hooks at every speed
        st = [s for s in states if s[0] == kind2]
        for i, (_, regs2, mem2) in enumerate(st[:4]):
            h.ns.nr[7] = i % 4
            h.page[ps['v_cut'] - 0x2000] = 3
            fl, o, pm, _ = event(h, mem2, regs2, regs2[24] + 3)
            if not fl:
                fl = compare_memory(h, mem2, o, pm, regs2, collections.Counter())
            if not fl:
                fl = check_sprites(h, o, collections.Counter())
            if kind2 == 'scroll left' and not fl and h.page[ps['v_cut'] - 0x2000] != 2:
                fl = ['cut columns not counted down']
            c['%s hook%s' % (kind2, ' FAIL!' if fl else ' ok')] += 1
    return c


def sd_cell_has(g, get, D, E, k):
    """True when character k changes cell (D, E): its picture is not all clear there."""
    return compose_cell(g, get, D, E, [k]) != bg_cell(g, get, D, E)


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
    no_fin.sites = [s for s in patch.sites if s[0] != patch.g.final_loop]
    return [('R one off', _broken(patch, 'neg_r', b'\xD6\x06')),
            ('hook leaves the CPU at 28 MHz', _broken(patch, 'neg_spd', b'\x00\x00\x00')),
            ('commit skipped', _broken(patch, 'neg_skip', b'\x00\x00\x00')),
            ('sprites one row low', _broken(patch, 'neg_y', b'\xC6\x09')),
            ('hidden characters left shown', _broken(patch, 'neg_hide', b'\x00\x00\x00\x00')),
            ('patterns never redrawn', _broken(patch, 'neg_cache', b'\xC9')),
            ('frame copy skipped', _broken(patch, 'neg_copy', b'\x00\x00\x00\x00')),
            ('R one off in the composer hook', _broken(patch, 'neg_fr', b'\xC6\x19')),
            ('composer hook not applied (characters stay in the ULA)', no_fin)]


# ---------------------------------------------------------------------------------------------
# Build and auto
# ---------------------------------------------------------------------------------------------

def build(z80, out, name, say=print, colours=None):
    from . import z80tonex as zt
    from .nextboot import check
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    conv = zt.convert(z80, plain, TAIL_ADDR, True, quiet=True, keep_printer_buffer=True)
    bad = check(plain, z80, None, (conv[1], conv[1] + len(conv[2])))
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    painting = Painting(os.path.dirname(os.path.abspath(z80)))
    patch = SkoolPatch(colours=colours, painting=painting)
    spr = os.path.join(out, name + '_sprites.nex')
    conv = zt.convert(z80, spr, None, True, quiet=True, patch=patch)
    bad2 = check(spr, z80, patch, (conv[1], conv[1] + len(conv[2])))
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    scr = os.path.join(os.path.dirname(os.path.abspath(z80)), LOADING[0])
    if os.path.exists(scr):                     # the tape's loading screen (the TZX's first 6912 bytes; the TAP has none)
        data = open(scr, 'rb').read()
        if hashlib.md5(data).hexdigest() != LOADING[1]:
            raise ValueError('%s is not the original tape\'s loading screen' % scr)
        from .booty import loading_nex
        ld = os.path.join(out, name + '_sprites_loading.nex')
        open(ld, 'wb').write(loading_nex(open(spr, 'rb').read(), data))
        say('Loading   : %s  %s  (the tape\'s loading screen, 6912 bytes)' % (os.path.basename(ld), md5(ld)))
    return not bad and not bad2, patch


LOADING = ('skool_daze_loading.scr', '3da436e83b7590d0e11b0cbe6701ca27')


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : skool_daze (background-only cells, characters as 4-bit sprites at the refresh and scroll steps)')
    ok, patch = build(z80, out, name, say)
    rzxs = list(a.rzx or [])
    if not rzxs:
        say('Verify    : no recording given: build only')
    for r in rzxs:
        c, ex, states = verify(patch, r, stop=getattr(a, 'quick', None), collect=24)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['refresh'] or not c['sprites checked']:
            fails['no refresh reached: nothing verified'] = 1
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
        quick = min(getattr(a, 'quick', None) or 1500, 1500)
        missed = []
        for nm, q in negative_patches(patch):
            cq = verify(q, r, stop=quick, screen_every=5)[0]
            if not any(k.endswith('!') for k in cq) and not any(k.endswith('FAIL!') for k in unit_tests(q, states)):
                missed.append(nm)
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Units     : %s; negative controls: %d of %d caught' % (
            ', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if not k.startswith('  ')),
            len(negative_patches(patch)) - len(missed), len(negative_patches(patch))))
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d refreshes, %d + %d scroll steps, %d sprites checked, %d screen checks '
            '(%d cells), %d screen bytes with a character left out, RNG reads of a character pixel %d of %d -> %s' % (
                os.path.basename(r), c['frames'], c['refresh'], c['scroll right'], c['scroll left'],
                c['sprites checked'], c['screen checks'], c['screen cells compared'],
                c['screen bytes with a character left out'],
                c['RNG reads of a character pixel (differs in the build)'], c['RNG reads of the screen'],
                'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:220]))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok


# ---------------------------------------------------------------------------------------------
# Colour sheets: one entry per distinct frame (docs/COLOURS.md), keyed by frame_key
# ---------------------------------------------------------------------------------------------

PAINT_SET = ['00', '00', '00', '00', 'FF', 'F6', 'F1', 'FA', 'AC', '88', '6D', 'B6', 'E0', '1C', '0B', 'E3']
# indices 4-15 of every bank on the painting sheet: white, skin, light skin, hair, brown, dark brown, greys, red,
# green, navy, magenta (master palette); 1, 2 and 3 are the kind's ink, paper and the black mask edge.

SKOOL_KEYS = 'skool-frame-picture-md5-mirror-v1'


def colour_identity(peek):
    g = Game(load_profile())
    h = hashlib.md5()
    for page in list(range(g.ttab, g.ttab + 12)) + list(range(g.gfx_boys, g.gfx_boys + 16)) + \
            list(range(g.gfx_teachers, g.gfx_teachers + 16)):
        h.update(bytes(peek(page * 256 + i) for i in range(256)))
    return {'schema': 1, 'game': RECORD, 'engine': 'skool_daze', 'keys': SKOOL_KEYS, 'inputs': h.hexdigest(),
            'geometry': None}


def capture(rzx_path, stop=None):
    """(k, state) of every character the play area shows, at every refresh return: -> (Counter, memory at the
    end). The frames a sheet must cover are the ones the recording drew."""
    from . import rzx
    prof = load_profile()
    g = Game(prof)
    seen = collections.Counter()
    last = [None]
    rets = {a + 3 for a in g.refresh_sites if a != g.refresh_sites[-1]}

    def on_pc(pc, sim):
        m = sim.memory
        left = m[g.leftcol]
        for k in range(g.nchar):
            p = (g.char0 + k) * 256
            if ((m[p + 0x62] - left + 2) & 255) < 34 and ((m[p + 0x61] - g.row0 + 3) & 255) < 24:
                seen[(k, m[p + 0x60])] += 1
        last[0] = bytes(m)
    rzx.trace(rzx_path, rets, on_pc, stop=stop)
    return seen, last[0]


def rgb(v):
    from .coloursheet import palette_rgb
    return palette_rgb([v])[0]


def sheets(rzx_path, out_dir, name='skool_daze', stop=None, colours=None):
    """<name>_PAINTING_SPRITES.png (+ _layout.json): every distinct frame once, in its kind's colours, keys
    frame_key:row:byte; <name>_REFERENCE_ALL_SPRITES.png: every frame as drawn (both directions).
    -> {kind: number of distinct frames}."""
    from . import coloursheet as cs
    prof = load_profile()
    g = Game(prof)
    colours = colours if colours is not None else load_colours()
    seen, mem = capture(rzx_path, stop)
    get = mem.__getitem__
    kinds = list(prof['kinds'])
    pals = {}
    for kind in kinds:
        c = colours[kind]
        pals[kind] = [cs.palette_rgb([0])[0], rgb(int(c['ink'], 16)), rgb(int(c['paper'], 16)),
                      rgb(int(c.get('edge', '00'), 16))] + [rgb(int(v, 16)) for v in PAINT_SET[4:]]
    canon, every = {}, []
    for (k, st) in sorted(seen):
        kind = kind_of(prof, k)
        px = char_pixels(g, get, k, st)
        if not any(v for row in px for v in row):
            continue
        key, mirrored = frame_key(px)
        every.append((kind, key, mirrored, px, seen[(k, st)]))
        if key not in canon:
            pic = [list(reversed(r)) for r in px] if mirrored else px
            canon[key] = (kind, pic, 0)
        kd, pic, n = canon[key]
        canon[key] = (kd, pic, n + seen[(k, st)])

    def comp(kind, key, pic, mirrored, count):
        pixels, entries = [], {}
        for r in range(32):
            for c in range(24):
                v = pic[r][c]
                if not v:
                    continue
                kc = 23 - c if mirrored else c
                ks = '%s:%d:%d' % (key, r, kc // 8)
                entries[ks] = [key, 'frame']
                pixels.append((c, r, ks, kc % 8, 1 if v == 1 else 2, v))
        part = dict(id=key + ('m' if mirrored else ''), size=1, w=24, h=32, x=0, y=0, mir=0, dx=0, dy=0, dmir=0,
                    vmir=0, pixels=pixels, entries=entries)
        return dict(count=count, group=kind, parts=[part])
    order = {kd: i for i, kd in enumerate(kinds)}
    comps = [comp(kd, key, pic, False, n) for key, (kd, pic, n) in sorted(canon.items(), key=lambda x: (order[x[1][0]], x[0]))]
    ident = colour_identity(get)
    os.makedirs(out_dir, exist_ok=True)
    base = os.path.join(out_dir, name)
    cs.write(comps, base + '_PAINTING_SPRITES.png', base + '_PAINTING_SPRITES_layout.json', pals[kinds[0]],
             width=256, identity=ident, group_palettes=pals)
    shown, allc = set(), []
    for kd, key, mirrored, px, n in sorted(every, key=lambda x: (order[x[0]], x[1], x[2])):
        if (kd, key, mirrored) not in shown:              # each picture once per kind and direction
            shown.add((kd, key, mirrored))
            allc.append(comp(kd, key, px, mirrored, n))
    cs.write(allc, base + '_REFERENCE_ALL_SPRITES.png', base + '_REFERENCE_ALL_SPRITES_layout.json', pals[kinds[0]],
             width=256, identity=ident, group_palettes=pals)
    counts = collections.Counter(kd for kd, _, _ in canon.values())
    return {kd: counts[kd] for kd in kinds}, len(every)
