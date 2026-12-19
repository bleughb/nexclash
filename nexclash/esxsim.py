"""NextZXOS's esxDOS API (RST 8) as a picture pack's reader uses it (lib/nxb_reader.asm), for a verifier's model Next.

A verifier that runs a game's hooks on a skoolkit Simulator calls Card.rst8() when the hooks reach 0x0008 with the
DivMMC automap on: the call is served from files given as {path: bytes}, and the state the card test proved the calls
in is checked (the 48K ROM in slots 0 and 1, the alternate ROM off, interrupts off, the caller above 0x4000).
Functions: F_OPEN 0x9A (A '*', B 1, IX the path), F_CLOSE 0x9B, F_READ 0x9D (IX, BC), F_SEEK 0x9F (A the handle,
IXL 0: from the start, BCDE the place). Registers the API does not hand back are left scrambled, so a reader that
relies on them fails here as it would on the machine.
"""

A_, F_, B_, C_, D_, E_, H_, L_, IXH, IXL = range(10)
SP_, PC_, IFF_ = 12, 24, 26
F_OPEN, F_CLOSE, F_READ, F_SEEK = 0x9A, 0x9B, 0x9D, 0x9F


class Card:
    def __init__(self, files=None):
        self.files = dict(files or {})
        self.open = {}
        self.log = []           # (function, carry) a call
        self.bad = []           # calls made in a state the card test did not prove
        self.read_bytes = 0
        self.hooks = []         # the caller's notes: which of its hooks read the card

    def rst8(self, R, mem, nr):
        """Serve the RST 8 at 0x0008: R the simulator's registers, mem its memory, nr {register: value} as the hooks
        left the Next's registers. Returns to the byte after the function's."""
        sp = R[SP_]
        ret = mem[sp] | mem[(sp + 1) & 0xFFFF] << 8
        R[SP_] = (sp + 2) & 0xFFFF
        fn = mem[ret]
        R[PC_] = (ret + 1) & 0xFFFF
        if nr.get(0x50) != 0xFF or nr.get(0x51) != 0xFF or nr.get(0x8C, 0) & 0x80 or not nr.get(0x0A, 0) & 0x10 \
                or R[IFF_] or ret < 0x4000:
            self.bad.append(('a card call with the ROM, the alternate ROM, the automap, interrupts or the caller '
                             'not as the card test made it', fn, nr.get(0x50), nr.get(0x51), nr.get(0x8C),
                             nr.get(0x0A), R[IFF_], ret))
        ix = R[IXH] << 8 | R[IXL]
        a, bc = R[A_], R[B_] << 8 | R[C_]
        carry, out_a, out_bc = False, a, bc
        if fn == F_OPEN:
            name = bytearray()
            while ix + len(name) < 0x10000 and mem[ix + len(name)] and len(name) < 256:
                name.append(mem[ix + len(name)])
            if a != 0x2A or R[B_] != 1 or ix < 0x4000:
                self.bad.append(('F_OPEN not as the card test made it', a, R[B_], ix))
            data = self.files.get(name.decode('latin-1'))
            if data is None:
                carry, out_a = True, 5
            else:
                h = 1 + max(self.open, default=0)
                self.open[h] = [data, 0]
                out_a = h
        elif fn == F_SEEK:
            if a not in self.open or R[IXL] != 0:
                carry, out_a = True, 0x0B
            else:
                self.open[a][1] = R[B_] << 24 | R[C_] << 16 | R[D_] << 8 | R[E_]
        elif fn == F_READ:
            if a not in self.open or ix < 0x4000 or ix + bc > 0x10000:
                carry, out_a = True, 0x0B
                self.bad.append(('F_READ to a place a call cannot write', a, ix, bc))
            else:
                f = self.open[a]
                part = f[0][f[1]:f[1] + bc]
                for i, v in enumerate(part):
                    mem[ix + i] = v
                f[1] += len(part)
                out_bc = len(part)
                self.read_bytes += len(part)
        elif fn == F_CLOSE:
            if self.open.pop(a, None) is None:
                carry, out_a = True, 0x0B
        else:
            self.bad.append(('a card call this model does not know', fn))
            carry = True
        self.log.append((fn, carry))
        R[A_], R[B_], R[C_] = out_a & 255, out_bc >> 8, out_bc & 255
        R[F_] = (R[F_] & 0xFE) | int(carry)
        for i in (D_, E_, H_, L_, IXH, IXL, 10, 11) + tuple(range(16, 24)):
            R[i] = (R[i] * 7 + 0x5A + i) & 255            # what the API leaves there: nothing to rely on
