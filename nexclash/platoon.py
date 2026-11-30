"""Platoon (Ocean 1988, 128K): masked figure draws become 4-bit hardware sprites (asm/platoon_hooks.asm).

The game keeps three program overlays from 0x7100 and exchanges them byte for byte with banks 3/4 and
6/7 at section changes. Overlay 0 (jungle) is in place at the start, overlay 1 (tunnel, bunker) is
stored from bank 6 offset 0 and overlay 2 (3D jungle) from bank 3 offset 0, so the hooks are written
into those stored copies and travel with the code. games/platoon.md has the design and results.
"""

import hashlib
import json
from pathlib import Path

from . import z80tonex
from .hooklib import CMP_R

CMP = CMP_R

PROFILE = Path(__file__).resolve().parent.parent / "docs/profiles/platoon.json"
TAIL_ADDR = 0x8C00              # write-first over the whole archive (games/platoon.md)
LOADING_MD5 = "fbd7815d275e476af3afa86d275f8060"
ROM_ORG = 0x2000
ALT_PAGE = 24
P0PG, P1PG, P2PG, HPG = 32, 33, 35, 34      # colour planes, hook work page (asm)
TPG = 40                        # state table pages, TPG + overlay (asm)
COLOUR_ORG = 0x3E00             # T0, T1, T2, C_SQUAD ... C_NONE in the alt ROM page (asm)

# Figure kinds and colours, as the owner approved them on 2026-11-29 (the painting sheet "Figure colours -
# Hysteria and Platoon"; every kind one colour, its black detail and mask holes black). Sprite palette
# index (asm setup: 10 bright red ... 15 bright white).
COLOURS = {
    'Squad soldier': 12, 'Jungle patrol': 10, 'Villager': 13, 'Concealed sniper': 10, 'Tripwire': 14,
    'TNT box': 13, 'Flat ground object': 13, 'Horizontal effect': 15, 'Blast': 14, 'Jungle round': 15,
    'Sight': 15, 'Tunnel rifleman': 10, 'Close attacker': 11, 'Water ambush': 10, 'Tunnel projectile': 14,
    'Tunnel impact': 15, 'Bunker attacker': 10, 'Bunker flare': 14, 'Arms-raised figure': 12,
    'Jungle runner': 10, 'Barnes': 11, 'Final blast': 14, 'Thrown grenade': 14, 'Final round': 15,
}


def _ids(spans):
    return {i: k for lo, hi, k in spans for i in range(lo, hi + 1)}


# Graphic id -> kind per routine, from the sheet. Jungle (0x82F9, ids 0x00-0x3E): pose lists take their
# caller's kind (POSE); the table is for direct draws (0x0F, 0x33, 0x34-0x37, 0x3B), and its shared leg and
# fall ids (04-0B, 17, 1B, 1C, 1E, 1F) are never drawn directly. Overlay 1 ids 04-09 are the tunnel
# rifleman and the bunker attacker (both bright red).
KINDS0 = _ids(((0x00, 0x0E, 'Squad soldier'), (0x0F, 0x0F, 'Tripwire'), (0x10, 0x11, 'Squad soldier'),
               (0x12, 0x13, 'Jungle patrol'), (0x14, 0x14, 'Squad soldier'), (0x15, 0x16, 'Jungle patrol'),
               (0x17, 0x1A, 'Squad soldier'), (0x1B, 0x1B, 'Jungle patrol'), (0x1C, 0x1D, 'Squad soldier'),
               (0x1E, 0x1E, 'Jungle patrol'), (0x1F, 0x2B, 'Squad soldier'), (0x2C, 0x2F, 'Jungle patrol'),
               (0x30, 0x32, 'Horizontal effect'), (0x33, 0x33, 'TNT box'), (0x34, 0x37, 'Blast'),
               (0x38, 0x39, 'Villager'), (0x3A, 0x3A, 'Flat ground object'), (0x3B, 0x3E, 'Concealed sniper')))
KINDS1 = _ids(((0x00, 0x03, 'Sight'), (0x04, 0x0F, 'Tunnel rifleman'), (0x10, 0x15, 'Close attacker'),
               (0x16, 0x19, 'Tunnel projectile'), (0x1A, 0x1A, 'Tunnel impact'), (0x1B, 0x1E, 'Bunker flare'),
               (0x1F, 0x25, 'Water ambush')))
KINDS2 = _ids(((0x00, 0x0C, 'Squad soldier'), (0x0D, 0x0E, 'Arms-raised figure'), (0x0F, 0x16, 'Final blast'),
               (0x17, 0x23, 'Squad soldier'), (0x24, 0x26, 'Barnes'), (0x27, 0x2A, 'Jungle runner'),
               (0x2B, 0x37, 'Squad soldier'), (0x38, 0x38, 'Jungle runner')))
POSE = {0x724D: 'Squad soldier', 0x82D3: ('Jungle patrol', 'Villager')}     # jungle pose caller -> kind (0x5F9C)
SMALL = {0x8D97: 'Final round', 0x8D89: 'Thrown grenade', 0x8D7C: 'Thrown grenade', 0x8D6D: 'Thrown grenade'}
SHOT = 'Jungle round'
NONE = 'Final round'            # an id or pointer outside the tables above: unreachable (games/platoon.md)
# Plane states (three bits, P0 = bit 0): 7 transparent, 0 black; a section's colours take 1, 2, 4, 5, 6 in this
# order of palette colours (each state has a 0 in P0 or P1, so two planes show every touched pixel; white is 1
# everywhere, NONE's colour).
STATE_ORDER = (15, 10, 12, 13, 11, 14)
STATE_SLOTS = (1, 2, 4, 5, 6)


def section_kinds(ov):
    kinds = {0: set(KINDS0.values()) | {POSE[0x724D], SHOT} | set(POSE[0x82D3]),
             1: set(KINDS1.values()) | {'Bunker attacker'}, 2: set(KINDS2.values()) | set(SMALL.values())}[ov]
    return kinds | {NONE}


def states(ov):
    """Palette colour -> plane state in overlay ov."""
    cols = {COLOURS[k] for k in section_kinds(ov)}
    order = [c for c in STATE_ORDER if c in cols]
    if len(order) != len(cols) or len(order) > len(STATE_SLOTS):
        raise ValueError("overlay %d has colours the states cannot hold: %s" % (ov, sorted(cols)))
    return dict(zip(order, STATE_SLOTS))
GEND = {0: 0xE624, 1: 0xE634, 2: 0xE5CE}     # each overlay's buffer area start: its graphics end there (asm)
GAP = 6                         # interrupts between two uncopied draws that start a new draw cycle (asm newcyc)
# Bytes the colour runs switch off and back (overlay, address, original): the image OR of every masked store.
SWITCHED = ((0, 0x83F9, 0xB6), (0, 0x8512, 0xB1), (0, 0x7C2E, 0xB6), (0, 0x7C35, 0xB6),
            (1, 0x8C1B, 0xA6), (1, 0x8C1D, 0xB6), (1, 0x8C1E, 0x23),
            (2, 0x860F, 0xB0), (2, 0x8616, 0xB1), (2, 0x861D, 0xB2), (2, 0x8624, 0xB3), (2, 0x8788, 0xB6),
            (2, 0x8794, 0xB6), (2, 0x87A0, 0xB6), (2, 0x87AC, 0xB6), (2, 0x7B14, 0xB0), (2, 0x7B1B, 0xB1))

# (overlay, address, original bytes, hook symbol). Overlay None = resident code.
SITES = (
    (None, 0x6876, "F48268", "isr_h"),
    (0, 0x82F9, "F5F53A995F", "h_82f9"),
    (0, 0x7BF9, "DD7E00FECB", "h_7bf9"),
    (0, 0x812A, "F3ED738481", "h_c0"),
    (0, 0x856C, "2147583E09", "h_panel"),
    (1, 0x8BA6, "F5212383", "h_8ba6"),
    (1, 0x8A7C, "F3ED73D48A", "h_c1"),
    (1, 0x851F, "06090EFFEDA0", "h_851f"),
    (2, 0x84ED, "CDF284FBC9", "h_84ed"),
    (2, 0x8659, "CD5E86FBC9", "h_8659"),
    (2, 0x7A6A, "CD6F7AFBC9", "h_7a6a"),
    (2, 0x88E4, "ED733D8931", "h_c2"),
)
# The copies' exits the hooks jump to (LD SP,nn / EI / ...), checked as well.
EXITS = ((0, 0x8183, "31"), (1, 0x8AD3, "31"), (2, 0x893C, "31"))
# Patched-instruction interiors (bytes after each 3-byte JP that belonged to the displaced code).
INTERIORS = tuple((ov, a + 1, a + 2) for ov, a, _, _ in SITES)


def load_profile():
    return json.loads(PROFILE.read_text())


def _section_slots(snap):
    """(overlay in place, overlay stored from bank 3) from the game's own table at 0x704B / 0x704C."""
    return snap.banks[5][0x304B], snap.banks[5][0x304C]


def _locate(snap, overlay, addr):
    """(bank, offset) of a code byte: in place for the loaded overlay and resident code, else in the banks
    the exchange keeps it in (3/4 for the overlay named at 0x704C, 6/7 for the other)."""
    here, low = _section_slots(snap)
    if overlay is None or overlay == here:
        return {0x4000: 5, 0x8000: 2, 0xC000: 0}[addr & 0xC000], addr & 0x3FFF
    bank = 3 if overlay == low else 6
    off = addr - 0x7100
    return bank + off // 0x4000, off % 0x4000


def read(snap, overlay, addr, n):
    bank, off = _locate(snap, overlay, addr)
    return bytes(snap.banks[bank][off:off + n])


def state_of(kind, ov):
    return states(ov)[COLOURS[kind]]


def colour_data():
    """Alt ROM page bytes at COLOUR_ORG: T0 / T1 / T2 (64 each: id -> state in that overlay) and the seven C_
    states (jungle pose and shot kinds, overlay 2 small figures, NONE)."""
    def tab(kinds, ov):
        return bytes(state_of(kinds.get(i, NONE), ov) for i in range(64))
    tail = [state_of(k, 0) for k in (POSE[0x724D], POSE[0x82D3][0], POSE[0x82D3][1], SHOT)]
    tail += [state_of(SMALL[0x8D97], 2), state_of(SMALL[0x8D89], 2), state_of(NONE, 0)]
    if len({state_of(NONE, ov) for ov in (0, 1, 2)}) != 1:
        raise ValueError("NONE's colour needs one state in every overlay")
    return tab(KINDS0, 0) + tab(KINDS1, 1) + tab(KINDS2, 2) + bytes(tail)


def pixel_values(ov):
    """Plane state (0-7) -> sprite pattern value in overlay ov: 0 transparent (state 7, and states no colour
    uses), 1 black (state 0), else the colour's palette index."""
    v = [0] * 8
    v[0] = 1
    for pal, st in states(ov).items():
        v[st] = pal
    return v


def state_table(ov, values=None):
    """Page TPG + ov: for plane nibbles (P2 << 8 | P1 << 4 | P0) two bytes (+0, +0x1000) of four 4-bit pixels,
    left first; a pixel's state is its bit of P0, P1 (x 2) and P2 (x 4)."""
    values = values or pixel_values(ov)
    out = bytearray(8192)
    for idx in range(4096):
        p2, p1, p0 = idx >> 8, idx >> 4 & 15, idx & 15
        n = [values[(p0 >> (3 - k) & 1) | (p1 >> (3 - k) & 1) << 1 | (p2 >> (3 - k) & 1) << 2] for k in range(4)]
        out[idx] = n[0] << 4 | n[1]
        out[0x1000 + idx] = n[2] << 4 | n[3]
    return bytes(out)


def plane_page(snap, fill, isr_w):
    """A colour plane as seen at 0xE000-0xFFFF: the game's 0xE000-0xE5CD (graphics the draw routines read;
    the copy hook refreshes them at each section start), the buffer area filled, and the interrupt vector
    into isr_w."""
    page = bytearray(8192)
    g = GEND[_section_slots(snap)[0]] - 0xE000
    page[0:g] = snap.banks[0][0x2000:0x2000 + g]
    page[g:0x1D00] = bytes([fill]) * (0x1D00 - g)
    page[0x1DFD:0x1E00] = b"\xC3" + isr_w.to_bytes(2, "little")
    page[0x1EFF:0x1F01] = b"\xFD\xFD"
    return bytes(page)


class PlatoonPatch:
    name = "Platoon masked figures as hardware sprites"
    setup_call = 0xD000
    hook_page_data = b""
    uses_printer_buffer = False
    keep_printer_buffer = True
    tail_addr = TAIL_ADDR

    def __init__(self, native=False):
        hooks = load_profile()["hooks"]
        self.syms = {k: int(v, 16) for k, v in hooks["syms"].items()}
        rom = bytes.fromhex(hooks["rom"])
        if ROM_ORG + len(rom) > self.syms["REGS"]:
            raise ValueError("Platoon hooks overlap the register block")
        page = bytearray(z80tonex.rom48()[8192:])
        page[0:len(rom)] = rom
        data = colour_data()
        page[COLOUR_ORG - 0x2000:COLOUR_ORG - 0x2000 + len(data)] = data
        self.page = bytes(page)
        self.slot1 = (ALT_PAGE, self.syms["REGS"])
        self.altrom = (ROM_ORG, 0x4000)
        self.stub_extra = bytes.fromhex(hooks["setup"])
        self.native = native
        self.sites = [(ov, a, bytes.fromhex(old), b"\xC3" + self.syms[sym].to_bytes(2, "little"))
                      for ov, a, old, sym in SITES]
        if native:
            # Same machine set-up (alt ROM, sprites hidden), original game bytes.
            self.sites = []
        self.extra_banks = {12: self.page + bytes(8192)}

    def apply(self, snap):
        if not snap.is128:
            raise ValueError("Platoon expects a 128K snapshot")
        for ov, a, old, _ in SITES:
            if read(snap, ov, a, len(bytes.fromhex(old))) != bytes.fromhex(old):
                raise ValueError("unexpected Platoon code at %04X (overlay %s)" % (a, ov))
        for ov, a, old in EXITS:
            if read(snap, ov, a, 1) != bytes.fromhex(old):
                raise ValueError("unexpected Platoon copy exit at %04X (overlay %s)" % (a, ov))
        for ov, a, old in SWITCHED:
            if read(snap, ov, a, 1)[0] != old:
                raise ValueError("unexpected Platoon store byte at %04X (overlay %s)" % (a, ov))
        if read(snap, 1, 0x8C1F, 1)[0] not in (0x00, 0xB1):
            raise ValueError("unexpected Platoon overlay 1 draw mode at 8C1F")
        banks = {b: bytearray(snap.banks[b]) for b in range(8)}
        for ov, a, _, new in self.sites:
            bank, off = _locate(snap, ov, a)
            banks[bank][off:off + len(new)] = new
        if not self.native:
            banks[0][0x3E40:0x3E80] = bytes(0x40)      # hook state, 0xFE40-0xFE7F (IM 2 table, never read: bus 0xFF)
            isr_w = self.syms["isr_w"]
            plane = plane_page(snap, 0xFF, isr_w)
            self.extra_banks[P0PG // 2] = plane + plane                 # pages 32, 33: P0, P1
            self.extra_banks[HPG // 2] = bytes(8192) + plane            # pages 34, 35: hook work, P2
            self.extra_banks[TPG // 2] = state_table(0) + state_table(1)          # pages 40, 41
            self.extra_banks[TPG // 2 + 1] = state_table(2) + bytes(8192)         # page 42
        for b in range(8):
            snap.banks[b] = bytes(banks[b])


def build(source, output, native=False, tail=None):
    patch = PlatoonPatch(native)
    if tail is not None:
        patch.tail_addr = tail
    result = z80tonex.convert(str(source), str(output), patch=patch, quiet=True, keep_printer_buffer=True)
    path = Path(output)
    path.write_bytes(z80tonex.automap_off(path.read_bytes()))
    return patch, result


def is_platoon(snap):
    """128K and the profile's signature at the jungle figure routine (z80tonex.Z80Snapshot or skoolkit's)."""
    sig = load_profile()["signature"]
    addr, code = int(sig["addr"], 16), bytes.fromhex(sig["bytes"])
    if hasattr(snap, "is128") and hasattr(snap, "banks"):
        if not snap.is128:
            return False
        return bytes(snap.banks[2][addr - 0x8000:addr - 0x8000 + len(code)]) == code and all(
            read(snap, ov, a, len(bytes.fromhex(old))) == bytes.fromhex(old) for ov, a, old, _ in SITES)
    if getattr(snap, "machine", "48K") == "48K":
        return False
    return bytes(snap.memory[addr:addr + len(code)]) == code


def md5(path):
    return hashlib.md5(Path(path).read_bytes()).hexdigest()


# ---------------------------------------------------------------------------------------------- verification
# Masked stores of every figure routine: (overlay, pc) -> (name, decoder of destination, mask, image).
def _hl(r):
    return r[6] << 8 | r[7]


def _de(r):
    return r[4] << 8 | r[5]


def _from_hl(r, m):
    return _de(r), m[(_hl(r) - 2) & 0xFFFF], m[(_hl(r) - 1) & 0xFFFF]


def _mirrored(r, m):
    t = r[20] << 8                                  # alternate D: the mirror table
    return _de(r), m[t | m[(_hl(r) - 2) & 0xFFFF]], m[t | r[21]]


def _regs(mi, ii):
    return lambda r, m: (_hl(r), r[mi], r[ii])


def _table(mi, ii):
    return lambda r, m: (_hl(r), m[r[22] << 8 | r[mi]], m[r[22] << 8 | r[ii]])


STORES = {
    (0, 0x83FB): ("jungle figure", _from_hl), (0, 0x8513): ("jungle mirrored figure", _mirrored),
    (0, 0x7C30): ("jungle shot", _from_hl), (0, 0x7C37): ("jungle shot", _from_hl),
    (1, 0x8C20): ("overlay 1 figure", _from_hl),
    (2, 0x8611): ("overlay 2 figure", _regs(2, 18)), (2, 0x8618): ("overlay 2 figure", _regs(3, 19)),
    (2, 0x861F): ("overlay 2 figure", _regs(4, 20)), (2, 0x8626): ("overlay 2 figure", _regs(5, 21)),
    (2, 0x7B16): ("overlay 2 small figure", _regs(2, 18)), (2, 0x7B1D): ("overlay 2 small figure", _regs(3, 19)),
    (2, 0x878A): ("overlay 2 mirrored figure", _table(5, 21)), (2, 0x8796): ("overlay 2 mirrored figure", _table(4, 20)),
    (2, 0x87A2): ("overlay 2 mirrored figure", _table(3, 19)), (2, 0x87AE): ("overlay 2 mirrored figure", _table(2, 18)),
}
COPIES = {0x812F: (0x31, "jungle"), 0x8A81: (0xF9, "overlay 1"), 0x88E8: (0x31, "overlay 2")}


DRAWS = {(0, 0x82F9), (0, 0x7BF9), (1, 0x8BA6), (2, 0x84ED), (2, 0x8659), (2, 0x7A6A)}     # hooked draw entries


def kind_of(ov, pc, r, m):
    """The kind a hooked draw gets (the asm's col_ routines), from the registers and memory at its entry; None
    when its id or pointer is outside the tables (it then gets NONE's colour)."""
    def w(a):
        return m[a & 0xFFFF] | m[(a + 1) & 0xFFFF] << 8
    sp = r[12]
    if (ov, pc) == (0, 0x82F9):
        if w(sp) == 0x82F4:
            caller = w(sp + 6)
            if caller == 0x724D:
                return POSE[0x724D]
            if caller == 0x82D3:
                return POSE[0x82D3][1 if m[0x5F9C] else 0]
        return KINDS0.get(r[0])
    if (ov, pc) == (0, 0x7BF9):
        return SHOT
    if (ov, pc) == (1, 0x8BA6):
        if m[0x8C1F] == 0xB1 and 0x04 <= r[0] <= 0x09:
            return 'Bunker attacker'                # the same graphics in the bunker's OR mode (the same red)
        return KINDS1.get(r[0])
    if (ov, pc) in ((2, 0x84ED), (2, 0x8659)):
        return KINDS2.get(r[0])
    return SMALL.get(r[6] << 8 | r[7])


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the original recording and check the colour planes the hooks build: every masked figure store
    follows (old AND mask) OR image (overlay 1's OR mode adds the old byte, as its self-modified 0x8C1F
    does) with the image never on a set mask bit; each draw's kind from its entry (kind_of); planes P0-P2 run
    as the hooks run them (a plane whose bit is set in the draw's colour gets the store as it is, the others
    old AND mask, or old AND NOT image in OR mode). At every copy each pixel's plane state must equal the
    colour of the last draw whose image covers it (black where its mask hole is last), and the planes
    composed over the bytes they replaced must give the game's back buffer, bit for bit. A draw GAP or more
    interrupts after an uncopied one clears the planes first (newcyc); no cleared figure byte may still be
    on show at the next copy. Figure bytes the original leaves in the buffer after the next copy (cells the
    game does not restore) are counted; they stay on the ULA in the build as in the original."""
    from collections import Counter
    from . import rzx
    c, ex = Counter(), []
    st = {"P": {}, "col": {}, "base": {}, "prev": {}, "state": 1, "kind": None, "frm": 0, "drawf": 0, "pend": False,
          "dropped": {}, "last": {}}

    def hit(pc, sim):
        r, m = sim.registers, sim.memory
        ov = m[0x704B]
        if pc == 0x6876:                            # the interrupt handler (isr_h counts V_FRM)
            st["frm"] += 1
            return
        if (ov, pc) in DRAWS:
            if st["pend"] and st["frm"] - st["drawf"] >= GAP:      # newcyc: a new draw cycle, the planes cleared
                c["new_draw_cycles"] += 1
                st["dropped"].update({a: (st["last"][a], st["base"][a]) for a in st["P"]})
                st["P"], st["col"], st["base"] = {}, {}, {}
            st["pend"], st["drawf"] = True, st["frm"]
            k = kind_of(ov, pc, r, m)
            if k is None:
                c["off_sheet_draws!"] += 1
                if len(ex) < 5:
                    ex.append("draw outside the sheet: overlay %d at %04X, A %02X HL %04X" % (ov, pc, r[0], r[6] << 8 | r[7]))
                k = NONE
            st["kind"], st["state"] = k, state_of(k, ov)
            c["draws " + k] += 1
            return
        if pc in COPIES:
            if m[pc] != COPIES[pc][0]:
                return
            c["copies"] += 1
            for a, (was, scen) in st["dropped"].items():     # a cleared figure byte the copy still shows
                if a not in st["P"] and m[a] == was and was != scen:
                    c["dropped_visible!"] += 1
            st["dropped"], st["pend"], st["drawf"] = {}, False, st["frm"]
            if st.get("sec") != ov:                     # the hook empties the planes at a section's first copy
                st["sec"] = ov
                c["section_starts"] += 1
                st["P"], st["col"], st["base"], st["prev"] = {}, {}, {}, {}
                return
            P, col, base = st["P"], st["col"], st["base"]
            for a, (p0, p1, p2) in P.items():
                own = img = 0
                for k in range(8):
                    bit = 0x80 >> k
                    s = (1 if p0 & bit else 0) | (2 if p1 & bit else 0) | (4 if p2 & bit else 0)
                    if s != col[a][k]:
                        c["wrong_colour_pixels!"] += 1
                        if len(ex) < 5:
                            ex.append("copy %s %04X pixel %d: planes %d, last draw %d" % (COPIES[pc][1], a, k, s, col[a][k]))
                    if s != 7:
                        own |= bit
                        if s:
                            img |= bit
                            c["figure_pixels"] += 1
                        else:
                            c["black_pixels"] += 1
                comp = (base[a] & ~own) | img
                c["figure_bytes"] += 1
                if m[a] != comp:
                    c["wrong_pixels!"] += bin(m[a] ^ comp).count("1")
                    if len(ex) < 5:
                        ex.append("copy %s %04X: game %02X, planes %02X" % (COPIES[pc][1], a, m[a], comp))
            for a, (was, scen) in st["prev"].items():
                if a not in P and m[a] == was and was != scen:
                    c["unrestored_bytes"] += 1
            st["prev"] = {a: (m[a], base[a]) for a in P}
            st["P"], st["col"], st["base"] = {}, {}, {}
            return
        if ov == 1 and pc == 0x8523:                # the opaque column after the figures (hook h_851f)
            a = _de(r)
            if a in st["P"]:
                st["P"][a], st["col"][a], st["base"][a] = (255, 255, 255), [7] * 8, m[_hl(r)]
            return
        k = STORES.get((ov, pc))
        if k is None:
            return
        a, mk, im = k[1](r, m)
        old, new = m[a], r[0]
        orm = pc == 0x8C20 and m[0x8C1F] == 0xB1    # OR C: the original byte is kept as well
        want = (old & mk) | im | (old if orm else 0)
        c["stores"] += 1
        if new != want:
            c["formula!"] += 1
            if len(ex) < 5:
                ex.append("%s at %04X: %02X -> %02X, formula %02X" % (k[0], pc, old, new, want))
        if mk & im:
            c["image_on_mask!"] += 1
        if a not in st["P"]:
            st["base"][a], st["P"][a], st["col"][a] = old, (255, 255, 255), [7] * 8
        st["last"][a] = new
        s = st["state"]
        planes = []
        for b, p in enumerate(st["P"][a]):
            if s >> b & 1:
                planes.append(p | im if orm else (p & mk) | im)
            else:
                planes.append(p & ~im & 255 if orm else p & mk)
        st["P"][a] = tuple(planes)
        cl = st["col"][a]
        for k in range(8):
            bit = 0x80 >> k
            if im & bit:
                cl[k] = s
            elif not orm and not mk & bit:
                cl[k] = 0

    frames, err = rzx.trace(str(rzx_path), {pc for _, pc in STORES} | set(COPIES) | {0x8523} | {pc for _, pc in DRAWS} | {0x6876},
                            hit, stop=stop)
    c["frames"] = frames
    if err:
        c["desync!"] += 1
        ex.append(err)
    return (c, ex, {}) if collect else (c, ex)


HOOK_PASS = {"h_82f9_p": (0, 0x82F9), "h_7bf9_p": (0, 0x7BF9), "h_8ba6_p": (1, 0x8BA6), "h_84ed_p": (2, 0x84ED),
             "h_8659_p": (2, 0x8659), "h_7a6a_p": (2, 0x7A6A)}


def _dumps(ranges):
    return "".join("  dump_mem 0x%04X %d\n" % (a, min(4096, end - a)) for lo, end in ranges for a in range(lo, end, 4096))


def jnext_pictures(nex, work, start, frames, keys=(), card=None, values=None):
    """Run a build in headless JNext. At every copy dump the planes and the buffer and compare the next
    frame's picture: the ULA playfield equals the buffer, every pixel the planes hold agrees with the buffer
    (image 1, black 0), and the sprite layer equals the planes' states in their colours. At every draw the
    colour the hook chose equals the kind of its inputs (kind_of). -> Counter (failure keys end in '!')."""
    import os
    import re
    from collections import Counter
    from . import jnext
    syms = {k: int(v, 16) for k, v in load_profile()["hooks"]["syms"].items()}
    work = os.path.abspath(work)
    os.makedirs(work, exist_ok=True)
    s = jnext.Script(jnext.start_frame(nex))
    s.start_line(nex)
    for f, k, h in keys:
        s.hold(f, [k], h)
    planes = _dumps(((0x85C0, 0x9D00), (0xA5C0, 0xBD00), (0xC5C0, 0xDD00), (0xE5C0, 0xFD00), (0xFE60, 0xFEA0),
                     (0x7048, 0x7050)))
    s.rule('on execute %d do\n  log "PLANES F=${FRAME}"\n%send\n' % (syms["cp_m"], planes))
    for a in (0x8183, 0x8AD3, 0x893C):
        s.rule('on execute %d do\n  log "SHOWN F=${FRAME}"\nend\n' % a)
    state = _dumps(((0xFE60, 0xFEA0), (0xFFC0, 0x10000), (0x5F9C, 0x5F9D), (0x7048, 0x7050), (0x8C1F, 0x8C20)))
    for name in HOOK_PASS:
        s.rule('on execute %d do\n  log "DRAW %s"\n%send\n' % (syms[name], name, state))
    for f in range(start, start + frames):
        s.at(f, '  save_snapshot "%s/f%06d.jns"\n' % (work, f))
    s.exit_at(start + frames)
    c = Counter()
    if jnext.run_all([(nex, s.text(), work, start + frames, jnext.card(card), os.path.join(work, "home"))]) != [0]:
        c["jnext_run!"] += 1
        return c
    line_re = re.compile(r"\] (?:0x)?([\da-fA-F]{4}): ((?:[\da-fA-F]{2}(?: |$))+)")
    ev_re = re.compile(r"\] (PLANES|SHOWN) F=(\d+)|\] DRAW (\w+)")
    ups, draws, cur = [], [], None
    for line in open(os.path.join(work, "run.log")):
        m = ev_re.search(line)
        if m:
            if m.group(3):
                cur = {"draw": m.group(3), "mem": bytearray(65536)}
                draws.append(cur)
            elif m.group(1) == "PLANES":
                cur = {"mem": bytearray(65536)}
            elif cur is not None and "draw" not in cur:
                cur["shown"] = int(m.group(2))
                ups.append(cur)
                cur = None
            continue
        m = line_re.search(line)
        if m and cur is not None:
            a = int(m.group(1), 16)
            b = bytes.fromhex(m.group(2).replace(" ", ""))
            cur["mem"][a:a + len(b)] = b
    for d in draws:                             # the colour each draw got (pass 1: V_RUN = V_COL)
        m = d["mem"]
        if m[0xFE6A] != m[0xFE69]:
            continue
        ov, pc = HOOK_PASS[d["draw"]]
        if m[0x704B] != ov:
            c["draw_overlay!"] += 1
            continue
        sv, sp = 0xFE88, (m[0xFE60] | m[0xFE61] << 8) + 12
        r = [0] * 32
        r[0], r[6], r[7], r[12] = m[sv + 11], m[sv + 5], m[sv + 4], sp
        k = kind_of(ov, pc, r, m)
        c["draws"] += 1
        c["draws " + (k or "outside the sheet")] += 1
        if m[0xFE69] != state_of(k or NONE, ov):
            c["draw_colour!"] += 1
    off = jnext.start_frame(nex)
    for u in ups:
        p = "%s/f%06d.jns" % (work, u["shown"] - off)
        if not os.path.exists(p):
            continue
        fr, m = jnext.Frame(p), u["mem"]
        vals = (values or pixel_values)(m[0x704B])
        buf, end = m[0xFE70] | m[0xFE71] << 8, m[0xFE72] | m[0xFE73] << 8
        rows, a = {}, buf
        for _ in range(200):
            dst = m[a] | m[a + 1] << 8
            if dst < 0x5800:
                rows[(dst >> 8 & 7) | (dst >> 2 & 0x38) | (dst >> 5 & 0xC0)] = a + 2
            a += 36
            if m[a - 2] | m[a - 1] << 8 == end:
                break
        exp, bad_ula = {}, 0
        for y, ra in rows.items():
            for bx in range(32):
                ba = ra + bx
                p0, p1, p2, g = m[ba - 0x6000], m[ba - 0x4000], m[ba - 0x2000], m[ba]
                for k in range(8):
                    bit = 0x80 >> k
                    st = (1 if p0 & bit else 0) | (2 if p1 & bit else 0) | (4 if p2 & bit else 0)
                    if st == 7:
                        continue
                    exp[(bx * 8 + k, y)] = fr.spal[vals[st]]
                    if bool(g & bit) != bool(st):
                        c["plane_buffer_pixels!"] += 1
                sa = ((y & 0xC0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2) | bx
                bad_ula += fr.ula[sa] != m[ba]
        lay = fr.layer()
        c["pictures"] += 1
        c["figure_pixels"] += len(exp)
        c["wrong_sprite_pixels!"] += sum(1 for k in exp if lay.get(k) != exp[k]) + sum(1 for k in lay if k not in exp)
        if bad_ula:
            c["pictures_with_later_screen_writes"] += 1     # the squad panel or a message drawn after the copy
        c["most_sprites"] = max(c["most_sprites"], len(fr.sprites()))
        if fr.spal[1] != fr.upal[0]:
            c["palette!"] += 1
        for pal in states(m[0x704B]):
            if fr.spal[pal] != fr.upal[pal]:                # sprite and ULA ink 9-15: bright blue ... white
                c["palette!"] += 1
    c["updates"] = len(ups)
    return c


# (name, ((pok bank, address, value, original), ...)). Bank 8: the jungle code in place (banks 5 and 2); banks 6 and
# 3 at 0xC000 + (address - 0x7100): the tunnel / bunker and final overlays where the target stores them. Each
# option joins the same effect in every section that has it (games/platoon.md "Trainers").
TRAINERS = (
    ('Infinite ammo', ((8, 31011, 60, 183), (8, 31012, 119, 200), (6, 51374, 58, 205), (3, 51209, 182, 53))),
    ('Infinite grenades', ((8, 31143, 182, 53),)),
    ('Infinite hits', ((8, 31287, 182, 52), (6, 50842, 182, 52), (6, 51950, 182, 52), (6, 54211, 182, 52))),
    ('Infinite morale', ((8, 33166, 0, 237), (6, 49605, 0, 237), (6, 50170, 0, 237), (6, 55776, 0, 43))),
    ('Infinite time', ((3, 49688, 0, 1),)),
    ('Barnes falls in one hit', ((3, 49217, 1, 5),)),
    ('Five-minute airstrike', ((3, 49227, 5, 2),)),
)


def trainer_pok(source=None):
    """The checked 128K trainers (games/platoon.md "Trainers"), as an NXC POK with original bytes."""
    if source is not None:
        snap = z80tonex.Z80Snapshot(str(source))
        for name, pokes in TRAINERS:
            for bank, addr, _, old in pokes:
                b, off = ({0x4000: 5, 0x8000: 2}[addr & 0xC000], addr & 0x3FFF) if bank == 8 else (bank, addr - 0xC000)
                if snap.banks[b][off] != old:
                    raise ValueError("unexpected trainer byte for %s at bank %d %04X" % (name, b, off))
    lines = []
    for name, pokes in TRAINERS:
        lines.append("N" + name)
        for i, (bank, addr, new, old) in enumerate(pokes):
            lines.append("%s %d %d %d %d" % ("Z" if i == len(pokes) - 1 else "M", bank, addr, new, old))
    return "\n".join(lines + ["Y", ""])


def auto(a, z80, name, out, say):
    import os
    from . import nextboot, runchecks
    src, dest = Path(z80), Path(out)
    say("Engine    : Platoon, masked figures as hardware sprites over the original screen")
    for label, native, filename in (("Plain", True, name + ".nex"), ("Sprites", False, name + "_sprites.nex")):
        path = dest / filename
        patch, (snap, tail, body, _) = build(src, path, native)
        for nexload in (False, True):
            faults = nextboot.check(str(path), str(src), patch, (tail, tail + len(body)), nexload=nexload)
            if faults:
                say("Boot      : FAILED %s %s" % (filename, faults[:3]))
                return False
        say("%-10s: %s  %s  boot OK" % (label, filename, md5(path)))
    scr = src.parent / "loading.scr"
    if scr.is_file():
        # The original tape's picture (games/platoon.md "Target, loading and boot"), shown while patching.
        screen = scr.read_bytes()
        if hashlib.md5(screen).hexdigest() != LOADING_MD5:
            raise ValueError("Platoon loading screen differs")
        data = bytearray((dest / (name + "_sprites.nex")).read_bytes())
        data[10] = 2
        data[512:512] = screen
        (dest / (name + "_sprites_loading.nex")).write_bytes(data)
        say("Loading   : %s_sprites_loading.nex  %s" % (name, hashlib.md5(data).hexdigest()))
    if not getattr(a, "pok", None):
        p = dest / (name + "_trainers.pok")
        p.write_text(trainer_pok(src))
        a.pok = str(p)
    if not getattr(a, "publisher", None):
        a.publisher = "Ocean Software, 1988"
    if not getattr(a, "title", None):
        a.title = "Platoon"
    if not getattr(a, "target_file", None):
        a.target_file = "Platoon (1988)(Ocean)[128K].z80"
    patch = PlatoonPatch()
    ok = True
    for rec in a.rzx or []:
        counts, examples = verify(patch, rec, a.quick)
        failures = sum(v for k, v in counts.items() if k.endswith("!"))
        runchecks.measured(runchecks.RUN, "split_" + Path(rec).stem, counts["copies"], failures, why=str(dict(counts)))
        say("Verify    : %s %s: %s" % (Path(rec).name, "PASSED" if not failures else "FAILED", dict(counts)))
        if failures:
            say("            %s" % examples)
            ok = False
    if a.rzx and os.environ.get("NEXCLASH_JNEXT_CARD"):
        cases = unit_tests(patch, {"out": dest, "name": name, "source": str(src)})
        failures = sum(v for k, v in cases.items() if k.endswith("!"))
        runchecks.measured(runchecks.RUN, "jnext_pictures", cases["pictures"], failures, why=str(dict(cases)))
        say("Unit      : %s %s" % ("PASSED" if not failures else "FAILED", dict(cases)))
        ok = ok and not failures
    say("Result    : %s" % ("PASSED" if ok else "FAILED"))
    return ok


START_KEYS = ((300, "0", 10), (400, "space", 10), (500, "0", 10), (700, "K:FIRE", 10), (1000, "K:RIGHT", 100),
              (1200, "K:FIRE", 20), (1300, "K:LEFT", 100))


def unit_tests(patch, states, neg=True):
    """The built NEX in JNext (jungle play from the start), every site's and switched byte's guard, and a
    negative control: a build with the squad and patrol colours exchanged and its state table rotated
    must show wrong draw colours and wrong sprite pixels."""
    from collections import Counter
    out, name = Path(states["out"]), states["name"]
    c = Counter()
    c.update(jnext_pictures(str(out / (name + "_sprites.nex")), str(out / "jnext_pictures"), 1000, 300, START_KEYS))
    src = states.get("source")
    if src:
        guards = SITES + tuple((ov, a, o, None) for ov, a, o in EXITS) + \
            tuple((ov, a, "%02X" % o, None) for ov, a, o in SWITCHED) + ((1, 0x8C1F, "B1", None),)
        for ov, a, old, _ in guards:                    # each guard refuses a changed byte
            snap = z80tonex.Z80Snapshot(src)
            bank, off = _locate(snap, ov, a)
            raw = bytearray(snap.banks[bank])
            raw[off] ^= 0xFF
            snap.banks[bank] = bytes(raw)
            try:
                PlatoonPatch().apply(snap)
                c["guard_missed!"] += 1
            except ValueError:
                c["guards"] += 1
    if neg and states.get("source"):
        n = negative_control(states["source"])
        c["negative_draw_colours"] = n["draw_colour!"]
        c["negative_wrong_pixels"] = n["wrong_sprite_pixels!"]
        if not n["draw_colour!"] or not n["wrong_sprite_pixels!"]:
            c["negative_control_passed!"] += 1
    return c


def negative_control(source):
    """A build with the squad and patrol states exchanged in its colour data and its state table rotated,
    checked against the right kinds and values: -> its JNext Counter (draw_colour! and wrong_sprite_pixels!
    must be > 0)."""
    import tempfile
    global colour_data, state_table
    good_data, good_table = colour_data, state_table
    sq, pa = state_of(POSE[0x724D], 0), state_of(POSE[0x82D3][0], 0)

    def bad_data():
        d = bytearray(good_data())
        for i in list(range(64)) + list(range(192, 199)):    # the jungle's T0 and C_ states: squad and patrol exchanged
            d[i] = pa if d[i] == sq else sq if d[i] == pa else d[i]
        return bytes(d)

    def rotated(ov, values=None):
        v = pixel_values(ov)
        cols = [x for x in STATE_SLOTS if v[x]]
        w = list(v)
        for a, b in zip(cols, cols[1:] + cols[:1]):
            w[a] = v[b]
        return good_table(ov, w)
    try:
        colour_data, state_table = bad_data, rotated
        with tempfile.TemporaryDirectory(prefix="platoon-neg-") as tmp:
            build(source, Path(tmp) / "neg.nex")
            n = jnext_pictures(str(Path(tmp) / "neg.nex"), str(Path(tmp) / "pic"), 1000, 200, START_KEYS)
    finally:
        colour_data, state_table = good_data, good_table
    return n
