"""Can the start file reach every later part of the game? A start state that lacks parts the game loads later from tape or disk plays its
first part and then waits for a tape that is not there: nothing in a build says so, and a recording of the first part does not show it.

    python -m nexclash.laterparts STATE [--tape TAPE ..] [--disk DISK] [--rzx RECORDING] [--json]
    python -m nexclash.laterparts make TAPE OUT.z80 --machine 48|128      the tape loaded to its end, start menus answered (tape2snap stops there)
    python -m nexclash.laterparts --selfcheck

Verdicts (`find`): NONE nothing loads later | HELD loads later, held in memory | MISSING loads later, NOT held: which blocks, how many
bytes | UNKNOWN cannot tell: why. Each comes with its evidence (addresses, blocks, frames) and, where one is proven, the cure.

- code      the state's own code followed from its PC, stack returns and interrupt routine: a tape or disk loader reached is LIVE. A loader
            that is there and not reached is "code only": mostly what is left of the first load, no alarm by itself. The load of a player's
            saved game (the same block is saved, or the save stands beside it) is no later part.
- tape      its layout (nexclash/tapeclass.py) and its contents: each data block looked for in every bank: as it is, reversed, XORed or added to with one value or with its address's low byte.
            Told apart: the loading screen, markers, blocks passed before the state was taken (loaders, packed code), copies, other programs
            on the tape. "Passed" comes from the last block that lies in the state, and from the tape loaded in the toolkit.
- machine   (docs/kb/lessons/tape-banks-need-128k-start.json is the other side of it: the start a tape patch makes) a 48K state with blocks missing: the tape is loaded as a 128K machine; blocks that lie in its banks give the cure.
- text      a prompt that asks for the tape to be started, turned or rewound, in a program that saves nothing.
- recording its own snapshot's machine and contents, and tape loads that happen in it (hundreds of port reads a frame with the tape's edges).
Not seen: a game in BASIC that loads its scenarios by name while the state stands in its code; packed blocks after the state's place on a tape are named missing also when the game never asks for them; a load through a routine
reached by a computed jump only is "code only"; disks other than TR-DOS; protected loaders that no longer stand in memory."""
import collections
import hashlib
import json
import math
import os
import re
import sys
import tempfile

NONE, HELD, MISSING, UNKNOWN = 'none', 'held', 'missing', 'unknown'
TEXT = {NONE: 'nothing loads later', HELD: 'loads later, held in memory', MISSING: 'loads later, NOT held', UNKNOWN: 'cannot tell'}
WIN = 8                         # bytes compared at once
SMALL = 300                     # a data block up to this many bytes is a header, a marker or a loader stub
PART = 8000                     # another program of this size on the tape may be a part of the game
WHOLE = 30000                   # a load of this many bytes in one piece is the whole game: its first load
SCREEN = range(6144, 6930)      # lengths of a loading screen's block
FOUND = 0.25                    # share of a block's windows that lie in the state: the block was loaded (levels change as they are played)
TOUCHED = 0.05                  # the same of a long block's own windows: it was loaded and has been written over since
KEYS = ('ENTER', 'SPACE', '1', '0', 'S', '5')      # what a start menu with tape left is offered, in this order
FIRST = 0x5B00
ROM_LOAD = range(0x0556, 0x056D)
ROM_SAVE = range(0x04C2, 0x053F)
DISK_ROM = (0x3D13, 0x3D2F, 0x3D1A)


# --- the state ---------------------------------------------------------------------------------------------------------------------
class State:
    """banks: {number: 16384 bytes}; view: the 64K the program sees (ROM as zeros); pc, sp, im, i"""

    def __init__(self, ram, pc=0, sp=0, im=1, i=0x3F, out7ffd=0):
        ram = bytes(ram)
        self.is128 = len(ram) == 0x20000
        order = range(8) if self.is128 else (5, 2, 0)
        self.banks = {b: ram[k * 0x4000:(k + 1) * 0x4000] for k, b in enumerate(order)}
        self.view = bytes(0x4000) + self.banks[5] + self.banks[2] + self.banks[(out7ffd & 7) if self.is128 else 0]
        self.ram, self.pc, self.sp, self.im, self.i, self.top = ram, pc, sp, im, i, (out7ffd & 7) if self.is128 else 0

    machine = property(lambda s: '128K' if s.is128 else '48K')


def of_snapshot(s):
    return State(s.ram(-1), s.pc, s.sp, s.im, s.i, getattr(s, 'out7ffd', 0) or 0)


def read_state(path):
    from skoolkit.snapshot import Snapshot
    s = Snapshot.get(path)
    if s is None:
        raise ValueError('%s is no .z80, .sna or .szx snapshot' % os.path.basename(path))
    return of_snapshot(s)


# --- code --------------------------------------------------------------------------------------------------------------------------
def _w(m, a):
    return m[a & 0xFFFF] | m[(a + 1) & 0xFFFF] << 8


def _length(m, a):
    """Length of the Z80 instruction at a."""
    op = m[a]
    if op in (0xDD, 0xFD):
        q = m[(a + 1) & 0xFFFF]
        if q == 0xCB:
            return 4
        if q in (0xDD, 0xFD, 0xED):
            return 1
        return 1 + _plain(q) + (q in (0x34, 0x35, 0x36) or 0x40 <= q < 0xC0 and q != 0x76 and
                                (q & 7 == 6 or 0x70 <= q < 0x78))
    if op == 0xED:
        return 4 if m[(a + 1) & 0xFFFF] & 0xC7 == 0x43 else 2
    return 2 if op == 0xCB else _plain(op)


def _plain(op):
    if op in (0x01, 0x11, 0x21, 0x31, 0x22, 0x2A, 0x32, 0x3A, 0xC3, 0xCD) or op & 0xC7 in (0xC2, 0xC4):
        return 3
    if op in (0x10, 0x18, 0x20, 0x28, 0x30, 0x38, 0xD3, 0xDB) or op & 0xC7 in (0x06, 0xC6):
        return 2
    return 1


def reached(st):
    """The state's code followed from where it stands -> ({address of each instruction}, [(address, target)] calls and jumps into the ROM,
    how many computed jumps were not followed)."""
    m, todo, seen, rom, holes = st.view, [st.pc], set(), [], 0
    sp = st.sp
    for k in range(24):                              # return addresses: a word after a CALL
        r = _w(m, sp + 2 * k)
        if sp + 2 * k < 0xFFFF and r >= FIRST + 3 and (m[r - 3] == 0xCD or m[r - 3] & 0xC7 == 0xC4):
            todo.append(r)
    if st.im == 2:
        todo.append(_w(m, st.i << 8 | 0xFF))
    if st.pc < 0x4000:
        todo.append(_w(m, sp))
    while todo:
        a = todo.pop()
        while 0x4000 <= a < 0xFFFE and a not in seen:
            seen.add(a)
            op, n = m[a], _length(m, a)
            if m[a:a + n].count(0) == n and m[a:a + 8] == bytes(8):
                break                                # empty memory is no code
            t = None
            if op in (0xC3, 0xCD) or op & 0xC7 in (0xC2, 0xC4):
                t = _w(m, a + 1)
            elif op in (0x10, 0x18, 0x20, 0x28, 0x30, 0x38):
                t = (a + 2 + (m[a + 1] ^ 0x80) - 0x80) & 0xFFFF
            elif op == 0x21 and _w(m, a + 1) >= FIRST and m[a + 3] == 0xE5:
                t = _w(m, a + 1)                     # LD HL,nn / PUSH HL: an address to return to
            elif op == 0xE9 or op in (0xDD, 0xFD) and m[a + 1] == 0xE9:
                holes += 1
            if t is not None and t < 0x4000:
                rom.append((a, t))
            elif t is not None:
                todo.append(t)
            if op in (0xC3, 0x18, 0xC9, 0xE9) or op in (0xDD, 0xFD) and m[a + 1] == 0xE9 or op == 0xED and m[a + 1] in (0x45, 0x4D):
                break
            a += n
    return seen, rom, holes


def loaders(st):
    """-> dict: live / code_only: [(address, what, start or None, length or None)], saves: the same of saves, holes, basic"""
    from . import saveblocks
    from .snapinfo import BASIC_RETURNS, _basic_loads
    m = st.view
    seen, rom, holes = reached(st)
    known = {a: (kind, ix, de) for a, kind, ix, de in saveblocks.calls(m)}
    live, only, saves, maybe, near_saves = [], [], [], [], []

    def regs(a):
        ix, de = saveblocks._set_before(m, a)
        return ix, de
    for a, t in rom:
        if t in ROM_LOAD:
            ix, de = regs(a)
            near = m[max(FIRST, a - 40):a]
            if not (b'\x37' in near or b'\x14\x08\x15' in near or ix is not None and de is not None):
                maybe.append((a, 'a call of the ROM\'s tape load', ix, de))
                continue                                 # LD-BYTES wants the carry flag set: mostly bytes that only look like a call
            if ix is not None and de is not None and (de >= WHOLE or ix == 0x4000 and de == 6912):
                only.append((a, 'the first load', ix, de))
            else:
                live.append((a, 'the ROM\'s tape load', ix, de))
        elif t in ROM_SAVE:
            (saves if regs(a) != (None, None) else near_saves).append((a, 'the ROM\'s tape save', *regs(a)))
        elif t in DISK_ROM:
            k = m.rfind(b'\x0E', a - 24, a)
            fn = m[k + 1] if k >= 0 else None
            if fn in (0x05, 0x0E) or t == 0x3D2F:
                live.append((a, 'the disk ROM (TR-DOS)', None, None))
    for kind, a in saveblocks._own_routines(m):
        row = (a, 'a tape %s routine of its own' % kind, None, None)
        if kind == 'save':
            if a in seen:
                saves.append(row)
        elif a in seen:
            live.append(row)
        else:
            only.append(row)
    for a, (kind, ix, de) in known.items():
        if any(abs(a - x[0]) < 48 for x in live + saves) or a in seen:
            continue
        if kind == 'load' and ix is not None and de is not None and de > 1:
            only.append((a, 'a tape load', ix, de))
        elif kind == 'save' and ix is not None and de is not None:
            saves.append((a, 'a tape save', ix, de))
    for b, data in st.banks.items():                 # the banks the program does not see now
        if st.is128 and b not in (5, 2, st.top):
            for a, kind, ix, de in saveblocks.calls(bytes(0xC000) + data):
                if kind == 'load' and ix is not None and de is not None and de > 1:
                    only.append((a, 'a tape load in bank %d' % b, ix, de))
    prog, vars_ = _w(m, 23635), _w(m, 23627)
    basic = basic_load = False
    if 23755 <= prog < vars_ and m[prog] < 64 and st.sp >= 0x4000 and st.pc < 0x4000:
        on_stack = any(_w(m, st.sp + 2 * k) in BASIC_RETURNS for k in range(8))
        basic_load = on_stack and _basic_loads(m, prog, vars_)
        basic = bool(on_stack and _load_ahead(m, _w(m, 23645), vars_))
    return {'live': sorted(set(live)), 'code_only': sorted(set(only)), 'saves': sorted(set(saves)), 'near_saves': near_saves, 'maybe': maybe, 'holes': holes, 'basic': basic, 'basic_load': basic_load,
            'instructions': len(seen)}


def _load_ahead(m, at, end):
    """True when BASIC, now at address `at` of its program, comes to a LOAD before a USR (a machine code game does not come back)."""
    quoted = False
    while at < end:
        c = m[at]
        if c == 14:                                      # a number's hidden five bytes
            at += 5
        elif c == 13:
            at, quoted = at + 4, False                   # the next line's number and length
        elif c == 34:
            quoted = not quoted
        elif not quoted and c in (0xEF, 0xC0):
            return c == 0xEF
        elif not quoted and c == 0xEA:                   # REM
            while at < end and m[at] != 13:
                at += 1
            continue
        at += 1
    return False


ASKS = re.compile(rb'(?:START|REWIND|FLIP|TURN)[^A-Z0-9]{1,3}(?:(?:THE|OVER)[^A-Z0-9]{1,3})?(?:TAPE|CASSETTE)|SIDE[^A-Z0-9]{1,3}(?:TWO|ONE|[AB12])(?![A-Z0-9])|'
                  rb'RESET[^A-Z0-9]{1,3}TAPE|(?:PLAY ON|LOAD FROM) TAPE|EN MARCHA EL CASS?ETTE|REBOBIN[AE]|TAPE TO LOAD')


def prompts(st):
    """Texts in memory that ask for the tape to be started, turned or rewound (capitals; the BASIC program, mostly the loader's, left out)."""
    m = st.view
    prog, end = _w(m, 23635), _w(m, 23627)
    ram = bytes(m[:prog]) + bytes(end - prog) + bytes(m[end:]) if 23755 <= prog < end else bytes(m)
    ram += b''.join(st.banks[b] for b in (0, 1, 3, 4, 6, 7) if b != st.top) if st.is128 else b''
    ram = bytes(FIRST) + bytes(c & 127 for c in ram[FIRST:])
    return [' '.join(re.sub(rb'[^A-Z0-9 ]+', b' ', x[0]).decode().split()) for x in ASKS.finditer(ram)
            if not re.search(rb'SAVE|SAVING|VERIFY', ram[max(0, x.start() - 400):x.end() + 400])]


def _players(row, saves):
    """A load of what the player saved: the same block is saved, or the save stands beside it."""
    a, _, ix, de = row
    return any((ix is not None and ix == s[2] and (de == s[3] or None in (de, s[3]))) or abs(a - s[0]) < 256 for s in saves)


# --- blocks and memory -------------------------------------------------------------------------------------------------------------
def _xor(a, b):
    n = len(a)
    return (int.from_bytes(a, 'little') ^ int.from_bytes(b, 'little')).to_bytes(n, 'little')


def _low(n, start=0):
    return (bytes(range(256)) * (n // 256 + 2))[start & 255:(start & 255) + n]


def _dx(b):
    return _xor(b[:-1], b[1:])


def _da(b):
    return bytes((y - x) & 255 for x, y in zip(b, b[1:]))


def _windows(b):
    return {b[k:k + WIN] for k in range(len(b) - WIN + 1)}


class Memory:
    """What lies in a state's RAM, for `share`: the windows of its differences (one XOR or ADD value drops out)."""

    def __init__(self, ram):
        ram = bytes(ram)
        self.sets = [_windows(_dx(ram)), _windows(_dx(_xor(ram, _low(len(ram)))))]
        self.add = None
        self.ram = ram

    def share(self, data, common=()):
        """0..1: how much of data lies in the memory, in the best of the forms; None: too little in it to say. common: windows other blocks
        of the tape have too (levels are alike): left out where enough stays."""
        def of(d, table, rev=False):
            d = d[::-1] if rev else d
            w = [d[k:k + WIN] for k in range(0, len(d) - WIN + 1, max(4, len(d) // 1500))]
            w = [x for x in w if len(set(x)) >= 4]
            own = [x for x in w if x not in common] if common and not rev else w
            w = own if len(own) >= 40 else w
            return (sum(x in table for x in w) / len(w), len(w)) if w else (0, 0)
        d = _dx(data)
        best, n = of(d, self.sets[0])
        if n < 12:
            return None
        if best < FOUND and sum(d[k:k + WIN] in self.sets[0] for k in range(0, len(d), 16)) * 16 < len(d) * 0.1:   # not as it is: coded?
            best = max(best, of(d, self.sets[1])[0], of(d, self.sets[0], True)[0], of(d, self.sets[1], True)[0])
            if best < FOUND and self.add is None:
                self.add = _windows(_da(self.ram))
            best = best if best >= FOUND else max(best, of(_da(data), self.add)[0], of(_da(data[::-1]), self.add)[0])
        return round(best, 3)


def tape_blocks(path):
    """[{n, data, head, kind, end}] of a tape's data blocks: head = the header before it (type, name, address) or None; end = the tape's
    bytes up to this block's end, counted as tape2snap counts them."""
    from .tapeclass import read_blocks
    with open(path, 'rb') as f:
        blocks = read_blocks(f.read())[1]
    out, head, total = [], None, 0
    for n, (kind, p) in enumerate(blocks, 1):
        p = bytes(p)
        total += len(p)
        if len(p) == 19 and p[0] == 0 and p[1] < 4:
            head = (p[1], p[2:12].decode('latin1').strip(), _w(p, 14))
            out.append({'n': n, 'data': b'', 'head': head, 'kind': 'header', 'end': total})
            continue
        body = p[1:-1] if kind in ('std', 'turbo') and len(p) > 2 else p
        out.append({'n': n, 'data': body, 'head': head, 'kind': 'data', 'end': total})
        head = None
    return out


def disk_blocks(path):
    """A TR-DOS disk's files as blocks (its deleted ones left out)."""
    from . import diskset
    with open(path, 'rb') as f:
        sec = diskset.sectors(f.read())
    out = []
    for k in range(128):
        e = sec.get(k // 16, bytes(256))[k % 16 * 16:k % 16 * 16 + 16]
        if not e[0]:
            break
        if e[0] == 1 or not e[13]:
            continue
        first = e[15] * 16 + e[14]
        data = b''.join(sec.get(first + j, b'') for j in range(e[13]))
        name = e[:8].decode('latin1').strip()
        out.append({'n': k + 1, 'data': data, 'head': (0 if e[8:9] == b'B' else 3, name, _w(e, 9)), 'kind': 'data', 'end': k, 'sector': first})
    return out


def packed(d):
    """True for bytes that look compressed or coded (over 7.3 bits of information in a byte): what a first load unpacks and leaves nowhere."""
    n = len(d)
    return -sum(c / n * math.log2(c / n) for c in collections.Counter(d).values()) > min(7.3, math.log2(n) - 1.2)


def sort_blocks(blocks, mem, passed=0, disk=False, calls=False):
    """Each data block -> its word: 'held', 'screen', 'small', 'copy', 'program' (another program's), 'passed', 'later'. passed: bytes of
    the tape that a load had read when the game ran. calls: the running code calls a loader: then a plain block between two that lie in the
    state is one it left out (the part of a later level), not one it had finished with."""
    rows, seen = [], set()
    first_in, common = {}, set()
    for d in {b['data'] for b in blocks if len(b['data']) > SMALL}:
        for w in _windows(_dx(d)):
            if first_in.setdefault(w, d) is not d:
                common.add(w)
    for b in blocks:
        if b['kind'] == 'header':
            continue
        d, h = b['data'], b['head']
        key = d if len(d) > SMALL else None
        share = mem.share(d, common) if len(d) > SMALL else None
        word = ('small' if len(d) <= SMALL or share is None else 'screen' if len(d) in SCREEN and (h is None or h[2] == 0x4000) else
                'copy' if key in seen else 'held' if share >= FOUND else 'later')
        seen.add(key)
        rows.append(dict(b, word=word, share=share))
    last = max((k for k, r in enumerate(rows) if r['word'] == 'held'), default=-1)
    first = min((k for k, r in enumerate(rows) if r['word'] == 'held'), default=-1)
    program = False
    for k, r in enumerate(rows):
        if r['head'] and r['head'][0] == 0 and (k > last and (r['end'] > passed)) and k:
            program = True                           # a BASIC program after the state's place: another program (side, part, machine)
        if r['word'] == 'later':
            if k < last and len(r['data']) in SCREEN:
                r['word'] = 'screen'                     # shown while the rest loads, from wherever it was put
            elif not disk and r['share'] >= TOUCHED and len(r['data']) > 4000:
                r['word'] = 'passed'                     # it was loaded, and played over since
            elif not disk and (k < last or r['end'] <= passed) and not (calls and first < k and not packed(r['data'])):
                r['word'] = 'passed'
            elif program or disk and r['head'][0] == 0:
                r['word'] = 'program'
    return rows


# --- the tape loaded in the toolkit ------------------------------------------------------------------------------------------------
def _deck(z80, blocks, at):
    """nexclash.machine.Machine with the tape behind the ROM's loader: `serve()` after a frame hands over the block a program waits for in
    LD-BYTES (or in its own copy of it) at once, whole. blocks: the tape's stored bytes; at: the next one."""
    from . import sdsave
    from .machine import Machine

    class Deck(Machine):
        def waiting(self):
            """The loader the program stands in: (first, last address), or None."""
            pc = self.sim.registers[24]
            if ROM_WAIT[0] <= pc <= ROM_WAIT[1]:
                return ROM_WAIT if not self.is128 or self.out7ffd & 0x10 else None
            if pc >= FIRST and len(self.ins) >= 400:
                for c in sdsave.copy_sites(bytes(0x4000) + self.view(0x4000, 0x10000))[1]:
                    if c <= pc < c + 0xA0:
                        return c, c + 0xA0
            return None

        def serve(self):
            span = self.waiting()
            if span is None or self.at >= len(blocks):
                return False
            r, m = self.sim.registers, self.sim.memory
            d, self.at = blocks[self.at], self.at + 1
            ix, want, flag, load = r[8] << 8 | r[9], r[4] << 8 | r[5], r[16], r[17] & 1
            ok = len(d) > 1 and d[0] == flag
            if ok:
                body = d[1:-1][:want]
                for k, v in enumerate(body):
                    if load and (ix + k) & 0xFFFF >= 0x4000:
                        m[(ix + k) & 0xFFFF] = v
                ix, want, ok = (ix + len(body)) & 0xFFFF, want - len(body), len(d) - 2 == want
                r[8], r[9], r[4], r[5] = ix >> 8, ix & 255, want >> 8, want & 255
            sp = r[12]
            while True:                                 # out of the loader's own calls, then its RET
                w = m[sp] | m[(sp + 1) & 0xFFFF] << 8
                sp = (sp + 2) & 0xFFFF
                if not span[0] <= w <= span[1] and not ROM_WAIT[0] <= w <= ROM_WAIT[1]:
                    break
            r[12], r[24], r[1] = sp, w, r[1] & 0xFE | ok
            return True
    d = Deck(z80)
    d.at = at
    return d


ROM_WAIT = (0x0556, 0x0604)     # LD-BYTES and its edge routines


def stages(tape, machine, folder, keys=KEYS, frames=6000):
    """The tape loaded as `machine` ('48' or '128'), and on through menus that wait for a key with tape left (the rest only where the
    program loads through the ROM's routine or a copy of it) -> [(bytes of tape read, State, path, keys)], one for each stop, in order."""
    from . import pulses, tape2snap as T
    from .tapeclass import read_blocks
    with open(tape, 'rb') as f:
        raw = f.read()
    data = pulses.normal(raw)[1]
    st = T.static_check(data)
    if not st['blocks'] or st['unsupported'] and not st['data_before_cut']:
        return []
    out = []

    def keep(m, read, pressed):
        path = os.path.join(folder, 'stage_%s_%d.z80' % (machine, len(out)))
        with open(path, 'wb') as f:
            f.write(m.z80_bytes())
        out.append((read, read_state(path), path, pressed))
        return path
    att, m = T.attempt('tape.' + st['kind'], data, machine, st['unsupported'][0][0] if st['unsupported'] else None, folder, 'load', None, 90,
                       T.IDLE_FRAMES)
    if m is None or att.get('data_read') is None:
        return []
    path = keep(m, att['data_read'], ())
    if att.get('tape_ended'):
        return out
    blocks, ends = [bytes(p) for _, p in read_blocks(data)[1]], [0]
    for p in blocks:
        ends.append(ends[-1] + len(p))
    d = _deck(path, blocks, next((k for k, e in enumerate(ends) if e >= att['data_read']), len(blocks)))
    pressed, now, n = [], d.at, 0

    def run(count, held=frozenset()):
        nonlocal n
        for _ in range(count):
            d.frame(held)
            n += 1
            d.serve()
    run(100)
    while n < frames:
        got = d.at
        if got > now:
            run(150)
            if d.at == got:                      # the loading has stopped: a menu, or the game
                now = got
                keep(d, ends[got], tuple(pressed))
            continue
        if d.at >= len(blocks):
            break
        for key in keys * 3:                     # a menu may come after its music and pictures
            run(6, frozenset([key.upper()]))
            run(60)
            if d.at > now:
                pressed.append(key)
                break
        else:
            break
    return out


def likeness(a, b):
    """0..1: share of a's 256-byte pages (not empty) that b holds with 3 of 4 bytes the same, at the same place."""
    n = same = 0
    for k in range(FIRST, 0x10000, 256):
        p, q = a.view[k:k + 256], b.view[k:k + 256]
        if len(set(p)) > 8:
            n += 1
            same += sum(x == y for x, y in zip(p, q)) >= 192
    return same / n if n else 0


# --- a recording -------------------------------------------------------------------------------------------------------------------
def tape_runs(frames, data):
    """[(first frame, frames, bytes)] of the runs of frames ([(start, end)] in data) that read a loader's port."""
    out, run, edges, gap, end = [], None, 0, 0, 0
    for n, f in enumerate(list(frames) + [None] * 60):
        e = 0
        if f is not None and f[1] - f[0] >= 400:
            d = bytes(data[f[0]:f[1]])
            quiet = sum(d.count(v) for v in (0xFF, 0xBF, 0x5F, 0x1F, 0x7F, 0x3F, 0xDF, 0x9F))
            bits = d.translate(_EAR)
            e = bits.count(b'\0\1') + bits.count(b'\1\0') if quiet >= 0.95 * len(d) else 0
        if 12 <= e <= 400:
            run = n if run is None else run
            edges, gap, end = edges + e, 0, n
        elif run is not None:
            gap += 1
            if gap > 50:
                if end - run >= 100 and edges // 16 >= SMALL:
                    out.append((run, end - run, edges // 16))
                run, edges, gap = None, 0, 0
    return out


def recording(path):
    """-> {'states': [State of each snapshot in it], 'loads': [(segment, first frame, frames, bytes)]}: loads = runs of frames that read a
    port hundreds of times with the tape's edges in bit 6 and nothing else changing."""
    from .rzx import read_segments
    states, loads, snap = [], [], None
    for k, (s, rec, _) in enumerate(read_segments(path)):
        if s is not None and s is not snap:
            snap = s
            states.append(of_snapshot(s))
        loads += [(k,) + x for x in tape_runs([(f.start, f.end) for f in rec.frames], rec.data)]
    return {'states': states, 'loads': loads, 'frames': sum(len(rec.frames) for _, rec, _ in read_segments(path))}


_EAR = bytes(1 if v & 0x40 else 0 for v in range(256))


# --- the verdict -------------------------------------------------------------------------------------------------------------------
def _names(rows):
    return ', '.join('%d%s (%d)' % (r['n'], ' "%s"' % r['head'][1] if r['head'] and r['head'][1].isprintable() else '', len(r['data']))
                     for r in rows[:8]) + (' and %d more' % (len(rows) - 8) if len(rows) > 8 else '')


def _sites(rows):
    return ', '.join('0x%04X %s%s' % (a, w, ' (0x%04X, %d bytes)' % (ix, de) if ix is not None and de else '')
                     for a, w, ix, de in rows[:3]) + (' and %d more' % (len(rows) - 3) if len(rows) > 3 else '')


def find(state, tapes=(), disks=(), rzx=None, simulate=True, name='STATE', served=None):
    """-> {'verdict', 'why', 'evidence': [lines], 'missing': [blocks], 'bytes', 'cure', 'alert': [lines a person must see]}.
    state: a path or a State. simulate=False: the tape is never loaded (quick; fewer proofs). served: how the build serves later parts."""
    st = state if isinstance(state, State) else read_state(state)
    r = {'verdict': None, 'why': '', 'evidence': [], 'missing': [], 'bytes': 0, 'cure': None, 'alert': [], 'machine': st.machine}
    ev = r['evidence']
    code = loaders(st)
    mine = [x for x in code['live'] if _players(x, code['saves'] + code['near_saves'])]
    live = [x for x in code['live'] if x not in mine]
    only = [x for x in code['code_only'] if not _players(x, code['saves'] + code['near_saves'])]
    if mine:
        ev.append('the player\'s own save is loaded at %s' % _sites(mine))
    if live:
        ev.append('loader reached from the running code: %s' % _sites(live))
    if code['basic']:
        ev.append('its BASIC program is running and has a LOAD in it')
    if only:
        ev.append('code only (never reached from the running code; %d computed jumps not followed): %s' % (code['holes'], _sites(only)))
    calls = bool(live or code['basic'])
    in_code = bool(calls or mine or any(x[1] != 'the first load' for x in only)
                   or code['maybe'] or code['basic_load'])
    # with blocks left on the tape, whatever can load may load them
    asks = [] if code['saves'] else prompts(st)
    if asks:
        ev.append('text that asks for the tape: %s' % ', '.join('"%s"' % t for t in asks[:3]))
    rec = {'states': [], 'loads': []}
    if rzx:
        rec = recording(rzx)
        _recording_lines(st, rec, r)
    rec_loads = rec['loads'] if rec['states'] and likeness(st, rec['states'][0]) >= 0.5 else []
    later = other = None
    folder = tempfile.mkdtemp(prefix='laterparts_') if tapes and simulate else None
    try:
        for path, disk in [(p, False) for p in tapes] + [(p, True) for p in disks]:
            try:
                blocks = disk_blocks(path) if disk else tape_blocks(path)
            except ValueError as e:
                ev.append('%s: %s' % (os.path.basename(path), e))
                continue
            if not any(b['data'] for b in blocks):
                continue
            mem, passed = Memory(st.ram), 0
            rows = sort_blocks(blocks, mem, 0, disk, in_code)
            if not disk and simulate and any(x['word'] == 'later' for x in rows):
                passed = _passed(st, path, folder)
                rows = sort_blocks(blocks, mem, passed, disk, in_code)
            got = [x for x in rows if x['word'] == 'later']
            if got and not passed and sum(len(x['data']) for x in rows if x['word'] == 'held') < 1000:
                ev.append('%s: next to nothing of it lies in the state as it stands there (packed, or another release)' % _kind(disk))
                other = True
                continue
            rank = bool(asks) and not got, -sum(len(x['data']) for x in rows if x['word'] == 'held'), len(got)      # the tape most of the state comes from
            if later is None or rank < later[4]:
                later = path, got, rows, disk, rank
        if later and later[1] == [] and asks:
            r['verdict'] = UNKNOWN
            r['why'] = 'the program asks for the tape ("%s") and the %s at hand has nothing more: another side or tape?' % (asks[0], _kind(later[3]))
        elif later:
            _tape_verdict(st, r, later, in_code or asks, simulate, folder)
    finally:
        if folder:
            import shutil
            shutil.rmtree(folder, ignore_errors=True)
    if r['verdict'] is None:
        if rec_loads and rec_loads[0][:2] == (0, 0):
            r['verdict'], r['bytes'] = MISSING, sum(x[3] for x in rec_loads)
            r['why'] = 'the state was taken while the game was still loading: about %d bytes were to come' % r['bytes']
        elif rec_loads:
            r['verdict'], r['bytes'] = MISSING, sum(x[3] for x in rec_loads)
            r['why'] = 'about %d bytes come from the tape during the recording (frame %d on, %d load%s) and no tape is at hand' % (
                r['bytes'], rec_loads[0][1], len(rec_loads), 's' * (len(rec_loads) > 1))
        elif calls:
            r['verdict'] = UNKNOWN
            r['why'] = 'the running code can call a loader (%s) and %s' % (
                _sites(live) or 'BASIC LOAD', 'the tape at hand is packed or another release' if other else 'no tape or disk of the game is at hand')
        elif asks:
            r['verdict'], r['why'] = UNKNOWN, 'the program asks for the tape ("%s") and no tape or disk that shows what it loads is at hand' % asks[0]
        else:
            r['verdict'], r['why'] = NONE, 'code only: a loader left in memory, never called' if only else 'no loader in the code that runs'
        if r['verdict'] == UNKNOWN and rec['states'] and not rec['loads']:
            r['why'] += ' (the recording, %d frames, loads nothing)' % rec['frames']
    if served and r['verdict'] in (MISSING, UNKNOWN):
        ev.append('the build serves them: %s' % served)
    return r


def _kind(disk):
    return 'disk' if disk else 'tape'


def _recording_lines(st, rec, r):
    if not rec['states']:
        return
    first = rec['states'][0]
    if first.is128 and not st.is128:
        r['alert'].append('the recording is of the 128K version, the start file is 48K: the 48K version may load parts the 128K one holds')
    elif st.is128 and not first.is128:
        r['evidence'].append('the recording is of the 48K version, the start file is 128K')
    for k, a, n, size in rec['loads'][:4]:
        r['evidence'].append('the recording loads from tape: segment %d, frames %d to %d, about %d bytes' % (k, a, a + n, size))


def _passed(st, tape, folder):
    """Bytes of the tape read when a load stood where the state stands: the stop most like it, else 0."""
    best = 0, 0.3
    for read, s, _, _ in stages(tape, '128' if st.is128 else '48', folder):
        like = likeness(st, s)
        if like > best[1]:
            best = read, like
    return best[0]


def _tape_verdict(st, r, later, loader, simulate, folder):
    path, got, rows, disk = later[:4]
    ev, r['source'] = r['evidence'], os.path.basename(path)
    held = [x for x in rows if x['word'] == 'held']
    if held:
        ev.append('%s: %d of its blocks lie in the state: %s' % (_kind(disk), len(held), _names(held)))
    prog = [x for x in rows if x['word'] == 'program']
    if prog:
        ev.append('the %s also holds another program: %s' % (_kind(disk), _names(prog)))
    size = sum(len(x['data']) for x in got)
    kind = None
    if not disk:                                    # the tape's own layout, from nexclash/tapeclass.py
        from . import tapeclass
        kind = tapeclass.classify_file(path, st.machine[:-1])
        ev.append('tape class %s: %s' % (kind['class'], kind['reasons'][0] if kind['reasons'] else ''))
    if not disk and not got and prog and (sum(len(x['data']) for x in prog) >= PART or kind['class'] in ('level-overlay', 'independent-parts')):
        r['verdict'] = UNKNOWN
        r['why'] = 'the %s goes on with another program (%s): a later part that starts on its own, or another version. Look at it' % (_kind(disk), _names(prog))
        return
    if not got:
        banked = [x for x in held if st.is128 and _elsewhere(st, x['data'])]
        if banked and loader:
            r['banked'] = [x['n'] for x in banked]
            r['verdict'], r['why'] = HELD, 'every block of the %s is in memory; in banks the program pages in: %s' % (_kind(disk), _names(banked))
        else:
            r['verdict'], r['why'] = NONE, 'the state has every block of the %s that is not a loader, a screen or packed code of the first load' % _kind(disk)
        return
    whole = None
    if not disk and simulate:
        whole = _as_128(st, path, got, folder)
    if not loader:
        plain = kind is None or kind['class'] in ('single-load', 'unknown')
        r['verdict'] = NONE if plain else UNKNOWN
        r['why'] = 'no loader found in memory %s the %s still has: blocks %s' % (
            'could fetch what' if plain else '(it may be coded), and', _kind(disk), _names(got))
        if whole and whole[0]:
            r['alert'].append('the 128K version holds %d bytes more than this 48K one (blocks %s): it may have more music or parts' % (size, _names(got)))
        return
    r['verdict'], r['missing'], r['bytes'] = MISSING, [x['n'] for x in got], size
    r['why'] = '%d block%s of the %s, %d bytes: %s' % (len(got), 's' * (len(got) > 1), _kind(disk), size, _names(got))
    if whole and whole[0] == len(got):
        r['cure'] = 'python -m nexclash.laterparts make "%s" START_128.z80 --machine 128' % path
        r['alert'].append('build the 128K version: loaded as a 128K machine the same tape puts all of them in its banks')


def _elsewhere(st, data):
    """The block lies in a bank a 48K program does not have."""
    extra = b''.join(st.banks[b] for b in (1, 3, 4, 6, 7))
    return (Memory(extra).share(data) or 0) >= FOUND


def _as_128(st, tape, got, folder):
    """(how many of the blocks a 128K load of the tape holds, its path) or None: the state is a 128K one, or no such load."""
    if st.is128:
        return None
    best = 0, None
    for read, s, path, _ in stages(tape, '128', folder):
        if not s.is128:
            continue
        mem = Memory(b''.join(s.banks[b] for b in (1, 3, 4, 6, 7)))        # only there: a block in the 48K part is just an earlier moment
        n = sum((mem.share(x['data']) or 0) >= 0.8 for x in got)
        if n > best[0]:
            best = n, path
    return best


def line(r):
    """The verdict as one line."""
    return '%s: %s' % (TEXT[r['verdict']], r['why'])


# --- the notes line, a player's own file ---------------------------------------------------------------------------------------------
NOTE = 'Later parts'
GOOD = ('held', 'served', 'none')


def note_problem(said, r):
    """What is wrong with the notes' `- Later parts:` text beside the verdict r; None: nothing."""
    word = said.split(':')[0].strip().lower() if said else ''
    if word not in GOOD or len(said.partition(':')[2].split()) < 3:
        return ('the notes need `- %s: <held | served: how | none: evidence>` (%s)' % (NOTE, line(r)))
    if r['verdict'] == MISSING and word != 'served':
        return '`- %s: %s` but the check says %s: a start state that holds them, or a build that serves them (`served: how`)' % (NOTE, said, line(r))
    return None


def stops(r):
    """True when design work must not start from this state: blocks are missing and a 128K load of the tape holds them."""
    return r['verdict'] == MISSING and bool(r['cure'])


def lines(r):
    return [line(r)] + ['  ' + x for x in r['evidence']] + ['  LOOK: ' + x for x in r['alert']] + (['  cure: ' + r['cure']] if r['cure'] else [])


def player_line(state, cmd='convert', fed=False, root=None):
    """One plain line for a player's own file that may stop at a later part, else ''. fed: the tape or disk was given too, the build serves the
    parts. `auto` speaks only for a released game that is on the list of docs/audit_open.json: what a finished engine takes was looked at.
    Never raises: a warning is no reason to stop a build."""
    try:
        if fed:
            return ''
        if cmd == 'auto':
            why = _listed(state, root)
            return 'Later parts: this game stops at a later part, also in this build: %s.' % why if why else ''
        r = find(state, simulate=False)
        if r['verdict'] in (MISSING, UNKNOWN):
            return ('Later parts: this program can load more from tape or disk (%s). A .nex has no tape: if a later level is loaded, play ends there. '
                    'A snapshot of the 128K version may hold everything.' % (r['why'].split(' and no tape')[0]))
    except Exception:                                   # noqa: BLE001 - see above
        pass
    return ''


def _listed(state, root=None):
    """Why a released game's start file stops at a later part (docs/audit_open.json "later_parts"), else ''."""
    root = root or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(root, 'docs', 'audit_open.json'), encoding='utf-8') as f:
        listed = json.load(f).get('later_parts', {})
    with open(state, 'rb') as f:
        md5 = hashlib.md5(f.read()).hexdigest()
    for slug, why in listed.items():
        with open(os.path.join(root, 'docs', 'records', slug + '.json'), encoding='utf-8') as f:
            if json.load(f)['inputs']['snapshot'].get('md5') == md5:
                return why
    return ''


def list_problems(listed, base, notes, records):
    """docs/audit_open.json "later_parts": {record name: why it stops}, shrink-only. notes: {name: its notes' text}; records: the names."""
    name = 'docs/audit_open.json later_parts: '
    out = [name + '%s was added since the merge base (shrink-only)!' % g for g in listed if base is not None and g not in base]
    out += [name + '%s is no record' % g for g in listed if g not in records]
    return out + [name + '%s needs its place no more (its notes say held or served): take it out!' % g for g in listed
                  if re.search(r'(?m)^- %s: (held|served)' % NOTE, notes.get(g, ''))]


def named_sectors(said, block):
    """`- Later parts: served: sectors 630-1637 ...`: a disk file may hold the started program too, which no build keeps as the disk has it; the
    notes then name the sectors play reads. -> the part of the block's data they cover (b'': none), or all of it where none are named"""
    named = [(int(a), int(b or a)) for a, b in re.findall(r'\bsectors? (\d+)(?:-(\d+))?', said)]
    if 'sector' not in block or not named:
        return block['data']
    return b''.join(block['data'][256 * k:256 * k + 256] for k in range(len(block['data']) // 256) if any(a <= block['sector'] + k <= b for a, b in named))


def build_problem(said, r, tapes, disks, nexes):
    """The notes' claim against the finished builds: the blocks the state lacks (served), or holds in its other banks (held), lie in each .nex;
    of a disk's files the sectors the notes name, whole (named_sectors)."""
    from .saveblocks import nex_banks
    word = said.split(':')[0].strip().lower()
    want = r['missing'] if word == 'served' else r.get('banked', []) if word == 'held' else []
    if not want or not nexes:
        return None
    blocks = [b for p, disk in [(p, 0) for p in tapes] + [(p, 1) for p in disks] if os.path.basename(p) == r.get('source')
              for b in (disk_blocks(p) if disk else tape_blocks(p)) if b['n'] in want]
    parts = [(b, named_sectors(said, b)) for b in blocks]
    if blocks and not any(d for _, d in parts):
        return 'the notes say `- %s: %s`, but these sectors lie in none of the files the start state lacks: %s' % (NOTE, said[:80], _names(blocks))
    for p in nexes:
        raw = b''.join(d for _, d in sorted(nex_banks(p)[0].items()))
        mem = Memory(raw)
        lost = [b for b, d in parts if d and ((mem.share(d) or 0) < FOUND if d == b['data'] else any(d[k:k + 256] not in raw for k in range(0, len(d), 256)))]
        if lost:
            return ('the notes say `- %s: %s`, but %s does not hold these blocks as they are on the %s: %s. Packed in the build: say how it was proved; '
                    'else play ends there' % (NOTE, said[:80], os.path.basename(p), 'disk' if disks and not tapes else 'tape', _names(lost)))
    return None


def make(tape, out, machine):
    """The tape's fullest state as `machine` -> (path or None, one line)."""
    import shutil
    folder = tempfile.mkdtemp(prefix='laterparts_')
    try:
        got = stages(tape, machine, folder)
        if not got:
            return None, 'the tape does not load as a %sK machine (python -m nexclash.tape2snap says why)' % machine
        read, st, path, keys = got[-1]
        shutil.copyfile(path, out)
        later = [x for x in sort_blocks(tape_blocks(tape), Memory(st.ram), read, calls=True) if x['word'] == 'later']
        return out, '%s: a %s state%s; %s. A tape-derived state: first-round input, look at it before use' % (
            os.path.basename(out), st.machine, ', keys pressed on the way: %s' % ' '.join(keys) if keys else '',
            'NOT in it: blocks ' + _names(later) if later else 'every block of the tape was read or lies in it')
    finally:
        shutil.rmtree(folder, ignore_errors=True)


# --- self-check (made-up states and tapes) -------------------------------------------------------------------------------------------
def _noise(seed, n, values=48):
    """n bytes of a made-up level: few different values, no repeats of 8 bytes."""
    out, x = bytearray(), seed * 7919 + 1
    for _ in range(n):
        x = (x * 1103515245 + 12345) & 0x7FFFFFFF
        out.append((x >> 16) % values * 5 & 0xFF)
    return bytes(out)


def _loop(load=True, saves=False):
    """Made-up code at 0x8000: a loop that calls 0x8100, which loads 3,000 bytes to 0xC000 through the ROM (or only returns)."""
    m = bytearray(0xC000)

    def put(a, h):
        b = bytes.fromhex(h)
        m[a - 0x4000:a - 0x4000 + len(b)] = b
    put(0x8000, 'F3 CD0081 C30080' if load else 'F3 00 00 00 C30080')
    put(0x8100, 'DD2100C0 11B80B 3EFF 37 CD5605 C9')
    if saves:
        put(0x8000, 'F3 CD0081 CD2081 C30080')
        put(0x8120, 'DD2100C0 11B80B 3EFF CDC204 C9')
    return m


def _checks():
    from . import tape2snap as T
    bad = []

    def ck(ok, what):
        if not ok:
            bad.append('laterparts: ' + what)
    game, one, two, three = _noise(1, 6000), _noise(2, 3000), _noise(3, 3000), _noise(4, 3000)
    full = lambda m, *puts: [m.__setitem__(slice(a - 0x4000, a - 0x4000 + len(d)), d) for a, d in puts] and m
    head = lambda name, d, a: [(0, T._header(3, name, len(d), a, 0x8000)), (0xFF, d)]
    tape = lambda *parts: T._tap([x for p in parts for x in p])
    st = lambda m, **k: State(m, 0x8000, 0x7F00, **k)
    with tempfile.TemporaryDirectory() as d:
        def look(state, *parts, **k):
            tapes = []
            if parts:
                tapes = [os.path.join(d, 'made.tap')]
                with open(tapes[0], 'wb') as f:
                    f.write(tape(*parts))
            return find(state, tapes, simulate=False, **k)
        G, A, B, C = head('game', game, 0x9000), head('one', one, 0xC000), head('two', two, 0xC000), head('three', three, 0xC000)
        s48 = lambda **k: st(full(_loop(**k), (0x9000, game), (0xC000, one)))
        r = look(s48(), G, A, B, C)
        ck(r['verdict'] == MISSING and r['missing'] == [6, 8] and r['bytes'] == 6000 and '0x810A' in ' '.join(r['evidence']), 'two levels left on the tape: %s' % lines(r))
        twin = one[:2000] + three[:1000]                 # most of it is the first level's
        r = look(s48(), G, A, head('twin', twin, 0xC000))
        ck(r['verdict'] == MISSING and r['missing'] == [6], 'a level much like the one held: %s' % lines(r))
        r = look(s48(), G, B, A)
        ck(r['verdict'] == MISSING and r['missing'] == [4], 'a level left out between two that are held: %s' % lines(r))
        ck(look(s48(), G, A)['verdict'] == NONE, 'a tape read to its end')
        ck(look(s48(load=False), G, A)['verdict'] == NONE, 'no loader called, nothing left')
        r = look(s48(), G, A, [(0, T._header(0, 'side b', 40, 10, 40)), (0xFF, _noise(9, 400))], B)
        ck(r['verdict'] == NONE and 'another program' in ' '.join(r['evidence']), 'another small program behind the game: %s' % lines(r))
        ck(look(s48(), G, A, A, head('pic', _noise(5, 6912), 0x4000), head('x', bytes(200), 0x5B00))['verdict'] == NONE, 'a copy, a screen and a stub are no parts')
        for name, coded in (('XOR', bytes(v ^ 0x5A for v in two)), ('ADD', bytes(v + 7 & 255 for v in two)), ('reversed', two[::-1]),
                            ('XOR address', bytes(v ^ (0xE000 + k & 255) for k, v in enumerate(two)))):
            r = look(st(full(_loop(), (0x9000, game), (0xC000, one), (0xE000, coded))), G, A, B)
            ck(r['verdict'] == NONE, 'a block that lies in the state decoded (%s): %s' % (name, lines(r)))
        big = bytearray(0x20000)
        low = full(_loop(), (0x9000, game), (0xC000, one))
        big[5 * 0x4000:6 * 0x4000], big[2 * 0x4000:3 * 0x4000], big[0:0x4000] = low[:0x4000], low[0x4000:0x8000], low[0x8000:]
        big[3 * 0x4000:3 * 0x4000 + 3000], big[4 * 0x4000:4 * 0x4000 + 3000] = two, three
        r = look(State(big, 0x8000, 0x7F00, out7ffd=0x10), G, A, B, C)
        ck(r['verdict'] == HELD and '"two"' in r['why'], 'levels in banks 3 and 4: %s' % lines(r))
        big[4 * 0x4000:5 * 0x4000] = bytes(0x4000)
        r = look(State(big, 0x8000, 0x7F00, out7ffd=0x10), G, A, B, C)
        ck(r['verdict'] == MISSING and r['missing'] == [8], 'planted: bank 4 empty: %s' % lines(r))
        ck(look(s48())['verdict'] == UNKNOWN, 'a loader the code calls and no tape')
        r = look(s48(), G, A, [(0, T._header(0, 'part 2', 40, 10, 40)), (0xFF, _noise(9, 400))], head('two', _noise(11, 20000), 0x9000))
        ck(r['verdict'] == UNKNOWN and 'another program' in r['why'], 'a second part that starts on its own: %s' % lines(r))
        m = s48(load=False).ram
        r = look(st(m[:0x3000] + b'START THE TAPE' + m[0x300E:]))
        ck(r['verdict'] == UNKNOWN and 'asks for the tape' in r['why'], 'a text that asks for the tape: %s' % lines(r))
        r = look(s48(load=False))
        ck(r['verdict'] == NONE and 'code only' in r['why'], 'a loader left over: %s' % lines(r))
        ck(look(s48(saves=True))['verdict'] == NONE, 'the player\'s own save is no later part')
        big = State(big, 0x8000, 0x7F00, out7ffd=0x10)
        ck(tape_runs(*_reads(300, True)) == [(20, 299, 993)], 'a load in a recording: %s' % tape_runs(*_reads(300, True)))
        ck(not tape_runs(*_reads(300, False)) and not tape_runs(*_reads(40, True)), 'key reads and a short noise are no load')
        # the menu before the rest of the tape: a 48K state, the program waits for S, then loads through the ROM
        m = _loop(load=False)
        code = bytes.fromhex('F3 01FEFD ED78 E602 20F7 DD2100C0 11B80B 3EFF 37 CD5605 18FE')
        m[0x4000:0x4000 + len(code)] = code
        from skoolkit.snapshot import write_snapshot
        p = os.path.join(d, 'deck.z80')
        write_snapshot(p, list(m), ['pc=32768', 'sp=32512'], ['im=1', 'iff=0'])
        for flag, want in ((0xFF, True), (0x00, False)):
            deck = _deck(p, [bytes([flag]) + one + b'\0'], 0)
            for k in range(30):
                deck.frame(frozenset(['S']) if 5 < k < 12 else frozenset())
                deck.serve()
            ck((deck.view(0xC000, 0xC000 + 3000) == one) is want and deck.at == 1 and bool(deck.sim.registers[1] & 1) is want,
               'a block handed to the ROM\'s loader, flag %02X' % flag)
        # a build that says it serves a level, with and without it
        with open(os.path.join(d, 'game.tap'), 'wb') as f:
            f.write(tape(G, A, B))
        r = find(s48(), [os.path.join(d, 'game.tap')], simulate=False)
        for has in (True, False):
            nex = bytearray(512)
            nex[:8], nex[18 + 20] = b'NextV1.2', 1
            with open(os.path.join(d, 'made.nex'), 'wb') as f:
                f.write(bytes(nex) + (two if has else three).ljust(0x4000, b'\0'))
            got = build_problem('served: blocks from bank 20', r, [os.path.join(d, 'game.tap')], [], [os.path.join(d, 'made.nex')])
            ck(bool(got) is not has, 'a build that %s the level it says it serves: %s' % ('holds' if has else 'lacks', got))
        # a disk's file whose first sectors are the started program: the sectors the notes name are looked for, each of them
        sec = [bytes((k * 7 + j * (k + 3)) & 255 for j in range(256)) for k in range(6)]
        blk = {'n': 1, 'data': b''.join(sec), 'sector': 40, 'head': (3, 'data', 0), 'kind': 'data', 'end': 0}
        ck([len(named_sectors(s, blk)) // 256 for s in ('served: from the card', 'served: sectors 42-45 in pages', 'served: sector 41 only', 'served: sectors 90-99 kept')]
           == [6, 4, 1, 0], 'named_sectors()')
        old, globals()['disk_blocks'] = disk_blocks, lambda p: [blk]
        try:
            for has, note, ok in ((sec[2:], 'served: sectors 42-45 in pages', True), (sec[2:5], 'served: sectors 42-45 in pages', False),
                                  (sec[2:], 'served: sectors 90-99 in pages', False), ([], 'served: from the card itself', False)):
                with open(os.path.join(d, 'made.nex'), 'wb') as f:
                    f.write(bytes(nex) + b''.join(has).ljust(0x4000, b'\0'))
                got = build_problem(note, dict(r, missing=[1], source='game.trd'), [], [os.path.join(d, 'game.trd')], [os.path.join(d, 'made.nex')])
                ck(bool(got) is not ok, 'a build and the sectors its notes name (%s): %s' % (note, got))
        finally:
            globals()['disk_blocks'] = old
        ck(len(list_problems({'a': 'x', 'b': 'x', 'c': 'x'}, {'a': 'x', 'c': 'x'}, {'c': '- Later parts: served: from bank 20'}, {'a', 'b', 'c'})) == 2 and
           not list_problems({'a': 'x'}, {'a': 'x'}, {}, {'a'}) and len(list_problems({'z': 'x'}, None, {}, {'a'})) == 1, 'the shrink-only list')
        ck('can load more' in player_line(p2 := _file(d, s48())) and not player_line(p2, fed=True) and not player_line(p2, 'auto') and
           not player_line(_file(d, s48(load=False))) and not player_line(os.path.join(d, 'none.z80')), 'the player\'s line')
        ck(note_problem('', dict(r, verdict=NONE)) and note_problem('held: all in the banks', {'verdict': MISSING, 'why': ''}) and not
           note_problem('served: tape blocks 6 and 8 from memory', {'verdict': MISSING, 'why': ''}), 'the notes line')
    return bad


def _file(folder, st):
    from skoolkit.snapshot import write_snapshot
    p = os.path.join(folder, 'player.z80')
    write_snapshot(p, list(st.ram), ['pc=%d' % st.pc, 'sp=%d' % st.sp], ['im=1', 'iff=0'])
    return p


def _reads(n, edges):
    """(frames as (start, end), data) of 20 quiet frames, n frames of a loader or a key loop, 60 quiet ones."""
    frames, data = [], bytearray()
    for k in range(20 + n + 60):
        a = len(data)
        data += (b'\xBF' * 11 + b'\xFF' * 11) * 27 if 20 <= k < 20 + n and edges else b'\xBF' * (600 if 20 <= k < 20 + n else 8)
        frames.append((a, len(data)))
    return frames, bytes(data)


def selfcheck():
    try:
        return _checks()
    except Exception as e:                              # noqa: BLE001 - a crash is a failure with its reason
        import traceback
        return ['laterparts: %s: %s' % (type(e).__name__, traceback.format_exc()[-300:])]


def main(argv=None):
    import argparse
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ['--selfcheck']:
        bad = selfcheck()
        print('laterparts selfcheck: %s' % ('; '.join(bad) or 'OK'))
        return bool(bad)
    if argv[:1] == ['make']:
        ap = argparse.ArgumentParser(prog='python -m nexclash.laterparts make')
        ap.add_argument('tape')
        ap.add_argument('out')
        ap.add_argument('--machine', choices=('48', '128'), default='128')
        a = ap.parse_args(argv[1:])
        path, said = make(a.tape, a.out, a.machine)
        print(said)
        return 0 if path else 1
    ap = argparse.ArgumentParser(prog='python -m nexclash.laterparts', description=__doc__.split('\n')[0])
    ap.add_argument('state')
    ap.add_argument('--tape', action='append', default=[])
    ap.add_argument('--disk', action='append', default=[])
    ap.add_argument('--rzx')
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args(argv)
    r = find(a.state, a.tape, a.disk, a.rzx)
    print(json.dumps(r, indent=1) if a.json else '\n'.join(lines(r)))
    return {MISSING: 1, UNKNOWN: 3}.get(r['verdict'], 0)


if __name__ == '__main__':
    sys.exit(main())
