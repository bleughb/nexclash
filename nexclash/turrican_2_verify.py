"""Turrican II verification harness (stage 2 step 1). The NEX is booted through its own stub (nextboot.boot) and run in
a Next memory model (MMU slots, the alt ROM, NEXTREG); the original game runs in SkoolKit's 128K machine from the same
RAM with each ROM LD-BYTES call served by flag from the TZX under the service's documented contract. The two run
frame by frame with the same input; hook code counts no T-states and no R steps (the trampolines' displaced original
instructions count normally), so the runs stay frame-aligned and every frame's registers and RAM are compared."""

import struct

from skoolkit.simulator import Simulator

from . import nextboot, simrun, z80n
from . import turrican_2 as T

A, F, B, C, D, E, H, L, IXH, IXL, IYH, IYL, SP, I, RR = 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 14, 15
PC, TS, IFF, IM = 24, 25, 26, 27
FRAME = 70908
GAME_PAGES = list(range(16))            # banks 0-7: the 128K machine's RAM


class Ports:
    """Keyboard and Kempston input from the held keys, border, 7FFD, AY and the NextReg ports."""

    def __init__(self, held, machine=None):
        self.held, self.m = held, machine
        self.border, self.ay_reg, self.ay = 0, 0, [0] * 16
        self.p7ffd = 0x10

    def read_port(self, regs, port):
        m = self.m
        if m is not None and port == 0x243B:
            return m.sel
        if m is not None and port == 0x253B:
            if 0x50 <= m.sel <= 0x57:
                return m.mmu[m.sel - 0x50]
            return m.nr.get(m.sel, 0)
        if port & 0xFF == 0x1F:
            return sum(v for k, v in simrun.KEMPSTON.items() if k in self.held[0])
        v = 0xFF
        if port & 1 == 0:
            for row, ks in simrun.ROWS.items():
                if (port >> 8) & (row ^ 0xFF) == 0:
                    for i, k in enumerate(ks):
                        if k in self.held[0]:
                            v &= ~(1 << i)
        return v

    def write_port(self, regs, port, value, *x):
        m = self.m
        if m is not None and port == 0x243B:
            m.sel = value
            return
        if m is not None and port == 0x253B:
            m.nextreg(m.sel, value)
            return
        if port & 1 == 0:
            self.border = value & 7
        if port & 0xC002 == 0xC000:
            self.ay_reg = value & 15
        elif port & 0xC002 == 0x8000:
            self.ay[self.ay_reg] = value
        if port & 0x8002 == 0 and not self.p7ffd & 0x20:
            self.p7ffd = value
            if m is not None:                   # the Next: slots 0 and 1 back to ROM (nextboot.NextPorts)
                m.mmu[0:2] = [0xFF, 0xFF]
                m.mmu[6:8] = [2 * (value & 7), 2 * (value & 7) + 1]
                m.remap()
                m.log7ffd.append(value)
            else:
                self.mem.out7ffd(value)


class NextMachine:
    """The booted NEX: pages, MMU, alt ROM image 1 (read only), the hook page in slot 1."""

    def __init__(self, nex, nexload=False):
        st = nextboot.boot(str(nex), T.LOAD, nexload=nexload)
        banks, _, _ = nextboot.load_nex(str(nex))
        self.pages = {}
        for b, data in banks.items():
            self.pages[2 * b], self.pages[2 * b + 1] = bytearray(data[:8192]), bytearray(data[8192:])
        self.mmu = list(st['mmu'])
        if self.mmu != [0xFF, 21, 10, 11, 4, 5, 0, 1]:
            raise ValueError('boot left MMU %s' % self.mmu)
        for slot in range(1, 8):            # the boot's RAM as the game will see it (tail, register block)
            self.pages[self.mmu[slot]] = bytearray(st['mem'][slot * 8192 + k] for k in range(8192))
        self.rom = bytes(st['alt'][1])
        self.nr = dict(st['nr'])
        self.sel = 0
        self.boot_regs = list(st['R'])
        self.log7ffd = []
        self.slot = [None] * 8
        self.remap()

    def remap(self):
        for s in range(8):
            self.slot[s] = self.rom[s * 8192:(s + 1) * 8192] if self.mmu[s] == 0xFF else self.pages.setdefault(
                self.mmu[s], bytearray(8192))

    def nextreg(self, reg, val):
        self.nr[reg] = val
        if 0x50 <= reg <= 0x57:
            self.mmu[reg - 0x50] = val
            self.remap()

    def memory(self):
        m = self

        class Mem(list):
            def __getitem__(s, a):
                return m.slot[a >> 13][a & 0x1FFF]

            def __setitem__(s, a, v):
                if m.mmu[a >> 13] != 0xFF:
                    m.slot[a >> 13][a & 0x1FFF] = v
        return Mem([0] * 65536)

    def ram(self):
        """The 128K RAM banks 0-7 as one bytes object (bank order), as the comparison reads it."""
        return b''.join(bytes(self.pages[p]) for p in GAME_PAGES)


def start_regs(snap):
    """Simulator register list from a skoolkit snapshot."""
    from skoolkit.simutils import from_snapshot
    sim = from_snapshot(Simulator, snap)
    return list(sim.registers)


class Run:
    """One machine stepping frame by frame. kind 'next' (the NEX) or 'orig' (the 128K original with served loads)."""

    def __init__(self, kind, tzx_blocks, regs, ram_banks=None, machine=None, patch=None, held=None):
        self.kind, self.blocks, self.patch, self.m = kind, tzx_blocks, patch, machine
        self.held = held if held is not None else [set()]
        self.log = []
        if kind == 'next':
            from .dizzy6 import _rw_simulator
            self.sim = _rw_simulator()(machine.memory(), {}, config={'int_active': 0})
            self.ports = Ports(self.held, machine)
            z80n.install(self.sim, machine.nextreg, strict=False)
            self.sym = patch.sym
            self.cur = 1
        else:
            from skoolkit.pagingtracer import Memory
            mem = Memory(list(ram_banks), 0x10)
            self.sim = Simulator(mem, {}, config={'int_active': 0})
            self.ports = Ports(self.held)
            self.ports.mem = mem
        self.sim.registers[:] = regs
        self.sim.set_tracer(self.ports)
        self.R, self.mem, self.ops = self.sim.registers, self.sim.memory, self.sim.opcodes

    def _serve(self):
        """The original's LD-BYTES under the service's contract (asm/turrican_2_hooks.asm ld_bytes)."""
        R, mem = self.R, self.mem
        flag, ix, de = R[A], R[IXH] << 8 | R[IXL], R[D] << 8 | R[E]
        data = self.blocks.get(flag)
        self.log.append(('load', self.frame, flag, ix))
        sp = R[SP]
        R[PC] = mem[sp] | mem[(sp + 1) & 0xFFFF] << 8
        R[SP] = (sp + 2) & 0xFFFF
        R[IFF] = 1
        self.ports.border = (mem[0x5C48] & 0x38) >> 3
        if data is None:
            R[A], R[F] = flag | 1, (flag | 1) & 0xA8 | 0x00
            return
        for k, b in enumerate(data):
            mem[(ix + k) & 0xFFFF] = b
        n = len(data)
        R[IXH], R[IXL] = (ix + n) >> 8 & 255, (ix + n) & 255
        R[D], R[E] = (de - n) >> 8 & 255, (de - n) & 255
        R[H], R[L] = (ix + n) >> 8 & 255, (ix + n) & 255
        R[B], R[C] = n >> 8, n & 255
        R[A], R[F] = 0, 0x44

    def step_frame(self, frame):
        self.frame = frame
        R, mem, ops = self.R, self.mem, self.ops
        nxt = self.kind == 'next'
        if nxt:
            sym, h = self.sym, self.patch.harness
            installer, ldb = sym['installer'], sym['ld_bytes']
            code_end, tramp, tramp_end = sym['code_end'], sym['tramp'], sym['tramp_end']
        while R[TS] < FRAME:
            pc = R[PC]
            if not nxt:
                if pc == 0x0556:
                    self._serve()
                    continue
                ops[mem[pc]]()
                continue
            if pc == ldb:
                self.log.append(('load', frame, R[A], R[IXH] << 8 | R[IXL]))
            elif pc == installer:
                self.cur = self.m.pages[21][sym['cur_flag'] - 0x2000]
                self.log.append(('install', frame, self.cur))
                hz = h.get(self.cur, {})
                self.jp_sites, self.displaced = hz.get('jp_sites', set()), hz.get('displaced', set())
            t, r = R[TS], R[RR]
            ops[mem[pc]]()
            if ((0x2000 <= pc < code_end or tramp <= pc < tramp_end) and pc not in getattr(self, 'displaced', ())) \
                    or pc == 0x0556 or pc in getattr(self, 'jp_sites', ()):
                R[TS], R[RR] = t, r         # hook code: no time, no R (the ROM's own code at 0x3800+ counts)
        R[TS] -= FRAME
        if R[IFF]:
            if mem[R[PC]] == 0x76:
                R[PC] = (R[PC] + 1) & 0xFFFF
            self.sim.accept_interrupt(R, mem, 0)

    def ram(self):
        if self.kind == 'next':
            return self.m.ram()
        return b''.join(bytes(self.mem.banks[b]) for b in range(8))

    def game_pc(self):
        """PC as the original would show it: a trampoline's JP back (or a CALL trampoline's JP) is followed."""
        pc = self.R[PC]
        if self.kind == 'next' and self.sym['tramp'] <= pc < self.sym['tramp_end'] and self.mem[pc] == 0xC3 and \
                pc not in getattr(
                self, 'displaced', ()):
            return self.mem[pc + 1] | self.mem[pc + 2] << 8
        return pc


def bank_addr(a, b0=0):
    """64K address (bank 0 at C000) -> offset in the 8-bank RAM image."""
    if a < 0x8000:
        return 5 * 16384 + a - 0x4000
    if a < 0xC000:
        return 2 * 16384 + a - 0x8000
    return b0 * 16384 + a - 0xC000


def site_bytes(patch, flag):
    """RAM offsets the installed level's pokes change (the sites; not the hook page)."""
    out = set()
    for mask, addr, data in patch.lists.get(flag, []):
        if addr >= 0x4000 and not mask:
            out |= {bank_addr(addr + k) for k in range(len(data))}
    return out


def compare(nx, og, patch, redirect):
    """-> list of differences (register name or RAM offset) between the NEX run and the original run."""
    bad = []
    for name, i in (('A', A), ('F', F), ('B', B), ('C', C), ('D', D), ('E', E), ('H', H), ('L', L), ('IXH', IXH),
                    ('IXL', IXL), ('IYH', IYH), ('IYL', IYL), ('SP', SP), ('I', I), ('R', RR), ('IFF', IFF), ('IM', IM)):
        if nx.R[i] != og.R[i]:
            bad.append((name, nx.R[i], og.R[i]))
    for i in range(16, 24):             # alternate set
        if nx.R[i] != og.R[i]:
            bad.append(('alt%d' % i, nx.R[i], og.R[i]))
    if nx.game_pc() != og.R[PC]:
        bad.append(('PC', nx.R[PC], og.R[PC]))
    a, b = nx.ram(), og.ram()
    if a != b:
        skip = site_bytes(patch, nx.cur)
        inst = struct.pack('<H', patch.sym['installer'])
        red = {bank_addr(x): inst[(x - T.HANDOVER - 1) & 1] for x in redirect}
        for k in range(len(a)):
            if a[k] != b[k] and k not in skip and red.get(k) != a[k]:
                bad.append(('ram', k, a[k], b[k]))
    return bad


def screen_png(ram, path):
    """The ULA screen (bank 5) of an 8-bank RAM image as a PNG."""
    from PIL import Image
    pal = [(0, 0, 0), (0, 0, 192), (192, 0, 0), (192, 0, 192), (0, 192, 0), (0, 192, 192), (192, 192, 0),
           (192, 192, 192)]
    palb = [(0, 0, 0), (0, 0, 255), (255, 0, 0), (255, 0, 255), (0, 255, 0), (0, 255, 255), (255, 255, 0),
            (255, 255, 255)]
    scr = ram[5 * 16384:5 * 16384 + 6912]
    im = Image.new('RGB', (256, 192))
    px = im.load()
    for y in range(192):
        for cx in range(32):
            b = scr[((y & 0xC0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2) | cx]
            at = scr[6144 + (y >> 3) * 32 + cx]
            p = palb if at & 64 else pal
            ink, pap = p[at & 7], p[(at >> 3) & 7]
            for bit in range(8):
                px[cx * 8 + bit, y] = ink if b & (0x80 >> bit) else pap
    im.save(path)


def route(nex, patch, frames, keys='', pokes='', shots=(), outdir=None, orig_only=False, max_bad=20, say=print,
          init=None):
    """Boot the NEX, then run it and the original side by side for `frames` frames with the key schedule
    (simrun.parse_keys) and optional pokes 'F:addr=val,...;F:...' applied to both. init = (registers, 8-bank RAM):
    both start there instead (a recording's end at LD-BYTES; the NEX keeps its own pages for the rest).
    -> dict of counters and logs."""
    import os
    nm = NextMachine(nex)
    if init is None:
        regs = list(nm.boot_regs)
        regs[TS] = 0
        ram = bytearray(nm.ram())
        target = struct.pack('<H', patch.levels[1][1])
        ram[bank_addr(T.HANDOVER_SRC + 1):bank_addr(T.HANDOVER_SRC + 1) + 2] = target
    else:
        regs, ram = list(init[0]), bytearray(init[1])
        for b in range(8):
            nm.pages[2 * b][:] = ram[b * 16384:b * 16384 + 8192]
            nm.pages[2 * b + 1][:] = ram[b * 16384 + 8192:(b + 1) * 16384]
        nm.mmu[1] = 21
        nm.remap()
    banks = [list(ram[b * 16384:(b + 1) * 16384]) for b in range(8)]
    held = [set()]
    og = Run('orig', patch.blocks, regs, ram_banks=banks, held=held)
    nx = None if orig_only else Run('next', patch.blocks, regs, machine=nm, patch=patch, held=held)
    sched = simrun.parse_keys(keys)
    plan = {}
    for part in pokes.split(';'):
        if part.strip():
            f, kv = part.split(':', 1)
            plan[int(f)] = [(int(a, 0), int(v, 0)) for a, v in (x.split('=') for x in kv.split(','))]
    redirect = (T.HANDOVER + 1, T.HANDOVER + 2, T.HANDOVER_SRC + 1, T.HANDOVER_SRC + 2)
    res = {'frames': 0, 'equal_frames': 0, 'diff_frames': 0, 'first_diff': None, 'examples': []}
    for f in range(frames):
        held[0] = simrun.held_at(sched, f)
        for a, v in plan.get(f, []):
            og.mem[a] = v
            if nx:
                nx.mem[a] = v
        og.step_frame(f)
        if nx:
            nx.step_frame(f)
            bad = compare(nx, og, patch, redirect)
            if bad:
                res['diff_frames'] += 1
                if res['first_diff'] is None:
                    res['first_diff'] = f
                if len(res['examples']) < max_bad:
                    res['examples'].append((f, bad[:8]))
            else:
                res['equal_frames'] += 1
        res['frames'] = f + 1
        if outdir and f in shots:
            screen_png(og.ram(), os.path.join(outdir, 'orig_%06d.png' % f))
            if nx:
                screen_png(nx.ram(), os.path.join(outdir, 'next_%06d.png' % f))
    res['orig_loads'] = og.log
    if nx:
        res['next_log'] = nx.log
        res['7ffd'] = nm.log7ffd
    return res


def main(argv=None):
    import argparse
    import json
    ap = argparse.ArgumentParser(description='Turrican II step 1 harness')
    ap.add_argument('cmd', choices=['route'])
    ap.add_argument('--start', required=True)
    ap.add_argument('--tzx', required=True)
    ap.add_argument('--nex', required=True)
    ap.add_argument('--frames', type=int, default=1000)
    ap.add_argument('--keys', default='')
    ap.add_argument('--pokes', default='')
    ap.add_argument('--shots', default='')
    ap.add_argument('--out', default=None)
    ap.add_argument('--orig-only', action='store_true')
    ap.add_argument('--json', default=None)
    ap.add_argument('--from-end', default=None, help='start both at this recording end (waiting in LD-BYTES)')
    a = ap.parse_args(argv)
    patch = T.build(a.start, a.tzx, a.nex)
    shots = {int(x) for x in a.shots.split(',') if x}
    init = None
    if a.from_end:
        from skoolkit.snapshot import Snapshot
        end = Snapshot.get(a.from_end)
        ram = bytes(end.ram(-1))
        try:
            regs, _ = ldbytes_entry(start_regs(end), ram)
        except ValueError:
            regs, ram = _plain_until(end, (0x0556,))
        regs[TS] = 0
        init = (regs, ram)
    res = route(a.nex, patch, a.frames, a.keys, a.pokes, shots, a.out, a.orig_only, init=init)
    print(json.dumps({k: v for k, v in res.items() if k != 'examples'}, default=str))
    for f, bad in res['examples'][:10]:
        print('frame', f, bad)
    if a.json:
        json.dump(res, open(a.json, 'w'), default=str)


def _plain_until(snap, stop_pcs, limit=300 * FRAME):
    """Run a recording state in SkoolKit's 128K machine (no input, interrupts at frame ends) until PC is one of
    stop_pcs. -> (registers, 8-bank RAM)."""
    from skoolkit.pagingtracer import Memory
    mem = Memory([list(snap.ram(-1)[b * 16384:(b + 1) * 16384]) for b in range(8)], snap.out7ffd)
    sim = Simulator(mem, {}, config={'int_active': 0})
    sim.registers[:] = start_regs(snap)
    sim.set_tracer(Ports([set()]))
    sim.tracer.mem = mem
    R, ops, t = sim.registers, sim.opcodes, 0
    while R[PC] not in stop_pcs:
        t0 = R[TS]
        ops[mem[R[PC]]]()
        t += R[TS] - t0
        if t > limit:
            raise ValueError('did not reach %s' % stop_pcs)
        if R[TS] >= FRAME:
            R[TS] -= FRAME
            if R[IFF]:
                if mem[R[PC]] == 0x76:
                    R[PC] += 1
                sim.accept_interrupt(R, mem, 0)
    return list(R), b''.join(bytes(mem.banks[b]) for b in range(8))


def transition(nex, patch, end_z80, next_z80, frames=600, state_from_next=False):
    """From the end of one recording (waiting for the tape) through the NEX's own load, unpacker and installer, against
    the next recording's first state. A next recording that starts inside the unpacker (1.1) is compared at the
    handover (the original run there in SkoolKit; the NEX at its installer entry); the others at every frame end.
    state_from_next: the 30 game-state bytes the stub saved at 0x4800 are replaced by the next recording's (for
    recordings that do not chain: another score, lives or time).
    -> dict: flag, best (frame, differing RAM bytes, differing registers), the RAM differences of the best frame
    outside the installed sites, FRAMES and the bytes below SP; the NEX run's load log."""
    from skoolkit.snapshot import Snapshot
    end, nxt = Snapshot.get(str(end_z80)), Snapshot.get(str(next_z80))
    ram = bytes(end.ram(-1))
    try:
        regs, flag = ldbytes_entry(start_regs(end), ram)
    except ValueError:
        regs, ram = _plain_until(end, (0x0556,))
        flag = ram[bank_addr(0x4000)]
    if state_from_next:
        ram = bytearray(ram)
        k = bank_addr(T.LOAD)
        ram[bank_addr(0x4800):bank_addr(0x4800) + 30] = bytes(nxt.ram(-1))[k:k + 30]
        ram = bytes(ram)
    nm = NextMachine(nex)
    for b in range(8):
        nm.pages[2 * b][:] = ram[b * 16384:b * 16384 + 8192]
        nm.pages[2 * b + 1][:] = ram[b * 16384 + 8192:(b + 1) * 16384]
    nm.remap()
    nx = Run('next', patch.blocks, regs, machine=nm, patch=patch)
    in_unpacker = 0x4000 <= nxt.pc < 0x4081
    if in_unpacker:
        wregs, want = _plain_until(nxt, (T.HANDOVER,))
    else:
        wregs, want = start_regs(nxt), bytes(nxt.ram(-1))
    frames_var = {bank_addr(a) for a in range(0x5C78, 0x5C7B)}
    names = (('A', A), ('F', F), ('B', B), ('C', C), ('D', D), ('E', E), ('H', H), ('L', L), ('IXH', IXH),
             ('IXL', IXL), ('IYH', IYH), ('IYL', IYL), ('SP', SP), ('I', I), ('IM', IM))
    rows = []

    def score(f):
        skip = site_bytes(patch, nx.cur) | frames_var
        if not in_unpacker:
            sp = nx.R[SP]
            skip |= {bank_addr((sp - k) & 0xFFFF) for k in range(1, 9)}
        a = nx.ram()
        diff = [k for k in range(len(a)) if a[k] != want[k] and k not in skip]
        rd = [n for n, i in names if nx.R[i] != wregs[i]]
        rows.append((f, len(diff), rd, diff[:20]))
    for f in range(frames):
        if in_unpacker:
            R_, ops, mem = nx.R, nx.ops, nx.mem
            while R_[PC] != patch.sym['installer'] and R_[TS] < FRAME:
                nx.frame = f
                pc = R_[PC]
                if pc == patch.sym['ld_bytes']:
                    nx.log.append(('load', f, R_[A], 0))
                ops[mem[pc]]()
            if R_[PC] == patch.sym['installer']:
                nx.cur = flag
                score(f)
                break
            R_[TS] -= FRAME
            continue
        nx.step_frame(f)
        if nx.cur == flag and any(e[0] == 'install' for e in nx.log):
            score(f)
    best = min(rows, key=lambda r: r[1]) if rows else None
    return dict(flag=flag, best=best, frames=len(rows), log=nx.log, unpacker=in_unpacker)


def chain_main(argv=None):
    import argparse
    import json
    ap = argparse.ArgumentParser(description='Turrican II: recording end -> NEX load -> next recording start')
    ap.add_argument('--start', required=True)
    ap.add_argument('--tzx', required=True)
    ap.add_argument('--nex', required=True)
    ap.add_argument('--end', required=True)
    ap.add_argument('--next', required=True)
    ap.add_argument('--frames', type=int, default=600)
    ap.add_argument('--state-from-next', action='store_true')
    a = ap.parse_args(argv)
    patch = T.build(a.start, a.tzx, a.nex)
    res = transition(a.nex, patch, a.end, a.next, a.frames, a.state_from_next)
    print(json.dumps(res, default=str))


def ldbytes_entry(snap_regs, ram):
    """A recording that ends while ROM LD-BYTES waits for the tape -> the registers at the stub's CALL 0x0556 (the flag
    from 0x4000, IX 0x5DC0, DE 0xBFFF, carry set, SP at the stub's return address) and the flag."""
    regs = list(snap_regs)
    sp = regs[SP]
    peek = lambda a: ram[bank_addr(a)]
    for k in range(0, 16, 2):
        if peek(sp + k) | peek(sp + k + 1) << 8 == 0x053F:     # SA/LD-RET, pushed by LD-BYTES
            ret = sp + k + 2
            break
    else:
        raise ValueError('not inside ROM LD-BYTES (no SA/LD-RET on the stack, PC %04X)' % regs[PC])
    if peek(ret) | peek(ret + 1) << 8 != 0x400F:
        raise ValueError('LD-BYTES not called by the stub at 0x4001')
    flag = peek(0x4000)
    regs[PC], regs[SP] = 0x0556, ret - 2
    regs[A], regs[F] = flag, 0x01
    regs[IXH], regs[IXL] = 0x5D, 0xC0
    regs[D], regs[E] = 0xBF, 0xFF
    regs[IFF] = 0
    return regs, flag


def boot_check(nex, start_z80, patch):
    """The NEX booted through its stub (nextboot.boot, with and without NEXLOAD's printer-buffer overwrite) against
    the start snapshot: every register and all 128K RAM, the redirected handover and the start-up tail aside.
    -> list of differences (empty = pass)."""
    from skoolkit.snapshot import Snapshot
    snap = Snapshot.get(str(start_z80))
    want = bytearray(snap.ram(-1))
    k = bank_addr(T.HANDOVER_SRC + 1)
    want[k:k + 2] = struct.pack('<H', patch.sym['installer'])
    wregs = start_regs(snap)
    tail = nextboot.tail_of(str(nex))
    tail_bytes = {bank_addr(a) for a in range(tail[1], tail[1] + tail[2])}
    bad = []
    for nexload in (False, True):
        nm = NextMachine(nex, nexload=nexload)
        got = nm.ram()
        for k in range(len(got)):
            if got[k] != want[k] and k not in tail_bytes:
                bad.append(('ram', nexload, k, got[k], want[k]))
        for name, i in (('A', A), ('F', F), ('B', B), ('C', C), ('D', D), ('E', E), ('H', H), ('L', L), ('IXH', IXH),
                        ('IXL', IXL), ('IYH', IYH), ('IYL', IYL), ('SP', SP), ('I', I), ('R', RR), ('IFF', IFF),
                        ('IM', IM)) + tuple(('alt%d' % j, j) for j in range(16, 24)):
            if nm.boot_regs[i] != wregs[i]:
                bad.append((name, nexload, nm.boot_regs[i], wregs[i]))
        if nm.boot_regs[PC] != T.LOAD:
            bad.append(('PC', nexload, nm.boot_regs[PC]))
    return bad


def _call(nm, patch, regs, ram64, stop, limit=3_000_000):
    """Run the NEX model from regs over a 64K game image (bank 0 at 0xC000) until PC == stop."""
    for a in range(0x4000, 0x10000, 0x2000):
        nm.pages[nm.mmu[a >> 13]][:] = ram64[a:a + 0x2000]
    run = Run('next', patch.blocks, regs, machine=nm, patch=patch)
    R_, ops, mem = run.R, run.ops, run.mem
    n = 0
    while R_[PC] != stop:
        ops[mem[R_[PC]]]()
        n += 1
        if n > limit:
            raise RuntimeError('did not reach %04X (at %04X)' % (stop, R_[PC]))
    return run


def unit_tests(patch, nex):
    """Paths the recordings do not reach: every flag served (1-12) and refused (0, 13, 255), the service entered with
    ROM in slot 1 (after a 7FFD write), every block's installer with the trainer off and on, and a negative control
    (another block's list installed over a level must fail the site check). -> Counter; failures end in '!'."""
    from collections import Counter
    out = Counter()
    sym = patch.sym
    base = NextMachine(nex)
    game = bytearray(65536)
    for a in range(0x4000, 0x10000):
        game[a] = base.slot[a >> 13][a & 0x1FFF]
    game[0x5C48] = 0x38                     # BORDCR: border 7
    game[0x4000] = 0
    stub_ret = 0x400F
    for flag in list(range(1, 13)) + [0, 13, 255]:
        for rom_slot1 in (False, True):
            nm = NextMachine(nex)
            if rom_slot1:
                nm.mmu[1] = 0xFF
                nm.remap()
            regs = list(base.boot_regs)
            regs[PC], regs[SP] = 0x0556, 0x49F0
            regs[A], regs[F], regs[IXH], regs[IXL], regs[D], regs[E] = flag, 0x01, 0x5D, 0xC0, 0xBF, 0xFF
            regs[IFF] = 0
            ram = bytearray(game)
            ram[0x49F0:0x49F2] = struct.pack('<H', stub_ret)
            run = _call(nm, patch, regs, ram, stub_ret)
            R_, mem = run.R, run.mem
            ok = nm.mmu[0] == 0xFF and nm.mmu[1] == 21 and R_[SP] == 0x49F2 and R_[IFF] == 1 and \
                run.ports.border == 7
            data = patch.blocks.get(flag)
            if data is None:
                ok = ok and R_[F] & 0x40 == 0 and all(mem[a] == ram[a] for a in range(0x5DC0, 0x5DC0 + 64))
                out['refused flag'] += 1
            else:
                n = len(data)
                got = bytes(mem[0x5DC0 + k] for k in range(n))
                want = bytearray(data)
                want[T.HANDOVER_SRC + 1 - T.LOAD:T.HANDOVER_SRC + 3 - T.LOAD] = struct.pack('<H', sym['installer'])
                ok = ok and got == bytes(want) and R_[A] == 0 and R_[F] == 0x44 and \
                    (R_[IXH] << 8 | R_[IXL]) == 0x5DC0 + n and (R_[D] << 8 | R_[E]) == 0xBFFF - n and \
                    nm.pages[21][sym['cur_flag'] - 0x2000] == flag and \
                    struct.unpack_from('<H', nm.pages[21], sym['orig_target'] - 0x2000)[0] == patch.levels[flag][1]
                out['served flag'] += 1
            if not ok:
                out['service flag %d%s!' % (flag, ' (ROM in slot 1)' if rom_slot1 else '')] += 1

    def install(flag, list_flag, options):
        mem64, target, lay = patch.levels[flag]
        nm = NextMachine(nex)
        ram = bytearray(mem64)
        ram[T.HANDOVER + 1:T.HANDOVER + 3] = struct.pack('<H', sym['installer'])
        if flag == 1:
            ram[T.HANDOVER_SRC + 1:T.HANDOVER_SRC + 3] = struct.pack('<H', sym['installer'])
        nm.pages[21][sym['cur_flag'] - 0x2000] = list_flag
        struct.pack_into('<H', nm.pages[21], sym['orig_target'] - 0x2000, target)
        nm.pages[21][sym['options'] - 0x2000] = options
        regs = list(base.boot_regs)
        regs[PC], regs[SP] = sym['installer'], 0x4A00
        for i, v in ((A, 0x12), (F, 0x34), (B, 0x56), (C, 0x78), (D, 0x9A), (E, 0xBC), (H, 0xDE), (L, 0xF0)):
            regs[i] = v
        before = list(regs)
        run = _call(nm, patch, regs, ram, target)
        mem = run.mem
        expect = bytearray(mem64)
        hp = bytearray(nm.pages[21])
        T.apply_pokes(expect, [e for e in patch.lists[list_flag] if e[1] >= 0x4000], options)
        regs_ok = all(run.R[i] == before[i] for i in (A, F, B, C, D, E, H, L, IXH, IXL, IYH, IYL, SP, I))
        ram_ok = all(mem[a] == expect[a] for a in range(0x4000, 0x10000))
        hp_ok = all(hp[a - 0x2000] == d for m_, a0, data in patch.lists[list_flag] if a0 < 0x4000
                    for a, d in zip(range(a0, a0 + len(data)), data))
        sites_ok = True
        if flag > 1:
            for name, a, orig in T.sites(lay):
                if name == 'counter':
                    sites_ok &= mem[a] == (0x00 if options & 1 else 0x3D)
                elif name not in ('halt',):
                    sites_ok &= mem[a] in (0xC3, 0xCD) and 0x2000 <= (mem[a + 1] | mem[a + 2] << 8) < 0x3800
        return regs_ok and ram_ok and hp_ok and sites_ok and nm.mmu[0] == 0xFF
    for flag in range(1, 13):
        for options in (0, 1):
            if install(flag, flag, options):
                out['installer'] += 1
            else:
                out['installer flag %d options %d!' % (flag, options)] += 1
    # Negative control: level 1.2's list over level 1.1 must fail.
    if install(2, 3, 0):
        out['negative control passed!'] += 1
    else:
        out['negative control failed as it must'] += 1
    return out


if __name__ == '__main__':
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == 'chain':
        chain_main(sys.argv[2:])
    elif len(sys.argv) > 1 and sys.argv[1] == 'unit':
        _p = T.build(sys.argv[2], sys.argv[3], sys.argv[4])
        print('boot', boot_check(sys.argv[4], sys.argv[2], _p)[:10] or 'PASS')
        print(dict(unit_tests(_p, sys.argv[4])))
    else:
        main()
