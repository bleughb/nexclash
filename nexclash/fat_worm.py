"""Fat Worm Blows a Sparky (Durell, 1986, 48K): modern controls, a steady speed and smooth scrolling. No colour work: the game draws one colour on black.

    python -m nexclash.fat_worm TAPE.z80 OUT.nex [--option NAME ...]     the state after the tape (tap2sna.py) -> a .nex
    python -m nexclash.fat_worm --start TAPE.z80 START.z80               the start state nxc.py make --start takes

    python -m nexclash.fat_worm --check RECORDING.rzx                    the checks: the whole recorded game, the unit cases, planted faults

asm/fat_worm_hooks.asm says what each hook does, games/fat_worm.md what was measured. `stretch` plays the original and the patched
game side by side from a list of the player's controls and compares their memory, sound and pictures at every pass."""
import argparse
import sys
from collections import Counter

from . import enginekit

RECORD = 'fat_worm'
NO_SPRITES = True
START, STACK, TAIL_ADDR = 0x7C92, 0xF000, 0x8004
LOOP = 0x7638                          # the top of the game's loop
LOOK = 0x768E                          # in it, just after its look at the controls
CMP = ('SP', 'PC')                     # at the loop's top: every register is loaded again before it is read
INTERIORS = {}
HOOK_BANK = 11                         # the hooks' own, its lower half at 0x2000 in play
STACK_LOW = 0xEFC0                     # what is left under the stack is not compared from here up


def load_profile():
    return enginekit.load_profile(RECORD)


def is_fat_worm(snap):
    return enginekit.signature_matches(snap, load_profile())


def _jp(name, op=0xC3):
    return lambda sym: bytes([op, sym[name] & 255, sym[name] >> 8])


def _is(*data):
    return lambda sym: bytes(data)


# name, address, the game's bytes, ours
SITES = (
    ('move', 0x765C, 'CDF19C', _jp('s_move', 0xCD)),
    ('things', 0x765F, 'CD38D4', _jp('s_things', 0xCD)),
    ('turn', 0x7662, 'CDF3AA', _jp('s_turn', 0xCD)),
    ('clear', 0x7665, 'CDA9EA', _jp('s_clear', 0xCD)),
    ('draw', 0x7668, 'CDF4B2', _jp('s_draw', 0xCD)),
    ('show', 0x766B, 'CDE8E9', _jp('s_show', 0xCD)),
    ('map', 0x768E, 'CD0ACE', _jp('s_map', 0xCD)),
    ('bugs', 0x77C9, 'FAD077', _jp('s_bugs')),
    ('drawn', 0xB34D, 'C306B3', _jp('s_drawn')),
    ('controls', 0x7C29, '4F3A68E8', lambda sym: _jp('k_read')(sym) + b'\0'),
    # code that never runs again, as the sites before it take its place: zeros for the menu in play, and the hooks' variables
    ('joystick', 0x7C2D, 'FE0E2021AFDB1F4721037CE60F5F1600197EB14FAFCB6028083E20CB502802CB27', _is(*bytes(33))),
    ('keys halted', 0xD340, '2FE61FCAB5D0', _is(0xFF, 0, 0, 0xFF, 0, 0)),
    ('halted', 0xD33D, 'AFDBFE', _jp('h_key')),
    ('title', 0xE51C, '3E23CD', _jp('t_key')),
    ('notice', 0x7CA8, 'AFDBFE', _jp('n_key')),
    ('start', 0x7C92, '3A00FC', _jp('start')),
    # the keys: burper M (1), halt ENTER (H), quit X (G), so that G and H are free for the menu; Q A O P SPACE stay
    ('keys', 0x7BE0, '06242001', _is(0x17, 0x10, 0x20, 0x21)),
    ('key name burper', 0xE8AD, '31', _is(ord('M'))),
    ('key name halt', 0xE8E4, '48', _is(0x84)),
    ('key name quit', 0xE8EF, '47', _is(ord('X'))),
    ('pad on', 0xE868, '0D', _is(14)),
    ('start line', 0xE859, '3020202053', _is(*b'0/B S')),
    # bytes the program that loads the game leaves behind, different in each file of it and never read: a value none of them has
    ('print place', 0x7CCB, None, _is(*b'\x55' * 2)),
    ('loader end', 0xEFEC, None, _is(*b'\x55' * 20)),
    ('loader stack', 0xFFD0, None, _is(*b'\x55' * 48)),
)
# sites only the start runs: in play the game's object list, its stack and its drawing buffer are there
ONCE = ('notice', 'start', 'print place', 'loader end', 'loader stack')
# the menu's lines: name -> [(address or symbol, the byte in the build, the byte with it on)]
CHEATS = {
    'Bugs cannot kill': [('opt_none', 0xCA, 0)],
    'Infinite sparkies': [(0x7708, 0x3D, 0x00), (0xA3DA, 0x01, 0x00)],
    '10 spindles open the disk': [(0xBED9, 50, 10)],
    'Harder: 3 bugs kill': [('opt_three', 0x0D, 0)],
    'Harder: fewer sparkies': [(0x762E, 20, 10), (0xA5C1, 5, 2)],
    'Harder: faster game': [('opt_fast', 0x57, 0)],
}
TOGGLES = {
    'Enhanced speed': [('opt_speed', 0xB1, 0)],
    'Enhanced scrolling': [('opt_smooth', 0x80, 0)],
    'Let go to brake': [('opt_hold', 0x32, 0)],
}
OPTIONS = dict(CHEATS, **TOGGLES)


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
        self.extra_banks = {HOOK_BANK: self.code.ljust(16384, b'\0')}
        self.start = bytes.fromhex(hooks['start'])
        self.sites = [(a, bytes.fromhex(old) if old else None, new(self.syms)) for n, a, old, new in SITES]
        self.once = {a for n, a, _, _ in SITES if n in ONCE} | {self.syms['start']}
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
                bank = {1: 5, 2: 2, 3: 0}[(a + i) >> 14]
                page = bytearray(snap.banks[bank])
                page[(a + i) & 16383] = b
                snap.banks[bank] = bytes(page)
        snap.pc, snap.sp, snap.border = START, STACK, 1


def start_state(tape_z80, out):
    """The state after the tape as the loader leaves it: at the game's first instruction, its stack at 0xF000, the border blue."""
    from skoolkit.snapshot import Snapshot, write_snapshot
    ram = list(Snapshot.get(tape_z80).ram(-1))
    write_snapshot(out, ram, ['pc=%d' % START, 'sp=%d' % STACK, 'i=63', 'iy=23610'], ['border=1', 'im=1', 'iff=0'])


def build(z80, out, options=()):
    from . import z80tonex
    z80tonex.convert(z80, out, patch=Patch(options), quiet=True)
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
        if port == 0x253B:
            self.read = self.now(registers[25])
            line = int(self.read / 224) % 312
            return line >> 8 if self.reg == 0x1E else line & 255
        return 0 if port & 255 == 0x1F else self.row(port >> 8) if port & 1 == 0 else 0xFF

    def write_port(self, registers, port, value, *_):
        if port == 0x243B:
            self.reg = value
        elif port == 0x253B:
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
                if min(a, b) < 0x4000 or max(a, b) + n > 0x10000:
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
            under = bytes(self.memory[STACK_LOW:0xF000])
            self.memory[0xEFFE:0xF000] = bytes((LOOP & 255, LOOP >> 8))
            self.sim.registers[12], self.sim.registers[24] = 0xEFFE, patch.syms['shadows']
            self.sim.run(stop=LOOP)
            self.memory[STACK_LOW:0xF000] = under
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
    skip = {0xE9E6, 0xE9E7} | set(range(STACK_LOW, 0xF000)) | {a for a, _, _ in patch.options}
    for name, a, old, new in SITES:
        if name not in ONCE:
            skip |= set(range(a, a + len(new(patch.syms))))
    runs, a = [], 0x4000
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
    control byte a pass, as 0x8057). At every pass: all of the memory the game uses (its picture, the screen and the drawing list too), the
    values the speaker gets, SP, and the pages and the speed put back. With a steady pace: the passes' pictures the same number of frames
    apart. With "Enhanced scrolling": every in-between shown is the model's (Drawing.between) for the frame it is shown in, pixel for
    pixel, and no more than 300 pixels further from the nearer of its two neighbours than those are from each other. counts: the
    recording's own (805B spindles, 7C71 objects, 805D sparkies, 8059 passes) when those were read, a pass each: the original here has to
    have the same. -> (Counter, examples); keys ending in ! are differences."""
    patch = patch or Patch()
    lines = {n for n in OPTIONS if all((patch.address(a), o, v) in patch.options for a, o, v in OPTIONS[n])}
    smooth = 'Enhanced scrolling' in lines
    frames = 5 if 'Harder: faster game' in lines else 6 if lines & {'Enhanced speed', 'Enhanced scrolling'} else 0
    old_table = memory[0x7BE0:0x7BE8]
    new = patched(memory, patch)
    a, b = Side(memory, registers, old_table), Side(new, registers, new[0x7BE0:0x7BE8], patch, wait)
    runs, count, examples, drawing, before, shown, shot = compared(patch), Counter(), [], Drawing(), None, None, patch.syms['shot']
    for n, want in enumerate(controls):
        if smooth:
            a.ports.want, a.ports.out = want & 0x7F, []
            a.sim.run(stop=0x7662)
            start = bytes(a.memory)
            a.sim.run(stop=0x7665)
            now = bytes(a.memory)
            a.sim.run(stop=LOOP)
        else:
            a.step(want & 0x7F)
        b.step(want & 0x7F)
        count['passes'] += 1
        if counts and n + 1 < len(counts):
            m = a.memory
            if (m[0x805B], m[0x8059] | m[0x805A] << 8) != (counts[n][0], counts[n][3]):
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
        if a.sim.registers[12] != b.sim.registers[12]:
            count['SP!'] += 1
        if frames:
            # the frame this pass's own picture was shown in: `el` counts from line 128 of it
            last, shown = shown, round((b.ports.read / 224 - word(b.memory, patch.syms['el']) - 128) / 312)
            if last is not None and shown - last != frames:
                count['a picture %d frames after the last!' % (shown - last)] += 1
        if smooth:
            picture = bytes(a.memory[0xF000:0x10000])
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
        self.sim.registers[12], self.sim.registers[24] = 0xF000, a
        self.sim.run(stop=b)
        return bytearray(self.sim.memory)

    def between(self, before, p, q, part):
        """The picture `part` 256ths of the way from one pass to the next. p, q: the original's memory at each pass once AAF3 has run
        (0x7665); before: at the second, as AAF3 begins. None: no in-between there. Worked out on its own, not as the hooks do it."""
        def on(a, b):                                   # from a to b
            return a + (abs(b - a) * part >> 8) * (1 if b > a else -1)

        def turn(d, n=65536):
            return (d + n // 2) % n - n // 2
        m = bytearray(q)
        m[0x8000:0x8100] = before[0x8000:0x8100]
        m[0x8056] = 0
        m[0xAF5F:0xAF66] = bytes(7)
        if p[0x809F] != q[0x809F] or word(q, 0x8059) - word(p, 0x8059) != 1:
            return None
        moves, done = [], []
        for a in (0x7FF4, 0x7FF6):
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
            m[0x643E:0x6458] = p[0x643E:0x6458]

        def word_on(a):
            x, d = word(p, a), turn(word(q, a) - word(p, a))
            if abs(d) < FAR << 8:
                y = on(x, x + d)
                m[a], m[a + 1] = y & 255, y >> 8 & 255
        word_on(0x7FFE)
        corners = []
        for i in range(q[0x809F]):
            for o in (0, 2, 4):
                word_on(0x7F54 + 16 * i + o)
            corners += [(a, on(p[a], q[a])) for a in range(0x7F5C + 16 * i, 0x7F64 + 16 * i)]
        for a in range(0x7C74, word(q, 0x7C72), 30):
            if q[a] in (0xF0, 0xE3):
                continue
            same = a < word(p, 0x7C72) and p[a] == q[a]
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
        m = self.run(m, 0x7662, 0x7665)
        for a, v in corners:
            m[a] = v
        return bytes(self.run(m, 0x7665, 0x766B)[0xF000:])


def recorded(rzx_path):
    """The recording's own game: the memory and registers at its first pass, what the player held at each pass, and the game's own counts
    there (805B spindles, 7C71 objects, 805D sparkies, 8059 passes). Its last two passes, after the disk is taken, are left out."""
    from . import rzx
    first, held = [], []

    def at(pc, sim):
        m = sim.memory
        if pc == LOOP:
            if not first:
                first.extend((bytes(m[0:65536]), list(sim.registers[:26])))
        elif first:
            held.append((m[0x8057], m[0x805B], m[0x7C71], m[0x805D], m[0x8059] | m[0x805A] << 8))
    rzx.trace(rzx_path, [LOOK, LOOP], at)
    return first[0], first[1], [h[0] for h in held[:-2]], [h[1:] for h in held[:-2]]


def parts(game, n):
    """The recorded game cut in n: [(memory, registers, controls, counts)], each from where the original is by then."""
    memory, registers, controls, counts = game
    s, out = Side(memory, registers, memory[0x7BE0:0x7BE8]), []
    at = [len(controls) * i // n for i in range(n + 1)]
    for i, want in enumerate(controls):
        if i in at:
            k = at.index(i)
            out.append((bytes(s.memory), list(s.sim.registers[:26]), controls[i:at[k + 1]], counts[i:at[k + 1]]))
        s.step(want & 0x7F)
    return out


def _stretch(work):
    options, wait, part = work
    return stretch(*part, patch=Patch(options), wait=wait)


def verify(options, cut, pool, wait=WAIT):
    """The whole recorded game with these lines of the menu on, against the original: stretch() on every part. -> (Counter, examples)"""
    count, examples = Counter(), []
    for c, ex in pool.imap(_stretch, [(options, wait, part) for part in cut]):
        count.update(c)
        examples += ex
    return count, examples


BUG_PARTS = (0x7F5A, 0x7F6A, 0x7F7A, 0x7F8A)    # the bugs on each of the worm's four parts


def unit_tests(states, registers):
    """What the menu's lines do, from states of the recording: every set of parts with a bug on, with and without each line about bugs; a
    shot with and without 'Infinite sparkies'. -> Counter, failures end in FAIL!"""
    import itertools
    c = Counter()

    def one(memory, options, want=0, **put):
        p = Patch(options)
        m = patched(memory, p)
        for a, v in put.pop('at', {}).items():
            m[a] = v
        s = Side(m, registers, bytes(m[0x7BE0:0x7BE8]), p)
        s.step(want)
        return s.memory
    for st in states:
        for options, need in (([], 4), (['Harder: 3 bugs kill'], 3), (['Bugs cannot kill'], 9),
                              (['Bugs cannot kill', 'Harder: 3 bugs kill'], 9)):
            for on in itertools.product((0, 1), repeat=4):
                m = one(st, options, at={0x8058: 0, **dict(zip(BUG_PARTS, on))})
                c['bugs cases'] += 1
                # a bug that climbs on in this very pass is one more than was put there
                if bool(m[0x8058] & 0x80) != (sum(on) >= need) and not (m[0x8058] & 0x80 and sum(on) == need - 1):
                    c['bugs: %d on, %s FAIL!' % (sum(on), options)] += 1
        for options, less in (([], 1), (['Infinite sparkies'], 0)):
            m = one(st, options, want=0x20, at={0x805D: 40, 0x8054: 0, 0x8053: 0, 0x8058: 0, 0x7C71: min(st[0x7C71], 12)})
            c['shot cases'] += 1
            if 40 - m[0x805D] != less:
                c['shot: %d sparkies, %s FAIL!' % (40 - m[0x805D], options)] += 1
    return c


def negative_patches():
    """Planted faults, each of which stretch has to catch: (name, patch)."""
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
    speed, smooth = ['Enhanced speed'], ['Enhanced scrolling']
    fault('one call made twice, another left out', [], None, lambda s: _jp('s_things', 0xCD)(s), 'turn')
    fault('the map never drawn again', [], None, lambda s: bytes(3), 'map')
    # (without the hook's own write the byte is still right: the game's routine has just put the held keys there)
    fault('the controls lost on their way to the game', [], b'\x79\x32\x57\x80', b'\xAF\x32\x57\x80')
    fault('the hook round the map does not call it', speed, b'\xCD\x0A\xCE', bytes(3))
    fault('the sound of the clear spoiled', speed, b'\x3A\x56\x80', b'\x32\x56\x80')
    fault('a pass of 7 frames', speed, bytes([0x11, 1872 & 255, 1872 >> 8]), bytes([0x11, 2184 & 255, 2184 >> 8]))
    p = Patch(smooth)
    ways = p.syms['ways'] - p.org
    fault('the in-betweens a little too far on', smooth, p.code[ways:ways + 8], bytes(7) + b'\x01')
    fault('the scenery of the square before not used', smooth, b'\x11\x3E\x64\x01\x1A\x00\xED\xB0', b'\x11\x3E\x64\x01\x1A\x00\x00\x00')
    fault('the things from after the pass\'s own drawing', smooth, b'\x21\x70\x7C\x11\x00\x48\x01\x90\x03', b'\x21\x70\x7C\x11\x00\x48\x01\x01\x00')
    fault('a page of the game not put back', smooth, b'\x3E\x55\xED\x79\x04\x3E\x05', b'\x3E\x55\xED\x79\x04\x3E\x1A')
    return out


MODES = ([], ['Enhanced speed'], ['Enhanced scrolling'], ['Harder: faster game'], ['Enhanced scrolling', 'Harder: faster game'])


def _negative(work):
    i, part = work
    try:
        return stretch(*part, patch=negative_patches()[i][1])[0]
    except ValueError as e:                     # the simulator's own refusal
        return {'%s!' % e: 1}


def check(rzx_path, say=print, jobs=8):
    import multiprocessing
    game = recorded(rzx_path)
    ok = True
    with multiprocessing.get_context('spawn').Pool(min(jobs, multiprocessing.cpu_count())) as pool:
        cut = parts(game, 16)
        for options in MODES:
            c, ex = verify(options, cut, pool)
            bad = {k: v for k, v in c.items() if k.endswith('!')}
            ok &= not bad
            say('Verify    : %-40s %d passes, %d with sound%s -> %s' % (
                ' + '.join(options) or 'every line off', c['passes'], c['sounds'],
                ', %d in-betweens, %d a frame late' % (c['in-betweens'], c['in-betweens a frame late']) if c['in-betweens'] else '',
                'IDENTICAL' if not bad else 'FAILED %s %s' % (bad, ex[:2])))
        u = unit_tests([part[0] for part in cut[1::3]], game[1])
        worse = {k: v for k, v in u.items() if k.endswith('FAIL!')}
        say('Unit      : %s -> %s' % (', '.join('%s %d' % x for x in u.items() if x[0] not in worse), 'OK' if not worse else 'FAILED %s' % worse))
        faults = [n for n, _p in negative_patches()]
        # the parts of the recording with the most going on, until one shows it
        missed = [n for i, n in enumerate(faults)
                  if not any(any(k.endswith('!') for k in c) for c in pool.imap(_negative, [(i, cut[k]) for k in (5, 7, 0)]))]
    say('Negatives : %d of %d planted faults caught%s' % (len(faults) - len(missed), len(faults), ': not %s' % missed if missed else ''))
    ok &= not (worse or missed)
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
