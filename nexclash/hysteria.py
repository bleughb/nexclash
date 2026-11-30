"""Hysteria's sparse hardware sprite renderer for the retail and recording starts."""

import json
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from . import hysteria_atlas, hysteria_pace, nextboot, z80tonex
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

    def _prepare(self, retail):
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
        self.extra_banks[15] = bytes(work)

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
        atlas = hysteria_atlas.build(snap.read)
        page = hysteria_atlas.KINDS_PAGE
        bank = bytearray(atlas[page // 2])
        at = (page & 1) * 8192
        if any(bank[at : at + 8192]):
            raise ValueError("Hysteria figure lists overlap the atlas")
        bank[at : at + 8192] = self.kinds_page
        atlas[page // 2] = bytes(bank)
        self.extra_banks.update(atlas)
        for bank, sites in changes.items():
            data = bytearray(snap.banks[bank])
            for pos, new in sites:
                data[pos : pos + len(new)] = new
            snap.banks[bank] = bytes(data)


def build(source, output):
    path = Path(output)
    patch = HysteriaPatch()
    result = z80tonex.convert(str(source), str(path), patch=patch, quiet=True)
    image = bytearray(z80tonex.automap_off(path.read_bytes()))
    image[8] = 1  # Coloured atlas pages require an expanded-memory Next.
    path.write_bytes(image)
    return result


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
    return negative_printer_test(source)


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
    issues = verify(plain, source, (start, start + len(tail)))
    for loader in (False, True):
        issues.extend(nextboot.check(str(sprites), str(source), patch=HysteriaPatch(),
                                     tail=(sprite_start, sprite_start + len(sprite_tail)), nexload=loader))
    issues.extend(nextboot.automap_check(sprites))
    say(f"Plain     : {plain.name}")
    say(f"Sprites   : {sprites.name}")
    say("Boot      : " + (f"MISMATCH {issues}" if issues else "simulated direct and NEXLOAD OK"))
    if issues or not unit_tests(source):
        say("Result    : FAILED boot or native byte checks")
        return False
    say("Unit      : native sites and lost printer-table control passed")

    screen = source.with_name("hysteria-loading.scr")
    if screen.is_file():
        scr = screen.read_bytes()
        if sha256(scr).hexdigest() != SCREEN_SHA256:
            raise ValueError("Unexpected Hysteria loading picture")
        (out / (name + "_sprites_loading.nex")).write_bytes(loading_nex(sprites.read_bytes(), scr))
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
        for recording in a.rzx:
            colours = []
            count, summary = hysteria_verify.recording_pair(binary, work, recording, a.quick, colours)
            say(f"Verify    : {Path(recording).name} {count} frames -> IDENTICAL ({summary})")
            for line in colours:
                say(f"Colours   : {line}")
            runchecks.measured(runchecks.RUN, "Hysteria recording", count, why=summary)
        if not snap.is128:
            colours = []
            summary = hysteria_verify.compare(binary, work, plain, sprites, "retail", 17500, colours)
            say(f"Verify    : retail game over and two restarts -> IDENTICAL ({summary})")
            for line in colours:
                say(f"Colours   : {line}")
            runchecks.measured(runchecks.RUN, "Hysteria retail restarts", 3, why=summary)
            # The game's COLOUR option on ZX81: every figure bright white.
            colours = []
            summary = hysteria_verify.compare(binary, work, plain, sprites, "retail-zx81", 14000, colours)
            say(f"Verify    : retail with the ZX81 colour option, three games -> IDENTICAL ({summary})")
            for line in colours:
                say(f"Colours   : {line}")
            runchecks.measured(runchecks.RUN, "Hysteria retail ZX81 option", 3, why=summary)
    say("Result    : PASSED")
    return True


if __name__ == "__main__":
    import sys

    build(*sys.argv[1:])
