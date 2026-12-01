"""Hysteria's sparse hardware sprite renderer for the retail and recording starts."""

import json
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from . import hysteria_atlas, hysteria_pace, hysteria_paint, nextboot, z80tonex
from .hooklib import CMP_R as CMP  # noqa: F401 - exported engine contract

PROFILE = Path(__file__).resolve().parents[1] / "docs/profiles/hysteria.json"
GATES = 0x6208
SCRATCH = 0xB900
# The native transition script supplies the text coordinates, width and terminator.
MESSAGE_HASH = "630bc18809ecd3d79dbd5c5c83f9b5a351a09912e93bc4acb6858c7be50edbaf"
GATE_DIGESTS = {
    "b3ab6982980fddf460a2f47adb428475ce9afa89092fd034499d017a35993f05",
    "fed6bfd65ee5da66fc0e409ea35bb6aa8096684702c5f059a84c2775f1fb683f",
}
# The terminal handover relies on these two native tests and their call order.
GAME_OVER_TESTS = {
    0x8EC6: bytes.fromhex("cd31a6cd559d"),
    0x9D5E: bytes.fromhex("3ac78ab7c2588f"),
    0x8F58: bytes.fromhex("3a029e3d32029e2030cd2aab"),
}
SCREEN_SHA256 = "62519cbff834478d3a87c963b3d5156b7a4fd3f0cd51c7ce9bf8da921e1b4ded"
TRAINERS = (("Infinite Energy", 44588, 201, 200), ("Move after contact", 38412, 0, 3))
LATE_SITES = {
    "ground", "sky", "middle", "low_band", "print8", "print1", "reset",
    "regular", "raw", "giant", "bolt", "effect",
}
SITES = (
    (0xA0F9, "ed73baaa", "regular"),
    (0x9995, "ed73baaa", "giant"),
    (0xA184, "ed73baaa", "effect"),
    (0xA232, "ed73baaa", "raw"),
    (0xA3E3, "21ba88", "ground"),
    (0xA794, "ed7bbaaa", "sky"),
    (0xA2AB, "ed7bbaaa", "middle"),
    (0xA47E, "ed7bbaaa", "low_band"),
    (0xA7DD, "fdcb0e56", "bolt"),
    (0xAB66, "cd86ab", "print8"),
    (0xAB7B, "cd3fad", "print1"),
    (0x8EC3, "cd8aa3", "begin"),
    (0x8EEA, "cd9f91", "normal"),
    (0x8F1D, "c3bf8e", "finish"),
    (0x8ECF, "cd67a7", "resume_turbo"),
    (0xA0D1, "cdf1ac", "opening_xy"),
    (0x8CF1, "cd8e91", "boot_gate"),
    (0x8CF7, "cd8e91", "leave_gate"),
    (0x8ECC, "cdb0a2", "scroll"),
    (0xAC34, "01ff17", "reset"),
)


def bitmap(x_byte, y):
    return (y & 192) * 32 + (y & 7) * 256 + (y & 56) * 4 + x_byte


def load_profile(retail=False):
    profile = PROFILE.with_name("hysteria_retail.json") if retail else PROFILE
    return json.loads(profile.read_text())


class HysteriaPatch:
    name = "Hysteria hardware sprites"
    setup_call = 0xD000
    hook_page_data = b""
    uses_printer_buffer = False
    keep_printer_buffer = True
    tail_addr = 0x8708
    max_tail = 80

    def __init__(self, enhanced=False, colours=None, holes=()):
        # Enhanced: the owner's painting (colours: a map, None for the build default).
        # holes: the verifier's negative control (hysteria_paint.build).
        self.enhanced = enhanced
        self.colours = colours
        self.holes = holes

    def _prepare(self, retail):
        self.retail = retail
        hooks = load_profile(retail)["hooks"]
        syms = {name: int(addr, 16) for name, addr in hooks["syms"].items()}
        syms["finish"] = syms["finish_uc"]
        self.retail_setup = syms["setup_retail"]
        self.gates = bytes.fromhex(hooks["rom"])
        self.scratch = bytes.fromhex(hooks["scratch"])
        setup = bytearray.fromhex(hooks["setup"])
        attributes, _, shimmer, _ = hysteria_atlas.kind_groups()
        # Palette offsets 1..12: one per figure colour.
        palette = hysteria_atlas.group_palette(attributes)
        at = syms["atlas_palette"] - 0xD000
        if len(palette) > 24 or any(setup[at : at + 24]):
            raise ValueError("unexpected Hysteria atlas palette area")
        setup[at : at + len(palette)] = palette
        self.stub_extra = bytes(setup)
        # MMU page 45: the per-tile figure lists, group attributes and code.
        kinds = bytearray(8192)
        for group, attr in enumerate(attributes, 1):
            kinds[syms["k_gattr"] - 0xC000 + group] = attr
            bright = bool(attr & 64)
            kinds[syms["k_gink"] - 0xC000 + group] = hysteria_atlas.ula_index(attr & 7, bright)
            kinds[syms["k_gpaper"] - 0xC000 + group] = hysteria_atlas.ula_index((attr >> 3) & 7, bright)
        kinds[syms["k_shimmer"] - 0xC000] = shimmer << 4
        # ZX81 colour option: every kind bright white with its black detail.
        # A kind with coloured ink (the bolt) uses group 14, which has no
        # coloured pieces: bright white ink on black.
        zx81 = hysteria_atlas.ZX81_GROUP
        white = attributes.index(0x78) + 1 if 0x78 in attributes else None
        for group, attr in enumerate(attributes, 1):
            target = zx81 if attr & 7 else white
            if target is None:
                raise ValueError("Hysteria's ZX81 mode needs a bright white kind")
            kinds[syms["k_gzx"] - 0xC000 + group] = target << 4
        kinds[syms["k_gattr"] - 0xC000 + zx81] = 0x47
        kinds[syms["k_gink"] - 0xC000 + zx81] = 15
        kinds[syms["k_gpaper"] - 0xC000 + zx81] = 1
        code = bytes.fromhex(hooks["kinds"])
        at = syms["push_candidate"] - 0xC000
        kinds[at : at + len(code)] = code
        self.kinds_page = bytes(kinds)
        work = bytearray(16384)
        code = bytes.fromhex(hooks["work"])
        work[: len(code)] = code
        # MMU page 31 follows the main renderer in page 30.
        aux = bytes.fromhex(hooks["aux"]) + bytes.fromhex(hooks["claim"])
        work[8192 : 8192 + len(aux)] = aux
        lookup = bytearray([255]) * 8192
        for y in range(192):
            for x in range(32):
                index = (y // 16) * 16 + x // 2
                addr = bitmap(x, y)
                lookup[addr] = index
                if not (x % 2 or y % 16):
                    offset = syms["addresses"] - 0x6000 + 2 * index
                    work[offset : offset + 2] = addr.to_bytes(2, "little")
        mask = bytearray(8192)
        self.extra_banks = {}
        # Private sprite attributes follow the pattern buffer in MMU page 32.
        mask[0x1B00:0x1C40] = bytes((0, 0, 0, 64, 128)) * 64
        # The raster sampler and its stack use on-chip bank 7 RAM.
        clock = bytes.fromhex(hooks["clock"])
        clock_bank = bytearray(16384)
        clock_bank[0x1B00 : 0x1B00 + len(clock)] = clock
        self.extra_banks[7] = bytes(clock_bank)
        directories, banks = hysteria_pace.tables(retail)
        self.extra_banks.update(banks)
        for name, indices in directories.items():
            offset = 8192 + syms[name] - 0x8000
            work[offset:offset + len(indices)] = indices
        self.extra_banks[16] = bytes(mask) + bytes(lookup)
        # Pages 34..41 hold the 128 possible ULA ink/paper/brightness pairs.
        # Each high nibble of coverage and image bits expands to four pixels.
        tables = bytearray()
        for attr in range(128):
            ink, paper = attr & 7, (attr >> 3) & 7
            bright = bool(attr & 64)
            ink += 8 if ink and bright else 1
            paper += 8 if paper and bright else 1
            for pair in ((8, 4), (2, 1)):
                for key in range(256):
                    cover, bits = divmod(key, 16)
                    left, right = (
                        (ink if bits & mask else paper) if cover & mask else 0
                        for mask in pair
                    )
                    tables.append(16 * left + right)
        for bank in range(4):
            start = bank * 16384
            self.extra_banks[17 + bank] = bytes(tables[start : start + 16384])
        calls = {"print1", "print8", "normal", "resume_turbo", "opening_xy", "boot_gate", "leave_gate"}
        late = syms["late_sites"] - 0x6000
        native = 8192 + syms["native_late"] - 0x2000
        self.sites = []
        for addr, old, name in SITES:
            opcode = 0xCD if name in calls else 0xC3
            jump = bytes([opcode]) + syms[name].to_bytes(2, "little")
            if name in LATE_SITES:
                work[late : late + 5] = addr.to_bytes(2, "little") + jump
                late += 5
                work[native : native + 5] = addr.to_bytes(2, "little") + bytes.fromhex(old)[:3]
                native += 5
            self.sites.append((addr, bytes.fromhex(old), jump, name))
        if self.enhanced:
            enhanced_work(work, retail)
        self.extra_banks[15] = bytes(work)

    def atlas_banks(self, read):
        """The atlas banks of this build: the 1.0 directory, strips, coloured pieces and figure-list
        page; an Enhanced build puts its directory, painted strips and code over them."""
        atlas = hysteria_atlas.build(read)
        page = hysteria_atlas.KINDS_PAGE
        bank = bytearray(atlas[page // 2])
        at = (page & 1) * 8192
        if any(bank[at : at + 8192]):
            raise ValueError("Hysteria figure lists overlap the atlas")
        bank[at : at + 8192] = self.kinds_page
        atlas[page // 2] = bytes(bank)
        if not self.enhanced:
            return atlas
        cmap = hysteria_paint.load_map() if self.colours is None else self.colours
        pages, table, shimmer, _ = hysteria_paint.build(read, cmap, self.holes)
        pages[page] = enhanced_kinds(self.kinds_page, table, shimmer, self.retail)
        hooks, syms = enhanced_hooks(self.retail)
        code = bytes.fromhex(hooks["ecode2"])
        if syms["e_code2_start"] != 0x2000 or hysteria_paint.CODE_PAGE in pages:
            raise ValueError("unexpected Hysteria Enhanced cell code page")
        pages[hysteria_paint.CODE_PAGE] = code.ljust(8192, b"\0")
        for number, data in pages.items():
            bank = bytearray(atlas.get(number // 2, bytes(16384)))
            at = (number & 1) * 8192
            bank[at : at + 8192] = data
            atlas[number // 2] = bytes(bank)
        return atlas

    def apply(self, snap):
        for addr, expected in GAME_OVER_TESTS.items():
            if bytes(snap.read(addr + i) for i in range(len(expected))) != expected:
                raise ValueError(f"unexpected Hysteria game-over test at {addr:04x}")
        self._prepare(retail=not snap.is128)
        bank_numbers = (5, 2, snap.port7ffd & 7 if snap.is128 else 0)
        pos = SCRATCH - 0x8000
        if any(snap.banks[2][pos : pos + len(self.scratch)]):
            raise ValueError("unexpected Hysteria scratch area at b900")
        if sha256(snap.banks[2][0xE79:0xE99]).hexdigest() != MESSAGE_HASH:
            raise ValueError("unexpected Hysteria transition script at 8e79")
        if snap.is128:
            # Preserve the recording's shadow screen and every byte outside
            # the private clock and stack area above its attributes.
            bank = bytearray(snap.banks[7])
            if any(bank[0x1B00:0x2000]):
                raise ValueError("unexpected Hysteria bank 7 clock or stack area")
            bank[0x1B00:0x2000] = self.extra_banks[7][0x1B00:0x2000]
            self.extra_banks[7] = bytes(bank)
        changes = {2: [(pos, self.scratch)]}
        for addr, old, new, name in self.sites:
            bank = bank_numbers[(addr - 0x4000) // 16384]
            pos = addr % 16384
            if snap.banks[bank][pos : pos + len(old)] != old:
                raise ValueError(f"unexpected Hysteria instruction at {addr:04x}")
            if name not in LATE_SITES:
                changes.setdefault(bank, []).append((pos, new))
        if not snap.is128:
            table = bytes((4 * i & 224) if i < 192 else 0 for i in range(256))
            if snap.banks[5][0x1B00:0x1C00] != table:
                raise ValueError("unrecognised retail row-address table")
        self.setup_call = 0xD000 if snap.is128 else self.retail_setup
        self.keep_printer_buffer = snap.is128
        start = GATES - 0x4000
        if sha256(snap.banks[5][start:0x2300]).hexdigest() not in GATE_DIGESTS:
            raise ValueError("unexpected Hysteria gate area at 6208")
        changes.setdefault(5, []).append((start, self.gates))
        self.extra_banks.update(self.atlas_banks(snap.read))
        for bank, sites in changes.items():
            data = bytearray(snap.banks[bank])
            for pos, new in sites:
                data[pos : pos + len(new)] = new
            snap.banks[bank] = bytes(data)


def enhanced_hooks(retail):
    hooks = load_profile(retail)["enhanced_hooks"]
    return hooks, {name: int(addr, 16) for name, addr in hooks["syms"].items()}


def enhanced_work(work, retail):
    """Enhanced: its activation, shimmer and bolt code in spare work RAM (MMU page 30), and five
    instructions redirected to it and to the tile code. Each patched instruction is checked first.
    The cell code goes in its own page (hysteria_paint.CODE_PAGE), mapped while a tile is made."""
    hooks, syms = enhanced_hooks(retail)
    for block, start in (("ework", "e_work_start"),):
        code = bytes.fromhex(hooks[block])
        at = syms[start] - 0x6000
        if any(work[at : at + len(code)]):
            raise ValueError("unexpected Hysteria work RAM at %04x" % syms[start])
        work[at : at + len(code)] = code
    patch = bytes.fromhex(hooks["epatch"])
    i = 0
    while i < len(patch):
        addr = int.from_bytes(patch[i : i + 2], "little")
        n = patch[i + 2]
        new = patch[i + 3 : i + 3 + n]
        pos = addr - 0x6000
        if not 0 <= pos < 8192 or work[pos] not in (0xCD, 0x3A, 0x1A, 0xFD):
            raise ValueError("unexpected Hysteria instruction at %04x for Enhanced" % addr)
        work[pos : pos + n] = new
        i += 3 + n


def enhanced_kinds(kinds_page, table, shimmer, retail):
    """MMU page 45 for Enhanced: the figure lists and their code as 1.0, the painted palettes at
    $CA00, the 4-bit mask tables at $CC00, the Enhanced tile code over the per-kind cell paths, and
    the hit shimmer's palette and strip page."""
    hooks, syms = enhanced_hooks(retail)
    page = bytearray(kinds_page)
    if any(page[0x0A00:0x1000]):
        raise ValueError("unexpected Hysteria figure-list page at ca00")
    page[0x0A00:0x0B00] = table
    page[0x0C00:0x1000] = hysteria_paint.nibble_tables()
    code = bytes.fromhex(hooks["ecode"])
    at = syms["e_code_start"] - 0xC000
    page[at : at + len(code)] = code
    group, strip_page = shimmer
    page[int(load_profile(retail)["hooks"]["syms"]["k_shimmer"], 16) - 0xC000] = group
    page[0x0B0A] = strip_page       # e_shimmer_page
    return bytes(page)


def build(source, output, enhanced=False, colours=None, holes=()):
    path = Path(output)
    patch = HysteriaPatch(enhanced, colours, holes)
    result = z80tonex.convert(str(source), str(path), patch=patch, quiet=True)
    image = bytearray(z80tonex.automap_off(path.read_bytes()))
    image[8] = 1  # Coloured atlas pages require an expanded-memory Next.
    path.write_bytes(image)
    return result


RECOLOUR = {"game": "hysteria", "output": "enhanced", "colours": "docs/profiles/hysteria_colours.json",
            "clear": True, "bg_clear": True, "outputs": ("enhanced", "enhanced_loading"),
            "note": "Hysteria Enhanced colours: the owner's painting. A figure pixel painted the sheet's "
                    "background grey is transparent: the native screen shows there."}


def colour_identity(peek):
    return hysteria_paint.colour_identity(peek)


def check_sheet(nex, layout):
    if [tuple(c) for c in layout.get("palette", [])] != list(hysteria_paint.SHEET_PALETTE):
        raise ValueError("this sheet has other swatches than the Hysteria Enhanced sheet")


def recolour(nex, cmap):
    """An Enhanced retail build with another painting: only its atlas banks change (directory,
    painted strips, palettes); the game never reads them."""
    from .recolour import banks, nex_peek, splice

    have = banks(nex)
    peek = nex_peek(nex)
    if hysteria_paint.graphics_md5(peek) != hysteria_paint.RETAIL_GRAPHICS_MD5:
        raise ValueError("not the original Hysteria snapshot's graphics")
    patch = HysteriaPatch(enhanced=True, colours=cmap)
    patch._prepare(retail=True)
    if have.get(15) != patch.extra_banks[15]:
        raise ValueError("not a Hysteria Enhanced build of this version (its renderer differs)")
    for addr, old, new, name in patch.sites:
        if name not in LATE_SITES and bytes(peek(addr + i) for i in range(len(new))) != new:
            raise ValueError("patch site %04x does not hold this build's hook" % addr)
    out, changed = splice(nex, patch.atlas_banks(peek))
    return out, {"banks changed": changed}


def is_hysteria(snap):
    if snap.machine not in ("48K", "128K"):
        return False
    if sha256(bytes(snap.memory[GATES:0x6300])).hexdigest() not in GATE_DIGESTS:
        return False
    if snap.machine == "128K" and any(snap.memory.banks[7][0x1B00:0x2000]):
        return False
    scratch_size = len(load_profile(retail=snap.machine == "48K")["hooks"]["scratch"]) // 2
    if any(snap.memory[SCRATCH : SCRATCH + scratch_size]):
        return False
    if sha256(bytes(snap.memory[0x8E79:0x8E99])).hexdigest() != MESSAGE_HASH:
        return False
    if any(bytes(snap.memory[addr:addr + len(old)]) != old for addr, old in GAME_OVER_TESTS.items()):
        return False
    return all(
        bytes(snap.memory[addr : addr + len(old) // 2]).hex() == old
        for addr, old, _ in SITES
    )


def verify(nex, source, region):
    """Compare the plain baseline after both supported loader starts."""
    return [
        (nexload, problem)
        for nexload in (False, True)
        for problem in nextboot.check(
            str(nex), str(source), tail=region, nexload=nexload
        )
    ]


def negative_printer_test(source):
    """Losing the printer table must be detected on the NEXLOAD path."""
    with TemporaryDirectory() as work:
        broken = Path(work) / "missing-table.nex"
        _, start, tail, _ = z80tonex.convert(
            str(source), str(broken), tail_req=0x8708, quiet=True
        )
        problems = nextboot.check(
            str(broken), str(source), tail=(start, start + len(tail)), nexload=True
        )
        return any(
            p[0] == "RAM differs" and all(0x5B00 <= a < 0x5C00 for a in p[2])
            for p in problems
        )


def unit_tests(source):
    original = z80tonex.Z80Snapshot(str(source))
    for addr, old, _ in SITES:
        if bytes(
            original.read(addr + i) for i in range(len(old) // 2)
        ) != bytes.fromhex(old):
            return False
    return negative_printer_test(source) and not enhanced_unit_tests(original.read)


def enhanced_unit_tests(read):
    """The painting's rules on the atlas, without emulation (on the owner's painting, whatever map the build
    reads: the selftest rebuilds with an empty one). -> list of failures."""
    bad = []
    cmap = hysteria_paint.load_map(hysteria_paint.COLOURS)
    defaults = hysteria_paint.kind_next8()
    figs = hysteria_paint.figures(read)
    paints = {fig: hysteria_paint.figure_paint(read, cmap, fig, defaults) for fig in figs}
    # An empty map is the 1.0 look: the kind's colour off the ink, black on it (a bolt the other way).
    for fig in figs:
        address, width, height, mode, kind = fig
        rows = hysteria_atlas.native_rows(read, address, width, height, mode)
        plain = hysteria_paint.figure_paint(read, {}, fig, defaults)
        for (x, y), colour in plain.items():
            ink = bool(rows[y][x // 8][1] & (0x80 >> x % 8))
            want = defaults[kind] if ink == (mode == "bolt") else 0
            if colour != want:
                bad.append("default colour %s %04X (%d, %d)" % (kind, address, x, y))
                break
        # Holes stay see-through: only covered pixels have paint.
        for (x, y) in paints[fig]:
            if not rows[y][x // 8][0] & (0x80 >> x % 8):
                bad.append("paint on a hole %s %04X (%d, %d)" % (kind, address, x, y))
                break
    # A painted transparent bit reads as transparent, and only that bit.
    key = next(k for k, e in cmap.items() if len(e) > 3 and e[3])
    bit = next(b for b in range(8) if cmap[key][3] & (0x80 >> b))
    kind, mode, address = key.split("/")
    if hysteria_paint.pixel_paint(cmap, kind, mode, int(address, 16), bit, False, 1) is not None:
        bad.append("transparent pixel %s bit %d drawn" % (key, bit))
    opaque = dict(cmap)
    opaque[key] = cmap[key][:3]
    if hysteria_paint.pixel_paint(opaque, kind, mode, int(address, 16), bit, False, 1) is None:
        bad.append("negative control: a cleared transparent bit still reads transparent")
    # Each figure fits its palette, and black is index 1 everywhere.
    kinds_of = {fig: fig[4] for fig in figs}
    assign, entries = hysteria_paint.pack_palettes(paints, kinds_of)
    # The base colours sit at the same indices in every palette, so a figure of only those
    # (group bit 0) shows the same under any palette offset.
    base = hysteria_paint.base_colours({f: {c for c in p.values() if c} for f, p in paints.items()}, kinds_of)
    if not base or any(cols[1:1 + len(base)] != base for cols in entries.values()):
        bad.append("base colours not at the same indices in every palette")
    for fig, group in assign.items():
        used = {c for c in paints[fig].values() if c}
        offsets = entries if group & 1 else {group >> 4: entries[group >> 4]}
        for offset, cols in offsets.items():
            if not used <= set(cols[1:]) or cols[0] != 0 or len(cols) > 15:
                bad.append("palette %d does not hold %s %04X" % (offset, fig[4], fig[0]))
    if 13 in entries:
        bad.append("palette 13 (black on black) used for paint")
    # The hit shimmer has a record of its own, found by its draw's key.
    pages, _, (group, page), _ = hysteria_paint.build(read, cmap)
    shimmer = [f for f in figs if f[:4] == hysteria_paint.SHIMMER_FIGURE]
    if len(shimmer) != 2 or page is None or group != assign[shimmer[-1]]:
        bad.append("hit shimmer record")
    # The 4-bit mask tables.
    tables = hysteria_paint.nibble_tables()
    if tables[0x0FF] != 0xFF or tables[0x080] != 0xF0 or tables[0x300 + 0x01] != 0x0F:
        bad.append("4-bit mask tables")
    return bad


def auto(a, z80, name, out, say):
    """Build both graphics modes and verify supplied recordings from their own start."""
    from . import hysteria_verify, runchecks
    from .phantis import loading_nex

    if getattr(a, "tape", None):
        say("Result    : FAILED. Hysteria uses the original snapshot as its patch target.")
        return False
    out = Path(out)
    source = Path(z80)
    snap = z80tonex.Z80Snapshot(str(source))
    plain = out / (name + ".nex")
    _, start, tail, _ = z80tonex.convert(
        str(source), str(plain), tail_req=0x8708, quiet=True, keep_printer_buffer=True
    )
    plain.write_bytes(z80tonex.automap_off(plain.read_bytes()))
    sprites = out / (name + "_sprites.nex")
    _, sprite_start, sprite_tail, _ = build(source, sprites)
    enhanced = out / (name + "_enhanced.nex")
    _, enhanced_start, enhanced_tail, _ = build(source, enhanced, enhanced=True)
    issues = verify(plain, source, (start, start + len(tail)))
    for image, patch, first, rest in ((sprites, HysteriaPatch(), sprite_start, sprite_tail),
                                      (enhanced, HysteriaPatch(enhanced=True), enhanced_start, enhanced_tail)):
        for loader in (False, True):
            issues.extend(nextboot.check(str(image), str(source), patch=patch,
                                         tail=(first, first + len(rest)), nexload=loader))
        issues.extend(nextboot.automap_check(image))
    say(f"Plain     : {plain.name}")
    say(f"Sprites   : {sprites.name}")
    say(f"Enhanced  : {enhanced.name} (the owner's painting, docs/profiles/hysteria_colours.json)")
    say("Boot      : " + (f"MISMATCH {issues}" if issues else "simulated direct and NEXLOAD OK"))
    if issues or not unit_tests(source):
        say("Result    : FAILED boot or native byte checks")
        return False
    say("Unit      : native sites, lost printer-table control and Enhanced paint rules passed")

    screen = source.with_name("hysteria-loading.scr")
    if screen.is_file():
        scr = screen.read_bytes()
        if sha256(scr).hexdigest() != SCREEN_SHA256:
            raise ValueError("Unexpected Hysteria loading picture")
        (out / (name + "_sprites_loading.nex")).write_bytes(loading_nex(sprites.read_bytes(), scr))
        (out / (name + "_enhanced_loading.nex")).write_bytes(loading_nex(enhanced.read_bytes(), scr))
    elif not getattr(a, "no_nxc", False):
        raise ValueError("Place the original hysteria-loading.scr beside the snapshot to package Hysteria")
    if not getattr(a, "no_nxc", False) and not getattr(a, "pok", None):
        pok = out / (name + "_trainers.pok")
        lines = []
        for label, addr, value, old in TRAINERS:
            if snap.read(addr) != old:
                raise ValueError(f"Unexpected trainer byte at {addr:04x}")
            lines.extend([f"N{label}", f"Z 8 {addr} {value} {old}"])
        pok.write_text("\n".join(lines + ["Y", ""]))
        a.pok = str(pok)
    if not a.rzx:
        say("Result    : rebuilt plain and sprite outputs")
        return True

    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        binary = hysteria_verify.probe_binary(work)
        for mode, tag in ((False, ""), (True, " Enhanced")):
            for recording in a.rzx:
                colours = []
                count, summary = hysteria_verify.recording_pair(binary, work, recording, a.quick, colours, mode)
                say(f"Verify    : {Path(recording).name}{tag} {count} frames -> IDENTICAL ({summary})")
                for line in colours:
                    say(f"Colours   : {line}")
                runchecks.measured(runchecks.RUN, "Hysteria recording" + tag, count, why=summary)
            if snap.is128:
                continue
            image = enhanced if mode else sprites
            paint = hysteria_verify.paint_file(work, source) if mode else None
            colours = []
            summary = hysteria_verify.compare(binary, work, plain, image, "retail", 17500, colours, paint)
            say(f"Verify    : retail{tag} game over and two restarts -> IDENTICAL ({summary})")
            for line in colours:
                say(f"Colours   : {line}")
            runchecks.measured(runchecks.RUN, "Hysteria retail restarts" + tag, 3, why=summary)
            # The game's COLOUR option on ZX81: every figure bright white.
            colours = []
            summary = hysteria_verify.compare(binary, work, plain, image, "retail-zx81", 14000, colours, paint)
            say(f"Verify    : retail{tag} with the ZX81 colour option, three games -> IDENTICAL ({summary})")
            for line in colours:
                say(f"Colours   : {line}")
            runchecks.measured(runchecks.RUN, "Hysteria retail ZX81 option" + tag, 3, why=summary)
        if a.rzx:
            for line in hysteria_verify.negative_controls(binary, work, a.rzx[0]):
                say(f"Control   : {line}")
            runchecks.measured(runchecks.RUN, "Hysteria Enhanced negative controls", 2,
                               why="ring shown again and holes filled: both refused")
    say("Result    : PASSED")
    return True


if __name__ == "__main__":
    import sys

    build(*sys.argv[1:])
