"""Compare native and sprite NEX execution on the same OverSpec core."""

import filecmp
import hashlib
import json
import os
import struct
import subprocess
import zlib
from pathlib import Path
from unittest.mock import patch

from skoolkit import ROM128, rzxplay

from . import hysteria, hysteria_atlas, rzx, z80tonex

PROBE = Path(__file__).resolve().parents[1] / "tools/probes/hysteria/replay.c"


def probe_id():
    symbols = hysteria.load_profile()["hooks"]["syms"]
    entry = (symbols["after_first_ground"] + symbols["end_scroll_pass"]).encode()
    return hashlib.sha256(PROBE.read_bytes() + Path(__file__).read_bytes() + entry +
                          hysteria_atlas.KINDS.read_bytes()).hexdigest()


def kinds_header():
    """C tables of the figure kinds: each kind's ULA colour and every figure's kind."""
    kinds = json.loads(hysteria_atlas.KINDS.read_text())["kinds"]
    names = list(kinds)
    info, figures, seen = [], [], {}
    for index, (name, kind) in enumerate(kinds.items()):
        base, bright = hysteria_atlas.spectrum_colour(kind["colour"])
        bolt = all(key.endswith(" bolt") for key in kind["figures"])
        info.append(f'    {{"{name}", {base | (8 if bright else 0)}, {int(bolt)}}},')
        if kind.get("draw") == "sampled":
            shimmer = index
            continue
        for key in kind["figures"]:
            address, size, _ = key.split()
            width, height = map(int, size.split("x"))
            spec = (int(address, 16), width, height)
            if spec in seen:
                # Solid and inverted views, and shared shapes, keep one kind and colour.
                if kinds[names[seen[spec]]]["colour"] != kind["colour"]:
                    raise ValueError(f"Hysteria figure {key} has two colours")
                continue
            seen[spec] = index
            figures.append(f"    {{0x{spec[0]:04x}, {width}, {height}, {index}}},")
    return "\n".join([
        "static const struct { const char *name; uint8_t colour, bolt; } kind_info[] = {",
        *info, "};",
        "static const struct { uint16_t address; uint8_t width, height, kind; } kind_figures[] = {",
        *figures, "};",
        f"#define KIND_COUNT {len(info)}", f"#define SHIMMER_KIND {shimmer}", ""])


def compile_probe(work):
    core = os.environ.get("NEXCLASH_OVERSPEC_CORE")
    if not core:
        raise ValueError("Set NEXCLASH_OVERSPEC_CORE to OverSpec's classic source directory")
    core = Path(core).resolve()
    source = (core / "nx.c").read_text()
    # Only instrument bus operations and instruction boundaries. The CPU,
    # contention, graphics, hardware interrupts and CTC use the installed core.
    edits = (
        ("if (p) p[a & 0x1FFF] = v;", "if (p) { screen_write(a); p[a & 0x1FFF] = v; }"),
        ("uint8_t v = portRead(p);", "uint8_t v = keyboard(p, portRead(p));"),
        ("static void zm_out(uint16_t p, uint8_t v) {",
         "static void zm_out(uint16_t p, uint8_t v) { beeper(p, v);"),
        ("static void instructionRuns(int d) {", "static void instructionRuns(int d) { live_observe();"),
        ('#include "ctc.inc"', '#include "probe_ctc.inc"'),
    )
    for old, new in edits:
        if source.count(old) != 1:
            raise ValueError("Unsupported OverSpec source at " + old)
        source = source.replace(old, new)
    ctc = (core / "ctc.inc").read_text()
    before_irq = "stepDiv = speedDiv(); zT = stepT0 = 0; z80_int();"
    if ctc.count(before_irq) != 1:
        raise ValueError("Unsupported OverSpec interrupt entry")
    (work / "probe_ctc.inc").write_text(ctc.replace(before_irq, "interrupt_event(); " + before_irq))
    (work / "kinds.h").write_text(kinds_header())
    declarations = """#include <stdint.h>
static void screen_write(uint16_t);
static uint8_t keyboard(uint16_t, uint8_t);
static void beeper(uint16_t, uint8_t);
static void interrupt_event(void);
static void live_observe(void);
"""
    syms = hysteria.load_profile()["hooks"]["syms"]
    probe = work / "probe.c"
    probe.write_text(declarations + source + "\n" + PROBE.read_text() +
                     "\nstatic void live_observe(void) { if (!replay) observe(); }\n")
    binary = work / "probe"
    subprocess.run([os.environ.get("CC", "cc"), "-O2", "-ffp-contract=off", "-I", str(work), "-I", str(core),
                    f'-DPROBE_ID="{probe_id()}"',
                    "-DAFTER_GROUND=" + syms["after_first_ground"],
                    "-DEND_SCROLL=" + syms["end_scroll_pass"], str(probe), "-o", str(binary),
                    "-lz", "-lcrypto", "-lm"], check=True)
    return binary


def capture(recording, path, limit):
    """Save original M1 budgets, ordered input ports and independent machine state."""
    advance = rzxplay.RZXTracer.next_frame
    read = rzxplay.RZXTracer.read_port
    ports = bytearray()
    count = 0

    def read_port(tracer, regs, port):
        value = read(tracer, regs, port)
        ports.extend(struct.pack("<HB", port, value))
        return value

    def next_frame(tracer):
        nonlocal count
        if tracer.frame_index >= 0:
            sim = tracer.simulator
            regs = sim.registers
            frame = tracer.frames[tracer.frame_index]
            output.write(struct.pack("<7I", frame.fetch_counter, len(ports) // 3, regs[24],
                                     regs[12], regs[26], regs[15], zlib.crc32(sim.memory.banks[5][:6912])))
            output.write(ports)
            ports.clear()
            count += 1
        return advance(tracer)

    with (path.open("wb") as output,
          patch.object(rzxplay.RZXTracer, "next_frame", next_frame),
          patch.object(rzxplay.RZXTracer, "read_port", read_port)):
        ctx, _ = rzx._replay(str(recording), stop=limit)
    expected = rzx.frame_count(str(recording))
    expected = min(limit, expected) if limit else expected
    if not count or count != expected or count != ctx.frame_count:
        raise ValueError(f"Captured {count} of {expected} RZX frames")
    return count


def compare(binary, work, control, sprites, route, fields, colours=None):
    """Both runs must match; the sprite run's colour counts go into COLOURS (a list)."""
    pictures = work / "pictures.bin"
    logs = []
    summaries = []
    for kind, image in (("native", control), ("sprites", sprites)):
        log = work / (kind + ".events")
        run = subprocess.run([binary, kind, image, route, ROM128[1], pictures, log, str(fields)],
                             capture_output=True, text=True)
        if run.returncode:
            raise ValueError(run.stderr.strip() or "OverSpec probe failed")
        logs.append(log)
        summaries.append(run.stdout.strip())
        if kind == "sprites" and colours is not None:
            colours.extend(line for line in run.stderr.splitlines() if line.startswith("colours:"))
    if summaries[0] != summaries[1] or not filecmp.cmp(*logs, shallow=False):
        raise ValueError("Native and sprite update, interrupt, beeper or title streams differ")
    return summaries[0]


def recording_pair(binary, work, recording, limit, colours=None):
    source = work / "start.z80"
    _, extension = rzx.extract(str(recording), str(source))
    if extension != "z80" or not z80tonex.Z80Snapshot(str(source)).is128:
        raise ValueError("Hysteria verification needs its native 128K recording start")
    plain = work / "original.nex"
    z80tonex.convert(str(source), str(plain), tail_req=0x8708, keep_printer_buffer=True, quiet=True)
    plain.write_bytes(z80tonex.automap_off(plain.read_bytes()))
    sprites = work / "sprites.nex"
    hysteria.build(source, sprites)
    frames = work / "frames.bin"
    count = capture(recording, frames, limit)
    return count, compare(binary, work, plain, sprites, frames, count, colours)

def probe_binary(work):
    """Use the installed probe or build it against a local OverSpec source tree."""
    path = os.environ.get("NEXCLASH_HYSTERIA_PROBE")
    if not path:
        return compile_probe(work)
    binary = Path(path).resolve()
    identity = subprocess.check_output([binary, "--id"], text=True).strip()
    if identity != probe_id():
        raise ValueError("Recompile the Hysteria probe for this verifier and assembly profile")
    return binary


if __name__ == "__main__":
    import argparse
    import shutil
    from tempfile import TemporaryDirectory

    parser = argparse.ArgumentParser(description="Build the Hysteria differential replay probe")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as temp:
        shutil.copy2(compile_probe(Path(temp)), args.output)
