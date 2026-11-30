"""Masked figures in Hi-Tec's 128K Road Runner. The original still owns its bitmap."""

import json
from pathlib import Path

from . import z80tonex
from .hooklib import CMP_R
from .simrun import addr_view

CMP = CMP_R
TAIL_ADDR = 0x5C00
ORIGINAL_MD5 = "41946de3d125e1ebc1f817383a1a1565"

# Self-modified SP operands are in the plotters' epilogues, outside these sites.
SITES = (
    (0xE59E, "ed73dde5", "e_three"),
    (0xE62E, "ed7385e6", "e_five"),
    (0xE688, "ed73bbe6", "e_two"),
    (0xE6BE, "ed7331e7", "e_mfive"),
    (0xE734, "ed7377e7", "e_mtwo"),
    (0xE77A, "ed73cde7", "e_mthree"),
    (0xE5E0, "ed732be6", "e_screen"),
    (0xE7D0, "ed732fe8", "e_mscreen"),
    (0xE1BB, "f9dd68", "e_effect"),
    (0xDF80, "ed732de0", "e_begin"),
    (0xE0C3, "3ae060", "e_end_begin"),
    (0xD629, "cdd3eb", "e_background"),
    (0xE3D2, "ed73e0e4", "e_copy"),
    (0xE4BB, "dadfe4", "e_present"),
    (0xD652, "cdacec", "e_restore"),
    (0xD740, "cdacec", "e_restore"),
    (0xD784, "cdacec", "e_restore"),
    (0xD6DE, "cd04da", "e_panel_tiles"),
    (0xE191, "3a3b5b", "e_panel_art"),
    (0xE19E, "c3e3d6", "e_panel_exit"),
    (0xD6CB, "21cd58", "e_end_init"),
    (0xD6CE, "010a06", "e_end_present"),
    (0xE8EF, "210058", "e_fade"),
)


def _profile_path():
    return Path(__file__).resolve().parents[1] / "docs/profiles/road_runner.json"


def load_profile():
    return json.loads(_profile_path().read_text())


def is_road_runner(snap):
    signature = load_profile()["signature"]
    start = signature["addr"]
    match = bytes.fromhex(signature["bytes"])
    return snap.machine == "128K" and bytes(addr_view(snap)[start : start + len(match)]) == match


def column_patterns(data, width, height):
    """8x16 columns in 4bpp half-patterns. Zero is transparent, one ink, two paper."""
    for top in range(0, height, 16):
        for col in range(width):
            pattern = bytearray(128)
            for y in range(top, min(top + 16, height)):
                offset = 2 * (y * width + (width - 1 - col if y & 1 else col))
                mask, ink = data[offset : offset + 2]
                for x in range(8):
                    bit = 128 >> x
                    colour = 1 if ink & bit else (0 if mask & bit else 2)
                    pattern[(y - top) * 8 + x // 2] |= colour << (0 if x & 1 else 4)
            yield pattern


def atlas(memory, poses):
    state = bytearray(16384)
    patterns = bytearray()
    groups = {}
    for row in poses:
        addr, w, h = row.split()
        addr, w, h = int(addr, 16), int(w), int(h)
        first = len(patterns) // 128 + 1
        data = memory[addr : addr + 2 * w * h]
        if len(data) != 2 * w * h:
            raise ValueError("Road Runner pose exceeds mapped game memory")
        for tile in column_patterns(data, w, h):
            patterns.extend(tile)
        groups.setdefault(addr >> 8, bytearray()).extend(
            bytes((w, addr & 255, h)) + first.to_bytes(2, "little")
        )
    for index, row in enumerate(poses):
        a, w, h = row.split()
        offset = 0x1000 + index * 4
        state[offset : offset + 4] = int(a, 16).to_bytes(2, "little") + bytes((int(w), int(h)))
    pos = 0xA00
    for high, group in groups.items():
        state[0x800 + high * 2 : 0x802 + high * 2] = pos.to_bytes(2, "little")
        state[pos : pos + len(group)] = group
        pos += len(group) + 1
    if pos >= 0x1000 or 0x1000 + 4 * len(poses) >= 0x1E00:
        raise ValueError("Road Runner pose directory reaches the hook stack")
    return bytes(state), bytes(patterns)


RECOLOUR = {
    "game": "road_runner", "output": "enhanced", "colours": "docs/profiles/road_runner_colours.json",
    "clear": True, "note": "Road Runner painted paper. Black strokes and mask holes come from the tape.",
}


def _geometry(painting):
    return [(int(a, 16), int(w), int(h)) for a, w, h in (row.split() for row in painting["paper"])]


def colour_identity(peek):
    from hashlib import md5

    painting = load_profile()["painting"]
    poses = sorted(_geometry(painting))
    words = sorted({p for a, w, h in poses for p in range(a, a + 2*w*h, 2)})
    geometry = b"".join(a.to_bytes(2, "little") + bytes((w, h)) for a, w, h in poses)
    return dict(painting["identity"],
                geometry=md5(geometry).hexdigest(),
                inputs=md5(bytes(peek(p+i) for p in words for i in (0, 1))).hexdigest())


def nex_peek(nex):
    from .recolour import banks
    b = banks(nex)
    if not {0, 2, 5, 12, 13} <= b.keys():
        raise ValueError("Missing Road Runner game or display banks")
    return (bytes(16384) + b[5] + b[2] + b[0]).__getitem__


def _pose_colours(memory, painting, cmap):
    """Resolve source-word overrides against each pose's fixed sheet defaults."""
    poses = list(painting["paper"])
    swatches = painting["swatches"]
    used = set()
    colours = {}
    for key, (a, w, h) in zip(poses, _geometry(painting)):
        paper = painting["paper"][key]
        pixels = bytearray(w*h*8)
        for i in range(w*h):
            at = a + 2*i
            mask, ink = memory[at:at+2]
            word = f"{at:04X}"
            entry = cmap.get(word)
            if entry is not None:
                used.add(word)
                if entry[:2] != [mask*256+ink, "mi"] or len(entry[2]) != 8:
                    raise ValueError(f"Paint does not match source word {word}")
            for x in range(8):
                bit = 128 >> x
                colour = 1 if ink & bit else (0 if mask & bit else paper)
                if entry:
                    override = entry[2][x]
                    clear = len(entry) > 3 and entry[3] & bit
                    if not 0 <= override < len(swatches):
                        raise ValueError(f"Unknown swatch at {word}")
                    if (override or clear) and (mask | ink) & bit:
                        raise ValueError(f"Paint changes a protected mask hole or ink stroke at {word}")
                    colour = 0 if clear else override or colour
                pixels[8*i+x] = colour
        colours[key] = pixels
    if used != cmap.keys():
        raise ValueError("Paint contains a source address outside the pose directory")
    return colours


def _palette_banks(colours, swatches, state):
    """Assign whole poses to 4bpp palettes. Pen zero is clear and pen one is black."""
    members = {key: {1} | (set(pixels) - {0}) for key, pixels in colours.items()}
    banks = []
    selectors = {}
    for key in sorted(colours, key=lambda k: (len(members[k]), k), reverse=True):
        needed = members[key]
        if len(needed) > 15:
            raise ValueError(f"{key} needs more than 15 opaque pens")
        fits = [(len(b | needed), i) for i, b in enumerate(banks) if len(b | needed) <= 15]
        idx = min(fits)[1] if fits else len(banks)
        if idx == len(banks):
            banks.append(set())
        banks[idx].update(needed)
        selectors[key] = idx
    if len(banks) > 15:
        raise ValueError("Paint exceeds the 15 pose palettes")
    pens = []
    for idx, palette in enumerate(banks):
        entries = [0, *sorted(palette)]
        pens.append({v: i for i, v in enumerate(entries)})
        pos = 0x1900 + idx*16
        state[pos:pos+len(entries)] = bytes(swatches[v] for v in entries)
    state[0x19f2] = 255  # fallback for live graphics outside the sheet: black ink, white paper
    return selectors, pens


def _paint(memory, profile, cmap):
    """Pack only paper pens. At boot the player's tape supplies ink, holes and padding."""
    painting = profile["painting"]
    if colour_identity(memory.__getitem__) != painting["identity"]:
        raise ValueError("Road Runner graphics or pose geometry differs from the painting")
    poses = list(painting["paper"])
    colours = _pose_colours(memory, painting, cmap)
    state, patterns = map(bytearray, atlas(memory, poses))
    selectors, pens = _palette_banks(colours, painting["swatches"], state)
    state[0x4e] = 1      # first tile in the boot expansion
    stream = bytearray()
    tile = 0
    for index, (key, (a, w, h)) in enumerate(zip(poses, _geometry(painting))):
        idx = selectors[key]
        pos = 0x1c00 + index*2
        state[pos:pos+2] = (tile+1).to_bytes(2, "little")
        for top in range(0, h, 16):
            for col in range(w):
                paper_pens = []
                for y in range(top, min(top+16, h)):
                    i = y*w + (w-1-col if y & 1 else col)
                    for x in range(8):
                        at = tile*128 + (y-top)*8 + x//2
                        shift = 0 if x & 1 else 4
                        if (patterns[at] >> shift) & 15 == 2:
                            pen = pens[idx][colours[key][8*i+x]]
                            paper_pens.append(pen)
                            patterns[at] = (patterns[at] & ~(15 << shift)) | pen << shift
                paper_pens.append(0)
                data = bytes(u*16+v for u, v in zip(paper_pens[::2], paper_pens[1::2]))
                if len(stream) < 8192 < len(stream)+len(data):
                    stream.extend(bytes(8192-len(stream)))
                ptr = 0x1500+tile*2
                state[ptr:ptr+2] = len(stream).to_bytes(2, "little")
                stream.extend(data)
                state[0x1300+tile] = idx << 4
                tile += 1
    if tile > 512 or len(stream) > 16384:
        raise ValueError("Paint exceeds the private tile directory or paper pen pages")
    extension = bytes.fromhex(profile["hooks"]["extension"])
    state[0x1a00:0x1a00+len(extension)] = extension
    stream = stream.ljust(16384, b"\0")
    return state[:8192]+stream[8192:], stream[:8192], bytes(patterns), colours


def recolour(nex, cmap):
    from hashlib import md5
    from .recolour import banks, splice
    profile = load_profile()
    peek = nex_peek(nex)
    memory = bytes(peek(i) for i in range(65536))
    b = banks(nex)
    base = RoadRunnerPatch()
    if any(memory[a:a+len(new)] != new for a, _, new in base.sites):
        raise ValueError("Road Runner hook sites differ")
    rom = bytes.fromhex(profile["hooks"]["rom"])
    painted = bytes.fromhex(profile["hooks"]["painted"])
    if b[12][0x400:0x400+len(rom)] not in (rom, painted):
        raise ValueError("Road Runner hook ROM differs")
    original_state, _ = atlas(memory, profile["poses"])
    original_page = b[12][:0x400] + rom + b[12][0x400+len(rom):8192] + bytes(8192)
    blank, _ = splice(nex, {12:original_page, 13:original_state})
    if md5(blank).hexdigest() != ORIGINAL_MD5:
        raise ValueError("Not the published full-tape Road Runner build")
    if cmap:
        state, stream, _, _ = _paint(memory, profile, cmap)
        page = original_page[:0x400] + painted + original_page[0x400+len(rom):8192] + stream
        out, changed = splice(nex, {12:page, 13:state})
    else:
        out, changed = splice(nex, {12:original_page, 13:original_state})
    return out, {"banks changed": changed}


class RoadRunnerPatch:
    name = "Road Runner 128K hardware sprites"
    uses_printer_buffer = True
    keep_printer_buffer = True
    tail_addr = TAIL_ADDR
    setup_call = 0xD000
    hook_page_data = b""

    def __init__(self, cmap=None):
        self.cmap = cmap or {}
        profile = load_profile()
        hooks = profile["hooks"]
        symbols = {k: int(v, 16) for k, v in hooks["syms"].items()}
        self.poses = list(profile["painting"]["paper"]) if self.cmap else profile["poses"]
        self.slot1 = (24, symbols["rom_end"])
        self.altrom = (0x2400, symbols["rom_end"] + 20)
        self.page = bytearray(8192)
        code = bytes.fromhex(hooks["painted" if self.cmap else "rom"])
        self.page[0x400 : 0x400 + len(code)] = code
        self.stub_extra = bytes.fromhex(hooks["setup"])
        self.sites = []
        for address, original, label in SITES:
            old = bytes.fromhex(original)
            opcode = old[0] if old[0] in (0xCD, 0xDA) else 0xC3
            new = bytes([opcode]) + symbols[label].to_bytes(2, "little") + bytes(len(old) - 3)
            self.sites.append((address, old, new))
        self.sites.append((0xD6E1, bytes.fromhex("18f3"), bytes.fromhex("18eb")))

    def apply(self, snap):
        if not snap.is128 or snap.port7ffd != 0x10:
            raise ValueError("Road Runner requires the full 128K start in bank 0")
        memory = bytes(16384) + snap.banks[5] + snap.banks[2] + snap.banks[0]
        stream = bytes(8192)
        self.truth_colours = {}
        if self.cmap:
            state, stream, patterns, self.truth_colours = _paint(memory, load_profile(), self.cmap)
        else:
            state, patterns = atlas(memory, self.poses)
        if self.truth_colours:
            swatches = load_profile()["painting"]["swatches"]
            self.truth_colours = {k: tuple(swatches[i] if i else -1 for i in v) for k, v in self.truth_colours.items()}
        bank = bytearray(snap.banks[0])
        for address, old, new in self.sites:
            offset = address - 0xC000
            if bank[offset : offset + len(old)] != old:
                raise ValueError(f"Road Runner site {address:04X} differs from the full release")
            bank[offset : offset + len(old)] = new
        snap.banks[0] = bytes(bank)
        regs = z80tonex.build_tail(snap, TAIL_ADDR, self.slot1, True)[3]
        pos = self.slot1[1] - 0x2000
        self.page[pos : pos + len(regs)] = regs
        self.extra_banks = {12: bytes(self.page) + stream, 13: state, 14: bytes(16384)}
        self.expected_atlas = patterns


def build(z80, dest, cmap=None):
    patch = RoadRunnerPatch(cmap)
    z80tonex.convert(str(z80), str(dest), patch=patch)
    path = Path(dest)
    path.write_bytes(z80tonex.automap_off(path.read_bytes()))
    return patch


def ula(y, column):
    return (y >> 6) * 2048 + (y & 7) * 256 + ((y & 63) >> 3) * 32 + column


PLAY = tuple(ula(y, x) for y in range(8, 136) for x in range(2, 30))
PANEL = tuple(ula(y, x) for y in range(48, 128) for x in range(11, 21))
FIGURES = {a for a, _, _ in SITES[:9]}
CONT = {a: (a + len(bytes.fromhex(old)),) for a, old, _ in SITES[:10]}
CONT.update(
    {
        0xE0C3: (0xD6D6, 0xD6E3),
        0xE3D2: (0xE4DF,),
        0xD629: (0xEBD3,),
        0xD652: (0xECAC,),
        0xD740: (0xECAC,),
        0xD784: (0xECAC,),
        0xD6CB: (0xD6D1,),
        0xE8EF: (0xE8F2,),
    }
)


SPECTRUM_RGB332 = (0, 2, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0, 3, 0xE0, 0xE3, 0x1C, 0x1F, 0xFC, 0xFF)


class HookMachine:
    """Execute the assembled site on a copy of the recorded state with private Next pages."""

    def __init__(self, patch):
        from .dizzy6 import _rw_simulator
        from . import hooklib, nextboot, simpool

        self.patch = patch
        self.mem = bytearray(65536)
        self.sim = simpool.machine(_rw_simulator(), self.mem, None, "road-runner", copy=True)
        self.mem = self.sim.memory
        self.mem[:16384] = nextboot.alt_image(patch)
        self.state = bytearray(patch.extra_banks[13][:8192])
        self.pages = {25: patch.extra_banks[12][8192:], 27: patch.extra_banks[13][8192:], 28: bytearray(8192), 29: bytearray(8192)}
        for i in range(0, len(patch.expected_atlas), 8192):
            self.pages[32 + i // 8192] = patch.expected_atlas[i : i + 8192].ljust(8192, bytes(1))
        self.state[0x59] = 32 + len(patch.expected_atlas) // 8192  # final boot atlas page
        self.mapped = {2: 10, 3: 11}
        self.palette = bytearray(256)
        self.palette_index = 0
        harness = self

        class Device(hooklib.NextModel):
            def nextreg(self, reg, value):
                if reg == 0x50:
                    if value == 26:
                        harness.mem[:8192] = harness.state
                    elif value == 255:
                        harness.state[:] = harness.mem[:8192]
                        harness.mem[:8192] = harness.rom0
                    else:
                        raise ValueError("Unexpected Road Runner MMU0 page")
                elif reg in (0x52, 0x53):
                    if reg == 0x53 and value == 29 and harness.mapped[2] == 10:
                        harness.publish_start = self.now()
                    slot = reg - 0x50
                    region = slice(slot * 8192, (slot + 1) * 8192)
                    old = harness.mapped[slot]
                    if isinstance(harness.pages[old], bytearray):
                        harness.pages[old][:] = harness.mem[region]
                    harness.mem[region] = harness.pages[value]
                    harness.mapped[slot] = value
                elif reg == 0x40:
                    harness.palette_index = value
                elif reg == 0x41 and self.nr.get(0x43, 0) & 0x70 == 0x20:
                    harness.palette[harness.palette_index] = value
                    harness.palette_index = (harness.palette_index + 1) & 255
                elif reg == 0x1C and value & 2:
                    harness.clip_index = 0
                elif reg == 0x19:
                    harness.clip[harness.clip_index] = value
                    harness.clip_index = (harness.clip_index + 1) % 4
                super().nextreg(reg, value)

        self.rom0 = bytes(self.mem[:8192])
        self.clip_index = 0
        self.clip = [0, 255, 0, 191]
        self.device = Device(self.sim, lines=311, t_line=228)
        self.sites = {a: new for a, old, new in patch.sites}
        self.changes = {}
        self.elapsed = 0

    def event(self, pc, source):
        r = self.sim.registers
        r[:] = list(source.registers)
        self.mem[0x4000:0x8000] = source.memory.memory[1]
        self.mem[0x8000:0xC000] = source.memory.memory[2]
        self.mem[0xC000:] = source.memory.memory[3]
        self.pages[10] = bytearray(self.mem[0x4000:0x6000])
        self.pages[11] = bytearray(self.mem[0x6000:0x8000])
        self.device.events.clear()
        self.publish_start = None
        start_time = r[25] % (311 * 228)
        self.device.real = start_time
        self.device.t_last = r[25]
        for address, site in self.sites.items():
            self.mem[address : address + len(site)] = site
        original = bytes(self.mem[0x4000:])
        steps = 0
        ends = CONT[pc]
        while steps < 150000:
            self.sim.opcodes[self.mem[r[24]]]()
            steps += 1
            if r[24] in ends:
                break
        else:
            raise RuntimeError(f"hook at {pc:04X} failed to return, PC={r[24]:04X}")
        self.elapsed = self.device.now() - start_time
        if self.mapped != {2: 10, 3: 11}:
            raise ValueError(f"Hook left pages mapped: {self.mapped}")
        region = PLAY if pc == 0xE3D2 else (PANEL if pc == 0xE0C3 else ())
        self.physical = bytes(self.mem[0x4000:0x6000])
        self.changes = {}
        logical = bytearray(self.mem[0x4000:])
        if pc in (0xE3D2, 0xE0C3):
            mirror = self.pages[28]
            for i in region:
                logical[i] = mirror[i]
        for offset in range(0, len(logical), 4096):
            before = original[offset : offset + 4096]
            after = logical[offset : offset + 4096]
            if before != after:
                self.changes.update(
                    {0x4000 + offset + n: b for n, (a, b) in enumerate(zip(before, after)) if a != b}
                )
        return list(r)

    def picture(self):
        import numpy as np

        pixels = np.full((192, 256), -1, dtype=np.int16)
        if not self.device.nr.get(0x15, 0) & 1:
            return pixels
        limits = self.clip
        attrs = self.device.attrs
        for a in reversed(attrs) if self.device.nr.get(0x15, 0) & 64 else attrs:
            if not a[3] & 128:
                continue
            x = (a[0] + 256 * (a[2] & 1) - 32 + 256) % 512 - 256
            y = (a[1] - 32 + 64) % 256 - 64
            pat = (a[3] & 63) * 256 + (128 if a[4] & 64 else 0)
            raw = np.frombuffer(self.device.pattern, "u1", 128, pat).reshape(16, 8)
            tile = np.empty((16, 16), dtype="u1")
            tile[:, ::2] = raw >> 4
            tile[:, 1::2] = raw & 15
            if a[2] & 8:
                tile = tile[:, ::-1]
            x0 = max(x, limits[0])
            x1 = min(x + 16, limits[1] + 1)
            y0 = max(y, limits[2])
            y1 = min(y + 16, limits[3] + 1)
            if x0 >= x1 or y0 >= y1:
                continue
            t = tile[y0 - y : y1 - y, x0 - x : x1 - x]
            area = pixels[y0:y1, x0:x1]
            visible = t != 0
            palette = np.frombuffer(self.palette, "u1", 16, a[2] & 0xf0)
            np.copyto(area, palette[t], where=visible)
        return pixels


def _truth(pixels, pc, source, painted=None):
    """Pixel ownership from the game's source words and its two address layouts."""
    r = source.registers
    mem = source.memory
    de = r[4] * 256 + r[5]
    direct = pc in (0xE5E0, 0xE7D0, 0xE1BB)
    mirror = pc in (0xE6BE, 0xE734, 0xE77A, 0xE7D0)
    if pc == 0xE1BB:
        if not 0x4000 <= de < 0x5800:
            return
        x = de % 32
        y = ((de >> 5) & 0xC0) + ((de >> 8) & 7) + ((de >> 2) & 56)
        w, h = r[2], 2 * r[3]
    else:
        x = r[5] // 8
        y = r[4]
        h = r[2] & 254
        w = 5 if pc in (0xE62E, 0xE6BE) else (2 if pc in (0xE688, 0xE734) else 3)
    src = r[6] * 256 + r[7]
    pose = painted.get(f"{src:04X} {w} {h}") if painted else None
    limit = 31 if direct else 29 - (mem[0x5B13] & 1)
    cy = min((y & 127) + h // 2 + (0 if direct else 8), 191 if direct else 135)
    cx = max(2, min((x + w // 2) % 32, limit))
    attr = mem[0x5800 + (cy // 8) * 32 + cx]
    colour = (attr >> 3) & 15
    ink_colour = (attr & 7) + ((attr & 64) >> 3)
    if colour == 8:
        colour = 0
    if ink_colour == 8:
        ink_colour = 0
    anchor = (x + w - 1) % 32 if mirror else x
    start = (((y & 0x70) * 2) + (y >> 7) + anchor) & 255
    for row in range(h):
        advance = 32 * ((y % 16 + row) // 16)
        for word in range(w):
            j = w - 1 - word if row & 1 else word
            if direct:
                col = x + (w - 1 - j if mirror else j)
                yy = y + row
                if not (0 <= col < 32 and yy < 192):
                    continue
            else:
                if start + advance > 255:
                    continue
                e = (start + advance + (-j if mirror else j)) & 255
                col = e % 32
                yy = e // 32 * 16 + (y + row) % 16 + 8
                if not 2 <= col <= limit:
                    continue
            addr = src + 2 * (row * w + word)
            mask, ink = mem[addr], mem[addr + 1]
            for bit in range(8):
                flag = (1 << bit) if mirror else (128 >> bit)
                if pose is not None:
                    k = 8*(row*w+word) + (7-bit if mirror else bit)
                    rgb = pose[k]
                    if rgb >= 0:
                        pixels[yy, col*8+bit] = rgb
                elif ink & flag:
                    pixels[yy, col * 8 + bit] = SPECTRUM_RGB332[ink_colour]
                elif not mask & flag:
                    pixels[yy, col * 8 + bit] = SPECTRUM_RGB332[colour]


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    import numpy as np
    from collections import Counter
    from . import rzx

    hm = HookMachine(patch)
    counts = Counter()
    examples = []
    states = {}
    pending = None
    effect_next = None
    pixels = np.full((192, 256), -1, dtype=np.int16)
    clean = None
    region = ()
    interior = {a + i for a, old, _ in patch.sites for i in range(1, len(old))}

    def fail(key, detail):
        counts[key + "!"] += 1
        if len(examples) < 18:
            examples.append((key, detail))

    def at(pc, s):
        nonlocal pending, clean, region, effect_next
        # E1BB displaces two instructions. E1BC is the sequential second
        # instruction in the original. Reject entry there from any other path.
        r = s.registers
        tick = s.tracer.frame_index * 70908 + r[25]
        if pc in interior:
            if pc == 0xE1BC and effect_next == (tick, r[12], r[15]):
                counts["sequential effect continuations"] += 1
            else:
                fail("patched instruction interior", (s.tracer.frame_index, hex(pc)))
        effect_next = None
        if pc == 0xE1BB and not r[26]:
            effect_next = (tick + 6, 256 * r[6] + r[7], (r[15] & 128) | ((r[15] + 1) & 127))
        if pc in (0xDF80, 0xE0C3):
            pixels.fill(-1)
        if pc == 0xD629:
            clean = bytes(
                s.memory[0xF000 + (y % 16) * 256 + (y // 16) * 32 + x]
                for y in range(128)
                for x in range(2, 30)
            )
            region = PLAY
        if pc in (0xE137, 0xE191):
            clean = bytes(s.memory[0x4000 + i] for i in PANEL)
            region = PANEL
        if pc in FIGURES:
            _truth(pixels, pc, s, patch.truth_colours)
        if pending:
            entry, ends, regs = pending
            if pc not in ends:
                return
            if pc != regs[24]:
                fail("control flow", (hex(entry), hex(pc), hex(regs[24])))
            diff = [(i, regs[i], s.registers[i]) for i in CMP if regs[i] != s.registers[i]]
            if diff:
                fail("register " + hex(entry), diff)
            wrong = [(hex(a), b, s.memory[a]) for a, b in hm.changes.items() if b != s.memory[a]]
            if wrong:
                fail("game write " + hex(entry), (len(wrong), wrong[:3]))
            if entry in (0xE3D2, 0xE0C3):
                if hm.publish_start is None:
                    fail("missing raster window", s.tracer.frame_index)
                else:
                    start = int(hm.publish_start // 228)
                    finish = int(hm.device.now() // 228)
                    if not 136 <= start % 311 <= 255 or finish - start >= 311 - start % 311 + 8:
                        fail("visible copy crossed beam", (s.tracer.frame_index, start % 311, finish % 311))
                    counts["longest commit in lines"] = max(counts["longest commit in lines"], finish - start)
                actual = hm.picture()
                bad = int(np.count_nonzero(pixels != actual))
                counts["published updates"] += 1
                counts["expected opaque pixels"] += int(np.count_nonzero(pixels >= 0))
                if bad:
                    yy, xx = np.nonzero(pixels != actual)
                    fail(
                        "sprite picture",
                        (
                            s.tracer.frame_index,
                            hex(entry),
                            bad,
                            int(xx[0]),
                            int(yy[0]),
                            int(pixels[yy[0], xx[0]]),
                            int(actual[yy[0], xx[0]]),
                        ),
                    )
                if clean is None or bytes(hm.physical[i] for i in region) != clean:
                    fail("visible scenery", (s.tracer.frame_index, hex(entry)))
                if bytes(hm.pages[28][i] for i in region) != bytes(s.memory[0x4000 + i] for i in region):
                    fail("logical bitmap", (s.tracer.frame_index, hex(entry)))
                counts["scenery bytes"] += len(region)
            pending = None
        if pc not in CONT:
            return
        regs = hm.event(pc, s)
        counts["site " + hex(pc)] += 1
        counts["hook real T"] += round(hm.elapsed)
        if pc != 0xE8EF and s.registers[26]:
            fail("interrupts enabled inside mapped hook", hex(pc))
        if collect and pc not in states:
            states[pc] = (
                list(s.registers),
                bytes(s.memory.memory[1]) + bytes(s.memory.memory[2]) + bytes(s.memory.memory[3]),
            )
        pending = (pc, CONT[pc], regs)

    watched = interior | set(CONT) | {a for ends in CONT.values() for a in ends} | FIGURES | {0xE137, 0xE191}
    n, err = rzx.trace(str(rzx_path), watched, at, stop=stop)
    counts["frames"] = n
    if err:
        fail("desync", err)
    if not counts["expected opaque pixels"]:
        fail("no visible sprite samples", n)
    return (counts, examples, states) if collect else (counts, examples)


def boot_check(nex, z80, patch=None):
    """Check game banks after the actual setup, including RAM under the temporary stack."""
    from . import nextboot
    from skoolkit import simutils
    from skoolkit.snapshot import Snapshot
    from skoolkit.simulator import Simulator

    game = z80tonex.Z80Snapshot(str(z80))
    if patch:
        patch.apply(game)
    original = simutils.from_snapshot(Simulator, Snapshot.get(str(z80))).registers
    _, tail, length = nextboot.tail_of(str(nex))
    failures = []
    for nexload in (False, True):
        st = nextboot.boot(str(nex), game.pc, nexload=nexload, sysrom=nextboot.system_rom3()[0])
        if st["bad"] or st["mmu"] != [255, 255, 10, 11, 4, 5, 0, 1]:
            failures.append(("boot mapping", nexload, st["bad"][:3], list(st["mmu"])))
        if any(st["R"][i] != original[i] for i in CMP):
            failures.append(
                (
                    "start registers",
                    nexload,
                    [(i, st["R"][i], original[i]) for i in CMP if st["R"][i] != original[i]],
                )
            )
        for bank in range(8):
            st["mmu"][6:8] = [bank * 2, bank * 2 + 1]
            actual = bytes(st["mem"][i] for i in range(0xC000, 0x10000))
            expected = game.banks[bank]
            diff = [
                i
                for i, (a, b) in enumerate(zip(actual, expected))
                if a != b and not (bank == 5 and tail <= i + 0x4000 < tail + length)
            ]
            if diff:
                failures.append(("boot RAM", nexload, bank, len(diff), diff[:5]))
        if patch:
            atlas_data = bytearray()
            for off in range(0, len(patch.expected_atlas), 8192):
                st["mmu"][6] = 32 + off // 8192
                atlas_data.extend(st["mem"][i] for i in range(0xC000, 0xE000))
            if atlas_data[: len(patch.expected_atlas)] != patch.expected_atlas:
                failures.append(("boot pattern expansion", nexload))
    return failures


def negative_pattern_page(machine):
    """Replace the first real upload page with transparent pixels."""
    machine.pages[32] = bytes(8192)


def unit_tests(patch, z80):
    """Run the same actor through the directory and the live decoder at all four clocks."""
    from types import SimpleNamespace
    from skoolkit import simutils
    from skoolkit.snapshot import Snapshot
    from skoolkit.simulator import Simulator
    import numpy as np

    snap = Snapshot.get(str(z80))
    source = simutils.from_snapshot(Simulator, snap)
    failures = []
    checked = 0
    for live, damage in ((False, False), (True, False), (False, True)):
        for speed in range(4):
            # Synthetic contrasting attributes also exercise a coloured ink on black.
            source.memory[0x5800 + 9 * 32 + 9] = (0x41, 0x70, 0x38, 0x78)[speed]
            hm = HookMachine(patch)
            hm.device.nr[7] = speed
            if live:
                hm.state[0x800:0xA00] = bytes(512)
            if damage:
                negative_pattern_page(hm)

            def run(pc):
                regs = list(source.registers)
                regs[2], regs[4], regs[5], regs[6], regs[7] = 32, 48, 64, 0x8E, 0xE1
                regs[24] = pc
                sample = SimpleNamespace(memory=source.memory, registers=regs)
                hm.event(pc, sample)
                return sample

            run(0xDF80)
            run(0xD629)
            sample = run(0xE59E)
            run(0xE3D2)
            expected = np.full((192, 256), -1, dtype=np.int16)
            _truth(expected, 0xE59E, sample, patch.truth_colours)
            differs = np.any(expected != hm.picture())
            if bool(differs) != damage or hm.device.nr[7] != speed:
                failures.append((live, damage, speed, bool(differs), hm.device.nr[7]))
            checked += 1
    return checked, failures


TAPE_NAME = "Road Runner and Wile E. Coyote (1991)(Hi-Tec Software)[48-128K].tzx"
TAPE_MD5 = "06239d172b509dce5c78598a7c63ccd6"
TRAINERS = (
    ("254 starting lives", ((0xD437, 3, 254),)),
    ("Infinite lives", ((0xD746, 0x3D, 0xB7), (0xD78A, 0x3D, 0xB7))),
    ("Survive empty energy", ((0xD737, 0xC2, 0xC3), (0xDEE1, 0xC8, 0))),
    ("Start with full energy", ((0xD43C, 8, 47),)),
)


def tape_patch(tape_path, start, base, destination, enhanced):
    """Reconstruct all eight banks from the full tape, then test each menu combination."""
    from hashlib import md5
    from itertools import product
    from . import nxc

    tape = Path(tape_path).read_bytes()
    if md5(tape).hexdigest() != TAPE_MD5:
        raise ValueError("Road Runner requires the original full-game [48-128K] TZX")
    if md5(tape[430 : 430 + 6912]).hexdigest() != "6550bfb1c1ff3974f350224c04abd375":
        raise ValueError("The patch-time loading picture differs")
    table, _ = nxc.make_tape_table(tape, nxc.KIND_TZX, Path(start).read_bytes())
    parts = nxc.parse_tape_table(table, (tape, nxc.KIND_TZX))
    copies = list(parts["copies"])
    sites = []
    for bank, offset, data in parts["sites"]:
        if (bank, offset) == (0, 0x2A2A):
            # Two modified operands surround 14 bytes of the player's main load.
            if len(data) != 16 or tape[430 + 0xAA2B : 430 + 0xAA39] != data[1:-1]:
                raise ValueError("Unexpected 128K start operands at EA2A")
            sites.extend(((bank, offset, data[:1]), (bank, offset + 15, data[-1:])))
            copies.append((4, 1 + 0xAA2B, 14, bank, offset + 1))
        else:
            sites.append((bank, offset, data))
    copies.sort(key=lambda row: (nxc.ORDER.index(row[3]), row[4]))
    revised = nxc.tape_table(parts["header"], parts["crc"], copies, sites)
    snapshot = nxc.snapshot_banks(str(start))
    if nxc.TapeSnapshot(tape, nxc.KIND_TZX, revised).banks != snapshot:
        raise ValueError("Tape and start state do not reproduce the game")
    expected = Path(base).read_bytes()
    banks = nxc.nex_banks(expected)
    blocks = []
    for label, changes in TRAINERS:
        for address, old, _ in changes:
            offset = address - 0xC000
            if snapshot[0][offset] != old or banks[0][offset] != old:
                raise ValueError(f"{label} instruction mismatch at {address:04X}")
        blocks.append(nxc.trn1(label, [(0, a - 0xC000, v) for a, _, v in changes]))
    title = "Road Runner and Wile E. Coyote"
    info = dict(
        title=title,
        version="1.1",
        build_screen="430",
        publisher="Hi-Tec Software",
        changes="Original hardware sprites plus optional painted colours for all 137 poses.",
        enhanced_1="Painted Road Runner, Coyote, vehicles, gadgets and film cels.",
        trainers_played="Four optional trainers. The capture branch preserves the lives counter.",
        cheats_source="Original archive POKEs with corrected capture flags. Full starting energy uses the game cap of 47.",
    )
    patch, _ = nxc.make(
        str(tape_path),
        str(base),
        dict(file=TAPE_NAME, title=title),
        info,
        start=str(start),
        trainer_blocks=blocks,
        colours={"Enhanced": str(enhanced)},
    )
    cipher, fields = nxc.check_key(patch, tape)[:2]
    fields = [
        (tag, body[:3] + cipher.block(tag, 0)(nxc.zx0(revised)) if tag == nxc.TAPE_TAG else body)
        for tag, body in fields
    ]
    patch = nxc.seal(patch[: nxc.CHECK_AT], fields, cipher)
    if (
        nxc.game_snapshot(nxc.check_key(patch, tape), tape).banks != snapshot
        or nxc.apply(patch, game=tape) != expected
    ):
        raise ValueError("Untrained tape build mismatch")
    enhanced_image = Path(enhanced).read_bytes()
    for flags in product((False, True), repeat=len(TRAINERS)):
        chosen = [i + 1 for i, on in enumerate(flags) if on]
        bank = bytearray(banks[0])
        plain_bank = bytearray(snapshot[0])
        for i in chosen:
            for address, _, value in TRAINERS[i - 1][1]:
                bank[address - 0xC000] = value
                plain_bank[address - 0xC000] = value
        unfixed = nxc.original_with_pokes(patch, tape, chosen)
        if nxc.Z80Snapshot(unfixed).banks != {**snapshot, 0: bytes(plain_bank)}:
            raise ValueError(f"Original game and trainers mismatch: {chosen}")
        for choice, image in ((None, expected), ("Enhanced", enhanced_image)):
            got = nxc.apply(patch, game=tape, chosen=chosen, colours=choice)
            if got[:512] != image[:512] or nxc.nex_banks(got) != {**nxc.nex_banks(image), 0: bytes(bank)}:
                raise ValueError(f"Menu combination mismatch: {choice}, {chosen}")
    Path(destination).write_bytes(patch)
    return len(patch)


def auto(a, z80, name, out, say):
    from hashlib import md5

    say("Engine    : Road Runner, full 128K tape release")
    for tape in getattr(a, "tape", []) or []:
        if md5(Path(tape).read_bytes()).hexdigest() != "06239d172b509dce5c78598a7c63ccd6":
            raise ValueError("Road Runner requires the original full-game [48-128K] TZX")
    plain = Path(out) / (name + ".nex")
    sprites = Path(out) / (name + "_sprites.nex")
    z80tonex.convert(str(z80), str(plain), tail_req=TAIL_ADDR, keep_printer_buffer=True)
    plain.write_bytes(z80tonex.automap_off(plain.read_bytes()))
    original = build(z80, sprites)
    if md5(sprites.read_bytes()).hexdigest() != ORIGINAL_MD5:
        raise ValueError("Default differs from published 1.0")
    enhanced = Path(out) / (name + "_enhanced.nex")
    from . import coloursheet, recolour as rc
    colour_file = rc.build_colours_path(_profile_path().with_name("road_runner_colours.json"))
    patch = build(z80, enhanced, coloursheet.load(colour_file))
    say("Plain     : " + plain.name)
    say("Sprites   : " + sprites.name)
    say("Enhanced  : " + enhanced.name)
    bad = boot_check(plain, z80) + boot_check(sprites, z80, original) + boot_check(enhanced, z80, patch)
    ok = not bad
    say(
        "Boot      : simulated plain, original sprites and enhanced sprites, normal loader and NEXLOAD, all eight banks, registers and pattern expansion: "
        + ("OK" if ok else "MISMATCH " + str(bad[:5]))
    )
    checked, failures = unit_tests(patch, z80)
    say(
        "Unit      : %d clock, live decode and corrupted-pattern cases, %s"
        % (checked, "PASSED" if not failures else "FAILED " + str(failures))
    )
    ok = ok and not failures
    for recording in a.rzx or []:
        counts, examples = verify(patch, recording, stop=a.quick)
        bad = {k: v for k, v in counts.items() if k.endswith("!")}
        say(
            "Verify    : %s, %d frames, %d presentations, %d scenery bytes, %d opaque pixels, longest commit %d lines, %s"
            % (
                Path(recording).name,
                counts["frames"],
                counts["published updates"],
                counts["scenery bytes"],
                counts["expected opaque pixels"],
                counts["longest commit in lines"],
                "PASSED" if not bad else "FAILED " + str((bad, examples)),
            )
        )
        ok = ok and not bad
    if ok and not getattr(a, "no_nxc", False):
        supplied = getattr(a, "tape", []) or [Path(z80).with_name(TAPE_NAME)]
        if len(supplied) != 1 or not Path(supplied[0]).is_file():
            raise ValueError("Pass the full [48-128K] TZX with --tape to build the Road Runner NXC")
        destination = Path(out) / "Road Runner and Wile E. Coyote 1.1.nxc"
        size = tape_patch(supplied[0], z80, sprites, destination, enhanced)
        say(f"NXC       : {destination.name}, {size} bytes, all 48 menu selections checked")
        a.no_nxc = True  # the generic snapshot packager would use a different player file
    say("Result    : " + ("PASSED" if ok else "FAILED"))
    return ok
