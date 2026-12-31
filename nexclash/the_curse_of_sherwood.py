"""The Curse of Sherwood (Mastertronic, 48K): the player, the creatures, the arrows, the things to pick up and the doorway as hardware
sprites over the bare scenery. Facts and design: games/the_curse_of_sherwood.md; hooks: asm/the_curse_of_sherwood_hooks.asm; the
game's places: docs/sites/the_curse_of_sherwood.json (no game address stands in this module).

The game draws every figure into a back buffer and copies the buffer to the screen. The build returns from the plots at once, notes
each draw and lets the copy bring the sprites with it: the patterns of the noted figures go into the half of the pattern memory that
is not shown, the attributes are written once behind the copy's line 44 while the beam is outside the play area. Every picture is
ready-made in the .nex (body, inside, outline: an entry each); only the player sunk or vanishing is put together in play, from his own
dots, as the game does it. The time of the plots is given back behind the copy.

Verify: the original and the patched code from the same recorded state at every patched place (registers with R, memory), and at every
copy the sprite layer over the scenery buffer against the ORIGINAL's buffer with its figures, dot for dot.
"""
import collections
import copy
import hashlib
import json
import os

from . import enginekit, figoutline, figpaint, hooklib, hwaddr, lookcheck, runchecks, scenerypaint, sitetable, spritecheck, startauto, startpics, tailplace, visiblecheck

GAME = 'the_curse_of_sherwood'
T = sitetable.load(GAME)
S = T.site

RAM = hwaddr.BANK_SIZE
PAGE = 0x2000                   # not-address: a Next memory page
ALT_PAGE = 24                   # not-address: Next page of alt ROM image 1
HOOK_PAGE, LOOK_PAGE, DESC_PAGE, PAT_PAGE = 26, 27, 28, 29     # not-address: the asm's PG_HOOK, PG_LOOK, PG_DESC, PG_PAT
REGBLOCK = 0x386E               # not-address: where the start-up's register block stands in the alt ROM image
ISR_AT = 0x38                   # not-address: the interrupt's place
KEY_TABLES, ROM_PART = 0x205, 0x400     # not-address: the ROM's key tables and key scan
PAT = 128                       # not-address: bytes of a 16 x 16 pattern of 4 bits
DESCLEN = 32                    # not-address: bytes of a picture's list
PLDOTS = 0x1600                 # not-address: the player's dots in the lists' page
BASE, MIRROR = 0x7A00, 3840     # not-address: the lookup's lowest address and its second half
BANK_PLACES = 64                # not-address: pattern places of one half
TOP, LINES, WIDE = 48, 144, 256         # not-address: the play area on the screen
MIRRORED = 0x10000              # not-address: added to a mirrored picture's address

BUFFER, ROWS_BYTES = S('local.buffer'), 32
BUFFER_LEN = LINES * ROWS_BYTES
BUFFER_END = BUFFER + BUFFER_LEN
STUBS = S('local.stubs')
COPY = S('local.copy.entry')
START = S('local.figures.start')
REC_PLAYER, REC_CREATURE, REC_SMALL, REC_ITEM, REC_ARROW, REC_DOOR = (S('local.%s.record' % n) for n in ('player', 'creature', 'small', 'item', 'arrow', 'door'))
MSG_HIDE, MSG_SHOW, CLR_A, CLR_B = S('local.message.hide'), S('local.message.show'), S('local.clear.screen_a'), S('local.clear.screen_b')
PLOTS = tuple(S('local.plot.' + n) for n in ('masked', 'even', 'small', 'item', 'door_post', 'door_top'))
SINK, VANISH, ROOM = S('local.sink'), S('local.vanish'), S('local.room')
PIC_INK, PIC_DRAWN, DOOR_CELL, GONE = S('local.picture.ink'), S('local.picture.drawn'), S('local.door.cell'), S('local.gone')

# the patched places: (place, the entry, its kind, 'call' = the CALL's operand alone | 'as' = the whole instruction)
HOOKS = ((REC_PLAYER, 't_player', 'player draws', 0xCD), (REC_CREATURE, 't_rec', 'creature draws', 0xCD),
         (REC_SMALL, 't_rec', 'small creature draws', 0xCD), (REC_ITEM, 't_rec', 'thing draws', 0xCD), (REC_ARROW, 't_arrow', 'arrow draws', 0xCD),
         (REC_DOOR, 't_door', 'doorway draws', 0xCD), (COPY, 't_copy', 'copies', 0xC3), (MSG_HIDE, 't_hide', 'message screens', 0xCD),
         (MSG_SHOW, 't_unhide', 'messages over', 0xCD), (CLR_A, 't_clr_a', 'menu screens cleared', 0xC3), (CLR_B, 't_clr_b', 'ending screens cleared', 0xC3))
NAMES = {a: n for a, _e, n, _o in HOOKS}
REG = 'A F B C D E H L IXh IXl IYh IYl SP . I R A\' F\' B\' C\' D\' E\' H\' L\' . . IFF IM'.split()
# registers a hook may return differing, each with the instruction that overwrites it before anything reads it (games notes)
ARROW_LEFT = {0: 0xFACB, 1: 0xF6ED, 2: 0xFAAC, 3: 0xF6C9, 4: 0xFAC3, 5: 0xFAC3, 6: 0xFAC0, 7: 0xFAC0}       # not-address: see above
RET = b'\xc9'
OR_HL = b'\xb6'
STORES = {S('local.plot.' + n): (S('local.plot.first_' + k), S('local.plot.ret_' + k)) for n, k in (('masked', 'a'), ('even', 'b'), ('small', 'c'))}
OPCODES = tuple(S('local.plot.opcode_' + n) for n in 'abcd')
INTERIORS = ()                  # every patched instruction keeps its place; the clears' fourth bytes are never run alone
CMP = hooklib.CMP_R             # all but T, MEMPTR; R too

BODY, INSIDE, OUTLINE = 1, 2, 3
NORMAL = (0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6)       # not-address: the computer's colours
FREE = (0x02, 0x03, 0xA0, 0xE0, 0xA2, 0xE3, 0x14, 0x1C, 0x16, 0x1F, 0xFC, 0xFF)      # not-address: entries 4-15
WHITE, BLACK = NORMAL[7], 0
# the palette blocks of sixteen: 0 the player, 1-10 creature types 2-11, 11 the small ones, 12 things, 13 arrows, 14 effects, 15 doorway
BLOCK_COLOURS = (WHITE, WHITE, WHITE, WHITE, NORMAL[3], WHITE, WHITE, NORMAL[2], WHITE, NORMAL[2], NORMAL[4], WHITE, WHITE, WHITE, WHITE, NORMAL[4])


def _np():
    import numpy
    return numpy


def load_profile():
    return enginekit.load_profile(GAME)


def is_the_curse_of_sherwood(snap):
    return T.accepts(snap)


# ---- the pictures ----------------------------------------------------------------------------------------------------------

def pictures():
    """[(name, address, bytes a line, lines, kind)] of every picture of the file, in the game's own order"""
    def run(kind, site, n, w, h, step, first=0, name=None):
        return [('%s:%d' % (name or kind, first + i), S(site) + step * i, w, h, kind) for i in range(n)]
    out = run('door', 'local.pics.door_top', 1, 4, 40, 0)
    out += run('player', 'local.pics.right', 4, 3, 32, 96) + run('player', 'local.pics.left', 4, 3, 32, 96, 4)        # not-address: bytes of a picture
    out += run('player', 'local.pics.dying', 1, 3, 32, 96, 8) + run('player', 'local.pics.more_dying', 4, 3, 32, 96, 9)     # not-address: bytes of a picture
    out += run('creature', 'local.pics.foe', 40, 3, 32, 96) + run('small', 'local.pics.small', 16, 2, 16, 32)         # not-address: bytes of a picture
    out += run('puff', 'local.pics.puff', 4, 2, 16, 32) + run('cloud', 'local.pics.cloud', 3, 3, 32, 96)              # not-address: bytes of a picture
    out += run('thing', 'local.pics.thing', 13, 2, 12, 24)                                                           # not-address: bytes of a picture
    out += run('arrow', 'local.pics.arrow', 10, 2, 8, 32) + run('arrow', 'local.pics.more_arrow', 6, 2, 8, 32, 10)     # not-address: bytes of a picture
    return out


def _bits(get, a, w, h):
    np = _np()
    return np.unpackbits(np.array([get(a + i) for i in range(w * h)], np.uint8).reshape(h, w), axis=1)


def _made(ink):
    """the mask the game's room set-up makes of a creature's dots, as body dots"""
    np = _np()
    s = ink.ravel()
    near = np.zeros_like(s)
    near[:-1] |= s[1:]
    near[1:] |= s[:-1]
    near = near.reshape(ink.shape)
    near[:-1] |= ink[1:]
    return near == 1


def stored_mask(a):
    """the mask of a picture whose mask the game's file holds, else None"""
    if S('local.pics.arrow') <= a < S('local.pics.arrow') + 0x240:                  # not-address: the arrows' run
        return a + 16
    if S('local.pics.puff') <= a < S('local.pics.puff') + 0x80:                     # not-address: the four puffs
        return a + 0x80
    for site, n in (('local.pics.cloud', 0x120), ('local.pics.dying', 0x60), ('local.pics.more_dying', 0x180),        # not-address: runs
                    ('local.pics.right', 0x180), ('local.pics.left', 0x180)):                                       # not-address: runs
        if S(site) <= a < S(site) + n:
            return a + 0x180                                                        # not-address: ink to mask
    return None


def picture(get, a, kind, w, h, raw=False):
    """-> (ink, body) of the picture at a (mirrored from MIRRORED on), 1 = lit / part of the figure"""
    np = _np()
    b = a & 0xFFFF
    if kind == 'door':
        ink, body = np.zeros((40, 32), np.uint8), np.zeros((40, 32), bool)          # not-address: the doorway's box
        for site, x, y, pw, ph in (('local.pics.door_top', 0, 0, 4, 8), ('local.pics.door_left', 0, 8, 1, 32), ('local.pics.door_right', 24, 8, 1, 32)):
            i = _bits(get, S(site), pw, ph)
            q = _bits(get, S(site) + 0x60, pw, ph) == 0                             # not-address: ink to mask
            ink[y:y + ph, x:x + 8 * pw] = i
            body[y:y + ph, x:x + 8 * pw] = q | (i == 1)
        return ink, body
    ink = _bits(get, b, w, h)
    if a >= MIRRORED:
        ink = ink[:, ::-1]
    mask = stored_mask(b)
    if kind == 'thing':
        body = ink == 1
    elif mask is None:
        body = _made(ink) | (ink == 1)
    else:
        q = _bits(get, mask, w, h)
        body = (q[:, ::-1] if a >= MIRRORED else q) == 0
        if not raw:
            body = body | (ink == 1)
    return ink.copy(), body.copy()


def look(ink, body, outline=True):
    """(ink, body) -> the sprite's dots with a margin round them: 0 nothing, 1 the drawing, 2 the rest of the body, 3 outline"""
    np = _np()
    i, b = np.pad(ink == 1, 1), np.pad(body, 1)
    b = b | i
    near = np.zeros_like(b)
    near[1:] |= b[:-1]
    near[:-1] |= b[1:]
    near[:, 1:] |= b[:, :-1]
    near[:, :-1] |= b[:, 1:]
    return np.where(i, BODY, np.where(b, INSIDE, np.where(near & outline, OUTLINE, 0))).astype(np.uint8)


def pieces(pic):
    """[(x, y)] of 16 x 16 sprites that hold every dot: strips from the top, each from its own left edge"""
    out, y = [], 0
    while pic[y:].any():
        y += int(pic[y:].any(1).argmax())
        cols = pic[y:y + 16].any(0).nonzero()[0]
        x = int(cols[0])
        while x <= cols[-1]:
            out.append((x, y))
            rest = cols[cols >= x + 16]
            if not len(rest):
                break
            x = int(rest[0])
        y += 16
    return out


def keys_of(plist):
    """[(number, lookup place or None, name, address, w, h, kind)]: every picture, then the mirrored creature sets"""
    out = [(n, a, w, h, kind) for n, a, w, h, kind in plist]
    out += [(n + '|m', a + MIRRORED, w, h, kind) for n, a, w, h, kind in plist if kind in ('creature', 'small')]
    return out


class Art:
    """Every picture's patterns, its list for the hooks, the lookup"""

    def __init__(self, get, cmap=None, outline=True):
        np = _np()
        self.patterns, self.at, self.boxes = [], {}, {}
        self.lookup = bytearray(b'\xff' * PAGE)
        self.desc, self.dots = bytearray(PAGE), bytearray()
        seen, number = {}, 0
        for name, a, w, h, kind in keys_of(pictures()):
            ink, body = picture(get, a, kind, w, h)
            pic = look(ink, body, kind != 'door')
            for (n, y, byte), v in (cmap or {}).items():
                if n == name:
                    for i in range(8):
                        if y < pic.shape[0] and 8 * byte + i < pic.shape[1] and pic[y, 8 * byte + i] and v[i]:
                            pic[y, 8 * byte + i] = v[i]
            spots = pieces(pic) if pic.any() else []
            big = np.pad(pic, ((0, 16), (0, 16)))
            entry = []
            for x, y in spots:
                p = big[y:y + 16, x:x + 16]
                data = bytes((p[:, ::2] << 4 | p[:, 1::2]).ravel())
                if data not in seen:
                    seen[data] = len(self.patterns)
                    self.patterns.append(data)
                entry.append((x - 1, y - 1, seen[data]))
            if len(entry) > (DESCLEN - 2) // 4 or number * DESCLEN >= PLDOTS:
                raise ValueError('picture %s: %d sprites, number %d' % (name, len(entry), number))
            d = bytearray([len(entry), 0])
            for x, y, n in entry:
                d += bytes([x & 255, y & 255]) + n.to_bytes(2, 'little')
            if kind == 'player':
                raw_i, raw_b = picture(get, a, kind, w, h, raw=True)
                d[1] = len(self.dots) // 192                            # not-address: ink and body, 96 bytes each
                self.dots += bytes(np.packbits(raw_i, axis=1).ravel()) + bytes(np.packbits(raw_b, axis=1).ravel())
            self.desc[number * DESCLEN:number * DESCLEN + len(d)] = d
            at = ((a & 0xFFFF) - BASE >> 3) + (MIRROR if a >= MIRRORED else 0)
            self.lookup[at] = number
            self.at[name] = ('at', [(x + 1, y + 1, n) for x, y, n in entry])         # mirrored sets too: every pattern is in a figure
            if not name.endswith('|m'):
                self.boxes[name] = pic if outline else np.where(pic == OUTLINE, 0, pic).astype(np.uint8)
            number += 1
        if not outline:                 # `No figure outlines`: the same pictures, places and numbers, the outline's dots see-through
            off = lambda v: 0 if v == OUTLINE else v       # noqa: E731
            self.patterns = [bytes(off(b >> 4) << 4 | off(b & 15) for b in p) for p in self.patterns]
        self.count = number
        if PLDOTS + len(self.dots) > PAGE:
            raise ValueError('the player\'s dots do not fit')
        self.desc[PLDOTS:PLDOTS + len(self.dots)] = self.dots


def palette(blocks=BLOCK_COLOURS):
    """256 entries: per block see-through, the drawing's colour, black inside, black outline, free ones for painting"""
    out = bytearray()
    for c in blocks:
        out += bytes((0, c, BLACK, BLACK)) + bytes(FREE)
    return bytes(out)


# costs of the hooks' own work (26 T of 3.5 MHz each): data the verify's figures set
COSTS = (('c_base', 190), ('c_figure', 24), ('c_upload', 18), ('c_sprite', 4), ('c_compose', 420))       # not-address: times
PATTERNS = 379                  # not-address: patterns made from this dump (set_art checks it)
LATEST = 40                     # not-address: the latest line at which the sprites' write may start (measured: see the verify)


# the plot opcodes the game writes itself, and what the file the sites were read from holds
SWITCHED = {a: 0xA6 for a in (0xF891, 0xF994, 0xF9F4, 0xFAB2)}                  # not-address: two opcodes

BOOT_TAIL, BOOT_REGS = S('local.boot.tail'), S('local.boot.regs')
REGS = ('bc_', 'de_', 'hl_', 'a_', 'f_', 'ix', 'iy', 'bc', 'de', 'hl', 'a', 'f')
ONES = {n: 0xFF if len(n.rstrip('_')) == 1 else 0xFFFF for n in REGS}       # not-address: the ROM's own empty bytes


def start_from_ram(snap, ram):
    """The game's random numbers read any byte of the ROM, so the alternate ROM has to be Sinclair's to the last byte: the start-up's
    register block in it must hold the ROM's own 0xFF. So the converter's tail loads 0xFF everywhere and goes to a second copy of its
    own register restore in RAM, with the true values, which ends at the snapshot's PC. Both stand in bytes the game never reads
    before it writes them. ram: the 48K from 0x4000, changed; snap: its registers and PC changed."""
    from . import z80tonex as zt
    at = zt.build_tail(snap, 0, None)[2]                        # where the register restore begins in a tail that carries its registers
    code = zt.build_tail(snap, BOOT_REGS - at, None)[0][at:]
    if BOOT_REGS + len(code) > BOOT_TAIL + 149:                 # not-address: the free bytes
        raise ValueError('the start state does not fit: %d bytes' % len(code))
    ram[BOOT_REGS - RAM:BOOT_REGS - RAM + len(code)] = code
    for n, v in ONES.items():
        setattr(snap, n, v)
    snap.pc = BOOT_REGS


def true_start(path, z80):
    """the build run on from its tail to the snapshot's PC: every register there the snapshot's -> problems"""
    from . import nextboot, z80tonex as zt
    s = zt.load_snapshot(z80)
    R = nextboot.boot(path, s.pc, nexload=True, after=nextboot._tail_addr(path))['R']
    w = lambda h, l: R[h] * 256 + R[l]                          # not-address: a register pair
    got = (w(2, 3), w(4, 5), w(6, 7), w(0, 1), R[8] << 8 | R[9], R[10] << 8 | R[11], w(18, 19), w(20, 21), w(22, 23), w(16, 17), R[12], R[14], R[15])
    want = (s.bc, s.de, s.hl, s.a << 8 | s.f, s.ix, s.iy, s.bc_, s.de_, s.hl_, s.a_ << 8 | s.f_, s.sp, s.i, s.r)
    return [('start registers', got, want)] if got != want else []


class Plain(tailplace.PlainAltrom):
    """the plain conversion with the same start"""

    def apply(self, snap):
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        self.tail_addr = BOOT_TAIL
        start_from_ram(snap, ram)
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:RAM]), bytes(ram[RAM:2 * RAM]), bytes(ram[2 * RAM:])
        super().apply(snap)


class Patch:
    name = 'Curse of Sherwood figures -> hardware sprites (the screen gets the bare scenery; ready-made pictures)'
    uses_printer_buffer = True
    keep_printer_buffer = True
    hook_page_data = b''
    tail_addr = BOOT_TAIL
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin, outside the game's memory

    def __init__(self, prof=None, cmap=None, poke=None, unhook=(), outline=True, colours=BLOCK_COLOURS, costs=COSTS):
        """poke: {label or (label, offset): bytes} for a broken build; unhook: places left as the game's."""
        from .build import rom48
        self.prof, self.cmap, self.poke = prof or load_profile(), cmap, dict(poke or {})
        self.outline, self.colours, self.costs, self.unhook = outline, colours, costs, unhook
        h = self.prof['hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        self.stubs, self.code, self.setup = (bytes.fromhex(h[k]) for k in ('stubs', 'code', 'setup'))
        self.stub_extra = self.setup
        self.sinclair_rom = True
        self.slot1, self.altrom = (ALT_PAGE, REGBLOCK), (REGBLOCK, REGBLOCK + 20)
        rom = rom48()
        self.page = bytes(rom[PAGE:RAM])
        self.extra_banks, self.pages, self.art, self.sites = {ALT_PAGE // 2: self.page + bytes(PAGE)}, {}, None, []
        for a, e, _n, op in HOOKS:
            if a not in unhook:
                old = self._old(a, 3)
                self.sites.append((a, old, bytes([op]) + y[e].to_bytes(2, 'little')))
        for a in PLOTS:
            if a in unhook:
                continue
            if a in STORES:                     # it stores its opcode first: the last of its two turns' is left there, then the return
                first, back = STORES[a]
                self.sites += [(first, self._old(first, 1), OR_HL), (back, self._old(back, 1), RET)]
            else:
                self.sites.append((a, self._old(a, 1), RET))

    @staticmethod
    def _old(addr, n):
        d = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'sites', GAME + '.json')
        with open(d, encoding='utf-8') as f:
            for s in json.load(f)['sites']:
                if 'addr' in s and int(s['addr'], 16) == addr:
                    return bytes.fromhex(s['bytes'])[:n]
        raise KeyError(addr)

    def set_art(self, ram):
        from .build import rom48
        y = self.syms
        self.art = art = Art(lambda a: ram[a - RAM], self.cmap, self.outline)
        page = bytearray(self.code)
        if y['rom_keys'] > KEY_TABLES:
            raise ValueError('the ROM\'s key tables are overwritten')
        page[KEY_TABLES:ROM_PART] = rom48()[KEY_TABLES:ROM_PART]
        for label, v in self.costs:
            page[y[label]:y[label] + 2] = v.to_bytes(2, 'little')
        page[y['v_latest']] = LATEST + 1
        page[y['v_outval']] = OUTLINE if self.outline else 0
        for k, v in self.poke.items():
            at = y[k] if isinstance(k, str) else y[k[0]] + k[1]
            page[at:at + len(v)] = v
        if len(page) > PAGE:
            raise ValueError('the hooks do not fit: %d bytes' % len(page))
        self.pages = {HOOK_PAGE: bytes(page).ljust(PAGE, b'\0'), LOOK_PAGE: bytes(art.lookup), DESC_PAGE: bytes(art.desc)}
        data = b''.join(art.patterns)
        n = (len(data) + PAGE - 1) // PAGE
        if len(art.patterns) != PATTERNS:
            raise ValueError('%d patterns, expected %d' % (len(art.patterns), PATTERNS))
        self.pattern_pages = n
        for i in range(n):
            self.pages[PAT_PAGE + i] = data[PAGE * i:PAGE * (i + 1)].ljust(PAGE, b'\0')
        if (PAT_PAGE + n) % 2:
            self.pages[PAT_PAGE + n] = bytes(PAGE)
        setup = bytearray(self.setup)
        at = y['colours'] - y['SETUP_ORG']
        setup[at:at + 256] = palette(self.colours)
        self.stub_extra = bytes(setup)
        game = bytes(ram)
        self.start_pictures = _Pictures({n: v for n, v in art.at.items() if n != 'door:0'}, art.at['door:0'][1],
                                        self.cmap and (lambda: self.unpainted(game)))

    def unpainted(self, ram):
        """{bank: bytes} of the pictures without the colour map (startauto.py)"""
        p = Patch(self.prof, outline=self.outline)
        p.set_art(ram)
        return {b: p.pages[2 * b] + p.pages[2 * b + 1] for b in RECOLOUR['roles']['banks']}

    def apply(self, snap):
        if snap.is128:
            raise ValueError('the Curse of Sherwood patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])

        checked = bytearray(ram)
        for a in SWITCHED:                      # the game switches these four between AND (HL) and OR (HL) in play
            if checked[a - RAM] in (0xA6, 0xB6):            # not-address: the two opcodes
                checked[a - RAM] = SWITCHED[a]

        class View:
            machine = '48K'
            memory = bytes(RAM) + bytes(checked)
        bad = T.check(View)
        if bad:
            raise ValueError('not the Curse of Sherwood dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        self.set_art(ram)
        self.ram = bytes(ram)
        if all(s[0] != STUBS for s in self.sites):
            self.sites.append((STUBS, bytes(ram[STUBS - RAM:STUBS - RAM + len(self.stubs)]), self.stubs))
        for a, old, new in self.sites:
            if bytes(checked[a - RAM:a - RAM + len(old)]) != old:
                raise ValueError('unexpected code at %04X' % a)
            ram[a - RAM:a - RAM + len(new)] = new
        start_from_ram(snap, ram)
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:RAM]), bytes(ram[RAM:2 * RAM]), bytes(ram[2 * RAM:])
        self.extra_banks = {ALT_PAGE // 2: self.page + bytes(PAGE)}
        for p in range(HOOK_PAGE, max(self.pages), 2):
            self.extra_banks[p // 2] = self.pages[p] + self.pages[p + 1]


# ---- the pictures at start-up -------------------------------------------------------------------------------------------------

def _door(r, spots):
    """The doorway's steps, by hand: the lintel and the two posts, each with its mask, and nothing between them, so the finder has no
    one rule for it. spots: [(x, y, pattern)] of its sprites, over the picture with its margin of one dot."""
    r.mark()
    r.size(max(34, max(x for x, _y, _n in spots) + 16), max(42, max(y for _x, y, _n in spots) + 16))     # not-address: the box and margin
    for site, x, y, w, h in (('local.pics.door_top', 0, 0, 4, 8), ('local.pics.door_left', 0, 8, 1, 32), ('local.pics.door_right', 24, 8, 1, 32)):
        r.read(1, S(site), w, h, x=x + 1, y=y + 1)
        r.read(2, S(site) + 0x60, w, h, x=x + 1, y=y + 1, invert=True)                                    # not-address: ink to mask
    r.map({1: BODY, 2: INSIDE, 3: BODY})
    for x, y, n in spots:
        bank, off = divmod(PAGE + figpaint.PAT * n, startpics.BANK)
        r.dest(PAT_PAGE // 2 + bank, off)
        r.cut([(x, y)])


def _dots(r):
    """The player's own dots, which the hooks sink and vanish in play, from the player's copy into the lists' page: each picture's ink
    as the game holds it, then its body, the mask's clear bits."""
    for k, (_name, a, w, h, _kind) in enumerate(p for p in pictures() if p[4] == 'player'):
        at = PLDOTS + 2 * w * h * k
        r.mark()
        r.copy(a, w * h, DESC_PAGE // 2, at)
        r.size(8 * w, h)
        r.read(1, stored_mask(a), w, h, invert=True)
        r.pack(1, DESC_PAGE // 2, at + w * h, w, h)


class _Pictures(startauto.Auto):
    """The finder's pictures (startauto.py), then the doorway and the player's dots by hand"""

    def __init__(self, at, door, plain):
        roles = RECOLOUR['roles']
        super().__init__(startauto.from_figures(at, roles['banks'], roles['at']), plain=plain, keep=GAME)
        self.door = door

    def worked(self, game, made):
        r = copy.deepcopy(super().worked(game, made))
        _door(r, self.door)
        _dots(r)
        if self.plain:                                  # the paint goes behind, as for the finder's pictures
            alone, wrote = startpics.Recipe(self.view, self.bank), {}
            _door(alone, self.door)
            maker, page = startpics.layout(alone, max({*game, *made}) + 1)
            startpics.run_page(startpics._pages({**game, **maker, **{b: bytes(startpics.BANK) for b in made}}), page, wrote)
            base = {**made, **self.plain()}
            for b in sorted(base):
                if bytes(made[b]) != bytes(base[b]):
                    startpics.changes(r, b, base[b], made[b], wrote)
        return r

    def line(self):
        return super().line() + ' (and by hand the doorway and the dots of the player)'


# ---- painting (docs/COLOURS.md, docs/ENGINE_CONTRACT.md) ---------------------------------------------------------------------

COLOURS = 'docs/profiles/the_curse_of_sherwood_colours.json'    # a painted colour map; none yet: the colours above
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            # the patterns start at the odd page PAT_PAGE; the doorway is drawn without an outline. The sunk and the vanishing player are
            # put together in play from their dots: a paint file does not reach those, the engine's outline option does.
            'roles': dict(banks=tuple(range(PAT_PAGE // 2, PAT_PAGE // 2 + 4)), at=PAGE, count=PATTERNS, body=BODY, inside=INSIDE,
                          outline=OUTLINE, bare={'door': 'the doorway is scenery-like and has no outline'}),
            'note': 'key = KIND:picture:line,byte of the picture\'s box (a line above, a dot to the left of it); eight values 1-15, 0 = the default'}
scenery_map = scenerypaint.ula_map


def map_key(k):
    parts = k.split(':')
    y, b = parts[-1].split(',')
    return ':'.join(parts[:-1]), int(y), int(b)


def colour_map():
    from . import coloursheet, recolour as rc
    p = rc.build_colours_path(COLOURS)
    p = p if os.path.isabs(p) else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), p)
    return {map_key(k) if isinstance(k, str) else k: v for k, v in coloursheet.load(p).items()}


def colour_identity(peek):
    """The colour map's keys and the game bytes they follow: every picture's dots."""
    d = hashlib.md5()
    for name, a, w, h, kind in keys_of(pictures()):
        ink, body = picture(peek, a, kind, w, h)
        d.update(name.encode() + ink.tobytes() + body.tobytes())
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'the_curse_of_sherwood-1: KIND:picture:line,byte', 'inputs': d.hexdigest(), 'geometry': None}


def _build_of(nex, cmap=None):
    from .recolour import banks
    have = banks(nex)
    ram = bytearray(have[5] + have[2] + have[0])
    p = Patch(cmap=cmap)
    if HOOK_PAGE // 2 in have and not have[HOOK_PAGE // 2][p.syms['v_outval']]:
        p = Patch(cmap=cmap, outline=False)         # the build of the option `No figure outlines`
    if have.get(ALT_PAGE // 2, b'')[:PAGE] != p.page or HOOK_PAGE // 2 not in have or ram[STUBS - RAM:STUBS - RAM + len(p.stubs)] != p.stubs:
        raise ValueError('not a Curse of Sherwood sprite build of this version')
    for a, old, new in p.sites:
        ram[a - RAM:a - RAM + len(new)] = old
    p.set_art(ram)
    return p


def recolour(nex, cmap):
    """This engine's sprite .nex + a colour map -> (new .nex, info): the patterns made again; anything else is refused."""
    from .recolour import splice
    p = _build_of(nex, {map_key(k) if isinstance(k, str) else k: v for k, v in cmap.items()})
    banks = sorted({q // 2 for q in p.pages if q >= DESC_PAGE})
    out, changed = splice(nex, {b: p.pages[2 * b] + p.pages[2 * b + 1] for b in banks})
    return out, {'banks changed': changed, 'map entries': len(cmap)}


def paint_figures(nex):
    """The pictures of a build as their patterns (figpaint)."""
    return _build_of(nex).art.at


def build(z80, out, name, say=print):
    """The plain build (Sinclair's ROM as its alt ROM) and the sprite build, with their boot checks. -> (ok, patch applied)"""
    import copy
    from . import z80tonex as zt
    from .nextboot import check
    good, cmap, patch = True, colour_map(), None
    for label, tail, patch in (('Plain', '', Plain(keep_printer_buffer=True)), ('Sprites', '_sprites', Patch(cmap=cmap))):
        path = os.path.join(out, name + tail + '.nex')
        conv = zt.convert(z80, path, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
        at = (conv[1], conv[1] + len(conv[2]))
        if tail and at[0] < STUBS + 128 and at[1] > STUBS:
            raise ValueError('the start-up tail lies over the hooks\' entries: %04X-%04X' % at)
        bad = check(path, z80, copy.deepcopy(patch), at) + check(path, z80, copy.deepcopy(patch), at, nexload=True) + true_start(path, z80)
        with open(path, 'rb') as f:
            md5 = hashlib.md5(f.read()).hexdigest()
        say('%-10s: %s  %s  tail %04X  boot %s' % (label, os.path.basename(path), md5, conv[1], 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
        good = good and not bad
    good = startpics.told(path, patch, say) and good
    bare = Patch(cmap=cmap, outline=False)          # the option `No figure outlines`: pattern data and one byte, the same code
    path = os.path.join(out, name + '_nooutline.nex')
    conv = zt.convert(z80, path, None, True, quiet=True, patch=bare, keep_printer_buffer=True)
    at = (conv[1], conv[1] + len(conv[2]))
    bad = check(path, z80, copy.deepcopy(bare), at) + check(path, z80, copy.deepcopy(bare), at, nexload=True) + true_start(path, z80)
    with open(path, 'rb') as f:
        md5 = hashlib.md5(f.read()).hexdigest()
    say('%-10s: %s  %s  boot %s' % (figoutline.MENU, os.path.basename(path), md5, 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    return startpics.told(path, bare, say) and good and not bad, patch


# ---- what the original draws, from its registers and graphics ------------------------------------------------------------------

_PIC = {}


def _by_address():
    if not _PIC:
        _PIC.update({a: (n, a, w, h, k) for n, a, w, h, k in keys_of(pictures())})
    return _PIC


def player_dots(get, rec_x, ink, body):
    """the player's 32 x 32 buffer as the two plots see it, sunk or vanishing: -> (ink, body)"""
    np = _np()
    I, B = np.zeros((32, 32), np.uint8), np.zeros((32, 32), bool)
    s = 4 * (rec_x & 1)
    I[:, s:s + 24], B[:, s:s + 24] = ink, body
    if rec_x >= 0x80:
        gone = [k for k, least in ((3, 0xBA), (2, 0xBC), (1, 0xBE)) if rec_x >= least]
    else:
        gone = [0] + ([1] if rec_x < 0x7E else [])
    for k in gone:
        I[:, 8 * k:8 * k + 8], B[:, 8 * k:8 * k + 8] = 0, False
    sink = get(SINK)
    if sink:
        B2 = np.zeros_like(B)
        B2[sink:] = B[:32 - sink]
        B = B2
    vanish = get(VANISH)
    if vanish == 0:
        k = 0 if not sink or sink == 31 else sink + 1
        if k:
            I2 = np.zeros_like(I)
            I2[k:] = I[:32 - k]
            I = I2
    elif vanish != 0xFF:
        v = vanish if vanish < 0x19 else (0x30 - vanish) & 255
        for band in (1, 2, 3, 4):
            r = ((v & 7) - 8 + 8 * band) % 32
            for _ in range(v // 3 + 1):
                I[r] = 0
                r = 0 if r >= 31 else r + 1
    return I, B | (I == 1)


def figure(pc, R, mem):
    """One draw of the original -> (kind, screen x, screen y, ink, body, palette block) or None for a picture the file has not"""
    np = _np()
    get = mem.__getitem__
    ix = R[8] << 8 | R[9]
    x, y, t = get(ix + 1), get(ix + 2), get(ix)
    sx, sy = (x - 128) * 4, (y & 0xFC) + 16

    def word(a):
        return get(a) | get(a + 1) << 8
    dead = get(ix + 8)
    if pc == REC_DOOR:
        ink, body = picture(get, S('local.pics.door_top'), 'door', 4, 40)
        return 'door', 112, 152, ink, body, 15
    if pc == REC_PLAYER:
        a, block = word(PIC_INK), 0
    elif pc == REC_CREATURE:
        a, block = word(PIC_INK), 14 if dead else t - 1
        if not dead and get(ix + 14) & 128:
            a = S('local.pics.creatures') + 0x180 * t + 0x60 * get(ix + 13) + MIRRORED
    elif pc == REC_SMALL:
        a, block, sy = word(PIC_INK), 14 if dead else 11, sy + 8
        if not dead and not get(ix + 14) & 128:
            a = S('local.pics.small') + 0x80 * (t - 16) + 32 * get(ix + 13) + MIRRORED
    elif pc == REC_ITEM:
        a, sx, sy, block = word(PIC_DRAWN), ((x >> 1) - 64) * 8, sy + 20, 12
    else:
        a, sx, sy, block = word(PIC_DRAWN) - 16, ((x >> 1) - 64) * 8, sy + 8, 13
    f = _by_address().get(a)
    if f is None:
        return None
    _n, _a, w, h, kind = f
    ink, body = picture(get, a, kind, w, h, raw=pc == REC_PLAYER)
    if pc == REC_PLAYER:
        sx = ((x >> 1) - 64) * 8
        ink, body = player_dots(get, x, ink, body)
        lines = get(ix + 12)
        if y < 32:
            ink, body, sy = ink[32 - lines:], body[32 - lines:], TOP
        else:
            ink, body = ink[:lines], body[:lines]
    elif pc == REC_CREATURE and x & 1:
        ink, body = ink[:get(ix + 12)], body[:get(ix + 12)]
    return kind, sx, sy, ink, body, block


def screen_box(area, dots, x, y):
    """dots that are not 0 into area (LINES x WIDE, the play area) at screen x, y, cut at its edges"""
    y -= TOP
    h, w = dots.shape
    y0, y1, x0, x1 = max(0, y), min(LINES, y + h), max(0, x), min(WIDE, x + w)
    if y0 < y1 and x0 < x1:
        p = dots[y0 - y:y1 - y, x0 - x:x1 - x]
        area[y0:y1, x0:x1][p != 0] = p[p != 0]


def screen_line(y):
    """the display file's address of screen line y"""
    return hwaddr.SCREEN + ((y & 0xC0) << 5) + ((y & 7) << 8) + ((y & 0x38) << 2)          # not-address: the line's bits


def buffer_dots(data):
    np = _np()
    return np.unpackbits(np.frombuffer(bytes(data), np.uint8).reshape(LINES, ROWS_BYTES), axis=1)


# ---- the Next as the hooks see it -----------------------------------------------------------------------------------------------

FAST = 6.75                     # 28 MHz over 3.5 with the memory's waits, the slower core's


class Next(hooklib.NextModel):
    """hooklib's Next with slots 0 and 1 and the sprites' palette."""

    def __init__(self, sim, patch, rom, **k):
        self.lib, self.rom = patch.pages, rom
        self.hook = bytearray(patch.pages[HOOK_PAGE])
        self.slots, self.colour, self.at = {0: 0xFF, 1: 0xFF}, [0] * 256, 0
        self.look, self.write_t = None, 0
        hooklib.NextModel.__init__(self, sim, **k)

    def slot_to(self, s, v):
        old, at, mem = self.slots[s], s * PAGE, self.sim.memory
        if old == v:
            return
        now = bytes(mem[at:at + PAGE])
        if old == HOOK_PAGE:
            self.hook[:] = now
        elif now != (self.rom[at:at + PAGE] if old == 0xFF else self.lib[old]):
            self.c['a page of the pictures or the ROM was written!'] += 1
        mem[at:at + PAGE] = self.rom[at:at + PAGE] if v == 0xFF else self.hook if v == HOOK_PAGE else self.lib[v]
        self.slots[s] = v

    def nextreg(self, reg, v):
        hooklib.NextModel.nextreg(self, reg, v)
        if reg == 0x15 and v & 1 and self.look is not None:     # not-address: NextReg: the write after a look is done
            self.write_t, self.look = max(self.write_t, self.now() - self.look), None
        if reg in (0x50, 0x51):                 # not-address: slots 0 and 1
            self.slot_to(reg - 0x50, v)         # not-address: NextReg number
        elif reg == 0x40:                       # not-address: NextReg number
            self.at = v
        elif reg == 0x41:                       # not-address: NextReg number
            if self.nr.get(0x43, 0) & 0x70 == 0x20:         # not-address: the sprites' first palette
                self.colour[self.at] = v
            self.at = self.at + 1 & 255

    def read_port(self, regs, port):
        if port == 0x253B and self.sel == 0x1F:          # not-address: a look at the raster in the copy
            self.look = self.now()
        return hooklib.NextModel.read_port(self, regs, port)

    def on(self):
        return bool(self.nr.get(0x15, 0) & 1)

    def sprites(self):
        """[(screen x, screen y, pattern half, first colour)] of those on show, later in front"""
        out = []
        if not self.on():
            return out
        for a in self.attrs:
            if a[3] & 0x80:
                if a[3] & 0x40 == 0 or a[4] & 0xBF != 0x80 or a[2] & 0x0E:
                    raise ValueError('a sprite of another kind: %s' % a)
                x = a[0] + 256 * (a[2] & 1)
                out.append(((x - 512 if x > 448 else x) - 32, a[1] - 32, (a[3] & 0x3F) * 2 + (a[4] >> 6 & 1), a[2] & 0xF0))
        return out

    def dots(self, half):
        np = _np()
        b = np.frombuffer(bytes(self.pattern[PAT * (half & 1) + 256 * (half >> 1):PAT * (half & 1) + 256 * (half >> 1) + PAT]), np.uint8).reshape(16, 8)
        return np.stack((b >> 4, b & 15), 2).reshape(16, 16)


def quick_run(mem, R, start, stop):
    """Plain Z80 code on SkoolKit's compiled simulator -> (memory, registers)"""
    from skoolkit import CSimulator
    s = CSimulator(bytearray(mem))
    for i in range(len(R)):
        s.registers[i] = R[i]
    s.run(start, stop)
    return s.memory, list(s.registers)


STACK_MAX = 96                  # not-address: bytes below the game's SP nothing lives in


class Checker:
    """Original and build from one state at every patched place, over any source of states: a recording or made-up ones."""

    def __init__(self, patch, speed=0, collect=0):
        from .build import rom48
        from .sk import _rw_simulator
        if patch.art is None:
            raise ValueError('the patch has no pictures yet: apply() it to the snapshot first')
        rom = bytes(rom48())
        self.patch, self.rom, self.speed = patch, rom, speed
        self.sim = _rw_simulator()(bytearray(0x10000), {}, config={'int_active': 0})       # not-address: 64K
        self.sim.memory[:RAM] = rom
        self.nx = Next(self.sim, patch, rom, speed=speed, fast=FAST)
        self.c, self.ex = collections.Counter(), collections.defaultdict(list)
        self.frame, self.states, self.kept, self.collect = 0, [], collections.Counter(), collect
        self.seen, self.own = spritecheck.Passes(), lookcheck.Own()
        self.clean, self.items, self.inject, self.hit, self.fresh = None, [], None, False, False
        self.sum_o, self.sum_b, self.pairs = 0, 0, []
        self.turn = None
        self.followed, self.overwritten = collections.Counter(), collections.Counter()
        self.start()

    def start(self):
        """The loader stub's set-up, as the Next runs it"""
        p, m, r = self.patch, self.sim.memory, self.sim.registers
        at = p.syms['SETUP_ORG']
        m[at:at + len(p.stub_extra)] = p.stub_extra
        sp, back = hwaddr.PRINTER_BUFFER + 64, hwaddr.PRINTER_BUFFER        # not-address: a stack for the set-up
        m[sp:sp + 2] = back.to_bytes(2, 'little')
        r[12], r[24] = sp, at
        while r[24] != back:
            self.sim.opcodes[m[r[24]]]()
        self.nx.set_speed(self.speed)

    def fail(self, k, info=()):
        self.c[k + '!'] += 1
        if len(self.ex[k]) < 5:
            self.ex[k].append((self.frame,) + tuple(info))

    def frame_end(self, sim):
        self.frame += 1

    def on_pc(self, pc, sim):
        if pc == START:
            self.clean, self.items, self.fresh = bytes(sim.memory[BUFFER:BUFFER_END]), [], True
            return
        self.step(pc, list(sim.registers), bytes(sim.memory[0:0x10000]))                       # not-address: 64K

    def built(self, mem):
        """the memory as the build's: its patches in"""
        m = bytearray(mem)
        for a, _old, new in self.patch.sites:
            m[a:a + len(new)] = new
        return m

    def patched(self, R, mem, stop):
        """-> error or None; the machine is left as the patched code leaves it."""
        sim, nx = self.sim, self.nx
        m, r, ops = sim.memory, sim.registers, sim.opcodes
        m[RAM:] = mem[RAM:]
        r[:] = R
        nx.t_last = R[25]
        low, n, self.hit, self.depth = R[12], 0, False, 0
        pay = self.patch.syms['neg_pay']
        y = self.patch.syms
        while n < 400000:                       # not-address: instruction budget
            p = r[24]
            if p == stop and nx.slots[0] == 0xFF:
                self.depth = R[12] - low
                return None
            if self.inject is not None and not self.hit and n >= self.inject and nx.slots[0] == HOOK_PAGE:     # an interrupt inside the hook
                r[12] = r[12] - 2 & 0xFFFF      # not-address: 16 bits
                m[r[12]], m[r[12] + 1] = p & 255, p >> 8
                r[24], r[15] = ISR_AT, r[15] & 0x80 | r[15] + 1 & 0x7F
                self.hit, n = True, n + 1
                self.c['interrupts inside a hook'] += nx.slots[0] == HOOK_PAGE
                continue
            if nx.slots[0] == HOOK_PAGE:
                op = m[p]
                if p == pay and self.inject is None:       # the wait, all turns at once
                    k = r[3] | r[2] << 8 or 0x10000                         # not-address: BC
                    r[25] += 26 * k - 5
                    r[15] = r[15] & 0x80 | r[15] + 4 * k & 0x7F
                    r[0], r[1], r[2], r[3], r[24] = 0, r[1] & 1 | 0x44, 0, 0, p + 5        # not-address: flags after OR 0
                    n += 1
                    continue
                if op == 0xED and m[p + 1] == 0xB0 and self.inject is None and (r[3] | r[2] << 8) > 1:     # LDIR
                    k = (r[3] | r[2] << 8) - 1
                    s, d = r[7] | r[6] << 8, r[5] | r[4] << 8
                    if s + k < 0x10000 and d + k < 0x10000 and d >= RAM and not s < d <= s + k:
                        m[d:d + k] = m[s:s + k]
                        for i, v in ((7, s + k), (5, d + k)):
                            r[i], r[i - 1] = v & 255, v >> 8 & 255
                        r[3], r[2] = 1, 0
                        r[25] += 21 * k
                        r[15] = r[15] & 0x80 | r[15] + 2 * k & 0x7F
                ops[op]()
            else:
                ops[m[p]]()
            n += 1
            if nx.slots[0] == 0xFF and r[12] < low:
                low = r[12]
        return 'the patched code did not come back'

    def account(self, name, t_orig, t_build):
        self.c['T original'] += t_orig
        self.c['T build'] += t_build
        self.sum_o += t_orig
        self.sum_b += t_build
        self.c['T of ' + name] += t_build
        self.c['T most ' + name] = max(self.c['T most ' + name], t_build)

    def step(self, pc, R, mem, speed=None):
        nx, c = self.nx, self.c
        if speed is not None:
            nx.set_speed(speed)
        if pc in PLOTS:
            if pc == PLOTS[3]:                  # this place is the arrow and thing loop's top: its later turns are the same plot
                before, self.turn = self.turn, (R[12], R[2])                  # not-address: B
                if before == (R[12], R[2] + 1):
                    return
            return self.plot_off(pc, R, mem)
        self.turn = None
        name = NAMES[pc]
        c[name] += 1
        if self.collect and self.kept[pc] < self.collect and (pc, mem[ROOM]) not in [(p, m[ROOM]) for p, _r, m in self.states]:
            self.kept[pc] += 1
            self.states.append((pc, list(R), mem))
        stop = pc + 3
        if pc == COPY:
            sp = R[12]
            stop = mem[sp] | mem[sp + 1] << 8
        nx.real, nx.t_last = nx.now(), R[25]
        t0, was = nx.real, nx.nr[7] & 3
        build = self.built(mem)
        if pc == COPY:
            if not self.fresh:                  # a copy with no figure pass before it (a new room): the buffer as it stands
                self.clean, self.items = mem[BUFFER:BUFFER_END], []
            self.fresh = False
            build[BUFFER:BUFFER_END] = self.clean
            origin = bytearray(mem)
            origin[BUFFER:BUFFER_END] = self.clean
        else:
            origin = mem
        err = self.patched(R, build, stop)
        spent = nx.now() - t0
        if err:
            return self.fail(err, (name,))
        m, r = self.sim.memory, list(self.sim.registers)
        if not self.hit:
            mo, ro = quick_run(origin, R, pc, stop)
        else:                                   # an interrupt came inside: the original takes the same interrupt at the site
            mi, ri = bytearray(origin), list(R)
            ri[12], ri[15] = ri[12] - 2, ri[15] & 0x80 | ri[15] + 1 & 0x7F
            mi[ri[12]:ri[12] + 2] = pc.to_bytes(2, 'little')
            mi, ri = quick_run(mi, ri, ISR_AT, pc)
            mo, ro = quick_run(mi, ri, pc, stop)
        self.account(name, ro[25] - R[25], round(spent))
        if nx.nr[7] & 3 != was:
            self.fail('speed not given back', (name, nx.nr[7]))
        if nx.slots != {0: 0xFF, 1: 0xFF}:
            self.fail('ROM not back', (name,))
        c['stack, most bytes'] = max(c['stack, most bytes'], self.depth)
        if self.depth > STACK_MAX:
            self.fail('too much stack', (name, self.depth))
        keys = [i for i in CMP if i not in ARROW_LEFT] if pc == REC_ARROW else CMP       # ALL registers but those named
        d = [(i, ro[i], r[i]) for i in keys if ro[i] != r[i]]
        if d:
            self.fail('registers differ', (name, d))
        a, b = bytearray(mo[RAM:]), bytearray(m[RAM:])
        for x, old, new in self.patch.sites:
            a[x - RAM:x - RAM + len(new)] = b[x - RAM:x - RAM + len(new)]
        lo, hi = R[12] - STACK_MAX - RAM, R[12] - RAM
        a[lo:hi] = b[lo:hi]
        if pc == REC_ARROW:                     # its plot is returned from: the buffer as it was
            if b[BUFFER - RAM:BUFFER_END - RAM] != bytearray(mem[BUFFER:BUFFER_END]):
                self.fail('the arrow is still plotted', (name,))
            a[BUFFER - RAM:BUFFER_END - RAM] = b[BUFFER - RAM:BUFFER_END - RAM]
        if a != b:
            where = [i for i in range(len(a)) if a[i] != b[i]]
            self.fail('memory differs', (name, len(where), ['%04X' % (i + RAM) for i in where[:6]], [(a[i], b[i]) for i in where[:3]], self.hit, self.inject))
        if REC_PLAYER == pc or pc in (REC_CREATURE, REC_SMALL, REC_ITEM, REC_DOOR, REC_ARROW):
            state = mem
            if pc == REC_ARROW:                 # the picture is set by the routine the hook calls
                state, _ = quick_run(mem, R, pc, stop)
                state = bytes(state)
            f = figure(pc, R, state)
            if f is None:
                self.fail('a picture the file does not list', (name,))
            else:
                self.items.append(f)
        elif pc == COPY:
            self.sprites(mem)
            self.items = []
        elif pc in (MSG_HIDE, CLR_A, CLR_B):
            if nx.on():
                self.fail('sprites on show on a text screen', (name,))
            if pc != MSG_HIDE:
                self.items = []
        elif pc == MSG_SHOW and not nx.on():
            self.fail('sprites not back after the message', (name,))
        for k, v in list(nx.c.items()):
            if v and k.endswith('!'):
                self.fail(k.rstrip('!'), (name, v))
                nx.c[k] = 0

    def plot_off(self, pc, R, mem):
        """A plot the build returns from: it writes only the buffer in the original, nothing in the build"""
        sp = R[12]
        ret = mem[sp] | mem[sp + 1] << 8
        self.c['plots'] += 1
        mo, ro = quick_run(mem, R, pc, ret)
        build = self.built(mem)
        mb, rb = quick_run(build, R, pc, ret)
        self.account('plots', ro[25] - R[25], rb[25] - R[25])
        if bytes(mb[BUFFER:BUFFER_END]) != bytes(build[BUFFER:BUFFER_END]):
            self.fail('a figure is still plotted', ('%04X' % pc,))
        a, b = bytearray(mem), bytearray(mo)
        for x in OPCODES:                       # the plot's own opcode stores: read by its skipped loop alone
            a[x] = b[x]
        lo = sp - STACK_MAX
        a[lo:sp], a[BUFFER:BUFFER_END] = b[lo:sp], b[BUFFER:BUFFER_END]
        if a[RAM:] != b[RAM:]:
            self.fail('a plot writes outside the buffer', ('%04X' % pc, ['%04X' % i for i in range(RAM, 0x10000) if a[i] != b[i]][:6], sp))  # not-address: 64K
        differ = [i for i in CMP if i != 15 and ro[i] != rb[i]]      # not-address: R, which no instruction of the game reads
        if any(i > 7 for i in differ):
            self.fail('registers differ after a plot', ('%04X' % pc, [REG[i] for i in differ]))
        elif differ:
            key = pc, ret
            self.followed[key] += 1
            if self.followed[key] <= 20 or not self.followed[key] % 97:      # not-address: a sample of the returns
                self.follow(pc, ret, (mo, ro), (mb, rb))

    def follow(self, pc, ret, original, build):
        """From a plot's return the original and the build run side by side until every register but R agrees again: the same
        instructions and the same memory writes on the way, so nothing read what differed; where each was overwritten is noted."""
        from skoolkit.simulator import Simulator
        sims = []
        for mem, regs in (original, build):
            m = bytearray(mem)
            sim = Simulator(m, config={'int_active': 0})
            for i in range(len(regs)):
                sim.registers[i] = regs[i]
            sim.registers[24] = ret
            sims.append(sim)
        a, b = sims
        differ = {i for i in CMP if i != 15 and a.registers[i] != b.registers[i]}       # not-address: R
        was = [bytes(s.memory[RAM:BUFFER]) for s in sims]
        top = a.registers[12]
        for _ in range(30000):              # not-address: instruction budget (a copy of the screen is under 6,000)
            p = a.registers[24]
            if p != b.registers[24]:
                return self.fail('the build takes another way after a plot', ('%04X' % pc, '%04X' % p))
            if p == RET_AT:
                break
            if p == COPY:                       # the copy: proven at its own return; here the game's own, in both
                b.memory[COPY:COPY + 3] = a.memory[COPY:COPY + 3]
            if p in PLOTS:                      # the next plot: the original's loop, the build's return; then side by side again
                for s in sims:
                    sp = s.registers[12]
                    back = s.memory[sp] | s.memory[sp + 1] << 8
                    for _k in range(20000):     # not-address: instruction budget
                        s.opcodes[s.memory[s.registers[24]]]()
                        if s.registers[24] == back and s.registers[12] == (sp + 2 & 0xFFFF):
                            break
                p = a.registers[24]
                differ |= {i for i in CMP if i != 15 and a.registers[i] != b.registers[i]}      # not-address: R
                continue
            for s in sims:
                s.opcodes[s.memory[s.registers[24]]]()
            for i in list(differ):
                if a.registers[i] == b.registers[i]:
                    differ.discard(i)
                    self.overwritten[(REG[i], p)] += 1
            if not differ:
                break
        dead = range(top - STACK_MAX, top)
        other = [k for k in range(hwaddr.ATTR + 0x300, BUFFER) if a.memory[k] != b.memory[k] and was[0][k - RAM] == was[1][k - RAM]     # not-address: behind the screen
                 and k not in dead and k not in OPCODES]
        if other:
            self.fail('the memory differs after a plot', ('%04X' % pc, ['%04X' % k for k in other[:5]]))
        self.c['plot returns followed'] += 1
        if differ and p == RET_AT:             # a made-up draw ends where no game code follows
            return
        if differ:
            self.fail('a register never overwritten after a plot', ('%04X' % pc, [REG[i] for i in differ]))

    def sprites(self, mem):
        """The sprite layer over the scenery alone against the original's buffer with its figures"""
        np, nx, c = _np(), self.nx, self.c
        clean, orig = buffer_dots(self.clean), buffer_dots(mem[BUFFER:BUFFER_END])
        cells = lambda a: a.reshape(LINES // 8, 8, ROWS_BYTES, 8).any((1, 3))         # which 8 x 8 cells of the play area hold a dot
        drawn = cells(orig != clean)                                                 # the original's figures, in the cells' colours
        screen = buffer_dots(bytes(b for y in range(TOP, TOP + LINES) for a in [screen_line(y)] for b in self.sim.memory[a:a + ROWS_BYTES]))
        c['visible cells checked'] += int(drawn.sum())
        c['visible cells held'] += int((cells(screen != clean) & drawn).sum())
        comp = clean.copy()
        have = np.zeros((LINES, WIDE), np.uint8)
        shown = nx.sprites()
        blocks = collections.Counter()
        for x, y, half, first in shown:
            d = nx.dots(half)
            role = np.where(d == BODY, 2, np.where((d == INSIDE) | (d > OUTLINE), 1, 0)).astype(np.uint8)        # 1 black, 2 lit
            screen_box(have, role, x, y)
            blocks[first >> 4] += 1
        comp[have == 2] = 1
        comp[have == 1] = 0
        want = np.zeros((LINES, WIDE), np.uint8)
        names, got, listed = [], [], set()
        for k, (kind, sx, sy, ink, body, block) in enumerate(self.items):
            role = np.where(body, np.where(ink == 1, 2, 1), np.where(ink == 1, 2, 0)).astype(np.uint8)
            screen_box(want, role, sx, sy)
            box = np.zeros((LINES, WIDE), np.uint8)
            screen_box(box, role, sx, sy)
            if box.any():
                names.append((kind, sx, sy, k))
                if blocks[block]:
                    got.append((kind, sx, sy, k))
                    listed.add(block)
        c['sprite dots compared'] += int((want != 0).sum())
        c['most sprites'] = max(c['most sprites'], len(shown))
        c['most figures'] = max(c['most figures'], len(names))
        lines = np.zeros(LINES, np.int32)
        for _x, y, _h, _f in shown:
            lines[max(0, y - TOP):max(0, y - TOP + 16)] += 1
        c['most sprites on a line'] = max(c['most sprites on a line'], int(lines.max()))
        self.seen.add(self.frame, names, got)
        c['sprite write after the look, most T'] = int(nx.write_t)
        if LATEST + int(nx.write_t // 224) + 1 >= TOP - 1:          # not-address: T a line; the line before the play area's
            self.fail('the sprites\' write can reach the play area', (int(nx.write_t),))
        if set(blocks) - listed - {first >> 4 for _x, _y, half, first in shown if not nx.dots(half).any()}:
            self.fail('a sprite in a colour no listed figure has', (sorted(set(blocks) - listed), mem[ROOM]))
        if (comp != orig).any():
            y, x = [int(v[0]) for v in np.nonzero(comp != orig)]
            self.fail('the figures are not the original\'s', (int((comp != orig).sum()), 'x %d y %d' % (x, y + TOP), mem[ROOM],
                                                            [(q[0], q[1], q[2]) for q in self.items][:4]))
        if c['copies'] % 4 == 1 and names:      # every fourth copy: the sprites' dots against the original's own
            body = lambda a: zip(*(v.tolist() for v in np.nonzero(a == 2)))
            self.own.add(self.frame, 'figures', body(have), body(want))
        if self.sum_o or self.sum_b:
            self.pairs.append((self.frame, self.sum_o, self.sum_b))
            self.sum_o = self.sum_b = 0

    def result(self):
        self.c['frames'] = self.frame
        return self.c, dict(self.ex)


PCS = tuple(a for a, _e, _n, _o in HOOKS) + PLOTS + (START,)


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the original -> (Counter, examples[, states]); failures end in '!'."""
    from . import rzx as RZ
    chk = Checker(patch, collect=collect)

    def frame_end(sim):
        chk.frame_end(sim)
        if progress and not chk.frame % 2000:       # not-address: frames between progress lines
            progress(chk.frame, chk.c)
    n, err = RZ.trace(rzx_path, PCS, chk.on_pc, stop=stop, on_frame_end=frame_end)
    chk.frame = n
    if err:
        chk.fail('replay stopped', (err,))
    verify.last = chk
    c, ex = chk.result()
    return (c, ex, chk.states) if collect else (c, ex)


def hook_times(checker):
    """The patched places' total 3.5 MHz T: (the original's, the build's)."""
    return checker.c['T original'], checker.c['T build']


def pace_figures(pairs, stamps):
    """[(frame, T original, T build)] of the passes and the frames each pass ended at -> text: the pass's time original / build"""
    ratio = []
    for (f0, _o, _b), (f1, o, b) in zip(pairs, pairs[1:]):
        t = (f1 - f0) * 69888                   # not-address: T of a frame
        if 0 < f1 - f0 < 50 and t > o - b:
            ratio.append((t / (t - o + b), f1))
    if not ratio:
        return 'pace: not measured'
    v = sorted(r for r, _f in ratio)
    total = sum(o for _f, o, _b in pairs), sum(b for _f, _o, b in pairs)
    span = (pairs[-1][0] - pairs[0][0]) * 69888         # not-address: T of a frame
    k = max(1, len(pairs) // 3)
    thirds = []
    for part in (pairs[:k], pairs[k:2 * k], pairs[2 * k:]):
        s = (part[-1][0] - part[0][0]) * 69888          # not-address: T of a frame
        thirds.append(s / (s - sum(o for _f, o, _b in part) + sum(b for _f, _o, b in part)) if s else 0)
    return ('pace over %d passes: original/build pass time whole %.4f, thirds %s, median %.3f, lowest %.3f, 1%% %.3f, highest %.3f; '
            'freed less spent %d T a pass') % (len(ratio), span / (span - total[0] + total[1]), ' '.join('%.4f' % t for t in thirds),
                                              v[len(v) // 2], v[0], v[len(v) // 100], v[-1], (total[0] - total[1]) // len(pairs))


# ---- made-up runs and broken builds ------------------------------------------------------------------------------------------

UNIT_EX = {}


def walk(chk, mem, pc, stop, regs=None, limit=300000):
    """The original from pc to stop with every patched place on the way checked -> its memory afterwards"""
    from skoolkit.simulator import Simulator
    m = bytearray(mem)
    sim = Simulator(m, config={'int_active': 0})
    r = sim.registers
    for k, v in (regs or {}).items():
        r[k] = v
    r[24] = pc
    for _ in range(limit):
        p = r[24]
        if p == stop:
            return m, list(r)
        if p == START:
            chk.on_pc(p, sim)
        elif p in NAMES or p in PLOTS:
            chk.step(p, list(r), bytes(m))
        sim.opcodes[m[r[24]]]()
    raise ValueError('%04X: the original did not reach %04X' % (pc, stop))


def base_regs(ix=None):
    R = {i: 0x55 for i in range(8)}
    R[10], R[11] = hwaddr.SYSVARS >> 8, 0x3A            # not-address: IY as the ROM's interrupt needs it
    R[13] = 0
    R[15], R[25], R[26] = 0, 0, 1
    R[12] = hwaddr.PRINTER_BUFFER + 240                 # not-address: a stack
    if ix is not None:
        R[8], R[9] = ix >> 8, ix & 255
    return R


RET_AT = hwaddr.PRINTER_BUFFER + 8      # not-address: where a made-up call comes back to
OBJECT = S('local.object.slot')
SETUP_SET, DRAW = S('local.creature.set_up'), S('local.object.draw')


def call(chk, mem, addr, ix=None):
    R = base_regs(ix)
    m = bytearray(mem)
    m[R[12] - 2:R[12]] = RET_AT.to_bytes(2, 'little')
    R[12] -= 2
    return walk(chk, m, addr, RET_AT, R)[0]


def scene(chk, mem, figs, set_type=None, pokes=(), inject=None, speed=0):
    """A made-up pass: the scenery is the state's buffer, then the records `figs` drawn by the game's own object routine, then its copy"""
    m = bytearray(mem)
    for a, v in pokes:
        m[a] = v
    chk.inject = None
    if set_type is not None:
        m[S('local.creature.type')] = set_type
        m = _plain(m, SETUP_SET)
    chk.clean, chk.items, chk.fresh = bytes(m[BUFFER:BUFFER_END]), [], True
    chk.nx.set_speed(speed)
    chk.inject = inject
    for f in figs:
        rec = bytearray(20)                             # not-address: bytes of a record
        for k, v in f.items():
            rec[k] = v
        rec[9:11] = S('local.spare').to_bytes(2, 'little')
        rec[11] = rec[11] or 3
        rec[12] = rec[12] or 32
        m[OBJECT:OBJECT + 20] = rec
        m = call(chk, m, DRAW, OBJECT)
    m = call(chk, m, COPY)
    chk.inject = None
    return m


def _plain(mem, addr):
    R = base_regs()
    m = bytearray(mem)
    m[R[12] - 2:R[12]] = RET_AT.to_bytes(2, 'little')
    full = [0] * 29
    for k, v in R.items():
        full[k] = v
    full[12] -= 2
    return bytearray(quick_run(m, full, addr, RET_AT)[0])


def unit_cases(chk, mem):
    """-> the made-up figures: (figures, set type, pokes)"""
    P = dict(type=0, x=1, y=2, dead=8, width=11, lines=12, frame=13, side=14)
    VD, FR = S('local.player.direction'), S('local.player.frame')

    def rec(**k):
        return {P[n]: v for n, v in k.items()}
    # the player: every picture at every edge, sunk and vanishing
    for d in (0, 1):
        for f in range(4):
            # the game changes the room at x < 0x7E or >= 0xBD and at y < 9 or >= 0xA0: every edge a figure can stand at
            for x, y in ((0x90, 0x50), (0x91, 0x70), (0x7E, 0x44), (0x7F, 0x60), (0xB9, 0x60), (0xBD, 0x84), (0xA0, 0x0A), (0xA1, 0x1C),
                         (0x98, 0x90), (0x99, 0x9F)):
                yield [rec(type=1, x=x, y=y, width=4)], None, ((VD, d), (FR, f), (SINK, 0), (VANISH, 0), (GONE, 0))
    for dead in (1, 2, 5, 9, 12, 13, 14, 15, 16, 17):
        yield [rec(type=1, x=0x93, y=0x60, width=4, dead=dead)], None, ((SINK, 0), (VANISH, 0), (GONE, 0))
    for sink in (1, 2, 3, 7, 8, 15, 16, 24, 29, 30, 31):
        for x, y in ((0x90, 0x60), (0x9B, 0x98), (0x97, 0x10)):    # middle, bottom, top
            yield [rec(type=1, x=x, y=y, width=4)], None, ((VD, sink & 1), (FR, sink % 4), (SINK, sink), (VANISH, 0), (GONE, 0))
    for van in (1, 2, 3, 5, 8, 11, 16, 23, 24, 25, 32, 40, 47, 255):
        for x, y in ((0x94, 0x60), (0xB7, 0x9C)):
            yield [rec(type=1, x=x, y=y, width=4)], None, ((VD, van & 1), (FR, van % 4), (SINK, 0), (VANISH, van), (GONE, 0))
    yield [rec(type=1, x=0x93, y=0x60, width=4)], None, ((SINK, 5), (VANISH, 9), (GONE, 0))
    spot = ((0x80, 0x20), (0xB9, 0x90), (0x95, 0x54), (0xA2, 0x68))
    for t in range(2, 12):
        figs = [rec(type=t, x=spot[i][0], y=spot[i][1], frame=i, side=s, width=3 + (spot[i][0] & 1)) for i in range(4) for s in (0,)]
        yield figs, t, ()
        yield [f | {P['side']: 0x80} for f in figs], t, ()
        yield [rec(type=t, x=0x9A, y=0x60, dead=1, width=3)], t, ()
    for t in range(16, 20):
        figs = [rec(type=t, x=spot[i][0] + 2 * (i & 1), y=spot[i][1], frame=i, side=0x80, width=2 + (spot[i][0] & 1), lines=16) for i in range(4)]
        yield figs, t, ()
        yield [f | {P['side']: 0} for f in figs], t, ()
        yield [rec(type=t, x=0x9D, y=0x48, dead=1, width=2, lines=16)], t, ()
    yield [rec(type=0x40 + n, x=0x80 + 4 * n + (n & 1), y=0x30 + 8 * n, width=2, lines=12) for n in range(7)], None, ()
    yield [rec(type=0x40 + n, x=0x84 + 8 * (n - 7), y=0x34 + 8 * (n - 7), width=2, lines=12) for n in range(7, 13)], None, ()
    for side in (0, 0x80):
        yield [rec(type=0x80 + n, x=0x84 + 6 * n + (n & 1), y=0x28 + 12 * n, width=2, lines=8) | {4: side} for n in (0, 1, 2, 3, 4, 6, 7, 8)], None, ()     # the game has no arrow 5
    for room in (37, 40, 41, 42):
        yield [rec(type=0xFF, x=0x9C, y=0x78)], None, ((ROOM, room),)
    # as many figures as a list holds, then an empty pass: nothing may stay
    yield [rec(type=1, x=0x80 + 5 * i, y=0x30 + 9 * i, width=4) for i in range(11)], None, ((SINK, 0), (VANISH, 0), (GONE, 0))
    yield [], None, ()


def unit_tests(patch, states=(), enough=None):
    """Every picture at the edges, drawn by the game's own routines, sunk and vanishing; the text screens, game over, quit and the
    ending; interrupts inside the hooks. enough: stop at so many failures (a broken build)."""
    chk = Checker(patch)
    mem = None
    for pc, _R, m in states:
        if pc == COPY:
            mem = m
            break
    if mem is None:
        from .build import rom48
        mem = bytes(rom48()) + patch.ram

    def full():
        return enough and sum(v for k, v in chk.c.items() if k.endswith('!')) >= enough
    n = 0
    try:
        for figs, set_type, pokes in unit_cases(chk, mem):
            chk.frame = n
            scene(chk, mem, figs, set_type, pokes, speed=n % 4)
            n += 1
            if full():
                break
        for k in range(0, 1200, 37):                    # an interrupt at the first instruction of the hooks' page from the k-th on
            if full():
                break
            chk.frame = 100000 + k
            scene(chk, mem, [{0: 1, 1: 0x91, 2: 0x60, 11: 4}, {0: 0x42, 1: 0xA0, 2: 0x40, 11: 2, 12: 12}], None,
                  ((SINK, k % 9), (VANISH, 0), (GONE, 0)), inject=k)
        for pc, R, m in [s for s in states if s[0] != COPY]:
            chk.clean, chk.items, chk.fresh = bytes(m[BUFFER:BUFFER_END]), [], False
            chk.step(pc, R, m)
        chk.nx.hook[patch.syms['v_n']] = 0          # the records noted above never came to a copy
        for label, at, to, pokes in (('game over', S('local.path.game_over'), S('local.path.menu_cleared'), ()),
                                     ('quit', S('local.path.quit'), S('local.path.menu_cleared'), ()),
                                     ('ending', S('local.path.ending'), S('local.path.end_cleared'), ()),
                                     ('message', S('local.path.msg_start'), S('local.path.message_shown'), ())):
            if full():
                break
            scene(chk, mem, [{0: 1, 1: 0x91, 2: 0x60, 11: 4}], None, ((SINK, 0), (VANISH, 0), (GONE, 0)))
            if not chk.nx.on():
                chk.fail('no sprites before the screen', (label,))
            R = base_regs()
            m = bytearray(mem)
            m[R[12] - 2:R[12]] = RET_AT.to_bytes(2, 'little')
            m2, _r = walk(chk, m, at, to, R)
            if chk.nx.on():
                chk.fail('sprites on show on a text screen', (label,))
            chk.c['made-up text screens'] += 1
            if label == 'message':
                walk(chk, m2, S('local.path.message_over'), S('local.path.message_done'), R)
                if not chk.nx.on():
                    chk.fail('sprites not back after the message', (label,))
    except (IndexError, ValueError, KeyError) as e:
        chk.fail('the case could not run', (repr(e), n))
    if chk.seen.without:
        chk.fail('a figure without its sprite', (chk.seen.first,))
    UNIT_EX.clear()
    UNIT_EX.update(chk.ex)
    u = collections.Counter({k[:-1] + ' FAIL!': v for k, v in chk.c.items() if k.endswith('!')})
    u['unit cases'] = n
    u['unit copies'] = chk.c['copies']
    u['made-up text screens'] = chk.c['made-up text screens']
    u['interrupts inside a hook'] = chk.c['interrupts inside a hook']
    u['most sprites'] = chk.c['most sprites']
    u['sprite write, most T'] = chk.c['sprite write after the look, most T']
    return u


NOP = b'\0'
NEGATIVES = (('the player is not noted', dict(poke={'neg_player': NOP * 3})),
             ('creatures and things are not noted', dict(poke={'neg_rec': NOP * 3})),
             ('the arrows are not noted', dict(poke={'neg_arrow': NOP * 3})),
             ('the doorway is not noted', dict(poke={'neg_door': NOP * 3})),
             ('sprites stay on the message screen', dict(poke={'neg_msg': NOP * 4})),
             ('sprites stay on a cleared screen', dict(poke={'neg_clr': NOP * 4})),
             ('the ending\'s clear is left as the game\'s', dict(unhook=(CLR_B,))),
             ('sprites of the pass before stay', dict(poke={'neg_off': NOP * 8})),
             ('patterns go into the half on show', dict(poke={'neg_bank': NOP * 3})),
             ('the sunk and vanishing player is not put together', dict(poke={'neg_mode': NOP * 3})),
             ('the vanishing lines stay', dict(poke={'neg_van': NOP * 3})),
             ('the outline of the player put together is drawn in the drawing\'s entry', dict(poke={'v_outval': b'\x01'})),
             ('the player is still plotted', dict(unhook=(PLOTS[0],))),
             ('the arrows and things are still plotted', dict(unhook=(PLOTS[3],))),
             ('a hook loses IX', dict(poke={'neg_ix': b'\xdd\x21\x00\x00'})))


def applied(patch, z80):
    from . import z80tonex as zt
    patch.apply(zt.Z80Snapshot(z80))
    return patch


def negative_patches(z80):
    return [(n, applied(Patch(**k), z80)) for n, k in NEGATIVES]


VIS_METHOD = 'every copy: the screen and colour cells of the build against the original copying the scenery alone'


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (the screen gets the bare scenery; every figure as ready-made sprites)' % GAME)
    ok, patch = build(z80, out, name, say)
    say('Pictures  : %d in %d patterns' % (patch.art.count, len(patch.art.patterns)))
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex', 'colours': {},
                   'toggles': figoutline.toggle(name + '_nooutline.nex'), 'other': []}, f, indent=1)
    quick = getattr(a, 'quick', None)
    for i, r in enumerate(list(a.rzx or [])):
        c, ex, states = verify(patch, r, stop=quick, collect=1)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['copies'] or not c['player draws'] or not c['creature draws']:
            fails['nothing checked'] = 1
        text = spritecheck.report(runchecks.RUN, verify.last.seen, declared='')
        if verify.last.seen.without or not verify.last.seen.figures:
            fails['figures without a sprite'] = verify.last.seen.without
        looks = lookcheck.own(runchecks.RUN, verify.last.own)
        visiblecheck.report(runchecks.RUN, VIS_METHOD, c['visible cells checked'], c['visible cells held'], c['visible cells checked'])
        if verify.last.own.wrong or not verify.last.own.figures:
            fails['a figure is not drawn as the original draws it'] = 1
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('!')})
        say('Unit      : %d cases, %d text screens, every picture -> %s' % (u['unit cases'], u['made-up text screens'],
                                                                           'PASS' if not any(k.endswith('!') for k in u) else 'FAIL %s' % dict(u)))
        say('Verify    : %s  %d frames; %s; %d sprite dots; most sprites %d, on a line %d; %s -> %s' % (
            os.path.basename(str(r)), c['frames'], ', '.join('%d %s' % (c[k], k) for k in dict.fromkeys(NAMES.values()) if c[k]),
            c['sprite dots compared'], c['most sprites'], c['most sprites on a line'], text, 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        say('            ' + pace_figures(verify.last.pairs, None))
        say('            ' + looks)
        say('            sprites written from line %d at the latest; the write takes at most %d T (%.1f lines) after the look' % (
            LATEST, c['sprite write after the look, most T'], c['sprite write after the look, most T'] / 224))
        for k, v in list(ex.items()) + list(UNIT_EX.items()):
            say('            %s: %s' % (k, str(v)[:300]))
        if not i:
            outcomes = {}
            for n, p in negative_patches(z80):
                bad = sorted(k for k in unit_tests(p, states, enough=3) if k.endswith('!'))
                outcomes[n] = bool(bad)
                say('Negative  : %s -> %s' % (n, 'caught (%s)' % bad[0][:-6] if bad else 'MISSED'))
            runchecks.negatives(runchecks.RUN, outcomes)
            say('Negative  : %d of %d caught' % (sum(outcomes.values()), len(outcomes)))
            ok = ok and all(outcomes.values())
        ok = ok and not fails
    if not a.rzx:
        say('Verify    : no recording: build only (a rebuild; the verify recipe replays the recording)')
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
