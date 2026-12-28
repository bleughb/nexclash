"""North Star (48K). The native compositor supplies the screen, poses and wipe stencil."""

import hashlib
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from . import enginekit, z80tonex
from .hooklib import CMP_R
from .detectors import north_star_SITES as SITES, north_star_load_profile as load_profile

CMP = CMP_R

PROFILE = Path(__file__).resolve().parent.parent / "docs/profiles/north_star.json"
ROM = 0x386E


# The fast paths fold whole native loops and the return from a ROM delay.
# Check even the instructions outside the three-byte jump at each site.
NATIVE_BLOCKS = (
    (0xA642, 0xA679, "ca923773e4587c0a4359fb70aa57f54649cef4a26d7bd7e98d55c3732e0787de"),
    (0xFB23, 0xFC58, "150c1a5d48dae4f2819aafd8763dbcae15f6fe7e64ad9ce9e6453e1ab58ef4c9"),
    (0xC06C, 0xC0B6, "af7e4c628bd1a2be1264ddb8dcb2bb536e11ef8ae90c36f7dd31996f6fa4f84f"),
    (0xBBC0, 0xBBD1, "8d0b5eb368b203c25b9bd6bd621a61643bbb9c4fb9d85a0b231e5f4c07303b39"),
    (0xC42F, 0xC43F, "095f53773b25bbd4ef78cfd6744b93193b366f64784d822be8ded05610e579c3"),
    (0xFC5B, 0xFCF1, "b2f4ccfc98bc450a41aa55b9af69b715c33252b5ea5bb6aa24dd1f5f6a5b529e"),
    (0xC93F, 0xC953, "93eea85887300a757e554ac437c7272b2227b741e9e205a4f05ecc9f0eb47f8a"),
    (0xC285, 0xC289, "c1b94d7d367b463dd36c75c7be5d0475d4be5117e684c4489095f8fca77a2220"),
)

# 1.1: the two clears outside play that left the figures on the screen. 0xC93F clears the whole screen for
# every menu page; 0xC286 clears the viewport when a game is left (CALL $C42F, as 0xC32C: the same gate).
CLEAR_SITES = (
    (0xC93F, "210040", 0xC3, "g_clear"),
    (0xC286, "cd2fc4", 0xCD, "g_final"),
)
# (site, where both machines must agree again): the whole clear up to its LDIR's end, and the call's return
CLEAR_CASES = ((0xC93F, 0xC951), (0xC286, 0xC289))


def word(value):
    return value.to_bytes(2, "little")


def work_page(code):
    page = bytearray(8192)
    page[: len(code)] = code
    idx = 0x1B00
    for y in range(32, 160, 16):
        for col in range(2, 30, 2):
            offset = ((y & 0xC0) << 5) + ((y & 0x38) << 2) + col
            page[idx : idx + 2] = word(0xA000 + offset)
            idx += 2
    for mask_ink in range(256):
        alpha, ink = divmod(mask_ink, 16)
        pixels = [0 if not (alpha >> bit) & 1 else 2 if (ink >> bit) & 1 else 1 for bit in (3, 2, 1, 0)]
        page[0x1C00 + mask_ink] = pixels[0] * 16 + pixels[1]
        page[0x1D00 + mask_ink] = pixels[2] * 16 + pixels[3]
    return bytes(page)


def strip_commands():
    """DMA rearm packets for the first 96 rows of the native viewport."""
    commands = bytearray()
    for y in range(32, 128):
        offset = (y & 7) * 256 + (y & 0x38) * 4 + (y & 0xC0) * 32 + 3
        commands.append(0x1D)
        commands.extend(word(0x8000 + offset))
        commands.append(0xAD)
        commands.extend(word(0x4000 + offset))
        commands.extend((0xCF, 0x87))
    return bytes(commands).ljust(8192, b"\0")


class NorthStarPatch:
    name = "North Star mirrored playfield and sprites"
    setup_call = 0xD000
    hook_page_data = b""
    uses_printer_buffer = False
    keep_printer_buffer = True
    tail_addr = 0x5B00
    max_tail = 0x54

    def __init__(self, native=False):
        hooks = load_profile()["hooks"]
        self.syms = {k: int(v, 16) for k, v in hooks["syms"].items()}
        rom = bytes.fromhex(hooks["rom"])
        self.stub_extra = bytes.fromhex(hooks["setup"])
        self.slot1 = (24, ROM + len(rom))
        self.altrom = (ROM, self.slot1[1] + 20)
        page = bytearray(z80tonex.rom48()[8192:])
        page[ROM - 8192 : ROM - 8192 + len(rom)] = rom
        self.page = bytes(page)
        self.extra_banks = {
            12: self.page + bytes(8192),
            13: work_page(bytes.fromhex(hooks["work"])) + strip_commands(),
        }
        self.sites = [
            (a, bytes.fromhex(old), bytes([op]) + word(self.syms[sym])) for a, old, op, sym in SITES + CLEAR_SITES
        ]

        if native:
            # Match the startup clock and ROM noise source of the sprite build.
            # All 48K game bytes remain original and all sprite slots are hidden.
            self.sites = []
            self.page = z80tonex.rom48()[8192:]
            self.extra_banks = {12: self.page + bytes(8192)}

    def apply(self, snap):
        if snap.is128:
            raise ValueError("North Star expects a 48K snapshot")
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        for start, stop, digest in NATIVE_BLOCKS:
            if hashlib.sha256(ram[start - 0x4000 : stop - 0x4000]).hexdigest() != digest:
                raise ValueError(f"unexpected North Star code at {start:04X}..{stop - 1:04X}")
        for a, old, new in self.sites:
            i = a - 0x4000
            if ram[i : i + len(old)] != old:
                raise ValueError(f"unexpected North Star code at {a:04X}")
            ram[i : i + len(new)] = new
        for i, bank in enumerate((5, 2, 0)):
            snap.banks[bank] = bytes(ram[i * 16384 : (i + 1) * 16384])


def build(source, output):
    result = z80tonex.convert(source, output, patch=NorthStarPatch(), quiet=True)
    path = Path(output)
    path.write_bytes(z80tonex.automap_off(path.read_bytes()))
    return result


TRAINERS = (
    ("Infinite lives", 0xBCF3, 0xB6, 0x35),
    ("Unlimited oxygen", 0xAD59, 0x95, 0x29),
    ("Safe enemy contact", 0xAF3D, 0xB1, 0x06),
)


def trainer_pok(source):
    snap = z80tonex.Z80Snapshot(str(source))
    lines = []
    for name, addr, new, old in TRAINERS:
        if snap.read(addr) != old:
            raise ValueError(f"unexpected trainer byte at {addr:04X}")
        lines.extend(("N" + name, f"Z 8 {addr} {new} {old}"))
    return "\n".join(lines + ["Y", ""])


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the recording, then run both complete machines at the native input ports."""
    from tools.north_star import verify as oracle

    path = Path(rzx_path)
    counts = Counter()
    examples = []
    states = {}
    with TemporaryDirectory(prefix="north-star-pair-") as tmp:
        work = Path(tmp)
        exe = oracle.compile_core(work, path.parent / "overspec-classic.zip")
        frames, crcs = oracle.capture(path, work, stop)
        runs = [
            oracle.measure(exe, work, label, frames * 2 + 60, patch=patch)
            for label in ("native", "candidate")
        ]
        try:
            copies, edges, error, wipes = oracle.compare(work, *runs, crcs)
        except ValueError as failure:
            counts["comparison!"] += 1
            examples.append(str(failure))
        else:
            counts.update(
                frames=frames,
                archive_copies=len(crcs),
                copies=copies,
                edges=edges,
                gap_error=error,
                wipes=wipes,
            )
        if collect:
            states = {"start": (work / "start.z80").read_bytes(), "reference": path.parent}
    return (counts, examples, states) if collect else (counts, examples)


def unit_tests(patch, states):
    """Exercise the idle RNG, actual trainer bytes and an inverted-pixel negative control."""
    from tools.north_star import verify as oracle

    folder = Path(states["reference"])
    idle = folder / "northstar-idle-start.z80"
    with TemporaryDirectory(prefix="north-star-cases-") as tmp:
        work = Path(tmp)
        exe = oracle.compile_core(work, folder / "overspec-classic.zip")
        runs = [
            oracle.measure(exe, work, label, 6500, ports=False, source=idle, patch=patch)
            for label in ("native", "candidate")
        ]
        copies, edges, error, wipes = oracle.compare(work, *runs)
        if not edges or not wipes:
            raise ValueError("unforced run missed the beeper or a death")
        wrong = oracle.negative_control(exe, work, idle, patch)
        guards = oracle.guards_and_trainers(exe, work, idle, trainer_pok(idle), patch)
    return Counter(
        copies=copies,
        edges=edges,
        gap_error=error,
        wipes=wipes,
        guards=guards,
        trainers=8,
        negative_pixels=wrong,
    )


def clear_case(patch, source, site, end):
    """One clear run from SITE to END on the game as dumped and on the patched game -> the differences in
    registers, T-states and memory, plus what the hook had to set and did not."""
    from skoolkit.simulator import Simulator
    from skoolkit.simutils import R, T
    from . import z80n

    runs = []
    for hooked in (False, True):
        snap = z80tonex.Z80Snapshot(str(source))
        if hooked:
            patch.apply(snap)
        mem = list(z80tonex.rom48()) + list(snap.banks[5] + snap.banks[2] + snap.banks[0])
        if hooked:
            mem[8192:16384] = patch.page
        # a pattern on the screen, so that a byte the clear leaves shows
        mem[0x4000:0x5B00] = [(i * 7 + 1) & 255 for i in range(6912)]
        regs = {"A": 0x45, "F": 0x3D, "BC": 0x1234, "DE": 0x5678, "HL": 0x9ABC, "SP": 0xFF00, "R": 0xF5,
                "^A": 0x11, "^F": 0x22, "IX": 0x2233, "IY": 0x5C3A, "PC": site}
        sim = Simulator(mem, registers=regs, state={"iff": 0})
        wrote = {}
        z80n.install(sim, wrote.__setitem__)
        for _ in range(100000):
            sim.run()
            if sim.registers[24] == end:
                break
        else:
            return ["%04X: never reached %04X" % (site, end)], {}
        runs.append((list(sim.registers[:28]), sim.memory[0x4000:0x10000], wrote))
    (r0, m0, _), (r1, m1, wrote) = runs
    faults = ["register %d: %X / %X" % (i, a, b) for i, (a, b) in enumerate(zip(r0, r1)) if a != b]
    sp = r0[12]
    hooked_bytes = {a + k for a, old, _ in patch.sites for k in range(len(old))}
    stray = [i + 0x4000 for i in range(len(m0))
             if m0[i] != m1[i] and i + 0x4000 not in hooked_bytes and not sp - 16 <= i + 0x4000 < sp]
    if stray:
        faults.append("memory differs at %s" % [hex(x) for x in stray[:4]])
    if wrote.get(0x15) != 0:
        faults.append("sprites not turned off")
    return faults, wrote


def clear_cases(patch, source):
    """The two clear hooks against the original, then two planted faults that must be caught: the R
    correction off by one, and the clear hook leaving the sprites on. -> (faults, lines)."""
    faults, lines = [], []
    for site, end in CLEAR_CASES:
        found, _ = clear_case(patch, source, site, end)
        faults += ["%04X: %s" % (site, f) for f in found]
        lines.append("Clear %04X: registers, T-states, memory and sprites off: %s" % (site, "PASSED" if not found else found))
    rom = bytes(patch.page)
    for label, old, new in (("R off by one", b"\xd6\x0a", b"\xd6\x0b"),
                            ("sprites left on", b"\xed\x91\x15\x00\xed\x91\x7f\x00\xf5",
                             b"\xed\x91\x15\x01\xed\x91\x7f\x00\xf5")):
        if rom.count(old) != 1:
            faults.append("planted fault %s: no place for it" % label)
            continue
        patch.page = rom.replace(old, new)
        found, _ = clear_case(patch, source, *CLEAR_CASES[0])
        patch.page = rom
        if not found:
            faults.append("planted fault not caught: " + label)
        lines.append("Planted   : %s: %s" % (label, "caught" if found else "NOT CAUGHT"))
    return faults, lines


def auto(a, z80, name, out, say):
    from . import nextboot, runchecks

    src, dest = Path(z80), Path(out)
    say("Engine    : North Star, original 48K playfield and hardware sprites")
    for label, patch, filename in [
        ("Plain", NorthStarPatch(native=True), name + ".nex"),
        ("Sprites", NorthStarPatch(), name + "_sprites.nex"),
    ]:
        path = dest / filename
        _, tail, body, _ = z80tonex.convert(
            str(src), str(path), 0x5B00, True, quiet=True, patch=patch, keep_printer_buffer=True
        )
        path.write_bytes(z80tonex.automap_off(path.read_bytes()))
        for nexload in (False, True):
            faults = nextboot.check(str(path), str(src), patch, (tail, tail + len(body)), nexload=nexload)
            if faults:
                raise ValueError(f"boot failed: {faults[:3]}")
        say(f"{label:<10}: {filename}  {hashlib.md5(path.read_bytes()).hexdigest()}  boot OK")
    faults, lines = clear_cases(NorthStarPatch(), src)
    for line in lines:
        say(line)
    runchecks.measured(runchecks.RUN, "clear_hooks", len(CLEAR_CASES) + 2, len(faults), why=str(faults))
    if faults:
        raise ValueError(f"clear hooks: {faults[:3]}")
    picture = src.parent / "north_star.scr"
    tape = src.with_suffix(".tap")
    if picture.is_file() or tape.is_file():
        # In the verified original TAP, the 6914-byte SCREEN$ block starts
        # at offset 115 (length, flag, 6912 data bytes, XOR checksum).
        screen = picture.read_bytes() if picture.is_file() else tape.read_bytes()[118:7030]
        if len(screen) != 6912 or hashlib.md5(screen).hexdigest() != "c65a36e6de854e30e0f454e1723cacda":
            raise ValueError("North Star tape screen differs")
        data = bytearray(path.read_bytes())
        data[10] = 2
        data[512:512] = screen
        (dest / (name + "_sprites_loading.nex")).write_bytes(data)
    pok = trainer_pok(src)
    if not getattr(a, "pok", None):
        trainers = dest / (name + "_trainers.pok")
        trainers.write_text(pok)
        a.pok = str(trainers)
    if not getattr(a, "publisher", None):
        a.publisher = "Gremlin Graphics Software, 1988"
    if not getattr(a, "title", None):
        a.title = "North Star"
    if not getattr(a, "target_file", None):
        a.target_file = "North Star (1988)(Gremlin Graphics Software).z80"
    if a.rzx:
        for recording in a.rzx:
            counts, examples, states = verify(patch, recording, a.quick, collect=1)
            failures = sum(value for key, value in counts.items() if key.endswith("!"))
            runchecks.measured(
                runchecks.RUN,
                "paired_" + Path(recording).stem,
                counts["copies"],
                failures,
                why=str(dict(counts)),
            )
            if failures:
                say(f"Verify    : FAILED: {examples}")
                return False
            say(f"Verify    : {Path(recording).name} PASSED: {dict(counts)}")
        cases = unit_tests(patch, states)
        runchecks.measured(runchecks.RUN, "native_idle", cases["copies"], why=str(dict(cases)))
        runchecks.measured(runchecks.RUN, "trainers_and_negative", cases["guards"] + 9, why=str(dict(cases)))
        say(f"Unit      : PASSED: {dict(cases)}")
        say("Result    : PASSED")
    return True
