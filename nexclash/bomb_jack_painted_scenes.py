"""Bomb Jack with "Painted scenery", what no recording shows (bomb_jack_painted_check has the machine, the look and the comparison):
- both players to the end, name entry, high scores, every control chosen in the menu, one player's GAME OVER, the bonus pages: the original and the
  build side by side on the same keys and the same changes to the game's memory, interrupts at random places inside the menu's hooks;
- packs with one wrong byte, no pack, another game's: what the pack cannot give is the game's own again, the rest is painted, the file is closed;
- "Enhanced colours", the painted figures without a pack;
- "Atari ST music" beside the painting and beside the clash fix alone, with bomb_jack_music_check's account of the tunes;
- broken builds, a fault each: every one must be seen.

    python -m nexclash.bomb_jack_painted_scenes FOLDER-OF-RECORDINGS [NAME ...]    with $NEXCLASH_PAINTINGS; bomb_jack.z80 is in the folder
"""
import os
import random
import struct
import sys

from . import bomb_jack as bj
from . import bomb_jack_music as mu
from . import bomb_jack_music_check as mc
from . import bomb_jack_painted as pp
from . import bomb_jack_painted_check as ck

ROWS = ('^ZXCV', 'ASDFG', 'QWERT', '12345', '09876', 'POIUY', '\rLKJH', ' $MNB')


class Scene:
    """The two games on keys and changes instead of a recording"""

    def __init__(self, folder, z80, paint, pack, patch, start=None, seed=1, irq=False, cache=None, **look):
        from skoolkit.snapshot import Snapshot
        from .machine import Machine
        if start:                                    # (recording, frame)
            ram, regs = ck.at_frame(os.path.join(folder, start[0]), start[1], cache)
        else:
            snap = Snapshot.get(z80)
            ram, regs = bytes(snap.ram(-1)), list(Machine(snap).sim.registers)
        self.down, self.rnd, self.start = '', random.Random(seed), start and (os.path.join(folder, start[0]), start[1])
        self.r = ck.Run(patch, ram, {ck.PATH: pack} if pack is not None else {}, paint, self.port, random.Random(seed + 1) if irq else None, **look)
        self.r.o.registers[:] = regs
        self.r.p.registers[:] = regs
        self.m = self.r.o.memory

    def port(self, port):
        if port & 1:
            return 0 if port & 0xE0 == 0 else 0xFF
        v = 0xBF
        for k, row in enumerate(ROWS):
            if not port >> 8 & 1 << k:
                for c in self.down:
                    if c in row:
                        v &= ~(1 << row.index(c))
        return v

    def run(self, n=1, until=None, keys=''):
        """n frames, or until a step of the original has come (at most n)"""
        self.down, had = keys, self.r.c['step %04X' % until] if until else 0
        for _ in range(n):
            try:
                self.r.frame(fetch=self.rnd.randrange(9000, 14000))
            except (RuntimeError, IndexError, ValueError) as e:
                self.r.first = True                  # nothing can follow
                self.r.fail('stopped', str(e))
            self.r.interrupt()
            if until and self.r.c['step %04X' % until] > had:
                return True
        self.down = ''
        return until is None

    def follow(self, until, n=60):
        """The recording's own frames, until a step of the original"""
        r = self.r
        _snap, rec = bj.recording(self.start[0])
        keys, r.keys, r.data = r.keys, None, rec.data
        had = r.c['step %04X' % until]
        for fr in [fr for fr in rec.frames if fr.fetch_counter][self.start[1] + self.r.n:][:n]:
            r.feed[:] = [fr.start, fr.start]
            r.frame(fetch=fr.fetch_counter)
            r.interrupt()
            if r.c['step %04X' % until] > had:
                break
        else:
            r.fail('the scene does not come to %04X' % until)
        r.keys = keys

    def need(self, until, n=600, keys=''):
        if not self.run(n, until, keys):
            self.r.fail('the scene does not come to %04X' % until)

    def poke(self, **bytes_):
        for a, v in bytes_.items():
            for mem in (self.r.o.memory, self.r.p.memory):
                mem[int(a[1:], 16)] = v

    def score(self, at, hexdigits):
        for k, v in enumerate(bytes.fromhex(hexdigits)):
            self.poke(**{'x%04X' % (at + k): v})


def menu(new):
    """Every control chosen, the high scores and the menu again"""
    s = new(irq=True)
    s.run(20)
    for k in 'TZPKT':
        s.run(5, keys=k)
        s.run(16)
    s.need(0xE94C, 700)
    s.run(60)
    s.need(0xE927, 700)
    s.run(20)
    return s.r


def two(new, seed=5):
    """Two players: a change of turn, one's GAME OVER, both names, the high scores"""
    s = new(irq=True, seed=seed)
    s.run(10)
    s.need(0xC362, 300, '2')
    s.run(30)
    s.poke(xF81B=1)
    s.need(0xEDAF, 200)
    s.need(0xC362, 200)
    s.run(20)
    s.score(0xFF6B, '00099999')
    s.poke(xF81B=1, xFF73=0)                         # the second one's last life
    s.need(0xC48C, 200)
    s.need(0xC362, 300)
    s.run(20)
    s.score(0xFF6B, '00123456')
    s.poke(xF81B=1, xFF73=0)
    s.need(0xE80B, 500)
    s.run(20)
    for name in ('Q^&', 'Z'):
        for k in name:
            s.run(5, keys=k)
            s.run(12)
        s.run(30)
        s.run(5, keys='\r')
        s.run(45)
    s.run(60)
    return s.r


def one(new):
    """One player, the last life, a score too low for the list"""
    s = new(seed=9)
    s.run(10)
    s.need(0xC362, 300, '1')
    s.run(15)
    s.score(0xFF6B, '00000100')
    s.poke(xF81B=1, xFF73=0)
    s.need(0xC457, 200)
    s.run(20)
    s.need(0xE927, 400)
    s.run(30)
    return s.r


def bonus(new, bombs, at):
    """The level's last bomb with so many lit ones taken"""
    s = new(start=at, seed=bombs)
    s.poke(xFF7C=1, xFF7B=bombs - 1)
    s.follow(0xECFC)
    s.run(60)
    s.need(0xC362, 400)
    s.run(10)
    return s.r


def places(new, n=5, **k):
    """A level after the other from the first on, each a place: n of them; the last with its GAME OVER"""
    s = new(seed=n, **k)
    s.run(10)
    s.need(0xC362, 300, '1')
    for k in range(n - 1):
        s.run(12)
        s.poke(xF80D=2, xFF73=5 if k else 1)          # and more lives than the panel shows
        s.need(0xC362, 200)
    s.run(12)
    s.poke(xF81B=1, xFF73=0)
    s.need(0xC457, 200)
    s.run(3)
    return s.r


def over(new):
    """One player's GAME OVER, the menu behind it until its tune has gone round"""
    s = new(seed=4, irq=True)
    s.run(10)
    s.need(0xC362, 300, '1')
    s.run(15)
    s.poke(xF81B=1, xFF73=0)
    s.need(0xE927, 600)
    s.run(620)
    return s.r


def held(new):
    """In play and in the menu: G, H, both, a frame without, both again"""
    s = new(seed=6)
    s.run(10)
    for k in (('G', 6), ('GH', 9), ('H', 4), ('GH', 2)):
        s.run(k[1], keys=k[0])
    s.need(0xC362, 300, '1')
    s.run(40)
    for k in (('G', 6), ('GH', 30), ('', 1), ('GH', 5), ('H', 6)):
        s.run(k[1], keys=k[0])
    s.run(40)
    if s.r.tune and s.r.tune.c['frames with G and H down'] < 30:
        s.r.fail('the keys were not down')
    return s.r


# recordings' frames just before the bomb that a bonus needs, and before a lit bomb with its label
BONUS = {20: ('bj_lvl02.rzx', 1331), 21: ('bj_lvl02.rzx', 1348), 22: ('bj_lvl02.rzx', 1369), 23: ('bj_lvl02.rzx', 1400)}


# ---- packs that cannot be read, or not all of them -------------------------------------------------------------------------------

def wrong(pack, kind, number, rnd):
    """The pack with one bit of one entry wrong"""
    from . import nxb
    off, length, _crc = nxb.find(pack, nxb.key(kind, number))
    b = bytearray(pack)
    b[off + rnd.randrange(length)] ^= 1 << rnd.randrange(8)
    return bytes(b)


def without(pack, kind, number):
    from . import nxb
    e = {k: pack[o:o + n] for k, o, n, _c in nxb.table(pack) if k != nxb.key(kind, number)}
    return nxb.build(pp.SYSTEM, pp.GAME_ID, pp.FITS, pp.CODEC, e, [])[0]


def dotted(b):
    """The pack with one dot of the opening picture in another colour"""
    from . import nxb, nxc, nxcout
    nxc.ZX0_DIR = nxcout.zx0_dir()
    e, k = {q: b.pack[o:o + n] for q, o, n, _c in nxb.table(b.pack)}, nxb.key(4, 0)
    col, px = pp.opening(b.paint)
    px, at = bytearray(px), 256 * 191 + 255
    px[at] = next(v for v in range(len(col)) if col[v] != col[px[at]])
    s = [nxc.zx0(bytes(px[n:n + pp.PAGE])) for n in range(0, 6 * pp.PAGE, pp.PAGE)]
    e[k] = e[k][:512] + struct.pack('<6H', *map(len, s)) + b''.join(s)
    return nxb.build(pp.SYSTEM, pp.GAME_ID, pp.FITS, pp.CODEC, e, [])[0]


def refused(pack):
    """name: a file that the reader must refuse as a whole (None: no file)"""
    from . import nxb
    from .nxb import HEADER
    flip = lambda at: pack[:at] + bytes((pack[at] ^ 0x10,)) + pack[at + 1:]
    e = {k: pack[o:o + n] for k, o, n, _c in nxb.table(pack)}
    other = nxb.build(pp.SYSTEM, 'pang-1990', pp.FITS, pp.CODEC, e, [])[0]
    build = nxb.build(pp.SYSTEM, pp.GAME_ID, 'bombjack.places.2', pp.CODEC, e, [])[0]
    codec = nxb.build(pp.SYSTEM, pp.GAME_ID, pp.FITS, 'nxc.bomb-jack-painted-zx0@2', e, [])[0]
    return {'no file': None, 'an empty file': b'', 'a header byte wrong': flip(40), 'a table byte wrong': flip(HEADER + 5), 'cut short': pack[:HEADER + 100],
            'another game\'s': other, 'another build\'s': build, 'another codec\'s': codec, 'the parts wrong': wrong(pack, 2, 0, random.Random(2))}


def state(r, full=True):
    """What the build without the painting has at a frame's end: its sprites, their patterns and colours, the game's own screen"""
    nx, on = r.nx, r.nx.nr[0x15] & 1
    first = 0 if full else bj.SLOT_B                 # with a painted place the platforms are in the picture
    show = tuple(tuple(a) for a in nx.attr[first:] if on and a[3] & 0x80)
    return on, show, bytes(nx.pattern), tuple(nx.pal[2]), bytes(r.o.memory[0x4000:0x5B00] if full is None else r.p.memory[0x4000:0x5B00])


# ---- broken builds ---------------------------------------------------------------------------------------------------------------
# name: (file of the assembler's text, old, new), the scene that must see it
FAULTS = {
    'the window is not made black': ('paint', '        ld b,NLIT\n        call .b', '        ld b,1\n        call .b', 'one'),
    'black takes the lit name too': ('paint', '        ld b,NLIT\n        call .b', '        ld b,NLIT+8\n        call .b', 'two'),
    'a page of the game is not given back': ('paint', '        nextreg 0x56,GS6\n        SLOW\n        pop bc\n.out', '        SLOW\n        pop bc\n.out', 'one'),
    'the speed is not given back': ('paint', '        nextreg 0x54,GS4\n        nextreg 0x55,GS5\n        SLOW\n        pop hl\n        pop de\n        pop bc\n.no:    pop af\n        ld ix',
                                    '        nextreg 0x54,GS4\n        nextreg 0x55,GS5\n        pop hl\n        pop de\n        pop bc\n.no:    pop af\n        ld ix', 'one'),
    'a fixed speed is given back': ('paint', '        ld a,(V_SPD)\n        nextreg 0x07,a', '        nextreg 0x07,0', 'one'),
    'the speed found is not kept': ('paint', '        ld (V_SPD),a\n', '', 'one'),
    'a digit one too high': ('paint', '        sub 16\n        cp 10', '        sub 15\n        cp 10', 'two'),
    'no third life': ('paint', '        ld a,3\n.few', '        ld a,2\n.few', 'places'),
    'the lives of the other player': ('paint', '.p1:    ld b,16', '        inc h\n.p1:    ld b,16', 'one'),
    'the wrong name lit': ('paint', '        cp 2\n        jr nz,.b', '        cp 1\n        jr nz,.b', 'one'),
    'a name a dot to the right': ('paint', '        ld e,209', '        ld e,210', 'one'),
    'a platform a dot lower': ('paint', '        ld a,(62165)\n        ld c,a', '        ld a,(62165)\n        inc a\n        ld c,a', 'one'),
    'another platform tile': ('paint', '        ld d,a\n        ld e,48', '        xor 1\n        ld d,a\n        ld e,48', 'one'),
    'PLAYER n START! stays': ('paint', 'p_go:   push af\n        ld a,(V_SAVED)', 'p_go:   push af\n        xor a', 'one'),
    'a line less is kept under PLAYER n START!': ('paint', '        ld de,0x9000+72\n        ld hl,0xA000+A_SAVE\n        ld a,16', '        ld de,0x9000+72\n        ld hl,0xA000+A_SAVE\n        ld a,15', 'one'),
    'the plate a line higher': ('paint', '        ld a,72 ', '        ld a,71 ', 'one'),
    'the plate for one of two players at another place': ('paint', '        ld a,92 ', '        ld a,72 ', 'two'),
    'the level\'s start changes a register': ('paint', '        pop hl\n        pop bc\n.no:    pop af\n        GOTO e_go', '        pop bc\n        pop hl\n.no:    pop af\n        GOTO e_go', 'one'),
    'the cycle of colours changes a register': ('paint', '        pop hl\n        pop bc\n.out:   pop af', '        pop bc\n        pop hl\n.out:   pop af', 'menu'),
    'the plate changes a register': ('paint', 'plate:  push bc\n        push de', 'plate:  push bc\n        push bc', 'one'),
    'the game\'s text over the plate': ('paint', '        ld (V_MUTE),a', '        nop', 'one'),
    'a letter a line lower': ('paint', '        add a,a\n        or 0x80', '        add a,a\n        or 0x81', 'one'),
    'a letter is not wiped': ('paint', '        call block8\n        pop bc', '        pop bc', 'two'),
    'small letters lost': ('paint', '        cp 96\n        jr c,.known', '        cp 64\n        jr c,.known', 'one'),
    'the chosen control not marked': ('paint', '        add a,17', '        add a,18', 'menu'),
    'the headline of the scores blue': ('paint', '        cp 11', '        cp 9', 'menu'),
    'the cursor does not blink': ('paint', '        bit 2,a', '        bit 7,a', 'two'),
    'the shine goes too fast': ('paint', 'SHINE   EQU 4 ', 'SHINE   EQU 3 ', 'menu'),
    'a shade left out': ('paint', 'NSHINE  EQU 5 ', 'NSHINE  EQU 4 ', 'menu'),
    'the first label for all': ('paint', '.have:  ld a,c', '.have:  xor a', 'label2'),
    'a label\'s right half a dot off': ('paint', '        add a,16\n        ld l,a\n        call xy\n        jr .x', '        add a,17\n        ld l,a\n        call xy\n        jr .x', 'label2'),
    'a label stays': ('paint', '        nextreg 0x34,a\n        nextreg 0x38,0\n        sub LABHALF', '        nextreg 0x34,a\n        sub LABHALF', 'label2'),
    'an interrupt while the pages are read': ('paint', '        di\n        push bc', '        nop\n        push bc', 'names'),
    'the interrupts stay off': ('paint', '        ei\n', '        nop\n', 'one'),
    'the hooks\' page not back after an interrupt': ('hooks', '        call 0x0038\n        nextreg 0x50,PAINTPG', '        call 0x0038', 'menu'),
    'an interrupt goes to the hooks\' page': ('hooks', 'o_irq:  nextreg 0x50,255', 'o_irq:  nop', 'menu'),
    'the speed stays high after the scenery': ('hooks', '        ld a,h\n        nextreg 0x07,a\n        pop af', '        ld a,h\n        pop af', 'one'),
    'the window a column short': ('pack', '        ld bc,208 ', '        ld bc,207 ', 'one'),
    'the platforms\' colours one off': ('pack', '        nextreg 0x40,NTILE', '        nextreg 0x40,NTILE+1', 'one'),
    'the wrong page': ('pack', '        add a,NPLACES\n.n:', '        add a,NPLACES+1\n.n:', 'one'),
    'the first place shown again': ('pack', '        jr z,show\n        ld (hl),255', '        jr z,show\n        cp 1\n        jr z,show\n        ld (hl),255', 'places'),
    'the figures stay out of a level\'s start': ('pack', '        nextreg 0x15,0x01 ', '        nextreg 0x15,0x00 ', 'one'),
    'the pack stays open': ('pack', '        jp nxb_open.close', '        ret', 'one'),
    'the see-through colour another': ('pack', '        nextreg 0x14,KEYCOL', '        nextreg 0x14,0x25', 'one'),
    'Layer 2 cut off': ('pack', '        nextreg 0x18,191', '        nextreg 0x18,190', 'one'),
    'Layer 2 off': ('pack', '        ld a,2\n        out (c),a', '        ld a,0\n        out (c),a', 'one'),
    'a bad place not see-through': ('pack', 'bare:   ld a,CLEAR', 'bare:   xor a', 'bad place'),
    'a bad place taken as painted': ('pack', '        xor a\n        ld (V_WIN),a\n        ld (V_SAVED),a\n        jr on', '        ld a,1\n        ld (V_WIN),a\n        ld (V_SAVED),a\n        jr on', 'bad place'),
    'the platforms\' sprites in the figures\' colours': ('pack', 'TILESET EQU 10 ', 'TILESET EQU 0 ', 'bad place'),
    'bad figures taken': ('pack', '        ld de,F_DATA+2\n        call nxb_load\n        ret c', '        ld de,F_DATA+2\n        call nxb_load', 'bad figures'),
    'a bad opening picture taken': ('pack', '        ld de,O_DATA+6\n        call nxb_load\n        ret c', '        ld de,O_DATA+6\n        call nxb_load', 'bad opening'),
    'the opening picture stays': ('paint', '        call nz,shut', '        nop', 'one'),
    'the opening picture in the game\'s palette': ('pack', '        nextreg 0x43,0x54', '        nextreg 0x43,0x50', 'one'),
    'the opening picture\'s colours one off': ('pack', '        ld hl,0xA000            ; not-address: slot 5\n        ld b,0\n        call pairs\n        call regs',
                                              '        ld hl,0xA002            ; not-address: slot 5\n        ld b,0\n        call pairs\n        call regs', 'one'),
    'other pages for the opening picture': ('pack', '        nextreg 0x12,LPLACE/2', '        nextreg 0x12,LSHOW/2', 'one'),
    'the start-up spoils the opening picture\'s colours': ('pack', '        nextreg 0x43,0x14', '        nextreg 0x43,0x10', 'one'),
    'the start-up spoils the opening picture': ('pack', '        ld a,NXB_BUF+FPAGE\n        ld b,2', '        ld a,LPLACE\n        ld b,2', 'one'),
    'a colour cell of the game\'s own opening picture is lost': ('pack', '        ld bc,768 ', '        ld bc,767 ', 'one'),
    'the game\'s own menu before the painted one': ('paint', '        ld a,2\n        out (c),a\n        pop bc', '        xor a\n        out (c),a\n        pop bc', 'one'),
    'the first clear\'s window is see-through': ('pack', '        xor a                   ; behind', '        ld a,CLEAR              ; behind', 'one'),
    'a bad place taken': ('pack', '        ld de,C_DATA+6\n        call nxb_load\n        ret c', '        ld de,C_DATA+6\n        call nxb_load', 'bad place'),
}
# a dot of a painting other than the one the look has: (what of the pack, page or stream, byte), the scene
DOTS = {'a dot of the first place': ((0, 0), 'one'), 'a dot of the menu': ((1, 0), 'one'), 'a dot of the high scores': ((1, 1), 'menu'),
        'a dot of the page for the name': ((1, 2), 'two'), 'a dot of the bonus page': ((1, 3), 'bonus')}


# the same for "Atari ST music"
MUSIC_FAULTS = {
    'the next place\'s tune': ('        dec a\n        cp 5', '        nop\n        cp 5', 'places'),
    'GAME OVER\'s tune goes on in the menu': ('        cp (hl)\n        ret nz\n        ld a,(m_own) ', '        cp (hl)\n        ret\n        ld a,(m_own) ', 'over'),
    'the menu cuts GAME OVER\'s tune short': ('        inc hl\n        cp (hl)\n        jr z,.on', '        inc hl\n        cp (hl)\n        nop', 'over'),
    'a tune sounds on over the next level\'s drawing': ('w_quit: call silent', 'w_quit: nop', 'places'),
    'the menu\'s tune sounds on over the first level\'s drawing': ('w_new:  call silent', 'w_new:  nop', 'one'),
    'G and H are not looked at': ('        jr z,mute', '        nop', 'held'),
    'G alone silences it': ('        bit 4,a\n        jr nz,.play\n        ld b,0xFD', '        bit 4,a\n        ld b,0xFD', 'held'),
    'the speed is not given back': ('        nextreg 0x07,a\n        pop de', '        pop de', 'one'),
    'the chosen NextReg is lost': ('        out (c),a\n        ld a,(m_spd)', '        ld a,(m_spd)', 'one'),
    'the tune\'s page stays': ('        MACRO BACK\n        nextreg 0x51,255', '        MACRO BACK', 'one'),
    'the envelope starts anew every frame': ('        inc e                   ; the', '        or a                    ; the', 'one'),
    'a register is left out': ('        cp 14', '        cp 12', 'one'),
    'a wait leaves IM 1': ('        im 2\n', '        nop\n', 'one'),
    'a wait leaves the interrupts on': ('        WAITED\n        jp s_out                ; back', '        WAITED\n        jp s_outi               ; back', 'one'),
    'the ROM looks at the keys in a wait': ('        or a\n        jr nz,.wait', '        or a\n        nop', 'one'),
    'a tune begins anew at every turn of a wait': ('        cp 8\n        jr nz,.on ', '        cp 8\n        nop ', 'one'),
    'a wait a turn short': ('        ld hl,(m_hl)\n        dec l\n', '        ld hl,(m_hl)\n        dec l\n        dec l\n', 'one'),
    'GAME OVER has the place\'s tune': ('.over:  ld a,(m_over)', '.over:  ld a,(m_places)', 'over'),
    'a register of the game\'s is lost': ('        push af\n        push bc\n        push de\n        ld bc,0x243B', '        push af\n        push de\n        push bc\n        ld bc,0x243B', 'one'),
    'the bonus page has the place\'s tune': ('w_bon:  ld a,(m_own)', 'w_bon:  ld a,(m_places)', 'bonus'),
    'the menu\'s clock stands still': ('        ld hl,0x003D', '        ld hl,0x0048', 'menu'),
    'a tune goes round a frame late': ('        sbc hl,de\n        ret c\n        ld hl,0 ', '        sbc hl,de\n        ret c\n        ret z\n        ld hl,0 ', 'menu'),
}


class Bench:
    """Folder, paintings, pack and the scenes with them"""

    def __init__(self, folder, cache=None, z80=None, pack=None):
        self.folder, self.paint, self.cache = folder, pp.folder(), cache
        self.z80 = z80 or os.path.join(folder, 'bomb_jack.z80')
        self.patch, self.pack = ck.painted_patch(self.z80, self.paint, pack)
        self.music = ck.painted_patch(self.z80, self.paint, self.pack, music=True)[0] if mu.folder() else None

    def new(self, patch=None, pack=False, **own):
        def make(**k):
            return Scene(self.folder, self.z80, self.paint, self.pack if pack is False else pack, patch or self.patch, cache=self.cache, **{**own, **k})
        return make

    def other(self, **k):
        """Another build of the engine, applied: figures=True: "Enhanced colours" with the painted figures; else the clash fix"""
        if k.get('figures'):
            k['figures'] = pp.Figures(self.paint, bj.RANGES, labels=False)
        return ck.painted_patch(self.z80, self.paint, self.pack, **{'painted': False, **k})[0]

    def banks(self, **k):
        """All a build's banks"""
        from .z80tonex import Z80Snapshot
        prof, s = bj.load_profile(), Z80Snapshot(self.z80)
        if k.get('figures'):
            k['figures'] = pp.Figures(self.paint, bj.RANGES, labels=False)
        p = bj.BombJackPatch(prof, pack_page=pp.reader_page(prof['pack_hooks']), tunes=ck.tunes(prof)[1], **k)
        p.apply(s)
        return {**{b: bytes(s.banks[b]) for b in (5, 2, 0)}, **p.extra_banks}

    # -> the Run of a scene by its name, on a build and a pack
    def scene(self, name, **k):
        rnd = random.Random(3)
        if name.startswith('label'):                 # a lit bomb taken, its label comes and goes: the first to the fourth
            s = self.new(start=LABEL, **k)()
            s.follow(0xC362, 260)
            s.poke(xFF80=int(name[5:]))
            s.follow(0xC742, 260)
            s.run(5)
            return s.r
        if name == 'names':
            return two(self.new(**{**k, 'irq': True}), 11)
        if name == 'bad place':
            return places(self.new(pack=wrong(self.pack, 0, 0, rnd), missing={0}, **k), 2)
        if name == 'bad opening':
            return one(self.new(pack=wrong(self.pack, 4, 0, rnd), missing={'opening'}, **k))
        if name == 'bad figures':
            return self.beside(places, wrong(self.pack, 3, 0, rnd), False, **k)
        if name == 'bonus':
            return bonus(self.new(**k), 23, BONUS[23])
        return {'menu': menu, 'two': two, 'one': one, 'places': places, 'over': over, 'held': held}[name](self.new(**k))

    def beside(self, scene, pack, full, *args, **k):
        """A scene on the build with this pack: the same as the clash fix in all it does (full), or in its figures alone, the rest painted"""
        want, first = [], k.pop('first', False)
        r = scene(self.new(self.other(), None, seen=lambda r: want.append(state(r, full))), *args)
        if any(n.endswith('!') for n in r.c):
            return r
        want.reverse()

        def seen(r):
            w, g = want.pop(), state(r, full)
            r.c['frames beside the clash fix'] += 1
            for what, a, b in zip(('the sprite layer', 'the sprites', 'the patterns', 'the sprites\' colours', 'the game\'s own screen'), g, w):
                if a != b and not (what[4:] == 'sprite layer' and not full) and not (what == 'the sprites' and not full and not w[0]):
                    r.fail(what + ': not as in the clash fix')
            if full and r.nx.l2on and not (r.look.title and r.look.first is not None):
                r.fail('Layer 2 is on')
            if not full:
                r.compare(False)
        return scene(self.new(pack=pack, seen=seen, first=first, **k), *args)


# the first recording's frame before a lit bomb is taken
LABEL = ('bj_lvl03.rzx', 0)


def report(name, r, want_bad=False, say=lambda s: print(s, flush=True)):
    bad = {k: v for k, v in r.c.items() if k.endswith('!')}
    say('%-9s %-58s %5d frames  %s' % ('ok' if bool(bad) == want_bad else 'WRONG', name, r.n, bad or 'as painted %d, interrupts inside hooks %d' % (
        r.c['frames as painted'], r.c['interrupts inside a hook'])))
    if bad and not want_bad:
        for k, v in r.ex.items():
            say('          ! %s %s' % (k, v[:2]))
    return bool(bad) == want_bad


def jobs(b):
    """name: (function -> Run, it must fail)"""
    out = {'menu': (lambda: menu(b.new()), False), 'two players': (lambda: two(b.new()), False), 'one player': (lambda: one(b.new()), False),
           'the five places': (lambda: places(b.new()), False), **{'a label, the %s' % n: (lambda k=k: b.scene('label%d' % k), False) for k, n in enumerate(('first', 'second', 'third', 'fourth'))}}
    for n, at in BONUS.items():
        out['bonus, %d bombs' % n] = (lambda n=n, at=at: bonus(b.new(), n, at)), False
    for n in range(5):
        out['place %d wrong in the pack' % (n + 1)] = (lambda n=n: places(b.new(pack=wrong(b.pack, 0, n, random.Random(n)), missing={n}))), False
    for n, page in enumerate(pp.PAGES):
        f = (lambda new: bonus(new, 21, BONUS[21])) if n == 3 else two
        out['page %s wrong in the pack' % page] = (lambda n=n, f=f, page=page: f(b.new(pack=wrong(b.pack, 1, n, random.Random(n)), missing={page}))), False
    out['the opening picture wrong in the pack'] = (lambda: b.scene('bad opening')), False
    out['a pack without the opening picture'] = (lambda: one(b.new(pack=without(b.pack, 4, 0), missing={'opening'}))), False
    out['the figures wrong in the pack'] = (lambda: b.scene('bad figures')), False
    for name, pack in refused(b.pack).items():
        gone = {} if name == 'the parts wrong' else {'missing': {'opening'}}             # its opening picture is good and is shown
        out['pack: ' + name] = (lambda pack=pack, gone=gone: b.beside(one, pack, True, **gone)), False
    for name in ('one', 'places', 'two', 'label2'):
        out['Enhanced colours, painted figures: ' + name] = (lambda name=name: b.scene(name, patch=b.other(figures=True), pack=None, only=True)), False

    if b.music:
        for name in ('menu', 'two', 'one', 'places', 'names', 'bonus', 'over', 'held', 'label2', 'bad place', 'bad figures'):
            out['music, painted: ' + name] = (lambda name=name: b.scene(name, patch=b.music)), False
        out['music, painted: bonus, interrupts inside the hooks'] = (lambda: bonus(b.new(patch=b.music, irq=True), 23, BONUS[23])), False
        fix = b.other(music=True)
        for name, f in (('menu', menu), ('two', two), ('one', one), ('places', places), ('over', over), ('held', held), ('bonus', lambda new: bonus(new, 22, BONUS[22]))):
            out['music, clash fix alone: ' + name] = (lambda f=f: b.beside(f, None, True, patch=fix)), False
        for name in ('one', 'places'):
            out['music, Enhanced colours: ' + name] = (lambda name=name: b.scene(name, patch=b.other(figures=True, music=True), pack=None, only=True)), False

    def broken(edit, scene, music=False):
        prof = ck.variant([edit])
        patch, _pack = ck.painted_patch(b.z80, b.paint, b.pack, prof, music)
        return b.scene(scene, patch=patch, first=True)

    def dot(kind, number, scene):
        from . import nxb
        e = {k: b.pack[o:o + n] for k, o, n, _c in nxb.table(b.pack)}
        real = pp.place if kind == 0 else pp.page
        try:
            def other(paint, n):
                col, px = real(paint, n)
                if n == number:
                    px = bytearray(px)
                    at = 208 * 183 + 100
                    px[at] = next(v for v in range(len(col)) if col[v] != col[px[at]])
                return col, bytes(px)
            setattr(pp, real.__name__, other)
            col, px = other(b.paint, number)
        finally:
            setattr(pp, real.__name__, real)
        from . import nxc, nxcout
        nxc.ZX0_DIR = nxcout.zx0_dir()
        k, s = nxb.key(kind, number), [nxc.zx0(q) for q in pp.screen(px)]
        head = e[k][:2 * (pp.NPLACE + 4)]
        e[k] = head + struct.pack('<6H', *map(len, s)) + b''.join(s)
        return b.scene(scene, pack=nxb.build(pp.SYSTEM, pp.GAME_ID, pp.FITS, pp.CODEC, e, [])[0], first=True)
    for name, (*edit, scene) in FAULTS.items():
        out['fault: ' + name] = (lambda edit=tuple(edit), scene=scene: broken(edit, scene)), True
    for name, (old, new, scene) in MUSIC_FAULTS.items() if b.music else ():
        out['fault: music: ' + name] = (lambda edit=('music', old, new), scene=scene: broken(edit, scene, True)), True

    def note():
        """A step of a tone in the 100th frame of a tune is one off in the build"""
        p = ck.painted_patch(b.z80, b.paint, b.pack, music=True)[0]
        h, rows = bj.load_profile()['music_hooks'], p.score.rows
        at = next(k for k in rows if k == mu.PLACES[0])
        p.score.rows = {**rows, at: [r if n != 100 else bytes((r[0] ^ 1,)) + bytes(r[1:]) for n, r in enumerate(rows[at])]}
        p.extra_banks[mu.BANK] = p.score.page({k: int(v, 16) for k, v in h['syms'].items()}, bytes.fromhex(h['mus'])).ljust(16384, b'\0')
        p.score.rows = rows
        return b.scene('one', patch=p, first=True)

    def early():
        """The build has the game's own opening picture with its colours"""
        p = ck.painted_patch(b.z80, b.paint, b.pack)[0]
        p.dark = False
        return b.scene('one', patch=p, first=True)
    if b.music:
        out['fault: music: a note one step off'] = note, True
    out['fault: the game\'s own opening picture before the painted one'] = early, True
    out['fault: a dot of the opening picture'] = (lambda: b.scene('one', pack=dotted(b), first=True)), True
    for name, ((kind, number), scene) in DOTS.items():
        out['fault: ' + name] = (lambda kind=kind, number=number, scene=scene: dot(kind, number, scene)), True
    return out


def go(name, run, bad, say):
    try:
        r = run()
    except ck.Seen as e:
        r = e.run
    return report(name, r, bad, say)


def part(todo):
    """$NEXCLASH_PART, k/n: every n-th from the k-th on, for several processes"""
    k, n = map(int, os.environ.get('NEXCLASH_PART', '0/1').split('/'))
    names = list(todo)[k::n]
    return {name: todo[name] for name in names} if isinstance(todo, dict) else names


def auto(rzx, z80, art, quick, say):
    """The engine's own run: every recording on the painted build, then the scenes and, without --quick, the broken builds"""
    line = lambda s: say('Painted   : ' + s)
    b, ok = Bench(os.path.dirname(rzx[0]), None, z80, art['pack']), True
    for r in rzx:
        ok = go(os.path.basename(r), lambda: ck.play(r, quick, ck.applied(art['painted'], z80), art['pack'], b.paint), False, line) and ok
        if b.music:
            ok = go('music: ' + os.path.basename(r), lambda: ck.play(r, quick, b.music, art['pack'], b.paint), False, line) and ok
    if b.music:
        n, off = mc.pitches(os.path.join(mu.folder(), mu.FILE))
        same = mc.apart([(n, b.banks(**k), b.banks(music=True, **k)) for n, k in (('the clash fix', {}), ('Enhanced colours', {'figures': True}), (pp.TOGGLE, {'painted': True}))])
        line('music: %d frames against the trace\'s own numbers -> %s; its bytes beside the other lines -> %s' % (n, off[:3] or 'as traced', same or 'the same, and none of theirs'))
        ok = ok and not off and not same
    for name, (run, bad) in part(jobs(b)).items():
        if not quick or not name.startswith('fault'):
            ok = go(name, run, bad, line) and ok
    return ok


def main(argv):
    b = Bench(argv[0], os.environ.get('NEXCLASH_CACHE'))
    todo, ok = jobs(b), 0
    names = [n for n in todo if not argv[1:] or any(a in n for a in argv[1:])]
    names = part(names)
    for n in names:
        ok += go(n, *todo[n], lambda s: print(s, flush=True))
    print('%d of %d as they should be' % (ok, len(names)))
    return ok == len(names)


if __name__ == '__main__':
    sys.exit(0 if main(sys.argv[1:]) else 1)
