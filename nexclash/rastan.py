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

from . import bankednext, enginekit, figpaint, hooklib, hwaddr, scenerypaint, sitetable, sk, z80n

RECORD = 'rastan'
T = sitetable.load(RECORD)
S = T.site
HOOK_PAGE, COLOUR_PAGE, READER_PAGE, PART_PAGE = 24, 25, 26, 32          # 8K pages, as in the source
PART_BANK, PARTS, PART = PART_PAGE // 2, 12, 13568              # banks 16 to 27: a part each, its bytes from the bank's first on
ENTRY = S('local.entry')                          # DI / LD SP,0 / sets up IM 2: where the loaded game starts
TOP, DONE = S('local.objects.call'), S('local.update.end')      # an update's first drawing, and behind its last step
COPIED = S('local.restore.call')        # the first instruction after the copy to the screen
BASE = S('local.part.base')
TUNE = S('local.tune.key.a'), S('local.tune.key.b')              # where the feeder makes a part's tune look at the pad too
FIGS, OBJS = S('local.figures.table'), S('local.objects.table')
KINDS = ('hero', 'weapon', 'beast', 'four arms', 'soldier', 'bat', 'wizard', 'horned', 'snake', 'lizard', 'shield', 'boss', 'item', 'burst', 'own shot', 'shot')
BY_TYPE = {1: 'beast', 2: 'four arms', 3: 'four arms', 4: 'soldier', 5: 'soldier', 6: 'bat', 7: 'wizard', 8: 'wizard', 9: 'horned', 10: 'horned', 11: 'weapon', 12: 'snake', 13: 'lizard',
           14: 'lizard', 15: 'shield', 16: 'shield', 17: 'shield'}
# the arcade's colours, RGB333, by the parts whose round and place it has them in; '*': in every part. The build's own table, asm/rastan_hooks.asm's, is another
# copy, written out by part: the check holds them against each other
ARCADE = {'hero': {'*': (7, 5, 4)}, 'weapon': {'*': (7, 7, 7)}, 'beast': {'AE': (7, 3, 1), 'J': (0, 5, 0)}, 'four arms': {'AC': (0, 4, 6), 'GK': (6, 0, 0)}, 'soldier': {'AC': (2, 5, 0), 'K': (6, 3, 0)},
          'bat': {'*': (4, 3, 0)}, 'wizard': {'BDFHJ': (0, 5, 4), 'L': (7, 3, 0)}, 'horned': {'BD': (0, 5, 0), 'FJ': (4, 4, 4), 'HL': (6, 5, 0)}, 'snake': {'*': (1, 4, 0)}, 'lizard': {'E': (2, 5, 0), 'GI': (6, 3, 0)},
          'shield': {'*': (7, 7, 3)}, 'boss': {'B': (6, 1, 0), 'D': (0, 5, 6), 'F': (5, 0, 4), 'H': (2, 5, 3), 'J': (0, 5, 0), 'L': (7, 2, 0)}, 'item': {'*': (7, 5, 0)}, 'burst': {'*': (7, 3, 0)},
          'own shot': {'*': (7, 6, 0)}, 'shot': {'*': (7, 2, 0)}}
INKY_TYPES = {6, 10, 16, 17}            # pictures nearly all ink: the ink takes the colour, their paper is black
INKY = {S('local.picture.' + k) for k in ('burst', 'gem', 'thing.a', 'thing.b')}
MAXTILE = 64
CMP = tuple(hooklib.CMP)                # every register but R (the game reads it for chance), T and MEMPTR
CHANCE = tuple(S(n) for n in T.sites if n.startswith('local.chance.'))
DECISIONS = {'figures': 'one colour a kind and part, as in the arcade (the owner, 2026-12-30), black lines and a black outline made of the picture\'s own rim of paper', 'scenery': 'the original', 'depth': 'the original\'s: a later figure over an earlier one, small objects behind',
             'pace': 'the original\'s: the time its composition takes is waited out', 'multiload': 'the parts from memory, no messages and no key'}
OPTIONS = {'Original colours': (('opt_colour', 1, 0),), 'Painted scenery': (('opt_scene', 0, 1),)}         # a byte of the hooks' page
CHANGED = {'Original colours': 1, 'Painted scenery': 1}       # bytes of the build an option changes
# painting (docs/COLOURS.md): a paint file's "figures" section gives each kind's body, inside and outline a colour in every part, or leaves the outline out. The
# build has none of it; a paint file puts asm/rastan_paint.asm into the two gaps of the hooks' page.
COLOURS = 'docs/profiles/rastan_colours.json'   # a paint file for the build; none yet: the arcade's colours, asm/rastan_hooks.asm
RECOLOUR = {'game': RECORD, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(made='the hooks make them in play from the pictures the game composes', kinds=KINDS, body=1, inside=2, outline=3),
            'note': 'only the "figures" section, a kind at a time. body: the black lines, and the black dots inside a picture that is nearly all ink; inside: '
                    'the coloured part; outline: the black dots with a clear dot beside them, 0 leaves them out. A shot has no body. 1 to 3: the kind\'s own '
                    'black, the part\'s colour, black; 4 to 15: white, grey, dark red, red, orange, yellow, green, dark green, cyan, blue, dark magenta, magenta'}
PAINTS = ((0xFF, 1), (0xB6, 1), (0xA0, 0), (0xE0, 0), (0xF0, 0), (0xFC, 0), (0x1C, 0), (0x14, 0), (0x1F, 1), (0x03, 1), (0xA2, 1), (0xE3, 1))      # 4 to 15; not-address: RRRGGGBB and B
scenery_map = scenerypaint.ula_map      # one ink on one paper a cell, in the screen's own cells


def load_profile():
    return enginekit.load_profile(RECORD)


def is_rastan(snap):
    return T.accepts(snap)


def arcade(kind, part):
    """The kind's colour in a part (0 to 11): the arcade's there, or in the nearest round that has one, the earlier of two"""
    have = {ord(letter) - 0x41: rgb for letters, rgb in ARCADE[kind].items() for letter in ('ABCDEFGHIJKL' if letters == '*' else letters)}
    return have[min(have, key=lambda q: (q != part, abs(q // 2 - part // 2), q))]


def figure_rules():
    """The "figures" section of the build's paint file; {}: none"""
    import json

    from . import recolour
    p = os.path.join(recolour.HERE, recolour.build_colours_path(COLOURS))       # an absolute one stays itself
    if not os.path.exists(p):
        return {}
    with open(p) as f:
        return figpaint.check_rules(json.load(f).get(figpaint.SECTION) or {})


# site, the opcode, the hook, NOPs after it
SITES = (('local.figure.put', 0xC3, 'h_fig', 0), ('local.object.put', 0xC3, 'h_obj', 0), ('local.copy.call', 0xCD, 'h_show', 0), ('local.restore.call', 0xCD, 'h_restore', 0),
         ('local.over.text', 0xCD, 'h_over', 0), ('local.play.end', 0xCD, 'h_end', 0), ('local.part.end', 0xCD, 'h_done', 2), ('screen.clear', 0xCD, 'h_clear', 0),
         ('irq.handler', 0xC3, 'h_isr', 0), ('local.load.entry', 0xC3, 'h_load', 0), ('local.keys.call', 0xCD, 'h_keys', 0), ('local.menu.start', 0xCD, 'h_start', 2),
         ('local.keys.wait.row', 0xC3, 'h_wait', 0), ('local.title.hero', 0xC3, 'h_title', 0), ('local.fade', 0xCD, 'h_fade', 0))
REWIND = 'local.load.rewind'            # JR NZ past the REWIND message -> JR
CREDITS = 'local.credits.end'           # JR to the second wait for a key -> past it, for the button of a pad


def parts_of(tape):
    """The twelve parts from a tape: each block of 13,568 bytes that follows the short block with its letter. -> [bytes]"""
    from . import nxc
    with open(str(tape), 'rb') as f:
        raw = f.read()
    out, letter = {}, None
    for at, n in nxc.tape_blocks(raw, nxc.kind_of_name('t.tzx' if raw[:7] == b'ZXTape!' else 't.tap')):
        d = raw[at + 1:at + n - 1]                                      # less the flag and the parity
        if 1 <= len(d) <= 3 and 0x41 <= d[0] < 0x41 + PARTS:
            letter = d[0] - 0x41
        elif len(d) == PART and letter is not None:
            out[letter], letter = d, None
    if sorted(out) != list(range(PARTS)):
        raise ValueError('not the twelve parts on this tape: %s' % ''.join(chr(0x41 + k) for k in sorted(out)))
    return [out[k] for k in range(PARTS)]


def reader(hooks, syms, path=None):
    """The page of the picture pack's reader (nxb.reader_page). path: a test build's, for a loader that does not write it"""
    from . import nxb
    from . import rastan_scene as scene
    return bytes(nxb.reader_page(bytes.fromhex(hooks['reader']), syms, syms['reader_org'], (scene.GAME_ID, scene.FITS, scene.CODEC), path or os.environ.get('NEXCLASH_PACK_PATH')))


class Patch(object):
    """The hooks, the sites and the parts, for z80tonex.convert. options: names of OPTIONS to have on. rules: a paint file's "figures" section (none
    given: the build's own paint file's)."""
    name = RECORD
    uses_printer_buffer = False
    altrom, ram_slot1_after_alt = (0x2000, 0x2000), True        # Sinclair's ROM at 0 (the game reads some of it), the hooks' page at 0x2000
    setup_call = None
    tail_addr = S('start.tail')         # nothing of the game uses it
    stub_extra = hook_page_data = b''

    def __init__(self, options=(), profile=None, parts=None, rules=None, pack_path=None):
        hooks = (profile or load_profile())['hooks']
        self.scene = bytes.fromhex(hooks['scene'])          # the painted view's code, behind the colours by part
        self.syms = {k: int(v, 16) for k, v in hooks['syms'].items()}
        self.code = bytearray(bytes.fromhex(hooks['hooks']).ljust(8192, b'\0'))
        for o in options:
            for name, old, new in OPTIONS[o]:
                a = self.syms[name] - 0x2000
                if self.code[a] != old:
                    raise ValueError('an option does not find its byte at %s' % name)
                self.code[a] = new
        self.screens = bytearray(bytes.fromhex(hooks['screens']))           # what is done outside play, behind the colours by part
        self.bank = painted(bytes(self.code) + (_own() + self.screens + self.scene).ljust(8192, b'\0'), figure_rules() if rules is None else rules)
        self.code, self.table = bytearray(self.bank[:8192]), bytearray(self.bank[8192:8192 + len(_own())])          # the hooks' page; the colours by part, in the page behind it
        self.look = _parts(self.bank)[1] if _is_painted(self.bank) else None            # painted: which kinds have their outline
        self.slot1 = (HOOK_PAGE, self.syms['regblock'])
        self.page = bytes(self.code)
        self.parts = parts
        for d in parts or ():
            if len(d) != PART or any(d[a - BASE:a - BASE + 3] != b'\x97\xDB\xFE' for a in TUNE):
                raise ValueError('a part without its tune')
        self.extra_banks = {HOOK_PAGE // 2: self.bank, READER_PAGE // 2: reader(hooks, self.syms, pack_path).ljust(hwaddr.BANK_SIZE, b'\0')}
        for k, d in enumerate(parts or ()):
            self.extra_banks[PART_BANK + k] = d.ljust(hwaddr.BANK_SIZE, b'\0')
        self.sites = [(S(name), T.expected(name), bytes([op, self.syms[hook] & 255, self.syms[hook] >> 8]) + b'\0' * nops) for name, op, hook, nops in SITES]
        self.sites.append((S(REWIND), T.expected(REWIND)[:1], b'\x18'))
        self.sites.append((S(CREDITS) + 1, T.expected(CREDITS)[1:2], b'\x09'))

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


# ---- painting: the pictures are made in play, so a paint file changes the colours of the parts and which kinds have an outline
@functools.lru_cache(maxsize=1)
def _paint():
    """-> the painting's two blocks as (place in the page, bytes), its symbols, its changes to the hooks as (place, the bytes there, the bytes instead)"""
    h = load_profile()['paint_hooks']
    syms, raw, links, i = {k: int(v, 16) for k, v in h['syms'].items()}, bytes.fromhex(h['links']), [], 0
    while i < len(raw):
        a, n = raw[i] | raw[i + 1] << 8, raw[i + 2]
        links.append((a - 0x2000, raw[i + 4:i + 4 + n], raw[i + 4 + n:i + 4 + 2 * n]))
        i += 4 + 2 * n
    return [(syms[k] - 0x2000, bytes.fromhex(h[k])) for k in ('paint_a', 'paint_b')], syms, links


def _is_painted(code):
    return any(any(code[at:at + len(block)]) for at, block in _paint()[0])


def _own():
    """The build's own colours: a part after the other, in each the 16 kinds, of each the body's black, the colour, the outline's black: RRRGGGBB, B"""
    return bytes.fromhex(load_profile()['hooks']['colours'])


def _place(part, kind, role):
    """Where a colour is in the hooks' bank"""
    return 8192 + 6 * (len(KINDS) * part + kind) + 2 * role


def _parts(bank):
    """What the hooks' bank shows -> the colours as _own has them, [1: the kind has its outline]"""
    on = _paint()[1]['p_lined'] - 0x2000
    return bytes(bank[8192:8192 + len(_own())]), [int(v != WITHOUT) for v in bank[on:on + len(KINDS)]] if _is_painted(bank) else [1] * len(KINDS)


WITHOUT = 0xA3                          # AND E, in the painting's table: the kind's outline is left out


def unpainted(bank):
    """The hooks' bank without the painting's blocks and with the build's own colours"""
    bank = bytearray(bank)
    if _is_painted(bank):
        blocks, _, links = _paint()
        for a, old, new in links:
            if bank[a:a + len(new)] != new:
                raise ValueError('not a painted build of this version')
            bank[a:a + len(old)] = old
        for at, block in blocks:
            bank[at:at + len(block)] = bytes(len(block))
        bank[8192:8192 + len(_own())] = _own()
    return bytes(bank)


def painted(bank, rules):
    """The hooks' bank with a paint file's rules on what it shows: a colour it names is the kind's in every part. All as it is without a paint file: the
    bank without the painting's blocks."""
    if any(':' in k for k in rules):
        raise ValueError('figures: a kind\'s pictures are painted together (%s), one picture cannot be' % ', '.join(KINDS))
    table, lined = _parts(bank)
    out, own = bytearray(unpainted(bank)), _own()
    out[8192:8192 + len(own)] = table
    for k, kind in enumerate(KINDS):
        for i, role in enumerate(figpaint.PARTS):
            n = figpaint.rule_for(rules, kind).get(role)
            if n is None:
                continue
            if role == 'outline':
                lined[k] = int(n > 0)
            for q in range(PARTS):
                a = _place(q, k, (n or i + 1) - 1) - 8192               # its own colours: as they are in this part
                out[_place(q, k, i):_place(q, k, i) + 2] = own[a:a + 2] if n <= 3 else PAINTS[n - 4]
    if out[8192:8192 + len(own)] == own and all(lined):
        return bytes(out)
    blocks, syms, links = _paint()
    for at, block in blocks:
        if any(out[at:at + len(block)]):
            raise ValueError('the painting\'s place is taken')
        out[at:at + len(block)] = block
    for a, old, new in links:
        if out[a:a + len(old)] != old:
            raise ValueError('not the hooks\' bytes at %04X' % (a + 0x2000))
        out[a:a + len(new)] = new
    on = syms['p_lined'] - 0x2000
    out[on:on + len(KINDS)] = bytes(0 if v else WITHOUT for v in lined)
    return bytes(out)


def _hooks_of(nex):
    """-> the bank of a sprite build of this version, painted or not, that has the hooks; ValueError for another file"""
    from . import recolour as rc
    data = rc.banks(nex).get(HOOK_PAGE // 2)
    if data is None:
        raise ValueError('not a Rastan sprite build')
    if unpainted(data)[len(OPTIONS):] != Patch(rules={}).bank[len(OPTIONS):]:           # the first bytes are the options, one each
        raise ValueError('not this version\'s Rastan sprite build')
    return data


def dress_figures(nex, rules):
    """A paint file's "figures" section on a sprite .nex, over what it shows now. Nothing but the hooks' bank changes, which the game never reads."""
    from . import recolour as rc
    return rc.splice(nex, {HOOK_PAGE // 2: painted(_hooks_of(nex), rules)})[0]


def recolour(nex, cmap):
    """The build without paint: the pictures are made in play, so a map holds only the "figures" section (dress_figures)"""
    from . import recolour as rc
    data = _hooks_of(nex)
    if cmap:
        raise ValueError('Rastan: only the "figures" section can be painted')
    new, changed = rc.splice(nex, {HOOK_PAGE // 2: unpainted(data)})
    return new, {'banks changed': changed}


def colour_identity(peek):
    """What a paint file's names mean: the kinds, in the game whose named bytes these are (those no build changes)"""
    import hashlib
    taken = {a + i for a, _, new in Patch(rules={}).sites for i in range(len(new))} | set(range(Patch.tail_addr, Patch.tail_addr + 256))      # the start-up code is there
    d = hashlib.md5(repr(KINDS).encode())
    for name in sorted(T.sites):
        want = T.expected(name)
        if want and not taken & set(range(S(name), S(name) + len(want))):
            d.update(bytes(peek(S(name) + i) for i in range(len(want))))
    return {'schema': 1, 'game': RECORD, 'engine': RECORD, 'keys': 'figure kind: body, inside, outline', 'inputs': d.hexdigest(), 'geometry': None}


def start_state(tape_z80, out):
    """The state after the tape's main program, at the game's first own instruction."""
    from skoolkit.snapshot import Snapshot, write_snapshot
    s = Snapshot.get(tape_z80)
    if s.pc != ENTRY:
        raise ValueError('not stopped at $%04X (tap2sna.py --start %d)' % (ENTRY, ENTRY))
    write_snapshot(out, list(s.ram(-1)), ['pc=%d' % ENTRY, 'sp=%d' % s.sp, 'i=%d' % s.i, 'iy=%d' % s.iy], ['border=0', 'im=%d' % s.im, 'iff=0'])


def build(z80, out, options=(), parts=None, browser=True, rules=None):
    """The .nex with these lines on. browser: the Next's NEXLOAD writes over 0x5B00-0x5BFF, where the game keeps variables: the start-up puts it back."""
    from . import z80tonex
    if not parts:
        raise ValueError('the twelve parts are missing: --tape')
    z80tonex.convert(str(z80), str(out), patch=Patch(options, parts=parts, rules=rules), quiet=True, keep_printer_buffer=browser)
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
        self.palette, self.pal_at, self.pal_half, self.window, self.win_at, self.pad, self.halves = {}, 0, None, [0, 255, 0, 191], 0, 0, None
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
        if port & 255 == 0x1F:
            return self.pad(self.now()) if callable(self.pad) else self.pad
        return super().read_port(regs, port)

    def _attr(self, n, k, v):
        self.halves = None
        super()._attr(n, k, v)

    def shown_halves(self):
        if self.halves is None:
            self.halves = super().shown_halves()
        return self.halves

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
        if irq and r[26]:                   # counted from the handler's end: two never come closer than its own way out
            due -= 1
            if due <= 0 and sim.accept_interrupt(r, m, prev):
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
        self.model = n = Next(sim, colour_page(patch))
        sim.registers[12], sim.registers[24] = SP0, S('screen.clear')
        go(sim, (S('screen.clear') + 3,))
        self.hooks, self.palette, self.window = bytes(sim.memory[0x2000:hwaddr.SCREEN]), dict(n.palette), list(n.window)
        self.left = bytes(sim.memory[hwaddr.SCREEN:])
        self.regs = {k: n.nr.get(k) for k in (0x15, 0x4B, 0x43)}
        self.palettes = []                      # of each part, as the hooks set them
        for k in range(PARTS):
            n.palette = {}
            sim.memory[S('local.var.part')], sim.memory[SP0 - 2:SP0] = 0x41 + k, [0, 0x5B]
            sim.registers[12], sim.registers[24] = SP0 - 2, patch.syms['part_colours']
            n.nextreg(0x50, COLOUR_PAGE)
            go(sim, (hwaddr.PRINTER_BUFFER,))
            n.nextreg(0x50, 255)
            self.palettes.append(n.palette)


def colour_page(patch):
    """{8K page: its bytes}: the page behind the hooks', with the figures' colours by part and the code for the screens outside play"""
    return {COLOUR_PAGE: list(bytes(patch.table + patch.screens + patch.scene).ljust(8192, b'\0'))}


def wanted(part, rules={}):
    """{palette entry: colour, 9 bits} of the sprites in a part (0 to 11), a paint file's rules on the arcade's colours: worked out apart from the hooks' table"""
    out = {}
    for k, kind in enumerate(KINDS):
        r, g, b = arcade(kind, part)
        own = 0, r << 6 | g << 3 | b, 0
        for i, role in enumerate(figpaint.PARTS):
            n = figpaint.rule_for(rules, kind).get(role) or i + 1
            out[16 * k + 1 + i] = own[n - 1] if n < 4 else PAINTS[n - 4][0] << 1 | PAINTS[n - 4][1]
    return out


def image(patch, memory, hooks):
    """A 64K image of the game with the sites and the hooks' page in."""
    m = list(memory)
    for a, data in patch.writes(lambda x: memory[x]):
        m[a:a + len(data)] = data
    m[0x2000:hwaddr.SCREEN] = hooks
    return m


def next_from(tpl, memory, registers, rng=None):
    """The patched machine in the recorded state, the set-up long done. rng: which pattern half is on show and how many sprites are."""
    sim = machine(image(tpl.patch, memory, tpl.hooks), registers, patched=True)
    n = Next(sim, colour_page(tpl.patch))
    n.palette, n.window = dict(tpl.palettes[memory[S('local.var.part')] - 0x41]), list(tpl.window)
    sim.memory[tpl.patch.syms['v_panel']] = 1
    if rng:
        half = rng.choice((0, 64))
        sim.memory[tpl.patch.syms['v_half']], sim.memory[tpl.patch.syms['v_shown']] = half, 64
        for k, a in enumerate(n.attrs[:64]):
            a[:] = [rng.randrange(256), rng.randrange(256), 0, 0xC0 | half + k >> 1, 0x80 | (k & 1) << 6]
        for a in SCRATCH:                   # what the check leaves out of its comparison holds anything here: were it read before it is written, the game would go on differently
            sim.memory[a] = rng.randrange(256)
        for i in SPENT:
            sim.registers[i] = rng.randrange(256)
    return sim, n


# ---- what an update has to show
class Figures(object):
    """The figures and small objects of one update of the original, from the records its own composition works with."""

    def __init__(self, sim, room=MAXTILE, look=None):
        self.sim, self.objects, self.figures, self.room, self.look = sim, [], [], room, look
        self.at = {S('local.object.put'): self.object, S('local.figure.put'): self.figure}

    def fits(self, tiles):
        """Whether it becomes sprites: what finds no room any more is composed as the original does it."""
        if tiles > self.room:
            return False
        self.room -= tiles
        return True

    def object(self):
        r, m = self.sim.registers, self.sim.memory
        iy, pic = r[10] << 8 | r[11], m[r[12]] | m[(r[12] + 1) & 0xFFFF] << 8
        if not self.fits(1):
            return False
        self.objects.append((KINDS.index('own shot' if m[iy] & 0x80 else 'shot'), m[iy + 1], m[iy + 2], bytes(m[pic:pic + 8]), m[iy] & 4))
        return True

    def figure(self):
        r, m = self.sim.registers, self.sim.memory
        iy = r[10] << 8 | r[11]
        f = m[iy:iy + 33]
        if not f[3] or not f[4] or not self.fits((f[9] + 1) // 2 * ((f[8] + 1) // 2)):
            return False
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
        return True

    def cells(self):
        """{(column, row): of the view} a small object stands on"""
        return {(x, y) for _, x, y, _, _ in self.objects}

    def picture(self):
        """{row: [256 colour numbers]} the sprites have to show: 1 black, 2 the kind's colour, and 16 a kind. Painted: 3 the outline, if the kind has it."""
        out = {}

        def put(kind, x, y, width, black, edge, colour, turned):
            if self.look and not self.look[kind]:
                edge = 0
            if not 16 <= y < 144 or not black | edge | colour:
                return
            line = out.setdefault(y, [0] * 256)
            for i in range(width):
                bit = 1 << (width - 1 - i)
                if (black | edge | colour) & bit:
                    px = x + (width - 1 - i if turned else i)
                    if 0 <= px < 256:
                        line[px] = kind * 16 + (2 if colour & bit else 3 if self.look and edge & bit else 1)
        for kind, x, y, pic, _ in self.objects:
            rows = [0, 0] + [v << 1 for v in pic] + [0, 0]
            for i in range(1, 11):
                v = rows[i]
                put(kind, x * 8 - 1, y * 8 + 16 + i - 2, 10, 0, (v << 1 | v >> 1 | rows[i - 1] | rows[i + 1]) & ~v, v, 0)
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
                rim = paper & (clear[y] << 1 | clear[y] >> 1 | (clear[y - 1] if y else 0) | (clear[y + 1] if y + 1 < 8 * h else 0))
                black, colour = (paper & ~rim, ink[y]) if inky else (ink[y], paper & ~rim)
                put(kind, left * 8, top * 8 + 16 + y, width, black, rim, colour, turned)
        return {y: v for y, v in out.items() if any(v)}


def without(memory, registers, room=MAXTILE):
    """The screen the patched copy has to make: the original's own list of cells with what became sprites left out."""
    q = machine(memory, registers)
    f, r = Figures(q, room), q.registers

    def object_():
        if f.object():
            r[12], r[24] = (r[12] + 2) & 0xFFFF, S('local.object.next')

    def figure():
        if f.figure():
            r[24] = S('local.figure.next')
    go(q, (S('local.copy.call'),), {S('local.object.put'): object_, S('local.figure.put'): figure})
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
SCRATCH = set(range(S('local.compose.list'), S('local.compose.end'))) | set(range(S('local.compose.free.list'), S('local.compose.free.list') + 4)) | {S('local.compose.width.' + k) for k in 'abc'}
SCRATCH |= {FIGS + 33 * k + i for k in range(13) for i in (0x1B, 0x1C, 0x1D, 0x1E)} | {OBJS + 12 * k + i for k in range(8) for i in (8, 9)}
# a rope copies the cells it hangs over: in the original with a small object in them, in the build without; the copies and the pointers it puts back
SCRATCH |= set(range(S('local.rope.cells'), S('local.compose.list'))) | {S('local.rope.records') + 0x72 * r + 9 * k + i for r in range(3) for k in range(12) for i in (7, 8)}
SPENT = (16, 17, 20, 21)                # A'F' as the last small object, DE' as the last copy left them


def chances(m):
    """Where R is read: ten places in the game, and in the code that comes with a part."""
    d, out, a = bytes(m[BASE:BASE + PART]), list(CHANCE), -1
    while True:
        a = d.find(b'\xED\x5F', a + 1)
        if a < 0:
            return out
        out.append(BASE + a)


CLICKS = range(S('local.irq.body'), S('local.irq.end'))         # the operands the interrupt routine counts down
ENDS = (S('local.over.text'), S('local.play.end'), S('local.part.end'))
STACK, SP0 = S('local.stack.low'), 0x10000 - 16           # what is above the first is the stack's; where the tests put SP


TEXT = range(10, 22), range(6, 8)       # the cells of the view GAME OVER is printed in: columns, rows (text_test: as the original prints it)


def over_text(sprites, objects):
    """The picture of the sprites (rows of 256) without what GAME OVER covers: its cells; a small object that touches them"""
    out = {y: list(line) for y, line in sprites.items()}
    rows = range(16 + 8 * TEXT[1][0], 24 + 8 * TEXT[1][-1])
    for y in rows:
        if y in out:
            out[y][8 * TEXT[0][0]:8 * TEXT[0][-1] + 8] = [0] * (8 * len(TEXT[0]))
    return {y: line for y, line in out.items() if any(line)}, [o for o in objects if TEXT[0][0] - 1 <= o[1] <= TEXT[0][-1] + 1 and TEXT[1][0] - 1 <= o[2] <= TEXT[1][-1] + 1]


def leave(c, p, n, tag, want, cells, figures, sites=ENDS):
    """Play stops now: the figures have to be in the screen as the original leaves them there, and the sprites of the last update still over them; at GAME OVER not in the text's cells."""
    for at in sites:
        keep = list(p.registers), list(p.memory), [list(a) for a in n.attrs], bytes(n.pattern)
        p.registers[12], p.registers[24] = SP0, at
        go(p, (at + 3,) if at != S('local.play.end') else (S('local.keys.wait.any'),))
        got = screen(p.memory)
        for name, a, b, size in (('picture', want[0], got[0], 8), ('colours', want[1], got[1], 1)):
            if a != b:
                bad = {(i & 31, i // (32 * size)) for i in range(len(a)) if a[i] != b[i]}
                c['%s: cells of a small object that a rope hides in the original' % tag] += len(bad & cells)
                if bad - cells:
                    c['%s: the %s is not the original\'s!' % (tag, name)] += 1
        full, seen = figures.picture(), n.picture()
        if at == S('local.over.text'):
            whole = full
            full, touched = over_text(full, figures.objects)
            if touched:                         # these are left out whole: the picture without them
                objects, figures.objects = figures.objects, [o for o in figures.objects if o not in touched]
                full, figures.objects = over_text(figures.picture(), ())[0], objects
            c['GAME OVER over figures'] += full != whole
        if full != seen:
            c['%s: the sprites are not the last update\'s!' % tag] += 1
        if p.memory[p_sym('n_rec')]:
            c['%s: figures still noted!' % tag] += 1
        if n.nr[7] & 3 or p.memory[p_sym('v_busy')]:
            c['%s: speed left!' % tag] += 1
        if at != sites[-1]:
            p.registers[:], p.memory[:] = keep[0], keep[1]
            n.attrs[:], n.pattern[:], n.halves = keep[2], keep[3], None


@functools.lru_cache(maxsize=None)
def p_sym(name):
    return Patch().syms[name]


def past_the_map(m):
    """How many figures in view reach the map's last row, 255, or below it. The original adds row and height in eight bits: such a figure's lower rows would come out at
    the top of the view. The hooks do not do that, so it has to stay a case the game never has."""
    top = (m[S('local.var.view.y')] | m[S('local.var.view.y') + 1] << 2) & 255
    return sum(m[a] & 1 and top <= m[a + 7] < top + 16 and m[a + 7] + m[a + 8] > 255 for a in range(FIGS, FIGS + 13 * 33, 33))


def update(tpl, memory, registers, seed=0, irq=None, on=True, leaving=1, prepare=None, room=MAXTILE, whole=True):
    """One update in both, on to the same place of the next one. -> Counter; keys ending in ! are failures.
    prepare: what to do to both memories first. leaving: how many of the ways out of play are tried after it. room: sprites left for it.
    whole: False: only to behind the copy and the restoring."""
    c, rng = Counter(updates=1), random.Random(seed)
    if prepare:
        memory = bytearray(memory)
        prepare(memory)
    if past_the_map(memory):
        c['update: a figure on the map\'s last row!'] += 1
    o = machine(memory, registers)
    f = Figures(o, room, tpl.patch.look)
    chance = []
    dice = chances(memory)
    note = {a: lambda: chance.append(o.registers[15]) for a in dice}
    t0 = o.registers[25]
    go(o, (COPIED,), f.at)
    original = screen(o.memory)
    go(o, (DONE,))
    t1 = o.registers[25]
    p, n = next_from(tpl, memory, registers, rng)
    if room != MAXTILE:
        y = tpl.patch.syms
        for name, v in (('v_fresh', 0), ('n_rec', 0), ('n_comp', 0), ('n_tile', MAXTILE - room), ('v_owed', 0), ('v_rec', y['recs']), ('v_comp', y['comps'])):
            p.memory[y[name]] = v & 255
            if name in ('v_owed', 'v_rec', 'v_comp'):
                p.memory[y[name] + 1] = v >> 8
    start, speeds = n.now(), Counter()
    at = {S('local.irq.body'): lambda: speeds.update([n.nr[7] & 3])}
    go(p, (COPIED,), at, irq=irq)
    got = screen(p.memory)
    want = without(memory, registers, room) if on else original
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
    ends = (TOP,) + ENDS + (S('screen.clear'),) if whole else (DONE,)
    go(o, ends, note)
    draw = iter(chance)
    go(p, ends, at | {a: lambda: p.registers.__setitem__(15, next(draw, 0)) for a in dice}, irq=irq)
    c['chance'] += len(chance)
    if o.registers[24] not in (TOP, DONE):
        c['updates that end play'] += 1
    if o.registers[24] != p.registers[24]:
        c['update: goes on elsewhere!'] += 1
    for i in CMP:
        if o.registers[i] != p.registers[i] and i not in SPENT and whole:
            c['update: register %d!' % i] += 1
    if n.slots != {0: 255, 1: HOOK_PAGE}:
        c['update: pages left!'] += 1
    if n.nr[7] & 3:
        c['update: speed left!'] += 1
    c.update({'update: ' + k: v for k, v in n.c.items() if k.endswith('!')})
    a, b = o.memory, p.memory
    if a[hwaddr.PRINTER_BUFFER:STACK] != b[hwaddr.PRINTER_BUFFER:STACK]:
        sites = {x + i for x, _, new in tpl.patch.sites for i in range(len(new))}
        clicks = set(CLICKS) if irq else ()
        for i in range(hwaddr.PRINTER_BUFFER, STACK):
            if a[i] != b[i] and i not in SCRATCH and i not in sites and i not in clicks:
                c['update: memory %04X!' % i] += 1
    if leaving and on and room == MAXTILE:
        leave(c, p, n, 'end of play', original, f.cells(), f, ENDS[-leaving:])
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


# ---- what the recordings do not reach
def setup_test(patch, first):
    c, tpl = Counter(), Template(patch, first)
    at = S('start.tail') - hwaddr.SCREEN
    want = bytearray(image(patch, first, patch.code)[hwaddr.SCREEN:hwaddr.SCREEN + at])
    if patch.code[patch.syms['opt_colour'] - 0x2000]:           # the clear of the screen takes the old picture away first
        want[hwaddr.SCREEN_SIZE:hwaddr.SCREEN_SIZE + hwaddr.ATTR_SIZE] = bytes(hwaddr.ATTR_SIZE)
    if any(tpl.left[at:at + 168]) or tpl.left[:at] != bytes(want):
        c['set-up: memory!'] += 1
    if tpl.regs != {0x15: 1, 0x4B: 0, 0x43: 0} or tpl.window != [0, 255, 16, 143]:
        c['set-up: registers!'] += 1
    c.update(palette_test(tpl, 'set-up', figure_rules() if patch.look else {}))
    return c


PAINT_TESTS = ({'*': {'outline': 0}},           # every kind without its outline, else as it is: what the toolkit's own menu line makes
               {'*': {'outline': 4}, 'hero': {'body': 14, 'inside': 9, 'outline': 6}, 'weapon': {'body': 2, 'inside': 1}, 'bat': {'body': 4, 'outline': 0}, 'horned': {'inside': 7, 'outline': 2},
                'shield': {'body': 12, 'outline': 15}, 'boss': {'outline': 0}, 'item': {'body': 9, 'inside': 10}, 'burst': {'outline': 3}, 'own shot': {'outline': 0}, 'shot': {'outline': 8}})


def palette_test(tpl, tag, rules={}):
    """The sprites' colours in every part: the arcade's, a paint file's over them"""
    c = Counter()
    for q, got in enumerate(tpl.palettes):
        want = wanted(q, rules)
        c['%s: colours by part' % tag] += len(want)
        for i in sorted(set(want) | set(got)):
            if want.get(i) != got.get(i):
                c['%s: the %s in part %s!' % (tag, KINDS[i >> 4], chr(0x41 + q))] += 1
    return c


def paint_test(first, states):
    """Painted builds: the colours are the paint file's, every dot of body, inside and outline where it has to be, all else and the pace the original's"""
    c = Counter()
    for rules in PAINT_TESTS:
        tpl = Template(Patch(rules=rules), first)
        c.update(palette_test(tpl, 'painted', rules))
        for i, (memory, registers) in enumerate(states):
            rng = random.Random(2000 + i)
            runs = [update(tpl, memory, registers, i, leaving=3)]
            runs += [update(tpl, memory, registers, 100 * i + k, prepare=scatter(rng), whole=False, leaving=0) for k in range(3)]
            runs.append(update(tpl, memory, registers, i, prepare=click, irq=lambda: rng.randrange(60, 900), leaving=0))
            runs.append(update(tpl, memory, registers, i, room=7))
            for x in runs:
                c['painted updates'] += 1
                c.update({k.replace('update:', 'painted:'): v for k, v in x.items() if k.endswith('!')})
            x, y, _ = paced(tpl, memory, registers)
            c['painted: T original'], c['painted: T patched'] = c['painted: T original'] + x, c['painted: T patched'] + y
    if abs(c['painted: T patched'] - (1 + WAITS) * c['painted: T original']) > 0.005 * c['painted: T original']:
        c['painted: the pace!'] += 1
    tpl = Template(Patch(('Original colours',), rules=PAINT_TESTS[1]), first)
    c.update({k.replace('update:', 'painted, original colours:'): v for k, v in update(tpl, *states[0], on=False).items() if k.endswith('!')})
    return c


def part_pages(parts):
    """{8K page: its bytes} of the parts, as the build holds them."""
    banks = Patch(parts=parts).extra_banks
    return {2 * b + i: list(banks[b][8192 * i:8192 * i + 8192]) for b in range(PART_BANK, PART_BANK + PARTS) for i in (0, 1)}


def fed(d):
    """A part as the feeder leaves it: the word the original's loader sets too, and the two looks at the pad."""
    d = bytearray(d)
    to = p_sym('h_tune')
    for a, new in ((S('local.tune.vector'), (S('local.irq.jump') & 255, S('local.irq.jump') >> 8)),) + tuple((a, (0xCD, to & 255, to >> 8)) for a in TUNE):
        d[a - BASE:a - BASE + len(new)] = bytes(new)
    return bytes(d)


def load_test(tpl, memory, registers, parts):
    """Every part by its letter: its bytes where the tape puts them, nothing else changed, no text and no key."""
    c = Counter()
    for k in range(PARTS):
        p, n = next_from(tpl, memory, registers)
        n.pages.update(part_pages(parts))
        m, r = p.memory, p.registers
        m[S('local.var.part')] = 0x41 + k
        r[12], r[24], r[26], n.palette = SP0, S('local.load.call'), 0, {}
        was = list(m)
        go(p, (S('local.load.back'), S('local.text.entry'), S('local.keys.wait.any')))
        want = list(was)
        want[BASE:BASE + PART] = fed(parts[k])
        c['parts loaded'] += 1
        if r[24] != S('local.load.back') or m[:0x2000] != want[:0x2000] or m[hwaddr.SCREEN:SP0 - 16] != want[hwaddr.SCREEN:SP0 - 16]:
            c['part %s!' % chr(0x41 + k)] += 1
        if n.palette != wanted(k, figure_rules() if tpl.patch.look else {}):
            c['part %s: its colours!' % chr(0x41 + k)] += 1
        if n.slots != {0: 255, 1: HOOK_PAGE} or n.nr[7] & 3 or not r[26] or r[12] != SP0:
            c['a part: pages, speed, interrupts or stack!'] += 1
    return c


def next_game(tpl, memory, registers, parts, start, letter, credits=1):
    """From the end of play or of a part to the next update of play, by the pad's button alone, against the original with a tape that is always at
    the right place: the same part, the same memory; no text of the loader."""
    c, texts, menu = Counter(), [], []
    m0 = bytearray(memory)
    m0[S('local.var.part')], m0[S('local.var.credits')], m0[S('local.var.loaded')] = 0x41 + letter, credits, 0xFF        # and not the first load
    r0 = list(registers)
    r0[12], r0[24], r0[25], r0[26] = SP0, start, 0, 1
    p, n = next_from(tpl, m0, r0)
    n.pages.update(part_pages(parts))
    n.pad = lambda t: 16 if t % 2000000 < 300000 else 0
    p.registers[24] = start
    stop, seen = (TOP,), []
    texts_at = {S('local.text.entry'): lambda: texts.append(p.registers[6] << 8 | p.registers[7]), S('local.load.back'): lambda: seen.append(bytes(p.memory[BASE:BASE + PART])),
                S('local.menu.entry'): lambda: menu.append(n.picture()), S('main.loop'): lambda: setattr(n, 'pad', 0)}
    chance = chances(memory)
    go(p, stop, texts_at | {a: lambda: p.registers.__setitem__(15, 77) for a in chance}, limit=60000000, clock=n.now)
    o = machine(m0, r0)
    q = o.registers

    class Player(Quiet):
        def read_port(self, regs, port, *_):
            return 0 if port & 255 == 0x1F else 0xE0 if q[25] % 2000000 < 300000 else 0xFF

    def tape():
        o.memory[BASE:BASE + PART] = parts[o.memory[S('local.var.part')] - 0x41]
        v = S('local.tune.vector')
        o.memory[v], o.memory[v + 1] = S('local.irq.jump') & 255, S('local.irq.jump') >> 8
        q[12], q[24], q[26] = (q[12] + 2) & 0xFFFF, S('local.load.back'), 1
    o.set_tracer(Player())
    go(o, stop, {S('local.load.entry'): tape, S('main.loop'): lambda: o.set_tracer(Quiet())} | {a: lambda: q.__setitem__(15, 77) for a in chance}, limit=60000000, clock=lambda: q[25])
    c['games started'] += 1
    m, r = bytearray(memory), list(registers)
    m[hwaddr.SCREEN:hwaddr.ATTR], m[SP0 - 2:SP0], r[12], r[24], r[26] = bytes(hwaddr.SCREEN_SIZE), [0, 0x5B], SP0 - 2, S('local.title.hero'), 0
    title = machine(m, r)
    go(title, (hwaddr.PRINTER_BUFFER,))
    want = hero_shown(m, bytes(title.memory), memory)[0]
    if not menu or any(x != want for x in menu):
        c['the menu: not the hero with the axe!'] += 1
    c['parts loaded on the way'] += len(seen)
    v = S('local.var.part')
    c['%s -> part %s' % (chr(0x41 + letter), chr(p.memory[v]))] += 1
    if seen and seen[-1] != fed(parts[p.memory[v] - 0x41]):
        c['the next game: not its part!'] += 1
    if n.palette != wanted(p.memory[v] - 0x41, figure_rules() if tpl.patch.look else {}):
        c['the next game: not its part\'s colours!'] += 1
    if any(S('local.load.entry') <= t < BASE for t in texts):
        c['the next game: a text of the loader!'] += 1
    skip = set(SCRATCH) | {x + i for x, _, new in tpl.patch.sites for i in range(len(new))} | set(range(S('local.load.entry'), BASE)) | set(CLICKS) | {a + i for a in TUNE for i in range(3)}
    bad = [a for a in range(hwaddr.PRINTER_BUFFER, STACK) if o.memory[a] != p.memory[a] and a not in skip]
    if bad:
        c['the next game: memory %04X (%d bytes)!' % (bad[0], len(bad))] += 1
    return c


# where play ends, the part, the credits, a castle's round: into a castle, out of one, the end of the quest, the part again, a new game
WAYS = (('local.part.end', 2, 4, None), ('local.part.end', 1, 4, 1), ('local.part.end', 11, 4, 6), ('local.over.text', 2, 3, None), ('local.over.text', 2, 1, None))


def behind_test(tpl, memory, registers, parts, start, letter, credits, castle=None):
    """From the end of play or of a part to the next update, the original alone; at each hook on its way the hook and the original's own code from the same memory and registers.
    What differs behind it (every register and flag but R) has to be dead: the original goes on from there to the same update, with the same memory, registers and clock, with
    what the hook left in them and with anything in them. At a load the original's registers are the tape's: all of them count as different."""
    c, names, snaps = Counter(), {v: k for k, v in tpl.patch.syms.items()}, {}
    m0, r0 = bytearray(memory), list(registers)
    m0[S('local.var.part')], m0[S('local.var.credits')], m0[S('local.var.loaded')] = 0x41 + letter, credits, 0xFF
    if castle:
        m0[S('local.part.castle')], m0[S('local.part.castle') + 1] = 1, castle
    r0[12], r0[24], r0[25], r0[26] = SP0, start, 0, 1
    dice, load = chances(memory), S('local.load.entry')
    every, fixed = [i for i in CMP if i != 13], (12, 14, 26, 27)            # 13 is no register; SP, I and the interrupts' state have to be the original's
    pressed = lambda t: t % 2000000 < 300000

    def original(m, r, more=()):
        o = machine(m, r)
        q = o.registers

        class Player(Quiet):
            def read_port(self, regs, port, *_):
                return 0 if port & 255 == 0x1F else 0xE0 if pressed(q[25]) else 0xFF

        def tape():
            v = S('local.tune.vector')
            o.memory[BASE:BASE + PART] = parts[o.memory[S('local.var.part')] - 0x41]
            o.memory[v], o.memory[v + 1] = S('local.irq.jump') & 255, S('local.irq.jump') >> 8
            q[12], q[24], q[26] = (q[12] + 2) & 0xFFFF, S('local.load.back'), 1
        o.set_tracer(Player())
        at = {load: tape, S('main.loop'): lambda: o.set_tracer(Quiet())} | {a: lambda: q.__setitem__(15, 77) for a in dice}
        for a, note in dict(more).items():
            at[a] = lambda note=note, then=at.get(a): (note(o), then and then())
        return o, at

    def to_play(o, at):
        go(o, (TOP,), at, limit=60000000, clock=lambda: o.registers[25])
        return bytes(o.memory[hwaddr.SCREEN:]), [o.registers[i] for i in every], o.registers[25]

    def note(a, new):
        def snap(o):
            q = o.registers
            back = a + len(new) if new[0] == 0xCD else o.memory[q[12]] | o.memory[(q[12] + 1) & 0xFFFF] << 8
            key = a, 0 if a == S('irq.handler') else back                    # the interrupt comes anywhere: once
            snaps.setdefault(key, (back, bytes(o.memory), list(q[:29])))
        return snap
    o, at = original(m0, r0, {a: note(a, new) for a, _, new in tpl.patch.sites if a >= hwaddr.SCREEN and new[0] in (0xC3, 0xCD)})
    to_play(o, at)
    for (a, _), (back, m, r) in snaps.items():
        o, at = original(m, r)
        if a == load:
            at[a]()
        else:
            go(o, (back,), at, limit=30000000, clock=lambda: o.registers[25])
        p, n = next_from(tpl, m, r)
        n.pages.update(part_pages(parts))
        n.pad = lambda t: 16 if pressed(t + r[25]) else 0
        go(p, (back,), limit=60000000, clock=n.now)
        what = 'behind %s: ' % names[next(x[1] | x[2] << 8 for b, _, x in tpl.patch.sites if b == a)]
        c['hooks outside play compared with the original\'s code'] += 1
        differ = [i for i in every if o.registers[i] != p.registers[i]]
        if set(differ) & set(fixed) or n.slots != {0: 255, 1: HOOK_PAGE} or n.nr[7] & 3:
            c[what + 'stack, interrupts, pages or speed!'] += 1
        if a == load:
            differ = [i for i in every if i not in fixed]
        m, r, want = bytes(o.memory), list(o.registers[:29]), None
        for k in range(4):                      # as the original left them; as the hook did; anything, twice
            q, rng = list(r), random.Random(k)
            for i in differ if k else ():
                q[i] = p.registers[i] if k == 1 else rng.randrange(256)
            if a == S('local.menu.start'):      # the carry is what it is asked for: keys_test
                q[1] = q[1] & 0xFE | r[1] & 1
            o, at = original(m, q)
            try:
                got = to_play(o, at)
            except ValueError:
                got = None
            if not k:
                want, left = got, [every.index(i) for i in differ]
            elif got is None or got[0] != want[0] or got[2] != want[2] or any(x != y for j, (x, y) in enumerate(zip(got[1], want[1])) if j not in left):
                c[what + 'a register it changes is still read!'] += 1
            elif k == 2:
                c['registers a hook outside play leaves otherwise, all dead'] += len(differ)
    return c


def hero_shown(before, after, m):
    """What the title's hero has to be in sprites, from the two screens: before the original draws him and after. -> {row: [256 colour numbers]}
    The original lights a dot of him where neither the background shows nor his lines are: these have the colour, the lines are black. No outline, the
    ground is black. The axe is in front, and is taken from its own picture."""
    line = lambda k, y: int.from_bytes(bytes(k[hwaddr.SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2:][:32]), 'big')
    out, lit = {}, {y: line(after, y) & ~line(before, y) for y in range(192)}
    for kind, at, x, y0, w, h in ((0, S('local.picture.hero'), 6, 15, 4, 3), (0, S('local.picture.legs'), 6, 18, 4, 3), (1, S('local.picture.axe'), 5, 12, 3, 4)):
        d, rows = m[at:at + 16 * w * h], []
        for y in range(8 * h):
            q = [d[16 * (w * (y >> 3) + i) + 2 * (y & 7):][:2] for i in range(w)]
            rows.append((int.from_bytes(bytes(b[0] for b in q), 'big'), int.from_bytes(bytes(b[1] for b in q), 'big')))
        for y, (mask, ink) in enumerate(rows):
            paper = ~mask & ~ink & (1 << 8 * w) - 1
            row = out.setdefault(8 * y0 + y, [0] * 256)
            for i in range(8 * w):
                bit = 1 << 8 * w - 1 - i
                if paper & bit and not lit[8 * y0 + y] >> 255 - 8 * x - i & 1:
                    raise ValueError('the original does not light him there')
                if (paper | ink) & bit:
                    row[8 * x + i] = 16 * kind + (2 if paper & bit else 1)
    return {y: v for y, v in out.items() if any(v)}, lit


def screens_test(tpl, memory, registers, on=True, rules=None):
    """Outside play: the hero with the axe on the four screens that have him, the fade, the panel. on: with Enhanced colours"""
    c, tag = Counter(), 'screens' if on else 'screens, original colours'
    rules = rules or (figure_rules() if tpl.patch.look else {})
    for part in range(PARTS):
        m0 = bytearray(memory)
        m0[S('local.var.part')] = 0x41 + part
        r0 = list(registers)
        r0[12], r0[26] = SP0 - 2, 0
        m0[SP0 - 2:SP0] = [0, 0x5B]
        o = machine(m0, r0)
        p, n = next_from(tpl, m0, r0)
        p.memory[tpl.patch.syms['n_rec']] = 0                   # away was here
        lit = []                                                # is a dot of the old picture left when the sprites are gone
        for s in (o, p):                                        # the clear of the screen, then him
            s.registers[12], s.registers[24] = SP0 - 2, S('screen.clear')
            go(s, (hwaddr.PRINTER_BUFFER,), {S('screen.clear') + 6: lambda s=s: lit.append(any(s.memory[hwaddr.ATTR:hwaddr.PRINTER_BUFFER]))})
        if lit != [True, not on]:
            c['%s: the old picture without its sprites!' % tag] += 1
        before = bytes(o.memory)
        if n.picture():
            c['%s: sprites after the clear!' % tag] += 1
        first = []
        for s in (o, p):
            s.registers[12], s.registers[24] = SP0 - 2, S('local.title.hero')
            go(s, (hwaddr.PRINTER_BUFFER,), {S('local.title.body'): lambda: first.append(n.picture())})
        want, lit = hero_shown(before, bytes(o.memory), memory)
        seen = n.picture()
        if screen_all(o.memory) != screen_all(p.memory):
            c['%s: the hero\'s own drawing!' % tag] += 1
        if on and first[-1] != want:
            c['%s: the hero grey before he has his colours!' % tag] += 1
        if seen != (want if on else {}):
            c['%s: the hero!' % tag] += 1
        if on and any(v >> 255 - x & 1 and not seen.get(y, [0] * 256)[x] for y, v in lit.items() for x in range(256)):
            c['%s: a dot of him in the picture\'s own colour!' % tag] += 1
        if p.memory[tpl.patch.syms['n_rec']]:
            c['%s: the hero noted for play!' % tag] += 1
        c['the hero outside play'] += 1
        # the fade: of the upper half (the credits come), then of all
        for cells in (hwaddr.ATTR_SIZE // 2, hwaddr.ATTR_SIZE):
            for s in (o, p):
                s.memory[S('local.fade.count')], s.memory[S('local.fade.count') + 1] = cells & 255, cells >> 8
                s.registers[12], s.registers[24] = SP0 - 2, S('local.fade')
            steps, full = [], wanted(part, rules)
            at = S('local.fade') + 8           # behind the wait
            go(o, (hwaddr.PRINTER_BUFFER,), limit=9000000)
            go(p, (hwaddr.PRINTER_BUFFER,), {at: lambda: steps.append(dict(n.palette))}, limit=9000000)
            if screen_all(o.memory) != screen_all(p.memory):
                c['%s: the fade of the picture!' % tag] += 1
            for k, got in enumerate(steps):
                less = min(7, k + 1) if on and cells == hwaddr.ATTR_SIZE else 0
                if got != {i: max(0, (v >> 6) - less) << 6 | max(0, (v >> 3 & 7) - less) << 3 | max(0, (v & 7) - less) for i, v in full.items()}:
                    c['%s: the fade of the sprites!' % tag] += 1
            if on and cells == hwaddr.ATTR_SIZE and n.picture() != want:
                c['%s: the hero gone before the fade is over!' % tag] += 1
            c['steps of a fade'] += len(steps)
        for s in (o, p):
            s.registers[12], s.registers[24] = SP0 - 2, S('screen.clear')
            go(s, (hwaddr.PRINTER_BUFFER,))
        if n.picture() or n.palette != wanted(part, rules) or n.window != [0, 255, 16, 143]:
            c['%s: sprites, colours or window after the clear!' % tag] += 1
        if n.slots != {0: 255, 1: HOOK_PAGE} or n.nr[7] & 3 or p.memory[tpl.patch.syms['v_busy']]:
            c['%s: pages or speed left!' % tag] += 1
    # the credits: a key, or one press of a pad's button, goes on
    for press in ('key', 'button'):
        r0 = list(registers)
        r0[12], r0[24], r0[25], r0[26] = SP0, S('local.credits.wait'), 0, 1
        p, n = next_from(tpl, memory, r0)
        p.memory[tpl.patch.syms['n_rec']] = 0
        if press == 'button':
            n.pad = lambda t: 16 if 500000 <= t < 900000 else 0
        else:
            p.set_tracer(Keys(((0x7F, 0),), 0, n))
        try:
            go(p, (S('local.fade'),), limit=600000, clock=n.now)
        except ValueError:
            c['%s: the credits do not go on with one %s!' % (tag, press)] += 1
        c['the credits'] += 1
    # the panel: at the first update after a clear, and only the sword's four cells
    p, n = next_from(tpl, memory, registers)
    p.memory[tpl.patch.syms['v_panel']] = 0
    q, _ = next_from(tpl, memory, registers)
    for s in (p, q):
        go(s, (DONE,))
    a, sword = hwaddr.ATTR, [hwaddr.ATTR + 19 * 32 + x for x in range(26, 30)]
    differ = [a + i for i in range(hwaddr.ATTR_SIZE) if p.memory[a + i] != q.memory[a + i]]
    if [q.memory[x] for x in sword] != [7] * 4:
        c['%s: the panel is not as the recordings have it!' % tag] += 1
    if differ != (sword if on else []) or on and [p.memory[x] for x in sword] != [0x47] * 4:
        c['%s: the panel\'s sword!' % tag] += 1
    c['the panel'] += 1
    return c


def text_test(memory, registers):
    """The cells GAME OVER takes, as the original prints it on an empty screen"""
    c, m, r = Counter(), bytearray(memory), list(registers)
    m[hwaddr.SCREEN:hwaddr.PRINTER_BUFFER], m[SP0 - 2:SP0] = bytes(hwaddr.SCREEN_SIZE + hwaddr.ATTR_SIZE), [0, 0x5B]
    r[6], r[7] = S('local.text.over') >> 8, S('local.text.over') & 255
    r[12], r[24], r[26] = SP0 - 2, S('local.text.entry'), 0
    o = machine(m, r)
    go(o, (hwaddr.PRINTER_BUFFER,))
    got = {(i & 31, (i >> 5) - 2) for i in range(hwaddr.ATTR_SIZE) if o.memory[hwaddr.ATTR + i]}
    got |= {(i & 31, y // 8 - 2) for y in range(192) for i in range(32) if o.memory[(hwaddr.SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2) + i]}
    if got != {(x, y) for x in TEXT[0] for y in TEXT[1]}:
        c['GAME OVER: not these cells, but columns %d to %d, rows %d to %d!' % (min(x for x, _ in got), max(x for x, _ in got), min(y for _, y in got), max(y for _, y in got))] += 1
    return c


def screen_all(m):
    return bytes(m[hwaddr.SCREEN:hwaddr.PRINTER_BUFFER])


class Keys(object):
    """Keys held (row, bit), the pad beside them; the rest from the machine's own model."""
    G, H = (0xFD, 4), (0xBF, 4)

    def __init__(self, keys=(), pad=0, inner=None):
        self.keys, self.pad, self.inner = tuple(keys), pad, inner

    def read_port(self, registers, port, *_):
        if port & 255 == 0x1F:
            return self.pad
        if port & 1:
            return self.inner.read_port(registers, port) if self.inner else 0xFF
        v = 0xFF
        for row, bit in self.keys:
            if not port >> 8 & ~row & 0xFF:
                v &= ~(1 << bit)
        return v

    def write_port(self, registers, port, value, *_):
        if self.inner and port & 1:
            self.inner.write_port(registers, port, value)


def keys_test(tpl, memory, registers):
    """The controls in the three modes, with every key and every button alone and G and H together; the menu's 0 and the waits for a key."""
    c, rows = Counter(), [255 & ~(1 << i) for i in range(8)]
    held = [()] + [((r, b),) for r in rows for b in range(5)] + [(Keys.G, Keys.H), (Keys.G, Keys.H, (0xFB, 0))]
    call, iy = S('local.keys.call'), FIGS
    for mode in (1, 2, 3):
        m = bytearray(memory)
        m[S('local.keys.mode') + 1] = mode
        r = list(registers)
        r[10], r[11], r[12], r[24] = iy >> 8, iy & 255, SP0, call
        o, (p, n) = machine(m, r), next_from(tpl, m, r)
        for keys, pad in [(k, 0) for k in held] + [(k, 1 << b) for k in ((), held[1], held[-1]) for b in range(8)] + [((), 0x15), ((), 0x29)]:
            for s in (o, p):
                s.set_tracer(Keys(keys, pad if s is p else 0))
                s.registers[24] = call
                go(s, (call + 3,))
            want = o.memory[iy + 13] & (0x1B if Keys.G in keys and Keys.H in keys else 0x1F) | pad & 0x1F | (8 if pad & 32 else 0)
            c['controls'] += 1
            if p.memory[iy + 13] != want or [p.registers[i] for i in (8, 9, 10, 11, 12)] != [o.registers[i] for i in (8, 9, 10, 11, 12)]:
                c['controls, mode %d!' % mode] += 1
    zero = (0xEF, 0)
    for entry, back, script, want in ((S('local.menu.start'), 5, [((), 0), ((), 0)], [1, 1]), (S('local.menu.start'), 5, [((zero,), 0)], [0]), (S('local.menu.start'), 5, [((), 16), ((), 16), ((), 0), ((), 16), ((), 16)], [1, 1, 1, 0, 1]),
                                      (S('local.menu.start'), 5, [((), 0), ((), 32)], [1, 0]), (S('local.menu.start'), 5, [((), 0), ((), 3)], [1, 1])):
        p, n = next_from(tpl, memory, registers)
        p.memory[tpl.patch.syms['v_fire']] = 1                 # as a cleared screen leaves it
        for (keys, pad), carry in zip(script, want):
            p.set_tracer(Keys(keys, pad))
            p.registers[12], p.registers[24] = SP0, entry
            go(p, (entry + back,))
            c['looks at the menu\'s start'] += 1
            if p.registers[1] & 1 != carry:
                c['the menu\'s start!'] += 1
    for script, want in (([((), 0)] * 20 + [(((0xFD, 1),), 0)], 20), ([((), 16)] * 9 + [((), 0)] * 9 + [((), 16)], 18), ([((), 16)] * 30 + [(((0x7F, 0),), 16)], 30)):
        p, n = next_from(tpl, memory, registers)
        p.memory[tpl.patch.syms['v_fire']] = 1
        looks = [0]

        def look():
            p.set_tracer(Keys(*script[min(looks[0] // 8, len(script) - 1)]))
            looks[0] += 1
            if looks[0] > 2000:
                raise ValueError('the wait does not end')
        p.registers[12], p.registers[24] = SP0 - 2, S('local.keys.wait.any')
        p.memory[SP0 - 2:SP0] = [S('main.loop') & 255, S('main.loop') >> 8]
        go(p, (S('main.loop'),), {S('local.keys.wait.loop'): look})
        c['waits for a key'] += 1
        if (looks[0] - 1) // 8 != want:
            c['the wait for a key!'] += 1
    return c


SHAPES = ((2, 2), (2, 3), (2, 4), (3, 2), (3, 3), (3, 4), (4, 2), (4, 3), (4, 4), (4, 5), (4, 8), (5, 2), (5, 5), (5, 6), (6, 1), (6, 3), (6, 4), (8, 1), (1, 1), (7, 3))


def scatter(rng):
    """Any figure anywhere, half out of view, turned or not, its picture any bytes of the game; any small objects."""
    def do(m):
        vx, vy = (m[S('local.var.view.x') + i] | m[S('local.var.view.x') + i + 1] << 2 for i in (0, 2))
        for k in range(13):
            a = FIGS + 33 * k
            w, h = rng.choice(SHAPES)
            x, y, pic = 2 * vx + rng.randrange(-14, 68), vy + rng.randrange(-8, 17), rng.randrange(S('local.pictures.main'), S('local.pictures.end'))
            y = min(y, 255 - h)                 # not onto the map's last row, 255: `past_the_map` watches that the game's own never get there
            m[a] = (rng.random() < 0.5) | rng.choice((0, 2))
            m[a + 5], m[a + 6], m[a + 7], m[a + 8], m[a + 9], m[a + 12] = x & 255, x >> 8 & 255, y & 255, h, w, 16 * w
            m[a + 16] = rng.choice(tuple(range(20)) + (0x81, 0x82, 0x83, 255, 255))
            m[a + 23], m[a + 24], m[a + 25], m[a + 26] = pic & 255, pic >> 8, 16 * w * h & 255, 16 * w * h >> 8
            if rng.random() < 0.2:
                pic = rng.choice(sorted(INKY))
                m[a + 23], m[a + 24], m[a + 25], m[a + 26] = pic & 255, pic >> 8, 0, 0
        for k in range(8):
            a = OBJS + 12 * k
            m[a:a + 6] = bytes((rng.randrange(256) & 0x87, rng.randrange(32), rng.randrange(16), rng.choice((0, 1, 255)), rng.choice((0, 1, 255)), rng.randrange(8)))
    return do


def click(m):
    m[S('local.irq.body') + 1] = 60


def unit_tests(patch, first, states, parts):
    c, tpl, off = Counter(), Template(patch, first), Template(Patch(('Original colours',)), first)
    c.update(setup_test(patch, first))

    def told(x, name):
        c.update({k.replace('update', name): v for k, v in x.items() if k.endswith('!')})
        c['GAME OVER over figures'] += x['GAME OVER over figures']
        c[name] += 1
    for i, (memory, registers) in enumerate(states):
        rng = random.Random(1000 + i)
        for k in range(12):
            told(update(tpl, memory, registers, 100 * i + k, prepare=scatter(rng), whole=False, leaving=3 if k < 4 else 0), 'figures anywhere')
        for room in (0, 1, 3, 7, 12, 20):
            told(update(tpl, memory, registers, i, room=room), 'no room for sprites')
        told(update(tpl, memory, registers, i, leaving=3), 'every way out of play')
        for k in range(3):
            told(update(tpl, memory, registers, i, prepare=click, irq=lambda: rng.randrange(60, 900), leaving=0), 'interrupts anywhere')
        told(update(off, memory, registers, i, on=False), 'original colours')
    c.update(screens_test(tpl, *states[0]))
    c.update(screens_test(off, *states[0], on=False))
    c.update(screens_test(Template(Patch(rules=PAINT_TESTS[1]), first), *states[0], rules=PAINT_TESTS[1]))
    c.update(text_test(*states[0]))
    c.update(keys_test(tpl, *states[0]))
    c.update(load_test(tpl, *states[0], parts))
    memory, registers = states[-1]
    for start, letter, credits in ((S('local.over.text'), 2, 3), (S('local.over.text'), 2, 1), (S('local.part.end'), 2, 4), (S('local.part.end'), 11, 4)):
        c.update(next_game(tpl, memory, registers, parts, start, letter, credits))
    for start, letter, credits, castle in WAYS:
        c.update(behind_test(tpl, memory, registers, parts, S(start), letter, credits, castle))
    c.update(paint_test(first, states))
    return c


def negative_patches():
    """{fault: patch with it}: what the check must not pass."""
    out = {}

    def fault(name, at, was, now, rules=None):
        q = Patch(rules=rules)
        a = q.code.index(bytes(was), dict(q.syms, **_paint()[1])[at] - 0x2000)
        q.code[a:a + len(was)] = bytes(now)
        out[name] = q
    fault('no outline', 'byte', [0x2D, 0xA6], [0x2D, 0xB6])                                      # AND (HL), the line above -> OR
    fault('the ink of an inky picture black', 'one', [0x0F, 0x21, 0x2F, 0xA3], [0xB7, 0x21, 0x2F, 0xA3])  # RRCA -> OR A
    fault('turned pictures not turned', 'tile', [0xE6, 2, 0x87, 0x87], [0xE6, 0, 0x87, 0x87])
    fault('the half-cell picture of the other side', 'h_fig', [0x0F, 0xFD, 0xAE, 5], [0x0F, 0xFD, 0xBE, 5])     # XOR (IY+5) -> CP
    fault('the weapon in the hero\'s colour', 'kind', [0x3E, 1, 0xC8], [0x3E, 0, 0xC8])
    fault('old sprites stay', 'commit', [0xED, 0x92, 0x34], [0xED, 0x92, 0x35])
    fault('drawn into the half on show', 'make', [0xEE, 64], [0xEE, 0])
    fault('objects not noted for the restoring', 'h_obj', [0xFD, 0x77, 8], [0xFD, 0x7E, 8])       # LD (IY+8),A -> LD A,(IY+8)
    q = Patch()
    out_ = bytes([0x3A, q.syms['v_speed'] & 255, q.syms['v_speed'] >> 8, 0xED, 0x92, 7])
    a = q.code.index(out_, q.code.index(out_, q.syms['h_show'] - 0x2000) + 1)
    q.code[a:a + 6] = bytes([0x3E, 3, 0, 0xED, 0x92, 7])
    out['speed left'] = q
    fault('figures not put back at the end of play', 'ink', [0xB6, 0x77], [0x7E, 0x77])          # OR (HL) -> LD A,(HL)
    q = Patch()
    q.sites = [x for x in q.sites if x[0] != S('irq.handler')]
    out['the click at 28 MHz'] = q
    q = Patch()
    a = q.code.index(bytes([0xD6, 0x41, 0x87, 0xC6, PART_PAGE]), q.syms['h_load'] - 0x2000)
    q.code[a + 1] = 0x40                                                                         # the letter less one
    out['the next part instead of this one'] = q
    def outside(name, at, was, now):
        q = Patch()
        a = q.screens.index(bytes(was), q.syms[at] - q.syms['screens_org'])
        q.screens[a:a + len(was)] = bytes(now)
        out['outside play: ' + name] = q
    y = Patch().syms
    outside('the hero without his axe', 's_title', [0x3E, 3], [0x3E, 2])
    outside('the hero a row too high', 's_title', [0xC6, 80], [0xC6, 72])
    outside('the axe in the colour of the skin', 's_hero', [1, 5], [0, 5])
    outside('the fade a step behind', 's_fade', [0x34, 0x4E], [0x4E, 0x34])                      # INC (HL) / LD C,(HL) changed over
    outside('blue not faded', 'colours_less', [0xCD, y['colours_less'] + 100 & 255, y['colours_less'] + 100 >> 8], [0, 0, 0])
    outside('the view\'s window left open', 's_clear', [0x1E, 143], [0x1E, 191])
    outside('the colours left faded', 's_clear', [0xCD, y['part_colours'] & 255, y['part_colours'] >> 8], [0x21, y['part_colours'] & 255, y['part_colours'] >> 8])     # CALL -> LD HL
    outside('figures over GAME OVER', 's_over', [0x21, y['s_one'] & 255, y['s_one'] >> 8], [0x21, y['byte'] & 255, y['byte'] >> 8])
    outside('the axe without its handle', 's_how', [0x2F, 0], [0x2F, 0xA3])
    outside('GAME OVER in one row of cells', 's_byte', [0xFE, 16], [0xFE, 8])
    outside('GAME OVER\'s cells of a turned figure', 's_byte', [0xE6, 2, 0x0F], [0xE6, 0, 0x0F])
    q = Patch()
    a = q.code.index(bytes([0xFE, 3]), q.syms['h_fade'] - 0x2000)
    q.code[a + 1] = 1
    out['outside play: the hero fades with the upper half'] = q
    q = Patch()
    q.sites = [s for s in q.sites if s[0] != S(CREDITS) + 1]
    out['outside play: the credits wait twice'] = q
    fault('behind a hook: a register the game still needs', 'h_fade', [0x01, 0xA0, 0x0F], [0x01, 0xA0, 0x0E])                          # LD BC,4000
    outside('the old picture grey for a moment', 's_clear', [0xED, 0xB0], [0, 0])
    q = Patch()
    q.code[q.syms['panel'] - 0x2000] = 0xC9
    out['outside play: the panel as it was'] = q
    fault('painted: the outline in the colour of the inside', 'p_dot', [0xC0, 0x3C], [0xC0, 0xB7], PAINT_TESTS[1])                    # INC A -> OR A
    fault('painted: a kind\'s outline not left out', 'p_one', [0xED, 0x31], [0, 0], PAINT_TESTS[1])                                   # ADD HL,A: the hero's for every kind
    fault('painted: the lines of an inky picture taken for its outline', 'p_ink', [0xB3, 0xA1], [0xB2, 0xA1], PAINT_TESTS[1])        # OR E -> OR D
    fault('painted: a small object as any inky picture', 'p_one', [0x20, 0x0C], [0, 0], PAINT_TESTS[1])                               # JR NZ -> none
    fault('the colours not loaded with a part', 'h_load', [0xCD, y['sc_load'] & 255, y['sc_load'] >> 8], [0x21, y['sc_load'] & 255, y['sc_load'] >> 8])     # CALL -> LD HL; sc_load ends in part_colours
    row = 6 * len(KINDS)

    def colours(name, change, rules=None):
        q = Patch(rules=rules)
        q.table[:] = change(bytes(q.table))
        out[name] = q
    colours('the colours of the part before', lambda t: t[-row:] + t[:-row])
    colours('the colours of parts D and F changed over', lambda t: t[:3 * row] + t[5 * row:6 * row] + t[4 * row:5 * row] + t[3 * row:4 * row] + t[6 * row:])
    at = _place(5, KINDS.index('horned'), 1) - 8192
    colours('the colours: one kind in one part a shade off', lambda t: t[:at] + bytes([t[at] ^ 4]) + t[at + 1:])
    colours('the colours of the next kind', lambda t: t[6:] + t[:6])
    colours('painted: body and inside changed over', lambda t: b''.join(t[a + 2:a + 4] + t[a:a + 2] + t[a + 4:a + 6] for a in range(0, len(t), 6)), PAINT_TESTS[1])
    return out


def negatives(first, states, parts):
    """-> {fault: what caught it, or None}"""
    out = {}
    for name, q in negative_patches().items():
        hit = None
        try:
            tpl = Template(q, first)
            if name.startswith(('painted', 'the colours')):
                hit = next((k for k in palette_test(tpl, 'planted', PAINT_TESTS[1] if q.look else {}) if k.endswith('!')), None)
            if name.startswith(('the next part', 'the colours not')):
                x = Counter()
                try:
                    x = load_test(tpl, *states[0], parts)
                except (KeyError, ValueError) as e:
                    x['%r!' % e] = 1
                hit = next((k for k, v in x.items() if k.endswith('!') and v), None)
            if name.startswith('outside play'):
                x = screens_test(tpl, *states[0])
                for i, (memory, registers) in enumerate(states):
                    rng = random.Random(1000 + i)
                    for k in range(4):
                        x.update(update(tpl, memory, registers, 100 * i + k, prepare=scatter(rng), whole=False, leaving=3))
                hit = next((k for k, v in x.items() if k.endswith('!') and v), None)
            if name.startswith('behind'):
                way = WAYS[0]
                hit = next((k for k, v in behind_test(tpl, *states[-1], parts, S(way[0]), *way[1:]).items() if k.endswith('!') and v), None)
            for i, (memory, registers) in enumerate(states if not hit and not name.startswith(('outside play', 'behind')) else ()):
                rng = random.Random(i)
                x = update(tpl, memory, registers, i, leaving=3)
                x.update(update(tpl, memory, registers, i, prepare=scatter(rng), whole=False, leaving=0))
                if name.startswith('the click'):
                    x.update(update(tpl, memory, registers, i, prepare=click, irq=lambda: rng.randrange(60, 900), leaving=0))
                hit = next((k for k, v in x.items() if k.endswith('!') and v), None)
                if hit:
                    break
        except ValueError as e:
            hit = str(e)
        out[name] = hit
    return out


# ---- the whole recordings
def _slice(work):
    first, states = work
    tpl, out, lates, where = Template(Patch(), first), Counter(), [], []
    for frame, memory, registers in states:
        try:
            c = update(tpl, memory, registers, seed=frame)
            lates.append(c['T patched'] - c['T original'])
        except ValueError as e:
            c = Counter({'%s!' % e: 1})
        most = max(out['sprites, most'], c['sprites, most'])
        out.update(c)
        out['sprites, most'] = most
        where += [(frame, k) for k in c if k.endswith('!') and c[k]]
    return out, lates, where


JOBS = min(3, int(os.environ.get('NEXCLASH_WORKERS') or 3), os.cpu_count() or 1)


def recorded(rzx_path, stop=None, each=1, part=(0, 1)):
    """The states at the first drawing of every update (`each`-th one) of this part of the recording's. -> first memory, states, frames, lost"""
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
    frames, lost = rzx.trace(str(rzx_path), [TOP], at, stop, on_frame_end=end)
    return first[0], states, frames, lost


def verify(rzx_path, stop=None, collect=0, each=1, part=(0, 1), pool=None):
    """Every update of the recording (of its first `stop` frames) -> (Counter, examples, first memory, `collect` states, lates, up to SCENE_STATES states)."""
    first, states, frames, lost = recorded(rzx_path, stop, each, part)
    count, lates, examples = Counter(frames=frames), [], {}
    if lost:
        count['the recording lost its way: %s!' % lost] += 1
    jobs = [(first, states[i:i + 25]) for i in range(0, len(states), 25)]
    for c, late, where in (pool.imap(_slice, jobs) if pool else map(_slice, jobs)):
        most = max(count['sprites, most'], c['sprites, most'])
        count.update(c)
        count['sprites, most'] = most
        for frame, k in where:
            examples.setdefault(k, []).append(frame)
        lates += late
    picks = dict.fromkeys(i * (len(states) - 1) // max(1, collect - 1) for i in range(collect)) if states else ()
    return count, examples, first, [states[i][1:] for i in picks], lates, [x[1:] for x in states[::max(1, len(states) // SCENE_STATES)]]


WAITS = 0.013                           # of an update: a 48K's waits for its memory at 0x4000-0x7FFF while the original draws; the simulator has none, the hooks wait them out
UNIT_STATES = 12                        # updates of the recordings for the unit tests and the planted faults
SCENE_STATES = 100                      # of a recording, for rastan_scene_check to choose from


def prove(paths, parts, say, quick=None, each=1, part=(0, 1), only=None):
    """The recordings, the unit tests, the planted faults. -> True: all as they have to be"""
    import multiprocessing

    from . import rastan_scene_check, runchecks, visiblecheck
    total, lates, use, ok, first, painted = Counter(), [], [], True, None, {}
    if only != 'units':
        with multiprocessing.get_context('spawn').Pool(JOBS) as pool:
            scenes = []
            for path in paths:
                count, examples, one, states, late, wide = verify(path, quick, max(2, UNIT_STATES // len(paths)), each, part, pool)
                bad = [k for k in count if k.endswith('!') and count[k]]
                say('Verify    : %s %s (%d frames, %d updates, %d figures, %d small objects, at most %d sprites)' % (
                    'OK' if not bad and count['updates'] else 'FAILED', os.path.basename(str(path)), count['frames'], count['updates'], count['figures'], count['small objects'], count['sprites, most']))
                for k in bad[:12]:
                    say('  %s %d: frames %s' % (k, count[k], examples.get(k, [])[:8]))
                ok &= not bad and count['updates'] > 0
                most = max(total['sprites, most'], count['sprites, most'])
                total.update(count)
                total['sprites, most'] = most
                lates += late
                first, use = first or one, use + states
                scenes.append((one, wide))
            if only != 'updates':
                fine, painted = rastan_scene_check.prove(scenes, say, pool, bool(quick))
                ok &= fine
        lates.sort()
        off = 100.0 * (total['T patched'] - total['T original']) / max(1, total['T original'])
        say('All       : %d recordings, %d frames, %d updates, %d figures, %d small objects, %d sprite dots, at most %d of %d sprites; %d updates end play; cells of small objects a rope hides in the original: %d' % (
            len(paths), total['frames'], total['updates'], total['figures'], total['small objects'], total['sprite dots'], total['sprites, most'], MAXTILE, total['updates that end play'],
            total['end of play: cells of a small object that a rope hides in the original']))
        say('Pace      : the first drawing to the end of the restoring, without interrupts: %+.2f %%; an update by itself %+d T (median), %+d to %+d' % (off, lates[len(lates) // 2], lates[0], lates[-1]))
        visiblecheck.report(runchecks.RUN, 'all 512 colour cells of the view after every update of the recordings, the build\'s against the original\'s (cells with a small object left out: the original '
                            'gives those black or red ink)', total['colour cells'], total['colour cells unlike the original\'s'], 0,
                            'the original draws its figures in the black ink of the scenery\'s cells and writes no colour cell for them')
        say('Colour    : visible colour cells checked %d, unlike the original\'s %d' % (total['colour cells'], total['colour cells unlike the original\'s']))
    if only == 'updates':
        return ok
    if only == 'units':
        for path in paths:
            one, states, _, _ = recorded(path, quick or 3000, 150)
            first, use = first or one, use + [x[1:] for x in states[1:1 + max(2, UNIT_STATES // len(paths))]]
    units = unit_tests(Patch(), first, use, parts)
    worse = [k for k, v in units.items() if k.endswith('!') and v]
    say('Units     : %s (%s)' % ('OK' if not worse else 'FAILED', ', '.join('%s %d' % (k, v) for k, v in sorted(units.items()))))
    tpl, a, b = Template(Patch(), first), 0, 0
    for memory, registers in use:
        x, y, _ = paced(tpl, memory, registers)
        a, b = a + x, b + y
    say('Pace      : %+.3f %% over %d runs of up to 8 updates in a row with the interrupts of a 48K; %+.1f %% is right: the original\'s waits for memory, which the simulator leaves out' % (100.0 * (b - a) / a, len(use), 100 * WAITS))
    caught = {**negatives(first, use, parts), **painted}
    missed = [k for k, v in caught.items() if not v]
    runchecks.negatives(runchecks.RUN, {k: 'caught' if v else 'missed' for k, v in caught.items()})
    say('Negatives : %s (%d of %d planted faults caught%s)' % ('OK' if not missed else 'FAILED', len(caught) - len(missed), len(caught), '; not: ' + ', '.join(missed) if missed else ''))
    return ok and not (worse or missed) and abs(b - a - WAITS * a) < 0.005 * a


def boot_check(nex, z80, patch):
    from . import nextboot
    _, at, n = nextboot.tail_of(str(nex))
    return sum((nextboot.check(str(nex), str(z80), patch, tail=(at, at + n), nexload=how) for how in (False, True)), [])


def tape_near(z80, tapes):
    """The tape the parts come from: --tape, or a tape beside the state that holds them."""
    here = [str(t) for t in tapes or ()]
    folder = os.path.dirname(os.path.abspath(str(z80)))
    here += sorted(os.path.join(folder, f) for f in os.listdir(folder) if f.lower().endswith(('.tzx', '.tap'))) if not here else []
    for t in here:
        try:
            return parts_of(t)
        except (ValueError, IndexError):
            continue
    raise SystemExit('Rastan loads its twelve parts from the tape while it is played: give the tape with --tape (none beside the state holds them)')


def auto(a, z80, name, out, say):
    """The plain .nex, the build, the build in the original's colours; all booted; every recording checked."""
    import hashlib
    import json

    from . import tailplace, z80tonex
    say('Game      : %s' % name)
    say('Engine    : rastan (figures, weapons and shots as sprites in colours of their own; all twelve parts in memory; the original\'s pace)')
    parts = tape_near(z80, getattr(a, 'tape', None))
    a.tape = []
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
    build(z80, at + '_sprites.nex', parts=parts)
    base, booted = told('Sprites', at + '_sprites.nex', boot_check(at + '_sprites.nex', z80, Patch(parts=parts)))
    ok &= booted
    sets = {}
    for line in OPTIONS:
        path = '%s_%s.nex' % (at, line.lower().replace(' ', '_'))
        build(z80, path, [line], parts=parts)
        data, booted = told('Colours', path, boot_check(path, z80, Patch([line], parts=parts)))
        changed = sum(x != y for x, y in zip(base, data)) if len(base) == len(data) else -1
        ok &= booted and changed == CHANGED[line]
        say('Colours   : "%s": the build with %d byte(s) changed%s' % (line, changed, '' if changed == CHANGED[line] else ', NOT %d' % CHANGED[line]))
        sets[line] = dict(default=os.path.basename(path), loading=None)
    bare, path = recolour(base, {})[0], at + '_painted_test.nex'        # the first of these is the menu line "Figure outline", which buildcore writes
    for rules in PAINT_TESTS:
        build(z80, path, parts=parts, rules=rules)
        data, booted = told('Painted', path, boot_check(path, z80, Patch(parts=parts, rules=rules)))
        os.remove(path)
        same = dress_figures(bare, rules) == data and recolour(data, {})[0] == bare
        ok &= booted and same
        say('Painting  : a paint file on the finished build %s, %d bytes; and off again' % (
            'gives the same .nex as building with it' if same else 'does NOT give the .nex building with it gives', sum(x != y for x, y in zip(bare, data))))
    with open(at + '_outputs.json', 'w') as f:
        json.dump(dict(default=name + '_sprites.nex', loading=None, plain=name + '.nex', colours=sets, toggles={}, other=[]), f, indent=1)
    if a.rzx:
        ok &= prove(list(a.rzx), parts, say, getattr(a, 'quick', None))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok


def main(argv=None):
    ap = argparse.ArgumentParser(prog='python -m nexclash.rastan', description=__doc__.split('\n')[0])
    ap.add_argument('z80', nargs='?')
    ap.add_argument('out', nargs='?')
    ap.add_argument('--tape', help='the tape the twelve parts come from')
    ap.add_argument('--check', metavar='RZX', nargs='+')
    ap.add_argument('--quick', type=int, metavar='FRAMES')
    ap.add_argument('--each', type=int, default=1, help='every n-th update only')
    ap.add_argument('--part', default='0/1')
    ap.add_argument('--only', choices=('updates', 'units'))
    ap.add_argument('--start', action='store_true', help='write the start state nxc.py make --start takes, not a .nex')
    ap.add_argument('--option', action='append', default=[], choices=sorted(OPTIONS))
    a = ap.parse_args(argv)
    if a.check:
        ok = prove(a.check, parts_of(a.tape) if a.tape else None, print, a.quick, a.each, tuple(int(x) for x in a.part.split('/')), a.only)
        print('Result    : %s' % ('PASSED' if ok else 'FAILED'))
        return 0 if ok else 1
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
