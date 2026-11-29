"""Firelord prototype. Build the atlas from the player's copy of the game."""

import json
from pathlib import Path
import struct

from . import nextboot, z80tonex


def load_profile():
    return json.loads(
        (
            Path(__file__).resolve().parents[1] / "docs/profiles/firelord.json"
        ).read_text()
    )


def transforms(rows):
    """Yield a transformed 8x8 image, hardware flags and its corner offset."""
    for rot in (0, 1):
        start = rows
        if rot:
            start = bytes(
                sum((rows[7 - x] >> (7 - y) & 1) << (7 - x) for x in range(8))
                for y in range(8)
            )
        for xm in (0, 1):
            horiz = bytes(int(f"{b:08b}"[::-1], 2) for b in start) if xm else start
            for ym in (0, 1):
                # Positive 90 degree rotation moves the upper-left 8x8 to
                # the upper right of the full 16x16 sprite.
                flags = rot * 2 + ym * 4 + xm * 8 + (xm ^ rot) * 16 + ym * 32
                yield (horiz[::-1] if ym else horiz), flags


def packed(rows):
    image = bytearray(128)
    for y, row in enumerate(rows):
        for x in range(8):
            if row & (128 >> x):
                image[8 * y + x // 2] |= 1 << (4 if x % 2 == 0 else 0)
    return bytes(image)


def build_atlas(memory):
    poses = [(a, 2) for a in range(0xB3B0, 0xBCB0, 48)]
    poses += [(a, 1) for a in range(0xBCB0, 0xBE30, 24)]
    poses += [(a, 1) for a in (0xB1D0, 0xBF74, 0xBF8C, 0xBFA4, 0xBFBC, 0xBFD4, 0xDE18)]
    poses += [(a, 2) for a in (0xD290, 0xD2C0)]
    directory = bytearray()
    data = bytearray()
    patterns = {}
    for address, bands in poses:
        directory.extend(
            struct.pack("<HBH", address, bands, 0x8000 + 5 * len(poses) + 2 + len(data))
        )
        for band in range(bands):
            for column in range(3):
                start = address + 24 * band + column
                rows = bytes(memory[start : start + 24 : 3])
                canonical = min(pixels for pixels, _ in transforms(rows))
                flags = next(
                    flags for pixels, flags in transforms(canonical) if pixels == rows
                )
                index = patterns.setdefault(canonical, len(patterns))
                data.extend(
                    rows
                    + struct.pack(
                        "<BHB", 40 + index // 64, 0x8000 + 128 * (index % 64), flags
                    )
                )
    directory.extend(bytes(2))
    directory.extend(data)
    if len(directory) > 8192:
        raise ValueError("Firelord pose directory exceeds a page")
    atlas = b"".join(packed(shape) for shape in patterns)
    banks = {16: bytes(directory).ljust(16384, b"\0"), 17: bytes(16384)}
    for offset in range(0, len(atlas), 16384):
        banks[20 + offset // 16384] = atlas[offset : offset + 16384].ljust(16384, b"\0")
    return banks, (len(poses), len(patterns))


def palette():
    rgb332 = (
        0,
        0x00,
        0x02,
        0xA0,
        0xA2,
        0x14,
        0x16,
        0xB4,
        0xB6,
        0x03,
        0xE0,
        0xE7,
        0x1C,
        0x1F,
        0xFC,
        0xFF,
    )
    return bytes(
        rgb332[group if i == 1 else 1 if i == group else i]
        for group in range(16)
        for i in range(16)
    )


class Patch:
    name = "Firelord actor renderer diagnostic"
    uses_printer_buffer = False
    keep_printer_buffer = True
    setup_call = 0xD000
    hook_page_data = b""

    def __init__(self, start):
        hooks = load_profile()["hooks"]
        symbols = {k: int(v, 16) for k, v in hooks["syms"].items()}
        self.sites = [
            (0x8274, b"\xcd\xae\x8c", b"\xcd" + struct.pack("<H", symbols["show"])),
            (0x8E29, b"\xcd\x4c\x8e", b"\xcd" + struct.pack("<H", symbols["clear"])),
        ]
        self.stub_extra = bytearray.fromhex(hooks["setup"])
        begin = symbols["palette"] - self.setup_call
        self.stub_extra[begin : begin + 256] = palette()
        self.gate_address = symbols["show"]
        self.gate = bytes.fromhex(hooks["gate"])
        snap = z80tonex.Z80Snapshot(str(start))
        mem = bytes(16384) + snap.banks[5] + snap.banks[2] + snap.banks[0]
        self.extra_banks, self.stats = build_atlas(mem)
        self.extra_banks[15] = bytes.fromhex(hooks["work"]).ljust(16384, b"\0")

    def apply(self, snap):
        if snap.is128:
            raise ValueError("Firelord needs a 48K start")
        base = self.gate_address - 0x4000
        workspace = bytearray(snap.banks[5])
        if any(workspace[base : base + len(self.gate)]):
            raise ValueError("Firelord hook workspace already in use")
        workspace[base : base + len(self.gate)] = self.gate
        bank = bytearray(snap.banks[2])
        if bank[0x444:0x44C] != bytes.fromhex("ed739785f92b7e2b"):
            raise ValueError("unexpected Firelord XOR plotter")
        for addr, old, new in self.sites:
            offset = addr - 0x8000
            if bank[offset : offset + len(old)] != old:
                raise ValueError(f"unexpected Firelord site {addr:04x}")
            bank[offset : offset + len(new)] = new
        snap.banks[2] = bytes(bank)
        snap.banks[5] = bytes(workspace)


def build(start, output):
    patch = Patch(start)
    _, tail, body, _ = z80tonex.convert(
        str(start), str(output), quiet=True, patch=patch, tail_req=0x5B00
    )
    path = Path(output)
    path.write_bytes(z80tonex.automap_off(path.read_bytes()))
    for nexload in (False, True):
        failures = nextboot.check(
            str(output), str(start), patch, (tail, tail + len(body)), nexload=nexload
        )
        if failures:
            raise ValueError(f"Firelord boot failed (NEXLOAD={nexload}): {failures}")
    if nextboot.automap_check(str(output)):
        raise ValueError("DivMMC automap still enabled")
    return patch
