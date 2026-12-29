"""Fat Worm Blows a Sparky (Durell, 1986, 48K): a steady pace and modern controls. No colour work: the game draws one colour on black.

    python -m nexclash.fat_worm TAPE.z80 OUT.nex [--option NAME ...]     the state after the tape (tap2sna.py) -> a .nex
    python -m nexclash.fat_worm --start TAPE.z80 START.z80               the start state nxc.py make --start takes

    python -m nexclash.fat_worm --check RECORDING.rzx                    the checks: the whole recorded game, the unit cases, planted faults

asm/fat_worm_hooks.asm says what each hook does, games/fat_worm.md what was measured. `lockstep` plays the original and the patched
game side by side from a list of the player's controls and compares their memory at every pass."""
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
    ('keys halted', 0xD340, '2FE61FCA', _is(0xFF, 0, 0, 0xFF)),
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
    'The original\'s own pace': [('opt_pace', 0xB1, 0)],
}
TOGGLES = {'Let go to brake': [('opt_hold', 0x32, 0)]}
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
class Ports(object):
    """The keyboard with the control bits `want` held, and the Next's video line, which runs on by 40 lines at each reading."""

    def __init__(self, table):
        self.want, self.table, self.reg, self.line, self.out = 0, table, 0, 0, []

    def row(self, high):
        v = 0x1F
        for bit in range(8):
            if self.want >> bit & 1:
                code = self.table[7 - bit]
                if not high >> (7 - (code & 7)) & 1:
                    v &= ~(1 << (4 - (code >> 3)))
        return v | 0xA0

    def read_port(self, registers, port, *_):
        if port == 0x253B:
            if self.reg == 0x1F:
                self.line = (self.line + 40) % 312
            return self.line >> 8 if self.reg == 0x1E else self.line & 255
        return 0 if port & 255 == 0x1F else self.row(port >> 8) if port & 1 == 0 else 0xFF

    def write_port(self, registers, port, value, *_):
        if port == 0x243B:
            self.reg = value
        elif port & 1 == 0:
            self.out.append(value)


class Side(object):
    """One of the two machines of a lockstep: the C simulator on a memory image, run a pass at a time."""

    def __init__(self, memory, registers, table):
        from skoolkit import CSimulator
        self.sim = CSimulator(bytearray(memory))
        self.memory = self.sim.memory          # its own copy, not the one given
        for i, v in enumerate(registers[:26]):
            self.sim.registers[i] = v
        self.ports = Ports(table)
        self.sim.set_tracer(self.ports)

    def step(self, want):
        self.ports.want, self.ports.out = want, []
        self.sim.run(stop=LOOP)


def patched(memory, patch):
    """A 64K memory image of the game in play -> the same with the patch in."""
    out = bytearray(memory)
    for a, data in patch.writes(lambda x: memory[x], play=True):
        out[a:a + len(data)] = data
    return out


def compared(patch):
    """The addresses a lockstep compares: all RAM (the drawing list, up to the stack's lowest place, too) but our own bytes, the saved SP at E9E6 and what
    is left below the stack."""
    skip = {0xE9E6, 0xE9E7} | set(range(STACK_LOW, 0xF000))
    for name, a, old, new in SITES:
        if name not in ONCE:
            skip |= set(range(a, a + len(new(patch.syms))))
    runs, a = [], 0x4000
    for b in sorted(skip) + [0x10000]:
        if b > a:
            runs.append((a, b))
        a = max(a, b + 1)
    return runs


def lockstep(memory, registers, controls, patch=None, stop=None, on_pass=None, counts=None):
    """The original and the patched game from one memory image at the loop's top, with the same controls held at each pass
    (`controls`: a control byte a pass, as 0x8057). counts: the recording's own (805B spindles, 7C71 objects, 805D sparkies, 8059 passes) when
    those were read, a pass each: the original here has to have the same. -> (Counter, examples); keys ending in ! are differences."""
    patch = patch or Patch()
    old_table = memory[0x7BE0:0x7BE8]
    new = patched(memory, patch)
    a, b = Side(memory, registers, old_table), Side(new, registers, new[0x7BE0:0x7BE8])
    runs, count, examples = compared(patch), Counter(), []
    for n, want in enumerate(controls[:stop]):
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
        count['sounds'] += bool(a.ports.out)
        if a.sim.registers[12] != b.sim.registers[12]:
            count['SP!'] += 1
        if on_pass:
            on_pass(n, a, b)
        if len(examples) > 4:
            break
    return count, examples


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


def verify(patch, rzx_path, stop=None, collect=0, progress=None, game=None):
    """The whole recorded game, the original and the build side by side: all of the memory the game uses, the values the speaker gets and SP
    at every pass. -> (Counter, examples[, states]); keys ending in ! are differences. game: recorded()'s, when already read."""
    memory, registers, controls, counts = game or recorded(rzx_path)
    states, every = [], max(1, len(controls) // max(1, collect))

    def keep(n, a, b):
        if n % every == every // 2 and len(states) < collect:
            states.append(bytes(a.memory))
    c, ex = lockstep(memory, registers, controls, patch, stop=stop, on_pass=keep if collect else None, counts=counts)
    return (c, ex, states) if collect else (c, ex)


BUG_PARTS = (0x7F5A, 0x7F6A, 0x7F7A, 0x7F8A)    # the bugs on each of the worm's four parts


def unit_tests(patch, states, registers):
    """What the menu's lines do, from states of the recording: every set of parts with a bug on, with and without each line about bugs; a
    shot with and without 'Infinite sparkies'. -> Counter, failures end in FAIL!"""
    import itertools
    c = Counter()

    def one(memory, options, want=0, **put):
        p = Patch(options)
        m = patched(memory, p)
        for a, v in put.pop('at', {}).items():
            m[a] = v
        s = Side(m, registers, bytes(m[0x7BE0:0x7BE8]))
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
    """Planted faults, each of which verify has to catch: (name, patch). A fault of time alone is not among them: verify compares values, and
    the time of every picture is measured in an emulator (games/fat_worm.md, Results)."""
    out = []
    for name, site, new in (('one call made twice, another left out', 'turn', lambda s: _jp('s_things', 0xCD)(s)),
                            ('the map never drawn again', 'map', lambda s: bytes(3))):
        p = Patch()
        at = [n for n, _a, _o, _n in SITES].index(site)
        p.sites[at] = (p.sites[at][0], p.sites[at][1], new(p.syms))
        out.append((name, p))
    p = Patch()
    i = p.code.index(bytes([0xCD, 0x0A, 0xCE]))
    p.code = p.code[:i] + bytes(3) + p.code[i + 3:]
    out.append(('the hook round the map does not call it', p))
    p = Patch()
    i = p.code.index(b'\x3A\x56\x80')              # LD A,(SOUND_B) -> LD (SOUND_B),A
    p.code = p.code[:i] + b'\x32' + p.code[i + 1:]
    out.append(('the sound of the clear spoiled', p))
    p = Patch()
    i = p.code.index(b'\x32\x57\x80')
    p.code = p.code[:i - 1] + b'\xAF' + p.code[i:]
    out.append(('the controls lost on their way to the game', p))
    return out


def check(rzx_path, say=print):
    game = recorded(rzx_path)
    c, ex, states = verify(Patch(), rzx_path, collect=6, game=game)
    bad = {k: v for k, v in c.items() if k.endswith('!')}
    say('Verify    : %d passes, %d with sound -> %s' % (c['passes'], c['sounds'], 'IDENTICAL' if not bad else 'FAILED %s %s' % (bad, ex[:2])))
    u = unit_tests(Patch(), states, game[1])
    worse = {k: v for k, v in u.items() if k.endswith('FAIL!')}
    say('Unit      : %s -> %s' % (', '.join('%s %d' % x for x in u.items() if x[0] not in worse), 'OK' if not worse else 'FAILED %s' % worse))
    missed = []
    for name, p in negative_patches():
        n = verify(p, rzx_path, stop=4000, game=game)[0]
        if not any(k.endswith('!') for k in n):
            missed.append(name)
    say('Negatives : %d of %d planted faults caught%s' % (len(negative_patches()) - len(missed), len(negative_patches()), ': not %s' % missed if missed else ''))
    ok = not (bad or worse or missed)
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
