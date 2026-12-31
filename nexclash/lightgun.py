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
  via     words that hold the interrupt routine's address, instead of `tick`: a game that changes its routine loads it from several places
  set     bytes that choose the gun, if any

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
KINDS = ('trigger', 'lit', 'row', 'col', 'pen', 'beam', 'fine')            # `count`, `px` and `py` have a form of their own


KEYS = {'enter': 0xBF, 'space': 0x7F, '1': 0xF7}                       # the key's half row, its bit 0
KEY_SCAN = 0x0296                                           # the ROM's KEY-SCAN: IN A,(C) | CPL


class Site(object):
    def __init__(self, kind, at, reg=None, up=True, n=0, step=1):
        self.kind, self.at, self.reg, self.up, self.n, self.step = kind, at, reg, up, n, step


class Option(object):
    def __init__(self, gun, sites, ticks, vias, pokes, text, key=None):
        self.gun, self.sites, self.ticks, self.vias, self.pokes, self.text, self.key = gun, sites, ticks, vias, pokes, text, key


def parse(text):
    """The notes line's text -> Option. ValueError names the problem."""
    t = ' '.join(text.replace('0x', '').split())
    gun, sites, ticks, vias, pokes, key = None, [], [], [], [], None
    for p in (x.strip() for x in t.split(';')):
        k, _, rest = p.partition(' ')
        m = re.match(r'([0-9A-Fa-f]{4}(?:,[0-9A-Fa-f]{4})*)(?: ([A-EHL]) (up|down) ([0-9A-Fa-f]{1,2})(?: /(8|32))?)?$', rest)
        if k == 'gun' and rest in GUNS and gun is None:
            gun = rest
        elif k == 'key' and key is None and re.match(r'(%s)( [0-9A-Fa-f]{4}(,[0-9A-Fa-f]{4})*)?$' % '|'.join(KEYS), rest):
            key, _, own = rest.partition(' ')
            sites += [Site('key', int(a, 16)) for a in own.split(',') if a]
        elif k == 'set':
            pokes += mouse._pokes(rest.lower())
        elif k in ('tick', 'via') and m and not m[2]:
            (ticks if k == 'tick' else vias).extend(int(a, 16) for a in m[1].split(','))
        elif k in ('count', 'px', 'py') and re.match(r'[0-9A-Fa-f]{4} [0-9A-Fa-f]{4} [0-9A-Fa-f]{1,2}$', rest):
            a, word, n = (int(x, 16) for x in rest.split())
            sites.append(Site(k, a, word, True, n))
        elif k == 'beam' and re.match(r'[0-9A-Fa-f]{4}( (BC|HL) (up|down) [0-9A-Fa-f]{1,4} [0-9A-Fa-f]{1,2})?$', rest):
            w = rest.split() + ['BC', 'up', '100', '80'][5 * (' ' in rest):]
            sites.append(Site(k, int(w[0], 16), w[1], w[2] == 'up', int(w[3], 16), int(w[4], 16)))
        elif k == 'spot' and re.match(r'[0-9A-Fa-f]{4} (up|down)$', rest):
            sites.append(Site(k, int(rest[:4], 16), 'BC', rest.endswith('up')))
        elif k in KINDS and k != 'beam' and m and bool(m[2]) == (k in ('row', 'col', 'pen')):
            for a in m[1].split(','):
                sites.append(Site(k, int(a, 16), m[2], m[3] == 'up', int(m[4] or '0', 16), int(m[5] or 1)))
        else:
            raise ValueError('light gun %r: not a part (docs/LIGHTGUN.md)' % p)
    if gun is None or not any(s.kind == 'trigger' for s in sites) and GUNS[gun][1] is not None or not any(s.kind in ('lit', 'row', 'count', 'pen', 'beam', 'px', 'spot') for s in sites):
        raise ValueError('light gun: gun, a trigger and a light read are needed')
    at = [s.at for s in sites]
    if len(set(at)) != len(at) or min(at) < 0x4000:
        raise ValueError('light gun: a read is named twice, or lies in the ROM')
    return Option(gun, sites, ticks, vias, pokes, t, key)


# ------------------------------------------------------------------------------------------- a small two-pass assembler over SkoolKit's
def _asm(org, text):
    """Z80 text (labels `name:`, `;` comments, `nextreg N,A`, `nextreg N,V`, `db ...` in hex) -> (bytes, {label: address})."""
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
    for last in (False, True):
        out = bytearray()
        for name, op in lines:
            here = org + len(out)
            if name:
                labels[name] = here
                continue
            if op.startswith('db ') or op == 'db':
                out += bytes.fromhex(op[2:])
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


# the counter goes straight to the count at which the beam meets the sight: FIRST + line x RATE / 32
BEAM = """CALL pixel | JR Z,past_{0} | PUSH DE | LD A,(aim_y) | LD D,A | LD E,RATE | db ED 30
SRL D | RR E | SRL D | RR E | SRL D | RR E | SRL D | RR E | SRL D | RR E
KEEP | LD HL,FIRST | TURN | GIVE | POP DE | XOR A | INC A
past_{0}:"""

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
    if s.kind == 'count':
        return 'CALL lit | JR Z,miss_{0} | LD A,(aim_y) | RRCA | RRCA | RRCA | AND $1F | LD D,A | ADD A,A | ADD A,D | ADD A,%d | LD ($%04X),A | OR A\nmiss_{0}:' % (s.n, s.reg)
    if s.kind == 'beam':                                            # the counter goes straight to the count at which the beam meets the sight
        pair, two = s.reg == 'BC', 'ADD HL,DE' if s.up else 'OR A | SBC HL,DE'
        return BEAM.replace('RATE', '%d' % s.step).replace('KEEP', 'PUSH HL' if pair else 'NOP').replace('FIRST', '%d' % s.n).replace(
            'TURN', two).replace('GIVE', 'LD B,H | LD C,L | POP HL' if pair else 'NOP')
    get = 'LD A,%s | SUB $%02X' % (s.reg, s.n) if s.up else 'LD A,$%02X | SUB %s' % (s.n, s.reg)
    if s.kind == 'pen':
        return 'CALL pixel | JR Z,past_{0} | ' + _light(Site('row', s.at, s.reg, s.up, s.n))
    shift = {1: '', 8: ' | RRCA | RRCA | RRCA | AND $1F', 32: ' | RLCA | RLCA | RLCA | AND 7'}[s.step]
    # line reached so far in D, the sight's in A: light when D >= A; a negative line is dark
    return '%s | JR C,dark_{0} | LD D,A | LD A,(aim_%s)%s | SUB D | JR Z,seen_{0} | CCF | SBC A,A | INC A | JR past_{0}\ndark_{0}: XOR A | JR past_{0}\nseen_{0}: INC A\npast_{0}:' % (
        get, 'x' if s.kind == 'col' else 'y', shift)


def _read(n, s, gun, port, moved):
    """One read's hook. port: the read's own bytes; moved: the whole instructions after it that made room. Every register comes back as the read
    leaves it, but A (and F, which the moved ones or the game's next test set)."""
    if s.kind == 'fine':
        return 'LD A,(on) | OR A | LD A,R | JR Z,rest_%d | LD A,(aim_x) | RRCA | RRCA | RRCA | AND $1F\nrest_%d: db %s\nRET' % (n, n, moved.hex())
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


def make(snap, mem, opt, aim=('normal', 'normal'), on=(False, False), org=ORG):
    """-> (the hooks' bytes for ORG (org: elsewhere, for the check), [(address, bytes)] for the game's memory, the ROM's new bytes at 0038 or None)."""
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
        b = bytes(mem[s.at:s.at + 2])
        if not (b == b'\xED\x5F' if s.kind == 'fine' else b[0] == 0xDB or _lead(mem, s) == 4 or b in (b'\xED\x78', b'\xED\x40', b'\xED\x68')):
            raise ValueError('%04X: no such read there' % s.at)
        lead = _lead(mem, s)
        b = bytes(mem[s.at:s.at + lead])
        orig, _ = mouse._span(mem, s.at, first=lead)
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
        text.append('tick_%d: CALL frame\ndb %s\n%s' % (n, orig.hex(), '' if ends else 'JP $%04X' % (a + len(orig))))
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
    if placed:
        text.append(PACED)
    if opt.key:
        text.append('key: IN A,(C) | CPL | PUSH HL | LD L,A | LD A,B | CP $%02X | JR NZ,key_up | LD A,(on) | OR A | JR Z,key_up | LD A,(fire) | OR A | JR Z,key_up\n'
                    'SET 0,L\nkey_up: LD A,L | POP HL | RET' % KEYS[opt.key])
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


class GunPatch(object):
    """For z80tonex.convert: the plain conversion with the build's own copy of the 48K ROM, its upper half in RAM (hooks and their values)."""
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
            raise ValueError('light gun: 48K programs only so far')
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
        orig = mouse._span(plain, s.at, first=_lead(plain, s))[0]
        for value in (0x00, 0xFF, 0x10, 0xEF, 0x24, 0xBF):
            for regs in VALUES:
                regs = dict(regs, SP=0x5BF0)
                a = _run(plain, s.at, s.at + len(orig), value, regs)
                b = _run(mem, s.at, s.at + len(orig), value, regs)
                runs += 1
                if a != b:
                    raise ValueError('%04X with port value %02X: the original gives %s, the hook %s' % (s.at, value, a, b))
    return len(opt.sites), runs


def build(z80, out, text, aim=('normal', 'normal'), on=(False, False)):
    """A 48K gun game's snapshot -> a .nex with the hooks in, aiming off unless `on` (mouse, joystick). -> its size"""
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
        at, argv, want = make(snap, joy.snap_view(snap), parse(text))[3], [], {}
        speeds = zt.w16(MOUSE_SPEED['normal'] << 8) + zt.w16(JOY_SPEED['normal'] << 8)        # the four settings as built
        code = data.find(speeds + bytes([0, 0, 0x80, 0x60]))
        if code < 0 or data.count(speeds + bytes([0, 0, 0x80, 0x60])) != 1:
            raise ValueError('light gun: the settings were not found in the build')
        for n, (name, label, value, _help) in enumerate(TICKS):
            b = bytearray(data)
            b[code + at[label] - ORG] = value
            f = os.path.join(d, 'tick%d.nex' % n)
            with open(f, 'wb') as h:
                h.write(b)
            argv += ['--toggle', '%s=%s' % (name, f)]
            want[name] = bytes(b)
        nxcout._run(nxc, ['make', base, z80, '-o', out, '--fix-label', 'Light gun support'] + (['--title', title] if title else []) + argv)
    with open(out, 'rb') as h:
        f = h.read()
    f = newfeat.tell(f, game, [FEATURE])
    f = nxc.set_help(f, game, {'toggle_%d' % (n + 1): t[3] for n, t in enumerate(TICKS)})
    if nxc.apply(f, game=game) != data or any(nxc.apply(f, game=game, toggles=[k]) != v for k, v in want.items()):
        raise ValueError('light gun: the patch does not give back its builds')
    with open(out, 'wb') as h:
        h.write(f)
    return len(f)


PORTS = {0x1F: 'joystick or gunstick', 0xDF: 'stack or gunstick', 0x3F: 'pen', 0xFE: 'keys, sinclair, pen-ear or pen-key'}


def look(mem):
    """The places that may read a gun or a pen -> [(address, port or None, what follows)]. Leads for a person to read, no more."""
    out, d = [], joy._dis(mem)
    for a in range(0x5B00, 0xFFF0):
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
    """Made-up programs only -> problems. off False: without the part that no fault of the hooks' own text can change."""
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
    r, _ = _go(list(mem), 0x8070, 0x7FFE, {}, dict(regs, SP=0xBEFC, A=0x55))
    want(r[0] == 0x55 and r[12] == 0xBEFE, 'the interrupt\'s own routine still runs')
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


# one instruction of the hooks changed, that the check must see: (which text, old, new)
FAULTS = (('FRAME', 'XOR A | SUB D | LD D,A                                     ;', 'XOR A                                     ;'),
          ('FRAME', 'LD (HL),8', 'LD (HL),1'), ('FRAME', 'CPL | AND 2', 'CPL | AND 1'), ('FRAME', 'RES 0,D | ', ''), ('FRAME', 'JR C,top | CP E', 'CP E'),
          ('FRAME', 'JR C,put | XOR A', 'JR put'), ('FRAME', 'LD (hold),A', 'LD A,A'), ('FRAME', 'LD A,0 | RLA', 'LD A,0'),
          ('FRAME', 'BIT 2,D |', 'BIT 1,D |'), ('FRAME', 'BIT 5,D', 'BIT 4,D'), ('PIXEL', 'AND 4', 'AND 2'), ('PIXEL', 'RRCA | RRCA | RRCA                 ', 'RRCA                 '),
          ('FRAME', 'JR Z,hide', 'NOP'), ('PACED', 'CALL C,frame', 'CALL frame'), ('PACED', 'LD (HL),A | CALL', 'LD A,A | CALL'),
          ('BEAM', 'TURN', 'ADD HL,DE'), ('BEAM', 'RR E\nKEEP', 'NOP\nKEEP'), ('SPOT', 'FLIP', 'NOP'), ('SPOT', 'XOR A | RET', 'SCF | RET'))


def faults():
    """Each of FAULTS put in: selfcheck() must complain -> the ones it missed."""
    missed = []
    for name, old, new in FAULTS:
        text = globals()[name]
        if text.count(old) != 1:
            missed.append('fault %r is not in %s once' % (old, name))
            continue
        globals()[name] = text.replace(old, new)
        try:
            if not selfcheck(off=False):
                missed.append('not seen: %r -> %r' % (old, new))
        except ValueError:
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
        for a, port, op in look(joy.snap_view(zt.Z80Snapshot(argv[1]))):
            print('%04X  %s ; %s   %s' % (a, 'IN r,(C)' if port is None else 'IN A,(%02X)' % port, op, PORTS.get(port, '')))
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
