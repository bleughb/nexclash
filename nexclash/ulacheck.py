"""Known answers for the timing model: small published programs that race the ULA, played here, against what a Spectrum shows.

The programs (stripes, floatbus, band; 48K) were written and tuned by someone else, in another emulator (THIRD-PARTY-NOTICES), so a
fault in our own idea of the ULA cannot hide in them:
- band: one character row gets a new colour on each pixel line. 16 columns come out whole, 17 break into steps. Whole only when the
  ULA's waits are counted and each cell's colour is taken at the T the ULA fetches it.
- floatbus: the border turns blue only while the ULA fetches the rows 8 to 15 (floatbus.py), so between picture lines 64 and 127.
- stripes: 28 changes of border colour at fixed times in the frame: a border timed to the beam (borders.py).
"""
import collections
import os
import tempfile

from . import borders, contended, floatbus, simrun

FIRST, LINE, FRAME = floatbus.FIRST['48K'], floatbus.LINE['48K'], 69888
STRIPES = bytes.fromhex('3100fefb763e010e1cd3feee03068710fe0d20f518ee')
FLOATBUS = bytes.fromhex('f33100fe21005811015801ff023638edb021005911015901ff003609edb03e00dbfffe093e0720023e01d3fe18f0')
ROW = 0x5900                # the attributes of character row 8


def band(cols):
    """The program for `cols` columns (its START 228, PAD 0), byte for byte: head, eight times one line's work, the end, the phase
    byte, the colours at the next page."""
    head = 'f331f07fafd3fe21004011014001ff1775edb021005811015801ff023600edb02100fe1101fe01000136fdedb03ec332fdfd21418022fefd' \
           '3efeed47ed5efb18fe3aPPPP3ce60732PPPP110082835f0140040b78b120fb00000000000000000000'
    code = bytes.fromhex(head.replace('PPPP', '0000')) + (bytes.fromhex('1a1c210059') + b'\x77\x2c' * cols) * 8 + b'\xfb\xed\x4d'
    phase = (0x8000 + len(code)).to_bytes(2, 'little').hex()
    code = bytes.fromhex(head.replace('PPPP', phase)) + code[len(head) // 2:]
    return code.ljust(0x200, b'\0') + bytes.fromhex('0810302028183810') * 2


def snapshot(code):
    """A 48K .sna (a temporary file: the caller removes it) that starts `code` at 0x8000."""
    ram = bytearray(49152)
    ram[0x4000:0x4000 + len(code)] = code
    ram[0x3FEE:0x3FF0] = bytes([0x00, 0x80])
    head = bytes([0x3F] + [0] * 14 + [0x3A, 0x5C] + [0] * 6 + [0xEE, 0x7F, 1, 7])
    fd, path = tempfile.mkstemp(suffix='.sna')
    os.write(fd, head + bytes(ram))
    os.close(fd)
    return path


class Seen:
    """Attribute writes of row 8 and changes of border colour, with the T at which their instruction ended."""

    def __init__(self):
        self.f, self.sim, self.pend, self.colour = 0, None, [], None
        self.writes, self.outs, self.border = collections.defaultdict(list), collections.defaultdict(list), borders.Tracker()

    def on_sim(self, sim):
        self.sim = sim
        self.border.on_sim(sim)

    def on_write(self, a, v, pc, mem):
        if ROW <= a < ROW + 32:
            self.pend.append((a, v))

    def on_out(self, pc, port, v, mem):
        self.border.on_out(pc, port, v, mem)
        if not port & 1 and v & 7 != self.colour:
            self.colour = v & 7
            self.pend.append((None, self.colour))

    def after(self, pc, dt):
        for a, v in self.pend:
            if a is None:
                self.outs[self.f].append((self.sim.registers[25], v))
            else:
                self.writes[a].append((self.f * FRAME + self.sim.registers[25], v))
        self.pend = []

    def on_frame(self, n):
        self.border.on_frame(n)
        self.f = n


def play(code, waits, frames):
    path, h = snapshot(code), Seen()
    try:
        (contended.contended_run if waits else simrun.free_run)(path, frames, h)
    finally:
        os.remove(path)
    return h


def whole(h, cols, frame):
    """Does each pixel line of row 8 show one colour, and another than the line above it?"""
    rows = []
    for y in range(64, 72):
        row = set()
        for x in range(cols):
            fetch = frame * FRAME + FIRST + y * LINE + (x >> 1) * 8 + (x & 1) * 2 + 1
            row.add(next((v for t, v in reversed(h.writes[ROW + x]) if t <= fetch), None))
        rows.append(row)
    return all(len(r) == 1 for r in rows) and all(a != b for a, b in zip(rows, rows[1:]))


def selfcheck():
    bad = []
    for cols, waits, want in ((16, True, True), (17, True, False), (16, False, False)):
        if whole(play(band(cols), waits, 12), cols, 10) != want:
            bad.append('band of %d columns, waits %s: not %s' % (cols, 'counted' if waits else 'left out', 'whole' if want else 'broken'))
    h = play(FLOATBUS, True, 20)
    blue = [(t - FIRST) // LINE for f in range(3, 20) for t, v in h.outs[f] if v == 1]
    if not blue or min(blue) != 64 or max(blue) != 127:
        bad.append('floating bus: blue border on lines %s, wanted 64 to 127' % ((min(blue), max(blue)) if blue else 'none'))
    if h.border.verdict() != 'timed':                       # two pictures that take turns: the loop is no divisor of the frame
        bad.append('floating bus: border finding %r' % h.border.verdict())
    h = play(STRIPES, True, 20)
    if {len(h.outs[f]) for f in range(3, 20)} != {28} or len({tuple(h.outs[f]) for f in range(3, 20)}) != 1:
        bad.append('stripes: not the same 28 changes in every frame')
    if h.border.verdict() != 'timed':
        bad.append('stripes: border finding %r' % h.border.verdict())
    return bad


if __name__ == '__main__':
    faults = selfcheck()
    print('\n'.join(faults) or 'ulacheck: OK')
    raise SystemExit(bool(faults))
