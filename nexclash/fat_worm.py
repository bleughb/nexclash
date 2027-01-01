"""Fat Worm Blows a Sparky (Durell, 1986, 48K): modern controls, a steady speed and smooth scrolling. No colour work: the game draws black on one colour.

    python -m nexclash.fat_worm TAPE.z80 OUT.nex [--option NAME ...]     the state after the tape (tap2sna.py) -> a .nex
    python -m nexclash.fat_worm --start TAPE.z80 START.z80               the start state nxc.py make --start takes

    python -m nexclash.fat_worm --check RECORDING.rzx                    the checks: the whole recorded game, the unit cases, planted faults

asm/fat_worm_hooks.asm says what each hook does, games/fat_worm.md what was measured. `stretch` plays the original and the patched
game side by side from a list of the player's controls and compares their memory, sound and pictures at every pass."""
import argparse
import collections
import functools
import itertools
import os
import sys
from collections import Counter

from . import enginekit, hooklib, hwaddr, runchecks, scenerypaint, sitetable, visiblecheck

RECORD = 'fat_worm'
T = sitetable.load(RECORD)
S = T.site
NO_SPRITES = True                      # the game draws black on bright green: no figure is a sprite, only the scenery map is asked
scenery_map = scenerypaint.ula_map     # the picture is lines, no tile map: the 768 colour cells
START, STACK, TAIL_ADDR = S('start.entry'), S('buffer.base'), S('local.vars.first')
UNPACKED_PC = S('local.start.on')      # where the build's own start (`start`, in the place of the game's first two instructions) goes on in the game: the
#                                        start-up code at TAIL_ADDR is cleared by then (nextboot.rom_paths)
LOOP = S('main.loop')                  # the top of the game's loop
LOOK = S('local.loop.map')             # in it, just after its look at the controls
TURN, CLEAR, SHOW = S('local.loop.turn'), S('local.loop.clear'), S('local.loop.show')      # in it: the calls round the in-betweens
CMP = tuple(hooklib.CMP)               # at the loop's top with every line off: all but R, which the game never reads, T and MEMPTR
CMP_LINES = (hooklib.SP,)              # with a line on: the others are loaded again before they are read (tools/deadcheck.py; games/fat_worm.md)
HOOK_BANK = 11                         # the hooks' own, its lower half at 0x2000 in play
STACK_LOW = S('local.stack.low')       # what is left under the stack is not compared from here up
KEYS = S('local.keys.table')
SAVED_SP = S('local.var.stack')
VARS_PAGE = S('local.vars.page')
CONTROLS, STATE, PASSES, PARTS = S('local.var.controls'), S('local.var.state'), S('local.var.passes'), S('local.var.parts')
SPINDLES, SPARKIES, OBJECTS = S('local.var.spindles'), S('local.var.sparkies'), S('local.objects.count')
FIRED, FIRE_HELD, SOUND_CLEAR = S('local.var.fired'), S('local.var.fire.held'), S('local.var.sound.clear')
SCENERY, LIST, LIST_END = S('local.scenery'), S('local.objects.list'), S('local.objects.end')
BODY, WORM, NEW_THINGS = S('local.body'), S('local.worm'), S('local.turn.new')
PICTURE_CELLS, GREEN = 16 * 32, 0x44     # the picture is the screen's upper two thirds, black on bright green; the map and the counters are below it
JOBS = min(8, int(os.environ.get('NEXCLASH_WORKERS') or 8), os.cpu_count() or 1)


def load_profile():
    return enginekit.load_profile(RECORD)


def is_fat_worm(snap):
    return T.accepts(snap)


def _jp(name, op=0xC3):
    return lambda sym: bytes([op, sym[name] & 255, sym[name] >> 8])


def _is(*data):
    return lambda sym: bytes(data)


def _site(name, named, new):
    return name, S(named), T.expected(named) or None, new


# name, address, the game's bytes (the ones that change and often some after them), ours
SITES = (
    _site('move', 'local.loop.move', _jp('s_move', 0xCD)),
    _site('things', 'local.loop.things', _jp('s_things', 0xCD)),
    _site('turn', 'local.loop.turn', _jp('s_turn', 0xCD)),
    _site('clear', 'local.loop.clear', _jp('s_clear', 0xCD)),
    _site('draw', 'local.loop.draw', _jp('s_draw', 0xCD)),
    _site('show', 'local.loop.show', _jp('s_show', 0xCD)),
    _site('map', 'local.loop.map', _jp('s_map', 0xCD)),
    _site('bugs', 'local.bugs.test', _jp('s_bugs')),
    _site('drawn', 'local.draw.each', _jp('s_drawn')),
    _site('controls', 'local.controls.read', lambda sym: _jp('k_read')(sym) + b'\0'),
    # code that never runs again, as the sites before it take its place: zeros for the menu in play, and the hooks' variables
    _site('joystick', 'local.controls.joystick', _is(*bytes(33))),
    _site('keys halted', 'local.halted.key', _is(0xFF, 0, 0, 0xFF, 0, 0)),
    _site('halted', 'local.halted.entry', _jp('h_key')),
    _site('title', 'local.title.entry', _jp('t_key')),
    _site('notice', 'local.notice.entry', _jp('n_key')),
    _site('start', 'start.entry', _jp('start')),
    # the keys: burper M (1), halt ENTER (H), quit X (G), so that G and H are free for the menu; Q A O P SPACE stay
    _site('keys', 'local.keys.table', _is(0x17, 0x10, 0x20, 0x21)),
    _site('key name burper', 'local.text.burper', _is(ord('M'))),
    _site('key name halt', 'local.text.halt', _is(0x84)),
    _site('key name quit', 'local.text.quit', _is(ord('X'))),
    _site('pad on', 'local.text.kempston', _is(14)),
    _site('start line', 'local.text.start', _is(*b'0/B S')),
    # bytes the program that loads the game leaves behind, different in each file of it and never read: a value none of them has
    _site('print place', 'local.print.place', _is(*b'\x55' * 2)),
    _site('loader end', 'local.loader.end', _is(*b'\x55' * 20)),
    _site('loader stack', 'local.loader.stack', _is(*b'\x55' * 48)),
)
# sites only the start runs: in play the game's object list, its stack and its drawing buffer are there
ONCE = ('notice', 'start', 'print place', 'loader end', 'loader stack')
INTERIORS = {a + k: a for n, a, _old, _new in SITES[:9] for k in (1, 2)}      # the calls and jumps that others take the place of
# the menu's lines: name -> [(address or symbol, the byte in the build, the byte with it on)]
CHEATS = {
    'Bugs cannot kill': [('opt_none', 0xCA, 0)],
    'Infinite sparkies': [(S('local.shot.cost'), 0x3D, 0x00), (S('local.burp.cost'), 0x01, 0x00)],
    '10 spindles open the disk': [(S('local.spindles.needed'), 50, 10)],
    'Harder: 3 bugs kill': [('opt_three', 0x0D, 0)],
    'Harder: fewer sparkies': [(S('local.sparkies.start'), 20, 10), (S('local.sparkies.found'), 5, 2)],
    'Harder: faster game': [('opt_fast', 0x57, 0)],
}
TOGGLES = {
    'Enhanced speed': [('opt_speed', 0xB1, 0)],
    'Enhanced scrolling': [('opt_smooth', 0x80, 0)],
    'Let go to brake': [('opt_hold', 0x32, 0)],
}
OPTIONS = dict(CHEATS, **TOGGLES)
TOGGLES_SAID = {
    'Enhanced speed': 'a step of the game every 6 frames, as the original in its light scenes (off: its own pace, 4 to 20 frames)',
    'Enhanced scrolling': 'that pace, and up to two pictures more between two steps, drawn by the game\'s own routines',
    'Let go to brake': 'the worm brakes when the key for faster is let go (off: it keeps its speed, as in the original)',
}


class Patch(object):
    """The hooks and the sites, for z80tonex.convert. options: names of OPTIONS to have on."""
    name = 'fat_worm'
    uses_printer_buffer = False
    slot1 = altrom = setup_call = None
    stub_extra = hook_page_data = b''
    tail_addr = TAIL_ADDR

    def __init__(self, options=(), profile=None):
        hooks = (profile or load_profile())['hooks']
        self.syms = {k: int(v, 16) for k, v in hooks['syms'].items()}
        self.org, self.code = self.syms['hooks_org'], bytes.fromhex(hooks['hooks'])
        self.extra_banks = {HOOK_BANK: self.code.ljust(hwaddr.BANK_SIZE, b'\0')}
        self.start = bytes.fromhex(hooks['start'])
        self.sites = [(a, old, new(self.syms)) for n, a, old, new in SITES]
        self.once = {a for n, a, _, _ in SITES if n in ONCE} | {self.syms['start']}
        self.lines = tuple(options)
        self.options = [(self.address(a), old, new) for o in options for a, old, new in OPTIONS[o]]

    def address(self, a):
        return a if isinstance(a, int) else self.syms[a]

    def writes(self, peek, play=False):
        """[(address, bytes)] over the game's memory, each site's own bytes checked first. play: a game in play, without ONCE."""
        out = [(self.org, self.code)]
        for a, old, new in self.sites:
            if play and a in self.once:
                continue
            if old is not None and bytes(peek(a + i) for i in range(len(old))) != old:
                raise ValueError('not the game\'s bytes at $%04X' % a)
            out.append((a, new))
        if not play:
            out.append((self.syms['start'], self.start))
        own = dict((a + i, b) for a, data in out for i, b in enumerate(data))
        for a, old, new in self.options:
            if own.get(a, peek(a)) != old:
                raise ValueError('an option does not find its byte at $%04X' % a)
            out.append((a, bytes([new])))
        return out

    def apply(self, snap):
        for a, data in self.writes(enginekit.peek(snap)):
            if a == self.org:
                continue                # a bank of its own (extra_banks), which `start` maps there
            for i, b in enumerate(data):
                bank = {1: 5, 2: 2, 3: 0}[(a + i) // hwaddr.BANK_SIZE]
                page = bytearray(snap.banks[bank])
                page[(a + i) % hwaddr.BANK_SIZE] = b
                snap.banks[bank] = bytes(page)
        snap.pc, snap.sp, snap.border = START, STACK, 1


def start_state(tape_z80, out):
    """The state after the tape as the loader leaves it: at the game's first instruction, its stack at STACK, the border blue."""
    from skoolkit.snapshot import Snapshot, write_snapshot
    ram = list(Snapshot.get(tape_z80).ram(-1))
    write_snapshot(out, ram, ['pc=%d' % START, 'sp=%d' % STACK, 'i=63', 'iy=%d' % (hwaddr.SYSVARS + 0x3A)], ['border=1', 'im=1', 'iff=0'])


def build(z80, out, options=(), browser=False):
    """The .nex with these lines on. browser: it can be started from the Next's Browser too, whose NEXLOAD writes over 0x5B00-0x5BFF, where the
    game keeps wall patterns: the start-up code puts them back. (NexClash's own loader leaves them as they are and needs no such code.)"""
    from . import z80tonex
    z80tonex.convert(z80, out, patch=Patch(options), quiet=True, keep_printer_buffer=browser)
    with open(out, 'rb') as f:
        nex = z80tonex.automap_off(f.read())
    with open(out, 'wb') as f:
        f.write(nex)
    return out


# ---- the check
GAME_PAGES = {2: 10, 3: 11, 4: 4, 5: 5, 6: 0, 7: 1}      # the game's 8K pages, by slot
WAIT = 1.24                            # what a T-state at 28 MHz takes with the memory waits of the Next's older cores, measured in OverSpec


class Ports(object):
    """The keyboard with the control bits `want` held, and what the hooks use of a Next: the video line, by the time that has gone (the
    clock's speed, NextREG 7, counted), the memory pages (NextREG 0x52 to 0x57) and the DMA. log: a (time, NextREG, value, PC) for
    each speed and page change; time in T-states at 3.5 MHz."""

    def __init__(self, table, memory=None, wait=WAIT):
        self.want, self.table, self.reg, self.out = 0, table, 0, []
        self.memory, self.wait, self.fast, self.time, self.at = memory, wait, False, 0.0, None
        self.slots, self.pages, self.dma, self.log = dict(GAME_PAGES), {}, [], []

    def row(self, high):
        v = 0x1F
        for bit in range(8):
            if self.want >> bit & 1:
                code = self.table[7 - bit]
                if not high >> (7 - (code & 7)) & 1:
                    v &= ~(1 << (4 - (code >> 3)))
        return v | 0xA0

    def now(self, t):
        """The time at the simulator's T-state t."""
        if self.at is not None:
            self.time += (t - self.at) * (self.wait / 8 if self.fast else 1)
        self.at = t
        return self.time

    def read_port(self, registers, port, *_):
        if port == hwaddr.PORT_NEXT_REG_DATA:
            self.read = self.now(registers[25])
            line = int(self.read / 224) % 312
            return line >> 8 if self.reg == 0x1E else line & 255
        return 0 if port & 255 == 0x1F else self.row(port >> 8) if port & 1 == 0 else 0xFF

    def write_port(self, registers, port, value, *_):
        if port == hwaddr.PORT_NEXT_REG_SELECT:
            self.reg = value
        elif port == hwaddr.PORT_NEXT_REG_DATA:
            self.log.append((self.now(registers[25]), self.reg, value, registers[24]))
            if self.reg == 7:
                self.fast = value == 3
            elif 0x52 <= self.reg <= 0x57:
                self.page(self.reg - 0x50, value)
            else:
                raise ValueError('NextREG $%02X written at $%04X' % (self.reg, registers[24]))
        elif port & 255 == 0x6B:
            self.dma.append(value)
            if value == 0x87:
                p, self.dma = self.dma, []
                if p[:2] + p[6:11] + p[13:] != [0x83, 0x7D, 0x54, 2, 0x50, 2, 0xAD, 0xCF, 0x87]:
                    raise ValueError('a DMA programme that is not the hooks\' own')
                if not self.fast:
                    raise ValueError('a DMA copy at 3.5 MHz, which core 3.02.00 gets wrong')
                a, n, b = p[2] | p[3] << 8, p[4] | p[5] << 8, p[11] | p[12] << 8
                if min(a, b) < hwaddr.SCREEN or max(a, b) + n > 0x10000:
                    raise ValueError('a DMA copy out of the game\'s memory: %04X %04X %04X' % (a, b, n))
                self.memory[b:b + n] = bytes(self.memory[a:a + n])
                self.now(registers[25])
                self.time += 4 * n * (self.wait / 8 if self.fast else 1)
        elif port & 1 == 0:
            self.out.append(value)

    def page(self, slot, page):
        old, at = self.slots[slot], slot * 8192
        if old == page:
            return
        if page in self.slots.values():
            raise ValueError('page %d mapped twice' % page)
        self.pages[old] = bytes(self.memory[at:at + 8192])
        self.memory[at:at + 8192] = self.pages.pop(page, b'\xA5' * 8192)
        self.slots[slot] = page


class Side(object):
    """One of the two machines of a side by side run: the C simulator on a memory image, run a pass at a time. patch: it is the patched one,
    whose `shadows` is run first, as `start` does."""

    def __init__(self, memory, registers, table, patch=None, wait=WAIT):
        from skoolkit import CSimulator
        self.sim = CSimulator(bytearray(memory))
        self.memory = self.sim.memory          # its own copy, not the one given
        self.ports = Ports(table, self.memory, wait)
        self.sim.set_tracer(self.ports)
        if patch:
            under = bytes(self.memory[STACK_LOW:STACK])
            self.memory[STACK - 2:STACK] = bytes((LOOP & 255, LOOP >> 8))
            self.sim.registers[12], self.sim.registers[24] = STACK - 2, patch.syms['shadows']
            self.sim.run(stop=LOOP)
            self.memory[STACK_LOW:STACK] = under
        for i, v in enumerate(registers[:26]):
            self.sim.registers[i] = v
        self.ports.at = self.sim.registers[25]

    def step(self, want):
        self.ports.want, self.ports.out, self.ports.log = want, [], []
        self.sim.run(stop=LOOP)
        self.ports.now(self.sim.registers[25])


def patched(memory, patch):
    """A 64K memory image of the game in play -> the same with the patch in."""
    out = bytearray(memory)
    for a, data in patch.writes(lambda x: memory[x], play=True):
        out[a:a + len(data)] = data
    return out


def compared(patch):
    """The addresses stretch compares: all RAM (the drawing list, up to the stack's lowest place, too) but our own bytes, an option's, the saved SP at
    E9E6 and what is left below the stack."""
    skip = {SAVED_SP, SAVED_SP + 1} | set(range(STACK_LOW, STACK)) | {a for a, _, _ in patch.options}
    for name, a, old, new in SITES:
        if name not in ONCE:
            skip |= set(range(a, a + len(new(patch.syms))))
    runs, a = [], hwaddr.SCREEN
    for b in sorted(skip) + [0x10000]:
        if b > a:
            runs.append((a, b))
        a = max(a, b + 1)
    return runs


def word(m, a):
    return m[a] | m[a + 1] << 8


def bits(a, b):
    """How many pixels of two pictures differ."""
    return (int.from_bytes(a, 'big') ^ int.from_bytes(b, 'big')).bit_count()


def stretch(memory, registers, controls, counts=None, patch=None, wait=WAIT):
    """The original and the patched game from one memory image at the loop's top, with the same controls held at each pass (`controls`: a
    control byte a pass, as CONTROLS). At every pass: all of the memory the game uses (its picture, the screen and the drawing list too), the
    values the speaker gets, SP, and the pages and the speed put back. With a steady pace: the passes' pictures the same number of frames
    apart. With "Enhanced scrolling": every in-between shown is the model's (Drawing.between) for the frame it is shown in, pixel for
    pixel, and no more than 300 pixels further from the nearer of its two neighbours than those are from each other. counts: the
    recording's own (spindles, objects, sparkies, passes) when those were read, a pass each: the original here has to have the same.
    Every colour cell of the screen at each pass is part of that memory. -> (Counter, examples); keys ending in ! are differences."""
    patch = patch or Patch()
    lines = set(patch.lines)
    smooth = 'Enhanced scrolling' in lines
    frames = 5 if 'Harder: faster game' in lines else 6 if lines & {'Enhanced speed', 'Enhanced scrolling'} else 0
    old_table = memory[KEYS:KEYS + 8]
    new = patched(memory, patch)
    a, b = Side(memory, registers, old_table), Side(new, registers, new[KEYS:KEYS + 8], patch, wait)
    runs, count, examples, drawing, before, shown, shot = compared(patch), Counter(), [], Drawing(), None, None, patch.syms['shot']
    for n, want in enumerate(controls):
        if smooth:
            a.ports.want, a.ports.out = want & 0x7F, []
            a.sim.run(stop=TURN)
            start = bytes(a.memory)
            a.sim.run(stop=CLEAR)
            now = bytes(a.memory)
            a.sim.run(stop=LOOP)
        else:
            a.step(want & 0x7F)
        b.step(want & 0x7F)
        count['passes'] += 1
        if counts and n + 1 < len(counts):
            m = a.memory
            if (m[SPINDLES], word(m, PASSES)) != (counts[n][0], counts[n][3]):
                count['left the recording!'] += 1
        for lo, hi in runs:
            if a.memory[lo:hi] != b.memory[lo:hi]:
                count['memory!'] += 1
                at = [x for x in range(lo, hi) if a.memory[x] != b.memory[x]]
                examples.append((n, len(at), ['%04X %02X %02X' % (x, a.memory[x], b.memory[x]) for x in at[:6]]))
                break
        if a.ports.out != b.ports.out:
            count['sound!'] += 1
        if b.ports.slots != GAME_PAGES or b.ports.fast:
            count['pages or speed not put back!'] += 1
        count['sounds'] += bool(a.ports.out)
        if any(a.sim.registers[i] != b.sim.registers[i] for i in (CMP_LINES if frames else CMP)):
            count['registers!'] += 1
        cells, ours = (bytes(x.memory[hwaddr.ATTR:hwaddr.ATTR_END + 1]) for x in (a, b))
        count['visible: cells checked'] += len(cells)
        count['visible: cells unlike the original\'s'] += cells != ours and sum(x != y for x, y in zip(cells, ours))
        count['visible: cells of the picture not in its one colour'] += PICTURE_CELLS - cells[:PICTURE_CELLS].count(GREEN)
        if frames:
            # the frame this pass's own picture was shown in: `el` counts from line 128 of it
            last, shown = shown, round((b.ports.read / 224 - word(b.memory, patch.syms['el']) - 128) / 312)
            if last is not None and shown - last != frames:
                count['a picture %d frames after the last!' % (shown - last)] += 1
        if smooth:
            picture = bytes(a.memory[STACK:0x10000])
            for t, reg, page, pc in b.ports.log:
                if before and reg == 0x57 and page in (27, 28) and shot <= pc < shot + 16:
                    k = int((t / 224 - 128) // 312) - last
                    ways = PARTS_OF_WAY[frames]
                    got = bytes(b.ports.pages[page][0x1000:])
                    for w in sorted(ways, key=lambda x: abs(x - k)):
                        if drawing.between(start, before[0], now, ways[w]) == got:
                            count['in-betweens'] += 1
                            count['in-betweens a frame late'] += w != k
                            break
                    else:
                        count['in-between not the model\'s!'] += 1
                        examples.append((n, page, k))
                    if min(bits(got, before[1]), bits(got, picture)) > bits(before[1], picture) + 300:
                        count['stray pixels!'] += 1
            before = (now, picture)
        if len(examples) > 4:
            break
    return count, examples


PARTS_OF_WAY = {6: {2: 85, 3: 128, 4: 171, 5: 213}, 5: {2: 102, 3: 154, 4: 205}}      # frames a pass, the frame a picture is for: how far on it is, in 256ths
FAR = 24                               # units: further in one pass and it is another thing, or has jumped


class Drawing(object):
    """The original's own drawing, from any memory: what an in-between picture has to be."""

    def __init__(self):
        from skoolkit import CSimulator
        self.sim = CSimulator(bytearray(65536))
        self.sim.set_tracer(Ports(bytes(8)))

    def run(self, memory, a, b):
        self.sim.memory[0:65536] = bytes(memory)
        self.sim.registers[12], self.sim.registers[24] = STACK, a
        self.sim.run(stop=b)
        return bytearray(self.sim.memory)

    def between(self, before, p, q, part):
        """The picture `part` 256ths of the way from one pass to the next. p, q: the original's memory at each pass once AAF3 has run
        (CLEAR); before: at the second, as AAF3 begins. None: no in-between there. Worked out on its own, not as the hooks do it."""
        def on(a, b):                                   # from a to b
            return a + (abs(b - a) * part >> 8) * (1 if b > a else -1)

        def turn(d, n=65536):
            return (d + n // 2) % n - n // 2
        m = bytearray(q)
        m[VARS_PAGE:VARS_PAGE + 256] = before[VARS_PAGE:VARS_PAGE + 256]
        m[SOUND_CLEAR] = 0
        m[NEW_THINGS:NEW_THINGS + 7] = bytes(7)
        if p[PARTS] != q[PARTS] or word(q, PASSES) - word(p, PASSES) != 1:
            return None
        moves, done = [], []
        for a in (WORM, WORM + 2):
            x, d = word(p, a), turn(word(q, a) - word(p, a))
            if not -0x800 <= d < 0x800:
                return None
            y = on(x, x + d)
            moves.append((x + d) >> 16)
            done.append(y >> 16)
            m[a], m[a + 1] = y & 255, y >> 8 & 255
        if done != moves:
            if any(done):
                return None
            m[SCENERY:SCENERY + 26] = p[SCENERY:SCENERY + 26]

        def word_on(a):
            x, d = word(p, a), turn(word(q, a) - word(p, a))
            if abs(d) < FAR << 8:
                y = on(x, x + d)
                m[a], m[a + 1] = y & 255, y >> 8 & 255
        word_on(WORM + 10)
        corners = []
        for i in range(q[PARTS]):
            for o in (0, 2, 4):
                word_on(BODY + 16 * i + o)
            corners += [(a, on(p[a], q[a])) for a in range(BODY + 16 * i + 8, BODY + 16 * i + 16)]
        for a in range(LIST, word(q, LIST_END), 30):
            if q[a] in (0xF0, 0xE3):
                continue
            same = a < word(p, LIST_END) and p[a] == q[a]
            for square, place, move, over in ((2, 4, moves[0], done[0]), (3, 6, moves[1], done[1])):
                y = turn(q[a + square] + move, 256) << 16 | word(q, a + place)      # from the square the worm was in
                x = turn(p[a + square], 256) << 16 | word(p, a + place)
                if same and abs(turn(y - x, 1 << 24)) < FAR << 8:
                    y = on(x, x + turn(y - x, 1 << 24))
                m[a + square] = (y >> 16) - over & 255
                m[a + place], m[a + place + 1] = y & 255, y >> 8 & 255
            if same:
                word_on(a + 10)
                word_on(a + 12)
        m = self.run(m, TURN, CLEAR)
        for a, v in corners:
            m[a] = v
        return bytes(self.run(m, CLEAR, SHOW)[STACK:])


Recorded = collections.namedtuple('Recorded', 'memory registers controls counts frames lost')


@functools.lru_cache(maxsize=2)
def recorded(rzx_path, stop=None):
    """The recording's own game (its first `stop` frames): the memory and registers at its first pass, what the player held at each pass, and
    the game's own counts there (spindles, objects, sparkies, passes). Its last two passes, after the disk is taken, are left out."""
    from . import rzx
    first, held = [], []

    def at(pc, sim):
        m = sim.memory
        if pc == LOOP:
            if not first:
                first.extend((bytes(m[0:65536]), list(sim.registers[:26])))
        elif first:
            held.append((m[CONTROLS], m[SPINDLES], m[OBJECTS], m[SPARKIES], word(m, PASSES)))
    frames, lost = rzx.trace(rzx_path, [LOOK, LOOP], at, stop)
    if len(held) < 2 * CUT:
        raise ValueError('only %d passes of the game in %d frames of the recording' % (len(held), frames))
    return Recorded(first[0], first[1], [h[0] for h in held[:-2]], [h[1:] for h in held[:-2]], frames, lost)


CUT = 16                               # parts the recorded game is checked in, side by side
MIN_FRAMES = 4000                      # a quick run is at least as long: its first pass is at frame 353, and every planted fault shows by then


@functools.lru_cache(maxsize=2)
def parts(game_path, stop=None):
    """The recorded game cut in CUT: [(memory, registers, controls, counts)], each from where the original is by then."""
    game = recorded(game_path, stop)
    s, out = Side(game.memory, game.registers, game.memory[KEYS:KEYS + 8]), []
    at = [len(game.controls) * i // CUT for i in range(CUT + 1)]
    for i, want in enumerate(game.controls):
        if i in at:
            k = at.index(i)
            out.append((bytes(s.memory), list(s.sim.registers[:26]), game.controls[i:at[k + 1]], game.counts[i:at[k + 1]]))
        s.step(want & 0x7F)
    return out


def _stretch(work):
    patch, part, wait = work
    try:
        return stretch(*part, patch=patch, wait=wait)
    except ValueError as e:                     # the simulator's own refusal: a page mapped twice, a copy out of the game's memory
        return Counter({'%s!' % e: 1}), []


def _pool():
    import multiprocessing
    return multiprocessing.get_context('spawn').Pool(JOBS)


def verify(patch, rzx_path, stop=None, collect=0, progress=None, wait=WAIT):
    """The whole recorded game (of its first `stop` frames, MIN_FRAMES at least) with this patch, against the original: stretch() on every part.
    -> (Counter, examples {part: ...}, states [(memory, registers)], `collect` of them); keys ending in ! are failures."""
    stop = max(stop, MIN_FRAMES) if stop else None
    game, cut = recorded(str(rzx_path), stop), parts(str(rzx_path), stop)
    count, examples = Counter(frames=game.frames), {}
    if game.lost:
        count['the recording lost its way: %s!' % game.lost] += 1
    with _pool() as pool:
        for i, (c, ex) in enumerate(pool.imap(_stretch, [(patch, part, wait) for part in cut])):
            count.update(c)
            if ex:
                examples['part %d of %d' % (i + 1, CUT)] = ex
            if progress:
                progress(game.frames * (i + 1) // CUT)
    return count, examples, [part[:2] for part in cut[1::3]][:collect]


BUG_PARTS = tuple(BODY + 16 * i + 6 for i in range(4))      # the bugs on each of the worm's four parts


def unit_tests(patch, states, neg=True):
    """What the menu's lines do, from states of the recording: every set of parts with a bug on, with and without each line about bugs; a
    shot with and without 'Infinite sparkies'. neg: the same cases against a patch without the line, which have to fail. -> Counter,
    failures end in !"""
    c = Counter()

    def one(state, options, want, put, taken_out=False):
        p = Patch(patch.lines if taken_out else tuple(patch.lines) + tuple(options))
        m = patched(state[0], p)
        for a, v in put.items():
            m[a] = v
        s = Side(m, state[1], bytes(m[KEYS:KEYS + 8]), p)
        s.step(want)
        return s.memory

    def bugs(state, options, need, on, **k):
        m = one(state, options, 0, {STATE: 0, **dict(zip(BUG_PARTS, on))}, **k)
        # a bug that climbs on in this very pass is one more than was put there
        dead = bool(m[STATE] & 0x80)
        return dead == (sum(on) >= need) or dead and sum(on) == need - 1

    def shot(state, options, less, **k):
        return 40 - one(state, options, 0x20, {SPARKIES: 40, FIRE_HELD: 0, FIRED: 0, STATE: 0, OBJECTS: min(state[0][OBJECTS], 12)}, **k)[SPARKIES] == less
    for st in states:
        for options, need in ((), 4), (('Harder: 3 bugs kill',), 3), (('Bugs cannot kill',), 9), (('Bugs cannot kill', 'Harder: 3 bugs kill'), 9):
            for on in itertools.product((0, 1), repeat=4):
                c['bugs cases'] += 1
                if not bugs(st, options, need, on):
                    c['bugs: %d on, %s!' % (sum(on), ' + '.join(options) or 'no line')] += 1
        for options, less in ((), 1), (('Infinite sparkies',), 0):
            c['shot cases'] += 1
            if not shot(st, options, less):
                c['shot: not %d sparkies less, %s!' % (less, ' + '.join(options) or 'no line')] += 1
    if neg and states:
        for name, missed in (('Bugs cannot kill', bugs(states[0], ('Bugs cannot kill',), 9, (1, 1, 1, 1), taken_out=True)),
                             ('Harder: 3 bugs kill', bugs(states[0], ('Harder: 3 bugs kill',), 3, (0, 1, 1, 1), taken_out=True)),
                             ('Infinite sparkies', shot(states[0], ('Infinite sparkies',), 0, taken_out=True))):
            c['cases with the line taken out'] += 1
            if missed:
                c['negative: "%s" taken out is not seen!' % name] += 1
    return c


def negative_patches(patch=None):
    """Planted faults, each of which stretch has to catch: [(name, patch)]."""
    out = []

    def fault(name, options, was, now, site=None):
        p = Patch(options)
        if site:
            at = [n for n, _a, _o, _n in SITES].index(site)
            p.sites[at] = (p.sites[at][0], p.sites[at][1], now(p.syms))
        else:
            i = p.code.index(was)
            p.code = p.code[:i] + now + p.code[i + len(was):]
        out.append((name, p))

    def w(n):
        return bytes((n & 255, n >> 8))
    speed, smooth = ['Enhanced speed'], ['Enhanced scrolling']
    fault('one call made twice, another left out', [], None, lambda s: _jp('s_things', 0xCD)(s), 'turn')
    fault('the map never drawn again', [], None, lambda s: bytes(3), 'map')
    # (without the hook's own write the byte is still right: the game's routine has just put the held keys there)
    fault('the controls lost on their way to the game', [], b'\x79\x32' + w(CONTROLS), b'\xAF\x32' + w(CONTROLS))
    fault('the hook round the map does not call it', speed, b'\xCD' + w(S('local.map.entry')), bytes(3))
    fault('the sound of the clear spoiled', speed, b'\x3A' + w(SOUND_CLEAR), b'\x32' + w(SOUND_CLEAR))
    fault('a pass of 7 frames', speed, b'\x11' + w(6 * 312), b'\x11' + w(7 * 312))
    p = Patch(smooth)
    ways = p.syms['ways'] - p.org
    fault('the in-betweens a little too far on', smooth, p.code[ways:ways + 8], bytes(7) + b'\x01')
    lists = b'\x11' + w(SCENERY) + b'\x01\x1A\x00'
    fault('the scenery of the square before not used', smooth, lists + b'\xED\xB0', lists + bytes(2))
    things = b'\x21' + w(S('local.objects.block')) + b'\x11\x00\x48\x01'
    fault('the things from after the pass\'s own drawing', smooth, things + b'\x90\x03', things + b'\x01\x00')
    fault('a page of the game not put back', smooth, b'\x3E\x55\xED\x79\x04\x3E\x05', b'\x3E\x55\xED\x79\x04\x3E\x1A')
    return out


MODES = ([], ['Enhanced speed'], ['Enhanced scrolling'], ['Harder: faster game'], ['Enhanced scrolling', 'Harder: faster game'])
BUSY = (5, 7, 0)                       # the parts of the recording with the most going on: the planted faults are looked for there first


def negatives(rzx_path, stop=None):
    """-> {planted fault: caught or not}"""
    stop = max(stop, MIN_FRAMES) if stop else None
    cut, out = parts(str(rzx_path), stop), {}
    with _pool() as pool:
        for name, p in negative_patches():
            order = BUSY + tuple(i for i in range(CUT) if i not in BUSY)
            out[name] = any(any(k.endswith('!') for k in c) for i in range(0, CUT, 8)
                            for c, _ex in pool.imap(_stretch, [(p, cut[k], WAIT) for k in order[i:i + 8]]))
    return out


def prove(rzx_path, say, quick=None):
    """Everything a recording can show: the whole game with each of MODES, the unit cases, the planted faults. -> passed"""
    ok, seen, states = True, Counter(), []
    for lines in MODES:
        c, ex, states = verify(Patch(lines), rzx_path, quick, collect=5)
        bad = {k: v for k, v in c.items() if k.endswith('!')}
        ok &= not bad
        seen.update({k: v for k, v in c.items() if k.startswith('visible: ')})
        say('Verify    : %s, %s: %d frames, %d passes, %d with sound%s -> %s' % (
            os.path.basename(str(rzx_path)), ' + '.join(lines) or 'every line off', c['frames'], c['passes'], c['sounds'],
            ', %d in-betweens, %d a frame late' % (c['in-betweens'], c['in-betweens a frame late']) if c['in-betweens'] else '',
            'IDENTICAL' if not bad else 'FAILED %s %s' % (bad, str(ex)[:300])))
    visiblecheck.report(
        runchecks.RUN, 'all 768 colour cells of the screen at the end of every pass, the build\'s against the original\'s (part of the compare of the whole '
        'memory), with each of the five sets of lines', seen['visible: cells checked'], seen['visible: cells unlike the original\'s'],
        seen['visible: cells of the picture not in its one colour'],
        'the picture is black on one colour, bright green, in every one of its 512 cells at every pass: nothing drawn in it writes a colour cell, and the '
        'hooks write none; the map and the counters below it have colours, the same ones in both')
    u = unit_tests(Patch(), states)
    bad = {k: v for k, v in u.items() if k.endswith('!')}
    ok &= not bad
    say('Unit      : %s -> %s' % (', '.join('%s %d' % x for x in u.items() if x[0] not in bad), 'OK' if not bad else 'FAILED %s' % bad))
    caught = negatives(rzx_path, quick)
    runchecks.negatives(runchecks.RUN, caught)
    missed = sorted(n for n, v in caught.items() if not v)
    say('Negatives : %d of %d planted faults caught%s' % (len(caught) - len(missed), len(caught), ': not %s' % ', '.join(missed) if missed else ''))
    return ok and not missed


def check(rzx_path, say=print):
    ok = prove(rzx_path, say)
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok


def auto(a, z80, name, out, say):
    """The plain .nex, the game's build with its menu lines off, one build a line; all booted; every recording checked."""
    import hashlib
    import json
    from . import nextboot, tailplace, z80tonex

    def told(kind, path, patch, plain=False):
        _pc, at, n = nextboot.tail_of(path)
        bad = sum((tailplace.boot_check(path, str(z80), patch, nexload=how) if plain else
                   nextboot.check(path, str(z80), patch, tail=(at, at + n), nexload=how) for how in (False, True)), [])
        with open(path, 'rb') as f:
            data = f.read()
        say('%-10s: %s  %s  boot %s' % (kind, os.path.basename(path), hashlib.md5(data).hexdigest(), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
        return data, not bad
    say('Game      : %s' % name)
    say('Engine    : fat_worm (new controls; a steady speed and smooth scrolling as lines of the menu, off; no colour work)')
    at = os.path.join(str(out), name)
    # no 79 bytes below 0xC000 are free at the start that the game does not read later: the start-up code is put there and taken back
    plain = tailplace.PlainAltrom(keep_printer_buffer=True)
    z80tonex.convert(str(z80), at + '.nex', None, True, quiet=True, patch=plain, keep_printer_buffer=True)
    _data, ok = told('Plain', at + '.nex', plain, plain=True)
    build(str(z80), at + '_sprites.nex', browser=True)
    base, booted = told('Build', at + '_sprites.nex', Patch())
    ok &= booted
    toggles = {}
    for line, what in TOGGLES_SAID.items():
        path = '%s_%s.nex' % (at, line.lower().replace(' ', '_'))
        build(str(z80), path, [line], browser=True)
        data, booted = told('Toggle', path, Patch([line]))
        changed = sum(x != y for x, y in zip(base, data)) if len(base) == len(data) else -1
        say('Toggle    : "%s": %s' % (line, 'the build with 1 byte changed' if changed == 1 else 'NOT one byte from the build (%d)' % changed))
        ok &= booted and changed == 1
        toggles[line] = dict(logic=False, what=what, default=os.path.basename(path), loading=None, colours={})
    with open(at + '_outputs.json', 'w') as f:
        json.dump(dict(default=name + '_sprites.nex', plain=name + '.nex', colours={}, toggles=toggles, other=[]), f, indent=1)
    for r in a.rzx or []:
        ok &= prove(r, say, getattr(a, 'quick', None))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok


def main(argv=None):
    ap = argparse.ArgumentParser(prog='python -m nexclash.fat_worm', description=__doc__.split('\n')[0])
    ap.add_argument('z80', nargs='?')
    ap.add_argument('out', nargs='?')
    ap.add_argument('--check', metavar='RZX')
    ap.add_argument('--start', action='store_true', help='write the start state nxc.py make --start takes, not a .nex')
    ap.add_argument('--option', action='append', default=[], choices=sorted(OPTIONS))
    a = ap.parse_args(argv)
    if a.check:
        return 0 if check(a.check) else 1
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
