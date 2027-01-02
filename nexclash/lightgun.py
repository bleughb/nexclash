"""The Next's mouse or joystick as a light gun: shared plumbing, no game in it (docs/LIGHTGUN.md).

A light gun game asks two things: is the trigger pulled, and does the gun see light. The sensor sees what the beam draws where it points, which no
Next screen can give. So each place that reads the gun gets its answer from a sight the player moves (a hardware sprite):

  the trigger    the mouse's left button or the joystick's fire
  light, `lit`   does the sight point at something bright (white, yellow, cyan or green) on the Spectrum screen now?
  light, `row`   the game lights the screen and counts until the gun sees the beam: light once its counter has reached the sight's line

No beam is timed, so the answers do not depend on the machine's speed. The notes line, numbers in hex:

  gun aux; trigger 82BE; row 842D E up 6; lit 845C[; tick 8080][; set 991F:02>01]

  gun     how the game reads it: aux (AY register 14), joystick (port 1F, Cheetah), gunstick (port 1F or DF), sinclair (EFFE, keys), stack (port DF);
          light pens: pen (port 3F), pen-ear (port FE), pen-ear3 (the same, other way up), pen-key (port F7FE, key 2),
          pen-place and pen-spot (see px and spot)
  trigger reads that ask for the trigger alone (light is never seen there); also the reads that look whether a gun is there
  lit     reads that ask whether the gun sees the lit places
  row     reads in a loop with a line counter: REG up N: light when REG - N >= the sight's line; REG down N: when N - REG >= it
  col     the same across: ... /8 or /32: in steps of that many pixels
  cell    ADDR HL up N: a game that lights the colour squares one by one and asks after each: light when HL - N is the address of the square
          under the sight (N = how many squares late the game expects the answer)
  pen     as `row`, and only while the very pixel under the sight is bright: the pens' search across lights a part of a strip at a time
  count   ADDR WORD N: `lit`, for a game that counts in memory how long the gun took: WORD becomes 3 x the sight's character row + N
  px, py  ADDR WORD N: a pen whose interface gives finished positions (gun pen-place): the port's answer so that 2 x (it - N), less the byte at
          WORD (the program's own adjustment), is the sight; the button is bit 7 of py. ADDR may be a LD A,n just before the read
  key     enter, space or 1: the button presses it as well, for a program that reads its keys with the ROM (point the pen and press a key)
          key enter D07B: these are the program's own IN A,(FE) reads of that key's row instead
  beam    a read in a loop that counts from the frame interrupt until light comes. ADDR alone: BC, 256 at the first line and 4 a line. Or
          ADDR BC|HL up|down N RATE: N at the first line, RATE in 32 lines. If the pixel under the sight is bright, the hook puts the
          counter at the sight's line and answers light at once
  spot    ADDR up|down: a routine (or a JP to it) that returns the pen's place, x in C and y in B, no carry (gun pen-spot, its button is a
          trigger). up: y counts from the bottom
  fine    a LD A,R that adds a random miss across: with an aim on it reads the sight's x / 8 instead
  tick    where the frame interrupt's routine starts, when it is not found from the snapshot (several with commas)
          A game that plays with interrupts off has none: name a few places in its main loop instead (not a call with its data after it)
  bare    places among the triggers and the ticks where the program's stack has no room to spare (a tune's interrupt with the stack right above its
          own notes): the trigger's hook then puts nothing there, and the tick uses a stack of its own. Only for interrupt routines. 48K only
  via     words that hold the interrupt routine's address, instead of `tick`: a game that changes its routine loads it from several places
  set     bytes that choose the gun, if any
  say     a sentence for the player, without ";": each key the program needs, as seen working in the emulator. `nxc` puts it in the patch's
          notes, after the button that fires (the command writes that itself); it changes no byte of a build

A 128K program: an address of C000 or more is written with its bank, 3:C123, and is changed in that bank only. See Far, below.

Two options, each off by default and with a speed of its own: AIM_MOUSE and AIM_JOYSTICK. With both off every read is the game's own.
"""
import os
import re
import sys

from . import joystick as joy
from . import mouse
from . import z80tonex as zt

PAGE_LO, PAGE_HI = 80, 82                                   # 8K pages of the ROM copies (banks 40, 41: a Next with 1 MB has them)
REGBLOCK = 0x3CE8
ORG, END = 0x3870, 0x3CE0                                   # the 48K ROM's unused bytes, here in a RAM page of the build's own
SCREEN, TAIL = 0x57C0, 64                                   # the start-up's own code runs there when the stack leaves it no other place
CFG = ORG                                                   # mouse on, mouse speed, joystick on, joystick speed
MOUSE_SPEED = {'slow': 0, 'normal': 1, 'fast': 2}           # half, one, two pixels a count
JOY_SPEED = {'slow': 2, 'normal': 4, 'fast': 7}             # the most pixels a frame; it starts at 1 and gains one every 6 frames held
FEATURE = 'Aim with the mouse or a joystick, no light gun needed'
NOTE_KEY = '- Light gun:'
# how a read must look: {gun: (value with nothing, trigger bit, trigger's level when pulled, light bit, light's level when seen)}
GUNS = {
    'aux': (0xEF, 5, 0, 4, 1),
    'joystick': (0x08, 3, 0, 4, 1),
    'gunstick': (0x00, 4, 1, 2, 1),
    'sinclair': (None, 0, 0, 2, 0),                         # the keys as they are, with these two held as well
    'stack': (0xFF, 1, 0, 4, 0),
    'pen': (0xFF, None, 0, 0, 0),                           # a pen has no trigger
    'pen-ear': (0xFF, None, 0, 6, 0),
    'pen-ear3': (0xBF, None, 0, 6, 1),
    'pen-key': (0xFF, None, 0, 1, 0),
    'pen-spot': (0xFF, 6, 0, 0, 0),
    'pen-place': (0x00, None, 0, 7, 1),
}
KINDS = ('trigger', 'lit', 'row', 'col', 'pen', 'cell', 'beam', 'fine')    # `count`, `px` and `py` have a form of their own


KEYS = {'enter': 0xBF, 'space': 0x7F, '1': 0xF7}                       # the key's half row, its bit 0
KEY_SCAN = 0x0296                                           # the ROM's KEY-SCAN: IN A,(C) | CPL


class At(int):
    """An address in a named bank of a 128K program: 3:C123."""
    bank = None


ADDR = r'(?:[0-7]:)?[0-9A-Fa-f]{4}'


def _at(text):
    bank, _, a = text.rpartition(':')
    if not bank:
        return int(a, 16)
    at = At(a, 16)
    at.bank = int(bank)
    if at < 0xC000 or at.bank in (2, 5):
        raise ValueError('light gun: %s: a bank is named for C000 to FFFF only, and banks 5 and 2 by their places at 4000 and 8000' % text)
    return at


def _where(at):
    return (getattr(at, 'bank', None), int(at))


class Site(object):
    def __init__(self, kind, at, reg=None, up=True, n=0, step=1):
        self.kind, self.at, self.reg, self.up, self.n, self.step = kind, at, reg, up, n, step


class Option(object):
    def __init__(self, gun, sites, ticks, vias, pokes, text, key=None, say=(), bare=()):
        self.gun, self.sites, self.ticks, self.vias, self.pokes, self.text, self.key, self.say, self.bare = gun, sites, ticks, vias, pokes, text, key, list(say), list(bare)


def parse(text):
    """The notes line's text -> Option. ValueError names the problem."""
    t = ' '.join(text.replace('0x', '').split())
    gun, sites, ticks, vias, pokes, key, say, bare = None, [], [], [], [], None, [], []
    for p in (x.strip() for x in t.split(';')):
        k, _, rest = p.partition(' ')
        m = re.match(r'(%s(?:,%s)*)(?: (HL|[A-EHL]) (up|down) ([0-9A-Fa-f]{1,2})(?: /(8|32))?)?$' % (ADDR, ADDR), rest)
        if k == 'gun' and rest in GUNS and gun is None:
            gun = rest
        elif k == 'key' and key is None and re.match(r'(%s)( %s(,%s)*)?$' % ('|'.join(KEYS), ADDR, ADDR), rest):
            key, _, own = rest.partition(' ')
            sites += [Site('key', _at(a)) for a in own.split(',') if a]
        elif k == 'say' and rest and rest.isascii() and rest.isprintable():
            say.append(rest.rstrip('.'))
        elif k == 'set':
            for w in rest.lower().split(','):
                n = re.match(r'\s*([0-7]:)?(.*)$', w)
                pokes += [(_at((n[1] or '') + '%04X' % a), b, c) for a, b, c in mouse._pokes(n[2])]
        elif k in ('tick', 'via', 'bare') and m and not m[2]:
            {'tick': ticks, 'via': vias, 'bare': bare}[k].extend(_at(a) for a in m[1].split(','))
        elif k in ('count', 'px', 'py') and re.match(ADDR + r' [0-9A-Fa-f]{4} [0-9A-Fa-f]{1,2}$', rest):
            a, word, n = rest.split()
            sites.append(Site(k, _at(a), int(word, 16), True, int(n, 16)))
        elif k == 'beam' and re.match(ADDR + r'( (BC|HL) (up|down) [0-9A-Fa-f]{1,4} [0-9A-Fa-f]{1,2})?$', rest):
            w = rest.split() + ['BC', 'up', '100', '80'][5 * (' ' in rest):]
            sites.append(Site(k, _at(w[0]), w[1], w[2] == 'up', int(w[3], 16), int(w[4], 16)))
        elif k == 'spot' and re.match(ADDR + r' (up|down)$', rest):
            sites.append(Site(k, _at(rest.split()[0]), 'BC', rest.endswith('up')))
        elif k in KINDS and k != 'beam' and m and bool(m[2]) == (k in ('row', 'col', 'pen', 'cell')) and (
                (m[2] == 'HL') == (k == 'cell')) and not (k == 'cell' and (m[3] == 'down' or m[5])):
            for a in m[1].split(','):
                sites.append(Site(k, _at(a), m[2], m[3] == 'up', int(m[4] or '0', 16), int(m[5] or 1)))
        else:
            raise ValueError('light gun %r: not a part (docs/LIGHTGUN.md)' % p)
    if gun is None or not any(s.kind == 'trigger' for s in sites) and GUNS[gun][1] is not None or not any(s.kind in ('lit', 'row', 'count', 'pen', 'cell', 'beam', 'px', 'spot') for s in sites):
        raise ValueError('light gun: gun, a trigger and a light read are needed')
    at = [_where(s.at) for s in sites]
    if len(set(at)) != len(at) or min(s.at for s in sites) < 0x4000:
        raise ValueError('light gun: a read is named twice, or lies in the ROM')
    if any(_where(a) not in [_where(x) for x in ticks + [s.at for s in sites if s.kind == 'trigger']] for a in bare):
        raise ValueError('light gun: `bare` is for a place the line has as a trigger or a tick')
    return Option(gun, sites, ticks, vias, pokes, t, key, say, bare)


# ------------------------------------------------------------------------------------------- a small two-pass assembler over SkoolKit's
def _asm(org, text, sizes=False):
    """Z80 text (labels `name:`, `;` comments, `nextreg N,A`, `nextreg N,V`, `db ...` in hex, `org $NNNN` further on) -> (bytes, {label: address}).
    sizes: one pass, for the length alone: labels may be missing."""
    from skoolkit.z80 import Assembler
    assemble = Assembler().assemble
    lines, labels = [], {}
    for raw in text.splitlines():
        s = raw.split(';')[0].strip()
        m = re.match(r'(\w+):\s*(.*)$', s)
        if m:
            lines.append((m[1], None))
            s = m[2]
        lines += [(None, x.strip()) for x in s.split('|') if x.strip()]
    for last in (False,) if sizes else (False, True):
        out = bytearray()
        for name, op in lines:
            here = org + len(out)
            if name:
                labels[name] = here
                continue
            if op.startswith('db ') or op == 'db':
                out += bytes.fromhex(op[2:])
                continue
            m = re.match(r'org \$(\w{4})$', op)
            if m:
                if int(m[1], 16) < here:
                    raise ValueError('light gun: no room before %s' % m[1])
                out += bytes(int(m[1], 16) - here)
                continue
            m = re.match(r'nextreg \$(\w\w),(A|\$(\w\w))$', op)
            if m:
                out += zt.nextreg_a(int(m[1], 16)) if m[2] == 'A' else zt.nextreg(int(m[1], 16), int(m[3], 16))
                continue

            def value(x):
                if x[0] in labels:
                    return str(labels[x[0]])
                if last:
                    raise ValueError('no label %s in %r' % (x[0], op))
                return str(here)
            code = assemble(re.sub(r'\b[a-z_][a-z0-9_]*\b', value, op), here)
            if not code:
                raise ValueError('not an instruction: %r' % op)
            out += bytes(code)
    return bytes(out), labels


FRAME = """
frame:  PUSH AF | PUSH BC | PUSH DE | PUSH HL
        LD HL,fire | LD A,(HL) | OR A | JR Z,free | DEC (HL)       ; a click lasts 8 frames: a slow game would miss a short one
free:        LD A,(m_on) | OR A | JR Z,stick
        LD BC,$FADF | IN A,(C) | CPL | AND 2 | JR Z,m_up          ; the left button: 0 = pressed
        LD (HL),8
m_up:   LD BC,$FBDF | LD HL,last_x | CALL count                    ; D = pixels, signed
        LD HL,aim_x | LD E,255 | CALL move
        LD BC,$FFDF | LD HL,last_y | CALL count
        XOR A | SUB D | LD D,A                                     ; the count goes up when the mouse does
        LD HL,aim_y | LD E,191 | CALL move
        LD A,1 | LD (seen),A
stick:  LD A,(j_on) | OR A | JR Z,show
        IN A,($1F) | LD C,A
        AND $0F | JR NZ,held
        LD (hold),A | JR j_fire
held:   LD HL,hold | LD A,(HL) | CP 48 | JR NC,full | INC (HL)
full:   LD E,0
six:    INC E | SUB 6 | JR NC,six                                  ; one pixel, one more every 6 frames
        LD A,(j_max) | CP E | JR NC,slow | LD E,A
slow:   LD B,E
        LD HL,aim_x | LD E,255 | LD D,B
        BIT 0,C | CALL NZ,move
        XOR A | SUB B | LD D,A
        BIT 1,C | CALL NZ,move
        LD HL,aim_y | LD E,191 | LD D,B
        BIT 2,C | CALL NZ,move
        XOR A | SUB B | LD D,A
        BIT 3,C | CALL NZ,move
j_fire: BIT 4,C | JR Z,show
        LD A,8 | LD (fire),A
show:   LD A,(m_on) | LD HL,j_on | OR (HL) | LD (on),A | JR Z,hide
        LD A,(aim_x) | ADD A,24 | nextreg $35,A                    ; the sprite's middle on the sight: 32 of border, less 8
        LD A,0 | RLA | nextreg $37,A
        LD A,(aim_y) | ADD A,24 | nextreg $36,A
        LD A,$80
hide:   nextreg $38,A
        POP HL | POP DE | POP BC | POP AF | RET

count:  IN A,(C) | LD B,A                                          ; the step since the last frame; nothing on the first one
        LD A,(seen) | OR A | JR NZ,known | LD (HL),B
known:  LD A,B | SUB (HL) | LD D,A
        LD A,(m_scale) | OR A | JR NZ,whole
        RES 0,D | LD A,(HL) | ADD A,D | LD (HL),A | SRA D | RET    ; half: the odd count waits
whole:  LD (HL),B | DEC A | RET Z
        LD A,D | ADD A,A | JP PE,far | LD D,A | RET                ; double
far:    LD D,127 | RET NC | LD D,129 | RET                         ; a step of 64 or more

move:   LD A,(HL) | BIT 7,D | JR NZ,back
        ADD A,D | JR C,top | CP E | JR C,put
top:    LD A,E | JR put
back:   ADD A,D | JR C,put | XOR A
put:    LD (HL),A | RET

lit:    PUSH HL | PUSH DE | LD DE,(aim_x) | db ED 94                ; PIXELAD: the display byte under the sight (E across, D down)
        LD E,(HL) | LD A,H | RRCA | RRCA | RRCA | AND 3 | OR $58 | LD H,A | LD D,(HL)    ; its attribute
        LD A,E | OR A | JR Z,paper
        BIT 2,D | JR NZ,shut                                       ; white, yellow, cyan or green ink there
paper:  INC E | JR Z,shut                                          ; no paper shows
        BIT 5,D
shut:   POP DE | POP HL | RET                                      ; NZ: light
"""


PIXEL = """
pixel:  PUSH HL | PUSH DE | LD DE,(aim_x) | db ED 94
        db ED 95                                                   ; SETAE: the pixel's bit in A
        AND (HL) | LD E,A | LD A,H | RRCA | RRCA | RRCA | AND 3 | OR $58 | LD H,A | LD D,(HL)
        LD A,E | OR A | LD A,D | JR NZ,ink
        RRCA | RRCA | RRCA                                         ; the paper's colour
ink:    AND 4 | POP DE | POP HL | RET
"""


CELL = """
cell:   PUSH HL | PUSH DE | LD E,A | LD D,0 | OR A | SBC HL,DE | PUSH HL        ; the square that A squares ago was lit
        LD DE,(aim_x) | db ED 94 | LD A,H | RRCA | RRCA | RRCA | AND 3 | OR $58 | LD H,A
        POP DE | OR A | SBC HL,DE | LD A,0 | JR NZ,other | INC A
other:  OR A | POP DE | POP HL | RET
"""


# the counter goes straight to the count at which the beam meets the sight: FIRST + line x RATE / 32
BEAM = """CALL pixel | JR Z,past_{0} | PUSH DE | LD A,(aim_y) | LD D,A | LD E,RATE | db ED 30
SRL D | RR E | SRL D | RR E | SRL D | RR E | SRL D | RR E | SRL D | RR E
KEEP | LD HL,FIRST | TURN | GIVE | POP DE | XOR A | INC A
past_{0}:"""

KEY = """key: IN A,(C) | CPL | PUSH HL | LD L,A | LD A,B | CP $%02X | JR NZ,key_up | LD A,(on) | OR A | JR Z,key_up | LD A,(fire) | OR A | JR Z,key_up
SET 0,L\nkey_up: LD A,L | POP HL | RET"""


SPOT = """spot_{0}: PUSH AF | LD A,(on) | OR A | JR NZ,aimed_{0} | POP AF
db OWN
ON
aimed_{0}: POP AF | LD BC,(aim_x) | FLIP | XOR A | RET"""

PACED = """
paced:  PUSH AF | PUSH BC | PUSH DE                                ; a program that keeps interrupts off: the frame's work when the beam is back at the top
        LD A,$1E | CALL line | LD D,A | LD A,$1F | CALL line | LD E,A
        LD A,$1E | CALL line | CP D | JR NZ,early                  ; the line's high bit turned between the two reads
        RRA | LD A,E | RRA | LD HL,line_was | CP (HL) | LD (HL),A | CALL C,frame
early:  POP DE | POP BC | POP AF | RET
line:   LD BC,$243B | OUT (C),A | INC B | IN A,(C) | RET
line_was: db 00
"""


def _light(s):
    """The code that leaves Z = dark, NZ = light, for a read's kind. It may use A and D (saved by the caller)."""
    if s.kind == 'trigger':
        return 'XOR A'
    if s.kind == 'lit':
        return 'CALL lit'
    if s.kind == 'cell':
        return 'LD A,%d | CALL cell' % s.n
    if s.kind == 'count':
        return 'CALL lit | JR Z,miss_{0} | LD A,(aim_y) | RRCA | RRCA | RRCA | AND $1F | LD D,A | ADD A,A | ADD A,D | ADD A,%d | LD ($%04X),A | OR A\nmiss_{0}:' % (s.n, s.reg)
    if s.kind == 'beam':                                            # the counter goes straight to the count at which the beam meets the sight
        pair, two = s.reg == 'BC', 'ADD HL,DE' if s.up else 'OR A | SBC HL,DE'
        return BEAM.replace('RATE', '%d' % s.step).replace('KEEP', 'PUSH HL' if pair else 'NOP').replace('FIRST', '%d' % s.n).replace(
            'TURN', two).replace('GIVE', 'LD B,H | LD C,L | POP HL' if pair else 'NOP')
    get = 'LD A,%s | SUB $%02X' % (s.reg, s.n) if s.up else 'LD A,$%02X | SUB %s' % (s.n, s.reg)
    if s.kind == 'pen':
        return 'CALL pixel | JR Z,past_{0} | ' + _light(Site('row', s.at, s.reg, s.up, s.n, s.step))
    shift = {1: '', 8: ' | RRCA | RRCA | RRCA | AND $1F', 32: ' | RLCA | RLCA | RLCA | AND 7'}[s.step]
    # line reached so far in D, the sight's in A: light when D >= A; a negative line is dark
    return '%s | JR C,dark_{0} | LD D,A | LD A,(aim_%s)%s | SUB D | JR Z,seen_{0} | CCF | SBC A,A | INC A | JR past_{0}\ndark_{0}: XOR A | JR past_{0}\nseen_{0}: INC A\npast_{0}:' % (
        get, 'x' if s.kind == 'col' else 'y', shift)


def _read(n, s, gun, port, moved):
    """One read's hook. port: the read's own bytes; moved: the whole instructions after it that made room. Every register comes back as the read
    leaves it, but A (and F, which the moved ones or the game's next test set)."""
    if s.kind == 'fine':
        return ('PUSH AF | LD A,(on) | OR A | JR Z,own_{0} | POP AF | LD A,(aim_x) | RRCA | RRCA | RRCA | AND $1F | JR rest_{0}\n'
                'own_{0}: POP AF | LD A,R\nrest_{0}: db ').replace('{0}', str(n)) + moved.hex() + '\nRET'      # LD A,R sets Z: asked for last
    if s.kind in ('px', 'py'):
        text = ('PUSH HL | CALL paced | POP HL | ' if s.kind == 'px' else '') + 'PUSH AF | LD A,(on) | OR A | JR NZ,gun_{0} | POP AF\ndb %s\nJR rest_{0}\ngun_{0}: POP AF | PUSH DE | LD A,(aim_%s) | LD E,A | LD A,($%04X) | ADD A,E | RRA | ADD A,%d' % (
            port.hex(), s.kind[1], s.reg, s.n)
        if s.kind == 'py':
            text += ' | AND $7F | LD E,A | LD A,(fire) | OR A | LD A,E | JR Z,up_{0} | OR $80\nup_{0}:'
        return (text + '\nPOP DE\nrest_{0}: db ' + moved.hex() + '\nRET').replace('{0}', str(n))
    if s.kind == 'key':
        return 'db %s | PUSH DE | PUSH AF | POP DE | LD A,(on) | OR A | JR Z,up_{0} | LD A,(fire) | OR A | JR Z,up_{0} | RES 0,D\nup_{0}: PUSH DE | POP AF | POP DE\ndb %s\nRET'.replace('{0}', str(n)) % (port.hex(), moved.hex())
    idle, tb, tv, lb, lv = GUNS[gun]
    into = {b'\xED\x40': 'B', b'\xED\x68': 'L'}.get(port, 'A')      # the register the read fills
    lines = ['PUSH AF | LD A,(on) | OR A | JR NZ,gun_{0} | POP AF', 'db ' + port.hex(), 'JR rest_{0}', 'gun_{0}:%s PUSH DE' % (' POP AF |' if into == 'A' else '')]
    if idle is None:
        lines += ['db ' + port.hex(), 'LD E,' + into]
    else:
        lines += ['LD E,$%02X' % (idle if tb is None else idle & ~(1 << tb | 1 << lb) & 255 | (1 - tv) << tb | (1 - lv) << lb)]
    if s.kind in ('row', 'col', 'pen') and s.reg in 'DE':          # the counter is one of the two saved: take it from the stack
        lines += ['PUSH HL | LD HL,%d | ADD HL,SP | LD D,(HL) | POP HL' % (3 if s.reg == 'D' else 2)]
        s = Site(s.kind, s.at, 'D', s.up, s.n, s.step)
    lines += [_light(s), 'JR Z,no_{0} | %s %d,E' % ('SET' if lv else 'RES', lb), 'no_{0}:']
    if tb is not None:
        lines += ['LD A,(fire) | OR A | JR Z,up_{0} | %s %d,E' % ('SET' if tv else 'RES', tb)]
    lines += ['up_{0}: LD A,E | POP DE' if into == 'A' else 'LD %s,E | POP DE | POP AF' % into, 'rest_{0}: db ' + moved.hex(), 'RET']
    return '\n'.join(lines).replace('{0}', str(n))


BARE = 'LD A,(on) | INC A | DEC A | JR Z,own_{0} | LD A,(fire) | INC A | DEC A | LD A,$%02X | JR Z,rest_{0} | LD A,$%02X | JR rest_{0}\nown_{0}: db ED 78\nrest_{0}: db %s\nJP $%04X'
OWN_STACK = 'LD (own_sp),SP | LD SP,own_sp | CALL frame | LD SP,(own_sp)'


def _bare(n, gun, port, moved, back):
    """A trigger's hook that puts nothing on the program's stack: jumped to and back. The carry is kept, as IN A,(C) keeps it."""
    idle, tb, tv, lb, lv = GUNS[gun]
    if port != b'\xED\x78' or idle is None or tb is None:
        raise ValueError('light gun: `bare` takes a trigger read with IN A,(C) only')
    up = idle & ~(1 << tb | 1 << lb) & 255 | (1 - tv) << tb | (1 - lv) << lb
    return (BARE % (up, up ^ 1 << tb, moved.hex(), back)).replace('{0}', str(n))


def _sight():
    """16 x 16: a white ring with a black edge, open in the middle; its centre is pixel 8, 8 (the hot spot)."""
    out = bytearray([0xE3]) * 256
    for y in range(16):
        for x in range(16):
            d = (x - 8) ** 2 + (y - 8) ** 2
            cross = (x == 8 or y == 8) and 2 <= max(abs(x - 8), abs(y - 8)) <= 7
            edge = min(abs(x - 8), abs(y - 8)) == 1 and 2 <= max(abs(x - 8), abs(y - 8)) <= 7
            if cross or 26 <= d <= 34:
                out[y * 16 + x] = 0xFF
            elif edge or 17 <= d <= 45:
                out[y * 16 + x] = 0x00
    return bytes(out)


def _handlers(snap, mem):
    """Where the frame interrupt's routine starts -> [address]; [0x38] in IM 1."""
    if snap.im != 2:
        return [0x38]
    v = snap.i << 8 | 0xFF
    a = mem[v] | (zt.rom48()[0] if v == 0xFFFF else mem[v + 1]) << 8
    for _ in range(4):
        if a < 0x4000:
            raise ValueError('light gun: the interrupt goes to %04X: name its routine with `tick`' % a)
        if mem[a] != 0xC3:
            return [a]
        a = mem[a + 1] | mem[a + 2] << 8
    raise ValueError('light gun: the interrupt\'s routine was not found: `tick`')


def _whole(mem, at):
    """Whole instructions from `at` for a JP: (bytes, does the last one end the routine)."""
    d, a = joy._dis(mem), at
    while a - at < 3:
        i = d.disassemble(a, a + 1, 'h')[0]
        op = i.operation.upper()
        if i.bytes[0] == 0xC3:                                      # it goes on elsewhere
            return bytes(mem[at:a + 3]), True
        if op.startswith(('JR', 'DJNZ', 'JP', 'RST', 'DEFB')) or op.startswith('CALL') and ',' in op:
            raise ValueError('%04X: %s cannot move: name another place with `tick`' % (a, op))
        a += len(i.bytes)
        if op in ('RETI', 'RETN', 'RET'):
            if a - at < 3:                                          # what follows is never run from here
                return bytes(mem[at:a]), True
            return bytes(mem[at:a]), True
    return bytes(mem[at:a]), False


def _tail(snap, mem):
    """SCREEN when the start-up needs a place in the game's memory that the plain choice does not have; the first frame puts the picture back."""
    return SCREEN if snap.sp >= 0xC000 and any(mem[0x5B00:0x5B00 + 128]) else None


def _waiting(snap, mem):
    """Where the snapshot goes on, and where the interrupt it stopped in returns to -> [(how to change it, address)]."""
    def pc(v):
        snap.pc = v

    def word(v):
        mem[snap.sp], mem[snap.sp + 1] = zt.w16(v)
    out = [(pc, snap.pc)]
    if snap.pc in _handlers_or_none(snap, mem) and snap.sp < 0xFFFF:
        out.append((word, mem[snap.sp] | mem[snap.sp + 1] << 8))
    return out


def _handlers_or_none(snap, mem):
    try:
        return _handlers(snap, mem)
    except ValueError:
        return []


def _lead(mem, s):
    """The bytes of a read: 2, or 4 with the LD A,n in front that `px` and `py` may start at."""
    return 4 if s.kind in ('px', 'py') and mem[s.at] == 0x3E and mem[s.at + 2] == 0xDB else 2


def _reads(mem, s):
    """_lead, or ValueError when no read is there."""
    b = bytes(mem[s.at:s.at + 2])
    if not (b == b'\xED\x5F' if s.kind == 'fine' else b[0] == 0xDB or _lead(mem, s) == 4 or b in (b'\xED\x78', b'\xED\x40', b'\xED\x68')):
        raise ValueError('%04X: no such read there' % s.at)
    return _lead(mem, s)


def make(snap, mem, opt, aim=('normal', 'normal'), on=(False, False), org=ORG):
    """-> (the hooks' bytes for ORG (org: elsewhere, for the check), [(address, bytes)] for the game's memory, the ROM's new bytes at 0038 or None)."""
    if any(_where(a)[0] is not None for a in [s.at for s in opt.sites] + opt.ticks + opt.vias + [p[0] for p in opt.pokes]):
        raise ValueError('light gun: a bank is named, and this is a 48K program')
    edits, same = [], {}
    old = bytes(mem[SCREEN:SCREEN + TAIL]) if _tail(snap, mem) else b''
    back = 'begin: JR put_back\nJR frame_in\nput_back: PUSH AF | PUSH BC | PUSH DE | PUSH HL | LD HL,begin | INC HL | LD (HL),0 | LD HL,old | LD DE,%d | LD BC,%d | LDIR' % (SCREEN, TAIL)
    back += ' | POP HL | POP DE | POP BC | POP AF | JR frame_in\nold: db ' + old.hex() + '\nframe_in:'
    text = [FRAME.replace('frame:', 'frame:\n' + back + '\n') if old else FRAME]
    placed = any(s.kind == 'px' for s in opt.sites)                 # it keeps the time itself
    ticks = opt.ticks or ([] if opt.vias or placed else _handlers(snap, mem))
    for n, s in enumerate(opt.sites):
        if s.kind == 'spot':
            orig, ends = _whole(mem, s.at)
            text.append(SPOT.replace('{0}', str(n)).replace('OWN', orig.hex()).replace('ON', 'NOP' if ends else 'JP $%04X' % (s.at + len(orig))).replace(
                'FLIP', 'LD A,191 | SUB B | LD B,A' if s.up else 'NOP'))
            edits.append((s.at, 'spot_%d' % n, max(3, len(orig)), 0xC3))
            continue
        lead = _reads(mem, s)
        b = bytes(mem[s.at:s.at + lead])
        orig, _ = mouse._span(mem, s.at, first=lead)
        if s.at in opt.bare:
            text += ['site_%d:' % n, _bare(n, opt.gun, b, orig[lead:], s.at + len(orig))]
            edits.append((s.at, 'site_%d' % n, len(orig), 0xC3))
            continue
        key = (s.kind, s.reg, s.up, s.n, s.step, orig)               # an unrolled loop's reads share one hook
        if key not in same:
            same[key] = 'site_%d' % n
            text += ['site_%d:' % n, _read(n, s, opt.gun, b, orig[lead:])]
        edits.append((s.at, same[key], len(orig), 0xCD))
    rom = None
    for n, a in enumerate(ticks):
        if a == 0x38:
            text.append('tick_%d: CALL frame | PUSH AF | PUSH HL | LD HL,($5C78) | JP $003D' % n)
            rom = 'tick_%d' % n
            continue
        orig, ends = _whole(mem, a)
        call = OWN_STACK if a in opt.bare else 'CALL frame'
        text.append('tick_%d: %s\ndb %s\n%s' % (n, call, orig.hex(), '' if ends else 'JP $%04X' % (a + len(orig))))
        edits.append((a, 'tick_%d' % n, max(3, len(orig)), 0xC3))
    to = {}                                                         # {the routine: its hook}
    for a in opt.vias:
        to.setdefault(mem[a] | mem[a + 1] << 8, []).append(a)
    for n, (old, words) in enumerate(sorted(to.items())):
        if old < 0x4000:
            raise ValueError('light gun: the word at %04X is %04X, no routine of the game' % (words[0], old))
        text.append('via_%d: CALL frame\nJP $%04X' % (n, old))
        edits += [(a, 'via_%d' % n, 2, None) for a in words]
    head = 'm_on: db %02X\nm_scale: db %02X\nj_on: db %02X\nj_max: db %02X\non: db 00\nfire: db 00\naim_x: db 80\naim_y: db 60\nlast_x: db 00\nlast_y: db 00\nseen: db 00\nhold: db 00\n' % (
        on[0], MOUSE_SPEED[aim[0]], on[1], JOY_SPEED[aim[1]])
    if any(s.kind in ('pen', 'beam') for s in opt.sites):
        text.append(PIXEL)
    if any(s.kind == 'cell' for s in opt.sites):
        text.append(CELL)
    if placed:
        text.append(PACED)
    if opt.key:
        text.append(KEY % KEYS[opt.key])
    if any(a in opt.bare for a in ticks):
        text.append('db ' + '00' * 20 + '\nown_sp: db 0000')           # the frame's work: 7 words deep
    code, at = _asm(org, head + '\n'.join(text))
    if ORG + len(code) > END:
        raise ValueError('light gun: the hooks are %d bytes, %d too many' % (len(code), ORG + len(code) - END))
    spans, out = [], []
    for a, name, n, op in edits:
        if any(a < hi and lo < a + n for lo, hi in spans):
            raise ValueError('%04X: two places overlap' % a)
        spans.append((a, a + n))
        out.append((a, zt.w16(at[name]) if op is None else bytes([op]) + zt.w16(at[name]) + bytes(n - 3)))
    for a, old, new in opt.pokes:
        if mem[a] != old:
            raise ValueError('%04X holds %02X, the notes say %02X' % (a, mem[a], old))
        out.append((a, bytes([new])))
    return code, out, rom and b'\xC3' + zt.w16(at[rom]), at


# ------------------------------------------------------------------------------------------- a 128K program
# It pages its two ROMs and the banks at C000 as it likes, and each paging puts a ROM back over slot 1: no RAM can stay there. So the hooks are in
# both ROM copies at the same addresses, in code that no program in play runs: the editor's Renumber in ROM 0 (the menu entry now does nothing), the
# number pad's reading in ROM 1 (it now finds no pad). They only read there: the sight is handed to them in three registers of the Next that mean
# nothing while Layer 2 and the tilemap are off, 16 (across), 17 (down) and 30 (fire). So an interrupt may come at any moment, page what it likes and
# use a hook itself. The frame's work has its RAM page in slot 1, with interrupts off: it runs in the program's own interrupt, where they are off.
FAR_LO, FAR_HI = 0x3888, 0x3A6D                             # the same bytes in both ROM copies and in the page
GAPS = ((0x388A, 0x38FF), (0x3901, 0x39FF), (0x3A01, 0x3A6D))    # two FF at 38FF and 39FF stay: interrupt tables point there
NO_PAD = 0x3AD4                                             # ROM 1: XOR A | INC A | RET, "no key on the number pad"
PAD_CALLS = ((0x3876, 0x3A42, NO_PAD + 2), (0x3B88, 0x39A0, NO_PAD), (0x3C01, 0x39A0, NO_PAD))     # who asks for it: (place, its target, the new one)
WORK = 0x2000                                               # the frame's work, in the page alone
TAIL_AT, TAIL_END = 0x3C80, 0x3C62                          # the start-up in the ROM 1 copy, over its television test; the end: a RET in ROM 0
ASKS = """
getx:   LD A,$16 | JR ask
gety:   LD A,$17 | JR ask
getf:   LD A,$30
ask:    PUSH BC | PUSH DE | LD BC,$243B | IN D,(C) | OUT (C),A | INC B | IN A,(C) | DEC B | OUT (C),D | POP DE | POP BC | RET
"""
ISN = 'isn: PUSH HL | LD HL,j_on | LD A,(m_on) | OR (HL) | POP HL | RET'       # NZ: an aim is on
GATE = """
gate:   PUSH AF | LD A,I | JP PE,g_ints | LD A,I                   ; twice: an interrupt during the first one reads as "off"
g_ints: PUSH AF | DI | nextreg $51,$52 | CALL work | nextreg $51,$FF
        POP AF | JP PO,g_off | EI
g_off:  POP AF | RET
"""
PEEK = """
peek:   LD A,$69 | CALL ask | AND $40 | LD A,(HL) | RET Z          ; the screen that is shown: bank 5's
        LD A,I | JP PE,p_ints | LD A,I
p_ints: DI | nextreg $52,$0E | LD A,(HL) | nextreg $52,$0A | RET PO | EI | RET         ; or bank 7's, in slot 2 for one read
"""
SHARE = 'LD A,(aim_x) | nextreg $16,A | LD A,(aim_y) | nextreg $17,A | LD A,(fire) | nextreg $30,A'


def _far(text):
    """A hook's text with the sight asked from the Next's registers."""
    for a, b in (('LD A,(on) | OR A', 'CALL isn'), ('LD A,(fire)', 'CALL getf'),
                 ('LD A,(aim_x)', 'CALL getx'), ('LD A,(aim_y)', 'CALL gety'), ('LD DE,(aim_x)', 'CALL gety | LD D,A | CALL getx | LD E,A'),
                 ('LD BC,(aim_x)', 'CALL gety | LD B,A | CALL getx | LD C,A'), ('AND (HL) |', 'LD D,A | CALL peek | AND D |'),
                 ('LD E,(HL)', 'CALL peek | LD E,A'), ('LD D,(HL)', 'CALL peek | LD D,A'), ('CALL paced', 'CALL gate')):
        text = text.replace(a, b)
    return text


def _place(pieces):
    """[(name, text)] -> [(address, text, length)] in GAPS, the longest first, each where it leaves least."""
    free, out = [list(g) for g in GAPS], []
    sized = sorted(((len(_asm(FAR_LO, t, sizes=True)[0]), n, t) for n, t in pieces), key=lambda x: (-x[0], x[1]))
    for size, name, text in sized:
        fit = [g for g in free if g[1] - g[0] >= size]
        if not fit:
            raise ValueError('light gun: the hooks are %d bytes, and the two ROMs of a 128K share %d: no place for %s' % (
                sum(x[0] for x in sized), sum(b - a for a, b in GAPS), name))
        g = min(fit, key=lambda g: g[1] - g[0])
        out.append((g[0], text, size))
        g[0] += size
    return sorted(out)


class Far(object):
    """The hooks of one 128K snapshot: edits [(bank, offset, bytes)], page (slot 1's bytes), images (ROM 0 and ROM 1 as the program sees them)."""

    def __init__(self, snap, opt, aim, on):
        if snap.port1ffd & 1:
            raise ValueError('light gun: the snapshot has the +3\'s all-RAM paging: take one with a ROM in')
        self.snap, self.opt, self.top, self.edits, self.views = snap, opt, snap.port7ffd & 7, [], {}
        self.rom1 = zt.rom3_at_start(snap)                          # the ROM in at the start
        regs = []
        if not self.rom1:                                           # the start-up in the program's RAM finds its values in the ROM 0 copy
            try:
                zt.choose_tail_addr(snap, len(zt.build_tail(snap, 0x8000, (PAGE_HI, REGBLOCK), True)[0]), None, True)
                regs = [('start values', 'regs: db ' + '00' * 20)]
            except ValueError:
                pass
        pieces = self.hooks()
        head = 'm_on: db %02X\nm_scale: db %02X\nj_on: db %02X\nj_max: db %02X\non: db 00\nfire: db 00\naim_x: db 80\naim_y: db 60' % (
            on[0], MOUSE_SPEED[aim[0]], on[1], JOY_SPEED[aim[1]])
        frame, lit = FRAME.split('\nlit:')
        if frame.count('nextreg $38,A') != 1:
            raise ValueError('light gun: the frame\'s text changed')
        work = frame.replace('nextreg $38,A', 'nextreg $38,A | ' + SHARE)
        kinds = {s.kind for s in opt.sites}
        pieces += [('settings', head), ('asks', ASKS), ('isn', ISN), ('gate', GATE)] + regs
        if kinds & {'lit', 'count'}:
            pieces.append(('lit', _far('lit:' + lit)))
        if kinds & {'pen', 'beam'}:
            pieces.append(('pixel', _far(PIXEL)))
        if kinds & {'lit', 'count', 'pen', 'beam'}:
            pieces.append(('peek', PEEK))
        if 'cell' in kinds:
            pieces.append(('cell', _far(CELL)))
        if opt.key:
            pieces.append(('key', _far(KEY % KEYS[opt.key])))
        if 'px' in kinds:                                           # no interrupt: the frame's work when the beam is back at the top
            work += PACED.replace('LD BC,$243B | OUT (C),A | INC B | IN A,(C) | RET', 'JP ask')
        work += '\nwork: ' + ('PUSH HL | CALL paced | POP HL | RET' if 'px' in kinds else 'JP frame')
        work += '\nlast_x: db 00\nlast_y: db 00\nseen: db 00\nhold: db 00'
        placed = _place(pieces)
        code, at = _asm(WORK, '\n'.join([work] + ['org $%04X\n%s' % (a, t) for a, t, _n in placed]))
        self.at, page = at, bytearray(zt.rom128_1()[0x2000:])

        def put(a, b):
            page[a - 0x2000:a - 0x2000 + len(b)] = b
        if zt.rom128_0()[0x2851:0x2854] != b'\xCD\x88\x38' or page[NO_PAD - 0x2000:NO_PAD - 0x1FFD] != b'\xAF\x3C\xC9' or any(
                page[a - 0x1FFF:a - 0x1FFD] != zt.w16(old) for a, old, _new in PAD_CALLS):
            raise ValueError('light gun: not Sinclair\'s 128K ROMs')
        for a, _old, new in PAD_CALLS:                              # the number pad's reading: none there
            put(a + 1, zt.w16(new))
        for a in (0x3C04, 0x3C07, 0x3C0A, 0x3C0D):                  # the television test
            put(a, b'\xC9')
        put(FAR_LO, b'\xA7\xC9')                                    # the editor's Renumber: AND A | RET, as it ends without a program
        n = len(_asm(WORK, work, sizes=True)[0])
        if WORK + n > FAR_LO:
            raise ValueError('light gun: the frame\'s work is %d bytes' % n)
        put(WORK, code[:n])
        for a, _t, size in placed:
            put(a, code[a - WORK:a - WORK + size])
        self.rom_bytes, self.page = {a: bytes(page[a - 0x2000:a - 0x1FFD]) for a, _old, _new in PAD_CALLS if a < FAR_LO}, bytes(page)
        if 'tick_rom' in at:
            self.rom_bytes[0x38] = b'\xC3' + zt.w16(at['tick_rom'])
        if opt.key:
            self.rom_bytes[KEY_SCAN] = b'\xCD' + zt.w16(at['key'])
        low = bytearray(zt.rom128_1())
        if bytes(low[0x38:0x3D]) != b'\xF5\xE5\x2A\x78\x5C' or bytes(low[KEY_SCAN:KEY_SCAN + 3]) != b'\xED\x78\x2F':
            raise ValueError('light gun: not Sinclair\'s 128K ROMs')
        for a, b in self.rom_bytes.items():
            low[a:a + 3] = b
        low[FAR_LO:0x3D00] = self.page[FAR_LO - 0x2000:0x1D00]
        first = bytearray(zt.rom128_0())
        first[FAR_LO:FAR_HI] = self.page[FAR_LO - 0x2000:FAR_HI - 0x2000]
        self.images = bytes(first), bytes(low)
        self.regs = at.get('regs', REGBLOCK)
        self.edits = [(b, off, (zt.w16(at[name]) if op is None else bytes([op]) + zt.w16(at[name])) + bytes(max(0, n - 3))) for b, off, name, n, op in self.edits]
        for a, old, new in opt.pokes:
            b, off = self.phys(a)
            if snap.banks[b][off] != old:
                raise ValueError('%04X holds %02X, the notes say %02X' % (a, snap.banks[b][off], old))
            self.edits.append((b, off, bytes([new])))
        self.stops()

    def phys(self, a):
        """-> (bank, offset)."""
        if a < 0xC000:
            return (5, a - 0x4000) if a < 0x8000 else (2, a - 0x8000)
        if getattr(a, 'bank', None) is None:
            raise ValueError('light gun: %04X: this is a 128K program: say which bank, %d:%04X' % (a, self.top, a))
        return a.bank, a - 0xC000

    def view(self, a):
        """The 64K as it is when `a` is in."""
        if self.phys(a)[1] > 0x3FF8:
            raise ValueError('%04X: too near the end of its bank' % a)
        bank = getattr(a, 'bank', None)
        bank = self.top if bank is None else bank
        if bank not in self.views:
            self.views[bank] = list(zt.rom128_1()) + joy.snap_view(self.snap, bank)[0x4000:]
        return self.views[bank]

    def edit(self, a, name, n, op):
        b, off = self.phys(a)
        if any(b == q and off < o + k and o < off + n for q, o, _name, k, _op in self.edits):
            raise ValueError('%04X: two places overlap' % a)
        self.edits.append((b, off, name, n, op))

    def handlers(self):
        out = []
        for a in _handlers(self.snap, self.view(0x4000)):
            if a >= 0xC000:                                         # the table sends it there with this bank in
                a = At(a)
                a.bank = self.top
            out.append(a)
        return out

    def hooks(self):
        opt, pieces, same = self.opt, [], {}
        for n, s in enumerate(opt.sites):
            mem = self.view(s.at)
            if s.kind == 'spot':
                orig, ends = _whole(mem, s.at)
                pieces.append(('the routine at %04X' % s.at, _far(SPOT.replace('{0}', str(n)).replace('OWN', orig.hex()).replace(
                    'ON', 'NOP' if ends else 'JP $%04X' % (s.at + len(orig))).replace('FLIP', 'LD A,191 | SUB B | LD B,A' if s.up else 'NOP'))))
                self.edit(s.at, 'spot_%d' % n, max(3, len(orig)), 0xC3)
                continue
            lead = _reads(mem, s)
            b = bytes(mem[s.at:s.at + lead])
            orig, _ = mouse._span(mem, s.at, first=lead)
            key = (s.kind, s.reg, s.up, s.n, s.step, orig)
            if key not in same:
                same[key] = 'site_%d' % n
                pieces.append(('the read at %04X' % s.at, 'site_%d:\n%s' % (n, _far(_read(n, s, opt.gun, b, orig[lead:])))))
            self.edit(s.at, same[key], len(orig), 0xCD)
        if opt.bare:
            raise ValueError('light gun: `bare` is for 48K programs')
        ticks = opt.ticks or ([] if opt.vias or any(s.kind == 'px' for s in opt.sites) else self.handlers())
        for n, a in enumerate(ticks):
            if a == 0x38:
                pieces.append(('the interrupt', 'tick_rom: CALL gate | PUSH AF | PUSH HL | LD HL,($5C78) | JP $003D'))
                continue
            if a < 0x4000:
                raise ValueError('light gun: the tick at %04X is in the ROM' % a)
            orig, ends = _whole(self.view(a), a)
            pieces.append(('the tick at %04X' % a, 'tick_%d: CALL gate\ndb %s\n%s' % (n, orig.hex(), '' if ends else 'JP $%04X' % (a + len(orig)))))
            self.edit(a, 'tick_%d' % n, max(3, len(orig)), 0xC3)
        to = {}
        for a in opt.vias:
            b, off = self.phys(a)
            if off > 0x3FFE:
                raise ValueError('%04X: the word goes on into another bank' % a)
            to.setdefault(self.snap.banks[b][off] | self.snap.banks[b][off + 1] << 8, []).append(a)
        for n, (old, words) in enumerate(sorted(to.items())):
            if old < 0x4000:
                raise ValueError('light gun: the word at %04X is %04X, no routine of the game' % (words[0], old))
            pieces.append(('the interrupt at %04X' % old, 'via_%d: CALL gate\nJP $%04X' % (n, old)))
            for a in words:
                self.edit(a, 'via_%d' % n, 2, None)
        return pieces

    def stops(self):
        """The snapshot may not have stopped inside a place that changes."""
        snap, mem = self.snap, self.view(0x4000)
        words = [mem[(snap.sp + k) & 0xFFFF] | mem[(snap.sp + k + 1) & 0xFFFF] << 8 for k in range(0, 24, 2)]
        for w in [snap.pc] + (words if snap.pc < 0x4000 else []):
            if FAR_LO <= w < FAR_HI or 0x3C01 <= w < 0x3D00:
                raise ValueError('light gun: the snapshot stopped in the part of the ROM that the hooks take (%04X): take another' % w)
        for k, w in enumerate([snap.pc] + (words[:1] if snap.pc in _handlers_or_none(snap, mem) else [])):
            if self.rom1 and self.opt.key and w == KEY_SCAN + 2:     # stopped just after the key's read: read it once more
                if k:
                    for j, v in enumerate(zt.w16(KEY_SCAN)):
                        a = snap.sp + j
                        b = {1: 5, 2: 2}.get(a >> 14, self.top)
                        d = bytearray(snap.banks[b])
                        d[a & 0x3FFF] = v
                        snap.banks[b] = bytes(d)
                else:
                    snap.pc = KEY_SCAN
            for b, off, new in self.edits:
                if w >= 0x4000 and b == {1: 5, 2: 2}.get(w >> 14, self.top) and off < w & 0x3FFF < off + len(new) and new[0] in (0xCD, 0xC3):
                    raise ValueError('light gun: the snapshot stopped at %04X, inside a place that changes: take another' % w)

    def put(self):
        """The edits into the snapshot's banks."""
        for b, off, new in self.edits:
            d = bytearray(self.snap.banks[b])
            d[off:off + len(new)] = new
            self.snap.banks[b] = bytes(d)


class GunPatch(object):
    """For z80tonex.convert: the plain conversion with the build's own copy of the 48K ROM, its upper half in RAM (hooks and their values).
    128K: of both ROMs, none in RAM (Far)."""
    name = 'Light gun'
    uses_printer_buffer = False
    hook_page_data = b''
    setup_call = zt.STUB_ORG + 0x1000
    ram_slot1_after_alt = True

    def __init__(self, opt, aim=('normal', 'normal'), on=(False, False)):
        self.opt, self.aim, self.on = opt, aim, on
        self.slot1, self.altrom = (PAGE_HI, REGBLOCK), (0x2000, 0x4000)
        self.stub_extra = (zt.nextreg(0x34, 0) + zt.nextreg(0x37, 0) + zt.nextreg(0x38, 0) + b'\x01\x3B\x30\xAF\xED\x79' +      # sprite 0, pattern 0
                           b'\x21' + zt.w16(self.setup_call + 64) + b'\x01\x5B\x00\xED\xB3' + zt.nextreg(0x15, 0x03) + b'\xC9')
        self.stub_extra = self.stub_extra.ljust(64, b'\x00') + _sight()
        self.page, self.extra_banks, self.altrom_low = b'', {}, (PAGE_LO, b'')

    def apply(self, snap):
        if snap.is128:
            return self.apply128(snap)
        mem = joy.snap_view(snap)
        self.tail_addr, self.max_tail = _tail(snap, mem), TAIL if _tail(snap, mem) else None
        code, edits, rom38, self.at = make(snap, mem, self.opt, self.aim, self.on)
        rom = bytearray(zt.rom48())
        if set(rom[ORG:ORG + len(code)]) != {0xFF}:
            raise ValueError('light gun: the ROM\'s free bytes are not free')
        rom[ORG:ORG + len(code)] = code
        if rom38:
            if bytes(rom[0x38:0x3D]) != b'\xF5\xE5\x2A\x78\x5C':
                raise ValueError('light gun: not Sinclair\'s ROM')
            rom[0x38:0x3B] = rom38
        if self.opt.key:
            if bytes(rom[KEY_SCAN:KEY_SCAN + 3]) != b'\xED\x78\x2F':
                raise ValueError('light gun: not Sinclair\'s ROM')
            rom[KEY_SCAN:KEY_SCAN + 3] = b'\xCD' + zt.w16(self.at['key'])
            for w in _waiting(snap, mem):                             # stopped just after the key's read: read it once more
                if w[1] == KEY_SCAN + 2:
                    w[0](KEY_SCAN)
        for a, b in edits:
            for _put, w in _waiting(snap, mem):
                if a < w < a + len(b) and b[0] in (0xCD, 0xC3):
                    raise ValueError('light gun: the snapshot stopped at %04X, inside the read at %04X: take another' % (w, a))
        for a, b in edits:
            mem[a:a + len(b)] = list(b)
        self.page, self.altrom_low = bytes(rom[0x2000:]), (PAGE_LO, bytes(rom[:0x2000]))
        self.extra_banks = {PAGE_LO // 2: self.altrom_low[1] + bytes(8192), PAGE_HI // 2: self.page + bytes(8192)}
        for b, lo in ((0, 0xC000), (5, 0x4000), (2, 0x8000)):
            snap.banks[b] = bytes(mem[lo:lo + 0x4000])

    def apply128(self, snap):
        far = Far(snap, self.opt, self.aim, self.on)
        far.put()
        self.at, self.page, self.images, self.rom_bytes, self.rom128 = far.at, far.page, far.images, far.rom_bytes, True
        self.slot1, self.ram_slot1_after_alt, self.altrom_low = (PAGE_HI, far.regs), False, None
        self.altrom, self.altrom0 = (FAR_LO, 0x3D00), (FAR_LO, FAR_HI)
        self.tail_in_rom, self.tail_in_rom0, self.tail_addr = TAIL_AT, TAIL_END, TAIL_AT if far.rom1 else None
        self.uses_printer_buffer = self.keep_printer_buffer = True   # the 128K's own paging code is there, and NextZXOS writes over it
        self.extra_banks = {PAGE_HI // 2: self.page + bytes(8192)}
        own = self.stub_extra[:64].rstrip(b'\x00')
        own = own[:-1] + zt.nextreg(0x16, 0x80) + zt.nextreg(0x17, 0x60) + zt.nextreg(0x30, 0) + own[-1:]
        self.stub_extra = own.ljust(64, b'\x00') + _sight()


class _Port(object):
    def __init__(self, value):
        self.value, self.reads = value, []

    def read_port(self, regs, port):
        if port != 0x253B:                                          # a Next register: a hook's own business
            self.reads.append(port)
        return self.value

    def write_port(self, regs, port, value, *x):
        if port != 0x243B:                                          # only the choice of a Next register to read
            raise ValueError('a hook writes port %04X' % port)


_SIM = []


def _simulator(mem, regs, tracer):
    """One SkoolKit simulator, used again and again: making one costs more than a run. Its memory is a copy of mem."""
    from skoolkit import simutils
    from skoolkit.simulator import Simulator
    if not _SIM:
        _SIM.append(Simulator([0] * 65536))
    sim = _SIM[0]
    sim.memory[:] = mem
    sim.registers[:] = simutils.get_registers(dict(regs), None, False)
    sim.set_tracer(tracer)
    return sim


def _run(mem, start, stop, value, regs):
    """Run from `start` to `stop` -> (registers without R, PC and the clock, the memory written, the ports read)."""
    port = _Port(value)
    sim = _simulator(mem, dict(regs, PC=start), port)
    for _ in range(400):
        sim.run()
        if sim.registers[24] == stop:
            break
    else:
        raise ValueError('from %04X: never back at %04X' % (start, stop))
    m, sp = sim.memory, sim.registers[12]
    now = [(a, m[a]) for a in range(0x3800, 0x10000) if m[a] != mem[a] and not sp - 16 <= a < sp]
    return list(sim.registers[:12]), sp, now, port.reads


VALUES = [dict(A=0x5A, F=0x00, BC=0x7FFE, DE=0x3412, HL=0x9007, IX=0x9100, IY=0x9200),
          dict(A=0xA5, F=0xFF, BC=0xFFFD, DE=0x00C0, HL=0xA8FF, IX=0x9180, IY=0x9280)]


def prove(z80, text):
    """Every read of a program, hooked and with both aims off, beside the program's own code: the same registers, flags, memory and ports, for
    several port values. -> (places, runs). ValueError names the first one that differs."""
    opt, snap = parse(text), zt.Z80Snapshot(z80) if isinstance(z80, str) else z80
    if snap.is128:
        return _prove128(snap, opt)
    plain = joy.snap_view(snap)
    for a, _old, new in opt.pokes:                                  # both sides with the gun chosen
        plain[a] = new
    patch = GunPatch(opt)
    patch.apply(snap)
    mem, runs = joy.snap_view(snap), 0
    rom = patch.altrom_low[1] + patch.page
    mem[:0x4000] = list(rom)
    plain[:0x4000] = list(zt.rom48())
    for s in opt.sites:
        if s.kind in ('fine', 'spot'):
            continue                                                # the refresh counter is never the same twice; a whole routine is no read
        runs += _same(plain, mem, s, mouse._span(plain, s.at, first=_lead(plain, s))[0])
    return len(opt.sites), runs


def _same(plain, mem, s, orig):
    runs = 0
    for value in (0x00, 0xFF, 0x10, 0xEF, 0x24, 0xBF):
        for regs in VALUES:
            regs = dict(regs, SP=0x5BF0)
            a = _run(plain, s.at, s.at + len(orig), value, regs)
            b = _run(mem, s.at, s.at + len(orig), value, regs)
            runs += 1
            if a != b:
                raise ValueError('%04X with port value %02X: the original gives %s, the hook %s' % (s.at, value, a, b))
    return runs


def _prove128(snap, opt):
    """prove for a 128K program: each read in its own bank, with ROM 0 in and with ROM 1."""
    old, runs, patch = Far(snap, opt, ('normal', 'normal'), (False, False)), 0, GunPatch(opt)
    banks, old.views = dict(snap.banks), {}
    for a, _old, new in opt.pokes:                                  # both sides with the gun chosen
        b, off = old.phys(a)
        snap.banks[b] = bytes(snap.banks[b][:off]) + bytes([new]) + bytes(snap.banks[b][off + 1:])
    before = {_where(s.at): list(old.view(s.at)) for s in opt.sites}
    snap.banks = banks
    patch.apply(snap)
    for s in opt.sites:
        if s.kind in ('fine', 'spot'):
            continue
        plain, bank = before[_where(s.at)], getattr(s.at, 'bank', None)
        mem = joy.snap_view(snap, bank)
        for rom, own in zip(patch.images, (zt.rom128_0(), zt.rom128_1())):
            plain[:0x4000], mem[:0x4000] = list(own), list(rom)
            runs += _same(plain, mem, s, mouse._span(plain, s.at, first=_lead(plain, s))[0])
    return len(opt.sites), runs


def build(z80, out, text, aim=('normal', 'normal'), on=(False, False)):
    """A gun game's snapshot -> a .nex with the hooks in, aiming off unless `on` (mouse, joystick). -> its size"""
    patch = GunPatch(parse(text), aim, on)
    zt.convert(z80, out, quiet=True, patch=patch)
    with open(out, 'rb') as h:
        data = zt.automap_off(h.read())
    with open(out, 'wb') as h:
        h.write(data)
    return len(data)


# ------------------------------------------------------------------------------------------- the player's patch
TICKS = (('Aim with mouse', 'm_on', 1, 'The mouse moves the sight, left button fires'),
         ('Faster mouse', 'm_scale', MOUSE_SPEED['fast'], 'The sight moves twice as far'),
         ('Aim with joystick', 'j_on', 1, 'The joystick moves the sight, fire shoots'),
         ('Faster joystick', 'j_max', JOY_SPEED['fast'], 'The sight speeds up more while the stick is held'))


def controls(opt):
    """What the player presses, for the patch's notes: the button from the line, then its `say` parts."""
    hand, key = 'the left mouse button or the joystick button', opt.key and opt.key.upper()
    if GUNS[opt.gun][1] is not None or any(s.kind == 'trigger' for s in opt.sites):
        first = 'fire with %s' % hand + (', which presses %s too' % key if key else '')
    elif any(s.kind == 'px' for s in opt.sites):
        first = '%s is the pen\'s button' % hand
    else:
        first = '%s presses %s' % (hand, key) if key else ''
    return 'Controls: %s.' % '. '.join(x for x in [first] + opt.say if x) if first or opt.say else ''


def offer(z80, out, text, title=None):
    """The .nxc of a gun game, both aims off and four ticks: each changes one byte of the hooks. Every choice is applied and read back."""
    import tempfile
    from . import newfeat, nxc, nxcout
    nxc.ZX0_DIR = nxcout.zx0_dir()
    with open(z80, 'rb') as h:
        game = h.read()
    with tempfile.TemporaryDirectory(dir=os.path.dirname(os.path.abspath(out))) as d:
        base = os.path.join(d, 'off.nex')
        build(z80, base, text)
        with open(base, 'rb') as h:
            data = h.read()
        snap = zt.Z80Snapshot(z80)
        patch, argv, want = GunPatch(parse(text)), [], {}
        patch.apply(snap)
        at = patch.at
        speeds = zt.w16(MOUSE_SPEED['normal'] << 8) + zt.w16(JOY_SPEED['normal'] << 8)        # the four settings as built
        code = data.find(speeds + bytes([0, 0, 0x80, 0x60]))
        if code < 0 or data.count(speeds + bytes([0, 0, 0x80, 0x60])) != 1:
            raise ValueError('light gun: the settings were not found in the build')
        for n, (name, label, value, _help) in enumerate(TICKS):
            b = bytearray(data)
            b[code + at[label] - at['m_on']] = value
            f = os.path.join(d, 'tick%d.nex' % n)
            with open(f, 'wb') as h:
                h.write(b)
            argv += ['--toggle', '%s=%s' % (name, f)]
            want[name] = bytes(b)
        nxcout._run(nxc, ['make', base, z80, '-o', out, '--fix-label', 'Light gun support'] + (['--title', title] if title else []) + argv)
    with open(out, 'rb') as h:
        f = h.read()
    keys = controls(patch.opt)
    if keys:
        had = nxc.text_fields(f, b'INF1').get('notes', '')
        f = nxc.set_field(f, game, 'notes', ' '.join(x for x in (had, keys) if x))
    f = newfeat.tell(f, game, [FEATURE])
    f = nxc.set_help(f, game, {'toggle_%d' % (n + 1): t[3] for n, t in enumerate(TICKS)})
    if keys not in nxc.text_fields(f, b'INF1').get('notes', ''):
        raise ValueError('light gun: the patch does not tell the keys')
    if nxc.apply(f, game=game) != data or any(nxc.apply(f, game=game, toggles=[k]) != v for k, v in want.items()):
        raise ValueError('light gun: the patch does not give back its builds')
    with open(out, 'wb') as h:
        h.write(f)
    return len(f)


PORTS = {0x1F: 'joystick or gunstick', 0xDF: 'stack or gunstick', 0x3F: 'pen', 0xFE: 'keys, sinclair, pen-ear or pen-key'}


def look(mem, first=0x5B00, last=0xFFF0):
    """The places that may read a gun or a pen -> [(address, port or None, what follows)]. Leads for a person to read, no more."""
    out, d = [], joy._dis(mem)
    for a in range(first, last):
        if mem[a] == 0xDB and mem[a + 1] in (0x1F, 0xDF, 0x3F) or mem[a] == 0xED and mem[a + 1] in (0x40, 0x48, 0x50, 0x58, 0x60, 0x68, 0x78):
            i = d.disassemble(a + 2, a + 3, 'h')[0]
            op = i.operation.upper()
            if op.startswith(('AND ', 'BIT ', 'RRA', 'RRCA', 'RLA', 'RLCA', 'CPL', 'XOR ', 'OR ', 'CP ')):
                out.append((a, mem[a + 1] if mem[a] == 0xDB else None, op))
    return out


# ------------------------------------------------------------------------------------------- the check, on made-up programs
class _Ports(object):
    def __init__(self, ports):
        self.ports = ports

    def read_port(self, regs, port):
        return self.ports.get(port, self.ports.get(port & 0xFF, 0xFF))

    def write_port(self, regs, port, value, *x):
        pass


def _go(mem, start, stop, ports, regs):
    """Run hooks, with the Next's own instructions that SkoolKit does not know done by hand -> (registers, {Next register: value})."""
    sim, seen = _simulator(mem, dict(regs, PC=start), _Ports(ports)), {}
    r, m = sim.registers, sim.memory
    for _ in range(3000):
        pc = r[24]
        if pc == stop:
            mem[:] = m
            return list(r), seen
        op = m[pc + 1] if m[pc] == 0xED else None
        if op == 0x94:                                              # PIXELAD
            y, x = r[4], r[5]
            r[6], r[7] = 0x40 | y >> 3 & 0x18 | y & 7, y << 2 & 0xE0 | x >> 3
        elif op == 0x30:                                            # MUL D,E
            r[4], r[5] = divmod(r[4] * r[5], 256)
        elif op == 0x95:                                            # SETAE
            r[0] = 0x80 >> (r[5] & 7)
        elif op in (0x91, 0x92):                                    # NEXTREG
            seen[m[pc + 2]] = m[pc + 3] if op == 0x91 else r[0]
        else:
            sim.run()
            continue
        r[24] = pc + {0x94: 2, 0x95: 2, 0x30: 2, 0x92: 3, 0x91: 4}[op]
    raise ValueError('the made-up program did not come back')


class _Snap(object):
    is128, im, i, sp, port7ffd = False, 1, 0x3F, 0xBF00, 0

    def __init__(self, code):
        self.pc, mem = 0x9000, bytearray(65536)
        for a, b in code.items():
            mem[a:a + len(b)] = b
        self.banks = {5: bytes(mem[0x4000:0x8000]), 2: bytes(mem[0x8000:0xC000]), 0: bytes(mem[0xC000:])}


READS = bytes.fromhex('ED78E630C9')                                 # IN A,(C) | AND 30 | RET
_LINE = 'gun %s; trigger 8000; lit 8010; row 8020 E up 6; col 8030 D down A0 /8; count 8040 9000 6'


def _demo(gun='aux', extra='', line=_LINE):
    code = {0x8000 + 16 * n: READS for n in range(5)}
    code[0x8050] = bytes.fromhex('ED5F214000')                      # LD A,R | LD HL,0040
    code[0x8060] = bytes.fromhex('ED40CB40C9')                      # IN B,(C) | BIT 0,B
    code[0x8070] = bytes.fromhex('F53E01F1C9')                      # an interrupt's routine: PUSH AF | LD A,1 | POP AF | RET
    snap, opt = _Snap(code), parse(line % gun + extra)
    patch = GunPatch(opt)
    patch.apply(snap)
    mem = joy.snap_view(snap)
    mem[:0x4000] = list(patch.altrom_low[1] + patch.page)
    return snap, patch, mem


def selfcheck(off=True):
    """Made-up programs only, 48K and 128K -> problems. off False: 48K, without the part that no fault of the hooks' own text can change."""
    bad = selfcheck48(off)
    if off:
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            try:
                selfcheck128(d)
            except (ValueError, RuntimeError) as e:
                bad.append(str(e))
    return bad


def selfcheck48(off=True):
    bad, regs = [], dict(A=0, F=0, BC=0xFFFD, DE=0, HL=0x7000, IX=0, IY=0, SP=0xBF00)

    def want(ok, what):
        if not ok:
            bad.append('lightgun: ' + what)

    def refuses(f, *a):
        try:
            f(*a)
        except ValueError:
            return
        bad.append('lightgun: %r was taken' % (a,))

    # 1. aims off: every read is the program's own
    for gun in GUNS if off else ():
        try:
            line = _LINE if GUNS[gun][1] is not None else 'gun %s; pen 8060 L up 0'
            code = {0x8000 + 16 * n: READS for n in range(5)}
            code[0x8060] = bytes.fromhex('ED40CB40C9')
            prove(_Snap(code), line % gun)
        except ValueError as e:
            want(False, 'aims off, %s: %s' % (gun, e))
    # 2. aims on: what each kind of read answers
    for gun, (idle, tb, tv, lb, lv) in GUNS.items():
        if tb is None:
            _s, p, mem = _demo(gun, line='gun %s; pen 8060 L up 0')
            for pixel, attr in ((0x10, 7), (0x10, 4), (0, 0x20), (0, 7), (0x10, 2), (0, 0x10), (0x10, 0x38)):
                lit = attr in (7, 4) and pixel or attr == 0x20
                for line_no in (99, 100):
                    m = list(mem)
                    m[p.at['on']], m[p.at['aim_x']], m[p.at['aim_y']] = 1, 83, 100
                    m[0x4000 + (100 >> 6) * 2048 + (100 & 7) * 256 + (100 >> 3 & 7) * 32 + 10] = pixel
                    m[0x5800 + (100 >> 3) * 32 + 10] = attr
                    r, _ = _go(m, 0x8060, 0x8064, {}, dict(regs, HL=0x7000 + line_no))
                    want((r[2] >> lb & 1 == lv) == bool(lit and line_no == 100), '%s: pixel %02X colours %02X, line %d answers %02X' % (gun, pixel, attr, line_no, r[2]))
            continue
        _s, p, mem = _demo(gun)

        def ask(at, fire=0, x=83, y=100, pixel=0x10, attr=0x07, de=0, key=0xFF):
            m = list(mem)
            m[p.at['on']], m[p.at['fire']], m[p.at['aim_x']], m[p.at['aim_y']] = 1, fire, x, y
            m[0x4000 + (y >> 6) * 2048 + (y & 7) * 256 + (y >> 3 & 7) * 32 + (x >> 3)] = pixel
            m[0x5800 + (y >> 3) * 32 + (x >> 3)] = attr
            # past the read and the AND that moved with it: take the answer in E's place, before the mask
            full = p.at['site_%d' % ((at - 0x8000) // 16)]
            r, _ = _go(m, full, 0x7FFE, {0xFFFD: key}, dict(regs, SP=0xBEFC, D=de >> 8, E=de & 255))
            return r[0], m
        mask = 0x30
        _s, p, mem = _demo(gun)
        for a in range(ORG, END - 1):                               # the moved AND 30 lets every bit through for this test
            if mem[a] == 0xE6 and mem[a + 1] == mask and mem[a + 2] == 0xC9:
                mem[a + 1] = 0xFF
        for a in (0xBEFC, 0xBEFD):
            mem[a] = (0x7FFE >> 8 * (a - 0xBEFC)) & 255
        got = lambda v: (v >> tb & 1 == tv, v >> lb & 1 == lv)      # (trigger, light)
        want(got(ask(0x8000)[0]) == (False, False) and got(ask(0x8000, fire=3)[0]) == (True, False), '%s: the trigger' % gun)
        for pixel, attr, light in ((0x10, 0x07, True), (0x10, 0x01, False), (0, 0x07, False), (0x10, 0x02, False), (0, 0x10, False), (0, 0x38, True), (0xFF, 0x38, False), (0xFF, 0x06, True)):
            want(got(ask(0x8010, pixel=pixel, attr=attr)[0]) == (False, light), '%s: lit, pixels %02X colours %02X' % (gun, pixel, attr))
        for e, light in ((105, False), (106, True), (120, True), (3, False)):
            want(got(ask(0x8020, de=e)[0])[1] == light, '%s: row at %d' % (gun, e))
        for d_, light in ((0xA0 - 9, False), (0xA0 - 10, True), (0xA1, False)):
            want(got(ask(0x8030, de=d_ << 8)[0])[1] == light, '%s: col at %d' % (gun, d_))
        v, m = ask(0x8040)
        want(got(v)[1] and m[0x9000] == 3 * (100 >> 3) + 6 and not ask(0x8040, attr=0)[1][0x9000], '%s: the count' % gun)
    snap = _Snap({0x8000: bytes.fromhex('DBFECB47C9'), 0x8010: bytes.fromhex('ED682600C9')})      # a count in BC; IN L,(C) | LD H,0
    patch = GunPatch(parse('gun pen-ear; beam 8000; lit 8010'))
    patch.apply(snap)
    mem = joy.snap_view(snap)
    mem[:0x4000] = list(patch.altrom_low[1] + patch.page)
    for y in (0, 63, 64, 100, 191):
        for more, pixel in ((-300, 0x10), (0, 0x10), (300, 0x10), (0, 0)):
            m, count, meets = list(mem), 256 + 4 * y + more, 256 + 4 * y
            m[patch.at['on']], m[patch.at['aim_x']], m[patch.at['aim_y']] = 1, 83, y
            m[0x4000 + (y >> 6) * 2048 + (y & 7) * 256 + (y >> 3 & 7) * 32 + 10], m[0x5800 + (y >> 3) * 32 + 10] = pixel, 7
            r, _ = _go(m, 0x8000, 0x8004, {}, dict(regs, BC=count))
            want((not r[0] & 0x40) == (pixel > 0) and r[2] << 8 | r[3] == (meets if pixel else count) and (r[4], r[5], r[6], r[7]) == (0, 0, 0x70, 0), 'beam: line %d, count %d, pixel %02X' % (y, count, pixel))
            r, _ = _go(m, 0x8010, 0x8014, {}, dict(regs, BC=0x00FE))
            want(r[7] == (0xBF if pixel else 0xFF) and r[6] == 0 and r[2] << 8 | r[3] == 0xFE, 'IN L,(C): the answer in L')
    # a counter of its own, down; a routine that returns the place; a direct read of the button's key
    own = {0x8000: bytes.fromhex('DBFEE640C9'), 0x8010: bytes.fromhex('010000AFC9'), 0x8020: bytes.fromhex('DBFECB47C9')}
    prove(_Snap(own), 'gun pen-ear3; beam 8000 HL down 184 40; key enter 8020')
    for way in ('up', 'down'):
        snap = _Snap(own)
        patch = GunPatch(parse('gun pen-ear3; beam 8000 HL down 184 40; spot 8010 %s; key enter 8020' % way))
        patch.apply(snap)
        mem = joy.snap_view(snap)
        mem[:0x4000] = list(patch.altrom_low[1] + patch.page)
        for y, on, fire in ((0, 1, 8), (191, 1, 0), (77, 1, 1), (100, 0, 8)):
            m = list(mem)
            m[patch.at['on']], m[patch.at['aim_x']], m[patch.at['aim_y']], m[patch.at['fire']] = on, 201, y, fire
            m[0x4000 + (y >> 6) * 2048 + (y & 7) * 256 + (y >> 3 & 7) * 32 + 25], m[0x5800 + (y >> 3) * 32 + 25] = 0x40, 7
            r, _ = _go(m, 0x8000, 0x8004, {}, dict(regs, BC=0x1234, DE=0x5678))
            want(r[6] << 8 | r[7] == (0x184 - 2 * y if on else 0x7000) and r[2:6] == [0x12, 0x34, 0x56, 0x78], 'beam: HL down, line %d, aim %d' % (y, on))
            m[0xBEFC], m[0xBEFD] = 0xFE, 0x7F
            r, _ = _go(m, 0x8010, 0x7FFE, {}, dict(regs, F=1, BC=0x1234, SP=0xBEFC))
            place = (191 - y if way == 'up' else y) << 8 | 201
            want(r[2] << 8 | r[3] == (place if on else 0) and not r[1] & 1 and r[12] == 0xBEFE, 'spot: %s, line %d, aim %d' % (way, y, on))
            r, _ = _go(m, 0x8020, 0x8024, {}, regs)
            want((r[0] & 1 == 0) == (on > 0 and fire > 0) and r[0] | 1 == 0xFF, 'a key read of its own: fire %d, aim %d' % (fire, on))
    # a pen read whose count is worth 8 lines: light at a bright pixel once the count has come to its place, never at a dark one
    snap = _Snap({0x8000: bytes.fromhex('ED78E6102100'), 0x8010: READS})
    patch = GunPatch(parse('gun aux; trigger 8010; pen 8000 L down 28 /8'))
    patch.apply(snap)
    mem = joy.snap_view(snap)
    mem[:0x4000] = list(patch.altrom_low[1] + patch.page)
    for y, count, bright in ((63, 0x21, 1), (63, 0x20, 1), (63, 0x20, 0), (150, 0x17, 1), (150, 0x15, 1), (0, 0x50, 1), (0, 0x28, 1)):
        m = list(mem)
        m[patch.at['on']], m[patch.at['aim_x']], m[patch.at['aim_y']] = 1, 201, y
        m[0x4000 + (y >> 6) * 2048 + (y & 7) * 256 + (y >> 3 & 7) * 32 + 25], m[0x5800 + (y >> 3) * 32 + 25] = 0x40 * bright, 7
        r, _ = _go(m, 0x8000, 0x8004, {}, dict(regs, HL=count))
        want(r[0] == (0x10 if bright and count <= 0x28 and 0x28 - count >= y >> 3 else 0), 'pen /8: line %d at count %02X, bright %d: %02X' % (y, count, bright, r[0]))
    pens = {0x8000: bytes.fromhex('3E00DBBFC9'), 0x8010: bytes.fromhex('3E00DB7FC9'), 0x9000: b'\x47\x3B'}
    text = 'gun pen-place; px 8000 9000 1E; py 8010 9001 0'
    prove(_Snap(pens), text)
    snap = _Snap(pens)
    patch = GunPatch(parse(text))
    patch.apply(snap)
    mem = joy.snap_view(snap)
    mem[:0x4000] = list(patch.altrom_low[1] + patch.page)
    for x, y, fire in ((0, 0, 0), (255, 191, 8), (100, 77, 0), (31, 150, 1)):
        m = list(mem)
        m[patch.at['on']], m[patch.at['aim_x']], m[patch.at['aim_y']], m[patch.at['fire']] = 1, x, y, fire
        across, down = _go(m, 0x8000, 0x8004, {}, regs)[0][0], _go(m, 0x8010, 0x8014, {}, regs)[0][0]
        want(0 <= x - ((across - 0x1E) * 2 - 0x47) <= 1 and 0 <= y - ((down & 0x7F) * 2 - 0x3B) <= 1 and (down > 0x7F) == (fire > 0), 'px, py at %d, %d' % (x, y))
    low = joy.snap_view(_Snap(pens))
    code, edits, _, at = make(_Snap(pens), low, parse(text), org=0xE000)                              # the simulator writes nothing below 4000
    low[0xE000:0xE000 + len(code)] = code
    for a, b in edits:
        low[a:a + len(b)] = b
    for was, line, moved in ((0xFF, 0x10, 5), (0, 0x10, 0), (0x08, 0x10, 0), (0x09, 0x10, 5)):      # register 1F says 10, 1E bit 0 clear: 08 in halves
        m = list(low)
        m[at['m_on']], m[at['seen']], m[at['line_was']] = 1, 1, was
        _go(m, 0x8000, 0x8004, {0x253B: line, 0xFBDF: 5, 0xFFDF: 0, 0xFADF: 0xFF}, regs)
        want(m[at['aim_x']] == 0x80 + moved and m[at['line_was']] == 8, 'px: the frame once each time the beam comes round, from %02X' % was)
    # 3. the sight: mouse, joystick, click, walls
    snap, p, mem = _demo(extra='; fine 8050; tick 8070')
    fresh = _Snap({0x8000 + 16 * n: READS for n in range(5)} | {0x8050: bytes.fromhex('ED5F214000'), 0x8070: bytes.fromhex('F53E01F1C9')})
    code, edits, _rom, p.at = make(fresh, joy.snap_view(fresh), p.opt, org=0xE000)     # SkoolKit's simulator writes nothing below 4000
    mem[0xE000:0xE000 + len(code)] = list(code)
    for at_, b in edits:
        mem[at_:at_ + len(b)] = list(b)

    def frame(m, x=0, y=0, buttons=0xFF, stick=0):
        r, seen = _go(m, p.at['frame'], 0x7FFE, {0xFBDF: x, 0xFFDF: y, 0xFADF: buttons, 0x1F: stick}, dict(regs, SP=0xBEFC))
        return r, seen
    mem[0xBEFC], mem[0xBEFD] = 0xFE, 0x7F
    a = p.at

    def play(steps, mouse=0, scale=1, stick=0, top=4, x=128, y=96):
        m = list(mem)
        m[a['m_on']], m[a['m_scale']], m[a['j_on']], m[a['j_max']], m[a['aim_x']], m[a['aim_y']] = mouse, scale, stick, top, x, y
        for s in steps:
            _r, seen = frame(m, **s)
        return (m[a['aim_x']], m[a['aim_y']], m[a['fire']], m[a['on']]), seen
    want(play([dict(x=9, stick=0x1F)])[0] == (128, 96, 0, 0) and play([{}])[1][0x38] < 0x80, 'both aims off, and the sight moved or showed')
    want(play([dict(x=250, y=9), dict(x=4, y=12)], mouse=1)[0][:2] == (138, 93), 'the mouse, right and up')
    want(play([dict(x=250, y=9), dict(x=4, y=12)], mouse=1, scale=2)[0][:2] == (148, 90), 'the mouse, fast')
    want(play([{}, dict(x=3), dict(x=6)], mouse=1, scale=0)[0][0] == 131, 'the mouse, slow: a half count was lost')
    want(play([{}, dict(x=127, y=130)], mouse=1, x=200, y=100)[0][:2] == (255, 191) and
         play([{}, dict(x=129, y=127)], mouse=1, x=20, y=20)[0][:2] == (0, 0), 'the walls')
    want(play([dict(buttons=0xFD)], mouse=1)[0][2] == 8 and play([dict(buttons=0xFD)] + [{}] * 7, mouse=1)[0][2] == 1 and
         play([dict(buttons=0xFD)] + [{}] * 8, mouse=1)[0][2] == 0, 'a click lasts 8 frames')
    want(play([dict(buttons=0xFE)], mouse=1)[0][2] == 0, 'the right button fired')
    want(play([dict(stick=1)], stick=1)[0][:2] == (129, 96) and play([dict(stick=0x0A)], stick=1)[0][:2] == (127, 95) and
         play([dict(stick=4)], stick=1)[0][:2] == (128, 97), 'the joystick\'s directions')
    want(play([dict(stick=1)] * 40, stick=1, x=0)[0][0] == 6 * (1 + 2 + 3) + 22 * 4 and
         play([dict(stick=1)] * 40, stick=1, top=7, x=0)[0][0] == 6 * (1 + 2 + 3 + 4 + 5 + 6) + 4 * 7, 'the joystick gains speed')
    want(play([dict(stick=1)] * 12 + [{}, dict(stick=1)], stick=1, x=0)[0][0] == 6 * (1 + 2) + 1, 'the joystick starts slow again')
    want(play([dict(stick=0x10)], stick=1)[0][2] == 8 and play([dict(stick=0x10)], mouse=1)[0][2] == 0, 'the joystick\'s fire')
    s = play([{}], mouse=1, x=250, y=10)[1]
    want((s.get(0x35), s.get(0x37), s.get(0x36), s.get(0x38)) == (18, 1, 34, 0x80), 'the sprite\'s place: %s' % s)
    m = list(mem)
    m[a['on']], m[a['aim_x']] = 1, 200
    want(_go(m, 0x8050, 0x8055, {}, regs)[0][0] == 25 and _go(m, 0x8050, 0x8055, {}, regs)[0][7] == 0x40, 'fine: the sight\'s column')
    for f in (0, 1, 0x40, 0x41):                                     # aims off: the refresh counter itself, and its flags with the carry left alone
        m = list(mem)
        m[a['aim_x']] = 200
        one, two = (_go(m, 0x8050, 0x8055, {}, dict(regs, F=f, R=n))[0] for n in (0x10, 0x30))
        want(two[0] - one[0] == 0x20 and one[1] & 0xC1 == f & 1, 'fine: with both aims off it is not the program\'s own random value, F %02X' % f)
    r, _ = _go(list(mem), 0x8070, 0x7FFE, {}, dict(regs, SP=0xBEFC, A=0x55))
    want(r[0] == 0x55 and r[12] == 0xBEFE, 'the interrupt\'s own routine still runs')
    # a place with no stack to spare: with SP at 5C00 the words below it stay, and the answers are the same
    code = {0x8000: bytes.fromhex('ED78CB6F18FE'), 0x8010: READS, 0x8070: bytes.fromhex('F53E01F1C9')}
    bare = _Snap(code)
    opt = parse('gun aux; trigger 8000; lit 8010; tick 8070; bare 8000,8070')
    want(prove(_Snap(code), opt.text) == (2, 24), 'bare: prove')
    for org in (ORG, 0xE000):                                        # the frame's own stack must be RAM to SkoolKit too
        code, edits, _rom, at = make(bare, joy.snap_view(bare), opt, org=org)
        m = joy.snap_view(bare)
        m[org:org + len(code)] = list(code)
        for at_, b in edits:
            m[at_:at_ + len(b)] = list(b)
        for on, fire, port, a_ in ((1, 0, 0, 0xEF), (1, 8, 0, 0xCF), (0, 8, 0x5A, 0x5A)):
            m[at['on']], m[at['fire']], m[0x5BFE], m[0x5BFF] = on, fire, 0x11, 0x22
            r, _ = _go(m, 0x8000, 0x8004, {0xFFFD: port}, dict(regs, SP=0x5C00, F=1))
            want(r[0] == a_ and r[1] & 1 and r[12] == 0x5C00 and m[0x5BFE:0x5C00] == [0x11, 0x22], 'bare: the trigger, on %d fire %d: %s' % (on, fire, r))
    m[at['m_on']], m[0xBEFA:0xBEFE] = 1, [0x33, 0x44, 0xFE, 0x7F]
    r, _ = _go(m, 0x8070, 0x7FFE, {0xFADF: 0xFD}, dict(regs, SP=0xBEFC, A=0x55))
    want(r[0] == 0x55 and r[12] == 0xBEFE and m[at['fire']] == 8 and m[0xBEF4:0xBEFA] == [0] * 6, 'bare: the tick used the program\'s stack')
    refuses(parse, 'gun aux; trigger 8000; lit 8010; bare 8010')
    # 4. the button as a key, and a snapshot that stopped inside the read
    snap, p, mem = _demo(extra='; key enter')
    for half, fire, on, down in ((0xBFFE, 8, 1, True), (0xBFFE, 0, 1, False), (0xBFFE, 8, 0, False), (0x7FFE, 8, 1, False)):
        m = list(mem)
        m[p.at['on']], m[p.at['fire']] = on, fire
        r, _ = _go(m, KEY_SCAN, KEY_SCAN + 3, {}, dict(regs, BC=half))
        want((r[0] & 1 == 1) == down, 'the button as a key: %04X fire %d on %d' % (half, fire, on))
    snap = _Snap({0x8000 + 16 * n: READS for n in range(5)})
    snap.pc, snap.sp = 0x38, 0x9100
    snap.banks[2] = snap.banks[2][:0x1100] + zt.w16(KEY_SCAN + 2) + snap.banks[2][0x1102:]
    GunPatch(parse(_LINE % 'aux' + '; key enter')).apply(snap)
    want(snap.banks[2][0x1100:0x1102] == zt.w16(KEY_SCAN), 'a snapshot stopped in the key scan comes back into the hook\'s address')
    snap = _Snap({0x8000 + 16 * n: READS for n in range(5)})
    snap.pc = 0x8012
    refuses(GunPatch(parse(_LINE % 'aux')).apply, snap)
    # 5. lines that are wrong
    for t in ('gun aux; trigger 8000', 'trigger 8000; lit 8010', 'gun lamp; trigger 8000; lit 8010', 'gun aux; trigger 8000; lit 8000', 'gun aux; trigger 8000; row 8010',
              'gun aux; trigger 8000; lit 8010 E up 6', 'gun aux; trigger 8000; lit 1010', 'gun aux; trigger 8000; count 8010', 'gun aux; trigger 8000; lit 8010; key q',
              'gun pen-ear; beam 8000 DE up 0 40', 'gun pen-ear; beam 8000 HL down 184', 'gun pen-spot; trigger 8000; spot 8010', 'gun pen-ear; beam 8000; key enter 80'):
        refuses(parse, t)
    refuses(GunPatch(parse('gun aux; trigger 8000; lit 9010')).apply, _Snap({0x8000: READS}))
    refuses(GunPatch(parse(_LINE % 'aux' + '; set 8000:00>01')).apply, _Snap({0x8000 + 16 * n: READS for n in range(5)}))
    want([x[0] for x in look(joy.snap_view(_Snap({0x8000: READS, 0x8100: bytes.fromhex('DB1FE610')})))] == [0x8000, 0x8100], 'look')
    return bad


# ------------------------------------------------------------------------------------------- the same for made-up 128K programs, on a model of the Next
FLASH = bytes.fromhex('F53E01F1FBC9')                               # an interrupt's routine: PUSH AF | LD A,1 | POP AF | EI | RET
LINE128 = 'gun aux; trigger 8000,3:C100; lit 8010,4:C100; row 8020 E up 6; cell 8050 HL up 1; count 8040 9000 6; tick 8070,80D0'
DOTS = (100 >> 6) * 2048 + (100 & 7) * 256 + (100 >> 3 & 7) * 32 + 10, 0x1800 + (100 >> 3) * 32 + 10      # the sight's byte and colours at 83, 100


def _banks128(more=()):
    """Each bank a pattern of its own, the reads in banks 2, 3 and 4, an interrupt routine that pages and uses a hook itself at 8080."""
    banks = {b: bytearray((a * 31 + (a >> 8) * 7 + b * 59) & 255 for a in range(0x4000)) for b in range(8)}
    for b in (5, 7):
        banks[b][:0x1B00] = bytes(0x1B00)
    banks[5][0x1C00:0x1D00] = bytes(256)
    page = '01FD7F3E%02XED79'
    own = 'F5C5E5' + page % 0x04 + '01FDFFCD00C1320092' + page % 0x10 + 'E1C1F1C37080'      # bank 4, ROM 0 | its read at C100, kept at 9200 | back | the routine at 8070
    for b, a, code in [(2, 16 * n, READS) for n in range(6)] + [(2, 0x70, FLASH), (2, 0x80, bytes.fromhex(own)), (2, 0xD0, bytes.fromhex('AF3CC9')),
                                                               (3, 0x100, READS), (4, 0x100, READS), (2, 0x30FF, b'\x80\x80')] + list(more):
        banks[b][a:a + len(code)] = code
    return {b: bytes(d) for b, d in banks.items()}


def _write128(path, banks, port=0x10, pc=0x9100, sp=0xBF00, im=2, i=0xB0):
    h = bytearray(30)
    h[:13] = bytes([0x12, 0x34]) + zt.w16(0x5678) + zt.w16(0x9ABC) + bytes(2) + zt.w16(sp) + bytes([i, 0x21, 0])
    h[13:30] = zt.w16(0xDEF0) + bytes(range(0x41, 0x49)) + zt.w16(0x5C3A) + zt.w16(0x2468) + bytes([1, 1, im])
    ext = bytearray(54)
    ext[:4] = zt.w16(pc) + bytes([4, port])
    with open(path, 'wb') as f:
        f.write(bytes(h) + zt.w16(54) + bytes(ext) + b''.join(b'\xFF\xFF' + bytes([b + 3]) + banks[b] for b in range(8)))


class _Next128(object):
    """A build of a made-up program, started on nextboot's model of the Next: its own stub, ROM copies and paging."""

    def __init__(self, folder, line, on=(True, False), aim=('normal', 'normal'), banks=None, **state):
        from . import nextboot, z80n
        self.banks, self.ports, me = banks or _banks128(), {}, self
        z80, nex = os.path.join(folder, 'made.z80'), os.path.join(folder, 'made.nex')
        _write128(z80, self.banks, **state)
        build(z80, nex, line, aim, on)
        self.at = Far(zt.Z80Snapshot(z80), parse(line), aim, on).at

        class Ports(nextboot.NextPorts):
            def __init__(self, st, nextreg):
                nextboot.NextPorts.__init__(self, st, nextreg)
                me.io = self

            def read_port(self, regs, port):
                if port == 0x253B and self.st['sel'] == 0x69:
                    return 0x40 if self.st.get('shadow') else 0
                if port != 0x253B and port != 0x243B and (port in me.ports or port & 0xFF in me.ports):
                    return me.ports.get(port, me.ports.get(port & 0xFF))
                return nextboot.NextPorts.read_port(self, regs, port)
        self.st = nextboot.boot(nex, state.get('pc', 0x9100), nexload=True, ports=Ports)
        self.start, self.mem = list(self.st['R']), self.st['mem']
        self.sim = nextboot._rw_simulator()(self.mem, {})            # noqa: SLF001
        self.sim.low_writes = True
        z80n.install(self.sim, self.io.nextreg)
        self.sim.set_tracer(self.io)

    def page(self, v):
        self.io.write_port(None, 0x7FFD, v)

    def sight(self, x=83, y=100, fire=0):
        for r, name, v in ((0x16, 'aim_x', x), (0x17, 'aim_y', y), (0x30, 'fire', fire)):
            self.io.nextreg(r, v)
            self.st['pages'][PAGE_HI][self.at[name] - 0x2000] = v

    def dots(self, bank, pixel, attr):
        for at, v in zip(DOTS, (pixel, attr)):
            self.st['pages'][2 * bank][at] = v

    def call(self, pc, iff=0, hit=None, sp=0xBE00, **regs):
        """CALL pc, an interrupt (to 8080) taken before instruction number `hit` -> (registers, interrupts on, instructions)."""
        from skoolkit import simutils
        r, mem = self.sim.registers, self.mem
        r[:] = simutils.get_registers(dict(dict(A=0, F=0, BC=0xFFFD, DE=0, HL=0x7000, IX=0x1111, IY=0x5C3A, SP=sp - 2, PC=pc), **regs), None, False)
        mem[sp - 2], mem[sp - 1], r[26], n = 0xFE, 0x7F, iff, 0
        while r[24] != 0x7FFE or r[12] != sp:
            if n == hit and r[26]:
                r[12] -= 2
                mem[r[12]], mem[r[12] + 1] = r[24] & 255, r[24] >> 8
                r[24], r[26] = 0x8080, 0
            self.sim.opcodes[mem[r[24]]]()
            n += 1
            if n > 6000:
                raise ValueError('light gun: 128K: from %04X: it does not come back' % pc)
        if self.st['mmu'][1:3] != [0xFF, 10]:
            raise ValueError('light gun: 128K: from %04X: slots 1 and 2 left at %s' % (pc, self.st['mmu'][1:3]))
        return list(r[:12]), r[26], n


def selfcheck128(folder):
    """Made-up 128K programs, built and run on the model. ValueError names the first thing wrong."""
    def want(ok, what):
        if not ok:
            raise ValueError('light gun: 128K: ' + what)

    def refuses(what, f, *a, **k):
        try:
            f(*a, **k)
        except ValueError:
            return
        raise ValueError('light gun: 128K: %s was taken' % what)
    # 1. it starts as the snapshot says, with either ROM in and with the stack at the top, and only the named places are changed
    for state in (dict(port=0x13), dict(port=0x01), dict(port=0x04, sp=0xFE00)):
        g = _Next128(folder, LINE128, **state)
        sp = state.get('sp', 0xBF00)
        r = g.start
        want([r[k] for k in range(8)] == [0x12, 0x34, 0x56, 0x78, 0xDE, 0xF0, 0x9A, 0xBC] and r[12] == sp and r[14] == 0xB0 and r[26] == 1 and r[8:12] == [0x24, 0x68, 0x5C, 0x3A],
             'the registers at the start, %s: %s' % (state, r))
        want(g.st['p7ffd'] == state['port'] and g.st['mmu'] == [0xFF, 0xFF, 10, 11, 4, 5, 2 * (state['port'] & 7), 2 * (state['port'] & 7) + 1], 'the paging at the start')
        odd = [(b, a) for b in range(8) for a in range(0x4000) if (g.st['pages'][2 * b] + g.st['pages'][2 * b + 1])[a] != g.banks[b][a]
               and not (b == (2 if sp < 0xC000 else state['port'] & 7) and sp - 130 <= (a + (0x8000 if b == 2 else 0xC000)) < sp)]
        named = {(b, a + k) for b, a in ((2, 0), (3, 0x100), (2, 0x10), (4, 0x100), (2, 0x20), (2, 0x50), (2, 0x40), (2, 0x70), (2, 0xD0)) for k in range(6)}
        want(odd and set(odd) <= named, 'bytes changed that no place names: %s' % [x for x in odd if x not in named][:6])
    # 2. each read, with both ROMs and every bank in
    def light(a):
        return bool(a & 0x10)
    for on in ((True, False), (False, True)):
        g = _Next128(folder, LINE128, on=on)
        for rom in (0, 0x10):
            for bank in (0, 3, 4, 7):
                g.page(rom | bank)
                g.io.st['sel'] = 0x42
                for pixel, attr, lit in ((0x10, 7, True), (0x10, 1, False), (0, 0x38, True), (0, 7, False)):
                    g.dots(5, pixel, attr)
                    for fire in (0, 8):
                        g.sight(fire=fire)
                        for at, sees in ((0x8000, False), (0x8010, lit)) + (((0xC100, False),) if bank == 3 else ((0xC100, lit),) if bank == 4 else ()):
                            r = g.call(at)[0]
                            want(light(r[0]) == sees and (r[0] & 0x20 == 0) == (fire > 0) and r[2:12] == [0xFF, 0xFD, 0, 0, 0x70, 0, 0x11, 0x11, 0x5C, 0x3A],
                                 'the read at %04X, ROM %d, bank %d, fire %d: %s' % (at, rom > 0, bank, fire, r))
                want(light(g.call(0x8020, DE=105)[0][0]) is False and light(g.call(0x8020, DE=106)[0][0]) is True, 'row')
                cell = 0x5800 + (100 >> 3) * 32 + (83 >> 3)
                want([light(g.call(0x8050, HL=cell + k)[0][0]) for k in (-1, 0, 1, 2, 33, 257)] == [False, False, True, False, False, False], 'cell')
                want(g.io.st['sel'] == 0x42, 'the Next\'s register that the program had chosen is another')
    # 3. bank 7's screen is the one shown
    for shown, other in ((7, 5), (5, 7)):
        g.dots(shown, 0x10, 7), g.dots(other, 0, 0)
        g.page(0x10 | (8 if shown == 7 else 0))
        g.sight()
        for iff in (0, 1):
            a = g.call(0x8010, iff=iff)
            g.dots(shown, 0, 0), g.dots(other, 0x10, 7)
            b = g.call(0x8010, iff=iff)
            want(light(a[0][0]) and not light(b[0][0]) and a[1] == b[1] == iff, 'bank %d\'s screen, interrupts %d' % (shown, iff))
            g.dots(shown, 0x10, 7), g.dots(other, 0, 0)
    # 4. the frame's work, from the interrupt and from a main loop
    g = _Next128(folder, LINE128)
    for rom in (0, 0x10):
        for at, iff in ((0x8070, 0), (0x80D0, 0), (0x80D0, 1)):
            g.page(rom | 3)
            g.io.st['sel'] = 0x42
            g.ports = {0xFBDF: 10, 0xFFDF: 20, 0xFADF: 0xFF}
            g.call(at, iff=iff)
            x, y = g.st['nr'][0x16], g.st['nr'][0x17]
            g.ports = {0xFBDF: 15, 0xFFDF: 23, 0xFADF: 0xFD}
            r, ints, _n = g.call(at, iff=iff, A=0x55)
            nr = g.st['nr']
            want((nr[0x16], nr[0x17], nr[0x30]) == (x + 5, y - 3, 8) and (nr[0x35], nr[0x36], nr[0x38]) == (x + 29 & 255, y + 21, 0x80), 'the sight\'s step, %04X' % at)
            want(ints == (1 if at == 0x8070 else iff) and g.io.st['sel'] == 0x42 and r[2:12] == [0xFF, 0xFD, 0, 0, 0x70, 0, 0x11, 0x11, 0x5C, 0x3A] and
                 r[0] == (0x55 if at == 0x8070 else 1), 'the program\'s own routine at %04X' % at)
    # 5. an interrupt at any moment, that pages another bank and ROM 0, reads the gun and moves the sight's frame on
    g.ports = {0xFBDF: 15, 0xFFDF: 23, 0xFADF: 0xFF}
    for shown in (5, 7):
        for at in (0x8010, 0x8050, 0x80D0):
            hit = -1
            while hit is not None:
                g.mem[0x8097] = 0x10 | (8 if shown == 7 else 0)      # what the interrupt pages back
                g.page(g.mem[0x8097])
                g.dots(5, 0x10 if shown == 5 else 0, 7), g.dots(7, 0x10 if shown == 7 else 0, 7)
                g.sight()
                r, ints, n = g.call(at, iff=1, hit=hit, HL=0x598B)
                if hit == -1:
                    first = r, ints
                want((r, ints) == first and g.io.st['p7ffd'] & 7 == 0, 'an interrupt before instruction %d of %04X: %s, without it %s' % (hit, at, (r, ints), first))
                want(hit == -1 or light(g.mem[0x9200]) == (shown == 5), 'the read of an interrupt before instruction %d of %04X' % (hit, at))
                g.mem[0x9200] = 0x10 if shown == 5 else 0
                hit = hit + 1 if hit < n else None
    # 6. aims off, IM 1, the button as a key, the number pad and Renumber that the hooks took the place of
    for rom in (0, 0x10):
        banks = _banks128()
        z80 = os.path.join(folder, 'made.z80')
        _write128(z80, banks, port=rom)
        want(prove(z80, LINE128) == (7, 168), 'prove')
    fine = _banks128([(2, 0x60, bytes.fromhex('ED5F214000C9'))])    # LD A,R | LD HL,0040 | RET
    for on in ((False, False), (True, False)):
        g = _Next128(folder, 'gun aux; trigger 8000; lit 3:C100; fine 8060', on=on, banks=fine)
        for rom in (0, 0x10):
            g.page(rom)
            g.sight(x=200)
            one, two = (g.call(0x8060, F=1, R=n)[0] for n in (0x10, 0x30))
            want(one[0] == two[0] == 25 if on[0] else two[0] - one[0] == 0x20 and one[1] & 0xC1 == 1, 'fine, aims %s, ROM %d' % (on, rom > 0))
    g = _Next128(folder, 'gun aux; trigger 8000; lit 3:C100; key enter', im=1, i=0x3F)
    g.sight(fire=8)
    g.ports = {0xBFFE: 0xFF, 0xFADF: 0xFF, 0xFBDF: 0, 0xFFDF: 0}
    g.mem[0x7FFE - 2], g.mem[0x7FFE - 1] = 0, 0
    want([g.call(0x028E)[0][k] for k in (5,)] == [0x21], 'the button as a key')          # ENTER's code from KEY-SCAN
    for flag, left in ((0, 7), (0x10, 6)):                          # with the 128K's mode bit the number pad is asked; the click wears off
        g.mem[0x5C3B], g.mem[0x5C78] = flag, 7
        r, ints, _n = g.call(0x0038)
        want(g.mem[0x5C78] == 8 and ints and g.st['nr'][0x30] == left, 'the interrupt in ROM 1')
    g.page(0)
    want(not g.call(FAR_LO, F=1)[0][1] & 1, 'Renumber')
    # 7. what the player is told
    told = [controls(parse(t)) for t in ('gun aux; trigger 8000; lit 8010; say 7 and 6 move in the menu.; say SPACE starts', 'gun pen; pen 8000 L up 0; key enter',
                                         'gun pen; pen 8000 L up 0', 'gun pen-place; px 8000 9000 1E; py 8010 9001 0')]
    hand = 'the left mouse button or the joystick button'
    want(told == ['Controls: fire with %s. 7 and 6 move in the menu. SPACE starts.' % hand, 'Controls: %s presses ENTER.' % hand, '',
                  'Controls: %s is the pen\'s button.' % hand],
         'the keys told: %s' % told)
    refuses('an empty say', parse, 'gun aux; trigger 8000; lit 8010; say')
    # 8. what it cannot do is refused
    refuses('no bank', _Next128, folder, LINE128.replace('3:C100', 'C100'))
    for t in ('gun aux; trigger 8000; lit 5:C100', 'gun aux; trigger 8000; lit 3:8010', 'gun aux; trigger 8000; cell 8010 E up 1', 'gun aux; trigger 8000; cell 8010 HL down 1'):
        refuses(t, parse, t)
    refuses('a bank in a 48K program', GunPatch(parse('gun aux; trigger 8000; lit 3:C100')).apply, _Snap({0x8000: READS, 0xC100: READS}))
    refuses('a stop in the ROM part that changes', _Next128, folder, LINE128, pc=0x3890)
    refuses('a stop inside a read', _Next128, folder, LINE128, pc=0x8002)
    refuses('a place over the end of a bank', _Next128, folder, LINE128 + '; tick 3:FFFE')
    refuses('more than fits', _Next128, folder, 'gun aux; trigger 8000; row ' + '; row '.join('%04X E up %X' % (0x8400 + 8 * n, n + 1) for n in range(9)),
            banks=_banks128([(2, 0x400 + 8 * n, READS) for n in range(9)]))


# the same kind of fault in the 128K part's text
FAULTS128 = (('ASKS', 'OUT (C),D', 'NOP'), ('ASKS', 'LD A,$17', 'LD A,$16'), ('ISN', 'LD HL,j_on', 'LD HL,m_on'), ('GATE', 'DI |', 'NOP |'), ('GATE', '| EI', '| NOP'),
             ('GATE', 'JP PO,g_off', 'NOP'), ('GATE', 'nextreg $51,$FF', 'NOP'), ('PEEK', 'AND $40', 'AND $00'), ('PEEK', 'DI |', 'NOP |'), ('PEEK', 'nextreg $52,$0A', 'NOP'),
             ('PEEK', 'RET PO |', ''), ('CELL', 'INC A', 'NOP'), ('CELL', 'LD E,A | LD D,0', 'LD DE,0'), ('SHARE', 'nextreg $17,A', 'NOP'))


# one instruction of the hooks changed, that the check must see: (which text, old, new)
FAULTS = (('FRAME', 'XOR A | SUB D | LD D,A                                     ;', 'XOR A                                     ;'),
          ('FRAME', 'LD (HL),8', 'LD (HL),1'), ('FRAME', 'CPL | AND 2', 'CPL | AND 1'), ('FRAME', 'RES 0,D | ', ''), ('FRAME', 'JR C,top | CP E', 'CP E'),
          ('FRAME', 'JR C,put | XOR A', 'JR put'), ('FRAME', 'LD (hold),A', 'LD A,A'), ('FRAME', 'LD A,0 | RLA', 'LD A,0'),
          ('FRAME', 'BIT 2,D |', 'BIT 1,D |'), ('FRAME', 'BIT 5,D', 'BIT 4,D'), ('PIXEL', 'AND 4', 'AND 2'), ('PIXEL', 'RRCA | RRCA | RRCA                 ', 'RRCA                 '),
          ('FRAME', 'JR Z,hide', 'NOP'), ('PACED', 'CALL C,frame', 'CALL frame'), ('PACED', 'LD (HL),A | CALL', 'LD A,A | CALL'),
          ('BEAM', 'TURN', 'ADD HL,DE'), ('BEAM', 'RR E\nKEEP', 'NOP\nKEEP'), ('SPOT', 'FLIP', 'NOP'), ('SPOT', 'XOR A | RET', 'SCF | RET'),
          ('BARE', 'JR Z,own_{0}', 'NOP'), ('BARE', 'LD A,(on) | INC A | DEC A', 'LD A,(on) | OR A'), ('BARE', 'LD A,(fire)', 'PUSH AF | POP AF | LD A,(fire)'),
          ('OWN_STACK', 'LD SP,own_sp', 'NOP'))


def faults():
    """Each of FAULTS put in: selfcheck() must complain -> the ones it missed."""
    import tempfile
    missed = []
    for name, old, new in FAULTS + FAULTS128:
        text = globals()[name]
        if text.count(old) != 1:
            missed.append('fault %r is not in %s once' % (old, name))
            continue
        globals()[name] = text.replace(old, new)
        try:
            if (name, old, new) in FAULTS128:
                with tempfile.TemporaryDirectory() as d:
                    selfcheck128(d)
                missed.append('128K, not seen: %s: %r -> %r' % (name, old, new))
            elif not selfcheck(off=False):
                missed.append('not seen: %r -> %r' % (old, new))
        except (ValueError, RuntimeError):
            pass
        finally:
            globals()[name] = text
    return missed


def main(argv):
    if argv == ['selfcheck']:
        bad = selfcheck() + faults()
        print('\n'.join(bad) or 'light gun: ok')
        return 1 if bad else 0
    if len(argv) == 2 and argv[0] == 'look':
        snap = zt.Z80Snapshot(argv[1])
        found = [('', x) for x in look(joy.snap_view(snap), last=0xC000 if snap.is128 else 0xFFF0)]
        for b in (0, 1, 3, 4, 6, 7) if snap.is128 else ():
            found += [('%d:' % b, x) for x in look(joy.snap_view(snap, b), 0xC000)]
        for bank, (a, port, op) in found:
            print('%s%04X  %s ; %s   %s' % (bank, a, 'IN r,(C)' if port is None else 'IN A,(%02X)' % port, op, PORTS.get(port, '')))
        return 0
    if len(argv) >= 4 and argv[0] == 'nxc':
        print('%s (%d bytes)' % (argv[2], offer(argv[1], argv[2], argv[3], ' '.join(argv[4:]) or None)))
        return 0
    if len(argv) >= 4 and argv[0] == 'build':
        text = open(argv[3], encoding='utf-8').read() if os.path.exists(argv[3]) else argv[3]
        more = argv[4:]
        aim = [next((w.split('=')[1] for w in more if w.startswith(k + '=')), 'normal') for k in ('mouse', 'joystick')]
        on = [any(w == k or w.startswith(k + '=') for w in more) for k in ('mouse', 'joystick')]
        print('%s (%d bytes)' % (argv[2], build(argv[1], argv[2], text, aim, on)))
        return 0
    if len(argv) == 3 and argv[0] == 'prove':
        print('%d places, %d runs: with both aims off every read is the program\'s own' % prove(argv[1], argv[2]))
        return 0
    print(__doc__)
    return 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
