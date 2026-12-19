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
from . import runchecks
from .hooklib import CMP_R

RECORD = 'skool_daze'
PAGE = 24                       # hook page: MMU slot 1 (bank 12, first half) for the whole game
LAYER_ORG = 0x2800              # the painted school's code in the hook page
SCHCOLS = 6                     # painted school columns a store page
SLOT3 = 11                      # the 48K page at 0x6000; the frame table is page 25, frames from page 26
HOOK_ORG = 0x386E
CMP = CMP_R
_HERE = os.path.dirname(os.path.abspath(__file__))


def load_profile():
    return enginekit.load_profile(RECORD)


def _profile_path():
    return os.path.join(_HERE, '..', 'docs', 'profiles', RECORD + '.json')


class Game:
    """The profile's game table, as attributes."""

    def __init__(self, prof):
        t = prof['skool']
        for k, v in t.items():
            setattr(self, k, v)
        self.refresh_sites = tuple(t['refresh_sites'])
        self.teachers = tuple(t['teachers'])

    def writer(self, name):
        return int(self.writers[name], 16)


# The writers the build hooks: (profile name, original bytes, CALL or JP, hook). JP: the hook runs the original's
# first instructions then the rest of it; CALL (the shield): the hook does the three replaced instructions.
WRITERS = (('block', b'\xD5\x01\x08', 0xC3, 'e_blk'), ('bubble', b'\x3A\x00\x7F', 0xC3, 'e_bub'),
           ('unbubble', b'\xE5\xCD\xD2', 0xC3, 'e_unb'), ('flash_clear', b'\x21\x00\x5A', 0xC3, 'e_fcl'),
           ('shield', b'\x12\x77\x78', 0xCD, 'e_shl'), ('flash_set', b'\xCB\xFE\xC9', 0xC3, 'e_fst'),
           ('mark', b'\x3A\x00\x7F', 0xC3, 'e_drt'))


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
        for addr, old, op, sym in WRITERS:          # the game's writers over the school (games/skool_daze.md)
            self.sites.append((g.writer(addr), old, call(op, sym)))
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
# Next-side state (sprite attributes, pattern RAM, palettes, clip windows, NextRegs) seen by the hook simulator
# ---------------------------------------------------------------------------------------------

GAME_PAGE = {3: SLOT3, 4: 4, 5: 5}      # the 48K pages at 0x6000, 0x8000, 0xA000 (MMU slots 3, 4, 5)
_PALS = ('ula', 'l2', 'spr', 'tm', 'ula2', 'l22', 'spr2', 'tm2')


class NextState:
    def __init__(self):
        self.nr = {7: 0}
        self.sel = 0
        self.attr = [[0, 0, 0, 0, 0] for _ in range(128)]
        self.pat = bytearray(16384)
        self.patp = 0
        self.clip = [0, 255, 0, 191]            # sprites (NR 0x19)
        self.clipi = 0
        self.l2clip = [0, 255, 0, 191]          # Layer 2 (NR 0x18)
        self.l2clipi = 0
        self.pal = {n: [0] * 256 for n in _PALS}  # 9-bit RRRGGGBBB
        self.pali = 0
        self.palfirst = None
        self.other = []

    def nextreg(self, reg, val):
        self.nr[reg] = val
        if 0x35 <= reg <= 0x39:
            self.attr[self.nr.get(0x34, 0) & 0x7F][reg - 0x35] = val
        elif reg == 0x1C:
            if val & 2:
                self.clipi = 0
            if val & 1:
                self.l2clipi = 0
        elif reg == 0x19:
            self.clip[self.clipi & 3] = val
            self.clipi += 1
        elif reg == 0x18:
            self.l2clip[self.l2clipi & 3] = val
            self.l2clipi += 1
        elif reg == 0x40:
            self.pali, self.palfirst = val, None
        elif reg == 0x44:
            if self.palfirst is None:
                self.palfirst = val
            else:
                self.pal[_PALS[(self.nr.get(0x43, 0) >> 4) & 7]][self.pali] = self.palfirst << 1 | (val & 1)
                self.palfirst = None
                if not self.nr.get(0x43, 0) & 0x80:
                    self.pali = (self.pali + 1) & 255
        elif reg not in (0x34, 7, 0x43, 0x12, 0x14, 0x15, 0x16, 0x17, 0x4B, 0x53, 0x54, 0x55, 0x69, 0x70):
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
        """(X, Y, palette offset, 4-bit?, pattern bytes) of a shown sprite, else None."""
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


def nine(c):
    from . import skool_paint as sp
    return sp.nine9(c)


class Hooked:
    """The patched machine's persistent side: the hook page (RAM at 0x2000-0x3FFF), the alt ROM below it, the
    patched site bytes, the build's pages (data pages read-only, Layer 2 written), MMU slots 3-5, the Next state
    (from the build's start-up code, run here), and the patched screen (the ULA with characters left out)."""

    def __init__(self, patch):
        import numpy
        from .build import rom48
        from . import skool_paint as sp
        self.patch = patch
        g = patch.g
        self.page = bytearray(patch.page)
        self.rom = rom48()[:0x2000]
        self.psite = {a + i: v for a, old, new in patch.sites for i, v in enumerate(new)}
        self.ns = NextState()
        self.pages = {}
        for bank, data in patch.extra_banks.items():
            self.pages[2 * bank], self.pages[2 * bank + 1] = bytearray(data[:8192]), bytearray(data[8192:])
        self.pages.pop(PAGE, None)                  # the hook page is slot 1's, self.page
        self.fixed = {pg: bytes(d) for pg, d in self.pages.items()}
        for pg in range(L2PAGE, L2PAGE + 6):
            self.pages[pg] = bytearray(8192)
        self.slot = dict(GAME_PAGE)
        self.saved = {}
        self.bad_pages = []
        self.shadow = None                          # the patched screen 0x4000-0x5AFF (numpy uint8)
        self.oprev = None                           # the original's at the end of the last event
        self.outside = self.outside_char = self.outside_own = 0
        self.outside_ex = []
        self._pose, self._spr = {}, {}
        b0, n = int(g.save_buf[0], 16), g.save_buf[1]
        self.buf = range(b0, b0 + n)                # the game's save of the screen under the lines box
        self.pbuf, self.obuf = {}, {}               # its bytes the patched build holds otherwise (from its screen)
        # what the painting depicts (REF), the painting as Layer 2 indices: the verifier's own copies
        R, W = g.rows, g.mapw
        self.ref_pix = numpy.zeros((R, W, 8), numpy.uint8)
        self.ref_attr = numpy.zeros((R, W), numpy.uint8)
        for (r, c), (lines, a) in patch.refcells.items():
            self.ref_pix[r, c] = list(lines)
            self.ref_attr[r, c] = a
        self.school = sp.school_image(patch.painting.school, R, W)
        self.pixidx = numpy.array([[[((row & 0x18) << 8) | ((row & 7) << 5) | c | (n << 8) for n in range(8)]
                                    for c in range(32)] for row in range(R)])
        self.setup()

    def setup(self):
        """The stub's call of the build's start-up code (palettes, Layer 2 and sprite registers)."""
        from .z80n import install
        p = self.patch
        m = bytearray(65536)
        m[p.setup_call:p.setup_call + len(p.stub_extra)] = p.stub_extra
        m[0xFEFE], m[0xFEFF] = 0xF0, 0xFF
        sim = _sim()(m, {})
        sim.registers[12], sim.registers[24] = 0xFEFE, p.setup_call
        install(sim, self.ns.nextreg)
        sim.set_tracer(_Ports(self.ns))
        if not _run(sim, 0xFFF0):
            raise ValueError('the start-up code did not return')

    def mmu(self, mem):
        """NextReg handler for the patched simulator: MMU slots 3-5 show the page written; a page mapped out is
        kept (Layer 2) or must be unchanged (the build's data pages)."""
        def nr(reg, val):
            self.ns.nextreg(reg, val)
            if reg in (0x53, 0x54, 0x55):
                s = reg - 0x50
                lo = s * 0x2000
                cur = self.slot[s]
                if cur == GAME_PAGE[s]:
                    self.saved[s] = bytes(mem[lo:lo + 0x2000])
                else:
                    d = bytes(mem[lo:lo + 0x2000])
                    if cur in self.fixed and d != self.fixed[cur]:
                        self.bad_pages.append(cur)
                    self.pages[cur][:] = d
                if val == GAME_PAGE[s]:
                    mem[lo:lo + 0x2000] = self.saved[s]
                elif val in self.pages:
                    mem[lo:lo + 0x2000] = self.pages[val]
                else:
                    raise ValueError('MMU slot %d set to page %d, not one of the build' % (s, val))
                self.slot[s] = val
        return nr

    def memory(self, mem):
        """The patched machine at an event: the original's memory, the hook page, the patched sites, and the
        patched screen: what the hooks left, plus every byte the game wrote since outside the hooks (the same
        writes in both builds)."""
        import numpy
        m = bytearray(mem)
        m[0:0x2000] = self.rom
        m[0x2000:0x4000] = self.page
        for a, v in self.psite.items():
            m[a] = v
        cur = numpy.frombuffer(bytes(mem[0x4000:0x5B00]), numpy.uint8)
        if self.shadow is None:
            self.shadow = cur.copy()
        else:
            ch = cur != self.oprev
            if ch.any():
                self.outside += int(ch.sum())
                for i in numpy.nonzero(ch & (self.oprev != self.shadow))[0]:
                    self.char_write(mem, int(i))
                self.shadow[ch] = cur[ch]
        m[0x4000:0x5B00] = self.shadow.tobytes()
        for a, v in list(self.pbuf.items()):
            if mem[a] == self.obuf[a]:
                m[a] = v
            else:                                   # the game wrote it since: the same write in both builds
                del self.pbuf[a]
        return m

    def char_write(self, mem, i):
        """A byte the game wrote outside the hooks where the two screens differed (a character stood there in the
        original): the model takes the original's value. Harmless inside the game's own drawing (a see-through cell:
        the bubble text scrolling over a character); anywhere else the builds may differ: counted as a failure."""
        g = self.patch.g
        a = 0x4000 + i
        if a >= 0x5800:
            row, col = (a - 0x5800) >> 5, a & 31
        else:
            rel = a - 0x4000
            row, col = ((rel >> 8) & 0x18) | ((rel >> 5) & 7), rel & 31
        if row < g.rows:
            mc = mem[g.leftcol] + col
            own = mem[(g.row0 + row) * 256 + mc] >= g.own_tile or mem[0x5800 + row * 32 + col] != self.ref_attr[row, mc]
            if own:
                self.outside_own += 1
                return
        self.outside_char += 1
        if len(self.outside_ex) < 5:
            self.outside_ex.append('%04X' % a)

    def sym(self, name, n=1):
        a = self.patch.syms[name] - 0x2000
        return self.page[a] if n == 1 else bytes(self.page[a:a + n])


def event(h, mem, regs, stop, tag='o'):
    """Original and patched code from the same state (mem: 64K of the original, regs) to `stop`.
    -> (failures, original memory after, patched memory after, patched T minus original T, patched screen before)."""
    import numpy
    from .simpool import machine
    from .z80n import install
    Sim = _sim()
    fl = []
    o = bytearray(mem)
    so = machine(Sim, o, list(regs), 'sd-o')
    if not _run(so, stop):
        return ['original did not reach %04X' % stop], o, o, 0, (b'', {})
    p = h.memory(mem)
    p0 = (bytes(p[0x4000:0x5B00]), {a: p[a] for a in h.buf})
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
        return ['hook crashed: %s' % str(x)[:80]], o, p, 0, p0
    if not reached:
        return ['hook did not reach %04X' % stop], o, p, 0, p0
    for i in CMP:
        if so.registers[i] != sp.registers[i]:
            fl.append('register %d: original %02X, patched %02X' % (i, so.registers[i], sp.registers[i]))
    if h.ns.nr.get(7, 0) != speed:
        fl.append('speed not restored: entered at %d, left at %d' % (speed, h.ns.nr.get(7, 0)))
    for s, pg in GAME_PAGE.items():
        if h.slot[s] != pg:
            fl.append('MMU slot %d left at page %d' % (s, h.slot[s]))
            h.mmu(sp.memory)(0x50 + s, pg)
    if h.bad_pages:
        fl.append('hook wrote the build\'s data page %d' % h.bad_pages[0])
        h.bad_pages = []
    if sp0 - low[0] > 40:
        fl.append('hook stack %d bytes deep' % (sp0 - low[0]))
    if p[0:0x2000] != h.rom:
        fl.append('hook wrote the ROM')
    ps = h.patch.syms
    if p[0x2000:ps['hooks_end']] != h.page[:ps['hooks_end'] - 0x2000]:
        changed = [a for a in range(0x2000, ps['hooks_end']) if p[a] != h.page[a - 0x2000]]
        code = [a for a in changed if not (ps['v_scen'] <= a < ps['layer_end'])]
        if code:
            fl.append('hook code or ROM bytes in the page changed (%04X)' % code[0])
    h.page[:] = p[0x2000:0x4000]
    h.shadow = numpy.frombuffer(bytes(p[0x4000:0x5B00]), numpy.uint8).copy()
    h.oprev = numpy.frombuffer(bytes(o[0x4000:0x5B00]), numpy.uint8).copy()
    for a in h.buf:
        if p[a] != o[a]:
            h.pbuf[a], h.obuf[a] = p[a], o[a]
        else:
            h.pbuf.pop(a, None)
    return fl, o, p, sp.registers[25] - so.registers[25], p0


def compare_memory(h, mem, o, p, p0, regs, c, scroll=False, save=False, block=False):
    """Game memory after both runs: equal, except the composer's scratch, the dead stack and screen bytes where
    the patch left a character out of a composed cell. Screen bytes neither run wrote are not compared (where a
    character stands the two screens differ from before). -> failures."""
    import numpy
    g = h.patch.g
    fl = []
    sp0 = regs[12]
    get = o.__getitem__
    so = numpy.frombuffer(bytes(o[0x4000:0x5B00]), numpy.uint8)
    spt = numpy.frombuffer(bytes(p[0x4000:0x5B00]), numpy.uint8)
    sm = numpy.frombuffer(bytes(mem[0x4000:0x5B00]), numpy.uint8)
    s0 = numpy.frombuffer(p0[0], numpy.uint8)
    cells = {}
    back = {}                                       # the block routine putting the save back: screen -> buffer
    hl, de = regs[6] * 256 + regs[7], regs[4] * 256 + regs[5]
    if block and hl == h.buf[0] and 0x5800 <= de < 0x5B00:
        for r in range(3):
            for x in range(8):
                back[de + 32 * r + x] = hl + 8 * r + x
        px = 0x4000 + ((de - 0x5800) & 0x300) * 8 + ((de - 0x5800) & 0xFF)
        for r in range(3):
            row = px + 32 * r
            if (px & 0xFF) + 32 * r > 0xFF:
                row = px + 0x800 - 256 + 32 * r
            for n in range(8):
                for x in range(8):
                    back[row + 256 * n + x] = hl + 24 + 64 * r + 8 * n + x
    for i in numpy.nonzero(((so != sm) | (spt != s0)) & (so != spt))[0]:
        a = 0x4000 + int(i)
        vo, vp = o[a], p[a]
        if a < 0x5800:
            rel = a - 0x4000
            row = ((rel >> 8) & 0x18) | ((rel >> 5) & 7)
            col, n = rel & 31, (rel >> 8) & 7
            if row < g.rows:
                D, E = g.row0 + row, get(g.leftcol) + col
                if (D, E) not in cells:
                    cells[(D, E)] = (compose_cell(g, get, D, E), bg_cell(g, get, D, E))
                cc, bb = cells[(D, E)]
                if vo == cc[n] and vp == bb[n]:
                    c['screen bytes with a character left out'] += 1
                    continue
        src = back.get(a)
        if src is not None and vo == mem[src] and vp == p0[1][src]:
            c['screen bytes the save put back (characters left out)'] += 1
            continue
        if scroll and any(0 <= (a & 31) + d < 32 and vo == mem[a + d] and vp == p0[0][a + d - 0x4000] for d in (-1, 1)):
            c['screen bytes a scroll step moved (a difference from before)'] += 1
            continue
        fl.append('memory %04X: original %02X, patched %02X' % (a, vo, vp))
        if len(fl) > 3:
            return fl
    scratch = range(g.scratch[0], g.scratch[0] + g.scratch[1])
    psite = h.psite
    for base in range(0x5B00, 0x10000, 256):
        if o[base:base + 256] == p[base:base + 256]:
            continue
        for a in range(base, min(base + 256, 0x10000)):
            vo, vp = o[a], p[a]
            if vo == vp or a in psite or a in scratch or sp0 - 48 <= a < sp0:
                continue
            if a in h.buf and (save or (vo == mem[a] and vp == p0[1][a])):
                c['save-buffer bytes from the patched screen (characters left out)'] += 1
                continue
            fl.append('memory %04X: original %02X, patched %02X' % (a, vo, vp))
            if len(fl) > 3:
                return fl
    return fl


def pose_nine(h, get, k, state):
    """His pose for character k in this state at the game's position, independent of the build's frame store:
    32 rows x 24 9-bit colours (None: clear) -> (grid, painted?). A frame no painting covers: the game's shape,
    ink and edge black, paper the character's second colour (what the build shows then)."""
    from . import skool_paint as sp
    g, pt = h.patch.g, h.patch.painting
    gfx = gfx_page(g, k)
    kind = kind_of(h.patch.prof, k)
    key = (gfx, state, kind)
    if key not in h._pose:
        px = frame_pixels(get, g.ttab, gfx, state)
        fk, mirrored = frame_key(px)
        pose = pt.poses.get(fk)
        if pose is None:
            pal = pt.palettes[kind]
            ink, paper = nine(pal[0]), nine(pal[1] if len(pal) > 1 else pal[0])
            grid = tuple(tuple(None if v == 0 else paper if v == 2 else ink for v in row) for row in px)
            h._pose[key] = (grid, False)
        else:
            grid = sp.pose_grid(pose, mirrored)
            h._pose[key] = (tuple(tuple(None if v is None else nine(v) for v in row) for row in grid), True)
    return h._pose[key]


def sprite_nine(h, pat, off):
    """A 4-bit sprite's 16 x 16 pixels as the Next shows them: 9-bit colours from the sprite palette, None clear."""
    key = (pat, off)
    if key not in h._spr:
        pal = h.ns.pal['spr']
        tr = h.ns.nr.get(0x4B, 0xE3) & 15
        out = []
        for y in range(16):
            for x in range(16):
                b = pat[y * 8 + (x >> 1)]
                v = b >> 4 if not x & 1 else b & 15
                out.append(None if v == tr else pal[off + v])
        h._spr[key] = tuple(out)
    return h._spr[key]


def check_sprites(h, mem, c):
    """Each character: four sprites at the game's position whose pixels, through the sprite palette, are his
    painted pose for the character's frame (colour and shape: every pixel, clear ones included)."""
    g = h.patch.g
    get = mem.__getitem__
    v_cut = h.sym('v_cut')
    fl = []
    for k in range(g.nchar):
        p = (g.char0 + k) * 256
        dx = (get(p + 0x62) - get(g.leftcol) + 2) & 255
        dy = (get(p + 0x61) - (g.row0 - 3)) & 255
        shown = not (v_cut >= 32 or dx >= 34 or dy >= 24)
        X, Y = dx * 8 + 16, dy * 8 + 8
        if shown:
            grid, painted = pose_nine(h, get, k, get(p + 0x60))
            c['sprites of a painted pose' if painted else 'sprites of a frame he did not paint'] += 4
        for j in range(4):
            i = 4 * k + j
            got = h.ns.sprite(i)
            if not shown:
                if got is not None:
                    fl.append('sprite %d shown, character hidden' % i)
                continue
            if got is None:
                fl.append('sprite %d hidden, character shown' % i)
                continue
            if (got[0], got[1], got[3]) != (X + 16 * (j & 1), Y + 16 * (j >> 1), True):
                fl.append('sprite %d at %s, expected %s' % (i, got[:2], (X + 16 * (j & 1), Y + 16 * (j >> 1))))
                continue
            pix = sprite_nine(h, got[4], got[2])
            r0, c0 = 16 * (j >> 1), 16 * (j & 1)
            want = tuple(grid[r0 + y][c0 + x] if c0 + x < 24 else None for y in range(16) for x in range(16))
            if pix != want:
                bad = sum(1 for a, b in zip(pix, want) if a != b)
                fl.append('sprite %d (character %d): %d of 256 pixels not his painted pose' % (i, k, bad))
                continue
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


def layer2_expected(h, mem, screen):
    """What Layer 2 must hold over the play area for the patched screen (skool_paint.layer2_expected, the rule):
    the map's speech-bubble tiles (own_tile and up) are the game's own drawing."""
    import numpy
    from . import skool_paint as sp
    g = h.patch.g
    R, left = g.rows, mem[g.leftcol]
    tiles = numpy.array([[mem[(g.row0 + r) * 256 + left + c] for c in range(32)] for r in range(R)])
    return sp.layer2_expected(h.school, h.ref_pix, h.ref_attr, left, screen[h.pixidx],
                              screen[0x1800:0x1800 + R * 32].reshape(R, 32), tiles >= g.own_tile)


def check_layer2(h, mem, c, refresh=False):
    """Layer 2 against layer2_expected for the patched screen at the game's LEFTCOL: every cell right of the cut
    columns; the X scroll, the clip window and Layer 2 on (only once a column shows school). Cells waiting for
    the game's next refresh (a bubble taken down) may still be see-through: the game's own drawing shows there,
    as in the original."""
    import numpy
    g = h.patch.g
    R = g.rows
    v_cut = h.sym('v_cut')
    nr = h.ns.nr
    if v_cut >= 32:
        return ['Layer 2 on with no school column'] if nr.get(0x69, 0) & 0x80 else []
    left = mem[g.leftcol]
    fl = []
    if not nr.get(0x69, 0) & 0x80:
        fl.append('Layer 2 off with %d school columns' % (32 - v_cut))
    if nr.get(0x16, 0) != (left & 31) * 8 or nr.get(0x12) != L2PAGE // 2:
        fl.append('Layer 2 scroll %d / bank %s for LEFTCOL %d' % (nr.get(0x16, 0), nr.get(0x12), left))
    if h.ns.l2clip != [v_cut * 8, 255, 0, R * 8 - 1]:
        fl.append('Layer 2 clip %s with %d cut columns' % (h.ns.l2clip, v_cut))
    if refresh and h.sym('v_npend'):
        fl.append('%d rectangles still waiting after the refresh' % h.sym('v_npend'))
    exp, mode = layer2_expected(h, mem, h.shadow)
    lay2 = numpy.frombuffer(b''.join(bytes(h.pages[L2PAGE + i]) for i in range(6)), numpy.uint8).reshape(192, 256)
    got = numpy.roll(lay2[:R * 8], -nr.get(0x16, 0), axis=1)
    badpx = (got != exp).reshape(R, 8, 32, 8).any(axis=(1, 3))
    badpx[:, :v_cut] = False
    if badpx.any():
        clear = (got == 0).reshape(R, 8, 32, 8).all(axis=(1, 3))
        pend = numpy.zeros((R, 32), bool)
        n = h.sym('v_npend')
        pl = h.sym('v_pend', 4 * 8)
        for e in range(min(n, 8)):
            r0, mc, nr_, nc = pl[4 * e:4 * e + 4]
            for r in range(r0, min(r0 + nr_, R)):
                for mcol in range(mc, mc + nc):
                    if 0 <= mcol - left < 32:
                        pend[r, mcol - left] = True
        waiting = badpx & pend & clear
        c['cells waiting for the refresh (see-through)'] += int(waiting.sum())
        badpx &= ~waiting
    if badpx.any():
        rr, cc = numpy.nonzero(badpx)
        r0, c0 = int(rr[0]), int(cc[0])
        cell = lambda a: bytes(a[r0 * 8:r0 * 8 + 8, c0 * 8:c0 * 8 + 8].ravel()).hex()
        fl.append('Layer 2 differs in %d cells, first (row %d, column %d, mode %d; screen %s attr %02X, REF %s %02X; '
                  'Layer 2 %s, expected %s)' % (
                      len(rr), r0, c0, mode[r0, c0], bytes(h.shadow[h.pixidx[r0, c0]]).hex(),
                      h.shadow[0x1800 + r0 * 32 + c0], bytes(h.ref_pix[r0, left + c0]).hex(),
                      h.ref_attr[r0, left + c0], cell(got)[:32], cell(exp)[:32]))
    c['layer 2 checks'] += 1
    vis = numpy.zeros((R, 32), bool)
    vis[:, v_cut:] = True
    for m, name in ((0, 'his painting'), (1, 'his painting with the game\'s pixels'), (2, 'see-through')):
        c['layer 2 cells: %s' % name] += int(((mode == m) & vis).sum())
    return fl


def check_palettes(h):
    """The start-up's palettes: Layer 2 = see-through, his school's colours, the Spectrum's 16; the global
    transparency no colour of his uses; sprite banks = each kind's colours from his sheets."""
    from . import skool_paint as sp
    pt, ns, fl = h.patch.painting, h.ns, []
    l2 = ns.pal['l2']
    want = [nine(c) for c in sp.layer2_palette(pt.school_cols, pt.transp[1])]
    if l2 != want:
        fl.append('Layer 2 palette differs from his school\'s colours at %d' % next(i for i in range(256) if l2[i] != want[i]))
    t = ns.nr.get(0x14)
    if l2[0] >> 1 != t or any(l2[i] >> 1 == t for i in range(1, 1 + len(pt.school_cols))):
        fl.append('global transparency %02X: index 0 not see-through or a painted colour is' % (t or 0))
    kinds = list(h.patch.prof['kinds'])
    for b, name in enumerate(kinds):
        pal = pt.palettes[name]
        if ns.pal['spr'][16 * b + 1:16 * b + 1 + len(pal)] != [nine(c) for c in pal]:
            fl.append('sprite bank %d (%s) is not his colours' % (b, name))
    return fl


# ---------------------------------------------------------------------------------------------
# Verify: the C replay of the original; an event at every site
# ---------------------------------------------------------------------------------------------

COMMITS = ('refresh', 'scroll right', 'scroll left')


def site_kinds(g):
    """{site: (kind, stop rule)}: 'call' stops at the site + 3, 'ret' at the return address on the stack."""
    kinds = {a: ('refresh', None) for a in g.refresh_sites}
    kinds[g.scroll_r_site] = ('scroll right', 'call')
    kinds[g.scroll_l_site] = ('scroll left', 'call')
    for name, old, op, sym in WRITERS:
        kinds[g.writer(name)] = (name, 'call' if op == 0xCD else 'ret')
    kinds[int(g.save_screen, 16)] = ('save', 'ret')     # not patched: traced so the patched save holds its screen
    return kinds


def stop_of(mem, regs, rule):
    pc = regs[24]
    if rule == 'call' or (rule is None and mem[pc] == 0xCD):
        return pc + 3
    return mem[regs[12]] | mem[regs[12] + 1] << 8


def verify(patch, rzx_path, stop=None, collect=0, progress=None, screen_every=50):
    """The whole recording: at every refresh, scroll step and writer the original and the patched code from the
    same state: registers with R, memory (the screen with characters left out), then after a commit his painted
    poses as the sprites, and after every event Layer 2 against the rule for the patched screen."""
    from . import rzx
    g = patch.g
    c = collections.Counter()
    ex = collections.defaultdict(list)
    h = Hooked(patch)
    kinds = site_kinds(g)
    states = []
    frame = [0]
    want_next, last_commit = [], []

    def fail(k, info=()):
        c[k + '!'] += 1
        if len(ex[k]) < 5:
            ex[k].append((frame[0],) + tuple(info))

    for k in check_palettes(h):
        fail('start-up: %s' % k)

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
        kind, rule = kinds[pc]
        c[kind] += 1
        regs = list(sim.registers)
        mem = bytes(sim.memory)
        stop_at = stop_of(mem, regs, rule)
        if collect:
            rec = (kind, regs, mem)
            if want_next:                               # a writer's chain: every event to the next commit
                want_next[0].append(rec)
                if kind in COMMITS:
                    want_next.clear()
            elif kind not in COMMITS and kind != 'save' and c[kind] <= 3 and last_commit:
                want_next.append([last_commit[0], rec])  # from the commit before it
                states.append(('chain', kind, want_next[0]))
            elif kind in COMMITS and len(states) < collect + 40 and c[kind] % 37 == 1:
                states.append(rec)
            if kind in COMMITS:
                last_commit[:] = [rec]
        fl, o, p, t, p0 = event(h, mem, regs, stop_at)
        c['hook T (patched minus original)'] += t
        if not fl:
            fl = compare_memory(h, mem, o, p, p0, regs, c, kind.startswith('scroll'), kind == 'save', kind == 'block')
        if not fl and kind in COMMITS:
            fl = check_sprites(h, o, c)
        if not fl:
            fl = check_layer2(h, o, c, kind == 'refresh')
        for k in fl:
            fail('%s: %s' % (kind, k), ('site %04X stop %04X' % (pc, stop_at),))

    def on_frame_end(sim):
        frame[0] += 1
        if progress and frame[0] % 5000 == 0:
            progress(frame[0], c)
    pcs = set(kinds) | {g.rng_read}
    n, err = rzx.trace(rzx_path, pcs, on_pc, stop=stop, on_frame_end=on_frame_end)
    c['frames'] = n
    c['screen bytes written outside the hooks (the same in both builds)'] = h.outside
    c['... of them over a character inside the game\'s own drawing (see-through)'] = h.outside_own
    c['rectangles or watched cells lost to a full list'] = h.sym('v_lost')
    if h.outside_char:
        fail('screen bytes written outside the hooks where a character stands (the builds may differ)',
             (h.outside_char, h.outside_ex))
    if h.sym('v_lost'):
        fail('a pending or watch list was full', (h.sym('v_lost'),))
    if h.ns.other:
        fail('a hook wrote a NextReg or port the model does not know', (h.ns.other[:3],))
    if err:
        fail('replay desynchronised', (err[:80],))
    return (c, dict(ex), states) if collect else (c, dict(ex))


# ---------------------------------------------------------------------------------------------
# Unit tests: edges the recording may not reach, every speed, the pattern pool cycling, the ring
# ---------------------------------------------------------------------------------------------

def _case(c, key, fl, info):
    c[key + (' FAIL!' if fl else ' ok')] += 1
    if fl and c['  example ' + key] < 2:
        c['  example ' + key] += 1
        c['  %s %s: %s' % (key, info, fl[:2])] += 1


def clean_screen(h, o):
    """The patched screen at the end of a commit: the original's, with every composed cell its background (at a
    commit's return the screen is exactly background + characters, games/skool_daze.md "Model")."""
    import numpy
    g = h.patch.g
    get = o.__getitem__
    sc = numpy.frombuffer(bytes(o[0x4000:0x5B00]), numpy.uint8).copy()
    left = o[g.leftcol]
    for row in range(g.rows):
        for col in range(32):
            D, E = g.row0 + row, left + col
            if [o[scr(row, col, n)] for n in range(8)] == compose_cell(g, get, D, E):
                for n, v in enumerate(bg_cell(g, get, D, E)):
                    sc[scr(row, col, n) - 0x4000] = v
    return sc


def prime(h, mem, regs, screen):
    """Patched side only: the patched screen set (as it is after a commit), then Layer 2 drawn whole for it, as
    the first commit does, so that the events after it can be checked from there."""
    import numpy
    from .simpool import machine
    from .z80n import install
    ps = h.patch.syms
    h.page[ps['v_l2left'] - 0x2000] = 0xFF
    h.page[ps['v_kind'] - 0x2000] = 0
    h.shadow = screen.copy()
    h.oprev = numpy.frombuffer(bytes(mem[0x4000:0x5B00]), numpy.uint8).copy()
    p = h.memory(mem)
    r = list(regs)
    r[12] = (regs[12] - 64) & 0xFFFF
    p[r[12]], p[r[12] + 1] = 0xF0, 0xFF
    r[24] = ps['l2_commit']
    sim = machine(_sim(), p, r, 'sd-p')
    install(sim, h.mmu(sim.memory))
    sim.set_tracer(_Ports(h.ns))
    if not _run(sim, 0xFFF0):
        raise ValueError('l2_commit did not return')
    h.page[:] = p[0x2000:0x4000]


def shift_view(g, mem, d):
    """A copy of mem with the view one column on (d = 1: right, -1: left) as a scroll step leaves the screen: the
    play area's bytes moved a column, the new column drawn from the map (its background and attributes)."""
    m = bytearray(mem)
    left = m[g.leftcol] + d
    m[g.leftcol] = left
    get = m.__getitem__
    for row in range(g.rows):
        for a0 in [scr(row, 0, n) for n in range(8)] + [0x5800 + row * 32]:
            line = bytes(m[a0:a0 + 32])
            m[a0:a0 + 32] = line[1:] + line[-1:] if d == 1 else line[:1] + line[:-1]
        c = 31 if d == 1 else 0
        D, E = g.row0 + row, left + c
        for n, v in enumerate(bg_cell(g, get, D, E)):
            m[scr(row, c, n)] = v
        m[0x5800 + row * 32 + c] = m[D * 256 + 128 + E]
    return m


def unit_tests(patch, states):
    import numpy
    g = patch.g
    c = collections.Counter()
    refresh = [s for s in states if s[0] == 'refresh']
    if not refresh:
        c['no refresh state captured FAIL!'] += 1
        return c
    kind, regs, mem = refresh[0]
    h = Hooked(patch)
    ps = patch.syms
    pg = lambda name: ps[name] - 0x2000
    pc = regs[24]
    stop_at = stop_of(mem, regs, None)
    _case(c, 'start-up palettes', check_palettes(h), '')
    shows = collections.defaultdict(set)              # states each character shows in the captured states
    for _, _, m2 in [s for s in states if s[0] != 'chain']:
        for k in range(g.nchar):
            shows[k].add(m2[(g.char0 + k) * 256 + 0x60])
    shows = {k: sorted(v) for k, v in shows.items()}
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
        m[p + 0x60] = shows[k][n % len(shows[k])]        # another of its states each case: the pool turns over
        h.ns.nr[7] = n % 4                               # entered at each CPU speed
        for v_cut in ((0,) if n % 7 else (0, 5, 32)):
            h.page[pg('v_cut')] = v_cut
            fl, o, pm, _, p0 = event(h, m, regs, stop_at)
            if not fl:
                fl = compare_memory(h, m, o, pm, p0, regs, collections.Counter())
            if not fl:
                fl = check_sprites(h, o, collections.Counter())
            if not fl:
                fl = check_layer2(h, o, collections.Counter())
            _case(c, 'refresh hook, character at an edge', fl, 'k=%d dx=%d dy=%d cut=%d' % (k, dx, dy, v_cut))
    nc = 0                                               # the composer itself: a cell under each visible
    for _, regs2, mem2 in refresh[:6]:                   # character, patched (background) against original
        get = mem2.__getitem__
        left = mem2[g.leftcol]
        for k in range(g.nchar):
            p = (g.char0 + k) * 256
            x, y = mem2[p + 0x62], mem2[p + 0x61]
            cell = next(((y + r, x + cc) for r in range(4) for cc in range(3)
                         if left <= x + cc < left + 32 and g.row0 <= y + r < g.row0 + g.rows
                         and sd_cell_has(g, get, y + r, x + cc, k)), None)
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
            row, col = D - g.row0, E - left
            for v_cut, want in ((0, 'background'), (32, 'composed')):
                h.page[pg('v_cut')] = v_cut
                fl, o, pm, _, p0 = event(h, m, r2, 0xFFF0)
                if not fl:
                    if [o[scr(row, col, n)] for n in range(8)] != compose_cell(g, o.__getitem__, D, E):
                        fl.append('original cell not composed')
                    if [pm[scr(row, col, n)] for n in range(8)] != (bg_cell if v_cut < 32 else compose_cell)(g, o.__getitem__, D, E):
                        fl.append('patched cell is not the %s' % want)
                _case(c, 'composer hook, a cell with a character (%s)' % want, fl, 'k=%d D=%d E=%d' % (k, D, E))
            h.page[pg('v_cut')] = 0
            nc += 1
    if not nc:
        c['composer hook: no cell with a character in the states FAIL!'] += 1
    for kind2 in ('scroll right', 'scroll left'):            # the scroll hooks at every speed
        st = [s for s in states if s[0] == kind2]
        for i, (_, regs2, mem2) in enumerate(st[:4]):
            h.ns.nr[7] = i % 4
            h.page[pg('v_cut')] = 3
            fl, o, pm, _, p0 = event(h, mem2, regs2, regs2[24] + 3)
            if not fl:
                fl = compare_memory(h, mem2, o, pm, p0, regs2, collections.Counter(), True)
            if not fl:
                fl = check_sprites(h, o, collections.Counter())
            if not fl:
                fl = check_layer2(h, o, collections.Counter())
            if kind2 == 'scroll left' and not fl and h.page[pg('v_cut')] != 2:
                fl = ['cut columns not counted down']
            _case(c, '%s hook' % kind2, fl, i)
    # the scroll-in: the whole window with cut columns, then left steps (each uncovers a column)
    sc = [s for s in states if s[0] == 'scroll left']
    if sc:
        _, regs4, mem4 = sc[0]
        h4 = Hooked(patch)
        h4.page[pg('v_cut')] = 6
        h4.page[pg('v_l2left')] = 0xFF
        m4 = bytearray(mem4)
        m4[g.leftcol] = min(m4[g.leftcol], g.mapw - 40)
        for i in range(6):
            fl, o4, pm, _, p0 = event(h4, m4, regs4, regs4[24] + 3)
            if not fl:
                fl = check_layer2(h4, o4, collections.Counter())
            _case(c, 'Layer 2 scroll-in, cut columns', fl, 'step %d, v_cut %d' % (i, h4.sym('v_cut')))
            m4 = bytearray(o4)
    # the ring: the whole window redrawn at the map's edges and across the ring's wrap, then one step each way
    h2 = Hooked(patch)
    for i, lc in enumerate((0, 1, 31, 32, 33, g.mapw - 33, g.mapw - 32)):
        m = bytearray(mem)
        m[g.leftcol] = lc
        h2.page[pg('v_cut')] = 0
        h2.page[pg('v_l2left')] = 0xFF
        h2.ns.nr[7] = i % 4
        fl, o, pm, _, p0 = event(h2, m, regs, stop_at)
        if not fl:
            fl = check_layer2(h2, o, collections.Counter())
        _case(c, 'Layer 2 whole window at LEFTCOL', fl, lc)
        for d in (1, -1):
            if 0 <= lc + d <= g.mapw - 32:
                m2 = shift_view(g, o, d)                  # the view one column on, as a scroll step leaves it,
                t = bytearray(o)                          # in the original's screen and the patched one
                t[0x4000:0x5B00] = h2.shadow.tobytes()
                h2.shadow = numpy.frombuffer(bytes(shift_view(g, t, d)[0x4000:0x5B00]), numpy.uint8).copy()
                h2.oprev = numpy.frombuffer(bytes(m2[0x4000:0x5B00]), numpy.uint8).copy()
                fl, o2, pm, _, p0 = event(h2, m2, regs, stop_at)
                if not fl:
                    fl = check_layer2(h2, o2, collections.Counter())
                _case(c, 'Layer 2 one column step', fl, '%d -> %d' % (lc, lc + d))
                t = bytearray(o2)
                t[0x4000:0x5B00] = h2.shadow.tobytes()
                h2.shadow = numpy.frombuffer(bytes(shift_view(g, t, -d)[0x4000:0x5B00]), numpy.uint8).copy()
                m3 = shift_view(g, o2, -d)
                h2.oprev = numpy.frombuffer(bytes(m3[0x4000:0x5B00]), numpy.uint8).copy()
                event(h2, m3, regs, stop_at)
    # the writers at every speed: from the commit before each (Layer 2 drawn whole for its patched screen), the
    # writer, every event after it to the next commit, as in the recording
    kinds = site_kinds(g)
    for _, wkind, ch in [s for s in states if s[0] == 'chain']:
        k0, r0, m0 = ch[0]
        for speed in range(4):
            h3 = Hooked(patch)
            h3.page[pg('v_cut')] = 0
            fl, o0 = event(h3, m0, r0, stop_of(m0, r0, kinds[r0[24]][1]))[:2]
            if not fl:
                prime(h3, o0, r0, clean_screen(h3, o0))
            for kind_i, ri, mi in ch[1:]:
                if fl:
                    break
                h3.ns.nr[7] = speed
                fl, o, pm, _, p0 = event(h3, mi, ri, stop_of(mi, ri, kinds[ri[24]][1]))
                if not fl:
                    fl = compare_memory(h3, mi, o, pm, p0, ri, collections.Counter(), kind_i.startswith('scroll'),
                                        kind_i == 'save', kind_i == 'block')
                if not fl:
                    fl = check_layer2(h3, o, collections.Counter(), kind_i == 'refresh')
                if fl:
                    fl = ['%s: %s' % (kind_i, f) for f in fl]
            _case(c, 'writer %s' % wkind, fl, 'speed %d, %d events' % (speed, len(ch) - 1))
    return c


def sd_cell_has(g, get, D, E, k):
    """True when character k changes cell (D, E): its picture is not all clear there."""
    return compose_cell(g, get, D, E, [k]) != bg_cell(g, get, D, E)


def _broken(patch, sym, new, off=0):
    import copy
    q = copy.copy(patch)
    a = patch.syms[sym] - 0x2000 + off
    page = bytearray(patch.page)
    page[a:a + len(new)] = new
    q.page = bytes(page)
    q.extra_banks = dict(patch.extra_banks)
    b = bytearray(q.extra_banks[PAGE // 2])
    b[(PAGE & 1) * 8192:(PAGE & 1) * 8192 + 8192] = q.page
    q.extra_banks[PAGE // 2] = bytes(b)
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
            ('R one off in the composer hook', _broken(patch, 'neg_fr', b'\xC6\x16')),
            ('composer hook not applied (characters stay in the ULA)', no_fin),
            ('writers\' cells not measured', _broken(patch, 'neg_wr', b'\x00\x00\x00')),
            ('Layer 2 ring one column off', _broken(patch, 'neg_ring', b'\xE6\x1E')),
            ('see-through cells drawn as the painting', _broken(patch, 'neg_see', b'\x00\x00\x00')),
            ('cells waiting for the refresh never measured', _broken(patch, 'neg_pend', b'\xFE\x09'))]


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
        from .enginekit import loading_nex     # the shared pool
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
            cq = verify(q, r, stop=quick)[0]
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
        say('Verify    : %s  %d frames, %d refreshes, %d + %d scroll steps, writers %s; %d sprites = his painted '
            'poses (%d sprites of frames he did not paint); %d Layer 2 checks: cells his painting %d, with the '
            'game\'s pixels %d, see-through %d; %d screen bytes with a character left out; RNG reads of a character '
            'pixel %d of %d -> %s' % (
                os.path.basename(r), c['frames'], c['refresh'], c['scroll right'], c['scroll left'],
                ', '.join('%s %d' % (w[0], c[w[0]]) for w in WRITERS), c['sprites checked'],
                c['sprites of a frame he did not paint'] // 4, c['layer 2 checks'],
                c['layer 2 cells: his painting'], c['layer 2 cells: his painting with the game\'s pixels'],
                c['layer 2 cells: see-through'], c['screen bytes with a character left out'],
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
