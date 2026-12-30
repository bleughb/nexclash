"""`- Play state:` - reach, pace and look from inside play, for a game whose play no key reaches in reasonable time (a long way through
menus with random targets, a disk in between). The state is one pass of the person's recording; it goes into the plain build and
the sprite build the same way, and into a .z80 for the tools that read one:

    - Play state: frame 1015: start 0xADDR: <why keys do not reach play, five words or more>

frame: the first pass of the `- Pace pass:` address at or after that frame of the recording is the state. start: code the game runs at its
first question or menu; the finished builds must reach it from their own start-up with the `- Pace start:` keys (judged apart: tools/runner.py).

How a state goes into a finished .nex (put()): the build starts by itself, with its own start-up, pictures and ROM. At the game's first instruction a
mover from a page nobody uses copies the state's RAM over the game's, sets paging and registers, waits for one line of the picture (so
both builds go on at the same moment of a frame) and goes on at the pass. What the build itself changed in the game's RAM (the .nex against the
start snapshot) stays where the state holds the original's bytes there. Where it does not (code the recording's release has differently, a part
loaded later), the state's bytes stay: said, the same for both builds, and a fault for a place that only the sprite build changes: a hook is missing.
proof() starts each file in the Next model and compares registers and the whole RAM with the state.

Not carried: the sound chip's registers, the border, the recording's moment within the frame. The variables a build keeps in its own pages are
those of its start-up. The files are for measuring only, never a release.
"""
import hashlib
import json
import os
import re

from . import z80tonex as zt

FORM = '`frame N: start 0xADDR: <why keys do not reach play, five words or more>`'
LINE = 100                                  # the picture line both builds go on at
LINE_T = {False: 164 * 224, True: 163 * 228}        # T of that line in a frame: 48K, 128K
SEARCH = 2000                               # frames looked through for the pass from the frame named
PAGE, WINDOW_FROM, WINDOW_TO = 0x2000, 0xC000, 0xE000


def setting(said):
    """The line's text -> ({frame, start, why}, None), (None, what is wrong) or (None, None) without one"""
    if not said:
        return None, None
    m = re.match(r'frame\s+(\d+)\s*:\s*start\s+(?:0x|\$)([0-9A-Fa-f]{4})\s*:\s*(.+)$', said)
    if not m or len(m[3].split()) < 5 or '<' in m[3]:
        return None, '`- Play state:` reads %s, not %r' % (FORM, said[:120])
    return dict(frame=int(m[1]), start=int(m[2], 16), why=m[3]), None


def take(rzx, frame, at, walk=None):
    """The recording's state at the first pass of `at` from `frame` on -> dict(banks={bank: 16K}, regs, is128, frame). ValueError: none."""
    got = {}
    if walk is None:
        from .designsim import _Stop, walk
    else:
        _Stop = StopIteration

    def hit(n, m):
        if n >= frame:
            r = [int(x) for x in m.R]
            banks = range(8) if m.is128 else (5, 2, 0)
            got.update(banks={b: bytes(m.mem[b * 0x4000:(b + 1) * 0x4000]) for b in banks}, regs=r, is128=bool(m.is128),
                       port=m.out7ffd if m.is128 else 0x30, frame=n)
            raise _Stop
    _m, n, why = walk(str(rzx), [at], hit, last=frame + SEARCH)
    if not got:
        raise ValueError('the recording never runs 0x%04X in frames %d-%d (it was read to frame %d%s)' % (at, frame, frame + SEARCH, n, ': ' + why if why else ''))
    return got


def _bank(state, a):
    return {1: 5, 2: 2, 3: state['port'] & 7 if state['is128'] else 0}[a >> 14]


def _read(state, a):
    return state['banks'][_bank(state, a)][a & 0x3FFF]


def _runs(a, b):
    """[(first, last + 1)] of the stretches in which two banks differ, gaps under 4 bytes closed"""
    if a == b:
        return []
    out = []
    for i in (i for i in range(len(a)) if a[i] != b[i]):
        if out and i - out[-1][1] < 4:
            out[-1][1] = i + 1
        else:
            out.append([i, i + 1])
    return [tuple(x) for x in out]


def merge(state, start, nex_banks, names=()):
    """The state with the build's own changes -> (banks, put, kept): stretches (bank, first, end) taken over, and left as the state has them.
    names: the sites table's rows: a change inside a site is taken over only where the state holds the original's bytes from the site's first on
    (behind the change a site may hold what the game itself rewrites)."""
    banks, put_, kept = {b: bytearray(d) for b, d in state['banks'].items()}, [], []
    for b in sorted(banks):
        old, new = bytes(start[b]).ljust(0x4000, b'\0'), bytes(nex_banks.get(b, start[b])).ljust(0x4000, b'\0')
        for lo, hi in _runs(old, new):
            a, z = cpu((b, lo, hi)), cpu((b, lo, hi)) + hi - lo
            over = [s for s in names if s['a'] < z and a < s['a'] + s['n'] and s['a'] >> 14 == a >> 14]
            first = min([lo] + [s['a'] & 0x3FFF for s in over])
            if state['banks'][b][first:hi] == old[first:hi]:
                banks[b][lo:hi] = new[lo:hi]
                put_.append((b, lo, hi))
            else:
                kept.append((b, lo, hi))
    return {b: bytes(d) for b, d in banks.items()}, put_, kept


def cpu(place):
    b, lo, _hi = place
    return {5: 0x4000, 2: 0x8000}.get(b, 0xC000) + lo


def words(places, names=()):
    """'0x8A88-0x8A8A (figure.plot)' of stretches; names: a sites table's rows"""
    out = []
    for b, lo, hi in places:
        a, z = cpu((b, lo, hi)), cpu((b, lo, hi)) + hi - lo
        said = sorted({str(s.get('name')) for s in names if a <= s['a'] < z or s['a'] <= a < s['a'] + s['n']})
        out.append('0x%04X%s%s%s' % (a, '-0x%04X' % (z - 1) if z - a > 1 else '', ' in bank %d' % b if a >= 0xC000 else '', ' (%s)' % ', '.join(said) if said else ''))
    return ', '.join(out)


def _nr(reg, val):
    return bytes((0xED, 0x91, reg, val))


def _mover(state, org, table, slot, page):
    """The mover's code for address org -> (bytes, all of it up to the byte before the game's RET)"""
    r, sp = state['regs'], (state['regs'][12] - 2) & 0xFFFF
    code, fix = bytearray(), {}

    def ref(name, add=0):
        fix.setdefault(name, []).append((len(code), add))
        return b'\0\0'

    def emit(*parts):
        for p in parts:
            code.extend(p() if callable(p) else p)
    emit(_nr(7, 3), b'\x31', lambda: ref('stack'))                                   # 28 MHz; LD SP,stack
    for reg, name in ((0x50, 'slot0'), (0x51, 'slot1')):                             # what stands in slots 0 and 1 is the build's
        emit(b'\x01\x3B\x24\x3E', bytes((reg,)), b'\xED\x79\x04\xED\x78\x32', lambda: ref(name))
    emit(b'\x21', lambda: ref('table'))
    loop = len(code)
    emit(b'\x7E\xFE\xFF\x28\x18\x23\xED\x92\x56\x7E\x23\xED\x92\x57\xE5')            # LD A,(HL) / CP $FF / JR Z / source, target page / PUSH HL
    emit(b'\x21\x00\xC0\x11\x00\xE0\x01\x00\x20\xED\xB0\xE1')                        # LDIR 8K / POP HL
    emit(b'\x18', bytes(((loop - len(code) - 2) & 0xFF,)))
    code[loop + 4] = len(code) - (loop + 5)
    if state['is128']:
        emit(b'\x01\xFD\x7F\x3E', bytes((state['port'],)), b'\xED\x79')              # OUT ($7FFD)
    top = 2 * _bank(state, 0xC000)
    emit(_nr(0x56, top), _nr(0x57, top + 1))
    for reg, name in ((0x50, 'slot0'), (0x51, 'slot1')):
        emit(b'\xED\x91', bytes((reg,)))
        fix.setdefault('is ' + name, []).append(len(code))
        emit(b'\0')
    emit(b'\x01\x3B\x24\x3E\x1F\xED\x79\x04')                                        # the picture's line, low byte
    emit(b'\xED\x78\xFE', bytes((LINE,)), b'\x20\xFA')
    emit(b'\x3E', bytes((r[14],)), b'\xED\x47\x3E', bytes((r[15],)), b'\xED\x4F', {0: b'\xED\x46', 1: b'\xED\x56', 2: b'\xED\x5E'}[r[27]])
    emit(_nr(7, 0), b'\x31', lambda: ref('regs'))
    emit(b'\xC1\xD1\xE1\xF1\xD9\x08\xC1\xD1\xE1\xDD\xE1\xFD\xE1\xF1', b'\x31', sp.to_bytes(2, 'little'))
    emit(b'\xFB' if r[26] else b'\x00', _nr(0x50 + slot, page))
    at = {}
    data = bytearray()
    # the other registers' BC DE HL AF, then the ones in use: BC DE HL IX IY AF
    pair = lambda i: bytes((r[i + 1], r[i]))
    at['regs'] = 0
    data += pair(18) + pair(20) + pair(22) + pair(16) + pair(2) + pair(4) + pair(6) + pair(8) + pair(10) + pair(0)
    at['table'] = len(data)
    data += table + b'\xFF' + bytes(24)
    at['stack'] = len(data)
    base = org - len(data)                                                          # the data lies before the code
    for name, places in fix.items():
        if name.startswith('is '):
            continue
        for p, add in places:
            to = org + fix['is ' + name][0] if 'is ' + name in fix else base + at[name] + add
            code[p:p + 2] = to.to_bytes(2, 'little')
    return bytes(data), bytes(code)


def _place(state, merged, table, skip):
    """(slot, address of a RET that stands in every build's RAM with room for the mover before it): the mover ends right before it, so
    that the switch back to the game's page runs on into the RET"""
    n = sum(len(x) for x in _mover(state, 0x8000, table, 4, 4))
    for slot in (5, 4, 3, 2):
        if slot == skip:
            continue
        for o in range(PAGE - 1, n, -1):
            a = slot * PAGE + o
            if all(m[_bank(state, a)][a & 0x3FFF] == 0xC9 for m in merged):
                return slot, a
    raise ValueError('no RET in the state\'s RAM has room for the mover: name another frame')


def put(z80, nexes, state, out, names=()):
    """The state into finished builds -> [(path in out, places put, places kept)], the same mover and the same place in each; and
    the state as out/state.z80 (what the tools read the PC and the machine from)."""
    snap = zt.load_snapshot(str(z80))
    if snap.is128 != state['is128']:
        raise ValueError('the start snapshot and the recording are of different machines (48K / 128K)')
    if not 0x4000 <= snap.pc < 0x10000 or (snap.pc & 0x1FFF) > PAGE - 8:
        raise ValueError('the start snapshot stands at 0x%04X: the state goes in at an address in RAM' % snap.pc)
    pc, sp = state['regs'][24], (state['regs'][12] - 2) & 0xFFFF
    if sp < 0x4000 or sp == 0xFFFF:
        raise ValueError('the state\'s stack (0x%04X) has no room for its address' % state['regs'][12])
    if pc == snap.pc:
        raise ValueError('the pass is the start snapshot\'s own address: name a pass that runs only in play')
    from .nextboot import load_nex, start_pc
    for f in nexes:
        if start_pc(f) != snap.pc:
            raise ValueError('%s does not start at the snapshot\'s address 0x%04X' % (os.path.basename(f), snap.pc))
    whole = dict(state, banks={b: bytearray(d) for b, d in state['banks'].items()})
    for k, v in ((0, pc & 255), (1, pc >> 8)):                                       # the pass's address below the stack, for the RET
        whole['banks'][_bank(state, sp + k)][(sp + k) & 0x3FFF] = v
    whole['banks'] = {b: bytes(d) for b, d in whole['banks'].items()}
    files = [load_nex(f)[0] for f in nexes]
    got = [merge(whole, snap.banks, b, names) for b in files]
    used = set().union(*files)
    order = sorted(whole['banks'])
    free = [b for b in range(111, 47, -1) if b not in used][:len(order) + 1]         # the top: a build makes pictures in lower banks it does not list
    if len(free) <= len(order):
        raise ValueError('the builds leave no %d banks free for the state' % (len(order) + 1))
    carry, mover_bank = dict(zip(order, free)), free[-1]
    table = b''.join(bytes((2 * carry[b] + h, 2 * b + h)) for b in order for h in (0, 1))
    entry = snap.pc
    slot, ret = _place(whole, [g[0] for g in got], table, entry >> 13)
    back = {2: 10, 3: 11, 4: 4, 5: 5}[slot]
    org = ret - len(_mover(whole, ret, table, slot, back)[1])
    data, code = _mover(whole, org, table, slot, back)
    page = bytearray(0x4000)
    o = (org & 0x1FFF) - len(data)
    page[o:o + len(data) + len(code)] = data + code
    os.makedirs(out, exist_ok=True)
    done = []
    for f, banks, (ram, put_, kept) in zip(nexes, files, got):
        new = {**banks, mover_bank: bytes(page), **{carry[b]: ram[b] for b in order}}
        b, i = 5 if entry < 0x8000 else 2 if entry < 0xC000 else (snap.port7ffd & 7 if snap.is128 else 0), entry & 0x3FFF
        first = bytearray(new[b])
        first[i:i + 8] = b'\xF3' + _nr(0x50 + slot, 2 * mover_bank) + b'\xC3' + org.to_bytes(2, 'little')
        new[b] = bytes(first)
        path = os.path.join(out, os.path.basename(f))
        with open(f, 'rb') as g:
            whole_file = g.read()
        front = bytearray(whole_file[:len(whole_file) - 0x4000 * len(banks)])
        from .nextboot import nex_screen_size
        if len(front) != 512 + nex_screen_size(front[10]):
            raise ValueError('%s carries more than its banks: a state cannot be put into it' % os.path.basename(f))
        front[9] = len(new)
        for k in new:
            front[18 + k] = 1
        if max(new) >= 48:
            front[8] = 1                                                             # 2 MB of RAM
        with open(path, 'wb') as g:
            g.write(bytes(front) + b''.join(new[k] for k in zt.BANK_FILE_ORDER if k in new))
        done.append((path, put_, kept))
    write_z80(whole, os.path.join(out, 'state.z80'))
    return done, whole


def write_z80(state, path):
    from skoolkit.snapshot import write_snapshot
    r = state['regs']
    names = [('a', r[0]), ('f', r[1]), ('bc', r[2] << 8 | r[3]), ('de', r[4] << 8 | r[5]), ('hl', r[6] << 8 | r[7]), ('ix', r[8] << 8 | r[9]),
             ('iy', r[10] << 8 | r[11]), ('sp', r[12]), ('i', r[14]), ('r', r[15]), ('^a', r[16]), ('^f', r[17]), ('^bc', r[18] << 8 | r[19]),
             ('^de', r[20] << 8 | r[21]), ('^hl', r[22] << 8 | r[23]), ('pc', r[24])]
    b = state['banks']
    ram = [list(b[k]) for k in range(8)] if state['is128'] else list(b[5] + b[2] + b[0])
    write_snapshot(path, ram, ['%s=%d' % x for x in names], ['iff=%d' % bool(r[26]), 'im=%d' % r[27], 'border=0', 'tstates=%d' % LINE_T[state['is128']]]
                   + (['7ffd=%d' % state['port']] if state['is128'] else []))


def proof(nex, state, z80, nex_original, names=()):
    """The file started in the Next model up to the pass -> [what differs from the state with the build's own changes]"""
    from . import nextboot
    r = state['regs']
    try:
        sim, st = nextboot.booted_sim(nex, r[24])
    except (RuntimeError, ValueError) as e:
        return ['it does not come to the state: %s' % e]
    want = merge(state, zt.load_snapshot(str(z80)).banks, nextboot.load_nex(nex_original)[0], names)[0]
    bad = []
    for k, name in zip(range(24), 'A F B C D E H L IXh IXl IYh IYl SP - I - A\' F\' B\' C\' D\' E\' H\' L\''.split()):       # R runs on
        if name != '-' and int(sim.registers[k]) != r[k]:
            bad.append('%s is %X, not %X' % (name, sim.registers[k], r[k]))
    if bool(sim.registers[26]) != bool(r[26]) or sim.registers[27] != r[27]:
        bad.append('the interrupt state differs')
    for b in sorted(want):
        have = bytes(st['pages'][2 * b]) + bytes(st['pages'][2 * b + 1])
        diff = _runs(want[b], have)
        if diff:
            bad.append('%d stretches of bank %d differ, the first at %s' % (len(diff), b, words([(b,) + diff[0]])))
    if state['is128'] and (st['p7ffd'] ^ state['port']) & 0x1F:
        bad.append('the paging is %02X, not %02X' % (st['p7ffd'], state['port']))
    return bad


def _md5(path):
    with open(path, 'rb') as f:
        return hashlib.md5(f.read()).hexdigest()


def files(z80, rzx, plain, sprites, frame, at, out, names=()):
    """The state's files for one run -> dict(snapshot, nex={finished file: file with the state}, lines, problems). Made once for these inputs."""
    with open(__file__, 'rb') as f:
        me = hashlib.md5(f.read()).hexdigest()
    nexes = [f for f in list(plain) + list(sprites) if f]
    key = [me, _md5(z80), _md5(rzx), frame, at] + [[os.path.abspath(f), _md5(f)] for f in nexes]
    kept = os.path.join(out, 'state.json')
    try:
        with open(kept, encoding='utf-8') as f:
            was = json.load(f)
        if was['key'] == key and all(os.path.isfile(p) and _md5(p) == m for p, m in was['made']):
            return was['got']
    except (OSError, ValueError, KeyError):
        pass
    if not plain or not sprites:
        raise ValueError('a plain and a sprite build are needed: the state goes into both')
    state = take(rzx, frame, at)
    done, whole = put(z80, nexes, state, out, names)
    lines, bad = ['The state: frame %d of the recording, 0x%04X, %s; into both builds at 0x%04X' % (state['frame'], at, '128K' if state['is128'] else '48K', zt.load_snapshot(str(z80)).pc)], []
    base = {p for _f, put_, kept_ in done[:len(plain)] for p in put_ + kept_}
    for k, (path, put_, left) in enumerate(done):
        name = os.path.basename(path)
        lines.append('  %s: its own bytes put in at %d places%s' % (name, len(put_), '; the state\'s bytes stay at %s: not judged in play' % words(left, names) if left else ''))
        bad += ['%s: %s' % (name, x) for x in proof(path, whole, z80, nexes[k], names)]
        if k >= len(plain):
            missing = [p for p in left if p not in base]
            if missing:
                bad.append('%s: the state holds other bytes than the start snapshot at %s: hooks of the sprite build would be missing' % (name, words(missing, names)))
            if not [p for p in put_ if p not in base]:
                bad.append('%s: no change of its own stands in the state: nothing but the plain build would be judged' % name)
    got = dict(snapshot=os.path.join(out, 'state.z80'), nex={os.path.basename(f): d[0] for f, d in zip(nexes, done)}, lines=lines, problems=bad)
    with open(kept, 'w', encoding='utf-8') as f:
        json.dump(dict(key=key, got=got, made=[[p, _md5(p)] for p in [got['snapshot']] + list(got['nex'].values())]), f, indent=1)
    return got


# ---- self-check: a made-up game, no game data ------------------------------------------------------------------------------------
MENU, PASS, DRAW, COUNT, LOADER = 0x8000, 0x9000, 0x9100, 0x9200, 0x8100              # not-address: the made-up game's
FIGURE = 0x4810                             # not-address: where it draws, 8 lines of 0x7E


def made(folder, is128=False, change=None):
    """-> (snapshot at a menu that never ends, {plain, sprites, slow, blank: finished builds}, a state in play). change: {address: byte} of the state."""
    from . import tailplace
    ram = bytearray(0x10000)
    for a, code in ((MENU, '7618FD'), (LOADER, '0000C9'), (PASS, '7621009234CD0091C30090'), (0xB000, 'C9'), (DRAW, '2110480608367E2410FBC9')):
        ram[a:a + len(code) // 2] = bytes.fromhex(code)
    ram[0x5800:0x5B00] = b'\x38' * 768
    regs = [0] * 28
    regs[10], regs[11], regs[12], regs[14], regs[24], regs[26], regs[27] = 0x5C, 0x3A, 0xBF00, 0x3F, MENU, 1, 1           # not-address: IY, SP, I, PC
    banks = {5: bytes(ram[0x4000:0x8000]), 2: bytes(ram[0x8000:0xC000]), 0: bytes(0x4000)}
    if is128:
        banks.update({b: bytes([b]) * 0x4000 for b in (1, 3, 4, 6, 7)})
    z80 = os.path.join(folder, 'start.z80')
    write_z80(dict(banks=banks, regs=regs, is128=is128, port=0x10), z80)

    class Build(tailplace.PlainAltrom):
        tail_addr, name = 0x7000, 'made up'                                          # not-address: room for the start-up's last part

        def __init__(self, sites, setup=b''):
            tailplace.PlainAltrom.__init__(self, keep_printer_buffer=True)
            self.sites = sites
            if setup:
                self.stub_extra, self.setup_call = setup, zt.STUB_ORG + 0x1000

        def apply(self, snap):
            for a, new in self.sites:
                b = 5 if a < 0x8000 else 2
                data = bytearray(snap.banks[b])
                data[a & 0x3FFF:(a & 0x3FFF) + len(new)] = new
                snap.banks[b] = bytes(data)

    def sprite(on):                         # a pattern of the figure's 8 x 8 dots and one sprite that shows it over the place it stands
        pattern = b''.join((b'\xE3' + b'\0' * 6 + b'\xE3' + b'\xE3' * 8) if y < 8 else b'\xE3' * 16 for y in range(16))
        at = zt.STUB_ORG + 0x1000 + 41
        code = bytes.fromhex('013B30 AF ED79 21'.replace(' ', '')) + at.to_bytes(2, 'little') + bytes.fromhex('0E5B0600EDB3')
        code += bytes.fromhex('0E57') + b''.join(bytes((0x3E, v, 0xD3, 0x57)) for v in (32 + 128, 32 + 64, 0, 0x80 if on else 0)) + _nr(0x15, 1) + b'\xC9'
        return code.replace(at.to_bytes(2, 'little'), (zt.STUB_ORG + 0x1000 + len(code)).to_bytes(2, 'little')) + pattern
    wait = bytes.fromhex('0100300B78B120FBC9')                                       # about 320,000 T a pass
    disk, out = (LOADER, b'\x3E\x00'), {}
    for name, sites, setup in (('plain', [disk], b''), ('sprites', [disk, (DRAW, b'\xC9')], sprite(True)), ('slow', [disk, (DRAW, wait)], sprite(True)),
                               ('blank', [disk, (DRAW, b'\xC9')], sprite(False))):
        out[name] = os.path.join(folder, 'g.nex' if name == 'plain' else 'g_%s.nex' % name)
        zt.convert(z80, out[name], None, True, quiet=True, patch=Build(sites, setup))
    play = {b: bytearray(d) for b, d in banks.items()}
    play[2][COUNT & 0x3FFF] = 77
    for a, v in (change or {}).items():
        play[5 if a < 0x8000 else 2][a & 0x3FFF] = v
    now = list(regs)
    now[:12], now[16:24] = list(range(1, 11)) + [0x5C, 0x3A], list(range(0x21, 0x29))
    now[12], now[15], now[24] = 0xBE80, 0x11, PASS                                    # not-address: SP, R, PC
    return z80, out, dict(banks={b: bytes(d) for b, d in play.items()}, regs=now, is128=is128, port=0x13 if is128 else 0x30, frame=500)


def selfcheck():
    import shutil
    import tempfile
    bad = []

    def want(ok, text):
        if not ok:
            bad.append(text)
    good = 'frame 500: start 0x8000: a hundred random targets lie between menu and battle'
    want(setting(good)[0] == dict(frame=500, start=0x8000, why='a hundred random targets lie between menu and battle'), 'the notes line')
    want(setting('') == (None, None), 'no line')
    for said in ('frame 500', 'frame 500: start 0x8000', 'frame 500: start 0x8000: too slow', 'start 0x8000: a hundred random targets lie between menu and battle',
                 'frame N: start 0x8000: <why keys do not reach play, five words or more>'):
        want(setting(said)[0] is None and 'reads' in str(setting(said)[1]), 'a line without evidence was taken: %r' % said)
    try:
        take('-', 5, PASS, lambda *_a, **_k: (None, 90, None))
        want(False, 'a recording that never runs the pass gave a state')
    except ValueError as e:
        want('never runs 0x9000' in str(e), 'the missing pass: %s' % e)
    t = tempfile.mkdtemp()
    try:
        for is128 in (False, True):
            d, o = os.path.join(t, str(is128)), os.path.join(t, str(is128), 'out')
            os.makedirs(d)
            z80, b, state = made(d, is128)
            done, whole = put(z80, [b['plain'], b['sprites']], state, o)
            for (path, _p, left), first in zip(done, (b['plain'], b['sprites'])):
                got = proof(path, whole, z80, first)
                want(not got and not left, '%s: %s: %r, kept %r' % ('128K' if is128 else '48K', os.path.basename(path), got, left))
            with open(done[1][0], 'rb') as f:
                nex = bytearray(f.read())
            at = nex.rfind(b'\x76\x21\x00\x92\x34') + 0x200                           # the counter in the state the sprite build carries
            nex[at] ^= 1
            open(done[1][0], 'wb').write(nex)
            want(any('bank 2' in x for x in proof(done[1][0], whole, z80, b['sprites'])), 'a state with one other byte was taken for the same')
        d = os.path.join(t, 'other')
        os.makedirs(d)
        z80, b, state = made(d, change={DRAW: 0, LOADER: 9})
        real, rzx = globals()['take'], os.path.join(d, 'x.rzx')
        open(rzx, 'wb').write(b'x')
        globals()['take'] = lambda *_a: state
        try:
            got = files(z80, rzx, [b['plain']], [b['sprites']], 500, PASS, os.path.join(d, 'out'), [dict(a=DRAW, n=1, name='draw'), dict(a=LOADER, n=2, name='disk')])
        finally:
            globals()['take'] = real
        want(any('0x9100 (draw)' in x and 'missing' in x for x in got['problems']), 'a hook that is not in the state was not told: %r' % got['problems'])
        want(any('0x8100' in x and 'not judged in play' in x for x in got['lines']), 'the place both builds leave to the state is not named: %r' % got['lines'])
    finally:
        shutil.rmtree(t, ignore_errors=True)
    return bad


if __name__ == '__main__':
    import sys
    said_ = selfcheck()
    print('playstate selfcheck: %s' % ('; '.join(said_) or 'ok'))
    sys.exit(bool(said_))
