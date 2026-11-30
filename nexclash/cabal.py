"""Cabal (Ocean, 128K): every moving figure as hardware sprites in its own colour (games/cabal.md)."""
import json
import os
from pathlib import Path

from . import hooklib, z80tonex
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
FIG_BANK = 16                   # pages 32 (code, cover plane) and 33 (colour lookups, palettes)
# Figure colours, RGB333 per sprite palette (offset: {index: (r, g, b)}). Index 1 is opaque black.
# Proposed 2026-11-30, waiting for the owner (games/cabal.md "Round 6"); the cursor keeps the game's own
# cycling colour (index 2 of palette 2 is written by the hook from the attribute the game picks).
STRIP_KINDS = {1: "far soldier", 2: "near soldier", 3: "tank", 4: "level vehicle", 5: "submarine hull",
               6: "submarine guns"}
COLOURS = {
    1: {1: (0, 0, 0), 2: (7, 0, 0), 3: (7, 0, 0), 4: (0, 7, 0), 5: (0, 7, 7), 6: (0, 0, 0), 7: (7, 7, 0)},
    2: {1: (0, 0, 0), 2: (7, 7, 7)},
    3: {1: (0, 0, 0), 2: (0, 7, 7)},
    4: {1: (0, 0, 0), 2: (7, 3, 0)},
    5: {1: (0, 0, 0), 2: (7, 7, 7)},
    6: {1: (0, 0, 0), 2: (7, 0, 7)},
    7: {1: (0, 0, 0), 2: (7, 0, 7)},
    8: {1: (0, 0, 0), 2: (7, 7, 0)},
}
# strip kind -> (ink index, fill index) in palette 1: covered set bits, covered clear bits
KIND_INDEX = {0: (2, 1), 1: (2, 1), 2: (3, 1), 3: (4, 1), 4: (5, 1), 5: (6, 6), 6: (7, 1)}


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


# Direct figures whose graphics never change (common code): made at build time into bank 17 (patterns
# 39-89, uploaded at start); group index -> (graphic, width, rows, format). Formats as the asm decode.
FIXED_GROUPS = {**{k: (0x8319 + 32 * k, 2, 16, 0) for k in range(4)},
                **{4 + k: (0x8399 + 8 * k, 2, 4, 0) for k in range(8)},
                **{12 + j: (0x8435 + 48 * j, 3, 16, 1) for j in range(4)},
                16: (0xa316, 2, 16, 2),
                **{17 + f: (0xa3bb + 128 * f, 4, 32, 0) for f in range(5)},
                **{22 + f: (0xa3bb + 128 * f, 4, 24, 0) for f in range(5)}}
GROUP_PATTERNS = ([[39 + k] for k in range(4)] + [[43 + k] for k in range(8)]
                  + [[51 + 2 * j, 52 + 2 * j] for j in range(4)] + [[59]]
                  + [[60 + 4 * f + t for t in range(4)] for f in range(5)]
                  + [[60 + 4 * f, 61 + 4 * f, 80 + 2 * f, 81 + 2 * f] for f in range(5)]
                  + [list(range(90, 96)), list(range(96, 102)), list(range(90, 98)), list(range(98, 106))])
FIRST_FIXED_PATTERN = 39


def direct_tiles(read, gfx, width, rows, fmt):
    """The asm's decode + gen_tiles: 16x16 4-bit patterns (1 black, 2 ink) of a serpentine graphic."""
    dec, src = [], gfx
    for row in range(rows):
        line = [None] * width
        for col in (range(width) if row % 2 == 0 else range(width - 1, -1, -1)):
            if fmt == 3:
                m, i = read(src), read(src + 1)
                src += 2
                line[col] = ((~m & 255) | i, i)
            else:
                g = read(src)
                src += 1
                line[col] = {0: (g, g), 1: (~g & 255, ~g & 255), 2: (255, g)}[fmt]
        dec.append(line)
    tiles = []
    for ty in range((rows + 15) // 16):
        for tx in range((width + 1) // 2):
            pat = bytearray(128)
            for r in range(16):
                row = ty * 16 + r
                for b in range(2):
                    col = tx * 2 + b
                    if row >= rows or col >= width:
                        continue
                    c, i = dec[row][col]
                    px = [0 if not c >> (7 - k) & 1 else (2 if i >> (7 - k) & 1 else 1) for k in range(8)]
                    for k in range(0, 8, 2):
                        pat[r * 8 + b * 4 + k // 2] = px[k] << 4 | px[k + 1]
            tiles.append(bytes(pat))
    return tiles


def fixed_group_bank(read):
    """Bank 17: patterns 39-89 of the fixed groups (8 KB page 34 then zeros)."""
    page = bytearray(16384)
    for g, (gfx, width, rows, fmt) in FIXED_GROUPS.items():
        for pat, data in zip(GROUP_PATTERNS[g], direct_tiles(read, gfx, width, rows, fmt)):
            at = (pat - FIRST_FIXED_PATTERN) * 128
            page[at:at + 128] = data
    return bytes(page)


def lut_page(colours=None, code=b""):
    """Page 33: per kind a (cover nibble, ink nibble) -> two pattern bytes lookup at kind * 512
    (kind 0: the direct figures, fill 1 and ink 2 in their own palettes); the palettes at 0x1F00;
    code: page 33's code at 0x1200 (asm figx: run with the page in slot 1 at 0x3200)."""
    colours = colours or COLOURS
    page = bytearray(8192)
    if len(code) > 0x600:
        raise ValueError("page 33 code overlaps the pattern groups")
    page[0x1200:0x1200 + len(code)] = code
    for kind, (ink, fill) in KIND_INDEX.items():
        for key in range(256):
            cover, bits = key >> 4, key & 15
            px = [0 if not cover >> (3 - i) & 1 else (ink if bits >> (3 - i) & 1 else fill) for i in range(4)]
            page[kind * 512 + key] = px[0] << 4 | px[1]
            page[kind * 512 + 256 + key] = px[2] << 4 | px[3]
    # direct figures' pattern groups at 0x1800: (made, patterns...) x 10 bytes, in the asm's group order:
    # thrown grenades, bullets, pickups, cursor, explosions (32 and 24 rows) made at build time (bank 17);
    # the level's top-band helicopter and boss 1 (in the boss tiles' patterns) made on first use
    for g, pats in enumerate(GROUP_PATTERNS):
        page[0x1800 + 10 * g] = 1 if g in FIXED_GROUPS else 0
        page[0x1800 + 10 * g + 1:0x1800 + 10 * g + 1 + len(pats)] = bytes(pats)
    # graphic -> group lists at 0x1E00 (asm TABS), Spectrum colours as NR 0x44 pairs at 0x1EA0
    tabs = {0x00: [(0x8435 + 48 * j, 12 + j) for j in range(4)], 0x20: [(0xa316, 16)],
            0x30: [(0xb4f0, 27), (0xb568, 28)], 0x40: [(0xf300, 29), (0xf480, 30)],
            0x50: [(0x8319 + 32 * k, k) for k in range(4)] + [(0x8399 + 8 * k, 4 + k) for k in range(8)],
            0x80: [(0xa3bb + 128 * f, 17 + f) for f in range(5)]}
    for at, items in tabs.items():
        data = b"".join(g.to_bytes(2, "little") + bytes([n]) for g, n in items) + bytes(2)
        page[0x1e00 + at:0x1e00 + at + len(data)] = data
    spec = [(0, 0, 0), (0, 0, 6), (6, 0, 0), (6, 0, 6), (0, 6, 0), (0, 6, 6), (6, 6, 0), (6, 6, 6),
            (0, 0, 0), (0, 0, 7), (7, 0, 0), (7, 0, 7), (0, 7, 0), (0, 7, 7), (7, 7, 0), (7, 7, 7)]
    for i, (r, g, b) in enumerate(spec):
        page[0x1ea0 + 2 * i] = r << 5 | g << 2 | b >> 1
        page[0x1ea0 + 2 * i + 1] = b & 1
    for off in range(1, 9):
        for index in range(16):
            r, g, b = colours.get(off, {}).get(index, (0, 0, 0))
            at = 0x1f00 + ((off - 1) * 16 + index) * 2
            page[at] = r << 5 | g << 2 | b >> 1
            page[at + 1] = b & 1
    return bytes(page)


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
    name = "Cabal sprites"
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
                (0x87aa, "ed73228f", "shot_pre"),
                (0xa735, "ed73228f", "blast_pre"),
            ):
                self.add_site(2, pc, old, 0xc3, symbols[label])
        if raw_levels and self.layers.get("player") != "sprite":
            raise ValueError("the boss tiles share the player's hooks and setup")
        strip_page = bytes(8192)
        if raw_levels:
            beside = Path(source).with_name("boss-silhouettes.json")
            entries = json.loads(Path(silhouettes or (beside if beside.is_file() else silhouettes_path())).read_text())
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
        # Every other moving figure (page 32): the strip plots, foreground copies, direct figures, the
        # restores that erase them and the cursor's colour (kept readable for $8BCF, not shown).
        if raw_levels:
            for pc, old, label in (
                (0x90ab, "ed73228f", "plot3_in"), (0x913f, "ed73228f", "plot4_in"),
                (0x9429, "ed73228f", "plot5_in"), (0x8b15, "87875f", "fg_in"),
                (0x83fc, "ed73228f", "pick_in"), (0x9282, "ed73228f", "xobj_in"),
                (0x8f73, "2a03ff", "cursattr_in"), (0x8f29, "2a01ff", "uncursattr_in"),
                (0x812d, "210059", "msg3_in"),
            ):
                self.add_site(2, pc, old, 0xc3, symbols[label])
            for pc, old, label in ((0x7c34, "210059", "msg1_in"), (0x7e4e, "210059", "msg2_in")):
                self.add_site(5, pc, old, 0xc3, symbols[label])
            for pc, old, label in (
                (0x8bcf, "7ee63f", "curread_in"), (0x8dff, "cd9999", "rexp_in"),
                (0x8e0f, "cd9999", "rpick_in"), (0x8db1, "cd9999", "rxobj_in"),
            ):
                self.add_site(2, pc, old, 0xcd, symbols[label])
            # Level overlays (bank 7 donors, copied to $B1CF at level start): boss 1 and boss 2.
            live_level = snap.banks[0][0x3f28]
            for level, pc, old, opcode, label in (
                (1, 0xb377, "3a88b3", 0xc3, "heliw_in"),
                (1, 0xb393, "cd9999", 0xcd, "heli_in"), (1, 0xb3c6, "cd9999", 0xc3, "rheli_in"),
                (2, 0xb40a, "79cb38", 0xc3, "stamp_in"),
            ):
                donor = 0xf000 + 768 * (level - 1) + pc - 0xb1cf
                self.add_site(7, donor, old, opcode, symbols[label])
                if live_level == level and snap.banks[2][pc - 0x8000:pc - 0x8000 + 3] == bytes.fromhex(old):
                    self.add_site(2, pc, old, opcode, symbols[label])
            fig = bytes.fromhex(hooks["fig"])
            if len(fig) > 0x1000:
                raise ValueError("page 32 code and objects overlap the cover plane")
            fig_bank = fig.ljust(8192, b"\0") + lut_page(code=bytes.fromhex(hooks["figx"]))
            group_bank = fixed_group_bank(snap.read)
        page28 = bytearray(overlap_page(poses))
        repair = bytes.fromhex(hooks["p28"])
        if 0x20 + len(repair) > 0x300:
            raise ValueError("the player's repair code overlaps its pose rows")
        page28[0x20:0x20 + len(repair)] = repair
        self.extra_banks = {12: self.page + bytes(8192), 13: patterns.ljust(16384, b"\0"),
                            14: bytes(page28) + bytes(8192)}
        if raw_levels:
            self.extra_banks[15] = strip_page + bytes(8192)
            self.extra_banks[FIG_BANK] = fig_bank
            self.extra_banks[FIG_BANK + 1] = group_bank

    def add_site(self, bank, pc, old, opcode, target):
        old = bytes.fromhex(old)
        new = bytes([opcode]) + target.to_bytes(2, "little")
        self.sites.append((bank, pc, old, new.ljust(len(old), b"\0")))

    def apply(self, snap):
        banks = {}
        for bank, pc, old, new in self.sites:
            data = banks.setdefault(bank, bytearray(snap.banks[bank]))
            off = pc - {2: 0x8000, 5: 0x4000}.get(bank, 0xc000)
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


# Trainers, all off by default: (name, [(bank, address, new, original)]). Infinite lives covers the street
# decrement and the five boss levels' copies in bank 7 (the boss code is copied from there at level start).
LIVES_DONORS = (0xf0f1, 0xf41e, 0xf6d0, 0xf9ec, 0xfcd1)
TRAINERS = [
    ("Infinite lives", [(5, 0x7cfc, 0xb7, 0x3d)] + [(7, a, 0xb7, 0x3d) for a in LIVES_DONORS]),
    ("Bullet immunity", [(2, 0x8806, 0x18, 0x20)]),
    ("Infinite grenades", [(2, 0x9dd5, 0x00, 0x35)]),
    ("Hold to throw grenades", [(2, 0xa88d, 0x18, 0x3a), (2, 0xa88e, 0x09, 0x8c)]),
    # New (2026-11-30): the weapon from a pickup no longer counts down its 200 shots; it lasts until a life
    # is lost ($A08B DEC A of the counter kept in LD A,n at $A089).
    ("Picked-up weapons last", [(2, 0xa08b, 0x00, 0x3d)]),
]
LOADING_MD5 = "5c1221b6c4d63bf9fa87f0695d159010"
TARGET_MD5 = "567b14cb6be3b9cd0c30bdacbb2be0c0"


def loading_screen(snapshot, tapes=()):
    """The tape's loading picture: 6,912 bytes at offset 730 of the TOSEC TAP (or cabal_loading.scr beside)."""
    from hashlib import md5
    snapshot = Path(snapshot)
    scr = snapshot.with_name("cabal_loading.scr")
    if scr.is_file():
        data = scr.read_bytes()
    else:
        tape = next(iter([Path(t) for t in tapes] or sorted(snapshot.parent.glob("Cabal*.tap"))), None)
        if tape is None:
            raise ValueError("place the Cabal TOSEC tape (or cabal_loading.scr) beside the snapshot")
        data = tape.read_bytes()[730:730 + 6912]
    if md5(data).hexdigest() != LOADING_MD5:
        raise ValueError("unexpected Cabal loading picture")
    return data


# Registers compared after each hook: hooklib.CMP (R left out: the hooks do not restore it; $95B0 takes R bit 0
# for a soldier's side, games/cabal.md "R").
CMP = hooklib.CMP


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """The differential test (nexclash/cabal_verify.py): -> (Counter, examples)."""
    from .cabal_verify import verify as run
    return run(patch, rzx_path, stop)


def unit_tests(source):
    """Every patched site and trainer byte is guarded: one changed byte must be refused."""
    snap = z80tonex.Z80Snapshot(str(source))
    patch = CabalPatch(source)
    refused = 0
    for bank, pc, old, _ in patch.sites:
        damaged = z80tonex.Z80Snapshot(str(source))
        data = bytearray(damaged.banks[bank])
        off = pc - {2: 0x8000, 5: 0x4000}.get(bank, 0xc000)
        data[off] ^= 0xff
        damaged.banks[bank] = bytes(data)
        try:
            patch.apply(damaged)
        except ValueError:
            refused += 1
        else:
            raise ValueError(f"accepted a changed site at bank {bank} {pc:04X}")
    for name, edits in TRAINERS:
        for bank, addr, new, old in edits:
            if snap.banks[bank][addr % 16384] != old:
                raise ValueError(f"trainer {name}: unexpected byte at bank {bank} {addr:04X}")
    return refused


def negative_control(patch, recording, frames=1600):
    """The verifier must see a broken build: the colour lookups (page 33 below 0x0E00) blanked; page 33's code
    and tables stay."""
    from .cabal_verify import verify, pages_of
    page = pages_of(patch)[33]
    page[:(max(KIND_INDEX) + 1) * 512] = bytes((max(KIND_INDEX) + 1) * 512)
    counts, _ = verify(patch, recording, frames, broken_pages={33: bytes(page)})
    wrong = sum(v for k, v in counts.items() if k.endswith("!"))
    if not wrong or not counts["grid slots compared"]:
        raise ValueError("the blank colour lookups escaped the sprite comparison")
    return wrong


def auto(a, z80, name, out, say):
    from hashlib import md5
    from . import nextboot, runchecks
    from .cabal_verify import verify
    source, out = Path(z80), Path(out)
    if md5(source.read_bytes()).hexdigest() != TARGET_MD5:
        say("Result    : FAILED. Cabal targets the TOSEC Cabal (1988)(Ocean)[128K].z80")
        return False
    screen = loading_screen(source, getattr(a, "tape", None) or ())
    a.tape = []
    plain, sprites, loading = [out / (name + suffix + ".nex") for suffix in ("", "_sprites", "_sprites_loading")]
    z80tonex.convert(str(source), str(plain), 0x6500, keep_printer_buffer=True, quiet=True)
    plain.write_bytes(z80tonex.automap_off(plain.read_bytes()))
    patch = build(source, sprites)
    loading.write_bytes(loading_nex(sprites.read_bytes(), screen))
    issues = []
    pc, start, n = nextboot.tail_of(str(sprites))
    for loader in (False, True):
        issues += nextboot.check(str(sprites), str(source), patch, tail=(start, start + n), nexload=loader)
    issues += nextboot.automap_check(str(sprites))
    say(f"Plain     : {plain.name}")
    say(f"Sprites   : {sprites.name}, {loading.name}")
    say("Boot      : " + (f"MISMATCH {issues}" if issues else f"resume {pc:04X}, direct and NEXLOAD starts matched, "
                          "DivMMC automap off"))
    if issues:
        say("Result    : FAILED")
        return False
    say(f"Unit      : {unit_tests(source)} changed sites refused; trainer bytes match")
    if not getattr(a, "pok", None):
        pok = out / (name + "_trainers.pok")
        lines = []
        for label, edits in TRAINERS:
            lines.append("N" + label)
            for i, (bank, addr, new, old) in enumerate(edits):
                lines.append(f"{'Z' if i == len(edits) - 1 else 'M'} {bank} {addr} {new} {old}")
        pok.write_text("\n".join(lines + ["Y", ""]))
        a.pok = str(pok)
    for key, value in (("title", "Cabal"), ("publisher", "Ocean"), ("fix_label", "Colour clash fix")):
        if not getattr(a, key, None):
            setattr(a, key, value)
    paths = list(getattr(a, "rzx", None) or ())
    for path in paths:
        counts, examples = verify(patch, path, getattr(a, "quick", None))  # nexclash/cabal_verify.py
        wrong = sum(v for k, v in counts.items() if k.endswith("!"))
        shown = {k: v for k, v in counts.items() if not k.startswith("site ")}
        say(f"Verify    : {Path(path).name} {shown}")
        if wrong:
            say(f"            first failures {examples}")
        runchecks.measured(runchecks.RUN, "sprite and code checkpoints " + Path(path).name,
                           counts["waits"], wrong, coverage=shown)
        if wrong or not counts["waits"]:
            say("Result    : FAILED")
            return False
    archive = next((p for p in paths if Path(p).name == "cabal.rzx"), None)
    quick = getattr(a, "quick", None)
    if archive and (not quick or quick >= 1600):
        say(f"Unit      : blank colour lookups produced {negative_control(patch, archive)} failures (negative control)")
    say("Result    : " + ("PASSED" if paths else "rebuilt without replay"))
    return True
