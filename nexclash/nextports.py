"""A game's own OUTs to ports the Next answers on. The Next decodes several ports by the low byte alone (docs/LEARNINGS.md 1.3),
so an OUT that a Spectrum ignores changes the screen mode or writes to the DMA or the sprites (Denizen's key reader:
OUT (0xFF),A, another screen mode, seen by no check but the picture). Game-independent.

A replay of the ORIGINAL collects the OUTs (Tap: simrun's on_out hook); a finished build still executes one when the bytes of
that instruction are unchanged in it (a hook that takes the place of the instruction changes them). Not seen: an OUT the
recording never ran, one a hook runs from a copy, and a routine whose entry is replaced while its OUT bytes stay (say so in
the notes line).

    python -m nexclash.nextports SNAPSHOT RECORDING [--stop N]      list the OUTs of one recording
"""
import collections
import re

# Writes change what the build shows or does: 0xFF Timex screen mode, 0x0B / 0x6B DMA, 0x57 sprite attributes,
# 0x5B sprite patterns.
FAULT = {0xFF: 'the Timex screen mode', 0x0B: 'the DMA', 0x6B: 'the DMA', 0x57: 'sprite attributes', 0x5B: 'sprite patterns'}
# A warning only. Sound DACs are heard at most (NextReg 0x08 bit 3 enables them), joystick outputs drive no picture or
# memory; 0x303B (all 16 bits decoded) selects a sprite slot, which a build's own upload selects again.
WARN = {0x1F: 'sound DAC / Kempston joystick', 0x37: 'joystick', 0xDF: 'sound DAC (SpecDrum) / mouse', 0x0F: 'sound DAC',
        0x4F: 'sound DAC', 0x5F: 'sound DAC', 0x3F: 'sound DAC', 0x303B: 'sprite slot select'}
MAX_KEPT = 8                    # values and full port numbers kept a site


def reaches(port):
    """The Next port an OUT to `port` reaches (a key of FAULT or WARN), or None."""
    if port == 0x303B:
        return 0x303B
    low = port & 0xFF
    return low if low in FAULT or low in WARN else None


def name(key):
    return '0x%02X' % key


class Tap:
    """simrun hooks: every OUT that reaches a Next port, by (instruction address, bank at 0xC000+ on 128K, port)."""

    def __init__(self):
        self.got = {}

    def on_out(self, pc, port, value, mem):
        key = reaches(port)
        if key is None:
            return
        bank = mem.o7ffd & 7 if pc >= 0xC000 and hasattr(mem, 'o7ffd') else None
        s = self.got.get((pc, bank, key))
        if s is None:
            s = self.got[pc, bank, key] = {'at': pc, 'bank': bank, 'low': key, 'op': bytes((mem[pc], mem[(pc + 1) & 0xFFFF])).hex(),
                                           'count': 0, 'ports': [], 'values': []}
        s['count'] += 1
        for k, v in (('ports', port), ('values', value)):
            if v not in s[k] and len(s[k]) < MAX_KEPT:
                s[k].append(v)

    def rows(self):
        return [self.got[k] for k in sorted(self.got, key=lambda k: (k[2], k[0], -1 if k[1] is None else k[1]))]


def tap_run(snapshot, rzx, stop=None):
    """The OUTs of the original over one recording (stop: frames) -> (rows, frames run). The recording alone is played (its own
    start state; snapshot is not needed for it), on SkoolKit's C simulator where it has one: the port tracer is tapped itself,
    which both simulators call."""
    import skoolkit.rzxplay as rz
    from .simrun import play_rzx
    t = Tap()
    send = rz.RZXTracer.write_port

    def write_port(self, registers, port, value, *x):
        t.on_out(registers[24], port, value, self.simulator.memory)
        return send(self, registers, port, value, *x)

    class Frames:
        frame_only = True
    rz.RZXTracer.write_port = write_port
    try:
        n = play_rzx(rzx, Frames(), stop, keep_snapshots='auto')
    finally:
        rz.RZXTracer.write_port = send
    return t.rows(), n


def where(s):
    return '%s0x%04X' % ('' if s.get('bank') is None else 'bank%d:' % s['bank'], s['at'])


def site_text(s):
    return '%s OUT 0x%04X x%d (values %s%s)' % (where(s), s['ports'][0], s['count'], ' '.join('%02X' % v for v in s['values']),
                                                ' ..' if len(s['values']) >= MAX_KEPT else '')


def line(rows):
    """The survey's finding."""
    if not rows:
        return '- Next ports: no OUT of the game reaches a port the Next decodes beyond a Spectrum (nexclash/nextports.py).'
    by = collections.defaultdict(list)
    for s in rows:
        by[s['low']].append(s)
    return ('- Next ports: the game\'s own OUTs reach Next hardware: %s. A build that still runs one to %s must hook it away or say '
            'why it is harmless: a notes line `- Port 0xNN: <why>` (nexclash/nextports.py).' % (
                '; '.join('%s (%s): %s%s' % (name(k), FAULT.get(k) or WARN[k], ', '.join(site_text(s) for s in v[:3]),
                                             ' +%d more sites' % (len(v) - 3) if len(v) > 3 else '') for k, v in sorted(by.items())),
                ' / '.join(name(k) for k in sorted(FAULT))))


def unchanged(rows, banks):
    """The sites whose instruction bytes a build keeps. banks: nextboot.load_nex's {16K bank: bytes}."""
    out = []
    for s in rows:
        op = bytes.fromhex(s['op'])
        n = len(op)
        same = s['at'] >= 0x4000                     # below: the ROM's own OUT
        for k in range(n):
            a = (s['at'] + k) & 0xFFFF
            bank = 5 if a < 0x8000 else 2 if a < 0xC000 else s.get('bank') or 0
            data = banks.get(bank)
            same = same and data is not None and data[a & 0x3FFF] == op[k]
        if same:
            out.append(s)
    return out


def notes_reason(notes, key):
    """The notes' `- Port 0xNN: why` text, or ''."""
    m = re.search(r'(?mi)^[ \t]*[-*][ \t]*Port[ \t]+0x0*%X[ \t]*:[ \t]*(\S.*)$' % key, notes or '')
    return m.group(1).strip() if m else ''


def judge(rows, notes):
    """rows: the sites a build still runs. -> (fault sentence or None, warning sentence or None)."""
    said = {True: [], False: []}
    for k in sorted({s['low'] for s in rows}):
        if notes_reason(notes, k):
            continue
        v = [s for s in rows if s['low'] == k]
        said[k in FAULT].append('port %s (%s): %s%s' % (name(k), FAULT.get(k) or WARN[k], ', '.join(site_text(s) for s in v[:3]),
                                                        ' +%d more' % (len(v) - 3) if len(v) > 3 else ''))
    fault = ('the build still runs the game\'s own OUT to Next hardware: %s. Hook the instruction away, or write why it does no '
             'harm in the notes: `- Port 0xNN: <why>`' % '; '.join(said[True])) if said[True] else None
    warn = 'the game\'s own OUT reaches the Next (a warning): %s' % '; '.join(said[False]) if said[False] else None
    return fault, warn


def selfcheck():
    """A made-up snapshot that OUTs to 0xFF, 0x5F, 0xFE and 0x303B, run through simrun's tap; planted faults: an unchanged
    build, a patched one, the notes line. -> failures"""
    import os
    import tempfile
    from .simrun import run
    bad = []
    hdr = bytearray(30)
    hdr[6:8] = (0x00, 0x80)                                  # PC 0x8000
    hdr[8:10] = (0x00, 0x90)
    code = bytes.fromhex('3E02' 'D3FF' 'D35F' 'D3FE' '013B30' 'ED79' '18FE')
    ram = bytearray(49152)
    ram[0x4000:0x4000 + len(code)] = code
    with tempfile.TemporaryDirectory() as d:
        z80 = os.path.join(d, 'g.z80')
        with open(z80, 'wb') as f:
            f.write(bytes(hdr) + bytes(ram))
        t = Tap()
        run(z80, None, t, frames=1)
    rows = t.rows()
    got = [(s['low'], s['at'], s['count'], s['values']) for s in rows]
    if got != [(0x5F, 0x8004, 1, [2]), (0xFF, 0x8002, 1, [2]), (0x303B, 0x800B, 1, [2])]:
        return ['nextports: the tap saw %r' % got]
    built = bytearray(16384)
    built[:len(code)] = code
    banks = {2: built}
    fault, warn = judge(unchanged(rows, banks), '')
    if not (fault and '0xFF' in fault and '0x8002' in fault and '0x5F' not in fault and warn and '0x5F' in warn and '0x303B' in warn):
        bad.append('nextports: an unchanged build: %r / %r' % (fault, warn))
    if judge(unchanged(rows, banks), '- Port 0xFF: written with 0 only\n')[0]:
        bad.append('nextports: the notes line was not read')
    if not judge(unchanged(rows, banks), '- Port 0xFF:\n- Port 0x6B: other\n')[0]:
        bad.append('nextports: an empty or another port\'s notes line cleared 0xFF')
    built[2:4] = b'\x00\x00'                                 # the hook took the OUT (0xFF),A away
    if judge(unchanged(rows, banks), '')[0]:
        bad.append('nextports: a patched OUT still a fault')
    if 'no OUT' not in line([]) or '0xFF' not in line(rows):
        bad.append('nextports: the survey line')
    return bad


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('snapshot')
    ap.add_argument('rzx')
    ap.add_argument('--stop', type=int)
    a = ap.parse_args(argv)
    rows, n = tap_run(a.snapshot, a.rzx, a.stop)
    print('%d frames' % n)
    print(line(rows))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
