"""Does the game use these bytes anywhere in a recording? The whole of it, at the speed of SkoolKit's C simulator (about 10,000 frames
a second; the scan that watches every access does about 120): `python -m nexclash.wholescan REC.rzx 0x5C00-0x5C7F [bank4:0xC000-0xC0FF ...]`.

A survey looks at the first frames of a long recording. A start-up tail or a hook's memory it proposes must be free in all of them:
Batman the Caped Crusader's tail lay on 53 scenery colours that the game first reads at frame 35,598 of 64,808, Fist II's on code it
first runs at frame 23,980.

Method. The original is replayed twice over the same inputs, once as it is and once with other values in the bytes (`values`: the very
bytes a build puts there; none: all their bits turned over, then a third run with each one higher). After every frame all registers and all other memory are
compared. The same to the end: nothing in the recording depends on these bytes, whatever read them. A byte that changes, to the same value in
both, is written before it is used: safe for a start-up tail, gone for a hook that wants to keep something there. Any other difference
is a use: the blocks that cause it are found by halving, and the frame is run again instruction by instruction to name who read it.
Once every one of these bytes holds in the second replay what it holds in the first, the two machines are the same and stay so to the end:
the scan looks at the first WINDOWS frames for that before it plays the rest (The Sentinel's tail is written over in frame 385 of 4.4
million). A long recording (nexclash/longrec.py) that never comes to that is played in parts, side by side, each from the original's own state
with the values in the bytes that are still unwritten there.
Limits: one recording proves the paths it plays; a read whose value changes nothing at any frame's end is not seen, and does
no harm there; with `first` only the part to the recording's second snapshot counts (the build starts at the first).
"""
import contextlib
import os
import sys
import tempfile
import zlib

USED, WRITTEN, FREE = 'used', 'written first', 'untouched'
WINDOWS = 2_000, 20_000, 200_000      # frames looked at for the end of all difference, each only in a recording four times as long


class Block:
    """One place: name, cells [(bank or None, offset)] (48K: bank None, the address), values (bytes or None). Result: state (USED, WRITTEN,
    FREE), frame (the first use, or the first write), pc and address of the first read, None when not found."""

    def __init__(self, name, cells, values=None):
        self.name, self.cells, self.values = name, list(cells), values
        self.state, self.frame, self.pc, self.at = FREE, None, None, None

    def __str__(self):
        if self.state == USED:
            return '%s: USED at frame %d%s' % (self.name, self.frame, ': the code at 0x%04X reads 0x%04X' % (self.pc, self.at) if self.pc is not None else '')
        return '%s: %s' % (self.name, 'written before it is read (first at frame %d)' % self.frame if self.state == WRITTEN else 'not used and not written')


def block(lo, hi, is128, bank=None, values=None, name=None):
    """CPU addresses lo-hi (0xC000 up on a 128K: in `bank`) -> Block."""
    if is128 and hi >= 0xC000 and bank is None:
        raise ValueError('128K: name the bank for 0xC000-0xFFFF')
    cell = (lambda a: ({1: 5, 2: 2, 3: bank}[a >> 14], a & 0x3FFF)) if is128 else (lambda a: (None, a))
    name = name or '%s0x%04X-0x%04X' % ('bank%d:' % bank if is128 and lo >= 0xC000 else '', lo, hi)
    return Block(name, [cell(a) for a in range(lo, hi + 1)], values)


def place(cell, mem):
    """A cell where this memory keeps it, (bank, offset) or (None, address): the recording may have been made on the other model than the
    snapshot (a 48K game on a 128K). None: the machine has no such byte."""
    b, o = cell
    if hasattr(mem, 'banks'):
        return cell if b is not None else (({1: 5, 2: 2, 3: mem.o7ffd & 7}[o >> 14], o & 0x3FFF) if o >= 0x4000 else None)
    return cell if b is None else (None, {5: 0x4000, 2: 0x8000, 0: 0xC000}[b] + o) if b in (5, 2, 0) else None


class _Run:
    """The hooks of one replay. cells: every cell of every block (left out of the comparison); put {cell: function of its own byte}."""
    frame_only = True

    def __init__(self, cells, put, base=None, first=False):
        self.cells, self.put, self.base, self.first = sorted(cells, key=lambda c: (c[0] or 0, c[1])), put, base, first
        self.sums, self.events, self.used, self.n, self.sims, self.wrote = [], {}, None, 0, 0, {}

    def _spans(self):
        """The other memory as [(buffer, from, to)], the cells as [(buffer, offset)]."""
        m = self.sim.memory
        bufs = dict(enumerate(m.banks)) if hasattr(m, 'banks') else {None: m}
        self.cells = [c for c in self.cells if place(c, m) is not None]
        self.at = [place(c, m) for c in self.cells]
        self.of = [(bufs[b], o) for b, o in self.at]
        self.runs, k = [], 0                                      # the cells in one piece each: [(buffer, from, to, index of the first)]
        while k < len(self.at):
            j = k + 1
            while j < len(self.at) and self.at[j] == (self.at[j - 1][0], self.at[j - 1][1] + 1):
                j += 1
            self.runs.append((self.of[k][0], self.of[k][1], self.of[k][1] + j - k, k))
            k = j
        self.rest = []
        for b, buf in bufs.items():
            at = 0
            for o in sorted({o for q, o in self.at if q == b}) + [len(buf)]:
                if o > at:
                    self.rest.append((buf, at, o))
                at = o + 1

    def on_sim(self, sim):
        self.sims += 1
        if self.first and self.sims > 1:
            raise SystemExit                                    # the recording's next snapshot: not where a build starts
        self.sim = sim
        self._spans()
        self.own = [buf[o] for buf, o in self.of]
        for (buf, o), c, v in zip(self.of, self.cells, self.own):
            if c in self.put:
                buf[o] = self.put[c](v)
        self.now = [bytes(buf[a:b]) for buf, a, b, _ in self.runs]
        self.start = list(self.now)
        self.wrote_here = set()

    def on_frame(self, n):
        self.n = n
        crc = 0
        for buf, a, b in self.rest:
            crc = zlib.crc32(memoryview(buf)[a:b] if type(buf) is bytearray else bytes(buf[a:b]), crc)
        r = self.sim.registers
        crc = zlib.crc32(r.tobytes() if hasattr(r, 'tobytes') else repr(list(r[:24]) + list(r[24:])).encode(), crc)
        new = {}
        for j, (buf, a, b, k) in enumerate(self.runs):
            now = bytes(buf[a:b])
            if now != self.now[j]:
                self.now[j] = now
                for i, (v, was) in enumerate(zip(now, self.start[j]), k):
                    if v != was and i not in self.wrote_here:
                        self.wrote_here.add(i)
                        new[i] = v
                        self.wrote.setdefault(self.cells[i], n - 1)
        if self.base is None:
            self.sums.append(crc)
            if new:
                self.events[n] = new
            return
        was = self.base
        if n > len(was.sums) or crc != was.sums[n - 1]:
            self.used = n - 1
            raise SystemExit
        for i, v in was.events.get(n, {}).items():                # the original writes it here: so must this run
            if self.of[i][0][self.of[i][1]] != v:
                self.used = n - 1
                raise SystemExit
        for i, v in new.items():
            if i not in was.events.get(n, {}) and i not in was.here(n) and v != self.own[i]:
                self.used = n - 1
                raise SystemExit

    def differ(self):
        """The changed cells that do not hold what they hold in the other replay, both at the same frame."""
        return {self.cells[k + i] for (_, _, _, k), x, y in zip(self.runs, self.now, self.base.now) if x != y
                for i, (p, q) in enumerate(zip(x, y)) if p != q and self.cells[k + i] in self.put}

    def here(self, n):
        """The cells this run had seen changed by frame n."""
        if getattr(self, 'upto', None) is None or self.upto[0] > n:
            self.upto = [0, set()]
        for k in sorted(k for k in self.events if self.upto[0] < k <= n):
            self.upto[1].update(self.events[k])
        self.upto[0] = n
        return self.upto[1]

    def on_desync(self, frame, why):
        self.lost = frame
        if self.base is not None and self.n < len(self.base.sums):
            self.used = self.n


class _Quiet:
    """stderr without SkoolKit's word on the snapshot, once a replay."""
    def __init__(self, to):
        self.to = to

    def write(self, s):
        return len(s) if s.startswith('WARNING: Unsupported') or s == '\n' else self.to.write(s)

    def flush(self):
        self.to.flush()


def _play(rzx, run, stop):
    from .simrun import play_rzx
    with contextlib.redirect_stderr(_Quiet(sys.stderr)):
        play_rzx(rzx, run, stop, keep_snapshots='auto')
    if run.base is not None and run.used is None and run.n < min(len(run.base.sums), stop or len(run.base.sums)):
        run.used = run.n                                          # it ended before the original did
    return run


def _reader(rzx, cells, frame, put, first):
    """Who reads one of the cells in frame `frame` before anything wrote it: that frame run by the Python simulator, watched. -> (pc, address) or None"""
    import skoolkit.rzxplay as rz
    from .simrun import play_rzx, _sim_class
    found, wrote = [], set()
    wanted = []

    class Watch:
        def cell(self, a, mem):
            if not wanted:
                wanted.append({place(c, mem) for c in cells})
            return place((None, a), mem)

        def on_read(self, a, pc, mem):
            c = self.cell(a, mem)
            if c in wanted[0] and c not in wrote and not found:
                found.append((pc, a))

        def on_write(self, a, v, pc, mem):
            wrote.add(self.cell(a, mem))

    class Late(_Run):
        def on_frame(self, n):
            self.n = n
            if n > frame:
                raise SystemExit

    run = Late(cells, put, None, first)
    old = rz.CSimulator

    class Frames:
        """The C simulator, but for the frame wanted."""
        def __init__(self, sim):
            self.__dict__['s'] = sim

        def __getattr__(self, k):
            return getattr(self.s, k)

        def exec_frame(self, count, exec_map, trace):
            if run.n != frame:
                return self.s.exec_frame(count, exec_map, trace)
            m = self.s.memory                                     # its state goes into a Python simulator that watches
            if hasattr(m, 'banks'):
                from skoolkit.pagingtracer import Memory
                mem = Memory([list(b) for b in m.banks], m.o7ffd)
                mem.roms = m.roms
                mem.out7ffd(m.o7ffd)
            else:
                mem = list(m)
            p = _sim_class(Watch())(mem, state={'iff': 0}, config={'int_active': 0})
            R = p.registers
            R[:] = list(self.s.registers)
            p.set_tracer(self.s.tracer)
            pc = R[24]
            while count > 0:
                pc = R[24]
                op = p.memory[pc]
                r0 = R[15]
                p.opcodes[op]()
                count -= 2 - ((R[15] ^ r0) % 2) if op in (0xDD, 0xFD) else 2 if op in (0xCB, 0xED) else 1
            raise SystemExit
    if old is None:                                               # no C simulator: the whole replay is watched
        class Plain(Watch, _Run):
            frame_only = False

            def on_read(self, a, pc, mem):
                if self.n == frame:
                    Watch.on_read(self, a, pc, mem)

            def on_write(self, a, v, pc, mem):
                if self.n == frame:
                    Watch.on_write(self, a, v, pc, mem)

            def on_frame(self, n):
                self.n = n
                if n > frame:
                    raise SystemExit
        play_rzx(rzx, Plain(cells, put, None, first), None, keep_snapshots='auto')
        return found[0] if found else None

    class Sim:
        def __new__(cls, *a, **k):
            sim = old(*a, **k)
            return Frames(sim)
    rz.CSimulator = Sim
    try:
        play_rzx(rzx, run, None, keep_snapshots='auto')
    finally:
        rz.CSimulator = old
    return found[0] if found else None


def scan(rzx, blocks, stop=None, first=False, log=None):
    """The blocks' states over the recording (`stop`: its first frames only). -> dict(frames, of, desync, same: the frame from which on both
    machines were the same, so that the rest was not played, or None; parts: how many it was played in, or None); the results stand in the blocks."""
    from . import longrec
    from .simrun import rzx_frames
    of = rzx_frames(rzx)[0]
    for w in WINDOWS:
        if 4 * w > min(stop or of, of):
            break
        trial = [Block(b.name, b.cells, b.values) for b in blocks]
        res = _scan(rzx, trial, w, first, log, of)
        if not res['left'] and res['desync'] is None:
            _take(blocks, trial)
            return dict(res, frames=min(stop or of, of), same=w)
    if of >= longrec.LONG and not stop:
        res = _in_parts(rzx, blocks, of, log)
        if res:
            return res
    return _scan(rzx, blocks, stop, first, log, of)


def _take(blocks, done):
    for b, x in zip(blocks, done):
        b.state, b.frame, b.pc, b.at = x.state, x.frame, x.pc, x.at


def _part(path, rows):
    """One part of a long recording, in a process of its own. rows: [(name, cells, values)]. -> ([(state, frame, pc, address)], what _scan says)"""
    bs = [Block(*r) for r in rows]
    res = _scan(path, bs, None, True, None, None)
    return [(b.state, b.frame, b.pc, b.at) for b in bs], res


def _in_parts(rzx, blocks, of, log):
    """scan() of a long recording over its parts. Every part is played with all the bytes changed; one that comes after some were written is played
    once more with the rest of them only, when that could matter. -> as scan(), or None: it can not be cut, or a part lost the recording"""
    from . import longrec
    say = log or (lambda s: None)
    with tempfile.TemporaryDirectory() as d:
        ps = longrec.parts(rzx, of, d)
        if not ps:
            return None
        say('wholescan: %d frames, played in %d parts side by side' % (of, len(ps)))
        every = [(b.name, tuple(b.cells), b.values) for b in blocks]
        got = longrec.side_by_side(_part, [(f, every) for *_, f in ps])
        done, wrote = {}, {}
        left = {c for b in blocks for c in b.cells}                 # still as the build left them, when the part begins
        for (at, _, f), (states, res) in zip(ps, got):
            rows = [(n, tuple(c for c in cells if c in left), v if v is None else bytes(x for x, c in zip(v, cells) if c in left))
                    if k not in done else (n, (), v) for k, (n, cells, v) in enumerate(every)]
            if not any(c for _, c, _ in rows):
                break
            if [r[1] for r in rows] != [r[1] for r in every] and any(s[0] == USED for s in states):
                states, res = _part(f, rows)
            if res['desync'] is not None:
                return None
            for k, s in enumerate(states):
                if s[0] == USED and rows[k][1]:
                    done[k] = (USED, s[1] + at) + tuple(s[2:])
            for c, n in res['wrote'].items():
                if c in left:
                    wrote.setdefault(c, n + at)
            left &= set(res['left'])
    for k, b in enumerate(blocks):
        ns = [wrote[c] for c in b.cells if c in wrote]
        b.state, b.frame, b.pc, b.at = done[k] if k in done else (WRITTEN, min(ns), None, None) if ns else (FREE, None, None, None)
    return {'frames': of, 'of': of, 'desync': None, 'same': None, 'parts': len(ps)}


def _scan(rzx, blocks, stop, first, log, of):
    """scan() played as it is. Its dict has also wrote {cell: first frame it changed in} and left: the cells that still differ at the end, all of
    them when that is not known."""
    from .simrun import rzx_frames
    say = log or (lambda s: None)
    cells = {c for b in blocks for c in b.cells}
    of = of or rzx_frames(rzx)[0]
    base = _play(rzx, _Run(cells, {}, None, first), stop)
    left = [b for b in blocks if b.cells]

    def puts(bs, k):
        out = {}
        for b in bs:
            for i, c in enumerate(b.cells):
                if b.values is not None:
                    out[c] = lambda v, x=b.values[i]: x
                else:
                    out[c] = (lambda v: v ^ 0xFF) if k == 0 else (lambda v: (v + 1) & 0xFF)
        return out

    def used(bs, k, stop):
        run = _play(rzx, _Run(cells, puts(bs, k), base, first), stop)
        return run.used, run

    def blame(bs, k, frame):
        """The blocks of bs that alone make a difference by that frame."""
        if len(bs) == 1:
            return bs
        half = len(bs) // 2
        out = []
        for part in (bs[:half], bs[half:]):
            if used(part, k, frame + 1)[0] is not None:
                out += blame(part, k, frame)
        return out or bs                                          # only together: all of them
    wrote, differ = dict(base.wrote), set()
    for k in range(2 if any(b.values is None for b in left) else 1):
        while left:
            frame, run = used(left, k, stop)
            if frame is None:
                for c, n in run.wrote.items():
                    wrote[c] = min(n, wrote.get(c, n))
                differ |= run.differ() if run.n == base.n else set(cells)
                break
            say('wholescan: frame %d: the game uses one of %s' % (frame, ', '.join(b.name for b in left)[:200]))
            for b in blame(left, k, frame):
                b.state, b.frame = USED, used([b], k, frame + 1)[0]
                b.frame = frame if b.frame is None else b.frame
                with contextlib.redirect_stderr(_Quiet(sys.stderr)):
                    who = _reader(rzx, b.cells, b.frame, {}, first)
                if who:
                    b.pc, b.at = who
                left.remove(b)
    for b in left:
        ns = [wrote[c] for c in b.cells if c in wrote]
        if ns:
            b.state, b.frame = WRITTEN, min(ns)
    lost = getattr(base, 'lost', None)
    return {'frames': min(base.n, of), 'of': of, 'desync': lost, 'same': None, 'parts': None, 'wrote': wrote, 'left': sorted(differ, key=str)}


def spans(texts, is128):
    """'0x5C00-0x5C7F' or 'bank3:0xC000-0xC0FF' -> [Block]"""
    out = []
    for t in texts:
        head, _, r = t.rpartition(':')
        lo, _, hi = r.partition('-')
        out.append(block(int(lo, 0), int(hi or lo, 0), is128, int(head[4:]) if head else None))
    return out


def row(b, rzx, res):
    """A block's result for a json file."""
    return {'what': b.name, 'recording': os.path.basename(rzx), 'state': b.state, 'frame': b.frame, 'pc': b.pc, 'frames': res['frames'], 'of': res['of']}


def said(res):
    """How much of the recording was looked at."""
    if res.get('same'):
        return 'all %d frames of the recording, the same machine from frame %d at the latest' % (res['of'], res['same'])
    return 'all %d frames of the recording' % res['of'] if res['frames'] >= res['of'] - 1 else 'the first %d of the recording\'s %d frames%s' % (
        res['frames'], res['of'], ' (the replay lost it there)' if res['desync'] else '')


def selfcheck():
    """Made-up recordings, both ways: a late read, a late run and a changed-in-place byte are found with their frame and PC, a byte written first is
    told from one never touched, two users are told apart, a build's own bytes count by their values, the 128K's banks by their
    place; the same with no C simulator. -> [problems]"""
    import skoolkit.rzxplay as rz
    from skoolkit.snapshot import write_snapshot
    from .rzx import write_rzx
    bad = []
    want = lambda ok, why: ok or bad.append('wholescan selfcheck: ' + why)            # noqa: E731
    # DI : LD HL,2500 : loop: INC DE : LD A,(0x9000) : LD (0x9001),A : DEC HL : LD A,H : OR L : JR NZ,loop : CALL 0x8100 : JR $-0
    code = [0xF3, 0x21, 0xC4, 0x09, 0x13, 0x3A, 0x00, 0x90, 0x32, 0x01, 0x90, 0x2B, 0x7C, 0xB5, 0x20, 0xF4, 0xCD, 0x00, 0x81, 0x18, 0xFE]
    # once, late: LD A,(0x9100) : LD (0x9002),A / LD (0x9200),A / LD HL,0x9300 : INC (HL) / CALL 0x9400 / LD HL,0x9700 : RLC (HL) / LD A,(0x9500) : XOR A : RET
    late = [0x3A, 0x00, 0x91, 0x32, 0x02, 0x90, 0x3E, 0x07, 0x32, 0x00, 0x92, 0x21, 0x00, 0x93, 0x34, 0xCD, 0x00, 0x94, 0x21, 0x00, 0x97, 0xCB, 0x06, 0x3A, 0x00, 0x95, 0xAF, 0xC9]
    with tempfile.TemporaryDirectory() as d:
        def recording(name, big, extra=()):
            m = [0] * 0x20000 if big else [0] * 0xC000
            at = lambda a: (5 if a < 0x8000 else 2) * 0x4000 + (a & 0x3FFF) if big else a - 0x4000            # noqa: E731
            for a, bs in ((0x8000, code), (0x8100, late), (0x9400, [0x04, 0xC9]), (0x9000, [5]), (0x9100, [9])) + tuple(extra):
                for i, v in enumerate(bs):
                    m[at(a + i)] = v
            z80, out = os.path.join(d, name + '.z80'), os.path.join(d, name + '.rzx')
            write_snapshot(z80, [m[k:k + 0x4000] for k in range(0, 0x20000, 0x4000)] if big else m, ['PC=32768', 'SP=32700'], ['iff=0'] + (['7ffd=16'] if big else []), '128K' if big else '48K')
            with open(z80, 'rb') as f:
                write_rzx(out, [(f.read(), [(2000, [])] * 14)])
            return out
        kept = rz.CSimulator
        small, large = recording('small', False), recording('large', True)
        try:
            for c in (kept, None):
                rz.CSimulator = c
                word = 'with' if c else 'without'
                bs = spans(['0x9100-0x9107', '0x9200-0x9203', '0x9300-0x9300', '0x9400-0x9401', '0x9600-0x96FF', '0x9001-0x9001', '0x9700-0x9700'], False)
                res = scan(small, bs)
                got = [(b.state, b.pc) for b in bs]
                want(res['frames'] == res['of'] == 14 and got == [(USED, 0x8100), (WRITTEN, None), (USED, 0x810E), (USED, 0x9400), (FREE, None), (WRITTEN, None), (USED, 0x8115)]
                     and len({b.frame for b in bs[:4]}) == 1 and bs[0].frame > 5 and bs[5].frame == 1, 'the blocks %s the C simulator: %s; %r' % (word, '; '.join(map(str, bs)), res))
                short = spans(['0x9100-0x9107'], False)
                res = scan(small, short, stop=5)
                want(short[0].state == FREE and res['frames'] < 8 and 'the first ' in said(res) and 'all 14' not in said(res), 'a scan cut short: %s %s' % (short[0], said(res)))
                own = [block(0x9100, 0x9101, False, values=v) for v in (bytes([9, 200]), bytes([8, 0]))]
                got = [scan(small, [b]) and b.state for b in own]
                want(got == [FREE, USED], 'a build\'s own values, equal where the game reads and not: %r' % got)
                big = spans(['0x9100-0x9107', '0x9600-0x9610', 'bank2:0xD100-0xD103', 'bank4:0xC000-0xC0FF'], True)
                scan(large, big)
                want([b.state for b in big] == [USED, FREE, USED, FREE] and big[0].pc == 0x8100, '128K %s the C simulator: %s' % (word, '; '.join(map(str, big))))
                cross = spans(['0x9100-0x9107', '0x9600-0x9610'], False)            # a 48K game recorded on a 128K
                scan(large, cross)
                want([b.state for b in cross] == [USED, FREE], 'a 48K address in a 128K recording: %s' % '; '.join(map(str, cross)))
        finally:
            rz.CSimulator = kept
    try:
        spans(['0xC000-0xC010'], True)
        want(False, 'a 128K address with no bank was taken')
    except ValueError:
        pass
    return bad


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('rzx', nargs='?')
    ap.add_argument('ranges', nargs='*', help='0xA-0xB; 128K from 0xC000: bankN:0xA-0xB')
    ap.add_argument('--stop', type=int, help='the first N frames only')
    ap.add_argument('--first', action='store_true', help='only up to the recording\'s second snapshot (a start-up tail)')
    ap.add_argument('--selfcheck', action='store_true')
    a = ap.parse_args(argv)
    if a.selfcheck:
        bad = selfcheck()
        print('\n'.join(bad + ['wholescan selfcheck: %s' % ('FAIL' if bad else 'PASS')]))
        return bool(bad)
    if not a.rzx or not a.ranges:
        ap.error('REC.rzx and at least one range are needed')
    try:
        bs = spans(a.ranges, any(':' in r for r in a.ranges))
    except ValueError as e:
        ap.error(str(e))
    res = scan(a.rzx, bs, a.stop, a.first, log=lambda s: print(s, file=sys.stderr))
    print('\n'.join([str(b) for b in bs] + ['(%s)' % said(res)]))
    return int(any(b.state == USED for b in bs))


if __name__ == '__main__':
    sys.exit(main())
