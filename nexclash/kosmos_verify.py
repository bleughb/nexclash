"""Run the assembled Kosmos renderer at the original recording's interrupt boundaries.
clock_table() regenerates the native plot clock the builder ships (docs/profiles/kosmos_clock.zlib)."""

from . import sk as _sk
import ctypes
from collections import Counter
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import re
import struct
import subprocess
from types import SimpleNamespace
from unittest.mock import patch
from zipfile import ZipFile
import zlib

import numpy
from skoolkit import rzxplay
from . import kosmos, rzx, z80tonex

# Attribute cell of each sprite-plane pixel (Spectrum bitmap byte * 8 + bit).
_BYTE = numpy.arange(49152) // 8
PIXEL_CELL = (_BYTE >> 11) * 256 + (_BYTE & 255)


def shown(owners, attributes):
    """The figure pixels the original shows: none in a cell whose ink and paper are one colour (the blue
    frame's sides, the black margins beyond it, a room being repainted hide whatever is drawn there)."""
    cells = numpy.frombuffer(attributes, numpy.uint8)
    hidden = (cells & 7) == ((cells >> 3) & 7)
    pixels = numpy.frombuffer(owners, numpy.uint8).copy()
    pixels[hidden[PIXEL_CELL]] = 0
    return pixels.tobytes()


def compile_core(work, archive):
    data = archive.read_bytes()
    if (
        sha256(data).hexdigest()
        != "9fea9f00a60ab91dc3db287ad608f88010dc53cf34d9a4b60ce6c9e6664cc3de"
    ):
        raise ValueError("Unexpected OverSpec verification source")
    source = work / "classic"
    with ZipFile(BytesIO(data)) as bundle:
        bundle.extractall(source)
    code = (source / "nx.c").read_text()
    site = "uint8_t v = portRead(p); portLate(p);"
    if code.count(site) != 1:
        raise ValueError("Unsupported OverSpec input interface")
    (work / "kosmos_next_core.c").write_text(
        code.replace(site, "uint8_t v = recorded_input(p,portRead(p)); portLate(p);")
    )
    adapter = Path(__file__).resolve().parents[1] / "tools/probes/kosmos_replay.c"
    output = work / "kosmos_replay.so"
    subprocess.run(
        [
            "cc",
            "-O2",
            "-fPIC",
            "-shared",
            "-I" + str(work),
            "-I" + str(source),
            str(adapter),
            "-o",
            str(output),
            "-lz",
            "-lm",
        ],
        check=True,
    )
    return ctypes.CDLL(str(output))



def clock_table(reference, work):
    """Time the original 4x24 masked plot on the pinned OverSpec core at each X
    shift and two-line beam phase. Returns the uncompressed records the builder
    loads into banks 27-34; the column dictionary must match the assembler."""
    archive = (reference / "overspec-classic.zip").read_bytes()
    if (
        sha256(archive).hexdigest()
        != "9fea9f00a60ab91dc3db287ad608f88010dc53cf34d9a4b60ce6c9e6664cc3de"
    ):
        raise ValueError("Unexpected OverSpec core")
    with ZipFile(BytesIO(archive)) as bundle:
        bundle.extractall(work)
    source = (work / "nx.c").read_text()
    site = "  if (dev.tracing) devStep();"
    if source.count(site) != 1:
        raise ValueError("Unsupported instruction observer")
    (work / "kosmos_clock_core.c").write_text(
        source.replace(site, "  sample_store();" + site)
    )
    root = Path(__file__).resolve().parents[1]
    library = work / "kosmos_clock.so"
    subprocess.run(
        ["cc", "-O2", "-fPIC", "-shared", "-I" + str(work),
         str(root / "tools/probes/kosmos_clock.c"), "-o", str(library), "-lz", "-lm"],
        check=True,
    )
    core = ctypes.CDLL(str(library))
    snap = z80tonex.Z80Snapshot(str(reference / "keyboard.z80"))
    game = work / "original.nex"
    z80tonex.convert(str(reference / "keyboard.z80"), str(game), quiet=True)
    image = game.read_bytes()
    records = bytearray()
    groups = {}
    for shift in range(8):
        for pair in range(156):
            samples = (ctypes.c_int * 98)()
            phase = ((pair * 2 + 64) % 312) * 1792
            result = core.clock_plot(image, len(image), snap.pc, snap.sp, phase, shift, 1, samples)
            if result:
                raise RuntimeError((shift, phase, result))
            times = [round(value / 112) for value in samples[2:]]
            records.extend(struct.pack("<HH", round(samples[1] / 112), times[0]))
            for row in range(24):
                first, *following = times[4 * row : 4 * row + 4]
                entry = tuple(value - first for value in following)
                index = groups.setdefault(entry, len(groups))
                records.extend(struct.pack("bB", first - times[0] - 59 * row, 4 * index))
    asm = (root / "asm/kosmos_hooks.asm").read_text()
    dictionary = asm.split("\ncolumn_times:\n")[1].split("\nclock_end:")[0]
    expected = [int(value) for value in re.findall(r"\d+", dictionary)]
    if expected != [v for group in groups for v in (0, *group)]:
        raise ValueError("Column timing table differs from the assembler")
    return bytes(records)


def check_clock(reference, work):
    """The shipped clock table must equal one regenerated from the original."""
    shipped = Path(__file__).resolve().parents[1] / "docs/profiles/kosmos_clock.zlib"
    if clock_table(reference, work) != zlib.decompress(shipped.read_bytes()):
        raise ValueError("docs/profiles/kosmos_clock.zlib differs from the original's measured clock")
    return 8 * 156

def configure_boundaries(core):
    h = kosmos.load_profile()["hooks"]
    rom = bytes.fromhex(h["rom"])

    def at(seq, start=0):
        return 0x386E + rom.index(bytes.fromhex(seq), start)

    # For native instructions displaced by a jump, match only their final instruction.
    def alias(pc, loc, second=0):
        core.alias_pc(pc, loc, second)

    key = at("e52a785c2322785c7cb52003fd3440d5cdbf02d1e1")
    core.irq_point(key, at("7723dd23c36ee7"))
    for pc, delta in [
        (0x39, 0),
        (0x3A, 1),
        (0x3D, 4),
        (0x3E, 5),
        (0x41, 8),
        (0x42, 9),
        (0x43, 10),
        (0x45, 12),
        (0x49, 15),
        (0x4A, 16),
        (0x4D, 19),
        (0x4F, 20),
    ]:
        alias(pc, key + delta)
    s = at("3e08a7fdcb014e")
    row = at("eb081aa0aea9", s - 0x386E)
    for pc, delta in [
        (0xBB6, 0),
        (0xBB7, 1),
        (0xBB8, 2),
        (0xBB9, 3),
        (0xBBA, 4),
        (0xBBB, 5),
    ]:
        alias(pc, row + delta)
    end = at("1208dad30b14233d20", row - 0x386E)
    for pc, delta in [
        (0xBBC, 0),
        (0xBBD, 1),
        (0xBBE, 2),
        (0xBC0, 5),
        (0xBC1, 6),
        (0xBC2, 7),
        (0xBC3, 8),
    ]:
        alias(pc, end + delta)
    alias(0xBAA, at("3e08a7c3ab0b") + 2, s + 2)
    alias(0xBAB, s + 3)
    alias(0xBAF, s + 7)
    attrread = kosmos.Patch().symbols["attr_read"]
    alias(
        0x2593, at("c3282d", attrread - 0x386E), at("7ec3282d", attrread - 0x386E) + 1
    )
    alias(0xE42B, at("e54843c32de4") + 1)
    alias(0xE42C, at("e54843c32de4") + 2)
    alias(0xE796, kosmos.Patch().symbols["restore_byte"])
    work = bytes.fromhex(h["work"])
    wp = lambda seq: 0xC000 + work.index(bytes.fromhex(seq))
    syms = kosmos.Patch().symbols
    core.strip_point(syms["strip_mode"])
    alias(0xE790, wp("21009e110048010008") + 3)
    alias(0xE793, wp("21009e110048010008") + 6)
    alias(0xE8A7, syms["attr_byte"])
    for pc in (0xE85E, 0xE87E, 0xE892):
        alias(pc, syms["strip_copy_byte"])
    alias(0xE899, syms["strip_fill_byte"])
    alias(0xE89A, syms["strip_fill_byte"] + 1)
    alias(0xE89B, syms["strip_fill_byte"] + 2)
    # The shared LDI consumes the equivalent of the native LDIR. Displaced POPs follow.
    alias(0xE860, wp("e1e52161e8e3"))
    alias(0xE880, wp("c1e52181e8e3"))
    alias(0xE7ED, wp("2100400618c5"))
    alias(0xE7F0, wp("2100400618c5") + 3)
    alias(0xE7F2, wp("2100400618c5") + 5)
    alias(0xE7F3, wp("06007eeefff5"))
    alias(0xE7F5, wp("06007eeefff5") + 2)
    alias(0xE7F6, wp("06007eeefff5") + 3)
    alias(0xE7F8, syms["flash_write"])
    alias(0xE7F9, syms["flash_write"] + 1)
    alias(0xE7FA, syms["flash_write"] + 2)
    for store_pc in kosmos.ROOM_WRITES:
        # The original EX and store are in the ROM veneer. Its return PC
        # now sits on top of the original stack.
        for delta in (0, 1):
            core.room_pc(store_pc - delta, syms["room_paint"] + 3 - delta, store_pc + 1)
    alias(0x2303, at("77c3db0b", syms["dot_gate"] - 0x386E))
    alias(0x2304, at("77c3db0b", syms["dot_gate"] - 0x386E) + 1)
    alias(0xE76B, at("23dd23c36ee7"))
    alias(0xE76C, at("23dd23c36ee7") + 1)


def replay(path, work, archive, stop=None, hooks=None):
    start, extension = rzx.extract(str(path), str(work / "start.z80"))
    if extension != "z80":
        raise ValueError(f"Unsupported recording snapshot format {extension}")
    snapshot = z80tonex.Z80Snapshot(start)
    nex = work / "replay.nex"
    kosmos.build(Path(start), nex, patch=hooks)
    core = compile_core(work, archive)
    data = nex.read_bytes()
    if not core.begin(data, len(data), snapshot.pc, snapshot.sp):
        raise ValueError("Kosmos NEX failed to reach the recording start")
    configure_boundaries(core)
    # Sprite plane at original machine stores, addressed by Spectrum bitmap byte.
    owners = bytearray(49152)
    saved = bytearray(16384)
    pixels = range(8)
    glyph = []
    figure = False
    shot = False
    clean_delta = {}
    strip_temp = bytearray(32 * 8)
    attr_values = bytearray()
    entries = set(kosmos.PRINTS)
    exits = {x + 3 for x in entries}
    room_writes = set(kosmos.ROOM_WRITES)
    sites = (
        entries
        | exits
        | room_writes
        | {
            0xE76A,
            0xBBC,
            0xC08,
            0xE789,
            0xE796,
            0xE64C,
            0x2303,
            0xE7F8,
            0xE87E,
            0xE892,
            0xE899,
            0xE5C,
            0xE59,
            0xE8A7,
            0xE8B3,
            0xE42D,
            0xE659,
            0xE660,
            0xE665,
            0xE668,
            0xE80,
            0xE82,
            0xE85E,
            0x2593,
        }
    )
    ctx = rzxplay.RZXContext(None)
    ctx.tracefile = True
    visits = Counter()
    last = None
    inputs = bytearray()

    def merged(old, m):
        ink = ((old ^ m[0x5C8F]) & m[0x5C90]) ^ m[0x5C8F]
        if m[0x5C91] & 64:
            ink &= 199
            if not (ink & 4):
                ink ^= 56
        if m[0x5C91] & 16:
            ink &= 248
            if not (ink & 32):
                ink ^= 7
        return ink

    def difference(addr, v, raw):
        if v == raw:
            clean_delta.pop(addr, None)
        else:
            clean_delta[addr] = v

    def trace(_, c, count, pc):
        nonlocal last, figure, shot
        last = pc
        visits[pc] += 1
        if pc not in sites:
            return
        m = c.simulator.memory
        r = c.simulator.registers
        hl = r[6] * 256 + r[7]
        de = r[4] * 256 + r[5]
        if pc in entries:
            figure = True
            shot = pc == 0xB04D
        elif pc in exits:
            figure = False
            shot = False
        elif pc == 0xE76A:
            ix = r[8] * 256 + r[9]
            mask = m[ix + m[0xE75E]]
            art = m[ix]
            pos = 8 * (hl - 0x4000)
            under = 8 * (hl + de - 0x9E00)
            # Masked figures are bright white (15) with opaque black (8),
            # whatever the cell's ink (owner, 2026-11-29).
            for i in pixels:
                bit = 128 >> i
                owners[pos + i] = (
                    (15 if art & bit else 8) if mask & bit else saved[under + i]
                )
        elif pc == 0xBBC and 0x4000 <= de < 0x5800:
            pos = 8 * (de - 0x4000)
            for i in pixels:
                bit = 128 >> i
                if figure and (m[hl] ^ r[3]) & bit:
                    attr = m[0x5800 + (de & 255) + ((de - 0x4000) >> 11) * 256]
                    ink = merged(attr, m)
                    owners[pos + i] = ((ink & 7) | ((ink & 64) >> 3)) or 8
                elif not r[2] & bit or (m[hl] ^ r[3]) & bit:
                    owners[pos + i] = 0
        elif pc == 0xC08:
            old = clean_delta.get(hl, m[hl])
            difference(hl, old if shot else merged(old, m), r[0])
        elif pc in (0xE8A7, 0xE8B3, 0xE660, 0xE668, 0xE82):
            difference(de, clean_delta.get(hl, m[hl]), m[hl])
        elif pc in (0xE42D, 0xE659, 0xE665, 0xE80):
            difference(hl, r[0], r[0])
        elif pc == 0xE789:
            saved[8 * (de - 0x9E00) : 8 * (de - 0x9E00 + 1)] = owners[
                8 * (hl - 0x4000) : 8 * (hl - 0x4000 + 1)
            ]
        elif pc == 0xE796:
            owners[8 * (de - 0x4000) : 8 * (de - 0x4000 + 1)] = saved[
                8 * (hl - 0x9E00) : 8 * (hl - 0x9E00 + 1)
            ]
        elif pc == 0x2303:
            draw = (m[r[12] + 2] + 256 * m[r[12] + 3]) == 0xCE6F
            attr = m[0x5800 + ((hl - 0x4000) >> 11) * 256 + (hl & 255)]
            ink = merged(attr, m)
            for i in pixels:
                if not r[2] & (128 >> i):
                    owners[(hl - 0x4000) * 8 + i] = (
                        (((ink & 7) | ((ink & 64) >> 3)) or 8) if draw else 0
                    )
        elif pc == 0xE7F8:
            for i in pixels:
                pos = (hl - 0x4000) * 8 + i
                if owners[pos]:
                    owners[pos] = 8 if owners[pos] != 8 else 15
        elif pc in room_writes:
            clean_delta.pop(hl, None)
        elif pc == 0x2593:
            attr_values.append(r[0])
        elif pc == 0xE85E:
            k = 8 * (de - 0x5BE0)
            pos = 8 * (hl - 0x4000)
            strip_temp[k : k + 8] = owners[pos : pos + 8]
        elif pc == 0xE892 and 0x5BE0 <= hl < 0x5C00:
            k = 8 * (hl - 0x5BE0)
            pos = 8 * (de - 0x4000)
            owners[pos : pos + 8] = strip_temp[k : k + 8]
        elif pc in (0xE87E, 0xE892, 0xE5C) and 0x4000 <= de < 0x5800:
            pos = (de - 0x4000) * 8
            owners[pos : pos + 8] = (
                owners[(hl - 0x4000) * 8 : (hl - 0x4000) * 8 + 8]
                if 0x4000 <= hl < 0x5800
                else bytes(8)
            )
        elif pc in (0xE59, 0xE899) and 0x4000 <= hl < 0x5800:
            owners[(hl - 0x4000) * 8 : (hl - 0x4000 + 1) * 8] = bytes(8)
        elif pc == 0xE64C:
            for i in pixels:
                if not r[5] & (128 >> i):
                    owners[(hl - 0x4000) * 8 + i] = 0

    read_port = rzxplay.RZXTracer.read_port
    advance = rzxplay.RZXTracer.next_frame

    def read(tr, regs, p):
        v = read_port(tr, regs, p)
        inputs.extend(struct.pack("<HB", p, v))
        return v

    def frame(tr):
        if tr.frame_index >= 0 and visits:
            r = tr.simulator.registers
            clean = bytearray(tr.simulator.memory[0x5800:0x5B00])
            for addr, value in clean_delta.items():
                if 0x5800 <= addr < 0x5B00:
                    clean[addr - 0x5800] = value
            read_bytes = bytes(attr_values)
            core.reads(read_bytes, len(read_bytes))
            variables = bytes(tr.simulator.memory[0xE300:0xE420])
            saved_bitmap = bytes(tr.simulator.memory[0x9E00:0xA600])
            core.compare_state(variables, saved_bitmap)
            err = core.field(
                last,
                visits[last],
                bytes(inputs),
                len(inputs),
                bytes(tr.simulator.memory[0x4000:0x5B00]),
                shown(owners, bytes(tr.simulator.memory[0x5800:0x5B00])),
                r[26],
                r[27],
                bytes(clean),
            )
            if err:
                raise ValueError(
                    f"{path.name} frame {ctx.frame_count} boundary {last:04x} error {err}"
                )
            visits.clear()
            inputs.clear()
            attr_values.clear()

        return advance(tr)

    ctx.total_frames = rzx.frame_count(str(path))
    with (
        _sk.replay_hook(trace),
        patch.object(rzxplay.RZXTracer, "read_port", read),
        patch.object(rzxplay.RZXTracer, "next_frame", frame),
    ):
        for block in rzx.parse_rzx(str(path)):
            options = SimpleNamespace(
                cmio=False, python=False, quiet=True, stop=stop or 0, force=False
            )
            rzxplay.process_block(block.obj, options, 0, ctx)
            if ctx.stop:
                break
    if not core.finish():
        raise ValueError("Incomplete IRQ at end of replay")
    counts = (ctypes.c_ulonglong * 9)()
    state = (ctypes.c_ulonglong * 2)()
    shadow = (ctypes.c_ulonglong * 3)()
    core.counts(counts)
    core.state_counts(state)
    core.shadow_counts(shadow)
    outside = (ctypes.c_ulonglong * 2)()
    core.outside_counts(outside)
    if any(counts[i] for i in (1, 2, 3, 4, 5, 8)) or any(state) or shadow[1] or outside[0]:
        raise ValueError(
            f"{path.name} replay differences: {list(counts)}, state {list(state)}, shadow {list(shadow)}, "
            f"outside the frame {list(outside)}"
        )
    if not counts[0] or (not stop and counts[0] != ctx.total_frames):
        raise ValueError(
            f"{path.name} compared {counts[0]} of {ctx.total_frames} fields"
        )
    return tuple(counts)
