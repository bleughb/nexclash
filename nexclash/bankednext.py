"""The Next with its memory banks, for hooks that page: hooklib.NextModel's NextRegs, ports, sprites and time over 8K pages at eight slots.

hooklib.NextModel sees one fixed 64K. A hook that lives in a page at 0x0000, or that calls a game routine which pages, needs what this adds:
- MMU slots 0-7 (NextRegs 0x50-0x57, read back at 0x253B); every page writable where it stands, page 0 at address 0 too (SkoolKit drops
  writes below 0x4000). ROM (page 255) is refused as a target: 'ROM written'.
- **A write to port 0x7FFD puts the ROM back in slots 0 and 1** and the bank in slots 6 and 7, whatever the MMU registers held; 0x1FFD
  puts the ROM and the same bank there too. After a lock (bit 5) neither does anything. So a routine of the game that pages must not be
  called from a hook in slot 0 or 1: the machine goes on in the ROM. The flat model passed such a hook, the Next crashed.
- One page at two slots at once is one memory on the machine. Here each slot has a copy: written through one of them it is an error.
- Layer 2's port 0x123B (`layer2`); mapping it for writes is refused.
A run that leaves the hook's code is stopped by name: `run(stop, ok=)`.
Not modelled: what hooklib.NextModel leaves out (contention, interrupts), alt ROM switching, the +3's all-RAM modes.
`python -m nexclash.bankednext` = selfcheck(): each rule right and wrong."""
import types

from . import hooklib, sk, z80n

PAGE, SLOTS, ROM = 0x2000, 8, 255


def _writable(mod):
    """A module's copy that keeps writes below 0x4000 (nexclash/sk.py does this for the simulator)"""
    n = types.ModuleType(mod.__name__ + '_w')
    n.__dict__.update({k: v for k, v in mod.__dict__.items() if k.startswith('__')})
    with open(mod.__file__, encoding='utf-8') as f:
        exec(compile(f.read().replace('> 0x3FFF', '>= 0'), mod.__file__, 'exec'), n.__dict__)
    return n


class BankedNext(hooklib.NextModel):
    """pages: {8K page: bytes} of the build's own; roms: (ROM 0, ROM 1), 16K each, as 7FFD bit 4 picks them (the alt ROM's images where
    the build has them). load() puts the game's banks and registers in."""

    def __init__(self, pages, roms, **k):
        self.pages = {p: list(d) for p, d in pages.items()}
        self.roms = [[list(r[:PAGE]), list(r[PAGE:2 * PAGE])] for r in roms]
        if any(len(d) != PAGE for d in self.pages.values()) or any(len(h) != PAGE for r in self.roms for h in r):
            raise ValueError('a page is 8192 bytes, a ROM 16384')
        self.slot, self.port7, self.layer2, self.source = [ROM, ROM, 10, 11, 4, 5, 0, 1], 0x10, 0, None
        sim = sk.rw_simulator()([0] * 0x10000)
        hooklib.NextModel.__init__(self, sim, **k)
        _writable(z80n).install(sim, self.nextreg)
        self.mem = sim.memory

    # ---- memory
    def _held(self, slot, p):
        if p == ROM:
            if slot > 1:
                raise ValueError('page 255 at slot %d: only slots 0 and 1 have a ROM' % slot)
            return self.roms[self.port7 >> 4 & 1][slot]
        if p not in self.pages and p < 16 and self.source:          # not-address: the game's own pages
            self.pages[p] = list(self.source(p))
        if p not in self.pages:
            raise ValueError('page %d was never given' % p)
        return self.pages[p]

    def _store(self, slot):
        """The slot's 8K back to its page"""
        p, at = self.slot[slot], slot * PAGE
        now = self.mem[at:at + PAGE]
        if p == ROM:
            if now != self._held(slot, ROM):
                raise RuntimeError('ROM written at slot %d' % slot)
            return
        for k in range(SLOTS):
            if k != slot and self.slot[k] == p and self.mem[k * PAGE:(k + 1) * PAGE] != now:
                raise RuntimeError('page %d stands at slots %d and %d and was written through one of them' % (p, slot, k))
        self.pages[p] = now

    def _show(self, slot, p):
        self.mem[slot * PAGE:(slot + 1) * PAGE] = self._held(slot, p)
        self.slot[slot] = p

    def mmu(self, slot, p):
        if self.slot[slot] == p:
            return
        self._store(slot)
        for k in range(SLOTS):                              # the page may stand elsewhere: its bytes as they are now
            if k != slot and self.slot[k] == p:
                self._store(k)
        self._show(slot, p)

    def settle(self):
        """Every slot written back to its page: before looking at `pages`"""
        for k in range(SLOTS):
            self._store(k)

    def page(self, p):
        """A page's bytes now"""
        return bytes(self.mem[self.slot.index(p) * PAGE:][:PAGE] if p in self.slot else self._held(0, p))

    def load(self, source, out7ffd, registers, gap=0):
        """The game's own memory (source(8K page) -> its bytes, asked only for the pages that are used) and its first 24 registers; the slots
        as 0x7FFD leaves them; the build's pages stay. The clock goes on, `gap` T (3.5 MHz) after the last run."""
        for p in range(16):                                         # not-address: the game's pages
            self.pages.pop(p, None)
        self.source = source
        self.real, self.t_last, self.R[hooklib.T] = self.now() + gap, 0, 0
        self.port7, b = out7ffd, out7ffd & 7
        for k, p in enumerate((ROM, ROM, 10, 11, 4, 5, 2 * b, 2 * b + 1)):
            self._show(k, p)
        self.R[:24] = [int(v) for v in registers[:24]]

    # ---- ports
    def nextreg(self, reg, v):
        if 0x50 <= reg <= 0x57:
            self.mmu(reg - 0x50, v)
        hooklib.NextModel.nextreg(self, reg, v)

    def read_port(self, regs, port):
        if port == 0x253B and 0x50 <= self.sel <= 0x57:
            return self.slot[self.sel - 0x50]
        return hooklib.NextModel.read_port(self, regs, port)

    def write_port(self, regs, port, value, *x):
        if port == 0x123B:
            if value & 5:
                raise RuntimeError('Layer 2 mapped over memory (port 0x123B = 0x%02X): not modelled' % value)
            self.layer2 = value
        elif port & 3 == 1 and port >> 14 == 1:             # 0x7FFD: A15 low, A14 high, A1 low
            self.paged(value)
        elif port & 3 == 1 and port >> 12 == 1:             # 0x1FFD
            if value & 5:
                raise RuntimeError('port 0x1FFD = 0x%02X: another ROM or an all-RAM mode, not modelled' % value)
            self.paged(self.port7)
        else:
            hooklib.NextModel.write_port(self, regs, port, value, *x)

    def paged(self, value):
        """0x7FFD: the ROM at slots 0 and 1, the bank at 6 and 7; nothing after a lock"""
        if self.port7 & 0x20:
            return
        for k in (0, 1):
            self._store(k)
        self.port7 = value
        for k in (0, 1):
            self._show(k, ROM)
        for k in (0, 1):
            self.mmu(6 + k, 2 * (value & 7) + k)

    # ---- running
    def run(self, stop, ok=None, limit=6000000):
        """From the PC in the registers to `stop` -> real T (3.5 MHz) taken. ok(pc, slot 0 or 1's page or None): False = the code left its place;
        the default takes every address in RAM pages and refuses the ROM below 0x3800 (0x3800-0x3FFF: a build's entries stand in free
        bytes there)."""
        ops, mem, r, t = self.sim.opcodes, self.mem, self.R, self.now()
        pc_at = hooklib.PC
        for self.count in range(1, limit + 1):
            ops[mem[r[pc_at]]]()
            pc = r[pc_at]
            if pc == stop:
                return self.now() - t
            if pc < 0x4000:
                p = self.slot[pc >> 13]
                if not (p != ROM or pc >= 0x3800 if ok is None else ok(pc, p)):
                    raise RuntimeError('the code ran on at 0x%04X in %s' % (pc, 'the ROM' if p == ROM else 'page %d' % p))
        raise RuntimeError('0x%04X not reached after %d instructions, at 0x%04X' % (stop, limit, r[pc_at]))


def selfcheck():
    """Hook code in a page at 0: its variable is kept, a routine of the game that pages is fatal from there and right from RAM; a lock, the MMU
    read back, a page at two slots, a ROM write, Layer 2's port. -> failures"""
    bad = []

    def ck(ok, what):
        if not ok:
            bad.append(what)
    blank = bytes(2 * PAGE)
    pager = bytes.fromhex('01FD7FED79C9')                                   # LD BC,7FFD / OUT (C),A / RET: the game's own routine

    def machine(hook, stub, port=0x10):
        """stub at 0x8000 to the stop at 0x8100, the game's routine at 0x9000, hook = page 40"""
        rom = bytearray(2 * PAGE)
        m = BankedNext({40: bytes(hook).ljust(PAGE, b'\0'), 41: b'\x41' * PAGE}, (blank, bytes(rom)))
        two = bytearray(2 * PAGE)
        two[0:len(stub)], two[0x1000:0x1000 + len(pager)] = stub, pager
        banks = [bytes([b]) * (2 * PAGE) for b in range(8)]
        banks[2] = bytes(two)
        regs = [0] * 24
        regs[hooklib.SP] = 0xBF00
        m.load(lambda p: banks[p >> 1][p % 2 * PAGE:][:PAGE], port, regs)
        m.R[hooklib.PC] = 0x8000
        return m

    def go(m, stop=0x8100):
        try:
            m.run(stop)
            return ''
        except RuntimeError as e:
            return str(e)
    end = b'\xC3\x00\x81'
    into = lambda code: b'\xED\x91\x50\x28' + code + b'\xED\x91\x50\xFF' + end
    m = machine(bytes.fromhex('2100013E5A7723347EC9'), into(b'\xCD\0\0\x32\0\x90'))       # LD (0x100),A / INC HL / INC (HL)
    ck(go(m) == '' and m.page(40)[0x100:0x102] == b'\x5A\x01' and m.mem[0x9000] == 1, 'a variable in the page at slot 0')
    ck(m.slot[0] == ROM and m.nr[0x50] == ROM, 'slot 0 not back')
    m = machine(b'\x3E\x16\xCD\x00\x90\xC9', into(b'\xCD\0\0'))              # the hook page calls the game's paging routine
    ck('the ROM' in go(m), 'a paging routine called from slot 0 was let through')
    m = machine(b'', b'\x3E\x16\xCD\x00\x90' + end)                          # the same from RAM
    ck(go(m) == '' and m.slot == [ROM, ROM, 10, 11, 4, 5, 12, 13] and m.mem[0xC000] == 6 and m.port7 == 0x16, 'bank 6 from RAM')
    m = machine(b'\x11' * PAGE, b'\xED\x91\x50\x28\xED\x91\x51\x29\x3E\x13\xCD\x00\x90' + end)
    ck(go(m) == '' and m.slot[:2] == [ROM, ROM] and m.page(40)[0] == 0x11, '7FFD resets slots 0 and 1')
    m = machine(b'', b'\xED\x91\x50\x28\x3E\x16\xCD\x00\x90' + end, port=0x30)
    ck(go(m) == '' and m.slot[0] == 40 and m.slot[6] == 0, 'a locked 7FFD did something')
    m = machine(b'', b'\xED\x91\x50\x28\x01\xFD\x1F\xAF\xED\x79' + end)
    ck(go(m) == '' and m.slot[0] == ROM, '1FFD leaves slot 0')
    m = machine(b'', b'\xED\x91\x51\x29\x01\x3B\x24\x3E\x51\xED\x79\x04\xED\x78\xED\x91\x51\xFF' + end)
    ck(go(m) == '' and m.R[hooklib.A] == 41, 'NextReg 0x51 read back')
    m = machine(b'', b'\xED\x91\x50\x28\xED\x91\x51\x28\x3E\x07\x32\x00\x00\xED\x91\x50\xFF' + end)
    ck('one of them' in go(m), 'a page at two slots, written through one')
    m = machine(b'', b'\x3E\x07\x32\x00\x00\xED\x91\x50\x28' + end)
    ck('ROM written' in go(m), 'a write to the ROM')
    m = machine(b'', b'\x01\x3B\x12\x3E\x02\xED\x79' + end)
    ck(go(m) == '' and m.layer2 == 2, 'Layer 2 on')
    m = machine(b'', b'\x01\x3B\x12\x3E\x03\xED\x79' + end)
    ck('not modelled' in go(m), 'Layer 2 mapped')
    m = machine(b'', b'\xED\x91\x50\x63' + end)
    try:
        go(m)
        bad.append('a page that was never given')
    except ValueError:
        pass
    m = machine(b'\x5A' * 16, into(b'\x21\x00\x00\x11\x00\x01\x01\x10\x00\x3E\x01\xED\xB4'))     # LDIRX inside the page at 0
    ck(go(m) == '' and m.page(40)[0x100:0x110] == b'\x5A' * 16, 'a Z80N copy in the page at slot 0')
    return bad


if __name__ == '__main__':
    problems = selfcheck()
    print('\n'.join(problems) or 'bankednext selfcheck OK')
    raise SystemExit(1 if problems else 0)
