"""The Next's PS/2 mouse in a Spectrum game: an NXC option any engine can expose (shared plumbing, no game in it; docs/MOUSE.md).

The Next answers as a Kempston mouse, so a game that reads one needs no emulation. Routes, the notes line `- Mouse: ROUTE: evidence`:

  own                            the game reads a Kempston mouse and the player chooses it in the game: nothing is built
  switch 79B2:00>01[,...]        the game reads one behind a switch its menu does not offer: the option's build sets the bytes; parts of a patch
                                 (buttons, wheel) may follow after a `;`
  patch x 8E2D a limit 18; left 848A (9595)|10; org EBA4; ram EBA0
                                 a game with a pointer or a bat and no mouse: hooks add the mouse where the game moves it
  amx x AAC8 y AAD1 tick AAF0 buttons AAFC [init AA79] [limit 40]; set 87FF:00>04; org 5B40; ram 5BB6
                                 the program drives an AMX mouse: each frame the Next's counts are given to its own two step routines
  none                           no option (keys only, or no use for one)

Parts of a patch, all numbers hex, `;` between them:
  x|y SITE a [limit N] [/2|/4|*2] [flip]          SITE: the register A holds this pass's signed step; the mouse's step is added, the game's
                                                  own walls hold. limit: the most it adds a pass (default 18); the rest waits for the next pass
  x|y SITE (ADDR) LO..HI [limit N] [/2|/4|*2] [flip]   the position byte at ADDR, kept inside LO..HI
  x|y SITE (ADDR) LO..HI-(ADDR2) ...              the last place is HI less the byte at ADDR2: a bat whose width changes, its right edge at HI
  ... by 2|4|8 (after the limit, no scale)        whole steps of N only, for a figure the game shows at every Nth place alone; the rest waits
  left|right|middle SITE (ADDR)|MASK  or  (ADDR)&MASK   button held: the bits are set, or cleared, after the code at SITE ran
  wheel up|down SITE (ADDR)|MASK [hold N]         one notch of the wheel (up = away from you) is one press: the bits are set for N passes
                                                  (default 2) and left alone for N, then the next notch; also &MASK
  left|right|middle SITE (ADDR)=HELD/UP           a game that keeps no input byte: ADDR is HELD while the button is held, UP (its own value) if not
  page NN                                         org and ram at 0x2000-0x3FFF, in the engine's own Next page NN, which its build keeps there
                                                  whenever the game runs; only bytes that are zero in the build are taken
  org ADDR; ram ADDR                              where the hooks go and 6 bytes for them, 3 more for each wheel part: both free RAM, 128K:
                                                  0x4000-0xBFFF, or to 0xFFFF with the part `never pages` (the game's 7FFD stays as in the snapshot)
                                                  or `paged back` (its interrupt and sound calls page another bank and put the snapshot's back)
Buttons and wheel parts may share one SITE: one hook does them all in the order written.
SITE: whole instructions from there on (3 bytes or more) move into the hook: none may jump, touch the stack, or be jumped into past the first.

Parts of `amx`: x, y = the routines the two step interrupts run (IN A,(1F) / IN A,(3F) in them), tick = the one the frame's own interrupt runs
(the vector at 0x??FF), buttons = every IN A,(DF); init = the routine
that starts the mouse, called from the button read while IM 2 is not on yet (a snapshot taken past the program's own start of it); limit: the most steps an axis a frame
(default 40), the rest is dropped; set: bytes that choose the AMX mouse, if any.

Without a mouse nothing moves: the counters stand still and the buttons read as up. `python -m nexclash.mouse look|trial|build|selfcheck`.
"""
import re
import sys

from . import joystick as joy

FACTS = (
    ('X at 0x?BDF (0xFBDF), Y at 0x?FDF (0xFFDF), wheel and buttons at 0x?ADF (0xFADF): address lines 11-8 and the low byte decide, lines '
     '15-12 are not looked at', 'core source (zxnext.vhd port_fadf / fbdf / ffdf); not seen on a board with a mouse'),
    ('X counts up to the right, Y counts up when the mouse goes up; both wrap at 8 bits: a step is the difference of two reads',
     'core ports.txt; the readers of Black Raven and Lemmings subtract Y the same way'),
    ('buttons: 0 = pressed; bit 0 right, 1 left, 2 middle; bit 3 is always 1; bits 7-4 the wheel, wrapping',
     'core source: the port inverts the mouse circuit\'s 1 = pressed. ports.txt and the Next manual say 1 = pressed, against the source and '
     'against Black Raven\'s reader, which inverts the port'),
    ('no mouse: X = Y = 0 and the buttons up', 'core source (the counters\' reset values)'),
    ('NR 0x83 bit 5 enables the three ports (1 after a reset; no build writes it); NR 0x0A bits 1:0 = speed (reset 01), bit 3 swaps left and '
     'right: the user\'s own settings, left alone', 'core nextreg.txt'),
    ('AMX mouse: a Z80 PIO; each step interrupts in IM 2 through a vector of its own, and IN A,(1F) (X) or IN A,(3F) (Y) then gives bit 0 = 0 for a '
     'step right or up, 1 for left or down; IN A,(DF) bits 7-5 the buttons, 0 = pressed', 'read in the mouse code of OCP Art Studio and AMX Art; '
     'the Advanced Art Studio reads the Kempston counters in the same places with the same directions. Which of bits 7-5 is which button: BUTTON_AMX'),
    ('the PS/2 socket must be set to Mouse in the Next\'s own settings (the default from core 3.00)', 'the Next manual, 3rd ed.'),
)
PORT = {'x': 0xFBDF, 'y': 0xFFDF, 'buttons': 0xFADF}
BUTTON = {'right': 1, 'left': 2, 'middle': 4}             # port 0xFADF, 0 = pressed
WHEEL = ('wheel up', 'wheel down')                        # bits 7-4 of the same port; the count rises as the wheel turns to you (core ps2_mouse.v adds the PS/2 Z)
BUTTON_AMX = {'right': 5, 'middle': 6, 'left': 7}          # port 0xDF bits
NOTE_KEY = '- Mouse:'
MENU = 'Mouse'
ROUTES = ('own', 'switch', 'patch', 'amx', 'none')
RAM = 6                                                   # R, a byte, X seen, last X, Y seen, last Y
WHEEL_RAM, HOLD = 3, 2                                    # seen, last count, passes left of the press and its gap
LIMIT = 0x18
SLOT1 = (0x2000, 0x4000)                                  # where an engine's own page stands (`page NN`)
AMX_RAM, AMX_LIMIT = 4, 0x40                             # X seen, last X, Y seen, last Y
FEATURE = 'Mouse support: an option, off by default'


class Part(object):
    """One hook: what ('x', 'y' or a button), at, form ('a', 'mem', 'set', 'clear', 'call'), addr, lo, hi, limit, shift, flip, mask, hold."""

    def __init__(self, what, at, form, **k):
        self.what, self.at, self.form = what, at, form
        self.addr, self.lo, self.hi, self.move = k.get('addr'), k.get('lo'), k.get('hi'), k.get('move')
        self.limit, self.shift, self.flip, self.mask = k.get('limit', LIMIT), k.get('shift', 0), k.get('flip', False), k.get('mask')
        self.hold, self.up = k.get('hold', HOLD), k.get('up')
        self.less, self.grid = k.get('less'), k.get('grid', 1)


class Option(object):
    def __init__(self, route, pokes=(), parts=(), org=None, ram=None, text=''):
        self.route, self.pokes, self.parts, self.org, self.ram, self.text = route, list(pokes), list(parts), org, ram, text
        self.amx, self.limit, self.still = {}, AMX_LIMIT, None            # still: 'never pages' or 'paged back'
        self.page = None

    def ram_size(self):
        return RAM + WHEEL_RAM * sum(p.what in WHEEL for p in self.parts)


_MOVE = re.compile(r'(x|y) ([0-9a-f]{4}) (?:(a)|\(([0-9a-f]{4})\) ([0-9a-f]{1,2})\.\.([0-9a-f]{1,2})(?:-\(([0-9a-f]{4})\))?)'
                   r'(?: move ([0-9a-f]{4}))?(?: limit ([0-9a-f]{1,2}))?(?: (/2|/4|\*2|by [248]))?( flip)?$')
_CALL = re.compile(r'(wheel up|wheel down) ([0-9a-f]{4}) call ([0-9a-f]{4})$')
_PRESS = re.compile(r'((?:left|right|middle)(?:\+(?:left|right|middle))*|wheel up|wheel down) ([0-9a-f]{4}) \(([0-9a-f]{4})\)(?:([|&])([0-9a-f]{1,2})(?: hold ([0-9a-f]{1,2}))?|=([0-9a-f]{1,2})/([0-9a-f]{1,2}))$')


def _pokes(text):
    pokes = []
    for p in text.split(','):
        m = re.match(r'\s*([0-9a-f]{4}):([0-9a-f]{2})>([0-9a-f]{2})\s*$', p)
        if not m:
            raise ValueError('mouse switch %r: ADDR:OLD>NEW, all hex' % p)
        pokes.append(tuple(int(x, 16) for x in m.groups()))
    return pokes


def _parse_amx(rest, text):
    parts = [x.strip() for x in rest.split(';')]
    m = re.match(r'x ([0-9a-f]{4}) y ([0-9a-f]{4}) tick ([0-9a-f]{4}) buttons ([0-9a-f]{4}(?:,[0-9a-f]{4})*)(?: init ([0-9a-f]{4}))?(?: limit ([0-9a-f]{1,2}))?$', parts[0])
    if not m:
        raise ValueError('mouse amx %r: x ADDR y ADDR tick ADDR buttons ADDR[,ADDR] [init ADDR] [limit N]' % parts[0])
    opt, seen = Option('amx', text=text), set()
    opt.amx = dict(zip(('x', 'y', 'tick'), (int(v, 16) for v in m.groups()[:3])))
    opt.amx['buttons'] = tuple(int(v, 16) for v in m.group(4).split(','))
    opt.amx['init'] = int(m.group(5), 16) if m.group(5) else None
    opt.limit = int(m.group(6), 16) if m.group(6) else AMX_LIMIT
    if not 1 <= opt.limit <= 0x7F or len(set(opt.amx.values())) != 5:
        raise ValueError('mouse amx: limit 1..7F, different addresses')
    for p in parts[1:]:
        k, _, v = p.partition(' ')
        if k in seen or k not in ('org', 'ram', 'set') or (k != 'set' and not re.match('[0-9a-f]{4}$', v)):
            raise ValueError('mouse amx: %r is no part (docs/MOUSE.md)' % p)
        seen.add(k)
        if k == 'set':
            opt.pokes = _pokes(v)
        else:
            setattr(opt, k, int(v, 16))
    if opt.org is None or opt.ram is None:
        raise ValueError('mouse amx: org ADDR and ram ADDR are missing')
    return opt


def parse(text):
    """The route's text -> Option. ValueError names the problem."""
    t = ' '.join(text.lower().replace('0x', '').split())
    route, _, rest = t.partition(' ')
    if route not in ROUTES:
        raise ValueError('mouse option %r: one of %s' % (text, ' | '.join(ROUTES)))
    if route in ('own', 'none'):
        if rest:
            raise ValueError('mouse option %r: %s takes nothing after it' % (text, route))
        return Option(route, text=t)
    pokes = []
    if route == 'switch':
        first, more, rest = rest.partition(';')
        pokes = _pokes(first)
        if not more:
            return Option(route, pokes=pokes, text=t)
    if route == 'amx':
        return _parse_amx(rest, t)
    parts, place, still = [], {}, None
    for p in (x.strip() for x in rest.split(';')):
        m, b, c, o = _MOVE.match(p), _PRESS.match(p), _CALL.match(p), re.match(r'(?:(org|ram) ([0-9a-f]{4})|(page) ([0-9a-f]{2}))$', p)
        if m:
            w, at, a, addr, lo, hi, less, move, limit, scale, flip = m.groups()
            grid = int(scale[3:]) if (scale or '').startswith('by') else 1
            if a and move:
                raise ValueError('mouse patch %r: move only with (ADDR) LO..HI' % p)
            k = dict(limit=int(limit, 16) if limit else LIMIT, shift={'/2': 1, '/4': 2, '*2': -1}.get(scale, 0), flip=bool(flip), grid=grid)
            if not a:
                k.update(addr=int(addr, 16), lo=int(lo, 16), hi=int(hi, 16), move=int(move, 16) if move else None, less=int(less, 16) if less else None)
                if k['lo'] >= k['hi']:
                    raise ValueError('mouse patch %r: LO..HI, the lower first' % p)
            if not max(grid, 1 << max(k['shift'], 0)) <= k['limit'] <= 0x3F:
                raise ValueError('mouse patch %r: limit 1..3F, and at least one step of the scale' % p)
            parts.append(Part(w, int(at, 16), 'a' if a else 'mem', **k))
        elif b:
            w, at, addr, op, mask, n, held, up = b.groups()
            if held and (w in WHEEL or int(held, 16) == int(up, 16)):
                raise ValueError('mouse patch %r: =HELD/UP is for the buttons, two different values' % p)
            n = int(n, 16) if n else HOLD
            if b.group(6) and w not in WHEEL or not 1 <= n <= 0x40:
                raise ValueError('mouse patch %r: hold 1..40, for the wheel only' % p)
            parts.append(Part(w, int(at, 16), {'|': 'set', '&': 'clear', None: 'byte'}[op], addr=int(addr, 16), mask=int(mask or held, 16), hold=n,
                              up=int(up, 16) if up else None))
        elif c:
            parts.append(Part(c.group(1), int(c.group(2), 16), 'call', addr=int(c.group(3), 16), hold=1))
        elif p in ('never pages', 'paged back'):
            still = p
        elif o:
            place[o.group(1) or o.group(3)] = int(o.group(2) or o.group(4), 16)
        else:
            raise ValueError('mouse patch: %r is no part (docs/MOUSE.md)' % p)
    whats = [p.what for p in parts]
    if not parts or len({w for w in whats if w not in PORT}) != sum(w not in PORT for w in whats) or any(p.at == q.at for p in parts if p.what in PORT for q in parts if q is not p):
        raise ValueError('mouse patch: one part each for a button and a way of the wheel; x and y at sites of their own')
    if route == 'switch' and any(p.what in PORT for p in parts):
        raise ValueError('mouse switch: the game moves by its own reader, only buttons and the wheel may follow')
    if not {'org', 'ram'} <= set(place):
        raise ValueError('mouse patch: org ADDR and ram ADDR are missing')
    opt = Option(route, pokes=pokes, parts=parts, org=place['org'], ram=place['ram'], text=t)
    opt.still, opt.page = still, place.get('page')
    if still and opt.page is not None:
        raise ValueError('mouse patch: `page` and `%s` do not go together: with a page the hooks need no paged memory' % still)
    for p in parts:
        if p.form == 'byte' and any(p.addr in (q.addr, q.move) for q in parts if q is not p):
            raise ValueError('mouse patch: %04X is written by two parts; =HELD/UP needs a byte of its own (one key for several buttons: left+right)' % p.addr)
    if opt.page is not None and not (opt.page <= 0xDF and all(SLOT1[0] <= v < SLOT1[1] for v in (opt.org, opt.ram))):
        raise ValueError('mouse patch: with a page NN (at most DF), org and ram lie at 2000-3FFF')
    return opt


def setting(notes):
    """The notes' `- Mouse:` line -> (Option or None, evidence or the problem); None, '' without one."""
    for line in (notes or '').splitlines():
        if line.startswith(NOTE_KEY):
            v, cut = line[len(NOTE_KEY):].strip(), None
            m = re.match(r'(own|none)\b|(switch|patch|amx)\s', v)
            if m:
                cut = v.find(': ')
            route, why = (v, '') if cut is None or cut < 0 else (v[:cut], v[cut + 2:].strip())
            try:
                return parse(route), why
            except ValueError as e:
                return None, str(e)
    return None, ''


# ------------------------------------------------------------------------------------------- the hooks
def _w(v):
    return bytes([v & 255, v >> 8 & 255])


def _span(mem, at, first=0):
    """Whole instructions from `at` until >= 3 bytes -> (bytes, their R steps). ValueError: one cannot run from a hook."""
    d, a, out, m1 = joy._dis(mem), at + first, bytearray(mem[at:at + first]), 0      # first: bytes the hook replaces, not runs
    while len(out) < 3:
        i = d.disassemble(a, a + 1, 'h')[0]
        op = i.operation.upper()
        if op.startswith(('DEFB', 'DEFW', 'DEFM', 'DEFS')) or any(
                op.startswith(x) or (x.startswith('EX') and x in op) for x in joy._BAD_OPS) or 'SP' in op:
            raise ValueError('%04X: %s cannot run inside a hook; choose another site' % (a, i.operation))
        out += bytes(i.bytes)
        m1 += joy._m1s(i.bytes)
        a += len(i.bytes)
    return bytes(out), m1


def _step(p, ram):
    """D = the step this pass, taken off the mouse's count; HL, A, E and F used. The rest over the limit stays for the next pass, but not of a
    move of 64 or more: kept too, a fast hand's rest would pass 127 and read as a move back."""
    seen = ram + (2 if p.what == 'x' else 4)
    back = (p.what == 'y') != p.flip                                    # the count runs against the screen: last - now
    c = bytearray(b'\x01' + _w(PORT[p.what]) + b'\xED\x58')             # LD BC,port / IN E,(C)
    c += b'\x21' + _w(seen) + b'\x7E\x36\x01\x23\xB7\x20\x01\x73'       # LD HL,seen / LD A,(HL) / LD (HL),1 / INC HL / OR A / JR NZ,+1 / LD (HL),E
    c += b'\x7E\x93' if back else b'\x7B\x96'                           # LD A,(HL) / SUB E   or   LD A,E / SUB (HL)
    n = p.limit
    neg = bytes([0xFE, 256 - n, 0x30, 2, 0x3E, 256 - n])                # CP -n / JR NC,+2 / LD A,-n
    pos = bytes([0xFE, n + 1, 0x38, 2, 0x3E, n])                        # CP n+1 / JR C,+2 / LD A,n
    c += b'\x4F\xB7' + bytes([0xFA, 0, 0])                              # LD C,A / OR A / JP M,neg  (set below)
    fix = len(c) - 2
    c += pos + bytes([0x18, len(neg)])
    neg_at = len(c)
    c += neg
    if p.shift > 0:
        c += bytes([0xE6, 256 - (1 << p.shift)])                        # AND: whole steps only, the rest is not taken
    if p.grid > 1:                                                      # BIT 7,A / JR Z,+2 / ADD A,N-1 / AND -N: whole steps, towards 0 both ways
        c += bytes([0xCB, 0x7F, 0x28, 2, 0xC6, p.grid - 1, 0xE6, 256 - p.grid])
    c += b'\x57\x7E' + (b'\x92' if back else b'\x82') + b'\x77'         # LD D,A / LD A,(HL) / SUB D or ADD A,D / LD (HL),A
    c += b'\x79\xC6\x40\x17\x30\x01\x73'                                 # LD A,C / ADD A,64 / RLA / JR NC,+1 / LD (HL),E: -64..63 or the rest goes
    c += b'\xCB\x2A' * max(p.shift, 0) + b'\xCB\x22' * max(-p.shift, 0)     # SRA D ... or SLA D
    return c, fix, neg_at


def _press(p):
    """The part's bits set or cleared in its byte; HL and A used"""
    if p.form == 'call':
        return b'\xCD' + _w(p.addr)                                      # the game's own routine, once for a notch; BC, DE, HL and AF are kept round it
    return b'\x21' + _w(p.addr) + b'\x7E' + (bytes([0xF6, p.mask]) if p.form == 'set' else bytes([0xE6, p.mask ^ 255])) + b'\x77'


def _notch(p, st):
    """One way of the wheel: its count as it was seen last is kept in `st`, and moves on by one for each press given, so no notch is lost (up to
    7 between two passes). BC, HL and A used."""
    n, press = p.hold, _press(p)
    up = p.what == 'wheel up'
    c = b'\x01' + _w(PORT['buttons']) + b'\xED\x78\xE6\xF0\x4F'            # LD BC,port / IN A,(C) / AND F0 / LD C,A
    c += b'\x21' + _w(st) + b'\x7E\x36\x01\x23\xB7\x20\x01\x71'           # LD HL,st / LD A,(HL) / LD (HL),1 / INC HL / OR A / JR NZ,+1 / LD (HL),C
    begin = b'\x7E\xC6' + bytes([0xF0 if up else 0x10]) + b'\x77\x23\x36' + bytes([2 * n - 1])     # LD A,(HL) / ADD A,-+10 / LD (HL),A / INC HL / LD (HL),2N-1
    other = b'\x71\x18' + bytes([len(begin) + len(press)])                 # LD (HL),C / JR out: a turn the other way
    idle = b'\x2B\x79\x96'                                               # DEC HL / LD A,C / SUB (HL)
    tail = b'\xCB\x7F' + bytes([0x20 if up else 0x28, len(other)]) + other + begin        # BIT 7,A / JR NZ (up) or Z (down),begin
    idle += bytes([0x28, len(tail) + len(press)]) + tail                  # JR Z,out
    run = b'\x35\x7E\xFE' + bytes([n]) + b'\x38'                          # DEC (HL) / LD A,(HL) / CP N / JR C,out
    run += bytes([2 + len(idle) + len(press)]) + b'\x18' + bytes([len(idle)])              # JR press
    return c + b'\x23\x7E\xB7\x28' + bytes([len(run)]) + run + idle + press                # INC HL / LD A,(HL) / OR A / JR Z,idle


def hook(p, orig, m1, org, ram, more=(), wheel=None):
    """The hook of one part for `org`: every register, the flags and R come back as the moved instructions `orig` leave them, but for what the
    part is there to change. more: the other button and wheel parts at the same site; wheel: {part's what: its 3 bytes}. -> bytes."""
    rr, rt = ram, ram + 1
    pad = len(orig) - 3
    delta = (m1 - 4 - 2 - pad) % 128                                    # as joystick.hook: CALL, PUSH AF, LD A,R before; LD A,(rt), RET, NOPs after
    c = bytearray(b'\xF5\xED\x5F\xC5\x4F\xE6\x80\x47\x79' + bytes([0xC6, delta, 0xE6, 0x7F]) + b'\xB0\x32' + _w(rr) + b'\xC1\xF1')
    save, load = b'\xE5\xD5\xC5\xF5', b'\xF1\xC1\xD1\xE1'               # PUSH HL DE BC AF
    if p.what not in PORT:
        c += orig + save
        for q in (p,) + tuple(more):
            if q.what in WHEEL:
                c += _notch(q, wheel[q.what])
                continue
            test = b'\x01' + _w(PORT['buttons']) + b'\xED\x78\x2F' + bytes([0xE6, sum(BUTTON[b] for b in set(q.what.split('+')))])
            if q.form == 'byte':                                        # ... AND bit / LD A,up / JR Z,+2 / LD A,held / LD (addr),A
                c += test + bytes([0x3E, q.up, 0x28, 2, 0x3E, q.mask]) + b'\x32' + _w(q.addr)
                continue
            body = _press(q)
            c += test + bytes([0x28, len(body)]) + body      # IN A,(C) / CPL / AND bit / JR Z
        c += load
    else:
        c += save
        s, fix, neg_at = _step(p, ram)
        s[fix:fix + 2] = _w(org + len(c) + neg_at)
        c += s
        if p.form == 'a':
            c += b'\xF1\xF5\x82\x32' + _w(rt) + load + b'\x3A' + _w(rt)              # POP AF / PUSH AF / ADD A,D / LD (rt),A / ... / LD A,(rt)
        else:
            pre = b''
            if p.less is not None:                                     # LD HL,addr2 / LD A,hi / SUB (HL) / LD E,A: E = the last place now
                pre = b'\x21' + _w(p.less) + b'\x3E' + bytes([p.hi, 0x96, 0x5F])
                up = b'\x82\x38\x03\xBB\x38\x0C\x7B\x18\x09'             # ADD A,D / JR C,hi / CP E / JR C,store / hi: LD A,E / JR store
            elif p.hi == 255:                                            # ADD A,D / JR NC,store / LD A,255 / JR store
                up = b'\x82\x30\x0D\x3E\xFF\x18\x09'
            else:                                                      # ADD A,D / JR C,hi / CP hi+1 / JR C,store / hi: LD A,hi / JR store
                up = b'\x82\x38\x04' + bytes([0xFE, p.hi + 1, 0x38, 0x0D, 0x3E, p.hi, 0x18, 0x09])
            down = b'\x82\x30\x04' + bytes([0xFE, p.lo, 0x30, 0x02, 0x3E, p.lo])     # ADD A,D / JR NC,lo / CP lo / JR NC,store / lo: LD A,lo
            body = pre + b'\x3A' + _w(p.addr) + b'\xCB\x7A' + bytes([0x20, len(up)]) + up + down + (b'\x32' + _w(p.addr) if p.move is None else
                b'\x21' + _w(p.addr) + b'\x4F\x96\x32' + _w(p.move) + b'\x71')             # LD HL,addr / LD C,A / SUB (HL) / LD (move),A / LD (HL),C
            c += b'\x7A\xB7' + bytes([0x28, len(body)]) + body + load   # LD A,D / OR A / JR Z: no step, no write
        c += orig
    c += b'\x32' + _w(rt) + b'\x3A' + _w(rr) + b'\xED\x4F\x3A' + _w(rt) + b'\xC9'
    return bytes(c)


def _amx_frame(opt, org):
    """What the frame's interrupt runs before the program's own tick: for each axis, the program's step routine once a count, A = 0 or 1 where it
    would have read the port. The routines end in EI / RETI: the count is noted before the first call, so a nested frame does no harm. Over the limit the rest is dropped."""
    a = opt.amx
    c = bytearray(b'\xF5\xC5\xD5\xE5')                                              # PUSH AF BC DE HL
    axis = org + 4 + 2 * 12 + 1 + 4 + 3
    for k, port, seen in (('x', PORT['x'], opt.ram), ('y', PORT['y'], opt.ram + 2)):
        c += b'\x21' + _w(seen) + b'\x01' + _w(port) + b'\x11' + _w(a[k]) + b'\xCD' + _w(axis)    # LD HL,seen / LD BC,port / LD DE,step / CALL axis
    c += b'\xF3\xE1\xD1\xC1\xF1\xC3' + _w(a['tick'])                                 # DI / POP HL DE BC AF / JP tick
    c += b'\xED\x78\x4F\x7E\x36\x01\x23\xB7\x20\x01\x71'                            # IN A,(C) / LD C,A / LD A,(HL) / LD (HL),1 / INC HL / OR A / JR NZ,+1 / LD (HL),C
    c += b'\x79\x96\x71\x06\x00'                                                    # LD A,C / SUB (HL) / LD (HL),C / LD B,0
    pos = org + len(c) + 7
    c += b'\xB7\xF2' + _w(pos) + b'\xED\x44\x04'                                     # OR A / JP P,pos / NEG / INC B: A = counts, B = 1 for left or down
    c += bytes([0xFE, opt.limit + 1, 0x38, 2, 0x3E, opt.limit]) + b'\xB7\xC8\x4F\x78'    # CP limit+1 / JR C,+2 / LD A,limit / OR A / RET Z / LD C,A / LD A,B
    go = org + len(c) + 7
    c += b'\xCD' + _w(go) + b'\x0D\x20\xFA\xC9\xD5\xC9'                               # CALL go / DEC C / JR NZ / RET / go: PUSH DE / RET (it keeps every register)
    return bytes(c)


def _amx_buttons(init=None, page=0):
    """The Next's buttons in A as IN A,(DF) gives an AMX mouse's, all else kept. init: called first while I is not `page`."""
    c = b'\xC5\xF5'
    if init is not None:
        c += b'\xD5\xE5\xED\x57' + bytes([0xFE, page, 0xC4]) + _w(init) + b'\xE1\xD1'    # PUSH DE HL / LD A,I / CP page / CALL NZ,init / POP HL DE
    c += b'\x3E\xFA\xDB\xDF\x06\xFF'                                                  # LD A,FA / IN A,(DF) / LD B,FF
    for k in ('right', 'left', 'middle'):                                          # port 0xFADF bits 0, 1, 2
        c += b'\x1F\x38\x02\xCB' + bytes([0x80 | BUTTON_AMX[k] << 3])              # RRA / JR C,+2 / RES n,B
    return c + b'\xF1\x78\xC1\xC9'                                                 # POP AF / LD A,B / POP BC / RET


def _amx_edits(mem, opt):
    """-> ([(addr, bytes)] of the program's own code, the hooks). ValueError: the code is not an AMX driver of the known shape."""
    a, out = opt.amx, []
    for k, port in (('x', 0x1F), ('y', 0x3F)):
        b, i = bytes(mem[a[k]:a[k] + 12]), 0
        while b[i] in (0xF5, 0xC5, 0xD5, 0xE5) or b[i] in (0x21, 0x2A):              # what leaves A as it came in: PUSH, LD HL,nn, LD HL,(nn)
            i += 1 if b[i] not in (0x21, 0x2A) else 3
            if i > 9:
                break
        if b[i:i + 2] != bytes([0xDB, port]):
            raise ValueError('%04X: no IN A,(%02X) at the start of the %s step routine' % (a[k], port, k))
        out.append((a[k] + i, b'\x00\x00'))                                         # A = the direction, set by the caller
    m = bytes(mem)
    outs = [i for i in range(max(0x4000, a['x'] - 0x200), a['x'] + 0x200) if m[i] == 0xD3 and m[i + 1] in (0x5F, 0x7F)]
    if [m[i + 1] for i in outs] != [0x5F] * 3 + [0x7F] * 3:
        raise ValueError('%04X: not the PIO\'s six OUTs near the step routines (%d found)' % (a['x'], len(outs)))
    out += [(i, b'\x00\x00') for i in outs]                                         # other devices answer there on a Next
    tick = _w(a['tick'])
    refs = [i + 1 for i in range(0x4000, 0xFFFD) if m[i] == 0x21 and m[i + 1:i + 3] == tick]
    if len(refs) != 1:
        raise ValueError('%04X: LD HL,tick is there %d times, once wanted' % (a['tick'], len(refs)))
    refs += [i for i in range(0x40FF, 0xFFFF, 256) if m[i:i + 2] == tick]           # the vector itself, when the snapshot runs in IM 2 already
    out += [(i, _w(opt.org)) for i in refs]
    page, code = m[refs[0] + 4], _amx_frame(opt, opt.org)
    if a['init'] is not None and m[refs[0] + 2:refs[0] + 4] != b'\x22\xFF':         # LD HL,tick / LD (ppFF),HL
        raise ValueError('%04X: the vector\'s place is not LD (xxFF),HL after LD HL,tick: init cannot be used' % refs[0])
    if 0x76 in (opt.org >> 8, (opt.org + len(code)) >> 8):
        raise ValueError('%04X: not in page 76: a step routine takes that byte for a HALT' % opt.org)
    read = opt.org + len(code)
    code += _amx_buttons(a['init'], page)
    for at in a['buttons']:
        if m[at:at + 2] != b'\xDB\xDF':
            raise ValueError('%04X: no IN A,(DF)' % at)
        orig, _ = _span(mem, at, first=2)
        out.append((at, b'\xCD' + _w(opt.org + len(code)) + bytes(len(orig) - 3)))
        code += b'\xCD' + _w(read) + orig[2:] + b'\xC9'                            # CALL read / the instructions moved / RET
    left = [i for i in range(max(0x4000, a['x'] - 0x200), a['x'] + 0x200) if m[i:i + 2] == b'\xDB\xDF' and i not in a['buttons']]
    if left:
        raise ValueError('%s: another IN A,(DF) near by, not in the list: on a Next it reads some mouse port by chance' % ', '.join('%04X' % i for i in left))
    return out, code


ROM_FREE = (0x386E, 0x3D00)     # the 48K ROM's unused bytes, all FF: no program can write there


def apply(banks, is128, port7ffd, opt, rom=None, page=None):
    """The option written into {bank: 16K}: the changed banks are new bytes objects. ValueError: a byte is not what the notes say, or the place for
    the hooks is not zero. rom: the build's own copy of the ROM's 0x2000-0x3FFF (a bytearray), which takes amx hooks with an `org` there; page: a
    bytearray, the build's Next page opt.page, which takes a patch's hooks and RAM. -> [(lo, hi)] the ranges changed (the hooks, their RAM, the sites or the switched bytes)."""
    class Snap(object):
        pass
    snap = Snap()
    snap.banks, snap.is128, snap.port7ffd = banks, is128, port7ffd
    mem, top = joy.snap_view(snap), (port7ffd & 7) if is128 else 0
    done = []
    if opt.route in ('switch', 'amx'):
        for a, old, new in opt.pokes:
            if a < 0x4000 or mem[a] != old:
                raise ValueError('%04X holds %02X, the notes say %02X' % (a, mem[a], old))
            mem[a] = new
            done.append((a, a + 1))
    if opt.route == 'amx':
        end = 0xC000 if is128 else 0x10000
        edits, code = _amx_edits(mem, opt)
        places = [(opt.org, opt.org + len(code)), (opt.ram, opt.ram + AMX_RAM)]
        spans = [(a, a + len(b)) for a, b in edits] + places
        if is128 and any(hi > end for _, hi in spans):
            raise ValueError('a 128K program: its mouse code and the hooks lie at 4000-BFFF')
        for i, (lo, hi) in enumerate(spans):
            if any(lo < h2 and l2 < hi for l2, h2 in spans[i + 1:]):
                raise ValueError('%04X-%04X: sites, hooks and their RAM overlap' % (lo, hi - 1))
        if opt.org < 0x4000:
            lo, hi = places.pop(0)
            if rom is None or is128:
                raise ValueError('%04X: hooks in the ROM only in a 48K program made with `build`' % lo)
            if lo < ROM_FREE[0] or hi > ROM_FREE[1] or set(rom[lo - 0x2000:hi - 0x2000]) != {0xFF}:
                raise ValueError('%04X-%04X is not free (FF) in the build\'s ROM' % (lo, hi - 1))
            rom[lo - 0x2000:hi - 0x2000] = code
        for lo, hi in places:
            if lo < 0x4000 or hi > end or any(mem[lo:hi]):
                raise ValueError('%04X-%04X is not free RAM (zero) in the build' % (lo, hi - 1))
        for a, b in edits + [(opt.org, code)]:
            mem[a:a + len(b)] = list(b)
        done += spans
    if opt.parts:
        end = 0xC000 if is128 and not opt.still else 0x10000
        at, todo, seen = opt.org, [], set()
        wheel = {p.what: opt.ram + RAM + WHEEL_RAM * i for i, p in enumerate(q for q in opt.parts if q.what in WHEEL)}
        for p in opt.parts:
            if p.at in seen:
                continue
            seen.add(p.at)
            if is128 and not 0x4000 <= p.at < end:
                raise ValueError('%04X: a 128K site lies at 4000-BFFF' % p.at)
            orig, m1 = _span(mem, p.at)
            h = hook(p, orig, m1, at, opt.ram, [q for q in opt.parts if q is not p and q.at == p.at], wheel)
            todo.append((p.at, orig, at, h))
            at += len(h)
        spans = [(a, a + len(o)) for a, o, _, _ in todo] + [(opt.org, at), (opt.ram, opt.ram + opt.ram_size())]
        for i, (lo, hi) in enumerate(spans):
            if any(lo < h2 and l2 < hi for l2, h2 in spans[i + 1:]):
                raise ValueError('%04X-%04X: sites, hooks and their RAM overlap' % (lo, hi - 1))
        for lo, hi in spans[-2:]:
            if opt.page is not None:
                if page is None or hi > SLOT1[1] or any(page[lo - SLOT1[0]:hi - SLOT1[0]]):
                    raise ValueError('%04X-%04X is not free (zero) in the build\'s page %02X' % (lo, hi - 1, opt.page))
            elif lo < 0x4000 or hi > end or any(mem[lo:hi]):
                raise ValueError('%04X-%04X is not free RAM (zero) in the build' % (lo, hi - 1))
        for p in opt.parts:
            if p.form == 'byte' and (not 0x4000 <= p.addr < end or mem[p.addr] != p.up or any(lo <= p.addr < hi for lo, hi in spans)):
                raise ValueError('%04X must hold %02X, the button\'s UP value, and lie in no site or hook' % (p.addr, p.up))
        for a, orig, to, h in todo:
            if opt.page is not None:
                page[to - SLOT1[0]:to - SLOT1[0] + len(h)] = h
            else:
                mem[to:to + len(h)] = list(h)
            mem[a:a + len(orig)] = list(b'\xCD' + _w(to) + bytes(len(orig) - 3))
        done += spans
    for b, lo in ((top, 0xC000), (5, 0x4000), (2, 0x8000)):             # the fixed banks last: they win
        if b in (2, 5) and lo == 0xC000:
            continue
        banks[b] = bytes(mem[lo:lo + 0x4000])
    return done


def boot_lost(nex, spans, banks, is128, pc, rom=None, top=0):
    """The .nex booted as the Next's loader leaves memory (it writes over 0x5B00-0x5BFF; the start-up code puts its own tail somewhere): the
    option's bytes that are not there when the game starts -> [address]."""
    import os
    import tempfile
    from . import nextboot
    fd, path = tempfile.mkstemp(suffix='.nex')
    try:
        with os.fdopen(fd, 'wb') as h:
            h.write(nex)
        st = nextboot.boot(path, nextboot.own_start(path, pc), nexload=True, after=nextboot._tail_addr(path))
    finally:
        os.remove(path)
    want = (list(rom) if rom else [0] * 0x4000) + list(banks[5]) + list(banks[2]) + (list(banks[top]) if is128 else list(banks[0]))
    return [a for lo, hi in spans for a in range(lo, hi) if a < len(want) and st['mem'][a] != want[a]]


def variant(nex, opt, is128, port7ffd=0, pc=None):
    """A finished .nex with the option in: same length and layout, the default build untouched. pc (the snapshot's): also booted, and refused
    when the loader or the start-up code writes over the option's bytes."""
    from . import joyauto, nxc
    banks = dict(nxc.nex_banks(nex))
    before = dict(banks)
    page = rom = None
    if opt.page is not None:
        if opt.page // 2 not in banks or opt.page // 2 < 8:
            raise ValueError('the build has no page %02X of its own' % opt.page)
        at = opt.page % 2 * 8192
        page = bytearray(banks[opt.page // 2][at:at + 8192])
    spans = apply(banks, is128, port7ffd, opt, page=page)
    if page is not None:
        b = bytearray(banks[opt.page // 2])
        b[at:at + 8192] = page
        banks[opt.page // 2], rom = bytes(b), bytes(SLOT1[0]) + bytes(page)
    out = bytearray(nex)
    for b, data in banks.items():
        if data != before[b]:
            at = joyauto._bank_at(nex, b)
            out[at:at + 16384] = data
    lost = boot_lost(bytes(out), spans, banks, is128, pc, rom, top=port7ffd & 7) if pc is not None else []
    if lost:
        raise ValueError('%04X-%04X: the loader or the start-up code writes there; choose another org / ram' % (lost[0], lost[-1]))
    return bytes(out)


def add(z80, out, name, m, notes, say):
    """nxcout.package's step: a game whose notes have a `switch` or `patch` line gets the toggle "Mouse", its builds beside the others (as
    joyauto.add). Asked for by the notes only: no game changes by itself. -> the new-feature lines."""
    import os
    opt, why = setting(notes)
    if opt is None and why:
        say('Mouse     : no option made - %s' % why)
    if opt is None or opt.route not in ('switch', 'patch', 'amx') or not m.get('default') or MENU in m.get('toggles', {}):
        return []
    from . import z80tonex as zt
    snap, made = zt.Z80Snapshot(z80), {}

    def build(f):
        if f is None:
            return None
        with open(os.path.join(out, f), 'rb') as h:
            data = variant(h.read(), opt, snap.is128, snap.port7ffd if snap.is128 else 0, snap.pc)
        stem = f[:-4]
        to = '%s_mouse_%s.nex' % (name, stem[len(name) + 1:] if stem.startswith(name + '_') else stem)
        made[to] = data
        return to
    try:
        entry = {'logic': False, 'what': 'the Next\'s mouse moves the game\'s pointer or bat', 'default': build(m['default']),
                 'loading': build(m.get('loading')),
                 'colours': {k: {v: build(c.get(v)) for v in ('default', 'loading')} for k, c in m.get('colours', {}).items()}}
    except (ValueError, OSError, KeyError) as e:
        say('Mouse     : no option made - %s' % e)
        return []
    for f, data in made.items():
        with open(os.path.join(out, f), 'wb') as h:
            h.write(data)
    if opt.page is not None:                                            # a build without the engine's page would call into the ROM: never both
        offered = 'loading' if m.get('loading') else 'default'
        m.setdefault('excludes', []).extend([MENU, n] for n, t in m.get('toggles', {}).items() if t['default'] and t['default'] == m.get('plain') and t[offered])
    m.setdefault('toggles', {})[MENU] = entry
    say('Mouse     : option "%s" made (%s)' % (MENU, opt.route))
    return [FEATURE]


def build(z80, out, opt):
    """A program with no engine here (an art program): its plain conversion with the option always on and its saves on the SD card (sdsave.py;
    artfiles.py when it has the Art Studio's file code), written to `out`. -> (bytes, the lines to say)"""
    import os
    from . import artfiles, sdsave
    from . import z80tonex as zt
    patch, seen = sdsave.SdPatch(sdsave.tape_name(out)), {}
    plain = patch.apply

    def both(s):                                                        # in the snapshot, before the conversion keeps its bytes
        plain(s)
        port = s.port7ffd if s.is128 else 0
        rom, files = bytearray(patch.page), artfiles.find(joy.snap_view(s))
        spans = apply(s.banks, s.is128, port, opt, None if s.is128 else rom)
        if files:
            spans += artfiles.fit(patch, s, files, rom)
        patch.page = bytes(rom)
        patch.extra_banks[patch.slot1[0] // 2] = patch.page + bytes(8192)
        seen.update(spans=spans, want=dict(s.banks), files=files, pc=s.pc, is128=s.is128, rom=patch.altrom_low[1] + patch.page)
    patch.apply = both
    zt.convert(z80, out, quiet=True, patch=patch)
    with open(out, 'rb') as h:
        data = zt.automap_off(h.read())
    with open(out, 'wb') as h:
        h.write(data)
    lost = boot_lost(data, seen['spans'], seen['want'], seen['is128'], seen['pc'], seen['rom'])
    if lost:
        os.remove(out)
        raise ValueError('%04X-%04X: the start-up code writes there; choose another org / ram' % (lost[0], lost[-1]))
    return len(data), ['saves go to %s beside the .nex%s' % (patch.tape, ', and by name to <NAME>.TAP' if seen['files'] else '')]


# ------------------------------------------------------------------------------------------- what a game reads
_READ = re.compile(rb'\x01\xDF([\x0A\x0B\x0F\xFA\xFB\xFF]).{0,48}?\xED[\x40\x48\x50\x58\x60\x68\x78]|\x3E([\xFA\xFB\xFF])\xDB\xDF', re.S)


def look(banks):
    """Static: {'kempston': [(bank, addr, 'x'|'y'|'buttons')], 'amx': [(bank, addr)]}. A Kempston mouse needs two of the three ports: one alone is
    a look-alike. Leads: a compressed or loaded-later reader is not seen."""
    k, amx = [], []
    for b in sorted(banks):
        m, base = bytes(banks[b]), {5: 0x4000, 2: 0x8000}.get(b, 0xC000)
        for x in _READ.finditer(m):
            k.append((b, base + x.start(), {0xA: 'buttons', 0xB: 'x', 0xF: 'y'}[(x[1] or x[2])[0] & 15]))
        for x in re.finditer(rb'\xD3\x5F.{0,40}?\xD3\x7F|\xD3\x7F.{0,40}?\xD3\x5F', m, re.S):
            if b'\xDB\x3F' in m and b'\xDB\xDF' in m and b'\xED\x4D' in m:       # IN A,(3F), IN A,(DF), RETI
                amx.append((b, base + x.start()))
    return {'kempston': k if len({w for _, _, w in k}) > 1 else [], 'amx': amx}


def report(found, notes=None):
    """The survey's `## Mouse` lines; [] for a game that reads none and whose notes say nothing."""
    opt, why = setting(notes)
    out = []
    if found['kempston']:
        out.append('- the game reads a Kempston mouse: %s. The Next\'s own mouse answers as one: find how the game turns it on (a menu: `%s own: '
                   'where`; a byte no menu sets: `%s switch ADDR:OLD>NEW: evidence`)' % (
                       ', '.join('%s at 0x%04X (bank %d)' % (w, a, b) for b, a, w in found['kempston'][:6]), NOTE_KEY, NOTE_KEY))
    if found['amx']:
        out.append('- code like an AMX mouse driver at %s: the `amx` route gives it the Next\'s (docs/MOUSE.md)' % ', '.join(
            '0x%04X (bank %d)' % (a, b) for b, a in found['amx'][:4]))
    if opt is not None or why:
        out.append('- the notes: %s' % (opt.text if opt else why))
    return ['## Mouse'] + out if out else []


# ------------------------------------------------------------------------------------------- a mouse for the simulator
class Mouse(object):
    """A tracer in front of a machine's own (machine.Machine or any with read_port / write_port): the Next's three ports. move(dx, dy): dy > 0 is
    up, as the counter; held: a set of button names. reads: {port kind: times read}."""

    def __init__(self, inner, x=0, y=0):
        self.inner, self.x, self.y, self.wheel, self.held, self.reads = inner, x, y, 0, set(), {}

    def move(self, dx=0, dy=0):
        self.x, self.y = self.x + dx & 255, self.y + dy & 255

    def value(self, port):
        kind = {0xA: 'buttons', 0xB: 'x', 0xF: 'y'}.get(port >> 8 & 15) if port & 255 == 0xDF else None
        if kind is None:
            return None, None
        if kind == 'buttons':
            return kind, self.wheel << 4 | 8 | 7 & ~sum(BUTTON[b] for b in self.held)
        return kind, self.x if kind == 'x' else self.y

    def read_port(self, regs, port):
        kind, v = self.value(port)
        if kind is None:
            return self.inner.read_port(regs, port)
        self.reads[kind] = self.reads.get(kind, 0) + 1
        if hasattr(self.inner, 'ins'):
            self.inner.ins.append(v)
        return v

    def write_port(self, regs, port, value, *x):
        return self.inner.write_port(regs, port, value, *x)


class Paging(Mouse):
    """The mouse, and every OUT that pages another bank than `top` at C000, as a 128K takes its port (A15 = 0, A1 = 0). seen: [bank, ...];
    away: the banks other than `top` at C000 when a hook reads the mouse"""
    top, locked, away = None, False, ()

    def read_port(self, regs, port):
        if self.top is not None and self.value(port)[0]:
            bank = self.inner.sim.memory.o7ffd & 7
            self.away += (bank,) if bank != self.top else ()
        return Mouse.read_port(self, regs, port)

    def write_port(self, regs, port, value, *x):
        if self.top is not None and not port & 0x8002 and not self.locked:  # not-address: port decode
            self.seen.append(value & 7) if value & 7 != self.top else None
            self.locked = bool(value & 0x20)
        return Mouse.write_port(self, regs, port, value, *x)


def trial(path, opt, watch, start='', split=0, frames=60, step=3, pokes=()):
    """The option on the game's snapshot in the shared machine with a made-up mouse. watch: {'x': addr, 'y': addr, 'left': (addr, mask)}, what the
    mouse should change. Both machines run the start keys (simrun.parse_keys) to frame `split`; then, each from that state:
      still      no movement: a patch leaves every watched position as in the original without it, frame by frame; a game's own reader leaves
                 it where it is
      each way   `step` counts a frame: the position ends to the right of (left of, above, below) the still run's
      button     held: the byte has the bits in some frame, and not without it
    -> (problems, report lines)"""
    from .machine import Machine as Plain
    from .simrun import parse_keys, held_at

    class Machine(Plain):
        """A 128K machine makes a new core at each load (also for a frame run again): the mouse stays in front of it."""
        mouse = None

        def load(self, st):
            Plain.load(self, st)
            if self.mouse is not None:
                self.sim.set_tracer(self.mouse)
    from .z80tonex import load_snapshot
    if 'up' in watch:                                                   # a position counted from the bottom of the screen
        watch = dict(watch, y=watch['up'])
    s = load_snapshot(path)
    banks = dict(s.banks)
    mo, mp = Machine(path), Machine(path)
    rom = None if s.is128 else bytearray(mp.sim.memory[0x2000:0x4000])
    apply(banks, s.is128, s.port7ffd if s.is128 else 0, opt, rom)
    for m, src in ((mp, banks),):
        if m.is128:
            for b in range(8):
                m.sim.memory.banks[b][:] = list(src[b])
        else:
            m.sim.memory[0x2000:0x4000] = list(rom)
            m.sim.memory[0x4000:0x10000] = list(src[5]) + list(src[2]) + list(src[0])
        for a, v in pokes:
            m.sim.memory[a] = v
    sched, mice = parse_keys(start), {}
    for m in (mo, mp):
        mice[m] = m.mouse = Paging(m)
        mice[m].top, mice[m].locked, mice[m].seen = (s.port7ffd & 7 if s.is128 else None), bool(s.is128 and s.port7ffd & 0x20), []
        m.sim.set_tracer(mice[m])
        for f in range(split):
            m.frame(frozenset(held_at(sched, f)))
    states, at = {m: m.save() for m in (mo, mp)}, (mice[mp].x, mice[mp].y)

    def go(m, dx=0, dy=0, held=(), notch=0):
        m.load(states[m])
        m.sim.set_tracer(mice[m])
        ms, out = mice[m], []
        ms.x, ms.y, ms.held, ms.wheel = at[0], at[1], set(held), 0
        for i in range(frames):
            ms.move(dx, dy)
            ms.wheel = ms.wheel + (notch if i == frames // 4 else 0) & 15
            m.frame(frozenset())
            out.append({k: m.sim.memory[a[0] if isinstance(a, tuple) else a] for k, a in watch.items()})
        ms.held = set()
        return out
    bad, lines = [], []

    def say(ok, text):
        lines.append(('OK   ' if ok else 'FAIL ') + text)
        if not ok:
            bad.append(text)
    base, still = go(mo), go(mp)
    axes = [k for k in ('x', 'y') if k in watch]
    if opt.route in ('patch', 'amx'):
        say(all(a[k] == b[k] for a, b in zip(base, still) for k in axes), 'still: %s as the original over %d frames' % (' and '.join(axes), frames))
    else:                                                               # the game's own reader: the original does not run it
        say(all(b[k] == still[0][k] for b in still for k in axes), 'still: %s do not move over %d frames' % (' and '.join(axes), frames))
    for k, name, d, sign in (('x', 'right', (step, 0), 1), ('x', 'left', (-step, 0), -1), ('y', 'down', (0, -step), 1), ('y', 'up', (0, step), -1)):
        if k in watch:
            sign = -sign if k == 'y' and 'up' in watch else sign
            run = go(mp, *d)
            most = max(sign * (r[k] - q[k]) for r, q in zip(run, still))
            say(most > 0 and all(sign * (r[k] - q[k]) >= 0 for r, q in zip(run, still)),
                '%-5s: %s from %d, still %d, moved %d (most %+d)' % (name, k, still[0][k], still[-1][k], run[-1][k], sign * most))
    for k in BUTTON:
        if k in watch:
            mask = watch[k][1]
            byte = next((p for p in opt.parts if p.form == 'byte' and k in p.what.split('+')), None)
            hit = (lambda v: v == byte.mask) if byte else (lambda v: v & mask)
            mask = byte.mask if byte else mask
            on, off = any(hit(r[k]) for r in go(mp, held=(k,))), any(hit(r[k]) for r in still)
            say(on and not off, 'button %s: the bits %02X of 0x%04X %s when held, %s when not' % (
                k, mask, watch[k][0], 'set' if on else 'not set', 'set' if off else 'clear'))
    for k, notch in zip(WHEEL, (-1, 1)):
        w = k.replace(' ', '')
        if w in watch:
            mask = watch[w][1]
            on, off, other = (any(r[w] & mask for r in q) for q in (go(mp, notch=notch), still, go(mp, notch=-notch)))
            say(on and not off and not other, '%s: the bits %02X of 0x%04X %s at a notch, %s without, %s at one the other way' % (
                (k, mask, watch[w][0]) + tuple('set' if x else 'not set' for x in (on, off, other))))
    if opt.still == 'paged back' and s.is128:
        out, n = mice[mp].away, sum(mice[mp].reads.values())
        say(n and not out, 'paged back: %s' % ('bank %d is at C000 when a hook runs' % out[0] if out else 'bank %d is at C000 at every one of %d reads of a hook' % (s.port7ffd & 7, n)))
    elif opt.still and s.is128:
        gone = mice[mo].seen + mice[mp].seen
        say(not gone, 'never pages: %s' % ('bank %d is paged at C000, the notes say never' % gone[0] if gone else 'bank %d stays at C000 in all frames run here' % (s.port7ffd & 7)))
    if opt.route == 'switch' and axes:
        say(all(mice[mp].reads.get(k) for k in axes), 'the game reads the mouse\'s ports: %s' % (mice[mp].reads or 'none'))
    return bad, lines


# ------------------------------------------------------------------------------------------- selfcheck
class _Still(object):
    def read_port(self, regs, port):
        return 0xFF

    def write_port(self, regs, port, value, *x):
        pass


_LAST = {}


def _call(mem, at, stop, mouse, **regs):
    """Run a made-up program from `at` to `stop` -> the registers {name: value} and R."""
    from skoolkit.simulator import Simulator
    from skoolkit.simutils import get_registers
    sim = _LAST.get('sim')
    if sim is None or sim.memory is not mem:                            # one simulator for all calls on the same memory: making one costs more than a call
        sim = _LAST['sim'] = Simulator(mem)
    sim.registers[:] = get_registers(dict({'SP': 0x7F00, 'PC': at}, **regs), None, False)
    sim.set_tracer(mouse)
    for _ in range(4000):
        if sim.registers[24] == stop:
            break
        sim.run()
    else:
        raise ValueError('the program did not come back')
    r = sim.registers
    return sim, dict(a=r[0], f=r[1], bc=r[2] << 8 | r[3], de=r[4] << 8 | r[5], hl=r[6] << 8 | r[7], sp=r[12], r=r[15])


GAME = 0x8000              # LD H,A / LD A,(9000) / ADD A,H / LD (9000),A / NOP ; LD A,D / LD (9002),A / NOP ; the y byte's own site ; stop
_G = bytes([0x67, 0x3A, 0x00, 0x90, 0x84, 0x32, 0x00, 0x90, 0x00, 0x7A, 0x32, 0x02, 0x90, 0x00, 0x21, 0x01, 0x90, 0x7E, 0x00])
STOP = GAME + len(_G)
DEMO = 'patch x 8000 a limit 18; y 800E (9001) 08..B8; left 8009 (9002)|10; org A000; ram B000'


def _banks(code=_G):
    mem = [0] * 65536
    mem[GAME:GAME + len(code)] = list(code)
    mem[0x9000], mem[0x9001] = 100, 100
    return {5: bytes(mem[0x4000:0x8000]), 2: bytes(mem[0x8000:0xC000]), 0: bytes(mem[0xC000:])}


def _mem(banks):
    return [0] * 0x4000 + list(banks[5]) + list(banks[2]) + list(banks[0])


_AMX = {0x8000: 'F5DB1FE521109018 07F5DB3FE5211190 E60120033418013 5E1F1FBED4D',      # the two steps: counters 9010, 9011
        0x8100: 'D35FD35FD35FD37FD37FD37F' '21308122FFA0' '3EA0ED47C9',              # init: the PIO, LD HL,tick / LD (A0FF),HL, I = A0
        0x8130: 'FBC9', 0x8140: 'DBDFF61F320290C9'}                                  # tick ; the buttons -> 9002
AMX = 'amx x 8000 y 8009 tick 8130 buttons 8140 init 810c; org b000; ram b100'


def _amx_selfcheck():
    bad = []

    def program(**other):
        mem = [0] * 65536
        for a, h in {**_AMX, **{int(k[1:], 16): v for k, v in other.items()}}.items():
            b = bytes.fromhex(h.replace(' ', ''))
            mem[a:a + len(b)] = list(b)
        return {5: bytes(mem[0x4000:0x8000]), 2: bytes(mem[0x8000:0xC000]), 0: bytes(mem[0xC000:])}

    def refuses(what, text=AMX, **other):
        try:
            apply(program(**other), False, 0, parse(text))
        except ValueError:
            return
        bad.append('mouse amx: %s was taken' % what)
    banks = program()
    apply(banks, False, 0, parse(AMX))
    mem, ms = _mem(banks), Mouse(_Still(), 250, 3)
    mem[0x7000:0x7004] = [0xCD, 0x00, 0xB0, 0x00]                        # CALL the frame hook ; stop at 7003
    mem[0x7010:0x7014] = [0xCD, 0x40, 0x81, 0x00]                        # CALL the button read ; stop at 7013
    regs = dict(A=2, F=0x81, B=1, C=2, D=3, E=4, H=5, L=6)
    got = []
    for dx, dy in ((0, 0), (10, 5), (-3, -9), (0, 0), (100, 0), (-128, 0)):
        ms.move(dx, dy)
        _, r = _call(mem, 0x7000, 0x7003, ms, **regs)
        got.append((mem[0x9010], mem[0x9011]))
        if (r['a'], r['f'], r['bc'], r['de'], r['hl'], r['sp']) != (2, 0x81, 0x102, 0x304, 0x506, 0x7F00):
            bad.append('mouse amx: the frame changes a register: %s' % r)
    if got != [(0, 0), (10, 5), (7, 252), (7, 252), (71, 252), (7, 252)]:
        bad.append('mouse amx: the steps %s' % got)
    seen = []
    for held in ((), ('left',), ('middle',), ('right',)):
        ms.held = set(held)
        sim, r = _call(mem, 0x7010, 0x7013, ms, **dict(regs, I=0x3F))
        seen.append(mem[0x9002])
        if sim.registers[14] != 0xA0 or (r['bc'], r['de'], r['hl']) != (0x102, 0x304, 0x506):
            bad.append('mouse amx: init not run, or a register changed (I %02X)' % sim.registers[14])
    if seen != [0xFF, 0x7F, 0xBF, 0xDF]:
        bad.append('mouse amx: the buttons %s' % seen)
    refuses('a step routine without its port', x8000='F500')
    refuses('five OUTs', x8100='0000')
    refuses('a tick named twice', x9100='213081')
    refuses('RAM inside the hooks', AMX.replace('b100', 'b010'))
    refuses('no buttons', x8140='0000')
    refuses('a button read left out', x8160='DBDF')
    in_rom, rom = parse(re.sub('org [0-9a-f]{4}', 'org 3b10', AMX.lower())), bytearray(b'\xFF' * 0x2000)
    banks = program()
    apply(banks, False, 0, in_rom, rom)
    if rom[0x1B0F:0x1B11] == b'\xFF\xFF' or _w(0x3B10) not in banks[2] + banks[5] + banks[0]:
        bad.append('mouse amx: hooks in the ROM are not there, or not reached')
    refuses('hooks in the ROM without a ROM of its own', in_rom.text)
    for what, text, r in (('a used place in the ROM', in_rom.text, bytearray(0x2000)), ('the ROM below its free bytes', in_rom.text.replace('org 3b10', 'org 3000'), rom)):
        try:
            apply(program(), False, 0, parse(text), r)
            bad.append('mouse amx: %s was taken' % what)
        except ValueError:
            pass
    return bad


def selfcheck():
    """Made-up programs only -> problems."""
    bad = []

    def want(ok, what):
        if not ok:
            bad.append('mouse: ' + what)

    def refuses(f, what):
        try:
            f()
        except ValueError:
            return
        bad.append('mouse: %s was taken' % what)
    regs = dict(A=2, F=0x81, B=1, C=2, D=3, E=4, H=5, L=6, R=0xF0)

    def passes(text, moves, mouse=None, held=()):
        """[(dx, dy)] a pass -> [(x byte, y byte, button byte)], the registers of each pass"""
        banks = _banks()
        apply(banks, False, 0, parse(text)) if text else None
        mem, ms, out, seen = _mem(banks), mouse or Mouse(_Still(), 250, 3), [], []
        ms.held = set(held)
        for dx, dy in moves:
            ms.move(dx, dy)
            _, r = _call(mem, GAME, STOP, ms, **regs)
            out.append((mem[0x9000], mem[0x9001], mem[0x9002]))
            seen.append(r)
        return out, seen
    # with no movement the program is the original's: memory, every register, the flags and R; with or without a mouse that answers
    plain, pr = passes(None, [(0, 0)] * 4)
    for ms in (Mouse(_Still()), Mouse(_Still(), 200, 77), _Still()):
        if not isinstance(ms, Mouse):
            ms.move, ms.held = (lambda *a: None), set()
        got, gr = passes(DEMO, [(0, 0)] * 4, ms)
        want(got == plain and gr == pr, 'a still mouse changes the program: %s %s' % (got[-1], [k for k in gr[-1] if gr[-1][k] != pr[-1][k]]))
    # steps: the program adds 2 a pass itself; the count wraps at 256; over the limit the rest comes later; y up = the screen's up
    x = [a[0] for a in passes(DEMO, [(0, 0), (10, 0), (-3, 0), (0, 0)])[0]]
    want(x == [102, 114, 113, 115], 'x steps %s' % x)
    x = [a[0] for a in passes(DEMO, [(0, 0), (60, 0), (0, 0), (0, 0), (0, 0)])[0]]
    want(x == [102, 128, 154, 168, 170], 'a fast move is lost or not limited %s' % x)
    y = [a[1] for a in passes(DEMO, [(0, 0), (0, 5), (0, -9), (0, 0)])[0]]
    want(y == [100, 95, 104, 104], 'y steps %s' % y)
    y = [a[1] for a in passes(DEMO, [(0, 0)] + [(0, -20)] * 6 + [(0, 4)])[0]]
    want(max(y) == 0xB8 and y[-1] == 0xB4, 'the lower wall %s' % y)
    y = [a[1] for a in passes(DEMO, [(0, 0)] + [(0, 20)] * 7)[0]]
    want(min(y) == 8 == y[-1], 'the upper wall %s' % y)
    y = [a[1] for a in passes(DEMO.replace('08..B8', '00..FF'), [(0, 0)] + [(0, -20)] * 9 + [(0, 20)] * 14)[0]]
    want(max(y) == 255 and y[-1] == 0, 'walls at 0 and 255 %s' % y)
    # scales: /2 keeps the odd count for the next pass, *2 doubles, flip turns
    x = [a[0] - 2 * (i + 1) for i, a in enumerate(passes(DEMO.replace('limit 18', 'limit 18 /2'), [(0, 0), (3, 0), (1, 0), (-1, 0), (-3, 0)])[0])]
    want(x == [100, 101, 102, 101, 100], '/2 loses counts %s' % x)
    x = [a[0] - 2 * (i + 1) for i, a in enumerate(passes(DEMO.replace('limit 18', 'limit 18 *2 flip'), [(0, 0), (3, 0), (-1, 0)])[0])]
    want(x == [100, 94, 96], '*2 flip %s' % x)
    x = [a[0] - 2 * (i + 1) for i, a in enumerate(passes(DEMO, [(0, 0)] + [(70, 0)] * 3 + [(0, 0)] * 2)[0])]
    want(x == sorted(x) and x[-1] == x[-2] == 100 + 3 * 0x18, 'a hand faster than the limit turns the pointer back %s' % x)
    # buttons: 0 = pressed; the right one is not the left one; clear works too
    b = [passes(DEMO, [(0, 0)], held=h)[0][0][2] for h in ((), ('left',), ('right',), ('left', 'right'))]
    want(b == [3, 0x13, 3, 0x13], 'the left button %s' % b)
    b = [passes(DEMO.replace('left 8009 (9002)|10', 'right 8009 (9002)&01'), [(0, 0)], held=h)[0][0][2] for h in ((), ('right',))]
    want(b == [3, 2], 'the right button clearing %s' % b)
    # the wheel: a notch is one press of N passes, then N without; up is not down; two notches are two presses; a wrap is no jump
    def turns(text, notches, start=0, code=_G):
        banks = _banks(code)
        apply(banks, False, 0, parse(text))
        mem, ms, out, seen = _mem(banks), Mouse(_Still()), [], []
        ms.wheel = start
        for n in notches:
            ms.wheel = ms.wheel + n & 15
            _, g = _call(mem, GAME, STOP, ms, **regs)
            out.append(mem[0x9002] & 0x30)
            seen.append(g)
        return out, seen
    both = 'patch wheel up 8009 (9002)|10; wheel down 8009 (9002)|20; left 8009 (9002)|40; org A000; ram B000'
    plain7 = passes(None, [(0, 0)] * 7)[1]
    for start in (0, 5, 15):
        u, g = turns(both, [0, -1, 0, 0, 0, 0, 0], start)
        want(u == [0, 16, 16, 0, 0, 0, 0], 'wheel up from %d: %s' % (start, u))
        want(g == plain7, 'the wheel changes a register or R')
        u = turns(both, [0, 1, 1, 0, 0, 0, 0, 0, 0, 0], start)[0]
        want(u == [0, 32, 32, 0, 0, 32, 32, 0, 0, 0], 'two notches down from %d: %s' % (start, u))
    u = turns(both, [0, 1, 0, 0, 0, -1, 0, 0, 0, 0])[0]
    want(u == [0, 32, 32, 0, 0, 16, 16, 0, 0, 0], 'down, then up: %s' % u)
    u = turns(both.replace('|20', '|20 hold 1'), [0, 3, 0, 0, 0, 0, 0, 0])[0]
    want(u == [0, 32, 0, 32, 0, 32, 0, 0], 'hold 1: %s' % u)
    # a wheel part may call the game's own routine: once for a notch, every register kept (this one leaves none of AF, BC, DE, HL as it was)
    sub = _G + bytes(0x40 - len(_G)) + bytes.fromhex('3A0290C6103202900100001100002100009FC9')
    u, g = turns('patch wheel up 8009 call 8040; org A000; ram B000', [0, -1, 0, 0, -3, 0, 0, 0, 0, 0, 0], code=sub)
    want(u == [0, 16, 0, 0, 16, 0, 16, 0, 16, 0, 0], 'a call for each notch: %s' % u)
    want(g == passes(None, [(0, 0)] * 11)[1], 'the called routine changes a register')
    b = [passes(DEMO.replace('left ', 'left+middle '), [(0, 0)], held=h)[0][0][2] for h in ((), ('left',), ('middle',), ('right',))]
    want(b == [3, 0x13, 0x13, 3], 'two buttons for one key %s' % b)
    # two sites for x, each in its turn, and the step also given as the game's own movement byte; at a wall it is what was left to the wall
    b = passes('patch x 8000 (9001) 08..70 move 9002; org A000; ram B000', [(0, 0), (5, 0), (-9, 0), (20, 0), (20, 0)])
    want([a[1] for a in b[0]] == [100, 105, 96, 112, 112], 'x in a byte with move %s' % b[0])
    steps = []
    banks = _banks()
    apply(banks, False, 0, parse('patch x 8000 (9001) 08..70 move 9004; x 800E (9003) 00..FF; org A000; ram B000'))
    mem, ms = _mem(banks), Mouse(_Still(), 250, 3)
    for dx in (0, 5, -9, 30):
        ms.move(dx, 0)
        _call(mem, GAME, STOP, ms, **regs)
        steps.append((mem[0x9001], mem[0x9003], mem[0x9004]))
    want(steps == [(100, 0, 0), (105, 0, 5), (96, 0, 0xF7), (112, 6, 16)], 'two x sites and the movement byte %s' % steps)
    b = [passes(both, [(0, 0)], held=h)[0][0][2] for h in ((), ('left',))]
    want(b == [3, 0x43], 'a button at the wheel\'s site %s' % b)
    b = [passes('switch 9000:64>01; right 8009 (9002)|10; org A000; ram B000', [(0, 0)], held=h)[0][0][::2] for h in ((), ('right',))]
    want(b == [(3, 3), (3, 0x13)], 'a switch with a button %s' % b)
    refuses(lambda: parse('switch 9000:64>01; x 8000 a; org A000; ram B000'), 'a switch with a pointer part')
    refuses(lambda: parse(DEMO.replace('|10', '|10 hold 3')), 'hold on a button')
    refuses(lambda: passes(both.replace('org A000', 'org B006'), []), 'the wheel\'s RAM inside the hooks')
    high = parse(DEMO.replace('ram B000', 'ram D000'))
    refuses(lambda: apply({**{i: bytes(16384) for i in range(8)}, **_banks()}, True, 0, high), 'a 128K game\'s paged memory')
    high = parse(DEMO.replace('ram B000', 'ram D000') + '; never pages')
    banks = {**{i: bytes(16384) for i in range(8)}, **_banks()}
    want((0xD000, 0xD006) in apply(banks, True, 0, high), 'never pages')
    banks = {**{i: bytes(16384) for i in range(8)}, **_banks()}
    want((0xD000, 0xD006) in apply(banks, True, 0, parse(high.text.replace('never pages', 'paged back'))), 'paged back')
    class _Paged(_Still):
        class sim(object):
            class memory(object):
                o7ffd = 0x11
    for top, v in ((1, ()), (0, (1,))):                                 # a hook that runs while another bank is paged is told
        ms = Paging(_Paged())
        ms.top = top
        ms.read_port(None, PORT['x'])
        want(ms.away == v, 'paged back: %s with bank 1 at C000 and %d wanted' % (ms.away, top))
    both = DEMO.replace('left 8009 (9002)|10', 'left 8009 (9010)=18/28')
    for h, v in (((), 0x28), (('left',), 0x18), (('right',), 0x28)):
        banks = {k: bytearray(b) for k, b in _banks().items()}
        banks[2][0x1010] = 0x28
        apply(banks, False, 0, parse(both))
        mem, ms = _mem(banks), Mouse(_Still(), 250, 3)
        for held in (('left',), h):                                     # from held to the state wanted: the byte comes back
            ms.held = set(held)
            _, r = _call(mem, GAME, STOP, ms, **regs)
        want(mem[0x9010] == v and r == pr[1], 'a button\'s byte is %02X with %s, or a register changes' % (mem[0x9010], h))
    two = DEMO.replace('left 8009 (9002)|10', 'left 8009 (9010)=18/28; right+middle 8009 (9011)=00/30')     # two bytes at one site
    for h, v in (((), (0x28, 0x30)), (('left',), (0x18, 0x30)), (('middle',), (0x28, 0)), (('left', 'right'), (0x18, 0))):
        banks = {k: bytearray(b) for k, b in _banks().items()}
        banks[2][0x1010:0x1012] = b'\x28\x30'
        apply(banks, False, 0, parse(two))
        mem, ms = _mem(banks), Mouse(_Still(), 250, 3)
        ms.held = set(h)
        _, r = _call(mem, GAME, STOP, ms, **regs)
        want((mem[0x9010], mem[0x9011]) == v and r == pr[0], 'two buttons\' bytes at one site with %s' % (h,))
    for t in (two.replace('9011', '9010'), two.replace('(9011)=00/30', '(9010)|10'), DEMO.replace('left 8009 (9002)|10', 'left 8009 (9001)=18/28'),
              DEMO.replace('left 8009 (9002)|10', 'wheel up 8009 (9010)=18/28'), both.replace('18/28', '28/28'),
              DEMO.replace('org A000; ram B000', 'org 2100; ram 3F00; page 18; never pages')):
        refuses(lambda t=t: parse(t), repr(t))
    refuses(lambda: passes(both, []), 'a button\'s byte that does not hold its UP value')
    # the engine's own page: hooks and RAM go there, nothing else of the program but the sites changes; a used page is refused
    paged = DEMO.replace('org A000; ram B000', 'org 2100; ram 3F00; page 18')
    banks, page = _banks(), bytearray(8192)
    apply(banks, False, 0, parse(paged), page=page)
    want(any(page[0x100:0x300]) and not any(page[:0x100]) and not any(page[0x300:]) and not any(_mem(banks)[0xA000:0xA300]), 'hooks in a page')
    refuses(lambda: apply(_banks(), False, 0, parse(paged), page=bytearray(b'\1' * 8192)), 'a used page')
    refuses(lambda: apply(_banks(), False, 0, parse(paged)), 'a page the build does not have')
    refuses(lambda: parse(paged.replace('org 2100', 'org A000')), 'an org outside the page')
    # the last place less a byte of the game's (a bat that grows), and whole steps of 4: a tremble of the hand moves nothing
    wide = 'patch x 8000 (9001) 08..F8-(9003)%s; org A000; ram B000'
    for width, top in ((0x1C, 0xDC), (0x2C, 0xCC), (0, 0xF8)):
        banks = _banks()
        b2 = bytearray(banks[2])
        b2[0x1003] = width
        banks[2] = bytes(b2)
        apply(banks, False, 0, parse(wide % ''))
        mem, ms, out = _mem(banks), Mouse(_Still(), 250, 3), []
        for dx in [0] + [20] * 9 + [-20] * 13:
            ms.move(dx, 0)
            _, r = _call(mem, GAME, STOP, ms, **regs)
            out.append(mem[0x9001])
        want(max(out) == top == out[9] and out[10] == top - 20 and out[-1] == 8, 'a last place of F8 less %02X: %s' % (width, out))
    b = [a[1] for a in passes(wide % ' by 4', [(0, 0), (3, 0), (1, 0), (-1, 0), (1, 0), (-3, 0), (-1, 0), (-9, 0), (1, 0), (50, 0), (0, 0), (0, 0)])[0]]
    want(b == [100, 100, 104, 104, 104, 104, 100, 92, 92, 116, 140, 140], 'whole steps of 4: %s' % b)
    for t in (wide % ' by 3', wide % ' limit 2 by 4', wide % ' /2 by 4'):
        refuses(lambda t=t: parse(t), repr(t))
    # the registers and R are the original's in a pass that moves too, but for what the step changes
    _, gr = passes(DEMO, [(0, 0), (9, 9)], held=('left',))
    want(all(gr[1][k] == pr[1][k] for k in ('bc', 'de', 'sp', 'r')), 'a moving pass changes BC, DE, SP or R')
    # negatives: each must be refused
    refuses(lambda: passes(DEMO.replace('org A000', 'org 9000'), []), 'an org on used RAM')
    refuses(lambda: passes(DEMO.replace('ram B000', 'ram A010'), []), 'RAM inside the hooks')
    refuses(lambda: passes(DEMO.replace('800E', '8001'), []), 'two sites that overlap')
    for t in ('patch x 8000 a', 'patch x 8000 b; org A000; ram B000', 'patch x 8000 a; x 8000 (9000) 0..9; org A000; ram B000',
              'patch left 8000 (9000)|1; left 8009 (9000)|1; org A000; ram B000', 'patch x 8000 a move 9000; org A000; ram B000', 'switch 79B2=1', 'wheel', 'patch wheel 8000 (9000)|1; org A000; ram B000', 'own 5',
              'patch x 8000 (9000) B0..10; org A000; ram B000', 'patch x 8000 a limit 80; org A000; ram B000'):
        refuses(lambda t=t: parse(t), repr(t))
    for op in (b'\xC9\x00\x00', b'\x18\x00\x00', b'\xF5\x00\x00', b'\x3E\x01\xCD\x00\x90'):
        refuses(lambda op=op: apply(_banks(op), False, 0, parse(DEMO)), 'a site with %s' % op.hex(' '))
    bad += _amx_selfcheck()
    # the switch: the bytes named, no others; a build with another byte there is refused
    banks, was = _banks(), _banks()
    apply(banks, False, 0, parse('switch 9000:64>01'))
    want([a for a in range(65536) if _mem(banks)[a] != _mem(was)[a]] == [0x9000], 'the switch changed other bytes')
    refuses(lambda: apply(_banks(), False, 0, parse('switch 9000:63>01')), 'a switch on another byte')
    # the notes line
    o, why = setting('x\n- Mouse: %s: the bat: read in the code\n' % DEMO)
    want(o is not None and len(o.parts) == 3 and why == 'the bat: read in the code', 'the notes line %s' % (why,))
    want(setting('- Mouse: own: ENTER on the options page')[0].route == 'own' and setting('no line') == (None, ''), 'own / no line')
    want(setting('- Mouse: patch x')[0] is None, 'a broken notes line was taken')
    # the finder: a real reader's shape is found, one port alone and an AMX look-alike are not
    rd = bytes.fromhex('01dffbed783200 9006ffed78 01dfffed78 01dffaed782f'.replace(' ', ''))
    want({w for _, _, w in look({2: rd.ljust(16384, b'\0')})['kempston']} == {'x', 'y', 'buttons'}, 'a Kempston mouse reader is not found')
    want(not look({2: b'\x01\xDF\xFF\xED\x78'.ljust(16384, b'\0')})['kempston'], 'one port alone is taken for a mouse')
    want(look({2: bytes.fromhex('d35fd37fdb3fdbdfed4d').ljust(16384, b'\0')})['amx'] and not look({2: b'\xD3\x5F\xD3\x7F'.ljust(16384, b'\0')})['amx'],
         'the AMX finder')
    want(report(look({2: bytes(16384)})) == [] and len(report(look({2: rd.ljust(16384, b'\0')}))) == 2, 'the survey lines')
    for top, locked, outs, seen in ((0, False, ((0x7FFD, 0x10), (0x7FFD, 0), (0xBFFD, 3), (0x7FFF, 3)), []), (0, False, ((0x7FFD, 0), (0x3FFD, 0x13)), [3]),
                                    (5, False, ((0x00FD, 4),), [4]), (0, True, ((0x7FFD, 3),), []), (0, False, ((0x7FFD, 0x20), (0x7FFD, 3)), [])):
        pg = Paging(_Still())
        pg.top, pg.locked, pg.seen = top, locked, []
        for port, v in outs:
            pg.write_port(None, port, v)
        want(pg.seen == seen, 'paging seen by the trial: %s, not %s' % (pg.seen, seen))
    # the model itself: the ports' decode, 0 = pressed
    ms = Mouse(_Still(), 5, 6)
    ms.held = {'left'}
    want([ms.value(p)[1] for p in (0xFBDF, 0x0BDF, 0xFFDF, 0xFADF, 0xFEDF, 0xFB1F)] == [5, 5, 6, 0x0D, None, None], 'the ports\' model')
    return bad


def main(argv):
    from .z80tonex import load_snapshot
    if argv[:1] == ['look'] and len(argv) == 2:
        print('\n'.join(report(look(load_snapshot(argv[1]).banks))) or 'no mouse reader found')
        return 0
    if argv[:1] == ['trial'] and len(argv) >= 4:
        import argparse
        ap = argparse.ArgumentParser(prog='python -m nexclash.mouse trial')
        ap.add_argument('snapshot')
        ap.add_argument('option', help='the route as in the notes line, or the notes file')
        ap.add_argument('--watch', required=True, help='x=ADDR,y=ADDR,left=ADDR:MASK,wheelup=ADDR:MASK (hex): what the mouse should change; up=ADDR for a y counted from the bottom')
        ap.add_argument('--start', default='', help='start keys (as `Pace start`)')
        ap.add_argument('--split', type=int, default=0, help='frames before the trial starts')
        ap.add_argument('--frames', type=int, default=60)
        ap.add_argument('--step', type=int, default=3, help='counts a frame')
        a = ap.parse_args(argv[1:])
        text = a.option
        if text.endswith('.md'):
            with open(text, encoding='utf-8') as f:
                opt, why = setting(f.read())
            if opt is None:
                print('mouse trial: the notes have no usable %r line %s' % (NOTE_KEY, why))
                return 2
        else:
            opt = parse(text)
        watch = {}
        for w in a.watch.split(','):
            k, _, v = w.partition('=')
            ad, _, mask = v.partition(':')
            watch[k.strip()] = (int(ad, 16), int(mask or 'FF', 16)) if k.strip() in BUTTON or k.strip().startswith('wheel') else int(ad, 16)
        bad, lines = trial(a.snapshot, opt, watch, a.start, a.split, a.frames, a.step)
        print('\n'.join(lines))
        return 1 if bad else 0
    if argv[:1] == ['build'] and len(argv) == 4:
        size, said = build(argv[1], argv[2], parse(argv[3]))
        print('%s (%d bytes)' % (argv[2], size), *said, sep='\n  ')
        return 0
    if argv in ([], ['selfcheck']):
        bad = selfcheck()
        print('\n'.join(bad) or 'mouse: OK')
        return 1 if bad else 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
