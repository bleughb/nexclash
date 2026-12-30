"""Rastan (Imagine, 1988, 48K): the hero, his weapon, the enemies, shots and things to pick up as hardware sprites in colours of their own, and
all twelve parts of the tape in memory.

    python -m nexclash.rastan TAPE.z80 OUT.nex --tape TAPE.tzx [--option NAME ...]     the state after the tape's main program -> a .nex
    python -m nexclash.rastan --start TAPE.z80 START.z80                               the start state nxc.py make --start takes
    python -m nexclash.rastan --check RECORDING.rzx [--tape TAPE.tzx] [--quick FRAMES] [--part I/N]   the checks; part I (from 0) of N of its updates

asm/rastan_hooks.asm says what each hook does, games/rastan.md what was measured. The check runs every update of the recording from the recorded
state, as the game and as patched, on to the same place of the next update, and works out for itself what the sprites have to show: from the
records and pictures the original composes, dot by dot, in its order."""
import argparse
import functools
import os
import random
import sys
from collections import Counter

from . import bankednext, enginekit, hooklib, hwaddr, sitetable, sk, z80n

RECORD = 'rastan'
T = sitetable.load(RECORD)
S = T.site
HOOK_PAGE, PART_PAGE = 24, 32           # 8K pages, as in the source
PART_BANK, PARTS, PART = PART_PAGE // 2, 12, 13568              # banks 16 to 27: a part each, its bytes from the bank's first on
ENTRY = 0xBCE8                          # DI / LD SP,0 / sets up IM 2: where the loaded game starts
TOP, DONE = S('local.objects.call'), S('local.update.end')      # an update's first drawing, and behind its last step
COPIED = S('local.restore.call')        # the first instruction after the copy to the screen
BASE = S('local.part.base')
FIGS, OBJS = S('local.figures.table'), S('local.objects.table')
KINDS = ('hero', 'weapon', 'beast', 'four arms', 'soldier', 'bat', 'wizard', 'horned', 'snake', 'lizard', 'shield', 'boss', 'item', 'burst', 'own shot', 'shot')
BY_TYPE = {1: 'beast', 2: 'four arms', 3: 'four arms', 4: 'soldier', 5: 'soldier', 6: 'bat', 7: 'wizard', 8: 'wizard', 9: 'horned', 10: 'horned', 12: 'snake', 13: 'lizard',
           14: 'lizard', 15: 'shield', 16: 'shield', 17: 'shield'}
INKY_TYPES = {6, 10, 16, 17}            # pictures nearly all ink: the ink takes the colour, their paper is black
INKY = {S('local.picture.' + k) for k in ('burst', 'gem', 'thing.a', 'thing.b')}
MAXTILE = 64
CMP = tuple(hooklib.CMP)                # every register but R (the game reads it for chance), T and MEMPTR
CHANCE = tuple(S(n) for n in T.sites if n.startswith('local.chance.'))
DECISIONS = {'figures': 'one colour a kind, black lines and a black outline made of the picture\'s own rim of paper', 'scenery': 'the original', 'depth': 'the original\'s: a later figure over an earlier one, small objects behind',
             'pace': 'the original\'s: the time its composition takes is waited out', 'multiload': 'the parts from memory, no messages and no key'}
OPTIONS = {'Original colours': (('opt_colour', 1, 0),)}         # a byte of the hooks' page
CHANGED = {'Original colours': 1}       # bytes of the build an option changes


def load_profile():
    return enginekit.load_profile(RECORD)


def is_rastan(snap):
    return T.accepts(snap)


# site, the opcode, the hook, NOPs after it
SITES = (('local.figure.put', 0xC3, 'h_fig', 0), ('local.object.put', 0xC3, 'h_obj', 0), ('local.copy.call', 0xCD, 'h_show', 0), ('local.restore.call', 0xCD, 'h_restore', 0),
         ('local.over.text', 0xCD, 'h_over', 0), ('local.play.end', 0xCD, 'h_end', 0), ('local.part.end', 0xCD, 'h_done', 2), ('screen.clear', 0xCD, 'h_clear', 0),
         ('irq.handler', 0xC3, 'h_isr', 0), ('local.load.entry', 0xC3, 'h_load', 0), ('local.keys.call', 0xCD, 'h_keys', 0), ('local.menu.start', 0xCD, 'h_start', 2),
         ('local.keys.wait.row', 0xC3, 'h_wait', 0))
REWIND = 'local.load.rewind'            # JR NZ past the REWIND message -> JR


def parts_of(tape):
    """The twelve parts from a tape: each block of 13,568 bytes that follows the short block with its letter. -> [bytes]"""
    from .laterparts import tape_blocks
    out, letter = {}, None
    for b in tape_blocks(str(tape)):
        d = bytes(b['data'])
        if 1 <= len(d) <= 3 and 0x41 <= d[0] < 0x41 + PARTS:
            letter = d[0] - 0x41
        elif len(d) == PART and letter is not None:
            out[letter], letter = d, None
    if sorted(out) != list(range(PARTS)):
        raise ValueError('not the twelve parts on this tape: %s' % ''.join(chr(0x41 + k) for k in sorted(out)))
    return [out[k] for k in range(PARTS)]


class Patch(object):
    """The hooks, the sites and the parts, for z80tonex.convert. options: names of OPTIONS to have on."""
    name = RECORD
    uses_printer_buffer = False
    altrom, ram_slot1_after_alt = (0x2000, 0x2000), True        # Sinclair's ROM at 0 (the game reads some of it), the hooks' page at 0x2000
    setup_call = None
    tail_addr = S('start.tail')         # nothing of the game uses it
    stub_extra = hook_page_data = b''

    def __init__(self, options=(), profile=None, parts=None):
        hooks = (profile or load_profile())['hooks']
        self.syms = {k: int(v, 16) for k, v in hooks['syms'].items()}
        self.code = bytearray(bytes.fromhex(hooks['hooks']).ljust(8192, b'\0'))
        for o in options:
            for name, old, new in OPTIONS[o]:
                a = self.syms[name] - 0x2000
                if self.code[a] != old:
                    raise ValueError('an option does not find its byte at %s' % name)
                self.code[a] = new
        self.slot1 = (HOOK_PAGE, self.syms['regblock'])
        self.page = bytes(self.code)
        self.parts = parts
        self.extra_banks = {HOOK_PAGE // 2: bytes(self.code) + bytes(8192)}
        for k, d in enumerate(parts or ()):
            self.extra_banks[PART_BANK + k] = d.ljust(hwaddr.BANK_SIZE, b'\0')
        self.sites = [(S(name), T.expected(name), bytes([op, self.syms[hook] & 255, self.syms[hook] >> 8]) + b'\0' * nops) for name, op, hook, nops in SITES]
        self.sites.append((S(REWIND), T.expected(REWIND)[:1], b'\x18'))

    def writes(self, peek):
        out = []
        for a, old, new in self.sites:
            if bytes(peek(a + i) for i in range(len(new))) != old[:len(new)]:
                raise ValueError('not the game\'s bytes at $%04X' % a)
            out.append((a, new))
        return out

    def apply(self, snap):
        for a, data in self.writes(enginekit.peek(snap)):
            for i, b in enumerate(data):
                bank = {1: 5, 2: 2, 3: 0}[(a + i) // hwaddr.BANK_SIZE]
                page = bytearray(snap.banks[bank])
                page[(a + i) % hwaddr.BANK_SIZE] = b
                snap.banks[bank] = bytes(page)


def start_state(tape_z80, out):
    """The state after the tape's main program, at the game's first own instruction."""
    from skoolkit.snapshot import Snapshot, write_snapshot
    s = Snapshot.get(tape_z80)
    if s.pc != ENTRY:
        raise ValueError('not stopped at $%04X (tap2sna.py --start %d)' % (ENTRY, ENTRY))
    write_snapshot(out, list(s.ram(-1)), ['pc=%d' % ENTRY, 'sp=%d' % s.sp, 'i=%d' % s.i, 'iy=%d' % s.iy], ['border=0', 'im=%d' % s.im, 'iff=0'])


def build(z80, out, options=(), parts=None, browser=True):
    """The .nex with these lines on. browser: the Next's NEXLOAD writes over 0x5B00-0x5BFF, where the game keeps variables: the start-up puts it back."""
    from . import z80tonex
    if not parts:
        raise ValueError('the twelve parts are missing: --tape')
    z80tonex.convert(str(z80), str(out), patch=Patch(options, parts=parts), quiet=True, keep_printer_buffer=browser)
    with open(out, 'rb') as f:
        nex = z80tonex.automap_off(f.read())
    with open(out, 'wb') as f:
        f.write(nex)
    return out


# ---- the machines of the check
class Next(hooklib.NextModel):
    """The Next with the hooks' page at 0x2000 and the parts' pages. A page that goes out of slot 0 is kept in `pages`; 255 there is the ROM."""

    def __init__(self, sim, pages=None, speed=0):
        self.pages, self.slots = pages or {}, {0: 255, 1: HOOK_PAGE}
        self.palette, self.pal_at, self.pal_half, self.window, self.win_at, self.pad = {}, 0, None, [0, 255, 0, 191], 0, 0
        hooklib.NextModel.__init__(self, sim, speed=speed)
        low_z80n().install(sim, self.nextreg)

    def nextreg(self, reg, v):
        if 0x50 <= reg <= 0x57:
            if reg != 0x50:
                raise ValueError('slot %d changed' % (reg - 0x50))
            m, old = self.sim.memory, self.slots[0]
            if v != old:
                self.pages[old] = m[:8192]
                m[:8192] = self.pages.pop(v)
                self.slots[0] = v
        elif reg == 0x40:
            self.pal_at, self.pal_half = v, None
        elif reg == 0x44:
            if self.pal_half is None:
                self.pal_half = v
            else:
                self.palette[self.pal_at] = self.pal_half << 1 | v & 1
                self.pal_at, self.pal_half = (self.pal_at + 1) & 255, None
        elif reg == 0x1C and v & 2:
            self.win_at = 0
        elif reg == 0x19:
            self.window[self.win_at], self.win_at = v, (self.win_at + 1) & 3
        hooklib.NextModel.nextreg(self, reg, v)

    def read_port(self, regs, port, *_):
        return self.pad if port & 255 == 0x1F else super().read_port(regs, port)

    def picture(self):
        """What the sprites show: {row: [256 colour numbers]}, the rows with a dot only; 0: nothing there."""
        out = {}
        x0, x1, y0, y1 = self.window
        for x, y, a2, a3, a4 in self.attrs:
            if not a3 & 0x80:
                continue
            x += (a2 & 1) * 256
            at, pal, turned = (a3 & 63) * 256 + (a4 >> 6 & 1) * 128, a2 >> 4, a2 >> 3 & 1
            for r in range(16):
                py = y + r - 32
                if not y0 <= py <= y1:
                    continue
                line = self.pattern[at + r * 8:at + r * 8 + 8]
                if not any(line):
                    continue
                for i in range(16):
                    v = line[i >> 1] >> (0 if i & 1 else 4) & 15
                    px = x + (15 - i if turned else i) - 32
                    if v and x0 <= px <= x1:
                        out.setdefault(py, [0] * 256)[px] = pal * 16 + v
        return out


def go(sim, stop, at=None, limit=4000000, irq=None, clock=None):
    """Run to an address in `stop`. at: {address: function called before the instruction}. irq: instructions between interrupts, a function.
    clock: the time in T of 3.5 MHz, a function: an interrupt a frame."""
    ops, m, r, n = sim.opcodes, sim.memory, sim.registers, 0
    pc = r[24]
    due = irq() if irq else None
    frame = clock() // 69888 + 1 if clock else 0
    while pc not in stop:
        if at and pc in at:
            at[pc]()
            pc = r[24]
        prev = pc
        ops[m[pc]]()
        pc = r[24]
        n += 1
        if n > limit:
            raise ValueError('did not get to its end: at %04X' % pc)
        if clock and clock() >= frame * 69888:
            if r[26]:
                if sim.accept_interrupt(r, m, prev):
                    pc, frame = r[24], frame + 1
            elif clock() >= frame * 69888 + 32:
                frame += 1                  # interrupts off for all of it: lost
        if irq:
            due -= 1
            if due <= 0 and r[26] and sim.accept_interrupt(r, m, prev):
                pc = r[24]
                due = irq()


class Quiet(object):
    """No key, no stick, for the game alone."""
    def read_port(self, registers, port, *_):
        return 0 if port & 255 == 0x1F else 0xFF

    def write_port(self, registers, port, value, *_):
        pass


@functools.lru_cache(maxsize=1)
def low_z80n():
    """The Z80N instructions with writes below 0x4000: the hooks' page is there."""
    return bankednext._writable(z80n)


def machine(memory, registers=None, patched=False):
    from skoolkit.simulator import Simulator
    sim = (sk.rw_simulator() if patched else Simulator)(list(memory))
    sim.set_tracer(Quiet())
    if registers:
        for i, v in enumerate(registers[:29]):
            sim.registers[i] = v
    return sim


class Template(object):
    """The hooks' page as the set-up leaves it, made from the game as loaded (`first`: 64K)."""

    def __init__(self, patch, first):
        self.patch, self.first = patch, bytes(first)
        sim = machine(image(patch, first, patch.code), patched=True)
        self.model = n = Next(sim)
        sim.registers[12], sim.registers[24] = 0xFFF0, S('screen.clear')
        go(sim, (S('screen.clear') + 3,))
        self.hooks, self.palette, self.window = bytes(sim.memory[0x2000:0x4000]), dict(n.palette), list(n.window)
        self.left = bytes(sim.memory[0x4000:0x10000])
        self.regs = {k: n.nr.get(k) for k in (0x15, 0x4B, 0x43)}


def image(patch, memory, hooks):
    """A 64K image of the game with the sites and the hooks' page in."""
    m = list(memory)
    for a, data in patch.writes(lambda x: memory[x]):
        m[a:a + len(data)] = data
    m[0x2000:0x4000] = hooks
    return m


def next_from(tpl, memory, registers, rng=None):
    """The patched machine in the recorded state, the set-up long done. rng: which pattern half is on show and how many sprites are."""
    sim = machine(image(tpl.patch, memory, tpl.hooks), registers, patched=True)
    n = Next(sim)
    n.palette, n.window = dict(tpl.palette), list(tpl.window)
    if rng:
        sim.memory[tpl.patch.syms['v_half']], sim.memory[tpl.patch.syms['v_shown']] = rng.choice((0, 64)), 64
        for a in n.attrs[:64]:
            a[:] = [rng.randrange(256), rng.randrange(256), 0, 0xC0, 0x80]
    return sim, n


# ---- what an update has to show
class Figures(object):
    """The figures and small objects of one update of the original, from the records its own composition works with."""

    def __init__(self, sim):
        self.sim, self.objects, self.figures = sim, [], []
        self.at = {S('local.object.put'): self.object, S('local.figure.put'): self.figure}

    def object(self):
        r, m = self.sim.registers, self.sim.memory
        iy, pic = r[10] << 8 | r[11], m[r[12]] | m[(r[12] + 1) & 0xFFFF] << 8
        self.objects.append((KINDS.index('own shot' if m[iy] & 0x80 else 'shot'), m[iy + 1], m[iy + 2], bytes(m[pic:pic + 8]), m[iy] & 4))

    def figure(self):
        r, m = self.sim.registers, self.sim.memory
        iy = r[10] << 8 | r[11]
        f = m[iy:iy + 33]
        if not f[3] or not f[4]:
            return
        slot = (iy - FIGS) // 33
        turned = f[0] >> 1 & 1
        x, w, h = f[5] | f[6] << 8, f[9], f[8]
        pic = f[0x17] | f[0x18] << 8
        if (x & 1) != turned:
            pic += f[0x19] | f[0x1A] << 8
        pic &= 0xFFFF
        left = (x >> 1) - (m[S('local.var.view.x')] | m[S('local.var.view.x') + 1] << 2)
        top = (f[7] - (m[S('local.var.view.y')] | m[S('local.var.view.y') + 1] << 2) + 128 & 255) - 128
        t = f[0x10]
        kind = 'hero' if slot < 2 else 'weapon' if slot == 2 else ('item' if h == 2 else 'burst') if t == 255 else 'item' if t & 128 else BY_TYPE.get(t, 'boss')
        inky = pic in INKY or slot > 2 and t in INKY_TYPES
        self.figures.append((KINDS.index(kind), left, top, w, h, turned, inky, pic, bytes(m[(pic + i) & 0xFFFF] for i in range(16 * w * h))))

    def cells(self):
        """{(column, row): of the view} a small object stands on"""
        return {(x, y) for _, x, y, _, _ in self.objects}

    def picture(self):
        """{row: [256 colour numbers]} the sprites have to show: 1 black, 2 the kind's colour, and 16 a kind."""
        out = {}

        def put(kind, x, y, width, black, colour, turned):
            if not 16 <= y < 144 or not black | colour:
                return
            line = out.setdefault(y, [0] * 256)
            for i in range(width):
                bit = 1 << (width - 1 - i)
                if (black | colour) & bit:
                    px = x + (width - 1 - i if turned else i)
                    if 0 <= px < 256:
                        line[px] = kind * 16 + (2 if colour & bit else 1)
        for kind, x, y, pic, _ in self.objects:
            rows = [0, 0] + [v << 1 for v in pic] + [0, 0]
            for i in range(1, 11):
                v = rows[i]
                put(kind, x * 8 - 1, y * 8 + 16 + i - 2, 10, (v << 1 | v >> 1 | rows[i - 1] | rows[i + 1]) & ~v, v, 0)
        for kind, left, top, w, h, turned, inky, _, d in self.figures:
            width, full = 8 * w, (1 << 8 * w) - 1
            mask, ink = [], []
            for cy in range(h):
                row = d[cy * w * 16:(cy + 1) * w * 16]
                for y in range(8):
                    mask.append(int.from_bytes(bytes(row[16 * c + 2 * y] for c in range(w)), 'big'))
                    ink.append(int.from_bytes(bytes(row[16 * c + 2 * y + 1] for c in range(w)), 'big'))
            clear = [a & ~b for a, b in zip(mask, ink)]
            for y in range(8 * h):
                paper = full & ~mask[y] & ~ink[y]
                if inky:
                    black, colour = paper, ink[y]
                else:
                    rim = clear[y] << 1 | clear[y] >> 1 | (clear[y - 1] if y else 0) | (clear[y + 1] if y + 1 < 8 * h else 0)
                    black, colour = ink[y] | paper & rim, paper & ~rim
                put(kind, left * 8, top * 8 + 16 + y, width, black, colour, turned)
        return {y: v for y, v in out.items() if any(v)}


def without(memory, registers):
    """The screen the patched copy has to make: the original's own list of cells before a figure or a small object is in it."""
    m = list(memory)
    a = S('local.object.put')
    m[a:a + 4] = [0xE1, 0xC3, S('local.object.next') & 255, S('local.object.next') >> 8]        # POP HL / JP: the next object
    a = S('local.figure.put')
    m[a:a + 3] = [0xC3, S('local.figure.next') & 255, S('local.figure.next') >> 8]
    q = machine(m, registers)
    go(q, (S('local.copy.call'),))
    return shown(q.memory)


def shown(m):
    """The play area the game's list gives: 128 rows of 32 bytes, then the colours."""
    ring, at = S('local.ring'), m[S('local.var.ring')] | m[S('local.var.ring') + 1] << 8
    dots, attrs = bytearray(4096), bytearray(512)
    for k in range(512):
        a = ring | (at + 2 * k) & 0x3FF
        c = m[a] | m[a + 1] << 8
        attrs[k] = m[(c + 8) & 0xFFFF]
        for y in range(8):
            dots[(k >> 5) * 256 + y * 32 + (k & 31)] = m[(c + y) & 0xFFFF]
    return bytes(dots), bytes(attrs)


def screen(m):
    """The same from the screen's memory: rows 16 to 143."""
    out = bytearray()
    for y in range(16, 144):
        a = hwaddr.SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2
        out += bytes(m[a:a + 32])
    return bytes(out), bytes(m[hwaddr.ATTR + 64:hwaddr.ATTR + 576])


# written by the original's composition alone and read by nothing else: its copies, the places in them it notes, three operands it sets
SCRATCH = set(range(S('local.compose.list'), 0x66E6)) | set(range(S('local.compose.free.list'), S('local.compose.free.list') + 4)) | {0xA693, 0xA70F, 0xA786}
SCRATCH |= {FIGS + 33 * k + i for k in range(13) for i in (0x1B, 0x1C, 0x1D, 0x1E)} | {OBJS + 12 * k + i for k in range(8) for i in (8, 9)}


def chances(m):
    """Where R is read: ten places in the game, and in the code that comes with a part."""
    d, out, a = bytes(m[BASE:BASE + PART]), list(CHANCE), -1
    while True:
        a = d.find(b'\xED\x5F', a + 1)
        if a < 0:
            return out
        out.append(BASE + a)


ENDS = (S('local.over.text'), S('local.play.end'), S('local.part.end'))
STACK = 0xFF80


def leave(c, p, n, tag, want, cells, sites=ENDS):
    """Play stops now: the figures have to be in the screen as the original leaves them there, and no sprite on."""
    for at in sites:
        keep = list(p.registers), list(p.memory), [list(a) for a in n.attrs]
        p.registers[12], p.registers[24] = 0xFFF0, at
        go(p, (at + 3,) if at != S('local.play.end') else (S('local.keys.wait.any'),))
        got = screen(p.memory)
        for name, a, b, size in (('picture', want[0], got[0], 8), ('colours', want[1], got[1], 1)):
            if a != b:
                bad = {(i & 31, i // (32 * size)) for i in range(len(a)) if a[i] != b[i]}
                c['%s: cells of a small object that a rope hides in the original' % tag] += len(bad & cells)
                if bad - cells:
                    c['%s: the %s is not the original\'s!' % (tag, name)] += 1
        if n.picture():
            c['%s: sprites left!' % tag] += 1
        if n.nr[7] & 3 or p.memory[p_sym('v_busy')]:
            c['%s: speed left!' % tag] += 1
        if at != sites[-1]:
            p.registers[:], p.memory[:] = keep[0], keep[1]
            n.attrs[:] = keep[2]


@functools.lru_cache(maxsize=None)
def p_sym(name):
    return Patch().syms[name]


def update(tpl, memory, registers, seed=0, irq=None, on=True, leaving=1, prepare=None):
    """One update in both, on to the same place of the next one. -> Counter; keys ending in ! are failures.
    prepare: what to do to both memories first. leaving: how many of the ways out of play are tried after it."""
    c, rng = Counter(updates=1), random.Random(seed)
    if prepare:
        memory = bytearray(memory)
        prepare(memory)
    o = machine(memory, registers)
    f = Figures(o)
    chance = []
    dice = chances(memory)
    note = {a: lambda: chance.append(o.registers[15]) for a in dice}
    t0 = o.registers[25]
    go(o, (COPIED,), f.at)
    original = screen(o.memory)
    go(o, (DONE,))
    t1 = o.registers[25]
    p, n = next_from(tpl, memory, registers, rng)
    p.registers[20], p.registers[21] = rng.randrange(256), rng.randrange(256)       # DE' is what the last copy left there: nothing reads it
    start, speeds = n.now(), Counter()
    at = {S('local.irq.body'): lambda: speeds.update([n.nr[7] & 3])}
    go(p, (COPIED,), at, irq=irq)
    got = screen(p.memory)
    want = without(memory, registers) if on else original
    if got[0] != want[0]:
        c['update: screen!'] += 1
    if got[1] != want[1]:
        c['update: colour cells!'] += 1
    c['colour cells'] += 512
    c['colour cells unlike the original\'s'] += sum(x != y for i, (x, y) in enumerate(zip(original[1], got[1])) if (i & 31, i >> 5) not in f.cells())
    want, seen = f.picture() if on else {}, n.picture()
    if want != seen:
        c['update: sprites!'] += 1
        c['update: sprite dots off'] += sum(x != y for r in set(want) | set(seen) for x, y in zip(want.get(r, [0] * 256), seen.get(r, [0] * 256)))
    c['sprite dots'] += sum(1 for r in want.values() for x in r if x)
    c['figures'] += len(f.figures)
    c['small objects'] += len(f.objects)
    c['sprites, most'] = p.memory[tpl.patch.syms['v_shown']]
    go(p, (DONE,), at, irq=irq)
    if not irq:
        c['T original'], c['T patched'] = t1 - t0, round(n.now() - start)
    if irq and set(speeds) - {0}:
        c['update: the click at another speed!'] += 1
    c['interrupts'] += sum(speeds.values())
    ends = (TOP,) + ENDS + (S('screen.clear'),)
    go(o, ends, note)
    draw = iter(chance)
    go(p, ends, at | {a: lambda: p.registers.__setitem__(15, next(draw, 0)) for a in dice}, irq=irq)
    c['chance'] += len(chance)
    if o.registers[24] != TOP:
        c['updates that end play'] += 1
    for i in CMP:
        if o.registers[i] != p.registers[i] and i not in (20, 21):
            c['update: register %d!' % i] += 1
    if n.slots != {0: 255, 1: HOOK_PAGE}:
        c['update: pages left!'] += 1
    if n.nr[7] & 3:
        c['update: speed left!'] += 1
    a, b = o.memory, p.memory
    if a[0x5B00:STACK] != b[0x5B00:STACK]:
        sites = {x + i for x, _, new in tpl.patch.sites for i in range(len(new))}
        clicks = set(range(0xC0E8, 0xC0FA)) if irq else ()
        for i in range(0x5B00, STACK):
            if a[i] != b[i] and i not in SCRATCH and i not in sites and i not in clicks:
                c['update: memory %04X!' % i] += 1
    if leaving and on:
        leave(c, p, n, 'end of play', original, f.cells(), ENDS[-leaving:])
    return c


def paced(tpl, memory, registers, updates=8):
    """This many updates of both with the interrupts of a 48K, nothing pressed. -> T of the original, of the patched one, in 3.5 MHz T, updates done"""
    r = list(registers)
    r[25], r[26] = 0, 1
    o = machine(memory, r)
    p, n = next_from(tpl, memory, r)
    ends, done, dice = (DONE,) + ENDS, 0, chances(memory)
    for k in range(updates):
        chance = []
        go(o, ends, {a: lambda: chance.append(o.registers[15]) for a in dice}, clock=lambda: o.registers[25])
        draw = iter(chance)
        go(p, ends, {a: lambda: p.registers.__setitem__(15, next(draw, 0)) for a in dice}, clock=n.now)
        if o.registers[24] != DONE or p.registers[24] != DONE:
            break
        done += 1
        for s in (o, p):
            s.registers[24] = DONE + 7
            v = S('local.var.updates')
            s.memory[v] = (s.memory[v] + 1) & 255
    return o.registers[25], n.now(), done


def boot_check(nex, z80, patch):
    from . import nextboot
    _, at, n = nextboot.tail_of(str(nex))
    return sum((nextboot.check(str(nex), str(z80), patch, tail=(at, at + n), nexload=how) for how in (False, True)), [])


def main(argv=None):
    ap = argparse.ArgumentParser(prog='python -m nexclash.rastan', description=__doc__.split('\n')[0])
    ap.add_argument('z80', nargs='?')
    ap.add_argument('out', nargs='?')
    ap.add_argument('--tape', help='the tape the twelve parts come from')
    ap.add_argument('--start', action='store_true', help='write the start state nxc.py make --start takes, not a .nex')
    ap.add_argument('--option', action='append', default=[], choices=sorted(OPTIONS))
    a = ap.parse_args(argv)
    if not a.out:
        ap.error('a .z80 and an output file, or --check')
    if a.start:
        start_state(a.z80, a.out)
    else:
        build(a.z80, a.out, a.option, parts_of(a.tape))
    print('written', a.out)
    return 0


if __name__ == '__main__':
    sys.exit(main())
