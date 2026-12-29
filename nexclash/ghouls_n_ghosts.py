"""Ghouls'n'Ghosts (U.S. Gold 1989, 128K): every figure as hardware sprites over the game's own scenery.
Facts and design: games/ghouls_n_ghosts.md; hooks: asm/ghouls_n_ghosts_hooks.asm; the game's places: docs/sites/ghouls_n_ghosts.json (no
game address stands in this module). Verify: nexclash/ghouls_n_ghosts_check.py.

The game makes the pictures of each level itself while it runs (shifted and mirrored copies), so the hooks turn a picture into patterns
when it is drawn for the first time and keep it for the rest of the game; no picture lies in the build. look() here says what they make.
"""
import hashlib
import json
import os

from . import enginekit, hwaddr, nextboot, scenerypaint, sitetable, tailplace

GAME = 'ghouls_n_ghosts'
T = sitetable.load(GAME)
S = T.site

RAM = hwaddr.BANK_SIZE
PAGE = 0x2000                   # not-address: a Next memory page
ALT_PAGE, HOOK_PAGE = 24, 26    # not-address: Next pages (the asm's)
TAIL_ROM, REGS_ROM = 0x3C98, 0x3CCD     # not-address: the start-up tail (53 bytes) and its registers (20): zeros of the 128K's ROM 1
KEYPAD = 0x386E                 # not-address: from here to those zeros the 128K's ROM 1 has its keypad code, which this game never runs
BODY, INSIDE, OUTLINE = 1, 2, 3         # entries of a kind's sixteen
PLATFORM = 0x80                 # not-address: a type the game's own blitter goes on drawing
MOST_WIDE, MOST_LINES = 9, 56   # bytes and lines of a figure
# one calm colour a kind, for good: (body, inside); the types of the game's records that are the kind
SHADE = 0.45
KINDS = {'knight': ((182, 219, 255), (1,)),
         'zombie': ((109, 182, 109), (147, 148, 150, 151, 71)),
         'dog': ((219, 73, 73), (45, 174)),
         'statue': ((219, 73, 73), (164, 39, 51)),
         'winged_man': ((182, 36, 182), (178, 179)),
         'giant': ((182, 36, 182), (31, 96, 97, 224, 225)),
         'red': ((219, 73, 73), (158, 168, 176, 182, 61, 161, 183)),
         'magenta': ((182, 36, 182), (149, 159, 166, 170, 173, 180, 181, 63)),
         'cyan': ((73, 182, 182), (157, 167, 171, 24, 25)),
         'pale': ((182, 219, 255), (59,)),
         'spark': ((146, 219, 219), (226,)),
         'tan': ((219, 182, 109), (3, 4, 13, 14, 35, 229, 236, 254)),
         'weapon': ((182, 182, 182), (72,)),
         'lime': ((146, 219, 109), (154,)),
         'coral': ((255, 109, 73), (190,)),
         'other': ((182, 182, 182), ())}
NAMES = tuple(KINDS)
PLATFORMS = (47, 55, 57, 58, 60)
KIND_OF = {t: k for k, (_c, ts) in KINDS.items() for t in ts}
FREE = ((255, 255, 255), (219, 219, 219), (255, 219, 146), (219, 146, 73), (146, 73, 36), (255, 255, 73), (255, 146, 36), (255, 109, 219),
        (73, 219, 219), (36, 73, 146), (109, 109, 109), (219, 73, 73))          # entries 4 to 15, for paint files

# place -> (the hook's entry, bytes of the instruction it replaces)
SITES = {'local.list.call': ('t_list', 3), 'local.blit.wide': ('t_wide', 3), 'local.blit.narrow': ('t_narr', 4),
         'local.screen.new': ('t_hide', 3), 'local.card.call': ('t_card', 3), 'local.letter.put': ('t_char', 3)}


def _np():
    import numpy
    return numpy


def load_profile():
    return enginekit.load_profile(GAME)


def is_ghouls_n_ghosts(snap):
    return snap.machine == '128K' and T.accepts(snap)


def planes(data, wide, lines):
    """The game's picture (pairs of bytes: mask, ink; every other line from right to left) -> (ink, covered) dots"""
    np = _np()
    a = np.frombuffer(bytes(data), np.uint8).reshape(lines, wide, 2).copy()
    a[1::2] = a[1::2, ::-1].copy()
    ink = np.unpackbits(a[:, :, 1], axis=1).astype(bool)
    return ink, np.unpackbits(a[:, :, 0], axis=1) == 0


def grow(a):
    b = a.copy()
    b[1:] |= a[:-1]
    b[:-1] |= a[1:]
    b[:, 1:] |= a[:, :-1]
    b[:, :-1] |= a[:, 1:]
    return b


def look(data, wide, lines, outline=True):
    """A picture's sprite with its margin of one dot: palette entries, whole patterns"""
    np = _np()
    ink, covered = (np.pad(a, 1) for a in planes(data, wide, lines))
    out = np.zeros(ink.shape, bool)
    out[0] = out[-1] = out[:, 0] = out[:, -1] = True
    while True:
        more = grow(out) & ~ink
        if (more == out).all():
            break
        out = more
    pic = np.zeros(ink.shape, np.uint8)
    pic[~ink & ~out & covered] = INSIDE
    if outline:
        pic[out & grow(ink)] = OUTLINE
    pic[ink] = BODY
    h, w = pic.shape
    whole = np.zeros((-(-h // 16) * 16, -(-w // 16) * 16), np.uint8)        # not-address: a pattern's dots
    whole[:h, :w] = pic
    return whole


def nine(rgb):
    v = [round(c * 7 / 255) for c in rgb]
    return bytes((v[0] << 5 | v[1] << 2 | v[2] >> 1, v[2] & 1))


def palettes(rules=None):
    """The sprites' 256 colours, 9 bits each: sixteen a kind: body, inside (a dark shade of it), outline (the ground's black). rules: a
    paint file's section "figures": a part takes the colour of another entry of its sixteen"""
    out = bytearray()
    for k in NAMES:
        body = KINDS[k][0]
        own = [(0, 0, 0), body, tuple(c * SHADE for c in body), (0, 0, 0)] + list(FREE)
        now = list(own)
        for part, at in (('body', BODY), ('inside', INSIDE), ('outline', OUTLINE)):
            to = _rule(rules, k, part)
            if to:
                now[at] = own[to]
        for c in now:
            out += nine(c)
    return bytes(out)


def _rule(rules, kind, part):
    for name in (kind, '*'):
        if part in (rules or {}).get(name, {}):
            return rules[name][part]
    return None


class Patch:
    name = 'Ghouls\'n\'Ghosts figures -> hardware sprites; scenery and platforms stay the game\'s'
    uses_printer_buffer = True
    keep_printer_buffer = True          # the card between two levels runs there
    hook_page_data = b''
    tail_in_rom = TAIL_ROM              # no byte of the game's memory is taken
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin

    def __init__(self, prof=None, rules=None, poke=None, unhook=(), outline=True):
        """rules: a paint file's "figures"; poke: {label or (label, offset): bytes}, unhook: names of places left alone (planted faults)"""
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.outline = outline
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        rom, code, setup = (bytes.fromhex(h[k]) for k in ('rom', 'code', 'setup'))
        self.sites = [(S(n), T.expected(n)[:size], (b'\xcd' + y[label].to_bytes(2, 'little')).ljust(size, b'\0'))
                      for n, (label, size) in SITES.items() if n not in unhook]
        self.extra_banks = {}
        tailplace.bring_rom128(self, ALT_PAGE, REGS_ROM)
        high, at = bytearray(self.page), y['ROM_ORG'] - PAGE
        if not KEYPAD <= y['ROM_ORG'] <= y['rom_end'] < TAIL_ROM or any(high[TAIL_ROM - PAGE:REGS_ROM - PAGE + 20]):     # not-address: registers
            raise ValueError('the hooks\' or the start-up\'s place in the 128K\'s ROM 1 is not as expected')
        high[at:at + len(rom)] = rom
        page = bytearray(code).ljust(PAGE, b'\0')
        for v in range(256):                                    # not-address: a byte's dots as four bytes
            for i in range(4):
                two = v >> 6 - 2 * i & 3
                page[y['nibs'] + 256 * i + v] = (two >> 1) << 4 | two & 1       # not-address
        for t in range(256):                                    # not-address: types
            page[y['kinds'] + t] = PLATFORM if t in PLATFORMS else NAMES.index(KIND_OF.get(t, 'other'))
        for n, k in enumerate(NAMES):
            page[y['rings'] + n] = 255 if outline and _rule(rules, k, 'outline') != 0 else 0           # not-address
        for k, v in dict(poke or {}).items():
            a = y[k] if isinstance(k, str) else y[k[0]] + k[1]
            if a >= PAGE:
                high[a - PAGE:a - PAGE + len(v)] = v
            else:
                page[a:a + len(v)] = v
        self.page, self.hook_page = bytes(high), bytes(page)
        setup = bytearray(setup)
        at = y['colours'] - y['SETUP_ORG']
        setup[at:at + 512] = palettes(rules)                    # not-address: 256 colours of two bytes
        self.stub_extra = bytes(setup)
        self.extra_banks = {ALT_PAGE // 2: self.page + self.altrom_low[1], HOOK_PAGE // 2: self.hook_page + bytes(PAGE)}

    def apply(self, snap):
        if not snap.is128 or not snap.port7ffd & 0x10 or snap.port7ffd & 7:
            raise ValueError('Ghouls\'n\'Ghosts patch expects the 128K snapshot with ROM 1 and bank 0 paged')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])

        class View:                     # the converter's snapshot has no machine field: the table reads this
            machine = '128K'
            memory = bytes(RAM) + bytes(ram)
        bad = T.check(View)
        if bad:
            raise ValueError('not this Ghouls\'n\'Ghosts dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        for a, old, new in self.sites:
            if bytes(ram[a - RAM:a - RAM + len(old)]) != old:
                raise ValueError('unexpected code at %04X' % a)
            ram[a - RAM:a - RAM + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:RAM]), bytes(ram[RAM:2 * RAM]), bytes(ram[2 * RAM:])
