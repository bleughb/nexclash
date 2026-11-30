"""Compare a matched pair of free-running OverSpec machines with a native RZX.

The private ZIP contains precisely the pinned core's compiler inputs, including
its ROM headers. The patch and every measured build are generated locally.
"""

import itertools
import json
import os
import struct
import subprocess
import zipfile
import zlib
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace

from nexclash import rzx, z80tonex
from nexclash.machine import Machine
from nexclash.north_star import PROFILE, NorthStarPatch
from nexclash.simrun import rzx_frames
from skoolkit import rzxplay


def compile_core(directory, archive):
    core = directory / "core"
    core.mkdir()
    with zipfile.ZipFile(archive) as files:
        for name in files.namelist():
            if Path(name).name != name:
                raise ValueError("unexpected path in the pinned emulator sources")
            (core / name).write_bytes(files.read(name))
    source = (core / "nx.c").read_text()
    edits = (
        (
            "static inline uint8_t zm_read(uint16_t a) {",
            "static void game_read(uint16_t,uint8_t);\nstatic inline uint8_t zm_read(uint16_t a) {",
        ),
        (
            "  if (readKind[slot]) return readKind[slot] == 2 ? S.held : v;",
            (
                "  if (a>=0x4000 && a<0x5b00)game_read(a,readKind[slot]==2 ? S.held:v);\n"
                "  if (readKind[slot]) return readKind[slot] == 2 ? S.held : v;"
            ),
        ),
        (
            "static uint8_t zm_in(uint16_t p) {",
            "static uint8_t recorded(uint16_t,uint8_t);\nstatic uint8_t zm_in(uint16_t p) {",
        ),
        ("uint8_t v = portRead(p); portLate(p);", "uint8_t v = recorded(p,portRead(p)); portLate(p);"),
        (
            "static void compose(int y320) {",
            "static void wipe_scan(int, uint32_t *);\nstatic void compose(int y320) {",
        ),
        ("else composeRow(&k, o);", "else composeRow(&k, o); wipe_scan(vc,o);"),
        (
            "static void instructionRuns(int d) {",
            "static void trace_step(void);\nstatic void instructionRuns(int d) { trace_step();",
        ),
        (
            "static void zm_out(uint16_t p, uint8_t v) {",
            "static void trace_port(uint16_t, uint8_t);\nstatic void zm_out(uint16_t p, uint8_t v) { trace_port(p,v);",
        ),
    )
    for before, after in edits:
        if source.count(before) != 1:
            raise ValueError("unrecognised OverSpec core at " + before)
        source = source.replace(before, after)
    syms = json.loads(PROFILE.read_text())["hooks"]["syms"]
    defs = "#define PC_COMMIT {}\n#define PC_WAIT {}\n".format(syms["commit_done"], syms["wait_line"])
    (core / "check.c").write_text(defs + source + Path(__file__).with_name("check.inc").read_text())
    exe = directory / "monitor"
    subprocess.run(
        ["cc", "-O2", "-ffp-contract=off", str(core / "check.c"), "-o", str(exe), "-lz", "-lcrypto", "-lm"],
        check=True,
    )
    return exe


def capture(path, work, limit):
    """Align both machines at the same play entry. Retain native port, RNG and screen evidence."""
    active = False
    crcs = []
    original_read = rzxplay.RZXTracer.read_port

    def port(tracer, regs, address):
        value = original_read(tracer, regs, address)
        if active:
            ports.write(struct.pack("<HB", address, value))
        return value

    def observe(pc, sim):
        nonlocal active
        if pc == 0xAD2D and not active:
            (work / "start.z80").write_bytes(Machine.z80_bytes(SimpleNamespace(sim=sim)))
            active = True
        if active and pc in (0xB301, 0xB30D, 0xB3AF):
            choices.write(struct.pack("<HB", pc, sim.registers[15]))
        if active and pc == 0xFB2A:
            crcs.append(zlib.crc32(bytes(sim.memory[0x8000:0x9B00])))

    with (work / "ports").open("wb") as ports, (work / "choices").open("wb") as choices:
        rzxplay.RZXTracer.read_port = port
        try:
            count, error = rzx.trace(str(path), (0xAD2D, 0xFB2A, 0xB301, 0xB30D, 0xB3AF), observe, stop=limit)
        finally:
            rzxplay.RZXTracer.read_port = original_read
    total, _ = rzx_frames(str(path))
    if error or count != min(limit or total, total) or not crcs:
        raise ValueError(f"incomplete native replay: {count} frames, {len(crcs)} copies, {error}")
    return count, crcs


def image(source, dest, native=False, negative=False, patch=None):
    from copy import deepcopy

    patch = NorthStarPatch(native=native) if native or patch is None else deepcopy(patch)
    if negative:
        # Change both halves of the actual patch's nibble lookup.
        page = bytearray(patch.extra_banks[13])
        swap = (0, 2, 1)
        for i in range(0x1C00, 0x1E00):
            page[i] = swap[page[i] >> 4] * 16 + swap[page[i] & 15]
        patch.extra_banks[13] = bytes(page)
    z80tonex.convert(str(source), str(dest), patch=patch, quiet=True)
    dest.write_bytes(z80tonex.automap_off(dest.read_bytes()))


def measure(exe, work, label, fields, ports=True, negative=False, source=None, patch=None):
    dest = work / (label + ".nex")
    image(source or work / "start.z80", dest, label == "native", negative, patch)
    paths = {
        key: str(work / (label + "." + ext))
        for key, ext in [("NS_CPU", "reg"), ("NS_MEMORY", "ram"), ("NS_READS", "ula")]
    }
    args = [str(exe), str(dest), str(fields)]
    if ports:
        paths["NS_R_IN"] = str(work / "choices")
        args.append(str(work / "ports"))
    with (work / (label + ".trace")).open("w") as log:
        subprocess.run(args, stdout=log, env={**os.environ, **paths}, check=True)
    rows = defaultdict(list)
    with (work / (label + ".trace")).open() as log:
        for line in log:
            key, *fields = line.split()
            rows[key].append(fields)
    return rows


def intervals(values):
    return [b - a for a, b in itertools.pairwise(values)]


def compare(work, native, candidate, crcs=None):
    pcs = lambda run, pc: [r for r in run["pc"] if r[0] == pc]
    a, b = (pcs(r, "fb2a") for r in (native, candidate))
    if not a or [r[2] for r in a] != [r[2] for r in b]:
        raise ValueError("unequal native/candidate backing screens")
    if crcs is not None:
        # Port-driven play stops at the following read. A final field can end
        # between reads, leaving a further copy after all recorded input.
        exhausted = (work / "ports").stat().st_size
        if [int(r[2], 16) for r in a[: len(crcs)]] != crcs or any(
            int(r[3]) != exhausted for r in a[len(crcs) :]
        ):
            raise ValueError("replay did not reproduce the archive backing screens")
    for pc in ("fb2a", "faef"):
        times = [[int(r[1]) for r in pcs(run, pc)] for run in (native, candidate)]
        if not times[0] or intervals(times[0]) != intervals(times[1]):
            raise ValueError("different field intervals at " + pc)
    edges = [r["edge"] for r in (native, candidate)]
    if [e[2:] for e in edges[0]] != [e[2:] for e in edges[1]]:
        raise ValueError("different beeper transitions")
    gaps = [intervals([int(e[1]) for e in seq]) for seq in edges]
    error = max((abs(x - y) for x, y in zip(*gaps)), default=0)
    if error > 1792:
        raise ValueError(f"beeper gap moved by {error} master ticks")
    for suffix in ("ram", "ula", "reg"):
        p, q = (work / (name + "." + suffix) for name in ("native", "candidate"))
        if suffix == "reg":

            def registers(path):
                return [(r[0], *r[3:]) for r in map(str.split, path.read_text().splitlines())]

            same = registers(p) == registers(q)
        else:
            same = p.read_bytes() == q.read_bytes()
        if not same or not p.stat().st_size:
            raise ValueError("native/candidate " + suffix + " comparison failed")
    v, p, f = (candidate[k] for k in ("video", "present", "finish"))
    if not len(v) == len(p) == len(f) == len(a) or any(any(map(int, r[2:])) for r in v):
        raise ValueError("finished display differs from the native plot or lost a copy")
    if any(x[2] != "257" or x[0] != y[0] or not 257 <= int(y[2]) < 312 for x, y in zip(p, f)):
        raise ValueError("screen/sprite publication outside the border")
    wipes = candidate["wipe-result"]
    if len(wipes) != len(native["wipe-result"]) or any(
        int(w[w.index("strips") + 1]) != 104
        or int(w[w.index("writes") + 1]) != 24960
        or int(w[-1])
        or not int(w[w.index("compared") + 1])
        for w in wipes
    ):
        raise ValueError("incomplete wipe or wrong rendered pixels")
    return len(a), len(edges[0]), error, len(wipes)


def guards_and_trainers(exe, directory, source, pok, patch):
    from itertools import product

    from nexclash import nxc
    from nexclash.north_star import NATIVE_BLOCKS

    # Mutate each guarded span independently, including its last byte.
    addresses = {pc + len(old) - 1 for pc, old, _ in patch.sites} | {hi - 1 for _, hi, _ in NATIVE_BLOCKS}
    for address in addresses:
        snap = z80tonex.Z80Snapshot(str(source))
        bank = (5, 2, 0)[(address - 16384) // 16384]
        page = bytearray(snap.banks[bank])
        page[address % 16384] ^= 1
        snap.banks[bank] = bytes(page)
        try:
            patch.apply(snap)
        except ValueError:
            continue
        raise ValueError(f"accepted modified game code at {address:04X}")

    base = directory / "cheats.nex"
    image(source, base, patch=patch)
    original = base.read_bytes()
    banks = [b for b in nxc.ORDER if original[18 + b]]
    for flags in product((False, True), repeat=3):
        data = bytearray(original)
        for enabled, (_, pokes) in zip(flags, nxc.parse_pok(pok)):
            for bank, addr, value, old in pokes:
                if bank != 8:
                    raise ValueError("expected a 48K trainer")
                offset = 512 + banks.index((5, 2, 0)[(addr - 16384) // 16384]) * 16384 + addr % 16384
                if data[offset] != old:
                    raise ValueError(f"trainer byte differs at {addr:04X}")
                if enabled:
                    data[offset] = value
        base.write_bytes(data)
        result = subprocess.run([str(exe), str(base), "630"], capture_output=True, text=True, check=True)
        tests = [s.split() for s in result.stdout.splitlines() if s.startswith("trainer ")]
        if (
            len(tests) != 2
            or (tests[0][3] == "f9530604") != flags[1]
            or int(tests[1][2]) != (4 if flags[0] or flags[2] else 3)
            or bool(int(tests[1][4])) == flags[2]
            or bool(int(tests[1][5])) == flags[2]
        ):
            raise ValueError(f"trainer behaviour differs for {flags}: {tests}")
    return len(addresses)


def negative_control(exe, directory, source, patch):
    rows = measure(exe, directory, "reversed", 180, ports=False, negative=True, source=source, patch=patch)[
        "video"
    ]
    wrong = sum(int(row[4]) for row in rows)
    if not rows or not wrong or any(int(row[2]) or int(row[3]) for row in rows):
        raise ValueError("independent plot failed its ink/paper negative control")
    return wrong
