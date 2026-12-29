"""The floating bus: what an IN from a port nothing answers reads, the byte the ULA is fetching at that moment. Games wait for the beam
with it (Arkanoid, Cobra, Majikazo, Terra Cresta); a machine that always answers 0xFF leaves them in that wait for ever.

    value(t, screen, model)     the byte on the bus t T-states after the interrupt; screen(offset): the shown screen's byte, 0-6911
    read(regs, port, mem, t)    an original's IN: the byte, or None when the port is not the bus's (the caller's own answer stands)
    next_read(regs, port, st, t)    the same for a Next build: its own rule

In each 8 T of the picture's 128 the ULA fetches pixels, colours, pixels, colours of two neighbour cells, a byte a T, then leaves the
bus alone for 4 T (0xFF). 0xFF in the border and the retrace. The first byte is there at 14336 T on a 48K, 14360 on a 128K.
The byte is taken late in the instruction: 10 T after an IN A,(n) starts, 11 after IN r,(C), 12 after INI and the like.

Which ports: odd ones with A5 set. An odd port with A5 clear is where a Kempston interface answers, 0xFFFD is the sound chip: they stay
the caller's. The Next (guide r3, the port table) answers on 0x..FF alone, and not while NextReg 8 bit 2 gives that port to the Timex modes.
Not modelled: the +2A / +3 (another rule, and port 0xFF is not on it), Pentagon (no floating bus), what the ULA's waits add inside the IN.
A recording's replay never comes here: it holds the values its machine read. The originals' figures are a published emulator's
(CREDITS.md), which passes a published ULA timing test on both machines. The Next's are measured (tools/hwtests floatbus, 50 Hz: a KS3, core
3.03.03, and an N-Go, core 3.03.00, 2026-12-28 / 29): the same bytes in the same order, all 143,104 T of two frames, but from 14339 T in 48K timing and 14365 in
128K timing; in +3 timing port 0xFF is 0xFF. At 60 Hz (measured too, not modelled: a build sets 50 Hz)
the frame has 264 lines and all of it comes 24 lines sooner (128K timing 23). A build's model here has 48K timing, a 128K game's too.
Its ULA waits (pacerun.run) are measured too, by the same test: the 48K's pattern, but the first at 14336 T (128K timing 14362), 3 T before
the first byte. A wait loop on the bus depends on how the two lie to each other: neither is ever moved alone."""
from . import bank128

# T from the interrupt to the first fetched byte
FIRST = {'48K': 14336, '128K': 14360, 'Next': 14339}
NEXT_WAITS = 14336                                  # T from the interrupt to a build's first ULA wait
LINE = {'48K': 224, '128K': 228, 'Next': 224}
FRAME = {'48K': 69888, '128K': 70908, 'Next': 69888}
PC = 24


def value(t, screen, model='48K'):
    t -= FIRST[model]
    if t < 0:
        return 0xFF
    y, c = divmod(t, LINE[model])
    if y >= 192 or c >= 128 or c & 4:
        return 0xFF
    x = c >> 3 << 1 | c >> 1 & 1
    return screen(0x1800 + (y >> 3) * 32 + x if c & 1 else (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x)


def ours(port):
    """True for a port nothing on a plain Spectrum answers."""
    return port & 0x21 == 0x21 and port & 0xC002 != 0xC000


def _raw(mem):
    """fn(address) -> the byte the CPU sees there, past any read hook a check put on the memory's class."""
    if isinstance(mem, list):
        return lambda a: list.__getitem__(mem, a)
    if hasattr(mem, 'banks'):
        from skoolkit.pagingtracer import Memory
        if isinstance(mem, Memory):
            return lambda a: Memory.__getitem__(mem, a)
    return lambda a: mem[a]


def sample(byte, pc):
    """T from the start of the IN at pc to the moment it takes the byte."""
    if byte(pc) != 0xED:
        return 10
    return 11 if byte((pc + 1) & 0xFFFF) < 0x80 else 12


def screen_of(mem):
    """fn(offset) -> a byte of the screen an original shows: 0x4000, or the bank its 7FFD paging picks."""
    banks = getattr(mem, 'banks', None)
    if banks is not None:
        return banks[7 if mem.o7ffd & 8 else 5].__getitem__
    byte = _raw(mem)
    return lambda o: byte(0x4000 + o)


def read(regs, port, mem, t, model='48K'):
    if not ours(port):
        return None
    return value((t + sample(_raw(mem), regs[PC])) % FRAME[model], screen_of(mem), model)


def next_read(regs, port, mem, st, t):
    """st: the Next model's state. Its picture is page 10, or 14 for the shadow screen; the build runs with 48K timing."""
    if port & 0xFF != 0xFF or st['nr'].get(8, 0) & 4:
        return None
    pages = st.get('pages')
    if pages is None:
        return None
    page = pages.get(14 if bank128.next_shadow(st) else 10)
    if page is None:
        return None
    return value((t + sample(lambda a: mem[a], regs[PC])) % FRAME['Next'], page.__getitem__, 'Next')


def selfcheck():
    """The fetch order cell by cell, both machines; the ports; and a wait like the games' (IN A,(0xFF) until a colour shows) that ends at
    the right line in the C and the Python simulator, and never without the bus. -> list of faults"""
    bad, scr = [], bytes((i * 7 + (i >> 8)) % 251 for i in range(6912))
    for model in FIRST:
        for y in (0, 1, 8, 63, 64, 191):
            for x in (0, 1, 2, 31):
                t = FIRST[model] + y * LINE[model] + (x >> 1) * 8 + (x & 1) * 2
                want = scr[(y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x], scr[0x1800 + (y >> 3) * 32 + x]
                if (value(t, scr.__getitem__, model), value(t + 1, scr.__getitem__, model)) != want:
                    bad.append('floatbus: %s line %d cell %d' % (model, y, x))
        first, end = FIRST[model], FIRST[model] + 191 * LINE[model] + 124
        quiet = [first - 1, first + 4, first + 7, first + 128, end, end + 1, FRAME[model] - 1, 0]
        if any(value(t, scr.__getitem__, model) != 0xFF for t in quiet):
            bad.append('floatbus: %s border or idle T not 0xFF' % model)
    got = [p for p in (0xFFFF, 0x28FF, 0x40FF, 0x7FFE, 0x001F, 0xFFFD, 0x00DF) if ours(p)]
    if got != [0xFFFF, 0x28FF, 0x40FF]:
        bad.append('floatbus: ports %s' % ['%04X' % p for p in got])
    # the Next's rule: its first byte 14339 T on (3 later than a 48K's), none with NextReg 8 bit 2 set or on another port
    regs = [0] * 26
    regs[PC] = 0x8000
    mem, st = {0x8000: 0xDB, 0x8001: 0xFF}, {'nr': {}, 'pages': {10: scr}}
    got = [next_read(regs, p, mem, dict(st, nr={8: n}), t - 10) for p, n, t in (
        (0x28FF, 0, 14339), (0x28FF, 0, 14338), (0x28FF, 4, 14339), (0x28FD, 0, 14339))]
    if got != [scr[0], 0xFF, None, None]:
        bad.append('floatbus: the Next: %r' % got)
    from skoolkit import CSimulator
    from skoolkit.simulator import Simulator
    # LD A,FF: IN A,(FF): CP 3F: JR NC,-6: JR $. The LD's 7 T count: a pass takes 30 T, so from an even T it would only ever meet pixels
    code = {'IN A,(n)': (0x3E, 0xFF, 0xDB, 0xFF, 0xFE, 0x3F, 0x30, 0xFA, 0x18, 0xFE),
            'IN A,(C)': (0x3E, 0xFF, 0xED, 0x78, 0xFE, 0x3F, 0x30, 0xFA, 0x18, 0xFE)}
    for name, prog in code.items():
        ends = {}
        for bus in (True, False):
            for cls in {CSimulator or Simulator, Simulator}:
                mem = bytearray(65536) if cls is CSimulator else [0] * 65536
                mem[0x4000:0x5800], mem[0x5800:0x5B00] = [0xFF] * 0x1800, [0x38] * 0x300
                mem[0x8000:0x8000 + len(prog)] = list(prog)
                sim = cls(mem, {'PC': 0x8000, 'SP': 0xF000, 'BC': 0xFFFF, 'A': 0xFF})

                class Ports:
                    def read_port(self, regs, port):
                        v = read(regs, port, mem, regs[25]) if bus else None
                        return 0xFF if v is None else v
                sim.set_tracer(Ports())
                R = sim.registers
                while R[PC] < 0x8008 and R[25] < FRAME['48K']:
                    sim.run(R[PC])
                ends[bus, cls.__name__] = R[25] if R[PC] == 0x8008 else None
        seen = {v for (bus, _), v in ends.items() if bus}
        if len(seen) != 1 or not all(v and FIRST['48K'] <= v < FIRST['48K'] + 224 for v in seen):
            bad.append('floatbus: %s wait ended at %r T' % (name, ends))
        if any(v is not None for (bus, _), v in ends.items() if not bus):
            bad.append('floatbus: %s wait ends without the bus' % name)
    return bad
