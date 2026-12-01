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
MUSIC_BANKS = (1, 3, 4, 6)              # ST music's player, rings and data (turrican_2_music; the game never pages them)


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
        if m is not None and port & 0xF8FF == 0x183B:
            if hasattr(self, 'ctc_tc'):
                _ctc_write(self, port, value)
            return
        if m is not None and (port == 0x303B or port & 0xFF in (0x57, 0x5B)):
            m.spr.port(port, value)
            return
        if m is not None and port & 0xFF == 0x6B:
            m.dma(value)
            return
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
        self.spr = Sprites()
        self.nr.setdefault(0x01, 0x32)      # core 3.02: ordinary zxnDMA (hlib_dma_init)
        self.dma_prog, self.dma_runs = [], 0
        self.remap()

    def dma(self, v):
        """zxnDMA as the hooks program it: hlib_dma_row's block copy (memory to memory, both incrementing,
        continuous), run on its ENABLE through the CPU's mapping. Any other program is refused."""
        p = self.dma_prog
        if v == 0x83 and not p:
            p.append(v)
            return
        p.append(v)
        if v == 0x87 and len(p) == 15:
            if p[:3] != [0x83, 0xC3, 0x7D] or p[7:10] != [0x14, 0x10, 0xAD] or p[12:15] != [0x82, 0xCF, 0x87]:
                raise ValueError('Turrican II: unexpected DMA program %s' % p)
            src, n, dst = p[3] | p[4] << 8, p[5] | p[6] << 8, p[10] | p[11] << 8
            mem = self.memory()
            for k in range(n):
                mem[(dst + k) & 0xFFFF] = mem[(src + k) & 0xFFFF]
            self.dma_runs += 1
            self.dma_prog = []
        elif len(p) > 15:
            raise ValueError('Turrican II: unexpected DMA program %s' % p)

    def remap(self):
        for s in range(8):
            self.slot[s] = self.rom[s * 8192:(s + 1) * 8192] if self.mmu[s] == 0xFF else self.pages.setdefault(
                self.mmu[s], bytearray(8192))

    def nextreg(self, reg, val):
        self.nr[reg] = val
        if reg == 0x15:
            self.spr.on = bool(val & 1)
        if reg == 0x40:                     # the palette as the hooks write it (NR 0x43 selects; 0x44 twice an entry)
            self.pal_at, self.pal_first = val, None
        elif reg == 0x44 and (self.nr.get(0x43, 0) >> 4 & 7) == 2:
            if getattr(self, 'pal_first', None) is None:
                self.pal_first = val
            else:
                self.spr_pal = getattr(self, 'spr_pal', {})
                self.spr_pal[self.pal_at] = (self.pal_first, val)
                self.pal_at, self.pal_first = (self.pal_at + 1) & 255, None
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


def bank_addr(a, b0=0):
    """64K address (bank 0 at C000) -> offset in the 8-bank RAM image."""
    if a < 0x8000:
        return 5 * 16384 + a - 0x4000
    if a < 0xC000:
        return 2 * 16384 + a - 0x8000
    return b0 * 16384 + a - 0xC000


def load_ram(nm, ram, patch):
    """The 8 RAM banks into the NEX model's pages, but the ST music's own (they hold its player and data)."""
    for b in range(8):
        if b in MUSIC_BANKS and getattr(patch, 'music', None):
            continue
        nm.pages[2 * b][:] = ram[b * 16384:b * 16384 + 8192]
        nm.pages[2 * b + 1][:] = ram[b * 16384 + 8192:(b + 1) * 16384]


def site_bytes(patch, flag):
    """RAM offsets the installed level's pokes change (the sites; not the hook page)."""
    out = set()
    for mask, addr, data in patch.lists.get(flag, []):
        if addr >= 0x4000 and not mask:
            out |= {bank_addr(addr + k) for k in range(len(data))}
    return out


def site_pairs(patch, flag):
    """{(installed byte, original byte)} of the level's site bytes: a copy of a site byte the game makes as data
    (3.3's map copier runs past its map into the code, the snapshot site's CALL operand among it) shows as such a
    pair."""
    mem = patch.levels[flag][0] if flag in patch.levels else None
    out = set()
    for mask, addr, data in patch.lists.get(flag, []):
        if addr >= 0x4000 and not mask and mem is not None:
            out |= {(v, mem[addr + k]) for k, v in enumerate(data) if v != mem[addr + k]}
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
          init=None, mutate=None):
    """Boot the NEX, then run it and the original side by side for `frames` frames with the key schedule
    (simrun.parse_keys) and optional pokes 'F:addr=val,...;F:...' applied to both. init = (registers, 8-bank RAM):
    both start there instead (a recording's end at LD-BYTES; the NEX keeps its own pages for the rest).
    Every frame compared (compare2) and, in the clash fix's levels, every present against the reference (RefModel).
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
        load_ram(nm, ram, patch)
        nm.mmu[1] = 21
        nm.remap()
    banks = [list(ram[b * 16384:(b + 1) * 16384]) for b in range(8)]
    if mutate is not None:
        mutate(nm)
    held = [set()]
    og = Run('orig', patch.blocks, regs, ram_banks=banks, patch=patch, held=held)
    nx = None if orig_only else Run('next', patch.blocks, regs, machine=nm, patch=patch, held=held)
    sched = simrun.parse_keys(keys)
    plan = {}
    for part in pokes.split(';'):
        if part.strip():
            f, kv = part.split(':', 1)
            plan[int(f)] = [(int(a, 0), int(v, 0)) for a, v in (x.split('=') for x in kv.split(','))]
    redirect = {bank_addr(a) for a in (T.HANDOVER + 1, T.HANDOVER + 2, T.HANDOVER_SRC + 1, T.HANDOVER_SRC + 2)}
    attr_skip = scr_attr_offsets()
    res = {'frames': 0, 'equal_frames': 0, 'diff_frames': 0, 'first_diff': None, 'examples': [], 'presents': 0,
           'shown': 0, 'off': 0, 'attr_bad': 0, 'px_bad': 0, 'px_checked': 0, 'first_px_bad': None}
    for f in range(frames):
        held[0] = simrun.held_at(sched, f)
        for a, v in plan.get(f, []):
            og.mem[a] = v
            if nx:
                nx.mem[a] = v
        np0, op0 = (len(nx.presents) if nx else 0), len(og.presents)
        og.step_frame(f)
        if nx:
            nx.step_frame(f)
            bad = [b for b in compare2(nx, og, patch, attr_skip) if not (b[0] == 'ram' and b[1] in redirect)]
            if bad:
                res['diff_frames'] += 1
                if res['first_diff'] is None:
                    res['first_diff'] = f
                if len(res['examples']) < max_bad:
                    res['examples'].append((f, '%04X' % og.R[PC], bad[:8]))
            else:
                res['equal_frames'] += 1
            check_presents(res, nx.presents[np0:], og.presents[op0:], f)
            check_off(res, nm, og.ref, f)
        res['frames'] = f + 1
        tpx = og.text_stats()[1]
        if tpx > res.setdefault('_tpx', 0):
            res['_tpx'] = tpx
            if len(res.setdefault('text_px_frames', [])) < 20:
                res['text_px_frames'].append(f)
        if outdir and f in shots:
            screen_png(og.ram(), os.path.join(outdir, 'orig_%06d.png' % f))
            if nx:
                next_png(nm, os.path.join(outdir, 'next_%06d.png' % f))
    res['orig_loads'] = og.log
    res['text_presents'], res['text_px'] = og.text_stats()
    if nx:
        res['next_log'] = nx.log
        res['7ffd'] = nm.log7ffd
    return res


def check_off(res, nm, ref, f):
    """At a frame end where the reference shows no sprites (not a clash fix level, or a wipe or message since the
    last snapshot), the NEX must show none."""
    if ref is None or ref.off:
        res['off_frames'] = res.get('off_frames', 0) + 1
        if nm.spr.layer():
            res['off_bad'] = res.get('off_bad', 0) + 1
            res.setdefault('first_off_bad', f)


def check_presents(res, mine_list, want_list, f):
    """Count the presents of one frame against the reference: sprites off where the reference has them off; else the
    screen attributes equal to the scenery's and the sprite layer equal to the reference figures."""
    if len(mine_list) != len(want_list):
        res['present_count_bad'] = res.get('present_count_bad', 0) + 1
    for mine, want in zip(mine_list, want_list):
        res['presents'] += 1
        attrs, layer, shown = mine
        if want is None:
            res['off'] += 1
            if layer:
                res['px_bad'] += len(layer)
                if res['first_px_bad'] is None:
                    res['first_px_bad'] = (f, 'sprites on')
            continue
        res['shown'] += 1
        wlayer, wattrs = want
        if attrs != wattrs or not shown:
            res['attr_bad'] += 1
        keys = set(layer) | set(wlayer)
        nb = sum(1 for p in keys if layer.get(p) != wlayer.get(p))
        res['px_checked'] += len(keys)
        if nb:
            res['px_bad'] += nb
            if res['first_px_bad'] is None:
                res['first_px_bad'] = (f, nb)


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
        print('frame', f, bad, 'pc', res.get('pcs', {}).get(f))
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
    load_ram(nm, ram, patch)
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
    skip = MUSIC_BANKS if getattr(patch, 'music', None) else ()     # the ST music's data: the game never pages them
    bad = []
    for nexload in (False, True):
        nm = NextMachine(nex, nexload=nexload)
        got = nm.ram()
        for k in range(len(got)):
            if got[k] != want[k] and k not in tail_bytes and k >> 14 not in skip:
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
            sites_ok &= mem[lay['counter']] == (0x00 if options & 1 else 0x3D)
            installed = patch.harness[flag]['sites'] if flag in patch.fix_on else {}
            for a in installed:                     # the level's own sites (its list was made for this block)
                sites_ok &= mem[a] in (0xC3, 0xCD) and 0x2000 <= (mem[a + 1] | mem[a + 2] << 8) < 0x3800
            if flag not in patch.fix_on:           # the original's code everywhere but the trainer byte
                sites_ok &= all(mem[a] == mem64[a] for a in range(0x4000, 0x10000) if a != lay['counter'] and
                                a not in (T.HANDOVER + 1, T.HANDOVER + 2))
        state = [hp[sym[k] - 0x2000] for k in ('v_dcnt', 'v_valid', 'v_off', 'v_shown')]
        state_ok = state == [0, 0, 0, 0] and hp[sym['lv_on'] - 0x2000] == (1 if list_flag in patch.fix_on and
                                                                          list_flag > 1 else 0)
        return regs_ok and ram_ok and hp_ok and sites_ok and state_ok and nm.mmu[0] == 0xFF and \
            not nm.nr.get(0x15, 0) & 1
    for flag in range(1, 13):
        for options in (0, 1):
            if install(flag, flag, options):
                out['installer'] += 1
            else:
                out['installer flag %d options %d!' % (flag, options)] += 1
    # The trainer choice: the NXC's TRN1 POKEs over the clash fix build (bank 5: TRAINER_BYTE, and the clash fix
    # off's routine, tables and handover) leave after the boot only TRAINER_BYTE and the hooks' options changed: the
    # stub puts the printer buffer back, the set-up points the main block's handover at the installer.
    import os
    import tempfile
    from pathlib import Path
    data = Path(nex).read_bytes()
    pokes = patch.trainer_pokes()
    if any(T.nex_poke(data, [p]) == data for p in pokes if p[1] == T.TRAINER_BYTE - 0x4000):
        out['trainer byte not zero in the base!'] += 1
    fd, tmp = tempfile.mkstemp(suffix='.nex')
    os.write(fd, T.nex_poke(data, pokes))
    os.close(fd)
    try:
        on = NextMachine(tmp)
    finally:
        os.unlink(tmp)
    hp_on, hp_off = on.pages[21], base.pages[21]
    same = all(on.pages[p] == base.pages[p] for p in GAME_PAGES if p != 10) and \
        all(a == b for k, (a, b) in enumerate(zip(on.pages[10], base.pages[10])) if k != T.TRAINER_BYTE - 0x4000)
    ok = hp_on[sym['options'] - 0x2000] == T.TRAINERS[0][1] and hp_off[sym['options'] - 0x2000] == 0 and same and \
        all(a == b for k, (a, b) in enumerate(zip(hp_on, hp_off)) if k != sym['options'] - 0x2000)
    out['trainer byte to options at boot' + ('' if ok else '!')] += 1
    # Negative control: level 1.2's list over level 1.1 must fail.
    if install(2, 3, 0):
        out['negative control passed!'] += 1
    else:
        out['negative control failed as it must'] += 1
    return out



# ---------------------------------------------------------------------------------------------------------------
# Step 2: the clash fix. Sprite hardware model, the reference figures (an independent reading of the design from the
# original's own plot calls), and the lockstep run with a recording's input (frames by the RZX fetch counts, so both
# machines follow the recording's timing; hook code takes no time and no fetches, but counts R as on the hardware).
# ---------------------------------------------------------------------------------------------------------------
INK = {1: (0, 0)}
INK.update({1 + k: (k, 0) for k in range(1, 8)})
INK.update({8 + k: (k, 1) for k in range(1, 8)})        # sprite palette index -> (ink, bright); 1 = black (0, 0)
CLIP = (16, 239, 0, 127)                                  # the play area in ULA pixels (the hooks' NR 0x19)


class Sprites:
    """Next sprites as the hooks drive them: 0x303B (attribute slot and pattern index), 0x57 (4 or 5 attribute
    bytes), 0x5B (pattern bytes), NR 0x15 bit 0 (on). Palette 0 as the set-up writes it (INK); index 0 transparent."""

    def __init__(self):
        self.pat = bytearray(16384)
        self.attr = [[0] * 5 for _ in range(128)]
        self.aslot = self.abyte = self.pidx = 0
        self.on = False

    def port(self, port, v):
        if port == 0x303B:
            self.aslot, self.abyte = v & 0x7F, 0
            self.pidx = (v & 0x3F) * 256 + (128 if v & 0x80 else 0)
        elif port & 0xFF == 0x57:
            a = self.attr[self.aslot]
            a[self.abyte] = v
            self.abyte += 1
            if self.abyte == 4 and not v & 0x40:
                a[4] = 0
                self.abyte = 5
            if self.abyte == 5:
                self.abyte, self.aslot = 0, (self.aslot + 1) & 127
        elif port & 0xFF == 0x5B:
            self.pat[self.pidx & 0x3FFF] = v
            self.pidx += 1

    def layer(self):
        """{(x, y): (ink, bright)} of the opaque sprite pixels inside the clip window (later sprites on top)."""
        out = {}
        if not self.on:
            return out
        for a in self.attr:
            if not a[3] & 0x80:
                continue
            x, y = a[0] | (a[2] & 1) << 8, a[1] | (a[4] & 1 if a[3] & 0x40 else 0) << 8
            if not (a[3] & 0x40 and a[4] & 0x80):
                raise ValueError('Turrican II: an 8-bit sprite pattern %s' % a)
            base = (a[3] & 0x3F) * 256 + (128 if a[4] & 0x40 else 0)
            off = a[2] & 0xF0
            for py in range(16):
                for px in range(16):
                    b = self.pat[(base + py * 8 + px // 2) & 0x3FFF]
                    v = b >> 4 if px % 2 == 0 else b & 15
                    if v == 0:
                        continue
                    sx, sy = x - 32 + px, y - 32 + py
                    if CLIP[0] <= sx <= CLIP[1] and CLIP[2] <= sy <= CLIP[3]:
                        out[(sx, sy)] = INK.get(off | v, ('index', off | v))
        return out


# The design per figure kind, read independently of the hooks' table: graphic bytes per row (W), rows, how its
# colour is found, and whether it is mirrored or opaque. Colours: 'own2' = W x 2 bytes after the 64-byte graphic
# (0 = none written: the figure's own colour from its other cells), 'own3' = 3 x 3 after 144 bytes (0 = black ink),
# 'entry' = the colour byte the o16 plotter reads at DE, or a fixed (ink, bright).
REF = {'m16': (2, 16, 'own2'), 'm16_left': (2, 16, 'own2'), 'm16_right': (2, 16, 'own2'), 'n24': (3, 24, 'own3'),
       'n24_wide': (3, 24, 'own3'), 'm24': (3, 24, 'own3'), 'm24_wide': (3, 24, 'own3'), 'o16': (2, 16, 'entry'),
       'o16_n': (2, 16, 'entry'), 'small': (1, 8, (6, 1)),
       'small_n': (1, 8, (6, 1)), 'shot': (1, 8, (6, 1)), 'player': (3, 32, (7, 1)), 'ship': (4, 16, (7, 1)),
       'ship_t': (4, 16, (7, 1))}
MIRRORED = ('n24_wide', 'm24_wide')
OPAQUE = ('o16', 'o16_n')


def ref_entry(kind, regs, peek, site, rowtab):
    """The figure a plot call draws, from the original's registers and memory at its first instruction (the player:
    at its mirror test): (kind, row, column, graphic, mirrored, colour byte)."""
    h, l, de = regs[H], regs[L], regs[D] << 8 | regs[E]
    word = lambda a: peek(a) | peek(a + 1) << 8
    if kind in ('o16', 'o16_n'):
        return (kind, h & 0xF8, l >> 3, word(site + 0x26), False, peek(de))
    if kind in ('small', 'small_n'):
        ix = regs[IXH] << 8 | regs[IXL]
        return (kind, peek(ix), (peek(ix + 1) >> 3) + 1, word(site + 29), False, 0)
    if kind == 'shot':
        return (kind, ((regs[SP] - rowtab) & 0xFFFF) >> 1 & 0xFF, peek(site + 15), word(site + 5), False, 0)
    if kind == 'player':
        return (kind, ((regs[SP] - rowtab) & 0xFFFF) >> 1 & 0xFF, peek(site + 13), de, peek(word(site + 1)) == 0xFF, 0)
    if kind in ('ship', 'ship_t'):
        return (kind, l, (h >> 3) + 1, word(site + (0x1D if kind == 'ship_t' else 0x17)), False, 0)
    return (kind, h, l >> 3, de, kind in MIRRORED, 0)


def _col(v):
    return (0, 0) if not v & 7 else (v & 7, v >> 6 & 1)


def ref_pixels(entry, peek):
    """{(x, y): (ink, bright)} of the figure's opaque pixels (screen coordinates, unclipped)."""
    kind, row, col, g, mirrored, cbyte = entry
    w, rows, how = REF[kind]
    opaque = kind in OPAQUE
    if how == 'own2':
        raw = [[peek(g + 64 + 2 * r + c) for c in range(2)] for r in range(2)]
    elif how == 'own3':
        raw = [[peek(g + 144 + 3 * r + c) for c in range(3)] for r in range(3)]
    elif how == 'entry':
        raw = [[cbyte] * 2]
    else:
        raw = None
    if raw is not None:
        first = next((v for line in raw for v in line if v), 0x47)
        cells = [[_col(v) if v or how == 'own3' else _col(first) for v in line] for line in raw]
    out = {}
    for fr in range(rows):
        cr = min(((row + fr) >> 3) - (row >> 3), (len(cells) - 1) if raw is not None else 0)
        for c in range(w):
            gc = w - 1 - c if mirrored else c
            if opaque:
                p, m = peek(g + fr * w + gc), 0
            else:
                p, m = peek(g + 2 * (fr * w + gc)), peek(g + 2 * (fr * w + gc) + 1)
            if mirrored:
                p, m = MIR[p], MIR[m]
            colour = cells[cr][c] if raw is not None else how
            for b in range(8):
                x, y = (col + c) * 8 + b, row + fr - 24
                if p & 0x80 >> b:
                    out[(x, y)] = colour
                elif not m & 0x80 >> b:
                    out[(x, y)] = (0, 0)
    return out


MIR = bytes(int('{:08b}'.format(i)[::-1], 2) for i in range(256))


def en_picture(entry, paint):
    """An entry's Enhanced picture: the level's (g, W, colour) key, the o16 boxes by their ink and bright, others any
    colour (as en_fig looks it up). -> (rows of local indices, slice) or None"""
    kind, row, col, g, mirrored, cbyte = entry
    w = REF[kind][0]
    if kind in OPAQUE:
        hit = paint.get((g, w, cbyte & 0x47))
        if hit is not None:
            return hit
    return paint.get((g, w, 0xFF))


def en_pixels(entry, paint):
    """ref_pixels with Enhanced colours: a painted figure's pixels from its picture as the sprite layer reads them
    (INK for palette slice 0, else ('index', slice x 16 + local)); a figure the sheet does not hold as ref_pixels."""
    hit = en_picture(entry, paint)
    if hit is None:
        return None
    img, si = hit
    kind, row, col, g, mirrored, cbyte = entry
    out = {}
    for fr, line in enumerate(img):
        n = len(line)
        for c in range(n):
            v = line[n - 1 - c if mirrored else c]
            if v:
                out[(col * 8 + c, row + fr - 24)] = INK.get(si * 16 + v, ('index', si * 16 + v))
    return out


def text_writes(mem, lay):
    """The text printer's two buffer writes (LD (HL),A after OR B, and after ADD HL,BC or INC H), found in its own
    code."""
    a, e = lay['text'], lay['text_jp']
    code = bytes(mem[a:e])
    pcs = [a + k for k in range(1, len(code)) if code[k] == 0x77 and code[k - 1] in (0xB0, 0x09, 0x24)]
    if len(pcs) != 2:
        raise ValueError('Turrican II level %s: the text printer\'s writes not found' % lay['name'])
    return pcs


def buffer_byte(a):
    """A back buffer pixel address -> (byte column, line), or None outside 0xC000-0xCFFF."""
    if not 0xC000 <= a < 0xD000:
        return None
    o = a - 0xC000
    return o & 31, (o >> 5) & 0xC0 | (o >> 8) & 7 | (o >> 2) & 0x38


class RefModel:
    """What the clash fix should show, from the original run: the plot calls since the snapshot, the scenery
    attributes, the wipe and message entries (sprites off), the draw-list and pattern limits of the hooks. A present
    entered from the text printer shows no sprite pixel in a byte the printer wrote (the original prints the text over
    the figures): the bytes come from the printer's own writes."""

    def __init__(self, patch, flag, dmax=48, smax=64):
        mem, target, lay = patch.levels[flag]
        self.lay, self.flag = lay, flag
        self.rowtab = T.rowtab(mem, lay)
        self.sites = {a: k for a, k in lay['plotters'] if k != 'player'}
        ps = T.player_site(mem, lay)
        if ps is not None:
            self.sites[ps] = 'player'
        self.snap_at = {lay['attr_call'] + 3, lay['msg_snap']}
        self.copier_call = lay['copier_call']
        self.copier = lay['copier']
        self.hide = {lay[n] for n in T.HIDE_SITES}
        self.text_pcs = set(text_writes(mem, lay)) if flag in patch.fix_on else set()
        self.text_entry, self.text_jp = lay['text'], lay['text_jp']
        self.text, self.from_text = set(), False
        self.text_presents = self.text_px = 0
        self.dmax, self.smax = dmax, smax
        self.entries, self.scenery, self.valid, self.off = [], None, False, False
        self.shown = None           # at each copier call: (layer, scenery attributes) or None (sprites off)
        self.counts = {}
        self.paint = (getattr(patch, 'en_pics', None) or {}).get(flag, {})     # Enhanced colours' pictures

    def step(self, pc, regs, peek):
        k = self.sites.get(pc)
        if k is not None:
            if len(self.entries) < self.dmax:
                e = ref_entry(k, regs, peek, pc, self.rowtab)
                px = en_pixels(e, self.paint) if self.paint else None
                self.entries.append((e, px if px is not None else ref_pixels(e, peek)))
                self.counts[k] = self.counts.get(k, 0) + 1
        elif pc in self.snap_at:
            self.scenery = bytes(peek(0xD002 + 32 * r + c) for r in range(16) for c in range(28))
            self.entries, self.valid, self.off = [], True, False
        elif pc in self.hide:
            self.off = True
        elif pc in self.text_pcs:
            b = buffer_byte(regs[H] << 8 | regs[L])
            if b is not None:
                self.text.add(b)
        elif pc == self.text_entry:
            self.text = set()
        elif pc == self.text_jp:
            self.from_text = True
        elif pc == self.copier:                  # entered by the loop's CALL or the text printer's JP
            self.last_entries = list(self.entries)
            if self.valid and not self.off:
                self.shown = (self.layer(), self.scenery)
            else:
                self.shown = None
            self.text, self.from_text = set(), False

    def layer(self):
        out, pats, last = {}, 0, None
        nspr = 0
        for e, px in self.entries:
            kind = e[0]
            w, rows, how = REF[kind]
            single = isinstance(how, tuple) and w < 3 and rows <= 16
            n = ((w + 1) // 2) * ((rows + 15) // 16)
            if single and last == (e[3], kind) and not self.from_text:
                n_new = 0
            else:
                n_new = n
            if pats + n_new > self.smax or nspr >= self.smax:
                break                   # the hooks stop at the first figure that does not fit
            pats += n_new
            nspr += n
            last = (e[3], kind) if single else None
            for (x, y), c in px.items():
                if CLIP[0] <= x <= CLIP[1] and CLIP[2] <= y <= CLIP[3]:
                    out[(x, y)] = c
        if self.from_text:
            self.text_presents += 1
            for p in [p for p in out if (p[0] >> 3, p[1]) in self.text]:
                del out[p]
                self.text_px += 1
        return out


def scr_attr_offsets():
    """8-bank RAM offsets of the play area's screen attributes (rows 0-15, columns 2-29)."""
    return {bank_addr(0x5802 + 32 * r + c) for r in range(16) for c in range(28)}


def rzx_frames(path):
    """(first snapshot, [(fetch count, [IN values])] of every input block in order)."""
    from skoolkit.rzxplay import parse_rzx, InputRecording
    from skoolkit.snapshot import Snapshot
    snap, frames, prev = None, [], []
    for b in parse_rzx(str(path)):
        if isinstance(b.obj, Snapshot):
            snap = snap or b.obj
        elif isinstance(b.obj, InputRecording):
            for fr in b.obj.frames:
                vals = list(b.obj.data[fr.start:fr.end]) if fr.end > fr.start else prev
                frames.append((fr.fetch_counter, vals))
                prev = vals
    return snap, frames


class FeedPorts(Ports):
    """Ports whose game reads come from the recording, in order, frame by frame (the NextReg ports from the model)."""

    def __init__(self, machine=None):
        Ports.__init__(self, [set()], machine)
        self.feed, self.i, self.short = [], 0, 0
        self.frame, self.ctc_from, self.ctc_tc = 0, 0, False

    def read_port(self, regs, port):
        m = self.m
        if m is not None and port in (0x243B, 0x253B):
            return Ports.read_port(self, regs, port)
        if m is not None and port & 0xF8FF == 0x183B:
            return self.ctc(port)
        if self.i < len(self.feed):
            self.i += 1
            return self.feed[self.i - 1]
        self.short += 1
        return 0xFF


def _ctc_read(self, port):
    """The ST music's CTC (hooks only; never a game read): channel 2 counts the frames since its last reload down
    from MU_N, so a frame's first poll runs the player (turrican_2_music)."""
    if port >> 8 != 0x1A:
        return 0
    return max(1, T.MU_N - (self.frame - self.ctc_from))


def _ctc_write(self, port, value):
    if port >> 8 != 0x1A:
        return
    if self.ctc_tc:
        self.ctc_tc, self.ctc_from = False, self.frame
    elif value & 5 == 5:
        self.ctc_tc = True


FeedPorts.ctc = _ctc_read


class FetchRun:
    """A machine stepping RZX frames: each frame ends after its fetch count of game instructions (R increments);
    then the interrupt as SkoolKit's rzxplay accepts it. kind 'next' (the NEX: hook code and the site JPs take no
    fetches and no time, the stubs' displaced original instructions do; R counts in every hook but the tape service
    and the installer) or 'orig'."""

    def __init__(self, kind, patch, regs, ram_banks=None, machine=None, ref=None):
        self.kind, self.patch, self.m, self.ref = kind, patch, machine, ref
        if kind == 'next':
            from .dizzy6 import _rw_simulator
            self.sim = _rw_simulator()(machine.memory(), {}, config={'int_active': 0})
            self.ports = FeedPorts(machine)
            z80n.install(self.sim, machine.nextreg, strict=False)
            sym = self.sym = patch.sym
            self.hook_lo, self.hook_hi = 0x2000, 0x3800
            self.frozen = (sym['ld_bytes'], sym['plot_common'])
            self.frozen2 = (sym['hlib_dma_init'], sym['hlib_dma_backend'])     # the installer's call
            self.skip = {sym[k] for k in ('safe', 'hlib_pace_open', 'hlib_pace_tick', 'hlib_pace_wait', 'st_wait')
                         if k in sym}           # waits on the beam: time only (st_wait: Steady speed's beat)
            self.cur = 1
        else:
            from skoolkit.pagingtracer import Memory
            mem = Memory(list(ram_banks), 0x10)
            self.sim = Simulator(mem, {}, config={'int_active': 0})
            self.ports = FeedPorts()
            self.ports.mem = mem
        self.sim.registers[:] = regs
        self.sim.set_tracer(self.ports)
        self.R, self.mem, self.ops = self.sim.registers, self.sim.memory, self.sim.opcodes
        self.in_copier = False
        self.ref = ref
        self.pending = None
        self.presents = []          # NEX: (attributes, sprite layer, v_shown) at each return from the copier call

    def en_code(self, pc):
        """Enhanced colours' code: in slot 0 while TABLE_PAGE is there (the build), en_palette in the index page;
        ST music's player: in slot 0 while its page is there."""
        m = self.m
        return (pc < 0x200 and m.mmu[0] == self.sym['TABLE_PAGE']) or \
            (0xE200 <= pc < 0xE300 and m.mmu[7] == T.EN_INDEX_PAGE) or \
            (pc < 0x2000 and m.mmu[0] == self.sym['MU_PAGE'] and self.patch.music)

    def set_level(self, flag):
        h = self.patch.harness.get(flag, {})
        self.sites = dict(h.get('sites', {}))
        self.sites.update(h.get('mu_sites', {}))
        self.displaced = set(h.get('mu_displaced', ()))
        mem64, target, lay = self.patch.levels[flag]
        for mask, addr, data in self.patch.lists.get(flag, []):
            if self.hook_lo <= addr < self.hook_hi and data[:2] == b'\xED\x73' and len(data) > 22 and \
                    data[11] == 0xCD:
                self.displaced.add(addr + 19)        # a stub's displaced original instruction
        self.copier = lay.get('copier')
        self.copier_ret = lay['copier_call'] + 3 if flag in self.patch.fix_on else -1
        self.cop_sp = T._word(mem64, lay['copier'] + 2) if 'copier' in lay else None
        self.cop_src = T.copier_source(mem64, lay) if 'copier' in lay else (None, None)

    def frame(self, fetch, feed):
        R, mem, ops = self.R, self.mem, self.ops
        self.ports.feed, self.ports.i = feed, 0
        self.ports.frame = getattr(self.ports, 'frame', 0) + 1
        nxt = self.kind == 'next'
        ref = self.ref
        pc = R[PC]
        while fetch > 0:
            pc = R[PC]
            if nxt:
                if pc in self.skip:
                    sp = R[SP]
                    R[PC] = mem[sp] | mem[(sp + 1) & 0xFFFF] << 8
                    R[SP] = (sp + 2) & 0xFFFF
                    continue
                if pc == self.sym['installer']:
                    self.installed = True
                    self.cur = self.m.pages[21][self.sym['cur_flag'] - 0x2000]
                    self.set_level(self.cur)
                if self.hook_lo <= pc < self.hook_hi or self.en_code(pc):
                    hook = pc not in self.displaced
                elif pc in self.sites:
                    hook = mem[pc] == 0xC3 and self.sites[pc] != 'text_jp'   # a JP for the original's JP counts
                else:
                    hook = False
                if pc == self.copier and self.prev_pc == self.sym['cop_call']:
                    self.in_copier = True
                if pc == self.sym['copier_hook'] and self.copier_ret != -1:
                    self.pending = (mem[R[SP]] | mem[(R[SP] + 1) & 0xFFFF] << 8, (R[SP] + 2) & 0xFFFF)
                t, r = R[TS], R[RR]
                ops[mem[pc]]()
                self.prev_pc = pc
                npc = R[PC]
                if self.pending and npc == self.pending[0] and R[SP] == self.pending[1]:
                    self.pending = None
                    self.on_present()
                if self.in_copier and npc == self.sym['cop_call'] + 3:
                    self.in_copier = False
                if hook:
                    R[TS] = t
                    if self.frozen[0] <= pc < self.frozen[1] or self.frozen2[0] <= pc < self.frozen2[1]:
                        R[RR] = r
                    continue
                fetch -= (R[RR] - r) & 0x7F
                if fetch <= 0:
                    self.finish_stub()
            else:
                if pc == 0x0556:
                    self.at_ldbytes = True
                    return False
                if ref is not None:
                    ref.step(pc, R, lambda a: mem[a & 0xFFFF])
                    if pc == ref.copier:
                        self.pending = (mem[R[SP]] | mem[(R[SP] + 1) & 0xFFFF] << 8, (R[SP] + 2) & 0xFFFF)
                r = R[RR]
                ops[mem[pc]]()
                fetch -= (R[RR] - r) & 0x7F
                if self.pending and R[PC] == self.pending[0] and R[SP] == self.pending[1]:
                    self.pending = None
                    self.presents.append(ref.shown)
        R[TS] = 0
        if R[IFF]:
            if mem[pc] == 0x76:
                R[PC] = (R[PC] + 1) & 0xFFFF
            self.sim.accept_interrupt(R, mem, 0)
        return True

    def finish_stub(self):
        """A frame that ends inside hook code (just after a site's CALL, or on a stub's displaced instruction): the
        hook instructions run now (no time; R counts as everywhere), up to the game code where the original
        stands, so both are compared at the same point."""
        R, mem, sym = self.R, self.mem, self.sym
        for _ in range(2000000):
            pc = R[PC]
            if pc in self.skip:
                sp = R[SP]
                R[PC] = mem[sp] | mem[(sp + 1) & 0xFFFF] << 8
                R[SP] = (sp + 2) & 0xFFFF
                continue
            if not (self.hook_lo <= pc < self.hook_hi or self.en_code(pc)) or pc in self.displaced:
                return
            if pc == sym['copier_hook'] and self.copier_ret != -1:
                self.pending = (mem[R[SP]] | mem[(R[SP] + 1) & 0xFFFF] << 8, (R[SP] + 2) & 0xFFFF)
            t, r = R[TS], R[RR]
            self.ops[mem[pc]]()
            self.prev_pc = pc
            R[TS] = t
            if self.frozen[0] <= pc < self.frozen[1] or self.frozen2[0] <= pc < self.frozen2[1]:
                R[RR] = r
            npc = R[PC]
            if self.pending and npc == self.pending[0] and R[SP] == self.pending[1]:
                self.pending = None
                self.on_present()
            if npc == self.copier and pc == sym['cop_call']:
                self.in_copier = True
        raise RuntimeError('Turrican II harness: hook code did not return to the game')

    def on_present(self):
        hp = self.m.pages[21]
        shown = hp[self.sym['v_shown'] - 0x2000]
        attrs = bytes(self.mem[0x5802 + 32 * r + c] for r in range(16) for c in range(28))
        self.presents.append((attrs, self.m.spr.layer(), shown))

    def text_stats(self):
        """(text presents, sprite pixels removed under text) of every reference so far."""
        done = getattr(self, 'text_done', (0, 0))
        r = self.ref
        return (done[0] + (r.text_presents if r else 0), done[1] + (r.text_px if r else 0))

    def ram(self):
        if self.kind == 'next':
            return self.m.ram()
        return b''.join(bytes(self.mem.banks[b]) for b in range(8))

    def game_pc(self):
        return self.R[PC]



class Run(FetchRun):
    """One machine stepping 128K frames of 70,908 T with the held keys (the scripted route, the level runs): kind
    'next' (the NEX, hook accounting as FetchRun: no time, R counted but in the tape service and the installer) or
    'orig' (the 128K original, each ROM LD-BYTES served by flag under the service's contract; its RefModel follows
    the level it unpacks)."""

    def __init__(self, kind, tzx_blocks, regs, ram_banks=None, machine=None, patch=None, held=None):
        FetchRun.__init__(self, kind, patch, regs, ram_banks, machine)
        self.held = held if held is not None else [set()]
        self.blocks, self.log = tzx_blocks, []
        self.ports = Ports(self.held, machine)
        if kind != 'next':
            self.ports.mem = self.sim.memory
        self.sim.set_tracer(self.ports)
        self.prev_pc, self.installed, self.loaded = None, True, None
        self.watch, self.watched = frozenset(), None     # NEX: stop before these PCs (Watch; notape_check)
        if kind == 'next':
            self.cur = 1
            self.set_level(1)

    def _serve(self):
        """The original's LD-BYTES under the service's contract (asm/turrican_2_hooks.asm ld_bytes)."""
        R, mem = self.R, self.mem
        flag, ix, de = R[A], R[IXH] << 8 | R[IXL], R[D] << 8 | R[E]
        data = self.blocks.get(flag)
        self.log.append(('load', self.frame_no, flag, ix))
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
        self.loaded = flag

    def step_frame(self, frame):
        self.frame_no = frame
        R, mem, ops = self.R, self.mem, self.ops
        if self.kind != 'next':
            starts = {self.patch.levels[f][1]: f for f in self.patch.levels}
            while R[TS] < FRAME:
                pc = R[PC]
                if pc == 0x0556:
                    self._serve()
                    continue
                if self.loaded is not None and starts.get(pc) == self.loaded:
                    f = self.loaded
                    self.text_done = self.text_stats()
                    self.ref = RefModel(self.patch, f) if f in self.patch.fix_on else None
                    self.loaded = None
                ref = self.ref
                if ref is not None:
                    ref.step(pc, R, lambda a: mem[a & 0xFFFF])
                    if pc == ref.copier:
                        self.pending = (mem[R[SP]] | mem[(R[SP] + 1) & 0xFFFF] << 8, (R[SP] + 2) & 0xFFFF)
                ops[mem[pc]]()
                if self.pending and R[PC] == self.pending[0] and R[SP] == self.pending[1]:
                    self.pending = None
                    if ref is not None:
                        self.presents.append(ref.shown)
        else:
            sym = self.sym
            while R[TS] < FRAME:
                pc = R[PC]
                if pc in self.watch and self.watched != (frame, R[TS], pc):
                    self.watched = (frame, R[TS], pc)
                    raise Watch(pc)
                if pc in self.skip:
                    sp = R[SP]
                    R[PC] = mem[sp] | mem[(sp + 1) & 0xFFFF] << 8
                    R[SP] = (sp + 2) & 0xFFFF
                    continue
                if pc == sym['ld_bytes']:
                    self.log.append(('load', frame, R[A], R[IXH] << 8 | R[IXL]))
                elif pc == sym['installer']:
                    self.cur = self.m.pages[21][sym['cur_flag'] - 0x2000]
                    self.log.append(('install', frame, self.cur))
                    self.installed = True
                    self.set_level(self.cur)
                if self.hook_lo <= pc < self.hook_hi or self.en_code(pc):
                    hook = pc not in self.displaced
                elif pc in self.sites:
                    hook = mem[pc] == 0xC3 and self.sites[pc] != 'text_jp'   # a JP for the original's JP counts
                else:
                    hook = pc == 0x0556
                if pc == self.copier and self.prev_pc == sym['cop_call']:
                    self.in_copier = True
                if pc == sym['copier_hook'] and self.copier_ret != -1:
                    self.pending = (mem[R[SP]] | mem[(R[SP] + 1) & 0xFFFF] << 8, (R[SP] + 2) & 0xFFFF)
                t, r = R[TS], R[RR]
                ops[mem[pc]]()
                self.prev_pc = pc
                npc = R[PC]
                if self.pending and npc == self.pending[0] and R[SP] == self.pending[1]:
                    self.pending = None
                    self.on_present()
                if self.in_copier and npc == sym['cop_call'] + 3:
                    self.in_copier = False
                if hook:
                    R[TS] = t
                    if self.frozen[0] <= pc < self.frozen[1] or self.frozen2[0] <= pc < self.frozen2[1] or \
                            pc == 0x0556:
                        R[RR] = r
            self.finish_stub()
        R[TS] -= FRAME
        if R[IFF]:
            if mem[R[PC]] == 0x76:
                R[PC] = (R[PC] + 1) & 0xFFFF
            self.sim.accept_interrupt(R, mem, 0)

    def game_pc(self):
        return self.R[PC]

class Watch(Exception):
    """Run.step_frame stopped before a watched PC (call step_frame again with the same frame to go on)."""

    def __init__(self, pc):
        Exception.__init__(self, '%04X' % pc)
        self.pc = pc


JUNK = {3: (0x949A, 0x950C)}   # 1.2 falls through a table as code (0x94E8): A, E, H, F dead until reloaded in this loop


def compare2(nx, og, patch, attr_skip):
    """Differences between the NEX and the original at a frame end: registers (R included), PC, all 128K RAM but the
    installed site bytes, the play area's screen attributes while a present shows the scenery's (v_shown) or its
    copier writes them, the copier's saved SP, its attribute source operand and the stored form's source variable
    while it runs from the present (the hook puts the original's back before the game goes on; R and SP there too:
    the hook sets R as the original's at its return), a byte the game copied from a site as data (site_pairs,
    counted) and, before the installer ran, the redirected handover JP."""
    bad = []
    names = (('A', A), ('F', F), ('B', B), ('C', C), ('D', D), ('E', E), ('H', H), ('L', L), ('IXH', IXH),
             ('IXL', IXL), ('IYH', IYH), ('IYL', IYL), ('SP', SP), ('I', I), ('R', RR), ('IFF', IFF), ('IM', IM))
    moved = (patch.sym['scenery'] - 0xD000) & 0xFFFF
    pair = lambda m, i: m.R[i] << 8 | m.R[i + 1]
    shifted = set()
    if nx.in_copier:                    # the copier reads the attributes from S: its source pointer (HL, HL', or DE
        for i in (H, 22, D, 20):        # between its EX DE,HL pair) moved by S - 0xD000
            if (pair(nx, i) - pair(og, i)) & 0xFFFF == moved:
                shifted |= {i, i + 1}
    junk = JUNK.get(nx.cur)
    for name, i in names + tuple(('alt%d' % j, j) for j in range(16, 24)):
        if nx.R[i] != og.R[i]:
            if nx.in_copier and (name == 'R' or i in shifted or name == 'SP' and 0x3000 <= nx.R[i] < 0x3800 or
                                 name == 'F' and not (nx.R[i] ^ og.R[i]) & ~0x28):
                continue        # inside the present's copier: the hook sets R, SP and HL' as the original's at its
                                # return; LDI's flag bits 3 and 5 follow the copied scenery attribute
            if junk and junk[0] <= og.R[PC] < junk[1] and name in ('A', 'F', 'E', 'H'):
                continue        # 1.2's fall through a table: dead registers loaded from the hook page (step 1)
            bad.append((name, nx.R[i], og.R[i]))
    if nx.R[PC] != og.R[PC]:
        bad.append(('PC', nx.R[PC], og.R[PC]))
    a, b = nx.ram(), og.ram()
    if a != b:
        skip = set(site_bytes(patch, nx.cur))
        if nx.m.pages[21][patch.sym['v_shown'] - 0x2000] or nx.in_copier:
            skip |= attr_skip           # (inside the present's copier: written from S as it goes)
        if nx.in_copier and nx.cop_sp is not None:
            src, var = nx.cop_src
            skip |= {bank_addr(nx.cop_sp), bank_addr(nx.cop_sp + 1), bank_addr(src), bank_addr(src + 1)}
            if var is not None:             # the stored form's source variable, moved by S - 0xD000 (checked)
                v = lambda m: m[bank_addr(var)] | m[bank_addr(var + 1)] << 8
                if (v(a) - v(b)) & 0xFFFF in (0, moved):
                    skip |= {bank_addr(var), bank_addr(var + 1)}
        if not getattr(nx, 'installed', True):
            skip |= {bank_addr(T.HANDOVER + 1), bank_addr(T.HANDOVER + 2)}
        a2, b2 = bytearray(a), bytearray(b)
        for k in skip:
            a2[k] = b2[k]
        for bank in (MUSIC_BANKS if patch.music else ()):     # the ST music's own (the game never pages them)
            a2[bank * 16384:(bank + 1) * 16384] = b2[bank * 16384:(bank + 1) * 16384]
        if a2 != b2:
            pairs = site_pairs(patch, nx.cur)
            for k in range(len(a2)):
                if a2[k] != b2[k]:
                    if (a2[k], b2[k]) in pairs:
                        nx.site_copies = getattr(nx, 'site_copies', 0) + 1
                        continue
                    bad.append(('ram', k, a2[k], b2[k]))
                    if len(bad) > 40:
                        break
    return bad


def install_level(nm, patch, flag, ram):
    """A recording that starts with its level already unpacked: the installer's work done on its RAM (bank 0 at
    0xC000) and on the hook page, as the NEX's own installer leaves them. -> the new 8-bank RAM."""
    sym = patch.sym
    ram = bytearray(ram)
    hp = nm.pages[21]
    for k in ('lv_on',):
        hp[sym[k] - 0x2000] = 0
    for mask, addr, data in patch.lists[flag]:
        if mask and not hp[sym['options'] - 0x2000] & mask:
            continue
        if addr < 0x4000:
            hp[addr - 0x2000:addr - 0x2000 + len(data)] = data
        else:
            for k, v in enumerate(data):
                ram[bank_addr(addr + k)] = v
    struct.pack_into('<H', hp, sym['v_lptr'] - 0x2000, sym['dlist'])
    hp[sym['cur_flag'] - 0x2000] = flag
    hp[sym['hlib_dma_cap'] - 0x2000] = 1 if nm.nr.get(0x01, 0) >= 0x30 else 0     # as hlib_dma_init leaves it
    return bytes(ram)


class MusicTap:
    """ST music in the model: the second AY's registers after each player tick (the first chip selected again ends a
    tick) and each Copper list upload's drum samples (NR 0x60 writes after NR 0x61 = 0)."""

    def __init__(self, ports):
        self.chip, self.reg, self.regs, self.ticks = 0, [0, 0, 0], [[0] * 16 for _ in range(3)], []
        self.uploads, self.cur, self.shape = [], None, None
        ow = ports.write_port
        machine = ports.m
        nr = machine.nextreg

        def write_port(regs, port, value, *x):
            if port == 0xFFFD and value & 0x9C == 0x9C:
                prev, self.chip = self.chip, {3: 0, 2: 1, 1: 2, 0: 0}[value & 3]
                if self.chip == 0 and prev == 1:
                    self.ticks.append(bytes(self.regs[1][:13]) + bytes([self.shape if self.shape is not None else
                                                                        0xFF]))
                    self.shape = None
            elif port == 0xFFFD:
                self.reg[self.chip] = value & 15
            elif port == 0xBFFD:
                self.regs[self.chip][self.reg[self.chip]] = value
                if self.chip == 1 and self.reg[1] == 13:
                    self.shape = value
            return ow(regs, port, value, *x)

        def nextreg(reg, val):
            if reg == 0x61 and val == 0:
                if self.cur:
                    self.uploads.append(bytes(self.cur))
                self.cur = bytearray()
            elif reg == 0x60 and self.cur is not None:
                self.cur.append(val)
            return nr(reg, val)
        ports.write_port = write_port
        machine.nextreg = nextreg

    @staticmethod
    def expected(TM, tr, sub, n):
        """The level's tune as the player plays it, n frames: its frames, then its loop again and again, or the tune
        it leads to (TUNES)."""
        how = {x[0]: (x[2], x[3]) for x in TM.TUNES}
        out = []
        while len(out) < n:
            ay = TM.ym_to_ay(tr[sub]['frames'])
            out += ay
            loop, nxt = how[sub]
            if loop is not None:
                while len(out) < n:
                    out += ay[loop:]
            elif nxt is None:
                break
            else:
                sub = nxt
        return out[:n]

    def result(self, patch, flag):
        """-> {'ticks', 'matched', 'skipped', 'unmatched', 'uploads', 'uploads_bad'}: each tick's registers equal to a
        frame of the level's tune (from its start, frames in order through its loops and the tune it leads to: a late
        tick plays up to 8; frames equal to their neighbours leave a range), each upload's 121 sample values a run of
        one drum sample's bytes (from any point; zero after its end)."""
        from . import turrican_2_music as TM
        if self.cur:
            self.uploads.append(bytes(self.cur))
        tr = TM.load_trace(patch.music)
        ay = self.expected(TM, tr, TM.LEVEL_SUB[flag], 9 * len(self.ticks) + 9)
        eq = lambda t, w: t[:7] == w[:7] and t[8:13] == w[8:13] and (t[7] & 0x3F) == w[7]
        lo = hi = -1                # where the player may be: frames equal to each other (a silence) leave a range
        ok = bad = skip = 0
        for t in self.ticks[1:]:
            at = [k for k in range(lo + 1, min(hi + 10, len(ay))) if eq(t, ay[k])]
            if at:
                while at[-1] + 1 < len(ay) and at[-1] + 1 < hi + 10 + 64 and ay[at[-1] + 1] == ay[at[-1]]:
                    at.append(at[-1] + 1)   # the run goes on: the player may be anywhere in it
                skip, ok = skip + at[0] - lo - 1, ok + 1
                lo, hi = at[0], at[-1]
            else:
                bad, lo, hi = bad + 1, lo + 1, hi + 1
            if lo + 1 >= len(ay):
                break
        _, samples = TM.tunes(tr)
        dac = [TM.drum_dac(x, TM.DRUM_GAIN) for x in samples]
        ub = 0
        for u in self.uploads:
            vals = bytes(u[k + 3] for k in range(0, 4 * TM_SLOTS, 4)) if len(u) >= 4 * TM_SLOTS else b''
            if len(vals) != TM_SLOTS:
                ub += 1
                continue
            if not any(vals):
                continue
            # the slots from the beam's slot hold a sample's next bytes (the model's beam: line 0, slot 0)
            hit = False
            for s in dac:
                i = s.find(vals[:8])
                while i >= 0 and not hit:
                    want = s[i:i + TM_SLOTS]
                    want += bytes(TM_SLOTS - len(want))
                    hit = want == vals
                    i = s.find(vals[:8], i + 1)
                if hit:
                    break
            ub += not hit
        return {'ticks': len(self.ticks), 'matched': ok, 'skipped': skip, 'unmatched': bad, 'uploads': len(self.uploads),
                'uploads_bad': ub}


TM_SLOTS = 121


def rzx_check(nex, patch, rzx, flag, frames=None, max_bad=20, say=print, shots=(), outdir=None, mutate=None,
              keep=None):
    """The NEX and the original from a recording's start with its input (frames by its fetch counts), every frame
    compared (compare2) and every present's picture against the reference (RefModel): the screen attributes equal
    the scenery's and the sprite layer equals the reference figures, pixel for pixel. keep: a frame whose starting
    state (the original's) is returned as kept_state. -> dict of counters."""
    import os
    snap, rec = rzx_frames(rzx)
    if frames:
        rec = rec[:frames]
    nm = NextMachine(nex)
    regs = start_regs(snap)
    ram = bytes(snap.ram(-1))
    in_unpacker = 0x4000 <= snap.pc < 0x4081
    nram = ram if in_unpacker else install_level(nm, patch, flag, ram)
    load_ram(nm, nram, patch)
    nm.mmu[1] = 21
    nm.remap()
    if mutate is not None:
        mutate(nm)
    banks = [list(ram[b * 16384:(b + 1) * 16384]) for b in range(8)]
    ref = RefModel(patch, flag)
    og = FetchRun('orig', patch, regs, ram_banks=banks, ref=ref)
    nx = FetchRun('next', patch, regs, machine=nm)
    tap = None
    if getattr(patch, 'music', None):
        tap = MusicTap(nx.ports)
        nx.sim.set_tracer(nx.ports)                 # the simulator binds the port methods when given its tracer
        z80n.install(nx.sim, nm.nextreg, strict=False)
    nx.prev_pc = None
    nx.cur = flag
    nx.set_level(flag)
    if in_unpacker:
        nm.pages[21][patch.sym['cur_flag'] - 0x2000] = flag
        hp = nm.pages[21]
        target = patch.levels[flag][1]
        struct.pack_into('<H', hp, patch.sym['orig_target'] - 0x2000, target)
        for a in (T.HANDOVER + 1,):
            nx.mem[a], nx.mem[a + 1] = patch.sym['installer'] & 255, patch.sym['installer'] >> 8
    attr_skip = scr_attr_offsets()
    res = dict(frames=0, equal=0, diff=0, first_diff=None, examples=[], presents=0, shown=0, off=0,
               attr_bad=0, px_bad=0, px_checked=0, first_px_bad=None, short=0, pics=[])
    nx.installed = not in_unpacker
    for f, (fetch, feed) in enumerate(rec):
        if f == keep:                               # the original's state at this frame (notape_check's start)
            res['kept_state'] = (list(og.R), og.ram())
        np0, op0 = len(nx.presents), len(og.presents)
        if not og.frame(fetch, feed):
            res['end'] = 'the original waits in LD-BYTES (the level ended) at frame %d' % f
            res['end_state'] = (list(og.R), og.ram())      # for the fix-off trainer's next load (plain_transition)
            break
        nx.frame(fetch, feed)
        if ref.text_px > res.setdefault('_tpx', 0):
            res['_tpx'] = ref.text_px
            if len(res.setdefault('text_px_frames', [])) < 20:
                res['text_px_frames'].append(f)
        bad = compare2(nx, og, patch, attr_skip)
        if bad:
            res.setdefault('pcs', {})[f] = '%04X' % og.R[PC]
            res['diff'] += 1
            if res['first_diff'] is None:
                res['first_diff'] = f
            if len(res['examples']) < max_bad:
                res['examples'].append((f, bad[:8]))
        else:
            res['equal'] += 1
        check_off(res, nm, ref, f)
        for k in range(min(len(nx.presents) - np0, len(og.presents) - op0)):
            mine, want = nx.presents[np0 + k], og.presents[op0 + k]
            res['presents'] += 1
            attrs, layer, shown = mine
            if want is None:
                res['off'] += 1
                if layer:
                    res['px_bad'] += len(layer)
                    res['first_px_bad'] = res['first_px_bad'] if res['first_px_bad'] is not None else (f, 'on')
                continue
            res['shown'] += 1
            wlayer, wattrs = want
            if attrs != wattrs or not shown:
                res['attr_bad'] += 1
            keys = set(layer) | set(wlayer)
            nb = sum(1 for p in keys if layer.get(p) != wlayer.get(p))
            res['px_checked'] += len(keys)
            if nb:
                res['px_bad'] += nb
                if res['first_px_bad'] is None:
                    res['first_px_bad'] = (f, nb)
                if os.environ.get('T2_ASCII') and not res.get('ascii'):
                    dif = [p for p in keys if layer.get(p) != wlayer.get(p)]
                    x0, y0 = min(p[0] for p in dif) - 2, min(p[1] for p in dif) - 2
                    rows = []
                    for yy in range(y0, y0 + 36):
                        line = ''
                        for lay_ in (layer, wlayer):
                            for xx in range(x0, x0 + 30):
                                v = lay_.get((xx, yy))
                                line += '.' if v is None else '#' if v != (0, 0) else 'o'
                            line += '   '
                        rows.append(line)
                    res['ascii'] = '\n'.join(rows)
                if len(res.setdefault('px_examples', [])) < 6:
                    dif = sorted(p for p in keys if layer.get(p) != wlayer.get(p))
                    xs, ys = [p[0] for p in dif], [p[1] for p in dif]
                    pairs = {}
                    for p in dif:
                        k2 = (layer.get(p), wlayer.get(p))
                        pairs[str(k2)] = pairs.get(str(k2), 0) + 1
                    res['px_examples'].append((f, nb, (min(xs), min(ys), max(xs), max(ys)), pairs,
                                               [e for e, _ in ref.last_entries]))
        if len(nx.presents) - np0 != len(og.presents) - op0:
            res['diff'] += 0
            res.setdefault('present_count_bad', 0)
            res['present_count_bad'] = res.get('present_count_bad', 0) + 1
        if outdir and f in shots:
            pic = os.path.join(outdir, 'next_%s_%06d.png' % (T.LEVELS[flag], f))
            next_png(nm, pic)
            screen_png(og.ram(), os.path.join(outdir, 'orig_%s_%06d.png' % (T.LEVELS[flag], f)))
            res['pics'].append(pic)
            res.setdefault('shot_pcs', {})[f] = og.R[PC]     # mid-copy (the copier's PC): the screen half new
        res['frames'] = f + 1
        if res['diff'] > 200 and res['equal'] == 0:
            break
    res['short'] = nx.ports.short + og.ports.short
    res['spr_pal'] = dict(getattr(nm, 'spr_pal', {}))          # the sprite palette entries the hooks wrote
    res['dma_copies'] = nm.dma_runs
    res['site_copies'] = getattr(nx, 'site_copies', 0)    # frame-bytes equal only as a copy of a site byte
    res['ref_counts'] = ref.counts
    res['text_presents'], res['text_px'] = ref.text_presents, ref.text_px
    if tap is not None:
        res['music'] = tap.result(patch, flag)
    return res


def next_png(nm, path, scale=2):
    """The NEX's picture: the ULA (bank 5) with the sprite layer on top."""
    from PIL import Image
    pal = [(0, 0, 0), (0, 0, 192), (192, 0, 0), (192, 0, 192), (0, 192, 0), (0, 192, 192), (192, 192, 0),
           (192, 192, 192)]
    palb = [(0, 0, 0), (0, 0, 255), (255, 0, 0), (255, 0, 255), (0, 255, 0), (0, 255, 255), (255, 255, 0),
            (255, 255, 255)]
    scr = nm.ram()[5 * 16384:5 * 16384 + 6912]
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
    spr_pal = getattr(nm, 'spr_pal', {})
    for (x, y), (ink, br) in nm.spr.layer().items():
        if ink == 'index':                  # an Enhanced colours slice: the entry the hooks wrote (9-bit)
            hi, lo = spr_pal.get(br, (0xE3, 1))
            px[x, y] = tuple(round(v * 255 / 7) for v in (hi >> 5, hi >> 2 & 7, (hi & 3) << 1 | lo & 1))
        else:
            px[x, y] = (palb if br else pal)[ink]
    im = im.resize((256 * scale, 192 * scale), Image.NEAREST)
    im.save(path)


def rzx_main(argv=None):
    import argparse
    import json
    ap = argparse.ArgumentParser(description='Turrican II step 2: NEX vs original with a recording\'s input')
    ap.add_argument('--start', required=True)
    ap.add_argument('--tzx', required=True)
    ap.add_argument('--nex', required=True)
    ap.add_argument('--rzx', required=True)
    ap.add_argument('--flag', type=int, required=True)
    ap.add_argument('--frames', type=int, default=0)
    ap.add_argument('--shots', default='')
    ap.add_argument('--out', default=None)
    ap.add_argument('--json', default=None)
    a = ap.parse_args(argv)
    patch = T.build(a.start, a.tzx, a.nex)
    shots = {int(x) for x in a.shots.split(',') if x}
    res = rzx_check(a.nex, patch, a.rzx, a.flag, a.frames or None, shots=shots, outdir=a.out)
    print(json.dumps({k: v for k, v in res.items() if k not in ('examples', 'pics', 'px_examples')}, default=str))
    print(res.get('ascii', ''))
    for e in res.get('px_examples', [])[:4]:
        print('pixels', e[:4])
        print('   entries', ['%s r%d c%d g%04X m%d' % (x[0], x[1], x[2], x[3], x[4]) for x in e[4]])
    for f, bad in res['examples'][:10]:
        print('frame', f, bad, 'pc', res.get('pcs', {}).get(f))
    if a.json:
        json.dump(res, open(a.json, 'w'), default=str)


def unit2(patch, nex, rzx12):
    """Step 2 paths the recordings do not reach, and negative controls made from the patch's own tables.
    - A full draw list: a plot stub adds nothing and leaves every register and R as the original instruction would.
    - A full pattern half: 48 player draws (4 patterns each) stop at 64 sprites and patterns, the other half
      untouched.
    - Negative controls on 400 frames of 1.2 (presents from frame 253): R one off in the plot stubs' delta, the
      player's colour index changed, the copier's attribute source not switched to the scenery copy: each must
      fail the lockstep or the picture check. -> Counter; failures end in '!'."""
    from collections import Counter
    out = Counter()
    sym = patch.sym
    mem64, target, lay = patch.levels[3]
    snap, rec = rzx_frames(rzx12)
    # full draw list: run frames up to a present, then call a plot stub with v_dcnt = DMAX
    nm = NextMachine(nex)
    ram = install_level(nm, patch, 3, bytes(snap.ram(-1)))
    load_ram(nm, ram, patch)
    nm.mmu[1] = 21
    nm.remap()
    hp = nm.pages[21]
    head = [a for a, k in lay['plotters'] if k == 'm16'][0]
    for count, want_added in ((sym['DMAX'], 0), (5, 1)):
        hp[sym['v_dcnt'] - 0x2000] = count
        struct.pack_into('<H', hp, sym['v_lptr'] - 0x2000, sym['dlist'] + 8 * count)
        regs = start_regs(snap)
        regs[PC], regs[SP] = head, 0x5D00
        regs[H], regs[L], regs[D], regs[E], regs[RR] = 40, 64, 0xDF, 0x70, 0x55
        run = FetchRun('next', patch, list(regs), machine=nm)
        run.set_level(3)
        R_ = run.R
        while R_[PC] != head + 4:
            run.ops[run.mem[R_[PC]]]()
        ok = all(R_[i] == regs[i] for i in (A, F, B, C, D, E, H, L, IXH, IXL, IYH, IYL, SP)) and \
            R_[RR] == (regs[RR] & 0x80) | (regs[RR] + 2) & 0x7F and \
            hp[sym['v_dcnt'] - 0x2000] == count + want_added
        if want_added:
            e = bytes(hp[sym['dlist'] - 0x2000 + 8 * count:sym['dlist'] - 0x2000 + 8 * count + 8])
            ok = ok and e[:5] == bytes([0, 40, 8, 0x70, 0xDF])
        out['plot stub (list %s)' % ('full' if count == sym['DMAX'] else 'open') + ('' if ok else '!')] += 1
    # full pattern half
    hp[sym['v_dcnt'] - 0x2000] = sym['DMAX']
    for k in range(sym['DMAX']):
        at = sym['dlist'] - 0x2000 + 8 * k
        hp[at:at + 8] = bytes([8, 60, 4 + (k % 20), 0x98, 0xD7, 0, 0, 0])
    hp[sym['v_half'] - 0x2000] = 0
    nm.spr.pat[8192:] = bytes([0xA5]) * 8192
    regs = start_regs(snap)
    regs[PC], regs[SP] = sym['build'], 0x37C0
    hp[0x37C0 - 0x2000:0x37C2 - 0x2000] = b'\x00\x00'
    run = FetchRun('next', patch, list(regs), machine=nm)
    run.set_level(3)
    R_ = run.R
    while not (R_[PC] == 0 and R_[SP] == 0x37C2):
        run.ops[run.mem[R_[PC]]]()
    ok = hp[sym['v_ns'] - 0x2000] == sym['SMAX'] and nm.spr.pat[8192:] == bytes([0xA5]) * 8192 and \
        nm.mmu[0] == 0xFF
    out['pattern half full: 64 sprites, other half untouched' + ('' if ok else '!')] += 1

    # the present's window counts a build that passes its start line (in JNext a busy update's 64 patterns took up
    # to 0.99 frames; the window read 55 lines where 366 had passed and waited a frame more): the line counter
    # advances with every instruction so that the build lasts 1.3 frames; the window's lines after it must be the
    # beam's, and with the build's tick taken out (the round 4 window) a frame short
    class Beam(dict):
        n, k, line0 = 0, 0.0, 100
        def line(self):
            return int(self.line0 + self.n * self.k) % 311
        def get(self, key, default=None):
            return self.line() >> 8 if key == 0x1E else self.line() & 255 if key == 0x1F else \
                super().get(key, default)
    def call(addr, beam):
        regs = start_regs(snap)
        regs[PC], regs[SP] = addr, 0x37C0
        hp[0x37C0 - 0x2000:0x37C2 - 0x2000] = b'\x00\x00'
        r = FetchRun('next', patch, list(regs), machine=nm)
        r.set_level(3)
        while not (r.R[PC] == 0 and r.R[SP] == 0x37C2):
            r.ops[r.mem[r.R[PC]]]()
            beam.n += 1
    tick = sym['build.tick'] - 0x2000
    keep = bytes(hp[tick:tick + 3])
    beam = nm.nr = Beam(nm.nr)
    call(sym['build'], beam)
    per = 1.3 * 311 / beam.n
    for broken in (False, True):
        hp[tick:tick + 3] = b'\x00\x00\x00' if broken else keep
        beam.n, beam.k = 0, 0.0
        call(sym['hlib_pace_open'], beam)
        beam.n, beam.k = 0, per
        call(sym['build'], beam)
        call(sym['hlib_pace_tick'], beam)
        lines = int(beam.n * per)
        got = struct.unpack_from('<H', hp, sym['v_pace'] + 2 - 0x2000)[0]
        if broken:
            out['negative control window without the build\'s tick %s' % ('caught' if got < lines - 300 else
                                                                         'passed!')] += 1
        else:
            out['window across its start line (%d of %d lines)' % (got, lines) +
                ('' if abs(got - lines) <= 2 else '!')] += 1
    hp[tick:tick + 3] = keep
    nm.nr = dict(nm.nr)

    # the HALT hook's interrupt taken at once (the original's HALT came before an interrupt the hooks ran past):
    # from a state at the loop's limiter call, the original's HALT + IM 1 interrupt + ROM routine back to the
    # loop, against the NEX with a large debt: the line interrupt armed three lines on at the limiter's entry, then
    # (the model's interrupt for it) every register but R and all RAM equal at the return; with no debt the line
    # interrupt stays off.
    call_at = lay['loop_halt_call']
    og = FetchRun('orig', patch, start_regs(snap), ram_banks=[list(bytes(snap.ram(-1))[b * 16384:(b + 1) * 16384])
                                                               for b in range(8)])
    og.ports.feed = []
    n = 0
    while og.R[PC] != call_at or n < 200000:
        if og.R[PC] == call_at and n >= 200000:
            break
        og.ops[og.mem[og.R[PC]]]()
        n += 1
        if og.R[TS] >= FRAME:
            og.R[TS] -= FRAME
            if og.R[IFF]:
                if og.mem[og.R[PC]] == 0x76:
                    og.R[PC] += 1
                og.sim.accept_interrupt(og.R, og.mem, 0)
    st_regs, st_ram = list(og.R), og.ram()
    # (a third case: no debt, but the next interrupt comes before this build's own EI: the original took it)
    for debt, want, line in ((0x4000, 'slip', 0), (0, 'halt', 0), (0, 'next', sym['INT_LINE'] - 1)):
        o2 = FetchRun('orig', patch, list(st_regs), ram_banks=[list(st_ram[b * 16384:(b + 1) * 16384]) for b in range(8)])
        o2.ports.feed = []
        while o2.mem[o2.R[PC]] != 0x76:
            o2.ops[o2.mem[o2.R[PC]]]()
        o2.R[PC] += 1
        o2.sim.accept_interrupt(o2.R, o2.mem, 0)
        while o2.R[PC] != call_at + 3:
            o2.ops[o2.mem[o2.R[PC]]]()
        nm2 = NextMachine(nex)
        ram2 = install_level(nm2, patch, 3, st_ram)
        load_ram(nm2, ram2, patch)
        nm2.mmu[1] = 21
        nm2.remap()
        struct.pack_into('<H', nm2.pages[21], sym['v_x'] - 0x2000, debt)
        nm2.nr[0x1E], nm2.nr[0x1F] = line >> 8, line & 255
        n2 = FetchRun('next', patch, list(st_regs), machine=nm2)
        n2.set_level(3)
        n2.ports.feed = []
        armed = None
        while n2.R[PC] != call_at + 3:
            if n2.R[PC] == lay['limiter'] and armed is None:
                armed = (nm2.nr.get(0x22, 0), nm2.nr.get(0x23, 0), nm2.nr.get(0x1F, 0))
            if n2.mem[n2.R[PC]] == 0x76:
                n2.R[PC] += 1
                n2.sim.accept_interrupt(n2.R, n2.mem, 0)
                continue
            n2.ops[n2.mem[n2.R[PC]]]()
        same = all(n2.R[i] == o2.R[i] for i in (A, F, B, C, D, E, H, L, IXH, IXL, IYH, IYL, SP, IFF, IM) +
                   tuple(range(16, 24)))
        sk = site_bytes(patch, 3)
        a2, b2 = n2.ram(), o2.ram()
        same = same and all(a2[k] == b2[k] for k in range(len(a2)) if k not in sk)
        at = (armed[2] + 3) % 311 if armed else None
        took = 'slip' if armed and armed[0] & 2 and armed[1] == at & 255 and armed[0] & 1 == at >> 8 else \
            'halt' if armed and armed[0] == 0 else '?'
        out['HALT hook (%s: line interrupt %s)' % (want, 'armed' if took == 'slip' else 'off') +
            ('' if same and took == ('halt' if want == 'halt' else 'slip') else '!')] += 1

    # the snapshot copy's CPU path (a core under 3.0: hlib_dma_init leaves the DMA alone)
    def old_core(m):
        m.nr[0x01] = 0x24
        m.pages[21][sym['hlib_dma_cap'] - 0x2000] = 0
    res = rzx_check(nex, patch, rzx12, 3, 400, mutate=old_core)
    ok = res['diff'] == 0 and res['px_bad'] == 0 and res['attr_bad'] == 0 and res['presents'] > 20 and \
        res['dma_copies'] == 0
    out['snapshot copy without DMA (%d presents)' % res['presents'] + ('' if ok else '!')] += 1

    # negative controls
    def r_off(m):
        m.pages[21][sym['plot_rd'] + 1 - 0x2000] = 15           # sub 16 -> sub 15
    def colour(m):
        m.pages[21][sym['kinds'] + 8 * 8 + 6 - 0x2000] = 14     # the player's index: bright white -> bright yellow
    def no_switch(m):
        at = sym['cop_src'] - 3 - 0x2000                          # ld hl,scenery+2 -> ld hl,0xD002
        m.pages[21][at + 1:at + 3] = b'\x02\xD0'
    def no_hole(m):                                               # text_hole: xor a; ld (v_hole),a; ret
        at = sym['text_hole'] - 0x2000
        m.pages[21][at:at + 5] = b'\xAF\x32' + struct.pack('<H', sym['v_hole']) + b'\xC9'
    for name, mut, key in (('R delta', r_off, 'diff'), ('player colour', colour, 'px_bad'),
                           ('attribute source', no_switch, 'attr_bad'), ('text under the sprites', no_hole, 'px_bad')):
        res = rzx_check(nex, patch, rzx12, 3, 400, mutate=mut)
        caught = res[key] > 0
        out['negative control %s %s' % (name, 'caught' if caught else 'passed!')] += 1
    return out


def unit2_main(argv):
    patch = T.build(argv[0], argv[1], argv[2])
    print(dict(unit2(patch, argv[2], argv[3])))


# ---------------------------------------------------------------------------------------------------------------
# The trainer with the clash fix off (TurricanPatch.trainer_pokes, plain_bank1): the .nxc's fix-off start with the
# trainer, each block served from the tape as ROM LD-BYTES loads it, against the plain start with the archive POKE
# written by the harness at each level's start. The routine (pl_p in the screen, plain_t and plain_t2 in the printer
# buffer) runs at no cost here (on hardware it adds well under a frame to a tape load, whose own time and R are the
# tape's), so the two run in lockstep: every frame's registers with R and all 128K RAM, the routine's bytes, bank 1
# and the JP operands it changes aside; at each block's start only the printer buffer (the ROM's bytes there equal),
# bank 1 and that block's stub operand may differ.
# ---------------------------------------------------------------------------------------------------------------
PLAIN_CODE = ((0x5B00, 0x5C00), (0x4082, 0x4097))      # the printer buffer, pl_p's place (PL_P_AT, PL_P_LEN)
PLAIN_ROM = (0x5B66, 0x5B88, 0x5B89, 0x5B8A)            # the 128K ROM 1's interrupt reads and writes these
DIGITS = {'lives': (0x5DC1, 2), 'specials': (0x5DC3, 2), 'time': (0x5DC5, 3)}


def _plain_code(pc):
    return any(lo <= pc < hi for lo, hi in PLAIN_CODE)


class PlainRun:
    """The original on SkoolKit's 128K machine from (registers, 8-bank RAM), LD-BYTES served by flag. free: the
    printer buffer's code takes no time and no R. cheat: the archive POKE at each level's start. new_game: the main
    block's new game loads that flag (a harness POKE, as start_flag builds). loaded: the block that starts next."""

    def __init__(self, patch, regs, ram, held, free=False, cheat=False, new_game=None, loaded=None):
        banks = [list(ram[b * 16384:(b + 1) * 16384]) for b in range(8)]
        self.run = Run('orig', patch.blocks, list(regs), ram_banks=banks, patch=patch, held=held)
        self.run.loaded = loaded
        self.patch, self.free, self.cheat, self.new_game = patch, free, cheat, new_game
        self.events, self.installs = [], []
        self.sym = patch.sym

    def step_frame(self, frame):
        run, patch = self.run, self.patch
        R, mem, ops = run.R, run.mem, run.ops
        run.frame_no = frame
        while R[TS] < FRAME:
            pc = R[PC]
            if pc == 0x0556:
                run._serve()
                continue
            if run.loaded is not None and pc == patch.levels[run.loaded][1]:
                self.at_start(run.loaded, frame)
                run.loaded = None
            if _plain_code(pc):
                if not self.free:
                    raise RuntimeError('Turrican II: the plain original ran code at %04X' % pc)
                if pc == self.sym['plain_t']:
                    ent = mem[self.sym['b1_ent']] | mem[self.sym['b1_ent'] + 1] << 8
                    self.installs.append((frame, (ent - self.sym['b1_tab']) // 8))
                t, r = R[TS], R[RR]
                ops[mem[pc]]()
                R[TS], R[RR] = t, r
                continue
            ops[mem[pc]]()
        R[TS] -= FRAME
        if R[IFF]:
            if mem[R[PC]] == 0x76:
                R[PC] = (R[PC] + 1) & 0xFFFF
            run.sim.accept_interrupt(R, mem, 0)

    def at_start(self, flag, frame):
        mem, patch = self.run.mem, self.patch
        lay = patch.levels[flag][2]
        if flag == 1 and self.new_game:
            for a in T.find(patch.levels[1][0], T.NEW_GAME):
                mem[a + 1] = self.new_game
        if self.cheat and flag > 1:
            mem[lay['counter']] = 0
        ok = None
        if self.free:
            stb = T.stub_template(patch.levels[flag][0]) + 19
            ok = bool(self.installs) and self.installs[-1][1] == flag and \
                mem[stb] | mem[stb + 1] << 8 == self.sym['plain_t2'] and (flag == 1 or mem[lay['counter']] == 0)
        self.events.append((frame, flag, ok, self.digits()))

    def digits(self):
        mem = self.run.mem
        return {k: ''.join(str(mem[a + i]) for i in range(n)) for k, (a, n) in DIGITS.items()}

    def ram(self):
        return self.run.ram()


def plain_allowed(patch, flag=None):
    """RAM offsets the fix-off trainer may change: the printer buffer (not the ROM's bytes there) and bank 1; with
    flag None (any frame) also every block's stub operand, the stub copy's (0x4014), the unpacker's target copy, the
    block's own (BLOCK_JP) and pl_p's place; at a block's start only that block's stub operand besides."""
    out = {bank_addr(a) for a in range(0x5B00, 0x5C00) if a not in PLAIN_ROM} | set(range(16384, 32768))
    for f in (range(1, 13) if flag is None else [flag]):
        a = T.stub_template(patch.levels[f][0]) + 19
        out |= {bank_addr(a), bank_addr(a + 1)}
    if flag is None:
        out |= {bank_addr(a) for a in [0x4014, 0x4015, T.HANDOVER + 1, T.HANDOVER + 2, T.HANDOVER_SRC + 1,
                                       T.HANDOVER_SRC + 2] + list(range(0x4082, 0x4097))}
    return out


def _masked(ram, offs):
    out = bytearray(ram)
    for k in offs:
        out[k] = 0
    return out


def plain_lockstep(patch, cand, ref, frames, keys, ctrl=None):
    """Step cand (free) and ref (cheat) frame by frame with the same keys; ctrl (the plain original, no cheat) only
    for its digits. -> dict of counters."""
    sched = simrun.parse_keys(keys)
    held = cand.run.held
    anyf = plain_allowed(patch)
    res = {'frames': 0, 'equal': 0, 'bad': 0, 'first_bad': None, 'examples': []}
    for f in range(frames):
        held[0] = simrun.held_at(sched, f)
        for m in (cand, ref) + ((ctrl,) if ctrl else ()):
            m.run.held[0] = held[0]
            m.step_frame(f)
        a, b = cand.run.R, ref.run.R
        bad = [('reg', i, a[i], b[i]) for i in list(range(24)) + [PC, IFF, IM] if a[i] != b[i]]
        ra, rb = cand.ram(), ref.ram()
        if _masked(ra, anyf) != _masked(rb, anyf):
            bad += [('ram', k, ra[k], rb[k]) for k in range(len(ra)) if ra[k] != rb[k] and k not in anyf]
        n = len(cand.events)
        if n and len(ref.events) == n and cand.events[-1][0] == f:     # a block started this frame: strict
            allowed = plain_allowed(patch, cand.events[-1][1])
            bad += [('start ram', k, ra[k], rb[k]) for k in range(len(ra)) if ra[k] != rb[k] and k not in allowed]
            res['strict'] = res.get('strict', 0) + 1
        if bad:
            res['bad'] += 1
            res['first_bad'] = f if res['first_bad'] is None else res['first_bad']
            if len(res['examples']) < 8:
                res['examples'].append((f, '%04X' % b[PC], bad[:6]))
        else:
            res['equal'] += 1
        res['frames'] = f + 1
    res['cand_events'], res['ref_events'] = cand.events, ref.events
    res['installs'] = cand.installs
    res['loads'] = [x for x in cand.run.log]
    res['ref_loads'] = [x for x in ref.run.log]
    res['digits_end'] = {'trainer': cand.digits(), 'archive poke': ref.digits()}
    if ctrl:
        res['digits_end']['no cheat'] = ctrl.digits()
        res['ctrl_events'] = ctrl.events
    return res


def plain_new_game(patch, off_z80, plain_z80, flag, frames, keys):
    """From the fix-off start (the trainer's .z80 and the plain one), a new game at `flag` (2: as the game)."""
    import tempfile
    import os
    from skoolkit.snapshot import Snapshot
    out = []
    for data in (off_z80, plain_z80):
        fd, tmp = tempfile.mkstemp(suffix='.z80')
        os.write(fd, data)
        os.close(fd)
        try:
            s = Snapshot.get(tmp)
        finally:
            os.unlink(tmp)
        regs = start_regs(s)
        regs[TS] = 0
        out.append((regs, bytes(s.ram(-1))))
    held = [set()]
    ng = None if flag == 2 else flag
    cand = PlainRun(patch, *out[0], held, free=True, new_game=ng, loaded=1)
    ref = PlainRun(patch, *out[1], [set()], cheat=True, new_game=ng, loaded=1)
    ctrl = PlainRun(patch, *out[1], [set()], new_game=ng, loaded=1)
    if out[0][0] != out[1][0]:
        raise ValueError('the fix-off starts differ in their registers')
    return plain_lockstep(patch, cand, ref, frames, keys, ctrl)


def plain_transition(patch, end, flag, frames, keys, mutate=None):
    """From a level recording's end (LD-BYTES waiting for the next block; end = a .z80 or (registers at the stub's
    CALL 0x0556, 8-bank RAM); the level `flag` with the trainer already in it): the next load through plain_t2 and
    plain_t against the archive POKE written by the harness. mutate(cand RAM): a negative control's change."""
    if isinstance(end, tuple):
        regs, ram = list(end[0]), bytearray(end[1])
    else:
        from skoolkit.snapshot import Snapshot
        snap = Snapshot.get(str(end))
        ram = bytearray(snap.ram(-1))
        try:
            regs, _ = ldbytes_entry(start_regs(snap), ram)
        except ValueError:
            regs, ram = _plain_until(snap, (0x0556,))
            ram = bytearray(ram)
    regs[TS] = 0
    lay = patch.levels[flag][2]
    ram[bank_addr(lay['counter'])] = 0                 # the trainer as installed in this level, both runs
    mine = bytearray(ram)
    sym, h = patch.sym, patch.hooks
    bank1 = bytearray(patch.plain_bank1())             # as left by the last handover: pl_p swapped back into bank 1
    p = bytes.fromhex(h['pl_p'])
    bank1[sym['b1_p'] - 0xC000:sym['b1_p'] - 0xC000 + len(p)] = p
    mine[16384:32768] = bank1
    for name, at in (('pl_t', 'plain_t'), ('pl_t2', 'plain_t2')):
        code = bytes.fromhex(h[name])
        mine[bank_addr(sym[at]):bank_addr(sym[at]) + len(code)] = code
    stb = T.stub_template(patch.levels[flag][0]) + 19
    if mine[bank_addr(0x4013)] != 0xC3 or mine[bank_addr(0x4014)] | mine[bank_addr(0x4015)] << 8 != T.LOAD:
        raise ValueError('the recording end has no stub at 0x4001')
    for a in (stb, 0x4014):                            # this level's stub and the copy made before the load
        mine[bank_addr(a)], mine[bank_addr(a + 1)] = sym['plain_t2'] & 0xFF, sym['plain_t2'] >> 8
    if mutate is not None:
        mutate(mine)
    cand = PlainRun(patch, regs, mine, [set()], free=True)
    ref = PlainRun(patch, regs, ram, [set()], cheat=True)
    return plain_lockstep(patch, cand, ref, frames, keys)


def plain_negative(patch, flag, nxt):
    """The negative control's change: the table entry of the next block (nxt) names its counter one byte on."""
    def mutate(ram):
        k = 16384 + patch.sym['b1_tab'] - 0xC000 + 8 * nxt
        a = (ram[k] | ram[k + 1] << 8) + 1
        ram[k], ram[k + 1] = a & 0xFF, a >> 8
    return mutate


def plain_main(argv):
    """plain START TZX OUT.json new FLAG FRAMES KEYS | trans|neg END.z80 FLAG FRAMES KEYS"""
    import json
    import tempfile
    from pathlib import Path
    from . import nxc
    start, tzx, out, kind = argv[:4]
    with tempfile.TemporaryDirectory() as d:
        info = {'publisher': 'check', 'version': 'check'}
        path, sel, _ = T.package(start, tzx, d, info)
        f, raw = Path(path).read_bytes(), Path(tzx).read_bytes()
        patch = T.TurricanPatch(tzx, ())
        off, plain = nxc.original_with_pokes(f, raw, [1]), nxc.original_with_pokes(f, raw, [])
    if kind == 'new':
        res = plain_new_game(patch, off, plain, int(argv[4]), int(argv[5]), argv[6])
    else:
        neg = plain_negative(patch, int(argv[5]), int(argv[5]) + 1) if kind == 'neg' else None
        res = plain_transition(patch, argv[4], int(argv[5]), int(argv[6]), argv[7], neg)
    res['selections'] = sel
    json.dump(res, open(out, 'w'), default=str)
    print(json.dumps({k: v for k, v in res.items() if k not in ('examples',)}, default=str))
    for e in res['examples']:
        print('example', e)


# ---------------------------------------------------------------------------------------------------------------
# The verify recipe's jobs (turrican_2.auto runs them in a process pool): the scripted route (Kempston, a new game,
# time out with the time POKEd low, continue, game over with the lives POKEd to 0, the title and a second game) and
# the fix-off trainer's play inputs.
# ---------------------------------------------------------------------------------------------------------------
# ---------------------------------------------------------------------------------------------------------------
# No tape messages (1.1, games/turrican_2.md "Round 7"): the default build against 1.0's from one state
# ---------------------------------------------------------------------------------------------------------------
def notape_points(patch):
    """{flag: (sync PC, {message site PCs})}. The sync point is where play goes on in both builds after a block's
    start (a level: the return of its STOP TAPE call; the main block: past its STOP TAPE message and fade); a message
    site is where 1.0 starts a message the default build skips."""
    out = {}
    for flag, (mem, target, lay) in patch.levels.items():
        sites = T.notape_sites(mem, flag, target)
        stop = [a for a, n, o, w in sites if w == 'stop'][0]
        if flag == 1:
            out[flag] = (stop + 18, {a for a, n, o, w in sites})
        else:
            calls = T.find(mem, 'CD %02X %02X' % (stop & 255, stop >> 8))
            if len(calls) != 1:
                raise ValueError('Turrican II %s: STOP TAPE calls %s' % (lay['name'], calls))
            out[flag] = (calls[0] + 3, {a for a, n, o, w in sites})
    return out


def notape_offsets(flag, levels):
    """The no-tape-messages bytes of block `flag` as RAM offsets (both builds hold that block's code)."""
    mem, target, lay = levels[flag]
    return {bank_addr(a + k) for a, new, old, w in T.notape_sites(mem, flag, target) for k in range(len(new))}


class _NtSide:
    """One build in notape_check: its Next machine and Run, its frame count and the shift to 1.0's frames."""

    def __init__(self, nex, patch, regs, ram, flag):
        nm = NextMachine(nex)
        if regs is None:
            regs = list(nm.boot_regs)
            regs[TS] = 0
        else:
            ram = install_level(nm, patch, flag, ram)
            load_ram(nm, ram, patch)
            nm.mmu[1] = 21
            nm.remap()
        self.nm, self.held = nm, [set()]
        self.run = Run('next', patch.blocks, list(regs), machine=nm, patch=patch, held=self.held)
        if flag:
            self.run.cur = flag
            self.run.set_level(flag)
        self.f, self.shift, self.mid, self.installs, self.need = 0, 0, False, 0, False
        self.messages, self.last_sync = [], 0

    def step(self, sync, msgs, sched, plan):
        """One frame, or up to the sync point of a block just installed. -> 'sync' or None (the frame done)."""
        run = self.run
        if not self.mid:
            self.held[0] = simrun.held_at(sched, self.f + self.shift)
            for a, v in plan.get(self.f + self.shift, []):
                run.mem[a] = v
        while True:
            try:
                run.step_frame(self.f)
                self.f += 1
                self.mid = False
                return None
            except Watch as w:
                self.mid = True
                n = sum(1 for e in run.log if e[0] == 'install')
                if n > self.installs:
                    self.installs, self.need = n, True
                if self.need and w.pc == sync.get(run.cur):
                    self.need = False
                    return 'sync'
                if w.pc in msgs.get(run.cur, ()):
                    self.messages.append((self.f, run.cur, w.pc))


def notape_ok(r):
    """A notape_check result passes: every divergence at a message 1.0 shows, every sync followed by lockstep with no
    register left different, every present's picture equal. -> (ok, counts)"""
    trs = r['transitions']
    ok = bool(trs) and all(d['at_message'] for d in r['diverged']) and r['present_bad'] == 0 and \
        all(t['lock'] > 0 and not [x for x in (t['left'] or []) if not isinstance(x, (tuple, list))] for t in trs)
    return ok, dict(changes=len(trs), skipped=sum(t['skipped'] for t in trs), lock=r['lock_frames'],
                    presents=r['presents'], left=sum(len(t['left'] or []) for t in trs))


def _nt_diff(a, b, skip):
    """Registers and 128K RAM offsets that differ between two _NtSide runs (offsets in skip left out)."""
    bad = [k for k in (A, F, B, C, D, E, H, L, IXH, IXL, IYH, IYL, SP, I, RR, IFF, IM, PC, TS) + tuple(range(16, 24))
           if a.run.R[k] != b.run.R[k]]
    ra, rb = a.nm.ram(), b.nm.ram()
    if ra != rb:
        bad += [('ram', k) for k in range(len(ra)) if ra[k] != rb[k] and k not in skip]
    return bad


NT_ROM_COUNTS = ((0x5B88, 0x5B8B), (0x5C78, 0x5C7B))   # the 128K ROM 1's keypad scan state and FRAMES: its
                                                        # interrupt routine counts them (no level reads them)


def _nt_align(ma, mb, sym):
    """The time-kept state of A copied to B at a sync point: the hooks' own (the draw and sprite lists, the
    variables and the hooks' stack, the NextREGs, the sprite hardware) and the ROM interrupt's counts (NT_ROM_COUNTS):
    both followed 1.0's messages, which B skipped."""
    import copy
    lo = sym['dlist'] - 0x2000
    mb.pages[21][lo:0x1800] = ma.pages[21][lo:0x1800]
    mb.nr = dict(ma.nr)
    mb.spr = copy.deepcopy(ma.spr)
    for x, y in NT_ROM_COUNTS:
        for a in range(x, y):
            k = bank_addr(a)
            mb.pages[k >> 13][k & 0x1FFF] = ma.pages[k >> 13][k & 0x1FFF]


def notape_check(nex_a, patch_a, nex_b, patch_b, frames, keys='', pokes='', z80=None, flag=None, init=None):
    """1.0's build (A) and the default build (B, no tape messages) from one state: the boot (z80 None) or a level's
    state from a .z80 or init = (registers, 8-bank RAM) (`flag`'s code unpacked: install_level for each build; a
    recording's state shortly before its START TAPE, NT_PRE). Both take the same input: B's key and
    poke frames are A's, moved by the frames it skipped. In lockstep (every frame end: all registers, all 128K but
    the current block's no-tape bytes, every present's picture) up to a message B skips; then each runs to the
    block's next sync point, where the two states are compared and listed; B's R and its place in the frame are then
    set to A's (a test-only alignment: the skipped frames move the beam and R) and the lockstep goes on, where only
    what the sync left may still differ, each until it is equal (a new difference ends the lockstep).
    -> dict: transitions (block, frames, skipped, the differences at the sync, those still left), lockstep counts,
    divergences (each should be at a message 1.0 shows), 1.0's message starts, both builds' loads. The alignment
    also copies the hooks' state (_nt_align): it is the hooks' timing, and the lockstep then shows the game's."""
    from skoolkit.snapshot import Snapshot
    regs, ram = init if init is not None else (None, None)
    if z80 is not None:
        snap = Snapshot.get(str(z80))
        regs, ram = start_regs(snap), bytes(snap.ram(-1))
    pts = notape_points(patch_a)
    sync = {f: v[0] for f, v in pts.items()}
    msgs = {f: v[1] for f, v in pts.items()}
    sa, sb = _NtSide(nex_a, patch_a, regs, ram, flag), _NtSide(nex_b, patch_b, regs, ram, flag)
    sa.run.watch = frozenset(sync.values()) | frozenset(a for v in msgs.values() for a in v)
    sb.run.watch = frozenset(sync.values())
    sched = simrun.parse_keys(keys)
    plan = {}
    for part in pokes.split(';'):
        if part.strip():
            fr, kv = part.split(':', 1)
            plan[int(fr)] = [(int(x, 0), int(v, 0)) for x, v in (y.split('=') for y in kv.split(','))]
    res = dict(lock_frames=0, presents=0, present_bad=0, transitions=[], diverged=[], loads_a=[], loads_b=[])
    lock, at_a, at_b, left, tr = True, False, False, set(), None
    while sa.f < frames:
        if lock:
            np_a, np_b = len(sa.run.presents), len(sb.run.presents)
            ra = sa.step(sync, msgs, sched, plan)
            rb = sb.step(sync, msgs, sched, plan)
            if ra is None and rb is None:
                bad = set(_nt_diff(sa, sb, notape_offsets(sa.run.cur, patch_a.levels)))
                pa, pb = sa.run.presents[np_a:], sb.run.presents[np_b:]
                if not bad - left and len(pa) == len(pb):     # only what the last sync left, going away
                    left &= bad
                    res['lock_frames'] += 1
                    res['presents'] += len(pa)
                    res['present_bad'] += sum(1 for x, y in zip(pa, pb) if x[:2] != y[:2])
                    if tr is not None:
                        tr['lock'] += 1
                        tr['left'] = sorted(left, key=str)
                    continue
                new = sorted(bad - left, key=str)
                last = sa.messages[-1][0] if sa.messages else None
                res['diverged'].append(dict(frame_a=sa.f, frame_b=sb.f, at_message=last in (sa.f - 1, sa.f),
                                            new=len(new), first=new[:6]))
                lock, tr = False, None
                continue
            at_a, at_b, lock = ra == 'sync', rb == 'sync', False
            if not (at_a and at_b):
                res['diverged'].append(dict(frame_a=sa.f, frame_b=sb.f, new=0, first=['sync A' if at_a else 'sync B'],
                                            at_message=bool(sa.messages and sa.messages[-1][0] >= sa.f - 1)))
        else:
            while not at_a and sa.f < frames:
                at_a = sa.step(sync, msgs, sched, plan) == 'sync'
            while not at_b and sb.f < frames + 5000:
                at_b = sb.step(sync, msgs, sched, plan) == 'sync'
            if not (at_a and at_b):
                break
            if sa.run.cur != sb.run.cur:
                raise RuntimeError('notape_check: the two builds reached different blocks')
            bad = _nt_diff(sa, sb, notape_offsets(sa.run.cur, patch_a.levels))
            na, nb = sa.f - sa.last_sync, sb.f - sb.last_sync
            tr = dict(block=T.LEVELS[sa.run.cur], frame_a=sa.f, frame_b=sb.f, frames_a=na, frames_b=nb,
                      skipped=na - nb, diff=bad, lock=0, left=None)
            res['transitions'].append(tr)
            sb.run.R[RR], sb.run.R[TS] = sa.run.R[RR], sa.run.R[TS]
            _nt_align(sa.nm, sb.nm, patch_a.sym)
            left = set(bad) - {RR, TS}
            sb.shift = sa.f - sb.f
            sa.last_sync, sb.last_sync = sa.f, sb.f
            lock, at_a, at_b = True, False, False
    res['messages_a'] = sa.messages
    res['loads_a'] = [e for e in sa.run.log if e[0] == 'load']
    res['loads_b'] = [e for e in sb.run.log if e[0] == 'load']
    res['frames_a'], res['frames_b'] = sa.f, sb.f
    return res


# ---------------------------------------------------------------------------------------------------------------
# Steady speed (1.1): the game's own work per update unchanged
# ---------------------------------------------------------------------------------------------------------------
STEADY_START = '450-456:3;1100-1106:SPACE'      # Kempston, then a new game (test builds: it loads the level first)
STEADY_MOVES = (('K:RIGHT',), ('K:LEFT',), ('K:RIGHT', 'K:UP'), ('K:UP',), ('K:RIGHT',), ('K:DOWN',))


def steady_keys(k, seed):
    """The keys held for update k of a run: a hold of 6 to 30 updates, a move and fire half the time (seeded)."""
    import random
    rnd, u = random.Random(seed), 0
    while True:
        n = rnd.randint(6, 30)
        keys = set(rnd.choice(STEADY_MOVES)) | ({'K:FIRE'} if rnd.random() < 0.5 else set())
        if k < u + n:
            return keys
        u += n


def steady_check(nex_a, patch_a, nex_b, patch_b, flag, updates, seed=1):
    """The default build (A) and the same with Steady speed (B), test builds whose new game loads level `flag` first
    (the trainer on: no game over), from the boot: the menu keys by frame (STEADY_START, the same frames in both: Steady speed changes nothing
    before a level), then in play the same keys for the same update (steady_keys). At each arrival at the level's
    update loop copier call (one an update) all registers but R and T and all 128K but the ROM interrupt's counts
    (NT_ROM_COUNTS: B takes no interrupt in play) and the stack below SP are compared, and every present's picture;
    then B's R is set to A's (A's HALT counts R through its wait). -> dict: updates compared, those equal, frames
    each build took, examples."""
    lay = patch_a.levels[flag][2]
    site = lay['copier_call']
    sides = [_NtSide(nex_a, patch_a, None, None, None), _NtSide(nex_b, patch_b, None, None, None)]
    for sd in sides:
        sd.run.watch = frozenset([site])
    sched = simrun.parse_keys(STEADY_START)
    skip = {bank_addr(a) for x, y in NT_ROM_COUNTS for a in range(x, y)}
    res = dict(updates=0, equal=0, present_bad=0, examples=[], frames=[0, 0])
    marks = [0, 0]

    def to_sync(sd, k):
        limit = sd.f + 3000                     # a death or a message takes a few hundred frames; a stall ends it
        while sd.f < limit:
            if not sd.mid:
                sd.held[0] = simrun.held_at(sched, sd.f) if k is None else steady_keys(k, seed)
            while True:
                try:
                    sd.run.step_frame(sd.f)
                    sd.f += 1
                    sd.mid = False
                    break
                except Watch:
                    sd.mid = True
                    if sd.run.cur == flag:
                        return True
        return False

    for k in [None] + list(range(updates)):
        np = [len(sd.run.presents) for sd in sides]
        if not all(to_sync(sd, k) for sd in sides):
            break
        if k is None:
            marks = [sd.f for sd in sides]
            continue
        a, b = sides
        sp = a.run.R[SP]
        below = {bank_addr(x) for x in range(max(0x5C00, sp - 96), sp)} if 0x5C00 <= sp <= 0x5E00 else set()
        bad = [x for x in _nt_diff(a, b, skip | below) if x not in (RR, TS)]
        pa, pb = a.run.presents[np[0]:], b.run.presents[np[1]:]
        res['updates'] += 1
        if len(pa) != len(pb) or any(x[:2] != y[:2] for x, y in zip(pa, pb)):
            res['present_bad'] += 1
        if bad:
            if len(res['examples']) < 8:
                res['examples'].append((k, bad[:8]))
        else:
            res['equal'] += 1
        b.run.R[RR] = a.run.R[RR]
    res['frames'] = [sd.f - m for sd, m in zip(sides, marks)]
    return res


# Each level recording's frame two before its START TAPE message (the message routine's string variable names that
# string at the next-but-one frame; one before in 4.2 and 5.1, whose level ends on the player's last input): the
# no-tape check's start (run folder tmp/r7/probes/prestart.py).
NT_PRE = {'1.1': 14239, '1.2': 17168, '2.1': 16719, '2.2': 13915, '3.1': 16267, '3.2': 6241, '3.3': 10665,
          '4.1': 28151, '4.2': 19477, '5.1': 26144, '5.2': 9372}
NT_FRAMES = 1800                    # a level change and over 1,000 frames of lockstep after it
STEADY_UPDATES = 600                # updates compared a level (steady_check)
ROUTE_FRAMES = 9800
ROUTE_KEYS = ('450-456:3;1100-1106:SPACE;1600-2150:K:RIGHT;1650-1660:K:FIRE;1700-1710:K:FIRE;1800-1830:K:FIRE;'
              '1900-1960:K:FIRE+K:RIGHT;3600-3608:K:LEFT;3700-3708:K:FIRE;4300-4700:K:RIGHT;4400-4420:K:FIRE+K:UP;'
              '6800-6806:SPACE;7400-7800:K:RIGHT;7500-7520:K:FIRE;8700-8708:K:FIRE')
ROUTE_POKES = ('2200:0x5DC1=0,0x5DC2=1,0x5DC5=0,0x5DC6=0,0x5DC7=3;3000:0x5DC5=0,0x5DC6=0,0x5DC7=3;'
               '4800:0x5DC1=0,0x5DC2=0,0x5DC5=0,0x5DC6=0,0x5DC7=3;7900:0x5DC1=0,0x5DC2=0,0x5DC5=0,0x5DC6=0,0x5DC7=3')
PLAIN_NEW = (3600, '450-456:3;1100-1106:SPACE;1600-2400:K:RIGHT;1650-1660:K:FIRE;1800-1830:K:FIRE;2400-2500:K:LEFT;'
                   '2500-3600:K:RIGHT;2600-2620:K:FIRE+K:UP;3000-3040:K:FIRE')
PLAIN_NEXT = (1600, '100-900:K:RIGHT;150-160:K:FIRE;300-330:K:FIRE;900-1000:K:LEFT;1000-1600:K:RIGHT;'
                    '1100-1120:K:FIRE+K:UP')


def run_job(spec):
    """One verify job in a worker process. -> (spec's name, result dict)."""
    kind, name = spec[:2]
    if kind == 'rzx':
        patch, nex, rzx, flag, frames = spec[2:]
        res = rzx_check(nex, patch, rzx, flag, frames, keep=NT_PRE.get(T.LEVELS[flag]))
        res.pop('pics', None)
    elif kind == 'steady':                     # test builds whose new game loads the level first, trainer on
        import tempfile
        z80, tzx, flag, n = spec[2:]
        with tempfile.TemporaryDirectory(prefix='turrican2-steady-') as d:
            a, b = d + '/default.nex', d + '/steady.nex'
            pa = T.build(z80, tzx, a, options=1, start_flag=flag, notape=True)
            pb = T.build(z80, tzx, b, options=1, start_flag=flag, notape=True, steady=True)
            res = steady_check(a, pa, b, pb, flag, n)
    elif kind == 'notape':
        patch, nex, patch_b, nex_b, init, flag = spec[2:]
        if init is None:
            res = notape_check(nex, patch, nex_b, patch_b, ROUTE_FRAMES, ROUTE_KEYS, ROUTE_POKES)
        else:
            res = notape_check(nex, patch, nex_b, patch_b, NT_FRAMES, init=init, flag=flag)
    elif kind == 'route':
        patch, nex = spec[2:]
        res = route(nex, patch, ROUTE_FRAMES, ROUTE_KEYS, ROUTE_POKES, say=lambda *x: None)
    elif kind == 'unit2':
        patch, nex, rzx = spec[2:]
        res = {'unit2': dict(unit2(patch, nex, rzx))}
    elif kind == 'rom':
        from . import nextboot
        nexes, rzx, stop, start, known = spec[2:]
        res = {'report': nextboot.rom_paths(nexes, [rzx], stop=stop, z80=start, known=known)}
    elif kind == 'plain new':
        patch, off, plain, flag = spec[2:]
        res = plain_new_game(patch, off, plain, flag, *PLAIN_NEW)
    else:                                       # 'plain next'
        patch, end, flag = spec[2:]
        res = plain_transition(patch, end, flag, *PLAIN_NEXT)
    return name, res

if __name__ == '__main__':
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == 'chain':
        chain_main(sys.argv[2:])
    elif len(sys.argv) > 1 and sys.argv[1] == 'unit2':
        unit2_main(sys.argv[2:])
    elif len(sys.argv) > 1 and sys.argv[1] == 'rzx':
        rzx_main(sys.argv[2:])
    elif len(sys.argv) > 1 and sys.argv[1] == 'plain':
        plain_main(sys.argv[2:])
    elif len(sys.argv) > 1 and sys.argv[1] == 'unit':
        _p = T.build(sys.argv[2], sys.argv[3], sys.argv[4])
        print('boot', boot_check(sys.argv[4], sys.argv[2], _p)[:10] or 'PASS')
        print(dict(unit_tests(_p, sys.argv[4])))
    else:
        main()
