"""Enduro Racer (Activision, 1987, 48K): riders, vehicles, the player and his dust as hardware sprites in colours of their own.

    python -m nexclash.enduro_racer TAPE.z80 OUT.nex [--option NAME ...]     the state after the tape (tap2sna.py) -> a .nex
    python -m nexclash.enduro_racer --start TAPE.z80 START.z80               the start state nxc.py make --start takes
    python -m nexclash.enduro_racer --check RECORDING.rzx [--quick FRAMES] [--part I/N]   the checks; part I (from 0) of N of its updates

asm/enduro_racer_hooks.asm says what each hook does, games/enduro_racer.md what was measured. The check runs every update of the recording
twice from the recorded state, as the game and as patched, and works out for itself what the sprites have to show: each plot by the game's own
plotter alone on an empty buffer, each body by a flood fill of its own, the covering by distance, the order by distance."""
import argparse
import functools
import hashlib
import os
import pickle
import random
import sys
import threading
import time
import traceback
from collections import Counter

from . import bankednext, enduro_racer_painted as pp, enginekit, figpaint, hooklib, hwaddr, scenerypaint, sitetable, sk, z80n

RECORD = 'enduro_racer'
T = sitetable.load(RECORD)
S = T.site
HOOK_PAGE, SHAPE6, INK7, SHAPE7, STORE6 = 24, 25, 26, 27, 28       # 8K pages, as in the source
ENTRY = S('local.start.entry')          # LD SP,0 / IM 2 / EI / CALL the screen clear: where the loaded game starts
BUFFER, ROWS = S('buffer.base'), S('local.rows.table')
RIDERS = S('local.riders.call')         # in the game's loop: CALL the riders, the first of an update's plots
SHOWN = S('local.backdrop.call')        # and the first instruction after the copy
SOUND = S('local.irq.sound')            # the interrupt routine's timed loop for the beeper
KINDS = ('player', 'rider', 'vehicle', 'dust')
MAXTILE, MAXFIG = 64, 12
CMP = tuple(hooklib.CMP)                # every register but R (one LD A,R at ADA6 draws a random number), T and MEMPTR
DECISIONS = {'figures': 'player bright red, other riders bright magenta, vehicles bright blue, dust grey; their lines in the colour, the body black',
             'scenery': 'the original', 'depth': 'nearer scenery covers a figure, by the distances the game keeps',
             'pace': 'the original\'s: the time its plots take is waited out', 'outline': 'none'}
COLOUR_LINE = 'Enhanced colours'        # the menu's line: the build without "Original colours"; off at the start, as every line
OPTIONS = {'Original colours': (('opt_colour', 1, 0),),         # a byte of the hooks' page, or of the game
           'AY sound': (('local.var.ay', 0xFF, 0),)}
# With the beeper the game still sets the AY chip's volumes, a note never changed on channel C: nothing to hear on a 48K, which has no AY, but a
# Next has one. The volumes in these two tables, and in the crash's fade, are 0 unless "AY sound" is on.
VOLUMES = ('local.sound.volumes', 'local.sound.crash')
HOOK_BANKS = (8, 11, 12, 18, 21)        # the pages with code of every line, and the packed tunes
MUSIC_BANKS = (11, 15)                  # "Atari ST music" (enduro_racer_music.py): empty with the line off
MUSIC_SITES = ('local.sound.start.a', 'local.sound.start.b')    # its table for the start of a tune of the game's
CHANGED = {'Original colours': 1, 'AY sound': 8}        # bytes of the build an option changes
# painting (docs/COLOURS.md): a paint file's "figures" section gives each kind's body (the picture's own dots), inside and outline a colour. The build
# has none of it; a paint file puts asm/enduro_racer_paint.asm into the empty end of the hooks' page.
COLOURS = 'docs/profiles/enduro_racer_colours.json'     # a paint file for the build; none yet: the colours of asm/enduro_racer_hooks.asm
RECOLOUR = {'game': RECORD, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(made='the hooks cut them in play from what the game\'s own plotter draws', kinds=KINDS, body=1, inside=2, outline=3),
            'note': 'only the "figures" section: body, inside and outline of the player, riders, vehicles and dust. 1: the kind\'s own colour, 2 and 3: '
                    'black, 4 to 15: white, grey, dark red, red, orange, yellow, green, dark green, cyan, blue, dark magenta, magenta'}
PAINTS = (None, (0, 0), (0, 0), (0xFF, 1), (0xB6, 1), (0xA0, 0), (0xE0, 0), (0xF0, 0), (0xFC, 0), (0x1C, 0), (0x14, 0), (0x1F, 1), (0x03, 1), (0xA2, 1), (0xE3, 1))      # not-address: RRRGGGBB and B
scenery_map = scenerypaint.ula_map      # one ink on one paper a band, in the screen's own cells


def load_profile():
    return enginekit.load_profile(RECORD)


def is_enduro_racer(snap):
    return T.accepts(snap)


def figure_rules():
    """The "figures" section of the build's paint file; {}: none"""
    import json
    from . import recolour
    p = os.path.join(recolour.HERE, recolour.build_colours_path(COLOURS))       # an absolute one stays itself
    if not os.path.exists(p):
        return {}
    with open(p) as f:
        return figpaint.check_rules(json.load(f).get(figpaint.SECTION) or {})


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
    """The hooks and the sites, for z80tonex.convert. options: names of OPTIONS to have on. rules: a paint file's "figures" section (none given: the
    build's own paint file's)."""
    name = RECORD
    uses_printer_buffer = False
    most = MAXTILE                      # patterns an update can have
    altrom, ram_slot1_after_alt = (0x2000, 0x2000), True      # Sinclair's ROM at 0 (the engine's noise is made of its bytes), the hooks' page at 0x2000
    setup_call = None
    tail_addr = S('start.tail')         # the converter's own choice, below the loader's stack, is the scenery's tables
    stub_extra = hook_page_data = b''

    def __init__(self, options=(), profile=None, rules=None, pack=None, music=None, move=False):
        """move: "Enhanced movement" is on. pack: bank 8 of the painted set (enduro_racer_painted.reader_bank), the same in every build of it; None: there are no paintings.
        music: enduro_racer_music.Music: "Atari ST music" is on; False: the menu has that line, and it is off; None: there is no such line"""
        profile = profile or load_profile()
        hooks = profile['hooks']
        self.colour = 'Original colours' not in options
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
        self.code = bytearray(painted(self.code, figure_rules() if rules is None else rules))
        self.parts, lined, _ = _parts(self.code)
        self.lined = tuple(k for k, v in enumerate(lined) if v and self.code[self.syms['opt_colour'] - 0x2000])        # the kinds with an outline
        self.slot1 = (HOOK_PAGE, self.syms['regblock'])
        if music:
            self.code = bytearray(music.dress(self.code, self.syms, HOOK_PAGE))
            if pack:
                pack = pack[:pp.PAGE] + music.dress(pack[pp.PAGE:], {k: int(v, 16) for k, v in profile['painted_hooks']['syms'].items()}, pp.HOOK)
        self.page = bytes(self.code)
        # the pages the hooks fill themselves are named too: nothing else may take them
        self.extra_banks = {12: bytes(self.code) + bytes(8192), 13: bytes(hwaddr.BANK_SIZE), 14: bytes(hwaddr.BANK_SIZE)}
        if pack:
            self.extra_banks[pp.PACK_BANK] = pack
            self.extra_banks.update(pp.moved_banks(profile['moved_hooks'], move, music))
        if music is not None:                   # the player and the tunes, and its rings
            self.extra_banks.update(music.banks if music else {k: bytes(hwaddr.BANK_SIZE) for k in MUSIC_BANKS})
        self.music, self.sites = music, []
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
        for name in MUSIC_SITES if music else ():
            old = T.expected(name)
            self.sites.append((S(name), old[:3], old[:1] + music.y['mu_vols'].to_bytes(2, 'little')))
        for name, i, old, new in music.quiet if music else ():
            self.sites.append((S(name) + i, old, new))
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


# ---- painting: the pictures are made in play, so a paint file changes the colours of the parts and which kinds have an outline
def _paint():
    """-> the painting block, its symbols, [(the place of a call, what is called there, what instead)]"""
    h = load_profile()['paint_hooks']
    words = [int.from_bytes(bytes.fromhex(h['links'])[i:i + 2], 'little') for i in range(0, len(h['links']) // 2, 2)]
    return bytes.fromhex(h['paint']), {k: int(v, 16) for k, v in h['syms'].items()}, [tuple(words[i:i + 3]) for i in range(0, len(words), 3)]


def _parts(code):
    """What a hooks' page shows -> [[(its two bytes) of the body, the inside, the outline] of each kind], [the kind has an outline], the colours without a paint file"""
    hooks, (block, syms, _) = load_profile()['hooks'], _paint()
    at = int(hooks['syms']['colours'], 16) - 0x2000
    own = [[tuple(code[at + 2 * k:at + 2 * k + 2]), (0, 0), (0, 0)] for k in range(len(KINDS))]
    at = syms['paint_org'] - 0x2000
    if not any(code[at:at + len(block)]):
        return own, [0] * len(KINDS), own
    c, on = syms['p_colours'] - 0x2000, syms['p_lined'] - 0x2000
    return [[tuple(code[c + 6 * k + 2 * i:c + 6 * k + 2 * i + 2]) for i in range(3)] for k in range(len(KINDS))], list(code[on:on + len(KINDS)]), own


def unpainted(code):
    """A hooks' page without the painting block"""
    code, (block, syms, links) = bytearray(code), _paint()
    at = syms['paint_org'] - 0x2000
    if any(code[at:at + len(block)]):
        for a, old, new in links:
            if code[a - 0x1FFF:a - 0x1FFD] != new.to_bytes(2, 'little'):  # not-address: a place in the hooks' page
                raise ValueError('not a painted build of this version')
            code[a - 0x1FFF:a - 0x1FFD] = old.to_bytes(2, 'little')  # not-address: a place in the hooks' page
        code[at:at + len(block)] = bytes(len(block))
    return bytes(code)


def painted(code, rules):
    """A hooks' page with a paint file's rules on what it shows. All as it is without a paint file: the page without the painting block."""
    if any(':' in k for k in rules):
        raise ValueError('figures: a kind\'s pictures are painted together (%s), one picture cannot be' % ', '.join(KINDS))
    parts, lined, own = _parts(code)
    for k, kind in enumerate(KINDS):
        for i, part in enumerate(figpaint.PARTS):
            n = figpaint.rule_for(rules, kind).get(part)
            if part == 'outline' and n is not None:
                lined[k] = int(n > 0)
            if n is not None:
                parts[k][i] = own[k][0] if n == 1 else PAINTS[n - 1] if n else own[k][i]
    out, (block, syms, links) = bytearray(unpainted(code)), _paint()
    if parts == own and not any(lined):
        return bytes(out)
    at = syms['paint_org'] - 0x2000
    if any(out[at:at + len(block)]):
        raise ValueError('the painting block\'s place is taken')
    out[at:at + len(block)] = block
    for a, old, new in links:
        if out[a - 0x1FFF:a - 0x1FFD] != old.to_bytes(2, 'little') or out[a - 0x2000] not in (0xCD, 0xD4):  # not-address: a place in the hooks' page
            raise ValueError('no call of %04X at %04X' % (old, a))
        out[a - 0x1FFF:a - 0x1FFD] = new.to_bytes(2, 'little')  # not-address: a place in the hooks' page
    c, on = syms['p_colours'] - 0x2000, syms['p_lined'] - 0x2000
    out[c:c + 6 * len(KINDS)] = bytes(v for kind in parts for part in kind for v in part)
    out[on:on + len(KINDS)] = bytes(lined)
    return bytes(out)


def _hooks_of(nex):
    """-> the bank of a sprite build of this version, painted or not, that has the hooks; ValueError for another file"""
    from . import recolour as rc
    bank, half = HOOK_PAGE // 2, hwaddr.BANK_SIZE // 2
    data, want = rc.banks(nex).get(bank), Patch(rules={}).code
    if data is None:
        raise ValueError('not an Enduro Racer sprite build')
    if bytes(1) + unpainted(data[:half])[1:] != bytes(1) + bytes(want)[1:]:             # the first byte is the option for the original's colours
        raise ValueError('not this version\'s Enduro Racer sprite build')
    return data


def dress_figures(nex, rules):
    """A paint file's "figures" section on a sprite .nex, over what it shows now. Nothing but the hooks' page changes, which the game never reads."""
    from . import recolour as rc
    data, half = _hooks_of(nex), hwaddr.BANK_SIZE // 2
    return rc.splice(nex, {HOOK_PAGE // 2: painted(data[:half], rules) + data[half:]})[0]


def recolour(nex, cmap):
    """The build without paint: the pictures are made in play, so a map holds only the "figures" section (dress_figures)"""
    from . import recolour as rc
    data, half = _hooks_of(nex), hwaddr.BANK_SIZE // 2
    if cmap:
        raise ValueError('Enduro Racer: only the "figures" section can be painted')
    new, changed = rc.splice(nex, {HOOK_PAGE // 2: unpainted(data[:half]) + data[half:]})
    return new, {'banks changed': changed}


def colour_identity(peek):
    """What a paint file's names mean: the kinds, in the game whose named bytes these are (those no build changes)"""
    import hashlib
    p = Patch(rules={})
    taken = {a + i for a, _, new in p.sites for i in range(len(new))} | {S(n) for o in OPTIONS.values() for n, _, _ in o if n not in p.syms}
    taken |= set(range(S('local.picture.copy'), S('local.picture.copy') + 256))         # the start-up code is there
    d = hashlib.md5(repr(KINDS).encode())
    for name in sorted(T.sites):
        want = T.expected(name)
        if want and not taken & set(range(S(name), S(name) + len(want))):
            d.update(bytes(peek(S(name) + i) for i in range(len(want))))
    return {'schema': 1, 'game': RECORD, 'engine': RECORD, 'keys': 'figure kind: body, inside, outline', 'inputs': d.hexdigest(), 'geometry': None}


def start_state(tape_z80, out):
    """The state after the tape, at the game's first own instruction."""
    from skoolkit.snapshot import Snapshot, write_snapshot
    s = Snapshot.get(tape_z80)
    if s.pc != ENTRY:
        raise ValueError('not stopped at $%04X (tap2sna.py --start %d)' % (ENTRY, ENTRY))
    write_snapshot(out, list(s.ram(-1)), ['pc=%d' % ENTRY, 'sp=%d' % s.sp, 'i=%d' % s.i, 'iy=%d' % s.iy], ['border=0', 'im=2', 'iff=0'])


def build(z80, out, options=(), browser=True, rules=None, patch=None, pack=None, music=None):
    """The .nex with these lines on, or of a patch of its own. browser: the Next's NEXLOAD writes over 0x5B00-0x5BFF, where the game has code: the start-up puts it back."""
    from . import z80tonex
    z80tonex.convert(str(z80), str(out), patch=patch or Patch(options, rules=rules, pack=pack, music=music), quiet=True, keep_printer_buffer=browser)
    with open(out, 'rb') as f:
        nex = z80tonex.automap_off(f.read())
    with open(out, 'wb') as f:
        f.write(nex)
    return out


# ---- the machines of the check
MUSIC_PAGES = (22, 23, 30, 31)          # of MUSIC_BANKS


def low_slots(n, reg, v, hook):
    """The player of "Atari ST music" has slots 0 to 3 for as long as it runs: its pages in and out. n: a machine; hook: the page at home in slot 1.
    -> True: that is what it was"""
    if not 0x50 <= reg <= 0x53 or MUSIC_PAGES[0] not in n.pages and not getattr(n, 'low', None):
        return False
    low, slot, m = n.__dict__.setdefault('low', {0: 0xFF, 1: hook, 2: 10, 3: 11}), reg - 0x50, n.sim.memory
    if v != low[slot]:
        now, twin = m[slot * 8192:slot * 8192 + 8192], [q for q, p in low.items() if p == low[slot] and q != slot]
        if not twin:
            n.pages[low[slot]] = now
        elif now != m[twin[0] * 8192:twin[0] * 8192 + 8192] and slot < twin[0]:
            raise ValueError('page %d goes from slot %d while it is in another' % (low[slot], slot))
        twin = [q for q, p in low.items() if p == v]        # the player reads its own page's tunes at slot 1, too
        m[slot * 8192:slot * 8192 + 8192] = m[twin[0] * 8192:twin[0] * 8192 + 8192] if twin else n.pages.pop(v)
        low[slot] = v
    return True


class Next(hooklib.NextModel):
    """The Next with the hooks' pages. The simulator's 64K are what is mapped; a page that goes out is kept in `pages`."""

    def __init__(self, sim, pages, speed=0):
        self.pages, self.slots = pages, {1: HOOK_PAGE, 6: 0, 7: 1}
        self.palette, self.pal_at, self.pal_half = {}, 0, None
        hooklib.NextModel.__init__(self, sim, speed=speed)
        low_z80n().install(sim, self.nextreg)

    def nextreg(self, reg, v):
        if low_slots(self, reg, v, HOOK_PAGE):
            pass
        elif 0x50 <= reg <= 0x57:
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
    looks = getattr(sim, 'looks', None)
    if looks:                               # the hooks' looks at their clock
        at, looks.wild = {**looks.at, **(at or {})}, bool(irq)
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


def nothing_seen():
    """What Looks counts: bare is {place: the most lines without an interrupt's}; bytes: the names of the bytes it was seen on"""
    return dict(looks=0, held=0, longest=(0, ''), bare={}, lost=Counter(), bytes=set())


LOOKED = {}                             # this process's: {name of the build: what Looks has seen of it}


class Looks(object):
    """The hooks' clock (asm/lib/hlib_pace.asm) counts the screen's lines, and those start again every frame: of more than 312 between two looks at it some are
    lost, and the update gets longer by as many. This has every look of a machine: the lines gone by since the one before, how many of them an interrupt held,
    and who looks. A stretch of more than a frame is a fault. So is one that would be with the longest interrupt in it (prove_all): where the interrupt comes in
    an update is chance, how long the hooks do not look is not. wild: hundreds of interrupts a frame; the way in and out of each is not among the lines held, so
    nothing is read off then."""

    def __init__(self, sim, now, patch):
        y = patch.syms
        self.sim, self.now, self.pace, self.wild = sim, now, y['v_pace'], False
        self.one = LOOKED.setdefault(built(patch), nothing_seen())
        self.one['bytes'].add(bytes_name(patch.extra_banks))
        self.names = sorted((v, k) for k, v in y.items() if (0x2000 <= v < hwaddr.SCREEN or v >= 0xE000) and not k.isupper() and not k.startswith(('hlib', 'v_')))      # not-address: the hooks' pages
        self.last = [None, None]                # the window's, the debt's: when, how much was held by then, who
        self.at = {y['hlib_since']: lambda: self.look(0), y['hlib_pace_open']: lambda: self.open(0), y['hlib_debt_tick']: lambda: self.look(1), y['hlib_debt_open']: lambda: self.open(1)}
        self.inside = y['hlib_debt_tick'], y['hlib_pace_open'], y['hlib_since']
        sim.looks = self

    def who(self):
        """The hook's place that called"""
        m, sp = self.sim.memory, self.sim.registers[12]
        lib = range(min(self.inside), min(self.inside) + 0x200)                 # not-address: the library's own length, and more
        at = next((a for a in (m[sp + i] | m[sp + i + 1] << 8 for i in (0, 2, 4)) if a not in lib), 0)
        near = [k for k in self.names if k[0] <= at][-1:]
        return '%04X (%s+%d)' % (at, near[0][1], at - near[0][0]) if near else '%04X' % at

    def held(self):
        return self.sim.memory[self.pace + 14] | self.sim.memory[self.pace + 15] << 8

    def open(self, k):
        self.last[k] = self.now(), self.held(), None

    def look(self, k):
        if self.last[k]:
            t, held, who = self.last[k]
            lines, held, one = (self.now() - t) / 224.0, self.held() - held & 0xFFFF, self.one
            if not self.wild:
                one['looks'] += 1
                place = '%s to %s' % (who or 'its start', self.who())
                one['bare'][place] = max(one['bare'].get(place, 0), round(lines - held))
                one['longest'] = max(one['longest'], (round(lines), place))
                if lines > LINES:
                    one['lost'][place] += 1
                else:
                    one['held'] = max(one['held'], held)
        self.last[k] = self.now(), self.held(), self.who()


LINES = 312                             # of a frame


def built(patch):
    """What a build has on, for the check's words"""
    kind = {'Moved': 'painted, movement', 'Painted': 'painted'}.get(type(patch).__name__) or ('plain, outlines' if patch.lined else 'plain')
    return kind + ', tunes' if patch.music else kind


def bytes_name(banks):
    """The name of a build's bytes: the MD5 of all pages of its hooks, in order. Out of it stay what is no code and may differ in a finished patch: where the
    picture pack's path is, and in the plain page, which is not in place with the paintings on, the byte of the line for the colours"""
    from . import nxb
    out = hashlib.md5()
    for bank in HOOK_BANKS:
        b = bytearray(banks.get(bank, b'').ljust(hwaddr.BANK_SIZE, b'\0'))
        if bank == pp.PACK_BANK:
            b[nxb.READER_PATH:nxb.READER_PATH + nxb.PATH_AREA] = bytes(nxb.PATH_AREA)
        elif bank == HOOK_PAGE // 2:
            b[int(load_profile()['hooks']['syms']['opt_colour'], 16) - 0x2000] = 0
        out.update(b)
    return out.hexdigest()


def finished(nxc, game):
    """The same names out of a finished patch, by its own menu -> {name of the build: name of its bytes}"""
    from . import nxc as x
    with open(nxc, 'rb') as f:
        patch = f.read()
    game, out = x.read_file(game), {}
    for name, lines in (('painted', ()), ('painted, movement', (pp.MOVE_TOGGLE,))):
        for tunes in ((), ('Atari ST music',)):
            out[name + ', tunes' * bool(tunes)] = bytes_name(x.nex_banks(x.apply(patch, game=game, toggles=(pp.TOGGLE,) + tunes + lines)))
    return out


def together(into, new):
    """What another process has seen, to the rest"""
    for name, x in new.items():
        a = into.setdefault(name, nothing_seen())
        a['looks'] += x['looks']
        a['held'] = max(a['held'], x['held'])
        a['longest'] = max(a['longest'], x['longest'])
        for place, lines in x['bare'].items():
            a['bare'][place] = max(a['bare'].get(place, 0), lines)
        a['lost'].update(x['lost'])
        a['bytes'] |= x['bytes']


# the plain build since 1.0: many figures in one update and the interrupt while their sprites are written (354 lines: frames are lost), and the stretch right
# before it (205 lines, 315 with the longest interrupt in it: none was lost yet). That update is at most a frame late; the next version of the hooks looks there
# too. Counted and told: no other place, and not more lines without the interrupts' than these (measured over the recording: 245; with the outlines of a paint file,
# which nxc's package has not, 289)
KNOWN = {'plain': 250, 'plain, tunes': 250, 'plain, outlines': 295}
PLACES = ('its start', 'h_show+48'), ('h_show+48', 'h_show+62')


def known(name, place, bare=0):
    """A stretch (its two looks as Looks tells them, its lines without the interrupts') is one of PLACES, and not longer than KNOWN"""
    return bare <= KNOWN.get(name, -1) and tuple(w.split('(')[-1].rstrip(')') for w in place.split(' to ')) in PLACES


def looked(seen, say, want=(), ready=None):
    """-> True: the clock was looked at often enough, in every build, and each ran on the bytes it has to. want: the builds that have to be among them.
    ready: finished()'s names; a build that ran on other bytes than the finished patch has counts as not run"""
    bad, most = [], max([x['held'] for x in seen.values()] or [0])
    seen = {name: x for name, x in seen.items() if x['looks']}
    for name in want:
        if name not in seen:
            say('Clock     : %s, FAILED: this build was never run' % name)
            bad.append(name)
    for name, x in sorted(seen.items()):
        other = not x['bytes'] or name.startswith('painted') and len(x['bytes']) != 1 or name in (ready or {}) and x['bytes'] != {ready[name]}
        say('Bytes     : %s, ran on %s%s' % (name, ' and '.join(sorted(x['bytes'])) or 'bytes without a name', '; FAILED, that is no run of the build' if other else
                                             ', the finished patch\'s' if name in (ready or {}) else ''))
        bad += [name] if other else []
    for name, x in sorted(seen.items()):
        held = max(x['held'], next((y['held'] for k, y in seen.items() if k == name + ', tunes'), 0))          # the same hooks with the tunes on
        place = max(x['bare'], key=lambda k: (not known(name, k, x['bare'][k]), x['bare'][k]))          # the longest that is not a known one
        wrong = any(not known(name, k, x['bare'][k]) for k in x['lost']) or x['bare'][place] + held > LINES and not known(name, place, x['bare'][place])
        say('Clock     : %s, %s: %d looks, the longest stretch %d lines (%s); without the interrupts %d (%s), with the longest of them (%d) %d of %d' % (
            name, 'FAILED' if wrong else 'OK', x['looks'], *x['longest'], x['bare'][place], place, held, x['bare'][place] + held, LINES))
        for k, n in x['lost'].most_common(8):
            say('  %s %d times: %s' % ('known since 1.0, a frame lost' if known(name, k, x['bare'][k]) else 'not looked at for more than a frame!', n, k))
        for k, n in sorted(x['bare'].items()):
            if known(name, k, n) and not x['lost'][k] and n + held > LINES:
                say('  known since 1.0, no frame lost, but with the longest interrupt %d of %d: %s' % (n + held, LINES, k))
        bad += [name] if wrong else []
    return bool(seen) and most > 0 and not bad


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
    one.memory[hwaddr.PRINTER_BUFFER:hwaddr.PRINTER_BUFFER + 2] = m[hwaddr.PRINTER_BUFFER:hwaddr.PRINTER_BUFFER + 2]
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
        self.model = n = Next(sim, {**blank_pages(), **music_pages(patch)})
        sim.registers[12], sim.registers[24] = 0xFFF0, S('screen.clear')  # not-address: a stack for the test
        go(sim, (S('local.clear.go'),))
        self.hooks, self.pages, self.palette = bytes(sim.memory[0x2000:hwaddr.SCREEN]), {k: bytes(v) for k, v in n.pages.items()}, dict(n.palette)
        self.left = bytes(sim.memory[hwaddr.SCREEN:0x10000])
        self.regs = {k: n.nr.get(k) for k in (0x15, 0x4B, 0x43)}

    def next(self, memory, registers, rng=None):
        return next_from(self, memory, registers, rng)


def music_pages(patch):
    """The pages of the banks the music has"""
    return {2 * b + i: list(patch.extra_banks[b][8192 * i:8192 * i + 8192]) for b in MUSIC_BANKS if patch.music for i in (0, 1)}


def blank_pages():
    return {p: [0xA5] * 8192 for p in (SHAPE6, INK7, SHAPE7, STORE6)}


def image(patch, memory, hooks):
    """A 64K image of the game with the sites and the hooks' page in."""
    m = list(memory)
    for a, data in patch.writes(lambda x: memory[x]):
        m[a:a + len(data)] = data
    m[0x2000:hwaddr.SCREEN] = hooks
    return m


def next_from(tpl, memory, registers, rng=None):
    """The patched machine in the recorded state, the set-up long done. rng: which pattern half is on show and how many sprites are."""
    p = tpl.patch
    sim = machine(image(p, memory, tpl.hooks), registers, patched=True)
    pages = {k: list(v) for k, v in tpl.pages.items()}
    for k in (INK7, SHAPE7):
        pages[k][ROWS - 0xE000:ROWS - 0xE000 + 384] = memory[ROWS:ROWS + 384]  # not-address: the page in slot 7
    n = Next(sim, pages)
    n.palette = dict(tpl.palette)
    if rng:
        sim.memory[p.syms['v_half']], sim.memory[p.syms['v_shown']] = rng.choice((0, 32)), 64
        for a in n.attrs[:64]:
            a[:] = [rng.randrange(256), rng.randrange(256), 0, 0xC0, 0x80]
    Looks(sim, n.now, p)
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
        dist = m[iy + 4] if who == 'r' else 0         # the player's own things: nothing is nearer
        body = filled(self.first[a:a + w * h], w)
        self.figures.append((dist, kind, alone(self.sim, entry), alone(self.sim, entry, (a, body))))

    def ink(self):
        """Every figure's dots together, as the original has them in its buffer."""
        out = {}
        for _, _, ink, _ in self.figures:
            for y, v in ink.items():
                out[y] = out.get(y, 0) | v
        return out

    def outline(self, figure):
        """{row: the dots above, below, left and right of a figure's own}, inside the picture"""
        dots = {y: figure[2].get(y, 0) | figure[3].get(y, 0) for y in set(figure[2]) | set(figure[3])}
        dots, out, inside = {y: v for y, v in dots.items() if v}, {}, (1 << 256) - 1
        for y in {y + i for y in dots for i in (-1, 0, 1) if 0 <= y + i < 192}:
            v = dots.get(y, 0)
            out[y] = (v << 1 | v >> 1 | dots.get(y - 1, 0) | dots.get(y + 1, 0)) & inside & ~v
        return out

    def patterns(self, lined):
        """How many patterns all of it takes, each figure in the whole cells it touches, 16 x 16 dots a pattern"""
        n = 0
        for f in self.figures:
            ring = self.outline(f) if f[1] in lined else {}
            rows = [y for y in set(f[2]) | set(f[3]) | set(ring) if f[2].get(y, 0) | f[3].get(y, 0) | ring.get(y, 0)]
            if rows:
                v = functools.reduce(lambda a, y: a | f[2].get(y, 0) | f[3].get(y, 0) | ring.get(y, 0), rows, 0)
                left, right = (256 - v.bit_length()) // 8, (256 - (v & -v).bit_length()) // 8
                n += -(-(right - left + 1) // 2) * -(-(max(rows) - min(rows) + 1) // 16)
        return n

    def picture(self, colour=True, lined=()):
        """{row: [256 colour numbers]} the sprites have to show. lined: the kinds with an outline"""
        out = {}
        for dist, kind, ink, body in sorted(self.figures, key=lambda f: -f[0]):     # sorted() keeps the plots' order at one distance
            cut, ring = {}, self.outline((dist, kind, ink, body)) if kind in lined else {}
            for d, dots in self.scenery + [(-1, t) for t in self.texts]:
                if d < dist:
                    for y, v in dots.items():
                        cut[y] = cut.get(y, 0) | v
                        gone = (v & (ink.get(y, 0) | body.get(y, 0))).bit_count()
                        self.covered['text' if d < 0 else 'scenery'] += gone
            for y in set(ink) | set(body) | set(ring):
                i, b, o = (v.get(y, 0) & ~cut.get(y, 0) for v in (ink, body, ring))
                if i | b | o if colour else i:
                    line = out.setdefault(y, [0] * 256)
                    for x in range(256):
                        bit = 1 << (255 - x)
                        if i & bit:
                            line[x] = kind * 16 + 1
                        elif colour and b & bit:
                            line[x] = kind * 16 + 2
                        elif o & bit:
                            line[x] = kind * 16 + 3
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
IRQ_VARS = tuple(S('local.irq.vars.' + x) + k for x, n in (('a', 2), ('b', 1), ('c', 2), ('d', 49), ('e', 6), ('f', 33), ('g', 1)) for k in range(n))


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
    if a[hwaddr.ATTR:BUFFER] != b[hwaddr.ATTR:BUFFER] or a[ROWS:] != b[ROWS:]:
        for at in list(range(hwaddr.ATTR, BUFFER)) + list(range(ROWS, 0x10000)):
            if a[at] != b[at] and at not in skip and not sp - 120 <= at < sp:
                c['%s: memory %04X!' % (tag, at)] += 1
    if b[BUFFER:ROWS] != want.memory[BUFFER:ROWS]:
        c['%s: buffer!' % tag] += 1
    if b[hwaddr.SCREEN:hwaddr.ATTR] != want.memory[hwaddr.SCREEN:hwaddr.ATTR]:
        c['%s: screen!' % tag] += 1
    c['colour cells'] += hwaddr.ATTR_SIZE
    c['colour cells unlike the original\'s'] += sum(x != y for x, y in zip(a[hwaddr.ATTR:hwaddr.PRINTER_BUFFER], b[hwaddr.ATTR:hwaddr.PRINTER_BUFFER]))
    lined = tpl.patch.lined
    want, got = plots.picture(colour, lined), n.picture()
    for k, v in plots.covered.items():
        c['dots covered by %s' % k] += v
    if lined:
        c['outline dots'] += sum(x & 15 == 3 for r in want.values() for x in r)
        if want != got and plots.patterns(lined) > tpl.patch.most:          # more than there are patterns: some outlines end where their figures' sprites do
            bare, none = plots.picture(colour), [0] * 256
            c['updates with more outlines than patterns'] += 1
            for y in set(want) | set(got):
                g = got.setdefault(y, [0] * 256)
                for x, w in enumerate(want.get(y, none)):
                    if w & 15 == 3 and g[x] != w and (g[x] & 15 == 3 or g[x] == bare.get(y, none)[x]):
                        c['outline dots cut off'] += 1
                        g[x] = w
            got = {y: v for y, v in got.items() if any(v)}
    if not colour:                      # one colour, as at the start of the patch: ULA and sprites together are the original's picture
        off = 0
        for y in range(192):
            at = hwaddr.SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2
            shown = int.from_bytes(bytes(b[at:at + 32]), 'big')
            for x, v in enumerate(got.get(y, ())):
                shown |= (v & 15 == 1) << (255 - x)
            off += (shown ^ int.from_bytes(bytes(a[at:at + 32]), 'big')).bit_count()
        c['dots of the picture against the original\'s'] += 256 * 192
        c['dots of the picture unlike the original\'s'] += off
        if off:
            c['%s: the picture is not the original\'s!' % tag] += 1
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
        if o.memory[hwaddr.SCREEN:hwaddr.ATTR] != p.memory[hwaddr.SCREEN:hwaddr.ATTR]:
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
            bad = [i for i in range(hwaddr.ATTR, 0x10000) if a[i] != b[i] and i not in skip and not sp - 120 <= i < sp]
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
    if bytes(tpl.pages[SHAPE6]) != bytes(want[0xC000:0xE000]):  # not-address: the page in slot 6
        c['set-up: shapes at C000!'] += 1
    for page, src in ((INK7, m), (SHAPE7, want)):
        got = tpl.pages[page]
        if got[:0xB00] != bytes(src[0xE000:0xEB00]) or any(got[0xB00:0x1E00]):  # not-address: the page in slot 7
            c['set-up: page %d!' % page] += 1
    if any(tpl.left[S('start.tail') - hwaddr.SCREEN:S('start.tail') - hwaddr.SCREEN + 168]):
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
    p.looks.one = nothing_seen()            # as full as no update of the game is: its time is not the build's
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
    elif n.picture() or p.memory[BUFFER:ROWS] != o.memory[BUFFER:ROWS] or p.memory[hwaddr.SCREEN:hwaddr.ATTR] != o.memory[hwaddr.SCREEN:hwaddr.ATTR]:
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
        if port & 0xFF == 0xFE or port in (hwaddr.PORT_AY_REG, hwaddr.PORT_AY_DATA):
            self.out.append((port, value))


def keys_test(tpl, memory, registers):
    """The six reads of the controls, with every key and every button alone and G and H together; and the pause."""
    c, rows = Counter(), [255 & ~(1 << i) for i in range(8)]
    calls = [x for x in SITES if x[2] == 'h_keys']
    held = [()] + [((r, b),) for r in rows for b in range(5)] + [(Keys.G, Keys.H), (Keys.G, Keys.H, Keys.Q)]
    for name, _, _ in calls:
        o, (p, n) = machine(memory, registers), tpl.next(memory, registers)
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
        go(m, (S('local.pause.call') + 3,), {S('local.keys.scan'): look})
        return done[0]
    none, h, g_h, q = ((), 0), ((Keys.H,), 0), ((Keys.G, Keys.H), 0), ((Keys.Q,), 0)
    for script, want in (([h, h, h, none, none, q], None), ([none, none, none, h], None), ([g_h], 0), ([h, h, h, g_h], 3), ([h, h, none, g_h], 3),
                         ([h, h, none, none, ((), 16)], 4), ([((), 128), ((), 128), none, ((), 1)], 3)):
        if want is None:
            want = looks(machine(memory, registers), script)
        c['pauses'] += 1
        if looks(tpl.next(memory, registers)[0], script) != want:
            c['the pause!'] += 1
    return c


def quiet(out):
    """What goes to the ports, with every volume of the AY chip 0"""
    reg, res = None, []
    for port, v in out:
        if port == hwaddr.PORT_AY_REG:
            reg = v
        elif port == hwaddr.PORT_AY_DATA and reg in (8, 9, 10):
            v = 0
        res.append((port, v))
    return res


def sound_test(patch, first, memory, registers, interrupts=24, template=None, beeper=None):
    """The game's interrupt routine while the game runs and while a hook does, the two tunes from their start, and a crash to its end. "AY sound": the same
    values to the same ports as the original on a 128K; without it as on a 48K, and nothing to hear from the AY chip."""
    c = Counter()
    for options, ay in (((), 0xFF), (('AY sound',), 0)):
        tpl, name = template(options) if template else Template(Patch(options), first), 'AY' if options else 'beeper'
        for tune in (None, 1, 2):
            m, r = list(memory), list(registers)
            if tune:
                m[S('local.var.tune.on')], m[S('local.var.tune.go')], m[S('local.var.over')] = 0, 1, tune
            o, (p, n) = machine(m, r), tpl.next(m, r)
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
                        s.memory[sp], s.memory[sp + 1] = S('local.sound.fade.back') & 255, S('local.sound.fade.back') >> 8
                        s.registers[24] = S('local.sound.fade')
                        go(s, (S('local.sound.fade.back'),))
                    elif k == interrupts:               # a crash
                        s.registers[24] = S('local.sound.hit')
                        go(s, (S('local.sound.fade.back'),))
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
        x = (beeper or beeper_test)(tpl, memory, registers, ay, original=bytes(m))
        c.update({'sound by the %s, %s' % (name, k): v for k, v in x.items() if k.endswith('!')})
    return c


PAINT_TESTS = ({'*': {'outline': 3}},            # every kind with a black outline, else as it is: "Figure outlines"
               {'*': {'outline': 9}, 'player': {'body': 12, 'inside': 13}, 'rider': {'body': 10, 'outline': 4}, 'vehicle': {'inside': 6}, 'dust': {'body': 15, 'outline': 0}})


def tight_patch(rules, most=1):
    """A painted build that takes `most` patterns for all there are: its figures go back to the boxes their pictures need, outlines cut off there"""
    q = Patch(rules=rules)
    a = q.code.index(bytes([0x79, 0xFE, MAXTILE + 1]), _paint()[1]['p_sprites'] - 0x2000)       # LD A,C / CP
    q.code[a + 2], q.most = most + 1, most
    return q


def paint_test(first, states):
    """Painted builds: the palette is what the paint file asks, every dot of body, inside and outline where it has to be, all else the original's"""
    c, own = Counter(), Template(Patch(rules={}), first).palette
    for rules in PAINT_TESTS:
        tpl = Template(Patch(rules=rules), first)
        for k, kind in enumerate(KINDS):
            for i, part in enumerate(figpaint.PARTS):
                n = figpaint.rule_for(rules, kind).get(part)
                if part == 'outline' and not n:
                    continue
                want = own[16 * k + 1 + i] if n is None else own[16 * k + 1] if n == 1 else PAINTS[n - 1][0] << 1 | PAINTS[n - 1][1]
                c['painted: colours'] += 1
                if tpl.palette.get(16 * k + 1 + i) != want:
                    c['painted: the %s of the %s!' % (part, kind)] += 1
        for i, (memory, registers) in enumerate(states):
            x = update(tpl, memory, registers, i)
            c['painted updates'] += 1
            c.update({k.replace('update:', 'painted:'): v for k, v in x.items() if k.endswith('!') or k.startswith('outline')})
        memory, registers = states[0]
        c.update({k.replace('update:', 'painted, interrupts:'): v for k, v in beeper_test(tpl, memory, registers, 5).items() if k.endswith('!')})
        x = in_a_row(tpl, memory, registers, 6)[0]
        c.update({'painted, %s' % k: v for k, v in x.items() if k.endswith('!')})
        tight = Template(tight_patch(rules), first)
        for memory, registers in states[:4]:
            x = update(tight, memory, registers, 7)
            c.update({k.replace('update:', 'painted, too many patterns:'): v for k, v in x.items() if k.endswith('!')})
            c['outline dots cut off on purpose'] += x['outline dots cut off']
        memory, registers = states[0]
        for what in ('tiles', 'store'):
            c.update({'painted, %s' % k: v for k, v in full_test(tpl, memory, registers, what).items() if k.endswith('!')})
    tpl = Template(Patch(('Original colours',), rules=PAINT_TESTS[1]), first)
    x = update(tpl, *states[0], colour=False)
    c.update({k.replace('update:', 'painted, original colours:'): v for k, v in x.items() if k.endswith('!')})
    if any(tpl.palette.get(k * 16 + 1) for k in range(4)):
        c['painted, original colours: not black!'] += 1
    if not c['outline dots cut off on purpose']:
        c['painted: no figure went back to its narrow box!'] += 1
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
    c.update(paint_test(first, states))
    return c


def negative_patches(patch=None):
    """{fault: patch with it}: what the check must not pass."""
    out = {}

    def fault(name, at, was, now, rules=None):
        q = Patch(rules=rules)
        syms = dict(q.syms, **_paint()[1]) if rules else q.syms
        a = syms[at] - 0x2000 if isinstance(at, str) else at - 0x2000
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
    fault('painted: the outline over the figure itself', 'p_grab2', [0xB3, 0xAB], [0xB3, 0x00], PAINT_TESTS[0])
    fault('painted: outlines left at the end of play', 'p_flush', [0xA6, 0x77], [0xB6, 0x77], PAINT_TESTS[0])
    return out


def _fault(work):
    """One planted fault -> what caught it, or None"""
    name, q, first, states = work
    try:
        tpl = Template(q, first)
        for i, (memory, registers) in enumerate(states):
            x = update(tpl, memory, registers, i)
            if name.startswith('the interrupt'):
                x.update(beeper_test(tpl, memory, registers, i))
            hit = next((k for k in x if k.endswith('!')), None)
            if hit:
                return hit
    except Exception as e:
        return machine_error(e)
    return None


def negatives(first, states):
    """-> {fault: what caught it, or None}"""
    faults = negative_patches()
    return dict(zip(faults, each_of(_fault, [(k, q, first, states) for k, q in faults.items()], planted=True)))


# ---- the whole recording
def _slice(work):
    patch, first, states, irq = work
    tpl, out, lates, where, kinds = Template(patch, first), Counter(), [], [], []
    for frame, memory, registers in states:
        try:
            c = update(tpl, memory, registers, seed=frame, colour=patch.colour)
            lates.append(c.late)
        except Exception as e:
            c = Counter({'%s!' % machine_error(e): 1})
        out.update({k: v for k, v in c.items() if k not in ('worst', 'T off, most')})
        where += [(frame, k) for k in c if k.endswith('!')]
        kinds.append((c['dots covered by scenery'], c['dots covered by text']))
    return out, lates, where, kinds


JOBS = min(3, int(os.environ.get('NEXCLASH_WORKERS') or 3), os.cpu_count() or 1)
_POOL = []                              # prove_all's workers, for all of its parts
_ONE = threading.RLock()
SEEN = {}                               # LOOKED of all workers together
KEPT = Counter()                        # stretches run now, and taken from an earlier run


def machine_error(e):
    """The text of an error of the simulated machine, a check's result; any other error is the check's own and goes on. By its name: each copy of
    z80n (bankednext._writable) has a Z80NError of its own, so no except clause would find them all"""
    if isinstance(e, (ValueError, KeyError, IndexError)) or type(e).__name__ == 'Z80NError':
        return '%s: %s' % (type(e).__name__, e)
    raise e


# a long check in stretches: with NEXCLASH_STRETCHES=<folder> each writes its result there as soon as it is through, and a check that is started again
# takes the good ones from there. stretches.txt is for reading: when, good or not, the name of the bytes it ran on, which one, what is wrong
@functools.lru_cache(maxsize=1)
def _checkers():
    """The MD5 of all a stretch's result comes from besides its own work: the toolkit's files and the paintings"""
    out, here = hashlib.md5(), os.path.dirname(os.path.abspath(__file__))
    names = [os.path.join(here, n) for n in os.listdir(here) if n.endswith('.py')]
    for top, _, files in os.walk(pp.folder(), followlinks=True) if pp.folder() else ():
        names += [os.path.join(top, n) for n in files]
    for n in sorted(names):
        with open(n, 'rb') as f:
            out.update(hashlib.md5(f.read()).digest())
    return out.digest()


def _stretch(f, x):
    """The file of a stretch's result, by all that goes into it; None: no folder is given"""
    folder = os.environ.get('NEXCLASH_STRETCHES')
    if not folder:
        return None
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, hashlib.md5(_checkers() + pickle.dumps((f.__module__, f.__qualname__, x), 4)).hexdigest() + '.result')


def wrong_in(x):
    """What a stretch's result has against the build: its counters whose names end in !, or no result at all"""
    if isinstance(x, dict):
        return [k for k, v in x.items() if str(k).endswith('!') and v]
    return ['no result'] if x is None else [k for v in x for k in wrong_in(v)] if isinstance(x, (tuple, list)) else []


def _kept(path):
    """A good result of an earlier run, or None"""
    if path and os.path.exists(path):
        with open(path, 'rb') as f:
            return pickle.load(f)
    return None


def _work(work):
    """A worker's job. What goes wrong in it comes back as text: such a copy's Z80NError cannot be sent, and the pool then told only that"""
    f, x, path, planted = work
    LOOKED.clear()
    try:
        out = True, f(x), dict(LOOKED)
    except Exception:
        out = False, traceback.format_exc(), {}
    if path:
        bad = wrong_in(out[1]) if out[0] else [out[1].strip().split('\n')[-1]]
        if out[0] and planted:              # good is what was caught
            bad = [] if out[1] and (bad or isinstance(out[1], str)) else ['a planted fault is not caught']
        if not bad:
            with open(path + '.%d' % os.getpid(), 'wb') as g:       # whole or not at all
                pickle.dump(out, g)
            os.replace(path + '.%d' % os.getpid(), path)
        with open(os.path.join(os.path.dirname(path), 'stretches.txt'), 'a') as g:
            g.write('%s %s %s %s %s %s\n' % (time.strftime('%H:%M:%S'), 'BAD ' if bad else 'good', ' '.join(sorted(b for v in out[2].values() for b in v['bytes'])) or 'no bytes seen',
                                            os.path.basename(path)[:8], f.__name__ + (' ' + x[0] if x and isinstance(x[0], str) else ''), '; '.join(bad)[:300]))
    return out


def each_of(f, works, planted=False):
    """f of each, in their order, by prove_all's workers or JOBS of its own. planted: builds with a fault, what their hooks' clock does is not the build's"""
    import multiprocessing

    def results(pool):
        paths = [_stretch(f, w) for w in works]
        kept = {k: r for k, r in enumerate(map(_kept, paths)) if r}
        run = pool.imap(_work, [(f, w, p, planted) for k, (w, p) in enumerate(zip(works, paths)) if k not in kept], 1)
        KEPT['run'] += len(paths) - len(kept)
        KEPT['kept'] += len(kept)
        for good, x, seen in (kept[k] if k in kept else next(run) for k in range(len(paths))):
            if not good:
                raise RuntimeError('in a worker of the check:\n' + x)
            if not planted:
                with _ONE:
                    together(SEEN, seen)
            yield x
    if _POOL:
        yield from results(_POOL[0])
        return
    with multiprocessing.get_context('spawn').Pool(JOBS) as pool:
        yield from results(pool)


def recorded(*a, **k):
    """The recording's states, kept: the parts of the check ask for the same ones"""
    with _ONE:
        return _recorded(*a, **k)


@functools.lru_cache(maxsize=4)
def _recorded(rzx_path, stop=None, each=1, part=(0, 1), where=RIDERS):
    """The states at the first plot (or `where`) of every update (`each`-th one) of the recording's updates in this part. -> first memory, states, frames, lost"""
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
    frames, lost = rzx.trace(str(rzx_path), [where], at, stop, on_frame_end=end)
    return first[0], states, frames, lost


def verify(patch, rzx_path, stop=None, collect=0, progress=None, each=1, part=(0, 1)):
    """Every update of the recording (of its first `stop` frames) -> (Counter, examples, states)."""
    first, states, frames, lost = recorded(rzx_path, stop, each, part)
    count, lates, examples, seen = Counter(frames=frames), [], {}, []
    if lost:
        count['the recording lost its way: %s!' % lost] += 1
    jobs = [(patch, first, states[i:i + 25], None) for i in range(0, len(states), 25)]
    for i, (c, late, where, kinds) in enumerate(each_of(_slice, jobs)):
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


def _units(work):
    return unit_tests(*work)


def units_beside(first, states):
    """unit_tests of the build by one of the workers, beside the other parts of the check -> its counts"""
    return next(each_of(_units, [(Patch(), first, states)]))


def _pace(work):
    patch, first, (memory, registers) = work
    return in_a_row(Template(patch, first), memory, registers, 12, timed=True)[1:]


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
    plain, where, _ = verify(Patch(('Original colours',)), rzx_path, quick, each=each, part=part)
    wrong = [k for k in plain if k.endswith('!')]
    say('One colour: %s ("Enhanced colours" off, as the patch starts: %d updates; %d dots of the picture, ULA and sprites together, unlike the original\'s of %d)' % (
        'OK' if not wrong else 'FAILED', plain['updates'], plain['dots of the picture unlike the original\'s'], plain['dots of the picture against the original\'s']))
    for k in wrong[:12]:
        say('  %s %d: frames %s' % (k, plain[k], where.get(k, [])[:8]))
    bad += wrong
    first = recorded(rzx_path, 700)[0]
    use = states
    units = units_beside(first, use)
    worse = [k for k in units if k.endswith('!')]
    from . import runchecks, visiblecheck
    visiblecheck.report(runchecks.RUN, 'all 768 colour cells of the screen after every update of the recording, the build\'s against the original\'s', count['colour cells'],
                        count['colour cells unlike the original\'s'], 0, 'one ink on one paper a band: the original draws its figures in the black of the scenery and writes no colour cell for them')
    say('Colour    : visible colour cells checked %d, unlike the original\'s %d' % (count['colour cells'], count['colour cells unlike the original\'s']))
    say('Units     : %s (%s)' % ('OK' if not worse else 'FAILED', ', '.join('%s %d' % (k, v) for k, v in sorted(units.items()))))
    a = b = 0
    for x, y in each_of(_pace, [(Patch(), first, u) for u in use]):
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


def painted_pack():
    """The picture pack from the paintings ($NEXCLASH_PAINTINGS) -> (its bytes, its entries, the Art, its pages), or None"""
    paint = pp.folder()
    return pp.picture_pack(paint) if paint else None


def prove_all(plain, rzx_path, say, quick=None, each=1, part=(0, 1)):
    """The plain build by its own proof (plain), the lines "Painted scenery", "Enhanced movement" and "Atari ST music" if their folders are given: side by
    side, with JOBS workers for all of them"""
    import multiprocessing
    if __name__ == '__main__':              # the other parts import it by its name: two of each lock, pool and list, and two replays at once mix up their states
        raise RuntimeError('this module is loaded twice, as a script and by its name: the check would mix up its own parts')
    from concurrent.futures import ThreadPoolExecutor
    from . import enduro_racer_music as em
    parts = [plain]
    if pp.folder():
        from . import enduro_racer_painted_check as ck
        parts.append(lambda tell: ck.prove(rzx_path, tell, quick, each, part))
        from . import enduro_racer_moved_check as mk
        parts.append(lambda tell: mk.prove(rzx_path, tell, each))
    if em.folder():
        from . import enduro_racer_music_check as mc
        parts.append(lambda tell: mc.prove(rzx_path, tell))
    told = [[] for _ in parts]
    ok, done = True, os.environ.get('NEXCLASH_FINISHED')         # a finished patch and the game's file, with a | between them
    ready = finished(*done.split('|')) if done and pp.folder() else {}
    for name, b in ready.items():
        say('Finished  : %s, the bytes of its hooks %s' % (name, b))
    with multiprocessing.get_context('spawn').Pool(JOBS) as pool, ThreadPoolExecutor(len(parts)) as threads:
        _POOL.append(pool)
        try:
            runs = [threads.submit(f, t.append) for f, t in zip(parts, told)]
            for r, t in zip(runs, told):        # their lines in the order of the parts
                try:
                    ok &= r.result()
                except Exception:               # the check's own: told in full, and the other parts go on
                    t.append('Check     : FAILED, it stopped:\n' + traceback.format_exc())
                    ok = False
                for line in t:
                    say(line)
        finally:
            _POOL.clear()
    want = ['plain'] + (['painted', 'painted, movement'] if pp.folder() else [])
    want += ['plain, tunes'] + (['painted, tunes', 'painted, movement, tunes'] if pp.folder() else []) if em.folder() else []
    if KEPT['kept']:
        say('Stretches : %d run now, %d taken from an earlier run on the same bytes, by the same check' % (KEPT['run'], KEPT['kept']))
    return looked(SEEN, say, want, ready) and ok


def auto(a, z80, name, out, say):
    """The plain .nex, the build, the build in the original's colours; all booted; every recording checked."""
    import hashlib
    import json
    from . import tailplace, z80tonex
    say('Game      : %s' % name)
    say('Engine    : enduro_racer (riders, vehicles, player and dust as sprites in colours of their own; the original\'s pace)')
    at, ok, pack, bank = os.path.join(str(out), name), True, painted_pack(), None
    if pack:
        with open(at + '.nxb', 'wb') as f:
            f.write(pack[0])
        say('Pack      : %s.nxb  %d bytes, %d entries, pages %d to %d' % (name, len(pack[0]), len(pack[1]), pp.SKY, pp.SKY + len(pack[3]) - 1))
        bank = pp.reader_bank(load_profile()['painted_hooks'], os.environ.get('NEXCLASH_PACK_PATH') or None)

    def told(kind, path, bad):
        with open(path, 'rb') as f:
            data = f.read()
        say('%-10s: %s  %s  boot %s' % (kind, os.path.basename(path), hashlib.md5(data).hexdigest(), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
        return data, not bad
    plain = tailplace.PlainAltrom(keep_printer_buffer=True)
    plain.tail_addr = Patch.tail_addr
    z80tonex.convert(str(z80), at + '.nex', None, True, quiet=True, patch=plain, keep_printer_buffer=True)
    ok &= told('Plain', at + '.nex', sum((tailplace.boot_check(at + '.nex', str(z80), plain, nexload=how) for how in (False, True)), []))[1]
    from . import enduro_racer_music as em
    music, off = em.Music(load_profile()) if em.folder() else None, False if em.folder() else None
    if music:
        say('Tunes     : %d bytes, %s free in their two pages; %s' % (music.report['tunes'], ' and '.join(map(str, music.report['free'])), '; '.join(
            '%d %s: %d frames once round' % (k, em.WHERE[k], len(t)) for k, t in music.tunes.items())))
    build(z80, at + '_sprites.nex', pack=bank, music=off)
    base, booted = told('Sprites', at + '_sprites.nex', boot_check(at + '_sprites.nex', z80, Patch(pack=bank, music=off)))
    ok &= booted
    black, ay, made = 'Original colours', 'AY sound', {}
    for lines in ([black], [ay], [ay, black]):
        path = '%s_%s.nex' % (at, '_'.join(lines).lower().replace(' ', '_'))
        build(z80, path, lines, pack=bank, music=off)
        data, booted = told('Option', path, boot_check(path, z80, Patch(lines, pack=bank, music=off)))
        changed, want = sum(x != y for x, y in zip(base, data)) if len(base) == len(data) else -1, sum(CHANGED[x] for x in lines)
        ok &= booted and changed == want
        say('Option    : "%s": the build with %d byte(s) changed%s' % ('", "'.join(lines), changed, '' if changed == want else ', NOT %d' % want))
        made[tuple(lines)] = dict(default=os.path.basename(path), loading=None)
    # every line of the menu starts off: the build in the original's one colour is the default, the coloured one the set behind "Enhanced colours"
    coloured = dict(default=os.path.basename(at + '_sprites.nex'), loading=None)
    sets = {COLOUR_LINE: coloured}
    toggles = {ay: dict(made[ay, black], logic=False, what='the tunes, the engine and the crashes by the AY chip, as on a 128K, where the game also runs a little faster', colours={COLOUR_LINE: made[ay, ]})}
    if pack:
        from . import enduro_racer_painted_check as ck, nxb
        line, path = ck.Painted((black,), pack=bank, music=off), at + '_painted.nex'
        build(z80, path, patch=line)
        ok &= told('Painted', path, boot_check(path, z80, line))[1]
        toggles[pp.TOGGLE] = dict(default=os.path.basename(path), loading=None, logic=False, colours={}, what='every picture of the race in full colour, from the .nxb beside the patch')
        moved = at + '_moved.nex'
        build(z80, moved, patch=Patch((black,), pack=bank, music=off, move=True))
        ok &= told('Movement', moved, boot_check(moved, z80, Patch((black,), pack=bank, music=off, move=True)))[1]
        if music:
            both = ck.Painted((black, ay), pack=bank, music=music, move=True)      # all lines of the menu together boot, too
            build(z80, at + '_all.nex', patch=both)
            ok &= told('All lines', at + '_all.nex', boot_check(at + '_all.nex', z80, both))[1]
            os.remove(at + '_all.nex')
        a.nxc_pack = nxb.declare(pack[0], pack[1], pp.TOGGLE, pp.PACK_BANK, path=os.environ.get('NEXCLASH_PACK_PATH') or None,
                                 rebuild='NEXCLASH_PAINTINGS=<folder of the paintings> python nexclash.py auto <game>.z80 writes <game>.nxb beside the builds')
    if music:
        line, path = Patch((black,), pack=bank, music=music), at + '_music.nex'
        build(z80, path, patch=line)
        ok &= told('Music', path, boot_check(path, z80, line))[1]
        toggles[em.TOGGLE] = dict(default=os.path.basename(path), loading=None, logic=False, colours={}, what='the tunes of the Atari ST version on the second AY chip: title and menu, race, lap table and names; every sound of the game stays')
    if pack:                                # the last line of the menu
        toggles[pp.MOVE_TOGGLE] = dict(default=os.path.basename(moved), loading=None, logic=False, colours={}, what='with "Painted scenery": pictures in between the game\'s own, 25 a second; the game itself and its pace stay')
    bare, path = recolour(base, {})[0], at + '_painted_test.nex'        # the first of these is the menu's "Figure outlines", which buildcore writes
    for rules in PAINT_TESTS:
        build(z80, path, rules=rules, pack=bank, music=off)
        data, booted = told('Paint file', path, boot_check(path, z80, Patch(rules=rules, pack=bank, music=off)))
        os.remove(path)
        same = dress_figures(bare, rules) == data and recolour(data, {})[0] == bare
        ok &= booted and same
        say('Painting  : a paint file on the finished build %s, %d bytes; and off again' % (
            'gives the same .nex as building with it' if same else 'does NOT give the .nex building with it gives', sum(x != y for x, y in zip(bare, data))))
    with open(at + '_outputs.json', 'w') as f:
        json.dump(dict(default=made[black, ]['default'], loading=None, plain=name + '.nex', colours=sets, toggles=toggles, other=[]), f, indent=1)
    for r in a.rzx or []:
        ok &= prove_all(lambda tell, r=r: prove(r, tell, getattr(a, 'quick', None)), r, say, getattr(a, 'quick', None))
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
        part = tuple(int(x) for x in a.part.split('/'))
        ok = prove_all(lambda tell: prove(a.check, tell, a.quick, a.each, part), a.check, print, a.quick, a.each, part)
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
    from nexclash import enduro_racer       # by its name, once (prove_all)
    sys.exit(enduro_racer.main())
