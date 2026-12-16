"""The shared .nxb reader's unit tests (asm/lib/nxb_reader.asm; docs/formats/NXB.md "A game's reader").

`python -m nexclash.nxbreader` = selfcheck(): asm/lib/nxb_selftest.asm (the reader in a page at 0xE000 with a job
that runs one operation) on the simulator, against a pack on a simulated card (esxDOS's F_OPEN, F_SEEK, F_READ,
F_CLOSE as the card test proved them on a Next), through every path a game uses: no path, no file, a damaged header
or table, another game's pack, another fit or codec, a key not in the pack, a whole entry loaded, its CRC-32 checked once a session (a damaged entry passes once
it has passed, and fails in a new session), too short and too long for the buffer, an entry checked without keeping it,
pieces of an entry past 64K. Each call through nxb_run must give back every register, the interrupt state, the speed
and slots 4 to 6, and leave the DivMMC automap off; every card call must find the ROM, the alternate ROM and the
interrupts as the card test had them. Then each negative control (a reader with one fault) must be caught.
selftest.py --tools runs it.
"""
import os
import random

from nexclash import hooklib, nxb, z80n

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HARNESS = os.path.join(ROOT, 'asm', 'lib', 'nxb_selftest.asm')
SP, PC, IFF = 12, 24, 26
KEPT = list(range(0, 12)) + [14] + list(range(16, 24))     # every register nxb_run gives back but SP (checked apart)
STOP = 0xFFF0
NAME = 'c:/nxc/Game/Game.nxb'
SLOTS = {0x54: 0x8000, 0x55: 0xA000, 0x56: 0xC000}
GAME_PAGES = {0x54: 4, 0x55: 5, 0x56: 0}
BUF = 64                                    # NXB_BUF as the harness defines it
IDS = ('test-game-1985', 'test-fit.1', 'nxc.test-raw@1')       # the pack the harness reads: game_id, fits, codec

# Negative controls: (label, offset from it, the bytes there instead). Each must make a check fail.
NEGATIVES = {
    'a passed entry never read again': ('nxb_passed', 11, b'\xB6'),        # AND (HL) -> OR (HL): always "passed"
    'the CRC-32 never compared': ('nxb_crc_cmp', 0, b'\xB7\xC9'),         # OR A / RET: always equal
    'the automap left on after a card call': ('nxb_esx_post', 0, b'\xC9'),
    'slot 6 not put back by nxb_verify': ('nxb_verify', 19, b'\x00\x00\x00'),       # its NEXTREG 0x56,A
    "another game's pack accepted": ('nxb_idcmp', 0, b'\xAF\xC9'),          # XOR A / RET: every ID "the same"
}


def pack(ids=IDS):
    """The test pack: entries in one page, across two pages, past 64K, and a short one."""
    rnd = random.Random(1985)
    blob = lambda n: bytes(rnd.randrange(256) for _ in range(n))
    entries = {nxb.key(0, 1): blob(3000), nxb.key(0, 2): blob(9000), nxb.key(0, 3): blob(70000),
               nxb.key(1, 0): blob(100)}
    return nxb.write(None, 'spectrum-next', *ids, entries), entries


class Machine(object):
    """The harness on a SkoolKit Simulator: slots 4 to 6 paged (8K pages), NextReg, the esxDOS calls on a card."""

    def __init__(self, code, syms, card, path):
        from skoolkit.simulator import Simulator
        m = [0] * 65536
        page = nxb.reader_page(code, syms, 0xE000, IDS, path)
        m[0xE000:0xE000 + len(page)] = page
        self.sim = Simulator(m, {'SP': 0xBF00})
        self.m, self.R, self.syms = m, self.sim.registers, syms
        self.nr = {0x07: 1, 0x0A: 0x01, 0x8C: 0x80, 0x50: 0xFF, 0x51: 0xFF, **GAME_PAGES}
        self.pages = {}
        self.sel = 0
        self.card, self.files, self.calls, self.bad = card, {}, [], []
        z80n.install(self.sim, self.nextreg)
        self.sim.set_tracer(self)

    def nextreg(self, reg, val):
        if reg in SLOTS:
            base, old = SLOTS[reg], self.nr[reg]
            self.pages[old] = bytes(self.m[base:base + 8192])
            self.m[base:base + 8192] = self.pages.get(val, bytes(8192))
        self.nr[reg] = val

    def page(self, p):
        for reg, base in SLOTS.items():
            if self.nr[reg] == p:
                return bytes(self.m[base:base + 8192])
        return self.pages.get(p, bytes(8192))

    def read_port(self, registers, port):
        return self.nr.get(self.sel, 0) if port == 0x253B else 0xFF

    def write_port(self, registers, port, value, *x):
        if port == 0x243B:
            self.sel = value
        elif port == 0x253B:
            self.nextreg(self.sel, value)

    def esx(self):
        R, mem = self.R, self.m
        sp = R[SP]
        ret = mem[sp] | mem[(sp + 1) & 0xFFFF] << 8
        R[SP] = (sp + 2) & 0xFFFF
        fn = mem[ret]
        R[PC] = (ret + 1) & 0xFFFF
        if self.nr[0x50] != 0xFF or self.nr[0x51] != 0xFF or self.nr[0x8C] & 0x80 or R[IFF] or ret < 0x4000:
            self.bad.append('card call 0x%02X with the ROM, the alternate ROM, interrupts or the caller wrong' % fn)
        ix, a, bc = R[8] << 8 | R[9], R[0], R[2] << 8 | R[3]
        carry, out_a, out_bc = False, a, bc
        if fn == 0x9A:
            name = bytearray()
            while mem[ix + len(name)] and len(name) < 256:
                name.append(mem[ix + len(name)])
            if a != 0x2A or R[2] != 1:
                self.bad.append('F_OPEN not as the card test made it')
            data = self.card.get(name.decode('latin-1'))
            if data is None:
                carry, out_a = True, 5
            else:
                h = 1 + max(self.files, default=0)
                self.files[h] = [data, 0]
                out_a = h
        elif fn == 0x9F:
            if a not in self.files or R[9] != 0:
                carry, out_a = True, 0x0B
            else:
                self.files[a][1] = R[2] << 24 | R[3] << 16 | R[4] << 8 | R[5]
        elif fn == 0x9D:
            if a not in self.files or ix < 0x4000 or ix + bc > 0x10000:
                carry, out_a = True, 0x0B
                self.bad.append('F_READ to a place a call cannot write')
            else:
                f = self.files[a]
                part = f[0][f[1]:f[1] + bc]
                mem[ix:ix + len(part)] = part
                f[1] += len(part)
                out_bc = len(part)
        elif fn == 0x9B:
            if self.files.pop(a, None) is None:
                carry, out_a = True, 0x0B
        else:
            self.bad.append('card call 0x%02X unknown' % fn)
            carry = True
        self.calls.append(fn)
        R[0], R[2], R[3] = out_a & 255, out_bc >> 8, out_bc & 255
        R[1] = (R[1] & 0xFE) | int(carry)
        for i in (4, 5, 6, 7, 10, 11) + tuple(range(16, 24)):
            R[i] = (R[i] * 7 + 0x5A + i) & 255

    def run(self, op, kind=0, num=0, least=1, dest=0, length=0, roff=0, slot6=None, limit=40000000):
        """One call of nxb_run from a caller with known registers. -> the job's result (0 NC, 1 carry); problems with
        what the call gave back go into self.bad."""
        s, m, R = self.syms, self.m, self.R
        put = lambda label, v, n=2: m.__setitem__(slice(s[label], s[label] + n), list(v.to_bytes(n, 'little')))
        put('t_op', op, 1)
        put('t_kind', kind)
        put('t_num', num)
        put('t_least', least)
        put('t_dest', dest)
        put('t_len', length)
        put('nxb_roff', roff, 4)
        if slot6 is not None:
            self.nextreg(0x56, slot6)
        before = dict(regs=list(R[:24]), nr={k: self.nr[k] for k in (0x07, 0x0A, 0x54, 0x55, 0x56, 0x8C, 0x50, 0x51)})
        R[4], R[5] = 0x5A, 0xA5
        R[IFF] = 1
        before['regs'][4], before['regs'][5] = 0x5A, 0xA5
        sp = (R[SP] - 2) & 0xFFFF
        m[sp], m[sp + 1] = STOP & 255, STOP >> 8
        R[SP], R[PC] = sp, s['nxb_run']
        ops, n = self.sim.opcodes, 0
        while R[PC] != STOP:
            if R[PC] == 0x0008 and self.nr[0x0A] & 0x10:
                self.esx()
                continue
            ops[m[R[PC]]]()
            n += 1
            if n > limit:
                raise RuntimeError('nxb_run: no return (PC %04X)' % R[PC])
        after = {k: self.nr[k] for k in before['nr']}
        if [i for i in KEPT if R[i] != before['regs'][i]]:
            self.bad.append('registers not given back: %s' % [i for i in KEPT if R[i] != before['regs'][i]])
        if R[SP] != (sp + 2) & 0xFFFF or R[IFF] != 1:
            self.bad.append('SP or the interrupt state not given back')
        if after != before['nr']:
            self.bad.append('Next registers not given back: %s' % {k: (before['nr'][k], v) for k, v in after.items()
                                                                       if v != before['nr'][k]})
        if m[s['t_bad']]:
            self.bad.append('the job did not get DE as nxb_run was called with it')
        return m[s['t_res']]

    def bit(self, label, place):
        return self.m[self.syms[label] + place // 8] >> (place % 8) & 1


def _cases(code, syms):
    """-> {name: count} and {failure: count} (names ending in '!')."""
    import collections
    c = collections.Counter()
    data, entries = pack()
    places = {k: i for i, k in enumerate(sorted(entries))}

    def check(ok, name):
        c[name + (' ok' if ok else '!')] += 1

    made = []

    def fresh(card=None, path=NAME):
        made.append(Machine(code, syms, {NAME: data} if card is None else card, path))
        return made[-1]

    def buffered(mc, n):
        return b''.join(mc.page(BUF + i) for i in range(8))[:n]

    # no path: no card call at all
    mc = fresh(path=None)
    check(mc.run(0, 0, 1) == 1 and mc.calls == [], 'no path: no picture, no card call')
    # no file: refused once, never asked again this session
    mc = fresh(card={})
    r1, r2 = mc.run(0, 0, 1), mc.run(0, 0, 2)
    check(r1 == r2 == 1 and mc.calls == [0x9A], 'no file: F_OPEN once, then nothing this session')
    # a damaged header, a damaged table, a key out of order: no pictures this session, the pack closed
    for label, at in (('header', 100), ('table', 520)):
        bad = bytearray(data)
        bad[at] ^= 1
        mc = fresh(card={NAME: bytes(bad)})
        check(mc.run(0, 0, 1) == 1 and mc.run(0, 0, 2) == 1 and mc.calls.count(0x9A) == 1 and 0x9B in mc.calls,
              'damaged %s: no pictures this session, the pack closed' % label)
    # another game's pack, pictures made for another fit, another codec: refused at the header, as a damaged one
    for what, ids in (("another game's pack", ('other-game-1986',) + IDS[1:]), ('another fit', IDS[:1] + ('test-fit.2',)
                      + IDS[2:]), ('another codec', IDS[:2] + ('nxc.test-other@1',)), ('a fits ID that only starts the same',
                      IDS[:1] + (IDS[1] + '0',) + IDS[2:])):
        mc = fresh(card={NAME: pack(ids)[0]})
        check(mc.run(0, 0, 1) == 1 and mc.run(0, 0, 2) == 1 and mc.calls.count(0x9A) == 1 and 0x9B in mc.calls
              and 0x9D in mc.calls and mc.calls.count(0x9D) == 1, '%s: refused, no pictures this session' % what)
    # a whole entry, once a session
    mc = fresh()
    ok = mc.run(0, 0, 2) == 0 and buffered(mc, 9000) == entries[nxb.key(0, 2)] and mc.bit('nxb_pass', places[nxb.key(0, 2)])
    check(ok and mc.calls[:3] == [0x9A, 0x9D, 0x9D], 'entry across two pages loaded and checked')
    check(mc.run(0, 0, 1) == 0 and buffered(mc, 3000) == entries[nxb.key(0, 1)] and mc.calls.count(0x9A) == 1,
          'a second entry: no second F_OPEN')
    hurt = bytearray(data)
    off, length, _ = nxb.find(data, nxb.key(0, 2))
    hurt[off + 4000] ^= 0x80
    mc.card[NAME] = bytes(hurt)
    mc.files = {h: [bytes(hurt), p] for h, (d, p) in mc.files.items()}
    check(mc.run(0, 0, 2) == 0 and buffered(mc, 9000)[4000] == hurt[off + 4000],
          'passed once: read again without its CRC this session')
    mc2 = fresh(card={NAME: bytes(hurt)})
    check(mc2.run(0, 0, 2) == 1 and mc2.bit('nxb_bad', places[nxb.key(0, 2)]), 'damaged entry: refused, marked')
    reads = mc2.calls.count(0x9D)
    check(mc2.run(0, 0, 2) == 1 and mc2.calls.count(0x9D) == reads, 'a failed entry is not read again')
    check(mc2.run(0, 0, 1) == 0, 'the others still read')
    # too short for the codec, too long for the buffer, not in the pack
    mc = fresh()
    check(mc.run(0, 1, 0, least=200) == 1 and mc.bit('nxb_bad', places[nxb.key(1, 0)]), 'shorter than the least: refused')
    check(mc.run(0, 0, 3) == 1 and mc.bit('nxb_bad', places[nxb.key(0, 3)]), '64K or more: refused by nxb_load')
    check(mc.run(0, 0, 9) == 1, 'a key not in the pack: refused')
    # an entry checked without keeping it, then read in pieces (past 64K); the caller's slot 6 kept
    mc = fresh()
    e3 = entries[nxb.key(0, 3)]
    check(mc.run(1, 0, 3) == 0 and mc.bit('nxb_pass', places[nxb.key(0, 3)]), 'nxb_verify on a 70,000-byte entry')
    for roff, n in ((0, 100), (65000, 3000), (69900, 100), (12345, 7000)):
        r = mc.run(2, 0, 3, dest=0xC100, length=n, roff=roff, slot6=0x30)
        check(r == 0 and mc.page(0x30)[0x100:0x100 + n] == e3[roff:roff + n], 'nxb_range %d bytes at %d' % (n, roff))
    check(mc.run(2, 0, 3, dest=0xC100, length=101, roff=69900, slot6=0x30) == 1, 'nxb_range past the end: refused')
    mc = fresh()
    check(mc.run(2, 0, 3, dest=0xC100, length=100, roff=5, slot6=0x30) == 0
          and mc.page(0x30)[0x100:0x164] == e3[5:105], 'nxb_range first: it checks the entry itself')
    hurt = bytearray(data)
    off, length, _ = nxb.find(data, nxb.key(0, 3))
    hurt[off + 66000] ^= 1
    mc = fresh(card={NAME: bytes(hurt)})
    check(mc.run(2, 0, 3, dest=0xC100, length=100, roff=5, slot6=0x30) == 1 and mc.bit('nxb_bad', places[nxb.key(0, 3)]),
          'nxb_range on a damaged entry: refused, marked')
    # the wrapper alone
    mc = fresh()
    check(mc.run(3) == 0 and mc.calls == [], 'nxb_run alone: everything given back')
    for mc in made:
        for b in mc.bad:
            c[b + '!'] += 1
        check(not mc.bad, 'a session: every call gave back the registers, slots, speed and automap; every card call '
                          'found the machine as the card test had it')
    return c


def selfcheck():
    """-> [(name, failures)]: the cases on the reader, then each negative control must be caught."""
    out = []
    code, syms = hooklib.assemble(HARNESS)
    c = _cases(code, syms)
    fails = sorted(k for k in c if k.endswith('!'))
    out.append(('nxb reader: %d cases (no path, no file, damaged header and table, another game, fit or codec, entries '
                'loaded once a session, '
                'refused, checked and read in pieces past 64K), every register, slot, speed and the automap given back'
                % sum(v for k, v in c.items() if k.endswith(' ok')), fails))
    for label, (sym, off, new) in NEGATIVES.items():
        bad = bytearray(code)
        at = syms[sym] + off - 0xE000
        bad[at:at + len(new)] = new
        try:
            nc = _cases(bytes(bad), syms)
            caught = any(k.endswith('!') for k in nc)
        except RuntimeError:
            caught = True
        out.append(('nxb reader negative control: %s' % label, [] if caught else ['not caught']))
    return out


if __name__ == '__main__':
    for name, bad in selfcheck():
        print('%-4s %s%s' % ('OK' if not bad else 'FAIL', name, '' if not bad else ' (%s)' % bad))
