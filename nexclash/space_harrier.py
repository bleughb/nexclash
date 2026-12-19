"""Build the experimental atlas NEX from the original Elite Systems retail snapshot."""

import argparse
import hashlib
import json
import tempfile
from pathlib import Path
from struct import pack

from . import nxc, z80tonex
from .enginekit import with_screen
from .machine import Machine
from .space_harrier_atlas import WORK, build

ROOT = Path(__file__).resolve().parents[1]
RETAIL_MD5 = "016f0165b184de742cd25977efa06bfe"


class AtlasPatch:
    uses_printer_buffer = True
    hook_page_data = b""

    def __init__(self, pages, cached=False, painted=False):
        profile = "space_harrier_cached" if cached else "space_harrier_atlas"
        if painted:
            profile = "space_harrier_painted"
        hooks = json.loads(
            (ROOT / "docs/profiles" / f"{profile}.json").read_text()
        )["hooks"]
        self.symbols = {key: int(value, 16) for key, value in hooks["syms"].items()}
        self.setup_call = self.symbols["setup"]
        self.stub_extra = bytes.fromhex(hooks["setup"])
        self.extra_banks = {}
        for page, data in (pages | {WORK: bytes.fromhex(hooks["work"])}).items():
            bank = self.extra_banks.setdefault(page // 2, bytearray(16384))
            offset = (page % 2) * 8192
            bank[offset : offset + len(data)] = data

    def apply(self, snap):
        def expect(address, expected):
            expected = bytes.fromhex(expected)
            actual = bytes(snap.read(address + i) for i in range(len(expected)))
            if actual != expected:
                raise ValueError(
                    f"Unexpected game code at {address:04X}: {actual.hex()}"
                )

        # These seven entry points temporarily borrow the game's stack pointer.
        # The renderer restores their original instructions before enabling interrupts.
        for address, expected in [
            (0x83FA, "c5d9d1"),
            (0x84DF, "c5d9d1"),
            (0x849D, "ed730e"),
            (0x8536, "ed730e"),
            (0x857A, "ed730e"),
            (0x9AF2, "d17eb3"),
            (0x8E51, "1a7724"),
        ]:
            expect(address, expected)
        for address, expected, symbol in [
            (0x950E, "ed7304fd2140e0", "begin_scene"),
            (0xBA79, "fdcb20a6", "finish_scene"),
            (0xBA84, "fdcb2066", "post_gate"),
            (0x9C6E, "210040", "menu_gate"),
            (0x94E6, "e32259fd", "irq_gate"),
            (0xA991, "228ea9", "invalidate_job"),
            (0xA268, "2136fd", "invalidate_stage"),
        ]:
            expect(address, expected)
            prefix = bytes.fromhex("ed915022") if address == 0x950E else b""
            patch = (prefix + b"\xc3" + pack("<H", self.symbols[symbol])).ljust(
                len(expected) // 2, b"\0"
            )
            bank_number = {1: 5, 2: 2, 3: 0}[address // 16384]
            bank = bytearray(snap.banks[bank_number])
            offset = address % 16384
            bank[offset : offset + len(patch)] = patch
            snap.banks[bank_number] = bytes(bank)


def build_diagnostic(game, output, *, cached=False, enhanced=False):
    if hashlib.md5(game.read_bytes()).hexdigest() != RETAIL_MD5:
        raise ValueError(
            "This diagnostic requires the original 1986 Elite Systems .z80"
        )
    machine = Machine(str(game))
    before = bytes(machine.sim.memory)
    machine.held = {"S"}
    machine.sim.run(stop=0x950E)
    after = machine.sim.memory
    if [i for i in range(16384, 65536) if before[i] != after[i]] != [
        0x950E,
        0x950F,
        0x9510,
    ]:
        raise ValueError("Retail resume did not restore the expected render entry")
    with tempfile.TemporaryDirectory() as directory:
        resume = Path(directory) / "resume.z80"
        resume.write_bytes(machine.z80_bytes())
        paint = None
        if enhanced:
            from .space_harrier_paint import PROFILE
            paint = json.loads(PROFILE.read_bytes())
        z80tonex.convert(
            str(resume),
            str(output),
            tail_req=0x5FD8,
            patch=AtlasPatch(build(resume, paint), cached, enhanced),
            quiet=True,
        )
    output.write_bytes(z80tonex.automap_off(output.read_bytes()))


def package_diagnostic(game, screen_path, output, *, cached=False, release=False, enhanced=False):
    """Build the retail menu and check each colour set with every trainer selection."""
    cached = cached or enhanced
    release = release or enhanced
    screen = screen_path.read_bytes()
    if hashlib.md5(screen).hexdigest() != "61b6ff375cc648d4b36236437597ba1d":
        raise ValueError("Expected the original Elite Systems tape loading screen")

    choices = [
        ("255 lives", [(0xA21B, 9, 255)]),
        ("Infinite lives", [(0xB836, 0xCF, 0x0E), (0xB837, 0xB5, 0xB6)]),
        ("Hold fire to repeat", [(0xB6E9, 0x35, 0)]),
    ]
    with tempfile.TemporaryDirectory() as directory:
        nex = Path(directory) / "atlas.nex"
        build_diagnostic(game, nex, cached=cached)
        with_screen(nex, nex, screen)
        banks = nxc.nex_banks(nex.read_bytes())
        painted = None
        if enhanced:
            painted = Path(directory) / "enhanced.nex"
            build_diagnostic(game, painted, enhanced=True)
            with_screen(painted, painted, screen)
            enhanced_banks = nxc.nex_banks(painted.read_bytes())
        blocks = []
        for name, changes in choices:
            for address, expected, _ in changes:
                if banks[2][address - 0x8000] != expected:
                    raise ValueError(f"Unexpected trainer input at {address:04X}")
            blocks.append(
                nxc.trn1(
                    name,
                    [(2, address - 0x8000, value) for address, _, value in changes],
                )
            )
        from . import nxcout
        patch, _ = nxcout.nxc_make(
            str(game),
            str(nex),
            dict(file=game.name, title="Space Harrier"),
            dict(
                **(dict(version="1.2", colours_label="Enhanced colours") if enhanced else {}),
                title="Space Harrier",
                fix_label="Colour clash" if release else ("Cached atlas diagnostic" if cached else "Atlas diagnostic"),
                build_screen="nex",
                notes="Figures as hardware sprites over the original scenery." if release
                else "Experimental sprite renderer. Timing under test.",
            ),
            colours={"Enhanced": str(painted)} if enhanced else None,
            trainer_blocks=blocks,
            nonce=bytes(range(16)),
            master=bytes(range(nxc.MASTER_SIZE)),
        )
        for use_paint in ([False, True] if enhanced else [False]):
            expected = enhanced_banks if use_paint else banks
            for mask in range(8):
                trainers = [i for i in range(3) if mask & (1 << i)]
                result = nxc.apply(patch, str(game), chosen=[i+1 for i in trainers],
                                   colours="Enhanced" if use_paint else None)
                bank = bytearray(expected[2])
                for i in trainers:
                    for address, _, value in choices[i][1]:
                        bank[address-0x8000] = value
                if nxc.nex_banks(result) != expected | {2:bytes(bank)} or nxc.nex_screen(result) != screen:
                    raise ValueError(f"Retail NXC reconstruction failed for {use_paint=} {mask=}")
                if not trainers and result != (painted if use_paint else nex).read_bytes():
                    raise ValueError("Retail NEX differs from its direct build")
    output.write_bytes(patch)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game", type=Path)
    parser.add_argument(
        "-o", "--output", type=Path, required=True, help="diagnostic .nex or .nxc"
    )
    parser.add_argument(
        "--screen", type=Path, help="original tape SCR for the NXC menu"
    )
    parser.add_argument(
        "--cached", action="store_true", help="use the experimental sprite cache"
    )
    parser.add_argument(
        "--release", action="store_true", help="owner test copy labels (needs --cached)"
    )
    parser.add_argument("--enhanced", action="store_true",
                        help="build 1.2 with the painted set (optional in the NXC)")
    args = parser.parse_args()
    if args.output.suffix.lower() == ".nxc":
        package_diagnostic(
            args.game,
            args.screen or args.game.with_name("loading.scr"),
            args.output,
            cached=args.cached or args.release or args.enhanced,
            release=args.release or args.enhanced, enhanced=args.enhanced,
        )
    elif args.output.suffix.lower() == ".nex":
        build_diagnostic(args.game, args.output, cached=args.cached, enhanced=args.enhanced)
    else:
        parser.error("Choose a .nex or .nxc output")
