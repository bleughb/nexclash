"""Cabal 128K renderer components. The build is an integration diagnostic."""
import json
import os
from pathlib import Path

from . import z80tonex
from .phantis import loading_nex
from .pixel_ownership import EMPTY_ROW, OwnerPlane

PROFILE = Path(__file__).resolve().parents[1] / "docs/profiles/cabal.json"
PLAYER = 0xcb40
PLAYER_POSES = 15
# Raw boss copies: level -> (figure switch, bank-7 donor of the CALL $9962, live address).
RAW_SITES = {3: ("boss3_truck", 0xf872, 0xb441), 4: ("boss4_gun_emplacements", 0xfafa, 0xb3c9),
             5: ("boss5_raw_parts", 0xfe14, 0xb3e3)}
STRIP_PAGE = 30                 # bank 15 low half: the strip renderer and its tables
STRIP_LEVELS = 0x0f00           # asm LEVELS
STRIP_DATA = 0x1000


def silhouettes_path():
    """The owner-approved boss silhouettes stay outside the repository (reference files)."""
    return Path(os.environ.get("NEXCLASH_REFERENCE", "")) / "cabal" / "boss-silhouettes.json"


def boss_art(bank7, level, addr, w, h):
    """Decode a raw boss image from its bank-7 donor (serpentine rows) into rows of bits."""
    donor = 0xe000 + 768 * (level - 1) - 0xc000 + (addr - 0xf300)
    raw = bank7[donor:donor + (w // 8) * h]
    rows = []
    for y in range(h):
        row = []
        for x in range(w):
            bx = (w // 8 - 1 - x // 8) if y % 2 else x // 8
            row.append((raw[y * (w // 8) + bx] >> (7 - x % 8)) & 1)
        rows.append(row)
    return rows


def boss_tiles(art, silhouette):
    """16x16 tiles of black texels (clear art bit inside the silhouette): (tx, ty, minx, maxx, mask)."""
    h, w = len(art), len(art[0])
    tiles = []
    for ty in range(0, h, 16):
        for tx in range(0, w, 16):
            mask = bytearray(32)
            xs = []
            for y in range(ty, min(ty + 16, h)):
                for x in range(tx, min(tx + 16, w)):
                    if silhouette[y][x] == "#" and not art[y][x]:
                        dx = x - tx
                        mask[(y - ty) * 2 + dx // 8] |= 128 >> (dx % 8)
                        xs.append(dx)
            if xs:
                tiles.append((tx, ty, min(xs), max(xs), bytes(mask)))
    return tiles


def strip_tables(bank7, entries, levels):
    """Page-30 bytes from STRIP_LEVELS: per level the image records and distinct tile masks.
    Patterns 90-119 then 126-127 (120-125 hold the player's repair copies)."""
    records, masks = {}, {}
    for level in (3, 4, 5):
        recs, uniq = bytearray(), []
        chosen = [e for e in entries if e["level"] == level] if level in levels else []
        for e in sorted(chosen, key=lambda e: int(e["addr"], 16)):
            addr, w, h = int(e["addr"], 16), e["w"], e["h"]
            art = boss_art(bank7, level, addr, w, h)
            if ["".join("#" if v else "." for v in row) for row in art] != e["art"]:
                raise ValueError(f"silhouette art differs from the snapshot at level {level} {addr:04X}")
            tiles = boss_tiles(art, e["silhouette"])
            recs += addr.to_bytes(2, "little") + bytes([w, h, len(tiles)])
            for tx, ty, lo, hi, mask in tiles:
                if mask not in uniq:
                    uniq.append(mask)
                k = uniq.index(mask)
                recs += bytes([tx, ty, lo, hi, 90 + k if k < 30 else 96 + k])
            records[level] = (len(chosen), recs)
        if len(uniq) > 32:
            raise ValueError(f"level {level} needs {len(uniq)} patterns (32 free)")
        masks[level] = uniq
    out = bytearray(STRIP_DATA - STRIP_LEVELS)
    data = bytearray()
    for i, level in enumerate((3, 4, 5)):
        n, recs = records.get(level, (0, b""))
        head = STRIP_DATA + len(data)
        out[2 * i:2 * i + 2] = head.to_bytes(2, "little")
        data += bytes([n, len(masks[level])]) + b"\0\0" + recs
        masks_at = STRIP_DATA + len(data)
        data[head - STRIP_DATA + 2:head - STRIP_DATA + 4] = masks_at.to_bytes(2, "little")
        data += b"".join(masks[level])
    if STRIP_DATA + len(data) > 0x2000:
        raise ValueError("strip tables overflow page 30")
    return bytes(out + data)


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

    def __init__(self, source, silhouettes=None):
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
        self.sites = []          # (bank, address, original bytes, new bytes)
        poses = [player_rows(snap.banks[0], pose) for pose in range(PLAYER_POSES)]
        patterns = b""
        raw_levels = []
        for figure, layer in self.layers.items():
            if layer == "ula":
                continue
            level = next((lv for lv, (name, _, _) in RAW_SITES.items() if name == figure), None)
            if level is not None and layer == "sprite":
                raw_levels.append(level)
                continue
            if figure != "player" or layer != "sprite":
                raise ValueError(f"missing {layer} producer for {figure}")
            patterns = b"".join(player_pattern(rows) for rows in poses)
            for pc, old, label in (
                (0x8ed8, "ed73228f", "player"), (0x8e96, "ed5b05ff", "erase_player"),
                (0x9c9b, "210058", "clear_screen"), (0x9cbb, "210058", "wipe_screen"),
                (0x87aa, "ed73228f", "shot_in"),
                (0xa735, "ed73228f", "blast_in"),
            ):
                self.add_site(2, pc, old, 0xc3, symbols[label])
        if raw_levels and self.layers.get("player") != "sprite":
            raise ValueError("the boss tiles share the player's hooks and setup")
        strip_page = bytes(8192)
        if raw_levels:
            entries = json.loads(Path(silhouettes or silhouettes_path()).read_text())
            bank7 = bytes(snap.banks[7])
            for pc, old, label in (
                (0x98a5, "f32101e5", "present_in"), (0x9899, "2100f6", "restore_in"),
                (0x82e9, "2100f6", "rebuild_in"), (0x8fdd, "ed73228f", "cursor_in"),
                (0x8e5f, "cd9999", "uncursor_in"), (0x8e20, "cd9999", "rect_in"),
            ):
                self.add_site(2, pc, old, 0xc3 if old[:2] != "cd" else 0xcd, symbols[label])
            live_level = snap.banks[0][0x3f28]
            for level in sorted(raw_levels):
                _, donor, live = RAW_SITES[level]
                self.add_site(7, donor, "cd6299", 0xcd, symbols["raw_in"])
                # A start snapshot inside a boss level carries its installed copy too.
                d, l = donor - 0xc000, live - 0x8000
                if live_level == level and bytes(snap.banks[2][l - 13:l + 3]) == bank7[d - 13:d + 3]:
                    self.add_site(2, live, "cd6299", 0xcd, symbols["raw_in"])
            code = bytes.fromhex(hooks["strip"])
            if len(code) > 0x0c00:
                raise ValueError("strip code overlaps its variables")
            strip_page = (code.ljust(STRIP_LEVELS, b"\0") + strip_tables(bank7, entries, raw_levels)).ljust(8192, b"\0")
        self.raw_levels = raw_levels
        page28 = bytearray(overlap_page(poses))
        repair = bytes.fromhex(hooks["p28"])
        if 0x20 + len(repair) > 0x300:
            raise ValueError("the player's repair code overlaps its pose rows")
        page28[0x20:0x20 + len(repair)] = repair
        self.extra_banks = {12: self.page + bytes(8192), 13: patterns.ljust(16384, b"\0"),
                            14: bytes(page28) + bytes(8192)}
        if raw_levels:
            self.extra_banks[15] = strip_page + bytes(8192)

    def add_site(self, bank, pc, old, opcode, target):
        old = bytes.fromhex(old)
        new = bytes([opcode]) + target.to_bytes(2, "little")
        self.sites.append((bank, pc, old, new.ljust(len(old), b"\0")))

    def apply(self, snap):
        banks = {}
        for bank, pc, old, new in self.sites:
            data = banks.setdefault(bank, bytearray(snap.banks[bank]))
            off = pc - (0x8000 if bank == 2 else 0xc000)
            if data[off:off+len(old)] != old:
                raise ValueError(f"unexpected Cabal producer at bank {bank} {pc:04X}")
            data[off:off+len(old)] = new
        for bank, data in banks.items():
            snap.banks[bank] = bytes(data)


def build(source, output, screen=None, silhouettes=None):
    patch = CabalPatch(source, silhouettes)
    z80tonex.convert(str(source), str(output), patch=patch, quiet=True)
    path = Path(output)
    data = z80tonex.automap_off(path.read_bytes())
    path.write_bytes(loading_nex(data, Path(screen).read_bytes()) if screen else data)
    return patch
