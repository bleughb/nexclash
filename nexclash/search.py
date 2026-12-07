"""Search recorder: the screen-text start (screentext.PromptRecorder), then exploration from saved states, written
as ONE linear recording from the snapshot. `python -m nexclash.search GAME.z80 -o OUT.rzx [options]`.

Progress is code: the RAM addresses (>= 0x4000) the CPU executes. The attribute room count stays as a second figure.
- search    a state is kept wherever new RAM code runs (>= MIN_NEW addresses) or a new room shows (play-area
            attributes, as recorder.find_room); each burst of inputs starts from a kept state picked by its gain
            and how often it was used (Node.weight).
            Every kept state carries the inputs that lead to it; the recording is the path to the kept state whose
            path executed the most RAM code within --frames, extended with play to --frames, re-run from the
            snapshot and replayed (rzx.scan) before it is reported. Nothing is written to emulated memory except
            the --poke / --pokes given for the start state.
- attract   the same snapshot run with no input for as many frames: the recording's code and rooms beyond that run
            are the ones that need input (demo rooms are not counted as play).
- stuck     when no state was kept in the second half of the budget, OUT.stuck.txt (screen text, start keys and
            inputs tried) with .stuck.scr and .stuck.png beside the recording: a person or a later tool can give
            --start / --script. No network or model is used.
- --attract N  records N frames with no input (labelled attract); --seeds 1,2,3 searches with each seed and keeps the
            recordings that add RAM code (OUT.rzx, OUT-seed2.rzx, ...: for `nexclash.py rzx merge`).
- pokes     --poke [BANK:]ADDR,VALUE[,ORIGINAL] / --pokes FILE change the START state only (caller data; an
            ORIGINAL that differs is refused). The recording embeds the poked snapshot and replays as it is; the
            default output name says poked, and OUT.pokes.txt lists them.
Every .rzx gets OUT.record.json: the object for a record's inputs.recordings[] entry (played_by machine, machine_run
tool / seed / pokes). Side files an earlier run left for the same output name are removed first.
Exit status: 0 recorded and checked; 1 refused (one line); 3 WARNING: written, but the replay check found a desync
or could not run, or the re-run did not reach the search's state (the files are kept for inspection)."""
import os
import re
import numpy as np
from .machine import Machine, parse_inputs
from .recorder import Recorder, parse_script, PLAY_ATTRS
from .screentext import PromptRecorder, read as read_text, ROM_FONT, CHARS

RAMLO = 0x4000
MIN_NEW = 10                    # new RAM code addresses that make a kept state
MAX_NODES = 400
SAMPLE = 25                     # frames between room samples on the written recording
MARKS = (250, 500, 1000, 2000, 3000, 4000, 5000, 6000, 8000, 10000, 15000, 20000)
WARN_EXIT = 3                   # written but not proven: see the module docstring
SIDE = ('.record.json', '.pokes.txt', '.poked.z80', '.stuck.txt', '.stuck.scr', '.stuck.png', '.trainer.txt')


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


def clear_side_files(out_rzx, seeds=False):
    """Remove the side files an earlier run of this command left for the output name (never the .rzx itself, never
    another name): OUT.record.json / .pokes.txt / .poked.z80 / .stuck.*, notes of options since removed
    (.trainer.txt, OUT-forced-ADDR-VAL.*), and with seeds the OUT-seedN files. -> removed paths"""
    stem = os.path.splitext(out_rzx)[0]
    d, base = os.path.split(stem)
    gone = []
    pat = re.compile(re.escape(base) + r'(-forced-[0-9A-F]{4}-\d+(\.rzx|\.forced\.txt|\.z80)' +
                     (r'|-seed\d+(\.rzx|%s)' % '|'.join(re.escape(s) for s in SIDE) if seeds else '') + ')$')
    names = [stem + s for s in SIDE]
    names += [os.path.join(d, f) for f in (os.listdir(d or '.') if os.path.isdir(d or '.') else []) if pat.match(f)]
    for p in names:
        if os.path.isfile(p):
            os.remove(p)
            gone.append(p)
    return gone


def tool_line(prog, argv, files):
    """The command line for machine_run.tool: prog and argv, each file argument (`files`: the snapshot, -o, --pokes,
    --script values as given) cut to its base name, so no local folder goes into a committed record."""
    import shlex
    files = {f for f in files if f}

    def base(x):
        return re.split(r'[\\/]', x)[-1] if x in files else x
    out = []
    for x in argv:
        k, eq, v = x.partition('=')
        out.append(k + eq + base(v) if eq and k.startswith('--') else base(x))
    return ' '.join([prog] + [shlex.quote(x) for x in out])


def write_record_json(out_rzx, tool=None, seed=None, pokes=None, cheats=None):
    """OUT.record.json: the object to paste into a record's inputs.recordings[] entry for this recording
    (records.py PLAYED_BY / MACHINE_RUN), with only the machine_run keys that apply. cheats: the game's own cheats
    the caller declared (--cheat), recorded only."""
    import json
    run = {}
    if tool:
        run['tool'] = tool
    if seed is not None:
        run['seed'] = int(seed)
    if pokes:
        run['pokes'] = [p[4] for p in pokes]
    if cheats:
        run['cheats'] = list(cheats)
    obj = {'played_by': 'machine', 'machine_run': run}
    with open(os.path.splitext(out_rzx)[0] + '.record.json', 'w', encoding='utf-8') as f:
        json.dump(obj, f, indent=1)
        f.write('\n')
    return obj


class Node:
    __slots__ = ('parent', 'steps', 'state', 'cov', 'frames', 'count', 'gain', 'visits')

    def __init__(self, parent, steps, state, cov, frames, gain=0):
        self.parent, self.steps, self.state, self.cov, self.frames = parent, steps, state, cov, frames
        self.count, self.gain, self.visits = int(np.count_nonzero(cov)), gain, 0

    def weight(self):
        """How likely a burst starts here: more for a state that gained more, less each time it is used. Where one
        kept state leads on to the rest of a game, uniform picking spends most bursts on states that do not; the
        weighting keeps going back to the state that opened new code (measured: much deeper code on such games)."""
        return (1 + min(self.gain, 400)) ** 0.5 / (1 + self.visits)

    def path(self):
        chain, n = [], self
        while n:
            chain.append(n)
            n = n.parent
        return [s for nd in reversed(chain) for s in nd.steps]


class SearchRecorder(PromptRecorder):
    def __init__(self, z80, seed=1, inputs='auto', log=print, room_threshold=0.25, machine=Machine, use_prompts=True):
        super().__init__(z80, seed, inputs, log, room_threshold, machine)
        if not use_prompts:
            self.text_rounds = 0
        self.steps = []                         # the inputs of self.first as (held, frames)
        m = self.m
        if getattr(m, 'is128', False):
            # Machine.load on 128K rebuilds the C simulator through a .z80, which loses the R register's top bit
            # (R as counted), the T-state count and the HALT flag (a machine.py matter): this recorder's machine sets
            # the whole saved register array back after every load, so its saved states (start rounds included)
            # are exact and the re-run from the snapshot reaches them.
            load = m.load

            def exact_load(st):
                load(st)
                r = m.sim.registers
                if not isinstance(r, list):
                    r[:] = type(r)(r.typecode, st[1])
            m.load = exact_load

    def run(self, frames, held=frozenset(), rec=None):
        if rec is self.first and frames:
            self.steps.append((held, frames))
        Recorder.run(self, frames, held, rec)

    def _load(self, st):
        self.m.load(st)

    def _pick(self, archive, limit):
        live = [n for n in archive if n.frames < limit] or archive[:1]
        return self.rng.choices(live, [n.weight() for n in live])[0]

    def _burst(self, atoms):
        plan, prev = [], None
        for _ in range(self.rng.randint(6, 12)):
            held, n = self.action(atoms, prev)
            prev = held
            plan.append((held, n))
        return plan

    def search(self, budget, limit, start_cov):
        """Explore for `budget` frames from kept states; -> the best kept state (most RAM code on its path)."""
        m = self.m
        atoms = self.atoms or ['SPACE']
        self.seen = ram_pcs(start_cov)
        root = Node(None, list(self.steps), m.save(), _mask(None, self.seen), sum(n for _, n in self.steps))
        archive, best = [root], root
        rooms = []
        room_index(rooms, self.room(), self.room_threshold)
        explored, last_gain, evicted = 0, 0, 0
        while explored < budget:
            node = self._pick(archive, limit)
            node.visits += 1
            self._load(node.state)
            base, steps, extra = node, [], set()
            m.cov = set()
            for held, n in self._burst(atoms):
                self.run(n, held)
                explored += n
                steps.append((held, n))
                c = ram_pcs(m.cov)
                m.cov = set()
                extra |= c
                new = c - self.seen
                self.seen |= new
                _, new_room = room_index(rooms, self.room(), self.room_threshold)
                if len(new) >= MIN_NEW or new_room:
                    frames = base.frames + sum(k for _, k in steps)
                    child = Node(base, steps, m.save(), _mask(base.cov, extra), frames, len(new) + 50 * new_room)
                    archive.append(child)
                    last_gain = explored
                    if frames <= limit and child.count > best.count:
                        best = child
                    base, steps, extra = child, [], set()
                    if len(archive) > MAX_NODES:
                        # the least likely start (not the start state, the best or the newest) goes; its children
                        # keep its inputs through `parent`, so its saved state and mask are dropped (bounded memory)
                        drop = min((n for n in archive[1:] if n is not best and n is not child), key=Node.weight)
                        archive.remove(drop)
                        drop.state = drop.cov = None
                        evicted += 1
        self.archive = archive
        self.report.update(search_states=len(archive), search_states_dropped=evicted, explored_frames=explored,
                           last_gain_at=last_gain)
        self.stalled = last_gain < budget // 2
        return best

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
        self._load(best.state)
        scr = self._attrs(0x4000, 0x5B00)
        stem = os.path.splitext(out_rzx)[0]
        rom = self._view(ROM_FONT, 0x4000)
        ram = self._view(0x5B00, 0x10000)
        rd = read_text(scr, rom, ram, 0x5B00, ram[CHARS - 0x5B00] | ram[CHARS - 0x5B00 + 1] << 8)
        r = self.report
        lines = ['the search stalled: no new code after frame %s of %s explored' % (r.get('last_gain_at'),
                                                                                    r.get('explored_frames')),
                 'start keys: %s' % r.get('start'), 'start prompts: %s' % r.get('prompts', '-'),
                 'inputs: %s' % r.get('inputs'), 'screen text at the best state (frame %d):' % best.frames]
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
    """['[BANK:]ADDR,VAL[,ORIGINAL]', ...] (decimal or 0x hex; '#' comments) -> [(bank, addr, val, original, text)].
    Bad syntax raises ValueError (one line on the command line)."""
    out = []
    for it in items:
        it = it.split('#')[0].strip()
        if not it:
            continue
        text, bank = it, None
        try:
            if ':' in it:
                b, it = it.split(':', 1)
                bank = int(b, 0)
            f = [int(x, 0) for x in it.replace(' ', '').split(',')]
        except ValueError:
            f = []
        if len(f) not in (2, 3) or not 0x4000 <= f[0] <= 0xFFFF or not all(0 <= x <= 255 for x in f[1:]) or \
                (bank is not None and not 0 <= bank <= 7):
            raise ValueError('poke %r: want [BANK:]ADDR,VALUE[,ORIGINAL] (ADDR 0x4000-0xFFFF, bytes 0-255, BANK 0-7)'
                             % text)
        out.append((bank, f[0], f[1], f[2] if len(f) == 3 else None, text))
    return out


def poke_snapshot(z80, pokes, out_rzx, machine=Machine, log=print):
    """Apply pokes to the start state -> (path of the poked snapshot written beside the output (OUT.poked.z80), lines)
    and a note (OUT.pokes.txt). A poke whose ORIGINAL does not match is refused. On 128K a poke at 0xC000-0xFFFF needs
    BANK: (the paged bank is not assumed); 0x4000-0xBFFF without BANK: is banks 5 and 2 as the CPU sees them. The
    recordings made from it embed the poked snapshot, so they replay as they are."""
    from .machine import Refused
    m = machine(z80)
    is128 = getattr(m, 'is128', False)
    lines = []
    for bank, a, v, org, text in pokes:
        if bank is not None:
            if not is128:
                raise Refused('poke %s: a bank for a 48K snapshot' % text)
            mem, i = m.sim.memory.banks[bank], a & 0x3FFF
        elif is128 and a >= 0xC000:
            raise Refused('poke %s: a 128K snapshot needs BANK: for 0xC000-0xFFFF (e.g. 0:0x%04X,...)' % (text, a))
        else:
            mem, i = m.sim.memory, a
        if org is not None and mem[i] != org:
            raise Refused('poke %s: 0x%04X holds %d, not the expected %d: refused' % (text, a, mem[i], org))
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
    """rzx.scan of a written recording -> (frames, None) or (frames or None, message): 'DESYNC ...' where the replay
    itself departs from the recording, 'CHECK FAILED ...' where the check could not run (not a verdict)."""
    from skoolkit import SkoolKitError
    from .rzx import scan, read_segments
    try:
        if not read_segments(path):
            return None, 'CHECK FAILED (no input recording in the file)'
    except Exception as e:                       # noqa: BLE001 - the file cannot be read: no verdict on the replay
        return None, 'CHECK FAILED (%s: %s)' % (type(e).__name__, str(e)[:200])
    try:
        return scan(path, lambda f, m: None), None
    except SkoolKitError as e:                   # rzxplay's own report of where the recording desyncs
        return None, 'DESYNC %s' % str(e)[:200]
    except Exception as e:                       # noqa: BLE001 - reported as a failed check, not as a desync
        return None, 'CHECK FAILED (%s: %s)' % (type(e).__name__, str(e)[:200])


def _finish(r, z80, out_rzx, path, check, machine, threshold):
    """Re-run, write, replay and measure the recording of `path`; a desync, a failed check or a re-run that does not
    reach the search's state sets report['warning']."""
    from .rzx import write_rzx
    z, frames, seen, st = run_path(z80, path, machine, threshold, check)
    write_rzx(out_rzx, [(z, frames)])
    n, err = replays(out_rzx)
    if not err and n != len(frames):
        err = 'DESYNC replayed %s of %d frames' % (n, len(frames))
    att, att_rooms = attract_run(z80, len(frames), machine, threshold)
    play_rooms = [a for a in st['rooms'] if all(np.count_nonzero(a != b) > threshold * len(a) for b in att_rooms)]
    r.report.update(rooms=len(st['rooms']), rooms_beyond_attract=len(play_rooms), ram_code=len(seen),
                    ram_code_attract=len(att), ram_code_beyond_attract=len(seen - att),
                    new_code_frames=st['new_code_frames'],
                    growth=' '.join('%d:%d' % g for g in st['growth']), frames=len(frames), rzx=out_rzx,
                    segments=1, replay=err or 'ok')
    warn = []
    if err:
        warn.append('%s: replay %s' % (os.path.basename(out_rzx), err))
    if check:
        r.report['search_state_reproduced'] = st['same']
        if not st['same']:
            warn.append('%s: the re-run from the snapshot did not reach the search\'s state at frame %d' % (
                os.path.basename(out_rzx), check[0]))
    if warn:
        r.report['warning'] = '; '.join(warn)
    return seen


def record(z80, out_rzx, start=None, script=None, inputs='auto', frames=6000, budget=20000, seed=1, keys=None,
           log=print, room_threshold=0.25, use_prompts=True, stuck=True, machine=Machine, pokes=None, code_out=None,
           tool=None, cheats=None):
    """One search recording (see the module docstring) -> report dict. pokes: parse_pokes() list, applied to the
    start state first (poke_snapshot); tool: the command line for OUT.record.json."""
    clear_side_files(out_rzx)
    poked = None
    if pokes:
        z80, poked = poke_snapshot(z80, pokes, out_rzx, machine, log)
    if script:
        from .screentext import record as text_record
        rep = text_record(z80, out_rzx, start, script, inputs, frames, budget, seed, keys, log, room_threshold)
        if poked:
            rep['pokes'] = '; '.join(poked)
        if cheats:
            rep['cheats'] = '; '.join(cheats)
        write_record_json(out_rzx, tool, seed, pokes, cheats)
        return rep
    r = SearchRecorder(z80, seed, inputs, log, room_threshold, machine, use_prompts)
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
    if r.texts:
        r.report['screen_text'] = r.texts[0][0]
        r.report['text_fonts'] = ' '.join(sorted({f for _, fs in r.texts for f in fs}))
    best = r.search(budget, frames, start_cov)
    path = r.extend(best, frames)
    if poked:
        r.report['pokes'] = '; '.join(poked)
    if cheats:
        r.report['cheats'] = '; '.join(cheats)
    seen = _finish(r, z80, out_rzx, path, (best.frames, best.state), machine, room_threshold)
    write_record_json(out_rzx, tool, seed, pokes, cheats)
    if code_out is not None:
        code_out.append(seen)
    r.report['best_state_frame'] = best.frames
    r.report['best_state_code'] = best.count
    if stuck and r.stalled:
        r.stuck_files(out_rzx, best)
        r.report['stuck'] = os.path.splitext(out_rzx)[0] + '.stuck.txt'
    return r.report


def record_attract(z80, out_rzx, frames, machine=Machine, room_threshold=0.25, pokes=None, tool=None, log=print,
                   cheats=None):
    """`frames` frames with no input from the snapshot (poked first if pokes are given), labelled attract."""
    clear_side_files(out_rzx)
    poked = None
    if pokes:
        z80, poked = poke_snapshot(z80, pokes, out_rzx, machine, log)
    r = Recorder(z80, log=None, machine=machine)
    r.report['mode'] = 'attract (no input)'
    if poked:
        r.report['pokes'] = '; '.join(poked)
    if cheats:
        r.report['cheats'] = '; '.join(cheats)
    _finish(r, z80, out_rzx, [(frozenset(), frames)], None, machine, room_threshold)
    write_record_json(out_rzx, tool, None, pokes, cheats)
    return r.report


def record_seeds(z80, out_rzx, seeds, log=print, **k):
    """A search per seed; the recordings that add RAM code are kept (OUT.rzx, OUT-seedN.rzx) with their side files,
    a dropped seed's .rzx and side files are removed. -> report (warning: any kept recording's warning)."""
    stem, ext = os.path.splitext(out_rzx)
    union, kept, reps, warn = set(), [], [], []
    for i, s in enumerate(seeds):
        out = out_rzx if i == 0 else '%s-seed%d%s' % (stem, s, ext)
        got = []
        rep = record(z80, out, seed=s, log=log, code_out=got, **k)
        code = got[0] if got else set()
        add = len(code - union)
        if i == 0 or add >= 20:
            union |= code
            kept.append(out)
            if rep.get('warning'):
                warn.append(rep['warning'])
        else:
            os.remove(out)
            clear_side_files(out)
        rep['adds_code'] = add
        reps.append(rep)
    first = dict(reps[0])
    first.update(seeds_kept=' '.join(os.path.basename(p) for p in kept), ram_code_combined=len(union))
    first.pop('warning', None)
    if warn:
        first['warning'] = '; '.join(warn)
    return first


def default_output(z80, pokes=None):
    """Beside the snapshot, as `nexclash.py record` (GAME_auto.rzx): GAME_search.rzx, or GAME_search_poked.rzx when
    the start state is poked."""
    return os.path.splitext(z80)[0] + ('_search_poked.rzx' if pokes else '_search.rzx')


def report_cli(rep):
    """Print the report; a warning is printed as a WARNING line (stderr) and ends with exit status WARN_EXIT."""
    import sys
    print(rep)
    if rep.get('warning'):
        print('WARNING: %s' % rep['warning'], file=sys.stderr)
        sys.exit(WARN_EXIT)


def main(argv=None):
    """python -m nexclash.search GAME.z80 [-o OUT.rzx] [options]: a search recording (see the module docstring)."""
    import argparse, sys
    ap = argparse.ArgumentParser(prog='python -m nexclash.search', description=main.__doc__,
                                 epilog='exit status: 0 ok; 1 refused; 3 WARNING (written, replay or re-run not proven)')
    ap.add_argument('z80')
    ap.add_argument('-o', '--output', help='default: beside the snapshot as GAME_search.rzx (GAME_search_poked.rzx '
                    'with pokes), as `nexclash.py record` writes GAME_auto.rzx')
    ap.add_argument('--start'); ap.add_argument('--script'); ap.add_argument('--keys')
    ap.add_argument('--input', default='auto', choices=['auto', 'keyboard', 'kempston'])
    ap.add_argument('--frames', type=int, default=6000, help='length of the recording (default 6000)')
    ap.add_argument('--budget', type=int, default=20000, help='frames explored (default 20000)')
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--seeds', help='comma-separated seeds: keep each recording that adds code')
    ap.add_argument('--room-threshold', type=float, default=0.25)
    ap.add_argument('--attract', type=int, default=0, help='record N frames with no input instead')
    ap.add_argument('--no-prompts', action='store_true'); ap.add_argument('--no-stuck', action='store_true')
    ap.add_argument('--poke', action='append', default=[],
                    help='[BANK:]ADDR,VALUE[,ORIGINAL] on the start state (repeatable). On 128K, 0xC000-0xFFFF needs '
                         'BANK: (the paged bank is not assumed); 0x4000-0xBFFF is banks 5 and 2')
    ap.add_argument('--pokes', help='file of pokes, one per line as --poke (# comments)')
    ap.add_argument('--cheat', action='append', default=[], metavar='TEXT',
                    help='declare a cheat of the game\'s own given through --start / --script (a code or keys typed): '
                         'recorded in the report and OUT.record.json machine_run.cheats only, never acted on')
    a = ap.parse_args(argv)
    tool = tool_line('python -m nexclash.search', sys.argv[1:] if argv is None else argv,
                     (a.z80, a.output, a.pokes, a.script))
    from .screentext import run_cli
    run_cli(lambda: _main(a, tool), a.z80)


def _main(a, tool=None):
    from .machine import FAST
    pokes = parse_pokes(a.poke + (open(a.pokes).read().splitlines() if a.pokes else []))
    keys = [k for s in a.keys.split(',') for k in parse_inputs(s)] if a.keys else None
    script = open(a.script).read() if a.script else None
    out = a.output or default_output(a.z80, pokes)
    clear_side_files(out, seeds=True)
    if a.attract:
        return report_cli(record_attract(a.z80, out, a.attract, room_threshold=a.room_threshold, pokes=pokes,
                                         tool=tool, cheats=a.cheat))
    k = dict(start=a.start, script=script, inputs=a.input, frames=a.frames,
             budget=a.budget if FAST else min(a.budget, 8000), keys=keys, room_threshold=a.room_threshold,
             use_prompts=not a.no_prompts, stuck=not a.no_stuck, pokes=pokes, tool=tool,
             cheats=a.cheat)
    if a.seeds:
        report_cli(record_seeds(a.z80, out, [int(s) for s in a.seeds.split(',')], **k))
    else:
        report_cli(record(a.z80, out, seed=a.seed, **k))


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
    (all attributes repainted, new code run per room). -> failures
    - the search reaches 4+ rooms in 2500 frames and writes ONE segment that replays, the search's state reproduced,
      with OUT.record.json valid for records.py (played_by machine, machine_run tool / seed);
    - the pick is weighted by gain and use; kept states dropped past MAX_NODES lose their saved state and mask; a re-run that does not reach the search's
      state, a desync and a failed check are WARNINGs (exit status WARN_EXIT), a crash in the check is not a desync;
    - side files of an earlier run for the same name go (and dropped seeds' files), other files stay;
    - pokes apply (an ORIGINAL that differs is refused, a 128K poke at 0xC000+ needs BANK:), the recording embeds
      them, the report and record.json list them (also with --script), the default name says poked; a declared
      --cheat is recorded only; machine_run.tool keeps file arguments' base names only;
    - --attract records N frames with no input; a snapshot that never responds writes the stuck files."""
    import tempfile, shutil, json
    from skoolkit.snapshot import write_snapshot
    from .machine import Refused
    from .rzx import read_segments
    from . import records
    global MAX_NODES
    bad = []
    t = tempfile.mkdtemp(prefix='nexclash_search_')

    def valid(obj, what):
        rec = {'name': 'x', 'inputs': {'recordings': [dict(obj, name='r.rzx', md5='0' * 32, path='g/r.rzx')]}}
        p = records.grade_problems(rec)
        if p or obj.get('played_by') != 'machine':
            bad.append('%s record.json %r: %s' % (what, obj, p))
    try:
        mem = [0] * 49152
        code = _assemble(GAME, 0x8000)
        mem[0x4000:0x4000 + len(code)] = list(code)
        for i in range(0xA000, 0xA100):
            mem[i - 0x4000] = 0xC9 if i % 32 == 31 else 0
        z = os.path.join(t, 'game.z80')
        write_snapshot(z, mem, ('pc=32768', 'sp=65000'), (), '48K')
        o = os.path.join(t, 'a.rzx')
        stale = ['a.trainer.txt', 'a.stuck.txt', 'a.pokes.txt', 'a-seed7.rzx', 'a-seed7.record.json',
                 'a-forced-9001-2.rzx', 'a-forced-9001-2.forced.txt']
        keep = ['a-notes.txt', 'ab.stuck.txt', 'a-seed7x.rzx', 'game.z80']
        for f in stale + keep[:3]:
            open(os.path.join(t, f), 'w').write('old')
        gone = clear_side_files(o, seeds=True)
        rep = record(z, o, frames=2500, budget=2500, log=None, tool='python -m nexclash.search game.z80')
        left = [f for f in stale if os.path.exists(os.path.join(t, f))]
        if left or len(gone) != len(stale) or not all(os.path.exists(os.path.join(t, f)) for f in keep):
            bad.append('side files: left %r, removed %r' % (left, [os.path.basename(g) for g in gone]))
        if rep.get('rooms', 0) < 4 or rep.get('replay') != 'ok' or len(read_segments(o)) != 1 or \
                rep.get('frames') != 2500 or not rep.get('search_state_reproduced') or rep.get('warning'):
            bad.append('search: %s' % {k: rep.get(k) for k in ('rooms', 'replay', 'frames', 'search_state_reproduced',
                                                              'warning')})
        rj = json.load(open(os.path.join(t, 'a.record.json')))
        if rj != {'played_by': 'machine', 'machine_run': {'tool': 'python -m nexclash.search game.z80', 'seed': 1}}:
            bad.append('record.json %r' % rj)
        valid(rj, 'search')
        # bounded memory: dropped kept states keep no state or mask
        old = MAX_NODES
        MAX_NODES = 3
        try:
            r = SearchRecorder(z, 1, log=None)
            r.m.cov = r.cov
            r.run(20, frozenset(), r.first)
            r.atoms = ['P', 'O']
            best = r.search(2000, 2000, set(r.cov))
            chain, n = [], best
            while n:
                chain.append(n)
                n = n.parent
            dropped = [n for n in chain if n not in r.archive]
            if len(r.archive) > 3 or not r.report.get('search_states_dropped') or \
                    any(n.state is not None or n.cov is not None for n in dropped):
                bad.append('eviction: %d kept, %r dropped, %d dropped on the best path still hold a state' % (
                    len(r.archive), r.report.get('search_states_dropped'),
                    sum(1 for n in dropped if n.state is not None or n.cov is not None)))
        finally:
            MAX_NODES = old
        # the pick favours a state that gained more and less each time it is used; uniform picking (25% here) fails
        import random

        class Rng:
            rng = random.Random(1)
        nodes = [Node(None, [], None, np.zeros(1, bool), 0, g) for g in (0, 0, 0, 400)]
        fresh = sum(SearchRecorder._pick(Rng, nodes, 10) is nodes[3] for _ in range(400)) / 400
        nodes[3].visits = 40
        used = sum(SearchRecorder._pick(Rng, nodes, 10) is nodes[3] for _ in range(400)) / 400
        if not fresh > 0.7 or not used < 0.2:
            bad.append('weighted pick: the gaining state taken %.2f fresh, %.2f after 40 visits' % (fresh, used))
        # warnings: a state the re-run does not reach, a desync, a check that cannot run
        r = Recorder(z, log=None)
        wrong = r.m.save()
        _finish(r, z, os.path.join(t, 'w.rzx'), [(frozenset(['P']), 200)], (100, wrong), Machine, 0.25)
        if 'did not reach' not in r.report.get('warning', '') or r.report.get('search_state_reproduced'):
            bad.append('unreproduced state not a warning: %r' % r.report.get('warning'))
        import io, contextlib
        said = io.StringIO()
        try:
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(said):
                report_cli({'warning': 'x'})
            bad.append('a warning exits 0')
        except SystemExit as e:
            if e.code != WARN_EXIT or said.getvalue() != 'WARNING: x\n':
                bad.append('warning exit %r, said %r' % (e.code, said.getvalue()))
        open(os.path.join(t, 'junk.rzx'), 'wb').write(b'RZX!junk')
        n, err = replays(os.path.join(t, 'junk.rzx'))
        if not err or not err.startswith('CHECK FAILED'):
            bad.append('a failed check reported as %r' % err)
        from .rzx import write_rzx
        zb, frs, _, _ = run_path(z, [(frozenset(['P']), 200)])
        frs[30] = (frs[30][0] + 3000, frs[30][1])         # the CPU runs past the frame's recorded port reads
        write_rzx(os.path.join(t, 'd.rzx'), [(zb, frs)])
        n, err = replays(os.path.join(t, 'd.rzx'))
        if not err or not err.startswith('DESYNC'):
            bad.append('a desync reported as %r' % err)
        # pokes
        p = os.path.join(t, 'p.rzx')
        r4 = record(z, p, frames=300, budget=300, log=None, pokes=parse_pokes(['0x9002,9,0', '36865,2']))
        seg = read_segments(p)[0][0]
        emb = list(seg.ram()[0x9001 - 0x4000:0x9003 - 0x4000])
        if emb != [2, 9] or 'pokes' not in r4 or not os.path.exists(os.path.join(t, 'p.pokes.txt')):
            bad.append('pokes: embedded %r, report %r' % (emb, r4.get('pokes')))
        rj = json.load(open(os.path.join(t, 'p.record.json')))
        if rj['machine_run'].get('pokes') != ['0x9002,9,0', '36865,2'] or 'tool' in rj['machine_run']:
            bad.append('poked record.json %r' % rj)
        valid(rj, 'poked')
        if records.recording_grade(rj) != 'machine':
            bad.append('poked recording graded %r' % records.recording_grade(rj))
        rc = record(z, os.path.join(t, 'c.rzx'), frames=100, budget=100, log=None, start='P 5',
                    cheats=['typed a made-up code'])
        rj = json.load(open(os.path.join(t, 'c.record.json')))
        if rj['machine_run'].get('cheats') != ['typed a made-up code'] or 'made-up' not in rc.get('cheats', ''):
            bad.append('declared cheat: record.json %r, report %r' % (rj, rc.get('cheats')))
        valid(rj, 'cheat')
        # machine_run.tool: file arguments by base name only
        got = tool_line('python -m nexclash.search', [r'C:\x\y\G.z80', '-o', 'd/e/G_search.rzx', r'--pokes=f\p.txt',
                                                      '--script', 'g/s.txt', '--seeds', '1,2', '--start', 'P 5'],
                        (r'C:\x\y\G.z80', 'd/e/G_search.rzx', r'f\p.txt', 'g/s.txt'))
        if got != "python -m nexclash.search G.z80 -o G_search.rzx --pokes=p.txt --script s.txt --seeds 1,2 --start 'P 5'":
            bad.append('tool line %r' % got)
        r5 = record(z, os.path.join(t, 'ps.rzx'), script='P 5', frames=100, budget=100, log=None,
                    pokes=parse_pokes(['36865,2']))
        if 'pokes' not in r5 or not os.path.exists(os.path.join(t, 'ps.record.json')):
            bad.append('--script with pokes: report %r' % r5.get('pokes'))
        if default_output('g/x.z80', parse_pokes(['36865,2'])) != 'g/x_search_poked.rzx' or \
                default_output('g/x.z80') != 'g/x_search.rzx':
            bad.append('default names %r %r' % (default_output('g/x.z80', [1]), default_output('g/x.z80')))
        for wrong_pokes, want in ((['0x9002,9,7'], 'not the expected'), (['0:0x9002,1'], 'a bank for a 48K')):
            try:
                record(z, os.path.join(t, 'q.rzx'), frames=100, budget=100, log=None, pokes=parse_pokes(wrong_pokes))
                bad.append('poke %r applied' % wrong_pokes)
            except Refused as e:
                if want not in str(e):
                    bad.append('poke %r: %s' % (wrong_pokes, e))
        z128 = os.path.join(t, 'g128.z80')
        write_snapshot(z128, [[0] * 0x4000 for _ in range(8)], ('pc=32768', 'sp=65000'), ('7ffd=0',), '128K')
        for pk, ok in (('0xC000,1', False), ('3:0xC000,1', True), ('0x8000,1', True)):
            try:
                poke_snapshot(z128, parse_pokes([pk]), os.path.join(t, 'k.rzx'), log=None)
                if not ok:
                    bad.append('128K poke %s without BANK: applied' % pk)
            except Refused as e:
                if ok or 'needs BANK:' not in str(e):
                    bad.append('128K poke %s: %s' % (pk, e))
        for txt in ('0x9002', '0x3000,1', 'x,1', '9:0x9000,1'):
            try:
                parse_pokes([txt])
                bad.append('poke %r parsed' % txt)
            except ValueError:
                pass
        r6 = record_attract(z, os.path.join(t, 'att.rzx'), 300, tool='python -m nexclash.search --attract 300')
        rj = json.load(open(os.path.join(t, 'att.record.json')))
        if r6.get('frames') != 300 or r6.get('replay') != 'ok' or 'attract' not in r6.get('mode', '') or \
                'seed' in rj['machine_run']:
            bad.append('attract: %r %r' % (r6, rj))
        valid(rj, 'attract')
        mem2 = [0] * 49152
        mem2[0x4000:0x4002] = [0x18, 0xFE]                    # JR $
        z2 = os.path.join(t, 'still.z80')
        write_snapshot(z2, mem2, ('pc=32768', 'sp=65000'), (), '48K')
        r7 = record_seeds(z2, os.path.join(t, 's.rzx'), [1, 2], log=None, frames=300, budget=600)
        if not all(os.path.exists(os.path.join(t, 's.stuck.' + e)) for e in ('txt', 'scr', 'png')) or \
                r7.get('replay') != 'ok' or r7.get('seeds_kept') != 's.rzx' or \
                any(f.startswith('s-seed2') for f in os.listdir(t)):
            bad.append('stuck files / dropped seed: %r %r' % (r7.get('replay'), sorted(os.listdir(t))))
    finally:
        shutil.rmtree(t, ignore_errors=True)
    return bad


if __name__ == '__main__':
    main()
