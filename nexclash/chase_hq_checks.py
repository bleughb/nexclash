"""Chase H.Q. painted: checks that need no recording and no emulator.

    python -m nexclash.chase_hq_checks SNAPSHOT        the pad beside the keys, in the builds' own bytes, each with faults that have to be found
"""
import sys

from skoolkit.simulator import Simulator

from . import chase_hq as speed, chase_hq_painted as cp
from . import z80tonex as zt

READ, KEYS, KEMPSTON, CHOSEN = 0xA0D6, 0xA0D5, 0xA0CC, 0x8001       # the game's reading of its keys, its answer, which joystick, controls chosen


class Ports:
    """keys: the numbers that are held, row * 8 + bit; pad: what port 0x1F gives"""
    keys, pad = frozenset(), 0

    def read_port(self, registers, port):
        if port & 1 == 0:
            v = 0xFF
            for row in range(8):
                if not port >> 8 >> row & 1:
                    v &= ~sum(1 << b for b in range(5) if row * 8 + b in self.keys)
            return v
        return self.pad if port & 0xFF == 0x1F else 0xFF

    def write_port(self, registers, port, value):
        pass


def memory(z80, build=None):
    """the 64K as the game finds them: the snapshot's own, or a build's with its pages in place of the ROM"""
    s = zt.Z80Snapshot(str(z80))
    rom = bytes(zt.rom128_0())
    if build:
        build.apply(s)
        if isinstance(build, cp.Colours):
            rom = rom[:build.PAD_AT] + build.pad_code + rom[build.PAD_AT + len(build.pad_code):]
        else:
            rom = rom[:0x2000] + bytes(build.page)
    return bytearray(rom + bytes(s.banks[5]) + bytes(s.banks[2]) + bytes(s.banks[0]))


class Machine:
    """one memory, many calls. A call's writes are taken back afterwards"""

    def __init__(self, mem):
        self.mem = list(mem)
        self.ports = Ports()
        self.sim = Simulator(self.mem, {'SP': 0xED00}, {'iff': 0})
        self.sim.set_tracer(self.ports)
        self.base = bytes(mem)

    def call(self, at):
        """-> (the registers a CALL leaves, {address: value} of what it wrote)"""
        m, r = self.mem, self.sim.registers
        for i, v in enumerate((0x55, 0x44, 0x12, 0x34, 0x56, 0x78, 0x9A, 0xBC)):
            r[i] = v
        m[0xED00], m[0xED01], r[12], r[24] = 0xFE, 0xBF, 0xED00, at
        n = 0
        while r[24] != 0xBFFE:
            self.sim.opcodes[m[r[24]]]()
            n += 1
            if n > 4000:
                raise ValueError('no way back from %04X' % at)
        out = dict(A=r[0], B=r[2], D=r[4], HL=r[6] << 8 | r[7], SP=r[12])
        now = bytes(m)
        wrote = {} if now == self.base else {i: v for k in range(0, 65536, 256) if now[k:k + 256] != self.base[k:k + 256] for i, v in enumerate(now[k:k + 256], k)
                                             if v != self.base[i] and not 0xEC00 <= i < 0xED02}
        for i in wrote:
            m[i] = self.base[i]
        return out, wrote

    def poke(self, at, value):
        self.mem[at] = value
        self.base = bytes(self.mem)


def reading(was, now, few=0):
    """-> what differs at the game's reading of its keys. was: the game's own memory; few: enough for a fault"""
    bad = []
    a, b = Machine(was), Machine(now)
    keys = keyset(was)
    for kind in (0, 1):
        a.poke(KEMPSTON, kind)
        b.poke(KEMPSTON, kind)
        for combo in range(256):
            a.ports.keys = b.ports.keys = frozenset(k for i, k in enumerate(keys) if combo >> i & 1)
            for pad in (0x00, 0xFF):                    # nothing there: the same as the original, with its own joystick too
                a.ports.pad = b.ports.pad = pad
                x, y = a.call(READ), b.call(READ)
                if x != y:
                    bad.append(('no pad', kind, combo, pad, x, y))
            if few and len(bad) >= few:
                return bad
        b.ports.keys = frozenset()
        for pad in range(1, 255):                       # a pad alone, whatever the game has been told
            b.ports.pad = pad
            v = b.call(READ)[0]['A']
            across, along = pad & 3 == 3, pad & 12 == 12
            want = pad & 0x1F
            if not across and not along:
                want |= (0x20 if pad & 0x60 else 0) | (0x40 if pad & 0x80 else 0)
            elif kind == 0:
                want = 0
            else:                                       # as the game does with its own joystick: opposites cancel each other
                want &= ~(3 if across else 0) & ~(12 if along else 0)
            if v != want:
                bad.append(('pad', kind, pad, v, want))
    return bad


def pages(now):
    """-> what is wrong where ENTER starts, and where the controls are chosen"""
    bad = []
    sites = {to: at for bank, at, was, to in cp.PAD[1:]}
    enter, four = sites['pad_enter'], sites['pad_four']
    m = Machine(now)
    m.poke(enter + 4, 0xC9)                             # the CALL alone, and the byte behind it
    m.poke(four + 4, 0xC9)
    p = m.ports
    for chosen in (0, 1):
        m.poke(CHOSEN, chosen)
        for key in (None, 48, 49, 56):                  # nothing, ENTER, L, SPACE
            for pad in (0, 0xFF, 1, 0x10, 0x90):
                p.keys, p.pad = frozenset(() if key is None else (key,)), pad
                got = ~m.call(enter)[0]['A'] & 1
                want = key == 48 or not chosen and pad != 0xFF and pad >> 4 & 1
                if bool(got) != bool(want):
                    bad.append(('ENTER', chosen, key, pad, got))
    # the first button on that page: held since before, let go, pressed, let go -> key 4, once
    for n, (keys, pad, want) in enumerate(SCRIPT):
        p.keys, p.pad = frozenset(keys), pad
        r, wrote = m.call(four)
        if four + 3 in wrote:
            m.poke(four + 3, wrote[four + 3])
        if ~r['A'] & 0x1F != want or r['HL'] != 0x9ABC:
            bad.append(('controls', n, keys, pad, ~r['A'] & 0x1F, want))
    return bad


SCRIPT = [((), 0x10, 0), ((), 0x10, 0), ((), 0, 0), ((), 0, 0), ((), 0x10, 0), ((), 0x10, 0), ((), 0, 8), ((), 0, 0), ((24,), 0, 1), ((), 0x10, 0), ((), 0xFF, 0), ((), 0xFF, 0),
          ((28,), 0xFF, 16), ((), 0, 0), ((), 0x10, 0), ((), 0, 8)]
# places in the pad's code (from its label on) and what a fault has there: every one has to be found
FAULTS = [('no test for a port where nothing answers', 4, 0x00), ('left and right at once count', 11, 0x00), ('up and down at once count', 18, 0x00), ('the gear is left out', 22, 0x0F),
          ('one of the turbo buttons only', 27, 0x20), ('turbo and quit mixed up', 31, 0xFB), ('Start is the turbo', 37, 0xEB), ('ENTER by the pad after the controls are chosen too', 48, 0x28),
          ('ENTER from a port where nothing answers', 53, 0x20), ('ENTER by any of the pad', 57, 0x1F), ('another key than 4', 99, 0xEF), ('the button counts before it is let go', 89, 0x20),
          ('pressed once, chosen for ever', 109, 0x49)]


def check(z80, say=print):
    was = memory(z80)
    art = speed.find_inputs(z80)[0]
    builds = {'every line off': cp.Patch(), 'all five lines': cp.Patch(list(cp.LINES)), 'colours, Speed': cp.Colours('Speed', art), 'colours, Orig. pace': cp.Colours('Orig. pace', art)}
    ok = True
    for name, b in builds.items():
        now = memory(z80, b)
        bad = reading(was, now) + pages(now)
        say('%-20s %s' % (name, 'as the original without a pad, all 254 values of a pad' if not bad else 'WRONG %d %s' % (len(bad), bad[:4])))
        ok &= not bad
    now = memory(z80, cp.Patch())
    at = now.index(pad_code())
    for what, i, v in FAULTS:                           # each one has to be found
        m = bytearray(now)
        if m[at + i] == v:
            raise ValueError('no fault: ' + what)
        m[at + i] = v
        try:
            found = len(pages(m) or reading(was, m, 3))
        except ValueError:
            found = 1
        say('fault: %-44s %s' % (what, 'found (%d)' % found if found else 'NOT FOUND'))
        ok &= bool(found)
    return ok


def pad_code():
    h, y = cp.hooks()
    return bytes.fromhex(h['painted_hook'])[y['pad'] - 0x2000:y['pad_end'] - 0x2000]


def keyset(mem):
    """the 8 keys of the game's list, found by what its own reading answers to each key alone"""
    m = Machine(mem)
    m.poke(KEMPSTON, 0)
    out = {}
    for k in range(64):
        if k & 7 < 5:
            m.ports.keys = frozenset((k,))
            out[m.call(READ)[0]['A']] = k
    return tuple(out[1 << i] for i in range(8))


if __name__ == '__main__':
    raise SystemExit(0 if check(sys.argv[1]) else 1)
