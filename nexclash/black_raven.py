"""Black Raven (1997, TR-DOS disks, 128K) - engine 'black_raven'. Plain: the disk and the saved games on the card; Patch: the figures as sprites.

Facts and decisions: games/black_raven.md; code: asm/black_raven_hooks.asm; places: docs/sites.

The start state is the game's own menu, as disk 1 loads it (nexclash/diskboot.py). From there on the game reads only disk 2: its image lies on the
card beside the build under the name DISK, and the saved games go into a file of their own (nexclash/diskcard.py).
"""
import hashlib
import json
import os

import numpy as np

from . import diskcard, diskset, hooklib, hwaddr, sitetable, tailplace, z80tonex as zt

GAME = 'black_raven'
T = sitetable.load(GAME)


def S(n):
    return T.site('local.' + n)


DISK, SAVES = 'BRAVEN2.TRD', 'BRAVSAVE.TRD'
PG_ROM = 24                                     # not-address: Next pages 24, 25: the 128K's ROM 1
ROM_TAIL, ROM_REGS = 0x3C97, 0x3CEC             # not-address: ROM 1's 105 zeros: the start-up's tail, its 20 registers; asm `first` empties them again
CMP = hooklib.CMP_R                             # every register, R too: all but T, MEMPTR
UNPACKED_PC = T.site('irq.handler') + 3         # the ROM check looks from here on: `first` has emptied the start-up's room in the ROM, the game ran three PUSHes
JP, RET = 0xC3, 0xC9                            # not-address: instructions


def load_profile():
    with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'profiles', GAME + '.json')) as f:
        return json.load(f)


def is_black_raven(snap):
    return T.accepts(snap)


def jump(a, op=JP):
    return bytes((op,)) + a.to_bytes(2, 'little')


class Plain:
    """The original game, its own drawing, screen and pace: only its sector routines are answered from the card, and nobody is asked for a disk."""
    name = 'Black Raven, the original with its disk and saved games on the card'
    stub_extra, setup_call, hook_page_data, uses_printer_buffer, keep_printer_buffer = b'', None, b'', True, True

    def __init__(self, poke=None):
        self.extra_banks, self.tail_addr, self.tail_in_rom = {}, ROM_TAIL, ROM_TAIL                     # the game sums its code, all of 0x4050-0x764F
        tailplace.bring_rom128(self, PG_ROM, ROM_REGS)
        self.hooks = load_profile()['hooks']
        self.poke = dict(poke or {})
        self.sites = self.game_sites()
        self.prepare()
        diskcard.install(self, DISK, SAVES)

    def prepare(self):
        """What stands in the build before the card's module comes to it"""

    def code(self, name):
        c = bytearray(bytes.fromhex(self.hooks[name]))
        for (block, at), v in self.poke.items():
            if block == name:
                c[at:at + len(v)] = v
        return bytes(c)

    def game_sites(self):
        """-> [(address, original bytes, the build's)] in banks 5 and 2"""
        stub, at = diskcard.stub(S('rest.store'))
        new = {'disk.side': bytes((RET,)), 'disk.store': jump(at['save']), 'rest.store': stub, 'disk.home': bytes((RET,)), 'disk.fetch': jump(at['disk']),
               'inner.fetch': jump(at['saved']), 'disk.again': self.code('again'), 'save.write': self.code('save'),
               'ask.level': bytes(3), 'ask.restored': bytes(3), 'ask.new': bytes(3)}
        out = [(S(n), T.expected('local.' + n)[:len(b)], b) for n, b in new.items()]
        a, first = S('free.room'), self.code('first')
        out.append((a, T.expected('local.free.room')[:len(first)], first))
        out.append((T.site('irq.handler'), T.expected('irq.handler')[:3], jump(a)))
        return out

    def apply(self, snap):
        if T.check(snap) or not snap.is128:
            raise ValueError('Not the supported Black Raven start state')
        for a, old, new in self.sites:
            q = 5 if a < 0x8000 else 2          # not-address: the bank that stands there
            b, o = bytearray(snap.banks[q]), a & 0x3FFF              # not-address: in the bank
            if bytes(b[o:o + len(old)]) != old:
                raise ValueError('unexpected code at %04X' % a)
            b[o:o + len(new)] = new
            snap.banks[q] = bytes(b)


# ---- the figures ------------------------------------------------------------------------------------------------------------------
PAGE = 0x2000                                   # not-address: bytes of a Next page
PG_CODE, PG_TAB, PG_SPARE, PG_LATE, PG_PIC = 16, 17, 18, 19, 40        # not-address: Next pages (asm: the same)
LINE, FILL, RING = 1, 2, 3                      # a picture's entries of its kind's 16 colours; 4-15 are free for painting
KINDS = ('human', 'kung', 'neutral', 'fallen', 'effect', 'arrow')
COLOUR = {'human': (0x06, 0x97), 'kung': (0x84, 0xD1), 'neutral': (0x28, 0x96), 'fallen': (0x49, 0xB6), 'effect': (0x68, 0xF5), 'arrow': (0x00, 0xFF)}
WIDTHS = ((16, 16), (24, 24), (16, 24))         # not-address: dots of a picture, by the game's classes
CELLS = (((0, 0),), ((0, 0), (8, 0), (0, 8), (8, 8)), ((0, 0), (0, 8)), ((0, 0), (16, 0), (0, 16), (16, 16)))      # not-address: dots: the 16 x 16 pieces, by shape; they lie over each other in a picture of 24
BANK_ROW = {0: 0, 1: 1, 3: 2, 4: 3, 6: 4}       # asm t_banks; 5 = the creatures the game turns round


class Run:
    """Pictures one behind the other: bank, address, dots across and down, how many, their kind, turned round or not"""

    def __init__(self, bank, a, size, n, kind, turned=False):
        self.bank, self.a, self.size, self.n, self.kind, self.turned = bank, a, size, n, KINDS.index(kind), turned
        self.shape = {(24, 24): 1, (16, 24): 2, (32, 32): 3}.get(size, 0)                  # not-address: dots
        self.step = size[0] // 8 * size[1] * 2                                           # not-address: a byte of lines and one of the mask by turns


def pictures(bank5):
    """The runs of all pictures, by the game's own tables; the arrow's three first"""
    b = lambda name, i: bank5[S(name) + i & 0x3FFF]                                      # not-address: in the bank
    w = lambda name, i: b(name, 2 * i) | b(name, 2 * i + 1) << 8
    out = [Run(5, S('arrow.first'), (8, 8), 3, 'arrow')]
    for t in range(27):                                                                 # not-address: types of units
        e = t if t < 9 else t - 9
        bank = 4 if t < 9 else 3 if t < 18 else 6 if t < 25 else 0                       # not-address: the same
        kind, c = 'human' if t < 9 else 'kung' if t < 18 else 'neutral', b('classes', e)
        if c == 0:
            out.append(Run(bank, b('walk.pages', e) << 8, WIDTHS[0], 16, kind))
            if b('strike.pages', e):
                out.append(Run(bank, b('strike.pages', e) << 8, WIDTHS[0], 8, kind))
        elif c == 1:
            for a, n in ((S('big.walk'), 16), (S('big.strike'), 8)):                     # not-address: counts
                out.append(Run(bank, a + (0 if e == 7 else S('big.second')), WIDTHS[1], n, kind))
        else:
            walk, strike = w('creature.walk', e), w('creature.strike', e)
            out += [Run(bank, walk, WIDTHS[2], 10, kind), Run(bank, strike, WIDTHS[2], 5, kind),
                    Run(bank, walk + 2 * 96, WIDTHS[2], 6, kind, True), Run(bank, strike + 96, WIDTHS[2], 3, kind, True)]        # not-address: bytes
    out += [Run(1, S('fallen.small'), (16, 16), 17, 'fallen'), Run(6, S('fallen.big'), (24, 24), 1, 'fallen'),
                  Run(1, S('sparks'), (8, 8), 18, 'effect'), Run(1, S('bursts'), (16, 16), 12, 'effect'),
                  Run(6, S('blasts'), (24, 24), 8, 'effect'), Run(1, S('flames'), (32, 32), 6, 'effect')]
    return joined(out)


def joined(runs):
    """Each picture once (types share some), runs that follow each other in memory as one"""
    each, out = {}, []
    for r in runs:
        for i in range(r.n):
            each[(r.kind != KINDS.index('arrow'), r.size, r.turned, r.bank, r.a + i * r.step)] = r.kind
    for key, kind in sorted(each.items()):
        _, size, turned, bank, a = key
        q = out[-1] if out else None
        if q and (q.size, q.turned, q.bank, q.kind, q.a + q.n * q.step) == (size, turned, bank, kind, a):
            q.n += 1
        else:
            out.append(Run(bank, a, size, 1, KINDS[kind], turned))
    return out


def cells_of(runs):
    """-> [(run, its first cell)]: a picture's cells never lie across a page"""
    out, at = [], 0
    for r in runs:
        out.append([r, []])
        for _ in range(r.n):
            k = len(CELLS[r.shape])
            if at // 64 != (at + k - 1) // 64:                                           # not-address: cells of a page
                at += -at % 64
            out[-1][1].append(at)
            at += k
    return out


def rows(runs, effect_table):
    """P_TAB: per bank 64 words (high byte of a picture's address), each to its rows: low byte, flags (bit 7 = last, kind, shape), first cell"""
    index, out = {}, bytearray(6 * 128)                                                  # not-address: bytes of the indexes
    for r, first in cells_of(runs):
        if r.kind == KINDS.index('arrow'):
            continue
        for i, c in enumerate(first):
            a = r.a + i * r.step
            index.setdefault((5 if r.turned else BANK_ROW[r.bank], a >> 8), {})[a & 255] = (r.kind << 3 | r.shape, c)
    for (b, high), q in sorted(index.items()):
        o = b * 128 + (high - 0xC0) * 2                                                  # not-address: the same
        out[o:o + 2] = (0xE000 + len(out)).to_bytes(2, 'little')                         # not-address: slot 7 of eight
        for k, (low, (flags, c)) in enumerate(sorted(q.items())):
            out += bytes((low, flags | 0x80 * (k == len(q) - 1))) + c.to_bytes(2, 'little')
    return bytes(out)


def picture(banks, r, i):
    """The dots of picture i of a run: 0 clear, LINE, FILL, RING. The art brings its ring: the clear dots that touch the outside"""
    import numpy as np
    w, h = r.size
    a = (r.a & 0x3FFF) + i * r.step                                                      # not-address: in the bank
    q = np.frombuffer(bytes(banks[r.bank][a:a + r.step]), np.uint8).reshape(w // 8, h, 2)
    if r.turned:                                                                        # the game turns each byte round, then their order
        q = q[::-1]
    ink, mask = (np.concatenate([np.unpackbits(q[c, :, k:k + 1], axis=1)[:, ::-1 if r.turned else 1] for c in range(w // 8)], axis=1) for k in (0, 1))
    clear, outside = (ink == 1) & (mask == 1), np.pad(ink == 0, 1, constant_values=True)
    near = outside[:-2, 1:-1] | outside[2:, 1:-1] | outside[1:-1, :-2] | outside[1:-1, 2:]
    return np.where(clear, np.where(near, RING, FILL), np.where((ink | mask) == 1, LINE, 0)).astype(np.uint8)


def look_pictures(snapshot):
    """For the look check: every picture as the game holds it -> [(name, ink, body, line, mask)], sets of pixels. The ring round a figure is
    the artist's own, corners too: the game's mask holds it."""
    from skoolkit.snapshot import Snapshot
    ram, out = Snapshot.get(snapshot).ram(-1), []
    banks = [bytes(ram[b * 0x4000:(b + 1) * 0x4000]) for b in range(8)]                   # not-address: a bank of the memory
    pick = lambda m: frozenset((int(x), int(y)) for y, x in zip(*m.nonzero()))       # noqa: E731
    for r in pictures(banks[5]):
        for i in range(r.n):
            d = picture(banks, r, i)
            ink = pick(d == LINE)
            out.append(('%s:%X:%d' % (KINDS[r.kind], r.a + i * r.step, r.turned), ink, pick((d == LINE) | (d == FILL)), ink, pick(d != 0)))
            if KINDS[r.kind] == 'arrow':                # a black hand in the artist's white line: seen the other way round too
                out.append(('arrow:%X:%d:fill' % (r.a + i * r.step, r.turned), pick(d == FILL), pick(d == FILL), ink, pick(d != 0)))
    return out


def ready(banks, runs, outline=True):
    """{bank: bytes}: every picture as 16 x 16 patterns of 4 bits, made on the PC: what the start-up's maker (asm `make`) must give"""
    import numpy as np
    places = cells_of(runs)
    last = max(f[-1] + len(CELLS[r.shape]) for r, f in places)
    out = np.zeros((-(-last // 128) * 128, 128), np.uint8)                               # not-address: cells of a bank, bytes of one
    for r, first in places:
        for i, c in enumerate(first):
            dots = np.zeros((32, 32), np.uint8)                                          # not-address: dots
            d = picture(banks, r, i)
            if not outline:
                d = np.where(d == RING, 0, d)
            dots[:d.shape[0], :d.shape[1]] = d
            for k, (x, y) in enumerate(CELLS[r.shape]):
                q = dots[y:y + 16, x:x + 16]                                             # not-address: dots
                out[c + k] = (q[:, 0::2] << 4 | q[:, 1::2]).reshape(-1)
    return {PG_PIC // 2 + b: out[b * 128:b * 128 + 128].tobytes() for b in range(len(out) // 128)}


def run_table(runs, outline=True):
    """What the start-up's own maker (asm `make`) reads: page, place in slots 4-5, columns, lines, how many, turned round + 2 x its list of cells
    + 0x80 without a ring, cells + 16 x its kind"""
    lists = {0: 0, 1: 0, 2: 8, 3: 12}                                                   # not-address: asm .places
    return b''.join(bytes((2 * r.bank, r.a & 0xFF, 0x80 | r.a >> 8 & 0x3F, r.size[0] // 8, r.size[1], r.n, r.turned | lists[r.shape] << 1 | (not outline) << 7,      # not-address: the same
                           len(CELLS[r.shape]) | r.kind << 4)) for r in runs)


SITES = (('irq.handler', 'w_isr'), ('local.plot.entry', 'w_draw'), ('local.list.begin', 'w_list'), ('local.copy.view', 'w_copy'), ('local.move.side', 'w_side'),
         ('local.move.up', 'w_up'), ('local.move.down', 'w_down'), ('local.move.end', 'w_end'), ('local.box.draw', 'w_box'), ('local.screen.clear', 'w_clear'),
         ('local.arrow.draw', 'w_arrow'), ('local.arrow.away', 'w_away'))
WAYS = (('ways', 'free.room', 40), ('ways2', 'dead.prompt', 0), ('ways3', 'dead.disk', 0))        # not-address: behind `first`


class Patch(Plain):
    """The figures as hardware sprites in the colours of their side: ready pictures, cut at fog, panel and boxes"""
    name = 'Black Raven: figures as sprites in colours of their side'

    def __init__(self, poke=None, unhook=(), outline=True, faster=False, colours=None):
        h = load_profile()['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.unhook, self.outline, self.faster, self.colours = set(unhook), outline, faster, {**COLOUR, **(colours or {})}
        self.pokes = {k: v for k, v in (poke or {}).items() if not isinstance(k, tuple)}
        Plain.__init__(self, {k: v for k, v in (poke or {}).items() if isinstance(k, tuple)})

    def prepare(self):
        h, y = self.hooks, self.syms
        page = bytearray(bytes.fromhex(h['code'])).ljust(PAGE, b'\0')
        for a, v in ((y['units'], y['v_units'] + 1), (y['effects'], y['v_effects'] + 1)):          # both lists empty
            page[v - 0xA000:v - 0xA000 + 2] = a.to_bytes(2, 'little')                             # not-address: slot 5 of eight
        page[y['v_faster'] - 0xA000], page[y['v_ground'] - 0xA000] = self.faster, 0xFF              # not-address: slot 5 of eight
        for k, v in self.pokes.items():
            page[y[k] - 0xA000:y[k] - 0xA000 + len(v)] = v                                         # not-address: slot 5 of eight
        self.code_page = page
        setup = bytearray(bytes.fromhex(h['setup']))
        at = y['colours'] - 0xD000                                                              # not-address: where the setup stands
        for i, k in enumerate(KINDS):
            line, fill = self.colours[k]
            setup[at + 16 * i:at + 16 * i + 4] = bytes((0, line, fill, 0xFF))                    # not-address: colours of a kind; the ring gets the field's
        self.stub_extra, self.setup_call = bytes(setup), 0xD000                                 # not-address: the same
        for name, site, skip in WAYS:
            c, a = self.code(name), S(site) + skip
            self.sites.append((a, T.expected('local.' + site)[skip:skip + len(c)], c))
        for n, w in SITES:
            if w == 'w_isr':
                continue                                                                        # `first` puts it there
            if w not in self.unhook:
                self.sites.append((T.site(n), T.expected(n)[:3], jump(y[w])))

    def code(self, name):
        c = bytearray(Plain.code(self, name))
        if name == 'first' and hasattr(self, 'syms'):
            y = self.syms
            for k, v in zip(('first_a', 'first_b', 'first_c'), jump(y['w_isr'])):
                c[y[k] - y['first'] + 1] = v
        return bytes(c)

    def apply(self, snap):
        if T.check(snap):
            raise ValueError('Not the supported Black Raven start state')
        runs = pictures(snap.banks[5])
        tab = rows(runs, None)
        if len(tab) > 0x1100:                                                                   # not-address: asm CELLS
            raise ValueError('the pictures\' rows are %d bytes' % len(tab))
        page, handlers = self.code_page, {}
        at = self.syms['t_effects'] - 0xA000                                                    # not-address: slot 5 of eight
        for v in range(1, 19):                                                                 # not-address: effects
            o = S('effect.table') + 2 * v & 0x3FFF                                              # not-address: in the bank
            handlers[v] = snap.banks[5][o] | snap.banks[5][o + 1] << 8
            page[at + v - 1] = 4 if handlers[v] in BIG_EFFECTS else 1
        self.extra_banks[PG_CODE // 2] = bytes(page) + bytes(tab).ljust(PAGE, b'\0')
        setup, y = bytearray(self.stub_extra), self.syms                                        # it stands first: diskcard.install puts its own behind it
        table = run_table(runs, self.outline)
        if len(table) > 24 * 8:                                                                 # not-address: asm runs
            raise ValueError('%d runs of pictures' % len(runs))
        setup[y['runs'] - 0xD000:y['runs'] - 0xD000 + len(table)] = table                       # not-address: where the setup stands
        self.stub_extra, self.runs = bytes(setup), runs
        self.made = ready(snap.banks, runs, self.outline)                                       # for the checks: not in the build
        Plain.apply(self, snap)


BIG_EFFECTS = {T.site('local.effect.%s' % n) for n in ('blast', 'boom', 'burst', 'flame', 'fire32')}


def disk_problem(path):
    """Why this file is not the disk the build reads on the card, or None"""
    try:
        d = diskset.Disk(str(path))
        want = diskset.match(d, T.data['disks'])
    except (OSError, ValueError) as e:
        return str(e)
    return None if want is T.data['disks'][1] else '%s is disk 1: the card needs disk 2' % os.path.basename(str(path))


def boot_check(nex, z80, patch):
    from . import nextboot
    return [(nl, x) for nl in (False, True) for x in nextboot.check(nex, z80, patch, nexload=nl)]


FASTER = {'Faster big battles': 'The game does not wait while the soldiers it no longer draws itself would be drawn: battles with many soldiers run faster '
                                 'than in the original'}


def build(z80, out, name, say=print):
    """-> (all booted right, the default Patch)"""
    from . import figoutline
    ok, first, files = True, None, {}
    for word, what, make in (('_sprites', 'Sprites', Patch), ('_nooutline', 'No outline', lambda: Patch(outline=False)),
                             ('_faster', 'Faster', lambda: Patch(faster=True)), ('', 'Plain', Plain)):
        p, f = make(), os.path.join(str(out), name + word + '.nex')
        zt.convert(str(z80), f, None, True, quiet=True, patch=p)
        with open(f, 'rb') as g:
            data = zt.automap_off(g.read())
        with open(f, 'wb') as g:
            g.write(data)
        bad = boot_check(f, str(z80), p)
        ok, files[word], first = ok and not bad, os.path.basename(f), first or p
        say('%-10s: %s  %s  boot %s' % (what, os.path.basename(f), hashlib.md5(data).hexdigest(), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:600]))
    toggles = figoutline.toggle(files['_nooutline'])
    toggles.update({k: {'logic': False, 'what': v, 'default': files['_faster'], 'loading': None, 'colours': {}} for k, v in FASTER.items()})
    with open(os.path.join(str(out), name + '_outputs.json'), 'w') as g:
        json.dump({'default': files['_sprites'], 'plain': files[''], 'toggles': toggles}, g, indent=1)
    return ok, first


def made(z80):
    """make(**options) -> a Patch applied to the start state (its pictures are there): for the checks"""
    def make(**k):
        p = Patch(**k)
        p.apply(zt.load_snapshot(str(z80)))
        return p
    return make


def verify(patch, rzx_path, stop=None, collect=0, progress=None, seen=None):
    """-> (Counter, examples, states of every hook for the unit cases)"""
    from . import black_raven_verify as V
    c = V.play(patch, str(rzx_path), stop, collect=collect, seen=seen)
    verify.last = c
    return c.c, c.examples, c.states


def unit_tests(patch, states, few=False):
    from . import black_raven_verify as V
    return V.unit_tests(patch, states, few)


def negative_patches(make):
    from . import black_raven_verify as V
    return V.negative_patches(make)


def hook_times(checker):
    """-> T of the original and of the build in every picture and scroll step so far"""
    return tuple(checker.t)


VIS_METHOD = 'the original\'s own screen'
VIS_ZERO = 'every dot of every picture, a figure\'s too, is compared with the original\'s screen: a figure in the wrong order or uncut is a wrong dot'


def auto(a, z80, name, out, say):
    from . import lookcheck, runchecks, spritecheck, visiblecheck
    say('Game      : %s' % name)
    say('Engine    : %s (figures as sprites in the colours of their side; disk 2 and the saved games on the card)' % GAME)
    ok, _p = build(z80, out, name, say)
    disks = [str(d) for d in getattr(a, 'disk', None) or [] if not disk_problem(d)]
    for d in disks:
        files = [os.path.join(str(out), name + w + '.nex') for w in ('', '_sprites')]
        n, bad = disk_check(z80, files[0], d, few=bool(getattr(a, 'quick', None)))
        if card_code(files[0]) != card_code(files[1]):                                          # the start-up of the other one makes pictures: too long for the model
            bad = bad + ['the sprite build has other code for the card']
        ok = ok and not bad
        say('Disk      : %s: %d files and saved games asked for by the game\'s own routines -> %s' % (os.path.basename(d), n, 'IDENTICAL' if not bad else 'FAILED %s' % bad[:3]))
    if not disks:
        say('Disk      : disk 2 is not given: its files are not compared')
    make, seen, reached, states = made(z80), spritecheck.Passes(), 0, {}
    for r in list(a.rzx or []):
        c, ex, got = verify(make(), r, stop=getattr(a, 'quick', None), collect=4, seen=seen)          # not-address: states of a kind
        for k, v in got.items():
            if len(v) > len(states.get(k, [])):
                states[k] = v
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        ok = ok and not fails
        reached += c['figure dots']
        say('Look      : ' + lookcheck.own(runchecks.RUN, verify.last.own, source='screen'))
        ok = ok and not verify.last.own.wrong
        ends = [k for k in c if k.startswith('ends:')]
        say('Verify    : %s  %d frames, %d pictures, %d scroll steps, %d whole interrupts, %d figures, %d figure dots -> %s%s' % (os.path.basename(str(r)), c['frames'],
            c['pictures'], c['scrolls'], c['interrupts compared'], c['figures'], c['figure dots'], 'IDENTICAL' if not fails else 'FAILED %s' % fails, ' (%s)' % ends[0] if ends else ''))
        for k, (n, o, b) in sorted(verify.last.per.items()):
            say('            %-13s %6d, original %7d T, build %7d T' % (k, n, o / max(1, n), b / max(1, n)))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:300]))
    if a.rzx:
        for what, k in (('Unit', {}), ('Unit, no outline', dict(outline=False)), ('Unit, faster', dict(faster=True))):
            u = unit_tests(make(**k), states)
            bad = [x for x in u if x.endswith('FAIL!')]
            ok = ok and not bad
            say('%-10s: %s' % (what, ', '.join('%s %d' % x for x in sorted(u.items()))))
        caught = {n: any(k.endswith('FAIL!') for k in unit_tests(q, states, few=True)) for n, q in negative_patches(make)}
        runchecks.negatives(runchecks.RUN, caught)
        missed = [n for n, hit in caught.items() if not hit]
        say('Negatives : %d of %d caught%s' % (len(caught) - len(missed), len(caught), ': MISSED ' + ', '.join(missed) if missed else ''))
        vc = visiblecheck.report(runchecks.RUN, VIS_METHOD, reached, 0, 0, VIS_ZERO)
        say('Visible   : method %s; figure dots checked %d (%s)' % (VIS_METHOD, reached, VIS_ZERO))
        say(spritecheck.report(runchecks.RUN, seen))
        ok = ok and not missed and not seen.without and vc.get('status') != 'fail'
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok


# ---- painting ---------------------------------------------------------------------------------------------------------------------------
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'profiles', GAME + '_colours.json'),
            'clear': False,
            'roles': dict(made='hardware sprites, their pictures made at the start from the player\'s copy', kinds=KINDS, body=LINE, inside=FILL, outline=RING,
                          entries={k: tuple(16 * i + e for e in (LINE, FILL, RING)) for i, k in enumerate(KINDS)}),         # not-address: colours of a kind
            'note': 'Whole kinds take a colour: human, kung, neutral, fallen, effect, arrow. The ring round a figure has the colour of the level\'s field '
                    'until it is painted'}
COLOURS = RECOLOUR['colours']
PARTS = {'body': LINE, 'inside': FILL, 'outline': RING}
# the colours a "figures" section names, 1-15: 1 black (the lines), 2 the kind's own, 3 black, then white, dark white, dark red, red, orange, yellow,
# green, dark green, cyan, blue, dark magenta, magenta
PAINTS = (0x00, None, 0x00, 0xFF, 0xB6, 0xA0, 0xE0, 0xF0, 0xFC, 0x1C, 0x14, 0x1F, 0x03, 0xA2, 0xE7)                 # not-address: RRRGGGBB here


class _Painted:
    """A build's bytes that carry the figures' colours: the start-up's palette and its table of pictures, the hooks' note of painted rings"""

    def __init__(self, nex):
        from . import recolour as rc
        y = {k: int(v, 16) for k, v in load_profile()['hooks']['syms'].items()}
        self.nex, banks, size = nex, rc.banks(nex), 16 * len(KINDS)                          # not-address: colours of a kind
        self.stub, self.page = bytearray(banks.get(zt.STUB_BANK) or b''), bytearray(banks.get(PG_CODE // 2) or b'')
        self.at, self.runs, self.painted = y['colours'] - zt.STUB_ORG, y['runs'] - zt.STUB_ORG, y['v_painted'] - 0xA000        # not-address: slot 5 of eight
        table = self.stub[self.at:self.at + size]
        if not self.page or len(table) < size or not any(table) or any(any(table[i + 4:i + 16]) for i in range(0, size, 16)):        # not-address: free colours of a kind
            raise ValueError('not a build of Black Raven with its figures as sprites')

    def colour(self, i, part, c):
        self.stub[self.at + 16 * i + PARTS[part]] = c                                        # not-address: colours of a kind

    def ring(self, i, c):
        """Kind i's ring: None = the field's colour, 0 = no ring, else its colour, 256 = black"""
        at = self.runs
        while self.stub[at] != 0xFF:                                                         # not-address: the table's end
            if self.stub[at + 7] >> 4 == i:
                self.stub[at + 6] = self.stub[at + 6] & 0x7F | 0x80 * (c == 0)
            at += 8                                                                          # not-address: bytes of a row
        self.page[self.painted] = self.page[self.painted] & ~(1 << i) | (bool(c) << i)
        self.colour(i, 'outline', (c or 0xFF) & 0xFF)

    def bytes(self):
        from . import recolour as rc
        return rc.splice(self.nex, {zt.STUB_BANK: bytes(self.stub), PG_CODE // 2: bytes(self.page)})


def recolour(nex, cmap):
    """Built .nex bytes + {"kind:part": RRRGGGBB, 256 = black} -> (new .nex bytes, info)"""
    b, used = _Painted(nex), 0
    for key, c in cmap.items():
        kind, _, part = key.partition(':')
        if kind in KINDS and part in PARTS:
            if part == 'outline':
                b.ring(KINDS.index(kind), c or 256)                                          # not-address: black
            else:
                b.colour(KINDS.index(kind), part, 0 if c > 255 else c)                       # not-address: a colour
            used += 1
    out, changed = b.bytes()
    return out, {'banks changed': changed, 'map entries used': used, 'map entries ignored': len(cmap) - used}


def dress_figures(nex, rules):
    """A paint file's "figures" section on a built .nex"""
    from . import figpaint
    if any(':' in k for k in rules):
        raise ValueError('figures: a whole kind takes a colour here: its pictures are made when the game starts')
    b = _Painted(nex)
    for i, k in enumerate(KINDS):
        for part, v in figpaint.rule_for(rules, k).items():
            if part == 'outline':                                                            # 2: the level's field colour, as the build has it
                b.ring(i, 0 if not v else None if v == 2 else PAINTS[v - 1] or 256)          # not-address: black
            else:
                b.colour(i, part, 0 if not v else COLOUR[k][part != 'body'] if v == 2 else PAINTS[v - 1])
    return b.bytes()[0]


def colour_identity(peek):
    """Which game a paint file belongs to: the figures' drawer"""
    a = S('plot.entry')
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'raven-kinds-1: kind:part', 'inputs': hashlib.md5(bytes(peek(a + i) for i in range(18))).hexdigest(),       # not-address: a length
            'geometry': None}


def scenery_map(peek):
    from . import scenerypaint
    return scenerypaint.ula_map(peek)


# ---- the disk, proven --------------------------------------------------------------------------------------------------------------
FILES = {'tiles': (1, (1, 2, 3, 4)), 'view': (1, (6,)), 'panel': (7, (7, 8)), 'music': (6, range(9, 17)),
         'level.start': (0, (*range(18, 35), *range(36, 53)))}                                      # not-address: bank, the files' numbers
TABLE, SLOT_A = 17, 4                           # not-address: disk 2's sector with its table; the first track of a saved game


class _Card(diskcard._Next):
    """The build on sdsave's model of the machine and its card: one routine of the game's at a time"""

    def __init__(self, nex, port, files, setup):
        from . import sdsave
        sdsave.Machine.__init__(self, nex, files, p7ffd=port, alt=bytes(zt.rom48()), setup=setup, game_area=False)

    def call(self, at, pushed=(), **regs):
        """-> registers when it is back; the card's calls counted in self.calls"""
        stack = [0, *pushed][::-1]                                  # what it pops first stands lowest
        sp = S('stack') - 2 * len(stack)
        for i, v in enumerate(stack):
            self.poke(sp + 2 * i, v & 255)
            self.poke(sp + 2 * i + 1, v >> 8)
        sim = self._sim({'PC': at, 'SP': sp, **regs})
        r = sim.registers
        for _ in range(60000000):                                   # not-address: far more instructions than the longest load
            if not r[24] and r[12] == S('stack'):
                return r
            if r[24] == 8 and self.nr[0x0A] & 0x10:                 # not-address: RST 8 with the card's ROM on
                self.esx(r, sim)
            else:
                sim.opcodes[sim.memory[r[24]]]()
        raise RuntimeError('0x%04X never came back' % at)


def card_code(nex):
    """The bank of the card's module in a build"""
    from . import recolour as rc, sdsave
    with open(nex, 'rb') as f:
        return bytes(rc.banks(f.read())[sdsave.MP_BANK])


def disk_check(z80, nex, disk_path, few=False):
    """Every file the game can ask for, loaded by the game's own routine from the disk (nexclash/betadisk.py) and by the build's from the card: the same
    memory from the first byte to the last, the same HL and carry; a saved game written by both: the same sectors, and read back. -> (loads, failures)"""
    from skoolkit.simulator import Simulator
    from . import betadisk as D
    disk, bad, n, p = diskset.Disk(str(disk_path)), [], 0, Plain()
    snap = zt.load_snapshot(str(z80))
    with open(str(disk_path), 'rb') as f:
        files = {DISK: f.read()}
    table, at = disk.part(TABLE, 1)[2:] + disk.part(TABLE + 1, 1), S('file.table')
    ours = [(a, a + len(new)) for a, _old, new in p.sites]
    free = [(S('stack') - 28, S('stack')), (S('file.vars'), S('file.vars') + 6),       # not-address: lengths
            (S('disk.errors'), S('disk.errors') + 1)]
    for kind, (bank, numbers) in FILES.items():
        port = 0x18 | bank
        for k in list(numbers)[:1] if few else numbers:
            mem = [0] * hwaddr.SCREEN + list(snap.banks[5]) + list(snap.banks[2]) + list(snap.banks[bank])
            mem[at:at + 128] = table[:128]                          # not-address: entries of two bytes
            mem[S('disk.drive')] = 0
            s, d = Simulator(mem), D.Drive(dict(disk.sectors))
            r, to = s.registers, S(kind)
            r[D.SP], r[D.A], r[D.H], r[D.L] = S('stack'), k, to >> 8, to & 255
            D.run(s, S('file.load'), d)
            m = _Card(nex, port, files, p.setup_call)
            for i, v in enumerate(table[:128]):                     # not-address: the same
                m.poke(at + i, v)
            q = m.call(S('file.load'), AF=k << 8, HL=to)
            skip = np.zeros(0x10000, bool)
            for a, e in ours + free:
                skip[a:e] = True
            got = np.array([m.peek(a) for a in range(hwaddr.SCREEN, 0x10000)], np.uint8)
            wrong = np.nonzero((got != np.array(s.memory[hwaddr.SCREEN:], np.uint8)) & ~skip[hwaddr.SCREEN:])[0] + hwaddr.SCREEN
            n += 1
            if len(wrong) or m.bad or (r[D.H], r[D.L], r[D.F] & 1) != (q[6], q[7], q[1] & 1) or not d.log:
                bad.append('file %d: %d bytes differ from 0x%04X on, card calls %s' % (k, len(wrong), wrong[0] if len(wrong) else 0, m.bad[:2]))
    for slot in (0,) if few else (0, 7):                            # not-address: slots of the save box
        mem = [0] * hwaddr.SCREEN + list(snap.banks[5]) + list(snap.banks[2]) + list(snap.banks[7])
        mem[S('disk.drive')] = 0
        s, d = Simulator(mem), D.Drive({k: bytes(256) for k in range(66 * 32)})
        r, m = s.registers, _Card(nex, 0x1F, files, p.setup_call)
        track = 8 * slot + SLOT_A
        r[D.SP] = S('stack') - 2
        s.memory[r[D.SP]:S('stack')] = [0, track]
        r[D.SP] -= 2                                                # run() pushes its own return: the entry pops the slot first
        s.memory[r[D.SP]:r[D.SP] + 2] = [0, track]
        first = S('save.first')
        for a, _old, new in p.sites:                                # both save the game's own bytes
            for i in range(len(new)):
                m.poke(a + i, new[i])
        kept = bytes(m.peek(first + i) for i in range(73 * 256))    # not-address: a saved game's sectors
        s.memory[first:first + len(kept)] = kept
        _run_save(s, d, track)
        m.call(S('save.write'), pushed=(track << 8,))
        written = b''.join(d.sectors[(track + i // 16) * 32 + i % 16] for i in range(73))            # not-address: the same; one side only
        card = m.files.get(SAVES, b'')[track * 4096:][:len(written)]                                      # not-address: bytes of a track
        if written != kept or card != kept or m.bad:
            bad.append('saved game %d: the disk %s, the card %s, %s' % (slot, written == kept, card == kept, m.bad[:2]))
        m.call(S('inner.fetch'), BC=73 << 8, DE=track << 8 | 1, HL=S('view') - 0x2000)               # not-address: a saved game's sectors
        if bytes(m.peek(S('view') - 0x2000 + i) for i in range(len(kept))) != kept:
            bad.append('saved game %d is not read back' % slot)
        n += 1
    return n, bad


def _run_save(cpu, drive, track):
    """The original's save from where it takes the track off the stack, to its jump at the end"""
    from . import betadisk as D
    r, m, ops, end = cpu.registers, cpu.memory, cpu.opcodes, S('save.unlock')
    r[D.PC] = S('save.write')
    for _ in range(3000000):                                        # not-address: more instructions than it takes
        if r[D.PC] == end:
            return
        if r[D.PC] in D.DOOR:
            if not drive.rom(cpu):
                r[D.PC] = D.pop(cpu)
            continue
        ops[m[r[D.PC]]]()
    raise RuntimeError('the original\'s save does not end: %s' % drive.log[-3:])
