"""Discovery: a machine recording from a snapshot alone, and a search aimed at the CALL sites a survey found unreached.
Stage A0 (tools/runner.py) runs it; `record` and `auto` do not (their recordings stay as they were).

python -m nexclash.discover record GAME.z80 -o OUT.rzx [--minutes M] [--budget N] [--frames N] [--seed S]
    The search recorder (nexclash/search.py) with screen reading (nexclash/screenread.py): at each kept state the
    screen is read with the game's own font and a prompt is answered (one key, never a quit / erase / reset word)
    before movement; a static screen nothing reads gets the LADDER keys one at a time, each kept only when the screen
    changed. Bounded by --budget frames explored and --minutes of wall time. Writes OUT.rzx (one segment from the
    snapshot), OUT.record.json (played_by machine), OUT.discover.json (what was pressed and read: start keys, inputs,
    ports_read, input_types, key_effects: how the screen ink moved while each responding key was held; read by
    nexclash/controls.py) and, when the
    search stalled, OUT.stuck.txt with the decoded screen text.
    Start keys: --start-key "S" (or "S then ENTER", chords such as "CS+0") is pressed first, before the machine's own
    start rounds; "wait N" among them is N frames of no input (a BASIC screen reads keys late). A key that pauses the game
    is found and left out; the report's `warnings` say a still screen or no machine code. Without it the start-key sweep runs: each fixed start key that starts something is pressed first in a
    short run, and a key that reaches routines the first pick did not, and more distinct routines in all, replaces it (a
    start key may pick a mode: pictures off, a demo). The report says `start_key`, `start_key_how` and `start_sweep`.
    --keys "typed" is letters, SPACE and ENTER (a game played by typing words).
python -m nexclash.discover aim GAME.z80 --survey DIR [--rzx R ...] -o OUT.rzx [--minutes M]
    Reads DIR/survey.json: the CALL sites to plot routines that ran nowhere in the surveyed frames (not_reached).
    None: says so and stops (exit 0). Else searches for input that executes those addresses: the machine notes when
    a target PC runs; a kept state's pick weight grows with the new code it ran near an unreached target. Starts:
    the snapshot, and for each --rzx the states (frames of the surveyed part) where code near a target last ran, and
    its last surveyed frame (--start-key, or --start-from REPORT: the record report's start key, pressed first from the
    snapshot). Writes OUT.rzx (one segment per state that reached targets, each from its start state),
    OUT.record.json (played_by machine), OUT.json: per site REACHED (segment, frame, checked by replaying OUT.rzx)
    or NOT REACHED (frames explored, starts, nearest code run, prompts answered). When a site was reached the survey
    is run again into DIR with the --rzx recordings plus OUT.rzx; survey.md then ends with a Discovery section that
    names what the machine found (a machine recording is evidence graded below a person's: records.py).
Progress lines `discover: N of M frames ...` go to stdout. Exit 0 done (also when nothing was reached: OUT.json
says what was tried), 1 refused.
selfcheck(): a made-up 48K game (search.GAME): a far room's code reached on purpose, an address that never runs
reported NOT REACHED with what was tried, the written recording replayed to prove REACHED; a made-up prompt read."""
import json
import os
import re
import sys
import time
import numpy as np
from .machine import Machine, parse_inputs, KEYPOS, KEMPSTON, ROWS
from .search import (SearchRecorder, Node, ram_pcs, _mask, room_index, MIN_NEW, run_path, replays, write_record_json,
                     clear_side_files, scr_png, RAMLO)
from .screenread import Reader, follow, changed, LADDER
from . import screentext as ST

NEAR = 256                      # bytes: code run this close to an unreached target raises a kept state's weight
MAX_KEPT = 400
SAMPLES = 3                     # human-recording start states per target group
BACK = (25, 300, 1500)          # frames before the last near-target code ran: start states taken there
SWEEP_HOLD, SWEEP_IDLE = 5, 30
START_PRESSES = 12             # presses the screen may still ask for after the start keys
STATIC_FRAMES = 150             # a screen this still while playing the recording out gets the LADDER keys
PAUSE_SUSPECTS = 8              # pressed keys tried, latest first, when the screen stands still: one of them may have paused
WAIT = re.compile(r'(?i)wait\s+(\d+)$')      # a start "key": frames of no input, for a screen that reads keys late


class DNode(Node):
    __slots__ = ('near', 'tried', 'kids', 'read', 'swept')

    def __init__(self, *a, near=0, **k):
        super().__init__(*a, **k)
        self.near, self.tried, self.kids, self.read, self.swept = near, [], 0, None, False

    def weight(self):
        return Node.weight(self) * (1 + min(self.near, 60) / 6)


class DiscoverRecorder(SearchRecorder):
    def __init__(self, z80, seed=1, inputs='auto', log=print, targets=(), machine=Machine, deadline=None):
        super().__init__(z80, seed, inputs, log, 0.25, machine, True)
        self.reader = Reader()
        self.targets = set(targets)
        self.reached = {}                       # target -> kept node whose path runs it
        self.nearest = {}                       # target -> (distance, address) of the closest code run
        self.presses = []                       # (rule or 'ladder', key, screen changed share)
        self.deadline = deadline
        self.read_lines = []
        self.pause_keys = []                    # keys that stopped the game: pressed again, then left out

    def mem(self):
        return self._view(0, 0x10000)

    def read_screen(self):
        return self.reader.read(self.mem(), self._attrs(0x4000, 0x5B00))

    def screen(self):
        """PromptRecorder.screen, and when its fonts read nothing, the lines screenread finds (same bookkeeping)."""
        r = ST.PromptRecorder.screen(self)
        if r:
            return r
        s = self.read_screen()
        if not s:
            return r
        rd = ST.Reading(s.lines, ['found'], s.read)
        if rd.text() not in [t for t, _ in self.texts]:
            self.texts.append((rd.text(), rd.fonts))
            p = ST.prompts(rd.lines, self.inputs)
            for h in p.hints:
                if h not in self.hints:
                    self.hints.append(h)
            if not p.start:
                self.unruled = True
        return rd

    code_keys = ()                               # inputs the game's own code reads (wait_for_input), tried first

    def polled(self, frames=25):
        """What the game's code reads in `frames` idle frames from here (state restored) -> (inputs, device names).
        Keyboard: the keys of each half-row a read selects (Sinclair and cursor joysticks are keys); a read that selects
        all eight rows is 'any key' and names none. Kempston: port 0x1F. Fuller (0x7F) is named, not played."""
        g, log = self.m.save(), {}
        plain = self.m.read_port

        def logged(registers, port):
            log[port] = log.get(port, 0) + 1
            return plain(registers, port)
        self.m.read_port = logged                # this machine object only; the machine's own code is not changed
        try:
            self.m.sim.set_tracer(self.m)
            self.run(frames)
        finally:
            del self.m.read_port
            self.m.sim.set_tracer(self.m)
            self.m.load(g)
        keys, dev = [], []
        self.ports_seen = ['0x%04X' % p for p in sorted(log)]
        for port in sorted(log):
            if port & 1 == 0:
                rows = [r for r in ROWS if (port >> 8) & (r ^ 0xFF) == 0]
                if len(rows) < 8:
                    keys += [k for r in rows for k in ROWS[r] if k not in keys]
            elif port & 0xFF == 0x1F and 'kempston' not in dev:
                dev.append('kempston')
            elif port & 0xFF == 0x7F and 'fuller' not in dev:
                dev.append('fuller')
        if keys:
            dev.insert(0, 'keyboard')
        return keys + (list(KEMPSTON) if 'kempston' in dev else []), dev

    def wait_for_input(self, limit=600):
        """Idle (recorded) until the game reads a control: a start that is still fading in or counting down reads none,
        and holding keys there shows nothing. -> the inputs its code reads, kept in self.code_keys and reported as
        `inputs_read`. Nothing read within `limit` frames: the state is put back, [] returned."""
        try:
            g, n0, waited = self.m.save(), len(self.first), 0
            keys, dev = self.polled()
            while not keys and waited < limit:
                self.play([(frozenset(), 25)])
                waited += 25
                keys, dev = self.polled()
            if not keys:
                self.m.load(g)
                del self.first[n0:]
        except AttributeError:                   # a machine without the port hook: nothing learned, nothing changed
            return []
        keys = [k for k in keys if not (self.inputs == 'keyboard' and k in KEMPSTON) and not (self.inputs == 'kempston' and k in KEYPOS)]
        self.code_keys = keys
        self.report['ports_read'] = list(getattr(self, 'ports_seen', []))
        self.report['input_types'] = dev
        self.report['inputs_read'] =('%s: %s%s' % (' + '.join(dev), ' '.join(keys), ' (after %d idle frames)' % waited if waited else '')
                                      if keys else 'none in %d frames%s' % (limit, ' (%s)' % ', '.join(dev) if dev else ''))
        return keys

    def probe_inputs(self, order, hinted=()):
        """The screen's hinted keys first, then the keys the code reads, then the rest (the first of equal effects is kept)."""
        code = set(self.code_keys)
        return super().probe_inputs(sorted(order, key=lambda k: 0 if k in hinted else 1 if k in code else 2), hinted)

    def choose_inputs(self, keys=None):
        self.wait_for_input()
        super().choose_inputs(keys)
        if not keys and not self.atoms and self.code_keys:   # no effect seen in the short test: explore with what the code reads
            self.atoms = list(self.code_keys)[:20]
            self.report['inputs'] = ' '.join(self.atoms) + ' (read by the code; no effect seen yet)'

    def key_effects(self, keys, frames=40):
        """Each key held `frames` frames from this state against the same frames idle -> [{key, ram_bytes, attr_cells, shift}]
        (shift: nexclash/controls.py, how the screen ink moved; None when no clear change). The state and the coverage
        are put back: the search runs as it would without this measurement. Kept as `key_effects` in the report."""
        from .controls import shift
        g, cov, out = self.m.save(), getattr(self.m, 'cov', None), []
        try:
            self.m.cov = set()
            self.run(frames)
            idle_ram, idle_scr, idle_attr = self._ram(), self._attrs(0x4000, 0x5800), self._attrs()
            for k in keys:
                self.m.load(g)
                self.run(frames, parse_inputs(k))
                ram, scr = self._ram(), self._attrs(0x4000, 0x5800)
                out.append({'key': k, 'ram_bytes': sum(1 for a, b in zip(ram, idle_ram) if a != b),
                            'attr_cells': sum(1 for a, b in zip(self._attrs(), idle_attr) if a != b), 'shift': shift(idle_scr, scr)})
        finally:
            self.m.load(g)
            self.m.cov = cov
        return out

    forced = ()                                  # start keys given (--start-key, or the start-key sweep's pick): pressed first

    def action(self, atoms, prev):
        """Recorder.action with chord names (SHIFT+0) held as their keys."""
        held, n = super().action(atoms, prev)
        return (frozenset(x for k in held for x in parse_inputs(k)) if any('+' in k for k in held) else held), n

    def auto_start(self, rounds=3):
        """The forced start keys first (each held 5 frames, then 60 quiet), then PromptRecorder.auto_start, then what the
        screen still asks (a redefine-keys screen, a menu, a prompt in the game's own font), up to START_PRESSES presses,
        each kept only when it changed the screen."""
        forced = list(self.forced)
        for k in forced:
            w = WAIT.match(k)
            self.play([(frozenset(), int(w.group(1)))] if w else [(parse_inputs(k), 5), (frozenset(), 60)])
        chosen = ST.PromptRecorder.auto_start(self, rounds)
        if forced:
            got = self.report.get('start', 'none detected')
            self.report['start'] = ' then '.join(forced + ([got] if got != 'none detected' else []))
            chosen = forced + chosen
        tried, text, more = [], None, []
        for _ in range(START_PRESSES):
            s = self.read_screen()
            if not s:
                break
            if s.text() != text:
                text, tried = s.text(), []
            got = follow(s.lines, self.fire(), tried)
            if not got or not self._allowed(got[0]) or not (got[0] in KEYPOS or got[0] in KEMPSTON):
                break
            k, rule = got
            tried.append(k)
            base, before = self.m.save(), self._attrs(0x4000, 0x5B00)
            steps = [(parse_inputs(k), 5), (frozenset(), 40)]
            for held, n in steps:
                self.run(n, held)
            share = changed(before, self._attrs(0x4000, 0x5B00))
            self.m.load(base)
            self.presses.append(('start: ' + rule, k, round(share, 3)))
            if share >= 0.05:
                self.play(steps)
                more.append(k)
        if more:
            self.report['start'] = ' then '.join([self.report.get('start', 'none detected')] + more)
        return chosen + more

    def fire(self):
        acts = [k for k in getattr(self, 'actions', []) if k in KEYPOS or k in KEMPSTON]
        return acts[0] if acts else ('K:FIRE' if self.inputs != 'keyboard' else 'SPACE')

    def _allowed(self, k):
        if self.inputs == 'keyboard' and k.startswith('K:'):
            return False
        return not (self.inputs == 'kempston' and not k.startswith('K:'))

    def prompt_steps(self, node):
        """Steps that answer what the screen at `node` asks (run from its state), or []. A press whose screen did not
        change (under 5% of cells) is not offered again from this node; the LADDER is tried when nothing reads and
        bursts from here found nothing."""
        if node.read is None:
            node.read = self.read_screen()
            if node.read and node.read.lines and node.read.text() not in self.read_lines:
                self.read_lines.append(node.read.text())
        rd = node.read
        key, rule = None, None
        if rd:
            got = follow(rd.lines, self.fire(), tried=node.tried)
            if got and self._allowed(got[0]) and (got[0] in KEYPOS or got[0] in KEMPSTON):
                key, rule = got
        if key is None and node.visits > 2 and not node.kids:
            for k in LADDER:
                if k not in node.tried and self._allowed(k):
                    key, rule = k, 'ladder'
                    break
        if key is None:
            return []
        node.tried.append(key)
        before = self._attrs(0x4000, 0x5B00)
        steps = [(parse_inputs(key), 5), (frozenset(), 20)]
        for held, n in steps:
            self.run(n, held)
        share = changed(before, self._attrs(0x4000, 0x5B00))
        self.presses.append((rule, key, round(share, 3)))
        if share < 0.05:
            node.tried.append(key)
        return steps

    def _near(self, pcs):
        if not self.unreached:
            return 0
        t = self._tarr
        a = np.fromiter(pcs, np.int64, len(pcs)) if pcs else np.zeros(0, np.int64)
        if not len(a):
            return 0
        d = np.abs(a[:, None] - t[None, :])
        for j, tt in enumerate(self._tlist):
            i = int(np.argmin(d[:, j]))
            if tt not in self.nearest or d[i, j] < self.nearest[tt][0]:
                self.nearest[tt] = (int(d[i, j]), int(a[i]))
        return int(np.count_nonzero(d.min(axis=1) <= NEAR))

    @property
    def unreached(self):
        return self.targets - set(self.reached)

    def search(self, budget, limit, start_cov, progress=None):
        """SearchRecorder.search with prompts answered first and targets noticed; stops at the deadline too."""
        m = self.m
        atoms = self.atoms or ['SPACE']
        self.seen = ram_pcs(start_cov)
        root = DNode(None, list(self.steps), m.save(), _mask(None, self.seen), sum(n for _, n in self.steps))
        for t in start_cov & self.targets:
            self.reached[t] = root
        archive, best = [root], root
        rooms = []
        room_index(rooms, self.room(), self.room_threshold)
        explored, last_gain, evicted, shown = 0, 0, 0, time.time()
        while explored < budget and (self.deadline is None or time.time() < self.deadline) and \
                (not self.targets or self.unreached):
            self._tlist = sorted(self.unreached)
            self._tarr = np.array(self._tlist, np.int64)
            node = self._pick(archive, limit)
            node.visits += 1
            if self.targets and node.near and not node.swept and node.visits >= 2 and node.state is not None:
                explored += self.sweep(node, archive)       # every single key from a state that ran code near a target
                continue
            self._load(node.state)
            base, steps, extra = node, [], set()
            m.cov = set()
            first = self.prompt_steps(node)              # already run: a prompt answered before any movement
            pre = len(first)
            for i, (held, n) in enumerate(first + self._burst(atoms)):
                if i >= pre:
                    self.run(n, held)
                explored += n
                steps.append((held, n))
                allpc = m.cov
                c = ram_pcs(allpc)
                m.cov = set()
                hits = (allpc | c) & self.unreached
                extra |= c
                new = c - self.seen
                self.seen |= new
                _, new_room = room_index(rooms, self.room(), self.room_threshold)
                near = self._near(new) if new and self._tlist else 0
                if len(new) >= MIN_NEW or new_room or hits:
                    frames = base.frames + sum(k for _, k in steps)
                    child = DNode(base, steps, m.save(), _mask(base.cov, extra), frames, len(new) + 50 * new_room + 400 * len(hits),
                                  near=near + (base.near // 2 if isinstance(base, DNode) else 0))
                    base.kids += 1
                    for t in hits:
                        self.reached[t] = child
                    archive.append(child)
                    last_gain = explored
                    if frames <= limit and child.count > best.count:
                        best = child
                    base, steps, extra = child, [], set()
                    if len(archive) > MAX_KEPT:
                        drop = min((x for x in archive[1:] if x is not best and x is not child
                                    and x not in self.reached.values()), key=DNode.weight)
                        archive.remove(drop)
                        drop.state = drop.cov = None
                        evicted += 1
            if progress and time.time() - shown >= 20:
                shown = time.time()
                progress(explored, budget, len(self.seen), len(rooms), len(self.reached))
        self.archive = archive
        self.report.update(search_states=len(archive), search_states_dropped=evicted, explored_frames=explored,
                           last_gain_at=last_gain, rooms_seen=len(rooms))
        self.stalled = last_gain < explored // 2
        return best

    def moving(self):
        """The display changes by itself: over 80 idle frames, three or more of eight looks differ from the one before."""
        seen, n = self._attrs(0x4000, 0x5B00), 0
        for _ in range(8):
            self.run(10, frozenset())
            now = self._attrs(0x4000, 0x5B00)
            n, seen = n + (now != seen), now
        return n >= 3

    def _tap(self, k):
        self.run(5, parse_inputs(k))
        self.run(20, frozenset())

    def _wakes(self, g, k):
        """Is `k` a pause (or quit) key, from the state `g`: some tap (the key again, SPACE, ENTER, fire) sets the screen
        moving and `k` then stops it. -> that tap or None"""
        for r in dict.fromkeys([k] + [x for x in ('SPACE', 'ENTER', self.fire()) if self._allowed(x)]):
            self.m.load(g)
            self._tap(r)
            if self.moving():
                self._tap(k)
                if not self.moving():
                    return r
        return None

    def _probe(self, work):
        """work(state) with the state and the coverage put back after it."""
        g, cov = self.m.save(), getattr(self.m, 'cov', None)
        try:
            self.m.cov = set()
            return work(g)
        finally:
            self.m.load(g)
            self.m.cov = cov

    def pause_key(self, path):
        """The screen stands still. Did a key the recording pressed pause the game? -> (the pause key, the tap that wakes
        the game) or None"""
        pressed = list(dict.fromkeys(k for held, _ in reversed(path) for k in sorted(held)))[:PAUSE_SUSPECTS]

        def work(g):
            if self.moving():
                return None
            return next(((k, r) for k in pressed for r in [self._wakes(g, k)] if r), None)
        return self._probe(work)

    def drop_pause_keys(self):
        """In play (the screen moving), each key to explore with is tapped once: one that stops the game, and stops it again
        after it was woken, is a pause key and is not played."""
        def work(g):
            if not self.moving():
                return []
            out = []
            for k in [a for a in self.atoms if '+' not in a]:
                self.m.load(g)
                self.moving()                      # to the same place as the look above
                self._tap(k)
                if not self.moving() and self._wakes(self.m.save(), k):
                    out.append(k)
            return out
        for k in self._probe(work):
            self.pause_keys.append(k)
            self.atoms = [a for a in self.atoms if k not in a.split('+')]

    def extend(self, best, frames):
        """SearchRecorder.extend run on the machine: play from the best state to `frames`, answering what the screen
        asks first (a press not followed by a change is not repeated on that text), and after STATIC_FRAMES of a
        still screen the LADDER keys one at a time. -> the path from the snapshot"""
        path = best.path()
        total = sum(n for _, n in path)
        self._load(best.state)
        atoms = self.atoms or ['SPACE']
        prev, still, tried, text, asked = None, 0, [], None, False
        last = self._attrs(0x4000, 0x5B00)
        while total < frames:
            key = None
            s = self.read_screen()
            if s and s.text() != text:
                text, tried = s.text(), []
            got = follow(s.lines, self.fire(), tried) if s else None
            woke = None
            if still >= STATIC_FRAMES and not asked:
                asked, woke = True, self.pause_key(path)
            if woke:
                if woke[0] not in self.pause_keys:
                    self.pause_keys.append(woke[0])
                atoms = [a for a in atoms if woke[0] not in a.split('+')] or ['SPACE']
                key = woke[1]
                got = (key, 'a pause key was pressed')
            elif got and self._allowed(got[0]) and (got[0] in KEYPOS or got[0] in KEMPSTON) and got[0] not in self.pause_keys:
                key = got[0]
            elif still >= STATIC_FRAMES:
                key = next((k for k in LADDER if k not in tried and self._allowed(k) and k not in self.pause_keys), None)
            if key:
                tried.append(key)
                steps = [(parse_inputs(key), 5), (frozenset(), 20)]
            else:
                held, n = self.action(atoms, prev)
                prev = held
                steps = [(held, n)]
            for held, n in steps:
                n = min(n, frames - total)
                if n <= 0:
                    break
                self.run(n, held)
                path.append((held, n))
                total += n
            now = self._attrs(0x4000, 0x5B00)
            share = changed(last, now)
            if share < 0.02:
                still += sum(n for _, n in steps)
            else:
                still, tried, asked = 0, [] if not key else tried, False
            last = now
            if key:
                self.presses.append(('extend: ' + got[1] if got else 'extend: ladder', key, round(share, 3)))
        return path

    def sweep(self, node, archive):
        """Each input held SWEEP_HOLD frames from `node` (then SWEEP_IDLE idle): one that runs a target, or new code
        (>= 3 addresses) or new code near a target, becomes a kept state. Key-entry code (a typed number, a menu letter)
        near a target is found this way where random bursts rarely press the one key. -> frames run"""
        node.swept = True
        m, run = self.m, 0
        for k in [x for x in list(KEYPOS) + list(KEMPSTON) if self._allowed(x)]:
            self._load(node.state)
            m.cov = set()
            steps = [(parse_inputs(k), SWEEP_HOLD), (frozenset(), SWEEP_IDLE)]
            for held, n in steps:
                self.run(n, held)
            run += SWEEP_HOLD + SWEEP_IDLE
            allpc = m.cov
            m.cov = set()
            c = ram_pcs(allpc)
            hits = allpc & self.unreached
            new = c - self.seen
            near = self._near(new) if new and self._tlist else 0
            if hits or len(new) >= 3 or near:
                self.seen |= new
                child = DNode(node, steps, m.save(), _mask(node.cov, c), node.frames + SWEEP_HOLD + SWEEP_IDLE,
                              len(new) + 400 * len(hits), near=near + node.near // 2)
                node.kids += 1
                for t in hits:
                    self.reached[t] = child
                archive.append(child)
        return run

    def stuck_text(self, node):
        """The decoded screen lines at a kept state (screenread, then screentext's fonts)."""
        self._load(node.state)
        s = self.read_screen()
        if s:
            return s.lines
        r = ST.PromptRecorder.screen(self)
        return list(r.lines) if r else []


def still_frames(z80, path):
    """The recording played again from the snapshot, looked at every 50 frames -> frames in looks where no display byte
    had changed."""
    r = DiscoverRecorder(z80, 1, log=None)
    seen, still, since = r._attrs(0x4000, 0x5B00), 0, 0
    for held, n in path:
        while n:
            step = min(n, 50 - since)
            r.run(step, held)
            n, since = n - step, since + step
            if since == 50:
                now = r._attrs(0x4000, 0x5B00)
                still, seen, since = still + 50 * (now == seen), now, 0
    return still


def play_warnings(rep):
    """What a report's counts hide -> lines: the screen mostly still, a pause key, no machine code at all."""
    out = []
    still, total = rep.get('screen_still', 0), rep.get('frames', 0)
    if total and 4 * still >= total:
        out.append('screen still for %d of %d frames: paused, waiting at a prompt or stopped; look at the picture' % (still, total))
    if rep.get('pause_keys'):
        out.append('%s paused the game: pressed again and left out of later input' % ' '.join(rep['pause_keys']))
    if rep.get('ram_code') == 0:
        out.append('NO GAME REACHED? no machine code ran from RAM: a BASIC game, or the start keys were pressed before its screens '
                   'read them (give them with waits: --start-key "1 then wait 600 then ENTER")')
    return out


def _say(*a):
    print(*a, flush=True)


def _progress_fn(t0, label):
    def p(explored, budget, code, rooms, reached):
        _say('discover: %s%d of %d frames explored, RAM code %d, rooms %d, targets reached %d, %d s' % (
            label, explored, budget, code, rooms, reached, time.time() - t0))
    return p


def _write(out_rzx, z80s_paths, machine=Machine):
    """One segment per (start snapshot, path) -> (segments, frames per segment, replay error or None)."""
    from .rzx import write_rzx
    segs = []
    for z80, path in z80s_paths:
        z, frames, _, _ = run_path(z80, path, machine)
        segs.append((z, frames))
    write_rzx(out_rzx, segs)
    n, err = replays(out_rzx)
    if not err and n != sum(len(f) for _, f in segs):
        err = 'DESYNC replayed %s of %d frames' % (n, sum(len(f) for _, f in segs))
    return segs, err


def reached_in(path, targets):
    """Replay a written recording; -> {target: first frame (counted over all segments) at which it ran}."""
    from .rzx import trace
    got, frame = {}, [0]

    def on_pc(pc, sim):
        got.setdefault(pc, frame[0])

    def tick(sim):
        frame[0] += 1
    trace(path, set(targets), on_pc, on_frame_end=tick)
    return got


TYPED = [chr(c) for c in range(ord('A'), ord('Z') + 1)] + ['SPACE', 'ENTER']     # `--keys typed`: a game played by typing words
ALIASES = {'CS': 'SHIFT', 'CAPS': 'SHIFT', 'SS': 'SYM', 'SYMBOL': 'SYM'}


def key_name(word):
    """One key or chord as given ('cs+0', 'K:FIRE') -> its input name ('SHIFT+0'); ValueError names an unknown key."""
    parts = [ALIASES.get(p.strip(), p.strip()) for p in word.upper().split('+')]
    for p in parts:
        parse_inputs(p)
    return '+'.join(parts)


def given_keys(text):
    """'Q A O P SPACE' / 'q,a,o,p,space' / 'kempston' / 'typed' (letters, SPACE, ENTER: a game played by typing words) ->
    the list of input names. A chord is one name joined by '+': 'CS+0' (CAPS SHIFT and 0 together, DELETE) -> 'SHIFT+0';
    'CAPS SHIFT' and 'SYMBOL SHIFT' may be written out. ValueError names an unknown key. None when empty."""
    if not text or not text.strip():
        return None
    t = text.strip().upper()
    if t.lower() in ('kempston', 'joystick'):
        return list(KEMPSTON)
    t = re.sub(r'\b(CAPS|SYMBOL)[ _]+SHIFT\b', lambda m: m.group(1)[0] + 'S', t)
    t = re.sub(r'\s*\+\s*', '+', t)
    keys = []
    for w in [k for k in re.split(r'[\s,;]+', re.sub(r'\bTYPED(?:[ _]+WORDS)?\b', ' TYPED ', t)) if k]:
        for k in (TYPED if w == 'TYPED' else [key_name(w)]):
            if k not in keys:
                keys.append(k)
    return keys


def typed_keys(keys):
    """The given keys hold every TYPED key: the game is played by typing words (no direction or fire keys needed)."""
    return bool(keys) and set(TYPED) <= set(keys)


def given_start(text):
    """'N' / 'S then ENTER' / 'CS+0' / '1 then wait 600 then ENTER' -> the start keys (and waits, in frames) pressed first, in
    order; ValueError names an unknown key. None when empty."""
    if not text or not text.strip():
        return None
    return ['wait %s' % WAIT.match(k.strip()).group(1) if WAIT.match(k.strip()) else key_name(k.strip()) for k in re.split(r'\s*(?:\bthen\b|,)\s*', text.strip(), flags=re.I) if k.strip()]


CALLS = frozenset((0xCD, 0xC4, 0xCC, 0xD4, 0xDC, 0xE4, 0xEC, 0xF4, 0xFC))     # CALL nn and CALL cc,nn
SWEEP_KEYS = 4                  # start keys tried by the start-key sweep besides the first pick
SWEEP_FRAMES = 10000            # frames each sweep trial explores (at most; a tenth of the budget when that is less)


def routines_run(mem, pcs):
    """Distinct routines the code ran: targets of CALL instructions that ran and whose target ran too."""
    out = set()
    for p in pcs:
        if p < 0xFFFE and mem[p] in CALLS:
            t = mem[p + 1] | mem[p + 2] << 8
            if t in pcs:
                out.add(t)
    return out


def _trial(z80, seed, inputs, keys, forced, frames, deadline):
    """One short machine run from the snapshot with these start keys pressed first -> (start text, routines it ran)."""
    r = DiscoverRecorder(z80, seed, inputs, None, deadline=deadline)
    r.forced = list(forced)
    r.start_game(None)
    start_cov = set(r.cov)
    r.choose_inputs(keys)
    r.search(frames, frames, start_cov)
    return r.report.get('start'), routines_run(r.mem(), r.seen)


def start_sweep(z80, seed=1, inputs='auto', keys=None, frames=SWEEP_FRAMES, seconds=120.0):
    """A start key may choose a mode (a flag read later: pictures off, a demo, one player) and leave code unreached that
    another start key reaches. The fixed start keys that start something (40+ new code addresses, as auto_start scores
    them) are each pressed first in a short run, the machine's own pick too -> (forced start keys for the main run: []
    keeps the machine's pick, [{key, routines, not_in_first}]). A key wins only when it reaches routines the machine's
    pick did not and more distinct routines in all."""
    p = DiscoverRecorder(z80, seed, inputs, None)
    p.lead_in()
    scores = sorted(p.start_scores(p.m.save()), reverse=True)
    cands = [k for n, k in scores if n >= 40]
    if len(cands) < 2:
        return [], []
    each = seconds / (min(len(cands), SWEEP_KEYS + 1))
    start0, first = _trial(z80, seed, inputs, keys, [], frames, time.time() + each)
    key0 = None
    if start0 and start0 != 'none detected':
        key0 = re.split(r'\s+then\s+', start0)[0].split(',')[-1].split()[0]
    rows = [{'key': key0 or 'none detected', 'routines': len(first), 'not_in_first': 0, 'first': True}]
    best, best_n = [], len(first)
    for k in [c for c in cands if c != key0][:SWEEP_KEYS]:
        _, got = _trial(z80, seed, inputs, keys, [k], frames, time.time() + each)
        rows.append({'key': k, 'routines': len(got), 'not_in_first': len(got - first)})
        if got - first and len(got) > best_n:
            best, best_n = [k], len(got)
    return best, rows


def record(z80, out_rzx, frames=6000, budget=20000, seed=1, minutes=8.0, inputs='auto', tool=None, log=_say, keys=None,
           start_key=None, sweep=True):
    """Snapshot only: a machine recording with prompts answered. -> report dict (also OUT.discover.json).
    start_key: start keys pressed first (`--start-key`); none given: the start-key sweep (start_sweep) may pick one."""
    t0 = time.time()
    clear_side_files(out_rzx)
    forced, rows, how = list(start_key or []), [], 'given (--start-key)' if start_key else None
    if not forced and sweep:
        log('discover: start-key sweep (each start key that starts something, in a short run) ...')
        forced, rows = start_sweep(z80, seed, inputs, keys, max(1000, min(SWEEP_FRAMES, budget // 10)), 60 * minutes / 4)
        if forced:
            win = next(x for x in rows if x['key'] == forced[0])
            how = ('start-key sweep: %s ran %d distinct routines, %d of them not run after the first pick %s (%d)' % (
                forced[0], win['routines'], win['not_in_first'], rows[0]['key'], rows[0]['routines']))
            log('discover: ' + how)
    r = DiscoverRecorder(z80, seed, inputs, None, deadline=t0 + 60 * minutes)
    r.forced = forced
    log('discover: starting the game (start keys, screen prompts) ...')
    r.start_game(None)
    start_cov = set(r.cov)
    r.choose_inputs(keys)
    if not (keys and typed_keys(keys)):
        r.drop_pause_keys()
    if keys and typed_keys(keys):
        r.report['keys_kind'] = 'typed words'
    if forced:
        r.report['start_key'] = ' then '.join(forced)
        r.report['start_key_how'] = how
    if rows:
        r.report['start_sweep'] = rows
    r.report['key_effects'] = r.key_effects(list(dict.fromkeys(list(r.atoms) + list(getattr(r, 'actions', [])) +
                                                                list(getattr(r, 'menus', [])))))
    r.report_texts()
    log('discover: start %s; inputs %s' % (r.report.get('start'), r.report.get('inputs')))
    best = r.search(budget, frames, start_cov, _progress_fn(t0, ''))
    path = r.extend(best, frames)
    segs, err = _write(out_rzx, [(z80, path)])
    write_record_json(out_rzx, tool or 'python -m nexclash.discover record', seed)
    rep = dict(r.report)
    rep.update(rzx=os.path.basename(out_rzx), frames=sum(len(f) for _, f in segs), replay=err or 'ok',
               ram_code=len(r.seen), best_state_frame=best.frames, seconds=round(time.time() - t0),
               prompts_answered=['%s -> %s (%.0f%% changed)' % (ru, k, 100 * s) for ru, k, s in r.presses if s >= 0.05][:40],
               presses_tried=len(r.presses), screens_read=r.read_lines[:12], played_by='machine',
               pause_keys=r.pause_keys, screen_still=still_frames(z80, path))
    rep['warnings'] = play_warnings(rep)
    for w in rep['warnings']:
        log('discover: ' + w)
    if r.stalled:
        lines = r.stuck_text(best)
        stem = os.path.splitext(out_rzx)[0]
        txt = ['the search stalled: no new code after frame %s of %s explored' % (rep.get('last_gain_at'), rep.get('explored_frames')),
               'start keys: %s' % rep.get('start'), 'inputs: %s' % rep.get('inputs'),
               'screen text at the best state (frame %d):' % best.frames] + (['  ' + x for x in lines] or ['  (none read)'])
        txt += ['prompts answered: %s' % ('; '.join(rep['prompts_answered'][-6:]) or 'none')]
        open(stem + '.stuck.txt', 'w', encoding='utf-8').write('\n'.join(txt) + '\n')
        scr = r._attrs(0x4000, 0x5B00)
        open(stem + '.stuck.scr', 'wb').write(bytes(scr))
        try:
            scr_png(scr, stem + '.stuck.png')
        except ImportError:
            pass
        rep['stuck'] = os.path.basename(stem) + '.stuck.txt'
        rep['stuck_text'] = lines
    json.dump(rep, open(os.path.splitext(out_rzx)[0] + '.discover.json', 'w', encoding='utf-8'), indent=1, default=str)
    log('discover: wrote %s: %d frames, RAM code %d, rooms %s, replay %s, %d s' % (
        out_rzx, rep['frames'], rep['ram_code'], rep.get('rooms_seen'), rep['replay'], rep['seconds']))
    return rep


def start_from(report_path):
    """The start keys a machine recording's report (OUT.discover.json) pressed first (`start_key`), [] when none or no report."""
    try:
        got = json.load(open(report_path, encoding='utf-8')).get('start_key')
    except (OSError, ValueError, AttributeError):
        return []
    return given_start(got) or []


def survey_targets(survey_dir):
    """-> ({target CALL site: plot routine}, frames surveyed or None) from DIR/survey.json."""
    js = json.load(open(os.path.join(survey_dir, 'survey.json'), encoding='utf-8'))
    out = {}
    for info in js.get('routines', []):
        for a in info.get('not_reached', []):
            out[int(a)] = info['routine']
    args = (js.get('inputs') or {}).get('args') or [None]
    return out, args[0]


def human_starts(rzx_path, targets, stop, work, log=_say):
    """States of a person's recording to search from: per target, the last surveyed frame where code within NEAR bytes
    of it ran, and the last surveyed frame. -> [(snapshot path, label)]"""
    from .rzx import trace, cut, extract_z80, frame_count
    near = set()
    for t in targets:
        near |= set(range(max(RAMLO, t - NEAR), min(0x10000, t + NEAR)))
    last, frame = {}, [0]

    def on_pc(pc, sim):
        for t in targets:
            if abs(pc - t) <= NEAR:
                last[t] = frame[0]

    def tick(sim):
        frame[0] += 1
    total = frame_count(rzx_path)
    stop = min(stop or total, total)
    log('discover: reading %s (%d frames) for states near the targets ...' % (os.path.basename(rzx_path), stop))
    trace(rzx_path, near, on_pc, stop=stop, on_frame_end=tick)
    at = sorted({max(1, f - b) for f in last.values() for b in BACK} | {max(1, stop - 1)})
    if len(at) > 3 * SAMPLES + 1:
        at = at[-3 * SAMPLES:] + ([max(1, stop - 1)] if at[-1] != max(1, stop - 1) else [])
    out = []
    for f in sorted(set(at)):
        cz = os.path.join(work, '%s_at%d.rzx' % (os.path.splitext(os.path.basename(rzx_path))[0], f))
        cut(rzx_path, f, 1, cz)
        z = extract_z80(cz, os.path.splitext(cz)[0] + '.z80')
        out.append((z, '%s frame %d' % (os.path.basename(rzx_path), f)))
    return out


DISCOVERY_HEAD = '## Discovery (machine)'


def note_survey(survey_dir, aim):
    """Append (replace) the Discovery section of survey.md and the `discovery` entry of survey.json."""
    p = os.path.join(survey_dir, 'survey.md')
    md = open(p, encoding='utf-8').read()
    md = md.split('\n' + DISCOVERY_HEAD)[0].rstrip('\n') + '\n'
    lines = ['', DISCOVERY_HEAD,
             '- Machine recording %s (played_by machine: evidence graded below a person\'s; it never proves a '
             'person-played path). Starts: %s.' % (aim['rzx'] or '(none written)', '; '.join(aim['starts']))]
    for t, v in sorted(aim['targets'].items(), key=lambda kv: int(kv[0])):
        if v['reached']:
            lines.append('- %s (CALL to %s): REACHED by the machine, segment %d, frame %d of the file.' % (
                _h(int(t)), _h(v['routine']), v['segment'], v['frame']))
        else:
            lines.append('- %s (CALL to %s): NOT REACHED. Tried: %s.' % (_h(int(t)), _h(v['routine']), v['tried']))
    open(p, 'w', encoding='utf-8').write(md + '\n'.join(lines) + '\n')
    jp = os.path.join(survey_dir, 'survey.json')
    js = json.load(open(jp, encoding='utf-8'))
    js['discovery'] = aim
    json.dump(js, open(jp, 'w', encoding='utf-8'), indent=1, default=str)


def _h(a):
    return '%d (0x%04X)' % (a, a) if isinstance(a, int) else str(a)


def aim(z80, survey_dir, out_rzx, rzx=(), minutes=10.0, budget=1000000, seed=1, inputs='auto', tool=None, resurvey=True,
        log=_say, start_key=None):
    """Targeted discovery (module docstring). start_key: the start keys pressed first from the snapshot (the run's
    `--start-key`, or the machine recording's sweep pick: start_from). -> the OUT.json object."""
    t0 = time.time()
    stem = os.path.splitext(out_rzx)[0]
    targets, stop = survey_targets(survey_dir)
    res = {'targets': {}, 'starts': [], 'rzx': None, 'played_by': 'machine', 'surveyed_frames': stop}
    if start_key:
        res['start_key'] = ' then '.join(start_key)
    if not targets:
        log('discover: GATE OK: every CALL site to the plot routines in code that ran was reached; nothing to aim at')
        json.dump(res, open(stem + '.json', 'w', encoding='utf-8'), indent=1)
        return res
    log('discover: aiming at %d unreached CALL site(s): %s' % (len(targets), ', '.join(_h(t) for t in sorted(targets))))
    work = stem + '_starts'
    os.makedirs(work, exist_ok=True)
    starts = [(z80, 'the snapshot')]
    for r in rzx:
        if os.path.isfile(r):
            try:
                starts += human_starts(r, targets, stop, work, log)
            except Exception as e:                              # noqa: BLE001 - the snapshot start still runs
                log('discover: no start states from %s (%s)' % (os.path.basename(r), e))
    res['starts'] = [lab for _, lab in starts]
    deadline_all = t0 + 60 * minutes
    found, tried = {}, {t: {'frames': 0, 'nearest': None} for t in targets}
    chosen, presses = [], []
    for i, (z, lab) in enumerate(starts):
        left = [t for t in targets if t not in found]
        if not left or time.time() >= deadline_all:
            break
        share = (deadline_all - time.time()) / (len(starts) - i)
        r = DiscoverRecorder(z, seed, inputs, None, targets=left, deadline=time.time() + share)
        log('discover: start %d of %d: %s (%d s)' % (i + 1, len(starts), lab, share))
        if lab == 'the snapshot':
            r.forced = list(start_key or [])
            r.start_game(None)
        r.choose_inputs(None)
        start_cov = set(r.cov)
        r.search(budget // len(starts), budget, start_cov, _progress_fn(t0, '%s: ' % lab))
        presses += r.presses
        for t in left:
            tried[t]['frames'] += r.report.get('explored_frames', 0)
            if t in r.nearest and (tried[t]['nearest'] is None or r.nearest[t][0] < tried[t]['nearest'][0]):
                tried[t]['nearest'] = r.nearest[t]
        nodes = {}
        for t, n in r.reached.items():
            nodes.setdefault(id(n), (n, []))[1].append(t)
        for n, ts in nodes.values():
            path = n.path() + [(frozenset(), 50)]
            chosen.append((z, path, ts, lab))
            for t in ts:
                found[t] = lab
    segs_err = None
    if chosen:
        segs, segs_err = _write(out_rzx, [(z, p) for z, p, _, _ in chosen])
        write_record_json(out_rzx, tool or 'python -m nexclash.discover aim', seed)
        res['rzx'] = os.path.basename(out_rzx)
        seen = reached_in(out_rzx, targets)
        bounds, acc = [], 0
        for _, f in segs:
            bounds.append((acc, acc + len(f)))
            acc += len(f)
        res['frames'] = acc
        res['replay'] = segs_err or 'ok'
    else:
        seen = {}
    for t in sorted(targets):
        if t in seen:
            fr = seen[t]
            seg = next(i for i, (a, b) in enumerate(bounds) if a <= fr < b)
            res['targets'][str(t)] = {'reached': True, 'routine': targets[t], 'segment': seg + 1,
                                      'frame': fr, 'start': chosen[seg][3]}
        else:
            nb = tried[t]['nearest']
            why = '%d frames explored from %d start(s) (%s)' % (tried[t]['frames'], len(starts), '; '.join(res['starts']))
            why += '; nearest code run: %s' % ('%d bytes away at %s' % (nb[0], _h(nb[1])) if nb else 'none within reach')
            why += '; prompts answered: %d' % sum(1 for _, _, s in presses if s >= 0.05)
            if t in found:
                why += '; the search saw it run, the replay of the written file did not'
            res['targets'][str(t)] = {'reached': False, 'routine': targets[t], 'tried': why}
    res['seconds'] = round(time.time() - t0)
    json.dump(res, open(stem + '.json', 'w', encoding='utf-8'), indent=1, default=str)
    n_ok = sum(1 for v in res['targets'].values() if v['reached'])
    log('discover: %d of %d site(s) REACHED, %d s' % (n_ok, len(targets), res['seconds']))
    for t, v in sorted(res['targets'].items(), key=lambda kv: int(kv[0])):
        log('discover:   %s %s' % (_h(int(t)), 'REACHED segment %d frame %d' % (v['segment'], v['frame'])
                                    if v['reached'] else 'NOT REACHED: ' + v['tried']))
    if n_ok and resurvey:
        from .survey import survey
        log('discover: surveying again with the machine recording added ...')
        survey(z80, list(rzx) + [out_rzx], survey_dir, stop=stop, log=log, fresh=True)
    note_survey(survey_dir, res)
    return res


# ------------------------------------------------------------------------------------------- self-check

# A made-up start screen: N or Y starts the game; N clears the flag at 36880 that guards the drawer (Y sets it) and runs
# a longer set-up, so the machine's first pick (most new code in 150 frames) is N. In play, P runs the drawer and its two
# subroutines only while the flag is set: N leaves them unreached, Y reaches them.
FLAG_GAME = '''
        DI
        LD SP,65000
wait:   LD A,127
        IN A,(254)
        BIT 3,A
        JR Z,keyn
        LD A,223
        IN A,(254)
        BIT 4,A
        JR Z,keyy
        JR wait
keyn:   XOR A
        LD (36880),A
        CALL setup
        JR game
keyy:   LD A,1
        LD (36880),A
game:   CALL tick
        LD A,223
        IN A,(254)
        BIT 0,A
        JR NZ,game
        LD A,(36880)
        OR A
        JR Z,game
        CALL drawer
        JR game
drawer: CALL dra
        CALL drb
        RET
dra:    LD HL,16384
        LD (HL),255
        RET
drb:    LD HL,16416
        LD (HL),255
        RET
''' + ''.join('tick:   NOP\n' if i == 0 else '        NOP\n' for i in range(60)) + '        RET\n' + \
    ''.join('setup:  NOP\n' if i == 0 else '        NOP\n' for i in range(120)) + '        RET\n'

def selfcheck():
    """Made-up bytes only (search.GAME: walking right enters rooms, room N runs the RET at 0xA000 + 32 N + 31).
    -> failures
    - aimed at room 5's address, the search reaches it; the written recording replayed runs it (reached_in);
    - the start states taken from a recording that embeds an SZX load as the .z80 files they are named;
    - an address no code runs (0xB000) stays unreached; the report says what was tried;
    - a prompt in a made-up font in RAM ("PRESS K TO CONTINUE") gives the press K, a page with QUIT gives none."""
    import tempfile, shutil
    from skoolkit.snapshot import write_snapshot
    from .search import GAME, _assemble
    from .screenread import _made_up_font, _put
    bad = []
    t = tempfile.mkdtemp(prefix='nexclash_discover_')
    try:
        mem = [0] * 49152
        code = _assemble(GAME, 0x8000)
        mem[0x4000:0x4000 + len(code)] = list(code)
        for i in range(0xA000, 0xA100):
            mem[i - 0x4000] = 0xC9 if i % 32 == 31 else 0
        z = os.path.join(t, 'game.z80')
        write_snapshot(z, mem, ('pc=32768', 'sp=65000'), (), '48K')
        spin = [k * 7 & 0xFF for k in range(0x4000)] + [0x18, 0xFE] + [0] * 0x7FFE
        write_snapshot(os.path.join(t, 's.szx'), spin, ('pc=32768', 'sp=65000', 'bc=4660', 'i=9'), ('iff=0', 'im=2', 'border=3'), '48K')
        with open(os.path.join(t, 's.szx'), 'rb') as f:
            body = f.read()
        frames = b'\x64\0\0\0' * 6                                   # six frames of 100 fetches, no port read
        with open(os.path.join(t, 's.rzx'), 'wb') as f:
            f.write(b'RZX!\0\x0d' + bytes(4) + b'\x30' + (17 + len(body)).to_bytes(4, 'little') + bytes(4) + b'szx\0' + len(body).to_bytes(4, 'little')
                    + body + b'\x80' + (18 + len(frames)).to_bytes(4, 'little') + (6).to_bytes(4, 'little') + bytes(9) + frames)
        try:
            from skoolkit.snapshot import Snapshot
            from .rzx import extract_z80
            s = Snapshot.get(extract_z80(os.path.join(t, 's.rzx'), os.path.join(t, 's_out.z80')))
            cli = os.path.join(t, 's_cli.z80')                      # `nexclash.py rzx extract R -o GAME.z80`: the same file
            import subprocess
            subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'nexclash.py'),
                            'rzx', 'extract', os.path.join(t, 's.rzx'), '-o', cli], capture_output=True, timeout=300)
            if list(Snapshot.get(cli).ram(-1)) != spin:
                bad.append('`rzx extract -o X.z80` of an SZX start state is no .z80')
            if list(s.ram(-1)) != spin or (s.pc, s.sp, s.bc, s.i, s.iff1, s.im, s.border) != (32768, 65000, 4660, 9, 0, 2, 3):
                bad.append('an SZX start state is not the same machine state as a .z80')
            got = [Snapshot.get(p).pc for p, _ in human_starts(os.path.join(t, 's.rzx'), [0x8000], None, t, log=lambda m: None)]
        except Exception as e:      # noqa: BLE001 - what the caller would meet
            got = repr(e)
        if not got or set(got) != {0x8000}:
            bad.append('starts from a recording with an SZX: %s' % got)
        far, never = 0xA000 + 32 * 5 + 31, 0xB000
        r = DiscoverRecorder(z, 1, log=None, targets={far, never})
        r.m.cov = r.cov
        r.run(20, frozenset(), r.first)
        r.atoms = ['P', 'O']
        r.search(6000, 6000, set(r.cov))
        if far not in r.reached or never in r.reached:
            bad.append('aim: reached %r' % sorted(r.reached))
        else:
            o = os.path.join(t, 'aim.rzx')
            _, err = _write(o, [(z, r.reached[far].path() + [(frozenset(), 10)])])
            got = reached_in(o, {far, never})
            if err or far not in got or never in got:
                bad.append('aim: written recording %s, replay reached %r' % (err, got))
        if not r.nearest.get(never):
            bad.append('aim: no nearest code noted for the unreachable target')
        from .controls import effect_text           # the figure moves while a key is held: P right, O left, Q nothing
        r0 = DiscoverRecorder(z, 1, log=None)
        r0.run(20)
        cov, st = set(r0.cov), r0.m.save()
        eff = r0.key_effects(['P', 'O', 'Q'], 20)
        names = [effect_text(e)[0] for e in eff]
        if names != ['right', 'left', 'unknown'] or eff[2]['ram_bytes'] or r0.cov != cov or r0._ram() != (r0.m.load(st) or r0._ram()):
            bad.append('key effects: %r' % eff)
        if r0.wait_for_input() != ROWS[0xDF] or r0.report.get('ports_read') != ['0xDFFE'] or r0.report.get('input_types') != ['keyboard']:
            bad.append('ports read: %r' % r0.report)
        font = _made_up_font(5)
        mem2 = list(mem)
        mem2[0x9103 - 0x4000:0x9103 - 0x4000 + 768] = list(font)
        scr = bytearray(6912)
        _put(scr, 10, 2, 'PRESS K TO CONTINUE', font)
        _put(scr, 12, 2, 'ROOM 1 OF 8', font)
        mem2[0:6912] = list(scr)
        z2 = os.path.join(t, 'prompt.z80')
        write_snapshot(z2, mem2, ('pc=32768', 'sp=65000'), (), '48K')
        r2 = DiscoverRecorder(z2, 1, log=None)
        node = DNode(None, [], r2.m.save(), _mask(None, set()), 0)
        steps = r2.prompt_steps(node)
        if not steps or steps[0][0] != frozenset(['K']):
            bad.append('prompt: %r from %r' % (steps, node.read and node.read.lines))
        _put(scr, 10, 2, 'PRESS K TO QUIT    ', font)
        mem2[0:6912] = list(scr)
        write_snapshot(z2, mem2, ('pc=32768', 'sp=65000'), (), '48K')
        r3 = DiscoverRecorder(z2, 1, log=None)
        node = DNode(None, [], r3.m.save(), _mask(None, set()), 0)
        if r3.prompt_steps(node):
            bad.append('prompt: a QUIT line was answered')
        bad += _start_key_check(t)
        bad += _still_check(t)
    finally:
        shutil.rmtree(t, ignore_errors=True)
    return bad


def _start_key_check(t):
    """FLAG_GAME: the machine's first pick is N; the sweep tries Y, which reaches the drawer N leaves unreached, and the
    recording starts with Y; a given start key is pressed first and named; aim takes the report's start key; chords and
    typed words in the key list."""
    from skoolkit.snapshot import write_snapshot
    from .search import _assemble
    bad = []
    mem = [0] * 49152
    code = _assemble(FLAG_GAME, 0x8000)
    mem[0x4000:0x4000 + len(code)] = list(code)
    z = os.path.join(t, 'flag.z80')
    write_snapshot(z, mem, ('pc=32768', 'sp=65000'), (), '48K')
    forced, rows = start_sweep(z, keys=['P', 'O'], frames=1500, seconds=60)
    keys0 = [x['key'] for x in rows]
    if forced != ['Y'] or keys0[:1] != ['N'] or rows[0]['routines'] >= next((x['routines'] for x in rows if x['key'] == 'Y'), 0):
        bad.append('start-key sweep: %r %r' % (forced, rows))
    o = os.path.join(t, 'flag.rzx')
    rep = record(z, o, frames=400, budget=1500, minutes=2, keys=['P', 'O'], log=lambda *a: None)
    if rep.get('start_key') != 'Y' or not str(rep.get('start', '')).startswith('Y') or 'sweep' not in str(rep.get('start_key_how')):
        bad.append('start-key sweep: the recording %r %r' % (rep.get('start'), rep.get('start_key_how')))
    rep2 = record(z, o, frames=400, budget=1500, minutes=2, keys=['P', 'O'], start_key=['N'], log=lambda *a: None)
    if rep2.get('start_key') != 'N' or 'start_sweep' in rep2 or rep2.get('start_key_how') != 'given (--start-key)':
        bad.append('start key given: %r' % {k: rep2.get(k) for k in ('start', 'start_key', 'start_key_how')})
    if start_from(os.path.splitext(o)[0] + '.discover.json') != ['N'] or start_from(os.path.join(t, 'none.json')):
        bad.append('start key: aim does not read the report')
    try:
        ok = (given_keys('Q A cs+0, caps shift + 1 SS+P') == ['Q', 'A', 'SHIFT+0', 'SHIFT+1', 'SYM+P'] and
              given_keys('typed words')[-2:] == ['SPACE', 'ENTER'] and len(given_keys('typed CS+0')) == 29 and
              typed_keys(given_keys('typed')) and not typed_keys(['Q', 'A']) and given_start('s then enter') == ['S', 'ENTER'])
    except ValueError as e:
        ok = repr(e)
    if ok is not True:
        bad.append('key lists: chords / typed words %r' % ok)
    try:
        given_keys('Q FOO+0')
        bad.append('key lists: an unknown chord part was accepted')
    except ValueError:
        pass
    r = DiscoverRecorder(z, 1, log=None)
    held = {r.action(['SHIFT+0'], None)[0] for _ in range(20)}
    if not held <= {frozenset(), frozenset(['SHIFT', '0'])} or frozenset(['SHIFT', '0']) not in held:
        bad.append('chord held as %r' % held)
    return bad


# P pauses and P goes on; the screen changes every frame while it runs
PAUSE_GAME = '''
        LD D,0
        LD HL,0
loop:   HALT
        LD BC,$DFFE
        IN A,(C)
        CPL
        AND 1
        LD E,A
        LD A,D
        LD D,E
        OR A
        JR NZ,draw
        LD A,E
        OR A
        JR Z,draw
        LD A,H
        XOR 1
        LD H,A
draw:   LD A,H
        OR A
        JR NZ,loop
        INC L
        LD A,L
        LD ($4000),A
        JR loop
'''


def _still_check(t):
    """A game paused by a key the recording pressed: found, and the tap that wakes it; a game that waits still is not taken for
    paused; a still recording is said; waits in the start keys, also in the pace schedule; no machine code is said."""
    from skoolkit.snapshot import write_snapshot
    from .pacerun import start_keys
    from .search import _assemble
    bad = []
    mem = [0] * 49152
    code = _assemble(PAUSE_GAME, 0x8000)
    mem[0x4000:0x4000 + len(code)] = list(code)
    z = os.path.join(t, 'pause.z80')
    write_snapshot(z, mem, ('pc=32768', 'sp=65000', 'hl=0'), ('iff=1', 'im=1'), '48K')
    r = DiscoverRecorder(z, 1, log=None)
    path = [(frozenset(), 20), (frozenset(['O']), 5), (frozenset(), 20), (frozenset(['P']), 5), (frozenset(), 100)]
    for held, n in path:
        r.run(n, held)
    if r.moving() or r.pause_key(path) != ('P', 'P'):
        bad.append('pause: the key that paused was not found: %r %r' % (r.moving(), r.pause_key(path)))
    r.atoms = ['O']
    node = DNode(None, path, r.m.save(), _mask(None, set()), sum(n for _, n in path))
    out = r.extend(node, 600)
    if r.pause_keys != ['P'] or not r.moving() or any('P' in held for held, _ in out[len(path) + 8:]):
        bad.append('pause: not woken, or P pressed again: %r' % r.pause_keys)
    if still_frames(z, path + [(frozenset(), 850)]) < 800 or still_frames(z, [(frozenset(), 500)]):
        bad.append('pause: still frames %d' % still_frames(z, path + [(frozenset(), 850)]))
    said = play_warnings({'screen_still': 800, 'frames': 1000, 'ram_code': 0, 'pause_keys': ['P']})
    if len(said) != 3 or play_warnings({'screen_still': 100, 'frames': 1000, 'ram_code': 500, 'pause_keys': []}):
        bad.append('pause: warnings %r' % said)
    r = DiscoverRecorder(z, 1, log=None)
    r.run(40)
    r.atoms = ['O', 'P']
    r.drop_pause_keys()
    if r.atoms != ['O'] or r.pause_keys != ['P'] or not r.moving():
        bad.append('pause: P not left out of the keys explored: %r %r' % (r.atoms, r.pause_keys))
    mem[0x4000:0x4000 + len(code)] = [0x18, 0xFE] + [0] * (len(code) - 2)      # a game that only waits: no key "paused" it
    write_snapshot(z, mem, ('pc=32768', 'sp=65000'), (), '48K')
    r = DiscoverRecorder(z, 1, log=None)
    if r.pause_key(path) is not None:
        bad.append('pause: a waiting screen taken for a paused one')
    keys = given_start('1 then wait 600 then enter')
    if keys != ['1', 'wait 600', 'ENTER'] or start_keys(' then '.join(keys)) != '5-9:1; 640-644:ENTER' or \
            start_keys('SPACE then ENTER') != '5-9:SPACE; 40-44:ENTER':
        bad.append('start keys with a wait: %r %r' % (keys, start_keys(' then '.join(keys))))
    r.forced = ['1', 'wait 600']
    r.auto_start()
    if sum(1 for _ in r.first) < 665:
        bad.append('start keys: the wait was not played')
    return bad


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(prog='python -m nexclash.discover', description=__doc__.split('\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    a1 = sub.add_parser('record', help='a machine recording from the snapshot alone')
    a2 = sub.add_parser('aim', help='search for input that runs the survey\'s unreached CALL sites')
    for p in (a1, a2):
        p.add_argument('z80')
        p.add_argument('-o', '--output', required=True)
        p.add_argument('--minutes', type=float, default=8.0, help='wall-time bound (default 8)')
        p.add_argument('--seed', type=int, default=1)
        p.add_argument('--input', default='auto', choices=['auto', 'keyboard', 'kempston'])
    a1.add_argument('--keys', help='the game\'s controls as the user gave them, e.g. "Q A O P SPACE" or "K:LEFT K:RIGHT K:UP K:DOWN K:FIRE": '
                    'explored instead of the learned ones')
    a1.add_argument('--frames', type=int, default=6000, help='length of the recording (default 6000)')
    a1.add_argument('--budget', type=int, default=20000, help='frames explored (default 20000)')
    a2.add_argument('--survey', required=True, help='the survey folder (survey.json)')
    a2.add_argument('--rzx', action='append', default=[], help='the recording(s) the survey ran on (repeatable)')
    a2.add_argument('--budget', type=int, default=1000000, help='frames explored over all starts (default 1,000,000: '
                    '--minutes usually ends it first)')
    a2.add_argument('--no-resurvey', action='store_true')
    a2.add_argument('--start-from', help='a machine recording\'s OUT.discover.json: its `start_key` (given or the sweep\'s pick) is '
                    'pressed first from the snapshot (--start-key wins)')
    for p in (a1, a2):
        p.add_argument('--start-key', help='start keys pressed first, before the machine\'s own start rounds: "S", "S then ENTER", '
                       '"CS+0" (a chord), "1 then wait 600 then ENTER"; record: no start-key sweep then')
    a1.add_argument('--no-sweep', action='store_true', help='record: no start-key sweep (the machine\'s first pick stands)')
    a = ap.parse_args(argv)
    os.makedirs(os.path.dirname(os.path.abspath(a.output)), exist_ok=True)
    tool = 'python -m nexclash.discover %s %s -o %s' % (a.cmd, os.path.basename(a.z80), os.path.basename(a.output))
    try:
        sk = given_start(a.start_key)
        tool += ' --start-key "%s"' % ' then '.join(sk) if sk else ''
        if a.cmd == 'record':
            keys = given_keys(a.keys)
            record(a.z80, a.output, a.frames, a.budget, a.seed, a.minutes, a.input, tool + (' --keys "%s"' % ' '.join(keys) if keys else ''),
                   keys=keys, start_key=sk, sweep=not a.no_sweep)
        else:
            if not sk and a.start_from:
                sk = start_from(a.start_from) or None
            aim(a.z80, a.survey, a.output, a.rzx, a.minutes, a.budget, a.seed, a.input, tool, not a.no_resurvey, start_key=sk)
    except (ValueError, OSError) as e:
        print('discover: refused: %s' % e)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
