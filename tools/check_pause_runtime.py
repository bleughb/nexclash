"""Assemble the example adapter. With --overspec, exercise chord, settings and return."""
import argparse
import json
import struct
import subprocess
import tempfile
from pathlib import Path

from sjasmplus.sjasm import find


def check(root, work, emulator):
    image = work / "example.bin"
    subprocess.run([find(), "--nologo", "--msg=err", "--raw=" + str(image), "example.asm"],
                   cwd=root / "asm/pause", check=True)
    if not emulator:
        return
    header = bytearray(512)
    header[:8] = b"NextV1.2"
    header[9] = 2
    header[18 + 2] = header[18 + 5] = 1
    struct.pack_into("<HH", header, 12, 0x9ff0, 0x8000)
    (work / "example.nex").write_bytes(header + bytes(16384) + image.read_bytes().ljust(16384, b"\0"))
    steps = [{"tool": "load", "args": {"path": str(work / "example.nex")}}]

    def run(frames):
        steps.append({"tool": "run", "args": {"frames": frames}})

    def keys(*buttons):
        steps.append({"tool": "keys", "args": {"keys": list(buttons), "frames": 10}})
        run(6)

    def capture(page, offset, length, name):
        steps.append({"tool": "read_memory", "args": {"page": page, "address": offset,
                     "length": length, "path": str(work / name)}})

    run(12)
    capture(10, 0, 6912, "before")
    keys("g")
    capture(10, 0, 6912, "single")
    keys("g", "h")
    capture(10, 0, 6912, "home")
    keys("2")
    keys("3")
    keys("1")
    keys("enter")
    capture(10, 0, 6912, "after")
    capture(4, 256, 2, "state")
    scenario = work / "scenario.json"
    scenario.write_text(json.dumps(steps))
    subprocess.run([emulator, "--headless", "--cold", "--data-dir", str(work / "settings"),
                    "--scenario", str(scenario)], check=True, stdout=subprocess.DEVNULL)
    before = (work / "before").read_bytes()
    assert len(before) == 6912 and before[0] == 0xaa
    assert (work / "single").read_bytes() == before
    assert (work / "home").read_bytes() != before
    assert (work / "after").read_bytes() == before
    assert (work / "state").read_bytes() == bytes([1, 1])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--overspec", help="path to the OverSpec executable")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        check(Path(__file__).resolve().parents[1], Path(tmp), args.overspec)
    print("Pause runtime checks passed")
