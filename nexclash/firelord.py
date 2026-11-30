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


def packed(rows):
    image = bytearray(128)
    for y, row in enumerate(rows):
        for x in range(8):
            if row & (128 >> x):
                image[8 * y + x // 2] |= 1 << (4 if x % 2 == 0 else 0)
    return bytes(image)


def actor_masks(memory):
    # The fixed strips and the input table for E254/E2BE use 24-bit rows.
    # Enumerate each horizontal phase and reflection in the player's tape.
    strips = list(range(0xB3B0, 0xBE30, 24)) + list(range(0xD218, 0xE220, 24))
    strips += [0xB1D0, 0xBF74, 0xBF8C, 0xBFA4, 0xBFBC, 0xBFD4, 0xDE18]
    reverse = bytes(int(f"{value:08b}"[::-1], 2) for value in range(256))
    masks = set()
    for start in strips:
        rows = [int.from_bytes(memory[i:i+3], "big") for i in range(start, start+24, 3)]
        for phase in range(8):
            shifted = b"".join(
                ((v >> phase) | ((v << (24 - phase)) & 0xffffff)).to_bytes(3, "big")
                for v in rows
            )
            for col in range(3):
                mask = shifted[col::3]
                masks.update((mask, mask.translate(reverse)))
    return masks, reverse


def build_atlas(memory):
    masks, reverse = actor_masks(memory)
    # First 256 patterns also handle a novel clipped shape, one row at a time.
    patterns = {bytes([v]) + bytes(7): v for v in range(256)}
    buckets = [[] for _ in range(2048)]
    for mask in sorted(masks | patterns.keys()):
        shape = min(mask, mask.translate(reverse)) if mask not in patterns else mask
        index = patterns.setdefault(shape, len(patterns))
        key = 0
        for v in mask:
            key ^= v
            key = ((key << 1) | (key >> 7)) & 255
        bucket = ((sum(mask) & 7) << 8) | key
        buckets[bucket].append(mask + struct.pack("<H", index | (0x8000 if mask != shape else 0)))
    pages = {32: bytes(8192), 34: bytes(8192)}
    directory = bytearray()
    page = 36
    records = bytearray()
    for entries in buckets:
        size = 1 + 10 * len(entries)
        if len(records) + size > 8192:
            pages[page] = records
            page += 1
            records = bytearray()
        directory.extend(struct.pack("<HBB", 0x8000 + len(records), page, 0))
        records.append(len(entries))
        records.extend(b"".join(entries))
    pages[page] = records
    pages[33] = directory
    if page >= 48 or len(patterns) > 4096:
        raise ValueError("Firelord atlas exceeds its reserved pages")
    atlas = b"".join(packed(shape) for shape in patterns)
    for i in range(0, len(atlas), 8192):
        pages[48 + i // 8192] = atlas[i:i+8192]
    banks = {}
    for page, data in pages.items():
        bank = banks.setdefault(page // 2, bytearray(16384))
        start = (page & 1) * 8192
        bank[start:start + len(data)] = data
    return {n: bytes(bank) for n, bank in banks.items()}, (len(masks), len(patterns))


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
        page_gate = bytes.fromhex("ed915423")  # NextReg MMU4, private page 35
        self.sites = [
            (0x8136, bytes.fromhex("21cfab0605"), b"\0" + page_gate),
            (symbols["show"], bytes.fromhex("ed739b82"), page_gate),
            (symbols["clear"], bytes.fromhex("afcd4c8e"), page_gate),
        ]
        self.stub_extra = bytearray.fromhex(hooks["setup"])
        begin = symbols["palette"] - self.setup_call
        self.stub_extra[begin : begin + 256] = palette()
        snap = z80tonex.Z80Snapshot(str(start))
        mem = bytes(16384) + snap.banks[5] + snap.banks[2] + snap.banks[0]
        self.extra_banks, self.stats = build_atlas(mem)
        self.extra_banks[15] = bytes.fromhex(hooks["work"]).ljust(16384, b"\0")

        gate = bytes.fromhex(hooks["gate"])
        offset = 8192 + symbols["gate_start"] - 0x8000
        bank = bytearray(self.extra_banks[17])
        bank[offset : offset + len(gate)] = gate
        self.extra_banks[17] = bytes(bank)

    def apply(self, snap):
        if snap.is128:
            raise ValueError("Firelord needs a 48K start")
        bank = bytearray(snap.banks[2])
        if bank[0x444:0x44C] != bytes.fromhex("ed739785f92b7e2b"):
            raise ValueError("unexpected Firelord XOR plotter")
        for addr, old, new in self.sites:
            offset = addr - 0x8000
            if bank[offset : offset + len(old)] != old:
                raise ValueError(f"unexpected Firelord site {addr:04x}")
            bank[offset : offset + len(new)] = new
        snap.banks[2] = bytes(bank)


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
