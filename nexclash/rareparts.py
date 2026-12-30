"""The parts of a recording a short run should see: `selftest.py --game GAME --verify --quick N --sampled`.

`--quick N` plays the first N frames; about half of a game's code first runs after frame 2,000. One plain replay of the original (about 5,500
frames a second) notes for each frame how many addresses run for the first time and how much of the screen changes. From that: NOVEL windows of
WINDOW frames that hold the most new code, then CHANGE windows round the largest changes of the screen (clears, new rooms, fades) outside them.
They are cut out as recordings of their own (nexclash/longrec.py cut) and verified in a run of their own after the usual one; judge() reads it.

What it can not see: a fault that depends on values, in code that ran before (a figure cut at one position, a list that is full once in an
hour). It takes the place of nothing: only the whole recording is a proof, and nothing is stamped."""
import collections
import os
import re
import sys

WINDOW, LEAD = 150, 20          # frames of a window; how many of them come before the event
NOVEL, CHANGE = 24, 8


def first_pass(path):
    """One replay of the original -> [(addresses that run for the first time, bits of the screen that change)], a pair for each frame"""
    from types import SimpleNamespace
    import skoolkit.rzxplay as rp
    from skoolkit.snapshot import Snapshot
    blocks = rp.parse_rzx(path)
    while blocks and isinstance(blocks[-1].obj, Snapshot):
        blocks.pop()
    ctx, out, last = rp.RZXContext(None), [], [0, None]
    ctx.exec_map = set()

    class Screen:
        def draw(self, scr, frame, border):
            n, now = len(ctx.exec_map), int.from_bytes(bytes(scr), 'little')
            out.append((n - last[0], 0 if last[1] is None else (now ^ last[1]).bit_count()))
            last[:] = n, now
            return True
    ctx.screen = Screen()
    ctx.total_frames = sum(len(b.obj.frames) for b in blocks if isinstance(b.obj, rp.InputRecording))
    opts = SimpleNamespace(cmio=False, python=False, quiet=True, stop=0, force=False)
    while blocks and not ctx.stop:
        rp.process_block(blocks.pop(0).obj, opts, 0, ctx)
    return out


def windows(frames, head, novel=NOVEL, change=CHANGE, size=WINDOW, lead=LEAD):
    """first_pass() -> ([(first frame, frames)] behind the first `head`, in order, touching ones joined; new addresses in them, of all new ones)"""
    of, new = len(frames), [n if i >= head else 0 for i, (n, _) in enumerate(frames)]
    total, taken, found = sum(new), bytearray(of), 0

    def take(i):
        for j in range(max(head, i - lead), min(of, i - lead + size)):
            taken[j] = 1
    for _ in range(novel):
        ahead = [0]
        for x in new:
            ahead.append(ahead[-1] + x)
        n, i = max(((ahead[min(of, i + size - lead)] - ahead[i], -i) for i in range(head, of) if new[i]), default=(0, 0))
        if not n:
            break
        take(-i)
        found += n
        for j in range(-i, min(of, -i + size - lead)):
            new[j] = 0
    left = change
    for i in sorted(range(head, of), key=lambda i: (-frames[i][1], i)):
        if not left or not frames[i][1]:
            break
        if not taken[i]:
            take(i)
            left -= 1
    out = []
    for i in range(head, of):
        if taken[i]:
            if out and sum(out[-1]) == i:
                out[-1][1] += 1
            else:
                out.append([i, 1])
    return [tuple(x) for x in out], found, total


def sample(path, head, folder):
    """-> ([recordings to replay], one line that says what was taken), or None: the recording is short, or it can not be cut"""
    from . import longrec
    of = longrec.frames_of(path)
    if of <= head + WINDOW:
        return None
    parts, found, total = windows(first_pass(path), head)
    stem = os.path.splitext(os.path.basename(path))[0]
    jobs = [(a, n, os.path.join(folder, '%s_section_%d.rzx' % (stem, a))) for a, n in parts]
    if not jobs or not longrec.cut(path, jobs):
        return None
    said = '%s: the first %d frames and %d parts behind them (%d frames of %d), with %d of the %d addresses that first run there'
    return [j[2] for j in jobs], said % (
        os.path.basename(path), head, len(parts), sum(n for _, n in parts), of, found, total)


def choose(paths, head, folder):
    """-> ([the parts behind the first `head` frames of each recording], [a line for each recording])"""
    out, notes = [], []
    for p in paths:
        got = sample(p, head, folder)
        out += got[0] if got else []
        notes.append(got[1] if got else '%s: not sampled (short, or of several episodes)' % os.path.basename(p))
    return out, notes


REASON = re.compile(r'''"([^"]+)": *\d+|'([^']+)': *\d+''')
OF_LENGTH = re.compile(r'control|not caught|never|not reached|no state|not measured|no coverage|nothing\b|too few', re.I)


def judge(report):
    """A verifier's report over the parts -> ([(first frame, [reason])], parts it passed, parts it failed for their length alone). A part is
    shorter than a verifier expects: what it asks of a recording (controls caught, cases reached) says nothing here, nor does a reason that
    more than half of the parts give, as a fault everywhere fails the first frames too. What is left is a difference seen in few places."""
    rows, passed = [], 0
    for line in report.split('\n'):
        m = re.search(r'_section_(\d+)\.rzx', line)
        if m and 'FAILED' in line:
            tail = line.split('FAILED', 1)[1]
            why = [a or b for a, b in REASON.findall(tail)] or [tail.strip(' :') or 'no reason given']
            rows.append((int(m.group(1)), [' '.join(w.split()) for w in why]))
        elif m and 'PASSED' in line:
            passed += 1
    many = collections.Counter(re.sub(r'\d+', 'N', w) for _, ws in rows for w in set(ws))
    few = [(at, [w for w in ws if not OF_LENGTH.search(w) and (many[re.sub(r'\d+', 'N', w)] * 2 <= len(rows) + passed)]) for at, ws in rows]
    return [(at, ws) for at, ws in few if ws], passed, sum(not ws for _, ws in few)


def selfcheck():
    """A made-up game that runs a routine of its own once, late, and clears the screen once, later. -> [problems]"""
    import tempfile
    from skoolkit.snapshot import write_snapshot
    from . import longrec, rzx
    from .machine import Machine
    bad = []
    flat = [(0, 5)] * 1000
    for i, n in ((10, 900), (400, 7), (460, 30), (900, 3)):
        flat[i] = (n, 5)
    flat[700] = (0, 9000)
    got = windows(flat, 100, 2, 1, 100, 20)
    if got != ([(380, 100), (680, 100), (880, 100)], 40, 40):
        bad.append('rareparts, the windows: %s' % (got,))
    if windows(flat, 100, 1, 0, 100, 20) != ([(380, 100)], 37, 40) or windows([(0, 0)] * 300, 100)[0]:
        bad.append('rareparts, fewer windows, or a recording where nothing happens')
    line = 'Verify    : g_section_%d.rzx 150 frames -> %s'
    ask = '"negative controls not caught: a, b": 1, \'no state for a scene\': 1'
    got = judge('\n'.join([line % (0 + k, 'FAILED {%s, \'always 7\': 2}' % ask) for k in range(6)] + [line % (9, 'PASSED')] + [
        line % (4000, 'FAILED {%s, \'always 9\': 2, \'screen bytes\': 3}' % ask), 'Verify    : g.rzx -> FAILED {\'x\': 1}']))
    if got != ([(4000, ['screen bytes'])], 1, 6) or judge(line % (7, 'FAILED'))[0]:
        bad.append('rareparts, what a report says: %s' % (got,))
    # HL counts frames in 0x9000; at 400 CALL 0x8100, at 600 LDIR over the screen
    code = [0xFB, 0x76, 0x2A, 0x00, 0x90, 0x23, 0x22, 0x00, 0x90, 0x11, 400 & 255, 400 >> 8, 0xB7, 0xED, 0x52, 0xCC, 0x00, 0x81,
            0x2A, 0x00, 0x90, 0x11, 600 & 255, 600 >> 8, 0xB7, 0xED, 0x52, 0xCC, 0x10, 0x81, 0x18, 0xE1]
    fill = [0x21, 0x00, 0x40, 0x11, 0x01, 0x40, 0x01, 0xFF, 0x17, 0x36, 0xFF, 0xED, 0xB0, 0xC9]
    with tempfile.TemporaryDirectory() as d:
        m = [0] * 0xC000
        m[0x4000:0x4000 + len(code)] = code
        m[0x4100:0x4103] = [0x3C, 0x3C, 0xC9]
        m[0x4110:0x4110 + len(fill)] = fill
        z80, one = os.path.join(d, 's.z80'), os.path.join(d, 'one.rzx')
        write_snapshot(z80, m, ['PC=32768', 'SP=32700'], ['iff=1', 'im=1'])
        with open(z80, 'rb') as f:
            snap = f.read()
        r = Machine(z80)
        rzx.write_rzx(one, [(snap, [r.frame(frozenset()) for _ in range(800)])])
        fr = first_pass(one)
        late = [i for i, (n, _) in enumerate(fr) if n and i > 300]      # (the ROM's interrupt has a turn of its own at 256)
        clear = max(range(100, 800), key=lambda i: fr[i][1])
        if len(fr) != 800 or len(late) > 3 or not (398 <= late[0] <= 402 and 598 <= late[-1] <= 602 and 598 <= clear <= 602):
            bad.append('rareparts, the first pass: %d frames, new code at %s' % (len(fr), late))
        files, said = choose([one], 200, d)
        at = [longrec.NAME.search(f) and int(longrec.NAME.search(f).group(1)) for f in files]
        seen = [t for t in late if any(a <= t < a + longrec.frames_of(f) for a, f in zip(at, files))]
        if not at or min(at) < 180 or seen != late or 'one.rzx: the first 200 frames' not in said[0]:
            bad.append('rareparts, the parts: %s %s, late code at %s' % (at, said, late))

        def counts(p):
            out = []
            rzx._replay(p, lambda n, mem: out.append(mem[0x9000] + 256 * mem[0x9001]))
            return out
        whole = counts(one)
        if len(set(whole)) < 700 or any(counts(f) != whole[a:a + len(counts(f))] for a, f in zip(at, files)):
            bad.append('rareparts: a part does not play on as the recording does there')
        if choose([one], 700, d)[0]:
            bad.append('rareparts: a short recording was cut')
    return bad


if __name__ == '__main__':
    b = selfcheck()
    print('\n'.join(b) or 'rareparts selfcheck: OK')
    sys.exit(bool(b))
