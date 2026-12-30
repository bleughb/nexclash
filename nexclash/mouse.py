"""The Next's PS/2 mouse in a Spectrum game: an NXC option any engine can expose (shared plumbing, no game in it; docs/MOUSE.md).

The Next answers as a Kempston mouse, so a game that reads one needs no emulation. Routes, the notes line `- Mouse: ROUTE: evidence`:

  own                            the game reads a Kempston mouse and the player chooses it in the game: nothing is built
  switch 79B2:00>01[,...]        the game reads one behind a switch its menu does not offer: the option's build sets the bytes
  patch x 8E2D a limit 18; left 848A (9595)|10; org EBA4; ram EBA0
                                 a game with a pointer or a bat and no mouse: hooks add the mouse where the game moves it
  none                           no option (keys only, or no use for one)

Parts of a patch, all numbers hex, `;` between them:
  x|y SITE a [limit N] [/2|/4|*2] [flip]          SITE: the register A holds this pass's signed step; the mouse's step is added, the game's
                                                  own walls hold. limit: the most it adds a pass (default 18); the rest waits for the next pass
  x|y SITE (ADDR) LO..HI [limit N] [/2|/4|*2] [flip]   the position byte at ADDR, kept inside LO..HI
  left|right|middle SITE (ADDR)|MASK  or  (ADDR)&MASK   button held: the bits are set, or cleared, after the code at SITE ran
  org ADDR; ram ADDR                              where the hooks go and 6 bytes for them: both free RAM, 128K: 0x4000-0xBFFF
SITE: whole instructions from there on (3 bytes or more) move into the hook: none may jump, touch the stack, or be jumped into past the first.

Without a mouse nothing moves: the counters stand still and the buttons read as up. An AMX mouse is another machine (Z80 PIO, an interrupt
a step): amx() finds its readers, no route drives them. `python -m nexclash.mouse look|trial|selfcheck`.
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
    ('the PS/2 socket must be set to Mouse in the Next\'s own settings (the default from core 3.00)', 'the Next manual, 3rd ed.'),
)
PORT = {'x': 0xFBDF, 'y': 0xFFDF, 'buttons': 0xFADF}
BUTTON = {'right': 1, 'left': 2, 'middle': 4}             # port 0xFADF, 0 = pressed
NOTE_KEY = '- Mouse:'
MENU = 'Mouse'
ROUTES = ('own', 'switch', 'patch', 'none')
RAM = 6                                                   # R, a byte, X seen, last X, Y seen, last Y
LIMIT = 0x18
FEATURE = 'Mouse support: an option, off by default'


class Part(object):
    """One hook: what ('x', 'y' or a button), at, form ('a', 'mem', 'set', 'clear'), addr, lo, hi, limit, shift, flip, mask."""

    def __init__(self, what, at, form, **k):
        self.what, self.at, self.form = what, at, form
        self.addr, self.lo, self.hi = k.get('addr'), k.get('lo'), k.get('hi')
        self.limit, self.shift, self.flip, self.mask = k.get('limit', LIMIT), k.get('shift', 0), k.get('flip', False), k.get('mask')


class Option(object):
    def __init__(self, route, pokes=(), parts=(), org=None, ram=None, text=''):
        self.route, self.pokes, self.parts, self.org, self.ram, self.text = route, list(pokes), list(parts), org, ram, text


_MOVE = re.compile(r'(x|y) ([0-9a-f]{4}) (?:(a)|\(([0-9a-f]{4})\) ([0-9a-f]{1,2})\.\.([0-9a-f]{1,2}))'
                   r'(?: limit ([0-9a-f]{1,2}))?(?: (/2|/4|\*2))?( flip)?$')
_PRESS = re.compile(r'(left|right|middle) ([0-9a-f]{4}) \(([0-9a-f]{4})\)([|&])([0-9a-f]{1,2})$')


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
    if route == 'switch':
        pokes = []
        for p in rest.split(','):
            m = re.match(r'\s*([0-9a-f]{4}):([0-9a-f]{2})>([0-9a-f]{2})\s*$', p)
            if not m:
                raise ValueError('mouse switch %r: ADDR:OLD>NEW, all hex' % p)
            pokes.append(tuple(int(x, 16) for x in m.groups()))
        return Option(route, pokes=pokes, text=t)
    parts, place = [], {}
    for p in (x.strip() for x in rest.split(';')):
        m, b, o = _MOVE.match(p), _PRESS.match(p), re.match(r'(org|ram) ([0-9a-f]{4})$', p)
        if m:
            w, at, a, addr, lo, hi, limit, scale, flip = m.groups()
            k = dict(limit=int(limit, 16) if limit else LIMIT, shift={None: 0, '/2': 1, '/4': 2, '*2': -1}[scale], flip=bool(flip))
            if not a:
                k.update(addr=int(addr, 16), lo=int(lo, 16), hi=int(hi, 16))
                if k['lo'] >= k['hi']:
                    raise ValueError('mouse patch %r: LO..HI, the lower first' % p)
            if not 1 << max(k['shift'], 0) <= k['limit'] <= 0x3F:
                raise ValueError('mouse patch %r: limit 1..3F, and at least one step of the scale' % p)
            parts.append(Part(w, int(at, 16), 'a' if a else 'mem', **k))
        elif b:
            w, at, addr, op, mask = b.groups()
            parts.append(Part(w, int(at, 16), 'set' if op == '|' else 'clear', addr=int(addr, 16), mask=int(mask, 16)))
        elif o:
            place[o.group(1)] = int(o.group(2), 16)
        else:
            raise ValueError('mouse patch: %r is no part (docs/MOUSE.md)' % p)
    whats = [p.what for p in parts]
    if not parts or len(set(whats)) != len(whats) or len({p.at for p in parts}) != len(parts):
        raise ValueError('mouse patch: one part each for x, y and a button, at a site of its own')
    if set(place) != {'org', 'ram'}:
        raise ValueError('mouse patch: org ADDR and ram ADDR are missing')
    return Option(route, parts=parts, org=place['org'], ram=place['ram'], text=t)


def setting(notes):
    """The notes' `- Mouse:` line -> (Option or None, evidence or the problem); None, '' without one."""
    for line in (notes or '').splitlines():
        if line.startswith(NOTE_KEY):
            v, cut = line[len(NOTE_KEY):].strip(), None
            m = re.match(r'(own|none)\b|(switch|patch)\s', v)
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


def _span(mem, at):
    """Whole instructions from `at` until >= 3 bytes -> (bytes, their R steps). ValueError: one cannot run from a hook."""
    d, a, out, m1 = joy._dis(mem), at, bytearray(), 0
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
    """D = the step this pass, taken off the mouse's count; HL, A, E and F used. The rest over the limit stays for the next pass."""
    seen = ram + (2 if p.what == 'x' else 4)
    back = (p.what == 'y') != p.flip                                    # the count runs against the screen: last - now
    c = bytearray(b'\x01' + _w(PORT[p.what]) + b'\xED\x58')             # LD BC,port / IN E,(C)
    c += b'\x21' + _w(seen) + b'\x7E\x36\x01\x23\xB7\x20\x01\x73'       # LD HL,seen / LD A,(HL) / LD (HL),1 / INC HL / OR A / JR NZ,+1 / LD (HL),E
    c += b'\x7E\x93' if back else b'\x7B\x96'                           # LD A,(HL) / SUB E   or   LD A,E / SUB (HL)
    n = p.limit
    neg = bytes([0xFE, 256 - n, 0x30, 2, 0x3E, 256 - n])                # CP -n / JR NC,+2 / LD A,-n
    pos = bytes([0xFE, n + 1, 0x38, 2, 0x3E, n])                        # CP n+1 / JR C,+2 / LD A,n
    c += b'\xB7' + bytes([0xFA, 0, 0])                                  # OR A / JP M,neg  (set below)
    fix = len(c) - 2
    c += pos + bytes([0x18, len(neg)])
    neg_at = len(c)
    c += neg
    if p.shift > 0:
        c += bytes([0xE6, 256 - (1 << p.shift)])                        # AND: whole steps only, the rest is not taken
    c += b'\x57\x7E' + (b'\x92' if back else b'\x82') + b'\x77'         # LD D,A / LD A,(HL) / SUB D or ADD A,D / LD (HL),A
    c += b'\xCB\x2A' * max(p.shift, 0) + b'\xCB\x22' * max(-p.shift, 0)     # SRA D ... or SLA D
    return c, fix, neg_at


def hook(p, orig, m1, org, ram):
    """The hook of one part for `org`: every register, the flags and R come back as the moved instructions `orig` leave them, but for what the
    part is there to change. -> bytes."""
    rr, rt = ram, ram + 1
    pad = len(orig) - 3
    delta = (m1 - 4 - 2 - pad) % 128                                    # as joystick.hook: CALL, PUSH AF, LD A,R before; LD A,(rt), RET, NOPs after
    c = bytearray(b'\xF5\xED\x5F\xC5\x4F\xE6\x80\x47\x79' + bytes([0xC6, delta, 0xE6, 0x7F]) + b'\xB0\x32' + _w(rr) + b'\xC1\xF1')
    save, load = b'\xE5\xD5\xC5\xF5', b'\xF1\xC1\xD1\xE1'               # PUSH HL DE BC AF
    if p.what in BUTTON:
        c += orig + save + b'\x01' + _w(PORT['buttons']) + b'\xED\x78'
        body = b'\x21' + _w(p.addr) + b'\x7E' + (bytes([0xF6, p.mask]) if p.form == 'set' else bytes([0xE6, p.mask ^ 255])) + b'\x77'
        c += b'\x2F' + bytes([0xE6, BUTTON[p.what], 0x28, len(body)]) + body + load      # CPL / AND bit / JR Z
    else:
        c += save
        s, fix, neg_at = _step(p, ram)
        s[fix:fix + 2] = _w(org + len(c) + neg_at)
        c += s
        if p.form == 'a':
            c += b'\xF1\xF5\x82\x32' + _w(rt) + load + b'\x3A' + _w(rt)              # POP AF / PUSH AF / ADD A,D / LD (rt),A / ... / LD A,(rt)
        else:
            up = b'\x82' + (b'\x30\x08' if p.hi == 255 else b'\x38\x04' + bytes([0xFE, p.hi + 1, 0x38, 0x0E]))
            if p.hi == 255:                                            # ADD A,D / JR NC,store / LD A,255 / JR store
                up = b'\x82\x30\x0D\x3E\xFF\x18\x09'
            else:                                                      # ADD A,D / JR C,hi / CP hi+1 / JR C,store / hi: LD A,hi / JR store
                up = b'\x82\x38\x04' + bytes([0xFE, p.hi + 1, 0x38, 0x0D, 0x3E, p.hi, 0x18, 0x09])
            down = b'\x82\x30\x04' + bytes([0xFE, p.lo, 0x30, 0x02, 0x3E, p.lo])     # ADD A,D / JR NC,lo / CP lo / JR NC,store / lo: LD A,lo
            body = b'\x3A' + _w(p.addr) + b'\xCB\x7A' + bytes([0x20, len(up)]) + up + down + b'\x32' + _w(p.addr)
            c += b'\x7A\xB7' + bytes([0x28, len(body)]) + body + load   # LD A,D / OR A / JR Z: no step, no write
        c += orig
    c += b'\x32' + _w(rt) + b'\x3A' + _w(rr) + b'\xED\x4F\x3A' + _w(rt) + b'\xC9'
    return bytes(c)


def apply(banks, is128, port7ffd, opt):
    """The option written into {bank: 16K}: the changed banks are new bytes objects. ValueError: a byte is not what the notes say, or the place for
    the hooks is not zero. -> [(lo, hi)] the ranges changed (the hooks, their RAM, the sites or the switched bytes)."""
    class Snap(object):
        pass
    snap = Snap()
    snap.banks, snap.is128, snap.port7ffd = banks, is128, port7ffd
    mem, top = joy.snap_view(snap), (port7ffd & 7) if is128 else 0
    done = []
    if opt.route == 'switch':
        for a, old, new in opt.pokes:
            if a < 0x4000 or mem[a] != old:
                raise ValueError('%04X holds %02X, the notes say %02X' % (a, mem[a], old))
            mem[a] = new
            done.append((a, a + 1))
    elif opt.route == 'patch':
        end = 0xC000 if is128 else 0x10000
        at, todo = opt.org, []
        for p in opt.parts:
            if is128 and not 0x4000 <= p.at < 0xC000:
                raise ValueError('%04X: a 128K site lies at 4000-BFFF' % p.at)
            orig, m1 = _span(mem, p.at)
            h = hook(p, orig, m1, at, opt.ram)
            todo.append((p.at, orig, at, h))
            at += len(h)
        spans = [(a, a + len(o)) for a, o, _, _ in todo] + [(opt.org, at), (opt.ram, opt.ram + RAM)]
        for i, (lo, hi) in enumerate(spans):
            if any(lo < h2 and l2 < hi for l2, h2 in spans[i + 1:]):
                raise ValueError('%04X-%04X: sites, hooks and their RAM overlap' % (lo, hi - 1))
        for lo, hi in spans[-2:]:
            if lo < 0x4000 or hi > end or any(mem[lo:hi]):
                raise ValueError('%04X-%04X is not free RAM (zero) in the build' % (lo, hi - 1))
        for a, orig, to, h in todo:
            mem[to:to + len(h)] = list(h)
            mem[a:a + len(orig)] = list(b'\xCD' + _w(to) + bytes(len(orig) - 3))
        done = spans
    for b, lo in ((top, 0xC000), (5, 0x4000), (2, 0x8000)):             # the fixed banks last: they win
        if b in (2, 5) and lo == 0xC000:
            continue
        banks[b] = bytes(mem[lo:lo + 0x4000])
    return done


def variant(nex, opt, is128, port7ffd=0):
    """A finished .nex with the option in: same length and layout, the default build untouched."""
    from . import joyauto, nxc
    banks = dict(nxc.nex_banks(nex))
    before = dict(banks)
    apply(banks, is128, port7ffd, opt)
    out = bytearray(nex)
    for b, data in banks.items():
        if data != before[b]:
            at = joyauto._bank_at(nex, b)
            out[at:at + 16384] = data
    return bytes(out)


def add(z80, out, name, m, notes, say):
    """nxcout.package's step: a game whose notes have a `switch` or `patch` line gets the toggle "Mouse", its builds beside the others (as
    joyauto.add). Asked for by the notes only: no game changes by itself. -> the new-feature lines."""
    import os
    opt, why = setting(notes)
    if opt is None and why:
        say('Mouse     : no option made - %s' % why)
    if opt is None or opt.route not in ('switch', 'patch') or not m.get('default') or MENU in m.get('toggles', {}):
        return []
    from . import z80tonex as zt
    snap, made = zt.Z80Snapshot(z80), {}

    def build(f):
        if f is None:
            return None
        with open(os.path.join(out, f), 'rb') as h:
            data = variant(h.read(), opt, snap.is128, snap.port7ffd if snap.is128 else 0)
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
    m.setdefault('toggles', {})[MENU] = entry
    say('Mouse     : option "%s" made (%s)' % (MENU, opt.route))
    return [FEATURE]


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
        out.append('- code like an AMX mouse driver at %s: the Next has no such mouse (docs/MOUSE.md)' % ', '.join(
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


def trial(path, opt, watch, start='', split=0, frames=60, step=3, pokes=()):
    """The option on the game's snapshot in the shared machine with a made-up mouse. watch: {'x': addr, 'y': addr, 'left': (addr, mask)}, what the
    mouse should change. Both machines run the start keys (simrun.parse_keys) to frame `split`; then, each from that state:
      still      no movement: a patch leaves every watched position as in the original without it, frame by frame; a game's own reader leaves
                 it where it is
      each way   `step` counts a frame: the position ends to the right of (left of, above, below) the still run's
      button     held: the byte has the bits in some frame, and not without it
    -> (problems, report lines)"""
    from .machine import Machine
    from .simrun import parse_keys, held_at
    from .z80tonex import load_snapshot
    s = load_snapshot(path)
    banks = dict(s.banks)
    apply(banks, s.is128, s.port7ffd if s.is128 else 0, opt)
    mo, mp = Machine(path), Machine(path)
    for m, src in ((mp, banks),):
        if m.is128:
            for b in range(8):
                m.sim.memory.banks[b][:] = list(src[b])
        else:
            m.sim.memory[0x4000:0x10000] = list(src[5]) + list(src[2]) + list(src[0])
        for a, v in pokes:
            m.sim.memory[a] = v
    sched, mice = parse_keys(start), {}
    for m in (mo, mp):
        mice[m] = Mouse(m)
        m.sim.set_tracer(mice[m])
        for f in range(split):
            m.frame(frozenset(held_at(sched, f)))
    states, at = {m: m.save() for m in (mo, mp)}, (mice[mp].x, mice[mp].y)

    def go(m, dx=0, dy=0, held=()):
        m.load(states[m])
        m.sim.set_tracer(mice[m])
        ms, out = mice[m], []
        ms.x, ms.y, ms.held = at[0], at[1], set(held)
        for _ in range(frames):
            ms.move(dx, dy)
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
    if opt.route == 'patch':
        say(all(a[k] == b[k] for a, b in zip(base, still) for k in axes), 'still: %s as the original over %d frames' % (' and '.join(axes), frames))
    else:                                                               # the game's own reader: the original does not run it
        say(all(b[k] == still[0][k] for b in still for k in axes), 'still: %s do not move over %d frames' % (' and '.join(axes), frames))
    for k, name, d, sign in (('x', 'right', (step, 0), 1), ('x', 'left', (-step, 0), -1), ('y', 'down', (0, -step), 1), ('y', 'up', (0, step), -1)):
        if k in watch:
            run = go(mp, *d)
            most = max(sign * (r[k] - q[k]) for r, q in zip(run, still))
            say(most > 0 and all(sign * (r[k] - q[k]) >= 0 for r, q in zip(run, still)),
                '%-5s: %s from %d, still %d, moved %d (most %+d)' % (name, k, still[0][k], still[-1][k], run[-1][k], sign * most))
    for k in BUTTON:
        if k in watch:
            mask = watch[k][1]
            on, off = any(r[k] & mask for r in go(mp, held=(k,))), any(r[k] & mask for r in still)
            say(on and not off, 'button %s: the bits %02X of 0x%04X %s when held, %s when not' % (
                k, mask, watch[k][0], 'set' if on else 'not set', 'set' if off else 'clear'))
    if opt.route == 'switch':
        say(all(mice[mp].reads.get(k) for k in axes), 'the game reads the mouse\'s ports: %s' % (mice[mp].reads or 'none'))
    return bad, lines


# ------------------------------------------------------------------------------------------- selfcheck
class _Still(object):
    def read_port(self, regs, port):
        return 0xFF

    def write_port(self, regs, port, value, *x):
        pass


def _call(mem, at, stop, mouse, **regs):
    """Run a made-up program from `at` to `stop` -> the registers {name: value} and R."""
    from skoolkit.simulator import Simulator
    sim = Simulator(mem, dict({'SP': 0x7F00, 'PC': at}, **regs))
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
    # buttons: 0 = pressed; the right one is not the left one; clear works too
    b = [passes(DEMO, [(0, 0)], held=h)[0][0][2] for h in ((), ('left',), ('right',), ('left', 'right'))]
    want(b == [3, 0x13, 3, 0x13], 'the left button %s' % b)
    b = [passes(DEMO.replace('left 8009 (9002)|10', 'right 8009 (9002)&01'), [(0, 0)], held=h)[0][0][2] for h in ((), ('right',))]
    want(b == [3, 2], 'the right button clearing %s' % b)
    # the registers and R are the original's in a pass that moves too, but for what the step changes
    _, gr = passes(DEMO, [(0, 0), (9, 9)], held=('left',))
    want(all(gr[1][k] == pr[1][k] for k in ('bc', 'de', 'sp', 'r')), 'a moving pass changes BC, DE, SP or R')
    # negatives: each must be refused
    refuses(lambda: passes(DEMO.replace('org A000', 'org 9000'), []), 'an org on used RAM')
    refuses(lambda: passes(DEMO.replace('ram B000', 'ram A010'), []), 'RAM inside the hooks')
    refuses(lambda: passes(DEMO.replace('800E', '8001'), []), 'two sites that overlap')
    for t in ('patch x 8000 a', 'patch x 8000 b; org A000; ram B000', 'patch x 8000 a; x 8009 a; org A000; ram B000', 'switch 79B2=1', 'wheel', 'own 5',
              'patch x 8000 (9000) B0..10; org A000; ram B000', 'patch x 8000 a limit 80; org A000; ram B000'):
        refuses(lambda t=t: parse(t), repr(t))
    for op in (b'\xC9\x00\x00', b'\x18\x00\x00', b'\xF5\x00\x00', b'\x3E\x01\xCD\x00\x90'):
        refuses(lambda op=op: apply(_banks(op), False, 0, parse(DEMO)), 'a site with %s' % op.hex(' '))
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
        ap.add_argument('--watch', required=True, help='x=ADDR,y=ADDR,left=ADDR:MASK (hex): what the mouse should change')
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
            watch[k.strip()] = (int(ad, 16), int(mask or 'FF', 16)) if k.strip() in BUTTON else int(ad, 16)
        bad, lines = trial(a.snapshot, opt, watch, a.start, a.split, a.frames, a.step)
        print('\n'.join(lines))
        return 1 if bad else 0
    if argv in ([], ['selfcheck']):
        bad = selfcheck()
        print('\n'.join(bad) or 'mouse: OK')
        return 1 if bad else 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
