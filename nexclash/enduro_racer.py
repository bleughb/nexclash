"""Enduro Racer (Activision, 1987, 48K): riders, vehicles, the player and his dust as hardware sprites in colours of their own.

    python -m nexclash.enduro_racer TAPE.z80 OUT.nex [--option NAME ...]     the state after the tape (tap2sna.py) -> a .nex
    python -m nexclash.enduro_racer --start TAPE.z80 START.z80               the start state nxc.py make --start takes
    python -m nexclash.enduro_racer --check RECORDING.rzx [--quick FRAMES] [--part I/N]   the checks; part I (from 0) of N of its updates

asm/enduro_racer_hooks.asm says what each hook does, games/enduro_racer.md what was measured. The check runs every update of the recording
twice from the recorded state, as the game and as patched, and works out for itself what the sprites have to show: each plot by the game's own
plotter alone on an empty buffer, each body by a flood fill of its own, the covering by distance, the order by distance."""
import argparse
import functools
import os
import random
import sys
from collections import Counter

from . import bankednext, enginekit, hooklib, hwaddr, sitetable, sk, z80n

RECORD = 'enduro_racer'
T = sitetable.load(RECORD)
S = T.site
HOOK_PAGE, SHAPE6, INK7, SHAPE7, STORE6 = 24, 25, 26, 27, 28       # 8K pages, as in the source
ENTRY = 0x8106                          # LD SP,0 / IM 2 / EI / CALL the screen clear: where the loaded game starts
BUFFER, ROWS = S('buffer.base'), S('local.rows.table')
RIDERS = 0xA69C                         # in the game's loop: CALL the riders, the first of an update's plots
SHOWN = S('local.backdrop.call')        # and the first instruction after the copy
SOUND = S('local.irq.sound')            # the interrupt routine's timed loop for the beeper
KINDS = ('player', 'rider', 'vehicle', 'dust')
MAXTILE, MAXFIG = 64, 12
CMP = tuple(hooklib.CMP)                # every register but R (one LD A,R at ADA6 draws a random number), T and MEMPTR
DECISIONS = {'figures': 'player bright red, other riders bright magenta, vehicles bright blue, dust grey; their lines in the colour, the body black',
             'scenery': 'the original', 'depth': 'nearer scenery covers a figure, by the distances the game keeps',
             'pace': 'the original\'s: the time its plots take is waited out', 'outline': 'none'}
OPTIONS = {'Original colours': (('opt_colour', 1, 0),),         # a byte of the hooks' page, or of the game
           'AY sound': (('local.var.ay', 0xFF, 0),)}
# With the beeper the game still sets the AY chip's volumes, a note never changed on channel C: nothing to hear on a 48K, which has no AY, but a
# Next has one. The volumes in these two tables, and in the crash's fade, are 0 unless "AY sound" is on.
VOLUMES = ('local.sound.volumes', 'local.sound.crash')
CHANGED = {'Original colours': 1, 'AY sound': 8}        # bytes of the build an option changes


def load_profile():
    return enginekit.load_profile(RECORD)


def is_enduro_racer(snap):
    return T.accepts(snap)


# site, the opcode, the hook
SITES = (('local.riders.bytes', 0xCD, 'h_r29'), ('local.riders.dots', 0xCD, 'h_r53'), ('local.player.bytes', 0xC2, 'h_p29'),
         ('local.player.dots', 0xC3, 'h_p53'), ('local.extras.dots', 0xC3, 'h_x53'), ('local.scenery.call', 0xCD, 'h_sdist'),
         ('local.scenery.plot', 0xC3, 'h_scn'), ('local.text.a', 0xCD, 'h_text'), ('local.text.b', 0xCD, 'h_text'), ('local.copy.call', 0xCD, 'h_show'), ('local.stage.call', 0xCD, 'h_stage'),
         ('local.over.entry', 0xC3, 'h_over'), ('screen.clear', 0xC3, 'h_clear'), ('local.irq.in', 0xCD, 'h_isr_in'),
         ('local.irq.out', 0xCD, 'h_isr_out'), ('local.keys.menu', 0xCD, 'h_keys'), ('local.keys.name.a', 0xCD, 'h_keys'),
         ('local.keys.name.b', 0xCD, 'h_keys'), ('local.keys.play', 0xCD, 'h_keys'), ('local.keys.steer', 0xCD, 'h_keys'),
         ('local.keys.wheel', 0xCD, 'h_keys'), ('local.pause.call', 0xCD, 'h_pause'))
PADS = ('local.any.demo', 'local.any.release', 'local.any.press')       # JR NZ past the pad's read, unless the Kempston is chosen -> JR NZ,+0
NOP_AFTER = {'local.irq.out': 1}        # POP IY / POP IX are four bytes


class Patch(object):
    """The hooks and the sites, for z80tonex.convert. options: names of OPTIONS to have on."""
    name = RECORD
    uses_printer_buffer = False
    altrom, ram_slot1_after_alt = (0x2000, 0x2000), True      # Sinclair's ROM at 0 (the engine's noise is made of its bytes), the hooks' page at 0x2000
    setup_call = None
    tail_addr = S('start.tail')         # the converter's own choice, below the loader's stack, is the scenery's tables
    stub_extra = hook_page_data = b''

    def __init__(self, options=(), profile=None):
        hooks = (profile or load_profile())['hooks']
        self.syms = {k: int(v, 16) for k, v in hooks['syms'].items()}
        self.code = bytearray(bytes.fromhex(hooks['hooks']).ljust(8192, b'\0'))
        for o in options:
            for name, old, new in OPTIONS[o]:
                if name not in self.syms:
                    continue
                a = self.syms[name] - 0x2000
                if self.code[a] != old:
                    raise ValueError('an option does not find its byte at %s' % name)
                self.code[a] = new
        self.slot1 = (HOOK_PAGE, self.syms['regblock'])
        self.page = bytes(self.code)
        # the pages the hooks fill themselves are named too: nothing else may take them
        self.extra_banks = {12: bytes(self.code) + bytes(8192), 13: bytes(16384), 14: bytes(16384)}
        self.sites = []
        for name, op, hook in SITES:
            at, to = S(name), self.syms[hook]
            self.sites.append((at, T.expected(name), bytes([op, to & 255, to >> 8]) + b'\0' * NOP_AFTER.get(name, 0)))
        for name in PADS:
            self.sites.append((S(name), T.expected(name), b'\x20\0'))
        for name in VOLUMES if 'AY sound' not in options else ():
            old = T.expected(name)
            self.sites.append((S(name), old, bytes(0 if i & 1 and old[i - 1] in (8, 9, 10) else v for i, v in enumerate(old))))
        if 'AY sound' not in options:
            self.sites.append((S('local.sound.fade.value'), T.expected('local.sound.fade.value')[:1], b'\xAF'))
        for o in options:
            self.sites += [(S(name), bytes([old]), bytes([new])) for name, old, new in OPTIONS[o] if name not in self.syms]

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
    """The state after the tape, at the game's first own instruction."""
    from skoolkit.snapshot import Snapshot, write_snapshot
    s = Snapshot.get(tape_z80)
    if s.pc != ENTRY:
        raise ValueError('not stopped at $%04X (tap2sna.py --start %d)' % (ENTRY, ENTRY))
    write_snapshot(out, list(s.ram(-1)), ['pc=%d' % ENTRY, 'sp=%d' % s.sp, 'i=%d' % s.i, 'iy=%d' % s.iy], ['border=0', 'im=2', 'iff=0'])


def build(z80, out, options=(), browser=True):
    """The .nex with these lines on. browser: the Next's NEXLOAD writes over 0x5B00-0x5BFF, where the game has code: the start-up puts it back."""
    from . import z80tonex
    z80tonex.convert(str(z80), str(out), patch=Patch(options), quiet=True, keep_printer_buffer=browser)
    with open(out, 'rb') as f:
        nex = z80tonex.automap_off(f.read())
    with open(out, 'wb') as f:
        f.write(nex)
    return out


# ---- the machines of the check
class Next(hooklib.NextModel):
    """The Next with the hooks' pages. The simulator's 64K are what is mapped; a page that goes out is kept in `pages`."""

    def __init__(self, sim, pages, speed=0):
        self.pages, self.slots = pages, {1: HOOK_PAGE, 6: 0, 7: 1}
        self.palette, self.pal_at, self.pal_half = {}, 0, None
        hooklib.NextModel.__init__(self, sim, speed=speed)
        low_z80n().install(sim, self.nextreg)

    def nextreg(self, reg, v):
        if 0x50 <= reg <= 0x57:
            slot = reg - 0x50
            old, at, m = self.slots[slot], slot * 8192, self.sim.memory
            if slot not in (6, 7) or v in self.slots.values() and v != old:
                raise ValueError('page %d put at slot %d while it is in another' % (v, slot))
            if v != old:
                self.pages[old] = m[at:at + 8192]
                m[at:at + 8192] = self.pages.pop(v)
                self.slots[slot] = v
        elif reg == 0x40:
            self.pal_at, self.pal_half = v, None
        elif reg == 0x44:
            if self.pal_half is None:
                self.pal_half = v
            else:
                self.palette[self.pal_at] = self.pal_half << 1 | v & 1
                self.pal_at, self.pal_half = (self.pal_at + 1) & 255, None
        hooklib.NextModel.nextreg(self, reg, v)

    def read_port(self, regs, port, *_):
        return 0 if port & 255 == 0x1F else super().read_port(regs, port)        # no pad pressed

    def picture(self):
        """What the sprites show: {row: [256 colour numbers]}, the rows with a dot only; 0: nothing there."""
        out = {}
        for x, y, a2, a3, a4 in self.attrs:
            if not a3 & 0x80:
                continue
            x += (a2 & 1) * 256
            at, pal = (a3 & 63) * 256 + (a4 >> 6 & 1) * 128, a2 >> 4
            for r in range(16):
                for c in range(8):
                    b = self.pattern[at + r * 8 + c]
                    for i, v in enumerate((b >> 4, b & 15)):
                        px, py = x + 2 * c + i - 32, y + r - 32
                        if v and 0 <= px < 256 and 0 <= py < 192:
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


def filled(data, w):
    """A picture's shape, w bytes a row: every dot that clear dots do not join to the outside."""
    rows, W = [int.from_bytes(bytes(data[i:i + w]), 'big') for i in range(0, len(data), w)], w * 8 + 2
    clear = [(1 << W) - 1] + [~(v << 1) & ((1 << W) - 1) for v in rows] + [(1 << W) - 1]
    out = [1 << (W - 1)] + [0] * (len(clear) - 1)
    while True:
        new = [(v | v << 1 | v >> 1 | (out[i - 1] if i else 0) | (out[i + 1] if i + 1 < len(out) else 0)) & clear[i] for i, v in enumerate(out)]
        if new == out:
            break
        out = new
    return b''.join((~(v >> 1) & ((1 << w * 8) - 1)).to_bytes(w, 'big') for v in out[1:-1])


def row_of(m, row):
    a = m[ROWS + 2 * row] | m[ROWS + 1 + 2 * row] << 8
    return int.from_bytes(bytes(m[a:a + 32]), 'big')


def alone(sim, entry, shape=None):
    """What one plot draws: the game's own plotter from this moment on a copy with an empty buffer. shape: (address, bytes a row, the shape)
    put in the picture's place first. -> {row: 256 dots}"""
    m = list(sim.memory)
    m[BUFFER:ROWS] = [0] * (ROWS - BUFFER)
    one = machine(m, sim.registers)
    one.memory[0x5B00:0x5B02] = m[0x5B00:0x5B02]
    r = one.registers
    m = one.memory
    if shape:
        a, data = shape
        m[a:a + len(data)] = data
        if r[4] == 0x80:                # a turned picture: turned again
            keep = list(r)
            r[4], r[5], r[12], r[24] = a >> 8, a & 255, (r[12] - 40) & 0xFFFF, S('local.mirror.entry')
            m[r[12]:r[12] + 2] = [0, 0]
            go(one, (0,))
            r[:] = keep
    sp = (r[12] - 40) & 0xFFFF
    r[12], r[24] = sp, entry
    m[sp:sp + 2] = [0, 0]
    top, rows = r[7], r[2]
    go(one, (0,))
    return {y: v for y in range(top, min(192, top + rows)) for v in [row_of(m, y)] if v}


class Template(object):
    """The hooks' pages as the set-up leaves them, made from the game as loaded (`first`: 64K)."""

    def __init__(self, patch, first):
        self.patch, self.first = patch, bytes(first)
        m = image(patch, first, patch.code)
        sim = machine(m, patched=True)
        self.model = n = Next(sim, blank_pages())
        sim.registers[12], sim.registers[24] = 0xFFF0, S('screen.clear')
        go(sim, (S('local.clear.go'),))
        self.hooks, self.pages, self.palette = bytes(sim.memory[0x2000:0x4000]), {k: bytes(v) for k, v in n.pages.items()}, dict(n.palette)
        self.left = bytes(sim.memory[0x4000:0x10000])
        self.regs = {k: n.nr.get(k) for k in (0x15, 0x4B, 0x43)}


def blank_pages():
    return {p: [0xA5] * 8192 for p in (SHAPE6, INK7, SHAPE7, STORE6)}


def image(patch, memory, hooks):
    """A 64K image of the game with the sites and the hooks' page in."""
    m = list(memory)
    for a, data in patch.writes(lambda x: memory[x]):
        m[a:a + len(data)] = data
    m[0x2000:0x4000] = hooks
    return m


def next_from(tpl, memory, registers, rng=None):
    """The patched machine in the recorded state, the set-up long done. rng: which pattern half is on show and how many sprites are."""
    p = tpl.patch
    sim = machine(image(p, memory, tpl.hooks), registers, patched=True)
    pages = {k: list(v) for k, v in tpl.pages.items()}
    for k in (INK7, SHAPE7):
        pages[k][ROWS - 0xE000:ROWS - 0xE000 + 384] = memory[ROWS:ROWS + 384]
    n = Next(sim, pages)
    n.palette = dict(tpl.palette)
    if rng:
        sim.memory[p.syms['v_half']], sim.memory[p.syms['v_shown']] = rng.choice((0, 32)), 64
        for a in n.attrs[:64]:
            a[:] = [rng.randrange(256), rng.randrange(256), 0, 0xC0, 0x80]
    return sim, n


# ---- what an update has to show
class Plots(object):
    """The plots of one update of the original, each worked out alone."""

    def __init__(self, sim, first):
        self.sim, self.first, self.figures, self.scenery = sim, first, [], []
        self.dist, self.texts = 0, []
        self.covered = Counter()        # dots of figures, by what covers them
        self.time, self.began = [], None
        self.at = {S('local.riders.bytes'): lambda: self.figure('r'), S('local.riders.dots'): lambda: self.figure('r'),
                   S('local.player.bytes'): lambda: self.figure('p', not sim.registers[1] & 0x40), S('local.player.dots'): lambda: self.figure('p'),
                   S('local.extras.dots'): lambda: self.figure('x'), S('local.scenery.call'): self.noted, S('local.scenery.plot'): self.scene,
                   S('local.text.a'): self.text, S('local.text.b'): self.text,
                   S('local.stage.call'): self.stage}

    def stage(self):
        """A new stage is set up between the riders' plots and the copy: the game's buffer starts again, what was drawn is never shown."""
        self.figures, self.scenery, self.texts = [], [], []

    def text(self):
        """Characters over the picture: whole cells, on top of everything."""
        r = self.sim.registers
        cells = ((1 << 8 * r[4]) - 1) << 8 * (32 - r[2] - r[4])
        self.texts.append({y: cells for y in range(r[3], r[3] + 8)})

    def noted(self):
        self.dist = self.sim.registers[0]

    def scene(self):
        r, m = self.sim.registers, self.sim.memory
        keep = r[0]
        r[0] = m[(r[8] << 8 | r[9]) + 3]
        self.scenery.append((self.dist, alone(self.sim, r[10] << 8 | r[11])))
        r[0] = keep

    def figure(self, who, really=True):
        if not really:
            return
        r, m = self.sim.registers, self.sim.memory
        ix, iy = r[8] << 8 | r[9], r[10] << 8 | r[11]
        entry = S('local.plotter.bytes' if r[24] in (S('local.riders.bytes'), S('local.player.bytes')) else 'plotter.entry')
        if who == 'x':
            kind, a, w, h = 3, r[4] << 8 | r[5], r[0], r[2]
        else:
            kind, a, w, h = (1 + (m[iy] & 1) if who == 'r' else 0), m[ix + 3] | m[ix + 4] << 8, m[ix + 2] & 127, m[ix + 1] & 127
        dist = m[iy + 4] if who == 'r' else m[S('local.var.player.distance')]
        body = filled(self.first[a:a + w * h], w)
        self.figures.append((dist, kind, alone(self.sim, entry), alone(self.sim, entry, (a, body))))

    def ink(self):
        """Every figure's dots together, as the original has them in its buffer."""
        out = {}
        for _, _, ink, _ in self.figures:
            for y, v in ink.items():
                out[y] = out.get(y, 0) | v
        return out

    def picture(self, colour=True):
        """{row: [256 colour numbers]} the sprites have to show."""
        out = {}
        for dist, kind, ink, body in sorted(self.figures, key=lambda f: -f[0]):     # sorted() keeps the plots' order at one distance
            cut = {}
            for d, dots in self.scenery + [(-1, t) for t in self.texts]:
                if d < dist:
                    for y, v in dots.items():
                        cut[y] = cut.get(y, 0) | v
                        gone = (v & (ink.get(y, 0) | body.get(y, 0))).bit_count()
                        self.covered['text' if d < 0 else 'scenery'] += gone
            for y in set(ink) | set(body):
                i, b = ink.get(y, 0) & ~cut.get(y, 0), body.get(y, 0) & ~cut.get(y, 0)
                if i | b if colour else i:
                    line = out.setdefault(y, [0] * 256)
                    for x in range(256):
                        bit = 1 << (255 - x)
                        if i & bit:
                            line[x] = kind * 16 + 1
                        elif colour and b & bit:
                            line[x] = kind * 16 + 2
        return out


PLOTTER = (S('local.plotter.bytes'), S('local.plotter.end') + 5)         # its code: it writes its own operands


# written before they are read, by every plot and copy (update() with `more` updates in a row shows nothing comes of them): the stack
# pointer the plotter and the copier put away, and where a picture is turned and shifted
SCRATCH = tuple(range(S('local.var.stack'), S('local.var.stack') + 2)) + tuple(range(S('local.picture.copy'), S('local.picture.copy') + 256))


def without(memory, registers, chance):
    """The original's update with its figures' plots taken out: what the buffer and the screen of the patched one have to be."""
    m = list(memory)
    for name in ('local.riders.bytes', 'local.riders.dots'):
        m[S(name):S(name) + 3] = [0, 0, 0]
    for name in ('local.player.bytes', 'local.player.dots', 'local.extras.dots'):
        m[S(name)] = 0xC9
    q, draw = machine(m, registers), iter(chance)
    go(q, (SHOWN,), {S('local.chance'): lambda: q.registers.__setitem__(15, next(draw, 0))})
    return q


# what the game's interrupt routine keeps for itself (the tune's place, the sounds' counters, what it sends to the AY, its way back, its stack): with interrupts these
# run on with their number, in the original too
IRQ_VARS = tuple(a for x, y in ((0x643A, 0x643B), (0x6460, 0x6460), (0x6524, 0x6525), (0x6560, 0x6590), (0x67FB, 0x6800), (0x6817, 0x6837),
                                (0x6852, 0x6852)) for a in range(x, y + 1))


def compare(c, o, p, n, plots, want, tpl, tag, colour=True, irq=False):
    """The two machines after one update. want: the one of without()."""
    a, b, sp = o.memory, p.memory, o.registers[12]
    for i in CMP:
        if o.registers[i] != p.registers[i]:
            c['%s: register %d!' % (tag, i)] += 1
    if n.slots != {1: HOOK_PAGE, 6: 0, 7: 1}:
        c['%s: pages left %s!' % (tag, n.slots)] += 1
        return
    if n.nr[7] & 3:
        c['%s: speed left!' % tag] += 1
    skip = set()
    for at, _, new in tpl.patch.sites:
        skip.update(range(at, at + len(new)))
    covered = any(d < f[0] for f in plots.figures for d, _ in plots.scenery)
    c['updates with a text over the picture'] += bool(plots.texts)
    skip.update(SCRATCH)
    if covered:                         # a piece drawn again leaves the plotter's own operands as that piece's
        skip.update(range(*PLOTTER))
    if irq:
        skip.update(IRQ_VARS)
    if a[0x5800:BUFFER] != b[0x5800:BUFFER] or a[ROWS:] != b[ROWS:]:
        for at in list(range(0x5800, BUFFER)) + list(range(ROWS, 0x10000)):
            if a[at] != b[at] and at not in skip and not sp - 120 <= at < sp:
                c['%s: memory %04X!' % (tag, at)] += 1
    if b[BUFFER:ROWS] != want.memory[BUFFER:ROWS]:
        c['%s: buffer!' % tag] += 1
    if b[0x4000:0x5800] != want.memory[0x4000:0x5800]:
        c['%s: screen!' % tag] += 1
    c['colour cells'] += 768
    c['colour cells unlike the original\'s'] += sum(x != y for x, y in zip(a[0x5800:0x5B00], b[0x5800:0x5B00]))
    want, got = plots.picture(colour), n.picture()
    for k, v in plots.covered.items():
        c['dots covered by %s' % k] += v
    if want != got:
        c['%s: sprites!' % tag] += 1
        c['%s: sprite dots off' % tag] += sum(x != y for r in set(want) | set(got) for x, y in zip(want.get(r, [0] * 256), got.get(r, [0] * 256)))
    c['sprite dots'] += sum(1 for r in want.values() for x in r if x)
    c['figures'] += len(plots.figures)
    c['pieces of scenery'] += len(plots.scenery)
    c['updates with a covered figure'] += covered


def update(tpl, memory, registers, seed=0, irq=None, colour=True, over=True, original=None):
    """One update, from the first plot to behind the copy, in both. -> Counter; keys ending in ! are failures.
    original: the original's memory where an option changes a byte of the game."""
    c, rng = Counter(updates=1), random.Random(seed)
    original = original or memory
    o = machine(original, registers)
    plots = Plots(o, tpl.first)
    chance = []                         # the game's one random number, from R: the same in both
    plots.at[S('local.chance')] = lambda: chance.append(o.registers[15])
    t0 = o.registers[25]
    go(o, (SHOWN,), plots.at)
    p, n = next_from(tpl, memory, registers, rng)
    start = n.now()
    draw = iter(chance)
    speeds = Counter()
    go(p, (SHOWN,), {S('local.chance'): lambda: p.registers.__setitem__(15, next(draw, 0)), SOUND: lambda: speeds.update([n.nr[7] & 3])}, irq=irq)
    if set(speeds) - {0}:
        c['update: the sound loop at another speed!'] += 1
    c['rounds of the sound loop'] += speeds[0]
    c['falls'] += len(chance)
    if irq:
        c['with interrupts'] += 1
    compare(c, o, p, n, plots, without(original, registers, chance), tpl, 'update', colour, bool(irq))
    if not irq:
        c['T original'] += o.registers[25] - t0
        c['T patched'] += round(n.now() - start)
        off = round(n.now() - start) - (o.registers[25] - t0)
        c['T off, most'] = 0
        c['worst'] = 0
        c.late = off
    if over and not irq:                # play could end here: the picture has to be the original's then
        regs = list(p.registers)
        p.registers[24] = S('local.over.entry')
        go(p, (S('local.over.go'),))
        if o.memory[0x4000:0x5800] != p.memory[0x4000:0x5800]:
            c['end of play: the picture is not the original\'s!'] += 1
        if n.picture():
            c['end of play: sprites left!'] += 1
        if [p.registers[i] for i in range(2, 13)] != regs[2:13] or p.registers[0]:
            c['end of play: registers!'] += 1
    return c


def paced(tpl, memory, registers, phase=0):
    """One update of both with the interrupts of a 48K. -> T of the original, T of the patched one, in 3.5 MHz T"""
    r = list(registers)
    r[25] = phase
    o = machine(memory, r)
    go(o, (SHOWN,), clock=lambda: o.registers[25])
    p, n = next_from(tpl, memory, r)
    n.real, n.t_last = float(phase), p.registers[25]
    go(p, (SHOWN,), clock=n.now)
    return o.registers[25] - phase, n.now() - phase


def in_a_row(tpl, memory, registers, updates=12, timed=False):
    """This many updates one after the other from a recorded state, nothing pressed. Without interrupts: everything the same at each one's end but
    the figures (the buffer is the next update's by then). timed: with them, the time alone. -> Counter, T original, T patched"""
    c, r = Counter(), list(registers)
    r[25], r[26] = 0, 1 if timed else 0
    o = machine(memory, r)
    p, n = next_from(tpl, memory, r)
    clocks = ((lambda: o.registers[25]), n.now) if timed else (None, None)
    skip = set(SCRATCH) | set(range(*PLOTTER)) | {a + i for a, _, new in tpl.patch.sites for i in range(len(new))}
    done = 0
    for k in range(updates):
        for at in (SHOWN, RIDERS):
            chance = []
            ends = (at, S('local.over.entry'), S('local.over.go'))
            go(o, ends, {S('local.chance'): lambda: chance.append(o.registers[15])}, clock=clocks[0])
            draw = iter(chance)
            go(p, ends, {S('local.chance'): lambda: p.registers.__setitem__(15, next(draw, 0))}, clock=clocks[1])
        if o.registers[24] != RIDERS or p.registers[24] != RIDERS:
            break
        done += 1
        if not timed:
            a, b, sp = o.memory, p.memory, o.registers[12]
            bad = [i for i in range(0x5800, 0x10000) if a[i] != b[i] and i not in skip and not sp - 120 <= i < sp]
            if bad:
                c['in a row: memory %04X (update %d)!' % (bad[0], k)] += 1
                break
            if any(o.registers[i] != p.registers[i] for i in CMP):
                c['in a row: registers (update %d)!' % k] += 1
    c['updates in a row'] = done
    return c, o.registers[25], n.now()


# ---- what the recording does not reach
def pictures(m):
    """{address: (bytes a row, rows)} of every figure's picture, from the game's tables."""
    out = {}
    for base, each, n, k in ((S('gfx.table'), 21, 7, 5), (S('local.player.table'), 9, 10, 1)):
        for i in range(n):
            for v in range(k):
                a = base + each * i + 1 + 4 * v
                out[m[a + 2] | m[a + 3] << 8] = (m[a + 1] & 127, m[a] & 127)
    for a, w in (('a', 5), ('b', 3)):
        at = S('local.extras.dust.' + a)
        out[m[at + 1] | m[at + 2] << 8] = (m[at + 4], m[at + 5])
    a, b = S('local.extras.splash.a'), S('local.extras.splash.b')
    out[m[a + 1] | m[a + 2] << 8], out[m[b + 1] | m[b + 2] << 8] = (m[a + 4], m[a + 5]), (m[a + 4], m[b + 4])
    return out


def setup_test(patch, first):
    """The shapes and the copies the set-up makes, against a fill of our own."""
    c, m = Counter(), first
    tpl, want = Template(patch, first), bytearray(first)
    for a, (w, h) in pictures(m).items():
        want[a:a + w * h] = filled(m[a:a + w * h], w)
        c['shapes'] += 1
    if bytes(tpl.pages[SHAPE6]) != bytes(want[0xC000:0xE000]):
        c['set-up: shapes at C000!'] += 1
    for page, src in ((INK7, m), (SHAPE7, want)):
        got = tpl.pages[page]
        if got[:0xB00] != bytes(src[0xE000:0xEB00]) or any(got[0xB00:0x1E00]):
            c['set-up: page %d!' % page] += 1
    if any(tpl.left[S('start.tail') - 0x4000:S('start.tail') - 0x4000 + 168]):
        c['set-up: the start-up code is still there!'] += 1
    if tpl.regs != {0x15: 1, 0x4B: 0, 0x43: 0}:
        c['set-up: registers!'] += 1
    return c


def stage_test(tpl, memory, registers):
    """A new stage: the rows' addresses in the copies, the registers kept."""
    c, rng = Counter(stages=1), random.Random(3)
    m = bytearray(memory)
    m[ROWS:ROWS + 384] = bytes(rng.randrange(256) for _ in range(384))
    p, n = next_from(tpl, memory, registers, rng)
    p.memory[ROWS:ROWS + 384] = list(m[ROWS:ROWS + 384])
    p.registers[24] = S('local.stage.call')
    was = list(p.registers)
    go(p, (S('local.stage.entry'),))
    if any(bytes(n.pages[k][0x1E00:0x1F80]) != bytes(m[ROWS:ROWS + 384]) for k in (INK7, SHAPE7)):
        c['stage: rows!'] += 1
    if [p.registers[i] for i in range(12)] != was[:12] or p.registers[12] != was[12] - 2 or n.slots != {1: HOOK_PAGE, 6: 0, 7: 1} or n.nr[7] & 3:
        c['stage: registers!'] += 1
    if n.picture():
        c['stage: sprites left!'] += 1
    return c


def full_test(tpl, memory, registers, what):
    """A list that is full: the figures are drawn as the game draws them; a piece of scenery not noted covers nothing."""
    c = Counter({'lists full': 1})
    o = machine(memory, registers)
    plots = Plots(o, tpl.first)
    chance = []
    plots.at[S('local.chance')] = lambda: chance.append(o.registers[15])
    go(o, (SHOWN,), plots.at)
    p, n = next_from(tpl, memory, registers)
    sym, m, draw = tpl.patch.syms, p.memory, iter(chance)
    m[sym['v_fresh']] = 0
    if what == 'tiles':
        m[sym['n_tile']] = MAXTILE
    elif what == 'store':
        end = sym['STORE_END'] - 3
        m[sym['v_store']:sym['v_store'] + 2] = [end & 255, end >> 8]
    else:
        m[sym['n_scn']] = 32
        for i in range(32):
            m[sym['scns'] + sym['SCN'] * i] = 255                   # farther than anything
        plots.scenery = []
    go(p, (SHOWN,), {S('local.chance'): lambda: p.registers.__setitem__(15, next(draw, 0))})
    if what == 'scenery':
        if n.picture() != plots.picture():
            c['full scenery list: sprites!'] += 1
    elif n.picture() or p.memory[BUFFER:ROWS] != o.memory[BUFFER:ROWS] or p.memory[0x4000:0x5800] != o.memory[0x4000:0x5800]:
        c['full %s: not as the original draws it!' % what] += 1
    if any(o.registers[i] != p.registers[i] for i in CMP):
        c['full %s: registers!' % what] += 1
    return c


def beeper_test(tpl, memory, registers, seed, original=None):
    """Interrupts at any instruction, far more often than they come: the picture the same, the game's sound loop at the game's speed."""
    rng = random.Random(seed)
    r = list(registers)
    r[26] = 1
    return update(tpl, memory, r, seed, irq=lambda: rng.randrange(20, 900), over=False, original=original)


class Keys(object):
    """Keys held (row, bit) and a pad's bits, and what goes to the ports."""
    G, H, Q = (0xFD, 4), (0xBF, 4), (0xFB, 0)

    def __init__(self, keys=(), pad=0):
        self.keys, self.pad, self.out = tuple(keys), pad, []

    def read_port(self, registers, port, *_):
        if port & 255 == 0x1F:
            return self.pad
        v = 0xFF
        for row, bit in self.keys if not port & 1 else ():
            if not port >> 8 & ~row & 0xFF:
                v &= ~(1 << bit)
        return v

    def write_port(self, registers, port, value, *_):
        if port & 0xFF == 0xFE or port in (0xFFFD, 0xBFFD):
            self.out.append((port, value))


def keys_test(tpl, memory, registers):
    """The six reads of the controls, with every key and every button alone and G and H together; and the pause."""
    c, rows = Counter(), [255 & ~(1 << i) for i in range(8)]
    calls = [x for x in SITES if x[2] == 'h_keys']
    held = [()] + [((r, b),) for r in rows for b in range(5)] + [(Keys.G, Keys.H), (Keys.G, Keys.H, Keys.Q)]
    for name, _, _ in calls:
        o, (p, n) = machine(memory, registers), next_from(tpl, memory, registers)
        for keys, pad in [(k, 0) for k in held] + [(k, 1 << b) for k in ((), held[1], held[-1]) for b in range(8)] + [((), 0x15)]:
            for m in (o, p):
                m.set_tracer(Keys(keys, pad if m is p else 0))
                m.registers[24] = S(name)
                go(m, (S(name) + 3,))
            want = o.registers[4] & (0xDF if Keys.G in keys and Keys.H in keys else 0xFF)
            for bit, to in enumerate((3, 2, 1, 0, 4, None, None, 5)):
                want |= 1 << to if to is not None and pad >> bit & 1 else 0
            c['controls'] += 1
            if p.registers[4] != want or [p.registers[i] for i in (2, 3, 5, 6, 7, 8, 9, 10, 11, 12)] != [o.registers[i] for i in (2, 3, 5, 6, 7, 8, 9, 10, 11, 12)]:
                c['the controls at %04X!' % S(name)] += 1

    def looks(m, script):
        """The pause with what is held at each look at the keys; -> how many looks it took"""
        done = [0]

        def look():
            done[0] += 1
            m.set_tracer(Keys(*script[min(done[0], len(script) - 1)]))
            if done[0] > 40:
                raise ValueError('the pause does not end')
        m.set_tracer(Keys(*script[0]))
        m.registers[24] = S('local.pause.call')
        go(m, (S('local.pause.call') + 3,), {S('keys.scan'): look})
        return done[0]
    none, h, g_h, q = ((), 0), ((Keys.H,), 0), ((Keys.G, Keys.H), 0), ((Keys.Q,), 0)
    for script, want in (([h, h, h, none, none, q], None), ([none, none, none, h], None), ([g_h], 0), ([h, h, h, g_h], 3), ([h, h, none, g_h], 3),
                         ([h, h, none, none, ((), 16)], 4), ([((), 128), ((), 128), none, ((), 1)], 3)):
        if want is None:
            want = looks(machine(memory, registers), script)
        c['pauses'] += 1
        if looks(next_from(tpl, memory, registers)[0], script) != want:
            c['the pause!'] += 1
    return c


def quiet(out):
    """What goes to the ports, with every volume of the AY chip 0"""
    reg, res = None, []
    for port, v in out:
        if port == 0xFFFD:
            reg = v
        elif port == 0xBFFD and reg in (8, 9, 10):
            v = 0
        res.append((port, v))
    return res


def sound_test(patch, first, memory, registers, interrupts=24):
    """The game's interrupt routine while the game runs and while a hook does, the two tunes from their start, and a crash to its end. "AY sound": the same
    values to the same ports as the original on a 128K; without it as on a 48K, and nothing to hear from the AY chip."""
    c = Counter()
    for options, ay in (((), 0xFF), (('AY sound',), 0)):
        tpl, name = Template(Patch(options), first), 'AY' if options else 'beeper'
        for tune in (None, 1, 2):
            m, r = list(memory), list(registers)
            if tune:
                m[S('local.var.tune.on')], m[S('local.var.tune.go')], m[S('local.var.over')] = 0, 1, tune
            o, (p, n) = machine(m, r), next_from(tpl, m, r)
            o.memory[S('local.var.ay')] = ay
            for k in range(interrupts + 24):
                sent = []
                for s in (o, p):
                    if s is p:
                        s.memory[tpl.patch.syms['v_busy']] = k & 1
                    regs, log = list(s.registers), Keys()
                    s.set_tracer(log)
                    if k > interrupts:                  # and what the game does once an update until it is over
                        sp = s.registers[12] = regs[12] - 2
                        s.memory[sp], s.memory[sp + 1] = 0x86, 0xA1
                        s.registers[24] = S('local.sound.fade')
                        go(s, (0xA186,))
                    elif k == interrupts:               # a crash
                        s.registers[24] = S('local.sound.hit')
                        go(s, (0xA186,))
                    else:
                        s.registers[26] = 1
                        if not s.accept_interrupt(s.registers, s.memory, regs[24]):
                            raise ValueError('no interrupt')
                        go(s, (regs[24],))
                    sent.append(log.out)
                c['interrupts of the sound'] += 1
                c['volumes set, %s' % name] += sent[0] != quiet(sent[0])
                if sent[1] != (sent[0] if options else quiet(sent[0])):
                    c['sound, %s: not the same!' % name] += 1
        m = list(memory)
        m[S('local.var.ay')] = ay
        x = beeper_test(tpl, memory, registers, ay, original=bytes(m))
        c.update({'sound by the %s, %s' % (name, k): v for k, v in x.items() if k.endswith('!')})
    return c


def unit_tests(patch, first, states, say=None):
    c = Counter()
    c.update(setup_test(patch, first))
    tpl, off = Template(patch, first), Template(Patch(('Original colours',)), first)
    if any(off.palette.get(k * 16 + 1) for k in range(4)):
        c['original colours: not black!'] += 1
    for i, (memory, registers) in enumerate(states):
        c.update(stage_test(tpl, memory, registers))
        for what in ('tiles', 'store', 'scenery'):
            c.update(full_test(tpl, memory, registers, what))
        x = beeper_test(tpl, memory, registers, i)
        c.update({k.replace('update:', 'interrupts:'): v for k, v in x.items() if k.endswith('!') or k == 'with interrupts'})
        x = update(off, memory, registers, i, colour=False)
        c.update({k.replace('update:', 'original colours:'): v for k, v in x.items() if k.endswith('!')})
        c['original colours'] += 1
        c.update(in_a_row(tpl, memory, registers, 6)[0])
        c.update(sound_test(patch, first, memory, registers))
    c.update(keys_test(tpl, *states[0]))
    return c


def negative_patches(patch=None):
    """{fault: patch with it}: what the check must not pass."""
    out = {}

    def fault(name, at, was, now):
        q = Patch()
        a = q.syms[at] - 0x2000 if isinstance(at, str) else at - 0x2000
        a = q.code.index(bytes(was), a)
        q.code[a:a + len(was)] = bytes(now)
        out[name] = q
    fault('nothing covers a figure', 'cover', [0x3A], [0xC9])
    fault('the nearest figure behind', 'sprites', [0xB9, 0x38], [0xB9, 0x30])
    fault('no shapes', 'shape', [0xCB, 0xB8], [0xC9, 0x00])
    fault('a register lost', 'h_show', [0xD9, 0xC5], [0x00, 0xC5])
    fault('old sprites stay', 'commit', [0xED, 0x92, 0x34], [0xED, 0x92, 0x35])
    fault('the copy left dirty', 'grab', [0xAF, 0x18], [0x00, 0x18])
    fault('a text covers nothing', 'h_text', [0x32], [0x3A])
    fault('scenery at a figure\'s distance covers it', 'cover', [0xB9, 0x30], [0xB9, 0x28])
    fault('page left mapped', 'cover1', [0xED, 0x91, 0x57, 1], [0xED, 0x91, 0x57, INK7])
    q = Patch()
    q.sites = [x for x in q.sites if x[0] != S('local.irq.in') and x[0] != S('local.irq.out')]
    out['the interrupt routine at 28 MHz'] = q
    return out


def negatives(first, states):
    """-> {fault: what caught it, or None}"""
    out = {}
    for name, q in negative_patches().items():
        hit = None
        try:
            tpl = Template(q, first)
            for i, (memory, registers) in enumerate(states):
                x = update(tpl, memory, registers, i)
                if name.startswith('the interrupt'):
                    x.update(beeper_test(tpl, memory, registers, i))
                hit = next((k for k in x if k.endswith('!')), None)
                if hit:
                    break
        except ValueError as e:
            hit = str(e)
        out[name] = hit
    return out


# ---- the whole recording
def _slice(work):
    patch, first, states, irq = work
    tpl, out, lates, where, kinds = Template(patch, first), Counter(), [], [], []
    for frame, memory, registers in states:
        try:
            c = update(tpl, memory, registers, seed=frame)
            lates.append(c.late)
        except ValueError as e:
            c = Counter({'%s!' % e: 1})
        out.update({k: v for k, v in c.items() if k not in ('worst', 'T off, most')})
        where += [(frame, k) for k in c if k.endswith('!')]
        kinds.append((c['dots covered by scenery'], c['dots covered by text']))
    return out, lates, where, kinds


JOBS = min(3, int(os.environ.get('NEXCLASH_WORKERS') or 3), os.cpu_count() or 1)


def recorded(rzx_path, stop=None, each=1, part=(0, 1)):
    """The states at the first plot of every update (`each`-th one) of the recording's updates in this part. -> first memory, states, frames, lost"""
    from . import rzx
    first, states, frame, seen = [], [], [0], [0]

    def at(pc, sim):
        if not first:
            first.append(bytes(sim.memory[0:65536]))
        k = seen[0]
        seen[0] += 1
        if k % each == 0 and k // each % part[1] == part[0]:
            states.append((frame[0], bytes(sim.memory[0:65536]), list(sim.registers[:29])))

    def end(sim):
        frame[0] += 1
    frames, lost = rzx.trace(str(rzx_path), [RIDERS], at, stop, on_frame_end=end)
    return first[0], states, frames, lost


def verify(patch, rzx_path, stop=None, collect=0, progress=None, each=1, part=(0, 1)):
    """Every update of the recording (of its first `stop` frames) -> (Counter, examples, states)."""
    import multiprocessing
    first, states, frames, lost = recorded(rzx_path, stop, each, part)
    count, lates, examples, seen = Counter(frames=frames), [], {}, []
    if lost:
        count['the recording lost its way: %s!' % lost] += 1
    jobs = [(patch, first, states[i:i + 25], None) for i in range(0, len(states), 25)]
    with multiprocessing.get_context('spawn').Pool(JOBS) as pool:
        for i, (c, late, where, kinds) in enumerate(pool.imap(_slice, jobs)):
            count.update(c)
            seen += kinds
            for frame, k in where:
                examples.setdefault(k, []).append(frame)
            lates += late
            if progress:
                progress(frames * (i + 1) // len(jobs))
    lates.sort()
    if lates:
        count['pace: T later than the original, median'] = lates[len(lates) // 2]
        count['pace: most early'], count['pace: most late'] = lates[0], lates[-1]
    # for the unit tests and the planted faults: the updates with the most dots covered by a text and by scenery, then some of all
    order = [max(range(len(seen)), key=lambda i: seen[i][k]) for k in (1, 0)] if seen else []
    text, scene = (sorted((i for i in range(len(seen)) if seen[i][k]), key=lambda i: -seen[i][k]) for k in (1, 0))
    order += text[1:3] + scene[1:3] + [i * (len(states) - 1) // max(1, collect - 1) for i in range(collect)]
    return count, examples, [states[i][1:] for i in dict.fromkeys(order)][:collect]


UNIT_STATES = 12                        # updates of the recording for the unit tests and the planted faults


def prove(rzx_path, say, quick=None, each=1, part=(0, 1)):
    """The recording, the unit tests, the planted faults. -> True: all as they have to be"""
    count, examples, states = verify(Patch(), rzx_path, quick, collect=UNIT_STATES, each=each, part=part)
    bad = [k for k in count if k.endswith('!')]
    say('Verify    : %s (%d frames, %d updates, %d figures, %d pieces of scenery; figures\' dots covered: %d by scenery, %d by a text)' % (
        'OK' if not bad else 'FAILED', count['frames'], count['updates'], count['figures'], count['pieces of scenery'],
        count['dots covered by scenery'], count['dots covered by text']))
    say('Pace      : the first plot to the end of the copy: %+.2f %% over the recording; an update by itself %+d T (median), %+d to %+d' % (
        100.0 * (count['T patched'] - count['T original']) / max(1, count['T original']), count['pace: T later than the original, median'],
        count['pace: most early'], count['pace: most late']))
    for k in bad[:12]:
        say('  %s %d: frames %s' % (k, count[k], examples.get(k, [])[:8]))
    first = recorded(rzx_path, 700)[0]
    use = states
    units = unit_tests(Patch(), first, use)
    worse = [k for k in units if k.endswith('!')]
    from . import runchecks, visiblecheck
    visiblecheck.report(runchecks.RUN, 'all 768 colour cells of the screen after every update of the recording, the build\'s against the original\'s', count['colour cells'],
                        count['colour cells unlike the original\'s'], 0, 'one ink on one paper a band: the original draws its figures in the black of the scenery and writes no colour cell for them')
    say('Colour    : visible colour cells checked %d, unlike the original\'s %d' % (count['colour cells'], count['colour cells unlike the original\'s']))
    say('Units     : %s (%s)' % ('OK' if not worse else 'FAILED', ', '.join('%s %d' % (k, v) for k, v in sorted(units.items()))))
    tpl = Template(Patch(), first)
    a = b = 0
    for memory, registers in use:
        _, x, y = in_a_row(tpl, memory, registers, 12, timed=True)
        a, b = a + x, b + y
    say('Pace      : %+.3f %% over %d runs of up to 12 updates in a row with the interrupts of a 48K' % (100.0 * (b - a) / a, len(use)))
    caught = negatives(first, use)
    missed = [k for k, v in caught.items() if not v]
    runchecks.negatives(runchecks.RUN, {k: 'caught' if v else 'missed' for k, v in caught.items()})
    say('Negatives : %s (%d of %d planted faults caught%s)' % ('OK' if not missed else 'FAILED', len(caught) - len(missed), len(caught),
                                                              '; not: ' + ', '.join(missed) if missed else ''))
    return not (bad or worse or missed) and count['updates'] > 0 and abs(b - a) < 0.005 * a


def boot_check(nex, z80, patch):
    from . import nextboot
    _, at, n = nextboot.tail_of(str(nex))
    return sum((nextboot.check(str(nex), str(z80), patch, tail=(at, at + n), nexload=how) for how in (False, True)), [])


def auto(a, z80, name, out, say):
    """The plain .nex, the build, the build in the original's colours; all booted; every recording checked."""
    import hashlib
    import json
    from . import tailplace, z80tonex
    say('Game      : %s' % name)
    say('Engine    : enduro_racer (riders, vehicles, player and dust as sprites in colours of their own; the original\'s pace)')
    at, ok = os.path.join(str(out), name), True

    def told(kind, path, bad):
        with open(path, 'rb') as f:
            data = f.read()
        say('%-10s: %s  %s  boot %s' % (kind, os.path.basename(path), hashlib.md5(data).hexdigest(), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
        return data, not bad
    plain = tailplace.PlainAltrom(keep_printer_buffer=True)
    plain.tail_addr = Patch.tail_addr
    z80tonex.convert(str(z80), at + '.nex', None, True, quiet=True, patch=plain, keep_printer_buffer=True)
    ok &= told('Plain', at + '.nex', sum((tailplace.boot_check(at + '.nex', str(z80), plain, nexload=how) for how in (False, True)), []))[1]
    build(z80, at + '_sprites.nex')
    base, booted = told('Sprites', at + '_sprites.nex', boot_check(at + '_sprites.nex', z80, Patch()))
    ok &= booted
    sets = {}
    for line in OPTIONS:
        path = '%s_%s.nex' % (at, line.lower().replace(' ', '_'))
        build(z80, path, [line])
        data, booted = told('Colours', path, boot_check(path, z80, Patch([line])))
        changed = sum(x != y for x, y in zip(base, data)) if len(base) == len(data) else -1
        ok &= booted and changed == CHANGED[line]
        say('Colours   : "%s": the build with %d byte(s) changed%s' % (line, changed, '' if changed == CHANGED[line] else ', NOT %d' % CHANGED[line]))
        sets[line] = os.path.basename(path)
    with open(at + '_outputs.json', 'w') as f:
        json.dump(dict(default=name + '_sprites.nex', plain=name + '.nex', colours=sets, toggles={}, other=[]), f, indent=1)
    for r in a.rzx or []:
        ok &= prove(r, say, getattr(a, 'quick', None))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok


def main(argv=None):
    ap = argparse.ArgumentParser(prog='python -m nexclash.enduro_racer', description=__doc__.split('\n')[0])
    ap.add_argument('z80', nargs='?')
    ap.add_argument('out', nargs='?')
    ap.add_argument('--check', metavar='RZX')
    ap.add_argument('--quick', type=int, metavar='FRAMES')
    ap.add_argument('--each', type=int, default=1, help='every n-th update only')
    ap.add_argument('--part', default='0/1')
    ap.add_argument('--start', action='store_true', help='write the start state nxc.py make --start takes, not a .nex')
    ap.add_argument('--option', action='append', default=[], choices=sorted(OPTIONS))
    a = ap.parse_args(argv)
    if a.check:
        ok = prove(a.check, print, a.quick, a.each, tuple(int(x) for x in a.part.split('/')))
        print('Result    : %s' % ('PASSED' if ok else 'FAILED'))
        return 0 if ok else 1
    if not a.out:
        ap.error('a .z80 and an output file, or --check')
    if a.start:
        start_state(a.z80, a.out)
    else:
        build(a.z80, a.out, a.option)
    print('written', a.out)
    return 0


if __name__ == '__main__':
    sys.exit(main())
