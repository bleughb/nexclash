"""One analysis pass over an RZX for a TID-engine profile (Python simulator, memory hooks)."""
import collections
import skoolkit.rzxplay as rzxplay
from skoolkit.simulator import Simulator
from skoolkit.snapshot import Snapshot

G = list.__getitem__


def classify(mem, pc):
    """How a screen write at pc combines with the old byte: ('xor',), ('keep', mask) or ('over',)."""
    op = G(mem, pc)
    if op == 0x77:
        prev = G(mem, (pc - 1) & 0xFFFF)
        if prev == 0xAE:
            return ('xor',)
        if 0x80 <= prev <= 0x87 or 0xB0 <= prev <= 0xB7:
            for a in range(pc - 24, pc - 2):
                if G(mem, a & 0xFFFF) == 0x7E and G(mem, (a + 1) & 0xFFFF) == 0xE6:
                    return ('keep', G(mem, (a + 2) & 0xFFFF))
    return ('over',)


def apply_write(P, a, old, v, cls):
    i = a - 0x4000
    if cls[0] == 'xor':
        P[i] ^= (v ^ old)
    elif cls[0] == 'keep':
        P[i] = (P[i] & cls[1]) | (v & ~cls[1] & 0xFF)
    else:
        P[i] = v


class _State:
    pass


def analyse(prof, rzx_path, z80_sp, stop=None, progress=None):
    """prof=None: access scan only (free memory, ROM use, stack low-water). A 128K recording (SkoolKit's paged memory)
    gets the access scan: 'rd' / 'wr' as the CPU addressed them (0xC000- whatever bank was paged) and 'rd128' / 'wr128'
    by physical place (0x0000-0x3FFF ROM, then bank n at 0x4000 + n * 0x4000). The TID profile analysis (a flat
    48K screen model) stays 48K: a profile with a 128K recording is refused."""
    from .machine import refuse_128k_rzx
    from .rzx import read_segments
    segs = read_segments(rzx_path)
    is128 = bool(segs) and len(segs[0][0].ram(-1)) > 49152
    if prof and is128:
        refuse_128k_rzx(rzx_path, 'analyse with a TID profile (a flat 48K screen model)')
    if prof:
        P0, E0 = prof['plotter'], prof['eraser']
        player = (P0, E0 + 53)
        events = {prof['plot_site']: 'plot', E0: 'erase', prof['wipe']: 'wipe', prof['isr_hide_call']: 'isr'}
        if prof.get('box'):
            events[prof['box']] = 'box'
        pt = prof['pixel_test']
        PT = {pt + 8: 0xF0, pt + 13: 0x0F}
        sites = set()
        for k in ('plot_site', 'eraser', 'wipe', 'isr_hide_call', 'box'):
            if prof.get(k):
                sites.update(range(prof[k], prof[k] + 4))
        sites.update(prof['plotter_writes'] + prof['eraser_writes'])
    else:
        P0 = E0 = -1
        player = (-1, -1)
        events, PT, sites = {}, {}, set()
    st = _State()
    st.P = None; st.drawn = False; st.synced = False
    c = collections.Counter(); diffw = collections.Counter(); diffr = collections.Counter()
    RD = bytearray(65536); WR = bytearray(65536); ccache = {}
    RD128 = bytearray(0x24000); WR128 = bytearray(0x24000); RBW128 = bytearray(0x24000)   # RBW: read before any write
    REG = [None]

    def phys(m, a):                 # 128K: where address a is now (ROM, or bank n at 0x4000 + n * 0x4000)
        if a < 0x4000:
            return a
        if a < 0x8000:
            return 0x18000 + a - 0x4000             # bank 5
        if a < 0xC000:
            return 0xC000 + a - 0x8000              # bank 2
        return 0x4000 + (m.o7ffd & 7) * 0x4000 + a - 0xC000

    class Mem(list):
        def __getitem__(s, a):
            R = REG[0]
            if type(a) is int and R is not None:
                RD[a] = 1
                pc = R[24]
                if a == pc and a in events:
                    k = events[a]
                    if st.synced:
                        c[(k, 'drawn' if st.drawn else 'not drawn')] += 1
                    if k == 'wipe':
                        st.drawn = False
                        st.synced = True
                        st.P = [G(s, x) for x in range(0x4000, 0x5800)]
                elif prof and st.synced and 0x4000 <= a < 0x5800 and not (player[0] <= pc < player[1]):
                    if pc in PT and a != pc:
                        m = PT[pc]
                        c['pixel tests'] += 1
                        if bool(G(s, a) & m) != bool(st.P[a - 0x4000] & m):
                            c['PIXEL TESTS THAT DEPEND ON THE PLAYER'] += 1
                    elif G(s, a) != st.P[a - 0x4000] and a != pc:
                        diffr[pc] += 1
            return G(s, a)

        def __setitem__(s, a, v):
            R = REG[0]
            if R is not None and type(a) is int:
                WR[a] = 1
                if a in sites:
                    c['WRITES TO PATCH SITES'] += 1
                if prof and 0x4000 <= a < 0x5800 and st.synced:
                    pc = R[24]
                    if player[0] <= pc < E0:
                        st.drawn = True
                    elif E0 <= pc < player[1]:
                        st.drawn = False
                    else:
                        old = G(s, a)
                        key = (pc, G(s, (pc - 1) & 0xFFFF))
                        cls = ccache.get(key) or ccache.setdefault(key, classify(s, pc))
                        if st.P[a - 0x4000] != old:
                            diffw[(pc, cls[0])] += 1
                        apply_write(st.P, a, old, v, cls)
            list.__setitem__(s, a, v)

    from skoolkit.pagingtracer import Memory as Paged

    class S(Simulator):
        def __init__(self, memory, registers=None, state=None, config=None):
            if isinstance(memory, Paged):           # 128K: track accesses on SkoolKit's own paged memory
                base = type(memory)

                class PM(base):
                    def __getitem__(s, a):
                        if type(a) is int and REG[0] is not None:
                            RD[a] = 1
                            p = phys(s, a)
                            RD128[p] = 1
                            if not WR128[p]:
                                RBW128[p] = 1
                        return base.__getitem__(s, a)

                    def __setitem__(s, a, v):
                        if type(a) is int and REG[0] is not None:
                            WR[a] = 1
                            WR128[phys(s, a)] = 1
                        base.__setitem__(s, a, v)
                memory.__class__ = PM
                super().__init__(memory, registers, state, config)
            else:
                super().__init__(Mem(memory), registers, state, config)
            REG[0] = self.registers
            st.synced = False
            st.drawn = False

    old = rzxplay.Simulator, rzxplay.CSimulator        # put back after the replay: a later replay in this process
    rzxplay.Simulator = S                                # (rzx.trace, simrun's frame-only path) wants SkoolKit's own
    rzxplay.CSimulator = None
    args = ['--python', '--quiet', '--no-screen', '--fps', '0']
    if stop:
        args += ['--stop', str(stop)]
    try:
        rzxplay.main(args + [rzx_path])
    except SystemExit:
        pass
    finally:
        rzxplay.Simulator, rzxplay.CSimulator = old
    REG[0] = None
    out = access_result(RD, WR, RD128 if is128 else None, WR128 if is128 else None, RBW128 if is128 else None, z80_sp)
    out.update({
        'events': {'%s (%s)' % k if isinstance(k, tuple) else k: n for k, n in sorted(c.items(), key=str)},
        'writes_where_screens_differ': [(pc, cls, n) for (pc, cls), n in diffw.most_common(8)],
        'reads_where_screens_differ': diffr.most_common(6),
        'virtual_read_needed': c['PIXEL TESTS THAT DEPEND ON THE PLAYER'] > 0,
        'self_modified_sites': c['WRITES TO PATCH SITES']})
    return out


def access_result(RD, WR, RD128, WR128, RBW128, z80_sp):
    """The access-scan part of analyse()'s result from its flags (RD / WR by CPU address; 128K: RD128 / WR128 / RBW128 by
    physical place, else None): free memory, ROM use, the stack low-water mark, the printer buffer."""
    is128 = RD128 is not None
    rbw = None
    if is128:
        # By place, not by address: a byte of bank 5 or 2 read or written through 0xC000 counts at its fixed address
        # too (0x4000- / 0x8000-), and 0xC000- holds every bank's accesses (any of them may be paged there)
        def fold(m):
            v = bytearray(65536)
            v[0:0x4000] = m[0:0x4000]
            v[0x4000:0x8000] = m[0x18000:0x1C000]
            v[0x8000:0xC000] = m[0xC000:0x10000]
            for b in range(8):
                blk = m[0x4000 + b * 0x4000:0x8000 + b * 0x4000]
                v[0xC000:] = bytes(x | y for x, y in zip(v[0xC000:], blk))
            return v
        RD, WR, rbw = fold(RD128), fold(WR128), fold(RBW128)
    # stack low-water mark below the snapshot's SP (contiguous stack writes)
    low, a, gap = z80_sp, z80_sp - 1, 0
    while a > z80_sp - 1024 and gap < 8:
        if WR[a]:
            low, gap = a, 0
        else:
            gap += 1
        a -= 1
    rom_reads = sum(RD[1:0x4000])
    pb_touched = any(RD[x] or WR[x] for x in range(0x5B00, 0x5C00))
    return {
        'events': {}, 'writes_where_screens_differ': [], 'reads_where_screens_differ': [], 'virtual_read_needed': False,
        'rom_used': rom_reads > 0, 'printer_buffer_touched': pb_touched,
        'stack_low_water': low, 'self_modified_sites': 0,
        'rd': RD, 'wr': WR, 'machine': '128K' if is128 else '48K',
        'rd128': RD128 if is128 else None, 'wr128': WR128 if is128 else None, 'rbw': rbw,
    }


SCAN_KEYS = ('rd', 'wr', 'rbw', 'rd128', 'wr128')


def merge_scans(c, x):
    """Fold recording x's access scan into c (both analyse() results of the same game): a byte read, written or
    read before written in ANY recording counts ('rbw' too: a tail on a byte one recording reads first is live data,
    whatever another recording does there). A scan one side lacks (48K: None) is the other's."""
    for k in SCAN_KEYS:
        p, q = c.get(k), x.get(k)
        if p is not None and q is not None:
            c[k] = bytearray(a | b for a, b in zip(p, q))
        elif q is not None:
            c[k] = bytearray(q)
    return c
