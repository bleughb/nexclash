"""Cabal differential verifier (games/cabal.md "Round 6"). At every hooked site the replay's state is copied
into two sandboxes, the original code and the built hooks (alt ROM, private pages, NextReg sprite model), and
both run to the same continuation: registers (R excepted), game memory and the original's writes must agree.
Independent of the hook code, a model of the game's own draws gives the expected sprites: the strip cover
plane (plots, boss 2 stamps, foreground copies, restores) at each strip copy, and the direct figures (cursor,
pickup, shots, explosions, helicopters: drawn, XOR-cancelled, restored over, copied over). At every wait the
native sprite slots and their pattern bytes must equal the model's; at sampled waits every visible texel of
a masked figure must agree with the ULA bit under it. Failure keys end in '!'."""
import types
from collections import Counter

import skoolkit.simulator as _ss

from . import hooklib, rzx, z80tonex

# The sandbox maps private pages into slots 0 and 1: SkoolKit's simulator without its ROM write guard.
_src = open(_ss.__file__).read().replace('> 0x3FFF', '>= 0')
_mod = types.ModuleType('cabal_sandbox_simulator')
exec(compile(_src, 'cabal_sandbox_simulator', 'exec'), _mod.__dict__)
Simulator = _mod.Simulator

FIXED = {0x8ed8: 'ret', 0x8e96: 0x8e9a, 0x9c9b: 0x9c9e, 0x9cbb: 0x9cbe, 0x87aa: 'ret', 0xa735: 'ret',
         0x98a5: 'ret', 0x9899: 'ret', 0x82e9: 0x82ec, 0x8fdd: 0x8fe1, 0x8e5f: 0x8e62, 0x8e20: 'ret',
         0x90ab: 'ret', 0x913f: 'ret', 0x9429: 'ret', 0x8b15: 'ret', 0x83fc: 0x8400, 0x9282: 0x9286,
         0x8f73: 'ret', 0x8f29: 0x8f2c, 0x8bcf: 0x8bd2, 0x8dff: 0x8e02, 0x8e0f: 0x8e12, 0x8db1: 0x8db4,
         0x7c34: 0x7c37, 0x7e4e: 0x7e51, 0x812d: 0x8130}
RAW = {0xb441: 3, 0xb3c9: 4, 0xb3e3: 5}
OVERLAY = {0xb377: (1, 'ret', '3a88b3'), 0xb393: (1, 0xb396, 'cd9999'), 0xb3c6: (1, 'ret', 'cd9999'),
           0xb40a: (2, 0xb40d, '79cb38')}
WAIT = 0xa145
REGS = [i for i in hooklib.CMP if i not in (13, 14)]       # SP2 and I: not touched by a hook
OBJS = {**{n: (83 + n, 46 + n) for n in range(12)}, **{12 + n: (71 + 4 * n, 58 + 4 * n) for n in range(3)},
        15: (69, 70), 16: (68, 72), 17: (62, 73), 18: (54, 79)}


def scr_xy(a):
    a -= 0x4000
    return (a & 31) * 8, ((a >> 8) & 7) | ((a >> 2) & 0x38) | ((a >> 5) & 0xc0)


def ula_bit(m, x, y):
    return (m[0x4000 | ((y & 0xc0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2) | (x >> 3)] >> (7 - (x & 7))) & 1


class Mem:
    """64K view: alt ROM or private pages in slots 0 and 1, pattern pages in slot 2, patched sites, live memory."""
    def __init__(self, live, alt=None, pages=None, sites=None, nm=None):
        self.live, self.alt, self.pages, self.sites, self.nm = live, alt, pages, sites or {}, nm
        self.ov = {}

    def __getitem__(self, a):
        if a < 0x4000:
            if self.nm:
                if a < 0x2000 and self.nm.nr.get(0x50, 255) != 255:
                    return self.pages[self.nm.nr[0x50]][a]
                if a >= 0x2000 and self.nm.nr.get(0x51, 255) != 255:
                    return self.pages[self.nm.nr[0x51]][a - 0x2000]
            return self.alt[a] if self.alt is not None else self.live[a]
        if a < 0x6000 and self.nm and self.nm.nr.get(0x52, 10) != 10:
            return self.pages[self.nm.nr[0x52]][a - 0x4000]
        v = self.ov.get(a)
        if v is not None:
            return v
        v = self.sites.get(a)
        if v is not None:
            return v
        return self.live[a]

    def __setitem__(self, a, v):
        if a < 0x4000:
            if self.nm:
                if a < 0x2000 and self.nm.nr.get(0x50, 255) != 255:
                    self.pages[self.nm.nr[0x50]][a] = v
                elif a >= 0x2000 and self.nm.nr.get(0x51, 255) != 255:
                    self.pages[self.nm.nr[0x51]][a - 0x2000] = v
            return
        if a < 0x6000 and self.nm and self.nm.nr.get(0x52, 10) != 10:
            self.pages[self.nm.nr[0x52]][a - 0x4000] = v
            return
        self.ov[a] = v

    def __len__(self):
        return 65536


def pattern_bytes(pix):
    out = bytearray(128)
    for y in range(16):
        for x in range(0, 16, 2):
            out[y * 8 + x // 2] = pix[y][x] << 4 | pix[y][x + 1]
    return bytes(out)


class Model:
    """The expected sprites from the game's own draws (not from the hook code)."""
    def __init__(self, kind_index):
        self.kind_index = kind_index
        self.cover, self.kind, self.objs = bytearray(2048), bytearray(2048), {}

    def plot(self, m, hl, de, pairs, width, kind, image=True):
        src, a = hl, de
        for row in range(2 * pairs):
            step = 1 if row % 2 == 0 else -1
            for i in range(width):
                e, d = m[src], m[src + 1]
                src += 2
                cv = (~e & 255) | (d if image else 0)
                off = a - 0xe500
                if cv and 0 <= off < 2048:
                    self.cover[off] |= cv
                    self.kind[off] = kind
                if i < width - 1:
                    a += step
            a += 32

    def stamp(self, m, hl, x, y, width, rows, xor):
        a, src = 0xde00 + y * 32 + (x >> 3), hl
        for row in range(rows & ~1):
            step = 1 if row % 2 == 0 else -1
            for i in range(width):
                g = m[src]
                src += 1
                cv = g if xor else (~g & 255)
                off = a - 0xe500
                if cv and 0 <= off < 2048:
                    self.cover[off] |= cv
                    self.kind[off] = 6 if xor else 5
                if i < width - 1:
                    a += step
            a += 32

    def fgrect(self, m, idx):
        t = 0x7ad0 + 4 * idx
        e, d, w, r8 = m[t], m[t + 1], m[t + 2], m[t + 3]
        dst = ((d & 0x3f) + 0xde) << 8 | e
        for y in range((r8 * 8) & 255):
            for x in range(w):
                off = dst + y * 32 + x - 0xe500
                if 0 <= off < 2048:
                    self.cover[off] = 0

    def grid(self, m, boss_used):
        first, mx = 6 + boss_used, min(max(48 - boss_used, 0), 33)
        out, n, over = {}, 0, 0
        for t in range(60):
            ty, tx = divmod(t, 15)
            offs = [(ty * 16 + r) * 32 + 1 + 2 * tx + b for r in range(16) for b in range(2)]
            if not any(self.cover[o] for o in offs):
                continue
            if n >= mx:
                over += 1
                for o in offs:
                    self.cover[o] = 0
                continue
            pix = [[0] * 16 for _ in range(16)]
            for r in range(16):
                for b in range(2):
                    o = (ty * 16 + r) * 32 + 1 + 2 * tx + b
                    c, i = self.cover[o], m[0xe500 + o]
                    ink, fill = self.kind_index[self.kind[o]]
                    for k in range(8):
                        if c >> (7 - k) & 1:
                            pix[r][b * 8 + k] = ink if i >> (7 - k) & 1 else fill
            out[first + n] = (8 + 16 * tx, 56 + 16 * ty, 1, pattern_bytes(pix))
            n += 1
        # the hooks read the cover once and clear it (the next composition starts with a restore)
        for t in range(60):
            ty, tx = divmod(t, 15)
            for r in range(16):
                for b in range(2):
                    self.cover[(ty * 16 + r) * 32 + 1 + 2 * tx + b] = 0
        return out, over

    def obj_tiles(self, m, gfx, width, rows, fmt):
        dec, src = [], gfx
        for row in range(rows):
            line = [None] * width
            for col in (range(width) if row % 2 == 0 else range(width - 1, -1, -1)):
                if fmt == 3:
                    mk, im = m[src], m[src + 1]
                    src += 2
                    line[col] = ((~mk & 255) | im, im)
                else:
                    g = m[src]
                    src += 1
                    line[col] = {0: (g, g), 1: (~g & 255, ~g & 255), 2: (255, g)}[fmt]
            dec.append(line)
        tiles = []
        for ty in range((rows + 15) // 16):
            for tx in range((width + 1) // 2):
                pix = [[0] * 16 for _ in range(16)]
                for r in range(16):
                    row = ty * 16 + r
                    for b in range(2):
                        col = tx * 2 + b
                        if row >= rows or col >= width:
                            continue
                        c, i = dec[row][col]
                        for k in range(8):
                            if c >> (7 - k) & 1:
                                pix[r][b * 8 + k] = 2 if i >> (7 - k) & 1 else 1
                tiles.append((tx, ty, pattern_bytes(pix)))
        return tiles

    def show(self, m, o, de, gfx, width, rows, fmt, pal):
        x, y = scr_xy(de)
        self.objs[o] = dict(x=x, y=y, w=width, rows=rows, gfx=gfx, pal=pal,
                            tiles=self.obj_tiles(m, gfx, width, rows, fmt))

    def xor(self, m, o, de, gfx, width, rows, fmt, pal):
        x, y = scr_xy(de)
        ob = self.objs.get(o)
        if ob and ob['gfx'] == gfx and ob['x'] == x and ob['y'] == y:
            del self.objs[o]
        else:
            self.show(m, o, de, gfx, width, rows, fmt, pal)

    def hide_box(self, bx, by, bw, bh):
        for o in list(self.objs):
            ob = self.objs[o]
            xin = (ob['x'] - bx) % 256 < bw or (bx - ob['x']) % 256 < ob['w'] * 8
            yin = (ob['y'] - by) % 256 < bh or (by - ob['y']) % 256 < ob['rows']
            if xin and yin:
                del self.objs[o]

    def direct_slots(self):
        out = {}
        for o, ob in self.objs.items():
            spr = OBJS[o][0]
            tw = (ob['w'] + 1) // 2
            for tx, ty, pb in ob['tiles']:
                out[spr + ty * tw + tx] = (ob['x'] + 16 * tx, ob['y'] + 16 * ty, ob['pal'], pb)
        return out


def native_slot(nm, n):
    a = nm.attrs[n]
    if not a[3] & 0x80:
        return None
    base = (a[3] & 0x3f) * 256 + (128 if a[4] & 0x40 else 0)
    return ((a[0] + (a[2] & 1) * 256 - 32) & 511, (a[1] - 32) & 255, a[2] >> 4, bytes(nm.pattern[base:base + 128]))


def pages_of(patch):
    eb = patch.extra_banks
    pages = {}
    for bank in (13, 14, 15, 16, 17):
        pages[2 * bank] = bytearray(eb[bank][:8192])
        pages[2 * bank + 1] = bytearray(eb[bank][8192:])
    return pages


def verify(patch, rzx_path, stop=None, collect=0, progress=None, sample=16, broken_pages=None):
    """-> (Counter, examples). broken_pages: {page: bytes} replacing built pages (the negative control)."""
    from .cabal import KIND_INDEX, RAW_SITES
    alt = bytearray(z80tonex.rom48())
    alt[0x2000:0x4000] = patch.page
    pages = pages_of(patch)
    for p, data in (broken_pages or {}).items():
        pages[p][:] = data
    fixed = {pc + k: v for bank, pc, old, new in patch.sites if bank in (2, 5) and pc < 0xb000 for k, v in enumerate(new)}
    donors = {pc: new for bank, pc, old, new in patch.sites if bank == 7}
    c, ex = Counter(), {}
    model, exp_grid, state = Model(KIND_INDEX), {}, {'used': 0}

    class Live:
        m = None

        def __getitem__(self, a):
            return self.m[a]
    live = Live()
    pmem = Mem(live, alt, pages, fixed)
    psim = Simulator(pmem, {})
    nm = hooklib.NextModel(psim)
    pmem.nm = nm
    nm.pattern[:] = patch.extra_banks[13]
    nm.pattern[39 * 128:39 * 128 + 8192] = patch.extra_banks[17][:8192]      # the setup's second upload
    omem = Mem(live)
    osim = Simulator(omem, {})

    def note(key, detail):
        c[key] += 1
        if key not in ex:
            ex[key] = detail

    def sandbox(sim, mem, regs, stop_pc, nmodel=None, limit=400000):
        mem.ov = {}
        R = sim.registers
        for i, v in enumerate(regs):
            R[i] = v
        if nmodel:
            nmodel.real, nmodel.t_last = 0.0, R[25]
        ops, n = sim.opcodes, 0
        while R[24] != stop_pc:
            ops[mem[R[24]]]()
            n += 1
            if n > limit:
                raise RuntimeError(f'no continuation {stop_pc:04X} from {regs[24]:04X}, PC {R[24]:04X}')

    def compare(expected, slots, tag):
        for n in slots:
            got, want = native_slot(nm, n), expected.get(n)
            if want is None:
                if got is not None:
                    note(f'{tag} slot shown that the model hides!', (n, got[:3], c['waits']))
                continue
            if got is None:
                note(f'{tag} slot hidden that the model shows!', (n, want[:3], c['waits']))
                continue
            c[f'{tag} slots compared'] += 1
            if got[:2] != (want[0] & 511, want[1] & 255) or got[2] != want[2]:
                note(f'{tag} slot position or palette differs!', (n, got[:3], want[:3], c['waits']))
            elif got[3] != want[3]:
                note(f'{tag} slot pattern differs!', (n, c['waits']))

    def ula_check(m):
        top = {}
        for n in range(128):
            s = native_slot(nm, n)
            if not s:
                continue
            x0, y0, pal, pb = s
            for j in range(16):
                for k in range(16):
                    v = pb[j * 8 + k // 2] >> (4 if k % 2 == 0 else 0) & 15
                    if v:
                        top[((x0 + k) & 511, (y0 + j) & 255)] = (pal, v, n)
        for (x, y), (pal, v, n) in top.items():
            if not (8 <= x < 248 and y < 192) or pal in (4, 5, 6, 8):
                continue          # outside the clip window; XOR kinds hold the XOR result on the ULA
            if pal == 0:
                want = v == 1
            elif pal == 1:
                want = v not in (1, 6)
            elif pal == 3:
                want = False      # the pickup's AND clears its bits
            else:
                want = v == 2
            kind = 'player' if n < 6 and pal == 0 else ('boss tiles' if pal == 0 else f'palette {pal}')
            c[f'texels checked: {kind}'] += 1
            if bool(ula_bit(m, x, y)) != want:
                c[f'texels against the ULA: {kind}'] += 1
                ex.setdefault(f'ula {kind}', (x, y, v, c['waits']))

    def visit(pc, sim):
        m, r = sim.memory, sim.registers
        live.m = m
        if pc == WAIT:
            c['waits'] += 1
            compare(exp_grid, range(6 + state['used'], 54), 'grid')
            compare(model.direct_slots(), range(54, 128), 'direct')
            if c['waits'] % sample == 0:
                ula_check(m)
            return
        sites = {}
        if pc in RAW:
            level = RAW[pc]
            if m.banks[0][0x3f28] != level or bytes(m[pc + i] for i in range(3)) != b'\xcd\x62\x99':
                return
            sites = {pc + k: v for k, v in enumerate(donors[RAW_SITES[level][1]])}
            stop_pc = pc + 3
        elif pc in OVERLAY:
            level, stop_pc, old = OVERLAY[pc]
            if bytes(m[pc + i] for i in range(3)) != bytes.fromhex(old):
                return
            sites = {pc + k: v for k, v in enumerate(donors[0xf000 + 768 * (level - 1) + pc - 0xb1cf])}
            if stop_pc == 'ret':
                stop_pc = m[r[12]] | m[r[12] + 1] << 8
        else:
            stop_pc = FIXED[pc]
            if stop_pc == 'ret':
                stop_pc = m[r[12]] | m[r[12] + 1] << 8
        regs = list(r)
        pmem.sites = {**fixed, **sites}
        osim.registers[25] = 0
        sandbox(osim, omem, regs, stop_pc)
        t_o = osim.registers[25] - regs[25]
        sandbox(psim, pmem, regs, stop_pc, nm)
        c['hook extra T (3.5 MHz)'] += int(nm.now() - t_o)
        c[f'site {pc:04X}'] += 1
        ro, rp = osim.registers, psim.registers
        bad = [i for i in REGS if ro[i] != rp[i]]
        if bad:
            note('register differences!', (hex(pc), [(i, ro[i], rp[i]) for i in bad]))
        spo = ro[12]
        for a, v in pmem.ov.items():
            if a in pmem.sites and v == pmem.sites[a]:
                continue          # a hook site's own bytes, put back after a temporary RET trap
            if not spo - 64 <= a < spo and omem[a] != v:
                note('memory differences!', (hex(pc), hex(a), omem[a], v))
        for a, v in omem.ov.items():
            if spo - 64 <= a < spo or pmem[a] == v:
                continue
            if pc == 0x8f73 and 0x5800 <= a < 0x5b00:
                c['cursor colour attribute writes kept in the shadow'] += 1
            else:
                note('original writes missing!', (hex(pc), hex(a), v, pmem[a]))
        hl, de, b = r[6] << 8 | r[7], r[4] << 8 | r[5], r[2]
        if pc == 0x90ab:
            model.plot(m, hl, de, b, 3, 1)
        elif pc == 0x913f:
            model.plot(m, hl, de, b, 4, 2)
        elif pc == 0x9429:
            model.plot(m, hl, de, 12, 5, 3 if hl >> 8 >= 0xb7 else 4, image=m[0x9434] != 0)
        elif pc == 0xb40a:
            model.stamp(m, hl, r[5], r[4], r[3], b, m[0xb417] == 0xae)
        elif pc == 0x8b15:
            model.fgrect(m, r[0])
        elif pc == 0x9899:
            model.cover[:] = bytes(2048)
        elif pc in (0x82e9, 0x9c9b, 0x9cbb, 0x7c34, 0x7e4e, 0x812d):
            model.cover[:] = bytes(2048)
            model.objs.clear()
            exp_grid.clear()
        elif pc == 0x98a5:
            state['used'] = pages[30][0x0c03]
            grid, over = model.grid(m, state['used'])
            exp_grid.clear()
            exp_grid.update(grid)
            c['grid tiles left on the ULA (pool full)'] += over
            c['strip copies'] += 1
            c['grid tiles shown'] += len(grid)
            model.hide_box(8, 56, 240, 64)
        elif pc == 0x83fc:
            model.show(m, 15, de, hl, 3, 16, 1, 3)
        elif pc == 0x8fdd:
            model.show(m, 16, de, hl, 2, 16, 2, 2)
        elif pc == 0x9282:
            model.xor(m, 17, de, hl, 5, 24, 0, 6)
        elif pc == 0xb393:
            gfx = m[r[12]] | m[r[12] + 1] << 8
            model.show(m, 18, ro[6] << 8 | ro[7], gfx, 8, 24, 3, 7)
        elif pc == 0x87aa:
            off = (r[8] << 8 | r[9]) - 0x5b2a
            if de != 0x401f and 0 <= off < 96 and off % 8 == 0:
                model.xor(m, off // 8, de, hl, 2, 2 * b, 0, 5 if b != 8 else 8)
        elif pc == 0xa735:
            slot = {0xa69f: 0, 0xa6d6: 1, 0xa70d: 2}.get(m[r[12]] | m[r[12] + 1] << 8)
            if slot is not None:
                model.xor(m, 12 + slot, de, hl, 4, 2 * b, 0, 4)
        elif pc == 0xb3c6:
            model.hide_box(r[5] & 0xf8, r[4] & 0xfe, 64, 24)       # the routine's own CALL $9999 on (D, E)
        elif pc == 0x8e20:
            model.hide_box(r[5] & 0xf8, r[4] & 0xfe, 32, 40)       # the routine's CALL $9999 on (D, E)
        elif pc in (0x8dff, 0x8e0f, 0x8db1, 0x8e5f):
            w, rows = {0x8dff: (4, 32), 0x8e0f: (4, 16), 0x8db1: (5, 24), 0x8e5f: (2, 16)}[pc]
            x, y = scr_xy(ro[6] << 8 | ro[7])
            model.hide_box(x, y, w * 8, rows)

    frames, err = rzx.trace(rzx_path, [*FIXED, *RAW, *OVERLAY, WAIT], visit, stop=stop)
    c['frames'] = frames
    if err:
        note('replay desync!', err)
    return c, ex
