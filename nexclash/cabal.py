"""Cabal 128K renderer components. The build is an integration diagnostic."""
import json
from pathlib import Path

from . import z80tonex
from .phantis import loading_nex
from .pixel_ownership import EMPTY_ROW, OwnerPlane

PROFILE = Path(__file__).resolve().parents[1] / "docs/profiles/cabal.json"
PLAYER = 0xcb40
PLAYER_POSES = 15


def load_profile():
    return json.loads(PROFILE.read_text())


def is_cabal(snap):
    signature = load_profile()["signature"]
    addr = signature["addr"]
    expected = bytes.fromhex(signature["bytes"])
    return snap.machine == "128K" and bytes(snap.ram(0)[addr-0x4000:addr-0x4000+len(expected)]) == expected


def player_rows(bank, pose):
    """Decode the player's alternating POP DE rows into (coverage, image) bytes."""
    start = PLAYER - 0xc000 + pose * 320
    rows = bytearray(320)
    for y in range(40):
        for bx in range(4):
            src = start + y * 8 + (3 - bx if y & 1 else bx) * 2
            keep, image = bank[src:src + 2]
            dst = y * 8 + bx * 2
            rows[dst:dst + 2] = bytes([(~keep & 255) | image, image])
    return rows


def player_pattern(rows):
    """Pack six 4-bit patterns. Zero is transparent and two is opaque black."""
    tiles = [bytearray(128) for _ in range(6)]
    for y in range(40):
        for bx in range(4):
            off = y * 8 + bx * 2
            cover, ink = rows[off:off + 2]
            tile = tiles[(y // 16) * 2 + bx // 2]
            for bit in range(8):
                mask = 128 >> bit
                if cover & mask:
                    value = 1 if ink & mask else 2
                    x = (bx % 2) * 8 + bit
                    tile[(y % 16) * 8 + x // 2] |= value << (0 if x & 1 else 4)
    return b"".join(tiles)


def overlap_page(poses):
    """Aligned rows and packed texel lookups for local XOR repairs."""
    page = bytearray(8192)
    for pose, rows in enumerate(poses):
        start = 0x300 + 384 * pose
        page[start:start + 320] = rows
    for key in range(256):
        cover, ink = divmod(key, 16)
        texels = [0 if not cover & bit else (1 if ink & bit else 2) for bit in (8,4,2,1)]
        page[0x1d00 + key] = texels[0]*16 + texels[1]
        page[0x1e00 + key] = texels[2]*16 + texels[3]
    return bytes(page)


def raw_stamp(plane: OwnerPlane, dest, image, layer, silhouette=None, owner=1):
    """An opaque source byte replaces every previous owner, even outside its silhouette."""
    if layer == "ula":
        plane.rows[dest] = EMPTY_ROW
    elif layer == "sprite" and silhouette is not None:
        plane.plot(dest, silhouette, image, owner, 1, 0, EMPTY_ROW)
    else:
        raise ValueError("a raw sprite needs an explicit silhouette")
    return image


class CabalPatch:
    """Install sites by figure. A native ULA route leaves the original producer intact."""
    name = "Cabal player atlas diagnostic"
    uses_printer_buffer = False
    keep_printer_buffer = True
    setup_call = 0xd000
    tail_addr = 0x6500
    hook_page_data = b""

    def __init__(self, source):
        snap = z80tonex.Z80Snapshot(str(source))
        if not snap.is128:
            raise ValueError("Cabal requires the Ocean 128K snapshot")
        profile = load_profile()
        signature = profile["signature"]
        expected = bytes.fromhex(signature["bytes"])
        if bytes(snap.read(signature["addr"] + i) for i in range(len(expected))) != expected:
            raise ValueError("unexpected Cabal player plotter")
        hooks = profile["hooks"]
        self.layers = profile["figure_layers"].copy()
        symbols = {key: int(value, 16) for key, value in hooks["syms"].items()}
        org = symbols["player"]
        end = symbols["rom_end"]
        self.slot1 = (24, end)
        self.altrom = (org, end + 20)
        self.altrom0 = (org, end)
        page = bytearray(z80tonex.rom48()[0x2000:])
        page[org-0x2000:end-0x2000] = bytes.fromhex(hooks["rom"])
        self.page = bytes(page)
        self.stub_extra = bytes.fromhex(hooks["setup"])
        self.sites = []
        poses = [player_rows(snap.banks[0], pose) for pose in range(PLAYER_POSES)]
        patterns = b""
        for figure, layer in self.layers.items():
            if layer == "ula":
                continue
            if figure != "player" or layer != "sprite":
                raise ValueError(f"missing {layer} producer for {figure}")
            patterns = b"".join(player_pattern(rows) for rows in poses)
            for pc, old, label in (
                (0x8ed8, "ed73228f", "player"), (0x8e96, "ed5b05ff", "erase_player"),
                (0x87aa, "ed73228f", "shot_in"),
                (0xa735, "ed73228f", "blast_in"),
            ):
                jump = b"\xc3" + symbols[label].to_bytes(2, "little")
                self.sites.append((pc, bytes.fromhex(old), jump + b"\0"))
        self.extra_banks = {12: self.page + bytes(8192), 13: patterns.ljust(16384, b"\0"),
                            14: overlap_page(poses) + bytes(8192)}

    def apply(self, snap):
        fixed = bytearray(snap.banks[2])
        for pc, old, new in self.sites:
            off = pc - 0x8000
            if fixed[off:off+len(old)] != old:
                raise ValueError(f"unexpected Cabal producer at {pc:04X}")
            fixed[off:off+len(old)] = new
        snap.banks[2] = bytes(fixed)


def build(source, output, screen=None):
    patch = CabalPatch(source)
    z80tonex.convert(str(source), str(output), patch=patch, quiet=True)
    path = Path(output)
    data = z80tonex.automap_off(path.read_bytes())
    path.write_bytes(loading_nex(data, Path(screen).read_bytes()) if screen else data)
    return patch
