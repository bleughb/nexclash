"""Search recorder: the screen-text start (screentext.PromptRecorder), then exploration from saved states, written
as ONE linear recording from the snapshot. `python -m nexclash.search GAME.z80 -o OUT.rzx [options]`.

Progress is code: the RAM addresses (>= 0x4000) the CPU executes. The attribute room count stays as a second figure.
- search    a state is kept wherever new RAM code runs (>= MIN_NEW addresses) or a new room shows (play-area
            attributes, as recorder.find_room); each burst of inputs starts from a kept state picked by its gain
            and how often it was used (--no-frontier: every burst starts from the start state, as the old explore).
            Every kept state carries the inputs that lead to it; the recording is the path to the kept state whose
            path executed the most RAM code within --frames, extended with play to --frames, re-run from the
            snapshot and replayed (rzx.scan) before it is reported.
- edges     the inputs that move something are found (cells whose ink appears minus cells whose ink goes, compared
            with no input): each kept state then holds each direction in turn for 100-300 frames (--no-edges).
- attract   the same snapshot run with no input for as many frames: the recording's code and rooms beyond that run
            are the ones that need input (demo rooms are not counted as play).
- lives     candidate bytes (start 1-9, dropping by one at least twice but not as a timer, never above start+1) are
            reported; --hold-lives pokes the best one back during the SEARCH only (a trainer; logged, and a
            .trainer.txt note is written). The recording is always re-run from the unmodified snapshot without any
            poke, so it replays in any RZX player; the report says how much of the code survived without the hold.
- room var  bytes that change when the room changes and hardly otherwise are reported, never poked.
- stuck     when no state was kept in the second half of the budget, OUT.stuck.txt (screen text, start keys and
            inputs tried) with .stuck.scr and .stuck.png beside the recording: a person or a later tool can give
            --start / --script. No network or model is used.
- --attract N  records N frames with no input (labelled attract); --seeds 1,2,3 searches with each seed and keeps the
            recordings that add RAM code (OUT.rzx, OUT-seed2.rzx, ...: for `nexclash.py rzx merge`)."""
import os
import numpy as np
from .machine import Machine, parse_inputs
from .recorder import Recorder, parse_script, PLAY_ATTRS
from .screentext import PromptRecorder, read as read_text, ROM_FONT, CHARS

RAMLO = 0x4000
MIN_NEW = 10                    # new RAM code addresses that make a kept state
MAX_NODES = 400
SAMPLE = 25                     # frames between room samples on the written recording
MARKS = (250, 500, 1000, 2000, 3000, 4000, 5000, 6000, 8000, 10000, 15000, 20000)
_POP = np.array([bin(i).count('1') for i in range(256)], np.int32)
_CELL = np.array([[[((r & 0x18) << 8) | (ln << 8) | ((r & 7) << 5) | c for ln in range(8)] for c in range(32)]
                  for r in range(24)])
_ROWS, _COLS = np.mgrid[0:24, 0:32]


def ink(pixels):
    """Ink pixels per 8x8 cell of a 6144-byte bitmap -> 24x32 array."""
    return _POP[np.frombuffer(bytes(pixels), np.uint8)[_CELL]].sum(axis=2)


def ram_pcs(s):
    return {p for p in s if p >= RAMLO}


def _mask(base, pcs):
    m = base.copy() if base is not None else np.zeros(0x10000 - RAMLO, bool)
    if pcs:
        m[np.fromiter((p - RAMLO for p in pcs), np.int64, len(pcs))] = True
    return m


def room_index(rooms, attrs, threshold):
    """Index of the known room (attribute bytes) within threshold, appending a new one -> (index, new)."""
    a = np.frombuffer(bytes(attrs), np.uint8)
    limit = threshold * len(a)
    for i, r in enumerate(rooms):
        if np.count_nonzero(r != a) <= limit:
            return i, False
    rooms.append(a)
    return len(rooms) - 1, True


class Node:
    __slots__ = ('parent', 'steps', 'state', 'cov', 'frames', 'visits', 'gain', 'dirs', 'count')

    def __init__(self, parent, steps, state, cov, frames, gain=0):
        self.parent, self.steps, self.state, self.cov, self.frames = parent, steps, state, cov, frames
        self.visits, self.gain, self.dirs, self.count = 0, gain, set(), int(np.count_nonzero(cov))

    def path(self):
        chain, n = [], self
        while n:
            chain.append(n)
            n = n.parent
        return [s for nd in reversed(chain) for s in nd.steps]


class SearchRecorder(PromptRecorder):
    def __init__(self, z80, seed=1, inputs='auto', log=print, room_threshold=0.25, machine=Machine, use_prompts=True,
                 frontier=True, edges=True, hold_lives=False):
        super().__init__(z80, seed, inputs, log, room_threshold, machine)
        if not use_prompts:
            self.text_rounds = 0
        self.frontier, self.edges, self.hold_lives = frontier, edges, hold_lives
        self.steps = []                         # the inputs of self.first as (held, frames)
        self.dirs = {}                          # 'L' / 'R' / 'U' / 'D' -> the input that moves something that way
        self.lives = None                       # (address, value) held during the search

    def run(self, frames, held=frozenset(), rec=None):
        if rec is self.first and frames:
            self.steps.append((held, frames))
        Recorder.run(self, frames, held, rec)

    def _say(self, msg):
        if self.log:
            self.log(msg)

    def _ramv(self):
        m = self.m
        if getattr(m, 'is128', False):
            b = m.sim.memory.banks
            return np.frombuffer(bytes(b[5][0x1B00:]) + bytes(b[2]) + bytes(b[m.out7ffd & 7]), np.uint8)
        return np.frombuffer(self._view(0x5B00, 0x10000), np.uint8)

    # ----------------------------------------------------------------------------------------- edges
    def motion(self):
        """Which inputs move something, and which way: cells gaining ink minus cells losing it while the input is
        held (frames 8 to 24), cells that change with no input left out. -> {direction: input}"""
        g = self.m.save()

        def change(held):
            self.m.load(g)
            self.run(8, held)
            a = ink(self._attrs(0x4000, 0x5800))
            self.run(16, held)
            return ink(self._attrs(0x4000, 0x5800)) - a
        idle = change(frozenset())
        dirs = {}
        for k in self.atoms or []:
            d = change(frozenset([k]))
            d[idle != 0] = 0
            pos, neg = d > 0, d < 0
            if not pos.any() or not neg.any():
                continue
            wp, wn = d[pos], -d[neg]
            dy = np.average(_ROWS[pos], weights=wp) - np.average(_ROWS[neg], weights=wn)
            dx = np.average(_COLS[pos], weights=wp) - np.average(_COLS[neg], weights=wn)
            if max(abs(dx), abs(dy)) < 0.5:
                continue
            way = ('R' if dx > 0 else 'L') if abs(dx) >= abs(dy) else ('D' if dy > 0 else 'U')
            dirs.setdefault(way, k)
        self.m.load(g)
        self.dirs = dirs
        self.report['moves'] = ' '.join('%s=%s' % (w, dirs[w]) for w in 'LRUD' if w in dirs) or 'none seen'
        return dirs

    def _burst(self, node, atoms):
        if self.edges and self.dirs and self.rng.random() < 0.35:
            todo = [w for w in 'LRUD' if w in self.dirs and w not in node.dirs] or [w for w in 'LRUD' if w in self.dirs]
            w = todo[0]
            node.dirs.add(w)
            return [(frozenset([self.dirs[w]]), self.rng.randint(100, 300))]
        plan, prev = [], None
        for _ in range(self.rng.randint(6, 12)):
            held, n = self.action(atoms, prev)
            prev = held
            plan.append((held, n))
        return plan

    # ----------------------------------------------------------------------------------------- search
    def _pick(self, archive, limit):
        live = [n for n in archive if n.frames < limit] or archive[:1]
        w = [(1 + min(n.gain, 400)) ** 0.5 / (1 + n.visits) for n in live]
        return self.rng.choices(live, w)[0]

    def search(self, budget, limit, start_cov):
        """Explore for `budget` frames from kept states; -> the best kept state (most RAM code on its path)."""
        m = self.m
        atoms = self.atoms or ['SPACE']
        self.seen = ram_pcs(start_cov)
        root = Node(None, list(self.steps), m.save(), _mask(None, self.seen), sum(n for _, n in self.steps))
        archive, best = [root], root
        rooms = []
        room_index(rooms, self.room(), self.room_threshold)
        root_ram = self._ramv().copy()
        size = len(root_ram)
        dec, bad, rc, nc = (np.zeros(size, np.int32) for _ in range(4))
        at_room = []
        explored, last_gain, room_changes, actions = 0, 0, 0, 0
        while explored < budget:
            node = self._pick(archive, limit) if self.frontier else root
            node.visits += 1
            m.load(node.state)
            base, steps, extra = node, [], set()
            prev_ram = self._ramv().copy()
            prev_room, _ = room_index(rooms, self.room(), self.room_threshold)
            m.cov = set()
            for held, n in self._burst(node, atoms):
                self.run(n, held)
                explored += n
                steps.append((held, n))
                c = ram_pcs(m.cov)
                m.cov = set()
                extra |= c
                new = c - self.seen
                self.seen |= new
                j, new_room = room_index(rooms, self.room(), self.room_threshold)
                if self.lives:
                    a, v = self.lives
                    try:
                        if m.sim.memory[a] < v:
                            m.sim.memory[a] = v
                    except (IndexError, TypeError):
                        self.lives = None
                cur = self._ramv()
                changed = cur != prev_ram
                if j != prev_room:
                    rc += changed
                    room_changes += 1
                    if len(at_room) < 200:
                        at_room.append(cur.copy())
                else:
                    nc += changed
                one_less = (cur.astype(np.int16) == prev_ram.astype(np.int16) - 1) & (prev_ram >= 1) & (prev_ram <= 9)
                dec += one_less
                bad += (cur.astype(np.int16) > root_ram.astype(np.int16) + 1) | (cur > 9)    # above start + 1 life
                actions += 1
                prev_ram, prev_room = cur.copy(), j
                if len(new) >= MIN_NEW or new_room:
                    frames = base.frames + sum(k for _, k in steps)
                    child = Node(base, steps, m.save(), _mask(base.cov, extra), frames, len(new) + 50 * new_room)
                    archive.append(child)
                    last_gain = explored
                    if frames <= limit and child.count > best.count:
                        best = child
                    base, steps, extra = child, [], set()
                    if len(archive) > MAX_NODES:
                        drop = min((n for n in archive[1:] if n is not best),
                                   key=lambda n: (1 + min(n.gain, 400)) ** 0.5 / (1 + n.visits))
                        archive.remove(drop)
            if self.hold_lives and not self.lives and explored >= budget // 4:
                cand = self._lives(dec, bad, root_ram, actions)
                if cand:
                    a = 0x5B00 + cand[0][0] if not getattr(m, 'is128', False) else None
                    if a is not None:
                        self.lives = (a, int(root_ram[cand[0][0]]))
                        self._say('TRAINER: lives held at 0x%04X = %d during the search only (the recording is re-run '
                                  'without it)' % self.lives)
        self.report.update(search_states=len(archive), explored_frames=explored, last_gain_at=last_gain,
                           room_changes=room_changes)
        self.stalled = last_gain < budget // 2
        lc = self._lives(dec, bad, root_ram, actions)
        self.report['lives_candidates'] = ' '.join('0x%04X=%d (-1 x%d)' % (self._addr(i), v, n) for i, v, n in lc[:3]) \
            or 'none'
        self.report['room_var_candidates'] = self._room_var(rc, nc, at_room) or 'none'
        return best

    def _addr(self, i):
        if getattr(self.m, 'is128', False):
            return (0x5B00 + i) if i < 0x2500 else (0x8000 + i - 0x2500) if i < 0x6500 else (0xC000 + i - 0x6500)
        return 0x5B00 + i

    def _lives(self, dec, bad, root_ram, actions):
        """Bytes starting at 1-9 that drop by one at least twice, in at most a fifth of the actions (not a timer),
        and never above their start value + 1 (an extra life) or 9."""
        idx = np.nonzero((dec >= 2) & (dec * 5 <= actions) & (bad == 0) & (root_ram >= 1) & (root_ram <= 9))[0]
        return sorted(((int(i), int(root_ram[i]), int(dec[i])) for i in idx), key=lambda t: -t[2])

    def _room_var(self, rc, nc, at_room):
        idx = np.nonzero((rc >= 3) & (nc * 10 <= rc))[0]
        out, self.room_vars = [], []
        for i in sorted(idx, key=lambda i: -rc[i])[:20]:
            vals = sorted({int(a[i]) for a in at_room})
            if len(vals) >= 3:
                self.room_vars.append((self._addr(int(i)), vals))
                out.append('0x%04X (at %d room changes, %d other, %d values)' % (self._addr(int(i)), rc[i], nc[i],
                                                                               len(vals)))
        return '; '.join(out[:5])

    # ----------------------------------------------------------------------------------------- forced rooms
    def _sane(self, before, pcs, last):
        """A forced state still runs the game: no reset, RAM code mostly known, not stopped, the play area redrawn."""
        if 0 in pcs or 0x11CB in pcs:
            return 'reset'
        ram = ram_pcs(pcs)
        if not ram:
            return 'no RAM code ran'
        if len(ram - self.seen) > 2000:
            return 'ran %d unknown RAM addresses' % len(ram - self.seen)
        if len(last) <= 3:
            return 'stopped (%d addresses in the last frame)' % len(last)
        after = np.frombuffer(bytes(self.room()), np.uint8)
        if not np.count_nonzero(after != np.frombuffer(bytes(before), np.uint8)):
            return 'play area not redrawn'
        return None

    def force_rooms(self, best, out_rzx, frames, machine, threshold, known):
        """--force-room: the best room-variable candidate set to each other value it took (up to 6) at the best kept
        state; a value whose state stays sane is recorded from that FORCED state (its own snapshot, embedded in
        OUT-forced-ADDR-VAL.rzx) with play for `frames`. -> [(path, report line, new RAM code)]"""
        from .rzx import write_rzx
        m, out = self.m, []
        stem, ext = os.path.splitext(out_rzx)
        for a, vals in getattr(self, 'room_vars', [])[:1]:
            if getattr(m, 'is128', False) and a >= 0xC000:
                continue
            m.load(best.state)
            orig = m.sim.memory[a]
            for v in [x for x in vals if x != orig][:6]:
                m.load(best.state)
                m.sim.memory[a] = v
                zb = m.z80_bytes()
                before = self.room()
                m.cov = set()
                self.run(149)
                pcs = set(m.cov)
                m.cov = set()
                self.run(1)
                last = set(m.cov)
                why = self._sane(before, pcs | last, last)
                if why:
                    self._say('forced room 0x%04X=%d: refused (%s)' % (a, v, why))
                    continue
                tmp = '%s-forced-%04X-%d.z80' % (stem, a, v)
                open(tmp, 'wb').write(zb)
                path, prev, total = [], None, 0
                while total < frames:
                    held, n = self.action(self.atoms or ['SPACE'], prev)
                    prev, n = held, min(n, frames - total)
                    path.append((held, n))
                    total += n
                z, fr, seen, _ = run_path(tmp, path, machine, threshold)
                os.remove(tmp)
                o = '%s-forced-%04X-%d%s' % (stem, a, v, ext)
                write_rzx(o, [(z, fr)])
                n, err = replays(o)
                line = ('FORCED STATE, may not be reachable in normal play: 0x%04X set to %d (was %d) at frame %d of '
                        'the search path; %d frames, %d new RAM code, replay %s' % (
                            a, v, orig, best.frames, len(fr), len(seen - known), 'ok' if not err else err))
                self._say(line)
                open(os.path.splitext(o)[0] + '.forced.txt', 'w').write(
                    line + '\nThe recording starts from its own snapshot (the forced state, embedded in the .rzx).\n')
                out.append((o, line, seen - known))
        return out

    def extend(self, best, frames):
        path = best.path()
        total = sum(n for _, n in path)
        prev = None
        atoms = self.atoms or ['SPACE']
        while total < frames:
            held, n = self.action(atoms, prev)
            prev = held
            n = min(n, frames - total)
            path.append((held, n))
            total += n
        return path

    def stuck_files(self, out_rzx, best):
        """OUT.stuck.txt / .scr / .png: the screen at the best kept state and what was tried."""
        self.m.load(best.state)
        scr = self._attrs(0x4000, 0x5B00)
        stem = os.path.splitext(out_rzx)[0]
        rom = self._view(ROM_FONT, 0x4000)
        ram = self._view(0x5B00, 0x10000)
        rd = read_text(scr, rom, ram, 0x5B00, ram[CHARS - 0x5B00] | ram[CHARS - 0x5B00 + 1] << 8)
        r = self.report
        lines = ['the search stalled: no new code after frame %s of %s explored' % (r.get('last_gain_at'),
                                                                                    r.get('explored_frames')),
                 'start keys: %s' % r.get('start'), 'start prompts: %s' % r.get('prompts', '-'),
                 'inputs: %s' % r.get('inputs'), 'moves: %s' % r.get('moves', '-'),
                 'screen text at the best state (frame %d):' % best.frames]
        lines += ['  ' + t for t in (rd.lines if rd else [])] or ['  (none read)']
        lines += ['screen: %s.stuck.scr / .png' % os.path.basename(stem),
                  'give the keys that get further with --start "KEY 5, wait 50, ..." or --script FILE']
        open(stem + '.stuck.txt', 'w', encoding='utf-8').write('\n'.join(lines) + '\n')
        open(stem + '.stuck.scr', 'wb').write(bytes(scr))
        scr_png(scr, stem + '.stuck.png')


def scr_png(scr, path, scale=2):
    """A 6912-byte screen as a PNG (flash ignored)."""
    from PIL import Image
    pal = [(0, 0, 0), (0, 0, 0xD7), (0xD7, 0, 0), (0xD7, 0, 0xD7), (0, 0xD7, 0), (0, 0xD7, 0xD7), (0xD7, 0xD7, 0),
           (0xD7, 0xD7, 0xD7), (0, 0, 0), (0, 0, 0xFF), (0xFF, 0, 0), (0xFF, 0, 0xFF), (0, 0xFF, 0), (0, 0xFF, 0xFF),
           (0xFF, 0xFF, 0), (0xFF, 0xFF, 0xFF)]
    img = Image.new('RGB', (256, 192))
    px = img.load()
    for y in range(192):
        row = ((y & 0xC0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2)
        for cx in range(32):
            b, a = scr[row + cx], scr[6144 + (y >> 3) * 32 + cx]
            br = 8 if a & 0x40 else 0
            fg, bg = pal[(a & 7) + br], pal[((a >> 3) & 7) + br]
            for bit in range(8):
                px[cx * 8 + bit, y] = fg if b & (0x80 >> bit) else bg
    img.resize((256 * scale, 192 * scale), Image.NEAREST).save(path)


def parse_pokes(items):
    """['[BANK:]ADDR,VAL[,ORIGINAL]', ...] (decimal or 0x hex; '#' comments) -> [(bank, addr, val, original)]."""
    out = []
    for it in items:
        it = it.split('#')[0].strip()
        if not it:
            continue
        bank = None
        if ':' in it:
            b, it = it.split(':', 1)
            bank = int(b, 0)
        f = [int(x, 0) for x in it.replace(' ', '').split(',')]
        if len(f) not in (2, 3) or not 0x4000 <= f[0] <= 0xFFFF or not all(0 <= x <= 255 for x in f[1:]) or \
                (bank is not None and not 0 <= bank <= 7):
            raise ValueError('poke %r: want [BANK:]ADDR,VALUE[,ORIGINAL] (ADDR 0x4000-0xFFFF, bytes 0-255)' % it)
        out.append((bank, f[0], f[1], f[2] if len(f) == 3 else None))
    return out


def poke_snapshot(z80, pokes, out_rzx, machine=Machine, log=print):
    """Apply pokes to the start state -> path of the poked snapshot written beside the output (OUT.poked.z80) and
    a note (OUT.pokes.txt). A poke whose ORIGINAL does not match is refused. The recordings made from it embed the
    poked snapshot, so they replay as they are."""
    from .machine import Refused
    m = machine(z80)
    lines = []
    for bank, a, v, org in pokes:
        if bank is not None:
            if not getattr(m, 'is128', False):
                raise Refused('poke %d:0x%04X: a bank for a 48K snapshot' % (bank, a))
            mem, i = m.sim.memory.banks[bank], a & 0x3FFF
        else:
            mem, i = m.sim.memory, a
        if org is not None and mem[i] != org:
            raise Refused('poke %s0x%04X: holds %d, not the expected %d: refused' % (
                '' if bank is None else '%d:' % bank, a, mem[i], org))
        lines.append('%s0x%04X: %d -> %d' % ('' if bank is None else 'bank %d ' % bank, a, mem[i], v))
        mem[i] = v
    stem = os.path.splitext(out_rzx)[0]
    out = stem + '.poked.z80'
    open(out, 'wb').write(m.z80_bytes())
    open(stem + '.pokes.txt', 'w').write(
        'Pokes applied to the start state before recording (%s):\n%s\nThe recording embeds the poked snapshot '
        '(also written as %s): it replays as is.\n' % (os.path.basename(z80), '\n'.join('  ' + x for x in lines),
                                                        os.path.basename(out)))
    if log:
        log('POKES (start state): ' + '; '.join(lines))
    return out, lines


def run_path(z80, path, machine=Machine, threshold=0.25, check=None):
    """Run `path` [(held, frames)] from the snapshot, recording every frame. check: (frame, state) compared with
    the machine's state there. -> (z80 bytes, frames, RAM code set, stats)."""
    m = machine(z80)
    z = m.z80_bytes()
    frames, seen, growth, newf, rooms, same = [], set(), [], 0, [], None
    for held, n in path:
        for _ in range(n):
            m.cov = set()
            frames.append(m.frame(held))
            new = ram_pcs(m.cov) - seen
            if new:
                newf += 1
                seen |= new
            k = len(frames)
            if k % SAMPLE == 0:
                room_index(rooms, m.display_view(PLAY_ATTRS.start, PLAY_ATTRS.stop), threshold)
            if k in MARKS:
                growth.append((k, len(seen)))
            if check and k == check[0]:
                st = m.save()
                same = st[0] == check[1][0] and list(st[1]) == list(check[1][1])
    if not growth or growth[-1][0] != len(frames):
        growth.append((len(frames), len(seen)))
    return z, frames, seen, dict(new_code_frames=newf, growth=growth, rooms=rooms, same=same)


def attract_run(z80, frames, machine=Machine, threshold=0.25):
    """The snapshot with no input: -> (RAM code set, room attribute list)."""
    _, _, seen, st = run_path(z80, [(frozenset(), frames)], machine, threshold)
    return seen, st['rooms']


def replays(path):
    """rzx.scan of a written recording -> (frames, None) or (frames so far, desync message)."""
    from .rzx import scan
    try:
        return scan(path, lambda f, m: None), None
    except Exception as e:                       # noqa: BLE001 - a desync is the result reported
        return None, str(e)[:200]


def _finish(r, z80, out_rzx, path, check, machine, threshold):
    """Re-run, write, replay and measure the recording of `path`."""
    from .rzx import write_rzx
    z, frames, seen, st = run_path(z80, path, machine, threshold, check)
    write_rzx(out_rzx, [(z, frames)])
    n, err = replays(out_rzx)
    att, att_rooms = attract_run(z80, len(frames), machine, threshold)
    play_rooms = [a for a in st['rooms'] if all(np.count_nonzero(a != b) > threshold * len(a) for b in att_rooms)]
    r.report.update(rooms=len(st['rooms']), rooms_beyond_attract=len(play_rooms), ram_code=len(seen),
                    ram_code_attract=len(att), ram_code_beyond_attract=len(seen - att),
                    new_code_frames=st['new_code_frames'],
                    growth=' '.join('%d:%d' % g for g in st['growth']), frames=len(frames), rzx=out_rzx,
                    segments=1, replay='ok' if n == len(frames) and not err else 'DESYNC %s' % (err or n))
    if check:
        r.report['search_state_reproduced'] = st['same']
    return seen


def record(z80, out_rzx, start=None, script=None, inputs='auto', frames=6000, budget=20000, seed=1, keys=None,
           log=print, room_threshold=0.25, use_prompts=True, frontier=True, edges=True, hold_lives=False, stuck=True,
           machine=Machine, pokes=None, force_room=False, code_out=None):
    """One search recording (see the module docstring) -> report dict. pokes: parse_pokes() list, applied to the
    start state first (poke_snapshot); force_room: also record from forced room-variable states (labelled)."""
    poked = None
    if pokes:
        z80, poked = poke_snapshot(z80, pokes, out_rzx, machine, log)
    if script:
        from .screentext import record as text_record
        return text_record(z80, out_rzx, start, script, inputs, frames, budget, seed, keys, log, room_threshold)
    r = SearchRecorder(z80, seed, inputs, log, room_threshold, machine, use_prompts, frontier, edges, hold_lives)
    r.m.cov = r.cov
    r.run(20, frozenset(), r.first)
    if start:
        r.play(parse_script(start))
        r.report['start'] = start
    else:
        r.auto_start()
    r.run(50, frozenset(), r.first)
    start_cov = set(r.cov)
    if keys:
        r.atoms = list(keys)
        r.report['inputs'] = ' '.join(r.atoms) + ' (given)'
    else:
        r.learn_inputs()
    if edges:
        r.motion()
    if r.texts:
        r.report['screen_text'] = r.texts[0][0]
        r.report['text_fonts'] = ' '.join(sorted({f for _, fs in r.texts for f in fs}))
    best = r.search(budget, frames, start_cov)
    path = r.extend(best, frames)
    if r.lives:
        r.report['trainer'] = 'lives 0x%04X held at %d during the search; recording re-run without it' % r.lives
        open(os.path.splitext(out_rzx)[0] + '.trainer.txt', 'w').write(
            'Search trainer: byte 0x%04X held at %d (lives) while exploring only.\n'
            'The recording itself was re-run from the unmodified snapshot with no poke: it replays as is,\n'
            'but play after the first life lost may differ from what the search saw.\n' % r.lives)
    if poked:
        r.report['pokes'] = '; '.join(poked)
    seen = _finish(r, z80, out_rzx, path, None if r.lives else (best.frames, best.state), machine, room_threshold)
    if code_out is not None:
        code_out.append(seen)
    if force_room:
        f = r.force_rooms(best, out_rzx, frames // 4, machine, room_threshold, seen)
        r.report['forced'] = ' | '.join(line for _, line, _ in f) or 'none sane'
        r.report['forced_new_code'] = len(set().union(*[c for _, _, c in f])) if f else 0
    r.report['best_state_frame'] = best.frames
    r.report['best_state_code'] = best.count
    if stuck and r.stalled:
        r.stuck_files(out_rzx, best)
        r.report['stuck'] = os.path.splitext(out_rzx)[0] + '.stuck.txt'
    return r.report


def record_attract(z80, out_rzx, frames, machine=Machine, room_threshold=0.25):
    """`frames` frames with no input from the snapshot, labelled attract."""
    r = Recorder(z80, log=None, machine=machine)
    r.report['mode'] = 'attract (no input)'
    _finish(r, z80, out_rzx, [(frozenset(), frames)], None, machine, room_threshold)
    return r.report


def record_seeds(z80, out_rzx, seeds, log=print, **k):
    """A search per seed; the recordings that add RAM code are kept (OUT.rzx, OUT-seedN.rzx). -> report."""
    stem, ext = os.path.splitext(out_rzx)
    union, kept, reps = set(), [], []
    for i, s in enumerate(seeds):
        out = out_rzx if i == 0 else '%s-seed%d%s' % (stem, s, ext)
        got = []
        rep = record(z80, out, seed=s, log=log, code_out=got, **k)
        code = got[0] if got else set()
        add = len(code - union)
        if i == 0 or add >= 20:
            union |= code
            kept.append(out)
        else:
            os.remove(out)
        rep['adds_code'] = add
        reps.append(rep)
    first = reps[0]
    first.update(seeds_kept=' '.join(os.path.basename(p) for p in kept), ram_code_combined=len(union))
    return first


def main(argv=None):
    """python -m nexclash.search GAME.z80 [-o OUT.rzx] [options]: a search recording (see the module docstring)."""
    import argparse
    ap = argparse.ArgumentParser(prog='python -m nexclash.search', description=main.__doc__)
    ap.add_argument('z80'); ap.add_argument('-o', '--output')
    ap.add_argument('--start'); ap.add_argument('--script'); ap.add_argument('--keys')
    ap.add_argument('--input', default='auto', choices=['auto', 'keyboard', 'kempston'])
    ap.add_argument('--frames', type=int, default=6000, help='length of the recording (default 6000)')
    ap.add_argument('--budget', type=int, default=20000, help='frames explored (default 20000)')
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--seeds', help='comma-separated seeds: keep each recording that adds code')
    ap.add_argument('--room-threshold', type=float, default=0.25)
    ap.add_argument('--attract', type=int, default=0, help='record N frames with no input instead')
    ap.add_argument('--no-prompts', action='store_true'); ap.add_argument('--no-frontier', action='store_true')
    ap.add_argument('--no-edges', action='store_true'); ap.add_argument('--no-stuck', action='store_true')
    ap.add_argument('--hold-lives', action='store_true', help='trainer while searching only (logged; off by default)')
    ap.add_argument('--force-room', action='store_true',
                    help='also record from forced room-variable states (labelled: may not be reachable in play)')
    ap.add_argument('--poke', action='append', default=[], help='[BANK:]ADDR,VALUE[,ORIGINAL] on the start state')
    ap.add_argument('--pokes', help='file of pokes, one per line as --poke')
    a = ap.parse_args(argv)
    from .screentext import run_cli
    run_cli(lambda: _main(a), a.z80)


def _main(a):
    from .machine import FAST
    out = a.output or os.path.splitext(a.z80)[0] + '_search.rzx'
    pokes = parse_pokes(a.poke + (open(a.pokes).read().splitlines() if a.pokes else []))
    if a.attract:
        z80 = poke_snapshot(a.z80, pokes, out)[0] if pokes else a.z80
        rep = record_attract(z80, out, a.attract, room_threshold=a.room_threshold)
        if pokes:
            rep['pokes'] = 'see %s' % (os.path.splitext(out)[0] + '.pokes.txt')
        print(rep)
        return
    keys = [k for s in a.keys.split(',') for k in parse_inputs(s)] if a.keys else None
    script = open(a.script).read() if a.script else None
    k = dict(start=a.start, script=script, inputs=a.input, frames=a.frames,
             budget=a.budget if FAST else min(a.budget, 8000), keys=keys, room_threshold=a.room_threshold,
             use_prompts=not a.no_prompts, frontier=not a.no_frontier, edges=not a.no_edges, hold_lives=a.hold_lives,
             stuck=not a.no_stuck, pokes=pokes, force_room=a.force_room)
    if a.seeds:
        print(record_seeds(a.z80, out, [int(s) for s in a.seeds.split(',')], **k))
    else:
        print(record(a.z80, out, seed=a.seed, **k))


# ------------------------------------------------------------------------------------------- self-check

GAME = '''
        DI
        LD SP,65000
        LD A,15
        LD (36864),A
        LD A,3
        LD (36866),A
        XOR A
        LD (36865),A
        CALL paint
loop:   LD A,223
        IN A,(254)
        LD B,A
        LD HL,36864
        BIT 0,B
        JR NZ,nop
        INC (HL)
nop:    BIT 1,B
        JR NZ,noo
        DEC (HL)
noo:    LD A,(HL)
        CP 30
        JR C,left
        LD (HL),1
        LD HL,36865
        INC (HL)
        CALL paint
        CALL stage
        JR drawn
left:   OR A
        JR NZ,drawn
        LD (HL),15
        LD HL,36866
        DEC (HL)
        JR NZ,alive
        LD (HL),3
        XOR A
        LD (36865),A
alive:  NOP
drawn:  CALL paint
        CALL draw
        LD BC,7700
dly:    DEC BC
        LD A,B
        OR C
        JR NZ,dly
        JR loop
paint:  LD A,(36865)
        AND 7
        RLCA
        RLCA
        RLCA
        OR 7
        LD HL,22528
        LD DE,22529
        LD BC,767
        LD (HL),A
        LDIR
        RET
stage:  LD A,(36865)
        AND 7
        RLCA
        RLCA
        RLCA
        RLCA
        RLCA
        LD L,A
        LD H,160
        JP (HL)
draw:   LD HL,18432
        LD C,8
dl:     PUSH HL
        LD B,32
cl:     LD (HL),0
        INC L
        DJNZ cl
        POP HL
        LD A,(36864)
        LD E,A
        LD D,0
        PUSH HL
        ADD HL,DE
        LD (HL),255
        POP HL
        INC H
        DEC C
        JR NZ,dl
        RET
'''


def _assemble(src, org):
    """Two-pass assembly of `src` (labels as 'name:') with SkoolKit's assembler."""
    from skoolkit.z80 import Assembler
    asm, lines = Assembler(), []
    for ln in src.strip().splitlines():
        lab, _, ins = ln.strip().rpartition(':') if ':' in ln else ('', '', ln.strip())
        lines.append((lab.strip(), ins.strip()))
    labels = {lab: org for lab, _ in lines if lab}
    for _ in range(2):
        out, addr = bytearray(), org
        for lab, ins in lines:
            if lab:
                labels[lab] = addr
            text = ins
            for k in sorted(labels, key=len, reverse=True):
                text = __import__('re').sub(r'\b%s\b' % k, str(labels[k]), text)
            code = asm.assemble(text, addr)
            if not code:
                raise ValueError('cannot assemble %r' % ins)
            out += bytes(code)
            addr += len(code)
    return bytes(out)


def selfcheck():
    """A made-up 48K game (no game or ROM bytes): P walks right, O left; walking off the right edge is a new room
    (all attributes repainted, new code run per room: 0x9001 counts rooms), walking off the left edge loses a life
    (0x9002 from 3). -> failures
    - the search reaches 4+ rooms in 2500 frames and writes ONE segment that replays, the search's state reproduced;
    - P moves right and O left; 0x9002 is a lives candidate and 0x9001 a room-variable candidate;
    - --no-frontier / --no-edges still record; --hold-lives writes the trainer note; --force-room records a labelled
      forced state that replays; pokes apply (an ORIGINAL that differs is refused) and the recording embeds them;
    - --attract records N frames with no input; a snapshot that never responds writes the stuck files."""
    import tempfile, shutil
    from skoolkit.snapshot import write_snapshot
    from .machine import Refused
    from .rzx import read_segments
    bad = []
    t = tempfile.mkdtemp(prefix='nexclash_search_')
    try:
        mem = [0] * 49152
        code = _assemble(GAME, 0x8000)
        mem[0x4000:0x4000 + len(code)] = list(code)
        for i in range(0xA000, 0xA100):
            mem[i - 0x4000] = 0xC9 if i % 32 == 31 else 0
        z = os.path.join(t, 'game.z80')
        write_snapshot(z, mem, ('pc=32768', 'sp=65000'), (), '48K')
        o = os.path.join(t, 'a.rzx')
        rep = record(z, o, frames=2500, budget=2500, log=None)
        if rep.get('rooms', 0) < 4 or rep.get('replay') != 'ok' or len(read_segments(o)) != 1 or \
                rep.get('frames') != 2500 or not rep.get('search_state_reproduced'):
            bad.append('search: %s' % {k: rep.get(k) for k in ('rooms', 'replay', 'frames', 'search_state_reproduced')})
        if rep.get('moves') != 'L=O R=P':
            bad.append('moves %r, want L=O R=P' % rep.get('moves'))
        if '0x9002=3' not in rep.get('lives_candidates', ''):
            bad.append('lives candidates %r' % rep.get('lives_candidates'))
        if not rep.get('room_var_candidates', '').startswith('0x9001'):
            bad.append('room variable candidates %r' % rep.get('room_var_candidates'))
        for flag in ('frontier', 'edges'):
            r2 = record(z, os.path.join(t, flag + '.rzx'), frames=1000, budget=1000, log=None, **{flag: False})
            if r2.get('replay') != 'ok':
                bad.append('--no-%s: %s' % (flag, r2.get('replay')))
        r3 = record(z, os.path.join(t, 'h.rzx'), frames=1500, budget=2000, log=None, hold_lives=True, force_room=True)
        if not os.path.exists(os.path.join(t, 'h.trainer.txt')) or '0x9002' not in r3.get('trainer', ''):
            bad.append('hold lives: %r' % r3.get('trainer'))
        forced = [f for f in os.listdir(t) if f.startswith('h-forced-') and f.endswith('.rzx')]
        if not forced or 'FORCED STATE' not in r3.get('forced', '') or 'replay ok' not in r3.get('forced', ''):
            bad.append('force room: %r %r' % (forced, r3.get('forced')))
        r4 = record(z, os.path.join(t, 'p.rzx'), frames=300, budget=300, log=None,
                    pokes=parse_pokes(['0x9002,9,0', '36865,2']))
        seg = read_segments(os.path.join(t, 'p.rzx'))[0][0]
        emb = list(seg.ram()[0x9001 - 0x4000:0x9003 - 0x4000])
        if emb != [2, 9] or 'pokes' not in r4 or not os.path.exists(os.path.join(t, 'p.pokes.txt')):
            bad.append('pokes: embedded %r, report %r' % (emb, r4.get('pokes')))
        try:
            record(z, os.path.join(t, 'q.rzx'), frames=100, budget=100, log=None, pokes=parse_pokes(['0x9002,9,7']))
            bad.append('a poke with the wrong original was applied')
        except Refused:
            pass
        r5 = record_attract(z, os.path.join(t, 'att.rzx'), 300)
        if r5.get('frames') != 300 or r5.get('replay') != 'ok' or 'attract' not in r5.get('mode', ''):
            bad.append('attract: %r' % r5)
        mem2 = [0] * 49152
        mem2[0x4000:0x4002] = [0x18, 0xFE]                    # JR $
        z2 = os.path.join(t, 'still.z80')
        write_snapshot(z2, mem2, ('pc=32768', 'sp=65000'), (), '48K')
        r6 = record(z2, os.path.join(t, 's.rzx'), frames=300, budget=600, log=None)
        if not all(os.path.exists(os.path.join(t, 's.stuck.' + e)) for e in ('txt', 'scr', 'png')) or \
                r6.get('replay') != 'ok':
            bad.append('stuck files / replay: %r' % r6.get('replay'))
    finally:
        shutil.rmtree(t, ignore_errors=True)
    return bad


if __name__ == '__main__':
    main()
