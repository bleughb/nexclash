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
ZPG, FPG, HPG = 32, 33, 34      # planes Z and F, hook work page (asm)
TPG = 40                        # 16 pages of nibble tables, attribute / 16 (asm)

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


def colour_tables():
    """Attribute -> sprite palette index of ink (first 256) and paper: black 1, normal 2-8, bright 9-15."""
    def idx(c, bright):
        return 1 if c == 0 else c + 1 + (7 if bright else 0)
    return bytes(idx(a & 7, a & 0x40) for a in range(256)) + bytes(idx((a >> 3) & 7, a & 0x40) for a in range(256))


def pair_tables():
    """Hook work page start: per attribute 16 bytes, pixel pair z1 z0 f1 f0 -> two nibbles (left high): ink where
    z, paper where f is clear, transparent (0) otherwise."""
    t = colour_tables()
    out = bytearray()
    for a in range(256):
        ink, paper = t[a], t[256 + a]
        def nib(z, f):
            return ink if z else (paper if not f else 0)
        for i in range(16):
            z1, z0, f1, f0 = i >> 3 & 1, i >> 2 & 1, i >> 1 & 1, i & 1
            out.append(nib(z1, f1) << 4 | nib(z0, f0))
    return bytes(out)


def nibble_tables():
    """Pages TPG..TPG+15: attribute a at page a // 16, offset (a % 16) * 0x200: for a nibble pair (z << 4 | f)
    two bytes (+0, +0x100) of four 4-bit pixels, left first: ink where z, paper where f is clear, else 0."""
    t = colour_tables()
    out = bytearray(16 * 8192)
    for a in range(256):
        ink, paper = t[a], t[256 + a]
        base = (a // 16) * 8192 + (a % 16) * 0x200
        for idx in range(256):
            zn, fn = idx >> 4, idx & 15
            n = [ink if zn >> (3 - k) & 1 else (paper if not fn >> (3 - k) & 1 else 0) for k in range(4)]
            out[base + idx] = n[0] << 4 | n[1]
            out[base + 0x100 + idx] = n[2] << 4 | n[3]
    return bytes(out)


def plane_page(snap, fill, isr_w):
    """Plane Z (fill 0) or F (fill 0xFF) as seen at 0xE000-0xFFFF: the game's 0xE000-0xE5CD (overlay 2 reads
    graphics there), the buffer area filled, and the interrupt vector into isr_w."""
    page = bytearray(8192)
    page[0:0x5CE] = snap.banks[0][0x2000:0x25CE]
    page[0x5CE:0x1D00] = bytes([fill]) * (0x1D00 - 0x5CE)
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
        page[0x1E00:0x2000] = colour_tables()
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
        banks = {b: bytearray(snap.banks[b]) for b in range(8)}
        for ov, a, _, new in self.sites:
            bank, off = _locate(snap, ov, a)
            banks[bank][off:off + len(new)] = new
        if not self.native:
            banks[0][0x3E40:0x3E80] = bytes(0x40)      # hook state, 0xFE40-0xFE7F (IM 2 table, never read: bus 0xFF)
            isr_w = self.syms["isr_w"]
            self.extra_banks[ZPG // 2] = plane_page(snap, 0, isr_w) + plane_page(snap, 0xFF, isr_w)
            self.extra_banks[HPG // 2] = bytes(16384)
            tables = nibble_tables()
            for k in range(8):
                self.extra_banks[TPG // 2 + k] = tables[k * 16384:(k + 1) * 16384]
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


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the original recording and check the split the hooks make: every masked figure store follows
    (old AND mask) OR image (overlay 1's OR mode adds the old byte, as its self-modified 0x8C1F does), planes
    Z / F built from those stores and composed over the bytes they replaced give the game's back buffer at
    every copy, bit for bit. Figure bytes the original leaves in the buffer after the next copy (cells the game
    does not restore) are counted; they stay on the ULA in the build as in the original."""
    from collections import Counter
    from . import rzx
    c, ex = Counter(), []
    st = {"Z": {}, "F": {}, "base": {}, "prev": {}}

    def hit(pc, sim):
        r, m = sim.registers, sim.memory
        ov = m[0x704B]
        if pc in COPIES:
            if m[pc] != COPIES[pc][0]:
                return
            c["copies"] += 1
            if st.get("sec") != ov:                     # the hook empties the planes at a section's first copy
                st["sec"] = ov
                c["section_starts"] += 1
                st["Z"], st["F"], st["base"], st["prev"] = {}, {}, {}, {}
                return
            Z, F, base = st["Z"], st["F"], st["base"]
            for a in Z:
                own = (Z[a] | ~F[a]) & 255
                comp = (base[a] & ~own) | (Z[a] & own)
                c["figure_bytes"] += 1
                c["figure_pixels"] += bin(own).count("1")
                if m[a] != comp:
                    c["wrong_pixels!"] += bin(m[a] ^ comp).count("1")
                    if len(ex) < 5:
                        ex.append("copy %s %04X: game %02X, planes %02X" % (COPIES[pc][1], a, m[a], comp))
            for a, (was, scen) in st["prev"].items():
                if a not in Z and m[a] == was and was != scen:
                    c["unrestored_bytes"] += 1
            st["prev"] = {a: (m[a], base[a]) for a in Z}
            st["Z"], st["F"], st["base"] = {}, {}, {}
            return
        if ov == 1 and pc == 0x8523:                # the opaque column after the figures (hook h_851f)
            a = _de(r)
            if a in st["Z"]:
                st["Z"][a], st["F"][a], st["base"][a] = 0, 255, m[_hl(r)]
            return
        k = STORES.get((ov, pc))
        if k is None:
            return
        a, mk, im = k[1](r, m)
        old, new = m[a], r[0]
        want = (old & mk) | im
        if pc == 0x8C20 and m[0x8C1F] == 0xB1:      # OR C: the original byte is kept as well
            want |= old
        c["stores"] += 1
        if new != want:
            c["formula!"] += 1
            if len(ex) < 5:
                ex.append("%s at %04X: %02X -> %02X, formula %02X" % (k[0], pc, old, new, want))
        if a not in st["Z"]:
            st["base"][a], st["Z"][a], st["F"][a] = old, 0, 255
        zin, fin = st["Z"][a], st["F"][a]
        st["Z"][a] = (zin & mk) | im | (zin if pc == 0x8C20 and m[0x8C1F] == 0xB1 else 0)
        st["F"][a] = (fin & mk) | im | (fin if pc == 0x8C20 and m[0x8C1F] == 0xB1 else 0)

    frames, err = rzx.trace(str(rzx_path), {pc for _, pc in STORES} | set(COPIES) | {0x8523}, hit, stop=stop)
    c["frames"] = frames
    if err:
        c["desync!"] += 1
        ex.append(err)
    return (c, ex, {}) if collect else (c, ex)


def jnext_pictures(nex, work, start, frames, keys=(), card=None, tabs=None):
    """Run a build in headless JNext; at every copy dump planes and buffer, and compare the next frame's
    picture: the ULA playfield equals the buffer and the sprite layer equals the figure pixels in their cells'
    colours. -> Counter (failure keys end in '!')."""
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
    dumps = "".join("  dump_mem 0x%04X 4096\n" % a for a in (0x8000, 0x9000, 0xA000, 0xB000, 0xE000, 0xF000))
    s.rule('on execute %d do\n  log "PLANES F=${FRAME}"\n%send\n' % (syms["cp_m"], dumps))
    for a in (0x8183, 0x8AD3, 0x893C):
        s.rule('on execute %d do\n  log "SHOWN F=${FRAME}"\nend\n' % a)
    for f in range(start, start + frames):
        s.at(f, '  save_snapshot "%s/f%06d.jns"\n' % (work, f))
    s.exit_at(start + frames)
    c = Counter()
    if jnext.run_all([(nex, s.text(), work, start + frames, jnext.card(card), os.path.join(work, "home"))]) != [0]:
        c["jnext_run!"] += 1
        return c
    line_re = re.compile(r"\] (?:0x)?([\da-fA-F]{4}): ((?:[\da-fA-F]{2}(?: |$))+)")
    ev_re = re.compile(r"\] (PLANES|SHOWN) F=(\d+)")
    ups, cur = [], None
    for line in open(os.path.join(work, "run.log")):
        m = ev_re.search(line)
        if m:
            if m.group(1) == "PLANES":
                cur = {"mem": bytearray(65536)}
            elif cur is not None:
                cur["shown"] = int(m.group(2))
                ups.append(cur)
                cur = None
            continue
        m = line_re.search(line)
        if m and cur is not None:
            a = int(m.group(1), 16)
            b = bytes.fromhex(m.group(2).replace(" ", ""))
            cur["mem"][a:a + len(b)] = b
    tabs = tabs or colour_tables()
    off = jnext.start_frame(nex)
    for u in ups:
        p = "%s/f%06d.jns" % (work, u["shown"] - off)
        if not os.path.exists(p):
            continue
        fr, m = jnext.Frame(p), u["mem"]
        buf, end = m[0xFE70] | m[0xFE71] << 8, m[0xFE72] | m[0xFE73] << 8
        rows, attrow, a = {}, {}, buf
        for _ in range(200):
            dst = m[a] | m[a + 1] << 8
            if dst >= 0x5800:
                attrow[(dst - 0x5800) >> 5] = a + 2
            else:
                rows[(dst >> 8 & 7) | (dst >> 2 & 0x38) | (dst >> 5 & 0xC0)] = a + 2
            a += 36
            if m[a - 2] | m[a - 1] << 8 == end:
                break
        exp, bad_ula = {}, 0
        for y, ra in rows.items():
            at = attrow.get(y >> 3)
            for bx in range(32):
                ba = ra + bx
                z, f = m[ba - 0x6000], m[ba - 0x4000]
                attr = m[at + bx] if at else 7
                for k in range(8):
                    bit = 0x80 >> k
                    if z & bit:
                        exp[(bx * 8 + k, y)] = fr.spal[tabs[attr]]
                    elif not f & bit:
                        exp[(bx * 8 + k, y)] = fr.spal[tabs[256 + attr]]
                sa = ((y & 0xC0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2) | bx
                bad_ula += fr.ula[sa] != m[ba]
        lay = fr.layer()
        c["pictures"] += 1
        c["figure_pixels"] += len(exp)
        c["wrong_sprite_pixels!"] += sum(1 for k in exp if lay.get(k) != exp[k]) + sum(1 for k in lay if k not in exp)
        if bad_ula:
            c["pictures_with_later_screen_writes"] += 1     # the squad panel or a message drawn after the copy
        c["most_sprites"] = max(c["most_sprites"], len(fr.sprites()))
        for col in range(1, 8):
            for br in (0, 1):
                if fr.spal[tabs[col | br << 6]] != fr.upal[col + 8 * br]:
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
    """The built NEX in JNext (jungle play from the start), every site's guard, and a negative control: a
    build whose ink and paper tables are exchanged must show wrong sprite pixels."""
    from collections import Counter
    out, name = Path(states["out"]), states["name"]
    c = Counter()
    c.update(jnext_pictures(str(out / (name + "_sprites.nex")), str(out / "jnext_pictures"), 1000, 300, START_KEYS))
    src = states.get("source")
    if src:
        for ov, a, old, _ in SITES + tuple((ov, a, o, None) for ov, a, o in EXITS):  # each guard refuses a changed byte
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
        c["negative_wrong_pixels"] = n
        if not n:
            c["negative_control_passed!"] += 1
    return c


def negative_control(source):
    """A build with ink and paper exchanged, checked against the right tables: -> wrong sprite pixels (must be > 0)."""
    import tempfile
    global colour_tables
    good = colour_tables
    right = good()
    try:
        colour_tables = lambda: right[256:] + right[:256]
        with tempfile.TemporaryDirectory(prefix="platoon-neg-") as tmp:
            build(source, Path(tmp) / "neg.nex")
            n = jnext_pictures(str(Path(tmp) / "neg.nex"), str(Path(tmp) / "pic"), 1000, 200, START_KEYS, tabs=right)
    finally:
        colour_tables = good
    return n["wrong_sprite_pixels!"]
