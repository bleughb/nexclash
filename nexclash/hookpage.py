"""Game code run while a hook page stands over the ROM.

The original loses a write below 0x4000. A hook that maps a page of RAM at 0x0000 (or 0x2000) and then CALLs a routine of the
game, without mapping the ROM back, lets the same write land in the hooks or their tables.

    python -m nexclash.hookpage ENGINE [--rzx RECORDING] [--frames N]      (--asm FILE: another source; --selfcheck)

It reads asm/ENGINE_hooks.asm (macros and includes expanded), follows every path from the labels nothing in the source jumps
to, and lists each CALL or JP into the game made while NextReg 0x50 / 0x51 hold a page. With a recording it replays the
ORIGINAL, takes the instructions that wrote below 0x4000, and fails when one of them can be reached from a listed routine and
writes into the slot the page is in. Not seen: a jump made through a register or the stack, a routine the recording never ran.
Exit 0: no such write. 1: FAULT. 3: CANNOT SAY (calls listed, no recording; or a target that cannot be worked out)."""
import argparse
import os
import re
import sys

from . import codescan

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONDITIONS = {'nz', 'z', 'nc', 'c', 'po', 'pe', 'p', 'm'}
TOP = ('rom', 'rom')


def _number(text, names):
    """The value of an operand, or None."""
    text = re.sub(r'(?<![\w$])\$([0-9A-Fa-f]+)\b', r'0x\1', text.strip())
    text = re.sub(r'#([0-9A-Fa-f]+)\b', r'0x\1', text).replace('/', '//')
    try:
        v = eval(text, {'__builtins__': {}}, dict(names))
    except Exception:
        return None
    return v if isinstance(v, int) else None


def _lines(path, seen):
    """(file, line number, text without comment), INCLUDEs expanded."""
    if path in seen or not os.path.isfile(path):
        return
    seen.add(path)
    with open(path, encoding='utf-8', errors='replace') as f:
        for n, line in enumerate(f, 1):
            line = line.split(';')[0].rstrip()
            m = re.match(r'\s*INCLUDE\s+"([^"]+)"', line, re.I)
            if m:
                yield from _lines(os.path.join(os.path.dirname(path), m.group(1)), seen)
            elif line.strip():
                yield os.path.basename(path), n, line


class Source:
    """The instructions of one hook source in order: .code = [(op, operands, where, scope)], .labels = {name: index}."""

    def __init__(self, lines, names=()):
        self.code, self.labels, self.names, self.alias = [], {}, dict(names), {}
        macros, inside, scope, module = {}, None, '', ''
        flat = []
        for file, n, line in lines:
            m = re.match(r'\s*MACRO\s+(\w+)\s*(.*)', line, re.I)
            if m:
                inside = m.group(1)
                macros[inside] = ([p.strip() for p in m.group(2).split(',') if p.strip()], [])
            elif re.match(r'\s*ENDM\b', line, re.I):
                inside = None
            elif inside:
                macros[inside][1].append((file, n, line))
            elif re.match(r'\s*DEFINE\s+\w+\s+\S', line, re.I):                  # a routine named for an included library
                name, value = line.split(None, 2)[1:]
                self.alias[name] = value.strip()
            else:
                flat.append((file, n, line))

        def expand(file, n, line, depth):
            nonlocal scope, module
            mod = re.match(r'\s*(END)?MODULE\b\s*(\w*)', line, re.I)
            if mod:
                module = '' if mod.group(1) else mod.group(2) + '.'
                return
            m = re.match(r'\s*(\d+):\s*(.*)', line) or re.match(r'(\d+)\s+(.*)', line)
            if not m:
                m = re.match(r'\s*(\.?[A-Za-z_@][\w.]*):\s*(.*)', line)
            if not m:
                m = re.match(r'(\.?[A-Za-z_@][\w.]*)(?:\s+(.*))?$', line)          # a label at the left edge without a colon
                if m and (m.group(1) in macros or not m.group(2) and m.group(1).lower() in ('ret', 'nop', 'di', 'ei')
                          or m.group(1).upper() in ('DEVICE', 'ORG', 'ENDIF', 'ELSE', 'IF', 'IFDEF', 'IFNDEF', 'DEFINE')):
                    m = None
            label, rest = (m.group(1), m.group(2) or '') if m else (None, line)
            eq = re.match(r'\s*(?:EQU\b|=)\s*(.+)', rest, re.I)
            if label and eq:
                v = _number(eq.group(1), self.names)
                if v is not None:
                    self.names[label] = v
                return
            if label:
                if label.startswith('.'):
                    label = scope + label
                elif not label.isdigit():
                    label = scope = module + label
                if label.isdigit():
                    self.labels.setdefault(label, []).append(len(self.code))
                else:
                    self.labels[label] = len(self.code)
            for part in re.split(r'\s:\s', rest):
                part = part.strip()
                if not part:
                    continue
                op, _, args = part.partition(' ') if ' ' in part else part.partition('\t')
                if op in macros and depth < 8:
                    params, body = macros[op]
                    given = [a.strip() for a in args.split(',')]
                    for f2, n2, b in body:
                        for p, a in zip(params, given):
                            b = re.sub(r'\b%s\b' % re.escape(p), a, b)
                        expand(f2, n2, b, depth + 1)
                else:
                    self.code.append((op.lower(), [a.strip() for a in args.split(',')] if args.strip() else [],
                                      '%s:%d' % (file, n), scope, module))

        for file, n, line in flat:
            expand(file, n, line, 0)

    def local(self, text, i, scope):
        """Index of the label an operand names, or None."""
        text = self.alias.get(text, text)
        m = re.fullmatch(r'(\d+)_?([bfBF])', text)
        if m:
            at = self.labels.get(m.group(1), [])
            back = m.group(2).lower() == 'b'
            got = [k for k in at if (k <= i if back else k > i)]
            return (max(got) if back else min(got)) if got else None
        if text.startswith('.'):
            k = self.labels.get(scope + text)
            if k is None:                                                          # the nearest one before, of any scope
                k = max((v for q, v in self.labels.items() if q.endswith(text) and v <= i), default=None)
            return k
        for q in (self.code[i][4] + text, text):
            if q in self.labels:
                return self.labels[q]
        m = re.match(r'([A-Za-z_]\w*)\s*[+-]', text)                               # code copied elsewhere: its label
        return self.labels.get(m.group(1)) if m else None


def calls(src):
    """[(where, target address or None, operand, (slot 0, slot 1))] of CALLs and JPs into the game with a page mapped."""
    referenced = set()
    for i, (op, args, _w, scope, _m) in enumerate(src.code):
        if op in ('call', 'jp', 'jr', 'djnz') and args:
            k = src.local(args[-1], i, scope)
            if k is not None:
                referenced.add(k)
    found, memo, doing = {}, {}, set()

    def note(where, text, state):
        text = src.alias.get(text, text)
        v = _number(text, src.names)
        if (v is None or v >= 0x4000) and state != TOP and not text.startswith(('(', '$')):    # not-address: the ROM's end
            old = found.get((where, text))
            if old:                                                                # the worse of the two ways here
                state = tuple('page' if 'page' in p else '?' if '?' in p else 'rom' for p in zip(old[3], state))
            found[(where, text)] = (where, v, text, state)

    def run(start, state):
        """-> the states a RET can give back"""
        key = start, state
        if key in memo:
            return memo[key]
        if key in doing:
            return {state}
        doing.add(key)
        out, seen, todo = set(), set(), [(start, state)]
        while todo:
            i, s = todo.pop()
            while i < len(src.code) and (i, s) not in seen:
                seen.add((i, s))
                op, args, where, scope = src.code[i][:4]
                cond = bool(args) and args[0].lower() in CONDITIONS and (op != 'ret' or len(args) == 1)
                if op == 'nextreg' and len(args) == 2:
                    reg = _number(args[0], src.names)
                    if reg in (0x50, 0x51):
                        if args[1].lower() == 'a':
                            prev = src.code[i - 1] if i else ('', [])
                            v = _number(prev[1][1], src.names) if prev[0] == 'ld' and prev[1][:1] == ['a'] else None
                            new = '?' if v is None else 'rom' if v & 255 == 255 else 'page'
                        else:
                            v = _number(args[1], src.names)
                            new = 'rom' if v is not None and v & 255 == 255 else 'page'
                        s = (new, s[1]) if reg == 0x50 else (s[0], new)
                elif op in ('ret', 'reti', 'retn'):
                    out.add(s)
                    if not cond:
                        break
                elif op in ('call', 'jp', 'jr', 'djnz') and args:
                    target = args[-1]
                    k = src.local(target, i, scope)
                    if op == 'call':
                        if k is None:
                            note(where, target, s)
                        else:
                            exits = run(k, s)
                            for e in exits:
                                todo.append((i + 1, e))
                            if not cond:
                                break
                    else:
                        always = not cond and op != 'djnz'
                        if k is not None:
                            todo.append((k, s))
                        elif target.startswith('('):
                            out.add(s)
                        else:
                            note(where, target, s)
                            out.add(s)
                        if always:
                            break
                elif op in ('db', 'dw', 'ds', 'defb', 'defw', 'defs', 'dz', 'org'):
                    break
                i += 1
        doing.discard(key)
        memo[key] = out or {state}
        return memo[key]

    for name, k in sorted(src.labels.items(), key=lambda q: str(q[1])):
        if not name.isdigit() and k not in referenced:
            run(k, TOP)
    return sorted(found.values())


def reach(mem, entry, limit=6000):
    """Addresses of the instructions of the game reachable from entry: branches and CALLs, to each RET."""
    seen, todo = set(), [entry]
    while todo and len(seen) < limit:
        a = todo.pop()
        while a not in seen and 0x4000 <= a < 0x10000:                             # not-address: RAM
            seen.add(a)
            op, n = mem[a], codescan.length(mem, a)
            next1 = mem[a + 1 & 0xFFFF]
            word = next1 | mem[a + 2 & 0xFFFF] << 8
            if op in (0x10, 0x18, 0x20, 0x28, 0x30, 0x38):
                todo.append(a + 2 + (next1 - 256 if next1 > 127 else next1) & 0xFFFF)
            elif op == 0xC3 or op == 0xCD or op & 0xC7 in (0xC2, 0xC4):
                todo.append(word)
            if op in (0xC3, 0xC9, 0x18, 0xE9) or op == 0xED and next1 in (0x4D, 0x45) or op in (0xDD, 0xFD) and next1 == 0xE9:
                break
            a = a + n & 0xFFFF
    return seen


def judge(found, mem, rom_writes):
    """(faults, cannot) for the listed calls, given the original's writes below 0x4000 {instruction: addresses}."""
    faults, cannot = [], []
    for where, target, text, state in found:
        if target is None:
            cannot.append('%s %s: its address cannot be worked out' % (where, text))
            continue
        for pc in sorted(reach(mem, target) & set(rom_writes)):
            hit = [a for a in rom_writes[pc] if a < 0x4000 and state[a >> 13] != 'rom']          # not-address: the ROM's slots
            if hit:
                faults.append('%s calls 0x%04X with %s a page: the instruction at 0x%04X writes 0x%04X..0x%04X (%d places), lost '
                              'on the original' % (where, target, ' and '.join('slot %d' % k for k in (0, 1) if state[k] != 'rom'),
                                                   pc, min(hit), max(hit), len(hit)))
    return faults, cannot


def original_writes(rzx, frames=0):
    """-> (the game's memory at the end, {instruction: {CPU addresses below 0x4000 it wrote}}, frames replayed)"""
    from . import designsim as sim
    cov, n = sim.Cov(), [0]

    def each(k, m):
        n[0] = k + 1
        return bool(frames) and k + 1 >= frames
    m = sim.replay(rzx, cov, each=each)[0]
    mem = bytearray(m.peek(a) for a in range(0x10000))
    return mem, cov.rom_writes, n[0]


def source_of(engine, asm=None, root=ROOT):
    asm = asm or os.path.join(root, 'asm', engine + '_hooks.asm')
    names = {}
    from . import sitetable
    directory = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(asm))), 'docs', 'sites')
    if sitetable.has_table(engine, directory):
        names = sitetable.load_any(engine, directory).equates()
    return Source(_lines(asm, set()), names)


def selfcheck():
    good = ('        MACRO ENTER\n        nextreg 0x50,HPG\n        ENDM\n        MACRO LEAVE\n        nextreg 0x50,0xFF\n        ENDM\n'
            'HPG EQU 26\nentry:  ENTER\n        call prep\n        LEAVE\n        call SITE_COPY\n        ret\nprep:   ret\n')
    bad = good.replace('        LEAVE\n        call SITE_COPY\n', '        call SITE_COPY\n        LEAVE\n')
    inner = good.replace('prep:   ret\n', 'prep:   jp nz,SITE_COPY\n        ret\n')          # from a routine of the hooks
    mem = bytearray(0x10000)
    mem[0x8000:0x8004] = bytes((0xCD, 0x10, 0x80, 0xC9))       # CALL 0x8010 / RET
    mem[0x8010:0x8012] = bytes((0x77, 0xC9))                   # LD (HL),A / RET
    wrote = {0x8010: {0x0100}}                                 # not-address: a write into slot 0
    fails = []

    def got(text, writes):
        src = Source([('t.asm', n, q) for n, q in enumerate(text.split('\n'), 1) if q.strip()], {'SITE_COPY': 0x8000})
        return judge(calls(src), mem, writes)[0]
    for name, text, writes, want in (('ROM back for the game call', good, wrote, 0), ('the page left in place', bad, wrote, 1),
                                     ('a jump from a hook routine', inner, wrote, 1), ('the write goes to the other slot', bad, {0x8010: {0x2100}}, 0),
                                     ('the game writes nothing there', bad, {}, 0)):
        n = len(got(text, writes))
        print('  %-36s %s' % (name, 'ok' if n == want else 'WRONG: %d faults' % n))
        if n != want:
            fails.append(name)
    print('hookpage selfcheck: %s' % ('FAILED ' + ', '.join(fails) if fails else 'passed'))
    return 1 if fails else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('engine', nargs='?')
    ap.add_argument('--rzx')
    ap.add_argument('--frames', type=int, default=0, help='replay only the first N frames (0: all)')
    ap.add_argument('--asm')
    ap.add_argument('--selfcheck', action='store_true')
    a = ap.parse_args(argv)
    if a.selfcheck:
        return selfcheck()
    if not a.engine:
        ap.error('name the engine')
    found = calls(source_of(a.engine, a.asm))
    print('%s: %d calls into the game with a page over the ROM' % (a.engine, len(found)))
    for where, target, text, state in found:
        print('  %s %s%s (slot 0 %s, slot 1 %s)' % (where, text, '' if target is None else ' = 0x%04X' % target, *state))
    if not found:
        print('OK')
        return 0
    if not a.rzx:
        print('CANNOT SAY: give --rzx to see whether these routines write below 0x4000')
        return 3
    mem, writes, frames = original_writes(a.rzx, a.frames)
    faults, cannot = judge(found, mem, writes)
    for q in faults + cannot:
        print('  ' + q)
    print('%s over %d frames' % ('FAULT: map the ROM back round the call' if faults else 'CANNOT SAY' if cannot else 'OK', frames))
    return 1 if faults else 3 if cannot else 0


if __name__ == '__main__':
    sys.exit(main())
